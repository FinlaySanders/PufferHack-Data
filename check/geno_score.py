# geno_score.py TRACK2.jsonl.gz: the species the tracker saw wiped out against the dumplog's genocide list
import sys, json, gzip, re, collections
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
from tracker import piety as PI
C = collections.Counter
norm = lambda x: re.sub(r'\s+', ' ', x.strip().lower())
tp = fp = fn = 0; games = exact = withg = 0; miss, extra, bad = C(), C(), []
for ln in gzip.open(sys.argv[1], 'rt'):
    g = json.loads(ln)
    if 'err' in g:
        continue
    games += 1
    want = {norm(x) for x in g['dl_geno'] or () if not re.match(r'^\d+ species', x.strip())}
    want = {PI.species(x) for x in want}
    got = set(PI.genocided(g['obs'])) if '-raw' not in sys.argv else {PI.species(o['what']) for o in g['obs'] if o['k'] == 'geno'}
    tp += len(want & got); fp += len(got - want); fn += len(want - got)
    withg += bool(want); exact += want == got
    miss.update(want - got); extra.update(got - want)
    if want != got:
        cov = sum(b - a for s, a, b in g['span']) / max(1, g['turns'])
        bad.append((g['gid'], round(cov, 2), len(want), sorted(want - got)[:4], sorted(got - want)[:4], g['rec']['conduct'].get('tracker', {}).get('genocides'),
                    [x for x in g['rec']['conduct'].get('dumplog', []) if 'genocid' in x]))
print(f'games {games}, with a genocide {withg}; species right {tp}, missed {fn}, extra {fp}; recall {100 * tp / max(1, tp + fn):.1f}% precision {100 * tp / max(1, tp + fp):.1f}%; games with the exact set {exact}/{games} = {100 * exact / games:.1f}%')
print('missed most:', miss.most_common(8)); print('extra most:', extra.most_common(8))
for b in bad[:40]:
    print('  ', b)
