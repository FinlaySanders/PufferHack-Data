# lay_dbg.py GID [S...]: per session, the frame layer's interface, layout and counts
import os, sys, glob, bz2, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker import frames as F
gid = sys.argv[1]; want = set(map(int, sys.argv[2:]))
for s, f in enumerate(sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'))):
    if want and s not in want: continue
    g = F.process(bz2.decompress(open(f, 'rb').read()))
    ta = g.frames['turn']
    print(s, 'frames', len(ta), 'turns', int(ta.min()) if len(ta) else None, int(ta.max()) if len(ta) else None, 'msgs', len(g.messages),
          dict(collections.Counter(m.get('src') for m in g.messages)), 'windows', len(g.windows), 'panels', len(g.panels),
          'layouts', [(e['f'], e['layout']) for e in g.events if e.get('event') == 'layout'][:3], {k: g.meta.get(k) for k in ('rows', 'cols', 'curses', 'interface')})
