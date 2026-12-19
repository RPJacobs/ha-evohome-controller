"""Pure snapshot helper without site-specific Recorder collection."""
from collections.abc import Mapping
import math

def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def snapshot(panel, at):
    rooms = panel["rooms"]
    if not rooms or panel.get("outage"):
        raise ValueError("Geen kamerwaarnemingen")
    zones = {}
    row = {"at": at, "zones": zones}
    for key in rooms:
        zone = zones[key] = {}
        room = rooms.get(key, {})
        sensors = room.get("sensors", {})
        points = {"evo": sensors.get("primary"), "target": sensors.get("target")}
        if key != "00":
            candidates = [p for p in sensors.get("rf", []) if p.get("qualified")]
            if len(candidates) == 1:
                points["local"] = candidates[0]
        for field, point in points.items():
            if isinstance(point, Mapping):
                stamp, value = point.get("at"), point.get("value")
                if number(stamp) and 0 < stamp <= at and number(value):
                    zone[field] = [stamp, value]
        head = room.get("head_request_at")
        if number(head) and 0 < head <= at:
            zone["head_at"] = head
    floor = panel.get("floor_request_at")
    if number(floor) and 0 < floor <= at:
        row["floor_at"] = floor
    return row
