# timing.py [OUT.json]: frame-layer cost per game (one core): decompression + emulation + parsing, for the 9 local NAO
# ttyrecs and the 9 multi-version samples; also the decode-only cost (tracker/ttyrec.py, settled frames, no parsing).
import glob, json, os, sys, time
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.frames import process
from tracker.ttyrec import iter_frames

files = sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/recordings/*.bz2')) + \
    sorted(glob.glob('/puffertank/experiments/nh-tracker-20261105/data/samples/*.ttyrec.bz2'))
rows = []
for p in files:
    t0 = time.time()
    n = sum(len(fr) for fr in iter_frames(p, chunk=1024, planes=(True, True, False, False)))
    dec = time.time() - t0
    t0 = time.time()
    g = process(p)
    tot = time.time() - t0
    raw = sum(1 for _ in [0])
    r = {'file': os.path.basename(p), 'ui': g.meta['interface'], 'size': '%dx%d' % (g.meta['rows'], g.meta['cols']),
         'frames': len(g.frames['t']), 'turns': int(g.frames['turn'].max()), 'messages': len(g.messages),
         'windows': len(g.windows), 'panels': len(g.panels), 'snapshots': g.meta.get('snapshots', 0),
         'decode_s': round(dec, 3), 'total_s': round(tot, 3), 'us_per_frame': round(1e6 * tot / max(1, len(g.frames['t'])), 1)}
    rows.append(r)
    print(json.dumps(r))
tot = sum(r['total_s'] for r in rows)
fr = sum(r['frames'] for r in rows)
print('TOTAL', round(tot, 2), 's', fr, 'frames', round(1e6 * tot / fr, 1), 'us/frame')
if len(sys.argv) > 1:
    json.dump(rows, open(sys.argv[1], 'w'), indent=1)
