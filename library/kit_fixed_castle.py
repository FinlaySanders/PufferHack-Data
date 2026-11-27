# kit_fixed_castle.py OUT PER FIRST [ORDER]: the full Castle ladder kit and leave-one-out variants (or, with ORDER = a comma list of
# factors, the full kit with them taken away cumulatively in that order), PER level seeds each -> OUT (as kit_ladder_castle)
import json, os, sys
from kit_ladder_castle import BIN, spec
from astral_library import TRAIN_REST


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    order = sys.argv[4].split(',') if len(sys.argv) > 4 else None
    os.makedirs(f'{out}/specs', exist_ok=True)
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    full = {k: True for k in BIN} | {'ac': -30, 'xl': 3, 'who': 'val-hum-law-fem'}
    if order:
        configs, f = {'0 full': full}, dict(full)
        for j, k in enumerate(order, 1):
            if k == 'ac': f['ac'] = -10
            elif k == 'xl': f['xl'] = 1
            else: f[k] = False
            configs[f'{j} -{k}'] = dict(f)
    else:
        configs = {'full': full} | {f'no_{k}': full | {k: False} for k in BIN} | {'ac-10': full | {'ac': -10}, 'xl14': full | {'xl': 1}}
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, f in configs.items():
            for _ in range(per):
                name = f'vk_{i}'; i += 1
                open(f'{out}/specs/{name}.spec', 'w').write(spec(f))
                man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                meta[name] = f | {'config': label}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
