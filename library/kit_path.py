# kit_path.py OUT PER FIRST: the full Valkyrie ladder kit with items taken away one at a time (cheapest measured loss first,
# kit_fixed leave-one-out on the ladder agent), PER level seeds each -> OUT (as kit_ladder)
import json, os, sys
from kit_ladder import spec
from astral_library import TRAIN_REST
STEPS = [('full_healing', False), ('resists', False), ('luck', False), ('prayer', False), ('life_saving', False), ('wand_death', False),
         ('reflection', False), ('xl', 1), ('ac', -20), ('speed', False), ('unihorn', False), ('ac', -10), ('xl', 0)]


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True)
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    f = {k: True for k in ['reflection', 'magic_res', 'life_saving', 'speed', 'unihorn', 'full_healing', 'wand_death', 'resists', 'prayer', 'luck']}
    f |= {'ac': -40, 'xl': 3, 'who': 'val-hum-law-fem'}
    configs = [('0 full', dict(f))]
    for j, (k, v) in enumerate(STEPS, 1):
        f[k] = v
        configs.append((f'{j} -{k}' if v is False else f'{j} {k}={v}', dict(f)))
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, cf in configs:
            for _ in range(per):
                name = f'vk_{i}'; i += 1
                open(f'{out}/specs/{name}.spec', 'w').write(spec(cf))
                man.write(f"{name}\tname:Agent-{cf['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                meta[name] = cf | {'config': label}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
