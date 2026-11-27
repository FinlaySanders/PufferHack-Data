# levels_dumplog_sum.py OUT.jsonl: summary of levels_dumplog.py (games where the tracker reached the dumplog's last turn)
import sys, json, collections
R = [json.loads(l) for l in open(sys.argv[1])]
R = [r for r in R if 'error' not in r]
done = [r for r in R if r['last_turn'] and r['turns'] and r['last_turn'] >= 0.98 * r['turns']]
print(len(R), 'games,', len(done), 'tracked to the end; errors', sum('error' in r for r in R))
for br in ('dungeons', 'mines', 'sokoban', 'gehennom', 'vlad'):
    tp = fn = fp = g = 0
    for r in done:
        a, b = set(r['dl'].get(br, [])), set(r['tr'].get(br, []))
        tp += len(a & b); fn += len(a - b); fp += len(b - a); g += bool(a)
    print(f'{br:9s} games {g:4d}  levels found {100 * tp / max(1, tp + fn):.1f}% ({tp}/{tp + fn})  tracker levels confirmed {100 * tp / max(1, tp + fp):.1f}% ({tp}/{tp + fp})')
sp = collections.defaultdict(collections.Counter)
for r in done:
    for k, v in r['dl_sp'].items():
        t = r['tr_sp'].get(k)
        sp[k]['dumplog'] += 1
        sp[k]['found'] += t is not None and tuple(t) == tuple(v)
        sp[k]['wrong depth'] += t is not None and tuple(t) != tuple(v)
    for k, t in r['tr_sp'].items():
        if k in ('oracle', 'castle', 'valley', 'sanctum', 'rogue', 'bigroom', 'quest_portal', 'minetown') and k not in r['dl_sp']:
            sp[k]['tracker only'] += 1
for k, c in sp.items():
    print(f'{k:16s}', dict(c))
