# ttycheck_3way.py NAO_V1 GT_TTY: at every input wait, five screens: the tracker decoder (vt.c); pyte (independent
# emulator, as in validation/xcheck_pyte.py); pyte with libtmt's immediate wrap (third_party/libtmt/tmt.c:435-439: after
# the last column the cursor moves to the next line at once, where a VT100/xterm defers the wrap to the next printed
# character); the NLD converter in v1 mode (libtmt, wrap off, one spare column); the engine's tty_chars (libtmt, wrap on,
# nle.c tmt_open). Counts which agree, to tell decoder errors from engine-side emulation artifacts.
import os, sys, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'pydeps'))
import pyte
from tracker.ttyrec import decode, ascii_chars, read_bytes, record_index
from nle import _pyconverter as C

rec, tty = sys.argv[1], sys.argv[2]
idx = [int(x) for x in open(rec + '.idx').read().split() if not x.startswith('nrec=')]
eng = np.fromfile(tty, np.uint8).reshape(-1, 24, 80)
fr = decode(rec, rows=24, cols=80)
vt = ascii_chars(fr.chars, fr.attrs)
pos = {int(r): j for j, r in enumerate(fr.rec)}
# pyte with the scroll fixes of validation/xcheck_pyte.py
class Scr(pyte.Screen):
    def _region(self):
        m = self.margins
        return (m.top, m.bottom) if m else (0, self.lines - 1)
    def scroll_up(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x
        top, bot = self._region(); self.cursor.y = bot
        for _ in range(max(n or 1, 1)): self.index()
        self.cursor.y, self.cursor.x = y, x
    def scroll_down(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x
        top, bot = self._region(); self.cursor.y = top
        for _ in range(max(n or 1, 1)): self.reverse_index()
        self.cursor.y, self.cursor.x = y, x
class St(pyte.Stream):
    csi = dict(pyte.Stream.csi, S='scroll_up', T='scroll_down')
class ScrIW(Scr):  # libtmt: wrap right after the last column is written
    def draw(self, data):
        for ch in data:
            super().draw(ch)
            if self.cursor.x >= self.columns:
                self.carriage_return()
                self.linefeed()
scr = Scr(80, 24); st = St(scr)
scr2 = ScrIW(80, 24); st2 = St(scr2)
buf = read_bytes(rec)
ts, offs, lens = record_index(buf)
want = {idx[i] - 1: i for i in range(len(idx)) if idx[i] > 0}
py, pyw = {}, {}
arr = lambda sc: np.array([[ord(c) if ord(c) < 256 else 63 for c in row.ljust(80)[:80]] for row in sc.display], np.uint8)
for r in range(len(ts)):
    d = buf[offs[r]:offs[r] + lens[r]].decode('latin-1')
    st.feed(d)
    st2.feed(d)
    if r in want:
        py[r], pyw[r] = arr(scr), arr(scr2)
# NLD converter (v1 mode): one frame per record
conv = C.Converter(24, 80, 1, 24, 80)
conv.load_ttyrec(rec)
B, frames = 8192, []
while True:
    ch = np.zeros((B, 24, 80), np.uint8); co = np.zeros((B, 24, 80), np.int8); cu = np.zeros((B, 2), np.int16)
    t_ = np.zeros(B, np.int64); ac = np.zeros(B, np.uint8); sc = np.zeros(B, np.int32)
    k = conv.convert(ch, co, cu, t_, ac, sc)
    frames.append(ch[:B - k].copy())
    if k > 0:
        break
cv = np.concatenate(frames)
cnt = collections.Counter()
ex = {}
for i in range(min(len(idx), len(eng))):
    r = idx[i] - 1
    if r < 0:
        continue
    v, p, w, c, e = vt[pos[r]], py[r], pyw[r], cv[r], eng[i]
    if np.array_equal(v, e):
        key = 'vt=eng'
    else:
        key = 'vt!=eng ' + ('vt=pyte' if np.array_equal(v, p) else 'vt!=pyte') + \
              (' eng=pyte_iw' if np.array_equal(e, w) else ' eng!=pyte_iw') + (' conv=vt' if np.array_equal(c, v) else ' conv!=vt')
    cnt[key] += 1
    ex.setdefault(key, i)
print(os.path.basename(rec), dict(cnt), 'first', ex)
