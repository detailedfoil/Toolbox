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

from clearterm import synth  # noqa: E402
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
        for i in range(len(synth.SCREENS)):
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
            right, wrong, unsure, mistakes = compare(scr, synth.truth(i))
            res = {"screen": i + 1, "size": [rgb.shape[1], rgb.shape[0]], "capture_mode": cap.mode,
                   "font": scr.font, "right": right, "wrong": wrong, "unsure": unsure,
                   "readable": bool(scr.readable), "ms": round(ms), "mistakes": mistakes[:12],
                   "grid": scr.grid and [round(scr.grid.x0, 2), round(scr.grid.y0, 2), scr.grid.cw, scr.grid.ch]}
            res["unsure_cells"] = ["%s>%s/%s %.4f" % (synth.truth(i)[r][c] if r < len(synth.truth(i)) and c < len(synth.truth(i)[r]) else "?",
                                                      cell.ch, cell.alts, cell.score)
                                   for r, row in enumerate(scr.cells) for c, cell in enumerate(row) if not cell.ok][:40]
            fs = pipe.reader.sets[0] if pipe.reader.sets else None
            if fs is not None:
                near = {}
                for ch in "LIS":
                    if ch in fs.chars:
                        j = fs.chars.index(ch)
                        o = np.argsort(fs.apart[j, 4])
                        near[ch] = ["%s %.4f" % (fs.chars[k], fs.apart[j, 4, k]) for k in o[:4]]
                res["nearest_templates"] = near
                # the first unsure cell in detail: distances to its nearest templates, and how far apart those are
                rd = pipe.reader
                for r, row in enumerate(scr.cells):
                    hitc = next((c for c, cell in enumerate(row) if not cell.ok), None)
                    if hitc is None:
                        continue
                    pch = scr.patch(r, hitc)
                    v = rd._vector(pch, rd.H, rd.W)[None] * np.sqrt(__import__("clearterm.ocr", fromlist=["x"])._weights(rd.H, rd.W))
                    D = fs.distances(v, (v ** 2).sum(axis=1))[0]
                    o = np.argsort(D)[:8]
                    b = o[0]
                    res["detail"] = {"cell": [r, hitc], "patch_shape": list(pch.shape), "HW": [rd.H, rd.W],
                                     "energy": float((v ** 2).sum() / fs.wsum),
                                     "near": ["%s D=%.4f apart=%.4f t2=%.4f" % (fs.chars[j], D[j], fs.apart[b, 4, j],
                                              fs.t2[j * 9 + 4] / fs.wsum) for j in o],
                                     "rows": ["".join("#" if x > 128 else ("+" if x > 40 else ".") for x in line) for line in pch]}
                    break
            results.append(res)
            print(json.dumps(res, ensure_ascii=False))
            press_enter(hwnd)
        with open(os.path.join(args.out, "reader-results.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=1, ensure_ascii=False)
        wrong = sum(r["wrong"] for r in results if r["readable"])
        print("TOTAL wrong on readable screens:", wrong)
    finally:
        proc.kill()


if __name__ == "__main__":
    main()
