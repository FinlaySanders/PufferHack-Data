import sys, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/eval')
import human_eval as H
from tracker import frames as F
for gm in H.human_games():
    g = F.process(gm['ttyrec'])
    ms = [m for m in g.messages if any(s in m['text'] for s in ('You die', 'possessions', 'DYWYPI', 'Do you want', 'You ascend', 'Goodbye', 'Really quit', 'Be seeing you', 'You were', 'Die?'))]
    print(os.path.basename(gm['ttyrec'])[:30], g.meta.get('interface'), 'frames', len(g.frames['t']))
    for m in ms[-6:]:
        print('    MSG f=%d src=%s %r' % (m['f'], m.get('src'), m['text'][:110]))
    last = g.windows[-8:]
    for w in last:
        print('    WIN f=%d %s %r p%s/%s n=%d' % (w['f'], w['kind'], (w.get('title') or '')[:40], w.get('page'), w.get('npages'), len(w['items'])))
