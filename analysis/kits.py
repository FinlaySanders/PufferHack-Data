# kits.py [--per-player] [--roles-at POINT ...] [--out FILE]: what ascending heroes have at each profile point, and by
# role at the points named (default: medusa and castle). Magic resistance and reflection are the properties, from any
# source (tracker/src/props.c); items count wherever they are carried, bags included.
import sys, statistics
from common import POINTS, OBJ, point, states, ident, flat, at, pmap, weights, share, median, top, table, stamp
import paths

FLAGS = [('MR', lambda r: 'antimagic' in r['props']), ('reflection', lambda r: 'reflecting' in r['props']),
         ('both', lambda r: {'antimagic', 'reflecting'} <= r['props']), ('speed', lambda r: 'fast' in r['props']),
         ('telepathy', lambda r: 'telepat' in r['props']), ('free action', lambda r: 'free_action' in r['props'])]
ITEMS = ['bag of holding', 'unicorn horn', 'magic marker', 'wand of wishing', 'amulet of life saving']


def one(job):
    f, player, kind, value = job
    try:
        r = at(f, kind, value)
    except Exception:
        return None
    s = r.get('stats') or {}
    inv = r.get('inv') or []
    worn = lambda cat: next((ident(it) for it in inv if it.get('worn') and it.get('cls') == '[' and (OBJ.get(ident(it)) or {}).get('armcat') == cat), 'none')
    return {'player': player, 'role': r.get('role'), 'turn': r.get('turn') or s.get('turn'), 'xl': s.get('xl'), 'hpmax': s.get('hpmax'),
            'ac': s.get('ac'), 'props': set(((r.get('props') or {}).get('p') or {}).keys()), 'items': {ident(x) for x in flat(inv)},
            'suit': worn('suit'), 'cloak': worn('cloak'),
            'weapon': next((ident(it) for it in inv if 'weapon' in (it.get('worn') or [])), 'none')}


def load(kind, value):
    return [r for r in pmap(one, [(f, p, kind, value) for f, p in states(kind, value)]) if r]


def main():
    if paths.want_help():
        paths.usage(__file__)
    args = sys.argv[1:]
    pp = '--per-player' in args
    out = args[args.index('--out') + 1] if '--out' in args else None
    roles_at = [a for i, a in enumerate(args) if i and args[i - 1] == '--roles-at'] or ['medusa', 'castle']
    data = {v: load(k, v) for k, v in POINTS}
    text = ['# Kits of ascending heroes by profile point', '', stamp(pp), '',
            'Medians of turn, experience level, maximum HP and AC; the rest are the shares of states (%).', '']
    head = ['point', 'states', 'players', 'turn', 'XL', 'max HP', 'AC'] + [n for n, _ in FLAGS] + ITEMS
    rows = []
    for k, v in POINTS:
        rs = data[v]
        if not rs:
            continue
        w = weights([r['player'] for r in rs], pp)
        rows.append([v, len(rs), len({r['player'] for r in rs})] + [median([r[c] for r in rs], w) for c in ('turn', 'xl', 'hpmax', 'ac')]
                    + [share(rs, w, f) for _, f in FLAGS] + [share(rs, w, lambda r, i=i: i in r['items']) for i in ITEMS])
    text += [table(head, rows), '']
    for v in roles_at:
        rs = data.get(point(v)[1]) or []
        if not rs:
            continue
        text += [f'## By role at {v}', '', table(['role', 'states', 'turn', 'XL', 'AC', 'MR', 'reflection', 'body armour', 'cloak', 'wielded'], [
            [role, len(g), median([r['turn'] for r in g], w), median([r['xl'] for r in g], w), median([r['ac'] for r in g], w),
             share(g, w, FLAGS[0][1]), share(g, w, FLAGS[1][1]), top(g, w, lambda r: r['suit']), top(g, w, lambda r: r['cloak']), top(g, w, lambda r: r['weapon'])]
            for role in sorted({r['role'] for r in rs}, key=lambda x: -sum(1 for r in rs if r['role'] == x))
            for g in [[r for r in rs if r['role'] == role]] for w in [weights([r['player'] for r in g], pp)]]), '']
    text = '\n'.join(text)
    if out:
        open(out, 'w').write(text + '\n')
    print(text)


if __name__ == '__main__':
    main()
