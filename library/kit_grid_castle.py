# kit_grid_castle.py OUT PER FIRST: Castle kits on a grid, way across the moat (levitation, or levitation + striking) x AC tier
# x XL tier, no other items, PER level seeds each
import json, os, sys
from kit_ladder_castle import BIN, AC_TIERS, XL_TIERS, spec
from astral_library import TRAIN_REST
none = {k: False for k in BIN} | {'who': 'val-hum-law-fem'}
CROSS = {'lev': {'levitation': True}, 'lev+str': {'levitation': True, 'wand_striking': True}}


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for c, items in CROSS.items():
            for ac in AC_TIERS:
                for xl in range(len(XL_TIERS)):
                    f = none | items | {'ac': ac, 'xl': xl}
                    label = f'{c} ac{ac} xl{XL_TIERS[xl][0]}'
                    for _ in range(per):
                        name = f'vk_{i}'; i += 1
                        open(f'{out}/specs/{name}.spec', 'w').write(spec(f))
                        man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                        meta[name] = f | {'config': label}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
