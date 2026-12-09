"""Characters drawn by Windows itself (GDI), exactly as a GDI terminal draws them."""
import numpy as np

from . import api
from ..glyphs import text_span
from .dib import Dib

# Fonts a Windows terminal is likely to use. Only the ones installed are offered.
FACES = ["Consolas", "Lucida Console", "Courier New", "Cascadia Mono", "Terminal", "Fixedsys",
         "Lucida Sans Typewriter", "MS Gothic", "SimSun", "Courier"]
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

    def __init__(self, face):
        self.face = face
        self._fonts = {}
        self._dibs = {}
        self._caps = {}
        self._spans = {}

    def _font(self, size, smooth):
        key = (size, smooth)
        f = self._fonts.get(key)
        if f is None:
            f = self._fonts[key] = api.CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, QUALITY[smooth], 49, self.face)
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

    def draw_at(self, ch, size, smooth, width, height, x, y):
        dib = self._dib(width, height)
        dib.clear(0)
        old = api.SelectObject(dib.dc, self._font(size, smooth))
        api.SetBkMode(dib.dc, 1)
        api.SetTextColor(dib.dc, 0x00FFFFFF)
        api.TextOutW(dib.dc, x, y, ch, len(ch))
        api.SelectObject(dib.dc, old)
        api.GdiFlush()
        return dib.array[:, :, :3].max(axis=2).copy()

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
