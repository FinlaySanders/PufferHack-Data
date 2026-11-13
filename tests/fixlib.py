"""Helpers for the fix regression tests (tests/test_fixes.py): tracker state at chosen frames of a recording, and the
engine ground truth at the same frames. python tests/fixlib.py GAME F [F ...] [--lets abc] prints the states."""
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tracker import frames as F  # noqa: E402
from tracker.state import track  # noqa: E402

REC = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
DUMP = '/puffertank/experiments/nld-nao-route-20261006/dumplogs/'
SAMPLES = os.path.join(ROOT, 'data/samples/')
CORPUS = os.path.join(ROOT, 'data/corpus/')
_GAMES = {}


def game(path):
    if path not in _GAMES:
        _GAMES[path] = F.process(path)
    return _GAMES[path]


def states(path, frames, **kw):
    """{frame: snapshot} of the tracker after every event of that frame; the snapshot keeps inv (letter -> (text,
    quan, worn, k, u)), props, conduct, disco, sel and pending count; also returns the Timeline"""
    want = sorted(set(frames))
    out = {}

    def on_frame(f0, f1, tr):
        for f in want:
            if f0 <= f <= f1 and f not in out:
                out[f] = {'inv': {l: (it.get('t'), it.get('q'), tuple(it.get('w') or ()), it.get('k'), it.get('u'))
                                  for l, it in tr.inv.items()},
                          'props': {p: list(v) for p, v in tr.props.rows_dict().items()},
                          'timed': dict(tr.props.timed), 'conduct': dict(tr.conduct), 'disco': dict(tr.disco),
                          'stats': dict(tr.stats), 'pending': len(tr.pending)}
    tl = track(game(path), on_frame=on_frame, **kw)
    return out, tl


def truth_at(name, tier, frames):
    """corpus ground truth: {frame: last state record with frame <= f}"""
    want = sorted(set(frames))
    out = {}
    last = None
    with gzip.open(os.path.join(CORPUS, tier, name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            fr = s['frame'] if s['frame'] is not None else -1
            for w in want:
                if w not in out and fr > w and last is not None:
                    out[w] = last
            last = s
    for w in want:
        out.setdefault(w, last)
    return out


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('frames', nargs='+', type=int)
    ap.add_argument('--lets')
    ap.add_argument('--wizard', action='store_true')
    a = ap.parse_args()
    st, tl = states(a.path, a.frames, wizard=a.wizard)
    for f in a.frames:
        s = st.get(f)
        print('F%d' % f, 'pending', s and s['pending'])
        for l, v in sorted((s or {}).get('inv', {}).items()):
            if not a.lets or l in a.lets:
                print('  ', l, v)
