import sys, os, collections
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/eval')
import human_eval as H
from tracker import frames as F, state as TS
for gm in H.human_games():
    if not gm['dumplog']: continue
    del H.LISTINGS[:]
    g = F.process(gm['ttyrec'])
    if g.meta.get('interface') != 'tty': continue
    tl = TS.track(g, dumplog=gm['dumplog'], hero=gm['hero'], version=gm['version'])
    tr = tl.tracker
    mf = [m['f'] for m in g.messages]; wf = [w['f'] for w in g.windows]
    plain = [s for s in H.LISTINGS if H.listing_kind(s, g, mf, wf) == 'plain']
    rc = tl.summary['reconcile']
    lastf = max((s['f'] for s in plain), default=None)
    lastt = max((s['turn'] for s in plain), default=None)
    prov = collections.Counter(it.get('k') for it in tr.inv.values())
    print('%-30s final T %s  last plain listing T %s (f %s)  complete %s  dywypi %s  provenance %s' % (os.path.basename(gm['ttyrec'])[:30], rc['final_turn'], lastt, lastf, rc['complete'], tr.ctx.get('dywypi'), dict(prov)))
