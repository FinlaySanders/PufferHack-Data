"""pipeline/run_part.work with the Python tracker against the C port on game bundles (pipeline/games.py): the snapshots,
the quality record with its dumplog reconciliation, and the full timeline must agree. e2e_work.py py|c BUNDLE... runs one
side and prints a digest per game; without a side it runs both and compares."""
import hashlib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))

if sys.argv[1] in ('py', 'c'):
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'pipeline'))
    import games, run_part
    for d in sys.argv[2:]:
        g, fs, dump = games.load(d)
        g['w'], g['dump'] = 1.0, dump
        snaps, q, tl = run_part.work((g, [(None, f) for f in fs], True))
        sec = q.pop('sec')
        h = [hashlib.md5(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:12] for x in (snaps, q, tl)]
        print(d, '%.2f' % sec, int(bool(dump)), q.get('error', '-').replace(' ', '_')[:60], *h, flush=True)
else:
    out = {}
    for side in ('py', 'c'):
        r = subprocess.run([sys.executable, __file__, side] + sys.argv[1:], capture_output=True, text=True,
                           env=dict(os.environ, PH_TRACKER=side, PYTHONHASHSEED='0'))
        out[side] = {l.split()[0]: l.split()[1:] for l in r.stdout.splitlines() if l.startswith('/')}
    for d in sys.argv[1:]:
        a, b = out['py'].get(d), out['c'].get(d)
        if not a or not b:
            print(d, 'MISSING'); continue
        diff = [n for n, x, y in zip(('error', 'snaps', 'quality', 'timeline'), a[2:], b[2:]) if x != y]
        print(d, 'py', a[0], 'c', b[0], 'dump', a[1], 'err', a[2][:30], 'same' if not diff else 'DIFF ' + ','.join(diff), flush=True)
