#!/usr/bin/env python3
"""Key logs for the post-fix evaluation sets (eval/FIXES.md):
    evalsets.py select OUT_LIST            held-out games: unused champion (deep natural play first), trainer, masked
    evalsets.py paged KEYLOG GT OUT EVERY SEED [PLAN]   'i' paged to the end ('>' x3, ESC) at ~1/EVERY command waits
    evalsets.py disclose KEYLOG OUT        end-of-game disclosure prompted (default y), spaces appended to answer/page it
    evalsets.py longname KEYLOG OUT        a 14-letter player name: status line 1 reaches column 80 on 24x80
"""
import os
import random
import re
import subprocess
import sys

T = '/puffertank/experiments/nh-tracker-20261105'
D = T + '/data'
PY = [sys.executable, '-I']
KLO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kl_options.py')


def census(name):
    rows = []
    for l in open('%s/reach/%s.txt' % (D, name)):
        if not l.startswith('REACH') or 'FAILED' in l:
            continue
        p = l.split()
        d = dict(kv.split('=') for kv in p[2:])
        rows.append((p[1], {k: int(v) for k, v in d.items()}))
    return rows


def select(out_list):
    rng = random.Random(20261109)
    used = {l.split()[1] for l in open(D + '/keys_human/map.txt')}
    kd = D + '/keys_heldout'
    os.makedirs(kd, exist_ok=True)
    out, origin = [], []

    def take(tier, pre, pool, n):
        pool = [r for r in pool if r[0] not in used]
        sel = rng.sample(pool, min(n, len(pool)))
        for path, d in sel:
            used.add(path)
            name = '%s_%s' % (pre, os.path.basename(path).split('_')[0])
            dst = '%s/%s.keys' % (kd, name)
            subprocess.check_call(PY + [KLO, path, dst, 'status_updates,!mention_walls'])
            origin.append('%s %s turn=%d maxdepth=%d\n' % (name, path, d['turn'], d['maxdepth']))
            out.append((tier, name, dst))

    ch = census('keys_champ')
    take('mid', 'hc', [r for r in ch if r[1]['maxdepth'] >= 6 and r[1]['turn'] >= 5000], 60)
    take('mid', 'hc', ch, 40)
    tr = [r for r in census('keys_trainer_ok') if r[1]['keys'] >= 20]
    q = sorted(tr, key=lambda r: r[1]['turn'])
    n = len(q)
    take('early', 'ht', q[n // 2:int(n * 0.9)], 15)
    take('early', 'ht', q[int(n * 0.9):], 15)
    take('early', 'hb', census('keys_both'), 20)
    open(kd + '/map.txt', 'w').writelines(origin)
    with open(out_list, 'w') as f:
        for t, nm, k in out:
            f.write('%s %s %s\n' % (t, nm, k))
    print(len(out), 'games')


def _keys(path):
    lines = open(path).read().split('\n')
    k0 = lines.index('K') + 1
    k1 = next((i for i in range(k0, len(lines)) if lines[i].startswith('E')), len(lines))
    return lines, k0, k1, [int(x) for x in lines[k0:k1] if x.strip()]


def paged(src, gtp, dst, every, seed, planp=None):
    sys.path.insert(0, T + '/validation/frames')
    from gtload import load
    rng = random.Random(seed)
    gt = load(gtp)
    lines, k0, k1, keys = _keys(src)
    plan = None
    if planp:
        plan = {int(x[0]): (x[1], x[2]) for x in (ln.split() for ln in open(planp) if ln.strip())}
    out, outplan, n = [], [], 0
    # '>' on the last page does nothing (wintty.c:2088-2095); an empty inventory prints a message instead (invent.c display_pickinv)
    ins = [ord('i'), ord('>'), ord('>'), ord('>'), 27]
    for i, key in enumerate(keys):
        st = gt.get(i - 1)
        prev = keys[i - 1] if i else 0
        ok = st is not None and st['misc'] == (0, 0, 0) and not st['menu'] and 1 <= st['cur'][0] <= 21 and i > 20 \
            and not (48 <= prev <= 57 or prev == ord('n')) and not (48 <= key <= 57) and 'Count:' not in st.get('msg', '') and bool(st['inv'])
        if ok and rng.random() < 1.0 / every:
            out += ins
            outplan += [('inject_i', '0')] * len(ins)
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


def disclose(src, dst):
    tmp = dst + '.tmp'
    subprocess.check_call(PY + [KLO, src, tmp, 'disclose:yi ya yv yg yc yo'])
    lines, k0, k1, keys = _keys(tmp)
    os.unlink(tmp)
    with open(dst, 'w') as f:
        f.write('\n'.join(lines[:k0] + [str(x) for x in keys + [32] * 80] + lines[k1:]))


def longname(src, dst):
    subprocess.check_call(PY + [KLO, src, dst, 'name:Throckmortonia'])


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'select':
        select(sys.argv[2])
    elif cmd == 'paged':
        a = sys.argv[2:]
        paged(a[0], a[1], a[2], int(a[3]), int(a[4]), a[5] if len(a) > 5 else None)
    elif cmd == 'disclose':
        disclose(sys.argv[2], sys.argv[3])
    elif cmd == 'longname':
        longname(sys.argv[2], sys.argv[3])
