#!/usr/bin/env python3
# Match message lines against tracker/catalog.json; used for corpus coverage checks.
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Catalog:
    def __init__(self, path=os.path.join(ROOT, 'tracker', 'catalog.json'), scopes=('message', 'prompt')):
        self.cat = json.load(open(path))
        self.entries = [(e, re.compile(e['regex'])) for e in self.cat['entries']
                        if e.get('scope', 'message') in scopes]
        self.multi = {e['id'] for e, _ in self.entries if '  ' in e['fmt'] or '  ' in e['regex']}

    def match(self, msg):
        out = []
        for e, rx in self.entries:
            m = rx.match(msg)
            if m:
                out.append((e['id'], {k: v for k, v in m.groupdict().items() if v is not None}))
        return out


def split_topline(line):
    # tty packs several messages on one line separated by two spaces
    line = re.sub(r'\s*--More--\s*$', '', line.rstrip())
    parts = re.split(r'(?<=[.!?"\]])  (?=\S)', line)
    return [p for p in parts if p]


def segment(cat, line):
    # tty packs messages with two spaces; take the shortest run of pieces that matches,
    # so a message containing '  ' internally ("You can't.  It is cursed.") still matches
    parts = split_topline(line)
    res, i = [], 0
    while i < len(parts):
        best = None
        for j in range(i + 1, min(len(parts), i + 4) + 1):
            cand = '  '.join(parts[i:j])
            hit = cat.match(cand)
            if hit and j > i + 1:
                hit = [h for h in hit if h[0] in cat.multi]
            if hit:
                best = (j, cand, hit)
                break
        if best:
            res.append((best[1], best[2]))
            i = best[0]
        else:
            res.append((parts[i], []))
            i += 1
    return res


if __name__ == '__main__':
    c = Catalog()
    for line in sys.stdin:
        for msg, hit in segment(c, line.rstrip('\n')):
            print(f"{msg!r} -> {[h[0] for h in hit]}")
