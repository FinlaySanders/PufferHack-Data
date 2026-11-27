# scan_fix.py [DIR]: run the tracker at TRACKER_ROOT (run_part.work) on saved games (DIR/GAMEID/NN.ttyrec.bz2 + game.json) and
# report rows, coverage and any implausible snapshot values (XL outside 1-30, depth outside 1-53, too many snapshots)
import os, sys, glob, json, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import run_part
D = sys.argv[1] if len(sys.argv) > 1 else f'{run_part.P}/scratch/norow'


def one(gj):
    g = json.load(open(gj)); g['w'] = 1.0
    for k in ('deathlev', 'deathdnum', 'achieve', 'conduct', 'points', 'starttime', 'endtime', 'xlog', 'death', 'maxlvl'):
        g.setdefault(k, None)
    paths = sorted(glob.glob(os.path.join(os.path.dirname(gj), '*.ttyrec.bz2')))
    snaps, q, _ = run_part.work((g, [(None, p) for p in paths], False))
    xl = [s['stats'].get('xl') for s in snaps if s['stats'].get('xl') is not None]
    dp = [s['stats'].get('depth') for s in snaps if s['stats'].get('depth') is not None]
    bad = (xl and (min(xl) < 1 or max(xl) > 30)) or (dp and (min(dp) < 1 or max(dp) > 53)) or len(snaps) > 400
    return g['gameid'], g['version'], q.get('interface'), g['turns'], q.get('rows'), q.get('last_turn'), len(snaps), (min(xl), max(xl)) if xl else None, (min(dp), max(dp)) if dp else None, bool(bad), q.get('error')


if __name__ == '__main__':
    gs = sorted(glob.glob(f'{D}/*/game.json'))
    with mp.Pool(6) as pool:
        R = pool.map(one, gs)
    print('games', len(R), 'with rows', sum(1 for r in R if r[4]), 'implausible', sum(1 for r in R if r[9]), 'errors', sum(1 for r in R if r[10]))
    for r in R:
        if r[9] or r[10]:
            print('  ', r)
