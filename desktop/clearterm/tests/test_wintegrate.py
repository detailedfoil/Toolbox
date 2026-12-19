"""Synthetic menus and simulated window handles. No captured screens."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from helpers import ROOT  # noqa: F401
from clearterm import casing, learn, wintegrate
from clearterm.app import Engine, ReadCancelled, window_labels
from clearterm.bitmap import GLYPHS
from clearterm.pipeline import Pipeline


def menu(sparse, bright=235):
    canvas = np.zeros((24*27, 80*12, 3), np.uint8)
    def put(r, c, text, level, invert=False):
        for i, ch in enumerate(text):
            arr = np.array(list(GLYPHS[ch]), dtype=float).reshape(27, 12) / 7 if ch != " " else np.zeros((27, 12))
            if invert:
                arr = 1 - arr
            left = (c + i) * 12
            canvas[r*27:(r+1)*27, left:left+12, 1] = np.rint(arr * level)
    put(0, 0, "01/02/03", bright)
    put(0, 34, "Demo office", bright)
    put(0, 71, "AB/000017", bright)
    put(1, 0, "-"*80, bright)
    put(1, 24, "Sample menu for training", bright, True)
    put(2, 29, "-= DEMO OPTIONS =-", 126, True)
    for k in range(6 if sparse else 15):
        r = 4 + (2 if sparse else 1) * k
        put(r, 22, "TUDE.", 120)
        put(r, 28, "%2d. Select Item / Test Item" % (k+1), bright)
    put(21, 0, "-" * 80, bright)
    put(23, 0, "Enter option or END", bright)
    client = np.full((900, 1050, 3), 212, np.uint8)
    client[28:-22, 3:-3] = 0
    client[130:130+648, 45:45+960] = canvas
    return client


class HostTest(unittest.TestCase):
    def test_case(self):
        self.assertEqual(casing.menu_label("List Depot Items / Find Items"), "List depot items / find items")
        self.assertEqual(casing.menu_label("RETURN VAT FOR AP-010A £12.00 END"), "Return VAT for AP-010A £12.00 END")
        self.assertEqual(casing.menu_label("Show POS Items myItems"), "Show POS items myItems")
        self.assertEqual(casing.menu_label("View Test/Print"), "View test/print")

    def test_title(self):
        self.assertTrue(wintegrate.is_target("wIntegrate: Demo"))
        self.assertFalse(wintegrate.is_target("Notes on wIntegrate"))
        self.assertFalse(wintegrate.is_target("wIntegrate installation"))

    def test_position(self):
        wins = [(2, "Demo"), (1, "Demo"), (3, "Different")]
        positions = {1: (0, 20, 900, 960), 2: (905, 20, 900, 960)}
        self.assertEqual(window_labels(wins, positions.get), ["[Right]  Demo", "[Left]  Demo", "Different"])
        self.assertEqual(window_labels(wins, lambda h: None)[0], "[Window 1]  Demo")

    def test_menu_spacing_and_chrome(self):
        pipe = Pipeline(host=True, learner=learn.Learner(Mock(return_value=[])))
        with patch.object(pipe.reader, "_choose_grid", side_effect=AssertionError("font search")):
            for sparse, bright in [(True, 235), (False, 235), (False, 150), (True, 190)]:
                frame = menu(sparse, bright)
                self.assertEqual(wintegrate.viewport(frame), (3, 28, 1047, 878))
                image = pipe.process(frame)
                self.assertIs(pipe.process(frame.copy()), image)
                self.assertTrue(np.array_equal(np.asarray(image)[:28], frame[:28]))
                self.assertTrue(np.array_equal(np.asarray(image)[-22:], frame[-22:]))
                scr = pipe.last_screen
                self.assertEqual((scr.cols, scr.rows), (80, 24))
                self.assertEqual(scr.font, "wIntegrate bitmap")
                self.assertIn("AB/000017", scr.text(0))
                self.assertIn("Select Item", scr.text(4))
                self.assertEqual(sum(len(b.data["items"]) for b in pipe.last_page.screen.blocks
                                     if b.kind == "menu"), 6 if sparse else 15)
        pipe.reader.learner.labeller.assert_not_called()

    def test_unknown_keeps_pixels(self):
        frame = menu(True)
        x, y = 45 + 32*12, 130 + 4*27
        frame[y:y+27, x:x+12, 1] = 0
        frame[y+4:y+21, x+2:x+10, 1] = 200
        p = Pipeline(host=True, learner=learn.Learner(Mock(return_value=[])))
        p.process(frame)
        self.assertFalse(p.last_screen.cells[4][32].ok)
        self.assertGreater(p.last_screen.patch(4, 32).max(), 100)

    def test_blank_and_rules_alone_do_not_match(self):
        frame = np.zeros((648, 960), np.uint8)
        self.assertIsNone(wintegrate.menu_grid(frame))
        frame[[40,580],:] = 240
        self.assertIsNone(wintegrate.menu_grid(frame))

    def test_disable_cancels_read_even_if_reenabled(self):
        engine = Engine.__new__(Engine)
        engine._target_lock = threading.RLock()
        engine._reading = engine._generation = 0
        engine.running = True
        engine.say = Mock()
        engine.overlay = SimpleNamespace(enabled=True, clear=Mock(), show_frame=Mock())
        engine.toggle()
        with self.assertRaises(ReadCancelled):
            engine._on_step("Next step", .25)
        engine.toggle()
        with self.assertRaises(ReadCancelled):
            engine._publish(b"", 10, 10)
        engine.overlay.show_frame.assert_not_called()
