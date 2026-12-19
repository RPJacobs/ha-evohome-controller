"""Local schedule and conservative demand model. All decisions are pure functions."""
import math
import re
from datetime import datetime, timedelta, timezone

WEEK = 7 * 1440
DISPATCH_WINDOW = 90


def temperature(value):
    if type(value) not in (int, float) or not 5 <= value <= 25 or value * 2 % 1:
        raise ValueError("Kies 5 tot 25 °C in stappen van 0,5.")
    return float(value)


def validate(points):
    if not isinstance(points, list) or not 1 <= len(points) <= 56:
        raise ValueError("Gebruik 1 tot 56 schakelmomenten per week.")
    seen = set()
    clean = []
    for p in points:
        if not isinstance(p, dict) or type(p.get("day")) is not int or p["day"] not in range(7):
            raise ValueError("Ongeldige dag.")
        when = p.get("time")
        if not isinstance(when, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", when):
            raise ValueError("Ongeldige tijd.")
        slot = p["day"] * 1440 + int(when[:2])*60 + int(when[3:])
        if slot in seen:
            raise ValueError("Dubbel schakelmoment.")
        seen.add(slot)
        clean.append({"day":p["day"], "time":when, "target":temperature(p.get("target"))})
    slots = sorted(seen)
    if any(b-a < 10 for a,b in zip(slots,slots[1:]+[slots[0]+WEEK])):
        raise ValueError("Houd minstens 10 minuten tussen twee momenten.")
    return sorted(clean, key=lambda p: (p["day"], p["time"]))


def evaluate(points, now):
    if not points:
        return None
    events = []
    for p in points:
        # A weekly point can skip an entire week at the spring clock change.
        for week in (-2,-1,0,1,2):
            date = now.date() + timedelta(days=p["day"]-now.weekday()+week*7)
            local = datetime.combine(date, datetime.strptime(p["time"], "%H:%M").time(), tzinfo=now.tzinfo)
            stamp = local.timestamp()
            if datetime.fromtimestamp(stamp, now.tzinfo) != local:
                continue
            events.append((stamp,p["target"]))
    current = max((x for x in events if x[0] <= now.timestamp()), default=None)
    upcoming = min((x for x in events if x[0] > now.timestamp()), default=None)
    if not current or not upcoming:
        return None
    return {"start":int(current[0]), "target":current[1], "next":int(upcoming[0]),
            "next_target":upcoming[1]}


def decision(room, plan, now):
    event = evaluate(plan.get("points", []), now)
    target = event["target"] if event else room.get("target")
    measured = room.get("temp")
    gap = None if measured is None or target is None else round(target-measured, 2)
    result = {"event":event, "gap":gap, "calls":None if gap is None else gap >= 0.3}
    if not event or not plan.get("active"):
        return result
    elapsed = now.timestamp()-event["start"]
    if (0 <= elapsed < DISPATCH_WINDOW and plan.get("since",0) < event["start"]
            and event["start"] > plan.get("sent",0)):
        result["due"] = event["start"]
    return result


def duration(event, now):
    # Bound an override to the next switch or 24 hours, whichever comes first.
    return min(1440, math.floor((event["next"]-now.timestamp()) / 60))
