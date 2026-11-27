# asc_line.py: the typical 3.6 ascension from out/ascension/snaps.jsonl.gz -> out/ascension/LINE.md (pace by depth, quest and
# endgame timing, first appearance of key items and properties)
import gzip, json, collections, statistics as S
import paths
P = paths.DATA
G = collections.defaultdict(list)
for line in gzip.open(f'{P}/out/ascension/snaps.jsonl.gz', 'rt'):
    r = json.loads(line)
    if r['v'].startswith('3.6') and isinstance(r['t'], int):
        G[r['g']].append(r)
for g in G:
    G[g].sort(key=lambda r: r['t'])
md = []
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
fmt = lambda xs: f'{q(xs, .5):,} ({q(xs, .25):,}-{q(xs, .75):,})' if xs else '-'
roles = collections.Counter(rs[0]['role'] for rs in G.values())
md += [f'# A typical 3.6 ascension ({len(G):,} tracked ascensions)', '',
       'Roles: ' + ', '.join(f'{k} {100 * v / len(G):.0f}%' for k, v in roles.most_common()), '',
       f"Total turns: {fmt([rs[0]['T'] for rs in G.values()])}", '']
# pace
md += ['## Pace: first arrival at each depth (median, p25-p75)', '', '| depth | games | turn | XL | HP max | AC | items carried |', '|---|---|---|---|---|---|---|']
for d in list(range(1, 11)) + list(range(12, 30, 2)) + list(range(30, 54, 3)):
    rows = [next((r for r in rs if r['pt'] == 'maxdepth' and r['pv'] == d), None) for rs in G.values()]
    rows = [r for r in rows if r]
    if len(rows) < 50:
        continue
    col = lambda k: [r['st'][k] for r in rows if isinstance(r['st'].get(k), int)]
    md.append(f"| DL{d} | {len(rows):,} | {fmt([r['t'] for r in rows])} | {q(col('xl'), .5)} | {q(col('hpmax'), .5)} | {q(col('ac'), .5)} | {q([r['n'] for r in rows], .5)} |")
# milestones
def first(rs, f):
    return next((r for r in rs if f(r)), None)
mil = collections.OrderedDict()
mil['XL 10'] = lambda r: r['pt'] == 'xl' and r['pv'] == 10
mil['XL 14 (quest entry level)'] = lambda r: r['pt'] == 'xl' and r['pv'] == 14
mil['quest branch first entered'] = lambda r: r['pt'] == 'branch' and r['pv'] == 'quest'
mil['XL 20'] = lambda r: r['pt'] == 'xl' and r['pv'] == 20
mil['DL25 (around Medusa/Castle)'] = lambda r: r['pt'] == 'maxdepth' and r['pv'] == 25
mil['DL30 (Gehennom)'] = lambda r: r['pt'] == 'maxdepth' and r['pv'] == 30
mil['DL45'] = lambda r: r['pt'] == 'maxdepth' and r['pv'] == 45
mil['Amulet of Yendor in hand'] = lambda r: 'Amulet of Yendor' in r['i']
mil['endgame entered (Plane of Earth)'] = lambda r: r['pt'] == 'branch' and r['pv'] == 'endgame'
mil['ascended (last tracked turn)'] = lambda r: r['pt'] == 'end'
md += ['', '## Milestones', '', '| milestone | games | turn | max depth so far | XL |', '|---|---|---|---|---|']
for name, f in mil.items():
    hits = []
    for rs in G.values():
        mx = 0
        for r in rs:
            if isinstance(r['st'].get('depth'), int) and r['st'].get('dungeon') != 'endgame':
                mx = max(mx, r['st']['depth'])
            if f(r):
                hits.append((r['t'], mx, r['st'].get('xl')))
                break
    md.append(f"| {name} | {len(hits):,} | {fmt([h[0] for h in hits])} | {q([h[1] for h in hits], .5)} | {q([h[2] for h in hits if isinstance(h[2], int)], .5)} |")
# first appearance
ITEMS = ['unicorn horn', 'bag of holding', 'luckstone', 'magic marker', 'amulet of reflection', 'amulet of life saving', 'speed boots',
         'gauntlets of power', 'helm of brilliance', 'cloak of magic resistance', 'silver dragon scale mail', 'gray dragon scale mail',
         'wand of wishing', 'wand of death', 'wand of digging', 'wand of teleportation', 'ring of levitation', 'ring of free action',
         'ring of conflict', 'Excalibur', 'Magicbane', 'Grayswandir', 'Bell of Opening', 'Candelabrum of Invocation',
         'spellbook of Book of the Dead', 'Amulet of Yendor']
PROPS = ['fast', 'poison_res', 'telepat', 'antimagic', 'reflecting', 'see_invis', 'fire_res', 'cold_res', 'sleep_res', 'shock_res',
         'free_action', 'teleport_control', 'disint_res', 'levitation']
def appear(test):
    hits = []
    for rs in G.values():
        mx = 0
        for r in rs:
            if isinstance(r['st'].get('depth'), int) and r['st'].get('dungeon') != 'endgame':
                mx = max(mx, r['st']['depth'])
            if test(r):
                hits.append((r['t'], mx, r['st'].get('xl')))
                break
    return hits
rows = []
for it in ITEMS:
    h = appear(lambda r, it=it: it in r['i'])
    rows.append((q([x[0] for x in h], .5) or 10 ** 9, f"| {it} | {100 * len(h) / len(G):.0f}% | {fmt([x[0] for x in h])} | {q([x[1] for x in h], .5)} | {q([x[2] for x in h if isinstance(x[2], int)], .5)} |"))
for p in PROPS:
    h = appear(lambda r, p=p: p in r['p'])
    rows.append((q([x[0] for x in h], .5) or 10 ** 9, f"| *{p}* | {100 * len(h) / len(G):.0f}% | {fmt([x[0] for x in h])} | {q([x[1] for x in h], .5)} | {q([x[2] for x in h if isinstance(x[2], int)], .5)} |"))
md += ['', '## First seen (items carried; *properties* from any source), in order of median turn', '',
       '| item / property | ascenders ever | turn first seen | max depth so far | XL |', '|---|---|---|---|---|']
md += [r for _, r in sorted(rows)]
open(f'{P}/out/ascension/LINE.md', 'w').write('\n'.join(md) + '\n')
print('\n'.join(md))
