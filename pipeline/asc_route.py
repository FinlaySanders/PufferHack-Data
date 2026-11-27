# asc_route.py [VERSION_PREFIX]: the route of ascensions from out/ascension/run (tracker with levels.py) -> out/ascension/ROUTE.md:
# first arrival at each branch and special level (share, turn, XL), pairwise order, the common openings, kit at the landmarks.
import os, sys, gzip, json, glob, collections, itertools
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
for g in G:
    G[g].sort(key=lambda r: r['turn'])
N = len(G)
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
fmt = lambda xs: f'{q(xs, .5):,} ({q(xs, .25):,}-{q(xs, .75):,})' if xs else '-'
LM = [('enter the Gnomish Mines', ('branch', 'mines')), ('Minetown', ('special', 'minetown')), ('enter Sokoban', ('branch', 'sokoban')),
      ('Oracle', ('special', 'oracle')), ('Sokoban top level (prize)', ('special', 'sokoban_1')), ("Mines' End", ('special', 'mines_end')),
      ('Big Room', ('special', 'bigroom')), ('quest portal level', ('special', 'quest_portal')), ('enter the Quest', ('branch', 'quest')),
      ('Rogue level', ('special', 'rogue')), ('Fort Ludios', ('branch', 'ludios')), ('Medusa', ('special', 'medusa')),
      ('Castle', ('special', 'castle')), ('Valley (enter Gehennom)', ('special', 'valley')), ('Juiblex', ('special', 'juiblex')),
      ('Orcus Town', ('special', 'orcus')), ('Asmodeus', ('special', 'asmodeus')), ('Baalzebub', ('special', 'baalzebub')),
      ("Wizard's Tower level", ('special', 'wizard_tower')), ("enter Vlad's Tower", ('branch', 'vlad')), ("Vlad's Tower top", ('special', 'vlad_1')),
      ('vibrating square level', ('special', 'vibrating_square')), ('Sanctum', ('special', 'sanctum')), ('endgame', ('branch', 'endgame')),
      ('ascended', ('end', None))]
first = {}
for g, rs in G.items():
    d = {}
    mx = 0
    for r in rs:
        st = r.get('stats') or {}
        if isinstance(st.get('depth'), int) and st.get('branch') not in ('endgame', 'quest'):
            mx = max(mx, st['depth'])
        for name, key in LM:
            if name not in d and (r['pt'], r['pv']) == key:
                d[name] = (r['turn'], st.get('xl'), mx, r)
    first[g] = d
md = [f'# The route of {V} ascensions ({N:,} games, tracker levels.py)', '',
      'First arrival at each branch and special level. Share = ascensions that went there (tracked); turn and XL at arrival.', '',
      '| landmark | share | turn | XL | deepest level so far |', '|---|---|---|---|---|']
rows = []
for name, _ in LM:
    h = [d[name] for d in first.values() if name in d]
    rows.append((q([x[0] for x in h], .5) or 10 ** 9, f"| {name} | {100 * len(h) / N:.0f}% | {fmt([x[0] for x in h])} | "
                 f"{q([x[1] for x in h if isinstance(x[1], int)], .5)} | {q([x[2] for x in h], .5)} |"))
md += [r for _, r in sorted(rows)]
# pairwise order
EARLY = ['enter the Gnomish Mines', 'Minetown', 'enter Sokoban', 'Oracle', 'Sokoban top level (prize)', "Mines' End", 'quest portal level',
         'enter the Quest', 'Medusa', 'Castle', 'Valley (enter Gehennom)', "enter Vlad's Tower", "Wizard's Tower level", 'vibrating square level']
md += ['', '## Which comes first (share of games with both where the row comes before the column)', '',
       '| | ' + ' | '.join(EARLY) + ' |', '|---|' + '---|' * len(EARLY)]
for a in EARLY:
    cells = []
    for b in EARLY:
        if a == b:
            cells.append('')
            continue
        both = [d for d in first.values() if a in d and b in d]
        cells.append(f'{100 * sum(d[a][0] < d[b][0] for d in both) / len(both):.0f}%' if len(both) >= 30 else '-')
    md.append(f'| {a} | ' + ' | '.join(cells) + ' |')
# openings: order of the first visits to the early-game landmarks
OPEN = ['Minetown', 'enter Sokoban', 'Sokoban top level (prize)', "Mines' End", 'quest portal level']
seqs = collections.Counter()
for d in first.values():
    seq = tuple(n for n in sorted(OPEN, key=lambda n: d[n][0] if n in d else 10 ** 9) if n in d)
    seqs[seq] += 1
md += ['', '## Openings: order of first arrival at ' + ', '.join(OPEN), '', '| order | games |', '|---|---|']
for seq, n in seqs.most_common(10):
    md.append(f"| {' -> '.join(seq)} | {100 * n / N:.1f}% |")
# kit at landmarks
SLOTS = ('body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'amulet', 'weapon')
PROPS = ('antimagic', 'reflecting', 'fast', 'poison_res', 'telepat', 'fire_res', 'free_action')
md += ['', '## Kit on arrival (confident snapshots: a full inventory view within 1000 turns)', '']
for name in ['Minetown', 'enter Sokoban', 'Sokoban top level (prize)', "Mines' End", 'quest portal level', 'enter the Quest', 'Medusa',
             'Castle', 'Valley (enter Gehennom)', "enter Vlad's Tower", 'Sanctum', 'endgame']:
    rs = [d[name][3] for d in first.values() if name in d and d[name][3].get('ll') is not None and d[name][3]['turn'] - d[name][3]['ll'] <= 1000]
    if len(rs) < 30:
        continue
    md.append(f"**{name}** (n={len(rs):,}; median XL {q([r['stats'].get('xl') for r in rs if isinstance(r['stats'].get('xl'), int)], .5)}, "
              f"AC {q([r['stats'].get('ac') for r in rs if isinstance(r['stats'].get('ac'), int)], .5)}, HP max {q([r['stats'].get('hpmax') for r in rs if isinstance(r['stats'].get('hpmax'), int)], .5)}): "
              + ', '.join(f"{p} {100 * sum(p in ((r.get('props') or {}).get('p') or {}) for r in rs) / len(rs):.0f}%" for p in PROPS))
    md.append('')
    for slot in SLOTS:
        c = collections.Counter()
        for r in rs:
            worn = {}
            for it in r.get('inv') or []:
                for s in it.get('worn') or ():
                    worn[s] = A.item_name(it)
            c[worn.get(slot, 'none')] += 1
        md.append(f'- {slot}: ' + ', '.join(f'{k} {100 * v / len(rs):.0f}%' for k, v in c.most_common(4)))
    md.append('')
open(f'{P}/out/ascension/ROUTE{"" if V == "3.6" else "_" + V}.md', 'w').write('\n'.join(md) + '\n')
print('\n'.join(md[:60]))
