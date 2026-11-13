import sys, time, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/pydeps')
import pyte
from tracker.ttyrec import *
p = sys.argv[1]; every = int(sys.argv[2]) if len(sys.argv) > 2 else 1
buf = read_bytes(p)
rows, cols, _ = infer_size(buf)
t = Terminal(rows, cols)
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
scr = Scr(cols, rows); st0 = St(scr)
class _L1:
    def feed(self, d): st0.feed(d.decode('latin-1'))
st = _L1()
ts, offs, lens = record_index(buf)
gap = np.diff(np.append(ts, ts[-1] + 10**7))
n_cmp = n_bad = 0; first_bad = None; t0 = time.time(); bad_rows = 0
for i in range(len(ts)):
    d = buf[offs[i]:offs[i] + lens[i]]
    t.feed(d); st.feed(d)
    if gap[i] >= 5000:
        n_cmp += 1
        if n_cmp % every: continue
        ch, at, fg, bg = t.snapshot()
        mine = [row.tobytes().decode('latin-1') for row in ch]
        ref = scr.display
        diff = [r for r in range(rows) if mine[r].rstrip() != ref[r].rstrip()]
        cur_ok = (t.cursor()['row'], t.cursor()['col']) == (scr.cursor.y, min(scr.cursor.x, cols - 1))
        if diff or not cur_ok:
            n_bad += 1; bad_rows += len(diff)
            if first_bad is None:
                first_bad = (i, diff[:5], [(mine[r].rstrip()[:150], ref[r].rstrip()[:150]) for r in diff[:3]], (t.cursor(), scr.cursor.y, scr.cursor.x))
print(os.path.basename(p), 'rows', rows, 'cols', cols, 'compared', n_cmp // every, 'mismatched frames', n_bad, 'rows', bad_rows, 'time %.0fs' % (time.time() - t0))
if first_bad: print('  first bad', first_bad)
