import sys, os, collections
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/eval')
import human_eval as H
from tracker import frames as F, state as TS
agg = collections.defaultdict(collections.Counter)
for gm in H.human_games():
    del H.LISTINGS[:]
    g = F.process(gm['ttyrec'])
    if g.meta.get('interface') != 'tty':
        iface = 'curses'
    else:
        iface = 'tty'
    tl = TS.track(g, hero=gm['hero'], version=gm['version'])
    mf = [m['f'] for m in g.messages]; wf = [w['f'] for w in g.windows]
    prev_turn = None
    rows = []
    for snap in H.LISTINGS:
        lk = H.listing_kind(snap, g, mf, wf)
        if lk != 'plain':
            continue
        c, e = H.score_listing(snap)
        gap = None if prev_turn is None else snap['turn'] - prev_turn
        prev_turn = snap['turn']
        b = 'first' if gap is None else ('0' if gap == 0 else '1-10' if gap <= 10 else '11-100' if gap <= 100 else '100+')
        agg[(iface, b)].update({'n': 1, 'listed': c['listed'], 'both': c['both'], 'pred': c['pred'], 'text': c['text_exact'], 'exactset': c['letterset_exact'], 'inv_exact': c['inv_exact']})
        rows.append((snap['turn'], gap, c['listed'], c['both'], c['text_exact']))
    print(os.path.basename(gm['ttyrec'])[:28], iface, 'plain listings', len(rows), 'gaps', [r[1] for r in rows][:30])
print()
for k in sorted(agg):
    a = agg[k]
    print('%-8s %-7s listings %4d  letter recall %.1f%%  precision %.1f%%  text exact %.1f%%  exact letter set %d/%d  whole inv exact %d' % (k[0], k[1], a['n'], 100*a['both']/max(1,a['listed']), 100*a['both']/max(1,a['pred']), 100*a['text']/max(1,a['both']), a['exactset'], a['n'], a['inv_exact']))
