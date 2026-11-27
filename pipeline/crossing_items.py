# crossing_items.py: share of 3.6 games (all players, weighted) carrying each way across the Castle moat, and digging tools, at first
# arrival on DL 10/15/20/25 (maxdepth snapshots with a full inventory listing in the last 1000 turns; latest generation per game)
import gzip, json, glob, re, sys, collections
from multiprocessing import Pool
import paths
P = f'{paths.DATA}/out/snap'
DEPTHS = (10, 15, 20, 25)
ITEMS = [('ring of levitation', r'^ring of levitation'), ('potion of levitation', r'^potions? of levitation'), ('levitation boots', r'^(pair of )?levitation boots'),
         ('water walking boots', r'^(pair of )?water walking boots'), ('wand of cold', r'^wand of cold'), ('frost horn', r'^frost horn'),
         ('wand of striking', r'^wand of striking'), ('Bell of Opening', r'Bell of Opening'), ('pick-axe / mattock', r'pick-axe|dwarvish mattock'),
         ('wand of digging', r'^wand of digging'), ('unidentified ring', r'^[a-z\- ]+ ring$'), ('unidentified boots', r'^(pair of )?(combat|jungle|hiking|mud|buckled|riding|snow) boots$')]
def gen(path):
    d = path.split('/')[-2]
    return 2 if d.endswith('_fix2') else 1 if d.endswith('_fix') else 0
def work(path):
    out = []
    g = gen(path)
    for line in gzip.open(path, 'rt'):
        if '"maxdepth"' not in line:
            continue
        r = json.loads(line)
        if r['pt'] != 'maxdepth' or r['pv'] not in DEPTHS or not r['version'].startswith('3.6'):
            continue
        ok = r.get('ll') is not None and isinstance(r.get('turn'), int) and r['turn'] - r['ll'] <= 1000
        bases = [(it.get('base') or '') for it in r.get('inv') or []]
        flags = tuple(any(re.search(p, b) for b in bases) for _, p in ITEMS)
        out.append((r['gameid'], g, r['pv'], r.get('w') or 1, ok, flags))
    return out
if __name__ == '__main__':
    files = sorted(glob.glob(f'{P}/*/w*.jsonl.gz'))
    best = {}
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 12) as pool:
        for res in pool.imap_unordered(work, files, chunksize=2):
            for gid, g, d, w, ok, flags in res:
                k = (gid, d)
                if k not in best or g > best[k][0]:
                    best[k] = (g, w, ok, flags)
    for d in DEPTHS:
        rows = [v for (gid, dd), v in best.items() if dd == d]
        good = [v for v in rows if v[2]]
        W = sum(v[1] for v in good)
        print(f'DL{d}: {len(rows):,} games reached it, {len(good):,} with a recent full inventory view')
        for i, (name, _) in enumerate(ITEMS):
            print(f'  {name:22s} {100 * sum(v[1] for v in good if v[3][i]) / W:5.1f}%')
        cross = sum(v[1] for v in good if v[3][0] or v[3][1] or v[3][2] or v[3][3] or v[3][4] or v[3][5]) / W
        print(f'  any identified way across (levitation, water walking, cold): {100 * cross:.1f}%')
