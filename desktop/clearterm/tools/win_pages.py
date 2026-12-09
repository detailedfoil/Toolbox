"""Windows only: draws the made-up stress pages (clearterm/stress.py) with Windows' own text drawing
(GDI, in Consolas, Lucida Console, Courier New..., plain, smoothed or ClearType) and runs them through
ClearTerm one after another, like a terminal changing screens.

    python tools/win_pages.py OUTDIR [count] [first-seed]

Prints a line per page and a total, and saves OUTDIR/winpage-SEED.png (before | after).
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import random
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))

from clearterm import stress  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from clearterm.win import api  # noqa: E402
from clearterm.win.dib import Dib  # noqa: E402
from clearterm.win.gdiglyphs import gdi_font_names  # noqa: E402
from helpers import compare  # noqa: E402

gdi32 = ctypes.WinDLL("gdi32")


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


GetTextExtentPoint32W = gdi32.GetTextExtentPoint32W
GetTextExtentPoint32W.argtypes = [W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(SIZE)]
SetTextColor = gdi32.SetTextColor
SetTextColor.argtypes = [W.HDC, W.DWORD]
QUALITY = {"plain": 3, "smooth": 4, "cleartype": 5}


def draw_gdi(page, face, rnd):
    size = rnd.choice([14, 15, 16, 18, 20]) if page.cols == 80 else rnd.choice([12, 13, 14])
    quality = rnd.choice(list(QUALITY))
    font = api.CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, QUALITY[quality], 49, face)
    probe = Dib(8, 8)
    old = api.SelectObject(probe.dc, font)
    sz = SIZE()
    GetTextExtentPoint32W(probe.dc, "M", 1, ctypes.byref(sz))
    api.SelectObject(probe.dc, old)
    probe.close()
    cw = sz.cx + rnd.choice([0, 0, 1])
    ch = sz.cy + rnd.choice([0, 1, 2, 4])
    margin = rnd.choice([4, 8, 12])
    Wd, Hd = page.cols * cw + 2 * margin, page.rows * ch + 2 * margin
    dib = Dib(Wd, Hd)
    _, fg, bg, bright, dim, alert = page.theme
    pal = {"fg": fg, "bright": bright, "dim": dim, "alert": alert}
    dib.array[:, :, 0], dib.array[:, :, 1], dib.array[:, :, 2] = bg[2], bg[1], bg[0]
    for r in range(page.rows):
        for c in range(page.cols):
            if page.inverse[r][c]:
                x, y = margin + c * cw, margin + r * ch
                col = pal[page.colour[r][c]]
                dib.array[y:y + ch, x:x + cw, 0], dib.array[y:y + ch, x:x + cw, 1], dib.array[y:y + ch, x:x + cw, 2] = col[2], col[1], col[0]
    old = api.SelectObject(dib.dc, font)
    api.SetBkMode(dib.dc, 1)
    for r in range(page.rows):
        for c in range(page.cols):
            chx = page.chars[r][c]
            if chx == " ":
                continue
            col = bg if page.inverse[r][c] else pal[page.colour[r][c]]
            SetTextColor(dib.dc, col[0] | (col[1] << 8) | (col[2] << 16))
            api.TextOutW(dib.dc, margin + c * cw, margin + r * ch, chx, 1)
    api.SelectObject(dib.dc, old)
    api.DeleteObject(font)
    img = Image.fromarray(dib.rgb())
    dib.close()
    return img, "%s %dpx %s" % (face, size, quality)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "win-pages"
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    os.makedirs(out, exist_ok=True)
    api.dpi_aware()
    faces = [f for f in gdi_font_names() if f in ("Consolas", "Lucida Console", "Courier New", "Cascadia Mono")]
    pipe = Pipeline()
    results = []
    for seed in range(first, first + count):
        page = stress.make(seed)
        rnd = random.Random(seed * 13 + 5)
        img, drawn = draw_gdi(page, rnd.choice(faces), rnd)
        rgb = np.asarray(img)
        t = time.perf_counter()
        after = pipe.process(rgb)
        ms = (time.perf_counter() - t) * 1000
        scr = pipe.last_screen
        right, wrong, unsure, mistakes = compare(scr, page.truth) if scr.grid is not None else (0, 0, 0, [])
        res = {"seed": seed, "kind": page.kind, "cols": page.cols, "drawn": drawn, "read_as": scr.font,
               "readable": bool(scr.readable), "right": right, "wrong": wrong, "unsure": unsure,
               "mistakes": [[str(v) for v in m] for m in mistakes[:6]], "ms": round(ms)}
        results.append(res)
        print(json.dumps(res))
        both = Image.new("RGB", (img.width * 2 + 10, img.height), (40, 40, 40))
        both.paste(img, (0, 0))
        both.paste(after.convert("RGB"), (img.width + 10, 0))
        both.save(os.path.join(out, "winpage-%d.png" % seed))
    if os.environ.get("CLEARTERM_LOG_PICTURES"):
        # the job log is easier to reach than the uploaded pictures from some places
        import base64
        import io
        for seed in range(first, first + int(os.environ["CLEARTERM_LOG_PICTURES"])):
            im = Image.open(os.path.join(out, "winpage-%d.png" % seed)).convert("RGB")
            im.thumbnail((1600, 1600))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=85)
            print("PIC winpage-%d.jpg %s" % (seed, base64.b64encode(b.getvalue()).decode()))
    readable = [r for r in results if r["readable"]]
    print("TOTAL pages %d, read %d, fell back %d, wrong on read pages %d, unsure %d" % (
        len(results), len(readable), len(results) - len(readable),
        sum(r["wrong"] for r in readable), sum(r["unsure"] for r in readable)))
    with open(os.path.join(out, "win-pages.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)


if __name__ == "__main__":
    main()
