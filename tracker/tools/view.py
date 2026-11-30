#!/usr/bin/env python3
"""Print the decoded frames of a recording: python tracker/tools/view.py FILE [frame ...] [--all] [--grep REGEX] [--ascii]"""
import argparse
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from ctrack.binding import ATTR_DEC, CP437, decode, read, size  # noqa: E402

DEC_TO_ASCII = {'`': '}', 'a': '#', 'f': '{', 'g': '#', 'j': '-', 'k': '-', 'l': '-', 'm': '-', 'n': '-', 'o': '-', 'p': '-',
                'q': '-', 'r': '-', 's': '-', 't': '|', 'u': '|', 'v': '-', 'w': '-', 'x': '|', 'y': '<', 'z': '>', '{': '_',
                '|': '#', '}': '#', '~': '.', '_': ' '}
DEC_TO_UNICODE = {'`': '◆', 'a': '▒', 'f': '°', 'g': '±', 'j': '┘', 'k': '┐', 'l': '┌', 'm': '└', 'n': '┼', 'o': '⎺', 'p': '⎻',
                  'q': '─', 'r': '⎼', 's': '⎽', 't': '├', 'u': '┤', 'v': '┴', 'w': '┬', 'x': '│', 'y': '≤', 'z': '≥', '{': 'π',
                  '|': '≠', '}': '£', '~': '·', '_': ' '}


def rows(chars, attrs, dec):
    return [''.join(dec.get(chr(b), chr(b)) if a & ATTR_DEC else CP437[b - 128] if b >= 128 else chr(b) for b, a in zip(r, ar))
            for r, ar in zip(chars, attrs)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('frames', nargs='*', type=int)
    ap.add_argument('--all', action='store_true', help='every record, not only settled frames')
    ap.add_argument('--grep', help='print frames whose text matches REGEX')
    ap.add_argument('--max', type=int, default=5)
    ap.add_argument('--ascii', action='store_true')
    ap.add_argument('--gap-ms', type=float, default=5.0)
    a = ap.parse_args()
    buf = read(a.path)
    r, c, utf8 = size(buf)
    fr = decode(buf, mode='all' if a.all else 'settled', gap_ms=a.gap_ms)
    print('# frames %d size %dx%d utf8 %s' % (len(fr), r, c, utf8))
    idx = list(a.frames)
    if a.grep:
        rx = re.compile(a.grep)
        for i in range(len(fr)):
            if rx.search('\n'.join(rows(fr.chars[i], fr.attrs[i], DEC_TO_ASCII))):
                idx.append(i)
                if len(idx) >= a.max:
                    break
    for i in idx:
        i = i if i >= 0 else len(fr) + i
        t = datetime.fromtimestamp(fr.t[i] / 1e6, timezone.utc)
        print('=== frame %d rec %d %s cursor %s' % (i, fr.rec[i], t.isoformat(), tuple(fr.cursor[i].tolist())))
        for k, line in enumerate(rows(fr.chars[i], fr.attrs[i], DEC_TO_ASCII if a.ascii else DEC_TO_UNICODE)):
            print('%2d|%s' % (k, line.rstrip()))


if __name__ == '__main__':
    sys.exit(main())
