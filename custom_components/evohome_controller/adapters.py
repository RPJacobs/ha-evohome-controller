"""Device boundaries for passive RF and logical simulation. No radio writes."""
from collections import defaultdict
import re

if __package__:
    from .controller import MAX_AGE, recent
else:
    from controller import MAX_AGE, recent


class HR92:
    """Track 3150 per sender, accepting only unambiguous zone associations."""

    def __init__(self):
        self.links = defaultdict(set)
        self.foreign = set()
        self.latest = {}

    def observe(self, src, dst, peer, controller, at, data):
        if not re.fullmatch(r"04:[0-9]{6}", src) or len(data) != 2:
            return
        receiver = peer if dst == "--:------" else dst if peer == "--:------" else None
        if receiver != controller:
            if receiver and re.fullmatch(r"01:[0-9]{6}", receiver):
                self.foreign.add(src)
            return
        zone, raw = data
        if zone >= 12:
            return
        value = raw / 2 if raw <= 200 else None
        if value is not None:
            self.links[src].add(zone)
        old = self.latest.get(src)
        if not old or at > old[1]:
            self.latest[src] = (zone, at, value)
        elif at == old[1] and (zone != old[0] or value != old[2]):
            self.latest[src] = (zone, at, None)

    def room(self, zone, now):
        heads = {}
        seen = request = None
        for src, (index, at, value) in self.latest.items():
            if index != zone:
                continue
            heads[src] = value if recent(at, now, MAX_AGE) else None
            if (heads[src] is None or src in self.foreign or self.links[src] != {zone}):
                continue
            if seen is None or at > seen:
                seen = at
            if value and (request is None or at > request):
                request = at
        return {"heads": heads, "head_seen_at": seen, "head_request_at": request}

    @staticmethod
    def trial_target(zone, seen_at, now):
        """One logical target per known zone. Never a valve position."""
        target = zone["target"]
        if (zone["call"] is not None and recent(seen_at, now, MAX_AGE)
                and 5 <= target <= 25 and target * 2 % 1 == 0):
            return target
        return None


class HCE80:
    """Asynchronous system demand only. No group, pump or timer output."""

    @staticmethod
    def decode(code, data):
        if code == "0008" and len(data) == 2 and data[0] == 0xFC:
            return data[1] / 2 if data[1] <= 200 else None
        raise ValueError

    @staticmethod
    def request_at(report, now):
        return report.at if report.current(now, 0, 100) else None


class BDR91:
    """Relay feedback is observational. A demand or relay state cannot prove flow."""

    FLOW_TTL = 60

    @staticmethod
    def decode(code, data):
        if code == "3EF0" and len(data) == 3 and data[0] == 0:
            return data[1] / 2 if data[1] in (0, 200) else None
        raise ValueError

    @staticmethod
    def feedback(report, now):
        value = report.current(now, 0, 100)
        return bool(value) if value in (0, 100) else None

    @staticmethod
    def trial_request(demand, flow_at, now):
        # Only the offline test harness can supply synthetic proof of flow.
        return demand and recent(flow_at, now, BDR91.FLOW_TTL)


def plant_value(kind, code, payload):
    """Distinguish an unrelated message (ValueError) from an invalid reading (None)."""
    if kind == "relay":
        return BDR91.decode(code, payload)
    if kind == "floor":
        return HCE80.decode(code, payload)
    if (kind == "controller" and code == "0008" and len(payload) == 2
            and payload[0] == 0xFC):
        return payload[1] / 2 if payload[1] <= 200 else None
    raise ValueError


def record_plant(history, at, kind, value):
    """Collapse overlapping archives before calculating transitions or durations."""
    key = at, kind
    history[key] = value if history.get(key, value) == value else None
