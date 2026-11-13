#!/usr/bin/env python3
"""Pooled human-game numbers for eval/FIXES.md: python eval/human_summary.py PRE.json POST.json"""
import collections
import json
import sys


def pooled(r):
    out = {}
    for ui in ('tty', 'curses'):
        L = collections.Counter()
        E = collections.Counter()
        pm = 0
        for g in r:
            if g['interface'] != ui:
                continue
            L.update({k[6:]: v for k, v in g['listing'].items() if k.startswith('plain:')})
            pm += g.get('page_misreads', 0)
            rc = g.get('reconcile')
            if rc and rc['complete']:
                inv = rc['inventory']
                E['games'] += 1
                for k in ('both', 'dumplog_items', 'quan_equal', 'buc_shown', 'buc_equal', 'spe_shown', 'spe_equal',
                          'worn_equal'):
                    E[k] += inv[k]
                E['extra'] += len(inv['extra'])
                for k, v in inv['type'].items():
                    E['type:' + k] += v
                E['props_dump'] += len(rc['props']['dumplog'])
                E['props_trk'] += len(rc['props']['both'])
                E['props_ids'] += rc['props']['with_identities']['both']
                E['props_extra'] += len(rc['props']['with_identities']['extra'])

        def p(a, b, C=L):
            return '%.1f' % (100.0 * C[a] / C[b]) if C[b] else '-'
        out[ui] = {'listings': L['listings'], 'recall': p('both', 'listed'), 'precision': p('both', 'pred'),
                   'text': p('text_exact', 'both'), 'quan': p('quan_ok', 'both'), 'inv_exact': p('inv_exact', 'listings'),
                   'letterset': p('letterset_exact', 'listings'), 'page_misreads': pm, 'end': dict(E)}
    return out


def main():
    a, b = (pooled(json.load(open(p))) for p in sys.argv[1:3])
    for ui in ('tty', 'curses'):
        print(ui)
        for k in ('listings', 'recall', 'precision', 'text', 'quan', 'letterset', 'inv_exact', 'page_misreads'):
            print('  %-14s %s -> %s' % (k, a[ui][k], b[ui][k]))
        print('  end pre ', a[ui]['end'])
        print('  end post', b[ui]['end'])


if __name__ == '__main__':
    main()
