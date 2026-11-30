# routes.py [POINT] [--per-player] [--out FILE]: where the weapon wielded at a profile point (default: castle), and the
# items giving magic resistance and reflection there, came from. The trajectories hold the hero's state, not the
# messages, so each item's route is read off the step where its identity first appears in the game:
#   wish           the wish counter rises within 5 turns before to 2 after
#   crowning       an artifact appears as the prayer counter rises (the same turns)
#   altar gift     the prayer timeout jumps up by 150 or more with no prayer, from 20 turns before to 3 after: a gift
#                  sets it (pray.c dosacrifice), and it lands at the hero's feet, so it may be picked up a while later
#   fountain dip   Excalibur, otherwise
#   made from X    the same inventory letter held X just before, and the game turns X into the item: dragon scales
#                  enchanted into mail, a worm tooth into a crysknife, an elven dagger or broadsword named Sting or
#                  Orcrist. An unidentified appearance turning into the item is an identification, and X's own route
#                  is followed instead; any other change of the letter is a new item
#   starting kit   held at the first turn (or at the first recorded turn, when the recording starts later)
#   Sokoban prize  an amulet of reflection or bag of holding first held on Sokoban's top level
#   Medusa's island, the quest   found there
#   found          anything else: the floor, a shop, a monster's drop, bones, a polypile
# validate_routes.py measures how often the messages bear these out.
import sys, collections
from common import point, states, ident, flat, pmap, weights, share, median, table, stamp
import paths
from tracker import trajectory

KINDS = ('weapon', 'magic resistance', 'reflection')
COLOURS = ('gray', 'silver', 'shimmering', 'red', 'white', 'orange', 'black', 'blue', 'green', 'yellow')
MADE = {(f'{c} dragon scales', f'{c} dragon scale mail') for c in COLOURS} | {
    ('elven dagger', 'Sting'), ('elven broadsword', 'Orcrist'), ('worm tooth', 'crysknife')}
PLACES = {'sokoban_1': 'Sokoban prize', 'medusa': "Medusa's island", 'quest': 'the quest', 'quest_home': 'the quest'}


def how(steps, want, depth=0):
    """(route, turn, place) of the first appearance of an identity in the steps"""
    first = steps[0][1].get('turn') or 1 if steps else 1
    prev = None
    for i, (marks, st) in enumerate(steps):
        hit = next((it for it in flat(st.get('inv')) if ident(it) == want), None)
        if hit is None:
            prev = st
            continue
        s = st.get('stats') or {}
        place = s.get('special') or s.get('branch') or s.get('dungeon')
        out = lambda r: (r, st.get('turn'), place)
        if i == 0:
            return out('starting kit' if first <= 1 else 'held when the recording starts')
        t = st.get('turn') or 0
        near = lambda a, b: [x for _, x in steps[max(0, i - 60):i + 8] if x.get('turn') is not None and t - a <= x['turn'] <= t + b]
        count = lambda k, xs: (xs[-1].get('conduct') or {}).get(k, 0) - (xs[0].get('conduct') or {}).get(k, 0) if xs else 0
        if count('wishes', near(5, 2)) > 0:
            return out('wish')
        if count('prayers', near(5, 2)) > 0 and want in library_arts():
            return out('crowning')
        gw = near(20, 3)
        if any(isinstance(a.get('prayer'), int) and isinstance(b.get('prayer'), int) and b['prayer'] - a['prayer'] >= 150
               and count('prayers', [a, b]) == 0 for a, b in zip(gw, gw[1:])):
            return out('altar gift')
        if want == 'Excalibur':
            return out('fountain dip')
        old = next((x for x in (prev or {}).get('inv') or () if x.get('l') == hit.get('l')), None) if hit.get('l') else None
        if old is not None and ident(old) != want and depth < 3:
            if old.get('otyp') is None and old.get('id_otyp') is None and old.get('cls') == hit.get('cls'):
                return how(steps[:i], ident(old), depth + 1)
            if (ident(old), want) in MADE:
                return out(f'made from {ident(old)}')
        if place == 'sokoban_1' and want not in ('amulet of reflection', 'bag of holding'):
            return out('found')  # the prize is one of those two
        return out(PLACES.get(place, 'quest' in (place or '') and 'the quest' or 'found'))
    return ('not seen', None, None)


def library_arts():
    import library
    return set(library.ART_LOWER.values())


def trace(job):
    """the kit items of one state and their routes"""
    f, player, kind, value = job
    try:
        steps = []
        it = trajectory.read(f'{paths.OUT}/traj/{f}')
        head = next(it)
        for marks, st in it:
            steps.append((marks, st))
            if (kind, value) in marks:
                break
        st = steps[-1][1]
        inv = {it['l']: it for it in st.get('inv') or [] if it.get('l')}
        src = (st.get('props') or {}).get('p') or {}
        def source(prop):
            for s in src.get(prop) or ():
                l = s.split(':', 1)[1] if ':' in s else None
                if l in inv:
                    return ident(inv[l])
            return None if prop not in src else 'intrinsic'
        items = {'weapon': next((ident(x) for x in inv.values() if 'weapon' in (x.get('worn') or [])), None),
                 'magic resistance': source('antimagic'), 'reflection': source('reflecting')}
        out = {'game': head['gameid'], 'player': player, 'role': head['role'], 'turn': st.get('turn')}
        for k, item in items.items():
            out[k] = None if item is None else (item, 'intrinsic', None, None) if item == 'intrinsic' else (item, *how(steps, item))
        return out
    except Exception:
        return None


def load(kind, value, n=0):
    jobs = [(f, p, kind, value) for f, p in states(kind, value)]
    return [r for r in pmap(trace, jobs[:n] if n else jobs) if r]


def route(v):
    if v is None:
        return 'none yet'
    r = v[1]
    if not r.startswith('made from'):
        return r
    return 'dragon scales enchanted' if 'scales' in r else 'worm tooth enchanted' if 'tooth' in r else 'named into an artifact'


def main():
    if paths.want_help():
        paths.usage(__file__)
    args = sys.argv[1:]
    pp = '--per-player' in args
    out = args[args.index('--out') + 1] if '--out' in args else None
    pos = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or args[i - 1] != '--out')]
    kind, value = point(pos[0] if pos else 'castle')
    rs = load(kind, value)
    if not rs:
        sys.exit(f'no states at {value}')
    w = weights([r['player'] for r in rs], pp)
    text = [f'# Where the kit at {value} came from', '', f'{len(rs):,} states. ' + stamp(pp), '',
            'How each item was obtained is inferred from the hero\'s state at the step it first appears (routes.py); '
            'validation.md measures it against the messages.', '']
    for k in KINDS:
        c = collections.Counter()
        for r, x in zip(rs, w):
            c[route(r[k])] += x
        text += [f'## {k.capitalize()}: by route', '', table(['route', '%'], [[a, round(100 * b / sum(w))] for a, b in c.most_common() if b / sum(w) >= 0.005]), '']
        g = collections.defaultdict(list)
        for i, r in enumerate(rs):
            g[(r[k][0], route(r[k])) if r[k] else ('none yet', '')].append(i)
        rows = sorted(g.items(), key=lambda x: -sum(w[i] for i in x[1]))[:12]
        text += [f'## {k.capitalize()}: the commonest items', '', table(['item', 'route', '%', 'median turn obtained'], [
            [item, how_, round(100 * sum(w[i] for i in ix) / sum(w)), median([rs[i][k][2] if rs[i][k] and len(rs[i][k]) > 2 else None for i in ix], [w[i] for i in ix])]
            for (item, how_), ix in rows]), '']
    by = collections.defaultdict(list)
    for r in rs:
        by[r['role']].append(r)
    def top2(g, k):
        gw = weights([r['player'] for r in g], pp)
        c = collections.Counter()
        for r, x in zip(g, gw):
            c[f'{r[k][0]} ({route(r[k])})' if r[k] else 'none yet'] += x
        return ', '.join(f'{a} {round(100 * b / sum(gw))}%' for a, b in c.most_common(2))
    text += ['## By role', '', table(['role', 'states'] + list(KINDS), [[role, len(g)] + [top2(g, k) for k in KINDS]
                                                                     for role, g in sorted(by.items(), key=lambda x: -len(x[1]))]), '']
    text = '\n'.join(text)
    if out:
        open(out, 'w').write(text + '\n')
    print(text)


if __name__ == '__main__':
    main()
