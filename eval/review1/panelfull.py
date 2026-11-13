import sys, os, glob, numpy as np
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import frames as F
for p in sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/recordings/*.bz2')):
    g = F.process(p)
    if g.meta.get('interface') != 'curses': continue
    P = g.panels
    if not P: print(os.path.basename(p)[:30], 'no panels'); continue
    fr = np.array([x['f'] for x in P] + [len(g.frames['t'])])
    dur = np.diff(fr)
    full = np.array([bool(x.get('full')) for x in P])
    first_full = next((x['turn'] for x in P if x.get('full')), None)
    print('%-30s panels %5d  frames covered by a full panel %.1f%%  first full at T %s  final T %s' % (os.path.basename(p)[:30], len(P), 100 * dur[full].sum() / dur.sum(), first_full, P[-1].get('turn')))
