# same_as_head.py ROOT FILE...: write the timeline of each ttyrec with the tracker at ROOT (stdout: sha1 per file), to compare versions
import sys, hashlib, json
sys.path.insert(0, sys.argv[1])
from tracker.state import track
for f in sys.argv[2:]:
    tl = track(f)
    h = hashlib.sha1()
    for r in [tl.header] + tl.rows:
        h.update(json.dumps(r, sort_keys=True, default=str).encode())
    s = dict(tl.summary); s.pop('sec', None)
    h.update(json.dumps(s, sort_keys=True, default=str).encode())
    print(f, h.hexdigest(), len(tl.rows))
