# kit_weak_seg.py SEG train OUT N FIRST | SEG eval OUT MAPS KITS FIRST: Medusa or Castle starts for heroes as weak as the
# full-game agents arrive (XL 6-15, AC +8..-12: the median full-game hero reaches depth 10 at XL 8, AC +4), the segment's
# requirement items in half the kits each, and in a quarter of the kits a ring of levitation lying 2..12 steps from the
# arrival (ph_build floor) to be picked up. Lighter armour sets realise AC above -3; enchantment below it.
# WEAK_UNID=1: in half the kits every ring and wand is unidentified with BUC hidden (key_unid), and every kit gets 1-6
# dangerous unidentified decoys (kit_unid_seg.distractor_hard); names wu*.
import json, os, random, sys
from astral_library import TRAIN_REST
from kit_rig_castle import WHO, ST
UNID = os.environ.get('WEAK_UNID') == '1'
HPMED = {6: 55, 7: 63, 8: 72, 9: 80, 10: 92, 11: 110, 12: 124, 13: 134, 14: 144, 15: 154}
SEGS = {'medusa': dict(level='level medusa at up', killed=False, turn=22000,
                       bin=['levitation', 'wand_cold', 'pick_axe', 'wand_digging', 'magic_res', 'reflection', 'unihorn', 'resists',
                            'full_healing', 'blindfold']),
        'castle': dict(level='level castle at up', killed=True, turn=27000,
                       bin=['levitation', 'wand_cold', 'wand_striking', 'wand_opening', 'magic_res', 'reflection', 'unihorn',
                            'resists', 'full_healing', 'blindfold'])}
WANDS = ('wand_cold', 'wand_digging', 'wand_striking', 'wand_opening')


def draw_map(rng):
    return {'who': rng.choice(WHO), 'xl': rng.randint(6, 15)}


def draw_kit(rng, m, S):
    f = dict(m)
    f.update({k: rng.random() < 0.5 for k in S['bin']})
    f['floor_lev'] = rng.random() < 0.25
    f['boots'] = rng.choice(['low', 'speed', 'water_walking'])
    f['hp'] = int(round(HPMED[f['xl']] * rng.uniform(0.75, 1.25)))
    f['ac'] = rng.randint(-12, 8)
    f['st'] = rng.choice(ST)
    f['skill'] = rng.choice(['basic', 'skilled', 'expert'])
    f['excalibur'] = False
    f['ench'] = rng.randint(0, 5)
    f['prayer'] = rng.choice([0, 150, 300, 600])
    f['luck'] = rng.choice([0, 3])
    f['charges'] = {w: rng.randint(2, 8) for w in WANDS}
    for k in ('pick_axe', 'wand_digging', 'wand_striking', 'wand_opening'): f.setdefault(k, False)
    if UNID:
        from kit_unid_seg import distractor_hard
        f['key_unid'] = rng.random() < 0.5
        f['distractors'] = [distractor_hard(rng, S['seg']) for _ in range(rng.randint(1, 6))]
        f['n_distractors'] = len(f['distractors'])
    return f


def armour(f):
    """worn armour lines and protection for the target AC; f['ac'] becomes the AC the set gives"""
    boots = {'low': 'low boots', 'speed': 'speed boots', 'water_walking': 'water walking boots'}[f['boots']]
    pieces = [['dwarvish mithril coat', 6], ['cloak of magic resistance' if f['magic_res'] else 'leather cloak', 1],
              ['dwarvish iron helm', 2], ['leather gloves', 1], [boots, 1],
              ['shield of reflection' if f['reflection'] else 'dwarvish roundshield', 2]]
    if f['ac'] <= -3:
        need = -3 - f['ac']; ench = min(need, 30)
        per = [ench // 6 + (i < ench % 6) for i in range(6)]
        return [f'item worn blessed +{e} {p[0]}' for e, p in zip(per, pieces)], need - ench
    drop = f['ac'] + 3
    if drop >= 4:
        pieces[0] = ['leather armor', 2]; drop -= 4
    for i in (5, 2, 3, 1, 4):  # shield, helm, gloves, cloak, boots: never the reflection shield, the MR cloak or magic boots
        if (i == 5 and f['reflection']) or (i == 1 and f['magic_res']) or (i == 4 and f['boots'] != 'low'):
            continue
        if drop >= pieces[i][1]:
            drop -= pieces[i][1]; pieces[i] = None
    f['ac'] = 10 - sum(p[1] for p in pieces if p)
    return [f'item worn blessed +0 {p[0]}' for p in pieces if p], 0


def spec(f, S, levelseed):
    worn, prot = armour(f)
    out = ['skipbad', f"xl {f['xl']}", f"hp {f['hp']} {f['hp']}", f"attr St {f['st']}", 'attr Dx 18', 'attr Co 18', 'attr In 10',
           'attr Wi 12', 'attr Ch 10', 'intrinsic telepat', f"turn {S['turn']}", f"skill long sword {f['skill']}", f"luck {f['luck']}",
           'align 10', f"prayer {f['prayer']}"]
    if f['resists']:
        out += ['intrinsic poison_res', 'intrinsic fire_res', 'intrinsic shock_res', 'intrinsic sleep_res']
    if prot:
        out.append(f'protection {prot}')
    out += worn
    out.append(f"item wield blessed +{f['ench']} long sword")
    out.append('item 4 uncursed food rations')
    if f['unihorn']: out.append('item blessed +0 unicorn horn')
    u = 'unid nobuc ' if f.get('key_unid') else ''
    if f['levitation']: out.append(f'item {u}uncursed ring of levitation')
    if f['pick_axe']: out.append('item uncursed +0 pick-axe')
    for w in WANDS:
        if f.get(w): out.append(f"item {u}uncursed wand of {w[5:]} (0:{f['charges'][w]})")
    if f['full_healing']: out.append('item 4 blessed potions of full healing')
    if f['blindfold']: out.append('item uncursed blindfold')
    if f['luck']: out.append('item uncursed luckstone')
    if f['floor_lev']: out.append(f"floor {'unid nobuc ' if f.get('key_unid') else ''}uncursed ring of levitation")
    out += [f'item {d}' for d in f.get('distractors', [])]
    return '\n'.join(out + (['killed Medusa'] if S['killed'] else []) + [f'levelseed {levelseed}', S['level']]) + '\n'


def main():
    seg, mode, out = sys.argv[1], sys.argv[2], sys.argv[3]; S = SEGS[seg] | {'seg': seg}
    pre = 'wu' if UNID else 'w'
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta = {}
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        def add(name, f, ls):
            open(f'{out}/specs/{name}.spec', 'w').write(spec(f, S, ls))
            man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
            meta[name] = f
        if mode == 'train':
            n, first = int(sys.argv[4]), int(sys.argv[5]); rng = random.Random(first)
            for i in range(n): add(f'{pre}t_{seg}_{first + i}', draw_kit(rng, draw_map(rng), S), first + i)
        else:
            maps, kits, first = int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]); rng = random.Random(first)
            for m in range(maps):
                mp = draw_map(rng)
                for k in range(kits): add(f'{pre}v_{seg}_{first + m}_{k}', draw_kit(rng, mp, S) | {'map': first + m}, first + m)
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
