"""ClearTerm's control panel and the loop that keeps the overlay up to date (Windows).

    ClearTerm.exe                         opens the control panel
    ClearTerm.exe --attach "Trade"        starts on the first window whose title contains "Trade"
    ClearTerm.exe --selftest OUTDIR       draws the built-in test screens to OUTDIR and exits

Reading runs locally. The release build checks GitHub only on request. Settings, the log and
learned glyphs are stored locally. Only Save a snapshot writes terminal pictures.
"""
import argparse
import collections
import json
import os
import sys
import threading
import time
import traceback

from . import theme
from . import update
from .pipeline import Pipeline
from .render import Style, premultiply

VERSION = "3.0.1"
REFRESH = [100, 150, 250, 400, 800]
# For this long after a key press (or a change on the screen) the terminal is checked this often,
# so what you type shows straight away; the refresh setting only applies while nothing happens.
HOT_SECONDS = 1.5
HOT_EVERY = 0.03


def app_directory():
    if os.environ.get("CLEARTERM_PRIVATE_DIR"):
        return os.environ["CLEARTERM_PRIVATE_DIR"]
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "ClearTerm")


def settings_path():
    return os.path.join(app_directory(), "settings.json")


def learned_dir():
    """Where fonts ClearTerm has learned are kept (letter pictures only, never screen text)."""
    return os.path.join(app_directory(), "learned")


def _learner():
    """Learns a terminal font ClearTerm doesn't have, with Windows' own text reader."""
    try:
        from . import learn
        return learn.Learner(learn.default_labeller(), folder=learned_dir())
    except Exception:
        return None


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


class ReadCancelled(Exception):
    """The overlay was disabled or moved to another window."""


class Engine:
    """Captures the terminal, reads it and hands the overlay a fresh picture, on a worker thread."""

    def __init__(self, settings, log=None, exclude=False):
        from .win import api
        from .win.capture import Capturer
        from .win.overlay import Overlay
        self.api = api
        self._target_lock = threading.RLock()
        self._generation = self._reading = 0
        self._host = False
        self.settings = settings
        self.log = log
        self.lines = collections.deque(maxlen=2000)   # the log the panel shows
        self.line_count = 0
        self._status = ""
        self.busy = None        # (what it's doing, how far 0..1 or None) while it works out the font
        self._card_t = 0.0
        self._busy_t0 = 0.0
        self._grab = None       # the size of the picture being read, and the picture last shown
        self.say("ClearTerm %s (build %s), Python %s, %s" % (VERSION, update.BUILD[:7], sys.version.split()[0],
                                                           _windows_version()))
        learner = _learner()
        self.pipe = Pipeline(self._style(), learner=learner)
        if learner is not None and learner.labeller is not None:
            self.say("Windows' text reader is ready (to learn a terminal font ClearTerm doesn't have)")
        else:
            from . import learn
            self.say("Can't learn new terminal fonts here: %s" % learn.why_no_labeller())
        self.pipe.reader.on_step = self._on_step
        self.pipe.reader.on_note = self.say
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

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, text):
        if text != self._status:
            self._status = text
            self.say(text)

    def _check_read(self):
        if not self.running or self._reading != self._generation or not self.overlay.enabled:
            raise ReadCancelled

    def _publish(self, frame, width, height):
        with self._target_lock:
            self._check_read()
            self.overlay.show_frame(frame, width, height)

    def _on_step(self, text, frac):
        """The reader is working something out: tell the panel, and show a card on the terminal."""
        self._check_read()
        now = time.perf_counter()
        if self.busy is None:
            self._busy_t0 = now
        self.busy = (text, frac)
        # only for a wait you'd notice, and not too often
        if self._grab is None or now - self._busy_t0 < 0.4 or now - self._card_t < 0.12:
            return
        self._card_t = now
        try:
            (w, h), base = self._grab
            img = self.pipe.renderer.loading(w, h, text, frac, base)
            self._publish(premultiply(img), w, h)
        except ReadCancelled:
            raise
        except Exception:
            self.say("couldn't draw the loading card: " + traceback.format_exc())

    def _style(self):
        s = self.settings
        return Style(s["theme"], s["font"], s["scale"] / 100.0)

    def restyle(self):
        self._restyle = True

    def attach(self, hwnd):
        from .wintegrate import is_target
        title = self.api.window_text(hwnd)
        with self._target_lock:
            self._generation += 1
            self.target = hwnd
            self._host = is_target(title)
            self.snapshot_wanted = None
            self.overlay.set_target(hwnd)
        self.status = "Click the terminal to bring it to the front."
        self.say("attached to " + ("wIntegrate" if self._host else "selected window"))

    def toggle(self):
        with self._target_lock:
            self._generation += 1
            self.overlay.enabled = not self.overlay.enabled
            self.overlay.clear()
            self.snapshot_wanted = None
            self.busy = None
        self.say("overlay %s" % ("on" if self.overlay.enabled else "off"))

    def say(self, msg):
        stamp = time.strftime("%H:%M:%S")
        for line in str(msg).rstrip("\n").split("\n"):
            self.lines.append("%s %s" % (stamp, line))
            self.line_count += 1
        if self.log:
            try:
                self.log.write("%s %s\n" % (stamp, msg))
                self.log.flush()
            except Exception:
                pass

    def _wait(self, t0, hot_until):
        """Sleep until the next look at the terminal, waking early when a key is pressed."""
        now = time.perf_counter()
        every = HOT_EVERY if now < hot_until else self.settings["refresh"] / 1000.0
        end = t0 + max(every, 0.01)
        tick = self.api.last_input_tick()
        while self.running:
            left = end - time.perf_counter()
            if left <= 0:
                return False
            time.sleep(min(0.01, left))
            t = self.api.last_input_tick()
            if t != tick:
                return True   # a key or the mouse: look now, and keep looking often for a moment

    def _loop(self):
        last_img = None
        hot_until = 0.0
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
                    with self._target_lock:
                        target = self.target
                        if self._reading != self._generation:
                            self._reading = self._generation
                            last_img = None
                            self.pipe = Pipeline(self._style(), learner=self.pipe.reader.learner, host=self._host)
                            self.pipe.reader.on_step = self._on_step
                            self.pipe.reader.on_note = self.say
                        self._check_read()
                    rgb, rect = self.capturer.grab(target)
                    self._check_read()
                    if rgb is None:
                        self.status = "Couldn't copy the terminal's picture."
                    else:
                        self._grab = ((rgb.shape[1], rgb.shape[0]), last_img)
                        try:
                            img = self.pipe.process(rgb)
                        finally:
                            self._grab, self.busy = None, None
                        self._check_read()
                        if img is not last_img:
                            # more may be on its way (a screen drawn in parts): look again soon
                            hot_until = max(hot_until, time.perf_counter() + 0.3)
                            last_img = img
                            bgra = img.convert("RGBA").tobytes("raw", "BGRA")
                            self._publish(bgra, img.width, img.height)
                            scr = self.pipe.last_screen
                            readable = self.pipe.last_page is not None
                            self.status = ("Reading the terminal." if readable else
                                           "Showing the terminal in clear colours (couldn't read this screen).")
                            self.stats = "%s, %d unsure, %.0f ms" % (scr.font or "no font yet",
                                                                     sum(1 for r in scr.cells for c in r if not c.ok),
                                                                     self.pipe.last_ms)
                            self.say("new screen read (%d x %d px): %s" % (img.width, img.height, self.stats))
                        if self.snapshot_wanted:
                            self._snapshot(rgb, img)
            except ReadCancelled:
                last_img = None
                continue
            except Exception:
                self.status = "Something went wrong reading the screen (see the log)."
                self.say(traceback.format_exc())
            try:
                if self._wait(t0, hot_until):
                    hot_until = time.perf_counter() + HOT_SECONDS
            except Exception:
                time.sleep(0.05)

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


def _windows_version():
    try:
        v = sys.getwindowsversion()
        return "Windows %d.%d build %d" % (v.major, v.minor, v.build)
    except Exception:
        return sys.platform


def default_log():
    return os.path.join(app_directory(), "log.txt")


def documents():
    return os.path.join(os.path.expanduser("~"), "Documents", "ClearTerm")


def window_labels(wins, rect_for):
    """Distinguish sessions with the same caption without reading their contents."""
    labels = [title for _, title in wins]
    groups = {}
    for i, (hwnd, title) in enumerate(wins):
        groups.setdefault(title, []).append((i, hwnd))
    for group in groups.values():
        if len(group) < 2:
            continue
        windows = [(rect_for(hwnd), i) for i, hwnd in group]
        if all(r for r, _ in windows):
            windows.sort(key=lambda p: (p[0][0], p[0][1]))
        separate = (len(windows) == 2 and all(r for r, _ in windows) and
                    windows[0][0][0] + .8 * windows[0][0][2] <= windows[1][0][0])
        for j, (rect, i) in enumerate(windows):
            prefix = ("Left", "Right")[j] if separate else "Window %d" % (j + 1)
            labels[i] = "[%s]  %s" % (prefix, labels[i])
    return labels


def panel(engine, settings, attach_title=None):
    import tkinter as tk
    from tkinter import ttk
    api = engine.api

    root = tk.Tk()
    root.title("ClearTerm " + VERSION)
    root.resizable(False, False)
    short = root.winfo_screenheight() < 900   # a small screen: keep the whole panel on it
    try:
        root.tk.call("tk", "scaling", 1.15 if short else 1.4)
    except Exception:
        pass
    pad = {"padx": 10, "pady": 4}
    frm = ttk.Frame(root, padding=12)
    frm.grid()

    ttk.Label(frm, text="ClearTerm", font=("Segoe UI", 15, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")

    def orders():
        from .studio import Studio
        i = box.current()
        Studio(root, wins[i] if 0 <= i < len(wins) else None, box.get())

    order_btn = ttk.Button(frm, text="Order training…", command=orders)
    order_btn.grid(row=0, column=2, sticky="e", padx=10)
    ttk.Label(frm, text="Makes the terminal easy to read. Nothing from the terminal leaves this computer.").grid(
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
        box["values"] = window_labels(wins, api.client_rect_on_screen)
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
            settings["window"] = "" if os.environ.get("CLEARTERM_PRIVATE_DIR") else t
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
    bar = ttk.Progressbar(frm, length=460, maximum=100)
    bar.grid(row=15, column=0, columnspan=3, sticky="we", pady=(4, 0))
    bar.grid_remove()
    stats = ttk.Label(frm, text="", foreground="#888")
    stats.grid(row=16, column=0, columnspan=3, sticky="w")

    ttk.Separator(frm).grid(row=17, column=0, columnspan=3, sticky="we", pady=8)
    ttk.Label(frm, text="What it's doing (no terminal text is kept here)").grid(row=18, column=0, columnspan=2,
                                                                                 sticky="w")
    logf = ttk.Frame(frm)
    logf.grid(row=19, column=0, columnspan=3, sticky="we")
    logbox = tk.Text(logf, height=5 if short else 7, width=66, wrap="word", font=("Consolas", 8), relief="solid",
                     borderwidth=1, foreground="#333", background="#fbfbfb")
    sb = ttk.Scrollbar(logf, orient="vertical", command=logbox.yview)
    logbox.configure(yscrollcommand=sb.set, state="disabled")
    logbox.grid(row=0, column=0, sticky="we")
    sb.grid(row=0, column=1, sticky="ns")

    def copy_log():
        text = "\n".join(engine.lines)
        root.clipboard_clear()
        root.clipboard_append(text)
        engine.say("log copied (%d lines)" % len(engine.lines))

    ttk.Button(frm, text="Copy log", command=copy_log).grid(row=18, column=2, sticky="e", pady=(0, 4))
    where = engine.log.name if engine.log is not None and hasattr(engine.log, "name") else ""
    ttk.Label(frm, text="ClearTerm %s%s" % (VERSION, ("    log also saved to " + where) if where else ""),
              foreground="#999").grid(row=20, column=0, columnspan=3, sticky="w", pady=(4, 0))

    # Updates: a line saying whether this is the newest ClearTerm, and a button to check or update.
    upd = Updater(engine)
    upd_lbl = ttk.Label(frm, text="", wraplength=330, foreground="#444")
    upd_lbl.grid(row=21, column=0, columnspan=2, sticky="w", pady=(4, 0))
    upd_btn_var = tk.StringVar(value="Check for updates")

    def upd_click():
        if upd.state == "new":
            title = ""
            if engine.target:
                try:
                    title = api.window_text(engine.target)
                except Exception:
                    title = ""
            upd.install(title, quit_app=lambda: setattr(upd, "quit", True))   # tick() closes us
        else:
            upd.check()

    upd_btn = ttk.Button(frm, textvariable=upd_btn_var, command=upd_click)
    upd_btn.grid(row=21, column=2, sticky="e", pady=(4, 0))

    def quit_for_update():
        engine.say("closing so the new ClearTerm can take over")
        engine.stop()
        try:
            root.destroy()
        finally:
            os._exit(0)
    shown = [0]

    def show_log():
        total = engine.line_count
        if total == shown[0]:
            return
        new = list(engine.lines)[-min(total - shown[0], len(engine.lines)):]
        shown[0] = total
        at_end = logbox.yview()[1] > 0.999
        logbox.configure(state="normal")
        logbox.insert("end", "".join(line + "\n" for line in new))
        extra = int(logbox.index("end-1c").split(".")[0]) - 2000
        if extra > 0:
            logbox.delete("1.0", "%d.0" % (extra + 1))
        logbox.configure(state="disabled")
        if at_end:
            logbox.see("end")

    def tick():
        busy = engine.busy
        if busy:
            status.config(text="Working: %s..." % busy[0])
            bar.grid()
            if busy[1] is None:
                if str(bar.cget("mode")) != "indeterminate":
                    bar.configure(mode="indeterminate")
                    bar.start(15)
            else:
                if str(bar.cget("mode")) != "determinate":
                    bar.stop()
                    bar.configure(mode="determinate")
                bar["value"] = 100 * busy[1]
        elif upd.state == "downloading":
            status.config(text="Downloading the new ClearTerm... %d%%" % (100 * upd.frac))
            bar.grid()
            if str(bar.cget("mode")) != "determinate":
                bar.stop()
                bar.configure(mode="determinate")
            bar["value"] = 100 * upd.frac
        else:
            status.config(text=engine.status)
            bar.stop()
            bar.grid_remove()
        if upd.quit:
            quit_for_update()
            return
        upd_lbl.config(text=upd.text, foreground="#0a6b2d" if upd.state == "new" else "#444")
        upd_btn_var.set(upd.button)
        upd_btn.state(["disabled"] if upd.state in ("checking", "downloading", "installing", "source")
                      else ["!disabled"])
        order_btn.config(state="disabled" if upd.state in ("downloading", "installing") else "normal")
        stats.config(text=engine.stats)
        on_var.set("Turn overlay off" if engine.overlay.enabled else "Turn overlay on")
        show_log()
        root.after(200, tick)

    def tk_error(*info):
        engine.say("panel error: " + "".join(traceback.format_exception(*info)))

    root.report_callback_exception = tk_error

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
    # No background network access. Only an explicit update request contacts GitHub.
    root.mainloop()


class Updater:
    """The panel's update line and button; the slow parts run on their own thread."""

    def __init__(self, engine):
        self.engine = engine
        self.exe = update.own_exe()
        self.info = None
        self.frac = 0.0
        self.quit = False   # set from the update thread; the panel's tick() then closes ClearTerm
        if self.exe is None:
            self.state = "source"
            self.text = "Version %s  ·  Offline" % VERSION
        else:
            self.state = "idle"
            self.text = getattr(engine, "update_note", None) or "Version %s, build %s." % (VERSION, update.BUILD[:7])

    @property
    def button(self):
        return {"source": "Offline", "new": "Update now", "checking": "Checking...", "downloading": "Downloading...",
                "installing": "Restarting..."}.get(self.state, "Check for updates")

    def _thread(self, fn):
        threading.Thread(target=fn, name="update", daemon=True).start()

    def check(self, quiet=False):
        if self.state in ("source", "checking", "downloading", "installing"):
            return
        self.state = "checking"
        if not quiet:
            self.text = "Checking for a newer ClearTerm..."

        def run():
            try:
                newer, info = update.check(self.exe)
                self.info = info
                if newer:
                    self.state = "new"
                    self.text = "A newer ClearTerm is ready: %s." % update.describe(info)
                    self.engine.say("update available: %s" % update.describe(info))
                else:
                    self.state = "idle"
                    self.text = "Version %s: this is the newest ClearTerm." % VERSION
                    self.engine.say("checked for updates: this is the newest")
            except Exception as e:
                self.state = "idle"
                msg = update.friendly(e)
                self.engine.say("update check: %s (%s)" % (msg, e))
                self.text = ("Version %s, build %s." % (VERSION, update.BUILD[:7])) if quiet else msg
        self._thread(run)

    def install(self, window_title, quit_app):
        if self.state != "new" or not self.info:
            return
        self.state = "downloading"
        self.frac = 0.0
        self.text = "Downloading %s..." % update.describe(self.info)
        self.engine.say("downloading update %s" % update.describe(self.info))

        def progress(f):
            self.frac = f

        def run():
            try:
                new = update.download(self.info, self.exe, progress=progress)
                self.engine.say("download checked (%d bytes), restarting" % int(self.info["size"]))
                self.state = "installing"
                self.text = "Restarting into the new ClearTerm..."
                args = ["--attach", window_title] if window_title else []
                update.start_swap(new, self.exe, args)
                time.sleep(0.3)
                quit_app()
            except Exception as e:
                self.state = "new"
                msg = update.friendly(e)
                self.engine.say("update failed: %s (%s)" % (msg, e))
                self.text = msg
        self._thread(run)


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
    p.add_argument("--check-order-example", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--finish-update", metavar="EXE", help=argparse.SUPPRESS)
    p.add_argument("--updated", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--update-failed", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.check_order_example:
        from .studio import check_example
        return check_example()
    if a.selftest:
        return selftest(a.selftest)
    if a.finish_update:   # this is the downloaded copy: put itself in place of the old one and start it
        update.finish_update(a.finish_update, ["--attach", a.attach] if a.attach else [])
        return 0
    if sys.platform != "win32":
        print("ClearTerm's overlay needs Windows. Try --selftest OUTDIR.")
        return 2
    from .win import api
    api.dpi_aware()
    settings = load_settings()
    if a.log:
        log = open(a.log, "a", encoding="utf-8")
    else:
        try:   # a fresh log each time it starts, so it stays small
            os.makedirs(os.path.dirname(default_log()), exist_ok=True)
            log = open(default_log(), "w", encoding="utf-8")
        except Exception:
            log = None
    engine = Engine(settings, log=log, exclude=a.exclude_from_capture)
    if a.updated:
        engine.say("updated to ClearTerm %s (build %s)" % (VERSION, update.BUILD[:7]))
        engine.update_note = "Updated: this is ClearTerm %s, build %s." % (VERSION, update.BUILD[:7])
    if a.update_failed:
        engine.say("the update couldn't replace ClearTerm.exe (it was still in use or the folder is locked), "
                   "so this is the old version. Try Update now again.")
        engine.update_note = "The update couldn't replace ClearTerm.exe, so this is still the old one. Try again."
    exe = update.own_exe()
    if exe and os.path.basename(exe).lower() != update.NEW_NAME.lower():
        threading.Thread(target=update.cleanup, args=(exe,), name="cleanup", daemon=True).start()
    if a.exit_after:
        def later():
            time.sleep(a.exit_after)
            engine.stop()
            os._exit(0)
        threading.Thread(target=later, daemon=True).start()
    panel(engine, settings, a.attach)
    return 0
