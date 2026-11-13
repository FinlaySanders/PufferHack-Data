# jsonl_selfcheck.py CORPUS_DIR: consistency of the state JSONL files against what the player sees, per wait kind:
# visible inventory letters == true letters, visible quantity == true quantity, status line HP/XL/AC/gold/depth == true
# values, frame/rec fields present and increasing. Mid-command waits (yn/getline/more/menu) are expected to lag.
import collections, glob, gzip, json, os, re, sys
from multiprocessing import Pool

QN = re.compile(r'^(\d+) ')


def one(path):
    c = collections.Counter()
    prev_rec = -1
    with gzip.open(path, 'rt') as f:
        f.readline()
        for line in f:
            s = json.loads(line)
            w = s['wait']
            c[w + ':states'] += 1
            if s['rec'] is None or s['frame'] is None:
                c['no_frame'] += 1
            elif s['rec'] < prev_rec:
                c['rec_decreasing'] += 1
            else:
                prev_rec = s['rec']
            inv = s['inv']
            lets = {o['let'] for o in inv}
            vis = {o['let'] for o in inv if o['text'] is not None} | {o['let'] for o in s.get('inv_vis_only', [])}
            if lets != vis:
                c[w + ':letter_set'] += 1
            for o in inv:
                if o['text'] is None:
                    continue
                m = QN.match(o['text'])
                q = int(m.group(1)) if m else 1
                if q != o['quan']:
                    c[w + ':quantity'] += 1
            h, bl = s['hero'], s['vis']['bl']
            hp = (h['form'] or {}).get('hp', h['hp']) if h['form'] else h['hp']
            for k, a, b in (('hp', bl['hitpoints'], hp), ('xl', bl['experience_level'], h['xl']),
                            ('ac', bl['armor_class'], h['ac']),
                            ('gold', bl['gold'], sum(o['quan'] for o in inv if o['class'] == 'coin')),
                            ('dlevel', bl['level_number'], h['dlevel'])):
                if a != b:
                    c[w + ':status_' + k] += 1
    return os.path.basename(path), c


if __name__ == '__main__':
    files = sorted(glob.glob(os.path.join(sys.argv[1], '*', '*.state.jsonl.gz')))
    tot = collections.Counter()
    worst = []
    with Pool(24) as p:
        for name, c in p.imap_unordered(one, files):
            tot.update(c)
            bad = sum(v for k, v in c.items() if k.startswith('cmd:') and not k.endswith(':states'))
            if bad:
                worst.append((bad, name))
    for k in sorted(tot):
        print(k, tot[k])
    print('games with command-prompt inconsistencies:', len(worst), sorted(worst, reverse=True)[:10])
