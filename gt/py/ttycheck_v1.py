# ttycheck_v1.py V1_TTYREC GT_TTY: the NLD converter in v1 mode (as for NAO data) vs the engine's tty_chars, at each key's
# input wait (frame idx-1 from V1_TTYREC.idx); a mismatch prints the first differing rows
import sys, numpy as np
from nle import _pyconverter as C
rec, tty = sys.argv[1], sys.argv[2]
idx = [int(x) for x in open(rec + '.idx').read().split()]
eng = np.fromfile(tty, np.uint8).reshape(-1, 24, 80)
conv = C.Converter(24, 80, 1, 24, 80)
conv.load_ttyrec(rec)
B, frames = 8192, []
while True:
    ch = np.zeros((B, 24, 80), np.uint8); co = np.zeros((B, 24, 80), np.int8); cu = np.zeros((B, 2), np.int16)
    ts = np.zeros(B, np.int64); ac = np.zeros(B, np.uint8); sc = np.zeros(B, np.int32)
    r = conv.convert(ch, co, cu, ts, ac, sc)
    frames.append(ch[:B - r].copy())
    if r > 0:
        break
fr = np.concatenate(frames)
bad = []
for k, n in enumerate(idx):
    if k < len(eng) and n > 0 and not np.array_equal(fr[n - 1], eng[k]):
        bad.append(k)
print('v1 frames', len(fr), 'keys', len(idx), 'mismatch at input waits', len(bad), 'first', bad[:5])
if bad:
    k = bad[0]
    for a, b in zip(fr[idx[k] - 1], eng[k]):
        if not np.array_equal(a, b):
            print('conv', bytes(a).decode('latin1')); print('eng ', bytes(b).decode('latin1'))
            break
