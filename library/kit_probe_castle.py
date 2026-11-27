# kit_probe_castle.py OUT PER FIRST: named Castle kits around the minimal kit (one way across the moat), PER level seeds each
import json, os, sys
from kit_ladder_castle import BIN, spec
from astral_library import TRAIN_REST
none = {k: False for k in BIN} | {'who': 'val-hum-law-fem'}
CONFIGS = {
    'min: MR+lev+striking+res+heal xl22 ac-30': none | {'magic_res': True, 'levitation': True, 'wand_striking': True, 'resists': True, 'full_healing': True, 'ac': -30, 'xl': 3},
    'min, cold instead of levitation': none | {'magic_res': True, 'wand_cold': True, 'wand_striking': True, 'resists': True, 'full_healing': True, 'ac': -30, 'xl': 3},
    'min, levitation only (no striking)': none | {'magic_res': True, 'levitation': True, 'resists': True, 'full_healing': True, 'ac': -30, 'xl': 3},
    'levitation only, xl22 ac-30': none | {'levitation': True, 'ac': -30, 'xl': 3},
    'levitation+striking, xl14 ac-20 (fit)': none | {'levitation': True, 'wand_striking': True, 'ac': -20, 'xl': 1},
    'levitation+striking, xl18 ac-20': none | {'levitation': True, 'wand_striking': True, 'ac': -20, 'xl': 2},
    'cold+striking only, xl22 ac-30': none | {'wand_cold': True, 'wand_striking': True, 'ac': -30, 'xl': 3},
    'nothing, xl22 ac-30': none | {'ac': -30, 'xl': 3},
}


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, f in CONFIGS.items():
            for _ in range(per):
                name = f'vk_{i}'; i += 1
                open(f'{out}/specs/{name}.spec', 'w').write(spec(f))
                man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                meta[name] = f | {'config': label}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
