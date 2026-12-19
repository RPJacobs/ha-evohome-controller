"""Pure passive RAMSES observation. No gateway or HA dependencies."""
from datetime import datetime
from pathlib import Path
from statistics import median
import re

if __package__:
    from .adapters import HCE80, plant_value, record_plant
    from .controller import MAX_AGE, Sample
    from .observations import decode
else:
    from adapters import HCE80, plant_value, record_plant
    from controller import MAX_AGE, Sample
    from observations import decode

WINDOW = 3600


def parse(line, sources):
    if len(line) > 512:
        return None
    parts = line.split()
    if (len(parts) != 10 or parts[2] != "I"
            or not re.fullmatch(r"-?[0-9]{1,3}", parts[1])):
        return None
    stamp, _, _, _, src, dst, peer, code, size, data = parts
    if dst != "--:------" or peer != src or src not in sources:
        return None
    kind = sources[src]
    if size != f"{len(data) // 2:03}" or len(data) > 6:
        return None
    try:
        dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        return dt.timestamp(), kind, plant_value(kind, code, bytes.fromhex(data))
    except (ValueError, IndexError, OverflowError):
        return None


def analyze(lines, devices, now):
    sources = {address: kind for kind, address in devices.items()}
    history = {}
    last_seen = None
    starts = {"floor": [], "relay": []}
    durations = []
    opened = None
    reports = {kind: Sample() for kind in devices}
    for line in lines:
        packet = parse(line, sources)
        if not packet:
            continue
        t, kind, value = packet
        if not 0 <= now - t <= WINDOW + MAX_AGE:
            continue
        record_plant(history, t, kind, value)
    for (t, kind), value in sorted(history.items()):
        prev = reports[kind]
        reports[kind] = Sample(t, value)
        if value is not None:
            last_seen = t
        if kind not in starts:
            continue
        if value is None or prev.value is None or t - prev.at > MAX_AGE:
            if kind == "relay":
                opened = None
            continue
        if prev.value == 0 and value > 0:
            if now - t <= WINDOW:
                starts[kind].append(t)
            if kind == "relay":
                opened = t
        if kind == "relay" and not value and opened is not None:
            if now - t <= WINDOW:
                durations.append(t - opened)
            opened = None

    result = {kind: report.current(now, 0, 100) for kind, report in reports.items()}
    times = starts["floor"]
    result["floor_interval"] = (
        round(median(b - a for a, b in zip(times, times[1:])), 1)
        if len(times) > 1 and result["floor"] is not None else None
    )
    for kind in starts:
        result[kind + "_starts"] = len(starts[kind]) if result[kind] is not None else None
    result["relay_duration"] = (
        round(median(durations), 1) if durations and result["relay"] is not None else None
    )
    result["last_seen"] = last_seen
    result["floor_request_at"] = HCE80.request_at(reports["floor"], now)
    result["relay_report"] = {"at": reports["relay"].at, "value": reports["relay"].value}
    return result


def read_log(directory, devices, now):
    directory = Path(directory)
    active = directory / "packet_log.log"
    archives = sorted(directory.glob("packet_log.log.????-??-??"))

    def records():
        for path in [*archives[-1:], active]:
            try:
                with path.open("rb") as stream:
                    length = stream.seek(0, 2)
                    stream.seek(max(0, length - 524288))
                    if length > 524288:
                        stream.readline()
                    for line in stream:
                        if line.endswith(b"\n"):
                            yield line.decode("ascii", errors="replace")
            except FileNotFoundError:
                if path == active:
                    raise

    lines = list(records())
    return {**analyze(lines, devices, now), **decode(lines, devices, now)}
