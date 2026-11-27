# kit_unid_seg.py SEG train OUT N FIRST | SEG eval OUT MAPS KITS FIRST: segment starts with the kit that solves the segment,
# its key item UNIDENTIFIED (BUC hidden) in half the kits and identified in the other half (the control), plus 0-6 random
# unidentified distractors (rings, wands, amulets; random BUC, hidden). Hero strength from the segment map's minimal kits:
# castle = levitation ring, XL 12-16, AC -10..-20; medusa = wand of digging, XL 10-15, AC -5..-15; gehennom = wand of digging,
# XL 14-20, AC -15..-25; weapon +3..+5 long sword, skilled or expert. UNID_HARD=1: 1-6 DANGEROUS distractors instead (mostly
# cursed rings of teleportation / hunger / aggravate monster / polymorph, cursed levitation outside the Castle, amulets of
# strangulation / restful sleep / change, wands of create monster / teleportation / cancellation / polymorph).
import json, os, random, sys
from astral_library import TRAIN_REST
from kit_rig_castle import WHO, ST
from kit_weak_seg import armour

HPMED = {10: 92, 11: 110, 12: 124, 13: 134, 14: 144, 15: 154, 16: 162, 17: 170, 18: 178, 19: 192, 20: 205}
SEGS = {'castle': dict(level='level castle at up', killed=True, turn=27000, xl=(12, 16), ac=(-20, -10), key='ring of levitation'),
        'medusa': dict(level='level medusa at up', killed=False, turn=22000, xl=(10, 15), ac=(-15, -5), key='wand of digging (0:6)'),
        'gehennom': dict(level='level gehennom depth {depth} at up', killed=True, turn=36000, xl=(14, 20), ac=(-25, -15),
                         key='wand of digging (0:6)', depth=(30, 38))}
RINGS = ['adornment', 'hunger', 'protection', 'protection from shape changers', 'stealth', 'sustain ability', 'warning',
         'aggravate monster', 'cold resistance', 'gain constitution', 'gain strength', 'increase accuracy', 'increase damage',
         'invisibility', 'poison resistance', 'see invisible', 'shock resistance', 'fire resistance', 'free action',
         'slow digestion', 'teleportation', 'conflict', 'polymorph', 'polymorph control', 'regeneration', 'searching',
         'teleport control']
WANDS = ['light', 'nothing', 'secret door detection', 'enlightenment', 'create monster', 'locking', 'make invisible', 'opening',
         'probing', 'undead turning', 'slow monster', 'speed monster', 'striking', 'cold', 'fire', 'lightning', 'sleep',
         'cancellation', 'magic missile', 'teleportation', 'polymorph']
AMULETS = ['ESP', 'life saving', 'strangulation', 'restful sleep', 'versus poison', 'change', 'unchanging', 'reflection',
           'magical breathing']


def distractor(rng):
    c = rng.random()
    buc = rng.choice(['uncursed', 'uncursed', 'cursed', 'blessed'])
    if c < 0.4: return f'unid nobuc {buc} ring of {rng.choice(RINGS)}'
    if c < 0.8: return f'unid nobuc {buc} wand of {rng.choice(WANDS)} (0:{rng.randint(2, 7)})'
    return f'unid nobuc {buc} amulet of {rng.choice(AMULETS)}'


HARD = os.environ.get('UNID_HARD') == '1'


def distractor_hard(rng, seg):
    c = rng.random()
    buc = 'cursed' if rng.random() < 0.7 else 'uncursed'
    if c < 0.45:
        return f"unid nobuc {buc} ring of {rng.choice(['teleportation', 'hunger', 'aggravate monster', 'polymorph'] + (['levitation'] if seg != 'castle' else []))}"
    if c < 0.7: return f"unid nobuc {buc} amulet of {rng.choice(['strangulation', 'restful sleep', 'change'])}"
    return f"unid nobuc uncursed wand of {rng.choice(['create monster', 'teleportation', 'cancellation', 'polymorph'])} (0:{rng.randint(2, 7)})"


def draw_map(rng, S):
    m = {'who': rng.choice(WHO), 'xl': rng.randint(*S['xl'])}
    if 'depth' in S: m['depth'] = rng.randint(*S['depth'])
    return m


def draw_kit(rng, m, S):
    f = dict(m)
    f.update({'magic_res': False, 'reflection': False, 'resists': rng.random() < 0.5, 'unihorn': rng.random() < 0.5,
              'full_healing': rng.random() < 0.5})
    f['boots'] = rng.choice(['low', 'speed'])
    f['hp'] = int(round(HPMED[f['xl']] * rng.uniform(0.85, 1.15)))
    f['ac'] = rng.randint(*S['ac'])
    f['st'] = rng.choice(ST[1:])
    f['skill'] = rng.choice(['skilled', 'expert'])
    f['ench'] = rng.randint(3, 5)
    f['prayer'] = rng.choice([0, 300])
    f['luck'] = 0
    f['key_unid'] = rng.random() < 0.5
    f['distractors'] = [distractor_hard(rng, S['seg']) for _ in range(rng.randint(1, 6))] if HARD else [distractor(rng) for _ in range(rng.randint(0, 6))]
    return f


def spec(f, S, levelseed):
    worn, prot = armour(f)
    out = ['skipbad', f"xl {f['xl']}", f"hp {f['hp']} {f['hp']}", f"attr St {f['st']}", 'attr Dx 18', 'attr Co 18', 'attr In 10',
           'attr Wi 12', 'attr Ch 10', 'intrinsic telepat', f"turn {S['turn']}", f"skill long sword {f['skill']}", 'align 10',
           f"prayer {f['prayer']}"]
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    if prot: out.append(f'protection {prot}')
    out += worn
    out.append(f"item wield blessed +{f['ench']} long sword")
    out.append('item 4 uncursed food rations')
    if f['unihorn']: out.append('item blessed +0 unicorn horn')
    if f['full_healing']: out.append('item 4 blessed potions of full healing')
    out.append(f"item {'unid nobuc ' if f['key_unid'] else ''}uncursed {S['key']}")
    out += [f'item {d}' for d in f['distractors']]
    return '\n'.join(out + (['killed Medusa'] if S['killed'] else []) + [f'levelseed {levelseed}', S['level'].format(depth=f.get('depth'))]) + '\n'


def main():
    seg, mode, out = sys.argv[1], sys.argv[2], sys.argv[3]; S = SEGS[seg] | {'seg': seg}
    pre = 'h' if HARD else ''
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        def add(name, f, ls):
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f, S, ls))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f | {'seg': seg, 'n_distractors': len(f['distractors'])}
        if mode == 'train':
            n, first = int(sys.argv[4]), int(sys.argv[5]); rng = random.Random(first)
            for i in range(n): add(f'u{pre}t_{seg}_{first + i}', draw_kit(rng, draw_map(rng, S), S), first + i)
        else:
            maps, kits, first = int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]); rng = random.Random(first)
            for m in range(maps):
                mp = draw_map(rng, S)
                for k in range(kits): add(f'u{pre}v_{seg}_{first + m}_{k}', draw_kit(rng, mp, S) | {'map': first + m}, first + m)
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
