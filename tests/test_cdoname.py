"""ctrack/doname.c against tracker/doname.py: every function on every text of tests/names.txt.gz (the texts the
tracker handed to doname on 32 games) and on every object, appearance and artifact name, singular and plural."""
import ctypes
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ctrack import cfront  # noqa: E402
from tracker import doname as D  # noqa: E402
from tracker.ttyrec import _CP437  # noqa: E402

_ENC = {c: 128 + i for i, c in enumerate(_CP437)}


def encode(text):
    """screen text -> the bytes it was decoded from, None when it has a character no screen byte gives"""
    try:
        return bytes(ord(c) if ord(c) < 128 else _ENC[c] for c in text)
    except KeyError:
        return None


def texts():
    out = set(gzip.open(os.path.join(ROOT, 'tests/names.txt.gz'), 'rt', encoding='utf-8').read().split('\n'))
    o = D.objdata()
    for n in list(o['by_name']) + list(o['by_desc']) + list(o['arti']):
        out |= {n, D.makeplural(n), '2 ' + D.makeplural(n), 'a cursed -1 ' + n, 'pair of ' + n, n + ' named x'}
    return sorted(t for t in out if encode(t) is not None and '\n' not in t)


def py_dump(text):
    d = D._parse1(text)
    x = D.obj_lookup(d['base'])
    return {'parse': d, 'render': D.render(d), 'render0': D.render(d, False), 'strip': D.strip_article(text),
            'singular': D.makesingular(d['base']), 'plural': D.makeplural(d['base']),
            'singular_text': D.makesingular(text), 'plural_text': D.makeplural(text), 'key': list(D.key(d)),
            'base_key': list(D.base_key(d)), 'obj': x and x['otyp'], 'types': [t['otyp'] for t in D.types_for(d['base'])],
            'cls': D.classify(d['base']), 'nle': D.nle_otyp(d['base'])}


def c_dump(ts):
    L = cfront.lib()
    L.dn_dump_lines.restype = ctypes.c_void_p
    L.dn_dump_lines.argtypes = [ctypes.c_char_p, ctypes.c_int64, ctypes.POINTER(ctypes.c_int64)]
    L.dn_free.argtypes = [ctypes.c_void_p]
    buf, n = b'\n'.join(encode(t) for t in ts), ctypes.c_int64()
    p = L.dn_dump_lines(buf, len(buf), ctypes.byref(n))
    out = ctypes.string_at(p, n.value).decode('utf-8')
    L.dn_free(p)
    return [json.loads(x) for x in out.split('\n')[:-1]]


def test_doname():
    ts = texts()
    got = c_dump(ts)
    assert len(got) == len(ts)
    bad = [(t, k, g[k], w[k]) for t, g in zip(ts, got) for w in [json.loads(json.dumps(py_dump(t)))] for k in w
           if g.get(k) != w[k]]
    assert not bad, '%d of %d differ, first: %r' % (len(bad), len(ts), bad[:5])
    assert len(ts) > 5000
