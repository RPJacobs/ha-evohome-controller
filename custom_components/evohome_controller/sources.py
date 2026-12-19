"""Passive temperature evidence. Only the controller can populate room.temp."""
from bisect import bisect_left
from collections import defaultdict
from hashlib import sha256
from math import ceil, isfinite
import re
from statistics import median

if __package__:
    from .controller import MAX_AGE
else:
    from controller import MAX_AGE

PAIR_WINDOW = 300
MIN_PAIRS = 10
RF_SENSOR = re.compile(r"(03|04|22):[0-9]{6}")
COMPARISON_ENTITIES = ()


def sample(source, at=None, value=None, **extra):
    return {"source": source, "at": at, "value": value, **extra}


def ha_sample(entity, state, platform=None):
    """Report age of the HA state, never claim a physical measurement time."""
    name = entity.removeprefix("sensor.").replace("_", " ")
    label = {"netatmo": "Netatmo", "awtrix": "AWTRIX", "mqtt": "MQTT"}.get(platform, "HA")
    name = f"{label} · {name}"
    if not state or platform == "ramses_cc":
        return sample(name)
    reported = getattr(state, "last_reported", None)
    stamp = reported or getattr(state, "last_updated", None)
    if not stamp or stamp.tzinfo is None or state.attributes.get("restored"):
        return sample(name)
    try:
        value = float(state.state)
    except (ValueError, TypeError, OverflowError):
        value = None
    if (value is None or not isfinite(value) or not -30 <= value <= 60
            or state.attributes.get("unit_of_measurement") != "°C"):
        value = None
    return sample(name, stamp.timestamp(), value, clock="last_reported" if reported else "last_updated")


def age(point, now):
    at = point["at"]
    seconds = now - at if at is not None else None
    point["age_s"] = int(seconds) if seconds is not None and seconds >= 0 else None
    if seconds is None:
        status = "missing"
    elif seconds < 0 or point["value"] is None:
        status = "invalid"
    elif seconds > MAX_AGE:
        status = "stale"
    else:
        status = "fresh"
    point["status"] = status
    return point["value"] if status == "fresh" else None


def refresh_room(room, now, comparisons=()):
    """Recheck ages on the snapshot copy, including between coordinator polls."""
    evidence = room["sensors"]
    primary = evidence["primary"]
    room["temp"] = value = age(primary, now)
    room["target"] = age(evidence["target"], now)
    options = []
    evidence["ha"] = list(comparisons)
    for point in evidence["rf"] + evidence["ha"]:
        raw = age(point, now)
        point["delta"] = None
        if raw is not None and value is not None and abs(primary["at"] - point["at"]) <= PAIR_WINDOW:
            point["delta"] = round(raw - value, 2)
        point["calibrated"] = None
        if raw is None or primary["internal"] or "link" not in point or not point["qualified"]:
            continue
        corrected = round(raw + point["offset"], 2)
        if (0 <= now - point["paired_at"] <= 3600 and -30 <= corrected <= 60
                and abs(corrected - point["last_reference"]) <= 1):
            point["calibrated"] = corrected
            options.append(point)
    shadow = {"source": primary["source"] if value is not None else None,
              "value": value, "fallback": False}
    if value is None and options:
        values = [p["calibrated"] for p in options]
        if round(max(values) - min(values), 2) <= 0.3:
            best = max(options, key=lambda p: (p["echo"], p["at"]))
            shadow = {"source": best["source"], "value": best["calibrated"], "fallback": True}
        else:
            shadow["conflict"] = True
    evidence["shadow"] = shadow


def paired(series, reference, times):
    """Match each direct broadcast to the next controller I, once per I."""
    pairs = {}
    for stamp, value in sorted(series.items()):
        index = bisect_left(times, stamp)
        if index < len(times) and times[index] - stamp <= PAIR_WINDOW:
            t = times[index]
            pairs[t] = (value, reference[t])
    return [(t, raw, ref) for t, (raw, ref) in pairs.items()
            if raw is not None and ref is not None]


def calibration(pairs):
    n = len(pairs)
    if not n:
        return {"pairs": 0, "echo": False, "qualified": False}
    differences = [round(ref - raw, 2) for _, raw, ref in pairs]
    offset = round(median(differences), 2)
    errors = sorted(round(abs(d - offset), 2) for d in differences)
    p90 = errors[ceil(0.9 * n) - 1]
    exact = differences.count(0)
    values = {raw for _, raw, _ in pairs}
    varied = len(values) >= 3 and round(max(values) - min(values), 2) >= 0.2
    span = pairs[-1][0] - pairs[0][0]
    echo = n >= MIN_PAIRS and span >= 3600 and varied and exact / n >= 0.9
    # Independent heads can agree briefly and drift as the radiator warms up.
    stable = n >= 24 and span >= 12 * 3600 and varied
    return {"pairs": n, "offset": offset, "p90": p90, "exact": exact,
            "paired_at": pairs[-1][0], "last_reference": pairs[-1][2],
            "echo": echo,
            "qualified": (echo or stable) and abs(offset) <= 1 and p90 <= 0.3
                         and round(abs(differences[-1] - offset), 2) <= 0.3}


class Sources:
    def __init__(self):
        self.direct = defaultdict(dict)
        self.broadcasts = defaultdict(dict)
        self.links = defaultdict(set)
        self.foreign = set()
        self.latest = {}

    def record(self, t, src, index, value, verb, controller):
        # A direct sender's payload index is local to that device, not a zone.
        if controller:
            if index >= 12:
                return
            if index not in self.latest or t > self.latest[index][0]:
                self.latest[index] = (t, value, verb)
            elif t == self.latest[index][0] and value != self.latest[index][1]:
                self.latest[index] = (t, None, verb)
            if verb != "I":
                return
            series = self.broadcasts[index]
        else:
            series = self.direct[src]
        series[t] = value if series.get(t, value) == value else None

    def comparisons(self):
        result = defaultdict(list)
        times = {z: sorted(ref) for z, ref in self.broadcasts.items()}
        for src, series in sorted(self.direct.items()):
            if src in self.foreign or (len(series) < MIN_PAIRS and src not in self.links):
                continue
            stats = {zone: calibration(paired(series, ref, times[zone]))
                     for zone, ref in self.broadcasts.items()}
            echoes = {zone for zone, data in stats.items() if data["echo"]}
            links = self.links.get(src, set())
            candidates = links | echoes
            # A conflicting 3150, competing matches or zone 00 rules out fallback.
            if len(candidates) != 1 or 0 in candidates:
                continue
            zone = next(iter(candidates))
            stamp = max(series)
            label = "Knop" if src.startswith("04:") else "RF-voeler"
            code = sha256(src.encode("ascii")).hexdigest()[:6]
            result[zone].append(sample(
                f"{label} {code}", stamp, series[stamp], link="3150" if links else "match",
                broadcasts=len(times.get(zone, ())), **stats.get(zone, calibration([]))))
        return result

    def attach(self, rooms, targets, now):
        comparisons = self.comparisons()
        for key, room in rooms.items():
            zone = int(key, 16)
            at, value, verb = self.latest.get(zone, (None, None, None))
            label = "EvoTouch intern" if zone == 0 else "EvoTouch zone " + key
            room["sensors"] = {
                "primary": sample(label, at, value, verb=verb, internal=zone == 0),
                "target": sample("EvoTouch 2309", *targets.get(zone, (None, None))),
                "rf": comparisons[zone],
            }
            refresh_room(room, now)
