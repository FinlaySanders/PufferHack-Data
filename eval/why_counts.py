#!/usr/bin/env python3
"""Counts of inventory changes by cause over the human games (placeholders and removals), for eval/FIXES.md:
python eval/why_counts.py OUT.json [--heldout]  (TRACKER_ROOT selects the tracker)"""
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', ROOT)))
sys.path.insert(0, os.path.join(ROOT, 'eval'))
from tracker import state as S  # noqa: E402
import human_eval as H  # noqa: E402

C = collections.Counter()
_ph, _rm = S.Tracker.placeholder, S.Tracker.remove


def ph(self, l, cls, why):
    C['placeholder:' + why.split(':')[0] + (':' + why.split(':')[1] if why.startswith('prompt-class') else '')] += 1
    return _ph(self, l, cls, why)


def rm(self, l, why, n=None):
    if l in self.inv:
        C['remove:' + why.split(':')[0]] += 1
    return _rm(self, l, why, n)


S.Tracker.placeholder, S.Tracker.remove = ph, rm


def main():
    out = {}
    games = H.heldout_games() if '--heldout' in sys.argv else H.human_games()
    for gm in games:
        C.clear()
        S.track(gm['ttyrec'], hero=gm['hero'], version=gm['version'])
        out[os.path.basename(gm['ttyrec'])] = dict(C)
    tot = collections.Counter()
    for v in out.values():
        tot.update(v)
    json.dump({'total': dict(tot), 'games': out}, open(sys.argv[1], 'w'), indent=1)
    print(json.dumps(dict(tot.most_common(25))))


if __name__ == '__main__':
    main()
