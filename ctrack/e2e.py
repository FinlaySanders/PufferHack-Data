"""tracker.state.track against ctrack.ctk.track (the whole tracker in C) on game dirs: timings and whether the header,
rows and summary agree. A dumplog next to the sessions (dumplog.txt) is reconciled by both."""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.state import track
from tracker.ttyrec import read_bytes
from ctrack import fast, ctk

tot = [0, 0, 0]
for d in sys.argv[1:]:
    bufs = [read_bytes(s) for s in sorted(glob.glob(os.path.join(d, '*.ttyrec*')))]
    dl = os.path.join(d, 'dumplog.txt')
    dl = dl if os.path.exists(dl) else None
    out = []
    for f in (track, ctk.track):
        t0 = time.time()
        tl = f(bufs if len(bufs) > 1 else bufs[0], ll=True, dumplog=dl)
        s = {k: v for k, v in tl.summary.items() if k != 'sec'}
        out.append((time.time() - t0, json.loads(json.dumps([tl.header, tl.rows, s], default=str))))
    same = out[0][1] == out[1][1]
    tot[0] += out[0][0]; tot[1] += out[1][0]; tot[2] += same
    why = ''
    if not same:
        a, b = out[0][1], out[1][1]
        why = ' header' if a[0] != b[0] else ' rows' if a[1] != b[1] else ' summary ' + ','.join(k for k in a[2] if a[2][k] != b[2].get(k))
    print(os.path.basename(d), 'py %.2fs c %.2fs same %s%s' % (out[0][0], out[1][0], same, why), flush=True)
print('total py %.1fs c %.1fs same %d / %d' % (tot[0], tot[1], tot[2], len(sys.argv) - 1))
