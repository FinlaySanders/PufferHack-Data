# asc_extract.py [WORKERS]: every snapshot of ascended games (latest re-run generation), compact -> out/ascension/snaps.jsonl.gz
import os, sys, json, gzip, glob, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import aggregate as A

P = A.P


def one(d):
    g = A.gen(os.path.basename(d))
    fixed = A.fixed_ids()
    out = []
    for f in sorted(glob.glob(f'{d}/w*.jsonl.gz')):
        for line in gzip.open(f, 'rt'):
            if '"ascended"' not in line:
                continue
            r = json.loads(line)
            if r['death'] != 'ascended' or fixed.get(r['gameid'], 0) > g:
                continue
            st = r.get('stats') or {}
            items, worn = set(), {}
            for it in r.get('inv') or []:
                nm = A.item_name(it)
                items.add(nm)
                for s in it.get('worn') or ():
                    worn[s] = nm
            out.append({'g': r['gameid'], 'v': r['version'], 'role': r['role'], 'race': r['race'], 'al': r['align0'],
                        'w': r.get('w') or 1, 'T': r['turns'], 'pt': r['pt'], 'pv': r['pv'], 't': r['turn'], 'll': r.get('ll'),
                        'st': {k: st.get(k) for k in ('xl', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'depth', 'gold', 'dungeon', 'loc')},
                        'p': sorted(((r.get('props') or {}).get('p') or {})), 'i': sorted(items), 'wn': worn,
                        'n': len(r.get('inv') or [])})
    return out


if __name__ == '__main__':
    dirs = sorted(glob.glob(f'{P}/out/snap/nld-nao-dir-??*'))
    os.makedirs(f'{P}/out/ascension', exist_ok=True)
    n = 0
    with gzip.open(f'{P}/out/ascension/snaps.jsonl.gz', 'wt') as o, mp.Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 16) as pool:
        for rows in pool.imap_unordered(one, dirs):
            for x in rows:
                o.write(json.dumps(x, separators=(',', ':')) + '\n')
            n += len(rows)
    print(n, 'ascension snapshots')
