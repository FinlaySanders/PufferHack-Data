#!/usr/bin/env python3
"""Run the state tracker over the local NAO ttyrecs and reconcile each with its dumplog (data/local_pairs.json).
    python validation/state/human.py [--out validation/results/state/human.json] [--rows DIR]"""
import argparse, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault('OMP_NUM_THREADS', '1')
from tracker import dumplog as DL
from tracker.state import ROLE_NAMES, RACE_ADJ, track

REC = '/puffertank/experiments/nld-nao-route-20261006/recordings'
DUMP = '/puffertank/experiments/nld-nao-route-20261006/dumplogs'


def hero_of(d):
    h = {}
    if d.get('role'):
        h['role'] = ROLE_NAMES.get(d['role'], d['role'])
    if d.get('race'):
        h['race'] = RACE_ADJ.get(d['race'], d['race'])
    if d.get('gender'):
        h['gender'] = d['gender']
    if d.get('align'):
        h['align'] = d['align'].lower()
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'validation/results/state/human.json'))
    ap.add_argument('--rows', default=os.path.join(ROOT, 'data/state_human'))
    a = ap.parse_args()
    pairs = json.load(open(os.path.join(ROOT, 'data/local_pairs.json')))
    os.makedirs(a.rows, exist_ok=True)
    res = []
    for p in pairs:
        dl = os.path.join(DUMP, p['dumplog'])
        d = DL.load(dl)
        t0 = time.time()
        tl = track(os.path.join(REC, p['ttyrec']), dumplog=dl, hero=hero_of(d))
        sec = time.time() - t0
        out = os.path.join(a.rows, p['ttyrec'].replace('.ttyrec.bz2', '.state.jsonl.gz'))
        tl.write(out)
        rc = tl.summary['reconcile']
        inv = rc['inventory']
        r = {'ttyrec': p['ttyrec'], 'interface': tl.header['interface'], 'complete_file': p.get('complete'),
             'rows': len(tl.rows), 'frames': tl.header['frames'], 'sec': round(sec, 2), 'sec_split': tl.summary['sec'],
             'reconcile_complete': rc['complete'], 'final_turn': rc['final_turn'], 'dumplog_moves': rc['dumplog_moves'],
             'status': rc['status'], 'inv': {k: (v if not isinstance(v, list) else (len(v), v[:12])) for k, v in inv.items()},
             'identities': rc['identities'], 'props': rc['props'], 'conduct_wishes': rc['conduct'].get('wishes'),
             'annotated_items': tl.summary.get('annotated_items'), 'hero': tl.header['hero'], 'out': out}
        res.append(r)
        print('%-42s %-6s rows %6d %5.1fs complete=%s status %d/%d inv dump=%d trk=%d both=%d missing=%d extra=%d type=%s quan=%d buc %d/%d spe %d/%d worn %d props both %d missed %d extra %d wishes %s' % (
            p['ttyrec'][:42], r['interface'], r['rows'], sec, rc['complete'], rc['status']['equal'], rc['status']['fields'],
            inv['dumplog_items'], inv['tracker_items'], inv['both'], len(inv['missing']), len(inv['extra']), inv['type'],
            inv['quan_equal'], inv['buc_equal'], inv['buc_shown'], inv['spe_equal'], inv['spe_shown'], inv['worn_equal'],
            len(rc['props']['both']), len(rc['props']['missed']), len(rc['props']['extra']), rc['conduct'].get('wishes')))
    json.dump(res, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
