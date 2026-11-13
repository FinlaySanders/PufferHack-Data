#!/usr/bin/env python3
"""Right->wrong and wrong->right flips caused by the tracker's own changes (REVIEW_0's 'clean regressions' and their
opposite), per field, at consecutive command states of corpus games: python eval/flips.py DIR NAME -> one JSON line.
TRACKER_ROOT selects the tracker."""
import collections
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', ROOT)))
from tracker import doname as D, frames as F  # noqa: E402
from tracker.state import track  # noqa: E402


def main(d, name):
    states = []
    with gzip.open(os.path.join(d, name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s['wait'] == 'cmd' and not s.get('wiz'):
                states.append(s)
    g = F.process(os.path.join(d, name + '.nao.ttyrec.bz2'))
    frames = [s['frame'] for s in states]
    pos = [0]
    prev, prevk = {}, {}
    c = collections.Counter()

    def on_frame(f0, f1, tr):
        i = pos[0]
        while i < len(frames) and frames[i] < f0:
            i += 1
        while i < len(frames) and frames[i] <= f1:
            ti = {it['let']: it for it in states[i]['inv']}
            cur, curk = {}, {}
            for l in set(ti) | set(tr.inv):
                t, k = ti.get(l), tr.inv.get(l)
                st = {'present': (t is None) == (k is None)}
                if t is not None and k is not None:
                    st['quan'] = k.get('q') == t['quan']
                    st['text'] = k.get('t') == D.strip_article(t['text'])
                    st['worn'] = sorted(k.get('w') or []) == sorted(t.get('worn') or [])
                cur[l] = st
                curk[l] = (k.get('t'), k.get('q'), tuple(k.get('w') or ())) if k else None
                p = prev.get(l)
                if p is not None and curk[l] != prevk.get(l):
                    for fld, ok in st.items():
                        if fld in p and p[fld] != ok:
                            c['%s:%s' % (fld, 'repair' if ok else 'break')] += 1
            prev.clear()
            prev.update(cur)
            prevk.clear()
            prevk.update(curk)
            i += 1
        pos[0] = i
    track(g, on_frame=on_frame, wizard=os.path.basename(d.rstrip('/')) == 'late')
    print(json.dumps({'game': name, 'flips': dict(c)}))


main(sys.argv[1], sys.argv[2])
