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


class LevelController:
    """Bring flap 1 back to level from the camera's tray-edge offset (dy, pixels).

    Each correction is one existing firmware nudge ('+' or '-', about 1.8 degrees). Which
    nudge moves the edge which way is learned from the first nudge. When the edge is within
    tolerance the current position becomes flap 1's zero ('Z'). At most `max_nudges`
    corrections, then it gives up until reset() (after the next sort or re-enabling).
    """

    def __init__(self, tolerance_px=8.0, max_nudges=20, settle_seconds=0.8, samples=2):
        self.tolerance_px = tolerance_px
        self.max_nudges = max_nudges
        self.settle_seconds = settle_seconds
        self.samples = samples  # median of this many fresh readings per decision
        self.sign = None  # edge change (sign) per '+' nudge
        self.step_px = None  # edge change size per nudge
        self.reset()

    def reset(self):
        self.pending = None
        self.nudges = 0
        self.gave_up = False
        self.done_at = float("-inf")
        self.readings = []
        self.last_command = None  # last nudge sent while the direction was already known

    def motion_done(self, now):
        self.done_at = now
        self.readings = []

    def tolerance(self):
        # A nudge bigger than twice the tolerance could step over the target forever.
        # Coarse and fixed: rough level is enough, and a slipping stepper's odd nudge sizes
        # must not change what counts as level.
        return self.tolerance_px

    def decide(self, dy, flap1_steps, observed_at):
        """Return '+', '-', 'Z' or None for one fresh level measurement."""
        if self.gave_up or observed_at < self.done_at + self.settle_seconds:
            return None
        # A bumped desk or a passing hand gives single bad readings: decide on a median.
        self.readings.append(dy)
        if len(self.readings) < self.samples:
            return None
        dy = sorted(self.readings)[len(self.readings) // 2]
        self.readings = []
        if self.pending is not None:
            command, before = self.pending
            change = dy - before
            if abs(change) >= 0.3:
                self.sign = (1 if change > 0 else -1) * (1 if command == "+" else -1)
                self.step_px = abs(change)
            self.pending = None
        if abs(dy) <= self.tolerance():
            self.nudges = 0
            return "Z" if flap1_steps != 0 else None
        if self.nudges >= self.max_nudges:
            self.gave_up = True
            return None
        if self.sign is None:
            command = "+"
        else:
            command = "+" if -dy * self.sign > 0 else "-"
            if self.last_command is not None and command != self.last_command:
                # Overshot zero: a nudge is coarser than wanted, so stop here instead of hunting.
                self.nudges = 0
                self.last_command = None
                return "Z" if flap1_steps != 0 else None
            self.last_command = command
        self.pending = (command, dy)
        self.nudges += 1
        return command
