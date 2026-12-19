"""Offline closed-loop controller. No connection to HA, radio or physical outputs."""
from dataclasses import dataclass
from uuid import uuid4

if __package__:
    from .controller import Controller, Sample, ZoneInput, MAX_AGE, MAX_TICK_GAP, number
    from .adapters import BDR91
    from .planner import evaluate, validate
else:
    from controller import Controller, Sample, ZoneInput, MAX_AGE, MAX_TICK_GAP, number
    from adapters import BDR91
    from planner import evaluate, validate


@dataclass(frozen=True)
class Room:
    sensor: str
    heads: tuple = ()
    groups: tuple = ()


@dataclass(frozen=True)
class Command:
    token: str
    issued: float
    value: float | bool
    until: float


@dataclass(frozen=True)
class Report:
    token: str
    at: float
    value: float | bool
    opened: bool | None


@dataclass(frozen=True)
class Protection:
    at: float
    exclusive: bool
    frost_guard: bool
    fallback_ready: bool

    def valid(self, now):
        return (number(self.at) and 0 <= now - self.at < MAX_TICK_GAP
                and self.exclusive is True and self.frost_guard is True
                and self.fallback_ready is True)


class Standalone:
    """Synthetic device protocol. Every tick receives a complete feedback snapshot."""

    def __init__(self, rooms, programs, minimum_flow):
        if not number(minimum_flow) or minimum_flow <= 0:
            raise ValueError("Minimumdebiet ontbreekt.")
        self.minimum_flow = minimum_flow
        self.rooms = dict(rooms)
        names = [name for room in rooms.values()
                 for name in (room.sensor, *room.heads, *room.groups)]
        if (not rooms or set(rooms) != set(programs)
                or any(not r.heads and not r.groups for r in rooms.values())
                or any(not isinstance(n, str) or not n.strip() for n in names)
                or len(set(names)) != len(names)):
            raise ValueError("Elke kamer vereist unieke bronnen en uitgangen.")
        self.plans = {k: validate(p) for k, p in programs.items()}
        self.events = {}
        self.clock = None
        self.latest = {}
        self.observed = {}
        self.core = Controller()
        self.commands = {}
        self.until = None
        self.fault = None

    def read(self, now):
        """Independent receiver timeout, including when the controller stalls."""
        if not number(now) or self.clock is not None and now < self.clock:
            self._trip("clock")
            return {}, False
        self.clock = now
        if self.until is not None and now >= self.until:
            self.until = None
        self.commands = {k: v for k, v in self.commands.items() if now < v.until}
        return dict(self.commands), self.until is not None

    def _trip(self, reason):
        self.fault = reason
        self.commands.clear()
        self.until = None
        self.core.interrupt()

    def _fresh(self, source, sample, now):
        """A newer reading supersedes older data, including after a conflict."""
        if not isinstance(sample, Sample) or not number(sample.at) or sample.at > now:
            return False
        previous = self.observed.get(source)
        if previous is not None:
            if sample.at < previous.at:
                return False
            if sample.at == previous.at and (sample != previous or type(sample.value) is not type(previous.value)):
                self.observed[source] = Sample(sample.at)
                return False
        self.observed[source] = sample
        return True

    def _command(self, device, now, value, until, reports, status):
        old = self.commands.get(device)
        if old is None or old.value != value:
            old = Command(uuid4().hex, now, value, until)
        cmd = self.commands[device] = Command(old.token, old.issued, value, until)
        report = reports.get(device)
        if (not isinstance(report, Report) or report.token != cmd.token
                or type(report.value) is not type(value) or report.value != value
                or not number(report.at) or not cmd.issued < report.at <= now
                or now - report.at >= MAX_TICK_GAP):
            status[device] = "unconfirmed"
            return None
        previous = self.latest.get(device)
        if previous and previous.token == cmd.token:
            if report.at < previous.at or report.at == previous.at and report != previous:
                status[device] = "conflict"
                self.latest[device] = Report(cmd.token, previous.at, value, None)
                return None
        self.latest[device] = report
        if report.opened is not True:
            status[device] = "closed"
            return None
        status[device] = "open"
        return min(until, report.at + MAX_TICK_GAP)

    def step(self, when, readings, reports, flow=Sample(), protection=None, *, rearm=False):
        if when.tzinfo is None:
            self._trip("clock")
            raise ValueError("Tijdzone ontbreekt.")
        now = when.timestamp()
        last = self.core.last
        if ((last is not None and now <= last)
                or (self.clock is not None and now < self.clock)):
            self._trip("clock")
            raise ValueError("Klok loopt niet op.")
        was_on = self.core.on
        _, running = self.read(now)
        if not isinstance(protection, Protection) or not protection.valid(now):
            self._trip("protection")
        elif last is not None and now - last >= MAX_TICK_GAP:
            self._trip("timeout")
        elif rearm is True:
            self.fault = None
        if was_on and (not running or self.fault):
            self.core.interrupt()
            self.core.stopped = now
        if self.fault:
            result = self.core.step(now, {})
            result.update(reason=self.fault, commands={}, devices={}, fallback=True, until=None)
            return result

        flow_ok = (self._fresh(None, flow, now) and now - flow.at < BDR91.FLOW_TTL
                   and number(flow.value) and flow.value >= self.minimum_flow)
        inputs, status, paths = {}, {}, {}
        for key, room in self.rooms.items():
            event = self.events.get(key)
            if not event or not event["start"] <= now < event["next"]:
                event = self.events[key] = evaluate(self.plans[key], when)
            sample = readings.get(room.sensor, Sample())
            devices = room.heads + room.groups
            if (not event or not self._fresh(room.sensor, sample, now)
                    or sample.current(now, -30, 60) is None or now >= sample.at + MAX_AGE):
                for device in devices:
                    self.commands.pop(device, None)
                inputs[key] = ZoneInput(Sample(), Sample())
                continue
            target = event["target"]
            limit = min(now + MAX_TICK_GAP, sample.at + MAX_AGE, event["next"],
                        protection.at + MAX_TICK_GAP)
            # Floor groups have independent open feedback, never a shared system demand.
            limits = [self._command(d, now, target if d in room.heads else sample.value < target,
                                    limit, reports, status) for d in devices]
            if flow_ok and None not in limits and sample.value < target:
                paths[key] = min(*limits, flow.at + BDR91.FLOW_TTL)
            inputs[key] = ZoneInput(sample, Sample(now, target), now if key in paths else None)
        result = self.core.step(now, inputs)
        self.until = (max(end for key, end in paths.items() if result["zones"][key]["call"])
                      if result["on"] else None)
        if result["reason"] == "emitter" and not flow_ok:
            result["reason"] = "flow"
        result.update(commands=dict(self.commands), devices=status, fallback=False, until=self.until)
        return result
