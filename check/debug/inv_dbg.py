# inv_dbg.py GID S T0 T1: tracked inventory size / luck items per row, and the windows + messages of that stretch
import os, sys, json, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker.state import track, hero_from_xlog
from tracker import frames as F
gid, S, T0, T1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
gd = f'{P}/scratch/games/{gid}'
g = json.load(open(f'{gd}/game.json'))
bufs = [bz2.decompress(open(f, 'rb').read()) for f in sorted(glob.glob(f'{gd}/*.ttyrec.bz2'))]
keep = {}
orig = F.process
def proc(src, **kw):
    gg = orig(src, **kw); keep[len(keep)] = gg; return gg
F.process = proc
tl = track(bufs, version=g['version'], hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"), ll=True)
fr = []
for r in tl.rows:
    if r.get('s') == S and r.get('turn') and T0 <= r['turn'] <= T1:
        fr.append(r['f'])
        if 'inv' in r:
            st = [it['t'] for it in r['inv'] if 'luck' in it['t'] or 'gray' in it['t'] or 'stone' in it['t']]
            print('ROW', r['turn'], r['f'], 'n', len(r['inv']), st, [(x.get('ev'), x.get('why'), x.get('l'), (x.get('t') or '')[:30]) for x in r.get('log', [])][:5])
gg = keep[S]
ta = gg.frames['turn']
if fr:
    f0, f1 = min(fr) - 30, max(fr) + 5
    ev = [(m['f'], 'MSG', m['text'][:160]) for m in gg.messages if f0 <= m['f'] <= f1]
    ev += [(w['f'], 'WIN', f"{w['kind']} {w['title']!r} page {w['page']}/{w['npages']} items {len(w['items'])}: " +
            ' | '.join((x.get('letter', '') + ' ' + (x.get('text') or x.get('header') or x.get('line') or '')[:40] + ('~' if x.get('cut') else '')) for x in w['items'][:int(os.environ.get('NIT', 8))]))
           for w in gg.windows if f0 <= w['f'] <= f1]
    for f, k, t in sorted(ev): print('  ', f, int(ta[f]) if f < len(ta) else None, k, t[:int(os.environ.get('W', 330))])
