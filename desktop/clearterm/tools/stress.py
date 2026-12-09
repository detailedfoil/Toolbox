"""Runs lots of made-up terminal pages (clearterm/stress.py) through ClearTerm, one after another
in the same overlay (so it has to adapt on the fly), and reports how each went.

    python3 tools/stress.py OUTDIR [count] [first-seed]

Writes OUTDIR/stress-results.json and, for every page, OUTDIR/page-SEED.png (before | after).
"""
import json
import os
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))

from clearterm import stress  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from helpers import compare  # noqa: E402


def blocks(page):
    if page is None:
        return None
    out = {"screen": [b.kind for b in page.screen.blocks],
           "boxes": [[b.kind for b in box.blocks] for box in page.boxes],
           "footer": [k.text for k, _ in page.footer]}
    return out


def run(pipe, page, img, out=None):
    rgb = np.asarray(img.convert("RGB"))
    t = time.perf_counter()
    after = pipe.process(rgb)
    ms = (time.perf_counter() - t) * 1000
    scr = pipe.last_screen
    if scr.grid is None:
        right, wrong, unsure, mistakes = 0, 0, 0, []
    else:
        right, wrong, unsure, mistakes = compare(scr, page.truth)
    res = {"seed": page.seed, "kind": page.kind, "size": list(rgb.shape[1::-1]), "cols": page.cols,
           "theme": page.theme[0], "font": page.font, "read_as": scr.font, "readable": bool(scr.readable),
           "right": right, "wrong": wrong, "unsure": unsure, "mistakes": [list(map(str, m)) for m in mistakes[:8]],
           "ms": round(ms), "layout": blocks(pipe.last_page), "boxes_drawn": len(page.boxes)}
    if out:
        both = Image.new("RGB", (img.width * 2 + 10, img.height), (40, 40, 40))
        both.paste(img.convert("RGB"), (0, 0))
        both.paste(after.convert("RGB"), (img.width + 10, 0))
        both.save(os.path.join(out, "page-%d.png" % page.seed))
    return res


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "stress-out"
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    os.makedirs(out, exist_ok=True)
    pipe = Pipeline()
    results = []
    for seed in range(first, first + count):
        page = stress.make(seed)
        res = run(pipe, page, stress.draw(page), out)
        results.append(res)
        print("%4d %-10s %-5s %-6s %-17s -> %-26s right %4d wrong %2d unsure %3d %s %5d ms" % (
            seed, page.kind, page.cols, res["theme"], page.font, res["read_as"], res["right"], res["wrong"],
            res["unsure"], "ok " if res["readable"] else "FALLBACK", res["ms"]))
    with open(os.path.join(out, "stress-results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)
    readable = [r for r in results if r["readable"]]
    print("pages %d, read %d, fell back %d, wrong characters on read pages %d, unsure %d" % (
        len(results), len(readable), len(results) - len(readable),
        sum(r["wrong"] for r in readable), sum(r["unsure"] for r in readable)))


if __name__ == "__main__":
    main()
