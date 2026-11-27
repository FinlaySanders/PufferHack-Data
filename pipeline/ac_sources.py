# ac_sources.py: where ascenders' AC comes from at each landmark: worn armor base AC, its enchantment, rings of protection, and the
# rest (divine protection mostly), against the status-line AC; plus the commonest worn piece per slot
import gzip, json, glob, re, collections, statistics as st
import paths
PH = paths.PH
src = open(f'{PH}/src/objects.c').read()
POS = {'ARMOR': 10, 'SHIELD': 10, 'HELM': 9, 'CLOAK': 9, 'GLOVES': 9, 'BOOTS': 9, 'DRGN_ARMR': 4}
ac, desc = {}, {}
for m in re.finditer(r'\b(ARMOR|SHIELD|HELM|CLOAK|GLOVES|BOOTS|DRGN_ARMR)\(', src):
    i, depth, args, cur = m.end(), 1, [], ''
    while depth:
        c = src[i]; i += 1
        if c == '(': depth += 1
        elif c == ')':
            depth -= 1
            if not depth: break
        if c == ',' and depth == 1: args.append(cur.strip()); cur = ''; continue
        cur += c
    args.append(cur.strip())
    if not args[0].startswith('"'): continue
    name = args[0].strip('"'); a = int(args[POS[m.group(1)]])
    ac[name] = 10 - a
    if m.group(1) != 'DRGN_ARMR' and args[1].startswith('"'): desc[args[1].strip('"')] = 10 - a
def bonus(base):
    b = re.sub(r'^(pair of |set of )', '', base)
    return ac.get(b, desc.get(b))
P = f'{paths.DATA}/out/ascension/run/snap'
POINTS = [('special', 'quest_portal'), ('special', 'medusa'), ('special', 'castle'), ('special', 'valley'), ('branch', 'vlad'), ('branch', 'endgame')]
data = collections.defaultdict(list); seen = set()
SLOTS = ('body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt')
for f in sorted(glob.glob(f'{P}/*/w*.jsonl.gz')):
    for line in gzip.open(f, 'rt'):
        r = json.loads(line)
        k = (r['pt'], r['pv'])
        if k not in POINTS or not r['version'].startswith('3.6') or r.get('ll') is None or not isinstance(r.get('turn'), int) or r['turn'] - r['ll'] > 1000: continue
        if (r['gameid'], k) in seen or not isinstance(r['stats'].get('ac'), int): continue
        seen.add((r['gameid'], k))
        base = ench = rings = unknown = 0; slots = {}
        for it in r.get('inv') or []:
            w = set(it.get('worn') or []); b = it.get('base') or ''
            if w & set(SLOTS):
                v = bonus(b)
                if v is None: unknown += 1; v = 0
                base += v; ench += it.get('spe') or 0
                slots[next(iter(w & set(SLOTS)))] = b
            if w & {'left_ring', 'right_ring'} and b.startswith('ring of protection'): rings += it.get('spe') or 0
        pred = 10 - base - ench - rings
        data[k].append(dict(ac=r['stats']['ac'], base=base, ench=ench, rings=rings, rest=pred - r['stats']['ac'], unk=unknown, slots=slots))
for k in POINTS:
    d = data[k]; n = len(d)
    med = lambda f: st.median(x[f] for x in d)
    print(f"{k[1]:13s} n={n:5d}  AC {med('ac'):+.0f} = 10 − armor base {med('base'):.0f} − enchantment {med('ench'):.0f} − rings {med('rings'):.0f} − rest {med('rest'):.0f}"
          f"   (means: base {st.mean(x['base'] for x in d):.1f}, ench {st.mean(x['ench'] for x in d):.1f}, rings {st.mean(x['rings'] for x in d):.1f}, rest {st.mean(x['rest'] for x in d):.1f}; "
          f"{100 * sum(x['rest'] >= 5 for x in d) / n:.0f}% have rest >= 5)")
for k in (('special', 'castle'), ('branch', 'endgame')):
    print(f'-- {k[1]}: commonest worn piece per slot (share of games)')
    for s in SLOTS[:6]:
        c = collections.Counter(x['slots'].get(s, '(none)') for x in data[k]); n = len(data[k])
        print(f'   {s:7s} ' + ', '.join(f'{nm} {100 * v / n:.0f}%' for nm, v in c.most_common(4)))
