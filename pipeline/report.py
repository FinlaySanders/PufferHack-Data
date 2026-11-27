# report.py: out/profiles/counts.pkl -> out/profiles/PROFILES.md (+ CSVs). What NAO players have at each point of the game:
# reach, stats, intrinsics, worn equipment, key items, inventory size, artifacts, with n and confidence on every table.
import os, csv, pickle, collections

import paths
P = paths.DATA
OUT = f'{P}/out/profiles'
DEPTHS = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 20, 22, 25, 27, 30, 35, 40, 45, 50)
KEY_DEPTHS = (1, 3, 5, 10, 15, 20, 25, 30, 40, 50)
XLS = (3, 5, 8, 10, 12, 14, 16, 18, 20, 25, 30)
TURNS = (1000, 2000, 5000, 10000, 20000, 30000, 50000, 100000)
KEY_ITEMS = ('bag of holding', 'sack', 'oilskin sack', 'bag of tricks', 'unicorn horn', 'luckstone', 'magic marker', 'magic lamp',
             'skeleton key', 'lock pick', 'credit card', 'pick-axe', 'dwarvish mattock', 'stethoscope', 'tinning kit', 'blindfold', 'towel',
             'magic whistle', 'tin whistle', 'Bell of Opening', 'Candelabrum of Invocation', 'Book of the Dead', 'Amulet of Yendor',
             'wand of wishing', 'wand of death', 'wand of digging', 'wand of teleportation', 'wand of sleep', 'wand of striking',
             'wand of magic missile', 'wand of fire', 'wand of cold', 'wand of lightning', 'wand of create monster', 'wand of polymorph',
             'wand of cancellation', 'wand of enlightenment', 'wand of slow monster', 'wand of speed monster', 'wand of undead turning',
             'wand of make invisible', 'wand of opening', 'wand of locking', 'wand of probing', 'wand of light', 'wand of secret door detection',
             'amulet of life saving', 'amulet of reflection', 'amulet of ESP', 'amulet of magical breathing', 'amulet versus poison',
             'ring of levitation', 'ring of free action', 'ring of conflict', 'ring of slow digestion', 'ring of teleport control',
             'ring of regeneration', 'ring of poison resistance', 'ring of see invisible', 'ring of invisibility', 'ring of fire resistance',
             'ring of polymorph control', 'potion of holy water', 'potion of full healing', 'potion of extra healing', 'potion of healing',
             'potion of gain level', 'scroll of genocide', 'scroll of charging', 'scroll of enchant armor', 'scroll of enchant weapon',
             'scroll of remove curse', 'scroll of teleportation', 'scroll of identify', 'spellbook of identify', 'food ration', 'cram ration',
             'lembas wafer', 'tin', 'egg', 'fortune cookie', 'apple', 'carrot', 'tripe ration', 'gold piece')
PROPS = ('fast', 'poison_res', 'sleep_res', 'cold_res', 'fire_res', 'shock_res', 'disint_res', 'drain_res', 'antimagic', 'reflecting',
         'telepat', 'see_invis', 'teleport_control', 'teleport', 'free_action', 'stealth', 'searching', 'warning', 'infravision', 'protection',
         'regeneration', 'slow_digestion', 'invis', 'levitation', 'half_spdam', 'half_phdam', 'lifesaved', 'polymorph_control')
SLOTS = ('weapon', 'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt', 'amulet', 'ring')  # ring = left_ring + right_ring
STATS = ('xl', 'hpmax', 'pwmax', 'ac', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'gold', 'turn')


def quant(c, stat, qs=(0.1, 0.5, 0.9)):
    """weighted quantiles from the binned histogram (bin upper edges)"""
    h = sorted((float(k.split(':')[2]), v) for k, v in c.items() if k.startswith(f'stat:{stat}:'))
    tot = sum(v for _, v in h)
    if not tot:
        return None
    out, acc, i = [], 0.0, 0
    for q in qs:
        while i < len(h) and acc + h[i][1] < q * tot:
            acc += h[i][1]; i += 1
        out.append(h[min(i, len(h) - 1)][0])
    return out


def fmt_q(q, stat):
    if q is None:
        return '-'
    f = (lambda x: f'{int(x)}')
    if stat == 'st_raw':
        f = lambda x: ('18/' + (f'{int(x) - 18:02d}' if x < 118 else '**')) if 18 < x <= 118 else (f'{int(x) - 100}' if x > 118 else f'{int(x)}')
    return f'{f(q[1])} ({f(q[0])}-{f(q[2])})'


def rate(c, k):
    return c.get(k, 0.0) / c['n'] if c.get('n') else 0.0


def confident(c):
    n = c.get('n', 0)
    rec = sum(v for k, v in c.items() if k.startswith('since_listing:') and k.split(':')[1] not in ('never', '1001'))
    return rec / n if n else 0.0


def pt_label(kind, val):
    return {'maxdepth': f'reach DL{val}', 'xl': f'reach XL{val}', 'turn': f'turn {val}', 'end': 'end of game',
            'branch': f'enter {val}', 'level': f'level {val}'}[kind]


def agent_section(C):
    """the champion agent's engine ground-truth games (exact state, true item types) next to 3.6 humans at the same depths"""
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    import aggregate
    d = f'{P}/out/agent/snap_mid'
    if not os.path.exists(f'{d}/w00.jsonl.gz'):
        return []
    A = aggregate.one_part(d)
    md = ['## Our champion agent next to 3.6 humans', '',
          'Agent: 100 natural champion games on the lean engine with exact state at every key (nh-tracker data/corpus/mid), same',
          'points. Agent items are true types; human items are what the player had identified, so human item rates are lower',
          'bounds. Each cell: agent / human.', '',
          '| point | games | turn at arrival | XL | HP max | AC | fast | poison res | sleep res | see invis | telepathy | magic res | reflection |',
          '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for v in (1, 2, 3, 4, 5, 6, 8, 10, 12, 15):
        a, h = A.get(('3.6', 'all', 'maxdepth', v)), C.get(('3.6', 'all', 'maxdepth', v))
        if not a or not h or a['n'] < 10:
            continue
        cell = lambda st: f"{fmt_q(quant(a, st), st).split(' ')[0]} / {fmt_q(quant(h, st), st).split(' ')[0]}"
        pr = lambda p: f"{100 * rate(a, 'prop:' + p):.0f}% / {100 * rate(h, 'prop:' + p):.0f}%"
        md.append(f"| DL{v} | {a['n']:,.0f} / {h['n']:,.0f} | {cell('turn')} | {cell('xl')} | {cell('hpmax')} | {cell('ac')} | "
                  + ' | '.join(pr(p) for p in ('fast', 'poison_res', 'sleep_res', 'see_invis', 'telepat', 'antimagic', 'reflecting')) + ' |')
    md += ['', '| point | items carried | unicorn horn | any bag | wand of digging | any wand (identified or not) | holy water | food ration | pick-axe |',
           '|---|---|---|---|---|---|---|---|---|']
    for v in (1, 3, 5, 8, 10):
        a, h = A.get(('3.6', 'all', 'maxdepth', v)), C.get(('3.6', 'all', 'maxdepth', v))
        if not a or not h or a['n'] < 10:
            continue
        r2 = lambda k: f"{100 * rate(a, k):.0f}% / {100 * rate(h, k):.0f}%"
        bag = lambda c: sum(rate(c, 'has:' + b) for b in ('bag of holding', 'sack', 'oilskin sack', 'bag of tricks'))
        wands = lambda c: rate(c, 'clsany:/')
        md.append(f"| DL{v} | {a['items'] / a['n']:.1f} / {h['items'] / h['n']:.1f} | {r2('has:unicorn horn')} | {100 * min(bag(a), 1):.0f}% / {100 * min(bag(h), 1):.0f}% | "
                  f"{r2('has:wand of digging')} | {100 * wands(a):.0f}% / {100 * wands(h):.0f}% | {r2('has:potion of holy water')} | {r2('has:food ration')} | {r2('has:pick-axe')} |")
    md.append('')
    return md


def main():
    import sys
    d = pickle.load(open(sys.argv[1] if len(sys.argv) > 1 else f'{OUT}/counts.pkl', 'rb'))
    C = d['counts']
    md = ['# What NAO players have at each point of the game', '',
          f"Source: NLD-NAO ({len([p for p in d['parts'] if '_fix' not in p])} of 40 parts, plus {len([p for p in d['parts'] if '_fix' in p])} re-run sets), human games on nethack.alt.org 2009-2020, tracked frame by frame",
          '(nh-tracker, multi-session) and snapshotted at each point. Cohort 3.6 = every NetHack 3.6.x game; 3.4.3 = a 25% sample',
          'weighted x4. Percentages are of games that reached the point. Accuracy notes at the end (out/accuracy/ACC_SNAP.md).', '']
    for coh in ('3.6', '3.4.3'):
        md += [f'## Cohort {coh}', '']
        # reach table
        md += ['### Reaching each depth', '',
               '| point | games | turn at arrival, median (p10-p90) | XL | HP max | AC | ascended share | item detail confidence |',
               '|---|---|---|---|---|---|---|---|']
        for v in DEPTHS:
            c = C.get((coh, 'all', 'maxdepth', v))
            if not c:
                continue
            asc = C.get((coh, 'out:ascended', 'maxdepth', v), {}).get('n', 0.0)
            md.append(f"| DL{v} | {c['n']:,.0f} | {fmt_q(quant(c, 'turn'), 'turn')} | {fmt_q(quant(c, 'xl'), 'xl')} | "
                      f"{fmt_q(quant(c, 'hpmax'), 'hpmax')} | {fmt_q(quant(c, 'ac'), 'ac')} | {100 * asc / c['n']:.1f}% | {100 * confident(c):.0f}% |")
        md += ['', '"item detail confidence" = share of snapshots with a full inventory listing (tty `i` or an uncut curses panel)',
               'within 1000 turns: item text, quantity and BUC are 97-100% right there, 45-65% without (engine ground truth).', '']
        # stats at key depths
        AT = ('st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'pwmax', 'gold')
        md += ['### Attributes at first arrival, median (p10-p90)', '', '| point | St | Dx | Co | In | Wi | Ch | Pw max | gold |', '|---|' + '---|' * 8]
        for v in KEY_DEPTHS:
            c = C.get((coh, 'all', 'maxdepth', v))
            if c:
                md.append(f'| DL{v} | ' + ' | '.join(fmt_q(quant(c, s), s) for s in AT) + ' |')
        md.append('')
        # intrinsics
        cols = [v for v in KEY_DEPTHS if (coh, 'all', 'maxdepth', v) in C]
        md += ['### Properties (intrinsic or from worn items) by depth reached', '',
               '| property | ' + ' | '.join(f'DL{v}' for v in cols) + ' |', '|---|' + '---|' * len(cols)]
        for p in PROPS:
            vals = [rate(C[(coh, 'all', 'maxdepth', v)], 'prop:' + p) for v in cols]
            if max(vals) >= 0.02:
                md.append(f'| {p} | ' + ' | '.join(f'{100 * x:.0f}%' for x in vals) + ' |')
        md.append('')
        # worn equipment
        md += ['### Worn and wielded, most common per slot', '',
               'From snapshots with a full inventory listing or an uncut curses panel within 1000 turns (n shown); items are often',
               'missing from the others (accuracy/ACC_SNAP.md, ACC_HUMAN.md).', '']
        for v in (5, 10, 20, 30, 45):
            c = C.get((coh, 'all|conf', 'maxdepth', v))
            if not c:
                continue
            md += [f'**DL{v}** (n={c["n"]:,.0f}):', '']
            for s in SLOTS:
                keys = ('left_ring', 'right_ring') if s == 'ring' else (s,)
                acc = collections.Counter()
                for k, x in c.items():
                    for kk in keys:
                        if k.startswith(f'worn:{kk}:'):
                            acc[k.split(':', 2)[2]] += x
                worn = sorted(((x / c['n'], nm) for nm, x in acc.items()), reverse=True)[:5]
                empty = 1 - max(rate(c, f'wornslot:{kk}') for kk in keys)
                if worn:
                    md.append(f'- {s}: ' + ', '.join(f'{nm} {100 * f:.0f}%' for f, nm in worn) + f'; none {100 * empty:.0f}%')
            md.append('')
        # key items
        ccols = [v for v in cols if (coh, 'all|conf', 'maxdepth', v) in C]
        md += ['### Key items carried (share of games, any quantity)', '', 'Confident snapshots only (a listing or uncut panel within 1000 turns); n per column: '
               + ', '.join(f"DL{v} {C[(coh, 'all|conf', 'maxdepth', v)]['n']:,.0f}" for v in ccols), '',
               '| item | ' + ' | '.join(f'DL{v}' for v in ccols) + ' |', '|---|' + '---|' * len(ccols)]
        ccols = [v for v in cols if (coh, 'all|conf', 'maxdepth', v) in C]
        for it in KEY_ITEMS:
            vals = [rate(C[(coh, 'all|conf', 'maxdepth', v)], 'has:' + it) for v in ccols]
            if max(vals) >= 0.02:
                md.append(f'| {it} | ' + ' | '.join(f'{100 * x:.0f}%' for x in vals) + ' |')
        md += ['', 'Unidentified items are counted under their appearance, not here: these rates are what the player had *identified*',
               '(by name or by type knowledge), so they are lower bounds for items commonly carried unidentified (wands, rings, amulets).', '']
        # artifacts and inventory size
        md += ['### Artifacts and inventory size', '', '| point | items carried, mean | any artifact | most common artifacts |', '|---|---|---|---|']
        for v in [v for v in cols if (coh, 'all|conf', 'maxdepth', v) in C]:
            c = C[(coh, 'all|conf', 'maxdepth', v)]
            arts = sorted(((x / c['n'], k[4:]) for k, x in c.items() if k.startswith('art:')), reverse=True)
            anyart = sum(x for x, _ in arts)
            md.append(f"| DL{v} | {c['items'] / c['n']:.1f} | {100 * min(anyart, 1):.0f}% (sum of rates) | " + ', '.join(f'{nm} {100 * f:.0f}%' for f, nm in arts[:4]) + ' |')
        md.append('')
        # ascenders vs others
        md += ['### Ascenders vs everyone else at the same depth', '', '| point | games (asc / other) | XL asc / other | AC asc / other | reflection | magic res | speed |',
               '|---|---|---|---|---|---|---|']
        for v in (5, 10, 15, 20, 25, 30):
            a, o = C.get((coh, 'out:ascended', 'maxdepth', v)), C.get((coh, 'out:other', 'maxdepth', v))
            if not a or not o:
                continue
            md.append(f"| DL{v} | {a['n']:,.0f} / {o['n']:,.0f} | {fmt_q(quant(a, 'xl'), 'xl')} / {fmt_q(quant(o, 'xl'), 'xl')} | "
                      f"{fmt_q(quant(a, 'ac'), 'ac')} / {fmt_q(quant(o, 'ac'), 'ac')} | {100 * rate(a, 'prop:reflecting'):.0f}% / {100 * rate(o, 'prop:reflecting'):.0f}% | "
                      f"{100 * rate(a, 'prop:antimagic'):.0f}% / {100 * rate(o, 'prop:antimagic'):.0f}% | {100 * rate(a, 'prop:fast'):.0f}% / {100 * rate(o, 'prop:fast'):.0f}% |")
        md.append('')
        # by role
        roles = sorted({k[1][5:] for k in C if k[0] == coh and k[1].startswith('role:')})
        for v in (5, 10, 20):
            if (coh, 'all', 'maxdepth', v) not in C:
                continue
            md += [f'### By role at DL{v}', '', '| role | games | XL | AC | HP max | magic res | reflection | telepathy | fast | poison res | most common body armor | most common weapon |',
                   '|---|---|---|---|---|---|---|---|---|---|---|---|']
            for ro in roles:
                c = C.get((coh, 'role:' + ro, 'maxdepth', v))
                if not c or c['n_raw'] < 20:
                    continue
                top = lambda slot: max(((x, k.split(':', 2)[2]) for k, x in c.items() if k.startswith(f'worn:{slot}:')), default=(0, '-'))
                tb, tw = top('body'), top('weapon')
                md.append(f"| {ro} | {c['n']:,.0f} | {fmt_q(quant(c, 'xl'), 'xl')} | {fmt_q(quant(c, 'ac'), 'ac')} | {fmt_q(quant(c, 'hpmax'), 'hpmax')} | "
                          + ' | '.join(f"{100 * rate(c, 'prop:' + p):.0f}%" for p in ('antimagic', 'reflecting', 'telepat', 'fast', 'poison_res'))
                          + f" | {tb[1]} {100 * tb[0] / c['n']:.0f}% | {tw[1]} {100 * tw[0] / c['n']:.0f}% |")
            md.append('')
        # XL and turn checkpoints
        md += ['### By experience level and by turn', '', '| point | games | depth reached (median) | AC | reflection | magic res |', '|---|---|---|---|---|---|']
        for kind, vals in (('xl', XLS), ('turn', TURNS)):
            for v in vals:
                c = C.get((coh, 'all', kind, v))
                if c:
                    md.append(f"| {pt_label(kind, v)} | {c['n']:,.0f} | - | {fmt_q(quant(c, 'ac'), 'ac')} | {100 * rate(c, 'prop:reflecting'):.0f}% | {100 * rate(c, 'prop:antimagic'):.0f}% |")
        md.append('')
    md += agent_section(C)
    md += ['## Accuracy and caveats', '',
           '- Engine ground truth at these snapshot points (accuracy/ACC_SNAP.md): status fields 100%; with a full inventory listing',
           '  in the last 1000 turns, item letters 99.3-100%, text 99.2-99.9%, quantity 99.6-99.9%, BUC 97%, enchantment 99.4%, worn',
           '  99.8%; without any listing item text ~50%. Intrinsics from level tables and announced gains 100%, silent gains ~26%.',
           '- Human end states vs NAO dumplogs (accuracy/ACC_HUMAN.md): tty games ~99% on item letters, types, quantity, BUC and worn;',
           '  curses games the same or better (letters 99.9%, 61 games; layouts read since tracker 1cb89b9). Games that rarely list their',
           '  inventory keep fewer item details: item tables use confident snapshots only.',
           '- Item tables count what the player had *identified*. Share of carried items unidentified at game end (dumplog truth):']
    gap = f'{P}/out/accuracy/IDENT_GAP.txt'
    if os.path.exists(gap):
        md += ['  ' + x.strip() for x in open(gap).read().splitlines()[2:] if x.strip()]
    md += ['  (food: corpse names are not object types, not an identification gap.)',
           '- Survivorship: players who reach a depth are better than average; the ascended share column shows how strongly.',
           '- The status line cannot tell the Mines, Sokoban or Gehennom from the main dungeon: depth is the axis; quest, Ludios and',
           '  the endgame are recognised. One game shows Dlvl:-10 (negative depths never create depth points).',
           '- 3.4.3 is a deterministic 25% sample weighted x4. 5 games were skipped by the per-game guards (> 2 GB or > 20 min).', '']
    os.makedirs(OUT, exist_ok=True)
    open(f'{OUT}/PROFILES.md', 'w').write('\n'.join(md) + '\n')
    # flat CSV: every (cohort, split, point, metric) rate
    import gzip
    with gzip.open(f'{OUT}/profile_rates.csv.gz', 'wt', newline='') as f:  # rates >= 0.2% of the main splits; counts.pkl has everything
        w = csv.writer(f)
        w.writerow(['cohort', 'split', 'point', 'value', 'metric', 'rate', 'n_weighted', 'n_games'])
        for (coh, split, kind, val), c in sorted(C.items(), key=lambda x: str(x[0])):
            if not (split in ('all', 'all|conf', 'out:ascended', 'out:other', 'out:ascended|conf', 'out:other|conf') or
                    (split.startswith('role:') and kind in ('maxdepth', 'xl', 'end'))):
                continue
            for m, x in c.items():
                if m.startswith(('has:', 'prop:', 'worn:', 'art:', 'clsany:', 'wornslot:')) and x / c['n'] >= 0.002:
                    w.writerow([coh, split, kind, val, m, round(x / c['n'], 5), round(c['n'], 1), int(c['n_raw'])])
    print(f'{OUT}/PROFILES.md: {len(md)} lines')


if __name__ == '__main__':
    main()
