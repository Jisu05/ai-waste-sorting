from dataclasses import dataclass
from typing import Optional

VALID = {"paper", "recycling", "general"}

@dataclass(frozen=True)
class Item:
    label: str
    confidence: float
    destination: Optional[str] = None
    unsupported: bool = False

@dataclass(frozen=True)
class Decision:
    status: str
    category: Optional[str] = None
    reason: str = ""


def assess(items, complete, empty, threshold):
    confirmed = {x.destination for x in items
                 if x.confidence >= threshold and x.destination in VALID}
    if len(confirmed) > 1:
        return Decision("ERROR_MIXED_WASTE", reason="Different confident disposal categories")
    if not complete:
        return Decision("WARNING_DETECTION", reason="Count, visibility or motion unresolved")
    if not items:
        return Decision("EMPTY" if empty else "WARNING_DETECTION")
    if any(x.unsupported for x in items):
        return Decision("ERROR_UNSUPPORTED", reason="Separate collection required")
    uncertain = [x.label for x in items
                 if x.confidence < threshold or x.destination not in VALID]
    if uncertain:
        return Decision("UNSURE", "general", "Uncertain: " + ", ".join(uncertain))
    return Decision("READY", next(iter(confirmed)), "Confirmed rule match")


class Gate:
    """Consecutive complete frames + fresh extra recheck; one event until empty."""
    def __init__(self, config):
        self.config = config
        self.latched = False
        self.last = None
        self.empty_since = None
        self.clear_candidate()

    def clear_candidate(self):
        self.signature = None
        self.since = None
        self.count = 0
        self.awaiting_recheck = False

    def fault(self):
        # A disconnect must not rearm an occupied presentation.
        self.latched = True
        self.empty_since = None
        self.clear_candidate()

    def update(self, decision, signature, now):
        if self.last is not None and (now <= self.last or now-self.last > self.config['max_gap_seconds']):
            self.clear_candidate()
            self.empty_since = None
        self.last = now
        if decision.status == 'EMPTY':
            self.clear_candidate()
            if self.empty_since is None:
                self.empty_since = now
            if now-self.empty_since >= self.config['empty_reset_seconds']:
                self.latched = False
            return decision, None
        self.empty_since = None
        if decision.status not in ('READY', 'UNSURE'):
            self.clear_candidate()
            return decision, None
        if self.latched:
            return Decision('LATCHED', decision.category, 'Clear the entire tray to rearm'), None
        key = (decision.status, decision.category, signature)
        if key != self.signature:
            self.clear_candidate()
            self.signature, self.since = key, now
        self.count += 1
        if self.awaiting_recheck:
            self.latched = True
            return decision, decision.category
        if (self.count >= self.config['stable_frames'] and
                now-self.since >= self.config['stable_seconds']):
            self.awaiting_recheck = True
        return Decision('OBSERVING', decision.category, decision.reason), None


def _iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter)


class Voter:
    """Freeze per-object labels once the tray has been still for `frames` frames.

    Raw detections flicker between classes from frame to frame. While the scene is
    motion-free, detections are grouped across frames by IoU and each object gets the
    label with the highest summed confidence; the result is held until motion resets it.
    Objects seen in fewer than half of the frames are dropped as flicker.
    """
    def __init__(self, frames, iou=0.5):
        self.frames, self.iou = frames, iou
        self.reset()

    def reset(self):
        self.history, self.locked = [], None

    def update(self, detections, motion):
        """detections: list of (box, label, score). Returns (detections, locked)."""
        if motion:
            self.reset()
        if self.locked is not None:
            return self.locked, True
        self.history.append(detections)
        if len(self.history) < self.frames:
            return detections, False
        clusters = []  # each: [anchor_box, {frame indices}, {label: [scores]}, last_box]
        for index, frame in enumerate(self.history):
            for box, label, score in frame:
                best = max(clusters, key=lambda c: _iou(c[0], box), default=None)
                if best is None or _iou(best[0], box) < self.iou:
                    best = [box, set(), {}, box]
                    clusters.append(best)
                best[1].add(index)
                best[2].setdefault(label, []).append(score)
                best[3] = box
        self.locked = []
        for _, seen, scores, box in clusters:
            if len(seen) * 2 < self.frames:
                continue
            label = max(scores, key=lambda k: sum(scores[k]))
            self.locked.append((box, label, sum(scores[label]) / len(scores[label])))
        return self.locked, True


def merge_same_bin(detections, destination_of, iou=0.5):
    """Collapse overlapping detections of one object (YOLO NMS is per class).

    detections: list of (box, label, score), any order. The highest-scoring box of each
    object is kept. Overlapping boxes whose label goes to the same bin raise its score by
    noisy-OR (1 - prod(1 - s)), e.g. metal_can .70 + glass_bottle .20 -> .76; boxes that
    point to another bin are dropped but never add confidence.
    """
    kept = []
    for box, label, score in sorted(detections, key=lambda d: -d[2]):
        for k, (kbox, klabel, kscore, miss) in enumerate(kept):
            if _iou(kbox, box) >= iou:
                if destination_of(label) is not None and destination_of(label) == destination_of(klabel):
                    miss *= 1 - score
                    kept[k] = (kbox, klabel, 1 - miss, miss)
                break
        else:
            kept.append((box, label, score, 1 - score))
    return [(b, l, s) for b, l, s, _ in kept]
