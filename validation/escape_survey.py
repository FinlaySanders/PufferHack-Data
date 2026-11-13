import bz2, struct, sys, re, collections, datetime, glob, os
def frames(path):
    b = bz2.open(path).read()
    off = 0; n = len(b)
    while off + 12 <= n:
        s, us, l = struct.unpack_from('<iii', b, off); off += 12
        yield s, us, b[off:off+l]; off += l
for p in sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/recordings/*.bz2')):
    nf = 0; nb = 0; t0 = t1 = None
    esc = collections.Counter(); hi = collections.Counter(); ctrl = collections.Counter()
    for s, us, d in frames(p):
        nf += 1; nb += len(d)
        t = s + us/1e6
        if t0 is None: t0 = t
        t1 = t
        for m in re.finditer(rb'\x1b(\[[0-9;?]*[ -/]*[@-~]|[()][0-9A-Za-z]|[^\[()])', d):
            k = m.group(0)
            k2 = re.sub(rb'\d+', b'N', k) if k[1:2] == b'[' and not k.endswith(b'm') else k
            esc[k2] += 1
        for c in d:
            if c >= 0x80: hi[c] += 1
            elif c < 0x20 and c not in (0x1b,): ctrl[c] += 1
    print(os.path.basename(p), 'frames', nf, 'bytes', nb, datetime.datetime.utcfromtimestamp(t0), '->', datetime.datetime.utcfromtimestamp(t1), 'dur_h %.2f' % ((t1-t0)/3600))
    print('  esc top:', [(k.decode('latin1'), v) for k, v in esc.most_common(45)])
    print('  hibytes:', len(hi), sum(hi.values()), sorted(hi.items())[:20])
    print('  ctrl:', sorted(ctrl.items()))
