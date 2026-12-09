"""Copies what a window shows into numpy, without ever picking up the overlay.

PrintWindow asks the window to draw itself into our own bitmap, so whatever sits on top of it
(the overlay included) is never in the picture. Some programs draw nothing that way; then the screen
itself is copied, with the overlay told to keep out of screen copies (Windows 10 2004 and later).
"""
import numpy as np

from . import api
from .dib import Dib

PW_CLIENTONLY, PW_RENDERFULLCONTENT = 1, 2
SRCCOPY, CAPTUREBLT = 0x00CC0020, 0x40000000


class Capturer:
    def __init__(self, on_screen_mode=None):
        self.on_screen_mode = on_screen_mode
        self.dib = None
        self.mode = "window"   # or "screen" once a window has drawn nothing for us

    def _dib(self, w, h):
        if self.dib is None or self.dib.w != w or self.dib.h != h:
            if self.dib is not None:
                self.dib.close()
            self.dib = Dib(w, h)
        return self.dib

    def grab(self, hwnd):
        """(rgb array, (x, y, w, h)) of the window's inside area, or (None, rect)."""
        rect = api.client_rect_on_screen(hwnd)
        if not rect or rect[2] < 16 or rect[3] < 16 or rect[2] * rect[3] > 33_000_000:
            return None, rect
        x, y, w, h = rect
        dib = self._dib(w, h)
        if self.mode == "window":
            dib.clear(0)
            ok = api.PrintWindow(hwnd, dib.dc, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
            img = dib.rgb() if ok else None
            if img is not None and not _blank(img):
                return img, rect
            self.mode = "screen"
            if self.on_screen_mode:
                self.on_screen_mode()
                return None, rect  # give the overlay a moment to drop out of screen copies
        sdc = api.GetDC(None)
        try:
            api.BitBlt(dib.dc, 0, 0, w, h, sdc, x, y, SRCCOPY | CAPTUREBLT)
        finally:
            api.ReleaseDC(None, sdc)
        return dib.rgb(), rect


def _blank(img):
    small = img[::7, ::7]
    return int(small.max()) - int(small.min()) < 8
