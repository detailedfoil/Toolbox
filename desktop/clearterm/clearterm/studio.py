"""Interactive, local workflow editor. Only the recorder knows about a target.
The PO rehearsal view has no connection to the terminal.
"""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from PIL import Image, ImageTk, ImageOps, ImageDraw, ImageFont, ImageChops

from . import training as tr, theme, purchase
from .recorder import Recorder, allowed

INK = "#14233c"
BLUE = "#1556a3"
MUTED = "#40536d"
SAMPLE = "001720\t12\nDR-0110\t6\nPAV/36A\t2.5"


def paper(image):
    """Change contrast on a copy only. Keep the exact pixels available."""
    r, g, b = image.split()
    brightness = ImageChops.lighter(ImageChops.lighter(r, g), b)
    # The brightest channel keeps green and amber strokes equally legible.
    # Give dark shaded fields a light grey tint and boost dim text.
    if brightness.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)) < 112:
        return brightness.point(lambda v: max(0, min(255, 255 - (v-29)*1.92)))
    return ImageOps.autocontrast(image.convert("L"))


def demo():
    clip = tr.Clip(readable=True)
    font = ImageFont.truetype(theme.mono_font_files()[0], 23)
    for at, code, qty, done in ((0, "", "", False), (.8, "DR-0110", "", False),
                                (1.6, "DR-0110", "6", False), (2.3, "", "", True)):
        im = Image.new("RGB", (760, 416), "#06130e")
        d = ImageDraw.Draw(im)
        def line(x, y, s, colour="#81ff9b"):
            d.text((x, y), s, font=font, fill=colour)
        line(36, 28, "ORDER ENTRY                        TRAINING ONLY")
        d.line((36, 72, 724, 72), "#4cbc74", 2)
        line(36, 94, "LINE           PRODUCT CODE              QTY")
        if done:
            line(36, 135, "001            DR-0110                   6")
        d.rounded_rectangle((98, 179, 662, 334), 9, outline="#4cbc74", width=2)
        line(128, 206, "PRODUCT CODE")
        line(128, 261, "QUANTITY")
        for y, value in ((204, code), (259, qty)):
            d.rectangle((358, y-1, 585, y+32), fill="#12472c")
            line(368, y, value)
        line(36, 363, "TAB   NEXT FIELD           ENTER   ACCEPT LINE")
        clip.add(im, at)
    clip.mark("Tab", 1.0)
    clip.mark("Enter", 1.95)
    steps = clip.steps()
    steps[0].field, steps[0].area = "Product code", (467, 476, 782, 583)
    steps[1].field, steps[1].area = "Quantity", (467, 609, 782, 716)
    return clip, steps


def table(parent, specs):
    outer = ttk.Frame(parent)
    outer.pack(fill="both", expand=True)
    t = ttk.Treeview(outer, columns=[s[0] for s in specs], show="headings",
                     height=6, selectmode="browse", style="Order.Treeview")
    scroll = ttk.Scrollbar(outer, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=scroll.set)
    for name, width, flexible in specs:
        t.heading(name, text=name, anchor="w")
        t.column(name, width=width, stretch=flexible, minwidth=20)
    t.tag_configure("alt", background="#edf4fb")
    t.tag_configure("skip", foreground="#697585")
    scroll.pack(side="right", fill="y")
    t.pack(fill="both", expand=True)
    return t


def button(parent, text, command, **kwargs):
    b = ttk.Button(parent, text=text, command=command, **kwargs)
    b.pack(side="left", padx=(0, 6))
    return b


def heading(parent, text):
    ttk.Label(parent, text=text, foreground=INK, font=("Segoe UI", 15, "bold")).pack(anchor="w")


def popup(parent, title, w, h):
    win = tk.Toplevel(parent)
    win.title("ClearTerm   /   " + title)
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = min(w, sw-24), min(h, sh-95)
    win.geometry(f"{w}x{h}+{(sw-w)//2}+{max(0,(sh-h)//2-24)}")
    win.minsize(min(855, w), min(535, h))
    return win


class Studio:
    def __init__(self, root, target=None, label=""):
        self.root, self.target = root, target
        self.clip, self.steps, self.index = tr.Clip(), [], 0
        self.selected = None
        self.drag = self.bounds = self.playing = self.photo = None
        self.example_mode = False
        self.dirty = False
        self.win = win = popup(root, "Order training", 1080, 710)
        win.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(win)
        style.configure("Order.Treeview", font=("Arial", 10), rowheight=28)
        frame = ttk.Frame(win, padding=(16, 12))
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Button(top, text="Back to overlay", command=self.close).pack(side="right")
        heading(top, "Order training")
        self.ready = bool(target and allowed(target[1]))
        selected = (label or target[1]) if self.ready else "Select wIntegrate or the test terminal on the main panel to record."
        ttk.Label(frame, text=selected[:105], foreground=MUTED).pack(anchor="w")
        tools = ttk.Frame(frame)
        tools.pack(fill="x", pady=(12, 10))
        button(tools, "Record window…", self.prepare)
        button(tools, "Try example", self.example)
        button(tools, "Open workflow…", self.open)
        self.save_btn = button(tools, "Save workflow…", self.save)
        self.po_btn = button(tools, "Rehearse PO…", self.rehearsal)
        button(tools, "Clear", self.clear)
        self.status = ttk.Label(frame, foreground=BLUE, wraplength=800)
        self.status.pack(side="bottom", anchor="w", pady=(10, 0))
        left = ttk.Frame(frame, width=325)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)
        ttk.Label(left, text="1   Choose a step", font=("Segoe UI", 11, "bold"), foreground=INK).pack(anchor="w", pady=(0, 6))
        self.list = table(left, (("#", 35, False), ("Field", 130, True), ("Key", 80, False)))
        self.list.bind("<<TreeviewSelect>>", self.select)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=6)
        button(row, "Add step here", self.add)
        self.remove = button(row, "Remove", self.delete)
        self.combos = []
        for caption, choices in (("Field before key", tr.FIELDS), ("Key", tr.ACTIONS), ("Repeat", tr.PHASES)):
            row = ttk.Frame(left)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=caption, width=16).pack(side="left")
            combo = ttk.Combobox(row, state="readonly", values=choices, width=16)
            combo.pack(side="left", expand=True, fill="x")
            combo.bind("<<ComboboxSelected>>", self.edit)
            self.combos.append(combo)
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        subtitle = ttk.Frame(body)
        subtitle.pack(fill="x", pady=(0, 6))
        self.original = tk.BooleanVar(win, False)
        self.original_btn = ttk.Checkbutton(subtitle, text="Original colours", variable=self.original, command=self.draw)
        self.original_btn.pack(side="right")
        self.mode = ttk.Label(subtitle, font=("Segoe UI", 11, "bold"), foreground=INK)
        self.mode.pack(side="left")
        self.canvas = canvas = tk.Canvas(body, bg="#e5edf7", highlightthickness=0, width=200, height=120)
        canvas.pack(fill="both", expand=True)
        canvas.bind("<Configure>", self.draw)
        canvas.bind("<Button-1>", self.begin)
        canvas.bind("<B1-Motion>", self.motion)
        canvas.bind("<ButtonRelease-1>", self.end)
        self.scale = ttk.Scale(body, from_=0, to=1, command=self.scrub)
        self.scale.pack(fill="x", pady=(6, 3))
        row = ttk.Frame(body)
        row.pack(fill="x")
        self.play = button(row, "Play", self.toggle, width=7)
        self.prev = button(row, "Before", lambda: self.jump(False), width=7)
        self.next = button(row, "After", lambda: self.jump(True), width=7)
        self.erase = button(row, "Clear box", self.clear_area, width=9)
        self.time = ttk.Label(row, foreground=MUTED)
        self.time.pack(side="right")
        self.reset(tr.Clip(), [], "Try the example, or record one line using test data. Nothing is entered automatically.")
        root.withdraw()

    def discard_ok(self):
        self.halt()
        if not self.dirty and not (self.clip.frames and not self.example_mode):
            return True
        return messagebox.askokcancel("Leave this demonstration?",
            "Any unsaved edits and all replay pictures will be lost. Saved workflows keep only the labelled steps and boxes.",
            parent=self.win)

    def close(self):
        if self.discard_ok():
            self.clip.clear()
            self.photo = None
            self.win.destroy()
            self.root.deiconify()
            self.root.lift()

    def clear(self):
        if self.discard_ok():
            self.reset(tr.Clip(), [], "Cleared from this session.")

    def example(self):
        if self.discard_ok():
            self.reset(*demo(), "Example with two labelled fields. Choose Rehearse PO to try three sample products.", example=True)

    def reset(self, clip, steps, message, example=False, dirty=False):
        self.halt()
        self.clip.clear()
        self.clip, self.steps = clip, steps
        self.index, self.dirty, self.example_mode = 0, dirty, example
        self.original.set(False)
        self.original_btn.config(state="normal" if clip.readable else "disabled")
        self.scale.configure(to=max(1, len(clip.frames)-1))
        self.status.config(text=message)
        self.refresh(0)

    def refresh(self, select):
        self.list.delete(*self.list.get_children())
        self.selected = None
        for i, step in enumerate(self.steps):
            self.list.insert("", "end", iid=str(i))
            self.row(i)
        if self.steps:
            i = str(min(max(0, select), len(self.steps)-1))
            self.list.selection_set(i)
            self.list.focus(i)
            self.list.see(i)
            self.select()
        else:
            self.controls()
            self.show(self.index)

    def row(self, i):
        s = self.steps[i]
        tag = "skip" if s.phase == "Ignore" else "alt" if i % 2 else ""
        self.list.item(str(i), values=(i+1, s.field if tag != "skip" else "(Ignored)", s.key), tags=(tag,))

    def controls(self):
        s = self.steps[self.selected] if self.selected is not None else None
        for c, value in zip(self.combos, (s.field, s.key, s.phase) if s else ("", "", "")):
            c.set(value)
            c.configure(state="readonly" if s else "disabled")
        for b in (self.remove, self.save_btn, self.po_btn, self.erase):
            b.configure(state="normal" if s else "disabled")
        for b in (self.prev, self.next):
            b.configure(state="normal" if s and s.before >= 0 else "disabled")
        for b in (self.play, self.scale):
            b.configure(state="normal" if len(self.clip.frames) > 1 else "disabled")

    def select(self, event=None):
        selection = self.list.selection()
        if not selection or self.selected == int(selection[0]):
            return
        self.halt()
        self.selected = int(selection[0])
        self.controls()
        self.jump(False)

    def edit(self, event=None):
        if self.selected is not None:
            step = self.steps[self.selected]
            step.field, step.key, step.phase = (c.get() for c in self.combos)
            self.row(self.selected)
            self.changed()

    def changed(self):
        self.dirty = True
        self.status.config(text="Mark one Product code and one Quantity as Each line. Use Ignore to leave out extra steps.")
        self.draw()

    def add(self):
        self.halt()
        if len(self.steps) >= tr.MAX_STEPS:
            return self.status.config(text="Remove a step first. A workflow can contain up to 300 steps.")
        i = self.selected + 1 if self.selected is not None else 0
        step = tr.Step("No key")
        if self.clip.frames:
            step.before = step.after = self.index
            step.at = self.clip.frames[self.index].at
            i = sum(s.at <= step.at for s in self.steps)
        self.steps.insert(i, step)
        self.refresh(i)
        self.changed()

    def delete(self):
        i = self.selected
        if i is not None:
            self.steps.pop(i)
            self.refresh(i)
            self.changed()

    def jump(self, after):
        self.halt()
        if self.selected is not None:
            step = self.steps[self.selected]
            if self.clip.frames and step.before < 0:
                self.status.config(text="No picture for this key. Use the slider to check nearby frames.")
                self.draw()
            else:
                self.show(step.after if after else step.before)

    def show(self, index):
        self.index = max(0, min(index, len(self.clip.frames)-1))
        self.scale.configure(value=self.index)
        self.draw()

    def track(self, i):
        # Follow the step whose input is being entered as the replay advances.
        candidates = [j for j, s in enumerate(self.steps) if s.before >= 0]
        if candidates:
            j = next((j for j in candidates if self.steps[j].before >= i), candidates[-1])
            if j != self.selected:
                self.selected = j
                self.list.selection_set(str(j))
                self.list.see(str(j))
                self.controls()
        self.show(i)

    def scrub(self, value):
        self.halt()
        self.track(round(float(value)))

    def toggle(self):
        if self.playing is not None:
            return self.halt()
        if not self.clip.frames:
            return
        self.play.config(text="Pause")
        self.advance(0 if self.index == len(self.clip.frames)-1 else self.index)

    def halt(self):
        if self.playing is not None:
            self.win.after_cancel(self.playing)
            self.playing = None
        self.play.config(text="Play")

    def advance(self, i):
        self.playing = None
        self.track(i)
        if i+1 >= len(self.clip.frames):
            self.halt()
            return
        delay = self.clip.frames[i+1].at - self.clip.frames[i].at
        self.playing = self.win.after(max(80, min(1500, int(delay*1000))), self.advance, i+1)

    def draw(self, event=None):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        self.photo = self.bounds = None
        s = self.steps[self.selected] if self.selected is not None else None
        frame = self.clip.frames[self.index] if self.clip.frames else None
        self.time.configure(text=("%.1fs   %d / %d" % (frame.at, self.index+1, len(self.clip.frames))) if frame else "")
        title = "2   Review and label"
        if frame:
            title += "    /    " + ("Example" if self.example_mode else "Readable replay" if self.clip.readable else "Masked replay")
        self.mode.config(text=title)
        if w < 3 or h < 3:
            return
        if not frame:
            if not s:
                for y, text, font in ((-.16, "Show ClearTerm one order line", ("Segoe UI", 14, "bold")),
                        (.04, "1    Record a test line or try the example.\n2    Label the product code and quantity.\n3    Rehearse a PO and review every step.", ("Arial", 11))):
                    c.create_text(w/2, h*(.5+y), text=text, font=font, fill=INK, width=w-30)
                return
            self.bounds = 0, 0, w, h
            c.create_text(w/2, h/2, text=f"Step {self.selected+1}    /    {s.field}    /    {s.key}\n{s.phase}\n\nWorkflow only. Replay pictures stay out of saved files.",
                          font=("Arial", 11), justify="center", fill=INK, width=w-28)
        else:
            im = frame.image()
            method = Image.Resampling.LANCZOS
            if self.clip.readable and not self.original.get():
                im = paper(im)
            if not self.clip.readable:
                im = ImageOps.colorize(im.convert("L"), "#ffffff", INK)
                method = Image.Resampling.NEAREST
            ratio = min(w/im.width, h/im.height)
            iw, ih = max(1, int(im.width*ratio)), max(1, int(im.height*ratio))
            x, y = (w-iw)//2, (h-ih)//2
            self.photo = ImageTk.PhotoImage(im.resize((iw, ih), method), master=c)
            c.create_image(x, y, anchor="nw", image=self.photo)
            self.bounds = x, y, iw, ih
            if frame.changed and not (s and s.area):
                self.outline(frame.changed, "#fa9c00")
        if s and s.area:
            self.outline(s.area, "#098bff")

    def outline(self, area, colour):
        x, y, w, h = self.bounds
        a, b, d, e = area
        self.canvas.create_rectangle(x+a*w/1000, y+b*h/1000, x+d*w/1000, y+e*h/1000,
                                     outline=colour, width=3, tags="box")

    def point(self, event):
        x, y, w, h = self.bounds
        return tuple(max(0, min(1000, round(1000*t))) for t in ((event.x-x)/w, (event.y-y)/h))

    def begin(self, event):
        self.halt()
        if self.bounds and self.selected is not None:
            self.drag = self.point(event)

    def motion(self, event):
        if self.drag is not None and self.bounds:
            a, b = self.drag
            x, y = self.point(event)
            area = min(a, x), min(b, y), max(a, x), max(b, y)
            self.canvas.delete("box")
            self.outline(area, "#098bff")
            return area

    def end(self, event):
        area = self.motion(event)
        self.drag = None
        if area and area[2]-area[0] > 5 and area[3]-area[1] > 5:
            self.steps[self.selected].area = area
            self.changed()
        else:
            self.draw()

    def clear_area(self):
        if self.selected is not None:
            self.steps[self.selected].area = None
            self.changed()

    def save(self):
        self.halt()
        p = filedialog.asksaveasfilename(parent=self.win, title="Save steps only", defaultextension=".json",
                    initialfile="Order-workflow.json", filetypes=[("ClearTerm workflow", "*.json")])
        if p:
            if not p.lower().endswith(".json"):
                return self.status.config(text="Choose a .json file for your workflow.")
            try:
                tr.save(p, self.steps)
            except (ValueError, OSError) as e:
                self.status.config(text=str(e) if isinstance(e, ValueError) else "Could not write here. Choose another folder.")
                return
            self.dirty = False
            self.status.config(text="Saved the labelled steps and boxes. No pictures, timings, PO values or window titles are in the file.")

    def open(self):
        if not self.discard_ok():
            return
        p = filedialog.askopenfilename(parent=self.win, title="Open workflow", filetypes=[("ClearTerm workflow", "*.json")])
        if p:
            try:
                steps = tr.load(p)
            except (ValueError, OSError, RecursionError):
                self.status.config(text="Could not open this workflow. Choose a ClearTerm 3 JSON file.")
                return
            self.reset(tr.Clip(), steps, "Workflow loaded. Review the fields or try Rehearse PO.")

    def rehearsal(self):
        self.halt()
        try:
            tr.rehearse(self.steps, [("TEST", "1")])
        except ValueError as e:
            self.status.config(text=str(e))
            return
        return Rehearsal(self.win, self.steps, self.example_mode)

    def prepare(self):
        if not self.ready:
            self.status.config(text="Go back, pick wIntegrate or the Trade Counter Test Terminal and reopen Order training.")
            return
        from .win.training_source import TerminalSource
        from .win import api
        try:
            source = TerminalSource(self.target[0])
            if api.window_text(source.hwnd) != self.target[1]:
                raise ValueError("The window title has changed. Refresh the window list and select it again.")
        except ValueError as e:
            self.status.config(text=str(e))
            return
        if not self.discard_ok():
            return
        dialog = tk.Toplevel(self.win)
        dialog.title("ClearTerm   /   Record a test line")
        dialog.transient(self.win)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=20)
        frame.pack()
        heading(frame, "Record a test line")
        for text in (self.target[1][:68],
                     "Only use an authorised test session after signing in. Stop before a password, personal details or a real order. Text drawn inside the terminal can include sensitive information.",
                     "ClearTerm checks this window for changes and marks navigation keys such as Tab, Enter and F1–F12. Changing windows pauses recording. Stop before submitting.",
                     "The default replay shows blocks. Readable replay can show everything visible in the selected window. Pictures stay in memory until cleared or closed."):
            ttk.Label(frame, text=text, wraplength=460, foreground=MUTED).pack(anchor="w", pady=6)
        readable = tk.BooleanVar(dialog, False)
        ttk.Checkbutton(frame, text="Keep readable pictures for this test session", variable=readable).pack(anchor="w", pady=8)
        def start():
            choice = readable.get()
            dialog.destroy()
            self.start(source, choice)
        row = ttk.Frame(frame)
        row.pack(anchor="w", pady=(8, 0))
        button(row, "Start recording", start)
        button(row, "Cancel", dialog.destroy)
        dialog.bind("<Escape>", lambda e: dialog.destroy())

    def start(self, source, readable):
        self.reset(tr.Clip(), [], "")
        self.controller = RecordingBar(self.win, source, readable, self.finish)

    def finish(self, clip, reason):
        self.controller = None
        if not reason:
            reason = ("Pick a step, label the field before the key and drag to adjust its blue box. Amber shows changes."
                      if clip.markers else "No keys marked. Move the slider and use Add step here." if clip.frames
                      else "No frames captured. Check the selected window and try again.")
        self.reset(clip, clip.steps(), reason, dirty=bool(clip.markers or clip.frames))


class RecordingBar:
    """Only a visible recording bar drives the short-lived sampler."""
    def __init__(self, editor, source, readable, finished):
        self.editor, self.finished = editor, finished
        self.rec = Recorder(source, readable)
        self.pending, self.last, self.raised = None, None, 0
        self.bar = win = tk.Toplevel(editor)
        win.title("ClearTerm   /   " + ("Readable pictures" if readable else "Masked pictures"))
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.geometry("+20+38")
        win.protocol("WM_DELETE_WINDOW", self.stop)
        self.banner = tk.Label(win, text="Ready", font=("Segoe UI", 10, "bold"), bg=INK, fg="white",
                               width=41, anchor="w", padx=10, pady=5)
        self.banner.pack(fill="x")
        row = ttk.Frame(win, padding=(8, 6, 2, 6))
        row.pack(fill="x")
        self.pause = button(row, "Pause", self.rec.pause)
        self.resume = button(row, "Resume", self.arm)
        button(row, "Stop & review", self.stop)
        win.bind("<Unmap>", self.hidden)
        editor.withdraw()
        win.update_idletasks()
        self.pending = win.after(200, self.begin)

    def hidden(self, event):
        if event.widget == self.bar:
            self.rec.pause("Controls hidden")

    def begin(self):
        self.pending = None
        self.arm()
        self.poll()

    def arm(self):
        if self.bar.winfo_viewable():
            self.rec.arm()
            self.rec.source.activate()

    def poll(self):
        self.pending = None
        r = self.rec
        try:
            if not self.bar.winfo_viewable():
                r.pause("Controls hidden")
            r.tick()
            if r.state == "recording" and time.monotonic() >= self.raised:
                r.source.raise_controls(self.bar.winfo_id())
                self.raised = time.monotonic() + .4
            if r.state == "stopped":
                return self.stop()
            seconds = int(r.elapsed())
            display = (r.state, r.message, seconds, len(r.clip.markers))
            if display != self.last:
                self.last = display
                if r.state == "recording":
                    label = "●  Recording    %02d:%02d    •    %d keys" % (seconds//60, seconds%60, len(r.clip.markers))
                    colour = "#a71e32"
                elif r.state == "waiting":
                    label, colour = r.message, BLUE
                else:
                    label, colour = "Paused   /   " + r.message, "#844209"
                self.banner.config(text=label, bg=colour)
                self.pause.config(state="disabled" if r.state == "paused" else "normal")
                self.resume.config(state="normal" if r.state == "paused" else "disabled")
            self.pending = self.bar.after(12, self.poll)
        except Exception:
            r.stop("Recording stopped. Check that the terminal is visible and try again.")
            self.stop()

    def stop(self):
        if self.pending is not None:
            self.bar.after_cancel(self.pending)
            self.pending = None
        self.rec.stop(self.rec.message if self.rec.state == "stopped" else "")
        self.bar.destroy()
        self.editor.deiconify()
        self.editor.lift()
        self.finished(self.rec.clip, self.rec.message)


class Rehearsal:
    """Read a local document into a reviewable draft. Never execute steps."""
    def __init__(self, parent, steps, example=False):
        self.steps = steps
        self.win = win = popup(parent, "PO rehearsal", 975, 625)
        win.transient(parent)
        win.grab_set()
        panel = ttk.Frame(win, padding=16)
        panel.pack(fill="both", expand=True)
        heading(panel, "PO rehearsal")
        ttk.Label(panel, text="Preview only. Check every code and quantity against the PO. Nothing goes to the terminal.",
                  foreground=BLUE).pack(anchor="w", pady=(3, 12))
        row = ttk.Frame(panel)
        row.pack(fill="x")
        self.import_btn = button(row, "Open PO…", self.browse)
        self.sample_btn = button(row, "Sample PO", self.sample)
        self.preview_btn = button(row, "Preview steps", self.preview)
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        self.status = ttk.Label(panel, foreground=BLUE, wraplength=790)
        self.status.pack(side="bottom", anchor="w", pady=(10, 0))
        self.note = ttk.Label(panel, foreground=MUTED, wraplength=790)
        self.note.pack(side="bottom", anchor="w", pady=(5, 0))
        left = ttk.Frame(panel, width=318)
        left.pack(side="left", fill="y", padx=(0, 12), pady=(12, 0))
        left.pack_propagate(False)
        ttk.Label(left, text="1   Product code and quantity", foreground=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(left, text="Paste two columns or edit a line.", foreground=MUTED).pack(anchor="w", pady=4)
        sb = ttk.Scrollbar(left)
        sb.pack(side="right", fill="y")
        self.lines = tk.Text(left, font=("Consolas", 11), fg=INK, wrap="char", undo=False, padx=6, pady=6,
                             tabs=(189,), width=28, height=8, yscrollcommand=sb.set)
        self.lines.pack(fill="both", expand=True)
        sb.config(command=self.lines.yview)
        self.lines.bind("<<Modified>>", self.modified)
        right = ttk.Frame(panel)
        right.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(right, text="2   Proposed steps", foreground=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 7))
        self.plan = table(right, (("Line", 52, False), ("Field", 123, False), ("Value", 200, True), ("Key", 78, False)))
        self.note.config(text="CSV, TSV, TXT, first worksheet of XLSX, or a text PDF with a simple table. No scanned images.")
        if example:
            self.sample()
            self.preview()

    def reset(self):
        self.plan.delete(*self.plan.get_children())
        self.status.config(text="Review the two columns and choose Preview steps.")

    def modified(self, event=None):
        if self.lines.edit_modified():
            self.lines.edit_modified(False)
            self.reset()

    def put(self, text, note):
        self.lines.delete("1.0", "end")
        self.lines.insert("1.0", text)
        self.lines.edit_modified(False)
        self.reset()
        self.note.config(text=note)

    def sample(self):
        self.put(SAMPLE, "Sample PO with three fictional products.")

    def preview(self):
        self.reset()
        try:
            items = purchase.review(self.lines.get("1.0", "end-1c"))
            plan = tr.rehearse(self.steps, items)
        except ValueError as e:
            self.status.config(text=str(e))
            return
        for i, step in enumerate(plan):
            self.plan.insert("", "end", values=step, tags=("alt",) if i % 2 else ())
        self.status.config(text="%d PO lines   /   %d steps   /   Manual fields still need your input." % (len(items), len(plan)))

    def browse(self):
        name = filedialog.askopenfilename(parent=self.win, title="Choose a local purchase order",
                  filetypes=[("Purchase orders", "*.csv *.tsv *.txt *.xlsx *.pdf")])
        if not name:
            return
        self.put("", "Reading locally…")
        self.status.config(text="")
        self.enable(False)
        result = queue.SimpleQueue()
        def worker():
            try:
                result.put(purchase.read_po(name))
            except Exception:
                # Never include parser messages, filenames, document text or tracebacks in the app log.
                result.put(None)
        threading.Thread(target=worker, daemon=True, name="read-po").start()
        self.win.after(100, self.check, result)

    def enable(self, yes):
        for ctl in (self.import_btn, self.preview_btn, self.sample_btn, self.lines):
            ctl.configure(state="normal" if yes else "disabled")

    def check(self, result):
        if result.empty():
            self.win.after(100, self.check, result)
            return
        self.enable(True)
        answer = result.get()
        if answer is None:
            self.note.config(text="Could not find a reliable table. Try pasting the product code and quantity columns.")
            return
        items, skipped = answer
        self.put("\n".join(c+"\t"+q for c, q in items),
                 f"Proposed {len(items)} lines. Skipped {skipped} other rows, including any notes. Check for missing lines.")


def check_example():
    """Release smoke test inside the packaged exe. Synthetic data, no recording."""
    import openpyxl   # noqa: F401
    import pypdf      # noqa: F401
    from .win.training_source import TerminalSource  # noqa: F401
    root = tk.Tk()
    try:
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args[1])
        editor = Studio(root)
        editor.example()
        root.update()
        assert editor.photo and len(editor.steps) == 2
        editor.jump(True)
        editor.track(2)
        root.update()
        assert editor.selected == 1 and editor.index == 2
        editor.original_btn.invoke()
        root.update()
        assert editor.original.get() and editor.photo
        order = editor.rehearsal()
        root.update()
        assert len(order.plan.get_children()) == 6
        order.lines.insert("end", "\n00123\t2")
        root.update()
        assert not order.plan.get_children()
        order.preview()
        assert len(order.plan.get_children()) == 8
        assert not errors, errors
    finally:
        root.destroy()
    return 0
