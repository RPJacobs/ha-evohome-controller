"""Language for shared HA views and server-generated labels."""


def text(hass, english, dutch):
    language = getattr(getattr(hass, "config", None), "language", None)
    return dutch if str(language).lower().split("-")[0].split("_")[0] == "nl" else english


def display_status(rt):
    """Static statuses use HA state translations. Keep exception names out of keys."""
    if rt.status.startswith("gepauzeerd: "):
        return text(rt.hass, "Paused", "Gepauzeerd") + rt.status[len("gepauzeerd"):]
    return rt.status
