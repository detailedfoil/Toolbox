"""The reader on the test terminal's screens (drawn with Pillow, so this runs anywhere)."""
import sys
import unittest

import numpy as np

from helpers import compare  # noqa: F401  (sets the path)
from clearterm import synth
from clearterm.ocr import Reader


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()
        cls.screens = [cls.reader.read(np.asarray(synth.draw(i).convert("RGB"))) for i in range(len(synth.SCREENS))]

    def test_every_character_right(self):
        for i, screen in enumerate(self.screens):
            right, wrong, unsure, mistakes = compare(screen, synth.truth(i))
            with self.subTest(screen=i + 1):
                self.assertEqual(wrong, 0, mistakes[:10])
                # Pillow on Windows hints Consolas a little differently from the pictures it reads with,
                # so a few more letters come out unsure there (never wrong). The real terminal is checked
                # with Windows' own font drawing by tools/win_check.py.
                self.assertLessEqual(unsure, 12 if sys.platform == "win32" else 3)
                self.assertGreater(right, 100)

    def test_lookalike_codes(self):
        led = self.screens[5]
        self.assertEqual(led.text(4)[1:8], "IV-0O01")
        self.assertEqual(led.text(5)[1:8], "IV-O001")
        self.assertEqual(led.text(6)[1:8], "1L-I1IL")
        self.assertEqual(led.text(9)[1:8], "S5-S555")

    def test_grid(self):
        g = self.screens[0].grid
        self.assertAlmostEqual(g.cw, 12, delta=0.05)
        self.assertAlmostEqual(g.ch, 26, delta=0.05)
        self.assertAlmostEqual(self.screens[7].grid.ch, 19, delta=0.05)

    def test_unknown_font_is_never_trusted(self):
        """Drawn in fonts the reader has no pictures of: it must say unsure, not guess."""
        old = dict(synth.FONTS)
        try:
            synth.FONTS["consolas"] = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"
            synth.FONTS["lucida"] = "/usr/share/fonts/truetype/freefont/FreeMono.ttf"
            import os
            if not all(os.path.exists(p) for p in synth.FONTS.values()):
                self.skipTest("fonts not here")
            r = Reader()
            for i in range(len(synth.SCREENS)):
                s = r.read(np.asarray(synth.draw(i).convert("RGB")))
                right, wrong, unsure, m = compare(s, synth.truth(i))
                with self.subTest(screen=i + 1):
                    self.assertTrue(wrong == 0 or not s.readable, m[:5])
        finally:
            synth.FONTS.update(old)

    def test_unchanged_screen_is_cheap(self):
        import time
        img = np.asarray(synth.draw(2).convert("RGB"))
        self.reader.read(img)
        t = time.perf_counter()
        self.reader.read(img)
        self.assertLess(time.perf_counter() - t, 1.0)


if __name__ == "__main__":
    unittest.main()
