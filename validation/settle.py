import sys, os, glob, numpy as np
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
for p in sorted(glob.glob(R + '*.bz2')):
    buf = read_bytes(p)
    ts, offs, lens = record_index(buf); g = np.diff(ts)
    counts = {ms: int((g >= ms * 1000).sum()) + 1 for ms in (1, 2, 5, 10, 20, 50, 100)}
    fr = decode(buf, planes=(False, False, False, False))
    vis = fr.cursor[:, 2].mean()
    # records whose payload ends with ?25h (curses refresh end)
    ends_show = sum(1 for o, l in zip(offs, lens) if buf[o:o+l].rstrip().endswith(b'\x1b[?25h'))
    # settled frames that do not end with ?25h for curses
    print(os.path.basename(p)[:30], 'records', len(ts), 'bursts@ms', counts, 'settled cursor-visible %.3f' % vis, 'records ending ?25h', ends_show)
