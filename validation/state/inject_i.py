#!/usr/bin/env python3
# inject_i.py KEYLOG GT OUT [EVERY] [SEED]: copy of KEYLOG with 'i' + ESC (the inventory listing, no game time,
# invent.c ddoinv) inserted at command waits about once every EVERY waits, as a human tty player checks inventory.
# Skips waits inside a count prefix (digits / 'n') so the logged game is unchanged (checked by comparing turn/keys).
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
plan = None
if len(sys.argv) > 6:
    plan = [ln.split() for ln in open(sys.argv[6]) if ln.strip()]
    plan = {int(x[0]): (x[1], x[2]) for x in plan}
out = []
outplan = []
n = 0
for i, key in enumerate(keys):
    st = gt.get(i - 1)
    prev = keys[i - 1] if i else 0
    ok = st is not None and st['misc'] == (0, 0, 0) and not st['menu'] and 1 <= st['cur'][0] <= 21 and i > 20 \
        and not (48 <= prev <= 57 or prev == ord('n')) and not (48 <= key <= 57) and 'Count:' not in st.get('msg', '')
    if ok and rng.random() < 1.0 / every:
        out += [ord('i'), 27]
        outplan += [('inject_i', '0'), ('inject_i', '0')]
        n += 1
    out.append(key)
    outplan.append(plan.get(i, ('none', '0')) if plan is not None else None)
with open(dst, 'w') as f:
    f.write('\n'.join(lines[:k0] + [str(x) for x in out] + lines[k1:]))
if plan is not None:
    with open(dst.replace('.keys', '.plan'), 'w') as f:
        for j, (pl, wz) in enumerate(outplan):
            f.write('%d %s %s\n' % (j, pl, wz))
print(dst, 'inserted', n)
