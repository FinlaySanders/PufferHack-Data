"""Whole tracker with the Python and the C front end on one game dir: timings and whether rows agree."""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.state import track
from tracker.ttyrec import read_bytes
from ctrack import fast

for d in sys.argv[1:]:
    bufs = [read_bytes(s) for s in sorted(glob.glob(os.path.join(d, '*.ttyrec*')))]
    out = []
    for f in (fast.off, fast.on):
        f()
        t0 = time.time()
        tl = track(bufs if len(bufs) > 1 else bufs[0], ll=True)
        s = {k: v for k, v in tl.summary.items() if k != 'sec'}
        out.append((time.time() - t0, json.dumps([tl.header, tl.rows, s], sort_keys=True, default=str)))
    print(os.path.basename(d), 'py %.2fs c %.2fs same %s' % (out[0][0], out[1][0], out[0][1] == out[1][1]), flush=True)
