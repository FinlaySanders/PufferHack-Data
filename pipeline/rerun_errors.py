# rerun_errors.py RUN [WORKERS]: track again the games of out/ascension/RUN whose quality record holds an error, with the C
# front end and no time limit, and replace their records in place (quality/PART.jsonl.gz, snap/PART/w01.jsonl.gz)
import os, sys, json, gzip, glob, sqlite3, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import assemble, run_part, rerun_norow
from ctrack import fast

P = assemble.P


def fetch(part, gids, tmp):
    z = rerun_norow.open_part(part)
    by = {}
    for n in z.namelist():
        if n.endswith('.ttyrec.bz2'):
            by.setdefault(n.split('/')[-2].lower(), []).append(n)
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row; bl = assemble.blacklist()
    jobs = []
    for gid in gids:
        g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (gid,)).fetchone())
        mem = dict(assemble.games_for(g['name'].lower(), by.get(g['name'].lower(), []), con, bl))[gid]
        g['w'] = run_part.sample_weight(g, 0.25)
        paths = []
        for i, m in enumerate(mem):
            p = f'{tmp}/{gid}_{i:02d}.ttyrec.bz2'
            open(p, 'wb').write(z.read(m))
            paths.append(p)
        jobs.append((g, [(None, p) for p in paths], False))
    return jobs


if __name__ == '__main__':
    OUT = f'{P}/out/ascension/{sys.argv[1]}'
    run_part.TRAJ = f'{OUT}/traj'; run_part.MAX_SEC = 0
    tv = run_part.tracker_version()
    bad = {}
    for f in glob.glob(f'{OUT}/quality/*.jsonl.gz'):
        for line in gzip.open(f, 'rt'):
            q = json.loads(line)
            if 'error' in q:
                bad.setdefault(os.path.basename(f).split('.')[0], []).append(q['gameid'])
    tmp = f'{P}/scratch/errs'; os.makedirs(tmp, exist_ok=True)
    jobs = [(part, j) for part, gids in bad.items() for j in fetch(part, gids, tmp)]
    with mp.Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as pool:
        res = pool.map(run_part.work, [j for _, j in jobs])
    for (part, _), (snaps, q, _) in zip(jobs, res):
        q['tracker'] = tv
        print(part, q['gameid'], q.get('error', 'ok'), q['sec'], len(snaps), flush=True)
        if 'error' in q:
            continue
        qs = [json.loads(l) for l in gzip.open(f'{OUT}/quality/{part}.jsonl.gz', 'rt')]
        with gzip.open(f'{OUT}/quality/{part}.jsonl.gz', 'wt') as o:
            for x in qs:
                o.write(json.dumps(q if x['gameid'] == q['gameid'] else x, separators=(',', ':')) + '\n')
        with gzip.open(f'{OUT}/snap/{part}/w01.jsonl.gz', 'at') as o:
            for s in snaps:
                s['tracker'] = tv
                o.write(json.dumps(s, separators=(',', ':')) + '\n')
    for p in glob.glob(f'{tmp}/*'):
        os.remove(p)
    os.rmdir(tmp)
    for p in glob.glob(f'{OUT}/traj/*.t'):
        os.remove(p)
