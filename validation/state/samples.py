#!/usr/bin/env python3
"""Run the tracker over the multi-version tty samples (data/samples, 3.4.3-3.6.6): no crash, sane timelines, and the
3.6.x dumplog reconciliation where a dumplog exists (3.4.3 NAO dumplogs are another format, not parsed).
    python validation/state/samples.py [--out validation/results/state/samples.json]"""
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault('OMP_NUM_THREADS', '1')
from tracker import pairing
from tracker.state import ROLE_NAMES, track

ROLE3 = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk',
         'Pri': 'Priest', 'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie',
         'Wiz': 'Wizard'}
RACE3 = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'validation/results/state/samples.json'))
    a = ap.parse_args()
    S = os.path.join(ROOT, 'data/samples')
    idx = json.load(open(os.path.join(S, 'index.json')))
    res = []
    for e in idx:
        x = e['xlog']
        tt = e.get('ttyrec') or e.get('file')
        if tt is None:
            cand = [p for p in glob.glob(os.path.join(S, x['name'] + '-*.ttyrec.bz2'))]
            st = [p for p in cand if pairing.parse_ttyrec_name(p)[1] and abs(pairing.parse_ttyrec_name(p)[1] - x['starttime']) < 400]
            tt = st[0] if st else None
        if tt is None:
            continue
        tt = tt if os.path.isabs(tt) else os.path.join(S, os.path.basename(tt))
        v = x['version'][:3].replace('.', '')
        dl = os.path.join(S, '%s-%d.nh%s.txt' % (x['name'], x['starttime'], x['version'].replace('.', '')[:3]))
        hero = {'role': ROLE3.get(x['role']), 'race': RACE3.get(x['race']), 'gender': x.get('gender0', '').lower()[:1]}
        hero['gender'] = {'m': 'male', 'f': 'female'}.get(hero['gender'])
        t0 = time.time()
        try:
            tl = track(tt, dumplog=dl if os.path.exists(dl) else None,
                       version=x['version'], hero=hero)
        except Exception:
            import traceback
            res.append({'ttyrec': os.path.basename(tt), 'error': traceback.format_exc()})
            print('ERROR', tt)
            continue
        sec = time.time() - t0
        rc = tl.summary.get('reconcile')
        fin = tl.rows[-1] if tl.rows else {}
        r = {'ttyrec': os.path.basename(tt), 'version': x['version'], 'interface': tl.header['interface'],
             'rows': len(tl.rows), 'frames': tl.header['frames'], 'sec': round(sec, 2), 'final_turn': fin.get('turn'),
             'xlog_turns': x['turns'], 'hero': tl.header['hero'], 'final_items': len(tl.summary.get('final_inv') or []),
             'final_props': sorted((tl.summary.get('final_props') or {}).get('p', {}))}
        if rc:
            inv = rc['inventory']
            r['reconcile'] = {'status': rc['status'], 'inv': {k: inv[k] for k in ('dumplog_items', 'tracker_items', 'both', 'type', 'quan_equal', 'buc_shown', 'buc_equal', 'worn_equal')},
                              'missing': inv['missing'], 'extra': inv['extra'], 'props': {k: rc['props'][k] for k in ('both', 'missed', 'extra')}}
        res.append(r)
        print('%-44s %s rows %5d turn %s/%s items %d %s' % (r['ttyrec'], r['version'], r['rows'], r['final_turn'], r['xlog_turns'],
              r['final_items'], json.dumps(r.get('reconcile', {}).get('inv')) if rc else ''))
    json.dump(res, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
