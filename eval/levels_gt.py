"""Branch labels and level identity against engine ground truth: python -m eval.levels_gt CORPUS_DIR [N] [WORKERS].
Per tracked turn row: the tracker's branch vs the true dungeon (hero dnum) at that turn; level identity purity: each tracker
level should be one true (dnum, dlevel) and each true level one tracker level."""
import sys, gzip, json, glob, os, collections, multiprocessing as mp
from tracker.state import track

DN = {0: 'dungeons', 1: 'gehennom', 2: 'mines', 3: 'quest', 4: 'sokoban', 5: 'ludios', 6: 'vlad', 7: 'endgame'}


def truth(path):
    by = {}
    with gzip.open(path, 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s.get('wait') == 'cmd' and 'hero' in s:
                by[s['turn']] = (s['hero']['dnum'], s['hero']['dlevel'])
    return by


def one(st_path):
    base = st_path[:-len('.state.jsonl.gz')]
    tt = truth(st_path)
    tl = track(base + '.nao.ttyrec.bz2')
    c = collections.Counter()
    conf = collections.Counter()
    pairs = collections.defaultdict(collections.Counter)
    for r in tl.rows:
        if r.get('type', 'turn') != 'turn' or r.get('turn') not in tt:
            continue
        st = r.get('stats') or {}
        d = tt[r['turn']]
        tb = DN[d[0]]
        c['rows'] += 1
        if st.get('branch') is None:
            c['unlabelled'] += 1
            continue
        c['right'] += st['branch'] == tb
        conf[(tb, st['branch'])] += 1
        pairs[st['lv']][d] += 1
    pure = sum(cn.most_common(1)[0][1] for cn in pairs.values())
    tot = sum(sum(cn.values()) for cn in pairs.values())
    true_levels = collections.defaultdict(set)
    for lv, cn in pairs.items():
        true_levels[cn.most_common(1)[0][0]].add(lv)
    return {'game': os.path.basename(base), 'c': dict(c), 'conf': {f'{a}->{b}': n for (a, b), n in conf.items()}, 'pure': pure,
            'tot': tot, 'split': sum(len(v) - 1 for v in true_levels.values()), 'nlev': len(true_levels)}


if __name__ == '__main__':
    files = sorted(glob.glob(os.path.join(sys.argv[1], '*.state.jsonl.gz')))
    if len(sys.argv) > 2 and sys.argv[2] != 'all':
        files = files[:int(sys.argv[2])]
    if len(sys.argv) > 4:
        files = [f for f in files if os.path.basename(f).split('.')[0] in set(sys.argv[4].split(','))]
    tot = collections.Counter(); conf = collections.Counter(); pure = n = split = nlev = 0
    with mp.Pool(int(sys.argv[3]) if len(sys.argv) > 3 else 8) as pool:
        for r in pool.imap_unordered(one, files):
            tot.update(r['c']); conf.update(r['conf']); pure += r['pure']; n += r['tot']; split += r['split']; nlev += r['nlev']
            if r['c'].get('rows') and r['c'].get('right', 0) < r['c']['rows'] - r['c'].get('unlabelled', 0):
                print('  ', r['game'], r['c'], {k: v for k, v in r['conf'].items() if k.split('->')[0] != k.split('->')[1]})
    print(len(files), 'games', dict(tot), 'branch right %.2f%%' % (100 * tot['right'] / max(1, tot['rows'] - tot['unlabelled'])),
          'unlabelled %.2f%%' % (100 * tot['unlabelled'] / max(1, tot['rows'])))
    print('level purity %.2f%% of rows; true levels split into >1 tracker level: %d of %d' % (100 * pure / max(1, n), split, nlev))
    print('confusion', dict(sorted(conf.items(), key=lambda x: -x[1])))
