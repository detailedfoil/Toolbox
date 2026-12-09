"""ClearTerm's control panel and the loop that keeps the overlay up to date (Windows).

    ClearTerm.exe                         opens the control panel
    ClearTerm.exe --attach "Trade"        starts on the first window whose title contains "Trade"
    ClearTerm.exe --selftest OUTDIR       draws the built-in test screens to OUTDIR and exits

Everything runs on this computer. Nothing is sent anywhere, and nothing from the terminal is saved
unless you press "Save a snapshot", which writes two pictures to Documents\\ClearTerm.
"""
import argparse
import json
import os
import sys
import threading
import time
import traceback

from . import theme
from .pipeline import Pipeline
from .render import Style

VERSION = "2.0.0"
REFRESH = [100, 150, 250, 400, 800]


def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "ClearTerm", "settings.json")


DEFAULTS = {"theme": theme.DEFAULT_THEME, "font": theme.DEFAULT_UI_FONT, "scale": 100, "refresh": 150,
            "window": "", "backtick": True}


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            s.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except Exception:
        pass
    return s


def save_settings(s):
    try:
        os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, indent=1)
    except Exception:
        pass


class Engine:
    """Captures the terminal, reads it and hands the overlay a fresh picture, on a worker thread."""

    def __init__(self, settings, log=None, exclude=False):
        from .win import api
        from .win.capture import Capturer
        from .win.overlay import Overlay
        self.api = api
        self.settings = settings
        self.log = log
        self.pipe = Pipeline(self._style())
        self.overlay = Overlay(on_hotkey=self.toggle, exclude_from_capture=exclude)
        self.overlay.backtick = bool(settings.get("backtick", True))
        self.capturer = Capturer(on_screen_mode=self.overlay.keep_out_of_screen_copies)
        self.target = None
        self.status = "Choose the terminal window, then press Use this window."
        self.stats = ""
        self.running = True
        self.snapshot_wanted = None
        self._restyle = False
        self.thread = threading.Thread(target=self._loop, name="reader", daemon=True)
        self.thread.start()

    def _style(self):
        s = self.settings
        return Style(s["theme"], s["font"], s["scale"] / 100.0)

    def restyle(self):
        self._restyle = True

    def attach(self, hwnd):
        self.target = hwnd
        self.overlay.set_target(hwnd)
        self.pipe.last_key = None
        self.status = "Click the terminal to bring it to the front."
        self.say("attached to %r" % self.api.window_text(hwnd))

    def toggle(self):
        self.overlay.enabled = not self.overlay.enabled
        self.pipe.last_key = None
        self.say("overlay %s" % ("on" if self.overlay.enabled else "off"))

    def say(self, msg):
        if self.log:
            self.log.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
            self.log.flush()

    def _loop(self):
        last_img = None
        while self.running:
            t0 = time.perf_counter()
            try:
                if self._restyle:
                    self._restyle = False
                    self.pipe.set_style(self._style())
                    last_img = None
                if not self.target:
                    pass
                elif not self.api.IsWindow(self.target):
                    self.status = "The terminal window has closed. Pick it again."
                    self.target = None
                    self.overlay.set_target(None)
                elif not self.overlay.enabled:
                    self.status = "Overlay off (` or Ctrl+Alt+F8 turns it back on)."
                elif not self.overlay.target_in_front():
                    self.status = "Waiting: click the terminal to bring it to the front."
                    last_img = None
                    self.overlay.clear()
                else:
                    rgb, rect = self.capturer.grab(self.target)
                    if rgb is None:
                        self.status = "Couldn't copy the terminal's picture."
                    else:
                        img = self.pipe.process(rgb)
                        if img is not last_img:
                            last_img = img
                            bgra = img.convert("RGBA").tobytes("raw", "BGRA")
                            self.overlay.show_frame(bgra, img.width, img.height)
                            scr = self.pipe.last_screen
                            readable = self.pipe.last_page is not None
                            self.status = ("Reading the terminal." if readable else
                                           "Showing the terminal in clear colours (couldn't read this screen).")
                            self.stats = "%s, %d unsure, %.0f ms" % (scr.font or "no font yet",
                                                                     sum(1 for r in scr.cells for c in r if not c.ok),
                                                                     self.pipe.last_ms)
                            self.say("frame %dx%d %s %s" % (img.width, img.height, self.status, self.stats))
                        if self.snapshot_wanted:
                            self._snapshot(rgb, img)
            except Exception:
                self.status = "Something went wrong reading the screen (see the log)."
                self.say(traceback.format_exc())
            wait = self.settings["refresh"] / 1000.0 - (time.perf_counter() - t0)
            time.sleep(max(0.02, wait))

    def _snapshot(self, rgb, img):
        from PIL import Image
        folder = self.snapshot_wanted
        self.snapshot_wanted = None
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        Image.fromarray(rgb).save(os.path.join(folder, "terminal-%s.png" % stamp))
        img.save(os.path.join(folder, "clearterm-%s.png" % stamp))
        self.status = "Snapshot saved in %s" % folder
        self.say("snapshot %s" % stamp)

    def stop(self):
        self.running = False
        self.overlay.close()


def documents():
    return os.path.join(os.path.expanduser("~"), "Documents", "ClearTerm")


def panel(engine, settings, attach_title=None):
    import tkinter as tk
    from tkinter import ttk
    api = engine.api

    root = tk.Tk()
    root.title("ClearTerm")
    root.resizable(False, False)
    try:
        root.tk.call("tk", "scaling", 1.4)
    except Exception:
        pass
    pad = {"padx": 10, "pady": 4}
    frm = ttk.Frame(root, padding=12)
    frm.grid()

    ttk.Label(frm, text="ClearTerm", font=("Segoe UI", 15, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="Makes the terminal easy to read. Nothing leaves this computer.").grid(
        row=1, column=0, columnspan=3, sticky="w", pady=(0, 8))

    ttk.Label(frm, text="Terminal window").grid(row=2, column=0, sticky="w")
    win_var = tk.StringVar()
    wins = []
    box = ttk.Combobox(frm, textvariable=win_var, width=46, state="readonly")
    box.grid(row=3, column=0, columnspan=2, sticky="we", **pad)

    def own_windows():
        try:
            return {api.GetAncestor(root.winfo_id(), api.GA_ROOT)}
        except Exception:
            return set()

    def refresh():
        nonlocal wins
        wins = [(h, t) for h, t in api.top_windows(exclude=own_windows()) if "ClearTerm" not in t]
        box["values"] = [t for h, t in wins]
        want = settings.get("window") or ""
        for i, (h, t) in enumerate(wins):
            if engine.target == h or (want and want in t):
                box.current(i)
                break
        else:
            if wins:
                box.current(0)

    def use():
        i = box.current()
        if 0 <= i < len(wins):
            h, t = wins[i]
            engine.attach(h)
            settings["window"] = t
            save_settings(settings)
            api.SetForegroundWindow(h)

    ttk.Button(frm, text="Refresh", command=refresh).grid(row=3, column=2, **pad)
    ttk.Button(frm, text="Use this window", command=use).grid(row=4, column=0, sticky="w", **pad)

    on_var = tk.StringVar(value="Turn overlay off")

    def toggle():
        engine.toggle()

    ttk.Button(frm, textvariable=on_var, command=toggle).grid(row=4, column=1, sticky="w", **pad)

    ttk.Separator(frm).grid(row=5, column=0, columnspan=3, sticky="we", pady=8)

    ttk.Label(frm, text="Colours").grid(row=6, column=0, sticky="w")
    theme_var = tk.StringVar(value=settings["theme"])
    ttk.Combobox(frm, textvariable=theme_var, values=list(theme.THEMES), state="readonly", width=20).grid(
        row=7, column=0, sticky="w", **pad)
    ttk.Label(frm, text="Font").grid(row=6, column=1, sticky="w")
    font_var = tk.StringVar(value=settings["font"])
    ttk.Combobox(frm, textvariable=font_var, values=theme.available_ui_fonts(), state="readonly", width=14).grid(
        row=7, column=1, sticky="w", **pad)

    ttk.Label(frm, text="Text size").grid(row=8, column=0, sticky="w")
    scale_var = tk.IntVar(value=settings["scale"])
    scale_lbl = ttk.Label(frm, text="%d%%" % settings["scale"])
    ttk.Scale(frm, from_=70, to=140, variable=scale_var, orient="horizontal", length=200).grid(
        row=9, column=0, sticky="w", **pad)
    scale_lbl.grid(row=9, column=1, sticky="w")
    ttk.Label(frm, text="Check for changes every").grid(row=8, column=1, sticky="w")
    rate_var = tk.StringVar(value="%d ms" % settings["refresh"])
    ttk.Combobox(frm, textvariable=rate_var, values=["%d ms" % r for r in REFRESH], state="readonly", width=10).grid(
        row=9, column=1, sticky="e", **pad)

    def changed(*_):
        settings["theme"] = theme_var.get()
        settings["font"] = font_var.get()
        settings["scale"] = int(round(scale_var.get() / 5.0) * 5)
        scale_lbl.config(text="%d%%" % settings["scale"])
        try:
            settings["refresh"] = int(rate_var.get().split()[0])
        except ValueError:
            pass
        save_settings(settings)
        engine.restyle()

    for v in (theme_var, font_var, rate_var):
        v.trace_add("write", changed)
    scale_var.trace_add("write", changed)

    ttk.Separator(frm).grid(row=10, column=0, columnspan=3, sticky="we", pady=8)
    hk = "Ctrl + Alt + F8 shows or hides the overlay." if engine.overlay.hotkey_ok else \
        "Ctrl + Alt + F8 is in use by another program: use ` or the button above instead."
    ttk.Label(frm, text=hk).grid(row=11, column=0, columnspan=3, sticky="w")
    bt_var = tk.BooleanVar(value=settings["backtick"])

    def backtick_changed(*_):
        settings["backtick"] = bool(bt_var.get())
        engine.overlay.backtick = settings["backtick"]
        save_settings(settings)

    ttk.Checkbutton(frm, text="` key (left of 1) does it too, while the terminal is in front",
                    variable=bt_var, command=backtick_changed).grid(row=12, column=0, columnspan=3, sticky="w")

    def snap():
        engine.snapshot_wanted = documents()
        engine.status = "Click the terminal: the next screen will be saved."

    ttk.Button(frm, text="Save a snapshot (for tuning)", command=snap).grid(row=13, column=0, sticky="w", **pad)
    status = ttk.Label(frm, text="", wraplength=460, foreground="#444")
    status.grid(row=14, column=0, columnspan=3, sticky="w", pady=(8, 0))
    stats = ttk.Label(frm, text="", foreground="#888")
    stats.grid(row=15, column=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="ClearTerm %s" % VERSION, foreground="#999").grid(row=16, column=0, sticky="w")

    def tick():
        status.config(text=engine.status)
        stats.config(text=engine.stats)
        on_var.set("Turn overlay off" if engine.overlay.enabled else "Turn overlay on")
        root.after(300, tick)

    def closing():
        engine.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", closing)
    refresh()
    if attach_title:
        for h, t in wins:
            if attach_title.lower() in t.lower():
                engine.attach(h)
                api.SetForegroundWindow(h)
                break
    tick()
    root.mainloop()


def selftest(out):
    """Draw the test terminal's screens through ClearTerm into OUTDIR (no window needed)."""
    import numpy as np
    from . import synth
    os.makedirs(out, exist_ok=True)
    pipe = Pipeline(Style())
    for i in range(len(synth.SCREENS)):
        src = synth.draw(i)
        img = pipe.process(np.asarray(src.convert("RGB")))
        img.save(os.path.join(out, "after-%d.png" % (i + 1)))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="ClearTerm")
    p.add_argument("--attach", help="start on the first window whose title contains this")
    p.add_argument("--exit-after", type=float, default=0, help="close after this many seconds (for tests)")
    p.add_argument("--log", help="write a log to this file")
    p.add_argument("--exclude-from-capture", action="store_true",
                   help="keep the overlay out of screenshots and screen sharing")
    p.add_argument("--selftest", metavar="OUTDIR")
    a = p.parse_args(argv)
    if a.selftest:
        return selftest(a.selftest)
    if sys.platform != "win32":
        print("ClearTerm's overlay needs Windows. Try --selftest OUTDIR.")
        return 2
    from .win import api
    api.dpi_aware()
    settings = load_settings()
    log = open(a.log, "a", encoding="utf-8") if a.log else None
    engine = Engine(settings, log=log, exclude=a.exclude_from_capture)
    if a.exit_after:
        def later():
            time.sleep(a.exit_after)
            engine.stop()
            os._exit(0)
        threading.Thread(target=later, daemon=True).start()
    panel(engine, settings, a.attach)
    return 0
