# kit_fixed_gen.py MODULE OUT PER FIRST: the full kit and leave-one-out variants (plus the lowest AC and level tiers) for a ladder
# module with BIN, AC_TIERS, XL_TIERS and spec(f), PER level seeds each -> OUT (as kit_ladder)
import importlib, json, os, sys
from astral_library import TRAIN_REST


def main():
    mod, out, per, first = importlib.import_module(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    best_ac = min(mod.AC_TIERS); full = {k: True for k in mod.BIN} | {'ac': best_ac, 'xl': len(mod.XL_TIERS) - 1, 'who': 'val-hum-law-fem'}
    configs = {'full': full} | {f'no_{k}': full | {k: False} for k in mod.BIN} | {f'ac{max(mod.AC_TIERS)}': full | {'ac': max(mod.AC_TIERS)}, 'xl-tier0': full | {'xl': 0}}
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, f in configs.items():
            for _ in range(per):
                name = f'vk_{i}'; i += 1
                open(f'{out}/specs/{name}.spec', 'w').write(mod.spec(f))
                man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                meta[name] = f | {'config': label}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
