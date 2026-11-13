# ttycheck_trk.py NAO_V1 GT_TTY [GT_TTYC] [--size RxC]: the tracker's own decoder (tracker/ttyrec.py, settled frames,
# terminal size inferred as for human data unless --size) on a ttyrec_nao.py stream vs the engine's tty_chars (and
# tty_colors) at every key's input wait. GT_TTY frame i is the screen key i was typed at (frame 0: after nle_start);
# the decoder frame is the settled frame whose record index is NAO_V1.idx[i]-1. Prints one summary line (key=value).
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from tracker.ttyrec import decode, ascii_chars

a = sys.argv[1:]
rec, tty = a[0], a[1]
ttyc = a[2] if len(a) > 2 and not a[2].startswith('--') else None
size = None
if '--size' in a:
    r, c = a[a.index('--size') + 1].split('x')
    size = int(r), int(c)
idx = [int(x) for x in open(rec + '.idx').read().split() if not x.startswith('nrec=')]
eng = np.fromfile(tty, np.uint8).reshape(-1, 24, 80)
engc = np.fromfile(ttyc, np.uint8).reshape(-1, 24, 80).astype(np.int8) if ttyc else None
fr = decode(rec, rows=size[0] if size else None, cols=size[1] if size else None)
rows, cols = fr.meta['rows'], fr.meta['cols']
ch = ascii_chars(fr.chars, fr.attrs)[:, :24, :80]
col = fr.colors()[:, :24, :80] if engc is not None else None
pos = {int(r): j for j, r in enumerate(fr.rec)}
# waits: key i typed at GT_TTY frame i; the final state (after the last key) is the last decoder frame
waits = [(i, idx[i] - 1) for i in range(min(len(idx), len(eng))) if idx[i] > 0]
if len(eng) == len(idx) + 1:
    waits.append((len(idx), int(fr.rec[-1])))
nomatch = badc = badcol = 0
first = None
for i, r in waits:
    j = pos.get(r)
    if j is None:
        nomatch += 1
        continue
    if not np.array_equal(ch[j], eng[i]):
        badc += 1
        if first is None:
            first = (i, j)
    elif col is not None and not np.array_equal(col[j], engc[i]):
        badcol += 1
print('frames=%d size=%dx%d waits=%d unsettled=%d char_mismatch=%d color_mismatch=%d' %
      (len(fr), rows, cols, len(waits), nomatch, badc, badcol), 'first=%s' % (first,))
if first:
    i, j = first
    for r in range(24):
        if not np.array_equal(ch[j][r], eng[i][r]):
            print(' dec', bytes(ch[j][r]).decode('latin1'))
            print(' eng', bytes(eng[i][r]).decode('latin1'))
            break
