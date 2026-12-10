"""Lots of made-up terminal pages (clearterm/stress.py), one after another in the same overlay."""
import sys
import unittest

import numpy as np

from helpers import compare  # noqa: F401  (sets the path)
from clearterm import glyphs, stress
from clearterm.layout import analyse
from clearterm.pipeline import Pipeline

# On Windows the pages are drawn in Windows' own fonts (Consolas, Lucida Console, Cascadia Mono,
# a newer Courier New), which this repo's Linux computers don't have, so they can't be worked on
# here. There a page must never be read WRONG, but one that falls back to the original pixels is
# allowed; how many Windows-font pages are read is reported by the "made-up pages drawn by
# Windows" step (tools/win_pages.py). Everywhere else every page must be read.
WINDOWS = sys.platform == "win32"


def _check(test, scr, right, wrong, unsure, mistakes, note):
    if WINDOWS and not (scr.readable and unsure < 0.1 * max(1, right)):
        # a page that isn't read is shown as it was, so nothing on it can be wrong; a read one
        # with too many unsure letters must still have none wrong
        print("\n  Windows font page not read yet: %s" % ascii(note))
        if scr.readable:
            test.assertEqual(wrong, 0, (mistakes[:5], note))
        return
    test.assertEqual(wrong, 0, (mistakes[:5], note))
    test.assertTrue(scr.readable, note)
    test.assertLess(unsure, 0.1 * max(1, right), note)


def _need(test, lay):
    if lay is None and WINDOWS:
        test.skipTest("page not read in this Windows font (see above)")


def _note(page, scr, pipe):
    """What went on, for the message when a page fails (the Windows run has other fonts)."""
    from collections import Counter
    unsure = Counter((page.truth[r][c] if r < len(page.truth) and c < len(page.truth[r]) else "~", cell.ch, cell.alts)
                     for r, row in enumerate(scr.cells) for c, cell in enumerate(row) if not cell.ok)
    return "page %s, read as %s, fit %.4f, grid %s, size %s, unsure %s" % (
        page.font, scr.font, pipe.reader.fit, scr.grid, scr.rgb.shape[1::-1], unsure.most_common(6))


class StressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipe = Pipeline()
        cls.results, cls.notes = {}, {}
        # seeds picked to cover reverse-video bars, amber and blue screens, 132 columns, pop-ups,
        # dotted leaders, underscores and every style of key bar
        for seed in (2, 3, 6, 8, 11, 14, 18, 28, 38, 118, 150):
            page = stress.make(seed)
            cls.pipe.process(np.asarray(stress.draw(page).convert("RGB")))
            scr = cls.pipe.last_screen
            cls.results[seed] = (page, scr, cls.pipe.last_page, compare(scr, page.truth))
            cls.notes[seed] = _note(page, scr, cls.pipe)

    def test_every_page_read_and_nothing_wrong(self):
        for seed, (page, scr, lay, (right, wrong, unsure, mistakes)) in self.results.items():
            with self.subTest(seed=seed):
                _check(self, scr, right, wrong, unsure, mistakes, self.notes[seed])

    def test_reverse_video_bars_read_as_text(self):
        page, scr, lay, _ = self.results[11]   # a header bar and a chosen row in reverse video
        _need(self, lay)
        row = page.rows - 1
        self.assertIn("F5", scr.text(row) + scr.text(row - 1))
        self.assertTrue(any(c.inverse for c in scr.cells[row]) or any(c.inverse for c in scr.cells[row - 1]))

    def test_key_bars_of_every_style(self):
        for seed in (3, 6, 8, 14):   # ENTER=PROCESS F4=PROMPT, F3=EXIT in a pop-up, F2 FIND ... ESC QUIT, F2=FIND
            page, scr, lay, _ = self.results[seed]
            if lay is None and WINDOWS:
                continue
            keys = [k.text for k, _ in lay.footer] + [k.text for b in lay.boxes for blk in b.blocks
                                                       if blk.kind == "keys" for k, _ in blk.data["hints"]]
            with self.subTest(seed=seed):
                self.assertTrue(keys, "no key hints found")
                self.assertTrue(all(not any(ch in k for ch in "=:<>[]") for k in keys), keys)

    def test_amber_screen_is_not_all_warnings(self):
        page, scr, lay, _ = self.results[8]
        _need(self, lay)
        self.assertEqual(page.theme[0], "amber")
        self.assertNotIn("alert", [b.kind for b in lay.screen.blocks])

    def test_dotted_leaders_and_colons_leave_labels(self):
        page, scr, lay, _ = self.results[2]
        _need(self, lay)
        labels = [a.text for b in lay.screen.blocks if b.kind == "fields"
                  for row in b.data.get("rows", [b.data.get("pairs", [])]) for a, v in row]
        self.assertTrue(labels)
        self.assertTrue(all(not l.endswith((".", ":")) for l in labels), labels)

    def test_heading_keeps_its_side_details(self):
        page, scr, lay, _ = self.results[2]
        _need(self, lay)
        title = lay.screen.blocks[0]
        self.assertEqual(title.kind, "title")
        self.assertEqual(title.data["piece"].text, "ORDER ENTRY")
        self.assertEqual([p.text for p in title.data["aside"]], ["SYS55", "USER: TRAINEE1"])

    def test_prompt_is_not_a_key(self):
        page, scr, lay, _ = self.results[14]   # ENTER CHOICE: _
        _need(self, lay)
        self.assertNotIn("ENTER", [k.text for k, _ in lay.footer])



class TwinsTest(unittest.TestCase):
    """O and 0 drawn exactly alike: the word round them decides, or the cell stays unsure."""

    def read(self, text, unsure=""):
        from clearterm.ocr import Cell, _twins
        row = [Cell(ch="O" if ch in "O0" else ch, ok=ch not in unsure) for ch in text]
        _twins([row], {"O": "0"})
        return "".join(c.ch if c.ok else "?" for c in row)

    def test_words(self):
        self.assertEqual(self.read("ORDER NO 100MM 2000 M10 X-10"), "ORDER NO 100MM 2000 M10 X-10")
        self.assertEqual(self.read("E-00"), "E-??")
        self.assertEqual(self.read("0 OO"), "? ??")         # nothing to go by
        self.assertEqual(self.read("B4O0X", unsure="X"), "B40??")   # next to a digit; next to an unsure cell


@unittest.skipUnless("Courier New" in glyphs.font_files(), "Courier New not here (it is on Windows)")
class CourierNewTest(unittest.TestCase):
    """Courier New, found by the Windows run: thin letters, a gap under each line as tall as a line,
    and O and 0 drawn exactly alike at small sizes."""

    @classmethod
    def setUpClass(cls):
        cls.pipe = Pipeline()
        cls.results, cls.notes = {}, {}
        # 1: rows were split in half; 27: O and 0 the same picture; 23: a pop-up's double lines
        # misled the row height; 36: a thin-lettered header bar; 55: a menu with blank lines
        # between items; 25 then 26: the second page kept the first page's font
        for seed in (1, 23, 27, 35, 36, 55, 25, 26):
            page = stress.make(seed)
            page.font = "Courier New"
            cls.pipe.process(np.asarray(stress.draw(page).convert("RGB")))
            scr = cls.pipe.last_screen
            cls.results[seed] = (page, scr, compare(scr, page.truth) if scr.grid else (0, 0, 0, []))
            cls.notes[seed] = _note(page, scr, cls.pipe)

    def test_read_with_nothing_wrong(self):
        for seed, (page, scr, (right, wrong, unsure, mistakes)) in self.results.items():
            with self.subTest(seed=seed):
                _check(self, scr, right, wrong, unsure, mistakes, self.notes[seed])

    def test_whole_rows(self):
        for seed, (page, scr, _) in self.results.items():
            if WINDOWS and not scr.readable:
                continue   # not read in this Windows font: reported above
            with self.subTest(seed=seed):
                self.assertGreaterEqual(scr.grid.rows, page.rows - 1)
                self.assertLessEqual(scr.grid.rows, page.rows + 1)


if __name__ == "__main__":
    unittest.main()


class InverseSpaceTest(unittest.TestCase):
    """A lit cell with nothing cut out of it (a cursor) is a space, not a dot found round its edges."""

    def test_lit_cells(self):
        from clearterm.ocr import _inverse_space
        cell = np.full((26, 12), 230, np.uint8)
        cell[0, :] = 40   # the bar's edge a row off
        self.assertTrue(_inverse_space(cell))
        dot = cell.copy()
        dot[18:21, 5:8] = 0   # a full stop cut out of the bar
        self.assertFalse(_inverse_space(dot))
        self.assertFalse(_inverse_space(np.zeros((26, 12), np.uint8)))


class GreenPagesTest(unittest.TestCase):
    """Awkward green-on-black screens from tools/green_pages.py: mostly lower case, a bold font,
    and shading under scanlines (which must never be read wrong)."""

    @classmethod
    def setUpClass(cls):
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
        import green_pages
        cls.g = green_pages
        if not all(os.path.exists(green_pages.FONT_FILES[f]) for f in
                   ("Liberation Mono", "Liberation Mono Bold", "DejaVu Sans Mono")):
            raise unittest.SkipTest("needs the Liberation and DejaVu fonts")

    def page(self, i):
        import random
        g = self.g
        rnd = random.Random(1000 + i - 1)
        maker, look = g.SCREENS[(i - 1) % len(g.SCREENS)], g.LOOKS[((i - 1) * 7) % len(g.LOOKS)]
        p = maker(i - 1, rnd)
        pipe = Pipeline()
        pipe.process(np.asarray(g.draw(p, look, g.GREENS[(i - 1) % len(g.GREENS)], rnd)))
        return pipe, g.check(pipe.last_screen, p.truth)

    def test_mostly_lower_case(self):
        pipe, (right, wrong, unsure, mistakes) = self.page(29)
        self.assertIsNotNone(pipe.last_page)
        self.assertEqual((wrong, unsure), (0, 0), mistakes[:5])

    def test_bold_font(self):
        pipe, (right, wrong, unsure, mistakes) = self.page(8)
        self.assertIsNotNone(pipe.last_page)
        self.assertIn("Bold", pipe.last_screen.font)
        self.assertEqual(wrong, 0, mistakes[:5])

    def test_shading_under_scanlines_never_wrong(self):
        pipe, (right, wrong, unsure, mistakes) = self.page(11)
        if pipe.last_page is not None:
            self.assertEqual(wrong, 0, mistakes[:5])
