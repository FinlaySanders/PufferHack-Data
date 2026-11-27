# index.py TRAJ_DIR OUT.sqlite [PROCS]: the index of a folder of trajectories (trajectory.py), rebuilt from them.
#   games(gameid, file, name, version, role, race, gender0, align0, death, turns, steps, last_turn)
#   marks(gameid, kind, value, step, turn, stale, flags): each profile point's first step; stale = turns since the pack was
#   last listed in full (null: never), flags = snap.health's reasons to leave the state out, comma-joined
# name comes from the trajectory's header, or for NLD-NAO games from the games database (assemble.DB)
import os, sys, glob, sqlite3, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import paths
import trajectory
G = ('gameid', 'file', 'name', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns', 'steps', 'last_turn')


def one(f):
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


def main():
    src, out = sys.argv[1], sys.argv[2]
    procs = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    if os.path.exists(out):
        os.remove(out)
    db = sqlite3.connect(out)
    db.execute(f"CREATE TABLE games ({', '.join(G)}, PRIMARY KEY (gameid))")
    db.execute('CREATE TABLE marks (gameid, kind, value, step, turn, stale, flags)')
    with mp.Pool(procs) as pool:
        for g, marks in pool.imap_unordered(one, sorted(glob.glob(f'{src}/*.jsonl.gz')), chunksize=4):
            db.execute(f"INSERT INTO games VALUES ({','.join('?' * len(G))})", g)
            db.executemany('INSERT INTO marks VALUES (?,?,?,?,?,?,?)', marks)
    import assemble
    if os.path.exists(assemble.DB):
        db.execute('ATTACH ? AS src', (assemble.DB,))
        db.execute('UPDATE games SET name = (SELECT lower(s.name) FROM src.games s WHERE s.gameid = games.gameid) WHERE name IS NULL')
    db.execute('CREATE INDEX marks_point ON marks (kind, value)')
    db.commit()
    print(db.execute('SELECT count(*), count(name), sum(steps) FROM games').fetchone(), db.execute('SELECT count(*) FROM marks').fetchone())


if __name__ == '__main__':
    main()
