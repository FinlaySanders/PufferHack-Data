# check.py [--write] [--full GLOB]: how right the tracker is, measured on recorded games whose end-of-game dump says what
# the hero really held. The tracker (the C port, as track.py runs it) sees the recordings only, never the dump; a game
# counts when its recording runs to its last turn.
#   carried items  the dump's inventory letters the tracker holds with the right object type (an item it never saw
#                  identified is right when it has the letter and the class)
#   bag stacks     the stacks the dump lists inside containers that the tracker lists too, by object type; as for carried
#                  items, a stack the tracker holds unidentified is right when its class matches one the dump has left
#   C = Python     the C port gives the timeline of the Python reference (tracker/), byte for byte
# Without arguments: the games of fixtures/, and fail if the table in README.md is not the one just measured (CI).
# --write puts the table into README.md. --full GLOB measures the bundles of GLOB (PHDATA) into accuracy_full.json, the
# table's second row.
import os, sys, glob, json, hashlib, collections
from concurrent.futures import ThreadPoolExecutor
if os.environ.get('PYTHONHASHSEED') != '0':  # the Python tracker's output depends on set order
    os.execve(sys.executable, [sys.executable] + sys.argv, dict(os.environ, PYTHONHASHSEED='0'))
import paths, track
from tracker import doname as D, dumplog, reconcile, snap
C = collections.Counter
BEGIN, END = '<!-- accuracy: check.py --write -->', '<!-- /accuracy -->'


def otyp(text):
    d = D.parse(text)
    return D.nle_otyp(D.base_key(d)[0]) if d.get('base') else None


def cls(text):
    return D.classify(D.base_key(D.parse(text))[0])


def want(it):
    return it.get('otyp') if it.get('otyp') is not None else it.get('id_otyp')


def flat(lst):
    for x in lst or ():
        yield x
        yield from flat(x.get('in'))


def digest(tl):
    x = {'header': tl.header, 'rows': tl.rows, 'summary': {k: v for k, v in tl.summary.items() if k != 'sec'}}
    return hashlib.md5(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


def one(args):
    d, same = args
    r = C(games=1)
    if not json.load(open(f'{d}/game.json'))['sessions']:
        return r
    try:
        g, tl = track.track(d, dump=False, py=False)
        if same:
            r['same'] = digest(tl) == digest(track.track(d, dump=False, py=True)[1])
        end = [s for s in snap.snapshots(tl, g) if s['pt'] == 'end']
        dl = dumplog.parse(open(f'{d}/dump.txt', errors='replace').read())
        if not end or not reconcile.reconcile(tl.tracker, tl, dl)['complete']:
            return r
    except Exception as e:
        print(d, type(e).__name__, e, file=sys.stderr)
        return r + C(errors=1)
    r['complete'] = 1
    inv = {it['l']: it for it in end[-1]['inv'] if it.get('l')}
    for x in dl.get('inventory') or ():
        l, o = x.get('letter'), otyp(x['text'])
        if l and l.isalpha():
            it = inv.get(l)
            r['carried'] += 1
            r['carried_ok'] += bool(it) and (o is None or want(it) == o or want(it) is None and it.get('cls') == cls(x['text']))
    din = [(otyp(t), cls(t)) for lists in (dl.get('containers') or {}).values() for items in lists for t in items]
    din = [(o, c) for o, c in din if o is not None]
    tin = [(want(x), x.get('cls')) for it in inv.values() for x in flat(it.get('in'))]
    left = C(o for o, _ in tin)
    un = C(c for o, c in tin if o is None)
    ok = 0
    for o, c in sorted(din, key=lambda x: left[x[0]] <= 0):
        if left[o] > 0:
            left[o] -= 1; ok += 1
        elif un[c] > 0:
            un[c] -= 1; ok += 1
    r.update(bag=len(din), bag_ok=ok, bag_games=bool(din), bag_exact=bool(din) and ok == len(din) == len(tin))
    return r


def isolated(args):
    """one game in its own process under track.py's memory cap: a game that crashes or runs out of memory is an error"""
    d, same = args
    r, why = track.isolated([os.path.abspath(__file__), '--one', d, str(int(same))])
    if r is None:
        print(d, why[:200], file=sys.stderr)
        return C(games=1, errors=1)
    return C(r)


def measure(dirs, same):
    with ThreadPoolExecutor(min(len(dirs), os.cpu_count() - 4 or 1)) as ex:
        return dict(sum(ex.map(isolated, [(d, same) for d in dirs]), C()))


def row(name, r):
    pct = lambda a, b: f'{r.get(a, 0)}/{r.get(b, 0)} = {100.0 * r.get(a, 0) / r[b]:.1f}%' if r.get(b) else '-'
    same = f"{r['same']}/{r['games']}" if 'same' in r else '-'
    return (f"| {name} | {r.get('complete', 0)} of {r['games']} | {pct('carried_ok', 'carried')} | {pct('bag_ok', 'bag')} | "
            f"{r.get('bag_exact', 0)}/{r.get('bag_games', 0)} | {same} |")


def table(fix):
    out = ['| games | recorded to the end | carried items right | bag stacks right | games with every bag stack right | C = Python |',
           '|---|---|---|---|---|---|', row('`fixtures/` (CI, every push)', fix)]
    if os.path.exists(f'{paths.REPO}/accuracy_full.json'):
        full = json.load(open(f'{paths.REPO}/accuracy_full.json'))
        out.append(row(f"{full['what']} ({full['tracker']})", full['result']))
    return '\n'.join(out)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--one']:
        print(json.dumps(one((sys.argv[2], sys.argv[3] == '1'))))
        sys.exit()
    if '--full' in sys.argv:
        pat = sys.argv[sys.argv.index('--full') + 1]
        dirs = sorted(os.path.dirname(f) for f in glob.glob(pat + '/dump.txt') if os.path.exists(os.path.dirname(f) + '/game.json'))
        res = measure(dirs, False)
        json.dump({'what': f'{len(dirs):,} NAO games with a dump, run locally', 'tracker': track.version(), 'result': res},
                  open(f'{paths.REPO}/accuracy_full.json', 'w'), indent=1)
        print(row('full', res))
        sys.exit()
    t = table(measure(sorted(glob.glob(f'{paths.REPO}/fixtures/*/*/*')), True))
    print(t)
    readme = open(f'{paths.REPO}/README.md').read()
    a, b = readme.index(BEGIN) + len(BEGIN), readme.index(END)
    if '--write' in sys.argv:
        open(f'{paths.REPO}/README.md', 'w').write(readme[:a] + '\n' + t + '\n' + readme[b:])
    elif readme[a:b].strip() != t:
        sys.exit('README.md: the accuracy table is not the one measured; run check.py --write')
