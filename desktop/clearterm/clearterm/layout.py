"""Works out what is on a terminal screen: headings, pop-up boxes, tables, fields, menus, key hints.

The reader gives a grid of characters. This turns it into a Page: a list of blocks for the main
screen, and a list of pop-up boxes (each with its own blocks) drawn on top, in the order the
terminal drew them. The renderer then draws each kind of block in its own tidy style.

Nothing here changes what the text says. It only decides how to show it.
"""
import re
from dataclasses import dataclass, field

from . import casing

LINE_H = set("─═━")
LINE_V = set("│║┃|")
CORNERS_TL, CORNERS_TR = set("┌╔╒╓┏"), set("┐╗╕╖┓")
CORNERS_BL, CORNERS_BR = set("└╚╘╙┗"), set("┘╝╛╜┛")
BOX_CHARS = LINE_H | LINE_V | CORNERS_TL | CORNERS_TR | CORNERS_BL | CORNERS_BR | set("├┤┬┴┼╠╣╦╩╬╞╡╟╢")
BLOCKS = set("█░▒▓▀▄■")
RULE_CHARS = set("-–—─═=_")
UNSURE = "\x00"   # an unsure cell with no usable guess (box edges only)


class Guess(str):
    """An unsure cell: the reader's best guess at it. Layout reads it like any other character, so one
    shaky letter doesn't break a menu or a table apart; it is still drawn from the terminal's own pixels."""


def unsure(ch):
    return ch == UNSURE or isinstance(ch, Guess)


COVERED = "\x01"   # hidden behind a pop-up: a hard break between pieces

KEY_WORDS = {"ENTER", "RETURN", "ESC", "ESCAPE", "TAB", "BACKSPACE", "BKSP", "HOME", "END", "PGUP",
             "PGDN", "PAGEUP", "PAGEDOWN", "DEL", "DELETE", "INS", "INSERT", "UP", "DOWN", "LEFT",
             "RIGHT", "SPACE", "UP/DOWN", "↑", "↓", "←", "→", "↑↓", "CTRL", "ALT", "SHIFT", "F10",
             "F11", "F12"}
KEY_RE = re.compile(r"^(F\d{1,2}|(CTRL|ALT|SHIFT)[+-]\w+|SHIFT-F\d{1,2}|PF\d{1,2})$")
MENU_RE = re.compile(r"^(\d{1,2}|[A-Z])([.)]|\s)\s*(\S.*)$")
# a menu option with a short code in front: EPOS.  1. SALES ORDER PROCESSING
CODE_MENU_RE = re.compile(r"^([A-Za-z#][A-Za-z.#]{1,5})\s+([\d#]{1,2})[.)#]\s+(\S.*)$")
# dashes or = round a line, only to make it stand out: ----- Some heading ----- or -= MENU =-
DECOR_L = re.compile(r"^[-=─═_*~]{2,}\s*")
DECOR_R = re.compile(r"\s*[-=─═_*~]{2,}$")
STATUS_RE = re.compile(r"^(SCREEN|PAGE|PG)\s*\d+\s*(/|OF)\s*\d+$")
ALERT_WORDS = re.compile(r"\b(WARNING|ERROR|FAILED|FAILURE|DENIED|INVALID|NOT FOUND|REFUSED|REJECTED|"
                         r"CANNOT|UNABLE|INSUFFICIENT|OVERRIDE|ALERT|STOP|LOCKED|OUT OF STOCK)\b")


# ------------------------------------------------------------------------------------------------
# Pieces of text

@dataclass
class Piece:
    """A run of characters from one row of the grid."""
    row: int
    col: int
    chars: list   # one per cell: the character, or a Guess when the reader was unsure
    tone: str = "normal"
    inverse: bool = False
    cut: bool = False   # the rest is hidden behind a pop-up

    @property
    def text(self):
        return "".join("?" if c == UNSURE else (" " if c == COVERED else str(c)) for c in self.chars)

    @property
    def end(self):
        return self.col + len(self.chars)

    @property
    def sure(self):
        return not any(unsure(c) for c in self.chars)

    def strip(self):
        a, b = 0, len(self.chars)
        while a < b and self.chars[a] in (" ", COVERED):
            a += 1
        while b > a and self.chars[b - 1] == " ":
            b -= 1
        cut = b > a and self.chars[b - 1] == COVERED
        while b > a and self.chars[b - 1] in (" ", COVERED):
            b -= 1
        p = self.sub(a, b)
        p.cut = p.cut or cut
        return p

    def sub(self, a, b):
        p = Piece(self.row, self.col + a, self.chars[a:b], self.tone, self.inverse)
        p.cut = b < len(self.chars) and self.chars[b] == COVERED or (b >= len(self.chars) and self.cut)
        return p

    def split(self, gap=2):
        """Pieces separated by `gap` or more spaces (or a vertical bar)."""
        out, start, spaces = [], None, 0
        for i, c in enumerate(self.chars + [" "] * gap):
            if (c in LINE_V and c != "|") or c == COVERED:
                if start is not None:
                    out.append(self.sub(start, i).strip())
                    start = None
                spaces = gap
                continue
            if c == " ":
                spaces += 1
                if start is not None and spaces >= gap:
                    out.append(self.sub(start, i - spaces + 1).strip())
                    start = None
            else:
                if start is None:
                    start = i
                spaces = 0
        return [p for p in out if p.chars]


def join_pieces(pieces):
    """One piece covering several on the same row (spaces between them kept)."""
    if not pieces:
        return None
    first, last = pieces[0], pieces[-1]
    chars = [" "] * (last.end - first.col)
    for p in pieces:
        chars[p.col - first.col:p.end - first.col] = p.chars
    p = Piece(first.row, first.col, chars, first.tone, first.inverse)
    p.cut = last.cut
    return p


# ------------------------------------------------------------------------------------------------
# Blocks

@dataclass
class Block:
    kind: str           # title, subtitle, fields, table, menu, keys, alert, text, rule, totals, status
    row: int
    row_end: int
    data: dict = field(default_factory=dict)


@dataclass
class Region:
    kind: str           # "screen" or "box"
    top: int
    left: int
    bottom: int
    right: int
    double: bool = False
    blocks: list = field(default_factory=list)
    tone: str = "normal"


@dataclass
class Page:
    rows: int
    cols: int
    screen: Region
    boxes: list          # pop-ups, in drawing order (outermost first)
    footer: list         # key hints from the bottom lines: [(key Piece, label Piece|None)]
    status: list         # little status texts (SCREEN 1 / 8)
    readable: bool = True
    unsure: int = 0


# ------------------------------------------------------------------------------------------------
# Colours

def _tones(screen):
    """Name each cell's colour: normal, dim, bright, red, amber, yellow, cyan, blue, white."""
    counts = {}
    for row in screen.cells:
        for c in row:
            if c.ch != " ":
                k = tuple(v // 24 for v in c.colour)
                counts[k] = counts.get(k, 0) + 1
    if not counts:
        return lambda colour: "normal"
    base = max(counts, key=counts.get)
    base_rgb = [v * 24 + 12 for v in base]
    base_lum = max(base_rgb)

    import colorsys
    bh, bs, bv = colorsys.rgb_to_hsv(*[v / 255.0 for v in base_rgb])

    def tone(colour):
        r, g, b = colour
        if tuple(v // 24 for v in colour) == base or max(abs(r - base_rgb[0]), abs(g - base_rgb[1]), abs(b - base_rgb[2])) < 40:
            return "normal"
        lum = max(colour)
        # a lighter or darker shade of the screen's own colour is emphasis, not a warning
        h, sat, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        hue_gap = min(abs(h - bh), 1 - abs(h - bh)) * 360
        if (bs > 0.25 and sat > 0.2 and hue_gap < 22) or (bs <= 0.25 and sat <= 0.25):
            if v > bv * 1.1 or (sat < bs * 0.75 and v >= bv * 0.95):
                return "bright"
            if v < bv * 0.75:
                return "dim"
            return "normal"
        same_hue = (max(r, g, b) == g) == (max(base_rgb) == base_rgb[1])
        if same_hue and lum < base_lum * 0.72 and max(r, b) < g:
            return "dim"
        if r > 150 and g < 110 and b < 110:
            return "red"
        if r > 170 and 110 <= g < 190 and b < 120:
            return "amber"
        if r > 170 and g >= 190 and b < 150:
            return "yellow"
        if r > 200 and g > 200 and b > 200:
            return "white"
        if g > 150 and b > 150 and r < 120:
            return "cyan"
        if b > 150 and r < 120 and g < 150:
            return "blue"
        if same_hue and lum > base_lum * 1.15:
            return "bright"
        return "normal"
    return tone


# ------------------------------------------------------------------------------------------------
# Boxes

def _find_boxes(G, rows, cols):
    boxes = []

    def at(r, c):
        return G[r][c] if 0 <= r < rows and 0 <= c < cols else " "

    def edge_ok(chars, allowed):
        good = sum(1 for ch in chars if ch in allowed)
        unsure = sum(1 for ch in chars if ch == UNSURE)
        return len(chars) > 0 and good + unsure == len(chars) and good >= 0.8 * len(chars)

    for r in range(rows):
        for c in range(cols):
            if at(r, c) not in CORNERS_TL:
                continue
            # along the top
            c2 = c + 1
            while c2 < cols and (at(r, c2) in LINE_H or at(r, c2) == UNSURE or at(r, c2) in "┬╤╦"):
                c2 += 1
            if at(r, c2) not in CORNERS_TR and c2 - c >= 3:
                # a title in the top line (──── Invoice Details ────): the line carries on after it
                c3 = c2
                while c3 < cols and at(r, c3) not in CORNERS_TR and at(r, c3) not in CORNERS_TL \
                        and at(r, c3) not in LINE_V:
                    c3 += 1
                span = [at(r, x) for x in range(c + 1, c3)]
                lines = sum(1 for ch in span if ch in LINE_H)
                if at(r, c3) in CORNERS_TR and at(r, c3 - 1) in LINE_H and lines >= 0.5 * len(span):
                    c2 = c3
            if at(r, c2) not in CORNERS_TR or c2 - c < 3:
                continue
            r2 = r + 1
            while r2 < rows and (at(r2, c) in LINE_V or at(r2, c) == UNSURE or at(r2, c) in "├╟╠"):
                r2 += 1
            if at(r2, c) not in CORNERS_BL or r2 - r < 2:
                continue
            if at(r2, c2) not in CORNERS_BR:
                continue
            if not edge_ok([at(r2, x) for x in range(c + 1, c2)], LINE_H | set("┴╧╩")):
                continue
            if not edge_ok([at(y, c2) for y in range(r + 1, r2)], LINE_V | set("┤╢╣")):
                continue
            double = at(r, c) in "╔" or at(r, c + 1) == "═"
            boxes.append((r, c, r2, c2, double))
    return boxes


# ------------------------------------------------------------------------------------------------
# Lines inside a region

def _is_key(word):
    w = word.upper().strip(":")
    return w in KEY_WORDS or bool(KEY_RE.match(w))


AMBIGUOUS_KEYS = {"END", "HOME", "UP", "DOWN", "LEFT", "RIGHT", "SPACE", "DELETE", "INSERT", "RETURN",
                  "DEL", "INS", "TAB"}
ARROW_LABELS = {"UP", "DOWN", "LEFT", "RIGHT", "END", "HOME", "SPACE"}
# "ENTER OPTION" asks you to type something; it isn't a key hint
PROMPT_WORDS = {"OPTION", "CHOICE", "SELECTION", "CODE", "PRODUCT", "NUMBER", "ACCOUNT", "QUANTITY", "QTY",
                "VALUE", "REFERENCE", "DATE", "PASSWORD", "NAME", "AMOUNT", "DETAILS", "REASON", "PIN"}


FKEY = r"(?:S-|SHIFT-)?(?:P?F|CMD)\d{1,2}"
KEY_TOKEN = re.compile(r"^([<\[]?)(" + FKEY + r"|ENTER|ESC|ESCAPE|TAB|HOME|END|DEL|INS|PGUP|PGDN|RETURN|BKSP|"
                       r"BACKSPACE|SPACE)([>\]]?)(?:([=:-])(.+))?$", re.I)


def _key_parts(w):
    """A word like F3=EXIT, F1:HELP, F1-Help, <F4> or [ESC] as (key piece, label piece or None);
    None when it isn't one."""
    t = w.text
    if KEY_RE.match(t.upper()):
        return None
    m = KEY_TOKEN.match(t)
    if not m or (m.group(1) and not m.group(3)) or (m.group(3) and not m.group(1)):
        return None
    sep, label = m.group(4), m.group(5)
    if not sep and not m.group(1):
        return None  # a bare key: nothing to split
    if label is not None:
        # a code like F6-G6B8 is not a key: the label must be a word
        if not label[:1].isalpha() or (sep == "-" and any(ch.isdigit() for ch in label)):
            return None
    a = len(m.group(1))
    key = w.sub(a, a + len(m.group(2)))
    lab = w.sub(len(t) - len(label), len(t)) if label else None
    return key, lab


def _words(piece):
    out, i, chars = [], 0, piece.chars
    while i < len(chars):
        if chars[i] in (" ", COVERED) or chars[i] in LINE_V:
            i += 1
            continue
        j = i
        while j < len(chars) and chars[j] not in (" ", COVERED) and chars[j] not in LINE_V:
            j += 1
        w = piece.sub(i, j)
        kp = _key_parts(w)
        if kp:
            out.append(kp[0])
            if kp[1] is not None:
                out.append(kp[1])
        else:
            out.append(w)
        i = j
    return out


def _parse_keys(segs):
    """Key hints (F2 CHANGE QUANTITY   ESC CANCEL) found in a line's pieces, and the pieces left over.

    Returns (hints, rest): hints is [(key, label or None)]."""
    hints, rest, cur = [], [], None
    for s in segs:
        ws = _words(s)
        if not ws:
            continue
        if _is_key(ws[0].text):
            for w in ws:
                after_fkey = cur and not cur[1] and re.match(FKEY + "$", cur[0].text, re.I)
                if _is_key(w.text) and not (cur and not cur[1] and w.text.upper() in ARROW_LABELS) and \
                        not (after_fkey and not re.match(FKEY + "$", w.text, re.I)):
                    cur = [w, []]
                    hints.append(cur)
                else:
                    cur[1].append(w)
        elif cur is not None and s.col - (cur[1][-1] if cur[1] else cur[0]).end <= 4:
            cur[1].extend(ws)
        else:
            rest.append(s)
            cur = None
    out = [(k, join_pieces(ws) if ws else None) for k, ws in hints]
    if not out or not any(l for k, l in out):
        return [], segs
    if len(out) == 1 and out[0][0].text.upper() == "ENTER" and out[0][1] is not None:
        lab = out[0][1].text.upper()
        if ":" in lab or "_" in lab or "[" in lab or lab.split()[0] in PROMPT_WORDS:
            return [], segs
    sure = [k for k, l in out if k.text.upper().strip(":") not in AMBIGUOUS_KEYS]
    if len(out) < 2 and not sure:
        return [], segs
    if any(l and len(l.text.split()) > 4 for k, l in out) and len(out) < 2:
        return [], segs
    return out, rest


def _pipe_bar(line):
    """The options in a bar like | Finish | Next | Goto | sOrt | (the work screens' key bar), or
    None."""
    t = line.text.strip()
    if not t.startswith("|") or t.count("|") < 3:
        return None
    out, start = [], None
    for i, c in enumerate(line.chars + ["|"]):
        if c == "|":
            if start is not None:
                p = line.sub(start, i).strip()
                if p.chars:
                    out.append(p)
            start = i + 1
    if len(out) < 2 or any(len(p.chars) > 24 or not p.sure for p in out):
        return None
    return out


def _key_hints(piece):
    hints, rest = _parse_keys(piece.split())
    return hints if hints and not rest else None


def _is_rule(text):
    t = text.strip()
    return len(t) >= 6 and all(ch in RULE_CHARS for ch in t)


def _label_like(text):
    t = text.strip().rstrip(":.= ")
    return bool(t) and all(ch.isalpha() or ch in " .'&/-()" for ch in t) and any(ch.isalpha() for ch in t) \
        and len(t) <= 32


def _clean_label(piece):
    """A label without its colon or dotted leader (CUSTOMER NO .....: is just CUSTOMER NO)."""
    t = piece.text
    b = len(t)
    while b > 0 and t[b - 1] in " .:_=>-":
        b -= 1
    if b == 0 or b == len(t):
        return piece
    return piece.sub(0, b)


def _split_colon(piece):
    t = piece.text
    m = re.match(r"^([A-Za-z][A-Za-z .'&/()-]{0,40}?)[ .]*[:=]\s*(\S.*)$", t)
    if not m:
        return None
    k = len(m.group(1))
    v = t.index(m.group(2), k + 1)
    return _clean_label(piece.sub(0, k)), piece.sub(v, len(piece.chars))


def _row_pieces(G, T, I, r, c0, c1):
    """The whole row r between columns c0 and c1 as one Piece (tone and inverse of its first ink)."""
    chars = G[r][c0:c1]
    tone, inv = "normal", False
    tones = [T[r][c] for c in range(c0, c1) if G[r][c] not in (" ",)]
    if tones:
        tone = max(set(tones), key=tones.count)
        inv = sum(1 for c in range(c0, c1) if I[r][c]) > 0.5 * len(tones)
    return Piece(r, c0, list(chars), tone, inv)


def _segment_tone(T, piece):
    tones = [T[piece.row][c] for c in range(piece.col, piece.end) if piece.chars[c - piece.col] != " "]
    if not tones:
        return piece
    piece.tone = max(set(tones), key=tones.count)
    return piece


def parse_region(G, T, I, top, left, bottom, right, kind):
    """Blocks for the cells inside a region (not counting its border)."""
    lines = []
    for r in range(top, bottom + 1):
        p = _row_pieces(G, T, I, r, left, right + 1)
        segs = [_segment_tone(T, s) for s in p.split()]
        lines.append((r, p, segs))

    blocks = []
    used = set()
    n = len(lines)

    # ---- tables -------------------------------------------------------------------------------
    i = 0
    while i < n:
        r, p, segs = lines[i]
        if len(segs) >= 3 and all(_label_like(s.text) for s in segs) and not _key_hints(p.strip()):
            # data rows after it (skip one blank or rule line)
            j = i + 1
            if j < n and (not lines[j][2] or _is_rule(lines[j][1].text)):
                j += 1
            if j < n and _is_rule(lines[j][1].text):
                j += 1
            data = []
            k = j
            while k < n and len(lines[k][2]) >= 2 and not _is_rule(lines[k][1].text) \
                    and not _key_hints(lines[k][1].strip()):
                data.append(k)
                k += 1
            if len(data) >= 2 or (len(data) == 1 and len(lines[data[0]][2]) >= 3):
                tbl = _table(lines, i, data, left, right)
                if tbl:
                    end = data[-1]
                    if end + 1 < n and _is_rule(lines[end + 1][1].text):
                        end += 1
                    blocks.append(Block("table", lines[i][0], lines[end][0], tbl))
                    used.update(range(i, end + 1))
                    if j - 1 > i and _is_rule(lines[j - 1][1].text):
                        used.add(j - 1)
                    i = end + 1
                    continue
        i += 1

    # ---- two columns side by side (a menu down the left, other options on the right) ------------
    for i0, i1, c in _columns(lines, used):
        halves = ([], [])
        for idx in range(i0, i1 + 1):
            r, p, segs = lines[idx]
            for k, part in enumerate(([sg for sg in segs if sg.col < c], [sg for sg in segs if sg.col >= c])):
                if part:
                    halves[k].extend(_classify(r, part, kind))
            used.add(idx)
        cols = [_group(sorted(h, key=lambda b: b.row)) for h in halves]
        blocks.append(Block("columns", lines[i0][0], lines[i1][0], {"cols": cols, "split": c}))

    # ---- everything else, line by line ----------------------------------------------------------
    for idx, (r, p, segs) in enumerate(lines):
        if idx in used or not segs:
            continue
        blocks.extend(_classify(r, segs, kind))

    blocks.sort(key=lambda b: (b.row, 0 if b.kind != "keys" else 1))
    blocks = _titles(blocks, kind)
    blocks = _group(blocks)
    return blocks


def _columns(lines, used):
    """[(first line, last line, column)] of stretches where the text is in two columns: three or
    more lines with a piece starting in the same column after a wide gap, and the lines round them
    that keep to one side of it."""
    starts = {}
    for idx, (r, p, segs) in enumerate(lines):
        if idx in used:
            continue
        for a, b in zip(segs, segs[1:]):
            if b.col - a.end >= 6:
                starts.setdefault(b.col, []).append(idx)
    out = []
    taken = set()
    for c, idxs in sorted(starts.items(), key=lambda kv: -len(kv[1])):
        idxs = sorted(set(idxs) | set(starts.get(c - 1, [])) | set(starts.get(c + 1, [])))
        if len(idxs) < 3 or idxs[-1] - idxs[0] > 2 * len(idxs) or taken & set(idxs):
            continue

        def fits(idx):
            r, p, segs = lines[idx]
            return idx not in used and bool(segs) and not _is_rule(p.text) and \
                all(sg.end <= c - 2 or sg.col >= c - 1 for sg in segs)
        if not all(fits(i) for i in range(idxs[0], idxs[-1] + 1)):
            continue
        i0, i1 = idxs[0], idxs[-1]
        while i0 - 1 >= 0 and fits(i0 - 1):
            i0 -= 1
        while i1 + 1 < len(lines) and fits(i1 + 1):
            i1 += 1
        # either side must hold more than a line: one stray word far right isn't a column
        left = sum(1 for i in range(i0, i1 + 1) if any(sg.col < c for sg in lines[i][2]))
        right = sum(1 for i in range(i0, i1 + 1) if any(sg.col >= c - 1 for sg in lines[i][2]))
        if left < 2 or right < 3:
            continue
        out.append((i0, i1, c))
        taken |= set(range(i0, i1 + 1))
    return out


def _undecorate(line):
    """A line with the dashes or = round it taken off: (the rest, whether it had them both sides),
    or None if it has none."""
    t = line.text
    lead = len(t) - len(t.lstrip())
    body = t.strip()
    ml, mr = DECOR_L.match(body), DECOR_R.search(body)
    if not ml and not mr:
        return None
    a = lead + (ml.end() if ml else 0)
    b = lead + (mr.start() if mr else len(body))
    if b - a < 2 or not any(ch.isalnum() for ch in t[a:b]):
        return None
    return line.sub(a, b).strip(), bool(ml and mr)


def _classify(r, segs, kind):
    """The block(s) for one line of a region, given its pieces."""
    line = join_pieces(segs)
    text = line.text.strip()
    if _is_rule(text):
        return [Block("rule", r, r)]
    und = _undecorate(line)
    if und:
        rest, both = und
        if both and len(rest.split()) == 1:
            return [Block("subtitle", r, r, {"piece": rest})]
        return _classify(r, rest.split(), kind)
    lead = len(line.text) - len(line.text.lstrip())
    # an unsure letter (#) can be anything there: a shaky number doesn't break the menu up
    probe = "".join("#" if unsure(ch) else (" " if ch == COVERED else str(ch)) for ch in line.chars)
    m = CODE_MENU_RE.match(probe.strip())
    if m and len(segs) <= 3 and not m.group(3)[:1].isdigit() and any(ch.isalpha() for ch in m.group(3)) \
            and (any(ch.isalpha() for ch in m.group(1)) or "#" in m.group(1)):
        code = line.sub(lead + m.start(1), lead + m.end(1))
        label = line.sub(lead + m.start(3), len(line.chars)).strip()
        for sg in segs:   # the words' own colour, not the code's
            if sg.col <= label.col < sg.end:
                label.tone = sg.tone
        # not sure of the number: it stays in the menu, drawn from the terminal's own pixels
        key = m.group(2) if "#" not in m.group(2) else line.sub(lead + m.start(2), lead + m.end(2))
        return [Block("menu", r, r, {"key": key, "label": label, "code": code,
                                     "selected": line.inverse})]
    bar = _pipe_bar(line)
    if bar:
        return [Block("keys", r, r, {"hints": [(p, None) for p in bar], "inline": False})]
    hints, rest = _parse_keys(segs)
    if hints:
        out = [Block("keys", r, r, {"hints": hints, "inline": bool(rest)})]
        if rest:
            out = _classify(r, rest, kind) + out
        return out
    if len(segs) == 1 and STATUS_RE.match(text.upper()):
        return [Block("status", r, r, {"piece": segs[0]})]
    tones = [s.tone for s in segs]
    tone = max(set(tones), key=tones.count)
    decorated = any(ch in BLOCKS for ch in line.chars)
    if tone in ("red", "amber", "yellow") and not decorated and not ALERT_WORDS.search(text.upper()) \
            and _label_value(segs) and all(s.tone == tone for s in segs):
        return [Block("fields", r, r, {"pairs": _label_value(segs)})]
    if tone in ("red", "amber", "yellow") or decorated or (
            ALERT_WORDS.search(text.upper()) and kind == "screen" and len(segs) <= 3 and not _label_value(segs)):
        level = "danger" if tone == "red" or decorated or re.search(r"FAIL|DENIED|ERROR", text.upper()) else "warning"
        parts = []
        for s in segs:
            if decorated:
                cut = s.cut
                s = Piece(s.row, s.col, [" " if ch in BLOCKS else ch for ch in s.chars], s.tone, s.inverse).strip()
                s.cut = s.cut or cut
                if not s.chars:
                    continue
            parts.append(s)
        return [Block("alert", r, r, {"parts": parts, "level": level, "graphic": decorated})] if parts else []
    # an option picked by typing its code: CPW.. Change your Password
    cm = re.match(r"^([A-Za-z#]{2,5})(\.{1,3})\s+(\S.*)$", probe.strip())
    if cm and len(segs) <= 2 and sum(ch.isalpha() for ch in cm.group(3)) >= 2 and cm.group(1).upper() == cm.group(1):
        key = cm.group(1) if "#" not in cm.group(1) else line.sub(lead + cm.start(1), lead + cm.end(1))
        label = line.sub(lead + cm.start(3), len(line.chars)).strip()
        return [Block("menu", r, r, {"key": key, "label": label, "selected": line.inverse})]
    pm = re.match(r"^([\d#]{1,2})[.)]\s+(\S.*)$", probe.strip())
    if pm and "#" in pm.group(1) and len(segs) <= 2 and sum(ch.isalpha() for ch in pm.group(2)) >= 2:
        key = line.sub(lead + pm.start(1), lead + pm.end(1))
        label = line.sub(lead + pm.start(2), len(line.chars)).strip()
        return [Block("menu", r, r, {"key": key, "label": label, "selected": line.inverse})]
    m = MENU_RE.match(text)
    if m and len(segs) <= 2 and not m.group(3)[:1].isdigit() and \
            (len(segs) == 1 or _label_like(segs[-1].text)) and (m.group(2) in ".)" or len(segs) == 2):
        start = line.text.index(m.group(3), line.text.index(m.group(1)) + len(m.group(1)))
        label = line.sub(start, len(line.chars)).strip()
        return [Block("menu", r, r, {"key": m.group(1), "label": label, "selected": line.inverse})]
    pairs = _label_value(segs)
    if pairs:
        return [Block("fields", r, r, {"pairs": pairs})]
    return [Block("text", r, r, {"parts": segs})]


def _plain_line(r, segs, kind):
    return Block("text", r, r, {"parts": segs})


def _label_value(segs):
    """[(label, value)] when a line is label / value pairs, else None."""
    out = []
    if all(_split_colon(s) for s in segs):
        return [_split_colon(s) for s in segs]
    i = 0
    while i < len(segs):
        s = segs[i]
        sc = _split_colon(s)
        if sc:
            out.append(sc)
            i += 1
            continue
        if i + 1 < len(segs) and _label_like(s.text) and not _label_like_heading_only(s):
            out.append((_clean_label(s), segs[i + 1]))
            i += 2
            continue
        return None
    return out or None


def _label_like_heading_only(s):
    return False


def _wordiness(piece):
    t = piece.text
    return sum(ch.isalpha() for ch in t) - 3 * sum(ch.isdigit() for ch in t) - (5 if ":" in t else 0)


def _titles(blocks, kind):
    """The first line of a screen (or pop-up) is its heading, and a short line under it a subtitle.
    A heading line in pieces (SYS55   ORDER ENTRY   USER: TRAINEE1) takes its wordiest piece as the
    heading and keeps the rest beside it."""
    out = list(blocks)
    for idx, b in enumerate(out):
        if b.kind in ("rule",):
            continue
        parts = b.data.get("parts") if b.kind in ("text", "alert") else None
        if b.kind == "alert" and (b.data.get("graphic") or (kind == "screen" and ALERT_WORDS.search(
                " ".join(p.text for p in parts).upper()))):
            break
        if parts and 1 <= len(parts) <= 3 and (len(parts) == 1 or b.row <= 2):
            main = max(parts, key=_wordiness)
            t = main.text
            if any(ch.isalpha() for ch in t) and len(t) <= 70 and (len(parts) == 1 or _wordiness(main) >= 4):
                level = b.data.get("level") if b.kind == "alert" else None
                b.kind = "title"
                b.data = {"piece": main, "aside": [p for p in parts if p is not main]}
                if level:
                    b.data["level"] = level
                # a subtitle: the next block, if it is also a lone short line
                for b2 in out[idx + 1:idx + 2]:
                    if b2.kind == "text" and len(b2.data["parts"]) == 1 and b2.row - b.row <= 3:
                        t2 = b2.data["parts"][0].text
                        if len(t2) <= 40 and not any(ch.isdigit() for ch in t2):
                            b2.kind = "subtitle"
                            b2.data = {"piece": b2.data["parts"][0]}
        break
    return out


def _group(blocks):
    """Join neighbouring lines of the same kind (menu items, field rows) into one block."""
    out = []
    for b in blocks:
        prev = out[-1] if out else None
        if prev and b.kind == prev.kind and b.kind in ("menu", "fields") and b.row - prev.row_end <= 2:
            if b.kind == "menu":
                prev.data["items"].append(b.data)
            else:
                prev.data["rows"].append(b.data["pairs"])
            prev.row_end = b.row
            continue
        if b.kind == "menu":
            b = Block("menu", b.row, b.row_end, {"items": [b.data]})
        elif b.kind == "fields":
            b = Block("fields", b.row, b.row_end, {"rows": [b.data["pairs"]]})
        out.append(b)
    # a lone 'menu item' is just a line of text
    final = []
    for b in out:
        if b.kind == "menu" and len(b.data["items"]) == 1:
            it = b.data["items"][0]
            if isinstance(it["key"], str):
                b = Block("text", b.row, b.row_end, {"parts": [it["label"]], "prefix": it["key"]})
            else:
                b = Block("text", b.row, b.row_end, {"parts": [it["key"], it["label"]]})
        final.append(b)
    return final


# ------------------------------------------------------------------------------------------------
# Tables

NUMERIC_TOKEN = re.compile(r"^[£$€+\-−]?[£$€]?[\d,]*\.?\d+%?$")


def _tokens(segs):
    """A data row's pieces, with runs of plain numbers split apart (006 18.40 is two columns)."""
    out = []
    for s in segs:
        words = s.text.split(" ")
        if len(words) > 1 and all(NUMERIC_TOKEN.match(w) for w in words if w):
            x = 0
            for w in words:
                if w:
                    out.append(s.sub(x, x + len(w)))
                x += len(w) + 1
        else:
            out.append(s)
    return out


def _table(lines, head_idx, data_idx, left, right):
    head = lines[head_idx]
    rows = [(r, p, _tokens(segs)) for (r, p, segs) in (lines[k] for k in data_idx)]
    # Columns: data pieces that overlap from row to row belong together (allows ragged rows).
    toks = [(t.col, t.end) for _, _, ts in rows for t in ts]
    toks.sort()
    clusters = []
    for a, b in toks:
        if clusters and a < clusters[-1][1]:
            clusters[-1][1] = max(clusters[-1][1], b)
        else:
            clusters.append([a, b])
    if len(clusters) < 2:
        return None
    # header words, each to the column it mostly sits over
    hp = head[1]
    words = []
    x = 0
    while x < len(hp.chars):
        if hp.chars[x] == " ":
            x += 1
            continue
        a = x
        while x < len(hp.chars) and hp.chars[x] != " ":
            x += 1
        words.append(hp.sub(a, x))
    owner = []
    for w in words:
        best, ov = None, 0
        for ci, (a, b) in enumerate(clusters):
            o = min(b, w.end) - max(a, w.col)
            if o > ov:
                best, ov = ci, o
        if best is not None and not (ov >= 2 or ov * 2 > len(w.chars)):
            best = None
        owner.append(best)
    # words over no column join the next word (UNIT PRICE: numbers sit under the right-hand end)
    for wi in range(len(words) - 1, -1, -1):
        if owner[wi] is None:
            if wi + 1 < len(words) and words[wi + 1].col - words[wi].end <= 1 and owner[wi + 1] is not None:
                owner[wi] = owner[wi + 1]
            else:
                owner[wi] = min(range(len(clusters)), key=lambda ci: min(abs(clusters[ci][0] - words[wi].end),
                                                                         abs(words[wi].col - clusters[ci][1])))
    has_head = [False] * len(clusters)
    for o in owner:
        has_head[o] = True
    # columns with no heading merge into the one on their left when close
    merged, mapping = [], {}
    for ci, sp in enumerate(clusters):
        if merged and not has_head[ci] and sp[0] - merged[-1][1] <= 2:
            merged[-1][1] = sp[1]
        else:
            merged.append(list(sp))
        mapping[ci] = len(merged) - 1
    ncol = len(merged)
    header = [[] for _ in range(ncol)]
    for w, o in zip(words, owner):
        header[mapping[o]].append(w)
    header = [join_pieces(ws) if ws else None for ws in header]
    if sum(1 for h in header if h) < 2:
        return None
    body = []
    for r, p, ts in rows:
        groups = [[] for _ in range(ncol)]
        for t in ts:
            ci = next(i for i, (a, b) in enumerate(clusters) if a <= t.col < b)
            groups[mapping[ci]].append(t)
        cells = []
        for g in groups:
            piece = join_pieces(g) if g else None
            if piece:
                piece.tone = g[0].tone
            cells.append(piece)
        body.append({"cells": cells, "tone": p.tone, "selected": p.inverse, "row": r})
    kinds = []
    for ci in range(ncol):
        vals = [row["cells"][ci].text for row in body if row["cells"][ci]]
        kinds.append(_column_kind(vals))
    # a ">" pointer column is a selection marker
    if ncol >= 3 and header[0] is None and all((v is None) or v.text in (">", "»", "►", "*")
                                               for v in [row["cells"][0] for row in body]):
        for row in body:
            row["selected"] = row["selected"] or bool(row["cells"][0])
            row["cells"] = row["cells"][1:]
        header, kinds, merged = header[1:], kinds[1:], merged[1:]
    return {"header": header, "rows": body, "kinds": kinds, "spans": merged}


def _major_tone(segs, piece):
    for s in segs:
        if s.col <= piece.col < s.end or piece.col <= s.col < piece.end:
            return s.tone
    return None


NUMBER = re.compile(r"^[£$€+\-−]?[£$€]?[\d,]*\.?\d+%?$")


def _column_kind(vals):
    if not vals:
        return "text"
    nums = sum(1 for v in vals if NUMBER.match(v.replace(" ", "")))
    if nums >= 0.6 * len(vals):
        return "number"
    words = sum(1 for v in vals if casing.wordy(v))
    if words >= 0.5 * len(vals):
        return "words"
    return "code"


# ------------------------------------------------------------------------------------------------

def _fill(G, area, cover, memory, key):
    """Cells of `area` (top, left, bottom, right) with those hidden by `cover` taken from the last time
    this area was seen whole, if everything still visible matches it; otherwise marked COVERED.
    Remembers the area when nothing covers it."""
    t, l, b, r = area
    grid = [row[l:r + 1] for row in G[t:b + 1]]
    hidden = [[False] * (r - l + 1) for _ in range(b - t + 1)]
    for (t2, l2, b2, r2) in cover:
        for y in range(max(t, t2), min(b, b2) + 1):
            for x in range(max(l, l2), min(r, r2) + 1):
                hidden[y - t][x - l] = True
    anyhidden = any(any(h) for h in hidden)
    if memory is None:
        memory = {}
    kept = memory.setdefault(key, [])
    if not anyhidden:
        copy = [row[:] for row in grid]
        if copy in kept:
            kept.remove(copy)
        kept.insert(0, copy)
        del kept[8:]
        return grid
    usable, old = False, None
    for cand in kept:
        if len(cand) != len(grid) or len(cand[0]) != len(grid[0]):
            continue
        seen = diff = 0
        for y, row in enumerate(grid):
            for x, ch in enumerate(row):
                if hidden[y][x] or unsure(ch):
                    continue
                if ch != " " or cand[y][x] != " ":
                    seen += 1
                    diff += ch != cand[y][x]
        if seen > 0 and diff <= max(1, seen // 50):
            usable, old = True, cand
            break
    out = []
    for y, row in enumerate(grid):
        # an unsure cell from memory can't be drawn from today's pixels (the pop-up is there): its guess it is
        out.append([(str(old[y][x]) if usable else COVERED) if hidden[y][x] else ch for x, ch in enumerate(row)])
    return out


def analyse(screen, memory=None):
    """A Page for a Screen from the reader. `memory` (a dict kept between calls) lets a pop-up's
    background be shown whole when the same screen was seen before the pop-up appeared."""
    rows, cols = screen.rows, screen.cols
    tone = _tones(screen)
    def cell(c):
        if c.ok:
            return c.ch
        if c.ch in BOX_CHARS:
            return Guess("?") if c.ch in LINE_V else " "
        return Guess(c.ch if c.ch.strip() else "?")

    G = [[cell(c) for c in row] for row in screen.cells]
    T = [[tone(c.colour) if c.ch != " " else "normal" for c in row] for row in screen.cells]
    I = [[c.inverse for c in row] for row in screen.cells]
    n_unsure = sum(1 for row in G for ch in row if unsure(ch))

    # box edges are shapes, not data: a best guess at a line character is good enough for them
    B = [[(c.ch if (c.ok or c.ch in BOX_CHARS) else UNSURE) for c in row] for row in screen.cells]
    found = _find_boxes(B, rows, cols)
    # outermost first; a box inside another is drawn after it
    found.sort(key=lambda b: -((b[2] - b[0]) * (b[3] - b[1])))
    rects = [(t, l, b, r) for (t, l, b, r, d) in found]
    # main screen: what is behind the pop-ups (from memory when possible)
    Gs = _fill(G, (0, 0, rows - 1, cols - 1), rects, memory, ("screen", rows, cols))
    screen_region = Region("screen", 0, 0, rows - 1, cols - 1)
    screen_region.blocks = parse_region(Gs, T, I, 0, 0, rows - 1, cols - 1, "screen")
    # the last rows' key hints and status go in the footer
    footer, status = [], []
    keep = []
    content = [b.row_end for b in screen_region.blocks if b.kind not in ("keys", "status")]
    last_content = max(content, default=-1)
    for b in screen_region.blocks:
        if b.kind == "keys" and b.row > last_content and b.row >= rows * 0.6:
            footer.extend(b.data["hints"])
        elif b.kind == "status":
            status.append(b.data["piece"])
        else:
            keep.append(b)
    screen_region.blocks = keep

    boxes = []
    for idx, (t, l, b, r, d) in enumerate(found):
        inner = [(t2, l2, b2, r2) for (t2, l2, b2, r2, d2) in found[idx + 1:]]
        sub = _fill(G, (t + 1, l + 1, b - 1, r - 1), inner, memory, ("box", t, l, b, r))
        Gb = [[" "] * cols for _ in range(rows)]
        for y, row in enumerate(sub):
            Gb[t + 1 + y][l + 1:l + 1 + len(row)] = row
        # a title written in the box's top line is its first line
        title = [" " if ch in LINE_H else ch for ch in G[t][l + 1:r]]
        first = t + 1
        if "".join(str(ch) for ch in title).strip():
            Gb[t][l + 1:r] = title
            first = t
        reg = Region("box", t, l, b, r, d)
        reg.blocks = parse_region(Gb, T, I, first, l + 1, b - 1, r - 1, "box")
        border_tones = [T[t][x] for x in range(l, r + 1)]
        reg.tone = max(set(border_tones), key=border_tones.count)
        boxes.append(reg)

    return Page(rows, cols, screen_region, boxes, footer, status, readable=screen.readable, unsure=n_unsure)
