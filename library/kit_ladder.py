# kit_ladder.py OUT N FIRST: N Valkyrie kits on the Astral Plane with random factor levels -> OUT/specs, OUT/build_manifest.tsv,
# OUT/meta.json. Seeds come from the names (vk_FIRST..), so disjoint FIRST ranges give disjoint levels. Swapped items have
# equal-AC stand-ins (only the factor changes); AC tiers: armor enchantment up to +5 a piece, the rest divine protection.
import json, os, random, sys
from astral_library import TRAIN_REST
BIN = ['reflection', 'magic_res', 'life_saving', 'speed', 'unihorn', 'full_healing', 'wand_death', 'resists', 'prayer', 'luck']
AC_TIERS = [-3, -10, -20, -30, -40]
XL_TIERS = [(14, 120), (20, 250), (26, 450), (30, 700)]
WHO = ['val-hum-law-fem', 'val-hum-neu-fem', 'val-dwa-law-fem']


def spec(f):
    need = -3 - f["ac"]
    ench = min(need, 30)
    per = [ench // 6 + (i < ench % 6) for i in range(6)]
    xl, hp = XL_TIERS[f['xl']]
    out = ['skipbad', f'xl {xl}', f'hp {hp} {hp}', 'attr St 18/**', 'attr Dx 18', 'attr Co 18', 'attr In 10', 'attr Wi 12', 'attr Ch 10',
           'intrinsic telepat', 'turn 45000', 'skill long sword expert']
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    out += [f"luck {10 if f['luck'] else 0}", 'align 10', f"prayer {50 if f['prayer'] else 300}"]
    if need - ench:
        out.append(f'protection {need - ench}')
    armor = ['dwarvish mithril coat', 'cloak of magic resistance' if f['magic_res'] else 'leather cloak', 'dwarvish iron helm',
             'leather gloves', 'speed boots' if f['speed'] else 'low boots', 'shield of reflection' if f['reflection'] else 'dwarvish roundshield']
    out += [f'item worn blessed +{e} {a}' for e, a in zip(per, armor)]
    if f['life_saving']:
        out.append('item worn uncursed amulet of life saving')
    out += ['item wield blessed +5 long sword', 'item the Amulet of Yendor', 'item 4 uncursed food rations']
    if f['unihorn']:
        out.append('item blessed +0 unicorn horn')
    if f['full_healing']:
        out.append('item 4 blessed potions of full healing')
    if f['wand_death']:
        out.append('item uncursed wand of death (0:8)')
    if f['luck']:
        out.append('item blessed luckstone')
    return '\n'.join(out + ['killed Medusa', 'level astral']) + '\n'


def main():
    out, n, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True)
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    rng = random.Random(first)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for i in range(n):
            name = f'vk_{first + i}'
            f = {k: rng.random() < 0.5 for k in BIN}
            f['ac'] = rng.choice(AC_TIERS)
            f['xl'] = rng.randrange(len(XL_TIERS))
            f['who'] = rng.choice(WHO)
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
