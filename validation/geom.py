import sys, os, glob, collections, numpy as np
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
from tracker import screen
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
def boxes(ch, at):
    dec = (at & ATTR_DEC) != 0
    out = []
    R_, C_ = ch.shape
    for r in range(R_):
        for c in range(C_):
            if dec[r, c] and ch[r, c] == ord('l'):
                c2 = c + 1
                while c2 < C_ and dec[r, c2] and ch[r, c2] == ord('q'): c2 += 1
                if c2 < C_ and dec[r, c2] and ch[r, c2] == ord('k'):
                    r2 = r + 1
                    while r2 < R_ and dec[r2, c] and ch[r2, c] == ord('x'): r2 += 1
                    if r2 < R_ and dec[r2, c] and ch[r2, c] == ord('m'):
                        out.append((r, c, r2, c2))
    return tuple(out)
for p in sorted(glob.glob(R + '*.bz2')):
    fr = decode(p)
    geo = collections.Counter(); hil = 0; stc = 0
    for i in range(0, len(fr), 25):
        ch, at = fr.chars[i], fr.attrs[i]
        if screen.is_curses(ch, at): geo[boxes(ch, at)] += 1
        f = screen.find_status(ch, at)
        if f:
            r, c0 = f[0], f[1]
            seg = fr.fg[i, r:r + 2, c0:c0 + 80]; segc = ch[r:r + 2, c0:c0 + 80]
            stc += 1; hil += bool(((seg != 255) & (segc != 32)).any())
    print(os.path.basename(p)[:30], fr.meta['rows'], fr.meta['cols'], 'status frames with coloured cells %.2f' % (hil / max(stc, 1)))
    for g, n in geo.most_common(3): print('    ', n, g)
