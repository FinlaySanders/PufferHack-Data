# kit_ladder_seg.py SEG OUT N FIRST: N random-factor Valkyrie kits for a segment (mid: the main dungeon at depth 13; valley: the
# Valley of the Dead), as kit_ladder.py: equal-AC stand-ins, AC by enchantment then divine protection
import json, os, random, sys
from astral_library import TRAIN_REST
SEGS = {
    'mid': dict(level='level depth 13 at up', turn=12000, AC=[-3, -10, -15, -20], XL=[(8, 60), (11, 90), (14, 130), (18, 200)],
                BIN=['magic_res', 'reflection', 'speed', 'unihorn', 'pick_axe', 'levitation', 'blindfold', 'resists', 'full_healing']),
    'medusa': dict(level='level medusa at up', turn=22000, AC=[-3, -10, -15, -20], XL=[(10, 80), (13, 110), (16, 150), (20, 220)],
                   BIN=['magic_res', 'reflection', 'speed', 'unihorn', 'pick_axe', 'levitation', 'blindfold', 'resists', 'full_healing']),
    'gehennom': dict(past_medusa=True, level='level gehennom depth 34 at up', turn=36000, AC=[-3, -10, -20, -30], XL=[(12, 110), (15, 150), (18, 200), (22, 280)],
                     BIN=['magic_res', 'reflection', 'speed', 'unihorn', 'pick_axe', 'levitation', 'free_action', 'resists', 'full_healing']),
    'valley': dict(past_medusa=True, level='level valley at up', turn=33000, AC=[-3, -10, -20, -30], XL=[(12, 110), (15, 150), (18, 200), (22, 280)],
                   BIN=['magic_res', 'reflection', 'speed', 'unihorn', 'pick_axe', 'levitation', 'free_action', 'resists', 'full_healing']),
}
WHO = ['val-hum-law-fem', 'val-hum-neu-fem', 'val-dwa-law-fem']


def spec(f, S):
    need = -3 - f['ac']; ench = min(need, 30)
    per = [ench // 6 + (i < ench % 6) for i in range(6)]
    xl, hp = S['XL'][f['xl']]
    out = ['skipbad', f'xl {xl}', f'hp {hp} {hp}', 'attr St 18/**', 'attr Dx 18', 'attr Co 18', 'attr In 10', 'attr Wi 12', 'attr Ch 10',
           'intrinsic telepat', f"turn {S['turn']}", 'skill long sword expert', 'luck 0', 'align 10', 'prayer 300']
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    if need - ench:
        out.append(f'protection {need - ench}')
    armor = ['dwarvish mithril coat', 'cloak of magic resistance' if f['magic_res'] else 'leather cloak', 'dwarvish iron helm',
             'leather gloves', 'speed boots' if f['speed'] else 'low boots', 'shield of reflection' if f['reflection'] else 'dwarvish roundshield']
    out += [f'item worn blessed +{e} {a}' for e, a in zip(per, armor)]
    if f.get('free_action'):
        out.append('item rring uncursed ring of free action')
    out += ['item wield blessed +5 long sword', 'item 4 uncursed food rations']
    for k, it in (('unihorn', 'blessed +0 unicorn horn'), ('pick_axe', 'uncursed +0 pick-axe'), ('levitation', 'uncursed ring of levitation'),
                  ('blindfold', 'uncursed blindfold'), ('full_healing', '4 blessed potions of full healing')):
        if f.get(k):
            out.append(f'item {it}')
    return '\n'.join(out + ['killed Medusa'] * S.get('past_medusa', False) + [S['level']]) + '\n'


def main():
    seg, out, n, first = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    S = SEGS[seg]
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    rng = random.Random(first); meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for i in range(n):
            name = f'vk_{first + i}'
            f = {k: rng.random() < 0.5 for k in S['BIN']}
            f['ac'] = rng.choice(S['AC']); f['xl'] = rng.randrange(len(S['XL'])); f['who'] = rng.choice(WHO)
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f, S))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
