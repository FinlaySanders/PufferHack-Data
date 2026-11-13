# select_corpus.py OUT_LIST: the ground-truth corpus game list ("tier name keylog [plan]"), stratified from the census
# (data/reach/*.txt): early = trainer + masked-agent games, mid = champion games (longest, deepest, random), late = scen9.
# Agent key logs are copied to data/keys_human/NAME.keys with human display options (py/kl_options.py): the status
# lines on (the agents ran with NLE's !status_updates, which never draws them) and mention_walls off; neither changes
# the game (RNG identical, checked), mention_walls only drops "It's a wall." messages. data/keys_human/map.txt: origins.
import glob, os, random, re, subprocess
import sys

D = '/puffertank/experiments/nh-tracker-20261105/data'
rng = random.Random(20261105)


def census(name):
    rows = []
    for l in open('%s/reach/%s.txt' % (D, name)):
        if not l.startswith('REACH') or 'FAILED' in l:
            continue
        p = l.split()
        d = dict(kv.split('=') for kv in p[2:])
        rows.append((p[1], {k: int(v) for k, v in d.items()}))
    return rows


out = []
origin = []
os.makedirs(D + '/keys_human', exist_ok=True)


def take(tier, pre, rows, n, key=None, exclude=()):
    pool = [r for r in rows if r[0] not in exclude]
    if key:
        pool.sort(key=key, reverse=True)
        sel = pool[:n]
    else:
        sel = rng.sample(pool, min(n, len(pool)))
    for path, d in sel:
        name = '%s_%s' % (pre, os.path.basename(path).split('_')[0])
        dst = '%s/keys_human/%s.keys' % (D, name)
        subprocess.check_call([sys.executable, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kl_options.py'),
                               path, dst, 'status_updates,!mention_walls'])
        origin.append('%s %s\n' % (name, path))
        out.append((tier, name, dst, ''))
    return {p for p, _ in sel}


# early: trainer (young agent games) stratified by length, plus the masked agent
tr = census('keys_trainer_ok')
tr = [r for r in tr if r[1]['keys'] >= 20]
q = sorted(tr, key=lambda r: r[1]['turn'])
n = len(q)
take('early', 'tr', q[:n // 2], 20)
take('early', 'tr', q[n // 2:int(n * 0.9)], 20)
take('early', 'tr', q[int(n * 0.9):], 20)
take('early', 'bo', census('keys_both'), 40)
# mid: champion games, the longest, the deepest, and a random rest
ch = census('keys_champ')
used = take('mid', 'ch', ch, 35, key=lambda r: r[1]['turn'])
used |= take('mid', 'ch', ch, 35, key=lambda r: (r[1]['maxdepth'], r[1]['maxxl']), exclude=used)
take('mid', 'ch', ch, 30, exclude=used)
# late: scen9 key logs, random late-game kits (data/late_scen) and human kits from the NAO dumplogs (data/late_kit)
for kd in (D + '/late_scen/keys', D + '/late_kit/keys'):
    for k in sorted(glob.glob(kd + '/*.keys')):
        nm = os.path.basename(k)[:-5]
        out.append(('late', nm, k, k[:-5] + '.plan'))
open(D + '/keys_human/map.txt', 'w').writelines(origin)
with open(sys.argv[1], 'w') as f:
    for t, nm, k, p in out:
        f.write('%s %s %s %s\n' % (t, nm, k, p) if p else '%s %s %s\n' % (t, nm, k))
from collections import Counter
print(Counter(t for t, *_ in out), len(out))
