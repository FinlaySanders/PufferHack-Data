"""per tracker level on engine ground truth: true (dnum, dlevel), style, template -> jsonl (for thresholds)"""
import sys, os, glob, json, collections, multiprocessing as mp
from tracker import levels as L
from tracker.state import track
from eval.levels_gt import truth


def one(st_path):
    base = st_path[:-len('.state.jsonl.gz')]
    tt = truth(st_path)
    tl = track(base + '.nao.ttyrec.bz2')
    lv = collections.defaultdict(collections.Counter)
    for r in tl.rows:
        st = r.get('stats') or {}
        if r.get('turn') in tt and 'lv' in st:
            lv[st['lv']][tt[r['turn']]] += 1
    out = []
    for nd in tl.summary['levels']:
        t = lv[nd['id']].most_common(1)
        out.append({'game': os.path.basename(base), **nd, 'truth': t[0][0] if t else None})
    return out


if __name__ == '__main__':
    files = [f for d in sys.argv[2:] for f in sorted(glob.glob(os.path.join(d, '*.state.jsonl.gz')))]
    with open(sys.argv[1], 'w') as o, mp.Pool(16) as pool:
        for rows in pool.imap_unordered(one, files):
            for r in rows:
                o.write(json.dumps(r) + '\n')
