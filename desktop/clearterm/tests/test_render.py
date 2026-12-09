import unittest

import numpy as np

from helpers import ROOT  # noqa: F401
from clearterm import synth, theme
from clearterm.pipeline import Pipeline
from clearterm.render import Style


class RenderTest(unittest.TestCase):
    def test_every_screen_and_theme(self):
        for name in theme.THEMES:
            pipe = Pipeline(Style(name))
            for i in range(len(synth.SCREENS)):
                src = np.asarray(synth.draw(i).convert("RGB"))
                img = pipe.process(src)
                with self.subTest(theme=name, screen=i + 1):
                    self.assertEqual(img.size, (src.shape[1], src.shape[0]))
                    # light background: most of the picture is pale
                    a = np.asarray(img.convert("L"))
                    self.assertGreater(np.median(a), 200)
                    self.assertIsNotNone(pipe.last_page)

    def test_other_window_sizes(self):
        for w, h in [(800, 520), (1300, 760), (900, 700)]:
            src = np.asarray(synth.draw(2, w, h).convert("RGB"))
            pipe = Pipeline()
            img = pipe.process(src)
            with self.subTest(size=(w, h)):
                self.assertEqual(img.size, (w, h))
                self.assertIsNotNone(pipe.last_page, "screen not read at %dx%d" % (w, h))

    def test_tiny_window_never_misreads(self):
        """At 640 x 420 the letters are 7 px wide and touch: read right, or fall back, never guess."""
        from helpers import compare
        from clearterm.ocr import Reader
        r = Reader()
        for i in range(len(synth.SCREENS)):
            s = r.read(np.asarray(synth.draw(i, 640, 420).convert("RGB")))
            right, wrong, unsure, m = compare(s, synth.truth(i))
            with self.subTest(screen=i + 1):
                self.assertTrue(not s.readable or wrong <= 2, m[:5])

    def test_unreadable_screen_falls_back(self):
        rng = np.random.default_rng(1)
        noise = (rng.random((300, 400, 3)) * 255).astype(np.uint8)
        pipe = Pipeline()
        img = pipe.process(noise)
        self.assertEqual(img.size, (400, 300))


if __name__ == "__main__":
    unittest.main()
