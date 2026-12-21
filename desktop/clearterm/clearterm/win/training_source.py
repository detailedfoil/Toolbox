"""Foreground-only navigation and PrintWindow capture for training."""
import ctypes
from ctypes import wintypes as W

from PIL import Image

from . import api
from .capture import PW_CLIENTONLY, PW_RENDERFULLCONTENT, _blank
from .dib import Dib
from ..recorder import allowed

# Only these navigation controls can ever become markers. No character keys,
# clipboard, mouse history, key hooks, translation or background input.
_CONTROLS = ((13, "Enter"), (9, "Tab"), (27, "Esc"), (37, "Left"), (38, "Up"),
             (39, "Right"), (40, "Down"), (36, "Home"), (35, "End"),
             (33, "Page Up"), (34, "Page Down")) + tuple((111+i, "F%d" % i) for i in range(1, 13))
_down = api._f(api.user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
_class = api._f(api.user32, "GetClassNameW", ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
_style = api._f(api.user32, "GetWindowLongW", W.LONG, W.HWND, ctypes.c_int)


class GuiInfo(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("flags", W.DWORD), ("active", W.HWND), ("focus", W.HWND),
                ("capture", W.HWND), ("owner", W.HWND), ("move", W.HWND),
                ("caret", W.HWND), ("rect", W.RECT)]


_info = api._f(api.user32, "GetGUIThreadInfo", W.BOOL, W.DWORD, ctypes.POINTER(GuiInfo))


def class_of(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    _class(hwnd, buf, len(buf))
    return buf.value


class TerminalSource:
    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.pid = api.window_pid(hwnd)
        self.cls = class_of(hwnd)
        if not self.pid or not self.cls or not self.valid():
            raise ValueError("Select wIntegrate or the Trade Counter Test Terminal first.")

    def valid(self):
        return (api.IsWindow(self.hwnd) and api.window_pid(self.hwnd) == self.pid
                and class_of(self.hwnd) == self.cls and allowed(api.window_text(self.hwnd)))

    def foreground(self):
        return (api.GetForegroundWindow() == self.hwnd and not api.IsIconic(self.hwnd)
                and api.IsWindowVisible(self.hwnd) and api.window_pid(self.hwnd) == self.pid)

    def safe(self):
        info = GuiInfo()
        info.cbSize = ctypes.sizeof(info)
        if not _info(0, ctypes.byref(info)) or info.active != self.hwnd or info.flags & 0x1e:
            return False
        if info.focus:
            if api.GetAncestor(info.focus, api.GA_ROOT) != self.hwnd:
                return False
            if "edit" in class_of(info.focus).casefold() and _style(info.focus, -16) & 0x20:
                return False  # ES_PASSWORD
        return True

    def navigation(self):
        if not self.foreground() or any(_down(k) & 0x8000 for k in (17, 18, 91, 92)):
            return []
        shift = _down(16) & 0x8000
        return ["Shift+Tab" if shift else label for vk, label in _CONTROLS
                if (not shift or vk == 9) and _down(vk) & 0x8000]

    def picture(self):
        # Never fall back to desktop pixels while recording.
        if not self.valid() or not self.foreground() or not self.safe():
            return None
        rect = api.client_rect_on_screen(self.hwnd)
        if not rect:
            return None
        w, h = rect[2:]
        if min(w, h) < 60 or w*h > 16_000_000:
            return None
        dib = Dib(w, h)
        try:
            dib.clear(0)
            if not api.PrintWindow(self.hwnd, dib.dc, PW_CLIENTONLY | PW_RENDERFULLCONTENT):
                return None
            rgb = dib.rgb()
            if _blank(rgb) or not self.foreground() or not self.valid() or not self.safe():
                return None
            return Image.fromarray(rgb)
        finally:
            dib.close()

    def activate(self):
        if self.valid():
            api.SetForegroundWindow(self.hwnd)

    def raise_controls(self, child):
        bar = api.GetAncestor(child, api.GA_ROOT)
        if bar and self.foreground():
            api.SetWindowPos(bar, api.HWND_TOPMOST, 0, 0, 0, 0,
                             api.SWP_NOACTIVATE | api.SWP_NOSIZE | api.SWP_NOMOVE)
