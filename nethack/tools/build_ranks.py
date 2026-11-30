#!/usr/bin/env python3
# build_ranks.py SRC: nethack/ranks.json, rank title -> [[role, lowest experience level]], from roles[] in the role.c of
# NetHack 3.6.6's src/ (male and female titles; the levels are xlev_to_rank's thresholds)
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
XL = [1, 3, 6, 10, 14, 18, 22, 26, 30]


def main():
    txt = open(os.path.join(sys.argv[1], 'role.c')).read()
    txt = txt[txt.index('const struct Role roles[]'):]
    txt = re.sub(r'#if 0.*?#endif', '', txt, flags=re.S)
    pair = r'\{\s*("[^"]*"|0),\s*("[^"]*"|0)\s*\}'
    heads = list(re.finditer(r'\{\s*\{\s*"([A-Za-z]+)",\s*(?:"[A-Za-z]+"|0)\s*\},(?=\s*\{\s*\{)', txt))
    out = {}
    for h, nxt in zip(heads, heads[1:] + [None]):
        ranks = re.findall(pair, txt[h.end():nxt.start() if nxt else len(txt)])[:len(XL)]
        for (m, f), xl in zip(ranks, XL):
            for t in (m, f):
                if t != '0':
                    out.setdefault(t.strip('"'), []).append([h.group(1), xl])
    json.dump(out, open(os.path.join(ROOT, 'nethack/ranks.json'), 'w'), indent=0)
    print(len(out), 'titles')


if __name__ == '__main__':
    main()
