"""Made-up copies of the real work screens (wIntegrate, Keyline's order system), for testing ClearTerm.

The real screens were photographed on 10 Dec 2026. They are NOT in the repository (they show real
customers): these pages copy their layout with made-up names, codes and numbers.

What the real screens have, and these copy:
  - an old blocky screen font stretched to fill the window (wIntegrate's own "IBSfont"; it can't be
    downloaded, so a stand-in is drawn here: small pixel letters, scaled up, nearest pixel)
  - two kinds of text: bright and bold (values, prompts) and dim and thin (labels)
  - underlined text, and lines across the screen made of underlined spaces
  - green bars with black letters (reverse video)
  - a box drawn with thin lines, its title in the top line
  - a key bar at the bottom: | Finish | Next | Goto | ... with some labels dim, some underlined,
    hotkey letters in capitals (sOrt, nAvigate), and a help line under it
  - a block cursor after the prompt
  - 80 columns, and 132 for the Open Order Report

    python tools/work_pages.py OUTDIR [ROUNDS]

writes OUTDIR/NN-name.png (the made-up screen), NN-name.jpg (it beside ClearTerm's picture) and
prints how each was read.
"""
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

BRIGHT = (150, 255, 110)
DIM = (62, 160, 62)
BLACK = (4, 6, 4)
PIXEL_FONT = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
NW, NH = 8, 14          # the stand-in font's own cell, before it is stretched


class WorkPage:
    def __init__(self, kind, cols=80, rows=24):
        self.kind, self.cols, self.rows = kind, cols, rows
        self.chars = [[" "] * cols for _ in range(rows)]
        self.colour = [["bright"] * cols for _ in range(rows)]
        self.under = [[False] * cols for _ in range(rows)]
        self.inverse = [[False] * cols for _ in range(rows)]
        self.cursor = None

    @property
    def truth(self):
        # an underlined space is a line along the bottom: an underscore
        return ["".join("_" if ch == " " and u else ch for ch, u in zip(r, ur)) for r, ur in zip(self.chars, self.under)]

    def put(self, col, row, text, colour="bright", under=False, inverse=False):
        for i, ch in enumerate(text):
            c = col + i
            if 0 <= c < self.cols and 0 <= row < self.rows:
                self.chars[row][c] = ch
                self.colour[row][c] = colour
                self.under[row][c] = under
                self.inverse[row][c] = inverse
        return col + len(text)

    def rule(self, row, c0, c1, colour="bright"):
        """A line across: underlined spaces (how these screens draw their lines)."""
        for c in range(c0, c1):
            if self.chars[row][c] == " ":
                self.colour[row][c] = colour
            self.under[row][c] = True

    def keybar(self, row, items, help_text, width=None):
        """| A | B | C | with a line over it, as on the real screens. items: (label, look)
        where look is 'dim', 'under', 'bold' or 'plain'."""
        width = width or self.cols - 4
        self.rule(row - 1, 3, 3 + width)
        c = 3
        for label, look in items:
            c = self.put(c, row, "|", "bright")
            c = self.put(c, row, " ", "bright")
            colour = "dim" if look == "dim" else "bright"
            self.put(c, row, label, colour, under=look == "under")
            c += len(label)
            c = self.put(c, row, " ", "bright")
        self.put(c, row, "|", "bright")
        self.put(3, row + 1, help_text, "bright")

    def box(self, top, left, bottom, right, title=""):
        hz = "─" * (right - left - 1)
        self.put(left, top, "┌" + hz + "┐", "bright")
        self.put(left, bottom, "└" + hz + "┘", "bright")
        for r in range(top + 1, bottom):
            self.put(left, r, "│", "bright")
            self.put(right, r, "│", "bright")
        if title:
            t = " " + title + " "
            self.put(left + (right - left - len(t)) // 2, top, t, "bright")


# -- made-up data ------------------------------------------------------------------------------
TOWNS = ["Bedford", "Luton", "Watford", "Stevenage", "Hitchin", "Ampthill", "Biggleswade", "Sandy",
         "Leighton Buzzard", "Tring", "Berkhamsted", "Harpenden", "Baldock", "Royston", "Olney"]
STREETS = ["Mill Lane", "Station Road", "Church Street", "Brook Way", "Elm Avenue", "Kings Road",
           "Park Close", "Quarry Lane", "Orchard Rise", "Bridge Street"]
FIRMS = ["Harlow Groundworks Ltd", "Pemberton Civils", "Ashby Drainage Ltd", "T & R Plant Hire",
         "Bramley Construction", "Oakfield Utilities", "North Vale Paving", "Kestrel Contracts Ltd",
         "Fenwick Building Services", "Rowan Civil Engineering"]
PEOPLE = ["Sam Barker", "Jo Whitfield", "Alex Turner", "Chris Doyle", "Pat Hendry", "Lee Morgan"]
PRODUCTS = ["P/PIPE 110MM X 3M SOLID PLAIN", "P/PIPE 160MM 45DEG BEND DS", "GULLY GRATE 300X300 D400",
            "KERB HB2 125X255X915", "MANHOLE COVER 600X450 B125", "SADDLE CONNECT 150-160 FX150",
            "DUCT 96MM BLACK 6M", "FLEXSEAL COUPLING 110MM", "GEOTEXTILE 4.5X100M", "DELIVERY CHARGE",
            "CHANNEL 255X125 SPLAY", "PVC ACCESS JUNCTION 110"]
BRANCHES = ["Bedford Yard", "Luton South", "Watford Depot", "Stevenage North", "Hitchin Trade",
            "Ampthill Road", "Biggleswade", "Sandy Lane", "Leighton Depot", "Tring Yard", "Harpenden",
            "Baldock Trade", "Royston Road", "Olney Yard", "Wellingborough", "Kettering South"]


def money(rnd, lo=1, hi=900):
    return "%.2f" % (rnd.randint(lo * 100, hi * 100) / 100)


def header(p, rnd, title, short_date=False, user=None):
    date = "10/12/26" if short_date else "10/12/2026"
    user = user or "PB/%s/%04d" % (rnd.choice(["TJONES", "KSMITH", "RPATEL"]), rnd.randint(1000, 9999))
    p.put(1, 1, date, "bright", under=not short_date)
    p.put((p.cols - len(title)) // 2, 1, title, "bright")
    p.put(p.cols - len(user) - 2, 1, user, "bright", under=not short_date)
    return user


# -- the eight screens -------------------------------------------------------------------------
def order_entry(rnd):
    """Order summary while an order is being entered (first photo)."""
    p = WorkPage("order summary")
    header(p, rnd, "KY <%04d-%s> Order System (%08d)" % (rnd.randint(1000, 9999), "HARLOWGK", rnd.randint(10 ** 6, 10 ** 7)))
    acct = rnd.randint(100000, 999999)
    p.put(1, 2, "%d %s" % (acct, rnd.choice(FIRMS)))
    p.put(1, 3, "%d %s, %s, %s" % (rnd.randint(2, 90), rnd.choice(STREETS), rnd.choice(TOWNS), rnd.choice(TOWNS)))
    p.put(25, 4, "ORDER SUMMARY(Order Entered)", "dim")
    p.rule(4, 1, 78, "dim")
    p.put(1, 5, "Lne Description", "dim")
    p.put(52, 5, "Qty Per", "dim")
    p.put(63, 5, "Price Per", "dim")
    total = 0.0
    for i in range(rnd.randint(2, 4)):
        q = rnd.choice([1, 2, 5, 10, 20, 50])
        price = float(money(rnd, 1, 120))
        total += q * price
        p.put(1, 6 + i, "%03d %-36s" % (i + 1, rnd.choice(PRODUCTS)))
        p.put(50, 6 + i, "%7.2f EA" % q)
        p.put(62, 6 + i, "%7.2f EA" % price)
    p.put(60, 11, "%.2f (%.2f)" % (total, total * 1.2))
    p.put(30, 13, "PRODUCT ENTRY", "dim")
    p.rule(13, 1, 78, "dim")
    p.put(1, 14, "Product :", "dim")
    p.put(2, 15, "Quantity Per Ind   Price  Per    Disc%          Goods Amount          OK", "dim")
    p.put(11, 14, " ")
    p.cursor = (14, 11)
    p.keybar(20, [("F", "under"), ("Park", "plain"), ("Cust", "under"), ("Line", "under"), ("Rev", "plain"),
                  ("Type", "under"), ("guidE", "plain")], "Review the order details", width=70)
    return p


def service_menu(rnd):
    """Service selection, a numbered list of branches (second photo)."""
    p = WorkPage("service menu")
    user = "PA/%04d/TJONES" % rnd.randint(1000, 9999)
    p.put(1, 1, "10/12/26")
    p.put(14, 1, "pos-a Service Selection for the MNUSER Environment")
    p.put(78 - len(user), 1, user)
    p.put(1, 2, "-" * 77)
    p.put(3, 4, "Local Services", under=True)
    p.put(46, 4, "Other Options", under=True)
    for i, (code, what) in enumerate([("CPW", "Change your Password"), ("OFF", "Logoff"), ("DIS", "Logoff and Disconnect")]):
        p.put(46, 5 + i, "%s.. %s" % (code, what))
    names = rnd.sample(BRANCHES, 16)
    for i, n in enumerate(names):
        p.put(3 if i >= 9 else 4, 5 + i, "%d. %s" % (i + 1, n))
    p.put(3, 21, "More Follows, Press [Return] to continue", "dim")
    p.put(1, 22, "-" * 17 + " You have 1 Overdue, no Activities, none Today " + "-" * 13)
    c = p.put(3, 23, "Enter the service that you require :")
    p.cursor = (23, c)
    return p


def main_menu(rnd):
    """The POS main menu: dim codes on the left, a green bar title (third photo)."""
    p = WorkPage("main menu")
    p.put(1, 1, "10/12/26")
    p.put(27, 1, "%s Reg Sales Office" % rnd.choice(TOWNS))
    p.put(64, 1, "PA/%04d/TJONES" % rnd.randint(1000, 9999))
    p.put(1, 2, "-" * 24)
    p.put(25, 2, "This is a GRP Group Division Service", inverse=True)
    p.put(62, 2, "-" * 16)
    p.put(30, 3, "-= POS MAIN MENU =-", inverse=True)
    items = [("EPOS.", "SALES ORDER PROCESSING"), ("QUOTE", "SALES QUOTES"), ("CRED.", "CREDIT REQUESTS"),
             ("REPRI", "REPRINTS"), ("AUTH.", "AUTHORISATION"), ("IPREP", "PRE-INVOICING"), ("BRCA.", "BRANCH CASH"),
             ("CLAIM", "CONTRACTS & CLAIMBACKS"), ("PURCH", "PURCHASING MAIN MENU"), ("STOCK", "STOCK MAIN MENU"),
             ("ENQ..", "ENQUIRIES"), ("DR...", "Daily Reports"), ("BREPR", "Branch Reprint"), ("PRI..", "Local Printer"),
             ("TSSQ.", "REMOTE BRANCH SALES/QUOTES"), ("BMPOS", "BENCHMARK POS MAIN MENU")]
    for i, (code, what) in enumerate(items):
        p.put(24, 5 + i, code, "dim")
        p.put(30, 5 + i, "%2d. %s" % (i + 1, what), "dim" if i in (13, 15) else "bright")
    p.put(10, 22, "-" * 10 + " You have 1 Overdue, no Activities, none Today, no webQuotes " + "-" * 9)
    c = p.put(10, 23, "Enter Option, END, or ? for Help :")
    p.cursor = (23, c)
    return p


def sales_menu(rnd):
    """Sales order processing menu, mixed case items (fourth photo)."""
    p = WorkPage("sales order menu")
    p.put(1, 1, "10/12/26")
    p.put(27, 1, "%s Reg Sales Office" % rnd.choice(TOWNS))
    p.put(64, 1, "PA/%04d/TJONES" % rnd.randint(1000, 9999))
    p.put(1, 2, "-" * 24)
    p.put(25, 2, "This is a GRP Group Division Service", inverse=True)
    p.put(62, 2, "-" * 16)
    p.put(28, 3, "-= SALES ORDER PROCESSING =-", inverse=True)
    items = [("TEA..", "Ticket Entry / Adjustment"), ("SQFM.", "Quote Entry / Maintenance / Print"),
             ("CRMEN", "CASH REFUNDS & RETURNED STOCK"), ("CAM..", "Maintain Cash Advance"),
             ("ORC..", "Order Cancellation"), ("DNC..", "Delivery Note Confirmation"), ("ORDR.", "Open Order Enquiry"),
             ("MSA..", "MANUAL ACCOUNT SALE AUDIT"), ("TRANS", "TRANSPORT"), ("FAXEN", "Branch Fax Enquiry"),
             ("WMSM.", "Branch Document Monitor"), ("BCRMP", "Plan/Quote Retrieval"), ("THBME", "Create Toolhire Enquiry"),
             ("INTCB", "Internal Claimback Request Doors"), ("BVDS.", "View Branch Delivery Slots")]
    for i, (code, what) in enumerate(items):
        p.put(21, 5 + i, code, "dim")
        p.put(27, 5 + i, "%2d. %s" % (i + 1, what), "dim" if i in (10, 11, 12) else "bright")
    p.put(10, 22, "-" * 10 + " You have 1 Overdue, no Activities, none Today, no webQuotes " + "-" * 9)
    c = p.put(10, 23, "Enter Option, END, or ? for Help :")
    p.cursor = (23, c)
    return p


def customer(rnd):
    """A customer's account: underlined lines across, a green bar, a key bar (fifth photo)."""
    p = WorkPage("customer account")
    p.put(28, 0, "Order System")
    p.rule(0, 1, 78)
    user = "PA/TJONES/%04d" % rnd.randint(1000, 9999)
    p.put(78 - len(user), 0, user, under=True)
    p.put(1, 1, "10/12/2026", under=True)
    firm = rnd.choice(FIRMS)
    p.put(1, 2, "%s%04d %s" % (rnd.choice(["WJ", "HK", "MR"]), rnd.randint(1000, 9999), firm))
    p.put(1, 3, "*** KEYLINE ACCOUNT ***", inverse=True)
    p.put(26, 3, "CONTACT  DETAILS", "dim")
    p.rule(3, 26, 78, "dim")
    town = rnd.choice(TOWNS)
    p.put(1, 4, firm.split()[0].upper() + " House")
    p.put(1, 5, rnd.choice(STREETS))
    p.put(1, 6, town)
    p.put(1, 8, "MK%d %d%s" % (rnd.randint(1, 46), rnd.randint(1, 9), rnd.choice(["AB", "QT", "LX", "HW"])))
    for i, (label, value) in enumerate([("Tel", "01%03d %06d" % (rnd.randint(100, 999), rnd.randint(0, 999999))),
                                        ("Mobile", "%s (Buyer)" % rnd.choice(PEOPLE)), ("Fax", ""),
                                        ("Email", "accounts@%s.co.uk" % firm.split()[0].lower())]):
        p.put(36, 4 + i, "%-7s:" % label, "dim")
        p.put(45, 4 + i, value)
    p.put(26, 10, "TRADING  INFORMATION", "dim")
    p.rule(10, 1, 78, "dim")
    p.put(1, 11, "Special      :", "dim")
    p.put(1, 12, "Instructions", "dim")
    for i, label in enumerate(["Last Invoice", "Last Contact", "Branch YTD", "Last Year"]):
        p.put(2, 14 + i, "%-13s:" % label, "dim")
    p.put(38, 13, "CREDIT CONTROL KEYLINE")
    p.put(38, 14, "Controller :", "dim")
    p.put(51, 14, rnd.choice(PEOPLE))
    p.put(38, 15, "Tel No     :", "dim")
    p.put(51, 15, "01%03d%06d" % (rnd.randint(100, 999), rnd.randint(0, 999999)))
    p.put(38, 16, "Last Mailshot:", "dim")
    p.put(2, 18, "CUSTOMER ORDER NUMBER IS MANDATORY")
    p.put(2, 19, "CCL %d  %d x %d" % (rnd.randint(500, 5000), rnd.randint(10 ** 6, 10 ** 7), rnd.randint(10 ** 5, 10 ** 6)), "dim")
    p.put(38, 19, "Branch Tel.No :", "dim")
    p.put(2, 20, "Branch        :", "dim")
    p.keybar(22, [("Reselect", "dim"), ("Accept", "bold"), ("Keywords", "dim"), ("Quotes (11)", "plain"),
                  ("Open Ord (16)", "plain"), ("Csa (549) >", "plain")], "Accept this Customer", width=74)
    return p


def open_orders(rnd):
    """The Open Order Report: 132 columns, dense (sixth photo)."""
    p = WorkPage("open order report", cols=132, rows=27)
    p.put(1, 1, "10/12/2026", under=True)
    p.put(46, 1, "Open Order Report")
    p.rule(1, 1, 130)
    p.put(116, 1, "PA/TJONES/%04d" % rnd.randint(1000, 9999), under=True)
    p.put(1, 2, "Product      :", "dim")
    p.put(16, 2, "ALL Products")
    p.put(1, 3, "Start Date   : ALL", "dim")
    p.put(29, 3, "Creating User :", "dim")
    p.put(45, 3, "ALL Users")
    p.put(1, 4, "End Date     :", "dim")
    p.put(29, 4, "Customer      :", "dim")
    p.put(45, 4, "ALL Customers")
    p.put(1, 5, "Order Stat   : ALL", "dim")
    for i, label in enumerate(["Delivery Dates :", "Returns        :", "Refunds        :", "Credit Advices :"]):
        p.put(80, 2 + i, label, "dim")
        p.put(97, 2 + i, "ALL")
    p.put(102, 2, "to", "dim")
    p.put(102, 3, "Cash    :", "dim")
    p.put(112, 3, "ALL")
    p.put(102, 4, "Account :", "dim")
    p.put(112, 4, "ALL")
    p.put(102, 5, "IBT     :", "dim")
    p.put(112, 5, "ALL")
    p.put(118, 5, "Page", "dim")
    p.put(125, 5, "1 of  12")
    p.put(1, 6, "Line Ticket Stat Customer/Branch", "dim")
    p.put(63, 6, "Delivery/Site Details", "dim")
    p.put(122, 6, "Deliv Date", "dim")
    p.rule(6, 1, 131, "dim")
    t = rnd.randint(50000, 50900)
    for i in range(14):
        acct = "%s%04d" % (rnd.choice(["WP ", "WP "]), rnd.randint(1000, 9999))
        firm = rnd.choice(FIRMS)
        site = "%s CO %s,%d %s,%s" % (rnd.choice(["PERSIMMON HOMES", "DAVID WILSON", "BLOOR HOMES", "TANRO CIVILS"]),
                                     rnd.choice(["MV KELLY", "VALLEY PARK"]), rnd.randint(1, 99),
                                     rnd.choice(STREETS).upper(), rnd.choice(TOWNS).upper())
        p.put(1, 7 + i, "%04d G%d  %s %s" % (i + 1, t - 10 * i, acct, firm))
        p.put(63, 7 + i, site[:57])
        p.put(122, 7 + i, "%02d/%02d/%02d" % (rnd.randint(1, 28), rnd.choice([12, 1]), rnd.choice([26, 27])))
    p.keybar(24, [("Finish", "dim"), ("Next", "dim"), ("Goto", "dim"), ("Line", "dim"), ("Cancel", "dim"),
                  ("Search", "bold"), ("sOrt", "under"), ("Toggle", "under"), ("nAvigate", "plain"),
                  ("pRofiles", "under"), ("rEfresh", "plain"), ("spreaDsheet", "plain"), ("prInt", "plain"),
                  ("Directs >", "dim")], "Search for a Ticket Number", width=126)
    return p


def summary_printed(rnd):
    """Order summary after the workslip printed, totals at the bottom (seventh photo)."""
    p = WorkPage("order summary printed")
    ticket = "G%d" % rnd.randint(50000, 50900)
    p.put(1, 1, "10/12/2026", under=True)
    p.put(25, 1, "Keyline Order System e(%s)" % ticket)
    p.rule(1, 1, 78)
    p.put(64, 1, "PA/TJONES/%04d" % rnd.randint(1000, 9999), under=True)
    p.put(1, 2, "%d %s" % (rnd.randint(100000, 999999), rnd.choice(FIRMS)))
    p.put(1, 3, "Unit %d, %s, %s Ind Estate, %s" % (rnd.randint(1, 30), rnd.choice(STREETS), rnd.choice(TOWNS), rnd.choice(TOWNS)))
    p.put(24, 4, "ORDER SUMMARY(Workslip Printed)", "dim")
    p.rule(4, 1, 78, "dim")
    p.put(72, 4, "-%s" % money(rnd, 1, 40))
    p.put(1, 5, "Lne Description", "dim")
    p.put(52, 5, "Qty Per", "dim")
    p.put(63, 5, "Price Per", "dim")
    for i in range(2):
        p.put(1, 6 + i, "%03d %s" % (i + 1, rnd.choice(PRODUCTS)))
        p.put(50, 6 + i, "%7.2f EA" % rnd.choice([1, 2, 38]))
        p.put(62, 6 + i, "%7.2f EA" % float(money(rnd, 1, 60)))
    p.put(2, 19, "Page", "dim")
    p.put(8, 19, "1  of  1")
    total = float(money(rnd, 100, 3000))
    p.put(60, 19, "%.2f (%.2f)" % (total, total * 1.2))
    p.keybar(21, [("F", "bold"), ("Cust", "under"), ("Line", "under"), ("Rev", "plain"), ("Type", "under"),
                  ("Doc", "under"), ("pO", "plain"), ("guidE", "plain"), ("showInvoices", "plain"), ("oRacle", "plain")],
             "Choose an option", width=74)
    return p


def invoice_box(rnd):
    """A pop-up box drawn with lines, its title in the top line (eighth photo)."""
    p = summary_printed(rnd)
    p.kind = "invoice details box"
    for r in range(8, 24):
        p.put(0, r, " " * 80)
        for c in range(80):
            p.under[r][c] = False
    ticket = "G%d" % rnd.randint(50000, 50900)
    p.box(8, 1, 19, 68, "Invoice Details")
    p.put(3, 9, "Direct Sales Order - %s" % ticket, under=True)
    p.rule(9, 3, 67)
    p.put(3, 11, "Customer Invoices", under=True)
    p.rule(11, 3, 51)
    p.put(53, 11, "Page 1 of 1")
    p.put(3, 12, "Transaction", "dim")
    p.put(28, 12, "Type   Date", "dim")
    p.put(47, 12, "Value", "dim")
    p.keybar(21, [("Finish", "dim"), ("Supplier invoices", "plain")], "View supplier invoice details", width=60)
    return p


SCREENS = [order_entry, service_menu, main_menu, sales_menu, customer, open_orders, summary_printed, invoice_box]


# -- drawing -----------------------------------------------------------------------------------
_native = {}
STANDIN = os.path.join(HERE, "..", "tests", "fixtures", "standin-font.npz")


def _load_standin():
    """The stand-in font's letters, kept in the tests' fixtures so every computer draws the same
    pages (made from Liberation Mono 12 px with no smoothing: python tools/work_pages.py --make-font)."""
    if not _native and os.path.exists(STANDIN):
        with np.load(STANDIN) as z:
            chars = str(z["chars"])
            bits = np.unpackbits(z["glyphs"], axis=-1)[:, :, :NW].astype(bool)
        for ch, g in zip(chars, bits):
            _native[ch] = g


def native(ch):
    """The stand-in screen font's own picture of one character (NW x NH, True = lit)."""
    _load_standin()
    g = _native.get(ch)
    if g is None:
        a = np.zeros((NH, NW), bool)
        lines = {"─": "h", "│": "v", "┌": "dr", "┐": "dl", "└": "ur", "┘": "ul"}
        if ch in lines:
            mid_y, mid_x = NH // 2, NW // 2
            parts = lines[ch]
            if "h" in parts:
                a[mid_y, :] = True
            if "v" in parts:
                a[:, mid_x] = True
            if "r" in parts:
                a[mid_y, mid_x:] = True
            if "l" in parts:
                a[mid_y, :mid_x + 1] = True
            if "d" in parts:
                a[mid_y:, mid_x] = True
            if "u" in parts:
                a[:mid_y + 1, mid_x] = True
        elif ch != " " and os.path.exists(PIXEL_FONT):
            f = ImageFont.truetype(PIXEL_FONT, 12)
            im = Image.new("L", (NW, NH), 0)
            d = ImageDraw.Draw(im)
            d.fontmode = "1"
            d.text((0, 0), ch, font=f, fill=255)
            a = np.asarray(im) > 0
        g = _native[ch] = a
    return g


def make_font():
    from clearterm import glyphs
    _native.clear()
    chars = sorted(set(glyphs.UPPER + glyphs.LOWER + glyphs.DIGITS + "-/.,:;()[]&%+*#'\"?!=<>_@$|\\{}~^`"))
    arr = []
    for ch in chars:
        f = ImageFont.truetype(PIXEL_FONT, 12)
        im = Image.new("L", (NW, NH), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        d.text((0, 0), ch, font=f, fill=255)
        arr.append(np.asarray(im) > 0)
    np.savez_compressed(STANDIN, chars=np.array("".join(chars)), glyphs=np.packbits(np.stack(arr), axis=-1))


def draw(p, sx=1.5, sy=2.0, margin=(10, 6), cursor=True):
    """The page as the terminal shows it: the font's own pixels, bright letters drawn twice a pixel
    apart (bold), then stretched to the window, nearest pixel."""
    rows = []
    for r in range(p.rows):
        cells = []
        for c in range(p.cols):
            g = native(p.chars[r][c]).copy()
            bright = p.colour[r][c] == "bright"
            if bright and p.chars[r][c] not in "─│┌┐└┘":
                g = g | np.pad(g, ((0, 0), (1, 0)))[:, :NW]
            if p.under[r][c]:
                g[NH - 1, :] = True
            lit = np.zeros((NH, NW, 3), np.uint8)
            if p.inverse[r][c] or (cursor and p.cursor == (r, c)):
                lit[:] = BRIGHT
                lit[g] = BLACK
            else:
                lit[g] = BRIGHT if bright else DIM
                lit[~g] = BLACK
            cells.append(lit)
        rows.append(np.hstack(cells))
    a = np.vstack(rows)
    img = Image.fromarray(a).resize((int(round(a.shape[1] * sx)), int(round(a.shape[0] * sy))), Image.NEAREST)
    mx, my = margin
    out = Image.new("RGB", (img.width + 2 * mx, img.height + 2 * my), BLACK)
    out.paste(img, (mx, my))
    return out


# window sizes: how much the font is stretched (80 columns, then 132)
SCALES = {80: (1.5, 2.0), 132: (1.0, 2.0)}


def _font(size, bold=False):
    for path in (("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                 os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf" if bold else "arial.ttf")):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def side_by_side(src, out, title, note):
    w, h = src.size
    gap, top = 20, 66
    img = Image.new("RGB", (2 * w + 3 * gap, h + top + gap), (232, 232, 232))
    img.paste(src.convert("RGB"), (gap, top))
    img.paste(out.convert("RGB"), (2 * gap + w, top))
    d = ImageDraw.Draw(img)
    d.text((gap, 10), title, font=_font(20, True), fill=(25, 25, 25))
    d.text((gap, 38), note, font=_font(17), fill=(70, 70, 70))
    d.text((2 * gap + w, 10), "ClearTerm", font=_font(20, True), fill=(25, 25, 25))
    if img.width > 2400:
        img = img.resize((2400, int(img.height * 2400 / img.width)), Image.LANCZOS)
    return img


def main():
    from green_pages import check   # noqa: E402
    from clearterm.pipeline import Pipeline
    from clearterm.render import Style
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    from clearterm import learn
    folder = os.path.join(out, "learned")
    labeller = learn.default_labeller() or learn.tesseract_labeller()
    print("text reader:", "none" if labeller is None else "Windows" if sys.platform == "win32" else "Tesseract")
    pipe = Pipeline(Style(), learner=learn.Learner(labeller, folder))
    pipe.reader.learner.min_gap = 0
    pipe.reader.on_note = lambda t: print("   log:", t)
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    pics = int(os.environ.get("CLEARTERM_LOG_PICTURES", "0") or 0)
    total = [0, 0, 0, 0, 0]     # pages, read, right, wrong, unsure
    for rnd_i in range(rounds):
        for i, maker in enumerate(SCREENS):
            rnd = random.Random(500 + i + 100 * rnd_i)
            p = maker(rnd)
            img = draw(p, *SCALES[p.cols])
            rgb = np.asarray(img)
            res = pipe.process(rgb)
            scr = pipe.last_screen
            read = pipe.last_page is not None
            for row in (scr.cells if scr.grid is not None else []):
                for cell in row:      # an underlined space is what the made-up page calls "_"
                    if cell.under and cell.ch == " ":
                        cell.ch = "_"
            right, wrong, unsure, mistakes = check(scr, p.truth) if scr.grid is not None else (0, 0, 0, [])
            verdict = ("NOT READ (shown as it is)" if not read else
                       "%d WRONG" % wrong if wrong else "read, %d unsure" % unsure if unsure else "read perfectly")
            name = "%d%d-%s" % (rnd_i, i + 1, p.kind.replace(" ", "-"))
            img.save(os.path.join(out, name + ".png"))
            side_by_side(img, res, "%d. %s (made-up copy)" % (i + 1, p.kind), verdict).save(
                os.path.join(out, name + ".jpg"), quality=86)
            print("%d.%d %-24s %-26s right %4d wrong %3d unsure %4d  font %s %s" % (
                rnd_i, i + 1, p.kind, verdict, right, wrong, unsure, scr.font, mistakes[:5] if wrong else ""))
            for k, v in enumerate((1, int(read), right, wrong, unsure)):
                total[k] += v
            if rnd_i == rounds - 1 and pics > 0:
                # the job log is easier to reach than the uploaded pictures from some places
                import base64
                import io
                pics -= 1
                im = Image.open(os.path.join(out, name + ".jpg")).convert("RGB")
                im.thumbnail((1800, 1800))
                b = io.BytesIO()
                im.save(b, "JPEG", quality=80)
                print("PIC %s.jpg %s" % (name, base64.b64encode(b.getvalue()).decode()))
    print("TOTAL work screens %d, read %d, right %d, wrong %d, unsure %d" % tuple(total))
    return 1 if total[3] else 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    if sys.argv[1:] == ["--make-font"]:
        make_font()
    else:
        sys.exit(main())
