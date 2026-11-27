# rerun_asc.py [TRACK_WORKERS] [FETCH_PARTS [RUN]]: re-track every ascended game with the current tracker (levels.py: branch and
# special-level labels, 'special' snapshot points) into a separate set: out/ascension/RUN/{snap/PART,quality/PART.jsonl.gz,done/PART}
# (RUN: run), and with a RUN given each game's trajectory too: out/ascension/RUN/traj/GAMEID.jsonl.gz (trajectory.py).
# Reads only those games' ttyrecs from the remote NLD-NAO zips (rerun_norow.RangeFile), FETCH_PARTS parts at a time.
import os, sys, json, gzip, glob, sqlite3, threading, multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
import assemble, run_part, rerun_norow, aggregate

P = assemble.P


def latest():
    by = {}
    for f in sorted(glob.glob(f'{P}/out/quality/nld-nao-dir-??*.jsonl.gz'), key=lambda f: (aggregate.gen(os.path.basename(f).split('.')[0]), f)):
        part = os.path.basename(f).split('.')[0].split('_')[0]
        for line in gzip.open(f, 'rt'):
            q = json.loads(line)
            by[q['gameid']] = (part, q)
    return by


OUT = f'{P}/out/ascension/run'


def fix_part(part, ids, pool, tv, lock):
    run = part
    if os.path.exists(f'{OUT}/done/{run}'):
        return
    z = rerun_norow.open_part(part)
    by = {}
    for n in z.namelist():
        if n.endswith('.ttyrec.bz2'):
            by.setdefault(n.split('/')[-2].lower(), []).append(n)
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row; bl = assemble.blacklist()
    tmp = f'{P}/scratch/asc_{part}'; os.makedirs(tmp, exist_ok=True)
    jobs = []
    for gid in sorted(ids):
        g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (gid,)).fetchone())
        mem = dict(assemble.games_for(g['name'].lower(), by.get(g['name'].lower(), []), con, bl)).get(gid)
        if not mem:
            continue
        g['w'] = run_part.sample_weight(g, 0.25)
        paths = []
        for i, m in enumerate(mem):
            p = f'{tmp}/{gid}_{i:02d}.ttyrec.bz2'
            if not os.path.exists(p):
                with open(p + '.t', 'wb') as f:
                    f.write(z.read(m))
                os.rename(p + '.t', p)
            paths.append(p)
        jobs.append((g, [(None, p) for p in paths], False))
    for d in ('snap/' + run, 'quality', 'done'):
        os.makedirs(f'{OUT}/{d}', exist_ok=True)
    o = gzip.open(f'{OUT}/snap/{run}/w00.jsonl.gz', 'wt'); qf = gzip.open(f'{OUT}/quality/{run}.jsonl.gz', 'wt')
    n = ns = err = 0
    for snaps, q, _ in pool.imap_unordered(run_part.work, jobs):
        q['tracker'] = tv
        for s in snaps:
            s['tracker'] = tv
            o.write(json.dumps(s, separators=(',', ':')) + '\n')
        qf.write(json.dumps(q, separators=(',', ':')) + '\n')
        n += 1; ns += len(snaps); err += 'error' in q
    o.close(); qf.close()
    for p in glob.glob(f'{tmp}/*'):
        os.remove(p)
    os.rmdir(tmp)
    open(f'{OUT}/done/{run}', 'w').write(json.dumps({'games': n, 'of': len(ids), 'snapshots': ns, 'errors': err, 'tracker': tv}) + '\n')
    with lock:
        print(f'{part}: re-tracked {n} of {len(ids)} ascensions, {ns} snapshots, {err} errors', flush=True)


if __name__ == '__main__':
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    nparts = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    if len(sys.argv) > 3:
        OUT = f'{P}/out/ascension/{sys.argv[3]}'
        run_part.TRAJ = f'{OUT}/traj'
        os.makedirs(run_part.TRAJ, exist_ok=True)
    tv = run_part.tracker_version()
    assert not tv.endswith('dirty'), tv
    con = sqlite3.connect(assemble.DB)
    asc = {g for (g,) in con.execute("SELECT gameid FROM games WHERE death='ascended'")}
    sel = {}
    for gid, (part, q) in latest().items():
        if gid in asc and 'error' not in q:
            sel.setdefault(part, set()).add(gid)
    print(f'{sum(map(len, sel.values()))} ascensions in {len(sel)} parts, tracker {tv}', flush=True)
    lock = threading.Lock()
    with mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool, ThreadPoolExecutor(nparts) as ex:
        for f in [ex.submit(fix_part, part, ids, pool, tv, lock) for part, ids in sorted(sel.items())]:
            f.result()
