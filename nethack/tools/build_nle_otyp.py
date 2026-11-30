#!/usr/bin/env python3
"""NLE object numbering for nethack/objdata.json (eval/FIXES.md item 6).

nethack/objdata.json was compiled from objects.c with MAIL defined (the stock 3.6.6 unixconf.h), so it has the scroll
of mail at otyp 339 and every later otyp is one higher than in NLE, which is built without MAIL (453 objects, blank
paper = 339). This adds `nle_otyp` (None for the scroll of mail) to every object, matched on (name, description,
class) against NLE's own table, and writes nethack/nle_objects.json: identified name -> NLE otyp, for start-state
synthesis. Run with the stock NLE venv: /puffertank/venv/bin/python tools/build_nle_otyp.py
"""
import json
import os
import sys
import warnings

warnings.filterwarnings('ignore')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tracker'))
from nle import nethack as N  # noqa: E402
from gen_tables import full_name  # noqa: E402

CLS = {1: ']', 2: ')', 3: '[', 4: '=', 5: '"', 6: '(', 7: '%', 8: '!', 9: '?', 10: '+', 11: '/', 12: '$', 13: '*',
       14: '`', 15: '0', 16: '_', 17: '.'}


def main():
    p = os.path.join(ROOT, 'nethack/objdata.json')
    o = json.load(open(p))
    nle = []
    for i in range(N.NUM_OBJECTS):
        d = N.objdescr.from_idx(i)
        c = N.objclass(i).oc_class
        nle.append((d.oc_name or None, d.oc_descr or None, CLS[ord(c) if isinstance(c, str) else c]))
    j = 0
    for x in o['objects']:
        key = (x['name'] or None, x['desc'] or None, x['cls'])
        if j < len(nle) and nle[j] == key:
            x['nle_otyp'] = j
            j += 1
        else:
            x['nle_otyp'] = None
            print('not in NLE:', x['otyp'], key)
    assert j == len(nle), (j, len(nle))
    o['note_otyp'] = ('otyp is the MAIL-on numbering of objects.c (scroll of mail = 339); NLE is built without MAIL: '
                      'use nle_otyp (or nethack/nle_objects.json by name) for NLE objects')
    json.dump(o, open(p, 'w'))
    names = {}
    for x in o['objects']:
        if x['nle_otyp'] is None or not x['name']:
            continue
        for n in {full_name(x), x['name']}:
            names.setdefault(n, x['nle_otyp'])
    out = {'note': 'identified object name (objnam.c xname as the tracker shows it, or the bare objects.c name) -> NLE '
                   'otyp (NetHack 3.6.6 without MAIL, NUM_OBJECTS = %d); appearances are not keys: use the dumplog '
                   'identities (tracker/src/reconcile.c rc_annotate) first' % N.NUM_OBJECTS,
           'num_objects': N.NUM_OBJECTS, 'by_name': names,
           'objects': [{'nle_otyp': x['nle_otyp'], 'name': full_name(x) if x['name'] else None, 'desc': x['desc'],
                        'cls': x['cls']} for x in o['objects'] if x['nle_otyp'] is not None]}
    json.dump(out, open(os.path.join(ROOT, 'nethack/nle_objects.json'), 'w'), indent=0, sort_keys=True)
    print('objects', len(o['objects']), 'nle', len(nle), 'names', len(names))


if __name__ == '__main__':
    main()
