"""Offline PO rehearsal. Only propose rows from identifiable tables.
Nothing here addresses a target window, sends keys or saves document data.
"""
import csv
import io
import re
import zipfile
from pathlib import Path

MAX_DOC = 12 * 1024 * 1024
MAX_LINES = 500
CODE = {"code", "itemcode", "product", "productcode", "part", "partnumber", "sku",
        "partno", "itemnumber", "itemno", "productno", "productnumber", "stockcode",
        "suppliercode", "supplierpartnumber", "material", "materialcode", "articlecode"}
COUNT = {"qty", "quantity", "orderquantity", "orderqty", "qtyordered", "quantityordered", "orderedqty"}


def _heading(s):
    return re.sub(r"[^a-z0-9]", "", s.casefold())


def columns(row):
    left = [i for i, s in enumerate(row) if _heading(s) in CODE]
    right = [i for i, s in enumerate(row) if _heading(s) in COUNT]
    if len(left) == len(right) == 1:
        return left[0], right[0]


def valid(code, qty):
    return (re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./+-]{0,63}", code)
            and not re.fullmatch(r"\d+(?:\.\d+)?[Ee][+-]?\d+", code)
            and re.fullmatch(r"\d{1,9}(?:\.\d{1,4})?", qty, re.ASCII)
            and any(n in "123456789" for n in qty))


def review(text):
    items = []
    if len(text) > 128*1024:
        raise ValueError("Too much text. Try one smaller PO.")
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        stripped = line.strip()
        parts = (re.split(r"\s*[,;\t]\s*", stripped)
                 if re.search(r"[,;\t]", stripped) else stripped.split())
        if not items and len(parts) == 2 and columns(parts) == (0, 1):
            continue
        if len(parts) != 2 or not valid(*parts):
            raise ValueError("Line %d needs one code and one positive quantity. Use a dot for decimals." % n)
        items.append(tuple(parts))
    if not 1 <= len(items) <= MAX_LINES:
        raise ValueError("Enter between 1 and %d PO lines." % MAX_LINES)
    return items


def candidates(rows, *, header_required=True):
    mapping, width = None, 0
    skipped, items = 0, []
    for n, raw in enumerate(rows, 1):
        if n > 4000 or len(raw) > 128:
            raise ValueError("This table is too large. Paste the code and quantity columns instead.")
        row = [c.strip() for c in raw]
        if not any(row):
            continue
        found = columns(row)
        if found:
            mapping, width = found, len(row)
            continue
        if any(_heading(s) in COUNT for s in row) and any(_heading(s) in CODE for s in row):
            raise ValueError("More than one possible code or quantity column. Paste the two correct columns.")
        if mapping is None and not header_required and len(row) == 2 and valid(*row):
            mapping, width = (0, 1), 2
        if not mapping or len(row) != width:
            skipped += 1
            continue
        code, qty = (row[k] for k in mapping)
        if not valid(code, qty):
            skipped += 1
            continue
        items.append((code, qty))
        if len(items) > MAX_LINES:
            raise ValueError("Too many items. Split the PO into smaller batches.")
    if not items:
        raise ValueError("No reliable code and quantity columns. Paste the two columns instead.")
    return items, skipped


def _excel(data):
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(e.file_size for e in archive.infolist()) > 48*1024*1024:
            raise ValueError("Workbook is too large.")
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        sheet = book.worksheets[0]
        if (sheet.max_row or 0) > 4000 or (sheet.max_column or 0) > 128:
            raise ValueError("Paste the two columns from this large worksheet.")
        def value(cell):
            v = cell.value
            if v is None or cell.data_type in ("f", "e", "b") or cell.is_date:
                return ""
            if cell.data_type == "n":
                fmt = cell.number_format or "General"
                if isinstance(v, int) and len(str(v)) > 15:
                    return ""
                if isinstance(v, int) and re.fullmatch(r"0{1,64}", fmt):
                    return str(v).zfill(len(fmt))
                if fmt != "General":
                    return ""
            return str(v)
        for row in sheet.iter_rows():
            yield [value(c) for c in row]
    finally:
        book.close()


def _pdf(data):
    from pypdf import PdfReader
    doc = PdfReader(io.BytesIO(data))
    if doc.is_encrypted or len(doc.pages) > 30:
        raise ValueError("Use an unlocked PO with 30 pages or fewer.")
    for page in doc.pages:
        for line in page.extract_text(extraction_mode="layout").splitlines():
            if line.strip():
                yield re.split(r"\s{2,}", line.strip())


def read_po(path):
    path = Path(path)
    with path.open("rb") as stream:
        data = stream.read(MAX_DOC + 1)
    if len(data) > MAX_DOC:
        raise ValueError("Choose a PO smaller than 12 MB.")
    ext = path.suffix.lower()
    if ext == ".pdf":
        return candidates(_pdf(data))
    if ext == ".xlsx":
        return candidates(_excel(data))
    if ext not in (".csv", ".tsv", ".txt"):
        raise ValueError("Choose a CSV, TSV, TXT, XLSX or text PDF.")
    text = data.decode("utf-8-sig")
    first = text[:10000]
    sep = max(("\t", ",", ";"), key=first.count)
    if sep not in first:
        return review(text), 0
    return candidates(csv.reader(io.StringIO(text), delimiter=sep), header_required=False)
