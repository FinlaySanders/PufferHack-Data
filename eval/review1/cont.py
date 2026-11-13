import sys, glob
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import dumplog as DL
top = cont = n = withc = 0
for p in sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/dumplogs/*.txt')):
    try:
        d = DL.load(p)
    except Exception as e:
        continue
    n += 1
    top += len(d.get('inventory', []))
    c = d.get('containers', {}) or {}
    k = sum(len(v) if isinstance(v, (list, tuple)) else 0 for v in c.values())
    cont += k
    withc += k > 0
print('dumplogs', n, 'top-level items/game %.1f' % (top / n), 'container content lines/game %.1f' % (cont / n), 'games with container contents', withc)
