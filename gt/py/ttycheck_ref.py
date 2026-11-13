# ttycheck_ref.py NAO RAW VAR GT_TTY GT_TTYC: screen checks of the tracker decoder (tracker/ttyrec.py, settled frames,
# 24x80) at every input wait of one game (NAO, RAW, VAR from py/ttyrec_nao.py: the faithful stream with ONLCR, the
# stream as NLE wrote it (--raw), and NAO re-cut with --chunk --anim; GT_TTY/GT_TTYC from gt_replay). Prints key=value:
#   raw_eq        decoder(RAW) == engine tty_chars (NLE's own terminal is libtmt fed RAW)
#   raw_col_eq    ... and tty_colors equal too (of raw_eq)
#   raw_ne_iw     decoder(RAW) != engine, and engine == pyte with libtmt's immediate wrap fed RAW (tmt.c:435-439)
#   nao_pyte_eq   decoder(NAO) == pyte(NAO), an independent VT100/xterm emulator (validation/xcheck_pyte.py setup)
#   nao_eng_eq    decoder(NAO) == engine tty_chars (how often NLE's tty_chars equal a real terminal's screen)
#   nao_conv_eq   decoder(NAO) == NLD converter v1 mode (libtmt, wrap off, spare column: the NLD-NAO converter)
#   conv_missing  waits on the file's last record, which the converter never emits
#   var_eq        decoder(VAR) == decoder(NAO) at the same waits (record splits and mid-burst pauses change nothing)
#   unsettled     waits with no settled frame at the expected record
# The final state after the game ended (post-game topten text) is excluded.
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'pydeps'))
import pyte
from tracker.ttyrec import decode, ascii_chars, read_bytes, record_index
from nle import _pyconverter as C

nao, raw, var, tty, ttyc = sys.argv[1:6]


def idx_of(p):
    return [int(x) for x in open(p + '.idx').read().split() if not x.startswith('nrec=')]


class Scr(pyte.Screen):
    def _region(self):
        m = self.margins
        return (m.top, m.bottom) if m else (0, self.lines - 1)

    def scroll_up(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x
        top, bot = self._region()
        self.cursor.y = bot
        for _ in range(max(n or 1, 1)):
            self.index()
        self.cursor.y, self.cursor.x = y, x

    def scroll_down(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x
        top, bot = self._region()
        self.cursor.y = top
        for _ in range(max(n or 1, 1)):
            self.reverse_index()
        self.cursor.y, self.cursor.x = y, x


class ScrIW(Scr):
    def draw(self, data):
        for ch in data:
            super().draw(ch)
            if self.cursor.x >= self.columns:
                self.carriage_return()
                self.linefeed()


class St(pyte.Stream):
    csi = dict(pyte.Stream.csi, S='scroll_up', T='scroll_down')


def pyte_at(path, recs, cls):
    sc = cls(80, 24)
    st = St(sc)
    buf = read_bytes(path)
    ts, offs, lens = record_index(buf)
    out = {}
    for r in range(len(ts)):
        st.feed(buf[offs[r]:offs[r] + lens[r]].decode('latin-1'))
        if r in recs:
            out[r] = np.array([[ord(c) if ord(c) < 256 else 63 for c in row.ljust(80)[:80]] for row in sc.display],
                              np.uint8)
    return out


def dec(path):
    fr = decode(path, rows=24, cols=80)
    return fr, ascii_chars(fr.chars, fr.attrs), {int(r): j for j, r in enumerate(fr.rec)}


eng = np.fromfile(tty, np.uint8).reshape(-1, 24, 80)
engc = np.fromfile(ttyc, np.uint8).reshape(-1, 24, 80).astype(np.int8)
ix = idx_of(nao)
assert ix == idx_of(raw)  # ONLCR changes bytes, not records
ixv = idx_of(var)  # the variant is re-cut: its own record numbering
waits = [(i, ix[i] - 1) for i in range(min(len(ix), len(eng))) if ix[i] > 0]
recs = {r for _, r in waits}
frn, vn, pn = dec(nao)
frr, vr, pr = dec(raw)
frv, vv, pv = dec(var)
coln = frr.colors()
pyn = pyte_at(nao, recs, Scr)
pyw = pyte_at(raw, recs, ScrIW)
conv = C.Converter(24, 80, 1, 24, 80)
conv.load_ttyrec(nao)
B, frames = 8192, []
while True:
    ch = np.zeros((B, 24, 80), np.uint8); co = np.zeros((B, 24, 80), np.int8); cu = np.zeros((B, 2), np.int16)
    t_ = np.zeros(B, np.int64); ac = np.zeros(B, np.uint8); sc = np.zeros(B, np.int32)
    k = conv.convert(ch, co, cu, t_, ac, sc)
    frames.append(ch[:B - k].copy())
    if k > 0:
        break
cv = np.concatenate(frames)
c = dict(waits=len(waits), unsettled=0, raw_eq=0, raw_col_eq=0, raw_ne_iw=0, raw_ne_other=0, nao_pyte_eq=0, nao_eng_eq=0,
         nao_conv_eq=0, conv_missing=0, var_eq=0)
first = {}
for i, r in waits:
    rv = ixv[i] - 1
    if r not in pn or r not in pr or rv not in pv:
        c['unsettled'] += 1
        continue
    a, b, v = vn[pn[r]], vr[pr[r]], vv[pv[rv]]
    e = eng[i]
    if np.array_equal(b, e):
        c['raw_eq'] += 1
        c['raw_col_eq'] += np.array_equal(coln[pr[r]], engc[i])
    elif np.array_equal(pyw[r], e):
        c['raw_ne_iw'] += 1
    else:
        c['raw_ne_other'] += 1
        first.setdefault('raw_ne_other', i)
    if np.array_equal(a, pyn[r]):
        c['nao_pyte_eq'] += 1
    else:
        first.setdefault('nao_pyte_ne', i)
    c['nao_eng_eq'] += np.array_equal(a, e)
    if r < len(cv):  # the converter never emits a file's last record (converter.c:170-173: BZ_STREAM_END on the read)
        c['nao_conv_eq'] += np.array_equal(a, cv[r])
    else:
        c['conv_missing'] += 1
    if np.array_equal(a, v):
        c['var_eq'] += 1
    else:
        first.setdefault('var_ne', i)
print(' '.join('%s=%d' % kv for kv in c.items()), 'first=%s' % first)
