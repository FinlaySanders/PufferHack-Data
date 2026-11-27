# kit_ladder_castle_w.py OUT N FIRST: kit_ladder_castle.py's random Castle kits with the weapon and Strength random too: long
# sword +0/+2/+5 (blessed), Basic/Expert, St 16/18/18/50/18/** (Dx 18 Co 18)
import json, os, random, sys
from kit_ladder_castle import BIN, AC_TIERS, XL_TIERS, WHO, spec
from kit_wstr_castle import ENCH, SKILL, ST, variant
from astral_library import TRAIN_REST


def main():
    out, n, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    rng = random.Random(first)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for i in range(n):
            name = f'vk_{first + i}'
            f = {k: rng.random() < 0.5 for k in BIN}
            f['ac'] = rng.choice(AC_TIERS); f['xl'] = rng.randrange(len(XL_TIERS)); f['who'] = rng.choice(WHO)
            f['ench'] = rng.choice(ENCH); f['skill'] = rng.choice(SKILL); f['st'] = rng.choice(ST)
            open(f'{out}/specs/{name}.spec', 'w').write(variant(spec(f), f['ench'], f['skill'], f['st']))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
