#!/usr/bin/env python3
# build_timeouts.py GROUNDTRUTH_DIR -> nethack/timeouts.json: for each timed property, the engine's distribution of the time left
# on it at a moment it holds, read off the truth of the replays (groundtruth/corpus.py, every turn's 'prop N ... timeout=T').
# A start state's hero who is Blind or Confused, Stunned, Hallucinating, Deaf, Vomiting, Sick, Levitating, Fast or Invisible
# for a while gets a time left drawn from this (library.py status_lines): the game shows that the condition holds, never how
# long it has to run. Stored as the 100 percentiles of each property's sample.
import gzip, glob, json, os, sys, collections, statistics
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROPS = json.load(open(os.path.join(ROOT, 'nethack/objdata.json')))['props']


def main(gdir):
    vals = collections.defaultdict(list)
    for dd in sorted(glob.glob(gdir + '/g*')):
        for ln in gzip.open(dd + '/truth.txt.gz', 'rt', errors='replace'):
            if ln.startswith('prop ') and ln.rstrip().split('timeout=')[-1] not in ('0', ''):
                f = ln.split()
                vals[PROPS[int(f[1]) - 1]].append(int(f[-1][8:]))
    out = {k: [int(q) for q in statistics.quantiles(v, n=101, method='inclusive')] for k, v in vals.items() if len(v) >= 20}
    json.dump({'percentiles': out, 'samples': {k: len(v) for k, v in vals.items()}}, open(os.path.join(ROOT, 'nethack/timeouts.json'), 'w'), indent=0, sort_keys=True)
    print({k: (len(vals[k]), out[k][50]) for k in out})


if __name__ == '__main__':
    main(sys.argv[1])
