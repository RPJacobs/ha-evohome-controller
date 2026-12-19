"""In-memory adapter exercise. No backend selection, HA service or RF sender."""
from dataclasses import dataclass

if __package__:
    from .adapters import BDR91, HR92
    from .controller import Controller, EMITTER_AGE, MAX_AGE, MAX_TICK_GAP, Sample, number
else:
    from adapters import BDR91, HR92
    from controller import Controller, EMITTER_AGE, MAX_AGE, MAX_TICK_GAP, Sample, number


@dataclass(frozen=True)
class Lease:
    value: float | bool
    until: float


class SimulatedTransport:
    """Replace the entire desired state each tick. No queue or retry on reconnect."""

    def __init__(self):
        self.online = True
        self.last = self.clock = None
        self.clear()

    def clear(self):
        self.targets = {}
        self.relay = None

    def read(self, now):
        """The receiver's watchdog also runs when the controller stops ticking."""
        if not number(now) or self.clock is not None and now < self.clock:
            self.clear()
            return {"hr92": {}, "bdr91": False}
        self.clock = now
        if not self.online or self.last is None:
            self.clear()
        else:
            self.targets = {k: v for k, v in self.targets.items() if now < v.until}
            if self.relay and now >= self.relay.until:
                self.relay = None
        return {"hr92": {k: v.value for k, v in self.targets.items()},
                "bdr91": self.relay is not None}

    def exchange(self, now, targets, relay):
        if (not self.online or not number(now) or self.last is not None and now <= self.last
                or self.clock is not None and now < self.clock):
            self.clear()
            return False
        self.last = self.clock = now
        # The receiver enforces its own timeout even for a longer requested lease.
        self.targets = {k: Lease(v.value, min(now + MAX_TICK_GAP, v.until))
                        for k, v in targets.items() if number(v.until)}
        self.relay = (Lease(True, min(now + BDR91.FLOW_TTL, relay.until))
                      if relay and relay.value is True and number(relay.until) else None)
        return True


class LocalSimulation:
    """One local controller and its isolated, expiring logical device outputs."""

    def __init__(self):
        self.core = Controller()
        self.transport = SimulatedTransport()

    def stop(self):
        self.transport.clear()
        self.core.interrupt()

    def step(self, now, zones, floor_at=None, *, heads=None, relay=Sample(), flow_at=None):
        previous = self.transport.read(now)
        was_running = self.core.on
        if not self.transport.online:
            # Let the core record the stop at detection time, not the previous tick.
            zones, floor_at = {}, None
        try:
            result = self.core.step(now, zones, floor_at)
        except ValueError:
            self.stop()
            raise
        targets = {}
        paths = []
        for key, zone in result["zones"].items():
            if zone["call"] is None:
                continue
            inputs = zones[key]
            until = min(now + MAX_TICK_GAP, inputs.temperature.at + MAX_AGE,
                        inputs.target.at + MAX_AGE)
            seen = (heads or {}).get(key)
            target = HR92.trial_target(zone, seen, now)
            if target is not None:
                targets[key] = Lease(target, min(until, seen + MAX_AGE))
            if zone["call"]:
                if zone["head_request"]:
                    paths.append(min(until, inputs.head_request_at + EMITTER_AGE))
                if result["floor_request"]:
                    paths.append(min(until, floor_at + EMITTER_AGE))

        # Losing permission cuts the simulated relay for the rest of this cycle.
        # Otherwise a flickering proof could create uncounted extra starts.
        request = None
        if (BDR91.trial_request(result["on"], flow_at, now)
                and (not was_running or previous["bdr91"])):
            request = Lease(True, min(max(paths), flow_at + BDR91.FLOW_TTL))
        accepted = self.transport.exchange(now, targets, request)
        if not accepted:
            self.stop()
            result.update(on=False, reason="transport")
        result["simulation"] = {**self.transport.read(now), "accepted": accepted,
                                "observed_relay": BDR91.feedback(relay, now)}
        return result
