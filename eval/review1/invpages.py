import sys, glob, os, collections
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import frames as F
c = collections.Counter()
for p in sorted(glob.glob('/puffertank/experiments/nh-tracker-20261105/data/corpus_inv/*/*.nao.ttyrec.bz2')):
    tier = p.split('/')[-2]
    g = F.process(p)
    for w in g.windows:
        if w['kind'] == 'inventory' and not w.get('title'):
            n = w.get('npages')
            pg = w.get('page')
            if n and n > 1:
                c[(tier, 'multi-page p%d' % (pg or 1))] += 1
            else:
                c[(tier, 'single page')] += 1
for k in sorted(c): print(k, c[k])
