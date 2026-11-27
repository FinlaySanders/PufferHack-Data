"""Swap the C front end into tracker.state.track: import ctrack.fast before tracking."""
import tracker.frames as F
import tracker.levels as L
from . import cfront

py_process, py_levels = F.process, L.LevelTracker


def on():
    F.process = lambda src, levels=None, max_frames=None, capture=True: cfront.process(src, max_frames, capture, levels)
    L.LevelTracker = cfront.CLevels


def off():
    F.process, L.LevelTracker = py_process, py_levels


on()
