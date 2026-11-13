import sys, re, collections, glob, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
def shape(s):
    s = re.sub(r'\d+', '9', s)
    s = re.sub(r'^\[?\w+ the [\w -]+?\s*\]?', '[NAME the RANK]', s)
    return re.sub(r' +', lambda m: ' ' if len(m.group(0)) == 1 else '  ', s.strip())
for p in sorted(glob.glob(R + '*.bz2')):
    fr = decode(p, planes=(True, True, False, False))
    shapes1, shapes2 = collections.Counter(), collections.Counter(); conds = collections.Counter(); layout = collections.Counter()
    for i in range(len(fr)):
        ch, at = fr.chars[i], fr.attrs[i]
        curses = ch[0, 0] == ord('l') and at[0, 0] & ATTR_DEC
        layout['curses' if curses else 'tty'] += 1
        rows = [row_text(ch, at, r) for r in range(ch.shape[0])]
        # find status lines: line containing 'Dlvl:' or a dungeon name with HP:
        for r, s in enumerate(rows):
            m = re.search(r'(Dlvl:\d+|Home \d+|Fort Ludios|Astral Plane|Plane of \w+|End Game|Sokoban|Gnomish Mines).*HP:', s)
            if m and 'St:' in rows[r - 1]:
                l1 = rows[r - 1]; l2 = s
                if curses:
                    l1 = l1[1:81]; l2 = l2[1:81]
                shapes1[shape(re.sub(r'.*?(\[?\w+ the )', r'\1', l1))] += 1
                shapes2[shape(l2)] += 1
                tail = re.sub(r'.*T:\d+', '', l2).strip()
                for c in tail.split(): conds[c] += 1
                break
    print('=====', os.path.basename(p), dict(layout), 'frames', len(fr))
    print('  line1 shapes:', shapes1.most_common(4))
    print('  line2 shapes:', [s for s, _ in shapes2.most_common(6)])
    print('  conditions:', conds.most_common(30))
