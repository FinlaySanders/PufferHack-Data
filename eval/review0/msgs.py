import sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import frames as F
g = F.process(sys.argv[1])
f0, f1 = int(sys.argv[2]), int(sys.argv[3])
out = []
for m in g.messages:
    if f0 <= m['f'] <= f1:
        out.append((m['f'], 'msg', m['text'] + (' [More]' if m.get('more') else '')))
for w in g.windows:
    if f0 <= w['f'] <= f1:
        out.append((w['f'], 'win', '%s %r p%s/%s %s' % (w['kind'], w.get('title'), w.get('page'), w.get('npages'), [(x.get('letter'), x.get('text') or x.get('line')) for x in w['items']][:20])))
for i, (f, st, partial) in enumerate(g.status):
    if f0 <= f <= f1 and len(sys.argv) > 4:
        out.append((f, 'st', str({k: st.get(k) for k in ('turn','hp','ac','xl','conds','hd','title')})))
out.sort(key=lambda x: x[0])
for f, k, t in out:
    print('F%-6d %s %s' % (f, k, t[:300]))
