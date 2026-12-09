"""Made-up terminal pages of every sort, for stress testing ClearTerm.

Each page is built from a seed, so the same seed always makes the same page. Pages mix menus,
forms (colons, dotted leaders, underscores, brackets), tables (rules of - = or ─, line numbers,
totals), reports at 132 columns, pop-up boxes, inverse header bars and every common style of
key bar (F3=Exit, PF3 EXIT, <F4> Prompt, [ESC] Back, F1-Help, 1=Select 2=Change ...), in green,
amber, white, cyan and white-on-blue.

    page = make(seed)           a Page: its grid of characters, colours and what it is
    img = draw(page)            drawn with Pillow (Windows: tools/win_pages.py draws with GDI)
    page.truth                  the text of each row, for checking the reader
"""
import random

import numpy as np
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

from . import glyphs

WORDS = ["PIPE", "BEND", "COUPLING", "GRATE", "LINTEL", "ADAPTOR", "SEAL", "VALVE", "TAP", "SCREW",
         "BOLT", "WASHER", "NUT", "BRACKET", "HINGE", "HANDLE", "LOCK", "CABLE", "SOCKET", "SWITCH",
         "PLASTER", "CEMENT", "SAND", "TIMBER", "BATTEN", "BOARD", "SHEET", "PANEL", "TILE", "GROUT",
         "SEALANT", "ADHESIVE", "PRIMER", "PAINT", "BRUSH", "ROLLER", "TAPE", "GLOVES", "BOOTS", "DRILL"]
ADJ = ["PVC", "COPPER", "BRASS", "GALVANISED", "STAINLESS", "WHITE", "BLACK", "GREY", "HEAVY DUTY",
       "COMPRESSION", "SOLVENT WELD", "PUSH FIT", "EXTERIOR", "INTERIOR", "QUICK DRY", "TRADE"]
SIZES = ["15MM", "22MM", "28MM", "110MM", "40MM", "M8", "M10", "M12", "2.4M", "3M", "25KG", "5L",
         "1L", "50MM", "100MM", "12.5MM", "6X50", "4X40", "300ML", "1/2\"", "3/4\""]
NAMES = ["SMITH BUILDERS LTD", "A JONES", "PATEL PLUMBING", "GREEN & SONS", "CASH SALE", "B WILLIAMS",
         "TOP NOTCH ROOFING", "COUNTY COUNCIL", "R TAYLOR", "NORTH WEST LETTINGS", "M O'BRIEN"]
TITLES = ["STOCK ENQUIRY", "PRODUCT MAINTENANCE", "CUSTOMER ACCOUNT", "SALES LEDGER", "PURCHASE ORDER",
          "GOODS RECEIVED", "BRANCH TRANSFER", "PRICE ENQUIRY", "DELIVERY SCHEDULE", "CREDIT NOTE",
          "STOCK ADJUSTMENT", "ORDER ENTRY", "QUOTATION", "SUPPLIER DETAILS", "BIN LOCATIONS",
          "DAILY TAKINGS", "RETURNS", "BACK ORDERS", "CASH UP", "USER MAINTENANCE"]
MENU_ITEMS = ["STOCK ENQUIRY", "PRICE ENQUIRY", "ORDER ENTRY", "ORDER AMENDMENT", "DESPATCH",
              "GOODS IN", "RETURNS", "CUSTOMER ENQUIRY", "ACCOUNT BALANCE", "REPORTS", "END OF DAY",
              "PRINTER SETUP", "CHANGE PASSWORD", "SIGN OFF", "BRANCH TRANSFERS", "QUOTATIONS",
              "CASH SALES", "CREDIT NOTES", "STOCK TAKE", "MESSAGES"]
FIELD_LABELS = ["CUSTOMER NO", "ACCOUNT", "NAME", "ADDRESS", "POSTCODE", "TELEPHONE", "CONTACT",
                "ORDER NO", "ORDER DATE", "DELIVERY DATE", "REFERENCE", "DEPOT", "SALESMAN", "TERMS",
                "CREDIT LIMIT", "BALANCE", "LAST PAYMENT", "VAT NO", "PRODUCT", "SUPPLIER",
                "COST PRICE", "SELL PRICE", "STOCK", "ON ORDER", "ALLOCATED", "BIN", "UNIT", "STATUS"]

THEMES = [  # (name, foreground, background, bright, dim, alert)
    ("green", (86, 238, 101), (0, 0, 0), (170, 255, 170), (40, 120, 50), (255, 80, 80)),
    ("amber", (255, 176, 0), (0, 0, 0), (255, 220, 120), (150, 100, 0), (255, 80, 80)),
    ("white", (210, 210, 210), (0, 0, 0), (255, 255, 255), (120, 120, 120), (255, 90, 90)),
    ("cyan", (80, 220, 230), (0, 0, 0), (200, 255, 255), (40, 110, 120), (255, 110, 110)),
    ("blue", (230, 230, 230), (0, 0, 160), (255, 255, 80), (150, 150, 220), (255, 120, 120)),
    ("grey-green", (0, 255, 0), (16, 24, 16), (180, 255, 180), (0, 130, 0), (255, 255, 0)),
]

KEYBARS = [
    lambda ks: "  ".join("F%d=%s" % (n, w) for n, w in ks),
    lambda ks: "   ".join("PF%d %s" % (n, w) for n, w in ks),
    lambda ks: "  ".join("<F%d> %s" % (n, w.title()) for n, w in ks),
    lambda ks: "  ".join("F%d-%s" % (n, w.title()) for n, w in ks),
    lambda ks: "  ".join("F%d:%s" % (n, w) for n, w in ks),
    lambda ks: "  ".join("F%d %s" % (n, w) for n, w in ks),
    lambda ks: "ENTER=PROCESS  " + "  ".join("F%d=%s" % (n, w) for n, w in ks),
    lambda ks: "  ".join("[F%d] %s" % (n, w) for n, w in ks) + "  [ESC] BACK",
    lambda ks: "  ".join("F%d %s" % (n, w) for n, w in ks) + "  ESC QUIT",
]
KEY_WORDS = {1: "HELP", 2: "FIND", 3: "EXIT", 4: "PROMPT", 5: "REFRESH", 6: "ADD", 7: "BACK",
             8: "FORWARD", 9: "PRINT", 10: "SAVE", 11: "DELETE", 12: "CANCEL"}


@dataclass
class Page:
    seed: int
    kind: str
    cols: int
    rows: int
    theme: tuple
    font: str
    chars: list = field(default_factory=list)     # rows of characters
    colour: list = field(default_factory=list)    # rows of "fg", "bright", "dim", "alert"
    inverse: list = field(default_factory=list)   # rows of bools
    boxes: list = field(default_factory=list)     # (top, left, bottom, right, double)

    @property
    def truth(self):
        return ["".join(r) for r in self.chars]

    def put(self, col, row, text, colour="fg", inverse=False):
        for i, ch in enumerate(text):
            c = col + i
            if 0 <= row < self.rows and 0 <= c < self.cols:
                self.chars[row][c] = ch
                self.colour[row][c] = colour
                self.inverse[row][c] = inverse

    def bar(self, row, text, colour="fg"):
        """A whole row in inverse video."""
        self.put(0, row, " " * self.cols, colour, True)
        self.put(1, row, text, colour, True)

    def box(self, top, left, bottom, right, double=False, colour="fg"):
        tl, tr, bl, br, hz, vt = "╔╗╚╝═║" if double else "┌┐└┘─│"
        for r in range(top, bottom + 1):
            self.put(left, r, " " * (right - left + 1), colour)
        self.put(left, top, tl + hz * (right - left - 1) + tr, colour)
        self.put(left, bottom, bl + hz * (right - left - 1) + br, colour)
        for r in range(top + 1, bottom):
            self.put(left, r, vt, colour)
            self.put(right, r, vt, colour)
        self.boxes.append((top, left, bottom, right, double))


def _product(rnd):
    return " ".join(x for x in (rnd.choice(ADJ), rnd.choice(WORDS), rnd.choice(SIZES)) if x)


def _code(rnd):
    style = rnd.randrange(4)
    if style == 0:
        return "%s-%04d" % ("".join(rnd.choice("ABCDEFGHJKLMNPRSTW") for _ in range(2)), rnd.randrange(10000))
    if style == 1:
        return "%d%s%d" % (rnd.randrange(10, 99), rnd.choice("ABCDEFGHJK"), rnd.randrange(100, 999))
    if style == 2:
        return "%06d" % rnd.randrange(1000000)
    return "%s%05d" % (rnd.choice("ABCDEFGH"), rnd.randrange(100000))


def _money(rnd, big=False):
    v = rnd.uniform(0.05, 9999 if big else 250)
    s = "{:,.2f}".format(v) if big and rnd.random() < 0.5 else "%.2f" % v
    return ("£" + s) if rnd.random() < 0.4 else s


def _date(rnd):
    return "%02d/%02d/%02d" % (rnd.randint(1, 28), rnd.randint(1, 12), rnd.randint(24, 27))


def _keys(rnd, n=None):
    n = n or rnd.randint(3, 6)
    keys = sorted(rnd.sample(list(KEY_WORDS), n))
    return [(k, KEY_WORDS[k]) for k in keys]


def _header(p, rnd, title):
    style = rnd.randrange(4)
    right = rnd.choice(["%s  %02d:%02d" % (_date(rnd), rnd.randrange(24), rnd.randrange(60)),
                        "USER: %s" % rnd.choice(["JSMITH", "TRAINEE1", "BRANCH20", "MGR01"]),
                        "PAGE %d OF %d" % (1, rnd.randint(1, 9)), "BRANCH %03d" % rnd.randrange(1000), ""])
    left = rnd.choice(["", "SYS%02d" % rnd.randrange(100), "TCX%03d" % rnd.randrange(1000)])
    if style == 0:
        p.bar(0, title.center(p.cols - 2) if rnd.random() < 0.5 else title)
        return 2
    if style == 1:
        if left:
            p.put(1, 0, left, "dim")
        p.put((p.cols - len(title)) // 2, 0, title, "bright")
        if right:
            p.put(p.cols - len(right) - 1, 0, right, "dim")
        return 2
    if style == 2:
        p.put(1, 0, title, "bright")
        if right:
            p.put(p.cols - len(right) - 1, 0, right)
        p.put(1, 1, rnd.choice("-=─") * (p.cols - 2), "dim")
        return 3
    p.put(2, 1, title, "bright")
    return 3


def _footer(p, rnd):
    text = rnd.choice(KEYBARS)(_keys(rnd))
    if len(text) > p.cols - 2:
        text = text[:p.cols - 2].rsplit("  ", 1)[0]
    row = p.rows - 1
    style = rnd.randrange(3)
    if style == 0:
        p.bar(row, text)
    else:
        p.put(1, row, text, "bright" if style == 1 else "fg")
    if rnd.random() < 0.4:
        msg = rnd.choice(["ENTER OPTION", "RECORD NOT FOUND", "PRESS ENTER TO CONTINUE", "UPDATE COMPLETE",
                          "INVALID KEY PRESSED", "NO MORE RECORDS", "ENTER PRODUCT CODE"])
        p.put(1, row - 1, msg, "alert" if "NOT" in msg or "INVALID" in msg else "bright")


def _menu(p, rnd, top):
    items = rnd.sample(MENU_ITEMS, rnd.randint(4, 12))
    style = rnd.randrange(5)
    two = len(items) > 7 and p.cols >= 80 and rnd.random() < 0.6
    per = (len(items) + 1) // 2 if two else len(items)
    gap = 2 if per <= 5 and rnd.random() < 0.5 else 1
    for i, it in enumerate(items):
        col = 6 + (p.cols // 2 if two and i >= per else 0)
        row = top + 1 + (i % per) * gap
        key = ["%d." % (i + 1), "%02d" % (i + 1), "%d)" % (i + 1), "%s." % "ABCDEFGHJKLMNP"[i], "%2d" % (i + 1)][style]
        p.put(col, row, "%-4s %s" % (key, it))
    row = top + 2 + per * gap
    if row < p.rows - 2:
        p.put(6, row, rnd.choice(["SELECTION ===> __", "ENTER CHOICE: _", "OPTION  [  ]", "CHOICE ==> "]))


def _form(p, rnd, top):
    labels = rnd.sample(FIELD_LABELS, min(len(FIELD_LABELS), rnd.randint(5, 14)))
    style = rnd.randrange(4)
    two = len(labels) > 8 and p.cols >= 80 and rnd.random() < 0.6
    per = (len(labels) + 1) // 2 if two else len(labels)
    width = max(len(x) for x in labels) + 2
    for i, lab in enumerate(labels):
        col = 2 + (p.cols // 2 if two and i >= per else 0)
        row = top + (i % per)
        if row >= p.rows - 3:
            break
        val = _value(rnd, lab)
        if style == 0:
            text = "%s:" % lab
            p.put(col, row, text)
            p.put(col + width + 1, row, val, "bright")
        elif style == 1:
            text = (lab + " ").ljust(width + 3, ".") + ": "
            p.put(col, row, text)
            p.put(col + len(text), row, val, "bright")
        elif style == 2:
            p.put(col, row, lab)
            p.put(col + width + 1, row, val.ljust(12, "_") if rnd.random() < 0.6 else "[%s]" % val.ljust(10))
        else:
            p.put(col, row, lab.title() if rnd.random() < 0.3 else lab)
            p.put(col + width + 1, row, val, "bright")


def _value(rnd, label):
    if "DATE" in label or "PAYMENT" in label:
        return _date(rnd)
    if "PRICE" in label or "LIMIT" in label or "BALANCE" in label:
        return _money(rnd, True)
    if label in ("STOCK", "ON ORDER", "ALLOCATED"):
        return str(rnd.randrange(0, 500))
    if label in ("NAME", "CONTACT", "SUPPLIER"):
        return rnd.choice(NAMES)
    if label == "POSTCODE":
        return "%s%d %d%s" % (rnd.choice(["LU", "MK", "AL", "SG", "HP"]), rnd.randint(1, 20), rnd.randint(1, 9),
                              "".join(rnd.choice("ABDEFGHJLNPQRSTUWXYZ") for _ in range(2)))
    if label == "TELEPHONE":
        return "01%03d %06d" % (rnd.randrange(1000), rnd.randrange(1000000))
    if label in ("PRODUCT",):
        return _product(rnd)
    if label == "STATUS":
        return rnd.choice(["ACTIVE", "ON STOP", "CLOSED", "OPEN", "HELD"])
    if label == "TERMS":
        return rnd.choice(["30 DAYS", "CASH", "EOM", "7 DAYS"])
    if label == "ADDRESS":
        return "%d %s ROAD" % (rnd.randint(1, 200), rnd.choice(["HIGH", "STATION", "CHURCH", "MILL"]))
    return _code(rnd)


def _table(p, rnd, top, bottom):
    cols = [("CODE", lambda: _code(rnd), "l"), ("DESCRIPTION", lambda: _product(rnd), "l")]
    extra = [("QTY", lambda: "%d" % rnd.randrange(0, 999), "r"), ("PRICE", lambda: _money(rnd), "r"),
             ("STOCK", lambda: "%d" % rnd.randrange(-5, 500), "r"), ("BIN", lambda: "%s-%02d" % (rnd.choice("ABCDEY"), rnd.randrange(30)), "l"),
             ("VALUE", lambda: _money(rnd, True), "r"), ("DATE", lambda: _date(rnd), "l"),
             ("ST", lambda: rnd.choice(["OK", "BO", "HLD", "", "DEL"]), "l"), ("UNIT", lambda: rnd.choice(["EA", "M", "BOX", "PK", "KG"]), "l")]
    rnd.shuffle(extra)
    cols += extra[:rnd.randint(2, 5 if p.cols >= 132 else 3)]
    if rnd.random() < 0.3:
        cols.insert(0, ("LN", None, "r"))
    if rnd.random() < 0.25:
        cols.insert(0, ("OPT", lambda: "_", "l"))
    nrows = max(2, min(rnd.randint(3, 14), bottom - top - 3))
    data = [[(str(i + 1).zfill(2) if f is None else f()) for (_, f, _) in cols] for i in range(nrows)]
    widths = [max(len(h), *(len(r[j]) for r in data)) for j, (h, _, _) in enumerate(cols)]
    gap = rnd.choice([2, 2, 3, 4])
    total = sum(widths) + gap * (len(cols) - 1)
    if total > p.cols - 2:
        return top
    x = 1 if rnd.random() < 0.5 else max(1, (p.cols - total) // 2)
    xs = []
    for w in widths:
        xs.append(x)
        x += w + gap
    row = top
    for j, (h, _, al) in enumerate(cols):
        p.put(xs[j] + (widths[j] - len(h) if al == "r" else 0), row, h, "bright")
    rule = rnd.randrange(4)
    if rule:
        row += 1
        p.put(xs[0], row, "-=─"[rule - 1] * total, "dim")
    row += 1
    sel = rnd.randrange(nrows) if rnd.random() < 0.3 else -1
    for i, r in enumerate(data):
        colour = "alert" if rnd.random() < 0.08 else "fg"
        for j, (h, _, al) in enumerate(cols):
            v = r[j]
            p.put(xs[j] + (widths[j] - len(v) if al == "r" else 0), row, v, colour, i == sel)
        if i == sel:
            for c in range(xs[0], xs[0] + total):
                if p.chars[row][c] == " ":
                    p.put(c, row, " ", colour, True)
        row += 1
    if rnd.random() < 0.5 and row + 2 < bottom:
        row += 1
        lab = rnd.choice(["TOTAL", "TOTAL VALUE", "LINES", "GRAND TOTAL"])
        val = _money(rnd, True) if "VALUE" in lab or lab.endswith("TOTAL") else str(nrows)
        p.put(xs[-1] + widths[-1] - len(val) - len(lab) - 3, row, lab + ":", "bright")
        p.put(xs[-1] + widths[-1] - len(val), row, val, "bright")
    return row + 1


def _popup(p, rnd):
    w = rnd.randint(30, min(60, p.cols - 6))
    lines = []
    kind = rnd.randrange(3)
    if kind == 0:
        lines = [rnd.choice(["CONFIRM DELETE", "WARNING", "ARE YOU SURE?", "PRINT OPTIONS", "SELECT PRINTER"]), "",
                 rnd.choice(["DELETE ORDER %s ?" % _code(rnd), "STOCK WILL GO NEGATIVE", "PRINT TO QUEUE %s" % rnd.choice(["LP01", "P2"]),
                             "CUSTOMER IS ON STOP"]), "", rnd.choice(["Y=YES  N=NO", "ENTER=OK  ESC=CANCEL", "F3=EXIT  F12=CANCEL"])]
    elif kind == 1:
        lines = ["SELECT " + rnd.choice(["DEPOT", "ACCOUNT", "PRODUCT", "REASON"]), ""]
        for i in range(rnd.randint(3, 6)):
            lines.append("%d  %s" % (i + 1, rnd.choice(NAMES + MENU_ITEMS)))
    else:
        lines = [rnd.choice(["CHANGE QUANTITY", "PRICE OVERRIDE", "ENTER REASON"]), ""]
        for lab in rnd.sample(["QUANTITY", "PRICE", "REASON CODE", "AUTHORISED BY", "NEW VALUE"], 3):
            lines.append("%-14s %s" % (lab, _value(rnd, lab)))
        lines += ["", "ENTER SAVE   ESC CANCEL"]
    w = max(w, max(len(x) for x in lines) + 6)
    h = len(lines) + 3
    if h > p.rows - 3 or w > p.cols - 2:
        return
    top = rnd.randint(2, p.rows - h - 2)
    left = rnd.randint(2, p.cols - w - 2)
    p.box(top, left, top + h - 1, left + w - 1, rnd.random() < 0.5, rnd.choice(["fg", "bright"]))
    for i, line in enumerate(lines):
        p.put(left + 3, top + 1 + i, line, "bright" if i == 0 else "fg")


# The made-up pages copied into the Trade Counter Test Terminal (desktop/test-terminal/pages.h, made
# by tools/make_terminal_pages.py): every kind of page, every colour scheme, 80 and 132 columns,
# reverse video, pop-ups and each style of key bar. Each is drawn there by Windows itself in one
# of these fonts, at the system's own smoothing (ClearType on most PCs).
TERMINAL_SEEDS = [2, 3, 5, 6, 8, 9, 10, 11, 14, 19, 23, 26, 28, 29, 31, 32, 36, 37, 40, 43, 47, 51, 56, 60]
TERMINAL_FACES = ["Consolas", "Lucida Console", "Courier New"]


def _pick_font(seed, rnd):
    """A font for the page. The page's words don't depend on which fonts this computer has (so a
    seed is the same page on Windows and Linux): rnd moves on exactly as a choice of two would."""
    r = rnd.getrandbits(2)
    while r >= 2:
        r = rnd.getrandbits(2)
    names = sorted(_fonts())
    if len(names) == 2:
        return names[r]
    return names[random.Random(seed * 31 + 7).randrange(len(names))]


def make(seed):
    rnd = random.Random(seed)
    kind = rnd.choice(["menu", "form", "table", "table", "form+table", "report", "popup"])
    cols, rows = (132, 27) if kind == "report" or rnd.random() < 0.08 else (80, rnd.choice([24, 24, 25]))
    theme = rnd.choice(THEMES)
    p = Page(seed, kind, cols, rows, theme, _pick_font(seed, rnd))
    p.chars = [[" "] * cols for _ in range(rows)]
    p.colour = [["fg"] * cols for _ in range(rows)]
    p.inverse = [[False] * cols for _ in range(rows)]
    title = rnd.choice(TITLES) if kind != "menu" else rnd.choice(["MAIN MENU", "SALES MENU", "STOCK MENU", "BRANCH MENU"])
    top = _header(p, rnd, title)
    if kind == "menu":
        _menu(p, rnd, top)
    elif kind == "form":
        _form(p, rnd, top)
    elif kind in ("table", "report"):
        _table(p, rnd, top, rows - 3)
    elif kind == "form+table":
        n = rnd.randint(2, 4)
        labels = rnd.sample(FIELD_LABELS, n * 2)
        for i in range(n):
            for k in range(2):
                lab = labels[i * 2 + k]
                p.put(2 + k * (cols // 2), top + i, "%s:" % lab)
                p.put(2 + k * (cols // 2) + len(lab) + 3, top + i, _value(rnd, lab), "bright")
        _table(p, rnd, top + n + 1, rows - 3)
    else:
        if rnd.random() < 0.5:
            _table(p, rnd, top, rows - 3)
        else:
            _form(p, rnd, top)
        _popup(p, rnd)
    _footer(p, rnd)
    return p


# ---- drawing with Pillow ---------------------------------------------------------------------

def _fonts():
    return glyphs.font_files()


def draw(p, cell_w=None, size=None):
    """The page drawn with Pillow, each character in its own cell like a real terminal."""
    path = _fonts()[p.font]
    rnd = random.Random(p.seed * 7 + 1)
    if size is None:
        size = rnd.choice([14, 15, 16, 18, 20]) if p.cols == 80 else rnd.choice([12, 13, 14])
    font = ImageFont.truetype(path, size)
    # a terminal's cell is at least as wide as the font's letters (sometimes a pixel more)
    cw = cell_w or int(np.ceil(font.getlength("M") - 0.05)) + rnd.choice([0, 0, 1])
    asc, desc = font.getmetrics()
    # tall enough for everything the font draws, underscores included (as a terminal's lines are)
    ch = max(asc + desc, font.getbbox("_")[3] + 1, font.getbbox("█")[3]) + rnd.choice([0, 1, 2, 4])
    margin = rnd.choice([4, 8, 12])
    W, H = p.cols * cw + 2 * margin, p.rows * ch + 2 * margin
    _, fg, bg, bright, dim, alert = p.theme
    pal = {"fg": fg, "bright": bright, "dim": dim, "alert": alert}
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.fontmode = "1" if rnd.random() < 0.5 else "L"
    for r in range(p.rows):
        for c in range(p.cols):
            x, y = margin + c * cw, margin + r * ch
            col = pal[p.colour[r][c]]
            if p.inverse[r][c]:
                d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=col)
                col = bg
            chx = p.chars[r][c]
            if chx != " ":
                d.text((x, y), chx, font=font, fill=col)
    return img
