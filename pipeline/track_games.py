# track_games.py LIST RUN [WORKERS [OUT]]: track the game bundles (games.py) named one per line in LIST into
# OUT/{snap/RUN/w00.jsonl.gz,quality/RUN.jsonl.gz,done/RUN}, the layout of rerun_asc.py. OUT defaults to out/ascension/run.
import os, sys, json, gzip, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import games, run_part

if __name__ == '__main__':
    lst, run = sys.argv[1], sys.argv[2]
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 24
    out = sys.argv[4] if len(sys.argv) > 4 else f'{games.P}/out/ascension/run'
    tv = run_part.tracker_version()
    assert not tv.endswith('dirty'), tv
    assert not os.path.exists(f'{out}/done/{run}'), run
    jobs, src = [], {}
    for d in open(lst).read().split():
        g, fs, dump = games.load(d)
        if not fs:
            continue
        g['w'], g['dump'] = 1.0, dump
        g.setdefault('xlog', g['source'])
        src[g['gameid']] = {'id': g['id'], 'source': g['source'], 'tracker': tv}
        jobs.append((g, [(None, f) for f in fs], False))
    for d in ('snap/' + run, 'quality', 'done'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    n = ns = err = 0
    with mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool, gzip.open(f'{out}/snap/{run}/w00.jsonl.gz', 'wt') as o, \
            gzip.open(f'{out}/quality/{run}.jsonl.gz', 'wt') as qf:
        for snaps, q, _ in pool.imap_unordered(run_part.work, jobs):
            q.update(src[q['gameid']])
            for s in snaps:
                s.update(src[q['gameid']])
                o.write(json.dumps(s, separators=(',', ':')) + '\n')
            qf.write(json.dumps(q, separators=(',', ':')) + '\n')
            n += 1; ns += len(snaps); err += 'error' in q
    open(f'{out}/done/{run}', 'w').write(json.dumps({'games': n, 'of': len(jobs), 'snapshots': ns, 'errors': err, 'tracker': tv}) + '\n')
    print(f'{run}: tracked {n} of {len(jobs)} games, {ns} snapshots, {err} errors', flush=True)
