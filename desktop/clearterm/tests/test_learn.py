"""Learning a font ClearTerm doesn't have (learn.py), on made-up copies of the work screens drawn in a
blocky stand-in screen font, with pretend text readers (so no OCR is needed to run these)."""
import os
import random
import sys
import tempfile
import unittest
from collections import Counter

import numpy as np

from helpers import HERE, compare  # noqa: F401  (puts ClearTerm on the path)

sys.path.insert(0, os.path.join(HERE, "..", "tools"))

from clearterm import learn  # noqa: E402
from clearterm.grid import Grid  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from clearterm.render import Style  # noqa: E402

import work_pages as wp  # noqa: E402

SX, SY = wp.SCALES[80]
MX, MY = 10, 6


def reader_for(page, lie=None):
    """A pretend text reader that knows the page: every word with its box, in the picture it is
    given. lie(ch, rnd) can change a letter (a reader's mistakes)."""
    rnd = random.Random(7)
    cw, ch = wp.NW * SX, wp.NH * SY
    W = page.cols * cw + 2 * MX

    def read(img):
        k = img.shape[1] / W
        ky = img.shape[0] / (page.rows * ch + 2 * MY)
        out = []
        for r, line in enumerate(page.chars):
            text = "".join(line)
            c = 0
            while c < len(text):
                if text[c] in " _─│┌┐└┘|":
                    c += 1
                    continue
                e = c
                while e < len(text) and text[e] not in " _─│┌┐└┘|":
                    e += 1
                word = text[c:e]
                if lie:
                    word = "".join(lie(x, rnd) for x in word)
                out.append((word, (MX + c * cw + 1) * k, (MY + r * ch + 3) * ky, ((e - c) * cw - 2) * k, ch * 0.7 * ky))
                c = e
        return out
    return read


class Switch:
    """One labeller that answers for whichever page is on screen."""

    def __init__(self, lie=None):
        self.page, self.lie = None, lie

    def __call__(self, img):
        return reader_for(self.page, self.lie)(img)


def run(pages, labeller, folder=None):
    pipe = Pipeline(Style(), sources=[], learner=learn.Learner(labeller, folder))
    pipe.reader.learner.min_gap = 0
    results = []
    for p in pages:
        labeller.page = p
        img = wp.draw(p, SX, SY, (MX, MY))
        pipe.process(np.asarray(img))
        scr = pipe.last_screen
        for row in (scr.cells if scr.grid is not None else []):
            for cell in row:
                if cell.under and cell.ch == " ":
                    cell.ch = "_"
        results.append((compare(scr, p.truth) if scr.grid is not None else (0, 0, 0, []), pipe.last_page is not None))
    return results


def pages(seeds):
    out = []
    for s in seeds:
        for maker in (wp.order_entry, wp.main_menu, wp.customer, wp.invoice_box):
            out.append(maker(random.Random(s * 10 + len(out))))
    return out


class ShapesTest(unittest.TestCase):
    def test_lines_known_by_shape(self):
        h, w = 28, 12
        z = np.zeros((h, w), np.float32)
        hz = z.copy()
        hz[14, :] = 1
        self.assertEqual(learn.shape_char(hz), "─")
        vt = z.copy()
        vt[:, 6] = 1
        self.assertEqual(learn.shape_char(vt), "│")
        corner = z.copy()
        corner[14, 6:] = 1
        corner[14:, 6] = 1
        self.assertEqual(learn.shape_char(corner), "┌")
        under = z.copy()
        under[26:, :] = 1
        self.assertEqual(learn.shape_char(under), "_")
        letter = z.copy()
        letter[5:20, 3] = 1
        letter[5, 3:9] = 1
        self.assertIsNone(learn.shape_char(letter))

    def test_underline_taken_off_letters_only(self):
        g = Grid(0, 0, 12, 28, 3, 1)
        ink = np.zeros((28, 36), np.uint8)
        ink[26:28, :] = 200          # a line along the bottom of all three cells
        ink[5:20, 15:17] = 200       # a letter in the middle one
        out, under = learn.strip_underlines(ink, g)
        self.assertEqual(under, {(0, 1)})
        self.assertFalse(out[26:, 12:24].any())
        self.assertTrue(out[26:, :12].all())     # an underscore on its own stays

    def test_case_and_clashes_checked(self):
        h, w = 28, 12
        E = np.zeros((h, w), np.float32)
        E[5:21, 2:4] = 1
        E[5, 2:10] = E[12, 2:9] = E[20, 2:10] = 1
        H = np.zeros((h, w), np.float32)
        H[5:21, 2:4] = H[5:21, 8:10] = 1
        H[12, 2:10] = 1
        T = np.zeros((h, w), np.float32)
        T[5, 1:11] = 1
        T[5:21, 5:7] = 1
        small_o = np.zeros((h, w), np.float32)
        small_o[10:21, 2:10] = 1
        small_o[12:19, 4:8] = 0
        pics = [E, H, T, small_o, small_o.copy()]
        votes = [Counter("EE"), Counter("HH"), Counter("TT"), Counter("OO"), Counter("oo")]
        labels = learn.checked_labels(pics, votes, [""] * 5)
        self.assertEqual(labels[:3], ["E", "H", "T"])
        # the small o called a capital O is taken back (its tally is shared with the other o's)
        self.assertEqual(labels[3], learn.UNKNOWN)


    def test_misreadings_windows_makes_are_caught(self):
        """Windows' reader called a dotted 0 an 8, a | an I, and an m something accented."""
        def big(ch):
            return np.kron(wp.native(ch).astype(np.float32), np.ones((2, 2), np.float32))
        letters = "EHTPRN"
        pics = [big(c) for c in letters] + [big("0"), big("8"), big("|"), big("I")]
        votes = [Counter(c * 3) for c in letters] + [Counter("888"), Counter("888"), Counter("III"), Counter("III")]
        labels = learn.checked_labels(pics, votes, [""] * len(pics))
        self.assertEqual(labels[:6], list(letters))
        self.assertEqual(labels[6], learn.UNKNOWN)      # the dotted 0 isn't pinched like an 8
        self.assertEqual(labels[7], "8")
        self.assertEqual(labels[8], "|")                # goes below the line: not an I
        self.assertEqual(labels[9], "I")
        g = Grid(0, 0, 12, 28, 10, 1)
        filled = {(0, c) for c in range(10)}
        got = learn.words_to_cells([("Item", 1, 3, 46, 20), ("mañ", 60, 3, 34, 20)], g, filled)
        self.assertEqual("".join(ch for _, _, ch in got), "Item")


class LearnTest(unittest.TestCase):
    def test_learns_from_a_good_reader(self):
        res = run(pages([1, 2]), Switch())
        wrong = sum(r[0][1] for r in res)
        self.assertEqual(wrong, 0, [r[0][3][:5] for r in res if r[0][1]])
        # by the second round almost everything is read
        for (right, wrong, unsure, _), shown in res[4:]:
            self.assertTrue(shown)
            self.assertGreater(right, 6 * unsure)

    def test_a_reader_that_mixes_letters_up_never_makes_a_wrong_letter(self):
        def lie(ch, rnd):
            # a third of zeros come back as 8 or 6, a quarter of l's as 1 and capital O as 0
            if ch == "0" and rnd.random() < 0.34:
                return rnd.choice("86")
            if ch == "l" and rnd.random() < 0.25:
                return "1"
            if ch == "O" and rnd.random() < 0.25:
                return "0"
            return ch
        res = run(pages([1, 2, 3]), Switch(lie))
        self.assertEqual(sum(r[0][1] for r in res), 0, [r[0][3][:5] for r in res if r[0][1]])

    def test_kept_between_runs(self):
        with tempfile.TemporaryDirectory() as d:
            run(pages([1]), Switch(), d)
            self.assertTrue(any(f.startswith("learned-font-") for f in os.listdir(d)))

            class Mute(Switch):
                def __call__(self, img):
                    return []
            # nothing to learn from this time: what was learned before still reads
            res = run(pages([4])[:2], Mute(), d)
            self.assertEqual(sum(r[0][1] for r in res), 0)
            self.assertTrue(all(shown for _, shown in res))


if __name__ == "__main__":
    unittest.main()
