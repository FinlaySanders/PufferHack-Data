# panel_dbg.py GID S: untitled unpaged inventory windows (a perm_invent panel read as a popup) and panels in session S
import os, sys, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker import frames as F
gid, S = sys.argv[1], int(sys.argv[2])
g = F.process(bz2.decompress(open(sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'))[S], 'rb').read()))
w = [x for x in g.windows if x['kind'] == 'inventory' and not x['title'] and x['npages'] is None and x['term'] == 'box']
print('frames', len(g.frames['turn']), 'windows', len(g.windows), 'untitled box inventory windows', len(w), 'panels', len(g.panels), 'full', sum(p['full'] for p in g.panels),
      'layout events', [(e['f'], e['layout'][3]) for e in g.events if e.get('event') == 'layout'][:6])
for x in w[:int(os.environ.get('NW', 0))]:
    print('  ', x['f'], x['f_last'], x['turn'], x['box'], len(x['items']), [(i.get('letter', ''), (i.get('text') or i.get('header') or '')[:25]) for i in x['items'][:4]])
