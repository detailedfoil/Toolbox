"""Reading only the cells that changed must give exactly what reading the whole screen gives, and the
terminal's block cursor is shown on the page where you are typing."""
import unittest

import numpy as np

from helpers import ROOT  # noqa: F401  (puts the package on the path)
from clearterm import synth
from clearterm.glyphs import CURSOR
from clearterm.ocr import Reader
from clearterm.pipeline import Pipeline


def _dump(s):
    return ([(c.ch, c.ok, c.colour, c.inverse, c.alts) for r in s.cells for c in r], s.readable, s.ink.tobytes())


class QuickReadTest(unittest.TestCase):
    def test_changed_cells_only_matches_a_full_read(self):
        rng = np.random.default_rng(7)
        r = Reader()
        quick = 0
        for idx in (1, 2, 5):
            base = np.asarray(synth.draw(idx).convert("RGB")).copy()
            g = r.read(base).grid
            frame = base
            for _ in range(12):
                f = frame.copy()
                row, col = int(rng.integers(0, g.rows)), int(rng.integers(0, g.cols))
                x0, y0, x1, y1 = g.cell_box(row, col)
                x0, y0 = max(0, x0), max(0, y0)
                kind = rng.integers(0, 3)
                if kind == 0:
                    f[y0:y1, x0:x1] = (0, 255, 0)            # a block cursor
                elif kind == 1:                               # a letter typed (copied from elsewhere)
                    a0, b0, a1, b1 = g.cell_box(int(rng.integers(0, g.rows)), int(rng.integers(0, g.cols)))
                    a0, b0 = max(0, a0), max(0, b0)
                    hh, ww = min(y1 - y0, b1 - b0), min(x1 - x0, a1 - a0)
                    f[y0:y0 + hh, x0:x0 + ww] = frame[b0:b0 + hh, a0:a0 + ww]
                else:
                    f[y0:y1, x0:x1] = frame[0, 0]             # rubbed out
                frame = f
                fast = r.read(f)
                quick += r._last is not None and r._last["rgb"] is f
                r._last = None
                self.assertEqual(_dump(fast), _dump(r.read(f)))
        self.assertGreater(quick, 20)   # the quick way was really used


class CursorTest(unittest.TestCase):
    def test_block_cursor_beside_underscores(self):
        synth.SCREENS.append(("cursor", [synth.T(2, 1, "GOODS RECEIPT"), synth.T(2, 4, "SUPPLIER CODE"),
                                         synth.T(22, 4, "____________"), synth.T(2, 6, "QUANTITY"),
                                         synth.T(22, 6, "____")], [], []))
        try:
            src = np.asarray(synth.draw(len(synth.SCREENS) - 1).convert("RGB")).copy()
        finally:
            synth.SCREENS.pop()
        pipe = Pipeline()
        pipe.process(src)
        g = pipe.last_screen.grid
        accent = np.array(pipe.renderer.style.c["accent"])
        for row in (4, 6):     # Enter moves the cursor down to the next field
            f = src.copy()
            x0, y0, x1, y1 = g.cell_box(row, 22)
            f[y0:y1, x0:x1] = (0, 255, 0)
            img = np.asarray(pipe.process(f))
            text = pipe.last_screen.text(row)
            self.assertEqual(text.strip().split()[-1][0], CURSOR, text)
            self.assertEqual(sum(t.count(CURSOR) for t in pipe.last_screen.lines()), 1)
            self.assertGreater(int((np.abs(img.astype(int) - accent).sum(axis=2) < 10).sum()), 50)


if __name__ == "__main__":
    unittest.main()
