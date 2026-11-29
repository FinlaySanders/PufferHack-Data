# common.py: what the analyses share. The states are the start-state library's (library.select: ascensions of
# 3.6.6/3.6.7 at a profile point, pack listed in full in the last 1,000 turns, no health flag), read straight from the
# trajectories, so no engine is needed. Shares can be weighted so that each player counts once (--per-player).
import os, sys, json, collections, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths, library, track
from tracker import trajectory

POINTS = [('special', 'oracle'), ('special', 'quest_portal'), ('special', 'medusa'), ('special', 'castle'),
          ('special', 'valley'), ('branch', 'vlad'), ('special', 'wizard_tower'), ('special', 'vibrating_square'),
          ('special', 'sanctum'), ('branch', 'endgame')]
OBJ = {o['name']: o for o in json.load(open(f'{paths.REPO}/tracker/objdata.json'))['objects'] if o.get('name')}


def point(s):
    """'special:castle' or 'castle' -> (kind, value)"""
    if ':' in s:
        return tuple(s.split(':', 1))
    return next((k, v) for k, v in POINTS if v == s)


def states(kind, value):
    """[(trajectory file, player)] of the library's states at a point"""
    return [(f, p) for f, p, flags in library.select(kind, value) if not flags]


def ident(it):
    """an item's identity: an artifact by its name, else its object type's name (the true type where the game showed
    an appearance and snap.py learned it), else the text shown"""
    a = library.ART_LOWER.get((it.get('named') or '').lower()) or library.ART_LOWER.get((it.get('base') or '').lower())
    if a:
        return a
    o = it.get('otyp') if it.get('otyp') is not None else it.get('id_otyp')
    return library.CANON.get(o, it.get('base'))


def flat(items):
    for x in items or ():
        yield x
        yield from flat(x.get('in'))


def at(f, kind, value):
    return trajectory.at(f'{paths.OUT}/traj/{f}', kind, value)


def pmap(fn, jobs, procs=None):
    with mp.Pool(procs or max(1, os.cpu_count() - 4)) as pool:
        return pool.map(fn, jobs, chunksize=8)


def weights(players, per_player):
    n = collections.Counter(players)
    return [1 / n[p] if per_player else 1 for p in players]


def share(rows, w, f):
    """the weighted percentage of rows with f(row)"""
    tot = sum(w)
    return round(100 * sum(x for r, x in zip(rows, w) if f(r)) / tot) if tot else None


def median(vals, w):
    pairs = sorted((v, x) for v, x in zip(vals, w) if v is not None)
    half, run = sum(x for _, x in pairs) / 2, 0
    for v, x in pairs:
        run += x
        if run >= half:
            return v
    return None


def top(rows, w, f, k=2):
    c = collections.Counter()
    for r, x in zip(rows, w):
        c[f(r)] += x
    tot = sum(w)
    return ', '.join(f'{name} {round(100 * v / tot)}%' for name, v in c.most_common(k))


def table(head, rows):
    return '\n'.join(['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)] + ['| ' + ' | '.join('' if v is None else str(v) for v in r) + ' |' for r in rows])


def stamp(per_player):
    import sqlite3
    n = sqlite3.connect(f'file:{paths.OUT}/games.sqlite?mode=ro', uri=True).execute('SELECT count(*) FROM games').fetchone()[0]
    who = 'each player counts once (shares and medians weighted by 1 / that player\'s states)' if per_player else 'every state counts once'
    return f'{n:,} tracked games, tracker {track.version()}; {who}.'
