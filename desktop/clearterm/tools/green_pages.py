"""Green-on-black test screens made to trip ClearTerm up, run through it, with side-by-side pictures.

Every screen is the classic black background and green text, but each one is awkward in its own
way: look-alike characters (O 0 D Q, I 1 l |, S 5, B 8, Z 2, G 6), dense 132-column reports,
scrolling job logs, nearly empty screens, edge-to-edge text, boxes inside boxes, ASCII boxes,
inverse rows and fields, underscores under typed text, punctuation, character bar charts, mixed
case, bright and dim on one line, a cursor on a letter, tiny and huge text, bold, CRT glow,
scanlines, extra letter spacing, no smoothing, and fonts ClearTerm has never seen (those should
be shown as they are, never read wrong).

    WINDIR=/tmp/fakewin python tools/green_pages.py OUTDIR [N]

writes OUTDIR/NN-name.jpg (original left, ClearTerm right), OUTDIR/results.json and prints a table.
"""
import json
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))

from clearterm import glyphs  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from clearterm.render import Style  # noqa: E402
from clearterm.stress import ADJ, NAMES, SIZES, WORDS, Page  # noqa: E402
from helpers import compare  # noqa: E402

GREENS = [  # (text, bright, dim, background)
    ((86, 238, 101), (170, 255, 170), (40, 120, 50), (0, 0, 0)),
    ((51, 255, 51), (200, 255, 200), (20, 130, 20), (0, 0, 0)),
    ((65, 255, 0), (190, 255, 120), (30, 120, 0), (0, 0, 0)),
    ((0, 200, 0), (0, 255, 0), (0, 110, 0), (0, 0, 0)),
    ((60, 220, 90), (150, 255, 170), (30, 100, 45), (0, 14, 4)),
]
FONT_FILES = {
    "DejaVu Sans Mono": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "DejaVu Sans Mono Bold": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "Liberation Mono": "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "Liberation Mono Bold": "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "Courier New": os.path.join(glyphs.WINDOWS_FONTS, "cour.ttf"),
    # fonts ClearTerm has never seen: it must show these as they are, not read them wrong
    "FreeMono": "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
    "JetBrains Mono": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
}
KNOWN = {"DejaVu Sans Mono", "Liberation Mono", "Courier New"}

LOOKALIKE = "O0DQIl1|S5B8Z2G6"


def blank(seed, kind, cols=80, rows=24):
    p = Page(seed, kind, cols, rows, None, "")
    p.chars = [[" "] * cols for _ in range(rows)]
    p.colour = [["fg"] * cols for _ in range(rows)]
    p.inverse = [[False] * cols for _ in range(rows)]
    return p


def code(rnd, n=None):
    """A product or account code full of look-alike characters."""
    n = n or rnd.randint(5, 9)
    out = []
    for _ in range(n):
        r = rnd.random()
        out.append(rnd.choice("O0DQ0O1IS5B8Z2G6") if r < 0.6 else rnd.choice("ABCDEFGHJKLMNPRTUVWXY0123456789"))
    s = "".join(out)
    if rnd.random() < 0.4:
        k = rnd.randint(2, n - 2)
        s = s[:k] + rnd.choice("-/.") + s[k:]
    return s


def product(rnd):
    return " ".join([rnd.choice(ADJ), rnd.choice(WORDS), rnd.choice(SIZES)])


def money(rnd, big=False):
    v = rnd.uniform(0, 99999 if big else 999)
    s = "%.2f" % v
    if big and v >= 1000 and rnd.random() < 0.6:
        s = "{:,.2f}".format(v)
    if rnd.random() < 0.15:
        s = s + "-" if rnd.random() < 0.5 else "(" + s + ")"
    return s


def keybar(p, rnd, row):
    styles = [
        "F1=HELP  F3=EXIT  F5=REFRESH  F12=CANCEL",
        "PF3 END   PF7 BWD   PF8 FWD   PF12 RETURN",
        "(A)DD  (C)HANGE  (D)ELETE  (I)NQUIRE  (X)EXIT",
        "ENTER-CONTINUE  ESC-ABORT  ^P-PRINT  ^Z-QUIT",
        "1=SELECT  2=CHANGE  4=DELETE  5=DISPLAY",
        "CMD3=EXIT CMD7=BACK CMD8=FWD CMD12=CANCEL",
    ]
    p.put(1, row, rnd.choice(styles))


# ---- the screens -----------------------------------------------------------------------------

def s_lookalikes(seed, rnd):
    p = blank(seed, "look-alike codes")
    p.put(28, 0, "PART NUMBER CHECK", "bright")
    p.put(1, 2, "CODE        ALT CODE    SUPPLIER    BIN     QTY   ORDER NO")
    p.put(1, 3, "-" * 70)
    for r in range(4, 20):
        p.put(1, r, "%-11s %-11s %-11s %-7s %4d  %s" % (code(rnd), code(rnd), code(rnd, 6), code(rnd, 4),
                                                     rnd.randint(0, 999), "SO" + code(rnd, 6)))
    p.put(1, 21, "O = LETTER O    0 = ZERO    I = LETTER I    1 = ONE    S5 B8 Z2 G6")
    keybar(p, rnd, 23)
    return p


def s_report132(seed, rnd):
    p = blank(seed, "132-column report", 132, 30)
    p.put(0, 0, "RPT0412   BRANCH STOCK VALUATION   PERIOD 09/12/26" + " " * 40 + "PAGE 0001 OF 0012")
    p.put(0, 1, "=" * 131)
    p.put(0, 2, "CODE     DESCRIPTION                     UNIT  ON HAND  ALLOC  FREE   ON ORD  COST      VALUE        LAST SOLD  LAST REC   STATUS")
    p.put(0, 3, "-" * 131)
    for r in range(4, 27):
        oh = rnd.randint(0, 9999)
        p.put(0, r, "%-8s %-31s %-5s %7d %6d %6d %7d %-9s %-12s %-10s %-10s %s" % (
            code(rnd, 6), product(rnd)[:31], rnd.choice(["EA", "BOX", "M", "KG", "PK"]), oh, rnd.randint(0, 99),
            rnd.randint(0, 999), rnd.randint(0, 500), money(rnd), money(rnd, True),
            "%02d/%02d/%02d" % (rnd.randint(1, 28), rnd.randint(1, 12), rnd.randint(20, 26)),
            "%02d%s%02d" % (rnd.randint(1, 28), rnd.choice(["JAN", "FEB", "MAR", "OCT", "NOV", "DEC"]), rnd.randint(20, 26)),
            rnd.choice(["ACTIVE", "OBSOLETE", "SUPERSEDED", "HOLD", "*"])))
    p.put(0, 28, "TOTAL VALUE:  " + money(rnd, True) + "        LINES: 0023        *** END OF PAGE - MORE FOLLOWS ***")
    return p


def s_joblog(seed, rnd):
    p = blank(seed, "scrolling job log")
    msgs = [lambda: "JOB %05d STARTED BY %s" % (rnd.randint(0, 99999), code(rnd, 6)),
            lambda: "SPOOL FILE QPRINT%03d CREATED" % rnd.randint(0, 999),
            lambda: "*** ERROR 0X%04X: FILE NOT FOUND ***" % rnd.randint(0, 65535),
            lambda: "READ /USR/DATA/STK%04d.DAT OK" % rnd.randint(0, 9999),
            lambda: "LOCK WAIT ON RECORD %07d" % rnd.randint(0, 9999999),
            lambda: "BATCH %s POSTED: %d LINES" % (code(rnd, 6), rnd.randint(1, 999)),
            lambda: "WARNING: CREDIT LIMIT EXCEEDED ACCT %s" % code(rnd, 6),
            lambda: "CONNECTION TO HOST LB-%02d LOST, RETRYING (%d/5)" % (rnd.randint(0, 99), rnd.randint(1, 5)),
            lambda: "USER %s SIGNED ON AT TERMINAL TTY%02d" % (code(rnd, 5), rnd.randint(0, 99)),
            lambda: "TRANSACTION %s COMPLETE, RC=0" % code(rnd, 8)]
    for r in range(0, 22):
        t = "%02d:%02d:%02d" % (rnd.randint(6, 18), rnd.randint(0, 59), rnd.randint(0, 59))
        line = rnd.choice(msgs)()
        colour = "bright" if "ERROR" in line or "WARNING" in line else "fg"
        p.put(0, r, (t + " " + line)[:80], colour)
    p.put(0, 23, "> _")
    return p


def s_nearly_empty(seed, rnd):
    p = blank(seed, "nearly empty")
    choice = rnd.randrange(3)
    if choice == 0:
        p.put(30, 11, "LOGIN: ")
        p.put(30, 12, "PASSWORD: ")
    elif choice == 1:
        p.put(rnd.randint(0, 60), rnd.randint(0, 23), "READY")
    else:
        p.put(2, 22, "PLEASE WAIT - PROCESSING")
        p.put(2, 23, "0001234 RECORDS READ")
    return p


def s_full(seed, rnd):
    p = blank(seed, "edge to edge, every row full")
    for r in range(24):
        line = ""
        while len(line) < 80:
            line += rnd.choice([code(rnd), product(rnd), money(rnd), "|", "::", "."]) + " "
        p.put(0, r, line[:80])
    return p


def s_boxes(seed, rnd):
    p = blank(seed, "boxes inside boxes")
    p.box(0, 0, 23, 79, double=True)
    p.put(3, 0, " CUSTOMER MAINTENANCE ")
    p.box(2, 2, 10, 38)
    p.put(4, 2, " ACCOUNT ")
    p.put(4, 4, "ACCOUNT NO: " + code(rnd, 6))
    p.put(4, 5, "NAME:       " + rnd.choice(NAMES))
    p.put(4, 6, "BALANCE:    " + money(rnd, True))
    p.put(4, 7, "LIMIT:      " + money(rnd, True))
    p.box(2, 41, 10, 77)
    p.put(43, 2, " CONTACT ")
    p.put(43, 4, "TEL: 01582 %06d" % rnd.randint(0, 999999))
    p.put(43, 5, "FAX: 01582 %06d" % rnd.randint(0, 999999))
    p.box(12, 2, 20, 77)
    p.put(4, 12, " LAST 4 INVOICES ")
    for i in range(4):
        p.put(4, 14 + i, "INV%s   %s   %10s   %s" % (code(rnd, 6), "%02d/%02d/26" % (rnd.randint(1, 28), rnd.randint(1, 12)),
                                                    money(rnd), rnd.choice(["PAID", "OPEN", "PART PAID"])))
    p.box(15, 50, 19, 74, double=True)
    p.put(52, 16, "PRESS ENTER TO SAVE")
    p.put(52, 17, "OR ESC TO ABANDON")
    p.put(2, 22, "F1=HELP  F10=SAVE  ESC=EXIT")
    return p


def s_ascii_boxes(seed, rnd):
    p = blank(seed, "ASCII boxes and rules")
    p.put(0, 0, "+" + "-" * 78 + "+")
    for r in range(1, 23):
        p.put(0, r, "|")
        p.put(79, r, "|")
    p.put(0, 23, "+" + "-" * 78 + "+")
    p.put(30, 1, "DAILY TAKINGS")
    p.put(1, 2, "=" * 78)
    p.put(3, 4, "TILL   CASH         CARD         CHEQUE      ACCOUNT      TOTAL")
    p.put(3, 5, "----   ----------   ----------   ---------   ----------   ----------")
    for i in range(6):
        p.put(3, 6 + i, "%-4s   %10s   %10s   %9s   %10s   %10s" % ("T%02d" % (i + 1), money(rnd), money(rnd), money(rnd),
                                                                    money(rnd, True), money(rnd, True)))
    p.put(3, 13, "*" * 74)
    p.put(3, 14, "* GRAND TOTAL" + " " * 46 + "%12s *" % money(rnd, True))
    p.put(3, 15, "*" * 74)
    p.put(3, 17, "#####  ......  ~~~~~  ^^^^^  <<<>>>  {}[]()  \\\\//  @@@  %%%  &&&")
    p.put(3, 20, "PRESS <RETURN> TO CONTINUE")
    return p


def s_inverse(seed, rnd):
    p = blank(seed, "inverse rows and fields")
    p.bar(0, "ORDER ENTRY" + " " * 54 + "USER: " + code(rnd, 6))
    p.put(2, 2, "CUSTOMER:")
    p.put(13, 2, " %-20s " % rnd.choice(NAMES), inverse=True)
    p.put(40, 2, "ORDER NO:")
    p.put(51, 2, " %-10s " % code(rnd, 8), inverse=True)
    p.put(2, 4, "LN  CODE       DESCRIPTION                    QTY    PRICE      TOTAL")
    sel = rnd.randint(5, 14)
    for r in range(5, 15):
        line = "%02d  %-9s  %-29s %4d %8s %10s" % (r - 4, code(rnd, 7), product(rnd)[:29], rnd.randint(1, 99),
                                                  money(rnd), money(rnd))
        p.put(2, r, line, inverse=(r == sel))
    p.put(2, 17, "DISCOUNT %:")
    p.put(14, 17, " 05.0 ", inverse=True)
    p.put(30, 17, "DELIVERY:")
    p.put(40, 17, "Y", inverse=True)
    p.put(2, 19, "STATUS: ")
    p.put(10, 19, " ON HOLD ", "bright", inverse=True)
    p.bar(23, "F3=EXIT  F6=ADD LINE  F9=PRICE  F10=POST  F12=CANCEL")
    return p


def s_underscores(seed, rnd):
    p = blank(seed, "fields of underscores")
    p.put(25, 0, "NEW CUSTOMER", "bright")
    labels = ["SURNAME", "FORENAME", "ADDRESS 1", "ADDRESS 2", "TOWN", "POSTCODE", "PHONE", "EMAIL", "VAT REG"]
    for i, lab in enumerate(labels):
        r = 2 + i * 2
        p.put(2, r, (lab + " ").ljust(14, "."))
        w = rnd.randint(10, 40)
        p.put(17, r, "_" * w)
        if rnd.random() < 0.6:
            typed = {"EMAIL": "J.SMITH0@EXAMPLE.CO.UK", "PHONE": "07700 900%03d" % rnd.randint(0, 999),
                     "POSTCODE": "LU5 %d%s" % (rnd.randint(1, 9), rnd.choice(["AB", "QT", "ZZ"]))}.get(lab, product(rnd))
            p.put(17, r, typed[:w])
    p.put(2, 21, "ALL FIELDS MARKED * ARE REQUIRED")
    keybar(p, rnd, 23)
    return p


def s_punctuation(seed, rnd):
    p = blank(seed, "punctuation and symbols")
    p.put(2, 0, "TRANSACTION AUDIT  (C) 1994-2026 KEYLINE LTD.  ALL RIGHTS RESERVED.")
    rows = ["PATH:  C:\\KEYLINE\\DATA\\STK_01.DBF   /USR/LOCAL/BIN/KL-RUN.SH",
            "EMAIL: ORDERS@BRANCH-07.EXAMPLE.COM   WEB: HTTP://KL.LOCAL:8080/?ID=00412&X=1",
            "TIME:  09:41:07.233   DATE: 2026-12-09   09/12/26   09DEC26   09.12.2026",
            "MONEY: £1,234.56   -£12.00   (£45.10)   $9.99   €12,50   12.5%   +0.25",
            "MATHS: 2+2=4   10*3/2   A<B>C   X^2   ~APPROX   50% OFF!!   #1 SELLER",
            "QUOTE: 'SINGLE'  \"DOUBLE\"  `BACK`  [SQUARE]  {CURLY}  <ANGLE>  (ROUND)",
            "MISC:  @  #  &  *  _  |  ;  :  ?  !  ¬  ¦  §  ±  °  ½",
            "CODES: O0O0O0  I1I1I1  l1l1l1  S5S5S5  B8B8B8  Z2Z2Z2  G6G6G6  D0D0D0"]
    for i, t in enumerate(rows):
        p.put(2, 2 + i * 2, t)
    p.put(2, 20, "." * 30 + " END " + "." * 30)
    keybar(p, rnd, 23)
    return p


def s_chart(seed, rnd):
    p = blank(seed, "bar chart made of characters")
    p.put(20, 0, "WEEKLY SALES BY DAY (£000)", "bright")
    days = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    for i, d in enumerate(days):
        v = rnd.randint(2, 60)
        p.put(2, 3 + i * 2, "%s %5.1f |" % (d, v / 2))
        p.put(14, 3 + i * 2, rnd.choice("█▓#*=") * v)
    p.put(13, 18, "+" + "-" * 61)
    p.put(13, 19, "0         5        10        15        20        25        30")
    p.put(2, 21, "░░ TARGET   ▒▒ LAST YEAR   ██ THIS YEAR")
    return p


def s_mixed_case(seed, rnd):
    p = blank(seed, "mixed case and lower case")
    p.put(2, 0, "Customer Notes - Account " + code(rnd, 6), "bright")
    lines = ["Customer rang at 10:15 re: missing item on order SO" + code(rnd, 6) + ".",
             "Spoke to Dave in goods in, will chase supplier (ref " + code(rnd, 5) + ").",
             "Delivery booked for Thu 11/12/26 between 8am and 12pm.",
             "Note: gate code is 1O1O (letter O) - do NOT block the drive.",
             "Invoice queried, credit of £12.40 raised on CN" + code(rnd, 5) + ".",
             "all lower case line from an old system with tabs   and   gaps",
             "MIXED Case LINE With Odd CAPITALS and numbers 0O1lI",
             "e-mail sent to accounts@example.co.uk, cc: branch manager."]
    for i, t in enumerate(lines):
        p.put(2, 2 + i * 2, t)
    p.put(2, 22, "Press any key to return")
    return p


def s_bright_dim(seed, rnd):
    p = blank(seed, "bright and dim on one line")
    p.put(2, 0, "BIN LOCATION ENQUIRY", "bright")
    for r in range(2, 20):
        p.put(2, r, "%-8s" % code(rnd, 6), "bright")
        p.put(11, r, "%-28s" % product(rnd)[:28], "dim" if r % 3 == 0 else "fg")
        p.put(40, r, "%s-%02d-%02d" % (rnd.choice(["AAA", "BAB", "BBC", "AAD"]), rnd.randint(1, 12), rnd.randint(1, 16)), "bright")
        p.put(52, r, "%5d" % rnd.randint(0, 9999), "dim")
        if rnd.random() < 0.2:
            p.put(60, r, "LOW STOCK", "alert")
    p.put(2, 22, "DIM = NOT NAILED   BRIGHT = PRIMARY BIN", "dim")
    keybar(p, rnd, 23)
    return p


def s_cursor(seed, rnd):
    p = blank(seed, "cursor sitting on a letter")
    p.put(2, 0, "PRICE AMENDMENT")
    p.put(2, 2, "PRODUCT CODE: " + code(rnd, 6))
    p.put(2, 3, "DESCRIPTION:  " + product(rnd))
    p.put(2, 5, "OLD PRICE:    " + money(rnd))
    newp = money(rnd)
    p.put(2, 6, "NEW PRICE:    " + newp)
    col = 16 + rnd.randrange(len(newp))
    p.put(col, 6, newp[col - 16], inverse=True)   # the cursor block on one character
    p.put(2, 8, "REASON CODE:  ")
    p.put(16, 8, " ", inverse=True)
    p.put(2, 22, "TYPE THE NEW PRICE AND PRESS ENTER")
    return p


def s_two_columns(seed, rnd):
    p = blank(seed, "two columns of fields, tight")
    p.put(2, 0, "SUPPLIER DETAILS", "bright")
    left = ["SUPPLIER", "NAME", "ADDR1", "ADDR2", "TOWN", "PCODE", "TEL", "FAX", "CONTACT", "TERMS", "CURR", "VAT"]
    right = ["A/C BAL", "CR LIMIT", "LAST PAY", "LAST INV", "YTD PURCH", "YTD RETS", "DISC %", "LEAD TIME", "MIN ORDER",
             "CARRIAGE", "REBATE", "STATUS"]
    for i in range(12):
        p.put(1, 2 + i, "%-9s:%-28s" % (left[i], (code(rnd, 7) if i in (0, 6, 7) else product(rnd))[:28]))
        p.put(40, 2 + i, "%-10s:%-20s" % (right[i], money(rnd, True) if i < 6 else code(rnd, 4)))
    p.put(1, 16, "-" * 78)
    p.put(1, 17, "NOTES: " + "SEE FILE " + code(rnd, 8) + " FOR CONTRACT TERMS, REVIEWED " + "%02d/%02d/%02d" % (1, 4, 26))
    keybar(p, rnd, 23)
    return p


def s_alert(seed, rnd):
    p = blank(seed, "alerts and warning banners")
    p.put(2, 0, "GOODS RECEIVED NOTE  GRN" + code(rnd, 6))
    p.put(10, 4, "*" * 60, "alert")
    p.put(10, 5, "*" + " " * 58 + "*", "alert")
    p.put(10, 6, "*      WARNING: QUANTITY RECEIVED EXCEEDS ORDER BY 0012      *", "alert")
    p.put(10, 7, "*" + " " * 58 + "*", "alert")
    p.put(10, 8, "*" * 60, "alert")
    p.put(2, 11, "!!! SYSTEM MESSAGE FROM OPERATOR: BACKUP AT 18:00, SIGN OFF BY 17:55 !!!", "bright")
    p.put(2, 13, ">>> RECORD LOCKED BY USER " + code(rnd, 5) + " ON TTY07 <<<", "bright")
    p.put(2, 15, "ERR-0041: INVALID BIN LOCATION 'AAO-01-12-06' (DID YOU MEAN AA0?)", "alert")
    p.put(2, 22, "Y=ACCEPT  N=REJECT  H=HOLD")
    return p


def s_menu_numbers(seed, rnd):
    p = blank(seed, "menu with many numbered options")
    p.put(30, 0, "MASTER MENU", "bright")
    items = ["SALES ORDER ENTRY", "SALES ORDER AMEND", "STOCK ENQUIRY", "PRICE ENQUIRY", "GOODS RECEIVED",
             "RETURNS TO SUPPLIER", "BRANCH TRANSFERS", "CUSTOMER ENQUIRY", "ACCOUNT BALANCE", "CASH UP",
             "END OF DAY", "REPORTS MENU", "PRINTER SETUP", "PASSWORD CHANGE", "MESSAGES", "SIGN OFF",
             "STOCK TAKE", "QUOTATIONS", "BACK ORDERS", "DELIVERIES", "SYSTEM UTILITIES", "HELP"]
    for i, it in enumerate(items):
        c = 2 if i < 11 else 42
        r = 2 + (i % 11) * 2 if rnd.random() < 0.5 else 2 + (i % 11)
        p.put(c, r, "%2d. %s" % (i + 1, it))
    p.put(2, 23, "SELECTION ==> __")
    return p


SCREENS = [s_lookalikes, s_report132, s_joblog, s_nearly_empty, s_full, s_boxes, s_ascii_boxes, s_inverse,
           s_underscores, s_punctuation, s_chart, s_mixed_case, s_bright_dim, s_cursor, s_two_columns,
           s_alert, s_menu_numbers]

LOOKS = [  # (font, size, extra): extra = set of effects
    ("DejaVu Sans Mono", 18, ()), ("Liberation Mono", 18, ()), ("Courier New", 20, ()),
    ("DejaVu Sans Mono Bold", 18, ()), ("Liberation Mono Bold", 17, ()),
    ("DejaVu Sans Mono", 11, ("tiny",)), ("Liberation Mono", 12, ("tiny",)),
    ("DejaVu Sans Mono", 26, ()), ("Courier New", 17, ("nosmooth",)),
    ("Liberation Mono", 18, ("glow",)), ("DejaVu Sans Mono", 18, ("scanlines",)),
    ("Liberation Mono", 16, ("spaced",)), ("DejaVu Sans Mono", 16, ("tall",)),
    ("FreeMono", 19, ()), ("JetBrains Mono", 17, ()),
]


def draw(p, look, palette, rnd):
    face, size, extra = look
    font = ImageFont.truetype(FONT_FILES[face], size)
    cw = int(np.ceil(font.getlength("M") - 0.05)) + (2 if "spaced" in extra else rnd.choice([0, 0, 1]))
    asc, desc = font.getmetrics()
    ch = max(asc + desc, font.getbbox("_")[3] + 1, font.getbbox("█")[3]) + (8 if "tall" in extra else rnd.choice([0, 1, 2]))
    margin = rnd.choice([4, 8, 12])
    fg, bright, dim, bg = palette
    pal = {"fg": fg, "bright": bright, "dim": dim, "alert": bright}
    W, H = p.cols * cw + 2 * margin, p.rows * ch + 2 * margin
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.fontmode = "1" if "nosmooth" in extra else "L"
    for r in range(p.rows):
        for c in range(p.cols):
            x, y = margin + c * cw, margin + r * ch
            col = pal[p.colour[r][c]]
            if p.inverse[r][c]:
                d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=col)
                col = bg
            if p.chars[r][c] != " ":
                d.text((x, y), p.chars[r][c], font=font, fill=col)
    if "glow" in extra:
        halo = img.filter(ImageFilter.GaussianBlur(2.2))
        img = Image.fromarray(np.clip(np.asarray(img, np.int16) + np.asarray(halo, np.int16) * 0.6, 0, 255).astype(np.uint8))
    if "scanlines" in extra:
        a = np.asarray(img).astype(np.float32)
        a[1::2] *= 0.72
        img = Image.fromarray(a.astype(np.uint8))
    return img


def check(scr, truth):
    """(right, wrong, unsure, mistakes), lined up row for row, or line for line when the reader took
    two terminal rows as one (a screen with a blank line after every line, read as tall rows)."""
    from clearterm.glyphs import same_meaning
    best = compare(scr, truth)
    rows = [r for r in range(scr.rows) if any(c.ch != " " or not c.ok for c in scr.cells[r])]
    lines = [t for t in truth if t.strip()]
    if best[1] and len(rows) == len(lines):
        for dc in (-2, -1, 0, 1, 2):
            right = wrong = unsure = 0
            mistakes = []
            for r, want_line in zip(rows, lines):
                for c0, want in enumerate(want_line):
                    c = c0 + dc
                    if not 0 <= c < scr.cols:
                        continue
                    cell = scr.cells[r][c]
                    if want == " " and cell.ch == " ":
                        continue
                    if not cell.ok:
                        unsure += 1
                    elif same_meaning(cell.ch, want):
                        right += 1
                    else:
                        wrong += 1
                        mistakes.append((r, c, want, cell.ch))
            if right - wrong > best[0] - best[1]:
                best = (right, wrong, unsure, mistakes)
    return best


def side_by_side(src, out, title, note):
    from PIL import ImageFont as F
    f = F.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    small = F.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    w, h = src.size
    gap, top = 20, 66
    img = Image.new("RGB", (2 * w + 3 * gap, h + top + gap), (232, 232, 232))
    img.paste(src.convert("RGB"), (gap, top))
    img.paste(out.convert("RGB"), (2 * gap + w, top))
    d = ImageDraw.Draw(img)
    d.text((gap, 10), title, font=f, fill=(25, 25, 25))
    d.text((gap, 38), note, font=small, fill=(70, 70, 70))
    d.text((2 * gap + w, 10), "ClearTerm", font=f, fill=(25, 25, 25))
    if img.width > 2400:
        img = img.resize((2400, int(img.height * 2400 / img.width)), Image.LANCZOS)
    return img


def main():
    out = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 48
    os.makedirs(out, exist_ok=True)
    results = []
    pipe = Pipeline(Style())
    for i in range(n):
        rnd = random.Random(1000 + i)
        maker = SCREENS[i % len(SCREENS)]
        look = LOOKS[(i * 7) % len(LOOKS)]
        if maker is s_report132 and "tiny" not in look[2]:
            look = (look[0].replace(" Bold", ""), 12, ("tiny",)) if rnd.random() < 0.5 else look
        p = maker(i, rnd)
        img = draw(p, look, GREENS[i % len(GREENS)], rnd)
        rgb = np.asarray(img)
        res = pipe.process(rgb)
        scr = pipe.last_screen
        read = pipe.last_page is not None
        right, wrong, unsure, mistakes = check(scr, p.truth) if scr.grid is not None else (0, 0, 0, [])
        face = look[0]
        known = face.replace(" Bold", "") in KNOWN
        effects = ", ".join(look[2]) or "plain"
        row = {"n": i + 1, "screen": p.kind, "font": "%s %dpx" % (face, look[1]), "effects": effects,
               "known_font": known, "read": read, "right": right, "wrong": wrong if read else 0,
               "wrong_if_shown": wrong, "unsure": unsure, "mistakes": [list(m) for m in mistakes[:8]],
               "read_as": scr.font, "size": [img.width, img.height]}
        results.append(row)
        verdict = ("NOT READ (shown as it is)" if not read else
                   "%d WRONG" % wrong if wrong else "read, %d unsure" % unsure if unsure else "read perfectly")
        title = "%d. %s" % (i + 1, p.kind)
        note = "%s, %s  |  %s" % (row["font"], effects, verdict)
        name = "%02d-%s" % (i + 1, p.kind.replace(" ", "-").replace(",", ""))
        side_by_side(img, res, title, note).save(os.path.join(out, name + ".jpg"), quality=86)
        print("%2d %-32s %-26s %-10s %s %s" % (i + 1, p.kind[:32], row["font"][:26], effects[:10], verdict,
                                              mistakes[:4] if read and wrong else ""))
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(results, f, indent=1)
    shown = [r for r in results if r["read"]]
    print("read %d of %d; wrong letters on read screens: %d; unsure: %d" % (
        len(shown), len(results), sum(r["wrong"] for r in shown), sum(r["unsure"] for r in shown)))


if __name__ == "__main__":
    main()
