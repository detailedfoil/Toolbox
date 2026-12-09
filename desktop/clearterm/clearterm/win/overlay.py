"""The overlay: a borderless, always-on-top window over the terminal's inside area.

It never takes the keyboard (WS_EX_NOACTIVATE), lets every click fall through to the terminal
(WS_EX_TRANSPARENT + layered), stays out of the taskbar and Alt+Tab (WS_EX_TOOLWINDOW), and hides
whenever the terminal is not the window in front. It runs on its own thread with its own message
loop, which also listens for the Ctrl+Alt+F8 shortcut, and for the ` key (left of 1) while the
terminal is the window in front (only then, so ` still types everywhere else).
"""
import ctypes
import threading
from ctypes import wintypes as W

from . import api
from .dib import Dib

MSG_FRAME = api.WM_APP + 1
MSG_QUIT = api.WM_APP + 2
MSG_EXCLUDE = api.WM_APP + 3
HOTKEY_ID = 1
BACKTICK_ID = 2


def backtick_key():
    """The virtual key that types ` on this keyboard without Shift (VK_OEM_8 on a UK keyboard,
    VK_OEM_3 on a US one), or None."""
    r = api.VkKeyScanW("`")
    if r == -1 or (r >> 8) & 0xFF:
        return None
    return r & 0xFF


class Overlay:
    def __init__(self, on_hotkey=None, exclude_from_capture=False):
        self.on_hotkey = on_hotkey
        self.exclude = exclude_from_capture
        self.hwnd = None
        self.thread_id = None
        self.target = None
        self.target_pid = None
        self.enabled = True
        self.hotkey_ok = False
        self.backtick = True          # ` also toggles, while the terminal is in front
        self._backtick_on = False
        self._frame = None           # (bgra bytes, w, h) waiting to be shown
        self._frame_size = None      # size of the picture on screen now
        self._shown = False
        self._pos = None
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="overlay", daemon=True)
        self._thread.start()
        self._ready.wait(5)

    # -- called from other threads -------------------------------------------------------------
    def set_target(self, hwnd):
        self.target = hwnd
        self.target_pid = api.window_pid(hwnd) if hwnd else None
        with self._lock:
            self._frame = None
            self._frame_size = None

    def show_frame(self, bgra, w, h):
        with self._lock:
            self._frame = (bgra, w, h)
        if self.hwnd:
            api.PostMessageW(self.hwnd, MSG_FRAME, 0, 0)

    def clear(self):
        with self._lock:
            self._frame = None
            self._frame_size = None

    def keep_out_of_screen_copies(self):
        """Used when the terminal has to be copied from the screen: the overlay mustn't be in it."""
        if self.hwnd:
            api.PostMessageW(self.hwnd, MSG_EXCLUDE, 0, 0)

    def close(self):
        if self.hwnd:
            api.PostMessageW(self.hwnd, MSG_QUIT, 0, 0)

    def target_in_front(self):
        """True when the terminal (or one of its own windows) is the window in front."""
        t = self.target
        if not t or not api.IsWindow(t) or api.IsIconic(t) or not api.IsWindowVisible(t):
            return False
        fg = api.GetForegroundWindow()
        if not fg:
            return False
        if fg == t or api.GetAncestor(fg, api.GA_ROOTOWNER) == t:
            return True
        return False

    # -- the overlay thread ---------------------------------------------------------------------
    def _run(self):
        self.thread_id = api.GetCurrentThreadId()
        inst = api.GetModuleHandleW(None)
        self._proc = api.WNDPROC(self._wndproc)
        wc = api.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(api.WNDCLASSEXW)
        wc.lpfnWndProc = self._proc
        wc.hInstance = inst
        wc.lpszClassName = "ClearTermOverlay"
        api.RegisterClassExW(ctypes.byref(wc))
        ex = api.WS_EX_LAYERED | api.WS_EX_TRANSPARENT | api.WS_EX_TOOLWINDOW | api.WS_EX_NOACTIVATE | api.WS_EX_TOPMOST
        self.hwnd = api.CreateWindowExW(ex, "ClearTermOverlay", "ClearTerm overlay", api.WS_POPUP,
                                        0, 0, 10, 10, None, None, inst, None)
        if self.exclude:
            api.SetWindowDisplayAffinity(self.hwnd, api.WDA_EXCLUDEFROMCAPTURE)
        self.hotkey_ok = bool(api.RegisterHotKey(self.hwnd, HOTKEY_ID, api.MOD_CONTROL | api.MOD_ALT | api.MOD_NOREPEAT,
                                                 api.VK_F8))
        api.SetTimer(self.hwnd, 1, 40, None)
        self._ready.set()
        msg = W.MSG()
        while api.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            api.TranslateMessage(ctypes.byref(msg))
            api.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == api.WM_NCHITTEST:
                return api.HTTRANSPARENT
            if msg == api.WM_MOUSEACTIVATE:
                return api.MA_NOACTIVATE
            if msg == api.WM_TIMER:
                self._follow()
                return 0
            if msg == MSG_FRAME:
                self._paint()
                return 0
            if msg == api.WM_HOTKEY and wp in (HOTKEY_ID, BACKTICK_ID):
                if self.on_hotkey:
                    self.on_hotkey()
                return 0
            if msg == MSG_EXCLUDE:
                api.SetWindowDisplayAffinity(hwnd, api.WDA_EXCLUDEFROMCAPTURE)
                return 0
            if msg == MSG_QUIT:
                api.UnregisterHotKey(hwnd, HOTKEY_ID)
                if self._backtick_on:
                    api.UnregisterHotKey(hwnd, BACKTICK_ID)
                api.DestroyWindow(hwnd)
                return 0
            if msg == api.WM_DESTROY:
                api.PostQuitMessage(0)
                return 0
        except Exception:  # never let an error escape into Windows
            pass
        return api.DefWindowProcW(hwnd, msg, wp, lp)

    def _hide(self):
        if self._shown:
            api.ShowWindow(self.hwnd, api.SW_HIDE)
            self._shown = False

    def _follow(self):
        """Keep the overlay exactly over the terminal's inside area, or hidden."""
        self._follow_backtick()
        if not self.enabled or not self.target_in_front() or self._frame_size is None:
            self._hide()
            return
        rect = api.client_rect_on_screen(self.target)
        if not rect or (rect[2], rect[3]) != self._frame_size:
            self._hide()   # the terminal changed size: wait for a picture that fits
            return
        if rect != self._pos or not self._shown:
            api.SetWindowPos(self.hwnd, api.HWND_TOPMOST, rect[0], rect[1], rect[2], rect[3],
                             api.SWP_NOACTIVATE | api.SWP_SHOWWINDOW)
            self._pos = rect
            self._shown = True

    def _follow_backtick(self):
        """` toggles the overlay only while the terminal is in front, so it types normally in
        every other program."""
        want = bool(self.backtick and self.target_in_front())
        if want == self._backtick_on:
            return
        if want:
            vk = backtick_key()
            self._backtick_on = bool(vk and api.RegisterHotKey(self.hwnd, BACKTICK_ID, api.MOD_NOREPEAT, vk))
            if not self._backtick_on:
                self.backtick = False   # taken by another program, or no ` key: don't keep trying
        else:
            api.UnregisterHotKey(self.hwnd, BACKTICK_ID)
            self._backtick_on = False

    def _paint(self):
        with self._lock:
            frame = self._frame
            self._frame = None
        if frame is None:
            return
        bgra, w, h = frame
        dib = Dib(w, h)
        try:
            ctypes.memmove(dib.bits, bgra, w * h * 4)
            sdc = api.GetDC(None)
            pos = W.POINT(*(self._pos[:2] if self._pos else (0, 0)))
            size = W.SIZE(w, h)
            src = W.POINT(0, 0)
            blend = api.BLENDFUNCTION(api.AC_SRC_OVER, 0, 255, api.AC_SRC_ALPHA)
            api.UpdateLayeredWindow(self.hwnd, sdc, None, ctypes.byref(size), dib.dc, ctypes.byref(src), 0,
                                    ctypes.byref(blend), api.ULW_ALPHA)
            api.ReleaseDC(None, sdc)
        finally:
            dib.close()
        self._frame_size = (w, h)
        self._follow()
