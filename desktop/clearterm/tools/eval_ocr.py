"""Reads the synthetic test terminal screens and counts how many characters come out right.

    python3 tools/eval_ocr.py          a line per screen, then every mistake
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clearterm.ocr import Reader  # noqa: E402
import synth_terminal as st  # noqa: E402


def compare(screen, truth):
    right = wrong = unsure = 0
    mistakes = []
    for r, line in enumerate(truth):
        for c, want in enumerate(line):
            if r >= screen.rows or c >= screen.cols:
                continue
            cell = screen.cells[r][c]
            if want == " " and cell.ch == " ":
                continue
            if not cell.ok:
                unsure += 1
                mistakes.append((r, c, want, "?" + cell.ch, round(cell.score, 3), cell.alts))
            elif cell.ch == want or (want == "▒" and cell.ch == "▒"):
                right += 1
            else:
                from clearterm.glyphs import same_meaning
                if same_meaning(cell.ch, want):
                    right += 1
                else:
                    wrong += 1
                    mistakes.append((r, c, want, cell.ch, round(cell.score, 3), cell.alts))
    return right, wrong, unsure, mistakes


def main():
    reader = Reader()
    allm = []
    for i in range(len(st.SCREENS)):
        img = np.asarray(st.draw(i).convert("RGB"))
        t = time.time()
        screen = reader.read(img)
        t1 = time.time() - t
        t = time.time()
        reader.read(img)
        t2 = time.time() - t
        right, wrong, unsure, m = compare(screen, st.truth(i))
        print("screen %d: %d right, %d WRONG, %d unsure  font=%s  %.0f ms (again %.0f ms)"
              % (i + 1, right, wrong, unsure, screen.font, t1 * 1000, t2 * 1000))
        allm += [(i + 1,) + x for x in m]
    for x in allm:
        print(x)


if __name__ == "__main__":
    main()
