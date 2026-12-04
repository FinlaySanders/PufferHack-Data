# check.py [--write] [--full GLOB]: how right the tracker is, measured on recorded games whose end-of-game dump says what
# the hero really held. The tracker sees the recordings only, never the dump; a game counts when its recording runs to its
# last turn. Each game is measured by `build/phtrack DIR --check` (tracker/src/check.c):
#   carried items  the dump's inventory letters the tracker holds with the right object type (an item it never saw
#                  identified is right when it has the letter and the class)
#   bag stacks     the stacks the dump lists inside containers that the tracker lists too, by object type; as for carried
#                  items, a stack the tracker holds unidentified is right when its class matches one the dump has left
# Without arguments: the games of fixtures/, and fail if the table in docs/validation.md is not the one just measured
# (CI). --write puts the table into docs/validation.md. --full GLOB measures the bundles of GLOB (PHDATA) into
# analysis/results/accuracy.json, the table's second row.
import os, sys, glob, json, collections
from concurrent.futures import ThreadPoolExecutor
import paths, track
C = collections.Counter
BEGIN, END = '<!-- accuracy: check.py --write -->', '<!-- /accuracy -->'


def one(d):
    r, why = track.phtrack(d, '--check')
    if r is None:
        print(d, why[:200], file=sys.stderr)
        return C(games=1, errors=1)
    return C(r)


def measure(dirs):
    with ThreadPoolExecutor(min(len(dirs), os.cpu_count() - 4 or 1)) as ex:
        return dict(sum(ex.map(one, dirs), C()))


def row(name, r):
    pct = lambda a, b: f'{r.get(a, 0)}/{r.get(b, 0)} = {100.0 * r.get(a, 0) / r[b]:.1f}%' if r.get(b) else '-'
    return (f"| {name} | {r.get('complete', 0)} of {r['games']} | {pct('carried_ok', 'carried')} | {pct('bag_ok', 'bag')} | "
            f"{r.get('bag_exact', 0)}/{r.get('bag_games', 0)} |")


def table(fix):
    out = ['| games | recorded to the end | carried items right | bag stacks right | games with every bag stack right |',
           '|---|---|---|---|---|', row('`fixtures/` (CI, every push)', fix)]
    if os.path.exists(f'{paths.REPO}/analysis/results/accuracy.json'):
        full = json.load(open(f'{paths.REPO}/analysis/results/accuracy.json'))
        out.append(row(f"{full['what']} ({full['tracker']})", full['result']))
    return '\n'.join(out)


if __name__ == '__main__':
    args = sys.argv[1:]
    if paths.want_help() or any(a not in ('--write', '--full') for a in args if a.startswith('-')) or args[-1:] == ['--full']:
        paths.usage(__file__, 0 if paths.want_help() else 2)
    if '--full' in sys.argv:
        pat = sys.argv[sys.argv.index('--full') + 1]
        dirs = sorted(os.path.dirname(f) for f in glob.glob(pat + '/dump.txt') if os.path.exists(os.path.dirname(f) + '/game.json'))
        res = measure(dirs)
        json.dump({'what': f'{len(dirs):,} NAO games with a dump, run locally', 'tracker': track.version(), 'result': res},
                  open(f'{paths.REPO}/analysis/results/accuracy.json', 'w'), indent=1)
        print(row('full', res))
        sys.exit()
    t = table(measure(sorted(glob.glob(f'{paths.REPO}/fixtures/*/*/*'))))
    print(t)
    doc = open(f'{paths.REPO}/docs/validation.md').read()
    a, b = doc.index(BEGIN) + len(BEGIN), doc.index(END)
    if '--write' in sys.argv:
        open(f'{paths.REPO}/docs/validation.md', 'w').write(doc[:a] + '\n' + t + '\n' + doc[b:])
    elif doc[a:b].strip() != t:
        sys.exit('docs/validation.md: the accuracy table is not the one measured; run check.py --write')
