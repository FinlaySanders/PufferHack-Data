import sys, os, numpy as np
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from nle import _pyconverter as C
from tracker.ttyrec import *
p = sys.argv[1]; trows = int(sys.argv[2]) if len(sys.argv) > 2 else 0
buf = read_bytes(p); rows, cols, _ = infer_size(buf)
mine = decode(buf, mode='all', planes=(True, True, False, False))
n = len(mine)
for tr, tc, label in ((24, 80, 'nle 24x80 term'), (rows, cols, 'nle full-size term')):
    conv = C.Converter(24, 80, 1, tr, tc)
    conv.load_ttyrec(p)
    ch = np.zeros((n, 24, 80), np.uint8); co = np.zeros((n, 24, 80), np.int8); cu = np.zeros((n, 2), np.int16)
    ts = np.zeros(n, np.int64); ac = np.zeros(n, np.uint8); sc = np.zeros(n, np.int32)
    rem = conv.convert(ch, co, cu, ts, ac, sc)
    k = n - rem
    m = ascii_chars(mine.chars[:k, :24, :80], mine.attrs[:k, :24, :80])
    # nle strips DEC to its own table; compare only rows' non-DEC cells
    nondec = (mine.attrs[:k, :24, :80] & ATTR_DEC) == 0
    eq = (m == ch[:k]) | ~nondec
    print(os.path.basename(p)[:28], label, 'frames', k, 'frame-exact(non-DEC cells) %.3f' % eq.reshape(k, -1).all(1).mean(), 'cell agreement %.4f' % eq.mean(), 'status rows 22-23 exact %.3f' % eq[:, 22:24].reshape(k, -1).all(1).mean())
