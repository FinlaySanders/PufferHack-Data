import sys, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105'); sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/pydeps')
import pyte
from pyte import graphics as G
from tracker.ttyrec import *
class Scr(pyte.Screen):
    def _region(self):
        m = self.margins
        return (m.top, m.bottom) if m else (0, self.lines - 1)
    def scroll_up(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x; top, bot = self._region(); self.cursor.y = bot
        for _ in range(max(n or 1, 1)): self.index()
        self.cursor.y, self.cursor.x = y, x
    def scroll_down(self, n=1, *a, **k):
        y, x = self.cursor.y, self.cursor.x; top, bot = self._region(); self.cursor.y = top
        for _ in range(max(n or 1, 1)): self.reverse_index()
        self.cursor.y, self.cursor.x = y, x
class St(pyte.ByteStream):
    csi = dict(pyte.ByteStream.csi, S='scroll_up', T='scroll_down')
names = {v: k - 30 for k, v in G.FG_ANSI.items()}; names.update({v: k - 90 + 8 for k, v in G.FG_AIXTERM.items()})
hexidx = {}
for i_, v_ in enumerate(G.FG_BG_256): hexidx.setdefault(v_, i_)
def pyfg(c):
    if c.fg == 'default': return 255
    if c.fg in names: return names[c.fg]
    return hexidx.get(c.fg, -1)
p = sys.argv[1]
buf = read_bytes(p); rows, cols, _ = infer_size(buf)
t = Terminal(rows, cols); scr = Scr(cols, rows); st = St(scr)
ts, offs, lens = record_index(buf); gap = np.diff(np.append(ts, ts[-1] + 10**7))
ncell = bad_fg = bad_attr = 0; nfr = 0; ex = None
for i in range(len(ts) - 1):
    d = buf[offs[i]:offs[i] + lens[i]]; t.feed(d); st.feed(d)
    if gap[i] >= 5000:
        nfr += 1
        if nfr % 25: continue
        ch, at, fg, bg = t.snapshot()
        for y in range(rows):
            line = scr.buffer[y]
            for x in range(cols):
                c = line[x]
                if c.data == ' ' and ch[y, x] == 32: continue
                ncell += 1
                f = pyfg(c)
                if f == 255 and fg[y, x] == 255 or f == fg[y, x] or (f >= 0 and fg[y, x] == f): pass
                else:
                    bad_fg += 1
                    if ex is None: ex = (i, y, x, c, fg[y, x], at[y, x])
                a = (ATTR_BOLD if c.bold else 0) | (ATTR_REV if c.reverse else 0) | (ATTR_UL if c.underscore else 0) | (ATTR_BLINK if c.blink else 0)
                if a != (at[y, x] & (ATTR_BOLD | ATTR_REV | ATTR_UL | ATTR_BLINK)): bad_attr += 1
print(os.path.basename(p), 'cells', ncell, 'fg mismatches', bad_fg, 'attr mismatches', bad_attr, 'example', ex)
