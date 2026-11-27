# luck_score.py TRACKED.jsonl.gz [v]: the Luck accounting against the end-of-game dump, and against every magical
# enlightenment the player read during the game. Readings shown at the end of the game are never used as anchors here.
import os, sys, json, gzip, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
from tracker import luck as L
C = collections.Counter
band = L.band
NAME = {10: '>=10', 5: '5-9', 1: '1-4', 0: '0', -1: '-1..-4', -5: '-5..-9', -10: '<=-10'}


def gap(luck, b):
    lo, hi = L._BAND[b]
    return 0 if lo <= luck <= hi else luck - hi if luck > hi else luck - lo


def load(path):
    gs = [g for g in map(json.loads, gzip.open(path, 'rt'))]
    return gs, [g for g in gs if 'err' not in g and g['truth'].get('attrs')]


def run(g, pick=1, anchor=True, gray=True, quiet=True):
    obs = [o for o in g['obs'] if not (o['k'] == 'enl' and o.get('final'))]
    notes, end, _ = L.account(obs, g['rows'], pick, align=g['align'], gray=gray, anchor=anchor, quiet=quiet)
    rd = [o for o in L.readings(obs) if o['k'] == 'enl']
    mids = [(o, n) for o, n in zip(rd, [n for n in notes if n['why'] == 'enl']) if o['complete']]
    return end, mids


def table(name, tab, gaps):
    n = sum(tab.values()); ok = sum(v for (a, b), v in tab.items() if a == b)
    g1 = sum(v for k, v in gaps.items() if abs(k) <= 1); g2 = sum(v for k, v in gaps.items() if abs(k) <= 2)
    print(f'\n{name}: {n} readings; band right {ok} = {100 * ok / max(n, 1):.1f}%; within 1 point of the band {100 * g1 / max(n, 1):.1f}%, '
          f'within 2 {100 * g2 / max(n, 1):.1f}%; too low {sum(v for k, v in gaps.items() if k < 0)}, too high {sum(v for k, v in gaps.items() if k > 0)}')
    ks = sorted({a for a, _ in tab} | {b for _, b in tab}, reverse=True)
    print('  truth \\ predicted ' + ' '.join(f'{NAME[k]:>7}' for k in ks))
    for a in ks:
        print(f'  {NAME[a]:>17} ' + ' '.join(f'{tab[(a, b)]:>7}' for b in ks))


def main(path, verbose=False):
    allg, gs = load(path)
    print('games', len(allg), 'errors', sum('err' in g for g in allg), 'with dump attributes', len(gs))
    for name, anchor, quiet in (('events only', False, False), ('events + quiet sacrifices', False, True),
                                ('events + quiet sacrifices + readings during the game as anchors', True, True)):
        fin, mid, fg, mg, more, detail = C(), C(), C(), C(), C(), []
        for g in gs:
            end, mids = run(g, 1, anchor, quiet=quiet)
            tb = g['truth'].get('band', 0)
            fin[(tb, band(end['Luck']))] += 1; fg[gap(end['Luck'], tb)] += 1
            more[(g['truth'].get('more', 0), end['more'] // 3)] += 1
            detail.append((g, tb, end))
            for o, n in mids:
                mid[(o.get('band', 0), band(n['Luck']))] += 1; mg[gap(n['Luck'], o.get('band', 0))] += 1
        print(f'\n===== {name} =====')
        table('END OF GAME (truth = dump)', fin, fg)
        table('DURING THE GAME (truth = enlightenment read by the player; predicted before it is used)', mid, mg)
        print('  luck item at the end (dump extra/reduced luck, predicted):', dict(more))
        for nm, sel in (('ascended', lambda g: g['asc']), ('not ascended', lambda g: not g['asc'])):
            d = [(tb, e) for g, tb, e in detail if sel(g)]
            print(f'  {nm}: {len(d)} games, band right {100 * sum(tb == band(e["Luck"]) for tb, e in d) / len(d):.1f}%, '
                  f'"always >=10" {100 * sum(tb == 10 for tb, e in d) / len(d):.1f}%')
    n10 = sum(1 for g, tb, e in detail if tb == 10)
    print(f'\nbaseline "always >=10": {n10}/{len(detail)} = {100 * n10 / len(detail):.1f}%')
    return detail


if __name__ == '__main__':
    d = main(sys.argv[1])
    if len(sys.argv) > 2:
        for g, tb, e in d:
            if tb != band(e['Luck']):
                print(g['gid'], g['role'], g['align'], 'asc' if g['asc'] else '', 'truth', NAME[tb], g['truth'], 'pred', e['Luck'], e,
                      dict(C(o['k'] for o in g['obs'])))
