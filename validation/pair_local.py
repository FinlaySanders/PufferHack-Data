import sys, glob, os, json, datetime as dt
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import ttyrec as T, pairing, dumplog, screen
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
D = '/puffertank/experiments/nld-nao-route-20261006/dumplogs/'
X = '/puffertank/experiments/nh-tracker-20261105/data/xlog/xlogfile.nh363+'
paths = sorted(glob.glob(R + '*.bz2'))
players = {pairing.parse_ttyrec_name(p)[0] for p in paths}
games = pairing.load_xlog(X, players)
asg = pairing.assign(paths, games)
rows = []
utc = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
for p in paths:
    g = asg[p]; buf = T.read_bytes(p)
    hdr = pairing.ttyrec_header(buf)
    fr = T.decode(buf, planes=(True, True, True, False))
    turns = []; dl = []; iface = {'tty': 0, 'curses': 0}; final = {}
    for i in range(len(fr)):
        iface['curses' if screen.is_curses(fr.chars[i], fr.attrs[i]) else 'tty'] += 1
        st = screen.status(fr.chars[i], fr.attrs[i])
        if st and 'turn' in st:
            turns.append(st['turn'])
            if st.get('depth_label') is not None: dl.append(st['depth_label'])
            final = st
    txt = '\n'.join('\n'.join(fr.text(i)) for i in range(max(0, len(fr) - 60), len(fr)))
    dpath = D + pairing.dumplog_name(g) if g else None
    dd = dumplog.load(dpath) if dpath and os.path.exists(dpath) else None
    t_last = float(fr.t[-1]) / 1e6
    r = dict(ttyrec=os.path.basename(p), header=hdr, records=fr.meta['records'], settled_frames=len(fr),
             size='%dx%d' % (fr.meta['rows'], fr.meta['cols']), palette=fr.meta['palette'],
             interface='curses' if iface['curses'] > iface['tty'] else 'tty',
             first_record=utc(fr.t[0] / 1e6), last_record=utc(t_last),
             game=None if not g else dict(start=utc(g['starttime']), end=utc(g['endtime']), version=g['version'], role=g['role'], race=g['race'], gender=g['gender'], align=g['align'], turns=g['turns'], points=g['points'], death=g['death'], realtime=g['realtime'], maxlvl=g['maxlvl'], flags=g['flags'], conduct=g['conduct'], achieve=g['achieve']),
             dumplog=os.path.basename(dpath) if dd else None,
             turn_first=turns[0] if turns else None, turn_last=max(turns) if turns else None, max_dlvl_label=max(dl) if dl else None,
             complete=bool(g and abs(float(t_last) - g['endtime']) < 120),
             end_screens=[s for s in ('possessions identified', 'Do you want to see your attributes', 'Goodbye', 'Farvel', 'Fare thee well', 'You die', 'DYWYPI') if s in txt],
             final_status=final, dumplog_moves=dd.get('moves') if dd else None, dumplog_status=dd.get('status') if dd else None)
    rows.append(r)
    print(json.dumps({k: r[k] for k in ('ttyrec', 'size', 'interface', 'palette', 'records', 'settled_frames', 'first_record', 'last_record', 'turn_first', 'turn_last', 'complete', 'dumplog', 'end_screens')}))
    print('   game', r['game'])
json.dump(rows, open('/puffertank/experiments/nh-tracker-20261105/data/local_pairs.json', 'w'), indent=1)
