# hash_games.py ROOT PART_ZIP N [WORKERS]: timeline hash (header, rows, summary without timings) of N games of a part with the
# tracker at ROOT, one line per game; compare two roots by diffing the outputs.
import os, sys, json, hashlib, sqlite3, zipfile, multiprocessing as mp
ROOT, ZP, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
W = int(sys.argv[4]) if len(sys.argv) > 4 else 8
os.environ['TRACKER_ROOT'] = ROOT  # snap/run_part import the tracker from TRACKER_ROOT: one tracker per process
sys.path.insert(0, ROOT)
sys.path.insert(1, os.path.dirname(__file__))
import assemble, run_part
from tracker.state import track, hero_from_xlog
import tracker
assert os.path.dirname(os.path.dirname(tracker.__file__)) == os.path.abspath(ROOT), tracker.__file__
_z = None


def one(job):
    global _z
    g, members = job
    if _z is None:
        _z = zipfile.ZipFile(ZP)
    bufs = [run_part._decode(_z.read(m)) for m in members]
    tl = track(bufs if len(bufs) > 1 else bufs[0], version=g['version'], ll=True,
               hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"))
    h = hashlib.sha1()
    for r in [tl.header] + tl.rows:
        h.update(json.dumps(r, sort_keys=True, default=str).encode())
    s = dict(tl.summary); s.pop('sec', None)
    h.update(json.dumps(s, sort_keys=True, default=str).encode())
    return g['gameid'], h.hexdigest(), len(tl.rows)


if __name__ == '__main__':
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row
    bl = assemble.blacklist(); jobs = []
    for pl, mem in assemble.part_players(ZP).items():
        for gid, members in assemble.games_for(pl, mem, con, bl):
            g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (gid,)).fetchone())
            if g['turns'] > 10 and (gid * 2654435761) % 97 == 0:
                jobs.append((g, members))
    jobs = sorted(jobs, key=lambda j: j[0]['gameid'])[:N]
    with mp.Pool(W) as pool:
        for gid, h, n in pool.imap(one, jobs, chunksize=2):
            print(gid, h, n, flush=True)
