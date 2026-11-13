#!/usr/bin/env python3
# First divergence per letter between tracker and truth in one corpus game (command states only), with the
# messages in the frames before it.  python validation/state/first_diff.py DIR NAME [--field quan|text|letters] [--n 10]
import argparse, gzip, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tracker import doname as D, frames as F
from tracker.state import track


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('name')
    ap.add_argument('--field', default='quan')
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--ctx', type=int, default=6)
    a = ap.parse_args()
    states = []
    with gzip.open(os.path.join(a.dir, a.name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s['wait'] == 'cmd' and not s.get('wiz'):
                states.append(s)
    g = F.process(os.path.join(a.dir, a.name + '.nao.ttyrec.bz2'))
    frames = [s['frame'] for s in states]
    pos = [0]
    bad = {}
    out = []

    def on_frame(f0, f1, tr):
        i = pos[0]
        while i < len(frames) and frames[i] < f0:
            i += 1
        while i < len(frames) and frames[i] <= f1:
            s = states[i]
            ti = {it['let']: it for it in s['inv']}
            for l, t in ti.items():
                k = tr.inv.get(l)
                if a.field == 'quan':
                    wrong = k is None or k.get('q') != t['quan']
                elif a.field == 'text':
                    wrong = k is None or k.get('t') != D.strip_article(t['text'])
                else:
                    wrong = k is None
                if wrong and l not in bad:
                    bad[l] = 1
                    out.append((s['frame'], s['k'], s['turn'], l, t['text'], k and k.get('t'), k and k.get('why'), k and k.get('k')))
                elif not wrong:
                    bad.pop(l, None)
            if a.field == 'letters':
                for l in tr.inv:
                    if l not in ti and ('x' + l) not in bad:
                        bad['x' + l] = 1
                        out.append((s['frame'], s['k'], s['turn'], l, None, tr.inv[l].get('t'), tr.inv[l].get('why'), tr.inv[l].get('k')))
                for l in list(bad):
                    if l.startswith('x') and l[1:] in ti:
                        bad.pop(l)
            i += 1
        pos[0] = i
    track(g, on_frame=on_frame, wizard=os.path.basename(a.dir) == 'late')
    ms = g.messages
    fs = [m['f'] for m in ms]
    import bisect
    for x in out[:a.n]:
        print('F%d k=%d T%d %s true=%r trk=%r (%s,%s)' % x)
        j = bisect.bisect_right(fs, x[0])
        for m in ms[max(0, j - a.ctx):j]:
            print('      F%-6d %s' % (m['f'], m['text'][:150]))
    print(len(out), 'divergences')


if __name__ == '__main__':
    main()
