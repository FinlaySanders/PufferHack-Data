"""tracker/src/rx.c against Python `re`: match, search and fullmatch of every tracker pattern (tracker/patterns.txt and the
catalogue's, as gen_rx.py compiles them) on every text of tests/data/messages.txt.gz (the messages, window and panel lines
of 32 games) and tests/data/names.txt.gz, all group spans."""
import ctypes
import gzip
import multiprocessing as mp
import os
import random
import re
import re._parser as sp
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tracker'))
sys.path.insert(0, ROOT)
import gen_rx  # noqa: E402
from tracker.binding import encode, lib  # noqa: E402


def texts():
    out = set()
    for f in ('messages', 'names'):
        out |= set(gzip.open(os.path.join(ROOT, 'tests/data/%s.txt.gz' % f), 'rt', encoding='utf-8').read().split('\n'))
    return sorted(t for t in out if encode(t) is not None)


def examples(rx, rnd):
    """texts built from the pattern itself, so that every pattern has matches and near misses in the test"""
    def gen(seq):
        out = ''
        for op, av in seq:
            op = str(op)
            if op == 'LITERAL':
                out += chr(av)
            elif op in ('ANY', 'NOT_LITERAL'):
                out += rnd.choice('aZ 3.')
            elif op == 'IN':
                ok = [c for c in 'abcxyzABCXYZ0123456789 $#-+_.,:;!?()' if re.fullmatch(to_class(av), c)]
                out += rnd.choice(ok) if ok else ''
            elif op == 'SUBPATTERN':
                out += gen(av[3])
            elif op == 'BRANCH':
                out += gen(rnd.choice(av[1]))
            elif op in ('MAX_REPEAT', 'MIN_REPEAT'):
                for _ in range(rnd.randint(av[0], min(av[1], av[0] + 3))):
                    out += gen(av[2])
        return out

    def to_class(av):
        out = ''
        for op, a in av:
            op = str(op)
            out += '^' if op == 'NEGATE' else re.escape(chr(a)) if op == 'LITERAL' else \
                '%s-%s' % (re.escape(chr(a[0])), re.escape(chr(a[1]))) if op == 'RANGE' else gen_rx.CATEGORY[str(a)]
        return '[%s]' % out
    out = set()
    for _ in range(12):
        t = gen(sp.parse(rx.pattern, rx.flags))
        k = rnd.randint(0, len(t))
        out |= {t, 'x' + t, t + ' y', t[:k], t[k:], t[:k] + t[k + 1:], t + t}
    return out


_RUN = {}  # the texts and patterns of the run, set before the workers fork


def check(k):
    """pattern k in every mode on every text: (differences, matches, whether search matched anything)"""
    L, (name, rx), ts, buf = lib(), _RUN['pats'][k], _RUN['ts'], _RUN['buf']
    assert L.rx_name(k).decode() == name and L.rx_ngroups(k) == rx.groups
    w = 2 * (rx.groups + 1)
    none = [-1] * w
    bad, hits, found = [], 0, False
    for mode, fn in enumerate((rx.match, rx.search, rx.fullmatch)):
        p = L.rx_test(k, buf, len(buf), mode)
        got = p[:len(ts) * w]
        L.rx_free(p)
        for i, t in enumerate(ts):
            m = fn(t)
            want = [x for g in m.regs for x in g] if m else none
            hits += m is not None
            found |= m is not None and mode == 1
            if got[i * w:(i + 1) * w] != want:
                bad.append((name, ('match', 'search', 'fullmatch')[mode], t, got[i * w:(i + 1) * w], want))
    return bad, hits, found


def test_rx():
    L = lib()
    L.rx_name.restype = ctypes.c_char_p
    L.rx_test.restype = ctypes.POINTER(ctypes.c_int32)
    L.rx_test.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int64, ctypes.c_int]
    L.rx_free.argtypes = [ctypes.c_void_p]
    rnd = random.Random(0)
    pats = gen_rx.patterns()
    ts = sorted(set(texts()).union(*(examples(rx, rnd) for _, rx in pats)))
    ts = [t for t in ts if encode(t) is not None and '\n' not in t]
    _RUN.update(pats=pats, ts=ts, buf=b'\n'.join(encode(t) for t in ts))
    assert L.rx_count() == len(pats)
    with mp.get_context('fork').Pool(min(8, os.cpu_count() or 1)) as pool:
        res = pool.map(check, range(len(pats)), chunksize=4)
    bad = [x for b, _, _ in res for x in b]
    assert not bad, '%d differ, first: %r' % (len(bad), bad[:5])
    nohit = [name for (name, _), (_, _, found) in zip(pats, res) if not found]
    assert not nohit, nohit
    assert sum(h for _, h, _ in res) > 100000
