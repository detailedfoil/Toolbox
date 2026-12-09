"""One screenshot in, one tidy picture out: reader -> layout -> renderer, with the shortcuts that keep
it cheap (an unchanged screenshot is not read again)."""
import time

import numpy as np

from .layout import analyse
from .ocr import Reader
from .render import Renderer, Style


class Pipeline:
    def __init__(self, style=None, sources=None):
        self.reader = Reader(sources)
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
        key = (rgb.shape, hash(rgb[::3, ::3].tobytes()))
        if key == self.last_key and self.last_img is not None:
            self.last_ms = (time.perf_counter() - t) * 1000
            return self.last_img
        screen = self.reader.read(rgb)
        page = analyse(screen, self.memory) if screen.grid is not None and screen.readable else None
        img = self.renderer.render(page, screen, rgb.shape[1], rgb.shape[0])
        self.last_key, self.last_img, self.last_page, self.last_screen = key, img, page, screen
        self.last_ms = (time.perf_counter() - t) * 1000
        return img
