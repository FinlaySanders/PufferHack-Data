# health_tab.py OUTDIR T2.jsonl.gz: per game at the end snapshot, the dump agreement next to the signals a snapshot carries
import sys, json, gzip
rows = [r for r in json.load(open(sys.argv[1] + '/rows.json')) if r['pt'] == 'end' and 'dl_inv' in r and not r.get('rc')]
G = {}
for ln in gzip.open(sys.argv[2], 'rt'):
    g = json.loads(ln)
    if 'err' not in g:
        G[str(g['gid'])] = g
tab = []
for r in rows:
    g = G[str(r['gid'])]
    end = [m for m in g['marks'] if m[0] == 'end'][-1]
    turn, unrec, ll = end[2], end[4], end[5]
    fr = sum(x.get('frames') or 0 for x in g['sess'] if 'skipped' not in x)
    ms = sum(x.get('messages') or 0 for x in g['sess'] if 'skipped' not in x)
    tab.append(dict(gid=r['gid'], asc=r['asc'], turn=turn, unrec=unrec or 0, stale=(turn - ll) if ll is not None else None, iface=g['iface'],
                    skipped=len(g['skipped']), cov=g['rows_n'] / max(1, g['turns']), mpf=ms / max(1, fr),
                    inv=r['dl_inv'], inv_bad=r['dl_inv'] - r['dl_inv_ok'], extra=r['dl_inv_extra'],
                    bag=r['dl_in'], bag_bad=r['dl_in'] - r['dl_in_ok'], bags=r['bags'], bags_exact=r['bags_exact'],
                    seen=r['seen_stacks'], held=r['seen_held'], made=r['dl_in_made'], sessions=g['sessions']))
json.dump(tab, open(sys.argv[1] + '/health_tab.json', 'w'))
tot = lambda k, t=tab: sum(x[k] for x in t)
print(len(tab), 'games | carried wrong', tot('inv_bad'), '/', tot('inv'), '| bag stacks wrong', tot('bag_bad'), '/', tot('bag'))
for key, lab in (('inv_bad', 'carried'), ('bag_bad', 'bag')):
    srt = sorted(tab, key=lambda x: -x[key])
    n = len(tab)
    print(f'  {lab}: games with none wrong {sum(1 for x in tab if x[key] == 0)}/{n};', 'share of all wrong stacks in the worst 5% / 10% / 20% of games:',
          ' / '.join(f'{100 * tot(key, srt[:max(1, round(n * f))]) / max(1, tot(key)):.0f}%' for f in (.05, .1, .2)))
print('  games with bag agreement under 50%:', sum(1 for x in tab if x['bag'] and x['bag_bad'] > x['bag'] / 2), '| every carried stack right:', sum(1 for x in tab if x['inv_bad'] == 0))
if '-v' in sys.argv:
    for x in sorted(tab, key=lambda x: -(x['bag_bad'] + 3 * x['inv_bad']))[:45]:
        print('   ', x['gid'], 'asc' if x['asc'] else '   ', f"inv {x['inv_bad']:2d}/{x['inv']:2d} +{x['extra']:<2d} bag {x['bag_bad']:3d}/{x['bag']:<3d} made {x['made']:3d} | unrec {x['unrec']:6d} stale {str(x['stale']):>6s} seen {x['held']}/{x['seen']} bags {x['bags_exact']}/{x['bags']} skip {x['skipped']} cov {x['cov']:.2f} mpf {x['mpf']:.2f} {x['iface']} t{x['turn']}")
