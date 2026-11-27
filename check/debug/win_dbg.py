# win_dbg.py GID S F0 F1: the windows (every line) and screens of session S between frames F0..F1
import os, sys, json, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker import frames as F
gid, S, F0, F1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
f = sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'))[S]
gg = F.process(bz2.decompress(open(f, 'rb').read()))
for w in gg.windows:
    if F0 <= w['f'] <= F1:
        print('WIN f', w['f'], w['kind'], repr(w['title']), 'page', w['page'], w['npages'], 'f_last', w.get('f_last'))
        for x in w['items']:
            print('    |', (x.get('letter') or ' '), x.get('text') or x.get('header') or x.get('line'), '~' if x.get('cut') else '')
for m in gg.messages:
    if F0 <= m['f'] <= F1: print('MSG f', m['f'], m['text'][:200])
