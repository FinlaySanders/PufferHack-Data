"""Print decoded frames: python -m tracker.view FILE [frame ...] [--all] [--grep REGEX] [--ascii]"""
import argparse
import re
import sys
from datetime import datetime, timezone

from .ttyrec import decode, screen_text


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
    fr = decode(a.path, mode='all' if a.all else 'settled', gap_ms=a.gap_ms)
    print('# frames %d size %dx%d palette %s utf8 %s' % (len(fr), fr.meta['rows'], fr.meta['cols'],
                                                        fr.meta['palette'], fr.meta['utf8']))
    idx = list(a.frames)
    if a.grep:
        rx = re.compile(a.grep)
        for i in range(len(fr)):
            if rx.search('\n'.join(screen_text(fr.chars[i], fr.attrs[i], unicode=False))):
                idx.append(i)
                if len(idx) >= a.max:
                    break
    for i in idx:
        i = i if i >= 0 else len(fr) + i
        t = datetime.fromtimestamp(fr.t[i] / 1e6, timezone.utc)
        print('=== frame %d rec %d %s cursor %s' % (i, fr.rec[i], t.isoformat(), tuple(fr.cursor[i])))
        for r, line in enumerate(screen_text(fr.chars[i], fr.attrs[i], unicode=not a.ascii)):
            print('%2d|%s' % (r, line.rstrip()))


if __name__ == '__main__':
    sys.exit(main())
