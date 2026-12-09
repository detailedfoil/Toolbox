"""Windows check, part 1 (run by the GitHub workflow): opens the Trade Counter Test Terminal, copies
each of its 8 screens the way ClearTerm does (PrintWindow), reads them with Windows-drawn fonts and
counts the characters right, wrong and unsure. Saves the captures and ClearTerm's pictures.

    python tools/win_check.py --terminal PATH\\TradeCounter-Test-Terminal.exe --out OUTDIR
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from clearterm import stress, synth  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from clearterm.win import api  # noqa: E402
from clearterm.win.capture import Capturer  # noqa: E402
from helpers import compare  # noqa: E402

WM_KEYDOWN, WM_KEYUP, VK_RETURN = 0x100, 0x101, 0x0D


def find_window(title, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        for h, t in api.top_windows():
            if title.lower() in t.lower():
                return h
        time.sleep(0.25)
    raise SystemExit("window %r not found" % title)


def press_enter(hwnd):
    api.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0x001C0001)
    api.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0xC01C0001)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--terminal", required=True)
    a.add_argument("--out", required=True)
    args = a.parse_args()
    os.makedirs(args.out, exist_ok=True)
    api.dpi_aware()
    proc = subprocess.Popen([args.terminal])
    try:
        hwnd = find_window("Trade Counter Test Terminal")
        time.sleep(1.0)
        cap = Capturer()
        pipe = Pipeline()
        results = []
        # the 8 hand-made screens, then the made-up pages (clearterm/stress.py, TERMINAL_SEEDS)
        truths = [synth.truth(i) for i in range(len(synth.SCREENS))]
        truths += [stress.make(seed).truth for seed in stress.TERMINAL_SEEDS]
        for i in range(len(truths)):
            time.sleep(0.6)
            rgb, rect = cap.grab(hwnd)
            if rgb is None:
                raise SystemExit("capture failed")
            Image.fromarray(rgb).save(os.path.join(args.out, "win-%d.png" % (i + 1)))
            t = time.perf_counter()
            img = pipe.process(rgb)
            ms = (time.perf_counter() - t) * 1000
            img.save(os.path.join(args.out, "after-%d.png" % (i + 1)))
            scr = pipe.last_screen
            right, wrong, unsure, mistakes = compare(scr, truths[i]) if scr.grid else (0, 0, 0, [])
            res = {"screen": i + 1, "size": [rgb.shape[1], rgb.shape[0]], "capture_mode": cap.mode,
                   "font": scr.font, "right": right, "wrong": wrong, "unsure": unsure,
                   "readable": bool(scr.readable), "ms": round(ms), "mistakes": mistakes[:12],
                   "grid": scr.grid and [round(scr.grid.x0, 2), round(scr.grid.y0, 2), scr.grid.cw, scr.grid.ch]}
            # each unsure cell: row, column, best guess / runner-up, distance
            res["unsure_cells"] = ["%d,%d %s/%s %.4f" % (r, c, cell.ch, cell.alts, cell.score)
                                   for r, row in enumerate(scr.cells) for c, cell in enumerate(row) if not cell.ok][:40]
            results.append(res)
            print(json.dumps(res))  # plain ASCII: the Windows console is not UTF-8
            press_enter(hwnd)
        with open(os.path.join(args.out, "reader-results.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=1, ensure_ascii=False)
        # the captures of screens read wrong, as PNG in the log (the uploaded pictures can't be
        # reached from everywhere), so the grid and reverse-video steps can be tried elsewhere
        import base64
        for r in results:
            if r["readable"] and r["wrong"]:
                with open(os.path.join(args.out, "win-%d.png" % r["screen"]), "rb") as f:
                    print("PNG win-%d.png %s" % (r["screen"], base64.b64encode(f.read()).decode()))
        wrong = sum(r["wrong"] for r in results if r["readable"])
        print("TOTAL wrong on readable screens:", wrong)
        print("Screens read: %d of %d" % (sum(r["readable"] for r in results), len(results)))
    finally:
        proc.kill()


if __name__ == "__main__":
    main()
