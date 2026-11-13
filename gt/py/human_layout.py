# human_layout.py TTYREC...: what a human ttyrec looks like on screen: addressed terminal size, interface (curses hides the
# cursor around updates, frames its windows), perm_invent (inventory headings right of column 82), DECgraphics, status rows
import bz2, collections, re, struct, sys
import numpy as np
from nle import _pyconverter as C
for p in sys.argv[1:]:
    d = bz2.open(p).read()
    i = mr = mc = 0
    hide = dec = 0
    while i + 12 <= len(d):
        s, us, l = struct.unpack('<III', d[i:i + 12]); b = d[i + 12:i + 12 + l]; i += 12 + l
        for m in re.finditer(rb'\x1b\[(\d+);(\d+)H', b):
            mr, mc = max(mr, int(m.group(1))), max(mc, int(m.group(2)))
        hide += b.count(b'\x1b[?25l'); dec += b.count(b'\x1b(0') + b.count(b'\x0e')
    R, W = 40, 150
    conv = C.Converter(R, W, 1, R, W); conv.load_ttyrec(p)
    B, n, sampled, perm, boxed = 1024, 0, 0, 0, 0
    rows = collections.Counter()
    while True:
        ch = np.zeros((B, R, W), np.uint8); co = np.zeros((B, R, W), np.int8); cu = np.zeros((B, 2), np.int16)
        ts = np.zeros(B, np.int64); ac = np.zeros(B, np.uint8); sc = np.zeros(B, np.int32)
        r = conv.convert(ch, co, cu, ts, ac, sc)
        k = B - r
        for j in range(0, k, 50):
            sampled += 1
            txt = [bytes(x).decode('latin1') for x in ch[j]]
            right = ''.join(t[82:] for t in txt)
            perm += any(h in right for h in ('Weapons', 'Armor', 'Comestibles', 'Coins'))
            boxed += txt[0].startswith('-----')
            for ri, t in enumerate(txt):
                if 'Dlvl:' in t:
                    rows[ri] += 1
        n += k
        if r > 0:
            break
    print('%s frames=%d maxrow=%d maxcol=%d iface=%s DEC=%d sampled=%d perm_invent=%d boxed=%d status_rows=%s' % (
        p.split('/')[-1], n, mr, mc, 'curses' if hide else 'tty', dec, sampled, perm, boxed, rows.most_common(3)))
