"""A Pillow copy of the Trade Counter Test Terminal (desktop/test-terminal), for tests on Linux.

It draws the same eight screens on the same 80 x 23 grid, green on black, so the reader can be
tested without Windows. Consolas and Lucida Console are not on Linux, so DejaVu Sans Mono and
Liberation Mono stand in. The real Windows captures (tests/fixtures/win-*.png, made by the
GitHub workflow) are the ones that matter; these are the quick everyday check.

    python3 -m clearterm.synth OUTDIR      writes screen-1.png ... screen-8.png
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

COLUMNS, ROWS, MARGIN = 80, 23, 10


def T(x, y, s):
    return (x, y, s, None)


def C(x, y, s, colour):
    return (x, y, s, colour)


MENU = [T(2, 1, "BRANCH SUPPLIES"), T(2, 3, "MAIN MENU"),
        T(4, 6, "1.  STOCK ENQUIRY"), T(4, 8, "2.  PRODUCT ENQUIRY"),
        T(4, 10, "3.  SALES ORDER"), T(4, 12, "4.  ORDER DETAILS"),
        T(4, 14, "5.  BRANCH STOCK")]
ENQUIRY = [T(2, 1, "STOCK ENQUIRY"), T(2, 3, "BRANCH REFERENCE     LB-014"),
           T(2, 5, "CODE"), T(19, 5, "DESCRIPTION"), T(58, 5, "STOCK"), T(69, 5, "PRICE"),
           T(2, 7, "DR-0110"), T(19, 7, "DRAINAGE PIPE"), T(60, 7, "128"), T(69, 7, "£18.40"),
           T(2, 8, "BN-0045"), T(19, 8, "PLASTIC BEND"), T(61, 8, "34"), T(70, 8, "£4.95"),
           T(2, 9, "LN-1800"), T(19, 9, "CONCRETE LINTEL"), T(62, 9, "9"), T(69, 9, "£37.50"),
           T(2, 10, "GR-0250"), T(19, 10, "CHANNEL GRATE"), T(61, 10, "54"), T(69, 10, "£12.08")]
ORDER = [T(2, 1, "SALES ORDER"), T(2, 3, "ORDER REFERENCE     SO-000146"), T(50, 3, "DATE     08/12/26"),
         T(2, 4, "CUSTOMER            TEST ACCOUNT"), T(50, 4, "DEPOT    LB-014"),
         T(2, 6, "CODE"), T(15, 6, "DESCRIPTION"), T(45, 6, "QTY"), T(52, 6, "UNIT"), T(61, 6, "NET"), T(70, 6, "VAT"),
         T(2, 8, "DR-0110"), T(15, 8, "110MM PVC DRAINAGE PIPE"), T(45, 8, "004"), T(52, 8, "18.40"), T(61, 8, "73.60"), T(70, 8, "14.72"),
         T(2, 9, "CO-011O"), T(15, 9, "FLEXIBLE COUPLING"), T(45, 9, "002"), T(53, 9, "6.05"), T(61, 9, "12.10"), T(71, 9, "2.42"),
         T(2, 10, "BN-0045"), T(15, 10, "45° PLASTIC BEND"), T(45, 10, "001"), T(53, 10, "4.95"), T(62, 10, "4.95"), T(71, 10, "0.99"),
         T(2, 11, "CR-I01L"), T(15, 11, "DELIVERY CREDIT"), T(44, 11, "-001"), T(52, 11, "10.00"), T(60, 11, "-10.00"), T(70, 11, "-2.00"),
         T(51, 14, "NET TOTAL"), T(68, 14, "£80.65"),
         T(51, 15, "VAT"), T(68, 15, "£16.13"),
         T(51, 17, "ORDER TOTAL"), T(68, 17, "£96.78")]
QUANTITY = [T(17, 7, "CHANGE QUANTITY"), T(17, 9, "ORDER REFERENCE"), T(48, 9, "DR-0110"),
            T(17, 10, "AVAILABLE STOCK"), T(48, 10, "00128"),
            T(17, 12, "STOCK QUANTITY"), T(48, 12, "00004"),
            T(17, 15, "ENTER  SAVE     ESC  CANCEL")]
CONFIRM = [T(27, 10, "CONFIRM STOCK TRANSFER"), T(27, 12, "MOVE 00004 TO DEPOT LB-015?"),
           T(27, 14, "ENTER YES     ESC NO")]
LEDGER = [T(1, 0, "STOCK ENQUIRY / BIN AVAILABILITY"),
          T(1, 2, "CODE        DESCRIPTION                      BIN     FREE ON ORD ALLOC PRICE"),
          T(1, 3, "-" * 76),
          T(1, 4, "IV-0O01     UNDERGROUND DRAINAGE PIPE        A-01      024    036   006 18.40"),
          T(1, 5, "IV-O001     UNDERGROUND DRAINAGE PIPE        A-02      002    000   002 18.04"),
          T(1, 6, "1L-I1IL     45° PVC BEND 110MM               B-11      000    240   120  4.95"),
          T(1, 7, "1L-I11L     87.5° PVC BEND 110MM             B-12      006    000   004  4.59"),
          T(1, 8, "S5-55S5     150×150 GRATE & FRAME            C-10      001    012   000 12.08"),
          T(1, 9, "S5-S555     225×225 GRATE & FRAME            C-11      054    018   022 21.80"),
          T(1, 10, "B8-B8B8     CONCRETE LINTEL 100×65×1800      Y-04     -001    008   001 37.50"),
          T(1, 11, "F6-G6B8     ½″ BRASS ADAPTOR BSP              E-02      017    000   001  3.05"),
          T(1, 12, "Z2-2Z2Z     M12 × 1.75 GALVANISED BOLT        H-01      005    999   100  0.08"),
          T(1, 13, "001128      TWIN WALL PIPE 6M [CLASS SN8]     Y-06      004    042   003 95.99"),
          T(1, 14, "000128      TWIN WALL PIPE 3M [CLASS SN8]     Y-07      040    000   000 59.99"),
          T(1, 15, "WH-771      REPLACEMENT SEAL (OLD STOCK)     RET       008    000   000  0.09"),
          T(1, 16, "-" * 76),
          T(1, 18, "TOTAL ITEMS: 012                      STOCK VALUE: £1,287.09")]
RED, YELLOW, DIM = 0x427aff, 0x53eafd, 0x225025
ALERTS = [T(2, 1, "BRANCH STOCK"), T(2, 3, "CODE"), T(22, 3, "DESCRIPTION"), T(58, 3, "STOCK"), T(69, 3, "PRICE"),
          T(2, 5, "XX-0000"), T(22, 5, "CHANNEL GRATE"), T(59, 5, "0000"), T(68, 5, "£012.08"),
          C(2, 6, "XX-00O0", RED), C(22, 6, "PLASTIC BEND", RED), C(59, 6, "0010", RED), C(68, 6, "£009.85", RED),
          C(2, 7, "XX-O000", YELLOW), C(22, 7, "CONCRETE LINTEL", YELLOW), C(59, 7, "-001", YELLOW), C(68, 7, "£037.50", YELLOW),
          T(2, 9, "ORDER REFERENCE   A0-00I1"), T(2, 11, "F2  CHANGE QUANTITY   F6  CHECK ALLOCATION"),
          C(2, 14, "WARNING: 0010 REQUESTED / 0000 AVAILABLE", RED),
          C(2, 15, "VAT CODE S20   −£0.05 CREDIT   RÉSERVÉ", YELLOW)]
STRESS = [T(1, 0, "WAREHOUSE ORDER EXCEPTION REPORT / END-OF-DAY RECONCILIATION"),
          T(1, 2, "REF           ITEM / EXCEPTION                               QTY       DELTA"),
          T(1, 3, "-" * 77),
          T(1, 4, "SO-000120     PVC→PE ADAPTOR 110×90MM                        0001      +0.15"),
          T(1, 5, "SO-000121     PACK OF ¼″ SEALS – RÉSERVÉ                      0048      −0.01"),
          T(1, 6, "SO-00O121     O0O0O0 / 1Il|1I / S5S5S5 / B8B8B8              0000       0.00"),
          C(1, 7, "SO-000122     BIN A-00→Y-01 / PART-CONSIGNMENT                0004     £10.08", DIM),
          T(1, 9, "     │ STOCK HOLD  │  NO RELEASE EXCEPT BY DUTY MANAGER"),
          T(1, 10, "     │ RECEIPT     │  SIX DIGITS, INCLUDING LEADING ZEROES"),
          T(1, 12, "F1 HELP │ F3 SAVE │ F5 STOCK │ F6 ALLOC │ F7 UP │ F8 DOWN │ F9 PRINT"),
          T(1, 15, "████  POSTING FAILED  ████      RETRY 00003 / 00120")]
EXCEPTION = [C(50, 12, "OVERRIDE DENIED", RED), T(50, 14, "REF  O0-I1-0088"),
             T(50, 15, "DELTA −£0.01"), T(50, 17, "STATUS █░▒▓    F9  EXIT")]

# (name, lines, boxes (left, top, right, bottom, double), box contents)
SCREENS = [
    ("Main menu", MENU, [], []),
    ("Stock enquiry", ENQUIRY, [], []),
    ("Sales order", ORDER, [], []),
    ("Quantity pop-up", ENQUIRY, [(14, 5, 67, 17, False)], [QUANTITY]),
    ("Nested confirmation", ENQUIRY, [(14, 5, 67, 17, False), (24, 8, 60, 16, True)], [QUANTITY, CONFIRM]),
    ("Dense stock ledger", LEDGER, [], []),
    ("Coloured warnings", ALERTS, [], []),
    ("Small print and text graphics", STRESS, [(48, 10, 77, 19, True)], [EXCEPTION]),
]

_WIN = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _first(*paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return paths[-1]


FONTS = {
    "consolas": _first(os.path.join(_WIN, "consola.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    "lucida": _first(os.path.join(_WIN, "lucon.ttf"), "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
}


def rgb(colourref):
    """A Windows COLORREF (0x00BBGGRR) as an (r, g, b) tuple."""
    return (colourref & 255, (colourref >> 8) & 255, (colourref >> 16) & 255)


def draw(index, width=1004, height=626):
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
    cw = (width - 2 * MARGIN) // COLUMNS
    ch = (height - 2 * MARGIN) // ROWS
    last = index == len(SCREENS) - 1
    if last:
        ch = ch * 3 // 4
    green = rgb(0x358a3c if last else 0x56ee65)
    size = max(7, min(cw * 5 // 3, ch - 1))
    if last:
        size = size * 4 // 5
    font = ImageFont.truetype(FONTS["lucida" if index >= 5 else "consolas"], size)
    d.fontmode = "L" if index >= 5 else "1"

    def put(col, row, text, colour=None):
        for i, c in enumerate(text):
            d.text((MARGIN + (col + i) * cw, MARGIN + row * ch), c, font=font,
                   fill=rgb(colour) if colour else green)

    def lines(items):
        for col, row, text, colour in items:
            put(col, row, text, colour)

    name, items, boxes, contents = SCREENS[index]
    lines(items)
    for (l, t, r, b, dbl), inner in zip(boxes, contents):
        d.rectangle([MARGIN + l * cw, MARGIN + t * ch, MARGIN + (r + 1) * cw - 1, MARGIN + (b + 1) * ch - 1], fill=(0, 0, 0))
        tl, tr, bl, br, hz, vt = "╔╗╚╝═║" if dbl else "┌┐└┘─│"
        w = r - l
        put(l, t, tl + hz * (w - 1) + tr)
        put(l, b, bl + hz * (w - 1) + br)
        for row in range(t + 1, b):
            put(l, row, vt)
            put(r, row, vt)
        lines(inner)
    put(2, 21, "ENTER NEXT   BACKSPACE PREVIOUS   HOME FIRST")
    put(64, 21, "SCREEN %d / %d" % (index + 1, terminal_screens()))
    return img


def terminal_screens():
    """How many screens the Test Terminal has: these 8, then the made-up pages."""
    from . import stress
    return len(SCREENS) + len(stress.TERMINAL_SEEDS)


def truth(index):
    """The text each grid cell should read as, row by row (for checking the reader)."""
    name, items, boxes, contents = SCREENS[index]
    grid = [[" "] * COLUMNS for _ in range(ROWS)]

    def put(col, row, text):
        for i, c in enumerate(text):
            if 0 <= col + i < COLUMNS:
                grid[row][col + i] = c

    for col, row, text, _ in items:
        put(col, row, text)
    for (l, t, r, b, dbl), inner in zip(boxes, contents):
        for row in range(t, b + 1):
            put(l, row, " " * (r - l + 1))
        tl, tr, bl, br, hz, vt = "╔╗╚╝═║" if dbl else "┌┐└┘─│"
        put(l, t, tl + hz * (r - l - 1) + tr)
        put(l, b, bl + hz * (r - l - 1) + br)
        for row in range(t + 1, b):
            put(l, row, vt)
            put(r, row, vt)
        for col, row, text, _ in inner:
            put(col, row, text)
    put(2, 21, "ENTER NEXT   BACKSPACE PREVIOUS   HOME FIRST")
    put(64, 21, "SCREEN %d / %d" % (index + 1, terminal_screens()))
    return ["".join(r) for r in grid]


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    for i in range(len(SCREENS)):
        draw(i).save(os.path.join(out, "screen-%d.png" % (i + 1)))
