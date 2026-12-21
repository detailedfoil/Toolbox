"""A short, explicitly started session. No text input, clipboard or global hook.
The UI owns the sampling timer and the visible stop control. A separate worker
captures only that client so slow drawing never blocks the stop control.
"""
import threading
import time

from .training import Clip, MAX_SECONDS
from .wintegrate import is_target


def allowed(title):
    return (title == "Trade Counter Test Terminal" or is_target(title)) and not any(
        w in title.casefold() for w in ("log in", "login", "logon", "sign in", "password", "passcode", "pin entry"))


class Recorder:
    def __init__(self, source, readable=False, clock=time.monotonic):
        self.source = source
        self.clock = clock
        self.clip = Clip(readable)
        self.state = "paused"
        self.message = ""
        self.started = clock()
        self._generation = 0
        self._held = set()
        self._worker = None
        self._result = None
        self._next = 0

    def elapsed(self):
        return max(0., self.clock() - self.started)

    def arm(self):
        if self.state == "stopped":
            return
        self._generation += 1
        self._armed = self.clock()
        self._next = 0
        self.clip.boundary()
        self.state, self.message = "waiting", "Click the selected terminal"

    def pause(self, reason="Paused"):
        if self.state != "stopped":
            self._generation += 1
            self.state, self.message = "paused", reason
            self.clip.forget_signature()
            self._result = None

    def stop(self, reason=""):
        self.pause()
        self.state, self.message = "stopped", reason

    def _capture(self, token, at):
        image = None
        try:
            if token == self._generation and self.source.foreground():
                image = self.source.picture()
                if not self.source.foreground():
                    image = None
        except Exception:
            image = None
        if token == self._generation:
            self._result = token, at, image

    def tick(self):
        if self.state == "stopped":
            return
        if self.elapsed() >= MAX_SECONDS or self.clip.full():
            self.stop("Recording limit reached. Review the steps captured so far.")
            return
        if self.state == "paused":
            return
        if not self.source.valid():
            self.stop("The selected window changed or closed.")
            return
        if not self.source.foreground():
            if self.state == "recording":
                self.pause("Focus changed")
            elif self.clock() - self._armed > 15:
                self.pause("Waiting timed out")
            return
        if not self.source.safe():
            self.pause("Protected window")
            return
        down = self.source.navigation()
        if not self.source.foreground():
            self.pause("Focus changed")
            return
        if self.state == "waiting":
            self._held = set(down)  # a key held while switching windows is not an action
            self.state, self.message = "recording", ""
        for key in down:
            if key not in self._held:
                self.clip.mark(key, self.elapsed())
                self._next = 0
        self._held = set(down)
        if self._worker and self._worker.is_alive():
            if self.clock() - self._sent > 3:
                self.pause("Window unresponsive")
            return
        if self._result is not None:
            token, at, picture = self._result
            self._result = None
            if token == self._generation:
                if picture is None:
                    self.pause("Capture unavailable")
                    return
                self.clip.add(picture, at)
        if self.clock() >= self._next:
            self._sent = self.clock()
            self._next = self._sent + .16
            self._worker = threading.Thread(target=self._capture, args=(self._generation, self.elapsed()),
                                            daemon=True, name="training-frame")
            self._worker.start()
