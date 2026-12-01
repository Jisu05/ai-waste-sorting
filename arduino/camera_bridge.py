"""Conservative camera-event mapping for the optional serial control UI."""

import time

ROUTES = {"paper": "P", "recycling": "R", "general": "G"}
MAX_EVENT_AGE_SECONDS = 2.0


def indicator_for_scene(event):
    """Return a display command, or None if the scene has no usable change."""
    if event.get("empty"):
        return "I"
    count = event.get("detected_count", 0)
    regions = event.get("foreground_count", 0)
    if count >= 2 or regions >= 2:
        return "T"
    if str(event.get("status", "")).startswith("ERROR_"):
        return "E"
    if count or regions:
        return "Y"
    return None


def route_for_event(event, now=None):
    """Accept only one complete, stable item and an existing policy command."""
    observed_at = event.get("observed_at")
    if not isinstance(observed_at, (int, float)):
        return None
    age = (time.monotonic() if now is None else now) - observed_at
    if not 0 <= age <= MAX_EVENT_AGE_SECONDS:
        return None
    if event.get("empty") or not event.get("complete"):
        return None
    if event.get("detected_count") != 1 or event.get("foreground_count") != 1:
        return None
    status = event.get("status")
    category = event.get("command")
    if status not in ("READY", "UNSURE"):
        return None
    if status == "UNSURE" and category != "general":
        return None
    return ROUTES.get(category)
