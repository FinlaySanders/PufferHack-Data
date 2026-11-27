"""C front end (frames.c) behind the tracker.frames.process interface."""
import ctypes
import json
import os
import numpy as np
from tracker import frames as F
from tracker.levels import LevelTracker
from tracker.ttyrec import read_bytes

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ('t', 'rec', 'turn', 'turn_seen', 'status_ok', 'win', 'more', 'kind') + F.STATUS_KEYS


class CtOut(ctypes.Structure):
    _fields_ = [('nframes', ctypes.c_int64), ('cols', ctypes.POINTER(ctypes.c_int64)), ('json', ctypes.c_void_p),
                ('json_len', ctypes.c_int64)]


_L = None


def lib():
    global _L
    if _L is None:
        _L = ctypes.CDLL(os.path.join(HERE, 'libctrack.so'))
        _L.ct_process.restype = ctypes.POINTER(CtOut)
        _L.ct_process.argtypes = [ctypes.c_char_p, ctypes.c_int64, ctypes.c_int64, ctypes.c_int, ctypes.c_void_p]
        _L.ct_free.argtypes = [ctypes.POINTER(CtOut)]
        _L.lv_new.restype = ctypes.c_void_p
        _L.lv_free.argtypes = [ctypes.c_void_p]
        _L.lv_new_session.argtypes = [ctypes.c_void_p, ctypes.c_int]
        _L.lv_export.restype = ctypes.c_char_p
        _L.lv_export.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int64)]
    return _L


class CLevels(LevelTracker):
    """level tracking state lives in C; nodes and trans are read back by sync()"""

    def __init__(self):
        super().__init__()
        self.h = lib().lv_new()

    def __del__(self):
        if getattr(self, 'h', None):
            lib().lv_free(self.h)
            self.h = None

    def new_session(self, s):
        self.s = s
        lib().lv_new_session(self.h, s)

    def sync(self):
        p, n = ctypes.c_void_p(), ctypes.c_int64()
        d = json.loads(lib().lv_export(self.h, ctypes.byref(p), ctypes.byref(n)))
        maps = np.frombuffer(ctypes.string_at(p, n.value), np.uint8) if n.value else np.zeros(0, np.uint8)
        self.nodes = []
        for x in d['nodes']:
            m = x['map']
            x['map'] = maps[m[2]:m[2] + m[0] * m[1]].reshape(m[0], m[1]).copy() if m else None
            x['first'] = tuple(x['first'])
            self.nodes.append(x)
        self.trans = [tuple(x) for x in d['trans']]


def process(src, max_frames=None, capture=True, levels=None):
    buf = read_bytes(src) if isinstance(src, str) else src
    o = lib().ct_process(buf, len(buf), max_frames or 0, int(capture), levels.h if levels is not None else None)
    g = F.Game()
    n = o.contents.nframes
    if o.contents.json:
        a = np.ctypeslib.as_array(o.contents.cols, (len(COLS), n)).copy() if n else np.zeros((len(COLS), 0), np.int64)
        d = json.loads(ctypes.string_at(o.contents.json, o.contents.json_len))
        g.meta = d['meta']
        g.frames = {k: a[i] for i, k in enumerate(COLS)}
        g.status = [(f, st, p) for f, st, p in d["status"]]
        g.messages, g.windows, g.panels, g.events = d['messages'], d['windows'], d['panels'], d['events']
        for w in g.windows:
            w['box'] = tuple(w['box'])
    lib().ct_free(o)
    if levels is not None:
        levels.sync()
    return g
