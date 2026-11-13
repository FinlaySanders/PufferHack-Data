# corpus_summary.py CORPUS_DIR OUT_TSV: what the ground-truth corpus covers, read back from the state JSONL files
# (one row per game in OUT_TSV, tier totals on stdout): turns, depth, XL, inventory sizes, item classes, artifacts,
# containers, identification, properties by source, conducts, wait kinds, wizard-mode keys.
import collections, glob, gzip, json, os, sys
from multiprocessing import Pool

SRC = ('exper', 'race', 'outside', 'form')


def one(path):
    g = {'name': os.path.basename(path)[:-len('.state.jsonl.gz')], 'tier': os.path.basename(os.path.dirname(path))}
    props = collections.defaultdict(set)
    classes, otyps, arts = set(), set(), set()
    waits = collections.Counter()
    nst = wiz = 0
    maxinv = maxdepth = maxxl = 0
    contents = 0
    last = None
    setup_end = None
    with gzip.open(path, 'rt') as f:
        head = json.loads(f.readline())
        g['source'] = head['source']
        for line in f:
            s = json.loads(line)
            nst += 1
            waits[s['wait']] += 1
            wiz += s.get('wiz', 0)
            h = s['hero']
            if s.get('plan') and not s['plan'].startswith('setup') and setup_end is None:
                setup_end = s
            maxdepth = max(maxdepth, s['vis']['bl']['depth'])
            maxxl = max(maxxl, h['xl'])
            inv = s['inv']
            maxinv = max(maxinv, len(inv))
            for o in inv:
                classes.add(o['class'])
                otyps.add(o['otyp'])
                if o['artifact']:
                    arts.add(o['artifact'])
                if o.get('contents'):
                    contents = max(contents, len(o['contents']))
            for p, v in s['props'].items():
                if v['active']:
                    for x in v['intrinsic']:
                        props[p].add(x)
                    if v['extrinsic']:
                        props[p].add('worn')
                    if v['timeout'] and not v['intrinsic']:
                        props[p].add('timed')
            last = s
    h = last['hero']
    inv = last['inv']
    g.update(states=nst, last_key=last['k'], turn=last['turn'], role=h['role'], race=h['race'], xl=h['xl'], maxxl=maxxl,
             depth=last['vis']['bl']['depth'], maxdepth=maxdepth, branch=h['branch'], inv=len(inv), maxinv=maxinv,
             inv_type_unknown=sum(1 for o in inv if o['desc'] and not o['type_known']),
             inv_buc_unknown=sum(1 for o in inv if not o['bknown']), classes=len(classes), otyps=len(otyps),
             artifacts=len(arts), max_container=contents, props=len(props), wiz_keys=wiz,
             known_types=sum(1 for k in last['known'] if k['identified']), called=sum(1 for k in last['known'] if k['called']),
             conduct_broken=sum(1 for v in last['conduct'].values() if v), form=(h['form'] or {}).get('monster'))
    if setup_end is not None:
        g['inv_after_setup'] = len(setup_end['inv'])
    g['_props'] = {p: sorted(v) for p, v in props.items()}
    g['_classes'] = sorted(classes)
    g['_waits'] = dict(waits)
    return g


if __name__ == '__main__':
    files = sorted(glob.glob(os.path.join(sys.argv[1], '*', '*.state.jsonl.gz')))
    with Pool(24) as p:
        rows = p.map(one, files, chunksize=1)
    cols = ['tier', 'name', 'source', 'role', 'race', 'states', 'last_key', 'turn', 'xl', 'maxxl', 'depth', 'maxdepth', 'branch',
            'inv', 'maxinv', 'inv_after_setup', 'inv_type_unknown', 'inv_buc_unknown', 'classes', 'otyps', 'artifacts',
            'max_container', 'props', 'known_types', 'called', 'conduct_broken', 'form', 'wiz_keys']
    with open(sys.argv[2], 'w') as f:
        f.write('\t'.join(cols) + '\n')
        for r in rows:
            f.write('\t'.join(str(r.get(c, '')) for c in cols) + '\n')
    import numpy as np
    fam = lambda r: r['tier'] + ('/kit' if 'late_kit' in r['source'] else '/scen9' if r['tier'] == 'late' else
                                 '/trainer' if r['name'].startswith('tr_') else '/masked' if r['name'].startswith('bo_') else '/champ')
    by = collections.defaultdict(list)
    for r in rows:
        by[fam(r)].append(r)
        by['all'].append(r)
    for t in sorted(by):
        rs = by[t]
        q = lambda k: '/'.join('%g' % np.percentile([r[k] for r in rs], x) for x in (50, 90)) + '/%g' % max(r[k] for r in rs)
        print('%-14s games %3d states %8d | turn %s | maxdepth %s | maxXL %s | inv %s | classes %s | artifacts %s | props %s'
              % (t, len(rs), sum(r['states'] for r in rs), q('turn'), q('maxdepth'), q('maxxl'), q('maxinv'), q('classes'),
                 q('artifacts'), q('props')))
        roles = collections.Counter(r['role'] for r in rs)
        print('   roles', dict(roles.most_common()))
        src = collections.Counter()
        for r in rs:
            for p, v in r['_props'].items():
                for x in v:
                    src[x] += 1
        pg = collections.Counter(p for r in rs for p in r['_props'])
        print('   property sources (game x property):', dict(src.most_common()), 'distinct properties:', len(pg))
        print('   item classes ever held (games):', dict(collections.Counter(c for r in rs for c in r['_classes']).most_common()))
        w = collections.Counter()
        for r in rs:
            w.update(r['_waits'])
        print('   wait kinds (states):', dict(w.most_common()), 'wizard-mode keys:', sum(r['wiz_keys'] for r in rs))
    allp = collections.defaultdict(set)
    for r in rows:
        for p, v in r['_props'].items():
            allp[p] |= set(v)
    print('properties ever active over the corpus (%d of 67):' % len(allp))
    print('  ' + ', '.join('%s[%s]' % (p, ','.join(sorted(v))) for p, v in sorted(allp.items())))
