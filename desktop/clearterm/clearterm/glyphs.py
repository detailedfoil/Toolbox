"""Pictures of every character in the fonts a terminal is likely to use, for the reader to compare with.

On Windows the pictures are drawn by Windows itself (GDI), the same way the terminal draws them, so
they match pixel for pixel when the font is right. Pillow is used everywhere else (and for the tests).
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
PUNCT = "-/.,:;()[]&%+*#'\"?!=<>_@£$€°×½¼¾″éÉèÈàçÇ−–→←↑↓·|\\{}~^`¦¬§±"
BOXES = "│─┌┐└┘├┤┬┴┼║═╔╗╚╝╠╣╦╩╬╒╕╘╛╓╖╙╜"
BLOCKS = "█░▒▓▀▄■"
ALPHABET = UPPER + DIGITS + PUNCT + BOXES + BLOCKS + LOWER

# Characters that look alike and mean the same, so a close call between them is not a worry.
SAME = [set("-−–"), set("─–—"), set("═="), set("|│"), set("'’"), set("\"″")]


# The terminal's block cursor, found by the reader (ocr._cursor) and drawn by the page as a marker.
# It hides whatever is under it, so it matches any character when checking a reading.
CURSOR = "▮"


def same_meaning(a, b):
    if a == b or a == CURSOR or b == CURSOR:
        return True
    return any(a in g and b in g for g in SAME)


# Font files to try, by the name a terminal would use, then stand-ins found on Linux.
WINDOWS_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
CANDIDATES = {
    "Consolas": ["consola.ttf"],
    "Lucida Console": ["lucon.ttf"],
    "Courier New": ["cour.ttf"],
    "Cascadia Mono": ["CascadiaMono.ttf"],
    "DejaVu Sans Mono": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
    "Liberation Mono": ["/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"],
}


# Bold, for a terminal set to a bold font: only tried when no ordinary font fits (slower to choose).
BOLD_CANDIDATES = {
    "Consolas Bold": ["consolab.ttf"],
    "Courier New Bold": ["courbd.ttf"],
    "DejaVu Sans Mono Bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"],
    "Liberation Mono Bold": ["/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"],
}


def font_files(bold=False):
    """{name: path} for every candidate font found on this computer."""
    found = {}
    for name, files in (BOLD_CANDIDATES if bold else CANDIDATES).items():
        for f in files:
            path = f if os.path.isabs(f) else os.path.join(WINDOWS_FONTS, f)
            if os.path.exists(path):
                found[name] = path
                break
    return found


class PillowGlyphs:
    """Draws characters with Pillow from a TrueType file."""

    def __init__(self, path):
        self.path = path
        self._fonts = {}

    def font(self, size):
        f = self._fonts.get(size)
        if f is None:
            f = self._fonts[size] = ImageFont.truetype(self.path, size)
        return f

    def draw(self, ch, size, smooth):
        """An ink picture (0-255, uint8) of one character, with some room round it."""
        return self.draw_at(ch, size, smooth, size * 3, size * 3, size, size)

    def draw_at(self, ch, size, smooth, width, height, x, y):
        """The character drawn the way a terminal draws it: its cell's top left corner at (x, y)."""
        f = self.font(size)
        img = Image.new("L", (width, height), 0)
        d = ImageDraw.Draw(img)
        d.fontmode = "L" if smooth else "1"
        d.text((x, y), ch, font=f, fill=255)
        return np.asarray(img)

    def cap_height(self, size, smooth=True):
        key = ("cap", size, smooth)
        if key not in self._fonts:
            a = self.draw("H", size, smooth)
            ys = np.nonzero(a.max(axis=1) > 100)[0]
            self._fonts[key] = int(ys[-1] - ys[0] + 1) if ys.size else 0
        return self._fonts[key]

    def span(self, size, smooth=True):
        key = ("span", size, smooth)
        if key not in self._fonts:
            self._fonts[key] = text_span(self, size, smooth)
        return self._fonts[key]


def text_span(source, size, smooth):
    """Pixels from the top of a capital to the bottom of the deepest tail (g, j, p, q, y): every
    terminal row is at least this tall, or its letters would run into the next row."""
    top, bottom = None, None
    for ch in "Hgjpqy":
        a = source.draw(ch, size, smooth)
        ys = np.nonzero(a.max(axis=1) > 100)[0]
        if ys.size:
            top = ys[0] if top is None else min(top, ys[0])
            bottom = ys[-1] if bottom is None else max(bottom, ys[-1])
    return int(bottom - top + 1) if top is not None else 0


def glyph_sources(bold=False):
    """[(name, source)] for every font available here, Windows GDI first where it works."""
    out = []
    if sys.platform == "win32" and not os.environ.get("CLEARTERM_PILLOW"):
        try:
            from .win.gdiglyphs import GdiGlyphs, gdi_font_names
            for name in gdi_font_names():
                if bold and name in ("Terminal", "Fixedsys", "Courier"):
                    continue   # old screen fonts: Windows only fattens them
                out.append((name + " Bold", GdiGlyphs(name, 700)) if bold else (name, GdiGlyphs(name)))
        except Exception:  # pragma: no cover - only on Windows
            pass
    if not out:
        for name, path in font_files(bold).items():
            out.append((name, PillowGlyphs(path)))
    return out
