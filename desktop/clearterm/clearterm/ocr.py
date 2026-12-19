"""Reads the characters on a terminal screenshot.

1. grid.py finds the character cells.
2. Each cell's ink is cropped to its outline and shrunk to a 12 x 16 picture, plus a few numbers for
   where it sits (a full stop sits low, a hyphen in the middle, a quote high).
3. Those are compared with pictures of every character in the fonts on this computer. The first
   screen picks the font and size that fit best, and later screens use that font.
4. A character is only trusted when it is close to one picture and clearly further from every other
   (so 0 and O, 1 and I, 5 and S are told apart or left as "unsure"). Unsure cells keep their
   original pixels, and the page shows those instead of a guess.

Every cell picture that has been read before is remembered, so an unchanged screen costs almost
nothing and a changed one only reads the new cells.
"""
import os
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import glyphs
from . import learn
from .grid import (INK, UNINVERT_BOX, Grid, background, grid_candidates, ink_of, refine_rows, solid_areas, still_fits,
                   uninvert)

MAX_DIST = 0.03     # best match must be at least this close
MIN_GAP = 0.003      # and this much closer than the best different character
FONT_FIT = 0.012     # if the best font fits worse than this, it isn't the terminal's font
SAME_FONT_FIT = 0.001   # the font already chosen, fitting this well again, is kept without trying the rest
BLOCK_CHARS = set(glyphs.BLOCKS)
SHADES = set("░▒▓")


@dataclass
class Cell:
    ch: str = " "
    ok: bool = True        # False = unsure, show the original pixels
    score: float = 0.0
    colour: tuple = (0, 0, 0)
    inverse: bool = False
    alts: str = ""         # the runner-up, for diagnostics
    under: bool = False    # underlined

    def copy(self):
        c = Cell.__new__(Cell)
        c.__dict__.update(self.__dict__)
        return c


@dataclass
class Screen:
    grid: object
    cells: list            # rows of Cell
    ink: np.ndarray        # the ink picture (for showing unsure cells)
    rgb: np.ndarray
    bg: tuple
    font: str = ""
    readable: bool = True
    cap_top: float = 0.0   # where capital letters start in a cell, and how tall they are (pixels)
    cap_h: float = 0.0

    @property
    def rows(self):
        return len(self.cells)

    @property
    def cols(self):
        return len(self.cells[0]) if self.cells else 0

    def text(self, row):
        return "".join(c.ch if c.ok else "?" for c in self.cells[row])

    def lines(self):
        return [self.text(r) for r in range(self.rows)]

    def patch(self, row, col):
        """The original ink of one cell (0-255), for drawing an unsure character as it was."""
        x0, y0, x1, y1 = self.grid.cell_box(row, col)
        return self.ink[max(0, y0):y1, max(0, x0):x1]


SHIFTS = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
CENTRE = SHIFTS.index((0, 0))
# A cell this close to a character's (nudged) picture is that picture, so a close call is judged
# against that nudge. Anything less exact is judged against the unnudged picture, which is stricter.
EXACT = 0.0015
# Every character but the solid blocks (which fit any font), so a key bar full of <F4> or [ ],
# a pop-up's corners or lower case letters never make the right font look like a bad fit
CALIBRATION_CHARS = "".join(ch for ch in glyphs.ALPHABET if ch not in "█░▒▓▀▄■")
QUICK_CHARS = glyphs.UPPER + glyphs.DIGITS + "-/.:"


def _weights(h, w):
    """Edge columns count for less: wide letters in the next cell can spill into them."""
    col = np.ones(w, dtype=np.float32)
    col[0] = col[-1] = 0.25
    if w > 6:
        col[1] = col[-2] = 0.6
    return np.tile(col, (h, 1)).reshape(-1)


class FrameSet:
    """Every character of one font at one size, drawn in a cell the size of the terminal's,
    nudged a pixel each way, ready to compare with."""

    def __init__(self, name, source, size, smooth, h, w, dx0, dy0, alphabet=glyphs.ALPHABET):
        self.name, self.source, self.size, self.smooth = name, source, size, smooth
        m = 2
        sw = np.sqrt(_weights(h, w))
        chars, vecs = [], []
        for ch in alphabet:
            img = source.draw_at(ch, size, smooth, w + 2 * m, h + 2 * m, m + dx0, m + dy0).astype(np.float32)
            if img.max() < 60:
                continue
            img /= 255.0
            chars.append(ch)
            for dx, dy in SHIFTS:
                win = img[m - dy:m - dy + h, m - dx:m - dx + w]
                vecs.append(win.reshape(-1) * sw)
        # A character that looks exactly like an earlier one in this cell (É with its accent cut
        # off by the line above is just E) can't be told apart: read it as the plain one.
        k = len(SHIFTS)
        centre = SHIFTS.index((0, 0))
        V = np.stack(vecs).astype(np.float32)
        base = V[centre::k]
        keep = []
        twins = {}
        for i in range(len(chars)):
            if keep:
                d = ((base[keep] - base[i]) ** 2).sum(axis=1) / max(1.0, float(_weights(h, w).sum()))
                if d.min() < 1e-4 and base[i].any():
                    # but a letter and a digit drawn alike (O and 0 in Courier New) are told
                    # apart by the word round them (see _twins)
                    twin = chars[keep[int(d.argmin())]]
                    if chars[i].isdigit() != twin.isdigit() and chars[i].isalnum() and twin.isalnum():
                        twins[twin] = twins.get(twin, "") + chars[i]
                    continue
            keep.append(i)
        self.twins = twins
        chars = [chars[i] for i in keep]
        vecs = [V[i * k + j] for i in keep for j in range(k)]
        self.chars = chars
        self.vecs = np.stack(vecs).astype(np.float32)
        self.t2 = (self.vecs ** 2).sum(axis=1)
        self.wsum = float(_weights(h, w).sum())
        self._apart = None

    @property
    def apart(self):
        """apart[a, s, b]: how different character a, nudged by SHIFTS[s], is from character b at
        its nearest nudge. Used to judge a close call fairly: a cell that is exactly a's picture
        (nudged by s) can never be nearer to b than this. Worked out when first needed."""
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
        """(cells, chars) mean weighted squared difference, best nudge for each (and which nudge)."""
        d = (p2[:, None] + self.t2[None, :] - 2 * P @ self.vecs.T) / self.wsum
        d = d.reshape(len(P), len(self.chars), len(SHIFTS))
        best = np.maximum(d.min(axis=2), 0)
        return (best, d.argmin(axis=2)) if nudges else best


def _metrics(source, size, smooth):
    """Where capital letters start (from the cell top) and their usual left edge."""
    tops, lefts = [], []
    for ch in "HEBDKLNR0":
        a = source.draw_at(ch, size, smooth, size * 3, size * 3, 0, 0)
        on = a > 100
        ys = np.nonzero(on.any(axis=1))[0]
        xs = np.nonzero(on.any(axis=0))[0]
        if ys.size:
            tops.append(ys[0])
            lefts.append(xs[0])
    return float(np.median(tops)), float(np.median(lefts))


def _inked_cells(ink, xs, ys):
    """(row, col) of every cell whose box has a pixel of ink in it, in reading order."""
    h, w = ink.shape
    lit = ink >= INK
    xs, ys = np.clip(xs, 0, w), np.clip(ys, 0, h)
    if not lit.any() or len(xs) < 2 or len(ys) < 2:
        return []
    # ink per band of rows, then per cell (a cell cut off at the picture's edge has no ink)
    cum = np.zeros((h + 1, w), dtype=np.int32)
    np.cumsum(lit, axis=0, dtype=np.int32, out=cum[1:])
    bands = cum[ys[1:]] - cum[ys[:-1]]
    cum2 = np.zeros((bands.shape[0], w + 1), dtype=np.int32)
    np.cumsum(bands, axis=1, dtype=np.int32, out=cum2[:, 1:])
    per = cum2[:, xs[1:]] - cum2[:, xs[:-1]]
    rr, cc = np.nonzero(per > 0)
    return list(zip(rr.tolist(), cc.tolist()))


class Reader:
    def __init__(self, sources=None, bold=None, learner=None):
        self.sources = sources if sources is not None else glyphs.glyph_sources()
        # learns a font that isn't on this computer (see learn.py); None = never
        self.learner = learner
        self.wintegrate = False
        self._bitmap_grid = None
        self._bitmap_shape = None
        self.learned = False    # reading with a learned font
        self._pending = None
        # bold fonts, tried only when no ordinary one fits (made when first needed)
        self._bold = bold if bold is not None else ([] if sources is not None else None)
        self.sets = []          # the chosen font at a few sizes
        self.key = None         # what the sets were chosen for
        self.cache = {}
        self.font = ""
        self.fit = 1.0          # how well the chosen font fits (lower is better)
        self.grid = None        # the last grid found, reused while the window keeps its size
        self.grid_key = None
        self.grid_ink = 0
        self.bad_frames = 0
        self.on_step = None     # on_step(text, fraction): what it is working on, while it works it out
        self.on_note = None     # on_note(text): a line for the log
        self._last = None       # the last screen read, for reading only what changed
        self._span = (0.0, 1.0)
        self._hush = False      # a blank screen tried again: say nothing new

    def _step(self, text, frac=None):
        if self.on_step:
            self.on_step(text, frac)

    def _note(self, text):
        if self.on_note and not self._hush:
            self.on_note(text)

    # -- calibration -------------------------------------------------------------------------
    def _sizes_for(self, source, cap_h, smooth):
        """Every size whose capitals are within a pixel of cap_h (several sizes can share one
        capital height), and one either side."""
        found = []
        for size in range(5, 96):
            c = source.cap_height(size, smooth)
            if abs(c - cap_h) <= 1:
                found.append(size)
            if c > cap_h + 2:
                break
        if not found:
            s = self._size_for(source, cap_h, smooth)
            return [s - 1, s, s + 1]
        return sorted(set([found[0] - 1] + found + [found[-1] + 1]))[:7]

    def _size_for(self, source, cap_h, smooth):
        best = None
        for size in range(5, 96):
            c = source.cap_height(size, smooth)
            if best is None or abs(c - cap_h) < abs(best[1] - cap_h):
                best = (size, c)
            if c > cap_h + 2:
                break
        return best[0] if best else int(cap_h * 1.4)

    def _make(self, name, source, size, smooth, alphabet=glyphs.ALPHABET):
        top, left = _metrics(source, size, smooth)
        dy0 = int(round(self.cap_top - top))
        dx0 = int(round(self.left - left))
        return FrameSet(name, source, size, smooth, self.H, self.W, dx0, dy0, alphabet)

    def calibrate(self, P, p2):
        """Choose the font, size and smoothing that best fit these cells: a quick first pass with
        capitals and digits, then the three best tried again with every character."""
        n = min(len(P), 160)
        idx = np.linspace(0, len(P) - 1, n).astype(int)
        Pi, p2i = P[idx], p2[idx]
        if self._same_font_again(Pi, p2i):
            return
        first = []
        lo, hi = self._span
        for j, (name, source) in enumerate(self.sources):
            self._step("Trying the %s font" % name, lo + (hi - lo) * 0.8 * j / max(1, len(self.sources)))
            for smooth in getattr(source, "modes", (False, True)):
                for s in self._sizes_for(source, self.cap_h, smooth):
                    if s < 5 or source.cap_height(s, smooth) < 6:
                        continue   # capitals under 6 pixels: bits of letters fit those as well as letters
                    # a row too short for the font's own letters is half a real row (a terminal
                    # with wide line spacing can look like one with a blank line after each line)
                    if hasattr(source, "span") and source.span(s, smooth) > self.H + 1:
                        continue
                    fs = self._make(name, source, s, smooth, QUICK_CHARS)
                    score = float(np.percentile(fs.distances(Pi, p2i).min(axis=1), 50))
                    first.append((score, name, source, s, smooth))
        if not first:
            self.sets = []
            self.fit = float("inf")   # never the last screen's fit
            return
        first.sort(key=lambda t: t[0])
        self._step("Checking the closest fonts letter by letter", lo + (hi - lo) * 0.85)
        best = None
        for _, name, source, s, smooth in first[:3]:
            fs = self._make(name, source, s, smooth)
            keep = np.array([ch not in "█░▒▓▀▄■" for ch in fs.chars])
            D = fs.distances(Pi, p2i)[:, keep]
            score = float(np.percentile(D.min(axis=1), 75))
            if best is None or score < best[0]:
                best = (score, name, s, smooth, fs)
        score, name, s, smooth, fs = best
        self.fit = score
        self.font = "%s %dpx%s" % (name, s, {False: "", True: " smooth"}.get(smooth, " " + str(smooth)))
        self.sets = [fs]
        self.cache = {}

    def _same_font_again(self, Pi, p2i):
        """The terminal nearly always keeps its font, so when the cells have to be measured again
        (the window changed size, a new screen) try the font already chosen first, at the sizes
        that fit, and keep it straight away if it fits almost exactly. Saves trying every font."""
        if not self.sets:
            return False
        old = self.sets[0]
        source = next((src for name, src in self.sources if name == old.name and src is old.source), None)
        if source is None:
            return False
        best = None
        for s in self._sizes_for(source, self.cap_h, old.smooth):
            c = source.cap_height(s, old.smooth)
            if s < 5 or c < 6 or abs(c - self.cap_h) > 1:
                continue
            if hasattr(source, "span") and source.span(s, old.smooth) > self.H + 1:
                continue
            fs = self._make(old.name, source, s, old.smooth)
            keep = np.array([ch not in "█░▒▓▀▄■" for ch in fs.chars])
            score = float(np.percentile(fs.distances(Pi, p2i)[:, keep].min(axis=1), 75))
            if best is None or score < best[0]:
                best = (score, s, fs)
        if best is None or best[0] > SAME_FONT_FIT:
            return False
        score, s, fs = best
        self.fit = score
        self.font = "%s %dpx%s" % (old.name, s, {False: "", True: " smooth"}.get(old.smooth, " " + str(old.smooth)))
        self.sets = [fs]
        self.cache = {}
        return True

    # -- reading -----------------------------------------------------------------------------
    @staticmethod
    def _patches(ink, grid, only=None):
        boxes, patches = [], []
        if only is None:
            # a quick first look: a cell with no ink anywhere in its box has nothing to read
            xs = [int(np.floor(grid.x0 + c * grid.cw + 0.5)) for c in range(grid.cols + 1)]
            ys = [int(np.floor(grid.y0 + r * grid.ch + 0.5)) for r in range(grid.rows + 1)]
            only = _inked_cells(ink, xs, ys)
        for r, c in only:
            x0, y0, x1, y1 = grid.cell_box(r, c)
            p = ink[max(0, y0):y1, max(0, x0):x1]
            if p.size == 0 or p.shape[1] < 4 or p[:, 1:-1].max() < INK:
                continue  # empty, or only a wide letter next door spilling over the edge
            # a wide letter's smoothed edge (M and W in Courier New with ClearType) can reach
            # further in: ink only at the left, touching the letter next door, is that
            cols = np.nonzero(p.max(axis=0) >= INK)[0]
            if (cols[-1] < max(2, int(0.35 * p.shape[1])) and x0 > 0
                    and ink[max(0, y0):y1, x0 - 1].max() >= INK):
                continue
            # the same for the top of a letter in the row below poking a pixel or two up (or a
            # tail from the row above poking down), when the cell has nothing else in it
            rows = np.nonzero(p.max(axis=1) >= INK)[0]
            edge = max(2, int(0.12 * p.shape[0]))
            narrow = cols[-1] - cols[0] + 1 < 0.6 * p.shape[1]   # not an underscore or a line
            if (narrow and rows[0] >= p.shape[0] - edge and y1 < ink.shape[0]
                    and ink[y1, max(0, x0):x1].max() >= INK):
                continue
            if narrow and rows[-1] < edge and y0 > 0 and ink[y0 - 1, max(0, x0):x1].max() >= INK:
                continue
            boxes.append((r, c, x0, y0, x1, y1))
            patches.append(p)
        return boxes, patches

    @staticmethod
    def _measure(patches, H, W):
        """Where capital letters start in a cell, how tall they are and their usual left edge."""
        tops, heights, lefts, wide = [], [], [], []
        for p in patches:
            on = p > max(INK, p.max() * 0.35)
            ys = np.nonzero(on.any(axis=1))[0]
            xs = np.nonzero(on.any(axis=0))[0]
            tops.append(ys[0] if ys.size else 0)
            heights.append(ys[-1] - ys[0] + 1 if ys.size else 0)
            lefts.append(xs[0] if xs.size else 0)
            wide.append(xs[-1] - xs[0] + 1 if xs.size else 0)
        tops, heights, lefts, wide = map(np.array, (tops, heights, lefts, wide))
        # leave out box lines and blocks, which fill the whole cell
        ok = (heights < 0.92 * H) & (wide < 0.92 * W)
        if ok.sum() < 3:
            ok = np.ones_like(ok)
        tall = ok & (heights >= 0.3 * H)   # Courier New's capitals are only 0.36 of its row
        if not tall.any():
            tall = ok
        # capital letters all share one height, so the commonest tall height is theirs
        cap_h = float(np.bincount(heights[tall]).argmax())
        # ...unless the page is mostly lower case: then the commonest is the height of a, e, n, o.
        # Capitals, digits and b d h k l stand on the same line as those but reach higher.
        common = tall & (np.abs(heights - cap_h) <= 1)
        foot = np.median((tops + heights)[common])
        higher = tall & (np.abs(tops + heights - foot) <= 1) & (heights >= 1.2 * cap_h)
        if higher.sum() >= max(5, 0.1 * common.sum()):
            cap_h = float(np.bincount(heights[higher]).argmax())
        letters = tall & (np.abs(heights - cap_h) <= 1)
        if not letters.any():
            letters = tall
        return cap_h, float(np.median(tops[letters])), float(np.median(lefts[letters]))

    def _setup(self, grid, patches):
        H, W = int(np.ceil(grid.ch - 1e-6)), int(np.ceil(grid.cw - 1e-6))
        self.cap_h, self.cap_top, self.left = self._measure(patches, H, W)
        self.H, self.W = H, W
        return (H, W)

    def _fit_grid(self, ink, g):
        boxes, patches = self._patches(ink, g)
        if len(patches) < 3:
            return None
        key = self._setup(g, patches)
        sample = _letters(patches, self.H, self.W, 60)
        P = np.stack([self._vector(p, self.H, self.W) for p in sample])
        P *= np.sqrt(_weights(self.H, self.W))
        self.calibrate(P, (P ** 2).sum(axis=1))
        if not self.sets:
            return None
        return (self.fit, g, key, self.sets, self.font, (self.cap_h, self.cap_top, self.left, self.H, self.W))

    def _one_parity(self, ink, g, cap_h):
        """True when every row with letters in it is an even row, or every one an odd row: only
        then can the real rows be twice as tall. (A menu with a blank line between items still
        has its title or key bar on the other kind of row.)"""
        boxes, patches = self._patches(ink, g)
        rows = set()
        for (r, c, *_), p in zip(boxes, patches):
            ys = np.nonzero((p > INK).any(axis=1))[0]
            if ys.size and ys[-1] - ys[0] + 1 >= 0.6 * cap_h:
                rows.add(r % 2)
        return len(rows) == 1

    def _choose_grid(self, ink):
        """Try each likely grid with the fonts, and keep the one the letters fit best."""
        best = None
        self._step("Looking for rows and columns of letters", 0.0)
        cands = list(grid_candidates(ink))
        if not cands:
            self._note("No letters found on the screen yet (it may be blank).")
        n = len(cands)
        tried = []
        for i, g in enumerate(cands):
            # the fonts get 90% of the bar; the last checks the rest
            self._span = (0.9 * i / n, 0.9 * (i + 1) / n)
            self._step("Trying %d columns x %d rows" % (g.cols, g.rows), self._span[0])
            res = self._fit_grid(ink, g)
            if res is None:
                self._note("  try %d of %d: %d x %d cells of %.1f x %.1f px: no letters to measure"
                           % (i + 1, n, g.cols, g.rows, g.cw, g.ch))
                continue
            self._note("  try %d of %d: %d x %d cells of %.1f x %.1f px: best font %s, fit %.4f"
                       % (i + 1, n, g.cols, g.rows, g.cw, g.ch, res[4], res[0]))
            tried.append(res)
            if best is None or res[0] < best[0]:
                best = res
            if res[0] < FONT_FIT / 4:
                break
        self._span = (0.9, 1.0)
        if best is None:
            return None
        if best[0] > FONT_FIT:
            best = self._try_bold(ink, tried, best)
        if best[0] > FONT_FIT:
            # Nothing fits. Letters that fill their cells (m, w, M, W in Liberation Mono) leave no clear
            # gap between columns, so the column edges can be a pixel out, and every letter is cut in
            # two. Try the closest few a pixel either way.
            self._step("Trying the closest layouts a pixel either way", 0.9)
            for res in sorted(tried, key=lambda t: t[0])[:3]:
                g = res[1]
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    x0, y0 = g.x0 + dx, g.y0 + dy
                    if x0 < -g.cw / 2 or y0 < -g.ch / 2:
                        continue
                    moved = Grid(x0, y0, g.cw, g.ch, int((ink.shape[1] - x0) // g.cw), int((ink.shape[0] - y0) // g.ch))
                    r2 = self._fit_grid(ink, moved)
                    if r2 is not None and r2[0] < best[0]:
                        self._note("  moved %+d, %+d px: %d x %d cells, best font %s, fit %.4f"
                                   % (dx, dy, moved.cols, moved.rows, r2[4], r2[0]))
                        best = r2
                if best[0] <= FONT_FIT:
                    break
        self._step("Lining up the rows", 0.9)
        # A font with wide line spacing (Courier New) leaves a gap under every line as tall as a
        # line, so half the real row height fits just as well, with a blank row after each line.
        # Rows twice as tall can only fit as well if that is what they are, so they win.
        if best[0] <= FONT_FIT and self._one_parity(ink, best[1], best[5][0]):
            g = best[1]
            fine = refine_rows(ink > INK, 2 * g.ch)
            if fine and abs(fine[0] - 2 * g.ch) < 1.5:
                ch, y0 = fine
                h = ink.shape[0]
                tall = Grid(g.x0, y0, g.cw, ch, g.cols, int((h - y0) // ch))
                res = self._fit_grid(ink, tall)
                if res is not None and res[0] <= best[0] * 1.25 + 0.001:
                    best = res
        # The rows were placed in the middle of the gaps between lines; the font says where its
        # cells really start (a terminal draws each letter from its cell's top left corner), which
        # keeps underscores and the edges of reverse-video bars in the right row.
        if best[0] <= FONT_FIT:
            fs = best[3][0]
            top, _ = _metrics(fs.source, fs.size, fs.smooth)
            dy = int(round(best[5][1] - top))
            g = best[1]
            if dy and abs(dy) < g.ch / 3:
                y0 = g.y0 + dy   # may be a little above the picture: the top row is then cut, not lost
                moved = Grid(g.x0, y0, g.cw, g.ch, g.cols, int((ink.shape[0] - y0) // g.ch))
                res = self._fit_grid(ink, moved)
                if res is not None and res[0] <= best[0] + 0.0005:
                    best = res
        self.fit, grid, self.key, self.sets, self.font, m = best
        self.cap_h, self.cap_top, self.left, self.H, self.W = m
        self.cache = {}
        self._span = (0.0, 1.0)
        if self.fit <= FONT_FIT:
            self._note("Chose %d columns x %d rows, font %s (fit %.4f; under %.3f is a match)"
                       % (grid.cols, grid.rows, self.font, self.fit, FONT_FIT))
        else:
            self._note("No font matched well enough (best %s, fit %.4f; needs under %.3f): "
                       "showing the screen in clear colours instead" % (self.font, self.fit, FONT_FIT))
        return grid

    def _try_bold(self, ink, tried, best):
        """The terminal may be set to a bold font: try the closest layouts with bold fonts."""
        if self._bold is None:
            self._bold = glyphs.glyph_sources(bold=True)
            colours = next((src.colours for _, src in self.sources if getattr(src, "colours", None)), None)
            for _, src in self._bold:
                if colours and hasattr(src, "set_colours"):
                    src.set_colours(*colours)
        if not self._bold:
            return best
        self._step("Trying bold fonts", 0.95)
        plain, self.sources = self.sources, self._bold
        for res in sorted(tried, key=lambda t: t[0])[:3]:
            r2 = self._fit_grid(ink, res[1])
            if r2 is not None and r2[0] < best[0]:
                self._note("  bold: %d x %d cells, best font %s, fit %.4f" % (res[1].cols, res[1].rows, r2[4], r2[0]))
                best = r2
            if best[0] <= FONT_FIT:
                break
        self.sources = plain   # ordinary fonts stay first: bold first made ordinary screens misfit
        return best

    # -- a font learned from Windows' reader (learn.py) -----------------------------------------
    def _learned_first(self, ink):
        """A font learned before, for one of the likely grids: then nothing else needs trying."""
        L = self.learner
        if L is None or not L.folder and not L.fonts:
            return None
        for g in list(grid_candidates(ink))[:6]:
            for gg, by_ul in self._phase_variants(ink, g):
                H, W = int(np.ceil(gg.ch - 1e-6)), int(np.ceil(gg.cw - 1e-6))
                if (H, W) not in L.fonts and not (L.folder and os.path.exists(L._path(H, W))):
                    continue
                font = L.font(H, W)
                if font.known() < 20:
                    continue
                gg = self._align(ink, gg, by_ul)
                cell_ink, _ = learn.strip_underlines(ink, gg)
                boxes, patches = self._patches(cell_ink, gg)
                if len(patches) < 10:
                    continue
                P = np.stack([self._vector(p, H, W) for p in patches]) * np.sqrt(_weights(H, W))
                fs = font.frameset()
                D = fs.distances(P, (P ** 2).sum(axis=1))
                near = D.min(axis=1) <= learn.JOIN
                named = np.array([ch != learn.UNKNOWN for ch in fs.chars])[D.argmin(axis=1)]
                if (near & named).mean() >= 0.5:
                    self._note("Using the font learned before (%d letters known, %d x %d cells of %.1f x %.1f px)"
                               % (font.known(), gg.cols, gg.rows, gg.cw, gg.ch))
                    self.learned, self.fit, self._pending = True, 0.0, None
                    return gg
        return None

    def _phase_variants(self, ink, g):
        """The grid, and the grid moved so lines along the bottom of rows (underlines) sit in the
        bottom of their cells (tried first)."""
        phase = learn.underline_phase(ink, g.cw, g.ch)
        if phase is None:
            yield g, False
            return
        y0 = phase + 1 - g.ch
        while y0 - g.y0 > g.ch / 2:
            y0 -= g.ch
        while g.y0 - y0 > g.ch / 2:
            y0 += g.ch
        if abs(y0 - g.y0) < 0.5:
            yield g, True
            return
        if abs(y0 - g.y0) <= 0.35 * g.ch:
            yield Grid(g.x0, y0, g.cw, g.ch, g.cols, int((ink.shape[0] - y0) // g.ch)), True
        yield g, False

    def _align(self, ink, g, by_ul):
        """Line the cells up the way the learned font's pictures were taken (letters the same
        distance from the top and left of their cells), so the same letter always looks the same.
        A screen with underlines says exactly where rows start: if the font was learned from
        screens without, its pictures are moved to match."""
        H, W = int(np.ceil(g.ch - 1e-6)), int(np.ceil(g.cw - 1e-6))
        font = self.learner.font(H, W)
        cell_ink, _ = learn.strip_underlines(ink, g)
        _, patches = self._patches(cell_ink, g)
        if len(patches) < 5:
            return g
        if font.cap_top is None:
            font.cap_h, font.cap_top, font.left = self._measure(patches, H, W)
            font.cap_src, font.changed = by_ul, True
            return g
        dx = dy = 0
        if font.known() >= 20:
            # move the cells a pixel or few each way, and keep where most cells look like letters
            # already learned
            fs = font.frameset()
            named = np.array([ch != learn.UNKNOWN for ch in fs.chars])
            tries = []
            for ddy in range(-4, 5):
                self._step("Aligning the learned font", None)
                for ddx in (-1, 0, 1):
                    moved = Grid(g.x0 + ddx, g.y0 + ddy, g.cw, g.ch, g.cols, int((ink.shape[0] - g.y0 - ddy) // g.ch))
                    ci, _ = learn.strip_underlines(ink, moved)
                    _, ps = self._patches(ci, moved)
                    if len(ps) < 5:
                        continue
                    ps = ps[::max(1, len(ps) // 80)]
                    P = np.stack([self._vector(p, H, W) for p in ps]) * np.sqrt(_weights(H, W))
                    D = fs.distances(P, (P ** 2).sum(axis=1))
                    hits = float(((D.min(axis=1) <= learn.JOIN) & named[D.argmin(axis=1)]).mean())
                    tries.append((hits, ddy, ddx))
            # letters are matched a pixel either way, so several places in a row match about as
            # well: the middle of them is where the font's pictures were taken
            top = max((t[0] for t in tries), default=0.0)
            if top > 0.2:
                good = [t for t in tries if t[0] >= top - 0.03]
                dy = int(round(float(np.median([t[1] for t in good]))))
                dx = int(round(float(np.median([t[2] for t in good]))))
        else:
            tops, heights, lefts = [], [], []
            for p in patches:
                on = p > max(INK, p.max() * 0.35)
                ys = np.nonzero(on.any(axis=1))[0]
                xs = np.nonzero(on.any(axis=0))[0]
                if ys.size:
                    tops.append(ys[0])
                    heights.append(ys[-1] - ys[0] + 1)
                    lefts.append(xs[0])
            tops, heights, lefts = map(np.array, (tops, heights, lefts))
            sel = np.abs(heights - font.cap_h) <= 1
            if sel.sum() >= 5:
                dy = int(round(float(np.median(tops[sel])) - font.cap_top))
                dx = int(round(float(np.median(lefts[sel])) - font.left))
        if dy and by_ul and not font.cap_src:
            font.shift(dy)     # the font's pictures were a few pixels out: this screen says where
            dy = 0
        if by_ul and not font.cap_src:
            font.cap_src, font.changed = True, True
        if not dx and not dy:
            return g
        x0, y0 = g.x0 + dx, g.y0 + dy
        return Grid(x0, y0, g.cw, g.ch, int((ink.shape[1] - x0) // g.cw), int((ink.shape[0] - y0) // g.ch))

    def _learn_grid(self, ink, grid0):
        """No font here fits: learn this one. Windows' reader reads the screen, and the grid its
        words line up with best is the one."""
        L = self.learner
        if L.labeller is None:
            if not getattr(self, "_said_no_labeller", False):
                self._note("This terminal's font isn't one ClearTerm knows, and it can't learn it here: %s."
                           % learn.why_no_labeller())
                self._said_no_labeller = True
            return None
        self._step("Learning this terminal's font (Windows is reading the screen)", 0.95)
        cands = list(grid_candidates(ink))[:8]
        if self.wintegrate and grid0 is not None:
            cands.insert(0, grid0)
        if not cands:
            return None
        if grid0 is not None and not any(abs(g.cw - grid0.cw) < 0.01 and abs(g.ch - grid0.ch) < 0.01 for g in cands):
            cands.append(grid0)
        ref = cands[0]
        words = L.words(ink, ref.cw, ref.ch)
        letters = sum(len("".join(w[0].split())) for w in words)
        if not words:
            self._note("Learning the font: Windows' reader found no words on this screen.")
            return None
        # the words say how wide a letter is, whatever the gaps between letters say
        cands = learn.cell_from_words(words, ink, cands) + cands
        best = None
        for g in cands:
            self._step("Checking the alignment of the letters", None)
            for gg, by_ul in self._phase_variants(ink, g):
                cell_ink, _ = learn.strip_underlines(ink, gg)
                boxes, _ = self._patches(cell_ink, gg)
                n = len(learn.words_to_cells(words, gg, {(b[0], b[1]) for b in boxes}))
                if best is None or n > best[0]:
                    best = (n, gg, by_ul)
        n, g, by_ul = best
        g = self._align(ink, g, by_ul)
        self._note("Learning the font: Windows read %d letters; %d of them line up with %d x %d cells of %.1f x %.1f px"
                   % (letters, n, g.cols, g.rows, g.cw, g.ch))
        if n < max(10, 0.3 * letters):
            self._note("  not enough to go on: showing the screen in clear colours instead")
            return None
        self.learned, self.fit = True, 0.0
        self._pending = (words, g)
        return g

    def _learn_cells(self, ink, grid, boxes, patches, H, W):
        """Group this screen's cells with the learned ones, ask Windows' reader about the screen if
        much of it is new, and read with what is known."""
        L = self.learner
        font = L.font(H, W)
        self._setup(grid, patches)
        pics = [self._vector(p, H, W).reshape(H, W) for p in patches]
        P = np.stack([q.reshape(-1) for q in pics]) * np.sqrt(_weights(H, W))
        p2 = (P ** 2).sum(axis=1)
        groups = font.groups(pics, P, p2)
        labels = font.labels()
        unnamed = sum(1 for g in groups if g is not None and labels[g] == learn.UNKNOWN)
        pending = getattr(self, "_pending", None)
        words = None
        if pending is not None and pending[1] is grid:
            words = pending[0]
            self._pending = None
        elif unnamed >= 3:
            skey = hash(ink[::2, ::2].tobytes())
            if L.may_read(skey):
                self._step("Learning more letters (Windows is reading the screen)", None)
                words = L.words(ink, grid.cw, grid.ch, skey)
        if words:
            where = {(b[0], b[1]): i for i, b in enumerate(boxes)}
            before = font.known()
            for r, c, ch in learn.words_to_cells(words, grid, set(where)):
                g = groups[where[(r, c)]]
                if g is not None:
                    font.vote(g, r, c, ch)
            if font.known() != before:
                self._note("Learned font: %d letters and signs known" % font.known())
            L.save()
        fs = font.frameset()
        if not self.sets or self.sets[0] is not fs:
            self.sets, self.cache = [fs], {}
        self.key, self.H, self.W, self.fit = (H, W), H, W, 0.0
        self.font = "learned (%d known)" % font.known()

    def _colours(self, rgb, ink, bg):
        """Tell the fonts that care (Windows' own) the screen's usual text colour."""
        lit = ink > max(INK, int(ink.max()) * 0.8) if ink.size else None
        fg = None
        if lit is not None and lit.sum() >= 30:
            q = rgb[lit] // 32
            keys = (q[:, 0].astype(np.int32) << 6) | (q[:, 1].astype(np.int32) << 3) | q[:, 2]
            fg = rgb[lit][keys == np.bincount(keys).argmax()].mean(axis=0)
            # too close to the background to say: leave the fonts as they are
            if np.abs(fg - bg).max() < 60:
                fg = None
        changed = False
        for _, source in self.sources + (self._bold or []):
            if hasattr(source, "set_colours"):
                changed |= bool(source.set_colours(fg, bg if fg is not None else None))
        if changed:
            self.sets, self.key, self.cache = [], None, {}
        return changed

    def read(self, rgb):
        """A Screen for a terminal screenshot. When only a few cells changed since the last one
        (a key typed, the cursor moved), only those cells and their neighbours are read again;
        everything else is the same as reading the whole screen would give."""
        if self.wintegrate:
            from . import wintegrate
            raw = ink_of(rgb, background(rgb))
            grid = wintegrate.menu_grid(raw)
            if self._bitmap_shape == raw.shape and (grid is None or grid == self._bitmap_origin):
                origin, grid = self._bitmap_origin, self._bitmap_grid
            else:
                origin = grid
            if grid is not None:
                # Never drop text outside a previously centred grid.
                x, y, _, _ = grid.cell_box(0, 0)
                _, _, x1, y1 = grid.cell_box(grid.rows - 1, grid.cols - 1)
                if not any((area > 58).any() for area in
                           (raw[1:y, 1:-1], raw[y1:-1, 1:-1],
                            raw[1:-1, 1:max(1, x)], raw[1:-1, x1:-1])):
                    screen = wintegrate.recognise(rgb, raw, grid)
                    if screen is not None:
                        grid = screen.grid
                        if self._bitmap_grid != grid:
                            self._note("wIntegrate bitmap matched, %d x %d cells of %.1f x %.1f px" %
                                       (grid.cols, grid.rows, grid.cw, grid.ch))
                        self._bitmap_grid, self._bitmap_shape, self._bitmap_origin = grid, raw.shape, origin
                        self._last = None
                        return screen
            self._bitmap_grid = self._bitmap_shape = None
        quick = self._read_quick(rgb)
        if quick is not None:
            return quick
        self._last = None
        return self._read_full(rgb)

    def _read_quick(self, rgb):
        last = self._last
        if (last is None or rgb.shape != last["rgb"].shape or self.grid is not last["grid"]
                or self.key != last["key"] or not self.sets or self.bad_frames):
            return None
        grid = self.grid
        bg = background(rgb)
        if tuple(bg.astype(np.int16)) != last["bg16"]:
            return None
        xs, ys = last["xs"], last["ys"]
        h, w = rgb.shape[:2]
        changed = []
        d = (rgb != last["rgb"]).reshape(h, -1)
        rows = np.flatnonzero(np.count_nonzero(d, axis=1))
        if rows.size:
            b0, b1 = int(rows[0]), int(rows[-1]) + 1
            band = d[b0:b1].reshape(b1 - b0, w, -1)
            pix = band.max(axis=2)          # pixels that changed, in the rows that did
            cols = np.flatnonzero(pix.max(axis=0))
            if b0 < max(0, ys[0]) or b1 > min(h, ys[-1]) or cols[0] < max(0, xs[0]) or cols[-1] >= min(w, xs[-1]):
                return None    # something changed outside the letters' area
            changed = _inked_cells(pix.view(np.uint8) * 255, xs, [y - b0 for y in ys])
        if len(changed) > 0.15 * grid.rows * grid.cols:
            return None
        todo = set()
        for r, c in changed:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if 0 <= r + dr < grid.rows and 0 <= c + dc < grid.cols:
                        todo.add((r + dr, c + dc))
        ink = last["ink"]
        lit_count = last["lit"]
        if todo:
            r0, r1 = min(r for r, _ in todo), max(r for r, _ in todo)
            c0, c1 = min(c for _, c in todo), max(c for _, c in todo)
            iy0, iy1 = max(0, ys[r0]), min(h, ys[r1 + 1])
            ix0, ix1 = max(0, xs[c0]), min(w, xs[c1 + 1])
            # reverse video is worked out from the area round each bar: if a bar (or a solid
            # area) is anywhere near the change, read the whole screen
            kh, kw = UNINVERT_BOX
            cy0, cy1 = max(0, iy0 - 2 * kh), min(h, iy1 + 2 * kh)
            cx0, cx1 = max(0, ix0 - 2 * kw), min(w, ix1 + 2 * kw)
            if last["flipped"][cy0:cy1, cx0:cx1].any():
                return None
            for (ay0, ax0, ay1, ax1) in last["areas"]:
                if ay0 - kh < iy1 and iy0 < ay1 + kh and ax0 - kw < ix1 and ix0 < ax1 + kw:
                    return None
            raw_old = last["raw"][cy0:cy1, cx0:cx1]
            raw_new = ink_of(rgb[cy0:cy1, cx0:cx1], bg)
            if solid_areas(raw_old > INK) or solid_areas(raw_new > INK):
                return None
            lit_count += int((raw_new > INK).sum()) - int((raw_old > INK).sum())
            if (lit_count / float(h * w) < 0.02) != (last["lit"] / float(h * w) < 0.02):
                return None
            ink = ink.copy()
            ink[iy0:iy1, ix0:ix1] = raw_new[iy0 - cy0:iy1 - cy0, ix0 - cx0:ix1 - cx0]
            raw = last["raw"].copy()
            raw[cy0:cy1, cx0:cx1] = raw_new
        else:
            raw = last["raw"]
        snap = last["cells"]
        cells = [[c.copy() for c in row] for row in snap]
        has = dict(last["has"])
        order = sorted(todo)
        for r, c in order:
            cells[r][c] = Cell()
            has.pop((r, c), None)
        under = set()
        if self.learned and order:
            ink, under = learn.strip_underlines(ink, grid, only=order)
        boxes, patches = self._patches(ink, grid, only=order)
        for b in boxes:
            has[(b[0], b[1])] = True
        H, W = self.key
        if boxes:
            self._read_cells(rgb, ink, cells, boxes, patches, H, W, self.key)
        for r, c in under:
            cells[r][c].under = True
        total = max(1, len(has))
        unsure = sum(1 for row in cells for cell in row if not cell.ok)
        if unsure > 0.2 * total and len(has) >= 20:
            return None   # let the full read check whether the font changed
        # what each cell read as on its own, before the row and page checks, for next time
        if todo:
            snap = list(snap)
            for r in {r for r, _ in todo}:
                snap[r] = list(snap[r])
            for r, c in todo:
                snap[r][c] = cells[r][c].copy()
        last.update(rgb=rgb, ink=ink, raw=raw, lit=lit_count, cells=snap, has=has)
        return self._finish(rgb, ink, bg, grid, cells, last["flips"], total)

    def _finish(self, rgb, ink, bg, grid, cells, flips, total):
        """The checks that look at whole rows and the page, then the Screen."""
        _dashes(cells)
        if self.sets:
            _twins(cells, self.sets[0].twins)
        for r, c, colour in flips:
            cells[r][c].inverse = True
            cells[r][c].colour = colour
        _cursor(cells)
        if self.learned:
            _underlines(cells)
        unsure = sum(1 for row in cells for cell in row if not cell.ok)
        # (a font still being learned is unsure of a lot: that's no reason to start again)
        self.bad_frames = 0 if self.learned else self.bad_frames + 1 if unsure / total > 0.2 else 0
        return Screen(grid, cells, ink, rgb, tuple(bg), font=self.font,
                      readable=unsure / total < 0.35 and self.fit <= FONT_FIT,
                      cap_top=self.cap_top, cap_h=self.cap_h)

    def _read_full(self, rgb):
        bg = background(rgb)
        raw = ink_of(rgb, bg)
        hint = None
        if self.wintegrate:
            from . import wintegrate
            hint = wintegrate.menu_grid(raw)
        ink, flipped = wintegrate.bars(raw, hint) if hint is not None else uninvert(raw)
        self.flipped = flipped
        if not self.learned and self._colours(rgb, ink, bg) and self.grid is not None:
            self.grid_key = None   # new colours: choose the font (and grid) again
            self._note("The text colour changed: working out the font again.")
        amount = int((ink[::2, ::2] > INK).sum())
        gkey = (rgb.shape, tuple(int(v) // 16 for v in bg))
        if self.grid is not None and gkey == self.grid_key and self.bad_frames < 2 and still_fits(self.grid, ink):
            grid = self.grid
        else:
            why = ("first look" if self.grid is None else
                   "the window changed size or colour" if gkey != self.grid_key else
                   "the last screens didn't read well" if self.bad_frames >= 2 else
                   "the letters moved")
            self._hush = self.grid is None and self.grid_key is not None
            self._note("Working out the terminal's font and text size (%s)" % why)
            t0 = time.perf_counter()
            self.learned = False
            if self.wintegrate:
                # wIntegrate can draw a private bitmap font. Use local OCR
                # directly. Don't spend minutes trying unrelated GDI fonts.
                if self.learner is not None and self.learner.labeller is not None:
                    grid = self._learn_grid(ink, hint)
                else:
                    grid = self._learned_first(ink)
            else:
                grid = self._learned_first(ink)
                if grid is None:
                    grid = self._choose_grid(ink)
                    if self.learner is not None and (grid is None or self.fit > FONT_FIT):
                        grid = self._learn_grid(ink, grid) or grid
            self._note("  took %.1f s" % (time.perf_counter() - t0))
            self._hush = False
            self.grid, self.grid_key, self.grid_ink, self.bad_frames = grid, gkey, amount, 0
        if grid is None:
            return Screen(None, [], ink, rgb, tuple(bg), readable=False)
        cells = [[Cell() for _ in range(grid.cols)] for _ in range(grid.rows)]
        under = set()
        if self.learned:
            # underlines are taken off the letters (and noted), so a letter looks the same
            # underlined or not
            ink, under = learn.strip_underlines(ink, grid)
        boxes, patches = self._patches(ink, grid)
        if not patches:
            return Screen(grid, cells, ink, rgb, tuple(bg))
        H, W = int(np.ceil(grid.ch - 1e-6)), int(np.ceil(grid.cw - 1e-6))
        key = (H, W)
        if self.learned:
            self._learn_cells(ink, grid, boxes, patches, H, W)
        elif key != self.key:
            self._setup(grid, patches)

        for attempt in range(2):
            self._read_cells(rgb, ink, cells, boxes, patches, H, W, key)
            unsure = sum(1 for row in cells for cell in row if not cell.ok)
            if attempt or unsure <= 0.2 * len(patches) or len(patches) < 20 or self.learned:
                break
            # Many unsure: perhaps a different font or size than before. Choose again, once, and
            # keep the new choice only if it fits better.
            saved = (self.sets, self.font, self.fit, self.cache, self.cap_h, self.cap_top, self.left)
            self._note("Many letters unsure: checking whether the font changed")
            self._step("Checking whether the font changed", 0.0)
            self._setup(grid, patches)
            sample = _letters(patches, H, W, 120)
            P = np.stack([self._vector(p, H, W) for p in sample])
            P *= np.sqrt(_weights(H, W))
            old_fit = saved[2]
            if self.sets:
                fs = self.sets[0]
                old_fit = float(np.percentile(fs.distances(P, (P ** 2).sum(axis=1)).min(axis=1), 75))
            self.calibrate(P, (P ** 2).sum(axis=1))
            if self.fit >= old_fit:
                self.sets, self.font, self.fit, self.cache, self.cap_h, self.cap_top, self.left = saved
                break
            self.key = key
            for row in cells:
                for cell in row:
                    cell.ch, cell.ok = " ", True
        flips = []
        if flipped.any():
            for r in range(grid.rows):
                for c in range(grid.cols):
                    x0, y0, x1, y1 = grid.cell_box(r, c)
                    cy, cx = min(flipped.shape[0] - 1, max(0, (y0 + y1) // 2)), min(flipped.shape[1] - 1, max(0, (x0 + x1) // 2))
                    if flipped[cy, cx]:
                        # its colour is the bar's (the letters are holes in it)
                        colour = cells[r][c].colour
                        q = rgb[max(0, y0):y1, max(0, x0):x1].reshape(-1, 3)
                        if q.size:
                            lum = q.astype(np.int32).sum(axis=1)
                            colour = tuple(int(v) for v in q[lum >= np.percentile(lum, 60)].mean(axis=0))
                        flips.append((r, c, colour))
        for r, c in under:
            if r < grid.rows and c < grid.cols:
                cells[r][c].under = True
        if self.sets and self.fit <= FONT_FIT:
            # kept so the next screenshot need only read the cells that changed
            self._last = dict(
                rgb=rgb, ink=ink, raw=raw, flipped=flipped, any_flip=bool(flipped.any()),
                lit=int((raw > INK).sum()), areas=solid_areas(raw > INK), bg16=tuple(bg.astype(np.int16)), grid=grid, key=self.key,
                xs=[int(np.floor(grid.x0 + c * grid.cw + 0.5)) for c in range(grid.cols + 1)],
                ys=[int(np.floor(grid.y0 + r * grid.ch + 0.5)) for r in range(grid.rows + 1)],
                cells=[[c.copy() for c in row] for row in cells], flips=flips,
                has={(b[0], b[1]): True for b in boxes})
        return self._finish(rgb, ink, bg, grid, cells, flips, max(1, len(patches)))

    def _read_cells(self, rgb, ink, cells, boxes, patches, H, W, key):
        todo, rows = [], []
        for i, ((r, c, x0, y0, x1, y1), p) in enumerate(zip(boxes, patches)):
            cell = cells[r][c]
            cell.colour = _colour(rgb, ink, x0, y0, x1, y1)
            cell.inverse = (p > INK).mean() > 0.55
            k = (p.shape, (p >> 5).tobytes())
            hit = self.cache.get(k)
            if hit is not None:
                cell.ch, cell.ok, cell.score, cell.alts, cell.inverse = hit
                continue
            todo.append((i, k))
            rows.append(self._vector(p, H, W))

        if todo:
            P = np.stack(rows)
            sw = np.sqrt(_weights(H, W))
            P *= sw
            p2 = (P ** 2).sum(axis=1)
            if not self.sets or self.key != key:
                self.calibrate(P, p2)
                self.key = key
            results = self._match(P, p2)
            if self.fit > FONT_FIT:
                # None of the fonts here is the terminal's, so no reading can be trusted.
                results = [(ch, False, d, alt) for ch, ok, d, alt in results]
            for n, ((i, k), res) in enumerate(zip(todo, results)):
                r, c = boxes[i][0], boxes[i][1]
                cell = cells[r][c]
                inverse = False
                if cell.inverse and not (res[1] and res[0] in BLOCK_CHARS) and self.fit <= FONT_FIT \
                        and _inverse_space(patches[i]):
                    # a lit cell with nothing in it (a cursor, the end of a bar): matching what's
                    # left round its edges would only find a dot or a dash that isn't there
                    res, inverse = (" ", True, 0.0, ""), True
                elif cell.inverse and not (res[1] and res[0] in BLOCK_CHARS) and self.fit <= FONT_FIT:
                    q = 1.0 - rows[n] / np.maximum(sw, 1e-6)
                    Q = (np.clip(q, 0, 1) * sw)[None]
                    inv = self._match(Q, (Q ** 2).sum(axis=1))[0]
                    if inv[1] or not res[1]:
                        res, inverse = inv, True
                cell.ch, cell.ok, cell.score, cell.alts = res
                cell.inverse = inverse
                self.cache[k] = res + (inverse,)
            if len(self.cache) > 20000:
                self.cache.clear()

    @staticmethod
    def _vector(p, H, W):
        out = np.zeros((H, W), dtype=np.float32)
        h, w = min(H, p.shape[0]), min(W, p.shape[1])
        out[:h, :w] = p[:h, :w]
        peak = out.max()
        if peak > 0:
            out /= peak
        return out.reshape(-1)

    def _match(self, P, p2):
        out = []
        if not self.sets:
            return [("?", False, 1.0, "")] * len(P)
        fs = self.sets[0]
        chars = fs.chars
        parts = [fs.distances(P[i:i + 256], p2[i:i + 256], nudges=True) for i in range(0, len(P), 256)]
        D = np.concatenate([d for d, _ in parts])
        S = np.concatenate([s for _, s in parts])
        order = np.argsort(D, axis=1)
        for i in range(len(P)):
            best = order[i, 0]
            ch = chars[best]
            dbest = float(D[i, best])
            second, dsecond, apart = "", np.inf, 1.0
            for j in order[i, 1:6]:
                if not glyphs.same_meaning(chars[j], ch):
                    second, dsecond, apart = chars[j], float(D[i, j]), float(fs.apart[best, S[i, best] if dbest <= EXACT else CENTRE, j])
                    break
            # Trusted only when clearly nearer this character than the next one, judged against
            # how different those two characters are to begin with.
            ok = dbest <= MAX_DIST and (dsecond - dbest) >= max(MIN_GAP, 0.4 * apart)
            # shading is a fine pattern of dots: anything drawn over it (scanlines, a glow) changes
            # which of the three it looks like, so only a near exact match counts
            if ch in SHADES and dbest > EXACT:
                ok = False
            if ch == learn.UNKNOWN:      # a learned group not named yet
                ch, ok = "?", False
            if second == learn.UNKNOWN:
                second = ""
            out.append((ch, ok, dbest, second))
        return out


def _underlines(cells):
    """On screens that draw lines as underlined spaces, a line that runs into words (headings like
    ____Order System____, CONTACT__DETAILS____) is an underline, not underscores: its cells become
    underlined spaces, so the words read as words. A line with no words touching it stays a line."""
    def letter(cell):
        return cell.ch not in (" ", "_") or not cell.ok
    for row in cells:
        c, n = 0, len(row)
        while c < n:
            if not (row[c].ok and row[c].ch == "_"):
                c += 1
                continue
            end = c
            while end < n and row[end].ok and row[end].ch == "_":
                end += 1
            if (c > 0 and letter(row[c - 1])) or (end < n and letter(row[end])):
                for cell in row[c:end]:
                    cell.ch, cell.under = " ", True
            c = end


def _cursor(cells):
    """The terminal's block cursor: one solid cell on its own (a lit cell with nothing cut out of
    it, or a full block) with no lit cell either side, so not part of a bar or a block graphic.
    It becomes glyphs.CURSOR, which the page draws as a marker where you are typing."""
    for row in cells:
        n = len(row)
        for c, cell in enumerate(row):
            if not ((cell.inverse and cell.ch == " ") or (cell.ok and cell.ch == "█")):
                continue
            lit = False
            for cc in (c - 1, c + 1):
                if 0 <= cc < n and (row[cc].inverse or row[cc].ch in BLOCK_CHARS):
                    lit = True
            if not lit:
                cell.ch, cell.ok, cell.inverse = glyphs.CURSOR, True, False


def _inverse_space(p):
    """True for a lit cell with no letter cut out of it: flipped, it's empty inside (only its edges,
    where the cell may not quite line up with the bar, can be left)."""
    h, w = p.shape
    m = max(1, int(round(min(h, w) * 0.15)))
    inner = p[m:h - m, m:w - m].astype(np.int16)
    lit = p > INK
    if inner.size == 0 or not lit.any():
        return False
    level = int(np.median(p[lit]))
    return float(((level - inner) > max(INK, level // 2)).mean()) < 0.01


def _twins(cells, twins):
    """A digit and a letter that look alike (O and 0 drawn the same in Courier New, or 1 and l a
    close call) are told apart by what is round them. Lower case l only where lower case is about
    (this terminal is upper case); then a digit or letter right next to it decides (110MM, M10,
    ORDER); then the rest of the word. Anywhere else the cell stays unsure, so the original
    pixels show and nothing is guessed."""

    def options(cell):
        if cell.ok and cell.ch in twins:
            return cell.ch + twins[cell.ch]
        if (not cell.ok and cell.score <= MAX_DIST and len(cell.alts) == 1 and cell.ch.isalnum()
                and cell.alts.isalnum() and cell.ch.isdigit() != cell.alts.isdigit()):
            return cell.ch + cell.alts
        return None

    letters = [cell.ch for row in cells for cell in row if cell.ok and cell.ch.isalpha()]
    lower_page = sum(ch.islower() for ch in letters) > 0.2 * max(1, len(letters))

    def kind(cell):
        if not cell.ok:
            return "?"
        return "d" if cell.ch.isdigit() else "a" if cell.ch.isalpha() else "o"

    for row in cells:
        c = 0
        while c < len(row):
            def part(cell):   # letters and digits make a word (E-00 is E, -, 00)
                return cell.ch.isalnum() or not cell.ok
            if not part(row[c]):
                c += 1
                continue
            end = c
            while end < len(row) and part(row[end]):
                end += 1
            word = row[c:end]
            opts = [options(cell) for cell in word]
            if not any(opts):
                c = end
                continue
            todo = {i: o for i, o in enumerate(opts) if o}
            done = {}

            def k(i):
                if i < 0 or i >= len(word):
                    return "o"
                if i in done:
                    return "d" if done[i].isdigit() else "a"
                return "t" if i in todo else kind(word[i])   # t: another one still to decide

            rest = [kind(word[i]) for i in range(len(word)) if i not in todo]
            upper_word = not any(word[i].ok and word[i].ch.islower() for i in range(len(word)) if i not in todo)
            # 1. lower case letters only where lower case is about
            for i, o in list(todo.items()):
                low = [ch for ch in o if ch.islower()]
                dig = [ch for ch in o if ch.isdigit()]
                if low and dig and upper_word and not lower_page and len(o) == 2:
                    done[i] = dig[0]
                    del todo[i]
            # 2. a digit or letter right next to it, again until nothing changes
            changed = True
            while changed and todo:
                changed = False
                for i, o in list(todo.items()):
                    near = (k(i - 1), k(i + 1))
                    if "?" in near:
                        continue
                    want = "d" if "d" in near else "a" if "a" in near else None
                    pick = next((ch for ch in o if (ch.isdigit() if want == "d" else ch.isalpha())), None) if want else None
                    if pick:
                        done[i] = pick
                        del todo[i]
                        changed = True
            # 3. the rest of the word, if it is all one kind and nothing in it is unsure
            for i, o in todo.items():
                pick = None
                if "?" not in rest and rest:
                    if "d" in rest and "a" not in rest:
                        pick = next((ch for ch in o if ch.isdigit()), None)
                    elif "a" in rest and "d" not in rest:
                        pick = next((ch for ch in o if ch.isalpha()), None)
                if pick:
                    done[i] = pick
                else:
                    cell = word[i]
                    cell.ok = False
                    cell.alts = o.replace(cell.ch, "", 1)
            for i, ch in done.items():
                word[i].ch, word[i].ok = ch, True
            c = end


def _letters(patches, H, W, n):
    """Up to n cells spread over the screen, leaving out box lines and blocks (which fit any font)."""
    keep = []
    for p in patches:
        on = p > max(INK, p.max() * 0.35)
        ys = np.nonzero(on.any(axis=1))[0]
        xs = np.nonzero(on.any(axis=0))[0]
        if ys.size and (ys[-1] - ys[0] + 1) < 0.92 * H and (xs[-1] - xs[0] + 1) < 0.92 * W:
            keep.append(p)
    if len(keep) < 5:
        keep = patches
    return keep[::max(1, len(keep) // n)]


def _dashes(cells):
    """A box line and a dash can be the same picture: next to other line pieces it is a line."""
    lines = set("─┌┐└┘├┤┬┴┼╒╕╘╛")
    dashy = set("-−–─")
    for row in cells:
        # a row of dashes where each could be a hyphen or a line (Courier New) is a rule either
        # way: read them all as the commonest guess
        c = 0
        while c < len(row):
            end = c
            while end < len(row) and row[end].ch in dashy and (row[end].ok or row[end].alts in dashy or row[end].alts in "→←"):
                end += 1
            if end - c >= 3 and any(not cell.ok for cell in row[c:end]):
                run = [cell.ch for cell in row[c:end]]
                pick = max(set(run), key=run.count)
                for cell in row[c:end]:
                    cell.ch, cell.ok = pick, True
            c = max(end, c + 1)
    for row in cells:
        for c, cell in enumerate(row):
            if cell.ch in "─–—":
                left = row[c - 1].ch if c > 0 else " "
                right = row[c + 1].ch if c + 1 < len(row) else " "
                cell.ch = "─" if (left in lines or left in "─–—") and (right in lines or right in "─–—") or \
                    (left in lines or right in lines) else "–"


def _colour(rgb, ink, x0, y0, x1, y1):
    p = ink[max(0, y0):y1, max(0, x0):x1]
    q = rgb[max(0, y0):y1, max(0, x0):x1]
    m = p >= p.max() * 0.7
    if not m.any():
        return (0, 0, 0)
    c = q[m].mean(axis=0)
    return (int(c[0]), int(c[1]), int(c[2]))
