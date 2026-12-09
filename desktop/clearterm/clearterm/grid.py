"""Finds the terminal's character grid in a screenshot and cuts it into cells.

A terminal draws every character in a fixed-size cell. The gaps between letters line up on the cell
edges, so folding the amount of ink in each pixel column by a guessed cell width shows a clear
empty stripe only when the guess is right. The same is done for rows. Nothing here assumes 80 x 25:
any cell size from 5 to 40 pixels wide is tried, in steps of 0.05 px so scaled windows still work.
"""
from dataclasses import dataclass

import numpy as np

INK = 40  # a pixel this far from the background colour counts as ink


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
    return np.abs(rgb.astype(np.int16) - bg.astype(np.int16)).max(axis=2).astype(np.uint8)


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
    m = mask if axis == 0 else mask.T
    run = np.zeros(m.shape[1], dtype=np.int32)
    runs = np.zeros(m.shape, dtype=np.int32)
    for i in range(m.shape[0]):
        run = np.where(m[i], run + 1, 0)
        runs[i] = run
    # spread each run's full length back over the run
    full = runs.copy()
    for i in range(m.shape[0] - 2, -1, -1):
        full[i] = np.where(m[i] & m[i + 1], full[i + 1], full[i])
    out = m & (full < limit)
    return out if axis == 0 else out.T


def refine_rows(mask, coarse):
    """Fine-tune the row height from where each line of text starts, and put the row edges in the
    middle of the gap between lines."""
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
    for period in np.arange(max(6.0, coarse - 1.5), coarse + 1.5, 0.01):
        k = np.rint((tops - tops[0]) / period)
        r = tops - tops[0] - k * period
        med = np.median(r)
        cost = np.minimum(np.abs(r - med), 1.0).sum()
        if best is None or cost < best[0] - 1e-9:
            best = (cost, period, tops[0] + med)
    cost, period, top = best
    # where the gap between lines falls, as a fraction of a row, from the folded ink profile
    bins = max(8, int(round(period * 2)))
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
