# assemble.py: NLD-NAO games exactly as nle.dataset.populate_db.add_altorg_directory builds them (same xlog parsing, same NLD
# gameids, same per-player ttyrec assignment), without needing all 40 parts unpacked at once.
import os, sys, glob, sqlite3, zipfile, collections
import paths
from nle.dataset.populate_db import game_data_generator, assign_ttyrecs_to_games, XLOGFILE_COLUMNS

P = paths.DATA
XLOG_ZIP = f'{P}/data/nld-nao_xlogfiles.zip'
XDIR = f'{P}/data/xlog'
DB = f'{P}/out/games.sqlite'
COLS = [c for c, _ in XLOGFILE_COLUMNS]


def build_games_db():
    """games table with NLD's gameid (insertion order of add_altorg_directory step 2) and the source xlogfile."""
    if os.path.exists(DB):
        return
    os.makedirs(XDIR, exist_ok=True)
    zipfile.ZipFile(XLOG_ZIP).extractall(XDIR)
    con = sqlite3.connect(DB + '.tmp')
    con.execute(f"CREATE TABLE games (gameid INTEGER PRIMARY KEY, xlog TEXT, {', '.join(c + ' ' + ('INTEGER' if t is int else 'TEXT') for c, t in XLOGFILE_COLUMNS)})")
    gid = 0
    for xlog in reversed(sorted(glob.iglob(os.path.join(XDIR, 'xlogfile.*')))):
        sep = ':' if xlog.endswith('.txt') else '\t'
        rows = []
        for g in game_data_generator(xlog, separator=sep):
            gid += 1
            rows.append((gid, os.path.basename(xlog)) + g)
        con.executemany(f"INSERT INTO games VALUES ({','.join('?' * (len(COLS) + 2))})", rows)
    con.execute("CREATE INDEX games_name ON games (name COLLATE NOCASE)")
    con.commit(); con.close()
    os.rename(DB + '.tmp', DB)


def blacklist():
    with open(os.path.join(XDIR, 'blacklist.txt')) as f:
        return set(l.strip() for l in f if l.strip())


def part_players(zip_path):
    """player (lower) -> ttyrec member names in this part, in zip order; also the first and last player in zip order"""
    names = [n for n in zipfile.ZipFile(zip_path).namelist() if n.endswith('.ttyrec.bz2')]
    by = collections.OrderedDict()
    for n in names:
        by.setdefault(n.split('/')[-2].lower(), []).append(n)
    return by


def games_for(player, members, con, bl):
    """NLD's assignment for one player: [(gameid, [member, ...] in session order)]; members whose gameid is negative
    (ttyrec starts before its game) are dropped, as NLD's dataset does."""
    mem = [m for m in members if m.split('/', 1)[-1] not in bl and m not in bl]
    games = [(gid, s, e) for gid, s, e in con.execute(
        "SELECT gameid, starttime, endtime FROM games WHERE name = ? COLLATE NOCASE", (player,))]
    out = collections.OrderedDict()
    for path, gid in assign_ttyrecs_to_games(list(mem), games):
        if gid > 0:
            out.setdefault(gid, []).append(path)
    return list(out.items())


if __name__ == '__main__':
    build_games_db()
    con = sqlite3.connect(DB)
    print(con.execute("SELECT COUNT(*), MIN(gameid), MAX(gameid) FROM games").fetchone())
    if len(sys.argv) > 1:
        by = part_players(sys.argv[1]); bl = blacklist(); n = 0
        for pl, mem in by.items():
            n += len(games_for(pl, mem, con, bl))
        print(f'{sys.argv[1]}: {len(by)} players, {sum(len(v) for v in by.values())} ttyrecs, {n} games; first {list(by)[0]} last {list(by)[-1]}')
