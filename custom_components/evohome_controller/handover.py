"""Confirmed controller modes, independent of the local schedule."""
from datetime import datetime
from zoneinfo import ZoneInfo

QUIET = 420
CONFIRMED_TTL = 2*QUIET+60


def cutoff(settings, now):
    """Only retire packets through an observed timestamp at a completed takeover."""
    at = settings.get("touch_cutoff", 0)
    since = settings.get("local_since", 0)
    if type(at) in (float, int) and type(since) in (float, int) and 0 < at <= since <= now:
        return at
    return 0


def confirmed(state, now):
    until = state.get("until")
    value = state.get("value")
    return (state.get("mode") in (0, 1, 2, 3, 4)
            and 0 <= now-state["at"] <= CONFIRMED_TTL
            and (until is None or now < until)
            and value is not None and 5 <= value <= 22 and value*2 % 1 == 0)


def expiry(data, at, timezone):
    mode = data[3]
    duration = data[4:7]
    if mode == 3 and len(data) == 7 and duration != b"\xff"*3:
        return at + int.from_bytes(duration, "big")*60
    if duration != b"\xff"*3:
        return 0
    if mode in (0, 1, 2) and len(data) == 7:
        return None
    if mode == 4 and len(data) == 13:
        minute, hour, day, month, hi, lo = data[7:]
        try:
            return datetime(hi*256+lo, month, day, hour & 31, minute,
                            tzinfo=ZoneInfo(timezone)).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return 0


def reconcile(previous, packets, now, timezone, floor):
    """Replay overlapping log segments once, including intermediate changes."""
    state = previous.copy()
    for at, verb, value, data in sorted(packets):
        if at <= max(floor, state.get("at", 0)) or at > now:
            continue
        if "expected" in state and at-state["at"] < 30:
            expected = state["expected"]
            if not data or (data[3] != 0 if expected is None else value != expected):
                continue
        if not data:  # 2309 cannot establish a mode
            if value != state.get("value") or not state:
                state = dict(at=at, value=value)
            continue
        # A delayed read response cannot contradict a newer setpoint broadcast.
        if verb == "RP" and "value" in state and value != state["value"]:
            state = dict(at=at, value=state["value"])
            continue
        until = expiry(data, at, timezone)
        state = dict(at=at, value=value)
        if until is None or until > at:
            state.update(mode=data[3], until=until)
    return state


def transfer(states, now, windows):
    manual = {}
    for z, state in states.items():
        value = state.get("value")
        if (confirmed(state, now) and state["mode"] != 0
                and not windows[z]["opened"]):
            manual[z] = dict(zone=z, at=now, target=value, origin="evotouch")
    return manual
