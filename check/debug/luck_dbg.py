# luck_dbg.py TRACKED.jsonl.gz GID...: the Luck trajectory of a game beside what the player read (ANCHOR=0: events only)
import os, sys, json, gzip
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
from tracker import luck as L
from luck_score import band, NAME
want = set(sys.argv[2:])
anchor = os.environ.get('ANCHOR', '1') != '0'
for g in map(json.loads, gzip.open(sys.argv[1], 'rt')):
    if str(g.get('gid')) not in want or 'err' in g: continue
    obs = [o for o in g['obs'] if not (o['k'] == 'enl' and o.get('final'))]
    out, end, _ = L.account(obs, g['rows'], 1, align=g['align'], anchor=anchor)
    print('==', g['gid'], g['role'], g['align'], g.get('align0'), 'turns', g['turns'], 'sessions', g.get('sessions'), 'truth', g['truth'], 'end', end)
    stones, last = [], None
    for r in g['rows']:
        if 'inv' in r:
            c = (L.carried(r['inv']), tuple(x['t'] for x in r['inv']))
            if c != last:
                stones.append((r['s'], r['turn'], c[0][3], list(c[1])))
                last = c
    for x in stones[:int(os.environ.get('NST', 30))]:
        print('  stones', x)
    ei = iter([o for o in L.readings(obs) if o['k'] == 'enl'])
    for n in out:
        extra = ''
        if n['why'] == 'enl':
            o = next(ei)
            extra = f"READ {NAME[o.get('band', 0)]} more={o.get('more')} magic={o['magic']} complete={o['complete']}" + \
                    ('' if not o['complete'] or o.get('band', 0) == band(n['Luck']) else '   <<<< MISS')
        print(f"  s{n['s']} t{n['turn']:>6} uluck {n['uluck']:>3} Luck {n['Luck']:>3} {n['why']:14} {extra}")
    for o in obs:
        if o['k'] in ('gem_buddy', 'gem_cross', 'clover', 'sac', 'gem'):
            print('    ', o['k'], o['s'], o['turn'], repr(o.get('what')), (o.get('cands') or [])[:6], o.get('out') or '', o.get('by') or '', o.get('gem') or '', o.get('how') or '')
