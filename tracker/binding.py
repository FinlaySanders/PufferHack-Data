"""The C tracker from Python, for the tests and the generator tools: build/libtracker.so through ctypes (`make` builds
it). track() and states() run a game the way build/phtrack does; process() and status() are the frame layer and the
status parser; doname() the item-name grammar; Terminal and decode() the terminal emulator (tracker/src/vt.c)."""
import bz2
import ctypes
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATTR_BOLD, ATTR_DIM, ATTR_UL, ATTR_BLINK, ATTR_REV, ATTR_INVIS, ATTR_DEC, ATTR_WIDE = 1, 2, 4, 8, 16, 32, 64, 128
COL_DEFAULT = 255
CP437 = bytes(range(128, 256)).decode('cp437')
FRAME_COLS = ('t', 'rec', 'turn', 'turn_seen', 'status_ok', 'win', 'more', 'kind', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'hp',
              'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp', 'hd', 'gold', 'depth', 'score')
_L = None


class S(ctypes.Structure):
    _fields_ = [('p', ctypes.c_void_p), ('n', ctypes.c_int)]


class CtOut(ctypes.Structure):
    _fields_ = [('nframes', ctypes.c_int64), ('cols', ctypes.POINTER(ctypes.c_int64)), ('json', ctypes.c_void_p),
                ('json_len', ctypes.c_int64)]


def lib():
    global _L
    if _L is None:
        L = ctypes.CDLL(os.path.join(ROOT, 'build', 'libtracker.so'))
        P, I64 = ctypes.c_void_p, ctypes.c_int64
        L.ct_track.restype = P
        L.ct_track.argtypes = [P, P, ctypes.c_int, ctypes.c_char_p, I64, ctypes.POINTER(I64)]
        L.ct_process.restype = ctypes.POINTER(CtOut)
        L.ct_process.argtypes = [ctypes.c_char_p, I64, I64, ctypes.c_int, P]
        L.ct_free.argtypes = [ctypes.POINTER(CtOut)]
        L.ct_status.restype = P
        L.ct_status.argtypes = [ctypes.POINTER(S), ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(I64)]
        L.ct_size.argtypes = [ctypes.c_char_p, I64, P, P, P]
        L.vt_new.restype = P
        L.vt_new.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        L.vt_free.argtypes = [P]
        L.vt_write.restype = ctypes.c_uint64
        L.vt_write.argtypes = [P, ctypes.c_char_p, ctypes.c_size_t]
        L.vt_snapshot.argtypes = [P, P, P, P, P]
        L.vt_cursor.argtypes = [P, P]
        L.vt_decode.restype = I64
        L.vt_decode.argtypes = [P, ctypes.c_char_p, I64, P, P, ctypes.c_int, I64, I64, P, P, P, P, P, P, P, P]
        _L = L
    return _L


def read(src):
    """a recording: a path (bz2 or plain) or its bytes"""
    if isinstance(src, (bytes, bytearray)):
        return bytes(src)
    raw = open(src, 'rb').read()
    return bz2.decompress(raw) if raw[:3] == b'BZh' else raw


XLOG = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk',
        'Pri': 'Priest', 'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard',
        'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc', 'Mal': 'male', 'Fem': 'female',
        'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}


def hero_from_xlog(s):
    """'Val,Dwa,Fem,Law' (xlogfile role, race, gender0, align0) -> track(hero=...)"""
    f = (s.split(',') + [''] * 4)[:4]
    return {k: XLOG.get(v, v or None) for k, v in zip(('role', 'race', 'gender', 'align'), f)}


class Props:
    def __init__(self, st):
        self.p = ((st or {}).get('rows') or {}).get('p') or {}
        self.timed = (st or {}).get('timed') or {}

    def rows_dict(self):
        return self.p


class Tracker:
    """the tracker as the game ended: inv (letter -> item, in the order the letters were taken), disco, conduct, props,
    pending (the prompts still open), end_f"""

    def __init__(self, t):
        by = {x['l']: x for x in t['end_inv'] or ()}
        self.inv = {l: by[l] for l in t['inv_order'] or '' if l in by}
        self.disco, self.conduct, self.end_f = t['disco'] or {}, t['conduct'] or {}, t['end_f']
        self.props = Props(t['end_props'])
        self.pending = [None] * (t['end_pending'] or 0)


class Timeline:
    def __init__(self, d):
        if 'error' in d:
            raise RuntimeError(d['error'])
        self.header, self.rows, self.summary = d['header'], d['rows'], d['summary']
        self.tracker = Tracker(d['tracker'])
        self.probes = d['probes']


def track(src, dumplog=None, version=None, hero=None, wizard=False, ll=False, turns=None, probes=()):
    """one game (a recording, or the sessions of one game in order) through the C tracker"""
    bufs = [read(x) for x in (src if isinstance(src, (list, tuple)) else [src])]
    arr = (ctypes.c_char_p * len(bufs))(*bufs)
    lens = (ctypes.c_int64 * len(bufs))(*map(len, bufs))
    opts = {'version': version, 'wizard': wizard, 'll': ll, 'turns': turns, 'dump': dumplog, 'probes': list(probes),
            **{k: v for k, v in (hero or {}).items() if v}}
    o = json.dumps(opts).encode()
    n = ctypes.c_int64()
    p = lib().ct_track(ctypes.cast(arr, ctypes.c_void_p), ctypes.cast(lens, ctypes.c_void_p), len(bufs), o, len(o), ctypes.byref(n))
    return Timeline(json.loads(ctypes.string_at(p, n.value)))


def bundle(d, **kw):
    """a bundle (ingest.py: game.json, the recordings of its sessions, dump.txt) tracked as phtrack tracks it"""
    g = json.load(open(os.path.join(d, 'game.json')))
    dump = os.path.join(d, 'dump.txt')
    hero = hero_from_xlog(','.join(g.get(k) or '' for k in ('role', 'race', 'gender0', 'align0')))
    return track([os.path.join(d, s) for s in g['sessions']], dumplog=dump if os.path.exists(dump) else None,
                 version=g.get('version'), hero=hero, ll=True, turns=g.get('turns'), **kw)


def states(src, frames, **kw):
    """{frame: the tracker after every event of that frame}: inv (letter -> (text, quan, worn, k, u)), props, timed,
    conduct, disco, pending; and the Timeline"""
    tl = track(src, probes=sorted(set(frames)), **kw)
    out = {}
    for p in tl.probes:
        pr = Props(p['props'])
        out.setdefault(p['f'], {'inv': {x['l']: (x.get('t'), x.get('q'), tuple(x.get('w') or ()), x.get('k'), x.get('u'))
                                        for x in p['inv']},
                                'inv_rows': p['inv'], 'props': pr.p, 'timed': pr.timed, 'conduct': p['conduct'],
                                'disco': p['disco'], 'pending': p['pending'], 'end_f': p['end_f']})
    return out, tl


class Game:
    """the frame layer's output for one recording (frames.c)"""

    def __init__(self, d, cols):
        self.meta, self.frames = d.get('meta', {}), cols
        self.status = [tuple(x) for x in d.get('status', ())]
        self.messages, self.windows, self.panels, self.events = d['messages'], d['windows'], d['panels'], d['events']


def process(src, max_frames=0, capture=True):
    buf = read(src)
    o = lib().ct_process(buf, len(buf), max_frames or 0, int(capture), None)
    try:
        n = o.contents.nframes
        if not o.contents.json:
            return Game({'messages': [], 'windows': [], 'panels': [], 'events': []}, {})
        a = np.ctypeslib.as_array(o.contents.cols, (len(FRAME_COLS), n)).copy() if n else np.zeros((len(FRAME_COLS), 0), np.int64)
        d = json.loads(ctypes.string_at(o.contents.json, o.contents.json_len))
        return Game(d, {k: a[i] for i, k in enumerate(FRAME_COLS)})
    finally:
        lib().ct_free(o)


def status(lines, edge=None):
    """the status lines parsed (frames.c status_parse); edge[i]: line i reaches the screen's right edge, so its last token
    may be cut"""
    bs = [x.encode('latin-1') if isinstance(x, str) else x for x in lines]
    keep = [ctypes.create_string_buffer(b, len(b)) for b in bs]
    arr = (S * len(bs))(*[S(ctypes.cast(k, ctypes.c_void_p), len(b)) for k, b in zip(keep, bs)])
    n = ctypes.c_int64()
    p = lib().ct_status(arr, len(bs), bytes(map(bool, edge)) if edge else None, ctypes.byref(n))
    return json.loads(ctypes.string_at(p, n.value))


def _ptr(a):
    return None if a is None else a.ctypes.data


class Terminal:
    def __init__(self, rows=24, cols=80, utf8=False):
        self.rows, self.cols = rows, cols
        self.v = lib().vt_new(rows, cols, int(utf8))

    def __del__(self):
        if getattr(self, 'v', None):
            lib().vt_free(self.v)
            self.v = None

    def feed(self, data):
        return lib().vt_write(self.v, data, len(data))

    def snapshot(self):
        ch, at, fg, bg = (np.empty((self.rows, self.cols), np.uint8) for _ in range(4))
        lib().vt_snapshot(self.v, _ptr(ch), _ptr(at), _ptr(fg), _ptr(bg))
        return ch, at, fg, bg

    def cursor(self):
        out = np.zeros(7, np.int32)
        lib().vt_cursor(self.v, _ptr(out))
        return dict(zip(('row', 'col', 'visible', 'wrapnext', 'alt', 'top', 'bot'), out.tolist()))

    def text(self):
        ch, at, _, _ = self.snapshot()
        return screen_text(ch, at)


def screen_text(chars, attrs):
    """row strings: a DEC cell as its letter, a byte >= 128 as its CP437 character"""
    return [''.join(chr(b) if b < 128 or a & ATTR_DEC else CP437[b - 128] for b, a in zip(r, ar)) for r, ar in zip(chars, attrs)]


class Frames:
    def __init__(self, t, chars, attrs, cursor, rec, fg=None, bg=None):
        self.t, self.chars, self.attrs, self.cursor, self.rec, self.fg, self.bg = t, chars, attrs, cursor, rec, fg, bg

    def __len__(self):
        return len(self.t)

    def text(self, i):
        return screen_text(self.chars[i], self.attrs[i])


def size(buf):
    """(rows, cols, utf8): the screen a recording needs (frames.c ct_size)"""
    r, c, u = (ctypes.c_int() for _ in range(3))
    lib().ct_size(buf, len(buf), ctypes.byref(r), ctypes.byref(c), ctypes.byref(u))
    return r.value, c.value, bool(u.value)


def decode(buf, rows=None, cols=None, mode='settled', gap_ms=5.0, chunk=4096):
    """the frames of a recording as the emulator gives them (vt_decode): every record (mode 'all') or the settled ones;
    the screen size is inferred when not given"""
    r, c, utf8 = size(buf)
    rows, cols = rows or r, cols or c
    v = Terminal(rows, cols, utf8)
    off, rec = np.zeros(1, np.int64), np.zeros(1, np.int64)
    ch, at, fg, bg = (np.empty((chunk, rows, cols), np.uint8) for _ in range(4))
    ts, cur, ri, ev = np.empty(chunk, np.int64), np.empty((chunk, 3), np.int32), np.empty(chunk, np.int64), np.empty(chunk, np.uint64)
    out = []
    while off[0] + 12 <= len(buf):
        k = lib().vt_decode(v.v, buf, len(buf), _ptr(off), _ptr(rec), {'all': 0, 'settled': 1}[mode], int(gap_ms * 1000), chunk,
                            _ptr(ch), _ptr(at), _ptr(fg), _ptr(bg), _ptr(ts), _ptr(cur), _ptr(ri), _ptr(ev))
        if k == 0:
            break
        out.append((ts[:k].copy(), ch[:k].copy(), at[:k].copy(), cur[:k].copy(), ri[:k].copy(), fg[:k].copy(), bg[:k].copy()))
    if not out:
        z = np.zeros((0, rows, cols), np.uint8)
        return Frames(np.zeros(0, np.int64), z, z, np.zeros((0, 3), np.int32), np.zeros(0, np.int64))
    return Frames(*(np.concatenate(x) for x in zip(*out)))


def _text_call(fn, text):
    b = (encode(text) or text.encode('latin-1', 'replace')) if isinstance(text, str) else text  # the screen's bytes: cp437 above 0x7F
    f = getattr(lib(), fn)
    f.restype = ctypes.c_void_p
    f.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int64)]
    n = ctypes.c_int64()
    p = f(b, len(b), ctypes.byref(n))
    return json.loads(ctypes.string_at(p, n.value))


def split_parts(text):
    """one message line -> the messages it joins (frames.c)"""
    return _text_call('ct_split_parts', text)


def complete_cut(text):
    """a panel row cut at the window edge -> (completed text, whether the suffix is known) (doname.c)"""
    return tuple(_text_call('ct_complete_cut', text))


def expand_letters(text):
    """a prompt's letters -> (letters, whether '-' (hands) is offered) (windows.c)"""
    lets, hands = _text_call('ct_expand_letters', text)
    return list(lets), hands


def encode(text):
    """screen text -> the bytes it was decoded from, None when it has a character no screen byte gives"""
    try:
        return bytes(ord(ch) if ord(ch) < 128 else 128 + CP437.index(ch) for ch in text)
    except ValueError:
        return None


def doname(texts):
    """the item-name grammar (doname.c dn_dump) on each text: parse, render, singular, plural, keys, object types, class"""
    L = lib()
    L.dn_dump_lines.restype = ctypes.c_void_p
    L.dn_dump_lines.argtypes = [ctypes.c_char_p, ctypes.c_int64, ctypes.POINTER(ctypes.c_int64)]
    L.dn_free.argtypes = [ctypes.c_void_p]
    one = isinstance(texts, str)
    buf = b'\n'.join(encode(t) for t in ([texts] if one else texts))
    n = ctypes.c_int64()
    p = L.dn_dump_lines(buf, len(buf), ctypes.byref(n))
    out = [json.loads(ln) for ln in ctypes.string_at(p, n.value).decode('utf-8').split('\n') if ln]
    L.dn_free(p)
    return out[0] if one else out
