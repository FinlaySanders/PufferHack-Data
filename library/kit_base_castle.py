# kit_base_castle.py OUT PER FIRST: the ladder's fixed Valkyrie baseline taken apart at three frontier Castle kits: weapon (+5
# blessed long sword at Expert, or +0 uncursed at Basic), attributes (St 18/** Dx 18 Co 18, or St 16 Dx 13 Co 14), telepathy
import itertools, json, os, sys
from kit_ladder_castle import BIN, spec
from astral_library import TRAIN_REST
none = {k: False for k in BIN} | {'who': 'val-hum-law-fem'}
KITS = {'lev ac-20 xl10': none | {'levitation': True, 'ac': -20, 'xl': 0},
        'lev ac-10 xl14': none | {'levitation': True, 'ac': -10, 'xl': 1},
        'lev+str ac-10 xl14': none | {'levitation': True, 'wand_striking': True, 'ac': -10, 'xl': 1}}


WEAPON = {'skill long sword expert': 'skill long sword basic', 'item wield blessed +5 long sword': 'item wield uncursed +0 long sword'}
ATTRS = {'attr St 18/**': 'attr St 16', 'attr Dx 18': 'attr Dx 13', 'attr Co 18': 'attr Co 14'}


def variant(text, weak_weapon, low_attrs, no_telepathy):
    lines = text.split('\n')
    if weak_weapon:
        lines = [WEAPON.get(l, l) for l in lines]
    if low_attrs:
        lines = [ATTRS.get(l, l) for l in lines]
    if no_telepathy:
        lines = [l for l in lines if l != 'intrinsic telepat']
    return '\n'.join(lines)


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, f in KITS.items():
            for ww, la, nt in itertools.product([0, 1], repeat=3):
                tag = label + (' +0 Basic sword' if ww else '') + (' low attrs' if la else '') + (' no telepathy' if nt else '')
                text = variant(spec(f), ww, la, nt)
                for _ in range(per):
                    name = f'vk_{i}'; i += 1
                    open(f'{out}/specs/{name}.spec', 'w').write(text)
                    man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                    meta[name] = f | {'config': tag}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
