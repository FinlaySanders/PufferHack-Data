# selfcheck.py GT...: consistency of parsed ground truth: visible inventory letters == true top-level invlets at every key,
# visible quantity prefix == true quantity, hero HP/XL in the u section == blstats
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gtparse import states
keys = bad_let = bad_q = bad_bl = 0
bad_q0 = bad_bl0 = 0  # the same at command prompts (no yn/getline/--More-- pending)
for p in sys.argv[1:]:
    for st in states(p):
        keys += 1
        inv = [o for o in st.inventory() if not o['depth']]
        vis = {v['letter']: v['text'] for v in st.vis_inv}
        if set(vis) != {o['invlet'] for o in inv}:
            bad_let += 1
            continue
        for o in inv:
            m = re.match(r'(\d+) ', vis[o['invlet']])
            q = int(m.group(1)) if m else 1
            if q != o['quan']:
                bad_q += 1
                bad_q0 += st.misc == (0, 0, 0)
        u = st.u()
        if st.bl and u.get('hp') and st.bl[18] != int(u['lev'].split('/')[0]) and int(u['mon'].split(',')[0]) == int(u['mon'].split(',')[1]):
            bad_bl += 1
            bad_bl0 += st.misc == (0, 0, 0)
print('keys', keys, 'letter-set mismatches', bad_let, 'quantity mismatches', bad_q, '(at command prompts %d)' % bad_q0,
      'XL status-vs-true lag', bad_bl, '(at command prompts %d)' % bad_bl0)
