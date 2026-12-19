"""One screenshot in, one tidy picture out: reader -> layout -> renderer, with the shortcuts that keep
it cheap (an unchanged screenshot is not read again)."""
import time

import numpy as np
from PIL import Image

from . import wintegrate

from .layout import analyse
from .ocr import Reader
from .render import Renderer, Style


class Pipeline:
    def __init__(self, style=None, sources=None, learner=None, host=False):
        self.host = host
        self.reader = Reader(sources, learner=learner)
        self.reader.wintegrate = host
        self.renderer = Renderer(style or Style())
        self.memory = {}
        self.last_key = None
        self.last_img = None
        self.last_ms = 0.0
        self.last_page = None
        self.last_screen = None

    def set_style(self, style):
        self.renderer = Renderer(style)
        self.last_key = None

    def process(self, rgb):
        """The overlay picture (a PIL image the size of `rgb`) for a terminal screenshot (H x W x 3)."""
        t = time.perf_counter()
        # the very same picture as last time: nothing to do (an exact check, quicker than a hash)
        key = self.last_key
        if key is None or key.shape != rgb.shape or not np.array_equal(key, rgb):
            key = rgb.copy()
        elif self.last_img is not None:
            self.last_ms = (time.perf_counter() - t) * 1000
            return self.last_img
        x, y, right, bottom = (wintegrate.viewport(key) if self.host else
                               (0, 0, key.shape[1], key.shape[0]))
        screen = self.reader.read(key[y:bottom, x:right])
        page = analyse(screen, self.memory) if screen.grid is not None and screen.readable else None
        img = self.renderer.render(page, screen, right - x, bottom - y)
        if img.size != (rgb.shape[1], rgb.shape[0]):
            # Keep native client controls in their original positions.
            outer = Image.fromarray(key)
            outer.paste(img, (x, y))
            img = outer
        self.last_key, self.last_img, self.last_page, self.last_screen = key, img, page, screen
        self.last_ms = (time.perf_counter() - t) * 1000
        return img
