"""The few Windows functions ClearTerm uses, declared for ctypes (64-bit safe)."""
import ctypes
from ctypes import wintypes as W

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR), ("hIconSm", W.HICON)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                ("biClrImportant", W.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", W.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


def _f(dll, name, res, *args):
    fn = getattr(dll, name)
    fn.restype = res
    fn.argtypes = list(args)
    return fn


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]


GetLastInputInfo = _f(user32, "GetLastInputInfo", W.BOOL, ctypes.POINTER(LASTINPUTINFO))


def last_input_tick():
    """When a key was last pressed or the mouse last moved anywhere (a tick count; it only says
    when, never which key), or None."""
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    return int(info.dwTime) if GetLastInputInfo(ctypes.byref(info)) else None


GetModuleHandleW = _f(kernel32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
GetCurrentThreadId = _f(kernel32, "GetCurrentThreadId", W.DWORD)
RegisterClassExW = _f(user32, "RegisterClassExW", W.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowExW = _f(user32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int,
                     ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
DefWindowProcW = _f(user32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
DestroyWindow = _f(user32, "DestroyWindow", W.BOOL, W.HWND)
ShowWindow = _f(user32, "ShowWindow", W.BOOL, W.HWND, ctypes.c_int)
GetMessageW = _f(user32, "GetMessageW", W.BOOL, ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
TranslateMessage = _f(user32, "TranslateMessage", W.BOOL, ctypes.POINTER(W.MSG))
DispatchMessageW = _f(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(W.MSG))
PostMessageW = _f(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
PostThreadMessageW = _f(user32, "PostThreadMessageW", W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
PostQuitMessage = _f(user32, "PostQuitMessage", None, ctypes.c_int)
SetTimer = _f(user32, "SetTimer", ctypes.c_size_t, W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID)
RegisterHotKey = _f(user32, "RegisterHotKey", W.BOOL, W.HWND, ctypes.c_int, W.UINT, W.UINT)
UnregisterHotKey = _f(user32, "UnregisterHotKey", W.BOOL, W.HWND, ctypes.c_int)
VkKeyScanW = _f(user32, "VkKeyScanW", ctypes.c_short, W.WCHAR)
SetWindowPos = _f(user32, "SetWindowPos", W.BOOL, W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                  ctypes.c_int, W.UINT)
UpdateLayeredWindow = _f(user32, "UpdateLayeredWindow", W.BOOL, W.HWND, W.HDC, ctypes.POINTER(W.POINT),
                         ctypes.POINTER(W.SIZE), W.HDC, ctypes.POINTER(W.POINT), W.COLORREF,
                         ctypes.POINTER(BLENDFUNCTION), W.DWORD)
SetWindowDisplayAffinity = _f(user32, "SetWindowDisplayAffinity", W.BOOL, W.HWND, W.DWORD)
GetForegroundWindow = _f(user32, "GetForegroundWindow", W.HWND)
SetForegroundWindow = _f(user32, "SetForegroundWindow", W.BOOL, W.HWND)
GetWindowThreadProcessId = _f(user32, "GetWindowThreadProcessId", W.DWORD, W.HWND, ctypes.POINTER(W.DWORD))
IsWindow = _f(user32, "IsWindow", W.BOOL, W.HWND)
IsWindowVisible = _f(user32, "IsWindowVisible", W.BOOL, W.HWND)
IsIconic = _f(user32, "IsIconic", W.BOOL, W.HWND)
GetClientRect = _f(user32, "GetClientRect", W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
ClientToScreen = _f(user32, "ClientToScreen", W.BOOL, W.HWND, ctypes.POINTER(W.POINT))
GetWindowTextW = _f(user32, "GetWindowTextW", ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
GetWindowTextLengthW = _f(user32, "GetWindowTextLengthW", ctypes.c_int, W.HWND)
EnumWindows = _f(user32, "EnumWindows", W.BOOL, WNDENUMPROC, W.LPARAM)
GetAncestor = _f(user32, "GetAncestor", W.HWND, W.HWND, W.UINT)
GetWindow = _f(user32, "GetWindow", W.HWND, W.HWND, W.UINT)
PrintWindow = _f(user32, "PrintWindow", W.BOOL, W.HWND, W.HDC, W.UINT)
GetDC = _f(user32, "GetDC", W.HDC, W.HWND)
ReleaseDC = _f(user32, "ReleaseDC", ctypes.c_int, W.HWND, W.HDC)
LoadCursorW = _f(user32, "LoadCursorW", W.HANDLE, W.HINSTANCE, W.LPVOID)
ShowCursor = _f(user32, "ShowCursor", ctypes.c_int, W.BOOL)

CreateCompatibleDC = _f(gdi32, "CreateCompatibleDC", W.HDC, W.HDC)
DeleteDC = _f(gdi32, "DeleteDC", W.BOOL, W.HDC)
CreateDIBSection = _f(gdi32, "CreateDIBSection", W.HBITMAP, W.HDC, ctypes.POINTER(BITMAPINFO), W.UINT,
                      ctypes.POINTER(ctypes.c_void_p), W.HANDLE, W.DWORD)
SelectObject = _f(gdi32, "SelectObject", W.HGDIOBJ, W.HDC, W.HGDIOBJ)
DeleteObject = _f(gdi32, "DeleteObject", W.BOOL, W.HGDIOBJ)
BitBlt = _f(gdi32, "BitBlt", W.BOOL, W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HDC,
            ctypes.c_int, ctypes.c_int, W.DWORD)
GdiFlush = _f(gdi32, "GdiFlush", W.BOOL)
CreateFontW = _f(gdi32, "CreateFontW", W.HFONT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                 ctypes.c_int, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR)
SetTextColor = _f(gdi32, "SetTextColor", W.COLORREF, W.HDC, W.COLORREF)
SetBkMode = _f(gdi32, "SetBkMode", ctypes.c_int, W.HDC, ctypes.c_int)
TextOutW = _f(gdi32, "TextOutW", W.BOOL, W.HDC, ctypes.c_int, ctypes.c_int, W.LPCWSTR, ctypes.c_int)
GetTextFaceW = _f(gdi32, "GetTextFaceW", ctypes.c_int, W.HDC, ctypes.c_int, W.LPWSTR)

try:
    SetProcessDpiAwarenessContext = _f(user32, "SetProcessDpiAwarenessContext", W.BOOL, ctypes.c_ssize_t)
except AttributeError:  # Windows 8.1 and older
    SetProcessDpiAwarenessContext = None

WS_POPUP = 0x80000000
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x80000, 0x20, 0x80
WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x08000000, 0x8
HWND_TOPMOST = W.HWND(-1)
SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_HIDEWINDOW, SWP_NOSIZE, SWP_NOMOVE = 0x10, 0x40, 0x80, 0x1, 0x2
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
WM_DESTROY, WM_TIMER, WM_HOTKEY, WM_NCHITTEST, WM_MOUSEACTIVATE = 0x2, 0x113, 0x312, 0x84, 0x21
WM_APP = 0x8000
HTTRANSPARENT, MA_NOACTIVATE = -1, 3
ULW_ALPHA = 2
AC_SRC_OVER, AC_SRC_ALPHA = 0, 1
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 1, 2, 4, 0x4000
VK_F8 = 0x77
WDA_NONE, WDA_EXCLUDEFROMCAPTURE = 0, 0x11
GA_ROOT, GA_ROOTOWNER = 2, 3
GW_OWNER = 4


def window_text(hwnd):
    n = GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_pid(hwnd):
    pid = W.DWORD(0)
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def client_rect_on_screen(hwnd):
    """(x, y, w, h) of a window's inside area in screen pixels, or None."""
    r = W.RECT()
    if not GetClientRect(hwnd, ctypes.byref(r)):
        return None
    p = W.POINT(0, 0)
    if not ClientToScreen(hwnd, ctypes.byref(p)):
        return None
    return p.x, p.y, r.right - r.left, r.bottom - r.top


def top_windows(exclude=()):
    """[(hwnd, title)] for visible top-level windows with a title, front to back."""
    out = []

    def cb(hwnd, _):
        if hwnd in exclude or not IsWindowVisible(hwnd) or GetWindow(hwnd, GW_OWNER):
            return True
        t = window_text(hwnd)
        if t.strip():
            out.append((hwnd, t))
        return True

    EnumWindows(WNDENUMPROC(cb), 0)
    return out


def dpi_aware():
    if SetProcessDpiAwarenessContext is not None:
        SetProcessDpiAwarenessContext(-4)  # per monitor v2: real pixels, so capture and overlay line up
