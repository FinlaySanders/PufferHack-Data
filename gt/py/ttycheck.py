# ttycheck.py TTYREC GT_TTY: converter (NLD path, ttyrec v3) frames vs the engine's tty_chars after every key
import sys, numpy as np
from nle import _pyconverter as C
rec, tty = sys.argv[1], sys.argv[2]
eng = np.fromfile(tty, np.uint8).reshape(-1, 24, 80)
conv = C.Converter(24, 80, 3, 24, 80)
conv.load_ttyrec(rec)
B = 4096
frames, acts = [], []
while True:
    ch = np.zeros((B, 24, 80), np.uint8); co = np.zeros((B, 24, 80), np.int8); cu = np.zeros((B, 2), np.int16)
    ts = np.zeros(B, np.int64); ac = np.zeros(B, np.uint8); sc = np.zeros(B, np.int32)
    r = conv.convert(ch, co, cu, ts, ac, sc)
    n = B - r
    frames.append(ch[:n]); acts.append(ac[:n])
    if r > 0:
        break
fr = np.concatenate(frames); ac = np.concatenate(acts)
m = min(len(fr), len(eng))
bad = [j for j in range(m) if not np.array_equal(fr[j], eng[j])]
print('converter frames', len(fr), 'engine frames', len(eng), 'compared', m, 'mismatch', len(bad), 'first', bad[:5])
if bad:
    j = bad[0]
    for a, b in zip(fr[j], eng[j]):
        if not np.array_equal(a, b):
            print('conv', bytes(a).decode('latin1')); print('eng ', bytes(b).decode('latin1'))
