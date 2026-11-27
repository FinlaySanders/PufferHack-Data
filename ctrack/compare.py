"""C front end against the Python one, game by game: compare.py GAME_DIR..."""
import glob
import os
import sys
import time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import frames as F
from tracker.levels import LevelTracker
from tracker.ttyrec import read_bytes
from ctrack import cfront as C

NONE = -99999


def diff(a, b, path=''):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in list(a) + [k for k in b if k not in a]:
            if k not in a or k not in b:
                return '%s.%s only in %s' % (path, k, 'py' if k in a else 'c')
            r = diff(a[k], b[k], path + '.' + str(k))
            if r:
                return r
        if list(a) != list(b):
            return '%s key order %s vs %s' % (path, list(a), list(b))
        return None
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        for i, (x, y) in enumerate(zip(a, b)):
            r = diff(x, y, '%s[%d]' % (path, i))
            if r:
                return r
        return None if len(a) == len(b) else '%s len %d vs %d' % (path, len(a), len(b))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return None if a is not None and b is not None and a.shape == b.shape and (a == b).all() else path + ' array'
    return None if a == b and type(a) == type(b) else '%s: %r vs %r' % (path, a, b)


def game(d, only=None):
    srcs = sorted(glob.glob(os.path.join(d, '*.ttyrec*')))
    lp, lc = LevelTracker(), C.CLevels()
    tp = tc = 0.0
    for si, s in enumerate(srcs):
        if only is not None and si > only:
            break
        buf = read_bytes(s)
        lp.new_session(si)
        lc.new_session(si)
        t0 = time.time()
        a = F.process(buf, levels=lp)
        t1 = time.time()
        b = C.process(buf, levels=lc)
        tc += time.time() - t1
        tp += t1 - t0
        a.meta.pop('sec', None)
        fa = {k: np.where(v == None, NONE, v).astype(np.int64) if v.dtype == object else np.asarray(v, np.int64) for k, v in a.frames.items()}
        for name, x, y in (('meta', a.meta, b.meta), ('frames', fa, b.frames), ('status', a.status, b.status),
                           ('messages', a.messages, b.messages), ('windows', a.windows, b.windows),
                           ('panels', a.panels, b.panels), ('events', a.events, b.events),
                           ('nodes', lp.nodes, lc.nodes), ('trans', lp.trans, lc.trans)):
            r = diff(x, y, name)
            if r:
                return '%s s%d %s' % (os.path.basename(d), si, r), tp, tc
    return None, tp, tc


if __name__ == '__main__':
    bad = 0
    TP = TC = 0.0
    for d in sys.argv[1:]:
        r, tp, tc = game(d)
        TP += tp
        TC += tc
        if r:
            bad += 1
            print(r, flush=True)
    print('games %d bad %d py %.1fs c %.1fs' % (len(sys.argv) - 1, bad, TP, TC))
