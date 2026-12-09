import unittest

from helpers import ROOT  # noqa: F401
from clearterm.casing import is_code, name_case, sentence


class CasingTest(unittest.TestCase):
    def test_sentence_case(self):
        self.assertEqual(sentence("BRANCH SUPPLIES"), "Branch supplies")
        self.assertEqual(sentence("STOCK ENQUIRY / BIN AVAILABILITY", title=True), "Stock enquiry / Bin availability")
        self.assertEqual(sentence("REPLACEMENT SEAL (OLD STOCK)"), "Replacement seal (old stock)")
        self.assertEqual(sentence("PACK OF ¼″ SEALS – RÉSERVÉ"), "Pack of ¼″ seals – réservé")
        self.assertEqual(sentence("½″ BRASS ADAPTOR BSP"), "½″ brass adaptor BSP")

    def test_codes_kept_exactly(self):
        for t in ["LB-014", "£18.40", "110MM", "SN8", "IV-0O01", "SO-00O121", "-001", "08/12/26", "VAT", "PVC",
                  "BSP", "XX", "PVC→PE", "£1,287.09", "A-01"]:
            self.assertTrue(is_code(t), t)
        self.assertEqual(sentence("MOVE 00004 TO DEPOT LB-015?"), "Move 00004 to depot LB-015?")
        self.assertEqual(sentence("TWIN WALL PIPE 6M [CLASS SN8]"), "Twin wall pipe 6M [class SN8]")

    def test_unsure_characters_untouched(self):
        self.assertEqual(sentence("STATUS \x00\x00"), "Status \x00\x00")

    def test_names(self):
        self.assertEqual(name_case("TEST ACCOUNT"), "Test Account")

    def test_mixed_case_left_alone(self):
        self.assertEqual(sentence("Already Fine"), "Already Fine")


if __name__ == "__main__":
    unittest.main()
