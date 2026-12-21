"""A demonstration is an in-memory flipbook with navigation markers.

A saved workflow is a separate, strictly limited list of field roles, normalised
rectangles and navigation commands. It has no executable actions or free text.
"""
from dataclasses import dataclass
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageChops, ImageFilter

NAV = ("Enter", "Tab", "Shift+Tab", "Esc", "Up", "Down", "Left", "Right",
       "Home", "End", "Page Up", "Page Down") + tuple("F%d" % i for i in range(1, 13))
ACTIONS = NAV + ("No key",)
FIELDS = ("Navigation", "Product code", "Quantity", "Unit", "Product search",
          "Customer", "PO reference", "Delivery date", "Check price", "Confirm details", "Other field")
PHASES = ("Before lines", "Each line", "After lines", "Ignore")
FORMAT = "clearterm.workflow.1"
MAX_STEPS, MAX_FRAMES, MAX_BYTES = 300, 2400, 64 * 1024 * 1024
MAX_SECONDS = 600


@dataclass
class Step:
    key: str
    field: str = "Navigation"
    phase: str = "Each line"
    area: tuple | None = None
    # The following indexes are meaningful only while reviewing a demonstration.
    before: int = -1
    after: int = -1
    at: float = 0.


@dataclass
class Frame:
    at: float
    picture: bytes
    changed: tuple | None

    def image(self):
        with Image.open(BytesIO(self.picture)) as im:
            return im.convert("RGB")


def _normalise(box, size):
    return tuple(round(1000 * v / size[i % 2]) for i, v in enumerate(box))


def _blocks(sample):
    # One solid tile per occupied region. Never keep small copies of letters.
    low, high = sample.getextrema()
    if high - low < 4:
        return Image.new("L", sample.size, 0)
    return sample.point(lambda v: 255 if v > low + (high - low) * .10 else 0)


class Clip:
    """Only the recorder writes to a live clip. The viewer gets it after stop."""
    def __init__(self, readable=False):
        self.readable = readable
        self.frames = []
        self.markers = []
        self.size = 0
        self._previous = None
        self._shape = None
        self._breaks = []

    def forget_signature(self):
        self._previous = self._shape = None

    def boundary(self):
        self.forget_signature()
        # Never pair a key with a frame from another focus interval.
        if self._breaks and self._breaks[-1][0] == len(self.markers):
            self._breaks.pop()
        self._breaks.append((len(self.markers), len(self.frames)))

    def full(self):
        return (len(self.frames) >= MAX_FRAMES or len(self.markers) >= MAX_STEPS
                or self.size >= MAX_BYTES)

    def add(self, image, at):
        """Sample a changed image and its approximate change rectangle."""
        if self.full():
            return
        original_size = image.size
        image = image.convert("RGB")
        small = image.convert("L").resize((96, 54), Image.Resampling.BOX)
        if self.readable:
            signature = small
        else:
            # Filled entry boxes remain occupied even as someone types. Keep a
            # second bit for local contrast until the next comparison only.
            # No contrast information goes into the masked replay picture.
            mask = _blocks(small)
            edges = ImageChops.subtract(small, small.filter(ImageFilter.BoxBlur(1)))
            signature = ImageChops.add(mask.point(lambda v: v // 3),
                                       edges.point(lambda v: 170 if v >= 8 else 0))
        area = None
        if self._previous is not None and self._shape == image.size:
            diff = ImageChops.difference(signature, self._previous)
            box = diff.point(lambda v: 255 if v > 2 else 0).getbbox()
            if not box:
                return
            area = _normalise(box, signature.size)
        if self.readable:
            image.thumbnail((1440, 960), Image.Resampling.LANCZOS)
        else:
            # Store one bit per tile in a fixed layout.
            image = mask.convert("1")
        buf = BytesIO()
        image.save(buf, "PNG", compress_level=2)
        data = buf.getvalue()
        if self.size + len(data) > MAX_BYTES:
            self.size = MAX_BYTES
            return
        self._previous, self._shape = signature, original_size
        self.frames.append(Frame(at, data, area))
        self.size += len(data)

    def mark(self, key, at):
        if key in NAV and not self.full():
            self.markers.append((at, key))

    def steps(self):
        """Take the field immediately before a key and the first settled screen after.
        A final unfinished field is available for insertion from the viewer."""
        import bisect
        times = [f.at for f in self.frames]
        result = []
        cuts = self._breaks or [(0, 0)]
        for i, (when, key) in enumerate(self.markers):
            part = bisect.bisect_right(cuts, (i, MAX_FRAMES+1)) - 1
            lo = cuts[part][1] if part >= 0 else 0
            hi = cuts[part+1][1] if part+1 < len(cuts) else len(times)
            if lo >= hi:
                result.append(Step(key, at=when))
                continue
            before = max(lo, bisect.bisect_right(times, when, lo, hi) - 1)
            end = self.markers[i+1][0] if i+1 < len(self.markers) else float("inf")
            after = bisect.bisect_right(times, min(end, when + .65), lo, hi) - 1
            area = self.frames[before].changed if before >= 0 else None
            # A new page is not an individual field.
            if area and (area[3]-area[1] > 160 or area[2]-area[0] > 600):
                area = None
            result.append(Step(key, before=before, after=max(before, after), area=area, at=when))
        return result

    def clear(self):
        self.frames.clear()
        self.markers.clear()
        self._breaks.clear()
        self.forget_signature()
        self.size = 0


def _checked(entry):
    if not isinstance(entry, dict) or set(entry) != {"key", "field", "phase", "area"}:
        raise ValueError("Unexpected workflow fields.")
    if entry["key"] not in ACTIONS or entry["field"] not in FIELDS or entry["phase"] not in PHASES:
        raise ValueError("Unknown workflow action.")
    a = entry["area"]
    if a is not None:
        if (not isinstance(a, (list, tuple)) or len(a) != 4 or
                any(type(v) is not int or not 0 <= v <= 1000 for v in a) or a[2] <= a[0] or a[3] <= a[1]):
            raise ValueError("Invalid field rectangle.")
        a = tuple(a)
    return Step(entry["key"], entry["field"], entry["phase"], a)


def encode(steps):
    # Deliberately construct a new record. Never serialise the recorder, clip,
    # a dataclass __dict__, PO values, window identity or timings.
    entries = []
    for s in steps:
        if s.phase != "Ignore":
            entry = dict(key=s.key, field=s.field, phase=s.phase, area=s.area)
            _checked(entry)
            entries.append(entry)
    if not 1 <= len(entries) <= MAX_STEPS:
        raise ValueError("Keep between 1 and %d steps." % MAX_STEPS)
    return json.dumps({"format": FORMAT, "steps": entries}, indent=2).encode("utf-8")


def save(path, steps):
    data = encode(steps)
    target = Path(path)
    tmp = NamedTemporaryFile(dir=target.parent, delete=False)
    try:
        with tmp:
            tmp.write(data)
        os.replace(tmp.name, target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def load(path):
    with open(path, "rb") as f:
        data = f.read(128*1024+1)
    if len(data) > 128*1024:
        raise ValueError("Workflow too large.")
    obj = json.loads(data.decode("utf-8"))
    if (not isinstance(obj, dict) or set(obj) != {"format", "steps"} or obj["format"] != FORMAT
            or not isinstance(obj["steps"], list) or not 1 <= len(obj["steps"]) <= MAX_STEPS):
        raise ValueError("Choose a ClearTerm 3 workflow.")
    return [_checked(e) for e in obj["steps"]]


def rehearse(steps, items):
    """Expand exactly one reviewed line template. No connection to a terminal."""
    active = [s for s in steps if s.phase != "Ignore"]
    phases = [PHASES.index(s.phase) for s in active]
    if phases != sorted(phases):
        raise ValueError("Keep the steps for each line together, between the before and after steps.")
    line = [s for s in active if s.phase == "Each line"]
    for name in ("Product code", "Quantity"):
        if sum(s.field == name for s in line) != 1:
            raise ValueError("Mark exactly one %s step under Each line. Ignore any repeated example lines." % name)
    if not items or len(active) + (len(items)-1) * len(line) > 5000:
        raise ValueError("Choose at least one item and no more than 5,000 rehearsal steps.")
    plan = []
    def append(group, step, values):
        plan.append((group, step.field, values.get(step.field, "" if step.field == "Navigation" else "Manual"), step.key))
    for s in active:
        if s.phase == PHASES[0]:
            append("Start", s, {})
    for i, (code, qty) in enumerate(items, 1):
        for s in line:
            append(str(i), s, {"Product code": code, "Quantity": qty})
    for s in active:
        if s.phase == PHASES[2]:
            append("Finish", s, {})
    return plan
