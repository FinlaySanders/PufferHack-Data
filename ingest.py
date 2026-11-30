# ingest.py: one form for a recorded game, whatever server it came from.
#   id      SOURCE/PLAYER/STARTTIME, and gameid, an integer handle made from it
#   bundle  data/games/SOURCE/PLAYER/STARTTIME/: game.json (the xlogfile line + id, gameid, source, sessions), the
#           recordings under the names the server gave them, dump.txt
# ingest.py nao YEAR [MAXLVL]: stream NAO's dumplog and ttyrec archives of a year (archive.alt.org) and keep the dumps and
# recordings of the 3.6.6 and 3.6.7 ascensions, and with MAXLVL of every game that went that deep. A game played over
# several years needs each of them.
# ingest.py sessions: rewrite the session list of every NAO bundle on disk (a recording that began before the player's
# previous game ended is that game's, and is left out).
import os, re, sys, json, glob, lzma, bisect, hashlib, tarfile, subprocess, collections, urllib.request
import datetime
import paths

ROOT = paths.GAMES
NAO = 'https://archive.alt.org/archive'
INTS = {'points', 'deathdnum', 'deathlev', 'maxlvl', 'hp', 'maxhp', 'deaths', 'deathdate', 'birthdate', 'uid', 'turns', 'realtime',
        'starttime', 'endtime'}
FIVE_MINS = 5 * 60  # a recording may begin this long before its game's start time (as nle.dataset.populate_db)
VERSIONS = ('3.6.6', '3.6.7')  # the versions the tracker reads: the ones NLE plays


def altorg_filename_to_timestamp(fn):
    """2023-01-05.12:34:56.ttyrec.bz2 (or 12_34_56) -> its UTC time"""
    ts = re.sub(r'(.*\.\d\d)_(\d\d)_(\d\d.*)', r'\1:\2:\3', fn.split('/')[-1][:-11])
    return datetime.datetime.fromisoformat(ts).replace(tzinfo=datetime.timezone.utc).timestamp()


def gid_of(i):
    return 10 ** 10 + int(hashlib.sha1(i.encode()).hexdigest()[:12], 16)


def xlog(path, source):
    with (lzma.open if path.endswith('.xz') else open)(path, 'rt', encoding='latin1') as f:
        for line in f:
            g = dict(x.split('=', 1) for x in line.rstrip('\n').split('\t') if '=' in x)
            try:
                g.update({k: int(g[k]) for k in INTS & g.keys()})
            except ValueError:
                continue
            g['source'], g['xlog'], g['id'] = source, os.path.basename(path), f"{source}/{g['name']}/{g['starttime']}"
            g['gameid'] = gid_of(g['id'])
            yield g


def path(g):
    return f"{ROOT}/{g['id']}"


def load(d):
    """a bundle: (game, recording files in order, dump file or None)"""
    g = json.load(open(f'{d}/game.json'))
    return g, [f'{d}/{n}' for n in g['sessions']], f'{d}/dump.txt' if os.path.exists(f'{d}/dump.txt') else None


def members(url):
    dl = subprocess.Popen(['curl', '-sL', url], stdout=subprocess.PIPE)
    xz = subprocess.Popen(['xz', '-dc'], stdin=dl.stdout, stdout=subprocess.PIPE)
    with tarfile.open(fileobj=xz.stdout, mode='r|') as tar:
        for m in tar:
            if m.isfile():
                yield m, tar
    if dl.wait() or xz.wait():
        raise RuntimeError(f'{url}: curl {dl.returncode} xz {xz.returncode}')


def prev_ends(xl):
    """game id -> when the same player's game before it ended (0: none). A recording belongs to a game only if it began
    after that: the five minutes of slack before a game's start otherwise take in the games a player quit just before"""
    by, prev = collections.defaultdict(list), {}
    for g in xlog(xl, 'nao'):
        by[g['name'].lower()].append((g['starttime'], g['endtime'], g['id']))
    for gs in by.values():
        end = 0
        for st, en, i in sorted(gs):
            prev[i] = end
            end = max(end, en)
    return prev


def sessions(g, prev):
    return sorted((f for f in os.listdir(path(g)) if f.endswith('.ttyrec.bz2') and altorg_filename_to_timestamp(f) > prev[g['id']]),
                  key=altorg_filename_to_timestamp)


def nao(year, deep=None, versions=VERSIONS):
    files = re.findall(r'href="(altorg-[^"]+)"', urllib.request.urlopen(f'{NAO}/index.html').read().decode())
    name = lambda kind: next(f for f in files if f.startswith(f'altorg-{kind}-{year}-'))
    os.makedirs(f'{ROOT}/nao', exist_ok=True)
    xl = next(f for f in files if f.startswith('altorg-xlogfile-nh363+'))
    if not os.path.exists(f'{ROOT}/nao/{xl}'):
        urllib.request.urlretrieve(f"{NAO}/{xl.replace('+', '%2B')}", f'{ROOT}/nao/{xl}')
    by = collections.defaultdict(list)
    for g in xlog(f'{ROOT}/nao/{xl}', 'nao'):
        if g['version'] in versions and (g['death'].startswith('ascended') or deep and g['maxlvl'] >= deep):
            by[g['name'].lower()].append(g)
    prev = prev_ends(f'{ROOT}/nao/{xl}')
    starts = {}
    for u, gs in by.items():
        gs.sort(key=lambda g: g['starttime'])
        starts[u] = [g['starttime'] - FIVE_MINS for g in gs]
    n = collections.Counter(games=sum(map(len, by.values())))

    def keep(g, fn, data):
        os.makedirs(path(g), exist_ok=True)
        with open(f'{path(g)}/{fn}', 'wb') as f:
            f.write(data)

    for m, tar in members(f"{NAO}/{name('dumplog')}"):
        user, fn = m.name.split('/')[-2:]
        n['dumps seen'] += 1
        g = next((g for g in by.get(user.lower(), ()) if fn.split('.')[0] == str(g['starttime'])), None)
        if g:
            keep(g, 'dump.txt', tar.extractfile(m).read()); n['dumps kept'] += 1
    print(dict(n), flush=True)
    for m, tar in members(f"{NAO}/{name('ttyrec')}"):
        user, fn = m.name.split('/')[-2:]
        n['recordings seen'] += 1
        if n['recordings seen'] % 100000 == 0:
            print(dict(n), flush=True)
        gs = by.get(user.lower())
        if not fn.endswith('.ttyrec.bz2'):
            n['other names'] += 1
        if not gs or not fn.endswith('.ttyrec.bz2'):
            continue
        ts = altorg_filename_to_timestamp(fn)
        i = bisect.bisect_right(starts[user.lower()], ts) - 1
        if i >= 0 and prev[gs[i]['id']] < ts <= gs[i]['endtime']:
            keep(gs[i], fn, tar.extractfile(m).read()); n['recordings kept'] += 1; n['bytes kept'] += m.size
    for gs in by.values():
        for g in gs:
            if os.path.isdir(path(g)):
                g['sessions'] = sessions(g, prev)
                json.dump(g, open(f'{path(g)}/game.json', 'w'))
                n['bundles'] += 1; n['with a dump'] += os.path.exists(f'{path(g)}/dump.txt')
    with open(f'{ROOT}/nao/years.txt', 'a') as f:
        f.write(f"{year} {','.join(sorted(versions))} {deep}\n")
    print(dict(n), flush=True)


if __name__ == '__main__':
    if paths.want_help() or len(sys.argv) < 2 or sys.argv[1] not in ('nao', 'sessions') or (sys.argv[1] == 'nao' and len(sys.argv) < 3):
        paths.usage(__file__, 0 if paths.want_help() else 2)
    if sys.argv[1] == 'nao':
        nao(sys.argv[2], *map(int, sys.argv[3:4]))
    elif sys.argv[1] == 'sessions':
        prev, n = prev_ends(glob.glob(f'{ROOT}/nao/altorg-xlogfile-*')[0]), collections.Counter()
        for f in glob.glob(f'{ROOT}/nao/*/*/game.json'):
            g = json.load(open(f))
            was, g['sessions'] = g['sessions'], sessions(g, prev)
            n['bundles'] += 1; n['changed'] += was != g['sessions']; n['recordings left out'] += len(was) - len(g['sessions'])
            n['no recording left'] += bool(was) and not g['sessions']
            json.dump(g, open(f, 'w'))
        print(dict(n))
