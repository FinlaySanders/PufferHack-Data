# asc_minimal.py [VERSION_PREFIX]: what all ascensions do and what the leanest ones skip (out/ascension/run) -> out/ascension/MINIMAL.md
import os, sys, gzip, json, glob, sqlite3, collections
sys.path.insert(0, os.path.dirname(__file__))
import aggregate as A

P = A.P
V = sys.argv[1] if len(sys.argv) > 1 else '3.6'
G = collections.defaultdict(list)
for f in glob.glob(f'{P}/out/ascension/run/snap/*/w*.jsonl.gz'):
    if not os.path.exists(f'{P}/out/ascension/run/done/' + f.split('/')[-2]):
        continue
    for line in gzip.open(f, 'rt'):
        r = json.loads(line)
        if r['version'].startswith(V) and r['death'] == 'ascended' and isinstance(r.get('turn'), int):
            G[r['gameid']].append(r)
con = sqlite3.connect(f'{P}/out/games.sqlite'); con.row_factory = sqlite3.Row
X = {r['gameid']: dict(r) for r in con.execute('SELECT gameid, turns, realtime, achieve, conduct, role, race, align FROM games WHERE death="ascended"')}
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
OPTIONAL = [('Minetown', ('special', 'minetown')), ("Mines' End", ('special', 'mines_end')), ('Sokoban', ('branch', 'sokoban')),
            ('Sokoban top', ('special', 'sokoban_1')), ('Oracle level seen', ('special', 'oracle')), ('Big Room', ('special', 'bigroom')),
            ('Fort Ludios', ('branch', 'ludios')), ('Orcus Town', ('special', 'orcus'))]
REQUIRED = [('Quest', ('branch', 'quest')), ('Medusa (level seen)', ('special', 'medusa')), ('Castle', ('special', 'castle')),
            ('Valley', ('special', 'valley')), ("Vlad's Tower", ('branch', 'vlad')), ("Wizard's Tower level", ('special', 'wizard_tower')),
            ('vibrating square', ('special', 'vibrating_square')), ('Sanctum', ('special', 'sanctum')), ('endgame', ('branch', 'endgame'))]
ITEMS = ['unicorn horn', 'wand of digging', 'bag of holding', 'luckstone', 'speed boots', 'ring of levitation', 'ring of free action',
         'amulet of life saving', 'amulet of reflection', 'wand of wishing', 'magic marker', 'pick-axe', 'blindfold', 'towel',
         'silver dragon scale mail', 'gray dragon scale mail', 'gauntlets of power', 'helm of brilliance', 'cloak of magic resistance',
         'shield of reflection', 'wand of death', 'wand of teleportation', 'ring of conflict', 'magic lamp', 'stethoscope', 'tinning kit']
PROPS = ['antimagic', 'reflecting', 'fast', 'poison_res', 'telepat', 'fire_res', 'cold_res', 'sleep_res', 'shock_res', 'see_invis',
         'free_action', 'teleport_control', 'disint_res', 'levitation']
games = {}
for g, rs in G.items():
    rs.sort(key=lambda r: r['turn'])
    seen = {(r['pt'], r['pv']) for r in rs}
    items, props = set(), set()
    for r in rs:
        for it in r.get('inv') or []:
            items.add(A.item_name(it))
        props |= set(((r.get('props') or {}).get('p') or {}))
    games[g] = {'seen': seen, 'items': items, 'props': props, 'turns': X.get(g, {}).get('turns') or rs[-1]['turn'],
                'real': X.get(g, {}).get('realtime'), 'role': rs[0]['role']}
N = len(games)
md = [f'# What {V} ascensions all do, and what the leanest skip ({N:,} ascensions re-tracked with branch labels)', '']
md += ['## Places', '', '| | share of ascensions |', '|---|---|']
for name, key in REQUIRED + OPTIONAL:
    md.append(f"| {name}{' (optional)' if (name, key) in OPTIONAL else ''} | {100 * sum(key in x['seen'] for x in games.values()) / N:.1f}% |")
md += ['', '## Ever carried / ever had (any snapshot)', '', ', '.join(f"{i} {100 * sum(i in x['items'] for x in games.values()) / N:.0f}%" for i in ITEMS), '',
       ', '.join(f"{p} {100 * sum(p in x['props'] for x in games.values()) / N:.0f}%" for p in PROPS), '']
# optional content vs speed
quart = sorted(games.values(), key=lambda x: x['turns'])
k = len(quart) // 4
groups = [('fastest 25%', quart[:k]), ('middle 50%', quart[k:3 * k]), ('slowest 25%', quart[3 * k:])]
md += ['## Optional places by speed (turns to ascend)', '', '| | ' + ' | '.join(f'{n} (turns {q([x["turns"] for x in gs], .5):,})' for n, gs in groups) + ' |',
       '|---|' + '---|' * len(groups)]
for name, key in OPTIONAL:
    md.append(f'| {name} | ' + ' | '.join(f"{100 * sum(key in x['seen'] for x in gs) / len(gs):.0f}%" for _, gs in groups) + ' |')
for i in ['bag of holding', 'luckstone', 'amulet of reflection', 'magic marker', 'wand of wishing', 'speed boots', 'gray dragon scale mail', 'silver dragon scale mail']:
    md.append(f'| has {i} | ' + ' | '.join(f"{100 * sum(i in x['items'] for x in gs) / len(gs):.0f}%" for _, gs in groups) + ' |')
md.append('| roles | ' + ' | '.join(', '.join(f'{r} {100 * c / len(gs):.0f}%' for r, c in collections.Counter(x['role'] for x in gs).most_common(3)) for _, gs in groups) + ' |')
# leanest: skipped optional early branches
lean = [x for x in games.values() if ('branch', 'sokoban') not in x['seen'] or ('special', 'mines_end') not in x['seen']]
skip_both = [x for x in games.values() if ('special', 'sokoban_1') not in x['seen'] and ('special', 'mines_end') not in x['seen']]
nmines = [x for x in games.values() if ('branch', 'mines') not in x['seen']]
md += ['', '## Lean ascensions', '',
       f"- skipped Sokoban's top level and Mines' End both: {len(skip_both)} ({100 * len(skip_both) / N:.1f}%), median turns "
       f"{q([x['turns'] for x in skip_both], .5):,} (all: {q([x['turns'] for x in games.values()], .5):,})",
       f"- never entered the Gnomish Mines: {len(nmines)} ({100 * len(nmines) / N:.1f}%), median turns {q([x['turns'] for x in nmines], .5)}",
       f"- optional places visited per ascension (of {len(OPTIONAL)}): " + ', '.join(f'{n}: {100 * c / N:.0f}%' for n, c in sorted(collections.Counter(sum(key in x['seen'] for _, key in OPTIONAL) for x in games.values()).items())),
       f"- turns: p10 {q([x['turns'] for x in games.values()], .1):,}, p50 {q([x['turns'] for x in games.values()], .5):,}, p90 {q([x['turns'] for x in games.values()], .9):,}"]
open(f'{P}/out/ascension/MINIMAL{"" if V == "3.6" else "_" + V}.md', 'w').write('\n'.join(md) + '\n')
print('\n'.join(md))
