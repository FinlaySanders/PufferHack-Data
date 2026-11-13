#!/usr/bin/env python3
"""End-of-game guard check (REVIEW_1 findings 1-2): every data/var_disclose game is the corpus game replayed with the
disclosure prompted (default y, answered by appended spaces). The tracker's end state (inventory and properties) must be
the same as for the corpus game, which has no disclosure. python eval/disclose_check.py OUT.json
(TRACKER_ROOT=snapshots/prefix for the pre-fix tracker)"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', ROOT)))
from tracker.state import track  # noqa: E402


def main():
    out = []
    for r in sorted(glob.glob(os.path.join(ROOT, 'data/var_disclose/*/*.res'))):
        tier, n = r.split('/')[-2], os.path.basename(r)[:-4]
        a = track(os.path.join(ROOT, 'data/var_disclose', tier, n + '.nao.ttyrec.bz2'))
        b = track(os.path.join(ROOT, 'data/corpus', tier, n + '.nao.ttyrec.bz2'))
        ia = {x['l']: x['t'] for x in a.summary['final_inv'] or []}
        ib = {x['l']: x['t'] for x in b.summary['final_inv'] or []}
        pa, pb = set(a.summary['final_props']['p'] if a.summary['final_props'] else ()), \
            set(b.summary['final_props']['p'] if b.summary['final_props'] else ())
        out.append({'name': n, 'inv_equal': ia == ib, 'letters_changed': sorted(l for l in set(ia) | set(ib)
                                                                               if ia.get(l) != ib.get(l)),
                    'props_equal': pa == pb, 'props_added': sorted(pa - pb), 'props_lost': sorted(pb - pa),
                    'disclosure_list_seen': bool(a.summary.get('final_identified')),
                    'attributes_seen': bool(a.summary.get('final_attributes'))})
    s = {'games': len(out), 'inv_equal': sum(x['inv_equal'] for x in out),
         'props_equal': sum(x['props_equal'] for x in out),
         'letters_changed': sum(len(x['letters_changed']) for x in out),
         'disclosure_list_seen': sum(x['disclosure_list_seen'] for x in out),
         'attributes_seen': sum(x['attributes_seen'] for x in out)}
    json.dump({'summary': s, 'games': out}, open(sys.argv[1], 'w'), indent=1)
    print(json.dumps(s))


if __name__ == '__main__':
    main()
