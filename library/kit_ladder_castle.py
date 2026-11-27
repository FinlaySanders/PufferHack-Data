# kit_ladder_castle.py OUT N FIRST: N Valkyrie kits at the Castle's up stairs with random factor levels (as kit_ladder.py, with the
# Castle's means of crossing: levitation, a wand of cold for the moat, a wand of striking for the drawbridge)
import json, os, random, sys
from astral_library import TRAIN_REST
BIN = ['magic_res', 'reflection', 'speed', 'unihorn', 'levitation', 'wand_cold', 'wand_striking', 'resists', 'full_healing']
AC_TIERS = [-3, -10, -20, -30]
XL_TIERS = [(10, 80), (14, 130), (18, 200), (22, 280)]
WHO = ['val-hum-law-fem', 'val-hum-neu-fem', 'val-dwa-law-fem']


def spec(f):
    need = -3 - f['ac']
    ench = min(need, 30)
    per = [ench // 6 + (i < ench % 6) for i in range(6)]
    xl, hp = XL_TIERS[f['xl']]
    out = ['skipbad', f'xl {xl}', f'hp {hp} {hp}', 'attr St 18/**', 'attr Dx 18', 'attr Co 18', 'attr In 10', 'attr Wi 12', 'attr Ch 10',
           'intrinsic telepat', 'turn 27000', 'skill long sword expert', 'luck 0', 'align 10', 'prayer 300']
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    if need - ench:
        out.append(f'protection {need - ench}')
    armor = ['dwarvish mithril coat', 'cloak of magic resistance' if f['magic_res'] else 'leather cloak', 'dwarvish iron helm',
             'leather gloves', 'speed boots' if f['speed'] else 'low boots', 'shield of reflection' if f['reflection'] else 'dwarvish roundshield']
    out += [f'item worn blessed +{e} {a}' for e, a in zip(per, armor)]
    out += ['item wield blessed +5 long sword', 'item 4 uncursed food rations']
    if f['unihorn']:
        out.append('item blessed +0 unicorn horn')
    if f['levitation']:
        out.append('item uncursed ring of levitation')
    if f['wand_cold']:
        out.append('item uncursed wand of cold (0:8)')
    if f['wand_striking']:
        out.append('item uncursed wand of striking (0:8)')
    if f['full_healing']:
        out.append('item 4 blessed potions of full healing')
    return '\n'.join(out + ['killed Medusa', 'level castle at up']) + '\n'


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
