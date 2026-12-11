"""Finds the terminal's character grid in a screenshot and cuts it into cells.

A terminal draws every character in a fixed-size cell. The gaps between letters line up on the cell
edges, so folding the amount of ink in each pixel column by a guessed cell width shows a clear
empty stripe only when the guess is right. The same is done for rows. Nothing here assumes 80 x 25:
any cell size from 5 to 40 pixels wide is tried, in steps of 0.05 px so scaled windows still work.
"""
from dataclasses import dataclass

import numpy as np

INK = 40  # a pixel this far from the background colour counts as ink
UNINVERT_BOX = (7, 21)  # the box uninvert() looks round each pixel with (rows, columns)


@dataclass
class Grid:
    x0: float  # left edge of column 0, in pixels
    y0: float  # top edge of row 0
    cw: float  # cell width
    ch: float  # cell height
    cols: int
    rows: int

    def cell_box(self, row, col):
        x = int(np.floor(self.x0 + col * self.cw + 0.5))
        y = int(np.floor(self.y0 + row * self.ch + 0.5))
        return (x, y, int(np.floor(self.x0 + (col + 1) * self.cw + 0.5)),
                int(np.floor(self.y0 + (row + 1) * self.ch + 0.5)))


def background(rgb):
    """The most common colour, which on a terminal is the background (usually black)."""
    small = rgb[::4, ::4].reshape(-1, 3) // 16
    keys = (small[:, 0].astype(np.int32) << 8) | (small[:, 1].astype(np.int32) << 4) | small[:, 2]
    mode = np.bincount(keys).argmax()
    sel = keys == mode
    return rgb[::4, ::4].reshape(-1, 3)[sel].mean(axis=0)


def ink_of(rgb, bg):
    """How far each pixel is from the background, 0-255 (the brightest channel difference)."""
    if rgb.dtype != np.uint8:
        return np.abs(rgb.astype(np.int16) - bg.astype(np.int16)).max(axis=2).astype(np.uint8)
    # a lookup table per channel: the same numbers as the sum above, several times quicker
    v = np.arange(256, dtype=np.int16)
    b = bg.astype(np.int16)
    out = np.abs(v - b[0]).astype(np.uint8)[rgb[:, :, 0]]
    np.maximum(out, np.abs(v - b[1]).astype(np.uint8)[rgb[:, :, 1]], out=out)
    np.maximum(out, np.abs(v - b[2]).astype(np.uint8)[rgb[:, :, 2]], out=out)
    return out


def _box_mean(a, kh, kw):
    """The mean of a 0/1 mask over a kh x kw box round each pixel (edges count as 0)."""
    h, w = a.shape
    y0 = np.clip(np.arange(h) - kh // 2, 0, h)
    y1 = np.clip(np.arange(h) + kh - kh // 2, 0, h)
    x0 = np.clip(np.arange(w) - kw // 2, 0, w)
    x1 = np.clip(np.arange(w) + kw - kw // 2, 0, w)
    # sum down, then across, in whole numbers: exact, and much quicker than a full table of sums
    c = np.zeros((h + 1, w), dtype=np.int32)
    np.cumsum(a, axis=0, dtype=np.int32, out=c[1:])
    rows = c[y1] - c[y0]
    r = np.zeros((h, w + 1), dtype=np.int32)
    np.cumsum(rows, axis=1, dtype=np.int32, out=r[:, 1:])
    return (r[:, x1] - r[:, x0]) / float(kh * kw)


def _solid_areas(solid, min_run):
    """Bounding boxes (y0, x0, y1, x1, exclusive) of the joined-up areas of a mask, from its runs."""
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs = []          # (y, x0, x1, id)
    prev = []
    for y in range(solid.shape[0]):
        row = solid[y]
        if not row.any():
            prev = []
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        cur = []
        for a, b in zip(starts, ends):
            if b - a < min_run:
                continue
            rid = len(runs)
            parent[rid] = rid
            runs.append((y, a, b, rid))
            for (pa, pb, pid) in prev:
                if pa < b and a < pb:
                    ra, rb = find(rid), find(pid)
                    if ra != rb:
                        parent[ra] = rb
            cur.append((a, b, rid))
        prev = cur
    boxes = {}
    for y, a, b, rid in runs:
        r = find(rid)
        if r in boxes:
            y0, x0, y1, x1 = boxes[r]
            boxes[r] = (min(y0, y), min(x0, a), max(y1, y + 1), max(x1, b))
        else:
            boxes[r] = (y, a, y + 1, b)
    return list(boxes.values())


def solid_areas(lit):
    """The areas of a 0/1 picture that are mostly lit (letters cover a third of their cells at most,
    so such an area is a bar or a block), before they are grown back to their edges."""
    kh, kw = UNINVERT_BOX
    solid = _box_mean(lit, kh, kw) >= 0.62
    if not solid.any():
        return []
    return _solid_areas(solid, kw)


def _bar_rows(area, kw):
    """Where the bar is in each pixel row of a lit area: its lit runs joined over the dark gaps of
    letters, kept where long. Two bars of different widths one above the other join into one area,
    and only the bars are flipped, not the box round both. A letter at the very end of a bar (an
    underscore in its first cell, say) leaves a dark gap at the area's edge, which counts as bar."""
    out = np.zeros_like(area)
    w = area.shape[1]
    gap, need = kw // 2, 2 * kw
    for y in range(area.shape[0]):
        row = area[y]
        if not row.any():
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        segs = []
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        a, b = starts[0], ends[0]
        for s0, e0 in zip(starts[1:], ends[1:]):
            if s0 - b <= gap:
                b = e0
                continue
            segs.append([a, b])
            a, b = s0, e0
        segs.append([a, b])
        if segs[0][0] <= gap:
            segs[0][0] = 0
        if segs[-1][1] >= w - gap:
            segs[-1][1] = w
        for a, b in segs:
            if b - a >= need:
                out[y, a:b] = True
    return out


def uninvert(ink, threshold=INK):
    """Reverse video (light bars or cells with dark letters, as on header bars and chosen rows)
    flipped back to light letters on the background, so the rest of ClearTerm sees ordinary text.
    Returns (ink, mask): mask is True where the picture was flipped. Solid areas with no letters in
    them (block graphics like ████) are left alone."""
    lit = ink > threshold
    h, w = ink.shape
    mask = np.zeros_like(lit)
    if lit.mean() < 0.02:
        return ink, mask
    # letters cover a third of their cells at most, so an area mostly lit is a bar or a block
    kh, kw = UNINVERT_BOX
    solid = _box_mean(lit, kh, kw) >= 0.62
    if not solid.any():
        return ink, mask
    areas = _solid_areas(solid, kw)
    if not areas:
        return ink, mask
    out = ink
    for (y0, x0, y1, x1) in areas:
        # the box filter shaved kh/2, kw/2 off each edge: grow back while the edge is still lit
        for _ in range(kh // 2 + 1):
            if y0 > 0 and lit[y0 - 1, x0:x1].mean() > 0.4:
                y0 -= 1
            if y1 < h and lit[y1, x0:x1].mean() > 0.4:
                y1 += 1
        for _ in range(kw // 2 + 1):
            if x0 > 0 and lit[y0:y1, x0 - 1].mean() > 0.35:
                x0 -= 1
            if x1 < w and lit[y0:y1, x1].mean() > 0.35:
                x1 += 1
        if y1 - y0 < 6 or x1 - x0 < 2 * kw:
            continue
        area = lit[y0:y1, x0:x1]
        # letters in it? (dark lines right across are only the gaps between block characters)
        hole = ~area[2:-2, 2:-2]
        hole[hole.mean(axis=1) > 0.9, :] = False
        hole[:, hole.mean(axis=0) > 0.9] = False
        if hole.sum() < max(30, 0.0015 * area.size):   # thin letters (Courier New) leave few holes
            continue  # no letters in it: block graphics, leave them be
        if out is ink:
            out = ink.copy()
        region = ink[y0:y1, x0:x1].astype(np.int16)
        level = int(np.median(region[area]))
        bar = _bar_rows(area, kw)
        flipped = np.clip(level - region, 0, 255).astype(np.uint8)
        out[y0:y1, x0:x1] = np.where(bar, flipped, ink[y0:y1, x0:x1])
        mask[y0:y1, x0:x1] = bar
    return out, mask


def _fold(profile, period, bins):
    x = np.arange(profile.size, dtype=np.float64)
    phase = ((x / period) % 1.0 * bins).astype(np.int64) % bins
    acc = np.bincount(phase, weights=profile, minlength=bins)
    cnt = np.bincount(phase, minlength=bins).astype(np.float64)
    return acc / np.maximum(cnt, 1)


def find_period(profile, lo, hi, step=0.05):
    """The cell size (and where a cell edge falls) that best explains the gaps in an ink profile."""
    profile = profile.astype(np.float64)
    if profile.sum() <= 0:
        return None
    best = []
    for period in np.arange(lo, hi, step):
        if period * 3 > profile.size:
            break
        f = _fold(profile, period, bins=int(period))
        # smooth round the circle so one lucky empty bin doesn't win
        s = (np.roll(f, 1) + 2 * f + np.roll(f, -1)) / 4
        score = s.min() / (s.mean() + 1e-9)
        best.append((score, period, int(s.argmin()), f))
    if not best:
        return None
    scores = np.array([b[0] for b in best])
    periods = np.array([b[1] for b in best])
    i = int(scores.argmin())
    # A multiple of the true size also shows a gap (and its minimum is biased low), so prefer a
    # whole fraction of the winner when that is nearly as good.
    for k in (4, 3, 2):
        sub = periods[i] / k
        near = np.nonzero(np.abs(periods - sub) <= 0.3)[0]
        if near.size:
            j = near[scores[near].argmin()]
            if scores[j] <= scores[i] + 0.15:
                i = int(j)
                break
    score, period, phase_bin, f = best[i]
    s = (np.roll(f, 1) + 2 * f + np.roll(f, -1)) / 4
    thr = s.min() + 0.25 * (s.mean() - s.min())
    n = len(s)
    left = phase_bin
    while s[(left - 1) % n] <= thr and (phase_bin - left) < n // 2:
        left -= 1
    right = phase_bin
    while s[(right + 1) % n] <= thr and (right - phase_bin) < n // 2:
        right += 1
    mid = ((left + right) / 2.0 + 0.5) / n
    return period, (mid % 1.0) * period, score


def find_grid(ink, threshold=INK):
    """A Grid for an ink image, or None if no regular text grid can be seen."""
    mask = ink > threshold
    if mask.sum() < 50:
        return None
    h, w = mask.shape
    colp = mask.sum(axis=0)
    rowp = mask.sum(axis=1)
    cx = find_period(colp, 5.0, 40.0)
    ry = find_period(rowp, 8.0, 64.0)
    if not cx or not ry:
        return None
    cw, x0, _ = cx
    ch, y0, _ = ry
    x0 = refine_cols(mask, cw, x0)
    fine = refine_rows(mask, ch)
    if fine:
        ch, y0 = fine
    if ch < cw * 0.9:  # cells are taller than wide; something went wrong
        return None
    cols = int((w - x0) // cw)
    rows = int((h - y0) // ch)
    return Grid(x0, y0, cw, ch, cols, rows)


def _drop_long_runs(mask, limit, axis):
    """Mask without straight runs longer than `limit` along `axis` (box-drawing lines)."""
    # each line of pixels along `axis`, with a gap either end, laid end to end
    t = mask.T if axis == 0 else mask
    n, length = t.shape
    padded = np.zeros((n, length + 2), dtype=np.int8)
    padded[:, 1:-1] = t
    flat = padded.reshape(-1)
    d = np.diff(flat)
    starts = np.nonzero(d == 1)[0] + 1
    ends = np.nonzero(d == -1)[0] + 1
    long = (ends - starts) >= limit
    if not long.any():
        return mask.copy()
    mark = np.zeros(flat.size + 1, dtype=np.int32)
    np.add.at(mark, starts[long], 1)
    np.add.at(mark, ends[long], -1)
    gone = (np.cumsum(mark[:-1]) > 0).reshape(n, length + 2)[:, 1:-1]
    gone = gone.T if axis == 0 else gone
    return mask & ~gone


def refine_rows(mask, coarse, fixed=False):
    """Fine-tune the row height from where each line of text starts, and put the row edges in the
    middle of the gap between lines. With fixed, the height stays as given."""
    clean = _drop_long_runs(mask, max(4, int(coarse * 0.8)), 0)
    rowp = clean.sum(axis=1)
    on = rowp > 0
    tops = np.nonzero(on & ~np.concatenate(([False], on[:-1])))[0]
    ends = np.nonzero(on & ~np.concatenate((on[1:], [False])))[0]
    heights = ends - tops + 1
    tops = tops[heights >= 0.6 * np.median(heights)]  # leave out lines of dashes and the like
    if tops.size < 3:
        return None
    best = None
    periods = [float(coarse)] if fixed else np.arange(max(6.0, coarse - 1.5), coarse + 1.5, 0.01)
    for period in periods:
        k = np.rint((tops - tops[0]) / period)
        r = tops - tops[0] - k * period
        med = np.median(r)
        cost = np.minimum(np.abs(r - med), 1.0).sum()
        if best is None or cost < best[0] - 1e-9:
            best = (cost, period, tops[0] + med)
    cost, period, top = best
    # where the gap between lines falls, as a fraction of a row, from the folded ink profile
    # one bin a pixel: finer bins leave every other one empty on a whole-pixel row height,
    # and those empty bins look like gaps between lines
    bins = max(6, int(round(period)))
    ys = np.arange(rowp.size, dtype=np.float64)
    phase = (((ys - top) / period) % 1.0 * bins).astype(np.int64) % bins
    occ = np.bincount(phase, weights=(rowp > 0).astype(np.float64), minlength=bins)
    free = occ <= occ.max() * 0.02
    if free.all() or not free.any():
        return period, top % period
    # the longest run of free bins, round the circle
    run, best_run, best_end = 0, 0, 0
    for j in range(2 * bins):
        if free[j % bins]:
            run += 1
            if run > best_run:
                best_run, best_end = run, j
        else:
            run = 0
    best_run = min(best_run, bins)
    mid = (best_end - (best_run - 1) / 2.0 + 0.5) / bins
    return period, (top + mid * period) % period


def refine_cols(mask, cw, x0):
    """Move the column edges to where they cross the least ink (box lines left out)."""
    clean = _drop_long_runs(mask, max(4, int(cw * 1.5)), 1)
    colp = clean.sum(axis=0).astype(np.float64)
    w = colp.size
    costs = []
    offs = np.arange(0, cw, 0.1)
    for off in offs:
        b = np.rint(off + cw * np.arange(0, int(w / cw) + 1)).astype(np.int64)
        b = b[(b >= 0) & (b < w)]
        costs.append(colp[b].sum())
    costs = np.array(costs)
    low = costs <= costs.min() + 1e-9
    # middle of the longest run of equally good offsets, round the circle
    n = len(offs)
    run, best_run, best_end = 0, 0, 0
    for j in range(2 * n):
        if low[j % n]:
            run += 1
            if run > best_run:
                best_run, best_end = run, j
        else:
            run = 0
    best_run = min(best_run, n)
    mid = best_end - (best_run - 1) / 2.0
    return (mid % n) * 0.1


def still_fits(grid, ink, threshold=INK):
    """Quick check that a grid found earlier still lines up with this screenshot's text."""
    mask = ink > threshold
    rowp = mask.sum(axis=1).astype(np.float64)
    colp = mask.sum(axis=0).astype(np.float64)
    if rowp.sum() == 0:
        return True

    def ratio(profile, start, step, count):
        idx = np.floor(start + step * np.arange(count + 1) + 0.5).astype(np.int64)
        idx = idx[(idx >= 0) & (idx < profile.size)]
        on = profile[profile > 0]
        if not idx.size or not on.size:
            return 0.0
        return profile[idx].mean() / on.mean()

    # rows: edges must fall in the gaps between lines (box lines down the side are allowed for)
    clean_rows = _drop_long_runs(mask, max(4, int(grid.ch * 0.8)), 0).sum(axis=1).astype(np.float64)
    return ratio(clean_rows, grid.y0, grid.ch, grid.rows) < 0.2


def _scores(profile, lo, hi, step=0.05):
    profile = profile.astype(np.float64)
    out = []
    for period in np.arange(lo, hi, step):
        if period * 3 > profile.size:
            break
        f = _fold(profile, period, bins=int(period))
        sm = (np.roll(f, 1) + 2 * f + np.roll(f, -1)) / 4
        out.append((sm.min() / (sm.mean() + 1e-9), period))
    return out


def candidate_periods(profile, lo, hi, count=4):
    """A few likely cell sizes: the best local minima of the gap score, and whole fractions of them."""
    sc = _scores(profile, lo, hi)
    if not sc:
        return []
    vals = np.array([v for v, _ in sc])
    pers = np.array([p for _, p in sc])
    minima = [i for i in range(len(vals)) if (i == 0 or vals[i] <= vals[i - 1]) and (i == len(vals) - 1 or vals[i] <= vals[i + 1])]
    minima.sort(key=lambda i: vals[i])
    picked = []
    for i in minima:
        p = pers[i]
        if all(abs(p - q) > 0.6 for q in picked):
            picked.append(p)
        if len(picked) >= count:
            break
    extra = []
    for p in picked:
        for k in (2, 3):
            sub = p / k
            if sub >= lo:
                near = np.nonzero(np.abs(pers - sub) <= 0.3)[0]
                if near.size:
                    q = pers[near[vals[near].argmin()]]
                    if all(abs(q - r) > 0.6 for r in picked + extra):
                        extra.append(q)
    return picked + extra


def grid_candidates(ink, threshold=INK, limit=24):
    """Possible grids, most likely first, for the reader to try its fonts on."""
    mask = ink > threshold
    if mask.sum() < 50:
        return []
    h, w = mask.shape
    best = find_grid(ink, threshold)
    if best:
        cw = refine_width(mask, best.cw)
        if abs(cw - best.cw) > 0.004:
            x0 = refine_cols(mask, cw, 0.0)
            best = Grid(x0, best.y0, cw, best.ch, int((w - x0) // cw), int((h - best.y0) // best.ch))
    out = [best] if best else []

    def whole_too(g):
        """The same grid at the nearest whole cell size: a terminal's cells are whole pixels, and
        the gaps between letters (or bits of box lines) can mislead by a fraction of a pixel,
        which adds up over a screen. The font check picks the better one."""
        if len(out) >= limit:
            return
        cw, x0 = g.cw, g.x0
        whole = float(round(g.cw))
        if 0.004 < abs(g.cw - whole) <= 0.5:
            cw, x0 = whole, refine_cols(mask, whole, 0.0)
        # both whole heights either side when it's anywhere near half way: letters taller than
        # capitals (/, brackets, accents) on some lines can pull the measured height by most of
        # a pixel
        heights = [float(round(g.ch))]
        frac = g.ch - np.floor(g.ch)
        if 0.2 <= frac <= 0.8:
            heights = sorted([float(np.floor(g.ch)), float(np.ceil(g.ch))], key=lambda v: abs(v - g.ch))
        at = out.index(g)
        for whole in heights:
            ch, y0 = g.ch, g.y0
            if 0.004 < abs(g.ch - whole):
                fine = refine_rows(mask, whole, fixed=True)
                if fine:
                    ch, y0 = fine
            if (cw, ch) != (g.cw, g.ch) and len(out) < limit:
                # tried first, so it wins a tie
                out.insert(at, Grid(x0, y0, cw, ch, int((w - x0) // cw), int((h - y0) // ch)))
                at += 1

    if best:
        whole_too(best)
    colp = mask.sum(axis=0)
    rowp = mask.sum(axis=1)
    widths = candidate_periods(colp, 5.0, 40.0, count=6)
    heights = []
    for ch in candidate_periods(rowp, 8.0, 64.0, count=4):
        fine = refine_rows(mask, ch)
        if fine and all(abs(fine[0] - q[0]) > 0.6 for q in heights):
            heights.append(fine)
    combos = []
    for wi, cw in enumerate(widths):
        for hi, (ch, y0) in enumerate(heights):
            ratio = ch / cw
            if 1.3 <= ratio <= 3.6:
                combos.append((wi + hi, cw, ch, y0))
    combos.sort(key=lambda c: c[0])
    for _, cw, ch, y0 in combos:
        cw = refine_width(mask, cw)
        if abs(ch - round(ch)) <= 0.08:
            ch = float(round(ch))
        x0 = refine_cols(mask, cw, 0.0)
        g = Grid(x0, y0, cw, ch, int((w - x0) // cw), int((h - y0) // ch))
        if all(abs(g.cw - o.cw) > 0.3 or abs(g.ch - o.ch) > 0.3 for o in out):
            out.append(g)
            whole_too(g)
        if len(out) >= limit:
            break
    return out


def _boundary_cost(colp, cw, off):
    b = np.floor(off + cw * np.arange(0, int(colp.size / cw) + 1) + 0.5).astype(np.int64)
    b = b[(b >= 0) & (b < colp.size)]
    return colp[b].sum()


def refine_width(mask, cw):
    """Fine-tune a cell width so the column edges stay in the gaps right across the screen
    (an error of 0.05 px is 4 px by column 80). Whole numbers win a near tie: most terminals use them."""
    clean = _drop_long_runs(mask, max(4, int(cw * 1.5)), 1)
    colp = clean.sum(axis=0).astype(np.float64)
    best = None
    for c in np.arange(cw - 0.15, cw + 0.151, 0.01):
        costs = [_boundary_cost(colp, c, off) for off in np.arange(0, c, 0.25)]
        cost = min(costs)
        if best is None or cost < best[0]:
            best = (cost, c)
    c = best[1]
    whole = float(round(c))
    if abs(c - whole) <= 0.15:
        costs = [_boundary_cost(colp, whole, off) for off in np.arange(0, whole, 0.25)]
        if min(costs) <= best[0] * 1.15 + 1:
            return whole
    return float(c)
