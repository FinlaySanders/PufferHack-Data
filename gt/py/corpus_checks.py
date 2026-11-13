# corpus_checks.py RES_FILE...: per family totals of the corpus_one.sh result lines (stock check, py/ttycheck_ref.py
# screen checks, inferred terminal size, timings) and the games with unexplained screen differences
import re, sys, collections
agg = collections.defaultdict(collections.Counter)
odd = []
for p in sys.argv[1:]:
    for l in open(p):
        f = l.split()
        if len(f) < 3 or 'check[' not in l or 'check[]' in l:
            continue
        t, n, stock = f[0], f[1], f[2]
        fam = t + ('/kit' if re.match(r's[2-5]\d\d_', n) else '/scen9' if t == 'late' else '/trainer' if n.startswith('tr_')
                   else '/masked' if n.startswith('bo_') else '/champ')
        c = dict((k, int(v)) for k, v in re.findall(r'(\w+)=(\d+)', l.split('check[')[1].split(']')[0]))
        d = dict(re.findall(r'\b(keys|turn|maxdepth|maxxl|done)=(\d+)', l))
        a = agg[fam]
        a['games'] += 1
        a['stock_same'] += stock == 'STOCK_SAME'
        a['states'] += int(re.search(r'states (\d+)', l).group(1))
        a['keys'] += int(d['keys'])
        a['inferred_24x80'] += 'inferred_size=24x80' in l
        for k, v in c.items():
            a[k] += v
        a['games_raw_ne'] += c['raw_eq'] < c['waits']
        a['games_nao_eng_ne'] += c['nao_eng_eq'] < c['waits']
        for k in ('replay', 'stock', 'conv', 'check'):
            a['t_' + k] += float(re.search(r't_%s=([\d.]+)' % k, l).group(1))
        if c.get("raw_ne_other") or c['nao_pyte_eq'] < c['waits'] or c['var_eq'] < c['waits'] or c['unsettled'] or c['raw_col_eq'] < c['raw_eq']:
            odd.append((fam, n, {k: v for k, v in c.items()}, l.split('first=')[1].split(']')[0]))
tot = collections.Counter()
for t in sorted(agg):
    print(t, dict(agg[t]))
    tot.update(agg[t])
print('all', dict(tot))
w = tot['waits']
if w:
    print('rates: raw_eq %.4f%%  raw_ne explained by immediate wrap %d/%d  nao_pyte_eq %.4f%%  nao_eng_eq %.3f%%  nao_conv_eq %.4f%%  var_eq %.4f%%'
          % (100 * tot['raw_eq'] / w, tot['raw_ne_iw'], w - tot['raw_eq'] - tot['unsettled'], 100 * tot['nao_pyte_eq'] / w,
             100 * tot['nao_eng_eq'] / w, 100 * tot['nao_conv_eq'] / w, 100 * tot['var_eq'] / w))
print('games with unexplained differences:', len(odd))
for o in odd:
    print(*o)
