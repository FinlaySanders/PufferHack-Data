# track.py [WORKERS [GLOB]]: track the game bundles (ingest.py) of GLOB, by default every one under PHDATA/data/games, with
# the C tracker (build/phtrack) into
#   tracked/traj/GAMEID.jsonl.gz  the game's trajectory (tracker/trajectory.py): the hero's state at every step
#   tracked/quality.jsonl         one line per game: how it went, and the end state against the dump
#   tracked/games.sqlite          the index, rebuilt from the trajectories:
#     games(gameid, file, name, id, version, role, race, gender0, align0, death, turns, steps, last_turn, tracker)
#     marks(gameid, kind, value, step, turn, stale, flags): each profile point's first step; stale = turns since the pack
#     was last listed in full (null: never), flags = the reasons to leave the state out, comma-joined
# Each game runs in its own process under a memory cap (MAX_MEM) and a time limit (MAX_SEC), so a game that runs out of
# memory or crashes is one error line, not a lost worker. A game whose trajectory exists is not tracked again.
import os, glob, json, sqlite3, resource, subprocess, sys, multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor
import paths
from tracker import trajectory

BIN = f'{paths.REPO}/build/phtrack'
MAX_SEC = 3600       # per-game wall clock (the longest games take ~21 min)
MAX_MEM = 32 << 30   # per-game address space: the tracker reserves far more than it touches (6.8 GB resident hit 12 GB)
G = ('gameid', 'file', 'name', 'id', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns', 'steps', 'last_turn', 'tracker')


def version():
    git = lambda *a: subprocess.run(['git', '-C', paths.REPO, *a], capture_output=True, text=True).stdout.strip()
    dirty = git('status', '--porcelain', '--untracked-files=no', '--', '.', ':!README.md', ':!docs', ':!analysis/results')  # the measured outputs and docs
    return git('rev-parse', '--short', 'HEAD') + ('-dirty' if dirty else '')


def _cap():
    os.nice(10)
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEM, MAX_MEM))


def phtrack(*args):
    """build/phtrack ARGS under the memory cap -> (its last line of output as JSON, or None and why)"""
    try:
        r = subprocess.run([BIN, *args], capture_output=True, text=True, preexec_fn=_cap, timeout=MAX_SEC)
    except subprocess.TimeoutExpired:
        return None, f'GameTimeout: game over {MAX_SEC} s'
    if r.stdout.strip():
        return json.loads(r.stdout.strip().splitlines()[-1]), ''
    return None, f'process exit {r.returncode}: {r.stderr[-800:]}'


def track_one(args):
    d, tv = args
    gid = json.load(open(d + '/game.json'))['gameid']
    q, why = phtrack(d, f'{paths.OUT}/traj/{gid}.jsonl.gz', tv)
    return q or {'dir': d, 'gameid': gid, 'error': why[:300]}


def _marks(f):
    it = trajectory.read(f)
    g = next(it)
    marks, n, turn = [], 0, None
    for i, (ms, st) in enumerate(it):
        n, turn = i + 1, st.get('turn') if isinstance(st.get('turn'), int) else turn
        for kind, val in ms:
            h = st['health']
            marks.append((g['gameid'], kind, None if val is None else str(val), i, st.get('turn'), h['stale'], ','.join(h['flags'])))
    g.update(file=os.path.basename(f), steps=n, last_turn=turn)
    return tuple(g.get(k) for k in G), marks


def index(pool):
    out = f'{paths.OUT}/games.sqlite'
    if os.path.exists(out + '.t'):
        os.remove(out + '.t')
    db = sqlite3.connect(out + '.t')
    db.execute(f"CREATE TABLE games ({', '.join(G)}, PRIMARY KEY (gameid))")
    db.execute('CREATE TABLE marks (gameid, kind, value, step, turn, stale, flags)')
    for g, marks in pool.imap_unordered(_marks, sorted(glob.glob(f'{paths.OUT}/traj/*.jsonl.gz')), chunksize=4):
        db.execute(f"INSERT INTO games VALUES ({','.join('?' * len(G))})", g)
        db.executemany('INSERT INTO marks VALUES (?,?,?,?,?,?,?)', marks)
    db.execute('CREATE INDEX marks_point ON marks (kind, value)')
    db.commit()
    n = db.execute('SELECT count(*) FROM games').fetchone()[0], db.execute('SELECT count(*) FROM marks').fetchone()[0]
    db.close()
    os.replace(out + '.t', out)
    return n


if __name__ == '__main__':
    if paths.want_help() or (len(sys.argv) > 1 and not sys.argv[1].isdigit()):
        paths.usage(__file__, 0 if paths.want_help() else 2)
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    dirs = sorted(os.path.dirname(f) for f in glob.glob((sys.argv[2] if len(sys.argv) > 2 else f'{paths.GAMES}/*/*/*') + '/game.json'))
    os.makedirs(f'{paths.OUT}/traj', exist_ok=True)
    todo = [d for d in dirs if not os.path.exists(f"{paths.OUT}/traj/{json.load(open(d + '/game.json'))['gameid']}.jsonl.gz")]
    tv, n = version(), 0
    with ThreadPoolExecutor(workers) as ex, open(f'{paths.OUT}/quality.jsonl', 'a') as qf:
        for q in ex.map(track_one, [(d, tv) for d in todo]):
            qf.write(json.dumps(q, separators=(',', ':')) + '\n')
            qf.flush()
            n += 'error' in q
    with mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool:
        print(f'tracked {len(todo)} of {len(dirs)} bundles with {tv}, {n} errors; index:', index(pool), flush=True)
