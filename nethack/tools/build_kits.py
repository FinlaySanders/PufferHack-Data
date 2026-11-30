#!/usr/bin/env python3
# Starting-inventory templates per role/race from the corpus turn-1 states (= u_init.c ini_inv) -> nethack/kits.json
import collections, glob, gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tracker import binding

SYM = {'weapon': ')', 'armor': '[', 'ring': '=', 'amulet': '"', 'tool': '(', 'food': '%', 'potion': '!', 'scroll': '?',
       'spellbook': '+', 'wand': '/', 'coin': '$', 'gem': '*', 'rock': '`', 'ball': '0', 'chain': '_', 'venom': '.'}


def main():
    seen = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'data/corpus'), '*/*.state.jsonl.gz'))):
        with gzip.open(f, 'rt') as fh:
            fh.readline()
            s = json.loads(fh.readline())
        h = s['hero']
        seen[(h['role'], h['race'])].append({it['let']: it for it in s['inv']})
    out = {}
    for (role, race), games in sorted(seen.items()):
        n = len(games)
        lets = sorted({l for g in games for l in g}, key=lambda x: '$abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'.index(x))
        tmpl = []
        for l in lets:
            if l == '$':
                continue
            its = [g[l] for g in games if l in g]
            cls = collections.Counter(SYM[i['class']] for i in its)
            c, k = cls.most_common(1)[0]
            if len(its) < n or k < n:
                # optional letter: random items that merged in some kits (u_init.c ini_inv), so the letter or its
                # class differs between games; kept when most kits have it (eval/FIXES.md item 5)
                if len(its) >= 0.5 * n and n >= 3:
                    tmpl.append({'l': l, 'c': c if k >= 0.8 * len(its) else None, 'n': n,
                                 'opt': round(len(its) / n, 3)})
                continue
            names = binding.doname([i['text'] for i in its])
            texts = collections.Counter(x['strip'] for x in names)
            bases = collections.Counter(x['singular'] for x in names)
            t, tk = texts.most_common(1)[0]
            b, bk = bases.most_common(1)[0]
            e = {'l': l, 'c': c, 'n': n}
            if bk == n:
                e['base'] = b
                e['text'] = t
                e['text_share'] = round(tk / n, 3)
                if len({i['quan'] for i in its}) > 1:
                    e['quan_var'] = True
            tmpl.append(e)
        out.setdefault(role, {})[race] = tmpl
    json.dump(out, open(os.path.join(ROOT, 'nethack/kits.json'), 'w'), indent=1)
    for role in out:
        for race in out[role]:
            print(role, race, [(e['l'], e.get('text')) for e in out[role][race]])


if __name__ == '__main__':
    main()
