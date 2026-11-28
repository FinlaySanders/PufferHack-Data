"""The C tracker (track.c): the sessions of one game through tk_session, its JSON as a dict."""
import ctypes
import json
from tracker.state import session_chain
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


def _first_turn(buf, frames=2000):
    """tracker.state.first_turn with the C front end"""
    t = cfront.process(buf, frames, False).frames.get('turn')
    return next((int(x) for x in t if x > 0), None) if t is not None else None


def run(bufs, version=None, hero=None, wizard=False, ll=False, turns=None, levels=None):
    """bufs: the decompressed sessions in order. Returns (dict of track.c tk_json, skipped {si: first turn})"""
    L = _lib()
    multi = len(bufs) > 1
    firsts = [_first_turn(x) for x in bufs] if multi else [None]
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


class _Props:
    def __init__(self, p):
        self.p = p

    def rows_dict(self):
        return self.p


class _Tracker:
    """the end state reconcile reads, from the C tracker's output"""

    def __init__(self, inv, order, props, conduct):
        from tracker import doname as D
        by = {x['l']: dict(x, d=D.parse(x['t']) if x.get('t') else None) for x in inv or ()}
        self.inv = {l: by[l] for l in order}
        self.props, self.conduct = _Props((props or {}).get('p') or {}), conduct


def track(src, dumplog=None, version=None, hero=None, wizard=False, ll=False, turns=None):
    """tracker.state.track with the whole tracker in C: the same header, rows and summary"""
    import time
    from tracker import state
    t0 = time.time()
    multi = isinstance(src, (list, tuple))
    bufs = [cfront.read_bytes(x) if isinstance(x, str) else x for x in (src if multi else [src])]
    lt = cfront.CLevels()
    c, skipped = run(bufs, version, hero, wizard, ll, turns, lt)
    t1 = time.time()
    lt.sync()
    for s, f, text in c['lvmsgs']:
        lt.add_messages(s, ({'f': f, 'text': text},))
    tl = state.Timeline()
    tl.rows = rows = c['rows']
    kept = iter(c['sessions'])
    sessions = [{'skipped': skipped[si]} if si in skipped else next(kept) for si in range(len(bufs))]
    k0 = c['sessions'][0]
    tl.header = {'schema': 1, 'source': src if isinstance(src, str) else None, 'interface': k0['interface'], 'rows': k0['rows'],
                 'cols': k0['cols'], 'version': c['version'], 'hero': c['hero'], 'frames': sum(x['frames'] for x in c['sessions'])}
    if multi:
        tl.header['sessions'] = sessions
    lt.classify()
    state._annotate_levels(rows, lt)
    last = {}
    for r in rows:
        for k in ('inv', 'props'):
            if k in r:
                last[k] = r[k]
    tl.summary = {'hero': dict(c['hero']), 'turns': len(rows), 'final_turn': rows[-1]['turn'] if rows else None,
                  'final_stats': rows[-1]['stats'] if rows else None, 'final_inv': last.get('inv'), 'final_props': last.get('props')}
    for k in ('conduct', 'disco', 'called', 'spells', 'final_identified', 'final_contents', 'final_attributes', 'luck_obs', 'end_f',
              'disco_doubt', 'messages', 'windows', 'panels'):
        tl.summary[k] = c[k]
    tl.summary['levels'] = lt.summary()
    tl.summary['sec'] = {'frames': round(t1 - t0, 3), 'state': round(time.time() - t1, 3)}
    tl.tracker = _Tracker(c['end_inv'], c['inv_order'], last.get('props'), c['conduct'])
    if dumplog:
        from tracker import reconcile
        rec = reconcile.reconcile(tl.tracker, tl, dumplog)
        tl.summary['reconcile'] = rec
        tl.summary['annotated_items'] = reconcile.annotate(rows, rec['identities'])
    return tl
