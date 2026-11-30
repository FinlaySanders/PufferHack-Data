"""Helpers for the fix regression tests (tests/test_fixes.py): tracker state at chosen frames of a recording, and the
engine ground truth at the same frames. python tests/fixlib.py GAME F [F ...] [--lets abc] prints the states."""
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ctrack.binding import process, states  # noqa: E402

REC = os.path.join(ROOT, 'tests/data/human/recordings/')
DUMP = os.path.join(ROOT, 'tests/data/human/dumplogs/')
SAMPLES = os.path.join(ROOT, 'tests/data/samples/')
CORPUS = os.path.join(ROOT, 'tests/data/corpus/')
FIXTURES = os.path.join(ROOT, 'fixtures/nao/')


_GAMES = {}


def game(path):
    """the frame layer's output for a recording (cached)"""
    if path not in _GAMES:
        _GAMES[path] = process(path)
    return _GAMES[path]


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
