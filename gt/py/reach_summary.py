# reach_summary.py FILES...: per corpus: games, keys, turn/depth/XL quantiles, counts past mid-game thresholds
import sys, re, numpy as np
print('%-14s %6s %9s | %-22s | %-16s | %-12s | %s' % ('corpus', 'games', 'keys', 'turn p50/p90/max', 'depth p50/p90/max', 'XL p50/p90/max', 'n(depth>=10) n(XL>=10) n(T>=20K) n(dnum>0)'))
for p in sys.argv[1:]:
    rows = []
    for l in open(p):
        if 'FAILED' in l or not l.startswith('REACH'):
            continue
        d = dict(kv.split('=') for kv in l.split()[2:])
        rows.append([int(d[k]) for k in ('keys', 'turn', 'maxdepth', 'maxxl', 'maxdnum')])
    a = np.array(rows)
    if not len(a):
        continue
    q = lambda c: '/'.join(str(int(np.percentile(a[:, c], x))) for x in (50, 90)) + '/' + str(a[:, c].max())
    print('%-14s %6d %9d | %-22s | %-16s | %-12s | %d %d %d %d' % (p.split('/')[-1][:-4], len(a), a[:, 0].sum(), q(1), q(2), q(3),
          (a[:, 2] >= 10).sum(), (a[:, 3] >= 10).sum(), (a[:, 1] >= 20000).sum(), (a[:, 4] > 0).sum()))
