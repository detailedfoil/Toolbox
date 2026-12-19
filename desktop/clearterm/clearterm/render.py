"""Draws a Page (from layout.py) as a clean, light screen the same size as the terminal window.

Headings are big and bold, labels are quiet grey, values are dark, tables get proper rows and
right-aligned numbers, pop-ups become rounded cards with a soft shadow over a faded background,
and key hints become little key caps. Text is in sentence case unless it is a code, number or
anything the reader wasn't sure of. Unsure text is drawn from the terminal's own pixels on a pale
amber patch, so nothing is ever guessed.
"""
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import casing, theme
from .glyphs import CURSOR
from .layout import COVERED, Piece, unsure

_FONT_CACHE = {}
_LENGTHS = {}


def _length(font, text):
    """font.getlength, remembered (pages are measured before they are drawn, often twice)."""
    key = (id(font), text)
    n = _LENGTHS.get(key)
    if n is None:
        if len(_LENGTHS) > 20000:
            _LENGTHS.clear()
        n = _LENGTHS[key] = font.getlength(text)
    return n


def _font(path, size):
    key = (path, size)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return f


_MASKS = {}


def _rounded_mask(w, h, radius, inset=0):
    """A smooth-cornered rectangle mask, drawn at double size and shrunk (kept: drawing it again
    for every row and key cap was a good part of the time a page took)."""
    key = (w, h, radius, inset)
    m = _MASKS.get(key)
    if m is None:
        if len(_MASKS) > 600:
            _MASKS.clear()
        s = 2
        big = Image.new("L", (w * s, h * s), 0)
        if inset:
            box = [inset * s, inset * s, w * s - 1 - inset * s, h * s - 1 - inset * s]
            r = max(1, (radius - inset)) * s
        else:
            box, r = [0, 0, w * s - 1, h * s - 1], radius * s
        ImageDraw.Draw(big).rounded_rectangle(box, radius=r, fill=255)
        m = _MASKS[key] = big.resize((w, h), Image.LANCZOS)
    return m


_SHADOWS = {}


def _shadow(w, h, radius, pad):
    key = (w, h, radius, pad)
    sh = _SHADOWS.get(key)
    if sh is None:
        if len(_SHADOWS) > 100:
            _SHADOWS.clear()
        sh = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
        ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 4, pad + w, pad + h + 4], radius=radius, fill=70)
        sh = _SHADOWS[key] = sh.filter(ImageFilter.GaussianBlur(radius * 0.7 + 3))
    return sh


class Style:
    def __init__(self, theme_name=theme.DEFAULT_THEME, ui_font=theme.DEFAULT_UI_FONT, scale=1.0):
        self.c = {k: (theme.hexrgb(v) if isinstance(v, str) else v)
                  for k, v in theme.THEMES.get(theme_name, theme.THEMES[theme.DEFAULT_THEME]).items()}
        self.tones = {k: {kk: theme.hexrgb(vv) for kk, vv in v.items()} for k, v in theme.TONES.items()}
        self.ui, self.ui_bold = theme.ui_font_files(ui_font)
        self.mono, self.mono_bold = theme.mono_font_files()
        self.scale = scale


class Renderer:
    def __init__(self, style=None):
        self.style = style or Style()

    # ------------------------------------------------------------------ fonts and text
    def f(self, size, bold=False, mono=False):
        st = self.style
        path = (st.mono_bold if bold else st.mono) if mono else (st.ui_bold if bold else st.ui)
        return _font(path, max(7, int(round(size))))

    def tone_colour(self, tone, base):
        c = self.style.c
        if tone == "dim":
            return c["muted"]
        if tone in ("red", "amber"):
            return self.style.tones["danger"]["text"]
        if tone == "yellow":
            return self.style.tones["warning"]["text"]
        return base

    def runs(self, piece, mode):
        """[(text, unsure, col_start, col_end)] for a piece, with the casing applied."""
        raw = "".join("\x00" if unsure(ch) else (" " if ch == COVERED else ch) for ch in piece.chars)
        if mode == "sentence":
            cased = casing.sentence(raw)
        elif mode == "menu":
            cased = casing.menu_label(raw)
        elif mode == "title":
            cased = casing.sentence(raw, title=True)
        elif mode == "name":
            cased = casing.name_case(raw)
        else:
            cased = raw
        if len(cased) != len(raw):
            cased = raw
        out = []
        i = 0
        n = len(cased)
        while i < n:
            if cased[i] == " ":
                j = i
                while j < n and cased[j] == " ":
                    j += 1
                out.append((" " if (out and j < n) else "", False, i, j))
                i = j
                continue
            j = i
            while j < n and cased[j] != " ":
                j += 1
            tok = cased[i:j]
            out.append((tok, "\x00" in tok, i, j))
            i = j
        return [r for r in out if r[0] != "" or r[1]]

    def measure(self, piece, size, bold=False, mono=False, mode="sentence"):
        return self.draw_piece(None, piece, 0, 0, size, None, bold, mono, mode)

    def draw_piece(self, img, piece, x, base, size, colour, bold=False, mono=False, mode="sentence"):
        """Draw a piece with its left edge at x and its text baseline at `base`. Returns its width."""
        font = self.f(size, bold, mono)
        d = ImageDraw.Draw(img) if img is not None else None
        x0 = x
        for text, unsure, a, b in self.runs(piece, mode):
            if unsure:
                x += self._pixels(img, piece, a, b, x, base, size, colour)
                continue
            if CURSOR in text:
                for i, part in enumerate(text.split(CURSOR)):
                    if i:
                        x += self._cursor(d, x, base, size)
                    if part:
                        if d is not None:
                            d.text((x, base), part, font=font, fill=colour, anchor="ls")
                        x += _length(font, part)
                continue
            if d is not None:
                d.text((x, base), text, font=font, fill=colour, anchor="ls")
            x += _length(font, text)
        if piece.cut:
            if d is not None:
                d.text((x, base), "…", font=font, fill=self.style.c["muted"], anchor="ls")
            x += font.getlength("…")
        return x - x0

    def _cursor(self, d, x, base, size):
        """Where the terminal's cursor is: a solid rounded bar in the accent colour. Returns its width."""
        w = max(3, size * 0.55)
        if d is not None:
            d.rounded_rectangle([x + 1, base - size * 0.8, x + w - 1, base + size * 0.12],
                                radius=max(1, size * 0.1), fill=self.style.c["accent"])
        return w

    def _pixels(self, img, piece, a, b, x, base, size, colour):
        """Draw cells a..b of a piece from the terminal's own pixels (the reader wasn't sure)."""
        scr = self.screen
        if scr is None or scr.grid is None:
            return 0
        row, c0, c1 = piece.row, piece.col + a, piece.col + b - 1
        gx0, gy0, _, gy1 = scr.grid.cell_box(row, c0)
        gx1 = scr.grid.cell_box(row, c1)[2]
        crop = scr.ink[max(0, gy0):gy1, max(0, gx0):gx1]
        if crop.size == 0:
            return 0
        cap = max(scr.cap_h, 1.0)
        k = (0.72 * size) / cap
        w = max(1, int(round(crop.shape[1] * k)))
        h = max(1, int(round(crop.shape[0] * k)))
        peak = max(int(crop.max()), 1)
        mask = Image.fromarray((crop.astype(np.float32) * (255.0 / peak)).clip(0, 255).astype(np.uint8), "L")
        mask = mask.resize((w, h), Image.LANCZOS)
        if img is not None:
            top = int(round(base - 0.72 * size - scr.cap_top * k))
            d = ImageDraw.Draw(img)
            pad = max(1, int(size * 0.12))
            d.rounded_rectangle([x - pad, base - 0.9 * size, x + w + pad, base + 0.25 * size],
                                radius=pad * 2, fill=self.style.tones["warning"]["bg"])
            img.paste(colour, (int(round(x)), top), mask)
        return w

    # ------------------------------------------------------------------ shapes
    def card(self, img, box, radius, fill, outline=None, width=1, shadow=False):
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        if shadow:
            pad = int(radius * 1.6) + 6
            img.paste((20, 20, 20), (x0 - pad, y0 - pad), _shadow(x1 - x0, y1 - y0, radius, pad))
        # drawn at double size and shrunk, so the corners are smooth
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            return
        outer = _rounded_mask(w, h, radius)
        if outline is not None:
            img.paste(outline, (x0, y0), outer)
            img.paste(fill, (x0, y0), _rounded_mask(w, h, radius, width))
        else:
            img.paste(fill, (x0, y0), outer)

    def keycap(self, img, key, x, base, size):
        """A little key cap (F2, Enter). Returns its width."""
        label = key.text.strip(":")
        label = {"ESC": "Esc", "ESCAPE": "Esc", "ENTER": "Enter", "RETURN": "Enter", "BACKSPACE": "Backspace",
                 "HOME": "Home", "END": "End", "TAB": "Tab", "DEL": "Del", "DELETE": "Delete", "INS": "Ins",
                 "INSERT": "Insert", "PGUP": "PgUp", "PGDN": "PgDn", "UP": "↑", "DOWN": "↓", "LEFT": "←",
                 "RIGHT": "→", "UP/DOWN": "↑ ↓", "SPACE": "Space"}.get(label.upper(), label)
        font = self.f(size * 0.82, bold=True)
        tw = font.getlength(label)
        padx = size * 0.45
        w = tw + 2 * padx
        if img is not None:
            c = self.style.c
            top, bot = base - size * 0.98, base + size * 0.36
            self.card(img, (x, top + 1, x + w, bot + 1), size * 0.3, c["line"])
            self.card(img, (x, top, x + w, bot), size * 0.3, c["chip"], outline=c["line"])
            ImageDraw.Draw(img).text((x + padx, base - size * 0.08), label, font=font, fill=c["text"], anchor="ls")
        return w

    def hints(self, img, hints, x, base, size, maxw=None):
        """Key caps with their labels in a row. Returns (width, height)."""
        c = self.style.c
        cx = x
        lines = 1
        gap = size * 1.3
        for key, label in hints:
            w = self.keycap(None, key, 0, 0, size)
            lw = self.measure(label, size * 0.95) if label else 0
            item = w + (size * 0.4 + lw if label else 0)
            if maxw is not None and cx > x and cx + item > x + maxw:
                cx = x
                base += size * 2.0
                lines += 1
            self.keycap(img, key, cx, base, size)
            if label:
                self.draw_piece(img, label, cx + w + size * 0.4, base, size * 0.95, c["text"])
            cx += item + gap
        return cx - gap - x, lines * size * 2.0

    # ------------------------------------------------------------------ the page
    def render(self, page, screen, width, height):
        self.screen = screen
        st = self.style
        if page is None or not page.readable:
            return self.fallback(screen, width, height)
        scale = st.scale
        for _ in range(6):
            img = Image.new("RGB", (width, height), st.c["bg"])
            used = self.page(img, page, width, height, scale)
            if used <= height or scale < 0.55:
                break
            scale *= max(0.7, min(0.94, height / used))
        return img

    def _host_menu(self, img, page, width, height, scale):
        """Use the width of a single-list terminal menu. The menu heading is
        the prominent line, with the host and date above it. Return zero for
        other pages, including popups, tables and hand-entered data."""
        if self.screen.font != "wIntegrate bitmap" or page.boxes or page.footer or page.status:
            return 0
        blocks = page.screen.blocks
        if (len(blocks) != 6 or [b.row for b in blocks[:3]] != [0, 1, 2] or
                [b.kind for b in blocks[:2]] != ["title", "subtitle"] or
                blocks[3].kind != "menu" or blocks[4].kind not in ("subtitle", "rule") or
                blocks[5].kind != "text" or len(blocks[5].data["parts"]) != 1):
            return 0
        labels = blocks[3].data["items"]
        if not all(it.get("code") for it in labels):
            return 0
        row = self.screen.cells[2]
        if sum(c.inverse for c in row) < 4:
            return 0
        heading = Piece(2, 0, [c.ch if c.ok else "\x00" for c in row]).strip()
        # Only remove symmetric framing. An unrecognised cell stays visible.
        if heading.text.startswith("-=") and heading.text.endswith("=-"):
            heading = heading.sub(2, len(heading.chars) - 2).strip()
        title = blocks[0].data["piece"]
        aside = blocks[0].data.get("aside", [])
        sub = blocks[1].data["piece"]
        status = blocks[4].data.get("piece")
        prompt = blocks[5].data["parts"][0]
        c, size = self.style.c, self.base
        pad = round(1.35 * size)
        avail = width - 2 * pad
        small = size * .79
        meta_w = [self.measure(p, small, mode="exact") for p in aside]
        if (self.measure(title, size * .9, bold=True, mode="exact") + sum(meta_w) +
                len(meta_w) * size > avail or self.measure(sub, small, mode="exact") > avail or
                self.measure(heading, size * 1.48, bold=True, mode="menu") > avail or
                self.measure(prompt, size, mode="menu") + 2 * size > avail or
                (status and self.measure(status, small, mode="exact") > avail) or
                max(self.measure(it["label"], size, bold=True, mode="menu") for it in labels)
                + size * 10 > avail):
            return height * 1.3 if scale >= .55 else 0
        self.draw_piece(img, title, pad, 1.98 * size, size * .9, c["text"], bold=True, mode="exact")
        x = width - pad - sum(meta_w) - max(0, len(meta_w) - 1) * size
        for p, mw in zip(aside, meta_w):
            self.draw_piece(img, p, x, 1.98 * size, small, c["muted"], mode="exact")
            x += mw + size
        self.draw_piece(img, sub, pad, size * 3.22, small, c["muted"], mode="exact")
        d = ImageDraw.Draw(img)
        d.line((pad, 4.06 * size, width - pad, 4.06 * size), fill=c["line"])
        self.draw_piece(img, heading, pad, size * 6.18, size * 1.48, c["text"], bold=True, mode="menu")
        y = size * 7.1
        y += self._menu_list(img, labels, pad, y, avail, full=True)
        if status:
            self.draw_piece(img, status, pad, y + size * 1.56, small, c["muted"], mode="exact")
            y += size * 1.9
        y += size * .85
        self.card(img, (pad, y, width - pad, y + size * 2.65), size * .5, c["head"])
        self.draw_piece(img, prompt, pad + size * .85, y + size * 1.68, size, c["text"], mode="menu")
        return y + size * 3.65

    def page(self, img, page, W, H, scale):
        st = self.style
        c = st.c
        base = max(11.0, min(26.0, H / 31.0)) * scale
        self.base = base
        used = self._host_menu(img, page, W, H, scale)
        if used:
            return used
        pad = base * 1.2
        y = pad * 0.9
        blocks = list(page.screen.blocks)
        d = ImageDraw.Draw(img)

        # header: the first title and subtitle
        title = next((b for b in blocks[:2] if b.kind == "title"), None)
        sub = next((b for b in blocks[:3] if b.kind == "subtitle"), None)
        if title:
            blocks.remove(title)
            size = base * 1.5
            tw = self.draw_piece(img, title.data["piece"], pad, y + size, size, c["text"], bold=True, mode="title")
            # the rest of the heading line (system, user, date, branch) small on the right
            aside = title.data.get("aside") or []
            if aside:
                small = base * 0.9
                gap = base * 1.4
                widths = [self.measure(p, small, mode="sentence") for p in aside]
                ax = W - pad - sum(widths) - gap * (len(aside) - 1)
                if ax > pad + tw + gap:
                    for p, pw in zip(aside, widths):
                        self.draw_piece(img, p, ax, y + size, small, c["muted"], mode="sentence")
                        ax += pw + gap
                else:  # not enough room beside it: on a line of their own under it
                    ax = pad
                    y += size * 1.35
                    for p, pw in zip(aside, widths):
                        self.draw_piece(img, p, ax, y + small * 0.2, small, c["muted"], mode="sentence")
                        ax += pw + gap
                    y -= size * 0.6
            y += size * 1.35
            if sub:
                blocks.remove(sub)
                self.draw_piece(img, sub.data["piece"], pad, y + base, base * 1.02, c["muted"], mode="title")
                y += base * 1.5
            y += base * 0.5
            d.line([(pad, y), (W - pad, y)], fill=c["line"], width=max(1, int(base / 12)))
            y += base * 0.9

        # footer: key hints and status along the bottom
        foot_h = 0
        if page.footer or page.status:
            foot_h = base * 2.6
            fy = H - foot_h
            d.rectangle([0, fy, W, H], fill=c["band"])
            d.line([(0, fy), (W, fy)], fill=c["line"], width=1)
            fb = fy + foot_h / 2 + base * 0.32
            sx = W - pad
            for s in page.status:
                w = self.measure(s, base * 0.9, mode="sentence")
                sx -= w
                self.draw_piece(img, s, sx, fb, base * 0.9, c["muted"])
                sx -= base
            if page.footer:
                self.hints(img, page.footer, pad, fb, base, maxw=sx - pad * 2)

        bottom = H - foot_h - base * 0.6
        prev_row = None
        for b in blocks:
            if prev_row is not None:
                gap = b.row - prev_row
                y += base * (0.55 + min(0.9, 0.45 * max(0, gap - 1)))
            y += self.block(img, b, pad, y, W - 2 * pad, page, top_level=True)
            prev_row = b.row_end
        need = y + (H - bottom)

        # pop-ups
        for i, box in enumerate(page.boxes):
            veil = Image.new("RGBA", (W, H), c["veil"] if i == 0 else c["veil"][:3] + (110,))
            img.paste(veil, (0, 0), veil)
            need = max(need, self.box(img, box, page, W, H, base))
        return need

    def box(self, img, box, page, W, H, base):
        c = self.style.c
        # width: about the box's own share of the screen, wider if its contents need it
        share = (box.right - box.left + 1) / max(1, page.cols)
        w = max(share * W * 1.02, base * 18)
        w = min(w, W - base * 2)
        pad = base * 1.2
        # measure
        h = self._box_content(None, box, page, 0, 0, w, base, pad)
        cx = (box.left + box.right + 1) / 2 / max(1, page.cols) * W
        top = box.top / max(1, page.rows) * H
        x0 = min(max(base, cx - w / 2), W - base - w)
        y0 = min(max(base, top), H - base - h)
        radius = base * 0.9
        level = None
        first = box.blocks[0] if box.blocks else None
        if first is not None and first.kind == "title":
            level = first.data.get("level")
        border = self.style.tones[level]["line"] if level else (c["accent"] if box.double else c["line"])
        self.card(img, (x0, y0, x0 + w, y0 + h), radius, c["card"], outline=border,
                  width=2 if box.double or level else 1, shadow=True)
        self._box_content(img, box, page, x0, y0, w, base, pad)
        return y0 + h

    def _box_content(self, img, box, page, x0, y0, w, base, pad):
        c = self.style.c
        y = y0 + pad * 0.9
        blocks = list(box.blocks)
        if blocks and blocks[0].kind == "title":
            t = blocks.pop(0)
            level = t.data.get("level")
            size = base * 1.22
            colour = self.style.tones[level]["text"] if level else c["text"]
            if img is not None:
                xx = x0 + pad
                if level:
                    r = size * 0.48
                    d = ImageDraw.Draw(img)
                    d.ellipse([xx, y + size * 0.55 - r, xx + 2 * r, y + size * 0.55 + r], fill=self.style.tones[level]["bar"])
                    d.text((xx + r, y + size * 0.55), "!", font=self.f(size * 0.8, True), fill=(255, 255, 255), anchor="mm")
                    xx += 2 * r + size * 0.45
                self.draw_piece(img, t.data["piece"], xx, y + size * 0.95, size, colour, bold=True, mode="title")
            y += size * 1.45
            if img is not None:
                ImageDraw.Draw(img).line([(x0, y), (x0 + w, y)], fill=c["line"], width=1)
            y += base * 0.8
        # key hints at the bottom of the card, in a band
        keys = [b for b in blocks if b.kind == "keys"]
        body = [b for b in blocks if b.kind != "keys"]
        prev = None
        self.in_box = True
        for b in body:
            if prev is not None:
                y += base * (0.45 + min(0.6, 0.3 * max(0, b.row - prev - 1)))
            y += self.block(img, b, x0 + pad, y, w - 2 * pad, page, top_level=False)
            prev = b.row_end
        self.in_box = False
        if keys:
            y += base * 0.9
            band = base * 2.5 * len(keys)
            if img is not None:
                d = ImageDraw.Draw(img)
                d.line([(x0, y), (x0 + w, y)], fill=c["line"], width=1)
                # band with rounded bottom corners: draw inside the card
                self.card(img, (x0 + 1, y + 1, x0 + w - 1, y + band), base * 0.85, c["band"])
                d.rectangle([x0 + 1, y + 1, x0 + w - 1, y + band / 2], fill=c["band"])
                kb = y + base * 1.55
                for b in keys:
                    self.hints(img, b.data["hints"], x0 + pad, kb, base, maxw=w - 2 * pad)
                    kb += base * 2.5
            y += band
            return y - y0
        return y - y0 + pad * 0.9

    # ------------------------------------------------------------------ blocks
    def block(self, img, b, x, y, w, page, top_level):
        fn = getattr(self, "blk_" + b.kind, None)
        if fn is None:
            return 0
        return fn(img, b, x, y, w, page)

    def blk_columns(self, img, b, x, y, w, page):
        """Two columns side by side, each laid out on its own."""
        gap = self.base * 1.5
        cw = (w - gap) / 2
        tallest = 0
        for k, blocks in enumerate(b.data["cols"]):
            cy, prev = 0, None
            for blk in blocks:
                if prev is not None:
                    cy += self.base * (0.45 + min(0.6, 0.3 * max(0, blk.row - prev - 1)))
                cy += self.block(img, blk, x + k * (cw + gap), y + cy, cw, page, top_level=False)
                prev = blk.row_end
            tallest = max(tallest, cy)
        return tallest

    def blk_title(self, img, b, x, y, w, page):
        size = self.base * 1.25
        level = b.data.get("level")
        colour = self.style.tones[level]["text"] if level else self.style.c["text"]
        aside = b.data.get("aside") or []
        if aside:
            # the rest of the heading line (user, date, branch...) small and muted on the right
            small = self.base * 0.85
            gap = small * 1.2
            widths = [self.measure(p, small, mode="sentence") for p in aside]
            ax = x + w - sum(widths) - gap * (len(aside) - 1)
            tw = self.measure(b.data["piece"], size, bold=True, mode="title")
            if ax < x + tw + gap:
                ax = None  # no room: leave them out rather than overlap the heading
            if img is not None and ax is not None:
                for p, pw in zip(aside, widths):
                    self.draw_piece(img, p, ax, y + size, small, self.style.c["muted"], mode="sentence")
                    ax += pw + gap
        if img is not None:
            self.draw_piece(img, b.data["piece"], x, y + size, size, colour, bold=True, mode="title")
        return size * 1.3

    def blk_subtitle(self, img, b, x, y, w, page):
        size = self.base
        if img is not None:
            self.draw_piece(img, b.data["piece"], x, y + size, size, self.style.c["muted"], mode="title")
        return size * 1.35

    def blk_rule(self, img, b, x, y, w, page):
        if img is not None:
            ImageDraw.Draw(img).line([(x, y + self.base * 0.4), (x + w, y + self.base * 0.4)], fill=self.style.c["line"])
        return self.base * 0.8

    def blk_status(self, img, b, x, y, w, page):
        return self.blk_subtitle(img, b, x, y, w, page)

    def blk_text(self, img, b, x, y, w, page):
        size = self.base
        parts = b.data["parts"]
        if not parts:
            return 0
        c = self.style.c
        cols = max(1, page.cols)
        first = parts[0].col
        cx = x
        if img is not None:
            if b.data.get("prefix"):
                cx += self.draw_piece(img, Piece(parts[0].row, parts[0].col, list(b.data["prefix"] + " ")),
                                      cx, y + size, size, c["muted"], mode="exact")
            for i, p in enumerate(parts):
                # keep wide gaps roughly where they were across the screen
                want = x + (p.col - first) / cols * w * 1.0
                if i:
                    cx = max(cx + size * 1.2, want)
                mono = _is_code_value(p.text)
                ww = self.draw_piece(img, p, cx, y + size, size, self.tone_colour(p.tone, c["text"]), mono=mono,
                                     mode="exact" if mono else "sentence")
                cx += ww
        return size * 1.45

    def blk_keys(self, img, b, x, y, w, page):
        size = self.base * 0.95
        if img is None:
            _, h = self.hints(None, b.data["hints"], x, y + size * 1.25, size, maxw=w)
            return h
        _, h = self.hints(img, b.data["hints"], x, y + size * 1.25, size, maxw=w)
        return h

    def blk_alert(self, img, b, x, y, w, page):
        size = self.base
        level = b.data["level"]
        t = self.style.tones[level]
        parts = b.data["parts"]
        # width of the text
        sep = "   ·   "
        f = self.f(size, bold=False)
        tw = sum(self.measure(p, size, bold=(i == 0)) for i, p in enumerate(parts)) + f.getlength(sep) * (len(parts) - 1)
        icon = size * 1.05
        bw = min(w, tw + icon + size * 2.6)
        h = size * 2.4
        if img is not None:
            self.card(img, (x, y, x + bw, y + h), size * 0.55, t["bg"], outline=t["line"])
            ImageDraw.Draw(img).rounded_rectangle([x + 1, y + 1, x + size * 0.32, y + h - 1], radius=size * 0.2, fill=t["bar"])
            cx = x + size * 0.85
            r = icon / 2
            cy = y + h / 2
            d = ImageDraw.Draw(img)
            d.ellipse([cx, cy - r, cx + 2 * r, cy + r], fill=t["bar"])
            d.text((cx + r, cy + size * 0.02), "!", font=self.f(size * 0.82, True), fill=(255, 255, 255), anchor="mm")
            cx += icon + size * 0.6
            base = y + h / 2 + size * 0.36
            for i, p in enumerate(parts):
                if i:
                    d.text((cx, base), sep, font=f, fill=t["text"], anchor="ls")
                    cx += f.getlength(sep)
                cx += self.draw_piece(img, p, cx, base, size, t["text"], bold=(i == 0))
        return h

    def blk_menu(self, img, b, x, y, w, page):
        items = b.data["items"]
        if len(items) > 6 or any(it.get("code") for it in items) or \
                any(not isinstance(it["key"], str) or len(it["key"]) > 2 for it in items):
            return self._menu_list(img, items, x, y, w)
        size = self.base * 1.05
        c = self.style.c
        row_h = size * 2.25
        width = min(w, max(self.measure(it["label"], size, mode="menu") for it in items) + size * 6)
        width = max(width, min(w, size * 18))
        for i, it in enumerate(items):
            top = y + i * row_h
            if img is not None:
                fill = c["select"] if it.get("selected") else c["card"]
                self.card(img, (x, top, x + width, top + row_h - size * 0.35), size * 0.5, fill, outline=c["line"])
                r = size * 0.78
                cy = top + (row_h - size * 0.35) / 2
                d = ImageDraw.Draw(img)
                d.ellipse([x + size * 0.6, cy - r, x + size * 0.6 + 2 * r, cy + r], fill=c["accent_soft"])
                d.text((x + size * 0.6 + r, cy), it["key"], font=self.f(size * 0.85, True), fill=c["accent"], anchor="mm")
                self.draw_piece(img, it["label"], x + size * 0.6 + 2 * r + size * 0.7, cy + size * 0.36, size, c["text"], mode="menu")
        return len(items) * row_h - size * 0.35

    def _menu_list(self, img, items, x, y, w, full=False):
        """A long menu as one tidy list: every option the same, number, words, and its short code
        (the letters typed to jump to it) in a small tag on the right."""
        size = self.base
        c = self.style.c
        row_h = size * ((2.12 if len(items) > 10 else 2.55) if full else 1.75)
        keyw = max(self.f(size * 0.8, True).getlength(it["key"]) if isinstance(it["key"], str)
                   else self.measure(it["key"], size * 0.8, bold=True) for it in items)
        badge = max(size * 1.55, keyw + size * 0.8)
        codes = [it.get("code") for it in items]
        code_w = max([self.measure(p, size * 0.78, mono=True, mode="exact") for p in codes if p] or [0])
        label_w = max(self.measure(it["label"], size, bold=True, mode="menu") for it in items)
        pad = size * 0.8
        width = min(w, pad + badge + size * 0.7 + label_w + (size * 1.5 + code_w + size * 0.9 if code_w else 0) + pad)
        width = w if full else max(width, min(w, size * 20))
        h = row_h * len(items) + size * 0.5
        if img is not None:
            self.card(img, (x, y, x + width, y + h), size * 0.6, c["card"], outline=c["line"])
            d = ImageDraw.Draw(img)
            for i, it in enumerate(items):
                top = y + size * 0.25 + i * row_h
                cy = top + row_h / 2
                if it.get("selected"):
                    self.card(img, (x + size * 0.3, top + 1, x + width - size * 0.3, top + row_h - 1),
                              size * 0.4, c["select"])
                elif i:
                    d.line([(x + pad, top), (x + width - pad, top)], fill=c["line"])
                bx = x + pad
                d.rounded_rectangle([bx, cy - badge * 0.42, bx + badge, cy + badge * 0.42], radius=badge * 0.3,
                                    fill=c["accent_soft"])
                key = it["key"]
                if isinstance(key, str):
                    d.text((bx + badge / 2, cy), key, font=self.f(size * 0.8, True), fill=c["accent"], anchor="mm")
                else:
                    kw = self.measure(key, size * 0.8, bold=True)
                    self.draw_piece(img, key, bx + (badge - kw) / 2, cy + size * 0.28, size * 0.8, c["accent"], bold=True)
                tone = self.tone_colour(it["label"].tone, c["text"])
                if full and it["label"].tone == "dim":
                    tone = tuple(round((a + b) / 2) for a, b in zip(c["text"], c["muted"]))
                self.draw_piece(img, it["label"], bx + badge + size * 0.7, cy + size * 0.36, size, tone, bold=True, mode="menu")
                code = it.get("code")
                if code is not None:
                    tw = self.measure(code, size * 0.78, mono=True, mode="exact")
                    tx = x + width - pad - tw - size * 0.45
                    self.card(img, (tx - size * 0.45, cy - size * 0.62, tx + tw + size * 0.45, cy + size * 0.62),
                              size * 0.3, c["chip"], outline=c["line"])
                    self.draw_piece(img, code, tx, cy + size * 0.3, size * 0.78, c["muted"], mono=True, mode="exact")
        return h

    def blk_fields(self, img, b, x, y, w, page):
        rows = b.data["rows"]
        c = self.style.c
        size = self.base
        # totals: label / money pairs sitting on the right-hand side of the screen
        firsts = [row[0][0].col for row in rows]
        money = all(len(row) == 1 and re.search(r"[£$€]?\d", row[0][1].text) for row in rows)
        if money and min(firsts) >= page.cols * 0.45 and len(rows) >= 2:
            return self._totals(img, rows, x, y, w)
        ncols = max(len(r) for r in rows)
        colw = w / ncols if ncols > 1 else w
        labw = []
        for k in range(ncols):
            ws = [self.measure(row[k][0], size * 0.88, bold=False) for row in rows if len(row) > k]
            labw.append(max(ws) if ws else 0)
        row_h = size * 1.9
        h = row_h * len(rows) + size * 0.6
        panel_w = min(w, sum(min(colw, labw[k] + size * 2.2 + max(
            [self.measure(row[k][1], size, bold=True) for row in rows if len(row) > k] or [0]) + size * 2)
            for k in range(ncols)))
        if ncols > 1 or getattr(self, "in_box", False):
            panel_w = w
        if img is not None:
            self.card(img, (x, y, x + panel_w, y + h), size * 0.6, c["card"], outline=c["line"])
            d = ImageDraw.Draw(img)
            for i, row in enumerate(rows):
                base = y + size * 0.3 + i * row_h + row_h / 2 + size * 0.34
                if i:
                    ly = y + size * 0.3 + i * row_h
                    d.line([(x + size * 0.8, ly), (x + panel_w - size * 0.8, ly)], fill=c["zebra"] if False else c["line"])
                for k, (label, value) in enumerate(row):
                    lx = x + size * 1.0 + k * colw
                    self.draw_piece(img, label, lx, base, size * 0.88, c["muted"], mode="sentence")
                    vx = lx + labw[k] + size * 1.4
                    code = _is_code_value(value.text)
                    mode = "exact" if code else ("name" if casing.wants_name_case(label.text) else "sentence")
                    self.draw_piece(img, value, vx, base, size, self.tone_colour(value.tone, c["text"]),
                                    bold=True, mono=code, mode=mode)
        return h

    def _totals(self, img, rows, x, y, w):
        c = self.style.c
        size = self.base
        row_h = size * 1.8
        n = len(rows)
        last_big = bool(re.search(r"TOTAL", rows[-1][0][0].text.upper())) and n > 1
        width = min(w, size * 22)
        x0 = x + w - width
        h = row_h * n + (size * 0.5 if last_big else 0)
        if img is not None:
            d = ImageDraw.Draw(img)
            for i, row in enumerate(rows):
                label, value = row[0]
                big = last_big and i == n - 1
                top = y + i * row_h + (size * 0.5 if big else 0)
                if big:
                    d.line([(x0, top - size * 0.2), (x0 + width, top - size * 0.2)], fill=c["text"], width=max(1, int(size / 10)))
                base = top + row_h / 2 + size * 0.36
                sz = size * (1.15 if big else 1.0)
                self.draw_piece(img, label, x0, base, sz * (0.95 if big else 0.9), c["text"] if big else c["muted"],
                                bold=big, mode="sentence")
                vw = self.measure(value, sz, bold=True, mode="exact")
                self.draw_piece(img, value, x0 + width - vw, base, sz, c["text"], bold=True, mode="exact")
        return h

    def blk_table(self, img, b, x, y, w, page):
        t = b.data
        c = self.style.c
        size = self.base * 0.95
        header, rows, kinds = t["header"], t["rows"], t["kinds"]
        ncol = len(header)
        for attempt in range(6):
            hsize = size * 0.8
            padx = size * 0.75
            widths = []
            for ci in range(ncol):
                ws = [self.measure(header[ci], hsize, bold=True, mode="sentence") if header[ci] else 0]
                for row in rows:
                    p = row["cells"][ci] if ci < len(row["cells"]) else None
                    if p is not None:
                        mono = kinds[ci] == "code"
                        ws.append(self.measure(p, size, mono=mono, mode="sentence" if kinds[ci] == "words" else "exact"))
                widths.append(max(ws) + 2 * padx)
            if sum(widths) <= w or size < self.base * 0.6:
                break
            size *= max(0.8, w / sum(widths))
        total = sum(widths)
        if total < w:
            # spare room goes to the description column, the rest is spread
            spare = w - total
            words = [i for i, k in enumerate(kinds) if k == "words"]
            if words:
                widths[words[0]] += spare * 0.6
                spare *= 0.4
            widths = [wd + spare / ncol for wd in widths]
        head_h = size * 2.0
        row_h = size * 1.95
        h = head_h + row_h * len(rows)
        if img is None:
            return h
        tw = sum(widths)
        self.card(img, (x, y, x + tw, y + h), size * 0.6, c["card"], outline=c["line"])
        d = ImageDraw.Draw(img)
        # header band with rounded top corners
        self.card(img, (x + 1, y + 1, x + tw - 1, y + head_h), size * 0.55, c["head"])
        d.rectangle([x + 1, y + head_h / 2, x + tw - 1, y + head_h], fill=c["head"])
        d.line([(x + 1, y + head_h), (x + tw - 1, y + head_h)], fill=c["line"])
        cx = x
        for ci in range(ncol):
            if header[ci]:
                hw = self.measure(header[ci], hsize, bold=True)
                hx = cx + widths[ci] - padx - hw if kinds[ci] == "number" else cx + padx
                self.draw_piece(img, header[ci], hx, y + head_h / 2 + hsize * 0.36, hsize, c["muted"], bold=True)
            cx += widths[ci]
        for ri, row in enumerate(rows):
            top = y + head_h + ri * row_h
            tone = row["tone"]
            fill = None
            if row.get("selected"):
                fill = c["select"]
            elif tone in ("red", "amber"):
                fill = self.style.tones["danger"]["bg"]
            elif tone == "yellow":
                fill = self.style.tones["warning"]["bg"]
            elif ri % 2 == 1:
                fill = c["zebra"]
            bottom = top + row_h
            if fill is not None:
                if ri == len(rows) - 1:
                    self.card(img, (x + 1, top, x + tw - 1, bottom - 1), size * 0.55, fill)
                    d.rectangle([x + 1, top, x + tw - 1, top + row_h / 2], fill=fill)
                else:
                    d.rectangle([x + 1, top, x + tw - 1, bottom], fill=fill)
            if row.get("selected"):
                d.rectangle([x + 1, top, x + size * 0.28, bottom], fill=c["accent"])
            if ri:
                d.line([(x + 1, top), (x + tw - 1, top)], fill=c["line"])
            base = top + row_h / 2 + size * 0.36
            cx = x
            for ci in range(ncol):
                p = row["cells"][ci] if ci < len(row["cells"]) else None
                if p is not None:
                    kind = kinds[ci]
                    mono = kind == "code"
                    mode = "sentence" if kind == "words" else "exact"
                    colour = self.tone_colour(p.tone if p.tone != "normal" else tone, c["text"])
                    if kind == "number":
                        pw = self.measure(p, size, mode=mode)
                        self.draw_piece(img, p, cx + widths[ci] - padx - pw, base, size, colour, mode=mode)
                    else:
                        self.draw_piece(img, p, cx + padx, base, size, colour, mono=mono, mode=mode,
                                        bold=(ci == 0 and mono))
                cx += widths[ci]
        return h

    # ------------------------------------------------------------------ when the screen can't be read
    def fallback(self, screen, W, H):
        """The terminal's own picture, turned dark-on-light, with a note at the top."""
        c = self.style.c
        bg = np.array(c["bg"], dtype=np.float32)
        ink_col = np.array(c["text"], dtype=np.float32)
        img = Image.new("RGB", (W, H), c["bg"])
        if screen is not None and screen.ink is not None and screen.ink.size:
            ink = screen.ink.astype(np.float32)
            peak = max(float(np.percentile(ink[ink > 40], 95)) if (ink > 40).any() else 255.0, 60.0)
            a = np.clip(ink / peak, 0, 1)[..., None]
            out = bg * (1 - a) + ink_col * a
            pic = Image.fromarray(out.astype(np.uint8), "RGB")
            img.paste(pic.crop((0, 0, min(W, pic.width), min(H, pic.height))), (0, 0))
        size = max(11, min(18, H / 40))
        t = self.style.tones["info"]
        f = self.f(size, True)
        msg = "ClearTerm can't read this screen yet, so it is shown as it is (in clearer colours)."
        tw = f.getlength(msg)
        self.card(img, (size, size * 0.6, size * 3 + tw, size * 2.6), size * 0.5, t["bg"], outline=t["line"])
        ImageDraw.Draw(img).text((size * 2, size * 1.6), msg, font=f, fill=t["text"], anchor="lm")
        return img

    def loading(self, W, H, text, frac=None, base=None):
        """A small card saying what ClearTerm is working on, with a bar, over `base` (the last
        picture shown) or over nothing (an RGBA picture, clear everywhere but the card)."""
        c = self.style.c
        img = base.convert("RGBA") if base is not None else Image.new("RGBA", (W, H), (0, 0, 0, 0))
        size = max(11, min(17, H / 36))
        big, small = self.f(size * 1.05, True), self.f(size * 0.95)
        title = "ClearTerm is getting ready"
        w = int(min(W - 2 * size, size * 28))   # the same width whatever it says, so it doesn't jump about
        h = int(size * 5.2)
        if w < size * 8 or h > H:
            return img
        x0, y0 = (W - w) // 2, int(min(H * 0.18, max(size, (H - h) / 2)))
        layer = Image.new("RGB", (W, H), c["card"])
        mask = Image.new("L", (W, H), 0)
        # the card's shape goes in the mask; its contents are drawn on the layer
        self.card(mask, (x0, y0, x0 + w, y0 + h), size * 0.7, 255, shadow=False)
        self.card(layer, (x0, y0, x0 + w, y0 + h), size * 0.7, c["card"], outline=c["line"], width=1)
        d = ImageDraw.Draw(layer)
        pad = size * 1.2
        d.text((x0 + pad, y0 + size * 1.35), title, font=big, fill=c["text"], anchor="lm")
        line = text
        while line and small.getlength(line) > w - 2 * pad:
            line = line[:-2] + "\u2026" if len(line) > 2 else ""
        d.text((x0 + pad, y0 + size * 2.75), line, font=small, fill=c["muted"], anchor="lm")
        bx0, bx1, by = x0 + pad, x0 + w - pad, y0 + size * 4.0
        bh = max(4, size * 0.45)
        d.rounded_rectangle([bx0, by, bx1, by + bh], radius=bh / 2, fill=c["line"])
        if frac is None:
            # no idea how far: a short moving piece
            import time as _t
            t = (_t.perf_counter() * 0.6) % 1.0
            a = bx0 + (bx1 - bx0) * max(0.0, t * 1.25 - 0.25)
            b = bx0 + (bx1 - bx0) * min(1.0, t * 1.25)
        else:
            a, b = bx0, bx0 + (bx1 - bx0) * max(0.03, min(1.0, frac))
        if b - a >= bh:
            d.rounded_rectangle([a, by, b, by + bh], radius=bh / 2, fill=c["accent"])
        img.paste(layer, (0, 0), mask)
        return img


def premultiply(img):
    """RGBA picture -> premultiplied BGRA bytes, as Windows wants for a see-through window."""
    a = np.asarray(img.convert("RGBA"), dtype=np.uint16)
    out = np.empty(a.shape, dtype=np.uint8)
    alpha = a[..., 3]
    for i, j in ((0, 2), (1, 1), (2, 0)):
        out[..., i] = (a[..., j] * alpha + 127) // 255
    out[..., 3] = alpha
    return out.tobytes()


def _is_code_value(text):
    """A single token mixing letters and digits (DR-0110, SO-000146): shown in the code font."""
    t = text.strip()
    if " " in t or not t:
        return False
    return any(ch.isdigit() for ch in t) and any(ch.isalpha() for ch in t)
