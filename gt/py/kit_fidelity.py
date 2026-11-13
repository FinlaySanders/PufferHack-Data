# kit_fidelity.py CORPUS_DIR KITS_DIR: how much of each dumplog kit (py/dumplog_kit.py) the human-kit games reproduce:
# at the end of setup (first state whose plan is not setup_kit), wished items present (new o_ids, stacks counted once)
# vs kit lines, and worn/wielded items vs kit lines with a put-on action; plus the game length after setup.
import glob, gzip, json, os, sys
import numpy as np

rows = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], 'late', 's[2-5]??_0000.state.jsonl.gz'))):
    n = os.path.basename(p)[:-len('.state.jsonl.gz')]
    kit = [l.split(' ', 4) for l in open(os.path.join(sys.argv[2], n + '.kit')) if l.startswith('I ')]
    if not kit:
        continue
    want_worn = sum(1 for k in kit if k[2] != '-')
    start_ids, end, last = None, None, None
    with gzip.open(p, 'rt') as f:
        f.readline()
        for line in f:
            s = json.loads(line)
            if start_ids is None:
                start_ids = {o['o_id'] for o in s['inv']}
            if end is None and s.get('plan') and not s['plan'].startswith('setup'):
                end = s
            last = s
    if end is None:
        end = last
    new = [o for o in end['inv'] if o['o_id'] not in start_ids]
    worn = [o for o in new if o['worn']]
    rows.append((n, len(kit), len(new), want_worn, len(worn), end['k'], last['k'], last['turn'], last['hero']['deaths']))
a = np.array([r[1:] for r in rows], float)
print('kit games', len(rows))
print('kit lines p50 %.0f, wished items present after setup p50 %.0f (ratio total %.3f)' % (np.median(a[:, 0]), np.median(a[:, 1]), a[:, 1].sum() / a[:, 0].sum()))
print('worn/wielded wanted total %d, achieved %d (%.3f)' % (a[:, 2].sum(), a[:, 3].sum(), a[:, 3].sum() / max(1, a[:, 2].sum())))
print('setup keys p50 %.0f; keys after setup p50 %.0f p90 %.0f; final turn p50 %.0f p90 %.0f; deaths (u.umortality: revivals and life saving) mean %.2f'
      % (np.median(a[:, 4]), np.median(a[:, 5] - a[:, 4]), np.percentile(a[:, 5] - a[:, 4], 90), np.median(a[:, 6]),
         np.percentile(a[:, 6], 90), a[:, 7].mean()))
low = sorted(rows, key=lambda r: r[2] / r[1])[:5]
print('lowest wish yield:', [(r[0], r[1], r[2]) for r in low])
