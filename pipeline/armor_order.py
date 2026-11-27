# armor_order.py: for 3.6 ascensions, when and where each kind of armor is first worn (first snapshot with it worn: depth, turn,
# dungeon branch), and AC on arriving at the Castle split by whether the player had wished yet
import gzip, json, glob, collections, statistics as st
import paths
P = f'{paths.DATA}/out/ascension/run/snap'
SLOTS = {'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield'}
games = collections.defaultdict(list)
for f in sorted(glob.glob(f'{P}/*/w*.jsonl.gz')):
    for line in gzip.open(f, 'rt'):
        r = json.loads(line)
        if not r['version'].startswith('3.6') or not isinstance(r.get('turn'), int): continue
        worn = tuple(sorted({(it.get('base') or '').replace('pair of ', '').replace('set of ', '') for it in r.get('inv') or [] if set(it.get('worn') or []) & SLOTS}))
        ok = r.get('ll') is not None and r['turn'] - r['ll'] <= 1000
        games[r['gameid']].append((r['turn'], r['stats'].get('depth'), r['stats'].get('dungeon'), worn, ok, (r['pt'], r['pv']), r['stats'].get('ac'), (r.get('conduct') or {}).get('wishes', 0)))
first = collections.defaultdict(list); n_games = len(games)
castle = []
for gid, snaps in games.items():
    snaps.sort(key=lambda s: s[0])
    seen = {}
    for t, d, dun, worn, ok, pt, acv, w in snaps:
        if not ok: continue
        for item in worn:
            if item and item not in seen: seen[item] = (t, d, dun)
        if pt == ('special', 'castle') and isinstance(acv, int):
            castle.append((acv, w, worn))
    for item, v in seen.items(): first[item].append(v)
print(f'{n_games} ascensions; armor first worn (share of ascensions, median turn and depth, where):')
rows = sorted(first.items(), key=lambda kv: -len(kv[1]))[:30]
for item, v in sorted(rows, key=lambda kv: st.median(x[0] for x in kv[1])):
    where = collections.Counter((x[2] or '?').replace('The ', '') for x in v).most_common(2)
    start = sum(x[0] <= 5 for x in v) / len(v)
    print(f'  {item:28s} {100 * len(v) / n_games:3.0f}%  turn {st.median(x[0] for x in v):7,.0f}  DL {st.median(x[1] for x in v if isinstance(x[1], int)):4.0f}'
          f"  {'(starting kit ' + str(round(100 * start)) + '%) ' if start > 0.05 else ''}where: " + ', '.join(f'{k} {100 * c / len(v):.0f}%' for k, c in where))
nw = [c for c in castle if c[1] == 0]; ww = [c for c in castle if c[1] > 0]
print(f'Castle arrival: {len(castle)} games; no wish yet {100 * len(nw) / len(castle):.0f}%: median AC {st.median(c[0] for c in nw):+.0f}, AC <= -20 {100 * sum(c[0] <= -20 for c in nw) / len(nw):.0f}%')
print(f'                had wished ({100 * len(ww) / len(castle):.0f}%): median AC {st.median(c[0] for c in ww):+.0f}, AC <= -20 {100 * sum(c[0] <= -20 for c in ww) / len(ww):.0f}%; median wishes {st.median(c[1] for c in ww):.0f}')
for lab, grp in (('no wish', nw), ('wished', ww)):
    body = collections.Counter(next((x for x in c[2] if x.endswith(('mail', 'coat', 'armor', 'scales'))), '(none)') for c in grp)
    print(f'  body armor, {lab}: ' + ', '.join(f'{k} {100 * v / len(grp):.0f}%' for k, v in body.most_common(5)))
