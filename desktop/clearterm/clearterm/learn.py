"""Learning a terminal font ClearTerm doesn't have.

Some terminals use an old screen font that isn't on the computer at all (wIntegrate's own IBSfont,
on the work screens), so there is nothing to compare the letters with. ClearTerm learns it instead:

1. Windows' own text reader (Windows.Media.Ocr, part of Windows 10 and 11; it works offline and
   nothing leaves the computer) reads the screen once, word by word, with where each word is.
2. Each word is laid over the character cells. Only a word that covers exactly as many cells as it
   has letters is used, so every letter lands in one cell.
3. Cells that look the same are grouped (a screen font draws the same letter the same way every
   time). Each group keeps a tally of the letters Windows said it was.
4. A group is only trusted once Windows has said the same letter for it at least twice, and nearly
   always (three times and almost every time for look-alikes such as 0 and O, 1 and l, 5 and S).
   Until then its cells are "unsure" and show their original pixels: nothing is guessed. Lines
   (box edges, underscores) are known from their shape.
5. What it has learned is kept (pictures of letters and their tallies, never any screen text) in
   ClearTerm's folder, so it is learned once and keeps getting better.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter

import numpy as np

from .grid import INK

UNKNOWN = "\x00"     # a group Windows hasn't named surely yet
JOIN = 0.004         # a cell this close to a group's picture (at its best nudge) belongs to it
MIN_VOTES, AGREE = 2, 0.8
TWINS = set("0OoDQ1Il|i!S5sB8Z2z")
TWIN_VOTES, TWIN_AGREE = 3, 0.9
# what a terminal can show: a word Windows reads with anything else in it (an accented letter, say)
# was misread, and teaches nothing
SHOWN = set(chr(c) for c in range(33, 127)) | set("£€¬")
MAX_GROUPS = 900
SHIFTS = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
CENTRE = SHIFTS.index((0, 0))


def _weights(h, w):
    from .ocr import _weights as wts
    return wts(h, w)


def shape_char(pic):
    """A line piece, an underscore or a hyphen, known from its shape alone (a picture of a cell,
    0-1), or None. Windows' reader doesn't name these, and they need no naming."""
    on = pic > 0.45
    h, w = on.shape
    if not on.any():
        return None
    rows = np.nonzero(on.any(axis=1))[0]
    cols = np.nonzero(on.any(axis=0))[0]
    full_rows = np.nonzero(on.mean(axis=1) >= 0.95)[0]
    full_cols = np.nonzero(on.mean(axis=0) >= 0.95)[0]
    # an underscore (or an underlined space): a line right across, at the very bottom, nothing else
    if full_rows.size and rows[0] >= h - max(2, int(round(0.12 * h))) and rows[-1] - rows[0] + 1 <= max(2, 0.12 * h):
        return "_"
    thin_h = rows[-1] - rows[0] + 1 <= max(2, 0.12 * h)
    thin_w = cols[-1] - cols[0] + 1 <= max(2, 0.25 * w)
    mid_y = 0.3 * h <= (rows[0] + rows[-1]) / 2 <= 0.7 * h
    mid_x = 0.3 * w <= (cols[0] + cols[-1]) / 2 <= 0.7 * w
    if thin_h and full_rows.size and mid_y:
        return "─"
    if thin_w and full_cols.size and mid_x:
        return "│"
    # corners and joins: a thin horizontal arm and a thin vertical arm meeting in the middle
    hr = [r for r in range(h) if on[r].mean() >= 0.45 and 0.3 * h <= r <= 0.7 * h]
    vc = [c for c in range(w) if on[:, c].mean() >= 0.45 and 0.25 * w <= c <= 0.75 * w]
    if hr and vc and max(hr) - min(hr) < max(3, 0.15 * h) and max(vc) - min(vc) < max(3, 0.3 * w):
        y0, y1, x0, x1 = min(hr), max(hr) + 1, min(vc), max(vc) + 1
        rest = on.copy()
        rest[y0:y1, :] = False
        rest[:, x0:x1] = False
        if rest.sum() <= 1:
            left = on[y0:y1, :x0].any()
            right = on[y0:y1, x1:].any()
            up = on[:y0, x0:x1].any()
            down = on[y1:, x0:x1].any()
            # the arms must reach the cell's edges, or it's a letter (+ or T)
            left = left and on[y0:y1, 0].any()
            right = right and on[y0:y1, w - 1].any()
            up = up and on[0, x0:x1].any()
            down = down and on[h - 1, x0:x1].any()
            key = (left, right, up, down)
            return {(False, True, False, True): "┌", (True, False, False, True): "┐",
                    (False, True, True, False): "└", (True, False, True, False): "┘",
                    (False, True, True, True): "├", (True, False, True, True): "┤",
                    (True, True, False, True): "┬", (True, True, True, False): "┴",
                    (True, True, True, True): "┼"}.get(key)
    return None


CAPS = set("ABDEFHKLMNPRT")     # capitals no lower case letter looks like
SMALL_LIKE = {"c": "C", "o": "O", "s": "S", "v": "V", "w": "W", "x": "X", "z": "Z", "u": "U"}
TALL_LIKE = {v: k for k, v in SMALL_LIKE.items()}
TALL_LIKE["0"] = "o"


def _stroke(pic):
    """The average width of a stroke (how long the runs of ink across are): bold letters' are wider."""
    on = pic > 0.45
    d = np.diff(np.pad(on.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    runs = (np.nonzero(d == -1)[1] - np.nonzero(d == 1)[1])
    return float(np.median(runs)) if runs.size else 0.0


def _height(pic):
    rows = np.nonzero((pic > 0.45).any(axis=1))[0]
    return (int(rows[-1] - rows[0] + 1), int(rows[-1])) if rows.size else (0, 0)


def _rows(pic):
    """Each row's number of strokes, where its ink starts and ends, and where each stroke starts
    and ends: the same for a letter drawn a pixel wider or narrower (a font stretched to a window
    draws a letter slightly differently in odd and even columns), different for different letters."""
    on = pic > 0.45
    out = []
    for r in on:
        d = np.diff(np.concatenate(([0], r.astype(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1
        runs = tuple(zip(starts.tolist(), ends.tolist()))
        out.append((len(runs), runs[0][0] if runs else -9, runs[-1][1] if runs else -9, runs))
    return out


def alike(ra, rb):
    """Same strokes in every row, each stroke's ends within a pixel, moved the same way wherever
    they are in the same place (a stretched column moves every stroke edge in it alike, while a u
    and an n, say, differ by a pixel here and there), and the whole a pixel up or down."""
    def same(a, b):
        moved = {}
        for x, y in zip(a, b):
            if x[0] != y[0]:
                return False
            for k, ((s0, e0), (s1, e1)) in enumerate(zip(x[3], y[3])):
                for side, p, q in ((0, s0, s1), (1, e0, e1)):
                    if abs(p - q) > 1 or moved.setdefault((side, p), q - p) != q - p:
                        return False
        return True
    empty = (0, -9, -9, ())
    return (same(ra, rb) or same(ra[1:] + [empty], rb) or same([empty] + ra[:-1], rb))


def _verdict(c):
    if not c:
        return UNKNOWN
    ch, n = c.most_common(1)[0]
    total = sum(c.values())
    need, agree = (TWIN_VOTES, TWIN_AGREE) if ch in TWINS else (MIN_VOTES, AGREE)
    return ch if n >= need and n / total >= agree else UNKNOWN


def _waist(pic):
    """Pinched in the middle like an 8: a row in the middle of the letter with one stroke that
    doesn't reach either side (a 0 with a dot or bar in it reaches both sides, or has gaps)."""
    on = pic > 0.45
    ys = np.nonzero(on.any(axis=1))[0]
    xs = np.nonzero(on.any(axis=0))[0]
    if ys.size < 5 or xs.size < 3:
        return False
    h = ys[-1] - ys[0] + 1
    for y in range(ys[0] + int(0.3 * h), ys[0] + int(np.ceil(0.7 * h))):
        row = on[y]
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        if (d == 1).sum() == 1:
            a = np.nonzero(row)[0]
            if a[0] > xs[0] and a[-1] < xs[-1]:
                return True
    return False


def _bar(pic, cap_h, base):
    """A plain upright bar taller than the capitals that goes below the line: |."""
    on = pic > 0.45
    ys = np.nonzero(on.any(axis=1))[0]
    if ys.size == 0 or ys[-1] <= base + 1 or ys.size < 1.1 * cap_h:
        return False
    lefts, rights = [], []
    for y in range(ys[0], ys[-1] + 1):
        row = on[y]
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        if (d == 1).sum() != 1:
            return False
        a = np.nonzero(row)[0]
        lefts.append(a[0])
        rights.append(a[-1])
    return max(lefts) - min(lefts) <= 1 and max(rights) - min(rights) <= 1 and max(r - l for l, r in zip(lefts, rights)) <= 0.3 * pic.shape[1]


def checked_labels(pics, votes, fixed):
    """What Windows said each group is, put together and checked:
    - groups that are the same letter drawn a pixel wider or narrower share their tallies
    - a letter whose small and capital forms look alike (o O, s S, w W, 0 o) is taken back if it's
      the wrong height for what it was called (capitals are as tall as E or H)
    - two different looking groups of the same weight called the same letter: a screen font draws
      a letter one way (in plain and in bold), so one of them was misread, and it can't be told
      which. Both are left unsure."""
    n = len(pics)
    rows = [_rows(p) for p in pics]
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    buckets = {}
    for i in range(n):
        if not fixed[i]:
            counts = [r[0] for r in rows[i]]
            while counts and counts[0] == 0:
                counts.pop(0)
            while counts and counts[-1] == 0:
                counts.pop()
            buckets.setdefault(tuple(counts), []).append(i)
    for idx in buckets.values():
        for k, a in enumerate(idx):
            for b in idx[k + 1:]:
                if find(a) != find(b) and alike(rows[a], rows[b]):
                    parent[find(a)] = find(b)
    pooled = {}
    for i in range(n):
        if not fixed[i]:
            pooled.setdefault(find(i), Counter()).update(votes[i])
    out = [fixed[i] if fixed[i] else _verdict(pooled[find(i)]) for i in range(n)]
    # the capitals' height
    caps = [_height(pics[i])[0] for i, ch in enumerate(out) if ch in CAPS]
    cap_h = float(np.median(caps)) if len(caps) >= 3 else None
    for i, ch in enumerate(out):
        if ch == UNKNOWN or fixed[i]:
            continue
        if ch in SMALL_LIKE or ch in TALL_LIKE:
            if cap_h is None:
                out[i] = UNKNOWN
                continue
            tall = _height(pics[i])[0] >= 0.88 * cap_h
            if (ch in SMALL_LIKE and tall) or (ch in TALL_LIKE and not tall):
                out[i] = UNKNOWN
    # letters a shape says can't be right
    bottoms = [_height(pics[i])[1] for i, ch in enumerate(out) if ch in CAPS]
    base = float(np.median(bottoms)) if len(bottoms) >= 3 else None
    for i, ch in enumerate(out):
        if fixed[i]:
            continue
        if ch == "8" and not _waist(pics[i]):
            out[i] = UNKNOWN            # an 8 is pinched in the middle (a dotted 0 isn't)
        elif ch in "0O" and _waist(pics[i]):
            out[i] = UNKNOWN
        elif ch in "Il1i!" and base is not None and _height(pics[i])[1] > base + 1:
            out[i] = UNKNOWN            # these sit on the line; | goes below it
        if base is not None and cap_h is not None and out[i] in (UNKNOWN, "I", "l", "1") and _bar(pics[i], cap_h, base):
            out[i] = "|"
    # different letters called the same: groups of the same weight with different numbers of
    # strokes in their rows (0 and 6, say) can't be one letter
    def counts(i):
        c = [r[0] for r in rows[i]]
        while c and c[0] == 0:
            c.pop(0)
        while c and c[-1] == 0:
            c.pop()
        return tuple(c)
    by = {}
    for i, ch in enumerate(out):
        if ch != UNKNOWN and not fixed[i]:
            by.setdefault(ch, {}).setdefault(find(i), []).append(i)
    for ch, classes in by.items():
        if len(classes) < 2:
            continue
        keys = list(classes)
        # weight: how much ink (bold letters have half as much again as plain ones)
        info = {k: (float((pics[classes[k][0]] > 0.45).sum()), counts(classes[k][0])) for k in keys}
        bad = set()
        for x in range(len(keys)):
            for y in range(x + 1, len(keys)):
                (sa, ca), (sb, cb) = info[keys[x]], info[keys[y]]
                if max(sa, sb) <= 1.3 * max(1.0, min(sa, sb)) and ca != cb:
                    bad.update((keys[x], keys[y]))
        for k in bad:
            for i in classes[k]:
                out[i] = UNKNOWN
    return out


class LearnedSet:
    """The learned groups of one cell size, in the shape the reader compares cells with (like a
    FrameSet): every group's picture nudged a pixel each way."""

    def __init__(self, name, pics, labels, H, W):
        self.name, self.source, self.size, self.smooth = name, None, 0, False
        self.chars = list(labels)
        self.twins = {}
        sw = np.sqrt(_weights(H, W))
        vecs = []
        for pic in pics:
            img = np.pad(pic, 1)
            for dx, dy in SHIFTS:
                vecs.append(img[1 - dy:1 - dy + H, 1 - dx:1 - dx + W].reshape(-1) * sw)
        self.vecs = np.stack(vecs).astype(np.float32) if vecs else np.zeros((0, H * W), np.float32)
        self.t2 = (self.vecs ** 2).sum(axis=1)
        self.wsum = float(_weights(H, W).sum())
        self._apart = None

    @property
    def apart(self):
        if self._apart is None:
            n, k = len(self.chars), len(SHIFTS)
            out = np.empty((n, k, n), dtype=np.float32)
            for a0 in range(0, n, 32):
                a1 = min(n, a0 + 32)
                A = self.vecs[a0 * k:a1 * k]
                d = (self.t2[a0 * k:a1 * k, None] + self.t2[None, :] - 2 * A @ self.vecs.T) / self.wsum
                out[a0:a1] = d.reshape(a1 - a0, k, n, k).min(axis=3)
            self._apart = np.maximum(out, 0)
        return self._apart

    def distances(self, P, p2, nudges=False):
        if not self.chars:
            best = np.full((len(P), 0), 1.0, np.float32)
            return (best, best.astype(int)) if nudges else best
        d = (p2[:, None] + self.t2[None, :] - 2 * P @ self.vecs.T) / self.wsum
        d = d.reshape(len(P), len(self.chars), len(SHIFTS))
        best = np.maximum(d.min(axis=2), 0)
        return (best, d.argmin(axis=2)) if nudges else best


class LearnedFont:
    """Everything learned for one cell size."""

    def __init__(self, H, W):
        self.H, self.W = H, W
        self.pics = []        # each group's picture (H x W, 0-1)
        self.votes = []       # Counter of what Windows said it was
        self.fixed = []       # a shape everyone knows (a line), or ""
        self.seen = []
        self.voted = set()    # (group, row, col, letter) already counted, so a screen read twice counts once
        self._set = None
        self._labels = None
        self.changed = False
        self.cap_top = None   # where capitals start in the cells the pictures were taken from
        self.cap_h = None
        self.left = None
        self.cap_src = False  # True: worked out from a screen with underlines (exact)

    def shift(self, dy):
        """Move every picture down dy pixels (up if negative)."""
        for i, pic in enumerate(self.pics):
            out = np.zeros_like(pic)
            if dy > 0:
                out[dy:] = pic[:-dy]
            else:
                out[:dy] = pic[-dy:]
            self.pics[i] = out
        self._set, self._labels, self.changed = None, None, True

    def raw_label(self, i):
        if self.fixed[i]:
            return self.fixed[i]
        c = self.votes[i]
        if not c:
            return UNKNOWN
        ch, n = c.most_common(1)[0]
        total = sum(c.values())
        need, agree = (TWIN_VOTES, TWIN_AGREE) if ch in TWINS else (MIN_VOTES, AGREE)
        return ch if n >= need and n / total >= agree else UNKNOWN

    def labels(self):
        if self._labels is None:
            self._labels = checked_labels(self.pics, self.votes, self.fixed)
        return self._labels

    def label(self, i):
        return self.labels()[i]

    def known(self):
        return sum(1 for ch in self.labels() if ch != UNKNOWN)

    def frameset(self):
        if self._set is None:
            self._set = LearnedSet("learned font %dx%d" % (self.W, self.H), self.pics, self.labels(), self.H, self.W)
        return self._set

    def add(self, pic):
        if len(self.pics) >= MAX_GROUPS:
            # forget the least seen group nobody has named
            drop = min((i for i in range(len(self.pics)) if self.label(i) == UNKNOWN),
                       key=lambda i: self.seen[i], default=None)
            if drop is None:
                return None
            for lst in (self.pics, self.votes, self.fixed, self.seen):
                del lst[drop]
            self._labels = None
            self.voted = {v for v in self.voted if v[0] != drop}
            self.voted = {(g - (g > drop), r, c, ch) for g, r, c, ch in self.voted}
        self._labels = None
        self.pics.append(pic.astype(np.float32))
        self.votes.append(Counter())
        self.fixed.append(shape_char(pic) or "")
        self.seen.append(0)
        self._set = None
        self.changed = True
        return len(self.pics) - 1

    def groups(self, pics, P, p2):
        """Which group each cell belongs to (new groups are made for cells like nothing seen)."""
        out = [None] * len(pics)
        if self.pics:
            fs = self.frameset()
            D = np.concatenate([fs.distances(P[i:i + 256], p2[i:i + 256]) for i in range(0, len(P), 256)])
            best = D.argmin(axis=1)
            for i in range(len(pics)):
                if D[i, best[i]] <= JOIN:
                    out[i] = int(best[i])
        start = len(self.pics)
        for i, pic in enumerate(pics):
            if out[i] is not None:
                continue
            # like one made a moment ago?
            if len(self.pics) > start:
                new = LearnedSet("", self.pics[start:], [""] * (len(self.pics) - start), self.H, self.W)
                d = new.distances(P[i:i + 1], p2[i:i + 1])[0]
                j = int(d.argmin())
                if d[j] <= JOIN:
                    out[i] = start + j
                    continue
            out[i] = self.add(pic)
            if out[i] is None:
                continue
        for g in out:
            if g is not None:
                self.seen[g] += 1
        return out

    def vote(self, group, row, col, ch):
        key = (group, row, col, ch)
        if key in self.voted:
            return False
        self.voted.add(key)
        self.votes[group][ch] += 1
        self._set = None      # (its tally is shared with groups that are the same letter)
        self._labels = None
        self.changed = True
        return True

    # -- keeping it ------------------------------------------------------------------------
    def save(self, path):
        tmp = path + ".tmp"
        pics = np.stack(self.pics) if self.pics else np.zeros((0, self.H, self.W))
        meta = {"groups": [{"v": dict(v), "f": f} for v, f in zip(self.votes, self.fixed)],
                "cap_top": self.cap_top, "cap_h": self.cap_h, "left": self.left, "cap_src": self.cap_src}
        with open(tmp, "wb") as f:
            np.savez_compressed(f, pics=(pics * 255).round().astype(np.uint8), meta=np.array(json.dumps(meta)))
        os.replace(tmp, path)
        self.changed = False

    @classmethod
    def load(cls, path, H, W):
        font = cls(H, W)
        with np.load(path, allow_pickle=False) as z:
            pics = z["pics"].astype(np.float32) / 255.0
            meta = json.loads(str(z["meta"]))
        groups = meta.get("groups", []) if isinstance(meta, dict) else []
        if pics.shape[1:] != (H, W) or len(groups) != len(pics):
            return font
        font.cap_top, font.left, font.cap_src = meta.get("cap_top"), meta.get("left"), bool(meta.get("cap_src"))
        font.cap_h = meta.get("cap_h")
        for pic, m in zip(pics, groups):
            font.pics.append(pic)
            font.votes.append(Counter(m["v"]))
            font.fixed.append(m.get("f", ""))
            font.seen.append(1)
        return font


class Learner:
    def __init__(self, labeller=None, folder=None):
        self.labeller = labeller
        self.folder = folder
        self.fonts = {}
        self.last_read = 0.0
        self.last_save = 0.0
        self.read_screens = set()
        self.min_gap = 1.5    # seconds between reads by Windows' reader

    def font(self, H, W):
        f = self.fonts.get((H, W))
        if f is None:
            path = self._path(H, W)
            if path and os.path.exists(path):
                try:
                    f = LearnedFont.load(path, H, W)
                except Exception:
                    f = None
            f = self.fonts[(H, W)] = f or LearnedFont(H, W)
        return f

    def _path(self, H, W):
        return os.path.join(self.folder, "learned-font-%dx%d.npz" % (W, H)) if self.folder else None

    def save(self, force=False):
        if not self.folder:
            return
        if not force and time.monotonic() - self.last_save < 10:
            return
        os.makedirs(self.folder, exist_ok=True)
        for (H, W), f in self.fonts.items():
            if f.changed:
                try:
                    f.save(self._path(H, W))
                except OSError:
                    pass
        self.last_save = time.monotonic()

    def may_read(self, key):
        """Windows' reader is asked about a screen once, and not too often."""
        if self.labeller is None or key in self.read_screens:
            return False
        return time.monotonic() - self.last_read >= self.min_gap

    def words(self, ink, cw, ch, key=None):
        """[(text, x, y, w, h)] in screen pixels, from Windows' reader (or Tesseract in the tests)."""
        if self.labeller is None:
            return []
        self.last_read = time.monotonic()
        if key is not None:
            self.read_screens.add(key)
            if len(self.read_screens) > 5000:
                self.read_screens.clear()
        img, fx, fy = prepare(ink, cw, ch)
        try:
            words = self.labeller(img)
        except Exception:
            return []
        out = []
        for text, x, y, w, h in words:
            out.append((text, x / fx, y / fy, w / fx, h / fy))
        return out


def prepare(ink, cw, ch):
    """The screen as dark letters on white, stretched to the usual letter shape and size for a
    text reader. Returns (picture, x scale, y scale)."""
    from PIL import Image
    from .grid import _drop_long_runs
    a = ink.astype(np.float32)
    on = ink > INK
    # lines right across or down (underlines, box edges) only get in a text reader's way
    keep = _drop_long_runs(on, max(6, int(3 * cw)), 1) & _drop_long_runs(on, max(6, int(2.5 * ch)), 0)
    a[on & ~keep] = 0
    lit = a[a > INK]
    top = float(np.percentile(lit, 95)) if lit.size else 255.0
    a = np.clip(a * 255.0 / max(top, 1.0), 0, 255)
    fy = 1.0
    if ch / max(cw, 1e-6) > 2.3:
        fy = 2.0 * cw / ch          # tall stretched letters: squash back to a normal shape
    fx = 1.0
    if ch * fy < 30:
        k = 30.0 / (ch * fy)
        fx, fy = fx * k, fy * k
    h, w = a.shape
    img = Image.fromarray((255 - a).astype(np.uint8))
    nw, nh = max(1, int(round(w * fx))), max(1, int(round(h * fy)))
    if (nw, nh) != (w, h):
        img = img.resize((nw, nh), Image.BILINEAR)
    return np.asarray(img), nw / w, nh / h


def cell_from_words(words, ink, cands):
    """Grids with the cell width the words' lengths say (a word of n letters is about n cells
    wide; that and the nearest whole pixel), the nearest likely row height, lined up with the
    letters. [] if the words don't say."""
    from .grid import Grid, refine_cols, refine_rows
    pts = [(len("".join(t.split())), w) for t, x, y, w, h in words if len("".join(t.split())) >= 2]
    if len(pts) < 6:
        return []
    n = np.array([p[0] for p in pts], np.float64)
    w = np.array([p[1] for p in pts], np.float64)
    if np.ptp(n) < 2:
        return []
    slope, icept = np.polyfit(n, w, 1)
    res = np.abs(w - (slope * n + icept))
    keep = res <= max(2.0, np.percentile(res, 75) * 2)
    if keep.sum() >= 6 and np.ptp(n[keep]) >= 2:
        slope, icept = np.polyfit(n[keep], w[keep], 1)
    if not 4 <= slope <= 60:
        return []
    mask = ink > INK
    # the row height: lines of words are a whole number of rows apart, and a row is at least as
    # tall as a word
    ys = sorted(y + h / 2 for t, x, y, w, h in words)
    tall = float(np.median([h for t, x, y, w, h in words]))
    lines = []
    for y in ys:
        if not lines or y - lines[-1][-1] > 0.4 * tall:
            lines.append([y])
        else:
            lines[-1].append(y)
    centres = [float(np.median(l)) for l in lines]
    gaps = [b - a for a, b in zip(centres, centres[1:])]
    hs = sorted({round(g.ch, 2) for g in cands if g.ch >= 0.95 * tall}) or [2.2 * slope]

    def misfit(v):
        if not gaps:
            return abs(v / slope - 2.2)
        return float(np.mean([abs(g / v - max(1, round(g / v))) for g in gaps]))
    ch = min(hs, key=lambda v: (round(misfit(v), 2), -v))
    fine = refine_rows(mask, ch, fixed=True)
    y0 = fine[1] if fine else 0.0
    if fine:
        ch = fine[0]
    h, wd = mask.shape
    out = []
    for cw in sorted({float(round(slope)), float(slope)}, key=lambda v: abs(v - round(v)) > 1e-9):
        x0 = refine_cols(mask, cw, 0.0)
        out.append(Grid(x0, y0, cw, ch, int((wd - x0) // cw), int((h - y0) // ch)))
    return out


def words_to_cells(words, grid, filled):
    """[(row, col, letter)] for every word that covers exactly as many filled cells as it has
    letters, in one row."""
    out = []
    for text, x, y, w, h in words:
        text = "".join(text.split())
        if not text or len(text) > 80 or h > 1.6 * grid.ch or not set(text) <= SHOWN:
            continue
        r = int((y + h / 2 - grid.y0) // grid.ch)
        lo = int(np.ceil((x - 0.3 * grid.cw - grid.x0) / grid.cw - 0.5))
        hi = int(np.floor((x + w + 0.3 * grid.cw - grid.x0) / grid.cw - 0.5))
        cols = [c for c in range(lo, hi + 1) if (r, c) in filled]
        if len(cols) != len(text) or (cols and cols[-1] - cols[0] + 1 != len(cols)):
            continue
        out.extend((r, c, ch) for c, ch in zip(cols, text))
    return out


def strip_underlines(ink, grid, only=None):
    """Underlined letters (the line drawn along the bottom of their cells) with the line taken off,
    and which cells had one. A cell with only the line in it is left alone: it's an underscore.
    (A line right across the very top of a cell with a letter in it is the underline of the row
    above, a pixel out: that goes too.)"""
    under = set()
    out = ink
    band = max(2, int(round(0.1 * grid.ch)))
    top = max(1, int(round(0.04 * grid.ch)))
    cells = only if only is not None else ((r, c) for r in range(grid.rows) for c in range(grid.cols))
    for r, c in cells:
        if True:
            x0, y0, x1, y1 = grid.cell_box(r, c)
            if y1 > ink.shape[0] or x1 > ink.shape[1] or y0 < 0 or x0 < 0:
                continue
            p = ink[y0:y1, x0:x1]
            lit = p > INK
            for part, rows_of in (("bottom", range(p.shape[0] - band, p.shape[0])), ("top", range(0, top))):
                rs = list(rows_of)
                if not lit[rs].any():
                    continue
                full = [y for y in rs if lit[y].mean() >= 0.9]
                if not full:
                    continue
                rest = lit.copy()
                rest[full] = False
                if not rest.any() and part == "bottom":
                    continue     # an underscore
                if out is ink:
                    out = ink.copy()
                for y in full:
                    out[y0 + y, x0:x1] = 0
                if part == "bottom":
                    under.add((r, c))
    return out, under


def underline_phase(ink, cw, ch):
    """Where the cell bottoms are (y mod ch), from lines right across several cells near the bottom
    of rows, or None."""
    lit = ink > INK
    h, w = lit.shape
    need = int(3 * cw)
    votes = np.zeros(int(round(ch)) + 1)
    for y in range(h):
        row = lit[y]
        if row.sum() < need:
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        run = int((ends - starts).max()) if starts.size else 0
        if run >= need:
            votes[int(np.floor(y % ch)) % len(votes)] += run
    if votes.max() <= 0:
        return None
    # an underline can be two or three pixels thick: its bottom row is the cell's last
    p = int(votes.argmax())
    n = len(votes)
    for _ in range(n):
        if votes[(p + 1) % n] >= 0.5 * votes[p] and (p + 1) % n != int(votes.argmax()):
            p = (p + 1) % n
        else:
            break
    return p


# -- text readers ------------------------------------------------------------------------------
def tesseract_labeller():
    """Tesseract, for the tests on Linux (ClearTerm itself uses Windows' reader)."""
    exe = shutil.which("tesseract")
    if not exe:
        return None

    def read(img):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.png")
            Image.fromarray(img).save(path)
            res = subprocess.run([exe, path, "stdout", "--psm", "6", "tsv"], capture_output=True, text=True, timeout=60)
        out = []
        for line in res.stdout.splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 12 or parts[0] != "5" or not parts[11].strip():
                continue
            if float(parts[10]) < 50:
                continue
            out.append((parts[11], int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])))
        return out
    return read


def default_labeller():
    """Windows' own reader on Windows. Elsewhere none, unless CLEARTERM_TESSERACT is set (to try
    learning with Tesseract)."""
    if sys.platform == "win32":
        try:
            from .win.winocr import labeller
            return labeller()
        except Exception:
            return None
    return tesseract_labeller() if os.environ.get("CLEARTERM_TESSERACT") else None


def why_no_labeller():
    if sys.platform == "win32":
        try:
            from .win import winocr
            return winocr.why_not or "Windows' text reader isn't available"
        except Exception:
            return "Windows' text reader isn't available"
    return "learning a font needs Windows' own text reader"
