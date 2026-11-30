# validate_routes.py [POINT] [N] [--out FILE]: how often routes.py's inference is borne out by the messages. For N
# states (a fixed draw: the states whose games hash first, so adding games does not reshuffle it) the game's messages
# are read off its recordings (build/phtrack --messages), and for each kit item the messages of the 5 turns up to its
# first appearance are searched for the one its route must have printed.
# An item routed 'found' with such a message nearby is one the inference missed.
import sys, re, os, hashlib, sqlite3, collections
from common import point, states, pmap, table, stamp
import subprocess
import paths, routes, track

EVIDENCE = {'wish': r'For what do you wish\?', 'altar gift': r'An object appears at your feet!|Use my gift wisely',
            'crowning': r'I crown thee\.\.\.|Thou shalt be my Envoy of Balance!|Thou art chosen to .+ for My Glory!',
            'fountain dip': r'From the murky depths, a hand reaches up to bless the sword',
            'dragon scales enchanted': r'merges? and harden', 'worm tooth enchanted': r'seems sharper now',
            'named into an artifact': r'name this (?:elven|runed) (?:dagger|broadsword)'}
WINDOW = 5


def one(job):
    r = routes.trace(job)
    if r is None:
        return None
    try:
        gid = sqlite3.connect(f'file:{paths.OUT}/games.sqlite?mode=ro', uri=True).execute('SELECT id FROM games WHERE gameid = ?', (r['game'],)).fetchone()[0]
        out = subprocess.run([track.BIN, f'{paths.GAMES}/{gid}', '--messages'], capture_output=True, text=True, errors='replace').stdout
        msgs = [(None if t == '-' else int(t), x) for t, x in (ln.split('\t', 1) for ln in out.splitlines() if '\t' in ln)]
    except Exception:
        return None
    out = []
    for k in routes.KINDS:
        v = r[k]
        if not v or len(v) < 3 or v[2] is None:
            continue
        rt, t = routes.route(v), v[2]
        near = [txt for tt, txt in msgs if tt is not None and t - WINDOW <= tt <= t]
        seen = {name for name, rx in EVIDENCE.items() if any(re.search(rx, x) for x in near)}
        out.append((k, rt, seen))
    return out


def main():
    if paths.want_help():
        paths.usage(__file__)
    args = sys.argv[1:]
    out = args[args.index('--out') + 1] if '--out' in args else None
    pos = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or args[i - 1] != '--out')]
    kind, value = point(pos[0] if pos else 'castle')
    n = int(pos[1]) if len(pos) > 1 else 300
    jobs = [(f, p, kind, value) for f, p in states(kind, value)]
    jobs.sort(key=lambda j: hashlib.sha256(os.path.basename(j[0]).encode()).hexdigest())
    res = [x for r in pmap(routes_job, jobs[:n]) if r for x in r]
    if not res:
        sys.exit(f'no kit items at {value}')
    by = collections.defaultdict(list)
    for k, rt, seen in res:
        by[rt].append(seen)
    rows = []
    for rt, seens in sorted(by.items(), key=lambda x: -len(x[1])):
        if rt in EVIDENCE:
            rows.append([rt, len(seens), f'{round(100 * sum(rt in s for s in seens) / len(seens))}%', ''])
        else:
            missed = collections.Counter(name for s in seens for name in s)
            rows.append([rt, len(seens), '', ', '.join(f'{a} {round(100 * b / len(seens))}%' for a, b in missed.most_common(3) if b / len(seens) >= 0.005) or 'none'])
    text = [f'# How often the routes at {value} are borne out by the messages', '',
            f'{n} states (the ones whose game hashes first), {len(res)} kit items. ' + stamp(False), '',
            f'For each item, the messages of the {WINDOW} turns up to its first appearance (build/phtrack --messages). '
            'A route with a message of its own is confirmed when that message is there. For the other routes, the last column '
            'is the share with a wish, gift or other route message nearby, that is, items the inference may have missed.', '',
            table(['route', 'items', 'its message found', 'other route messages nearby'], rows)]
    text = '\n'.join(text)
    if out:
        open(out, 'w').write(text + '\n')
    print(text)


routes_job = one

if __name__ == '__main__':
    main()
