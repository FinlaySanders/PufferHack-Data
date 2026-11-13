# late_summary.py GTDIR: per scenario game, the final ground-truth state in numbers (and the corpus totals)
import glob, sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gtparse import states
rows, props, cls = [], collections.Counter(), collections.Counter()
for p in sorted(glob.glob(sys.argv[1] + '/*.gt.bz2')):
    last = None
    seen_props = set()
    maxinv = 0
    for st in states(p):
        last = st
        seen_props |= set(st.props())
        maxinv = max(maxinv, len(st.sec['inv']))
    inv = [o for o in last.inventory() if not o['depth']]
    vis = {v['letter']: v['text'] for v in last.vis_inv}
    unid = sum(1 for o in inv if not last.known_types().get(o['otyp'], {}).get('name_known'))
    hidden_buc = sum(1 for o in inv if not o['bknown'])
    bl = last.bl
    rows.append((os.path.basename(p)[:-7], last.key, last.moves, bl[18], bl[12], bl[23], len(inv), unid, hidden_buc, len(seen_props)))
    props.update(seen_props)
    cls.update(last.obj[o['otyp']][0] for o in inv)
print('game keys moves XL depth dnum n_inv n_type_unknown n_buc_unknown n_props_ever')
for r in rows:
    print(*r)
import numpy as np
a = np.array([r[1:] for r in rows])
print('median', np.median(a, axis=0))
print('properties ever held (games):', dict(props.most_common()))
print('final inventory by class:', dict(cls.most_common()))
