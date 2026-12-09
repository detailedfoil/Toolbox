"""A 32-bit bitmap in memory that GDI can draw on and numpy can read."""
import ctypes

import numpy as np

from . import api


class Dib:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.dc = api.CreateCompatibleDC(None)
        bmi = api.BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(api.BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        self.bits = ctypes.c_void_p()
        self.bmp = api.CreateDIBSection(self.dc, ctypes.byref(bmi), 0, ctypes.byref(self.bits), None, 0)
        if not self.bmp:
            api.DeleteDC(self.dc)
            raise OSError("CreateDIBSection failed")
        self.old = api.SelectObject(self.dc, self.bmp)
        buf = (ctypes.c_ubyte * (w * h * 4)).from_address(self.bits.value)
        self.array = np.ctypeslib.as_array(buf).reshape(h, w, 4)  # B, G, R, A

    def clear(self, value=0):
        self.array[:] = value

    def rgb(self):
        api.GdiFlush()
        return self.array[:, :, 2::-1].copy()

    def close(self):
        if self.dc:
            api.SelectObject(self.dc, self.old)
            api.DeleteObject(self.bmp)
            api.DeleteDC(self.dc)
            self.dc = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
