"""RF observations, independent of HA. Never infer a valve state from heat demand."""
from datetime import datetime
import re

if __package__:
    from .adapters import HR92, plant_value, record_plant
    from .sources import MAX_AGE, RF_SENSOR, Sources
else:
    from adapters import HR92, plant_value, record_plant
    from sources import MAX_AGE, RF_SENSOR, Sources


def decode(lines, devices, now):
    ctrl = devices["controller"]
    floor = devices["floor"]
    relay = devices["relay"]
    plant = {ctrl: "controller", floor: "floor", relay: "relay"}
    zones, history = {}, {}
    heads = HR92()
    sources = Sources()
    targets, modes = {}, {}
    for line in lines:
        if len(line) > 512:
            continue
        bits = line.split()
        if (len(bits) != 10 or not re.fullmatch(r"-?[0-9]{1,3}", bits[1])
                or bits[2] not in ("I", "RP")):
            continue
        stamp, _, verb, _, src, dst, peer, code, size, payload = bits
        if code not in ("0004", "2349", "2309", "30C9", "3150", "0008", "3EF0"):
            continue
        try:
            dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                continue
            t = dt.timestamp()
            data = bytes.fromhex(payload)
            if t > now or not data or len(data) > 48 or size != f"{len(data):03}":
                continue
        except (ValueError, OverflowError):
            continue
        broadcast = verb == "I" and dst == "--:------" and peer == src
        directed = peer == "--:------" and re.fullmatch(r"[0-9]{2}:[0-9]{6}", dst)
        response = verb == "RP" and directed
        if src == ctrl and (broadcast or directed) and code == "2349" and len(data) in (7,13) and data[0] < 12:
            zone, mode = data[0], data[3]
            setpoint = int.from_bytes(data[1:3], "big", signed=True) / 100
            old = modes.get(zone)
            if old is None or t > old[0]:
                valid = mode <= 4 and 5 <= setpoint <= 35
                modes[zone] = (t, mode if valid else None, setpoint if valid else None)
            elif t == old[0] and (mode, setpoint) != old[1:]:
                modes[zone] = (t, None, None)
        if src == ctrl and code == "0004" and len(data) == 22 and data[0] < 12:
            name = data[2:].split(b"\0")[0].decode("latin1").strip()
            if name and name.isprintable():
                zones[data[0]] = name
        if code in ("2309", "30C9") and len(data) % 3 == 0:
            if src == ctrl:
                if not (broadcast or response):
                    continue
            elif not (code == "30C9" and broadcast and RF_SENSOR.fullmatch(src) and len(data) == 3):
                continue
            for i in range(0, len(data), 3):
                index = data[i]
                val = int.from_bytes(data[i+1:i+3], "big", signed=True) / 100
                if code == "30C9":
                    sources.record(t, src, index, val if -30 <= val <= 60 else None,
                                   verb, src == ctrl)
                elif index < 12:
                    value = val if 5 <= val <= 35 else None
                    if index not in targets or t > targets[index][0]:
                        targets[index] = (t, value)
                    elif t == targets[index][0] and targets[index][1] != value:
                        targets[index] = (t, None)
        if verb != "I":
            continue
        if code == "3150":
            heads.observe(src, dst, peer, ctrl, t, data)
        if now - t > 4800 or src != peer or dst != "--:------":
            continue
        if src not in plant or code not in ("0008", "3EF0"):
            continue
        try:
            value = plant_value(plant[src], code, data)
        except ValueError:
            continue
        record_plant(history, t, plant[src], value)
    changes, requests = [], {}
    old = None
    # Sorting by kind puts both demand reports before relay feedback at equal times.
    for (t, kind), value in sorted(history.items()):
        if kind != "relay":
            requests[kind] = (t, value)
            continue
        if (value is not None and old and t - old[0] <= MAX_AGE
                and old[1] != value and now - t <= 3600):
            matches = [label for key, label in (("controller", "EvoTouch"), ("floor", "HCE80"))
                       if key in requests and t - requests[key][0] <= 2
                       and requests[key][1] is not None and bool(requests[key][1]) == bool(value)]
            changes.append({"time": int(t), "on": bool(value), "matches": matches})
        old = (t, value) if value is not None else None
    sources.links, sources.foreign = heads.links, heads.foreign
    rooms = {}
    for i in sorted(set(zones) | set(sources.latest) | set(targets) | set(modes)
                    | {h[0] for h in heads.latest.values()}):
        rooms[f"{i:02X}"] = {"name":zones.get(i, f"Zone {i+1}"), **heads.room(i, now),
                              "mode":modes[i][1] if i in modes and now-modes[i][0] <= 3600 else None,
                              "mode_at":modes[i][0] if i in modes else None,
                              "mode_target":modes[i][2] if i in modes else None}
    sources.attach(rooms, targets, now)
    return {"rooms":rooms, "changes":changes[-40:]}
