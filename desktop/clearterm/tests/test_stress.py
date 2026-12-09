"""Lots of made-up terminal pages (clearterm/stress.py), one after another in the same overlay."""
import unittest

import numpy as np

from helpers import compare  # noqa: F401  (sets the path)
from clearterm import stress
from clearterm.layout import analyse
from clearterm.pipeline import Pipeline


class StressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipe = Pipeline()
        cls.results = {}
        # seeds picked to cover reverse-video bars, amber and blue screens, 132 columns, pop-ups,
        # dotted leaders, underscores and every style of key bar
        for seed in (2, 3, 6, 8, 11, 14, 18, 28, 38, 118, 150):
            page = stress.make(seed)
            cls.pipe.process(np.asarray(stress.draw(page).convert("RGB")))
            scr = cls.pipe.last_screen
            cls.results[seed] = (page, scr, cls.pipe.last_page, compare(scr, page.truth))

    def test_every_page_read_and_nothing_wrong(self):
        for seed, (page, scr, lay, (right, wrong, unsure, mistakes)) in self.results.items():
            with self.subTest(seed=seed):
                self.assertTrue(scr.readable, scr.font)
                self.assertEqual(wrong, 0, mistakes[:5])
                self.assertLess(unsure, 0.1 * max(1, right))

    def test_reverse_video_bars_read_as_text(self):
        page, scr, lay, _ = self.results[11]   # a header bar and a chosen row in reverse video
        row = page.rows - 1
        self.assertIn("F5", scr.text(row) + scr.text(row - 1))
        self.assertTrue(any(c.inverse for c in scr.cells[row]) or any(c.inverse for c in scr.cells[row - 1]))

    def test_key_bars_of_every_style(self):
        for seed in (3, 6, 8, 14):   # ENTER=PROCESS F4=PROMPT, F3=EXIT in a pop-up, F2 FIND ... ESC QUIT, F2=FIND
            page, scr, lay, _ = self.results[seed]
            keys = [k.text for k, _ in lay.footer] + [k.text for b in lay.boxes for blk in b.blocks
                                                       if blk.kind == "keys" for k, _ in blk.data["hints"]]
            with self.subTest(seed=seed):
                self.assertTrue(keys, "no key hints found")
                self.assertTrue(all(not any(ch in k for ch in "=:<>[]") for k in keys), keys)

    def test_amber_screen_is_not_all_warnings(self):
        page, scr, lay, _ = self.results[8]
        self.assertEqual(page.theme[0], "amber")
        self.assertNotIn("alert", [b.kind for b in lay.screen.blocks])

    def test_dotted_leaders_and_colons_leave_labels(self):
        page, scr, lay, _ = self.results[2]
        labels = [a.text for b in lay.screen.blocks if b.kind == "fields"
                  for row in b.data.get("rows", [b.data.get("pairs", [])]) for a, v in row]
        self.assertTrue(labels)
        self.assertTrue(all(not l.endswith((".", ":")) for l in labels), labels)

    def test_heading_keeps_its_side_details(self):
        page, scr, lay, _ = self.results[2]
        title = lay.screen.blocks[0]
        self.assertEqual(title.kind, "title")
        self.assertEqual(title.data["piece"].text, "ORDER ENTRY")
        self.assertEqual([p.text for p in title.data["aside"]], ["SYS55", "USER: TRAINEE1"])

    def test_prompt_is_not_a_key(self):
        page, scr, lay, _ = self.results[14]   # ENTER CHOICE: _
        self.assertNotIn("ENTER", [k.text for k, _ in lay.footer])


if __name__ == "__main__":
    unittest.main()
