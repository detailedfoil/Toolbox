from pathlib import Path
import tempfile
import unittest

from helpers import ROOT  # noqa: F401
from clearterm import purchase as po


class PoTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)

    def test_review_preserves_codes(self):
        self.assertEqual(po.review("Product code\tQty\n00001\t15\nDR-35/2 1.50\nAb_X;09"),
                         [("00001", "15"), ("DR-35/2", "1.50"), ("Ab_X", "09")])
        for bad in ("", "CODE 0", "CODE -2", "P 1,000", "A 1 2", "2E+07 1", "X 0.0", "=F 5", "A 1\n"*501):
            with self.assertRaises(ValueError):
                po.review(bad)

    def test_simple_csv_and_ambiguous_headers(self):
        p = self.folder / "sample.csv"
        p.write_text('Demo PO\nQty,Description,SKU,Price\n7,"Gravel, 25kg",00015,5\n0,Sand,S-5,20\n')
        self.assertEqual(po.read_po(p), ([("00015", "7")], 2))
        p.write_text("Code,SKU,Qty\nA,9,5")
        with self.assertRaises(ValueError):
            po.read_po(p)
        p.write_text("Product Code;Quantity\nM3;3.5\nM3;5")
        self.assertEqual(po.read_po(p)[0], [("M3", "3.5"), ("M3", "5")])

    def test_excel_formats(self):
        from openpyxl import Workbook
        doc = Workbook()
        sh = doc.active
        sh.append(["Description", "SKU", "Order Qty"])
        sh.append([None, "00120", 1])
        sh.append([None, 23, 1.25])
        sh["B3"].number_format = "00000"
        sh.append([None, "=10/2", 5])
        sh.append([None, "AA", "=1+1"])
        sh.append([None, "AA", None])
        sh.append([None, 1234567890123456, 2])
        p = self.folder / "test.xlsx"
        doc.save(p)
        self.assertEqual(po.read_po(p), ([("00120", "1"), ("00023", "1.25")], 4))

    def test_pdf_table(self):
        # Generate a text PDF with a small, fixed table. No external test documents.
        from pypdf import PdfWriter
        from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
        writer = PdfWriter()
        page = writer.add_blank_page(width=595, height=842)
        font = DictionaryObject({NameObject("/"+k):NameObject("/"+v)
                                 for k,v in [("Type","Font"),("Subtype","Type1"),("BaseFont","Courier")]})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
        text = "BT /F1 12 Tf 40 700 Td (Product Code        Qty) Tj 0 -20 Td (009761              4) Tj ET"
        stream = DecodedStreamObject()
        stream.set_data(text.encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        path = self.folder / "test.pdf"
        with path.open("wb") as f:
            writer.write(f)
        self.assertEqual(po.read_po(path), ([("009761", "4")], 0))
