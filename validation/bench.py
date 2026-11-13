import sys, time, glob, os, numpy as np
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
tot = dict(cmb=0, mb=0, bz=0, size=0, emu=0, s2=0, s4=0, frames=0)
for p in sorted(glob.glob(R + '*.bz2')):
    cm = os.path.getsize(p) / 1e6
    t0 = time.perf_counter(); buf = read_bytes(p); t1 = time.perf_counter()
    rows, cols, _ = infer_size(buf); t2 = time.perf_counter()
    lib = ttyrec._lib() if False else None
    term = Terminal(rows, cols); off = np.zeros(1, np.int64); rec = np.zeros(1, np.int64)
    from tracker import ttyrec as T
    T._lib().vt_decode(term.v, buf, len(buf), T._ptr(off), T._ptr(rec), 2, 0, 0, *([None] * 8)); t3 = time.perf_counter()
    n2 = sum(len(f) for f in iter_frames(buf, rows=rows, cols=cols, planes=(True, True, False, False))); t4 = time.perf_counter()
    n4 = sum(len(f) for f in iter_frames(buf, rows=rows, cols=cols)); t5 = time.perf_counter()
    for k, v in (('cmb', cm), ('mb', len(buf) / 1e6), ('bz', t1 - t0), ('size', t2 - t1), ('emu', t3 - t2), ('s2', t4 - t3), ('s4', t5 - t4), ('frames', n2)): tot[k] += v
    print('%-34s %6.1fMB bz2 %.2fs size-pass %.2fs emulate %.2fs settled(2 planes) %.2fs settled(4 planes) %.2fs frames %d' % (os.path.basename(p)[:34], len(buf) / 1e6, t1 - t0, t2 - t1, t3 - t2, t4 - t3, t5 - t4, n2))
print('TOTAL compressed %.1fMB raw %.1fMB; bz2 %.1f MB/s; emulation-only %.0f MB/s; settled 2-plane decode incl. emulation %.0f MB/s, %.0f frames/s' % (tot['cmb'], tot['mb'], tot['mb'] / tot['bz'], tot['mb'] / tot['emu'], tot['mb'] / tot['s2'], tot['frames'] / tot['s2']))
