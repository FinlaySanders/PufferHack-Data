# fetch_game.py GAMEID...: a game's ttyrec sessions in order -> scratch/games/GAMEID/NN.ttyrec.bz2 + game.json (remote zip via HTTP
# range reads when the part is no longer on disk).
import os, sys, json, gzip, glob, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
import assemble, rerun_norow

P = assemble.P


def part_of(ids):
    out = {}
    for f in sorted(glob.glob(f'{P}/out/quality/nld-nao-dir-??.jsonl.gz')):
        for l in gzip.open(f, 'rt'):
            g = json.loads(l)['gameid']
            if g in ids:
                out[g] = os.path.basename(f).split('.')[0]
    return out


def main(ids):
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row; bl = assemble.blacklist()
    parts = part_of(set(ids))
    for part in sorted(set(parts.values())):
        z = rerun_norow.open_part(part); by = {}
        for n in z.namelist():
            if n.endswith('.ttyrec.bz2'):
                by.setdefault(n.split('/')[-2].lower(), []).append(n)
        for gid in [g for g in ids if parts.get(g) == part]:
            d = f'{P}/scratch/games/{gid}'
            if os.path.exists(f'{d}/game.json'):
                continue
            g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (gid,)).fetchone())
            mem = dict(assemble.games_for(g['name'].lower(), by.get(g['name'].lower(), []), con, bl)).get(gid)
            if not mem:
                print(gid, 'no ttyrecs'); continue
            os.makedirs(d, exist_ok=True)
            for i, m in enumerate(mem):
                open(f'{d}/{i:02d}.ttyrec.bz2', 'wb').write(z.read(m))
            json.dump({**g, 'part': part, 'members': mem}, open(f'{d}/game.json', 'w'))
            print(gid, part, len(mem), 'sessions', flush=True)


if __name__ == '__main__':
    main([int(x) for x in sys.argv[1:]])
