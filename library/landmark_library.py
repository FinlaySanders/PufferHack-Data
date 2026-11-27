# landmark_library.py OUT PT PV [N [LEVEL ...]]: every 3.6 ascension's snapshot at a landmark (first arrival; a full inventory
# listing in the last 1000 turns; no health flag, snap.health) rebuilt there with the trainer's options ->
# OUT/manifest{,_train,_heldout}.tsv (one game in ten held out). N: the first N only (0: all). LEVEL: spec level lines; the
# same heroes are put there instead, each on one of them
import os, re, sys, json, gzip, glob, hashlib, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import spec_from_snap as S
import snap
from astral_library import TRAIN_REST
P = paths.DATA
PH = paths.PH


def main():
    out, pt, pv = sys.argv[1], sys.argv[2], sys.argv[3]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    levels = sys.argv[5:]
    for d in ('specs', 'ckpt'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    recs, seen, flagged = [], set(), 0
    for f in sorted(glob.glob(f'{P}/out/ascension/run/snap/*/w*.jsonl.gz')):
        for line in gzip.open(f, 'rt'):
            r = json.loads(line)
            if (r['pt'], r['pv']) == (pt, pv) and r['version'].startswith('3.6') and isinstance(r.get('turn'), int) \
                    and r.get('ll') is not None and r['turn'] - r['ll'] <= 1000 and r['gameid'] not in seen:
                seen.add(r['gameid'])
                if (r.get('health') or snap.health(r))['flags']:
                    flagged += 1
                    continue
                recs.append(r)
    recs = recs[:n] if n > 0 else recs
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for r in recs:
            name = f"{pv}_{r['gameid']}"
            text = S.spec(r)
            if levels:
                text = re.sub(r'(?m)^level .*$', levels[int(hashlib.sha1(name.encode()).hexdigest(), 16) // 10 % len(levels)], text)
            open(f'{out}/specs/{name}.spec', 'w').write(text)
            who = '-'.join(x.lower()[:3] for x in (r['role'], r['race'], r['align0'], r['gender0']))
            man.write(f"{name}\tname:Agent-{who},{TRAIN_REST}\t{out}/specs/{name}.spec\t{r['stats'].get('ac')}\n")
            st = r['stats']
            meta[name] = {'xl': st.get('xl'), 'hpmax': st.get('hpmax'), 'ac': st.get('ac'), 'depth': st.get('depth'), 'role': r['role'],
                          'props': sorted(((r.get('props') or {}).get('p') or {}).keys()),
                          'inv': [it.get('base') for it in r.get('inv') or [] if it.get('base')]}
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    with open(f'{out}/results.tsv', 'w') as o:
        subprocess.run([f'{paths.TOOLS}/build_ckpts', f'{PH}/build/dat', f'{out}/build_manifest.tsv', f'{out}/ckpt'],
                       stdout=o, stderr=subprocess.DEVNULL, check=False)
    ok = {}
    for ln in open(f'{out}/results.tsv'):
        f = ln.rstrip('\n').split('\t')
        kv = dict(x.split('=', 1) for x in f[1:] if '=' in x)
        if kv.get('rc') == '0':
            ok[f[0]] = kv
    held = lambda name: int(hashlib.sha1(name.encode()).hexdigest(), 16) % 10 == 0
    with open(f'{out}/manifest.tsv', 'w') as man, open(f'{out}/manifest_train.tsv', 'w') as tr, open(f'{out}/manifest_heldout.tsv', 'w') as ho:
        for ln in open(f'{out}/build_manifest.tsv'):
            name, opts = ln.split('\t')[:2]
            if name in ok:
                row = f'{name}\t{opts}\t{out}/ckpt/{name}.ckpt\n'
                man.write(row)
                (ho if held(name) else tr).write(row)
    deps = sorted(int(v['depth']) for v in ok.values())
    print(f"{pt}:{pv}: {flagged} snapshots left out on a health flag")
    print(f"{pt}:{pv}: {len(ok)} of {len(recs)} built; depth p10/p50/p90 {deps[len(deps) // 10] if deps else '-'}/"
          f"{deps[len(deps) // 2] if deps else '-'}/{deps[9 * len(deps) // 10] if deps else '-'} -> {out}/manifest.tsv")


if __name__ == '__main__':
    main()
