import sys, json, re, collections, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import ttyrec as T, screen, pairing
idx = json.load(open('data/samples/index.json'))
for e in idx:
    p = e['ttyrec']; x = e['xlog']
    buf = T.read_bytes(p)
    hi = collections.Counter(b for b in buf if b >= 0x80)
    esc = collections.Counter(re.sub(rb'\d+', b'N', m.group(0)) for m in re.finditer(rb'\x1b(\[[0-9;?]*[@-~]|[()][0-9A-Za-z]|[^\[()])', buf))
    fr = T.decode(buf)
    sts = [screen.status(fr.chars[i], fr.attrs[i]) for i in range(len(fr))]
    sts = [s for s in sts if s and 'turn' in s]
    cur = sum(screen.is_curses(fr.chars[i], fr.attrs[i]) for i in range(len(fr)))
    l1 = l2 = ''
    for i in range(len(fr) - 1, -1, -1):
        f = screen.find_status(fr.chars[i], fr.attrs[i])
        if f: l1, l2 = f[2].rstrip(), f[3].rstrip(); break
    hdr = pairing.ttyrec_header(buf)
    print('==', os.path.basename(p), x['version'], x['role'], 'turns', x['turns'], 'death', x['death'][:40], 'hdr game', hdr.get('game'))
    print('   size %dx%d palette %s utf8 %s records %d settled %d curses %d  T %s..%s' % (fr.meta['rows'], fr.meta['cols'], fr.meta['palette'], fr.meta['utf8'], fr.meta['records'], len(fr), cur, sts[0]['turn'] if sts else None, sts[-1]['turn'] if sts else None))
    print('   hibytes', len(hi), sorted(hi.items())[:12], ' esc', [k.decode('latin1') for k, _ in esc.most_common(14)])
    print('   status:', repr(l1)[:110]); print('          ', repr(l2)[:110])
