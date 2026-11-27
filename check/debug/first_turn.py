# first_turn.py GID [NFRAMES]: the first turn each session shows, from a short pass over its first frames
import os, sys, json, glob, bz2, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
from tracker import frames as F
import numpy as np
P = paths.DATA
gid, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 600
fs = sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'), key=lambda f: int(os.path.basename(f).split('.')[0]))
t0 = time.time(); out = []
for i, f in enumerate(fs):
    g = F.process(bz2.decompress(open(f, 'rb').read()), max_frames=n, capture=False)
    t = g.frames.get('turn')
    v = [int(x) for x in t if x is not None and x > 0][:1] if t is not None else []
    out.append(v[0] if v else None)
print(gid, 'sessions', len(fs), 'sec %.1f' % (time.time() - t0), type(t).__name__, getattr(t, 'dtype', None))
print(' '.join(f'{i}:{v}' for i, v in enumerate(out)))
