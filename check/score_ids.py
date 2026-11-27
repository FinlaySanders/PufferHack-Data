# score_ids.py TRACK.jsonl.gz: at the landmark snapshots, what the letter chain answers with its checks off (r0), with
# "not already shown identified" (r1), and with "key not shown again" too (r3); each against the type the hero's own call
# label names and against the tracker's discoveries.
import json, gzip, collections, sys
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
from tracker import doname as D
import snap
by = {y.get('nle_otyp'): D.full_name(y) for y in D.objdata()['objects']}
C = collections.Counter
gs = [g for g in map(json.loads, gzip.open(sys.argv[1], 'rt')) if 'err' not in g]
for rl in ('r0', 'r1', 'r3'):
    n, wrong, wg = C(), C(), collections.defaultdict(set)
    def walk(items, ids, gid):
        for it, c in zip(items, ids):
            if it.get('otyp') is None and it.get('cls') != '%' and it.get('base') and not it['base'].startswith('('):
                src = c[1] or 'none'
                n[src] += 1; n['all'] += 1
                lab = snap.label_type(it['base'], it.get('called')) if it.get('called') else None
                if lab and src in ('item', 'key'):
                    n['both'] += 1
                    if lab[1] == c[0]: n['agree'] += 1
                    else:
                        k = (it['base'], it['called'], by.get(c[0])); wrong[k] += 1; wg[k].add(gid)
            if it.get('in') and len(c) > 2:
                walk(it['in'], c[2], gid)
    for g in gs:
        for s in g['snaps']:
            if s['pt'] == 'special':
                walk(s['inv'], s['ids_' + rl], g['gid'])
    dv = [g['dv'][rl[1]] for g in gs]
    print(f"== {rl}: unidentified stacks {n['all']} | item {n['item']} key {n['key']} label {n['label']} none {n['none']}"
          f" | chain vs readable label: {n['agree']}/{n['both']} agree"
          f" | chain keys {sum(d[0] for d in dv)}, also in the tracker's discoveries {sum(d[1] for d in dv)}, same type {sum(d[2] for d in dv)}")
    print('   disagree (base, label, chain says) x stacks, games:', [(k, v, len(wg[k])) for k, v in wrong.most_common(14)])
    print('   keys vs discoveries, differing:', [b for d in dv for b in d[3]][:10])
