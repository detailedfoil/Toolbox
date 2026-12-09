"""Windows check, part 2 (run by the GitHub workflow): runs the built ClearTerm.exe over the Trade
Counter Test Terminal like a person would, and checks the things that only Windows can show:

  - the overlay appears over the terminal (desktop screenshots saved)
  - keys typed go to the terminal, not ClearTerm (the terminal moves to the next screen)
  - a click on the overlay lands on the terminal and doesn't bring ClearTerm to the front
  - how much processor time ClearTerm uses while the screen sits still

    python tools/win_live.py --terminal T.exe --clearterm dist\\ClearTerm.exe --out OUTDIR
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes as W

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from PIL import Image  # noqa: E402

from clearterm.win import api  # noqa: E402
from clearterm.win.capture import Capturer  # noqa: E402
from clearterm.win.dib import Dib  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _U)]


user32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
user32.FindWindowW.restype = W.HWND
user32.IsWindowVisible.argtypes = [W.HWND]
user32.VkKeyScanW.argtypes = [W.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short


def key(vk):
    for flags in (0, 2):
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
        user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))
        time.sleep(0.05)


def click(x, y):
    user32.SetCursorPos(x, y)
    time.sleep(0.1)
    for flags in (2, 4):  # left down, left up
        i = INPUT(type=0)
        i.u.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
        user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))
        time.sleep(0.05)


def desktop(path):
    w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    dib = Dib(w, h)
    sdc = api.GetDC(None)
    api.BitBlt(dib.dc, 0, 0, w, h, sdc, 0, 0, 0x00CC0020 | 0x40000000)
    api.ReleaseDC(None, sdc)
    Image.fromarray(dib.rgb()).save(path)
    dib.close()


def find(title, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        for h, t in api.top_windows():
            if title.lower() in t.lower():
                return h
        time.sleep(0.25)
    return None


def cpu_seconds(pid):
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    c, e, k, u = W.FILETIME(), W.FILETIME(), W.FILETIME(), W.FILETIME()
    kernel32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    kernel32.CloseHandle(h)
    t = lambda f: (f.dwHighDateTime << 32 | f.dwLowDateTime) / 1e7  # noqa: E731
    return t(k) + t(u)


def force_front(hwnd):
    # Windows only lets the program in front hand over the front; Alt pressed counts as user input.
    key(0x12)
    api.SetForegroundWindow(hwnd)
    time.sleep(0.4)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--terminal", required=True)
    a.add_argument("--clearterm", required=True)
    a.add_argument("--out", required=True)
    args = a.parse_args()
    os.makedirs(args.out, exist_ok=True)
    api.dpi_aware()
    report = {}
    term = subprocess.Popen([args.terminal])
    hwnd = find("Trade Counter Test Terminal")
    log = os.path.join(args.out, "clearterm-log.txt")
    ct = subprocess.Popen([args.clearterm, "--attach", "Trade Counter Test Terminal", "--log", log,
                           "--exit-after", "150"])
    try:
        panel = find("ClearTerm", 40)
        report["panel_opened"] = bool(panel)
        time.sleep(3)
        force_front(hwnd)
        time.sleep(8)  # first look: choose the font
        cap = Capturer()
        steps = []
        for i in range(8):
            fg = api.GetForegroundWindow()
            desktop(os.path.join(args.out, "live-%d.png" % (i + 1)))
            before, _ = cap.grab(hwnd)
            key(0x0D)  # Enter, typed as if on the keyboard
            time.sleep(2.5)
            after, _ = cap.grab(hwnd)
            moved = before is not None and after is not None and (before != after).any()
            steps.append({"screen": i + 1, "terminal_in_front": fg == hwnd, "enter_reached_terminal": bool(moved)})
            print(steps[-1])
        report["steps"] = steps
        # a click in the middle of the overlay
        x, y, w, h = api.client_rect_on_screen(hwnd)
        click(x + w // 2, y + h // 2)
        time.sleep(0.8)
        report["click_kept_terminal_in_front"] = api.GetForegroundWindow() == hwnd
        # processor time while nothing changes
        t0 = cpu_seconds(ct.pid)
        time.sleep(20)
        report["cpu_percent_idle_screen"] = round((cpu_seconds(ct.pid) - t0) / 20 * 100, 2)
        # Ctrl+Alt+F8 hides it
        user32.keybd_event(0x11, 0, 0, 0)
        user32.keybd_event(0x12, 0, 0, 0)
        key(0x77)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.keybd_event(0x11, 0, 2, 0)
        time.sleep(1.0)
        desktop(os.path.join(args.out, "live-hotkey-off.png"))
        overlay = user32.FindWindowW("ClearTermOverlay", None)
        report["ctrl_alt_f8_hid_overlay"] = bool(overlay) and not user32.IsWindowVisible(overlay)
        # ` (whatever key types it on this keyboard) brings it back while the terminal is in front
        vk = user32.VkKeyScanW("`") & 0xFF
        api.SetForegroundWindow(hwnd)
        time.sleep(0.5)
        key(vk)
        time.sleep(2.5)
        report["backtick_showed_overlay"] = bool(overlay) and bool(user32.IsWindowVisible(overlay))
        desktop(os.path.join(args.out, "live-backtick-on.png"))
    finally:
        with open(os.path.join(args.out, "live-results.json"), "w") as f:
            json.dump(report, f, indent=1)
        print(json.dumps(report, indent=1))
        ct.kill()
        term.kill()


if __name__ == "__main__":
    main()
