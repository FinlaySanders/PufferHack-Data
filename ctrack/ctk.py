"""The C tracker (track.c): the sessions of one game through tk_session, its JSON as a dict."""
import ctypes
import json
from tracker.state import first_turn, session_chain
from . import cfront


def _lib():
    L = cfront.lib()
    if not getattr(L, '_tk', 0):
        L.tk_new.restype = ctypes.c_void_p
        L.tk_new.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int] + [ctypes.c_char_p] * 4
        L.tk_session.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int64, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        L.tk_json.restype = ctypes.c_void_p
        L.tk_json.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int64)]
        L.tk_free.argtypes = [ctypes.c_void_p]
        L._tk = 1
    return L


def run(bufs, version=None, hero=None, wizard=False, ll=False, turns=None, levels=None):
    """bufs: the decompressed sessions in order. Returns (dict of track.c tk_json, skipped {si: first turn})"""
    L = _lib()
    multi = len(bufs) > 1
    firsts = [first_turn(x) for x in bufs] if multi else [None]
    keep = session_chain(firsts, turns)
    e = lambda s: (s or '').encode()
    hero = hero or {}
    h = L.tk_new(e(version), int(wizard), int(ll), e(hero.get('role')), e(hero.get('race')), e(hero.get('gender')), e(hero.get('align')))
    try:
        for si, b in enumerate(bufs):
            if si not in keep:
                continue
            if levels is not None:
                levels.new_session(si)
            L.tk_session(h, b, len(b), levels.h if levels is not None else None, si, int(multi))
        n = ctypes.c_int64()
        p = L.tk_json(h, ctypes.byref(n))
        d = json.loads(ctypes.string_at(p, n.value))
    finally:
        L.tk_free(h)
    return d, {si: firsts[si] for si in range(len(bufs)) if si not in keep}
