#!/usr/bin/env python3
"""var_stream.py TIER NAME OUTDIR [SEED]: a harder NAO stream of a corpus game (REVIEW_1 finding 11): pty reads cut at
random byte offsets and 6-60 ms stalls inside 30% of output bursts (ttyrec_nao.py --chunk --anim 0.3), so the frame
layer also sees mid-burst frames. The ground-truth states are the corpus game's, with each state's frame remapped to
this stream's settled frames (the last settled frame at or before the record shown at the next input wait)."""
import bisect
import gzip
import json
import os
import subprocess
import sys

T = '/puffertank/experiments/nh-tracker-20261105'
sys.path.insert(0, T)
from tracker.ttyrec import decode  # noqa: E402

tier, name, out = sys.argv[1], sys.argv[2], sys.argv[3]
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 11
src = os.path.join(T, 'data/corpus', tier)
od = os.path.join(out, tier)
os.makedirs(od, exist_ok=True)
nao = os.path.join(od, name + '.nao.ttyrec.bz2')
subprocess.check_call([sys.executable, '-I', os.path.join(T, 'gt/py/ttyrec_nao.py'), os.path.join(src, name + '.ttyrec.bz2'),
                       nao, '--seed', str(seed), '--chunk', '--anim', '0.3'], stdout=subprocess.DEVNULL)
idx = [ln.strip() for ln in open(nao + '.idx')]
nrec = int(idx[-1].split('=')[1])
idx = [int(x) for x in idx[:-1]]
recs = decode(nao, planes=(False, False, False, False)).rec.tolist()
with gzip.open(os.path.join(src, name + '.state.jsonl.gz'), 'rt') as f, gzip.open(os.path.join(od, name + '.state.jsonl.gz'), 'wt') as g:
    g.write(f.readline())
    for ln in f:
        s = json.loads(ln)
        k = s['k']
        if s['frame'] is not None:
            r = idx[k + 1] - 1 if k + 1 < len(idx) else nrec - 1
            s['frame'] = max(0, bisect.bisect_right(recs, r) - 1)
        g.write(json.dumps(s, separators=(',', ':')) + '\n')
for ext in ('.keys', '.plan', '.res'):
    p = os.path.join(src, name + ext)
    if os.path.exists(p):
        open(os.path.join(od, name + ext), 'w').write(open(p).read())
print(name, len(recs), 'settled frames', len(idx), 'keys')
