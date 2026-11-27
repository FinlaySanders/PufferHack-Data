# astral_library.py OUTDIR [N]: start states on the Astral Plane from human ascenders' kits on entering the endgame (3.6, a full
# inventory view within 1000 turns, carrying the Amulet), with the trainer's options (ocean/nethack/netlib.h
# NETHACK_TRAIN_TAIL + !status_updates) so the env can load them. manifest.tsv: NAME OPTIONS CKPT
import os, sys, json, gzip, glob, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import spec_from_snap as S
import make_library as M

TRAIN_REST = ('autopickup,color,disclose:-i -a -v -g -c -o,!tombstone,mention_walls,nobones,nocmdassist,nolegacy,nosparkle,'
              'pickup_burden:unencumbered,pickup_types:$?!/,runmode:teleport,showexp,showscore,time,!status_updates')


def main():
    out, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 300
    os.makedirs(f'{out}/specs', exist_ok=True)
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    recs = []
    for f in sorted(glob.glob(f'{M.P}/out/ascension/run/snap/*/w*.jsonl.gz')):
        for line in gzip.open(f, 'rt'):
            r = json.loads(line)
            if (r['pt'], r['pv']) == ('branch', 'endgame') and r['version'].startswith('3.6') and isinstance(r.get('turn'), int) \
                    and r.get('ll') is not None and r['turn'] - r['ll'] <= 1000 \
                    and any('Amulet of Yendor' in (it.get('base') or '') for it in r.get('inv') or []):
                recs.append(r)
    recs = recs[:n] if n > 0 else recs
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for r in recs:
            name = f"astral_{r['gameid']}"
            spec = S.spec(r).rstrip('\n').split('\n')
            spec = [ln for ln in spec if not ln.startswith('level ')] + ['level astral']
            open(f'{out}/specs/{name}.spec', 'w').write('\n'.join(spec) + '\n')
            who = '-'.join(x.lower()[:3] for x in (r['role'], r['race'], r['align0'], r['gender0']))
            man.write(f"{name}\tname:Agent-{who},{TRAIN_REST}\t{out}/specs/{name}.spec\t{r['stats'].get('ac')}\n")
            meta[name] = {'xl': r['stats'].get('xl'), 'hpmax': r['stats'].get('hpmax'), 'ac': r['stats'].get('ac'), 'role': r['role'],
                          'ninv': sum(1 for it in r.get('inv') or [] if (it.get('base') or '') and not it['base'].startswith('('))}
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    with open(f'{out}/results.tsv', 'w') as o:
        # STARTSTATE_BUILDER / STARTSTATE_DAT: another build of the library (a checkpoint loads only into the build that saved it)
        subprocess.run([os.environ.get('STARTSTATE_BUILDER', f'{paths.TOOLS}/build_ckpts'),
                        os.environ.get('STARTSTATE_DAT', f'{M.PH}/build/dat'), f'{out}/build_manifest.tsv', f'{out}/ckpt'],
                       stdout=o, stderr=subprocess.DEVNULL, check=False)
    ok = set()
    for ln in open(f'{out}/results.tsv'):
        f = ln.split('\t')
        if f[1] == 'rc=0' and 'dnum=7' in ln:
            ok.add(f[0])
    # held out for evaluation: one game in ten (by gameid), never in the training manifest
    import hashlib
    held = lambda name: int(hashlib.sha1(name.encode()).hexdigest(), 16) % 10 == 0
    with open(f'{out}/manifest.tsv', 'w') as man, open(f'{out}/manifest_train.tsv', 'w') as tr, open(f'{out}/manifest_heldout.tsv', 'w') as ho:
        for ln in open(f'{out}/build_manifest.tsv'):
            name, opts = ln.split('\t')[:2]
            if name in ok:
                row = f'{name}\t{opts}\t{out}/ckpt/{name}.ckpt\n'
                man.write(row)
                (ho if held(name) else tr).write(row)
    M.report(out, meta)
    print(f'{len(ok)} of {len(recs)} on the Astral Plane -> {out}/manifest.tsv')


if __name__ == '__main__':
    main()
