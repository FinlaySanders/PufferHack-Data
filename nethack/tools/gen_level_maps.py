"""Fixed special-level maps from NetHack 3.6 dat/*.des -> nethack/level_maps.json ({level: [[map row, ...], ...]}), for
tracker/src/levels.c template matching (through gen_tables.py). Usage: python nethack/tools/gen_level_maps.py DAT_DIR"""
import os, re, sys, json

FILES = ('sokoban', 'mines', 'castle', 'medusa', 'gehennom', 'tower', 'yendor', 'bigroom', 'knox')
out = {}
for fn in FILES:
    name = None
    lines = open(os.path.join(sys.argv[1], fn + '.des')).read().split('\n')
    i = 0
    while i < len(lines):
        m = re.match(r'\s*(?:MAZE|LEVEL)\s*:\s*"([^"]+)"', lines[i])
        if m:
            name = m.group(1)
        if lines[i].strip() == 'MAP':
            j = i + 1
            rows = []
            while lines[j].strip() != 'ENDMAP':
                rows.append(lines[j])
                j += 1
            out.setdefault(name, []).append(rows)
            i = j
        i += 1
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'level_maps.json'), 'w'), indent=0)
print({k: [len(m) for m in v] for k, v in out.items()})
