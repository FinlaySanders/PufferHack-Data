"""ttyrec -> screen frames decoder for NAO/NLD-NAO NetHack recordings.

Usage:
    from tracker.ttyrec import decode, iter_frames, Terminal
    fr = decode(path)                    # settled frames (last record of each output burst)
    fr.text(i)                           # list of screen lines for frame i
    for f in iter_frames(path): ...      # streaming, constant memory

Planes (uint8, rows x cols): chars (raw byte; DEC line-drawing cells keep the ASCII
letter and set ATTR_DEC), attrs (bit flags below), fg/bg (terminal palette index,
COL_DEFAULT = 255). Times are microseconds since the epoch.
"""
import bz2
import ctypes
import gzip
import lzma
import os
import re
import struct
import subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

ATTR_BOLD, ATTR_DIM, ATTR_UL, ATTR_BLINK, ATTR_REV, ATTR_INVIS, ATTR_DEC, ATTR_WIDE = 1, 2, 4, 8, 16, 32, 64, 128
COL_DEFAULT = 255
EV_SHOW, EV_HIDE, EV_CLEAR, EV_ALT_ON, EV_ALT_OFF, EV_MARGIN, EV_BELL = 1, 2, 4, 8, 16, 32, 64

_LIB = None


def _lib():
    global _LIB
    if _LIB is not None:
        return _LIB
    src = os.path.join(HERE, 'vt.c')
    so = os.path.join(HERE, '_vt.so')
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        tmp = so + '.%d' % os.getpid()
        subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', tmp, src])
        os.replace(tmp, so)
    lib = ctypes.CDLL(so)
    P = ctypes.c_void_p
    lib.vt_new.restype = P
    lib.vt_new.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.vt_free.argtypes = [P]
    lib.vt_reset.argtypes = [P]
    lib.vt_set_utf8.argtypes = [P, ctypes.c_int]
    lib.vt_write.restype = ctypes.c_uint64
    lib.vt_write.argtypes = [P, ctypes.c_char_p, ctypes.c_size_t]
    lib.vt_snapshot.argtypes = [P, P, P, P, P]
    lib.vt_cursor.argtypes = [P, P]
    lib.vt_extent.argtypes = [P, P]
    lib.vt_decode.restype = ctypes.c_int64
    lib.vt_decode.argtypes = [P, ctypes.c_char_p, ctypes.c_int64, P, P, ctypes.c_int, ctypes.c_int64,
                              ctypes.c_int64, P, P, P, P, P, P, P, P]
    lib.vt_decode2.restype = ctypes.c_int64
    lib.vt_decode2.argtypes = [P, ctypes.c_char_p, ctypes.c_int64, P, P, ctypes.c_int, ctypes.c_int64,
                               ctypes.c_int64, P, P, P, P, P, P, P, P, P, P, P, P, P]
    lib.vt_touch.argtypes = [P, P, P, P, ctypes.c_int]
    lib.vt_watch.argtypes = [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.vt_cap_set.argtypes = [P, P, P, P, P, P, P, ctypes.c_int64]
    lib.vt_cap_count.restype = ctypes.c_int64
    lib.vt_cap_count.argtypes = [P]
    _LIB = lib
    return lib


def _ptr(a):
    return None if a is None else a.ctypes.data


def read_bytes(path):
    """Whole decompressed ttyrec (.bz2/.gz/.xz/plain). Truncated bz2 streams keep what decoded."""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw[:3] == b'BZh':
        d = bz2.BZ2Decompressor()
        out = [d.decompress(raw)]
        while d.eof and d.unused_data:
            rest = d.unused_data
            d = bz2.BZ2Decompressor()
            out.append(d.decompress(rest))
        return b''.join(out)
    if raw[:2] == b'\x1f\x8b':
        return gzip.decompress(raw)
    if raw[:6] == b'\xfd7zXZ\x00':
        return lzma.decompress(raw)
    return raw


def iter_records(buf):
    """Yield (t_us, payload bytes) for each ttyrec v1 record."""
    off, n = 0, len(buf)
    mv = memoryview(buf)
    while off + 12 <= n:
        s, us, ln = struct.unpack_from('<iiI', buf, off)
        off += 12
        yield s * 1000000 + us, bytes(mv[off:off + ln])
        off += ln


def record_index(buf):
    """(times_us int64[n], offsets int64[n], lengths int64[n]) of all records."""
    ts, offs, lens = [], [], []
    off, n = 0, len(buf)
    while off + 12 <= n:
        s, us, ln = struct.unpack_from('<iiI', buf, off)
        ts.append(s * 1000000 + us)
        offs.append(off + 12)
        lens.append(min(ln, n - off - 12))
        off += 12 + ln
    return np.array(ts, np.int64), np.array(offs, np.int64), np.array(lens, np.int64)


_U8 = re.compile(rb'[\xc2-\xf4][\x80-\xbf]+')
_HI = re.compile(rb'[\x80-\xff]')


def detect_utf8(buf, sample=8 << 20):
    """True if high bytes are mostly well-formed UTF-8 sequences (else raw CP437 / IBMgraphics)."""
    s = buf[:sample]
    hi = len(_HI.findall(s))
    if hi < 16:
        return False
    u = sum(len(m) for m in _U8.findall(s))
    return u >= 0.9 * hi


class Terminal:
    def __init__(self, rows=24, cols=80, utf8=False):
        self.rows, self.cols = rows, cols
        self.lib = _lib()
        self.v = self.lib.vt_new(rows, cols, int(utf8))

    def __del__(self):
        if getattr(self, 'v', None):
            self.lib.vt_free(self.v)
            self.v = None

    def feed(self, data):
        return self.lib.vt_write(self.v, data, len(data))

    def snapshot(self):
        sh = (self.rows, self.cols)
        ch, at, fg, bg = (np.empty(sh, np.uint8) for _ in range(4))
        self.lib.vt_snapshot(self.v, _ptr(ch), _ptr(at), _ptr(fg), _ptr(bg))
        return ch, at, fg, bg

    def cursor(self):
        out = np.zeros(7, np.int32)
        self.lib.vt_cursor(self.v, _ptr(out))
        return dict(zip(('row', 'col', 'visible', 'wrapnext', 'alt', 'top', 'bot'), out.tolist()))

    def extent(self):
        out = np.zeros(11, np.int64)
        self.lib.vt_extent(self.v, _ptr(out))
        return dict(zip(('max_row', 'max_col', 'max_cup_row', 'max_cup_col', 'full_region_bot',
                         'full_region_changes', 'unknown_seqs', 'bytes', 'max_row_alt', 'max_col_alt',
                         'alt_seen'), out.tolist()))

    def text(self):
        ch, at, _, _ = self.snapshot()
        return screen_text(ch, at)


def infer_size(buf, utf8=False):
    """(rows, cols, info) from one oversized emulation pass: explicit cursor addressing,
    full-screen scroll regions, and cells written on the alternate screen (pre-game stderr
    text such as dynamic-linker warnings wraps on the real terminal, so main-screen extents
    are only used when the game never switches to the alternate screen)."""
    lib = _lib()
    t = Terminal(120, 400, utf8)
    off, rec = np.zeros(1, np.int64), np.zeros(1, np.int64)
    lib.vt_decode(t.v, buf, len(buf), _ptr(off), _ptr(rec), 2, 0, 0, *([None] * 8))
    e = t.extent()
    wr, wc = (e['max_row_alt'], e['max_col_alt']) if e['alt_seen'] else (-1, e['max_col'])
    rows = max(e['max_cup_row'] + 1, e['full_region_bot'] + 1, wr + 1, 24)
    cols = max(e['max_cup_col'] + 1, wc + 1, 80)
    e['records'] = int(rec[0])
    return rows, min(cols, 400), e


class Frames:
    """Batch of decoded frames (numpy arrays, frame-major). With touch=True, row r of frame i was
    written, erased or scrolled since frame i-1 in columns [tmin[i, r], tmax[i, r]) (tmin 0xffff and
    tmax 0 = untouched; scrolling marks whole rows), and tscr[i, r] counts the lines scrolled up
    through row r (saturating at 255)."""

    def __init__(self, t, chars, attrs, fg, bg, cursor, rec, events, meta, tmin=None, tscr=None, tmax=None):
        self.t, self.chars, self.attrs, self.fg, self.bg = t, chars, attrs, fg, bg
        self.cursor, self.rec, self.events, self.meta = cursor, rec, events, meta
        self.tmin, self.tscr, self.tmax = tmin, tscr, tmax
        self.caps = None
        self.smin = self.smax = None  # touch spans since the last eviction capture (watched rows)

    def __len__(self):
        return len(self.t)

    def text(self, i):
        return screen_text(self.chars[i], self.attrs[i])

    def colors(self, i=None):
        mode = self.meta.get('palette', '8')
        if i is None:
            return nh_colors(self.chars, self.attrs, self.fg, mode)
        return nh_colors(self.chars[i], self.attrs[i], self.fg[i], mode)


def _alloc(cap, rows, cols, planes):
    sh = (cap, rows, cols)
    return [np.empty(sh, np.uint8) if p else None for p in planes]


def iter_frames(path_or_buf, mode='settled', gap_ms=5.0, rows=None, cols=None, utf8=None,
                chunk=512, planes=(True, True, True, True), touch=False, watch=None, capture=0):
    """Stream frames. Yields Frames batches of up to `chunk` frames (arrays are reused
    between batches: copy what you keep). mode: 'settled' | 'all'.
    watch: callable -> (rows, c0, c1[, mode]) or None, asked before each batch; the emulator then snapshots
    the screen whenever text written to those cells since the last frame is about to be scrolled (mode 1) or
    also overwritten or erased (mode 2, default) (tracker/vt.c evict). Frames.caps holds them: dict ch, at, tmin, tmax (since the previous
    capture), frame (absolute index of the frame each snapshot precedes), rec. capture = snapshots per batch."""
    buf = read_bytes(path_or_buf) if isinstance(path_or_buf, (str, os.PathLike)) else path_or_buf
    if utf8 is None:
        utf8 = detect_utf8(buf)
    if rows is None or cols is None:
        r0, c0, ext = infer_size(buf, utf8)
        rows, cols = rows or r0, cols or c0
    else:
        ext = {}
    lib = _lib()
    term = Terminal(rows, cols, utf8)
    off, rec = np.zeros(1, np.int64), np.zeros(1, np.int64)
    m = {'all': 0, 'settled': 1}[mode]
    ch, at, fg, bg = _alloc(chunk, rows, cols, planes)
    ts = np.empty(chunk, np.int64)
    cur = np.empty((chunk, 3), np.int32)
    ri = np.empty(chunk, np.int64)
    ev = np.empty(chunk, np.uint64)
    tmin = np.empty((chunk, rows), np.uint16) if touch else None
    tmax = np.empty((chunk, rows), np.uint16) if touch else None
    tscr = np.empty((chunk, rows), np.uint8) if touch else None
    smin = np.empty((chunk, rows), np.uint16) if touch else None
    smax = np.empty((chunk, rows), np.uint16) if touch else None
    meta = dict(rows=rows, cols=cols, utf8=utf8, extent=ext, palette='8')
    n = len(buf)
    if capture:
        cch = np.empty((capture, rows, cols), np.uint8)
        cat = np.empty((capture, rows, cols), np.uint8)
        ctn = np.empty((capture, rows), np.uint16)
        ctx = np.empty((capture, rows), np.uint16)
        cfr = np.empty(capture, np.int64)
        crc = np.empty(capture, np.int64)
    last_watch = None
    while off[0] + 12 <= n:
        if watch is not None:
            w = watch()
            if w != last_watch:
                wr = np.array(w[0] if w else [], np.int32)
                lib.vt_watch(term.v, _ptr(wr), len(wr), int(w[1]) if w else 0, int(w[2]) if w else 0,
                             int(w[3]) if w and len(w) > 3 else 2)
                last_watch = w
        if capture:
            lib.vt_cap_set(term.v, _ptr(cch), _ptr(cat), _ptr(ctn), _ptr(ctx), _ptr(cfr), _ptr(crc), capture)
        k = lib.vt_decode2(term.v, buf, n, _ptr(off), _ptr(rec), m, int(gap_ms * 1000), chunk,
                           _ptr(ch), _ptr(at), _ptr(fg), _ptr(bg), _ptr(ts), _ptr(cur), _ptr(ri), _ptr(ev),
                           _ptr(tmin), _ptr(tmax), _ptr(tscr), _ptr(smin), _ptr(smax))
        if k == 0:
            break
        if fg is not None and meta['palette'] == '8' and (fg[:k] != COL_DEFAULT).any() and fg[:k][fg[:k] != COL_DEFAULT].max() >= 8:
            meta['palette'] = '256'
        sl = slice(0, k)
        fr = Frames(ts[sl], ch[sl] if ch is not None else None, at[sl] if at is not None else None,
                    fg[sl] if fg is not None else None, bg[sl] if bg is not None else None,
                    cur[sl], ri[sl], ev[sl], meta, tmin[sl] if touch else None, tscr[sl] if touch else None,
                    tmax[sl] if touch else None)
        if touch:
            fr.smin, fr.smax = smin[sl], smax[sl]
        if capture:
            nc = int(lib.vt_cap_count(term.v))
            fr.caps = dict(ch=cch[:nc], at=cat[:nc], tmin=ctn[:nc], tmax=ctx[:nc], frame=cfr[:nc], rec=crc[:nc],
                           overflow=nc >= capture)
        yield fr
    meta['records'] = int(rec[0])


def decode(path_or_buf, mode='settled', gap_ms=5.0, rows=None, cols=None, utf8=None,
           planes=(True, True, True, True), max_frames=None, touch=False):
    """Decode a whole ttyrec into one Frames object (memory: frames x rows x cols x planes)."""
    parts, meta = [], None
    total = 0
    for fr in iter_frames(path_or_buf, mode, gap_ms, rows, cols, utf8, chunk=1024, planes=planes, touch=touch):
        meta = fr.meta
        parts.append([None if a is None else a.copy() for a in
                      (fr.t, fr.chars, fr.attrs, fr.fg, fr.bg, fr.cursor, fr.rec, fr.events, fr.tmin, fr.tscr, fr.tmax)])
        total += len(fr)
        if max_frames and total >= max_frames:
            break
    if not parts:
        return Frames(*([np.zeros(0)] * 8), meta or {})
    cols_ = list(zip(*parts))
    arrs = [None if c[0] is None else np.concatenate(c) for c in cols_]
    if meta.get('palette') == '8' and arrs[3] is not None:
        f = arrs[3][arrs[3] != COL_DEFAULT]
        if f.size and f.max() >= 8:
            meta['palette'] = '256'
    return Frames(*arrs[:8], meta, *arrs[8:])


# DEC special graphics letter -> NetHack default symbol (dat/symbols DECgraphics, curses ACS).
DEC_TO_ASCII = {
    '`': '}', 'a': '#', 'f': '{', 'g': '#', 'j': '-', 'k': '-', 'l': '-', 'm': '-', 'n': '-',
    'o': '-', 'p': '-', 'q': '-', 'r': '-', 's': '-', 't': '|', 'u': '|', 'v': '-', 'w': '-',
    'x': '|', 'y': '<', 'z': '>', '{': '_', '|': '#', '}': '#', '~': '.', '_': ' ',
}
# DEC letter -> unicode, for human-readable dumps.
DEC_TO_UNICODE = {
    '`': '◆', 'a': '▒', 'f': '°', 'g': '±', 'j': '┘', 'k': '┐',
    'l': '┌', 'm': '└', 'n': '┼', 'o': '⎺', 'p': '⎻', 'q': '─',
    'r': '⎼', 's': '⎽', 't': '├', 'u': '┤', 'v': '┴', 'w': '┬',
    'x': '│', 'y': '≤', 'z': '≥', '{': 'π', '|': '≠', '}': '£',
    '~': '·', '_': ' ',
}
_CP437 = bytes(range(128, 256)).decode('cp437')

# CP437 byte (IBMgraphics symset, dat/symbols) -> NetHack default symbol; unmapped bytes -> '?'.
IBM_TO_ASCII = {
    0xb3: '|', 0xc4: '-', 0xda: '-', 0xbf: '-', 0xc0: '-', 0xd9: '-', 0xc5: '-', 0xc1: '-', 0xc2: '-',
    0xb4: '|', 0xc3: '|', 0xfa: '.', 0xfe: '|', 0xf0: '#', 0xf1: '#', 0xb0: '#', 0xb1: '#', 0xb2: '#',
    0xf4: '{', 0xf7: '}', 0xba: '|', 0xcd: '-', 0xc9: '-', 0xbb: '-', 0xc8: '-', 0xbc: '-', 0xce: '-',
    0xca: '-', 0xcb: '-', 0xb9: '|', 0xcc: '|', 0xef: '_', 0xf9: '.', 0xdb: '#', 0x9c: '#',
}
_DEC_LUT = np.arange(256, dtype=np.uint8)
for k_, v_ in DEC_TO_ASCII.items():
    _DEC_LUT[ord(k_)] = ord(v_)
_IBM_LUT = np.arange(256, dtype=np.uint8)
_IBM_LUT[128:] = ord('?')
for k_, v_ in IBM_TO_ASCII.items():
    _IBM_LUT[k_] = ord(v_)


def ascii_chars(chars, attrs):
    """NLE-like tty_chars: DEC cells and CP437 bytes folded to NetHack default ASCII symbols.
    Symset-dependent: DEC 'a' is a corridor in symset 'curses' but an open door in DECgraphics."""
    dec = (attrs & ATTR_DEC) != 0
    return np.where(dec, _DEC_LUT[chars], _IBM_LUT[chars])


def screen_text(chars, attrs, unicode=True):
    """List of row strings. DEC cells -> unicode box/dot glyphs (or ASCII), >=0x80 -> CP437."""
    out = []
    for r in range(chars.shape[0]):
        row, ar = chars[r], attrs[r]
        s = []
        for c in range(len(row)):
            b = int(row[c])
            if ar[c] & ATTR_DEC:
                ch = chr(b)
                s.append(DEC_TO_UNICODE.get(ch, ch) if unicode else DEC_TO_ASCII.get(ch, ch))
            elif b >= 128:
                s.append(_CP437[b - 128])
            else:
                s.append(chr(b))
        out.append(''.join(s))
    return out


def row_text(chars, attrs, r, c0=0, c1=None):
    """Plain ASCII text of one row span (DEC cells folded to NetHack ASCII)."""
    a = ascii_chars(chars[r, c0:c1], attrs[r, c0:c1])
    return a.tobytes().decode('latin-1')


# xterm 256-colour palette index -> nearest of the 16 base colours (for curses 256-colour streams).
def _xterm_rgb(i):
    base = [(0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205), (0, 205, 205),
            (229, 229, 229), (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0), (92, 92, 255),
            (255, 0, 255), (0, 255, 255), (255, 255, 255)]
    if i < 16:
        return base[i]
    if i < 232:
        i -= 16
        lv = [0, 95, 135, 175, 215, 255]
        return lv[i // 36], lv[(i // 6) % 6], lv[i % 6]
    g = 8 + 10 * (i - 232)
    return g, g, g


_NEAR16 = np.zeros(256, np.int16)
for i_ in range(256):
    r_, g_, b_ = _xterm_rgb(i_)
    _NEAR16[i_] = min(range(16), key=lambda j: sum((x - y) ** 2 for x, y in zip(_xterm_rgb(j), (r_, g_, b_))))
_NEAR16[17] = 0  # NetHack curses CURSES_DARK_GRAY (init_color 17) stands for CLR_BLACK


def nh_colors(chars, attrs, fg, palette='8'):
    """NLE-style colour codes: NetHack colour 0..15 (+16 if reverse video).
    palette '8': SGR 30-37 + bold => bright (tty, 8-colour curses).
    palette '256': curses COLORS>=16 (38;5;N, 17 = dark gray = CLR_BLACK)."""
    fg = fg.astype(np.int16)
    default = fg == COL_DEFAULT
    c = _NEAR16[np.where(default, 7, fg)]
    if palette == '8':
        bold = (attrs & ATTR_BOLD) != 0
        c = np.where(bold & (c < 8), c + 8, c)
    c = np.where(default & (chars == 32), 0, np.where(default, 7, c))
    c = np.where((attrs & ATTR_REV) != 0, c + 16, c)
    return c.astype(np.int8)
