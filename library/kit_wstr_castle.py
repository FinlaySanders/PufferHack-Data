# kit_wstr_castle.py OUT PER FIRST: three frontier Castle kits x long sword enchantment (+0 +2 +5, blessed) x skill (Basic,
# Expert) x Strength (16, 18, 18/50, 18/**; Dx 18 Co 18), PER level seeds each
import itertools, json, os, sys
from kit_ladder_castle import BIN, spec
from astral_library import TRAIN_REST
none = {k: False for k in BIN} | {'who': 'val-hum-law-fem'}
KITS = {'lev ac-10 xl14': none | {'levitation': True, 'ac': -10, 'xl': 1},
        'lev ac-20 xl10': none | {'levitation': True, 'ac': -20, 'xl': 0},
        'lev+str ac-10 xl14': none | {'levitation': True, 'wand_striking': True, 'ac': -10, 'xl': 1}}
ENCH, SKILL, ST = [0, 2, 5], ['basic', 'expert'], ['16', '18', '18/50', '18/**']


def variant(text, e, sk, st):
    sub = {'item wield blessed +5 long sword': f'item wield blessed +{e} long sword', 'skill long sword expert': f'skill long sword {sk}',
           'attr St 18/**': f'attr St {st}'}
    return '\n'.join(sub.get(l, l) for l in text.split('\n'))


def main():
    out, per, first = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(f'{out}/specs', exist_ok=True); os.makedirs(f'{out}/ckpt', exist_ok=True)
    meta, i = {}, first
    with open(f'{out}/build_manifest.tsv', 'w') as man:
        for label, f in KITS.items():
            for e, sk, st in itertools.product(ENCH, SKILL, ST):
                text = variant(spec(f), e, sk, st)
                for _ in range(per):
                    name = f'vk_{i}'; i += 1
                    open(f'{out}/specs/{name}.spec', 'w').write(text)
                    man.write(f"{name}\tname:Agent-{f['who']},{TRAIN_REST}\t{out}/specs/{name}.spec\n")
                    meta[name] = f | {'config': f'{label} | +{e} {sk} | St {st}', 'kit': label, 'ench': e, 'skill': sk, 'st': st}
    json.dump(meta, open(f'{out}/meta.json', 'w'))


if __name__ == '__main__':
    main()
