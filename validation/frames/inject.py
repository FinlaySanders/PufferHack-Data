# inject.py KEYLOG GT OUT [EVERY] [SEED]: a copy of KEYLOG with display-only commands inserted at command waits (GT K lines
# with misc 0,0,0 and no menu): 'i' (inventory menu) then ESC, or ':' (look here) then ESC, about once every EVERY
# command waits. Both take no game time (invent.c ddoinv, invent.c dolook), so the game continues as logged; the GT of
# the new log is still produced by replaying it.
import random, sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105/validation/frames')
from gtload import load

src, gtp, dst = sys.argv[1:4]
every = int(sys.argv[4]) if len(sys.argv) > 4 else 30
rng = random.Random(int(sys.argv[5]) if len(sys.argv) > 5 else 1)
gt = load(gtp)
lines = open(src).read().split('\n')
k0 = lines.index('K') + 1
k1 = next((i for i in range(k0, len(lines)) if lines[i].startswith('E')), len(lines))
keys = [int(x) for x in lines[k0:k1] if x.strip()]
out = []
n = 0
for i, key in enumerate(keys):
    st = gt.get(i - 1)
    # a command wait with the cursor on the map (not row 0: the extended-command prompt also reports misc 0,0,0)
    if st is not None and st['misc'] == (0, 0, 0) and not st['menu'] and 1 <= st['cur'][0] <= 21 and i > 300 \
            and rng.random() < 1.0 / every:
        out += [ord('i'), 27] if rng.random() < 0.8 else [ord(':'), 27]
        n += 1
    out.append(key)
with open(dst, 'w') as f:
    f.write('\n'.join(lines[:k0] + [str(x) for x in out] + lines[k1:]))
print(dst, 'inserted', n)
