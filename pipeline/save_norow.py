# save_norow.py: for every finished part whose zip is still on disk, copy the ttyrecs of games the tracker wrote no rows for
# (scratch/norow/GAMEID/NN.ttyrec.bz2 + game.json, all sessions), so layout fixes can be developed after the part is deleted.
import os, sys, json, gzip, glob, zipfile, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
import assemble

P = assemble.P
con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row
bl = assemble.blacklist()
for done in sorted(glob.glob(f'{P}/out/done/nld-nao-dir-??')):
    part = os.path.basename(done)
    zp, mark = f'{P}/data/{part}.zip', f'{P}/scratch/norow/.saved_{part}'
    if os.path.exists(mark) or not os.path.exists(zp):
        continue
    Q = [json.loads(l) for l in gzip.open(f'{P}/out/quality/{part}.jsonl.gz', 'rt')]
    Z = [q for q in Q if q.get('rows') == 0]
    by = assemble.part_players(zp); z = zipfile.ZipFile(zp); n = 0
    for q in Z:
        g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (q['gameid'],)).fetchone())
        pl = g['name'].lower()
        mem = dict(assemble.games_for(pl, by.get(pl, []), con, bl)).get(q['gameid'])
        d = f"{P}/scratch/norow/{q['gameid']}"
        if not mem or os.path.exists(f'{d}/game.json'):
            continue
        os.makedirs(d, exist_ok=True)
        for i, m in enumerate(mem):
            open(f'{d}/{i:02d}.ttyrec.bz2', 'wb').write(z.read(m))
        json.dump({**{k: g[k] for k in ('gameid', 'version', 'role', 'race', 'gender0', 'align0', 'turns')}, 'part': part}, open(f'{d}/game.json', 'w'))
        n += 1
    open(mark, 'w').write(f'{n}\n')
    print(part, 'saved', n, 'of', len(Z), flush=True)
