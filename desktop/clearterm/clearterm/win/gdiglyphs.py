"""Characters drawn by Windows itself (GDI), exactly as a GDI terminal draws them."""
import numpy as np

from . import api
from ..glyphs import text_span
from .dib import Dib

# Fonts a Windows terminal is likely to use. Only the ones installed are offered.
# (MS Gothic and SimSun were tried too: no terminal here uses them, and their capitals passed for
# Cascadia's and Lucida's, and every extra face makes choosing a font slower.)
FACES = ["Consolas", "Lucida Console", "Courier New", "Cascadia Mono", "Terminal", "Fixedsys",
         "Lucida Sans Typewriter", "Courier"]
QUALITY = {False: 3, True: 4, "cleartype": 5}  # non-antialiased, antialiased, ClearType


def gdi_font_names():
    out = []
    dib = Dib(8, 8)
    try:
        for face in FACES:
            f = api.CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 3, 49, face)
            if not f:
                continue
            old = api.SelectObject(dib.dc, f)
            buf = __import__("ctypes").create_unicode_buffer(64)
            api.GetTextFaceW(dib.dc, 64, buf)
            api.SelectObject(dib.dc, old)
            api.DeleteObject(f)
            if buf.value.lower() == face.lower() and face not in out:
                out.append(face)
    finally:
        dib.close()
    return out


class GdiGlyphs:
    modes = (False, True, "cleartype")

    def __init__(self, face, weight=400):
        self.face = face
        self.weight = weight
        self._fonts = {}
        self._dibs = {}
        self._caps = {}
        self._spans = {}
        # The screen's text and background colours. Smoothed and ClearType letters depend on
        # them (ClearType's coloured edges most of all: green text only lights the green
        # stripe of each pixel), so they are drawn in the screen's own colours when known.
        self.colours = None

    def _font(self, size, smooth):
        key = (size, smooth)
        f = self._fonts.get(key)
        if f is None:
            f = self._fonts[key] = api.CreateFontW(-size, 0, 0, 0, self.weight, 0, 0, 0, 1, 0, 0, QUALITY[smooth], 49,
                                                           self.face)
        return f

    def _dib(self, w, h):
        d = self._dibs.get((w, h))
        if d is None:
            if len(self._dibs) > 8:
                for v in self._dibs.values():
                    v.close()
                self._dibs.clear()
            d = self._dibs[(w, h)] = Dib(w, h)
        return d

    def set_colours(self, fg, bg):
        """Draw from now on in these colours (None for white on black). True if that changed."""
        c = None if fg is None else (tuple(int(v) for v in fg), tuple(int(v) for v in bg))
        if c == self.colours or (c and self.colours and
                                 max(abs(a - b) for x, y in zip(c, self.colours) for a, b in zip(x, y)) <= 24):
            return False   # the same colours, give or take a little smoothing
        self.colours = c
        self._caps.clear()
        self._spans.clear()
        return True

    def draw_at(self, ch, size, smooth, width, height, x, y):
        dib = self._dib(width, height)
        colours = self.colours if smooth and self.colours else None
        if colours:
            fg, bg = colours
            dib.array[:, :, 0], dib.array[:, :, 1], dib.array[:, :, 2] = bg[2], bg[1], bg[0]
            dib.array[:, :, 3] = 0
            colour = fg[0] | (fg[1] << 8) | (fg[2] << 16)
        else:
            dib.clear(0)
            colour = 0x00FFFFFF
        old = api.SelectObject(dib.dc, self._font(size, smooth))
        api.SetBkMode(dib.dc, 1)
        api.SetTextColor(dib.dc, colour)
        api.TextOutW(dib.dc, x, y, ch, len(ch))
        api.SelectObject(dib.dc, old)
        api.GdiFlush()
        if not colours:
            return dib.array[:, :, :3].max(axis=2).copy()
        # the same measure as the screen's ink (grid.ink_of), scaled so solid text is 255
        bgr = np.array([bg[2], bg[1], bg[0]], dtype=np.int16)
        ink = np.abs(dib.array[:, :, :3].astype(np.int16) - bgr).max(axis=2)
        full = max(1, int(np.abs(np.array(fg, dtype=np.int16) - np.array(bg, dtype=np.int16)).max()))
        return np.clip(ink * (255.0 / full), 0, 255).astype(np.uint8)

    def draw(self, ch, size, smooth):
        return self.draw_at(ch, size, smooth, size * 3, size * 3, size, size)

    def cap_height(self, size, smooth=True):
        key = (size, smooth)
        if key not in self._caps:
            a = self.draw("H", size, smooth)
            ys = np.nonzero(a.max(axis=1) > 100)[0]
            self._caps[key] = int(ys[-1] - ys[0] + 1) if ys.size else 0
        return self._caps[key]

    def span(self, size, smooth=True):
        key = (size, smooth)
        if key not in self._spans:
            self._spans[key] = text_span(self, size, smooth)
        return self._spans[key]
