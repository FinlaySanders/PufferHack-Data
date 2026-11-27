# retrack.py OUT.jsonl WORKERS GAMEID...: re-track fetched games (scratch/games/GAMEID, fetch_game.py) with the tracker at
# TRACKER_ROOT -> one quality record per game (snapshots dropped unless OUT ends in .snap.jsonl).
import os, sys, json, glob, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import run_part

P = run_part.P


def job(gid):
    d = f'{P}/scratch/games/{gid}'
    g = json.load(open(f'{d}/game.json'))
    g['w'] = run_part.sample_weight(g, 0.25)
    snaps, q, _ = run_part.work((g, [(None, p) for p in sorted(glob.glob(f'{d}/*.ttyrec.bz2'))], False))
    q['tracker'] = run_part.tracker_version()
    return q, snaps


if __name__ == '__main__':
    out, workers, ids = sys.argv[1], int(sys.argv[2]), [int(x) for x in sys.argv[3:]]
    ids = [g for g in ids if os.path.exists(f'{P}/scratch/games/{g}/game.json')]
    with open(out, 'w') as o, mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool:
        for q, snaps in pool.imap_unordered(job, ids):
            o.write(json.dumps(q, separators=(',', ':')) + '\n')
            if out.endswith('.snap.jsonl'):
                for s in snaps:
                    o.write(json.dumps(s, separators=(',', ':')) + '\n')
    print(out, len(ids), 'games')
