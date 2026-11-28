#!/usr/bin/env python3
# Message-window lines, status rows and perm_invent rows from NAO ttyrecs, decoded with the
# sibling decoder tracker/ttyrec.py (vt.c). Writes one JSON per ttyrec:
# {"ui": ..., "msgs": [new message lines in order], "s1": [...], "s2": [...], "inv": [...]}
import json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
so, src = os.path.join(ROOT, 'tracker', '_vt.so'), os.path.join(ROOT, 'tracker', 'vt.c')
if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
    sys.exit('tracker/_vt.so missing or stale; not rebuilding a sibling artifact')
from tracker.ttyrec import decode, screen_text


def split_rows(lines):
    if lines and len(lines[0].strip()) > 60 and set(lines[0].strip()) <= set('-+|'):
        msg = []
        for l in lines[1:]:
            s = l.strip()
            if s and set(s[:20]) <= set('-+|'):
                break
            msg.append(l[1:81].rstrip(' |'))
        inv = [l[82:].strip(' |') for l in lines if len(l) > 84]
        return 'curses', msg, inv
    return 'tty', [lines[0].rstrip()] if lines else [], []


def main():
    path, out = sys.argv[1], sys.argv[2]
    t0 = time.time()
    fr = decode(path)
    msgs, s1, s2, inv = [], set(), set(), set()
    prev = []
    kinds = {}
    for i in range(len(fr)):
        lines = screen_text(fr.chars[i], fr.attrs[i], unicode=False)
        kind, m, iv = split_rows(lines)
        kinds[kind] = kinds.get(kind, 0) + 1
        for x in m:
            x = x.strip()
            if x and x not in prev:
                msgs.append(x)
        prev = [x.strip() for x in m]
        for l in lines:
            ls = l.strip(' |')
            if re.search(r'St:\S+\s+Dx:', ls):
                s1.add(re.split(r'\s*\|\s*\|', ls)[0].strip())
            if re.search(r'HP:-?\d+\(\d+\)\s+Pw:', ls):
                s2.add(re.split(r'\s*\|\s*\|', ls)[0].strip())
        for x in iv:
            inv.add(x)
    ui = max(kinds, key=kinds.get) if kinds else None
    json.dump({'ui': ui, 'frames': len(fr), 'msgs': msgs, 's1': sorted(s1), 's2': sorted(s2),
               'inv': sorted(inv)}, open(out, 'w'))
    print(json.dumps({'file': os.path.basename(path), 'ui': ui, 'frames': len(fr), 'msgs': len(msgs),
                      'sec': round(time.time() - t0, 2)}))


if __name__ == '__main__':
    main()
