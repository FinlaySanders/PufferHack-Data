# sac_dbg.py GID [TURN0 TURN1]: the selection state at every consumed sacrifice
import os, sys, json, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker.state import track, hero_from_xlog
from tracker import luck as L
gid = sys.argv[1]; t0, t1 = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 10**9)
gd = f'{P}/scratch/games/{gid}'; g = json.load(open(f'{gd}/game.json'))
orig = L.observe
def obs(tr, t):
    if L._CONSUMED.search(t) and t0 <= (tr.turn or 0) <= t1:
        s = tr.sel
        print('s', tr.luck_ctx.get('s'), 'turn', tr.turn, 'f', tr.f, 'sel', None if s is None else {k: (v if k != 'removed' else [x and x.get('t') for x in v]) for k, v in s.items()},
              '| inv', {c: tr.inv[c].get('t') for c in (s or {}).get('cands') or () if c in tr.inv}, '| floor', tr.luck_ctx.get('sac'))
    return orig(tr, t)
L.observe = obs
import tracker.state as ST
ST.LK.observe = obs
bufs = [bz2.decompress(open(f, 'rb').read()) for f in sorted(glob.glob(f'{gd}/*.ttyrec.bz2'))]
track(bufs if len(bufs) > 1 else bufs[0], version=g['version'], hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"), ll=True, dumplog=None)
