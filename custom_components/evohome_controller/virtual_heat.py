"""Bridge from passive room snapshots and local plans to the independent core."""
if __package__:
    from .controller import MAX_AGE, Sample, ZoneInput, recent
    from .simulation import LocalSimulation
else:
    from controller import MAX_AGE, Sample, ZoneInput, recent
    from simulation import LocalSimulation


def sample(point):
    return Sample(point.get("at"), point.get("value"))


def automatic_rf(room, now):
    """Only consistent RF reports can release automated scheduling."""
    target = sample(room.get("sensors", {}).get("target", {})).current(now, 5, 35)
    return (room.get("mode") == 0 and recent(room.get("mode_at"), now, MAX_AGE)
            and target is not None and room.get("mode_target") == target)


def active_override(room, now, manual_until):
    """An active schedule yields to reported overrides. None permits its week target."""
    at = room.get("mode_at")
    if not recent(at, now, MAX_AGE):
        return Sample()
    if automatic_rf(room, now) and at > manual_until:
        return None
    target = sample(room.get("sensors", {}).get("target", {}))
    if (room.get("mode") in (1, 2, 3, 4) and target.current(now, 5, 35) is not None
            and room.get("mode_target") == target.value):
        return Sample(min(at, target.at), target.value)
    return Sample()


class VirtualHeating:
    def __init__(self):
        self.local = LocalSimulation()

    @property
    def begin(self):
        return self.local.core.begin

    def stop(self):
        self.local.stop()

    def step(self, now, rooms, floor_at, *, plan_targets=None, overrides=None, relay_report=None):
        zones, heads = {}, {}
        sources = {}
        for key, room in rooms.items():
            sensors = room.get("sensors", {})
            # Only the primary measurement is authorised. Never consume shadow or HA.
            temperature = sample(sensors.get("primary", {}))
            if overrides and key in overrides:
                target = overrides[key]
                sources[key] = "override" if target.value is not None else "unknown"
            elif plan_targets and key in plan_targets:
                target = Sample(now, plan_targets[key])
                sources[key] = "week"
            else:
                target = sample(sensors.get("target", {}))
                sources[key] = "rf"
            zones[key] = ZoneInput(temperature, target, room.get("head_request_at"))
            heads[key] = room.get("head_seen_at")
        result = self.local.step(now, zones, floor_at, heads=heads,
                                 relay=sample(relay_report or {}))
        for key, zone in result["zones"].items():
            zone["target_source"] = sources[key]
        return result
