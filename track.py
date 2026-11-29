# track.py [WORKERS [GLOB]]: track the game bundles (ingest.py) of GLOB, by default every one under PHDATA/data/games, into
#   tracked/traj/GAMEID.jsonl.gz  the game's trajectory (tracker/trajectory.py): the hero's state at every step
#   tracked/quality.jsonl         one line per game: how it went, and the end state against the dump
#   tracked/games.sqlite          the index, rebuilt from the trajectories:
#     games(gameid, file, name, id, version, role, race, gender0, align0, death, turns, steps, last_turn, tracker)
#     marks(gameid, kind, value, step, turn, stale, flags): each profile point's first step; stale = turns since the pack
#     was last listed in full (null: never), flags = snap.health's reasons to leave the state out, comma-joined
# Each game runs in its own process under a memory cap (MAX_MEM), so a game that runs out of memory or crashes is one
# error line, not a lost worker. A game whose trajectory exists is not tracked again. PH_TRACKER=py tracks with the Python reference (tracker/), the
# default is its C port (ctrack/).
import os, sys, bz2, glob, json, time, signal, sqlite3, resource, subprocess, traceback, multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor
import ingest, paths
from tracker import trajectory
from tracker.state import hero_from_xlog

MAX_BYTES = 2 << 30  # decompressed bytes per game: bigger games are skipped
MAX_SEC = 1200       # per-game wall clock
MAX_MEM = 12 << 30  # per-game address space
HEAD = ('gameid', 'id', 'source', 'name', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns', 'maxlvl', 'deathlev',
        'deathdnum', 'achieve', 'conduct', 'points', 'starttime', 'endtime')
G = ('gameid', 'file', 'name', 'id', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns', 'steps', 'last_turn', 'tracker')


class GameTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise GameTimeout(f'game over {MAX_SEC} s')


def _decode(raw):
    d = bz2.BZ2Decompressor(); out = [d.decompress(raw)]
    while d.eof and d.unused_data:
        rest = d.unused_data; d = bz2.BZ2Decompressor(); out.append(d.decompress(rest))
    return b''.join(out)


def version():
    git = lambda *a: subprocess.run(['git', '-C', paths.REPO, *a], capture_output=True, text=True).stdout.strip()
    dirty = git('status', '--porcelain', '--untracked-files=no', '--', '.', ':!README.md', ':!accuracy_full.json')  # the measured outputs
    return git('rev-parse', '--short', 'HEAD') + ('-dirty' if dirty else '')


def track(d, dump=True, py=None):
    """a bundle -> (game, timeline). dump: give the tracker the game's dump"""
    if os.environ.get('PH_TRACKER') == 'py' if py is None else py:
        from tracker.state import track as run
    else:
        from ctrack.ctk import track as run
    g, fs, dl = ingest.load(d)
    if not fs:
        raise ValueError('no recording of this game')
    bufs = [_decode(open(f, 'rb').read()) for f in fs]
    if sum(map(len, bufs)) > MAX_BYTES:
        raise GameTimeout(f'skipped: {sum(map(len, bufs))} decompressed bytes')
    hero = hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}")
    return g, run(bufs if len(bufs) > 1 else bufs[0], version=g['version'], hero=hero, ll=True, dumplog=dl if dump else None,
                  turns=g['turns'])


def work(args):
    d, tv = args
    q, t0 = {'dir': d}, time.time()
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(MAX_SEC)
    try:
        g, tl = track(d)
        q.update(gameid=g['gameid'], id=g['id'])
        rec = tl.summary.get('reconcile')
        if rec:
            inv, st = rec.get('inventory') or {}, rec.get('status') or {}
            q.update(complete=rec.get('complete'), final_turn=rec.get('final_turn'), status_equal=st.get('equal'),
                     items={k: inv.get(k) for k in ('dumplog_items', 'tracker_items', 'both')})
        f = f"{paths.OUT}/traj/{g['gameid']}.jsonl.gz"
        q['steps'] = trajectory.write(tl, {**{k: g.get(k) for k in HEAD}, 'tracker': tv}, f + '.t')
        os.rename(f + '.t', f)
    except Exception as e:
        q['error'] = f'{type(e).__name__}: {e}'[:300]
        q['tb'] = traceback.format_exc()[-800:]
    signal.alarm(0)
    q['sec'] = round(time.time() - t0, 2)
    return q


def _marks(f):
    it = trajectory.read(f, health=False)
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


def _cap():
    os.nice(10)
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEM, MAX_MEM))


def isolated(args):
    """python ARGS in its own process under the memory cap -> (its last line of output as JSON, or None and why)"""
    try:
        r = subprocess.run([sys.executable, *args], capture_output=True, text=True, preexec_fn=_cap, timeout=MAX_SEC + 120)
    except subprocess.TimeoutExpired:
        return None, f'process over {MAX_SEC + 120} s'
    if r.returncode == 0 and r.stdout.strip():
        return json.loads(r.stdout.strip().splitlines()[-1]), ''
    return None, f'process exit {r.returncode}: {r.stderr[-800:]}'


def run_one(args):
    d, tv = args
    q, why = isolated([os.path.abspath(__file__), '--one', d, tv])
    return q or {'dir': d, 'error': why[:300], 'tb': why}


if __name__ == '__main__':
    if sys.argv[1:2] == ['--one']:
        print(json.dumps(work((sys.argv[2], sys.argv[3])), separators=(',', ':')))
        sys.exit()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    dirs = sorted(os.path.dirname(f) for f in glob.glob((sys.argv[2] if len(sys.argv) > 2 else f'{paths.GAMES}/*/*/*') + '/game.json'))
    os.makedirs(f'{paths.OUT}/traj', exist_ok=True)
    todo = [d for d in dirs if not os.path.exists(f"{paths.OUT}/traj/{json.load(open(d + '/game.json'))['gameid']}.jsonl.gz")]
    tv, n = version(), 0
    with ThreadPoolExecutor(workers) as ex, open(f'{paths.OUT}/quality.jsonl', 'a') as qf:
        for q in ex.map(run_one, [(d, tv) for d in todo]):
            qf.write(json.dumps(q, separators=(',', ':')) + '\n')
            qf.flush()
            n += 'error' in q
    with mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool:
        print(f'tracked {len(todo)} of {len(dirs)} bundles with {tv}, {n} errors; index:', index(pool), flush=True)
