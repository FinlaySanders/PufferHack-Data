import sys, re, collections
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
p = '/puffertank/experiments/nld-nao-route-20261006/recordings/ValkGDQ-2021-01-15.00:56:59.ttyrec.bz2'
fr = decode(p, planes=(True, True, False, False))
hid = [i for i in range(len(fr)) if fr.cursor[i, 2] == 0]
c = collections.Counter()
for i in hid[::5]:
    ch, at = fr.chars[i], fr.attrs[i]
    # popup: DEC 'l' corner inside the map window area (rows 8..30, cols 1..80) with a 'q' run
    t = '\n'.join(screen_text(ch, at, unicode=False))
    pop = any((at[r, c0] & ATTR_DEC) and ch[r, c0] == ord('l') and (at[r, c0+1] & ATTR_DEC) and ch[r, c0+1] == ord('q') and (at[r+1, c0] & ATTR_DEC) and ch[r+1, c0] == ord('x') and not (ch[r+1, c0+1] in (ord('~'), ord('a')) and at[r+1, c0+1] & ATTR_DEC) for r in range(1, 30) for c0 in range(1, 79))
    k = 'popup/menu' if pop or '(Page' in t or 'Pick up what' in t or 'Things that are here' in t else ('prompt' if re.search(r'\[[^\]]*\] ?$|\? *$', t.split('\n')[6] if len(t.split('\n')) > 6 else '') else 'other')
    c[k] += 1
print('hidden-cursor settled frames', len(hid), 'of', len(fr), 'sampled', dict(c))
shown = 0
for i in hid[::5]:
    ch, at = fr.chars[i], fr.attrs[i]
    t = screen_text(ch, at, unicode=False)
    pop = any((at[r, c0] & ATTR_DEC) and ch[r, c0] == ord('l') and (at[r, c0+1] & ATTR_DEC) and ch[r, c0+1] == ord('q') and (at[r+1, c0] & ATTR_DEC) and ch[r+1, c0] == ord('x') and not (ch[r+1, c0+1] in (ord('~'), ord('a')) and at[r+1, c0+1] & ATTR_DEC) for r in range(1, 30) for c0 in range(1, 79))
    if pop or '(Page' in '\n'.join(t): continue
    j = i + 1
    gap = (fr.t[j] - fr.t[i]) / 1000 if j < len(fr) else -1
    print('frame', i, 'cursor', tuple(fr.cursor[i]), 'gap to next settled %.0f ms' % gap, '| msg:', [s[1:81].rstrip() for s in t[1:7] if s[1:81].strip()][-2:])
    shown += 1
    if shown >= 8: break
