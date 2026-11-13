#!/usr/bin/env python3
"""Headline metrics of several score_turns.py results side by side: python eval/compare.py A.json B.json [...]
(--fam FAMILY to restrict, --mid for mid-command rows)"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tables as T  # noqa: E402

KEYS = ['rows', 'status_all', 'score', 'let_rec', 'let_prec', 'text', 'name', 'plh', 'quan', 'buc', 'spe', 'chg', 'worn',
        'letset', 'inv_exact', 'intr_known', 'intr_hidden', 'ext_known', 'intr_prec', 'all_prec', 'ate', 'disco']


def extra(c):
    h = T.headline(c)
    h['score'] = T.pct(c, 'stc:ok:score', 'stc:n:score')
    h['ate'] = T.pct(c, 'cd:ok:ate', 'cd:n:ate')
    h['disco'] = T.pct(c, 'disco:ok', 'disco:trk')
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('--fam')
    ap.add_argument('--mid', action='store_true')
    a = ap.parse_args()
    cols = []
    for f in a.files:
        r = json.load(open(f))
        cols.append((os.path.basename(f), extra(T.agg(r, fam=a.fam, mid=a.mid))))
    print('%-14s' % 'metric' + ''.join('%22s' % n[:21] for n, _ in cols))
    for k in KEYS:
        print('%-14s' % k + ''.join('%22s' % h[k] for _, h in cols))


if __name__ == '__main__':
    main()
