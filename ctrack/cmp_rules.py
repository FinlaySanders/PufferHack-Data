"""The C tracker against the Python one on game dirs: the first row (or summary key) that differs."""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.state import track
from tracker.ttyrec import read_bytes
from ctrack import fast, ctk

SUM = ('conduct', 'disco', 'called', 'spells', 'final_identified', 'final_contents', 'final_attributes', 'luck_obs', 'end_f',
       'disco_doubt', 'messages', 'windows', 'panels')


def diff(a, b, path=''):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if a.get(k, '<none>') != b.get(k, '<none>'):
                return diff(a.get(k, '<none>'), b.get(k, '<none>'), path + '/' + k)
    if isinstance(a, list) and isinstance(b, list):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return diff(x, y, path + '/%d' % i)
        return '%s len %d %d' % (path, len(a), len(b))
    return '%s py %s | c %s' % (path, json.dumps(a)[:300], json.dumps(b)[:300])


ok = 0
for d in sys.argv[1:]:
    bufs = [read_bytes(s) for s in sorted(glob.glob(os.path.join(d, '*.ttyrec*')))]
    t0 = time.time()
    tl = track(bufs if len(bufs) > 1 else bufs[0], ll=True)
    t1 = time.time()
    try:
        c, _ = ctk.run(bufs, ll=True)
    except Exception as e:
        print(os.path.basename(d), 'C FAILED', repr(e)[:200], flush=True)
        continue
    t2 = time.time()
    rows = json.loads(json.dumps(tl.rows))
    for r in rows:
        for k in ('lv', 'branch', 'special'):
            (r.get('stats') or {}).pop(k, None)
    s = json.loads(json.dumps({k: tl.summary[k] for k in SUM}, default=str))
    s['hero'], s['version'] = tl.header['hero'], tl.header['version']
    msg = None
    for i, (x, y) in enumerate(zip(rows, c['rows'])):
        if x != y:
            msg = 'row %d/%d turn %s f %s %s' % (i, len(rows), x.get('turn'), x.get('f'), diff(x, y))
            break
    if msg is None and len(rows) != len(c['rows']):
        msg = 'rows %d %d' % (len(rows), len(c['rows']))
    if msg is None:
        cs = {k: c[k] for k in s}
        if cs != s:
            msg = 'summary ' + diff(s, cs)
    ok += msg is None
    print(os.path.basename(d), 'py %.2fs c %.2fs' % (t1 - t0, t2 - t1), msg or 'same', flush=True)
print('same %d / %d' % (ok, len(sys.argv) - 1))
