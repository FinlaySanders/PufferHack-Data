#!/usr/bin/env python3
"""Per-game speed of the state layer next to the frame layer, one core (OMP_NUM_THREADS=1).
    python validation/state/timing.py [--out validation/results/state/timing.json]"""
import argparse, glob, json, os, sys, time
os.environ['OMP_NUM_THREADS'] = '1'
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tracker import frames as F
from tracker.state import track

REC = '/puffertank/experiments/nld-nao-route-20261006/recordings'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'validation/results/state/timing.json'))
    a = ap.parse_args()
    files = sorted(glob.glob(REC + '/*.ttyrec.bz2')) + sorted(glob.glob(os.path.join(ROOT, 'data/samples/*.ttyrec.bz2')))
    files += [os.path.join(ROOT, 'data/corpus/mid/%s.nao.ttyrec.bz2' % n) for n in ('ch_g000075', 'ch_g000586', 'ch_g000000')]
    files += [os.path.join(ROOT, 'data/corpus/late/%s.nao.ttyrec.bz2' % n) for n in ('s203_0000', 's100_0000')]
    out = []
    for p in files:
        t0 = time.perf_counter()
        g = F.process(p)
        t1 = time.perf_counter()
        tl = track(g)
        t2 = time.perf_counter()
        n = len(g.frames['t'])
        r = {'file': os.path.basename(p), 'interface': g.meta.get('interface'), 'frames': n, 'rows': len(tl.rows),
             'messages': len(g.messages), 'frames_sec': round(t1 - t0, 3), 'state_sec': round(t2 - t1, 3),
             'frames_us_per_frame': round(1e6 * (t1 - t0) / max(1, n), 1), 'state_us_per_frame': round(1e6 * (t2 - t1) / max(1, n), 1)}
        out.append(r)
        print('%-48s %-6s frames %6d rows %6d  frames %6.2fs (%5.1f us/f)  state %6.2fs (%5.1f us/f)' % (
            r['file'][:48], r['interface'], n, r['rows'], r['frames_sec'], r['frames_us_per_frame'], r['state_sec'], r['state_us_per_frame']))
    tf = sum(r['frames'] for r in out)
    print('total frames %d: frame layer %.1f s, state layer %.1f s' % (tf, sum(r['frames_sec'] for r in out), sum(r['state_sec'] for r in out)))
    json.dump(out, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
