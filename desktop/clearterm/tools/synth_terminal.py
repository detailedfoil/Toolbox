"""Kept for the tools in this folder: the synthetic terminal lives in clearterm/synth.py."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from clearterm.synth import *  # noqa: E402,F401,F403
from clearterm.synth import SCREENS, draw, truth  # noqa: E402,F401
