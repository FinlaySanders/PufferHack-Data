# kit_rig_castle.py train OUT N FIRST | eval OUT MAPS KITS FIRST: Valkyrie kits at the Castle's up stairs for the rigorous kit
# curve (night/RIGOR_DESIGN.md). train: N kits, one level each (name number FIRST+i). eval: MAPS maps x KITS kits; the map
# number (FIRST+m) is the build seed and the levelseed of every kit on it, and XL and who are fixed per map (both shape the
# level as made); everything else varies between the kits of a map
import json, os, random, sys
from astral_library import TRAIN_REST
WHO = ['val-hum-law-fem', 'val-hum-neu-fem', 'val-dwa-law-fem']
HPMED = {8: 72, 9: 80, 10: 92, 11: 110, 12: 124, 13: 134, 14: 144, 15: 154, 16: 162, 17: 170, 18: 178, 19: 192, 20: 205, 21: 220, 22: 232}
ST = ['16', '18', '18/50', '18/85', '18/95', '18/**']
BIN = ['levitation', 'wand_cold', 'wand_striking', 'wand_opening', 'magic_res', 'reflection', 'unihorn', 'resists', 'full_healing',
       'blindfold']


def draw_map(rng):
    xl = rng.randint(10, 18) if rng.random() < 0.85 else rng.choice([8, 9, 19, 20, 21, 22])
    return {'who': rng.choice(WHO), 'xl': xl}


def draw_kit(rng, m):
    f = dict(m)
    f.update({k: rng.random() < 0.5 for k in BIN})
    f['boots'] = rng.choice(['low', 'speed', 'water_walking'])
    f['hp'] = int(round(HPMED[f['xl']] * rng.uniform(0.75, 1.25)))
    f['ac'] = rng.randint(-30, -3)
    f['st'] = rng.choice(ST)
    f['skill'] = rng.choice(['basic', 'skilled', 'expert'])
    f['excalibur'] = 'law' in f['who'] and rng.random() < 0.5
    f['ench'] = rng.randint(0, 7)
    f['prayer'] = rng.choice([0, 150, 300, 600])
    f['luck'] = rng.choice([0, 3, 10])
    f['charges'] = {w: rng.randint(2, 8) for w in ('wand_cold', 'wand_striking', 'wand_opening')}
    return f


def spec(f, levelseed):
    need = -3 - f['ac']
    ench = min(need, 30)
    per = [ench // 6 + (i < ench % 6) for i in range(6)]
    out = ['skipbad', f"xl {f['xl']}", f"hp {f['hp']} {f['hp']}", f"attr St {f['st']}", 'attr Dx 18', 'attr Co 18', 'attr In 10',
           'attr Wi 12', 'attr Ch 10', 'intrinsic telepat', 'turn 27000', f"skill long sword {f['skill']}", f"luck {f['luck']}",
           'align 10', f"prayer {f['prayer']}"]
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    if need - ench:
        out.append(f'protection {need - ench}')
    boots = {'low': 'low boots', 'speed': 'speed boots', 'water_walking': 'water walking boots'}[f['boots']]
    armor = ['dwarvish mithril coat', 'cloak of magic resistance' if f['magic_res'] else 'leather cloak', 'dwarvish iron helm',
             'leather gloves', boots, 'shield of reflection' if f['reflection'] else 'dwarvish roundshield']
    out += [f'item worn blessed +{e} {a}' for e, a in zip(per, armor)]
    out.append(f"item wield blessed +{f['ench']} {'Excalibur' if f['excalibur'] else 'long sword'}")
    out.append('item 4 uncursed food rations')
    if f['unihorn']:
        out.append('item blessed +0 unicorn horn')
    if f['levitation']:
        out.append('item uncursed ring of levitation')
    for w in ('wand_cold', 'wand_striking', 'wand_opening'):
        if f[w]:
            out.append(f"item uncursed wand of {w[5:]} (0:{f['charges'][w]})")
    if f['full_healing']:
        out.append('item 4 blessed potions of full healing')
    if f['blindfold']:
        out.append('item uncursed blindfold')
    if f['luck']:
        out.append('item uncursed luckstone')
    return '\n'.join(out + ['killed Medusa', f'levelseed {levelseed}', 'level castle at up']) + '\n'


def main():
    mode, out = sys.argv[1], sys.argv[2]
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        def add(name, f, ls):
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f, ls))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
        if mode == 'train':
            n, first = int(sys.argv[3]), int(sys.argv[4]); rng = random.Random(first)
            for i in range(n):
                add(f'rt_{first + i}', draw_kit(rng, draw_map(rng)), first + i)
        else:
            maps, kits, first = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]); rng = random.Random(first)
            for m in range(maps):
                mp = draw_map(rng)
                for k in range(kits):
                    add(f'rv_{first + m}_{k}', draw_kit(rng, mp) | {'map': first + m}, first + m)
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
