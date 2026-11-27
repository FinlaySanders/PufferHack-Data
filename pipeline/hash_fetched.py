# hash_fetched.py ROOT WORKERS GAMEID...: timeline hash (header, rows, summary without timings) and coverage of fetched games
# (scratch/games, fetch_game.py) with the tracker at ROOT, one line per game; compare two roots by diffing the outputs.
import os, sys, json, glob, hashlib, multiprocessing as mp
ROOT, W = sys.argv[1], int(sys.argv[2])
os.environ['TRACKER_ROOT'] = ROOT
sys.path.insert(0, ROOT)
sys.path.insert(1, os.path.dirname(__file__))
import run_part
from tracker.state import track, hero_from_xlog
import tracker
assert os.path.dirname(os.path.dirname(tracker.__file__)) == os.path.abspath(ROOT), tracker.__file__


def one(gid):
    d = f'{run_part.P}/scratch/games/{gid}'
    g = json.load(open(f'{d}/game.json'))
    bufs = [run_part._decode(open(p, 'rb').read()) for p in sorted(glob.glob(f'{d}/*.ttyrec.bz2'))]
    tl = track(bufs if len(bufs) > 1 else bufs[0], version=g['version'], ll=True,
               hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"))
    h = hashlib.sha1()
    strip = os.environ.get('STRIP_LEVELS')  # compare without the level fields (levels.py)
    for r in [tl.header] + tl.rows:
        if strip and isinstance(r.get('stats'), dict):
            r = dict(r, stats={k: v for k, v in r['stats'].items() if k not in ('lv', 'branch', 'special')})
        h.update(json.dumps(r, sort_keys=True, default=str).encode())
    s = dict(tl.summary); s.pop('sec', None)
    if strip:
        s.pop('levels', None)
        if isinstance(s.get('final_stats'), dict):
            s['final_stats'] = {k: v for k, v in s['final_stats'].items() if k not in ('lv', 'branch', 'special')}
    h.update(json.dumps(s, sort_keys=True, default=str).encode())
    rows = [r for r in tl.rows if r.get('type', 'turn') == 'turn']
    return gid, g['version'], h.hexdigest(), len(rows), sum(1 for r in rows if r.get('ll') is not None and r['ll'] == r.get('turn')), \
        sum(1 for r in rows if r.get('ll') is not None)


if __name__ == '__main__':
    ids = [int(x) for x in sys.argv[3:] if os.path.exists(f'{run_part.P}/scratch/games/{x}/game.json')]
    with mp.Pool(W, initializer=os.nice, initargs=(10,)) as pool:
        for r in pool.imap(one, ids):
            print(*r, flush=True)
