import sys, os, json
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/eval')
import human_eval as H
from tracker import frames as F, state as TS, props as P
orig = P.Props.enlightenment
LOG = []
def hook(self, w, tr):
    n0 = dict((k, set(v)) for k, v in self.intr.items())
    orig(self, w, tr)
    added = {k for k in self.intr if k not in n0}
    LOG.append((tr.f, tr.ctx.get('dywypi'), w.get('title'), w.get('page'), w.get('npages'), sorted(added)))
P.Props.enlightenment = hook
for gm in H.human_games():
    del LOG[:]
    g = F.process(gm['ttyrec'])
    pre = {}
    def on_frame(f0, f1, tr):
        if tr.ctx.get('dywypi') is None:
            pre['p'] = set(tr.props.rows_dict())
    tl = TS.track(g, hero=gm['hero'], version=gm['version'], on_frame=on_frame)
    tr = tl.tracker
    post = set(tr.props.rows_dict())
    endw = [w for w in g.windows if tr.ctx.get('dywypi') and w['f'] > tr.ctx['dywypi']]
    kinds = [(w['f'], w['kind'], (w.get('title') or '')[:30], w.get('page'), w.get('npages')) for w in endw if w['kind'] in ('attributes','text','conduct')][:6]
    print(os.path.basename(gm['ttyrec'])[:30], g.meta.get('interface'), g.meta.get('rows'), 'x', g.meta.get('cols'), 'dywypi', tr.ctx.get('dywypi'))
    print('   enl calls after dywypi:', [x for x in LOG if x[1] is not None])
    print('   props added after dywypi:', sorted(post - pre.get('p', set())), ' removed:', sorted(pre.get('p', set()) - post))
    print('   end windows:', kinds)
