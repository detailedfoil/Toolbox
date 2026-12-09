"""What the layout reader finds on each test screen."""
import unittest

import numpy as np

from helpers import ROOT  # noqa: F401
from clearterm import synth
from clearterm.layout import analyse
from clearterm.ocr import Reader


def kinds(region):
    return [b.kind for b in region.blocks]


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = Reader()
        mem = {}
        cls.pages = []
        for i in range(len(synth.SCREENS)):
            cls.pages.append(analyse(r.read(np.asarray(synth.draw(i).convert("RGB"))), mem))

    def test_menu(self):
        p = self.pages[0]
        self.assertEqual(kinds(p.screen), ["title", "subtitle", "menu"])
        items = p.screen.blocks[2].data["items"]
        self.assertEqual([it["key"] for it in items], ["1", "2", "3", "4", "5"])
        self.assertEqual(items[2]["label"].text, "SALES ORDER")
        self.assertEqual([k.text for k, l in p.footer], ["ENTER", "BACKSPACE", "HOME"])
        self.assertEqual([s.text for s in p.status], ["SCREEN 1 / 8"])

    def test_stock_table(self):
        p = self.pages[1]
        t = next(b for b in p.screen.blocks if b.kind == "table").data
        self.assertEqual([h.text for h in t["header"]], ["CODE", "DESCRIPTION", "STOCK", "PRICE"])
        self.assertEqual(t["kinds"], ["code", "words", "number", "number"])
        self.assertEqual([c.text for c in t["rows"][1]["cells"]], ["BN-0045", "PLASTIC BEND", "34", "£4.95"])

    def test_sales_order(self):
        p = self.pages[2]
        self.assertEqual(kinds(p.screen), ["title", "fields", "table", "fields"])
        f = p.screen.blocks[1].data["rows"]
        self.assertEqual([(a.text, v.text) for a, v in f[0]], [("ORDER REFERENCE", "SO-000146"), ("DATE", "08/12/26")])
        t = p.screen.blocks[2].data
        self.assertEqual(len(t["header"]), 6)
        self.assertEqual(t["rows"][3]["cells"][4].text, "-10.00")

    def test_popup_and_its_background(self):
        p = self.pages[3]
        self.assertEqual(len(p.boxes), 1)
        box = p.boxes[0]
        self.assertEqual((box.top, box.left, box.bottom, box.right), (5, 14, 17, 67))
        self.assertEqual(kinds(box), ["title", "fields", "keys"])
        # the table behind it was seen on screen 2, so it is still whole
        self.assertIn("table", kinds(p.screen))

    def test_nested_popups(self):
        p = self.pages[4]
        self.assertEqual([b.double for b in p.boxes], [False, True])
        self.assertEqual(p.boxes[1].blocks[0].data["piece"].text, "CONFIRM STOCK TRANSFER")
        self.assertEqual(kinds(p.boxes[0]), ["title", "fields", "keys"])  # the covered box, from memory

    def test_ragged_ledger(self):
        t = next(b for b in self.pages[5].screen.blocks if b.kind == "table").data
        self.assertEqual([h.text for h in t["header"]],
                         ["CODE", "DESCRIPTION", "BIN", "FREE", "ON ORD", "ALLOC", "PRICE"])
        self.assertEqual(len(t["rows"]), 12)
        self.assertEqual([c.text for c in t["rows"][7]["cells"]][-2:], ["001", "3.05"])

    def test_coloured_rows_and_warnings(self):
        p = self.pages[6]
        t = next(b for b in p.screen.blocks if b.kind == "table").data
        self.assertEqual([r["tone"] for r in t["rows"]], ["normal", "amber", "yellow"])
        alerts = [b for b in p.screen.blocks if b.kind == "alert"]
        self.assertEqual(len(alerts), 2)
        self.assertIn("keys", kinds(p.screen))

    def test_stress_screen(self):
        p = self.pages[7]
        box = p.boxes[0]
        self.assertTrue(box.double)
        self.assertEqual(box.blocks[0].data.get("level"), "danger")
        alert = next(b for b in p.screen.blocks if b.kind == "alert")
        self.assertEqual(alert.data["parts"][0].text, "POSTING FAILED")
        self.assertTrue(alert.data["parts"][-1].cut)  # the rest is behind the pop-up


if __name__ == "__main__":
    unittest.main()
