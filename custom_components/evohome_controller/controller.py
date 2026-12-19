"""Source-neutral local heating decisions. No RF, HA, transport or wall clock."""
from dataclasses import dataclass
from math import isfinite

MAX_AGE = 1200
ON_DELAY = 120
OFF_DELAY = 90
BUNDLE_DELAY = 120
MIN_REST = 600
HOUR = 3600
MAX_STARTS = 3
MAX_TICK_GAP = 90
# A positive demand is only indirect evidence of an available emitter.
EMITTER_AGE = 300
RESPONSE_SPAN = 180


def number(value):
    return type(value) is int or type(value) is float and isfinite(value)


def recent(at, now, limit):
    return number(at) and 0 <= now - at <= limit


@dataclass(frozen=True)
class Sample:
    at: float | None = None
    value: float | None = None

    def current(self, now, low, high):
        if (recent(self.at, now, MAX_AGE) and number(self.value)
                and low <= self.value <= high):
            return self.value
        return None


@dataclass(frozen=True)
class ZoneInput:
    temperature: Sample
    target: Sample
    head_request_at: float | None = None


@dataclass
class Zone:
    calling: bool = False
    pending: float | None = None
    heating_since: float | None = None
    first_reading: tuple | None = None

    def update(self, gap, now):
        switch = gap <= 0 if self.calling else gap >= 0.3
        delay = OFF_DELAY if self.calling else ON_DELAY
        if not switch:
            self.pending = None
        elif self.pending is None:
            self.pending = now
        elif now - self.pending >= delay:
            self.calling = not self.calling
            self.pending = None
        return self.calling

    def temperature_response(self, on, primary, now):
        """Difference between two readings during this uninterrupted virtual run."""
        if not on or not self.calling:
            self.heating_since = self.first_reading = None
            return None
        if self.heating_since is None:
            self.heating_since = now
        stamp = primary.at
        if stamp < self.heating_since:
            return None
        if self.first_reading is None:
            self.first_reading = (stamp, primary.value)
        start, value = self.first_reading
        if stamp - start >= RESPONSE_SPAN:
            return round(primary.value - value, 2)
        return None


class Controller:
    def __init__(self):
        self.zones = {}
        self.starts = []
        self.on = False
        self.ready_since = None
        self.stopped = None
        self.begin = None
        self.last = None

    def interrupt(self):
        """Forget demand, preserve the rolling start budget and minimum rest."""
        self.zones.clear()
        self.ready_since = None
        if self.on:
            self.stopped = self.last
            self.on = False

    def step(self, now: float, rooms: dict[str, ZoneInput], floor_at=None):
        """Advance one tick using caller-supplied time and local observations."""
        if not number(now) or self.last is not None and now <= self.last:
            self.interrupt()
            raise ValueError("Simulatie wacht op een oplopende klok.")
        if self.begin is None:
            self.begin = now
        previous, self.last = self.last, now
        if previous is not None and now - previous > MAX_TICK_GAP:
            self.interrupt()
        self.starts = [t for t in self.starts if now - t < HOUR]
        zone_results = {}
        for key in self.zones.keys() - rooms.keys():
            del self.zones[key]
        for key, room in rooms.items():
            temp = room.temperature.current(now, -30, 60)
            target = room.target.current(now, 5, 35)
            head = recent(room.head_request_at, now, EMITTER_AGE)
            calling = None
            if temp is None or target is None:
                self.zones.pop(key, None)
            else:
                calling = self.zones.setdefault(key, Zone()).update(round(target - temp, 2), now)
            zone_results[key] = {"call": calling, "head_request": head, "target": target,
                                 "response_c": None}

        calls = [z for z in zone_results.values() if z["call"]]
        floor = recent(floor_at, now, EMITTER_AGE)
        if not calls:
            self.ready_since = None
            reason = "unknown" if any(z["call"] is None for z in zone_results.values()) or not rooms else "idle"
        else:
            if self.ready_since is None:
                self.ready_since = now
            reason = "running" if floor or any(z["head_request"] for z in calls) else "emitter"
        if reason != "running":
            if self.on:
                self.stopped = now
                self.on = False
        elif not self.on:
            if now - self.begin < HOUR:
                reason = "warmup"
            elif now - self.ready_since < BUNDLE_DELAY:
                reason = "bundle"
            elif self.stopped is not None and now - self.stopped < MIN_REST:
                reason = "rest"
            elif len(self.starts) >= MAX_STARTS:
                reason = "limit"
            else:
                self.starts.append(now)
                self.on = True

        for key, zone in self.zones.items():
            zone_results[key]["response_c"] = zone.temperature_response(
                self.on, rooms[key].temperature, now)
        return {"at": now, "on": self.on, "reason": reason, "starts": len(self.starts),
                "floor_request": floor, "zones": zone_results}
