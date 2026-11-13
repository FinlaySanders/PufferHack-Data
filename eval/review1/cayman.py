import sys, os, copy, json
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/eval')
import human_eval as H
from tracker import frames as F, state as TS, reconcile as R
name = sys.argv[1]; cut = int(sys.argv[2])
gm = [x for x in H.human_games() if name in x['ttyrec']][0]
g = F.process(gm['ttyrec'])
snap = {}
def on_frame(f0, f1, tr):
    if f0 <= cut - 1 <= f1 or (f1 < cut and 'inv' not in snap):
        pass
    if f1 < cut:
        snap['inv'] = {l: dict(it) for l, it in tr.inv.items()}
tl = TS.track(g, dumplog=gm['dumplog'], hero=gm['hero'], version=gm['version'], on_frame=on_frame)
tr = tl.tracker
rc = tl.summary['reconcile']
print('dywypi', tr.ctx.get('dywypi'))
print('reconcile (end state): both', rc['inventory']['both'], 'missing', len(rc['inventory']['missing']), 'extra', len(rc['inventory']['extra']), 'types', rc['inventory']['type'], 'quan_diff', rc['inventory']['quan_diff'], 'buc', rc['inventory']['buc_shown'], rc['inventory']['buc_equal'], 'spe', rc['inventory']['spe_shown'], rc['inventory']['spe_equal'])
fs = sorted({it.get('f') for it in tr.inv.values()})
print('item last-set frames (end state):', fs[-5:], 'n items set at >= cut:', sum(1 for it in tr.inv.values() if (it.get('f') or 0) >= cut))
# re-run reconcile on pre-death snapshot
class T: pass
t2 = T(); t2.inv = snap['inv']; t2.props = tr.props; t2.conduct = tr.conduct
rc2 = R.reconcile(t2, tl, gm['dumplog'])
i2 = rc2['inventory']
print('reconcile (state before frame %d): both' % cut, i2['both'], 'missing', len(i2['missing']), 'extra', len(i2['extra']), 'types', i2['type'], 'quan_diff', len(i2['quan_diff']), 'buc', i2['buc_shown'], i2['buc_equal'], 'spe', i2['spe_shown'], i2['spe_equal'], 'worn_eq', i2['worn_equal'])
print('  missing', i2['missing'][:8]); print('  extra', i2['extra'][:8]); print('  type_mismatch', i2['type_mismatch'][:8])
for l in sorted(snap['inv']):
    a = snap['inv'][l].get('t'); b = tr.inv.get(l, {}).get('t')
    if a != b: print('   ', l, 'pre:', a, '| end:', b)
