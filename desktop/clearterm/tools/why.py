"""Why a made-up page (clearterm/stress.py) wasn't read: every grid tried, and how well the best
font fitted each. For the Windows run, which has fonts this repo's own computers don't.

    python tools/why.py SEED[:FONT] ...
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from clearterm import glyphs, ocr, stress  # noqa: E402
from clearterm.grid import background, grid_candidates, ink_of, uninvert  # noqa: E402


def main():
    print("fonts here:", sorted(glyphs.font_files()))
    for arg in sys.argv[1:]:
        seed, _, font = arg.partition(":")
        page = stress.make(int(seed))
        if font:
            page.font = font
        img = stress.draw(page)
        rgb = np.asarray(img.convert("RGB"))
        f = stress._fonts()[page.font]
        from PIL import ImageFont
        for size in (12, 13, 14, 15, 16):
            pf = ImageFont.truetype(f, size)
            print("  %s %dpx: M %.3f, metrics %s, cap %d, span %d" % (
                page.font, size, pf.getlength("M"), pf.getmetrics(),
                glyphs.PillowGlyphs(f).cap_height(size, True), glyphs.PillowGlyphs(f).span(size, True)))
        print("seed %s, %s, %dx%d, %d x %d cells" % (seed, page.font, img.width, img.height, page.cols, page.rows))
        ink, _ = uninvert(ink_of(rgb, background(rgb)))
        r = ocr.Reader()
        for g in grid_candidates(ink):
            res = r._fit_grid(ink, g)
            print("  grid %.2f x %.2f at %.2f,%.2f: cap %s, %s" % (
                g.cw, g.ch, g.x0, g.y0, r.cap_h, "fit %.4f %s" % (res[0], res[4]) if res else "no font"))


if __name__ == "__main__":
    main()
