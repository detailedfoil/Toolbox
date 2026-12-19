"""Geometry for a fixed-pitch, green-on-black wIntegrate display.

The toolbar and the status line belong to the host application. Only the dark
terminal canvas is passed to the reader. No window contents are logged here.
"""
from dataclasses import replace

import numpy as np

from .grid import Grid, INK


def is_target(title):
    return title.casefold().split(":", 1)[0].strip() == "wintegrate"


def viewport(rgb):
    """Bounding rectangle of the dark client, or the original client when unsure."""
    h, w = rgb.shape[:2]
    full = (0, 0, w, h)
    if min(h, w) < 120:
        return full
    black = (rgb[:, ::6].max(axis=2) < 42).mean(axis=1) > .35
    ys = np.flatnonzero(black)
    if not ys.size or ys[-1] - ys[0] < h * .65 or black.mean() < .50:
        return full
    top, end = int(ys[0]), int(ys[-1]) + 1
    cols = (rgb[top:end:6].max(axis=2) < 42).mean(axis=0) > .35
    xs = np.flatnonzero(cols)
    if not xs.size or xs[-1] - xs[0] < w * .7:
        return full
    return int(xs[0]), top, int(xs[-1]) + 1, end


def menu_grid(raw):
    """Two full-width rules 20 rows apart identify an 80 by 24 menu.

    Only take this shortcut with both rules and an occupied first/last row.
    Measure pitch between rules, including blank rows in a sparse menu.
    """
    h, w = raw.shape
    mask = raw > 58
    # Ignore single-pixel window-edge antialiasing in the geometry test.
    mask[:, [0, -1]] = False
    mask[[0, -1], :] = False
    level = mask.sum(axis=1)
    # A bar alone can fill nearly half a narrow window. A separator
    # also has ink on both sides of that bar.
    wide = np.flatnonzero((level > .43 * w) & mask[:, :w//4].any(axis=1)
                          & mask[:, -(w//4):].any(axis=1))
    if not wide.size:
        return None
    bands = np.split(wide, np.flatnonzero(np.diff(wide) > 1) + 1)
    rules = []
    for band in bands:
        if len(band) > 9:
            continue
        y = int(band[level[band].argmax()])
        xs = np.flatnonzero(mask[y])
        if xs[-1] - xs[0] > .60 * w:
            rules.append((y, int(xs[0]), int(xs[-1]) + 1))
    if len(rules) < 2:
        return None
    y1, a, b = rules[0]
    y2, l, r = rules[-1]
    if abs(a - l) > 3 or abs(b - r) > 3:
        return None
    ch = (y2 - y1) / 20
    cw = round((b - a) / 80, 1)
    # A one-pixel difference between two thick rules is measurement noise
    # when both axes support the native integer pitch.
    if abs(ch - round(ch)) <= .051 and abs(ch - 2.25 * round(cw)) <= .051:
        ch = float(round(ch))
        if abs(cw - round(cw)) < .11:
            cw = float(round(cw))
    # At fractional zoom, rounding a cell width to 0.1 pixel can move
    # the final character by four pixels. Test the 12 by 27 font's aspect
    # ratio against both rules before using the same zoom on both axes.
    zoom = round(ch / 27, 2)
    if abs(ch - 27 * zoom) <= .051 and abs(b - a - 80 * 12 * zoom) <= 5:
        cw, ch = 12 * zoom, 27 * zoom
    elif a <= 4 and w - b <= 4 and abs(w - ch * 80 / 2.25) <= 5:
        cw = ch / 2.25
    if not (5 <= cw <= 32 and 1.55 <= ch / cw <= 2.8):
        return None
    x0 = (a + b - cw * 80) / 2
    y0 = y1 - 1.5 * ch
    if abs(x0) < 1:
        x0 = 0.
    if abs(y0) < 1:
        y0 = 0.
    if x0 < -3 or y0 < 0 or x0 + cw * 80 > w + 3 or y0 + ch * 24 > h + 1:
        return None
    ys, xs = np.flatnonzero(level), np.flatnonzero(mask.any(axis=0))
    if (not -.08 * ch <= ys[0] - y0 <= .42 * ch or
            not 23.4 * ch <= ys[-1] - y0 <= 24 * ch or
            xs[0] < x0 - 2 or xs[-1] > x0 + cw * 80 + 1):
        return None
    # Most intervening row boundaries must really fall in whitespace.
    seams = np.rint(y0 + ch * np.arange(4, 24)).astype(int)
    if np.count_nonzero(level[seams] > .06 * w) > 3:
        return None
    return Grid(x0, y0, cw, ch, 80, 24)


def bars(raw, grid):
    """Reverse dark lettering one row at a time. Adjacent bars can have different
    brightnesses. A dense line of ordinary text must never become a bar."""
    ink = raw.copy()
    flips = np.zeros_like(raw, dtype=bool)
    xs = np.rint(grid.x0 + np.arange(grid.cols + 1) * grid.cw).astype(int).clip(0, raw.shape[1])
    for row in range(grid.rows):
        _, y, _, end = grid.cell_box(row, 0)
        band = raw[y:end]
        if band.size == 0:
            continue
        n = max(1, int(grid.ch * .10))
        # A reverse background reaches across the top AND bottom of the cell.
        edge = (band[:n].max(0) > INK) & (band[-n:].max(0) > INK)
        if edge.sum() < grid.cw * 2:
            continue
        prefix = np.r_[0, edge.cumsum()]
        marked = np.diff(prefix[xs.clip(0, len(edge))]) > .72 * grid.cw
        runs = np.diff(np.r_[0, marked, 0])
        for start, stop in zip(np.flatnonzero(runs == 1), np.flatnonzero(runs == -1)):
            if stop - start < 3:
                continue
            left, right = xs[start], xs[stop]
            area = band[:, left:right]
            threshold = np.percentile(area, 85)
            if (area > threshold * .5).mean() < .54 or (area < threshold * .25).sum() < 8:
                continue
            ink[y:end, left:right] = (threshold - area).clip(0, 255).astype(np.uint8)
            flips[y:end, left:right] = True
    return ink, flips


def _unit(arr):
    return arr / np.maximum(np.linalg.norm(arr, axis=1, keepdims=True), 1.e-6)


def _templates():
    from .bitmap import GLYPHS
    refs = np.array([list(v) for v in GLYPHS.values()], dtype=np.float32)
    return np.array(list(GLYPHS)), _unit(refs)


LABELS, REFS = _templates()


def _features(ink, grid):
    """Resample the whole grid once, avoiding a one-pixel jump every few cells
    at fractional zoom. Normalise brightness separately for each cell."""
    from PIL import Image
    x, y = grid.x0, grid.y0
    box = (x, y, x + grid.cw * grid.cols, y + grid.ch * grid.rows)
    # An affine sample respects half-pixel offsets even for 1:1 scaling.
    image = Image.fromarray(ink).transform(
        (grid.cols * 12, grid.rows * 27), Image.Transform.EXTENT, box, Image.Resampling.BILINEAR)
    samples = np.asarray(image).reshape(grid.rows, 27, grid.cols, 12)
    samples = samples.transpose(0, 2, 1, 3).reshape(-1, 27, 12).astype(np.float32)
    peak = samples[:, 2:-1, 1:-1].max((1, 2))
    ids = np.flatnonzero(peak >= INK)
    features = samples[ids] / peak[ids, None, None]
    features = np.clip((features - .18) * 1.5, 0, 1)
    features[:, :2] = 0
    features[:, :, [0, -1]] *= .5
    return ids, _unit(features.reshape(-1, 324))


def _evaluate(raw, grid):
    ink, flips = bars(raw, grid)
    ids, features = _features(ink, grid)
    scores = np.einsum("ik,jk->ij", features, REFS)
    winner = scores.argmax(axis=1)
    letters = LABELS[winner]
    rows = np.arange(len(ids))
    best = scores[rows, winner]
    scores[rows, winner] = -1
    margin = best - scores.max(axis=1)
    text = ~np.isin(letters, list("-=.,:"))
    quality = float(np.median(best[text])) if text.sum() >= 10 else 0.
    return quality, grid, ink, flips, ids, best, margin, letters, text


def recognise(rgb, raw, grid):
    """Recognise only when *many* non-rule glyphs match the same bitmap font.
    Local confidence is checked separately so dubious words keep their pixels.
    """
    from .ocr import Cell, Screen, _cursor
    result = _evaluate(raw, grid)
    # A fractional offset can turn a D into an O when the window is scaled.
    # Align the whole screen, never move an individual cell to make it match.
    if .86 <= result[0] < .991:
        for step in (.50, .25):
            for axis in ("x0", "y0"):
                base = result[1]
                for delta in (-step, step):
                    shift = getattr(base, axis) + delta
                    if shift < (-3 if axis == "x0" else 0):
                        continue
                    trial = _evaluate(raw, replace(base, **{axis: shift}))
                    if trial[0] > result[0]:
                        result = trial
    quality, grid, ink, flips, ids, best, margin, letters, text = result
    if quality < .98:
        return None
    accepted = (best >= .958) & (margin >= .006)
    # Ambiguous shapes require both a clean match and a clear winner.
    twins = np.isin(letters, list("OD0oIil1BS58Z2"))
    accepted &= ~twins | (best >= .979)
    matched = accepted & text
    if (matched.sum() < max(10, .70 * text.sum()) or accepted.mean() < .75 or
            np.unique(letters[matched]).size < 6):
        return None
    cells = [[Cell() for _ in range(grid.cols)] for _ in range(grid.rows)]
    for i, pos in enumerate(ids):
        r, c = divmod(int(pos), grid.cols)
        x, y, x1, y1 = grid.cell_box(r, c)
        inv = bool(flips[(y+y1)//2, (x+x1)//2])
        x = max(0, x)
        peak = int(raw[y:y1, x:x1].max())
        ch, ok = str(letters[i]), bool(accepted[i])
        if not ok:
            from .learn import shape_char
            patch = ink[y:y1, x:x1].astype(np.float32)
            patch /= max(1, patch.max())
            # Ignore the antialiased edge of an inverse bar for line detection.
            if inv and patch.shape[1] > 5:
                patch = patch[:, 1:-1]
            shape = shape_char(patch)
            if shape is not None and shape not in ("_", "─"):
                ch, ok = shape, True
            elif ch == "-" and shape == "─" and margin[i] > .20:
                ch, ok = "-", True
        if not ok and (raw[y:y1, x:x1] > .75 * peak).mean() > .97:
            ch, ok, inv = " ", True, True
        cells[r][c] = Cell(ch if ok else "?", ok, float(1 - best[i]), (0, peak, 0), inv)
    _cursor(cells)
    return Screen(grid, cells, ink, rgb, (0, 0, 0), font="wIntegrate bitmap",
                  cap_top=grid.ch * .18, cap_h=grid.ch * .64)
