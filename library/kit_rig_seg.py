# kit_rig_seg.py SEG train OUT N FIRST | SEG eval OUT MAPS KITS FIRST: kit_rig_castle.py's design for other segments.
# medusa: Medusa's level from its up stairs (Medusa alive), success = any level deeper; XL 10-16 (humans 11-15), AC -27..-3;
# items for crossing her water or skipping her (levitation, water walking boots, wand of cold, pick-axe, wand of digging) and
# for her gaze (reflection, blindfold) besides the castle kit's support items; gehennom: a maze depth 30-38 past the Valley,
# success = 3+ levels deeper (digging tools, levitation, magic mapping for the mazes)
import json, os, random, sys
from astral_library import TRAIN_REST
from kit_rig_castle import WHO, HPMED, ST
HPMED = {**HPMED, 6: 55, 7: 63}
SEGS = {'medusa': dict(level='level medusa at up', killed=False, xl=(10, 16, [8, 9, 17, 18, 19, 20]), ac=(-27, -3),
                       bin=['levitation', 'wand_cold', 'pick_axe', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                            'full_healing', 'blindfold']),
        'valley': dict(level='level valley at up', killed=True, xl=(12, 18, [10, 11, 19, 20, 21, 22]), ac=(-30, -3),
                       bin=['levitation', 'wand_cold', 'magic_mapping', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                            'full_healing', 'blindfold']),
        'valley_sd': dict(level='level valley at {start}', killed=True, xl=(12, 18, [10, 11, 19, 20, 21, 22]), ac=(-30, -3),
                          starts=['up', 'random', '8,2', '8,3', '8,4'],  # beside the secret door (7,2) to the down stairs (4,2)
                          bin=['levitation', 'wand_cold', 'wand_sdd', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                               'full_healing', 'blindfold']),
        'valley_cur': dict(level='level valley at {start}', killed=True, xl=(12, 18, [10, 11, 19, 20, 21, 22]), ac=(-30, -3),
                           zones=[['up'], ['random'], ['8,2', '8,3', '8,4'], ['4,2', '5,2', '6,2']],  # + inside the stairs pocket
                           bin=['levitation', 'wand_cold', 'wand_sdd', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                                'full_healing', 'blindfold']),
        'gehennom': dict(level='level gehennom depth {depth} at up', killed=True, xl=(14, 22, [12, 13]), ac=(-35, -5), depth=(30, 38),
                         bin=['levitation', 'wand_cold', 'pick_axe', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                              'full_healing', 'magic_mapping']),
        'mid': dict(level='level depth {depth} at up', killed=False, xl=(8, 13, [6, 7, 14, 15, 16]), ac=(-22, -3), depth=(11, 15),
                    bin=['levitation', 'wand_cold', 'pick_axe', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                         'full_healing', 'blindfold'])}


def draw_map(rng, S):
    lo, hi, tails = S['xl']
    m = {'who': rng.choice(WHO), 'xl': rng.randint(lo, hi) if rng.random() < 0.85 else rng.choice(tails)}
    if 'depth' in S: m['depth'] = rng.randint(*S['depth'])  # the start depth shapes the level too: fixed per map
    if 'starts' in S:  # the arrival square: 1/3 the up stairs, 1/3 random, 1/3 beside the secret door to the down stairs
        z = rng.randrange(3); m['start'] = S['starts'][0] if z == 0 else S['starts'][1] if z == 1 else rng.choice(S['starts'][2:])
    if 'zones' in S: m['start'] = rng.choice(rng.choice(S['zones']))  # a backward curriculum: equal shares per zone
    return m


def draw_kit(rng, m, S):
    f = dict(m)
    f.update({k: rng.random() < 0.5 for k in S['bin']})
    f['boots'] = rng.choice(['low', 'speed', 'water_walking'])
    f['hp'] = int(round(HPMED[f['xl']] * rng.uniform(0.75, 1.25)))
    f['ac'] = rng.randint(*S['ac'])
    f['st'] = rng.choice(ST)
    f['skill'] = rng.choice(['basic', 'skilled', 'expert'])
    f['excalibur'] = 'law' in f['who'] and rng.random() < 0.5
    f['ench'] = rng.randint(0, 7)
    f['prayer'] = rng.choice([0, 150, 300, 600])
    f['luck'] = rng.choice([0, 3, 10])
    f['charges'] = {w: rng.randint(2, 8) for w in ('wand_cold', 'wand_digging') + (('wand_sdd',) if 'wand_sdd' in S['bin'] else ())}
    f.setdefault('pick_axe', False); f.setdefault('magic_mapping', False); f.setdefault('blindfold', False)
    return f


def spec(f, S, levelseed):
    need = -3 - f['ac']; ench = min(need, 30)
    per = [ench // 6 + (i < ench % 6) for i in range(6)]
    out = ['skipbad', f"xl {f['xl']}", f"hp {f['hp']} {f['hp']}", f"attr St {f['st']}", 'attr Dx 18', 'attr Co 18', 'attr In 10',
           'attr Wi 12', 'attr Ch 10', 'intrinsic telepat', 'turn 22000', f"skill long sword {f['skill']}", f"luck {f['luck']}",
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
    if f['unihorn']: out.append('item blessed +0 unicorn horn')
    if f['levitation']: out.append('item uncursed ring of levitation')
    if f['pick_axe']: out.append('item uncursed +0 pick-axe')
    for w in ('wand_cold', 'wand_digging'):
        if f[w]: out.append(f"item uncursed wand of {w[5:]} (0:{f['charges'][w]})")
    if f.get('wand_sdd'): out.append(f"item uncursed wand of secret door detection (0:{f['charges']['wand_sdd']})")
    if f['full_healing']: out.append('item 4 blessed potions of full healing')
    if f.get('magic_mapping'): out.append('item 3 uncursed scrolls of magic mapping')
    if f['blindfold']: out.append('item uncursed blindfold')
    if f['luck']: out.append('item uncursed luckstone')
    return '\n'.join(out + (['killed Medusa'] if S['killed'] else []) + [f'levelseed {levelseed}', S['level'].format(depth=f.get('depth'), start=f.get('start'))]) + '\n'


def main():
    seg, mode, out = sys.argv[1], sys.argv[2], sys.argv[3]; S = SEGS[seg]
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        def add(name, f, ls):
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f, S, ls))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
        if mode == 'train':
            n, first = int(sys.argv[4]), int(sys.argv[5]); rng = random.Random(first)
            for i in range(n): add(f'rt_{first + i}', draw_kit(rng, draw_map(rng, S), S), first + i)
        else:
            maps, kits, first = int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]); rng = random.Random(first)
            for m in range(maps):
                mp = draw_map(rng, S)
                for k in range(kits): add(f'rv_{first + m}_{k}', draw_kit(rng, mp, S) | {'map': first + m}, first + m)
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
