# kit_fixed.py OUT PER FIRST: the full Valkyrie ladder kit and leave-one-out variants, PER level seeds each -> OUT (as kit_ladder)
import json, os, sys
from kit_ladder import BIN, spec
from astral_library import TRAIN_REST


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True)
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    full = {k: True for k in BIN} | {'ac': -40, 'xl': 3, 'who': 'val-hum-law-fem'}
    configs = {'full': full} | {f'no_{k}': full | {k: False} for k in BIN} | {'ac-20': full | {'ac': -20}, 'xl20': full | {'xl': 1}}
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
