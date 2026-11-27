# track2.py N PROCS OUT.jsonl.gz [START [GLOB]]: one pass over the long 3.6 test games, or over the game bundles of GLOB (no dumplog given to the tracker), that keeps
# what every check needs: track.py's landmark snapshots and dump lists (check.py), luck_track.py's Luck observations and
# dump truth, the alignment / prayer / genocide observations with the dump's answers, and the per-game health signals.
import os, sys, json, glob, bz2, gzip, re, bisect, multiprocessing as mp
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
P = paths.DATA
from tracker.state import track, hero_from_xlog
from tracker import dumplog, reconcile, luck as L, piety as PI
import snap, games
KEEP = {('special', 'medusa'), ('special', 'castle'), ('special', 'valley'), ('end', None)}
GK = ('gameid', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns')
REL = re.compile(r'luckstone|gray stones?\b|\bstones? called|Heart of Ahriman|Amulet of Yendor|Orb of Fate|Tsurugi of Muramasa', re.I)
small = lambda d: {k: v for k, v in (d or {}).items() if len(json.dumps(v, default=str)) < 300}


def ids(snaps):
    def one(x):
        return [x.get('id_otyp'), x.get('id_src')] + ([[one(y) for y in x['in']]] if x.get('in') else [])
    return [[one(x) for x in s['inv']] for s in snaps]


def truth(txt):
    o = {}
    for ln in txt.split('\n'):
        ln = ln.strip()
        for k, rx in L._ENL:
            mm = rx.match(ln)
            if mm:
                o[k] = ((-1 if mm.group(2) else 1) * (10 if mm.group(1) == 'extremely ' else 5 if mm.group(1) else 1)
                        if k == 'band' else (1 if mm.group(1) == 'extra' else -1) if k == 'more' else 1)
    o.update(PI.lines([ln.strip() for ln in txt.split('\n')]))
    o['attrs'] = 'Final Attributes' in txt
    return o


def work(gd):
    g, fs, dump = games.load(gd); gid = g['gameid']
    try:
        txt = open(dump, errors='replace').read()
        dl = dumplog.parse(txt)
        bufs = [bz2.decompress(open(f, 'rb').read()) for f in fs]
        hero = hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}")
        tl = track(bufs if len(bufs) > 1 else bufs[0], version=g['version'], hero=hero, ll=True, dumplog=None, turns=g['turns'])
        game = {k: g[k] for k in GK}
        keep = lambda ss: [s for s in ss if (s['pt'], s['pv']) in KEEP]
        every = snap.snapshots(tl, game)
        b = keep(every)
        a = keep(snap.snapshots(tl, game, final=[]))
        rec = reconcile.reconcile(tl.tracker, tl, dl)
        c = keep(snap.snapshots(tl, game, final=[{'letter': l, 'text': t} for l, t in rec['true_names'].items()]))
        for s, ia, ic in zip(b, ids(a), ids(c)):
            s['ids_a'], s['ids_c'] = ia, ic
        sm = tl.summary
        # Luck: the carried luck items by turn, and each session's span
        rows, first, last, cur, key, ctx = [], {}, {}, None, [], []
        for r in tl.rows:
            if r.get('turn') is None:
                continue
            s = r.get('s') or 0
            first.setdefault(s, r['turn']); last[s] = r['turn']
            if r.get('stats'):
                st = r['stats']
                key.append((s, r.get('f') or 0))
                ctx.append({k: st.get(k) for k in ('dungeon', 'depth', 'hp', 'hpmax', 'conds', 'xl', 'loc', 'align', 'branch', 'hunger')})
            if 'inv' in r:
                sub = [{'t': it['t'], 'q': it.get('q')} for it in r['inv'] if REL.search(it.get('t') or '')]
                bag = [x for it in r['inv'] for x in (it.get('in') or ()) if REL.search(x)]
                if (sub, bag) != cur:
                    rows.append({'s': s, 'turn': r['turn'], 'inv': sub, 'bag': bag})
                    cur = (sub, bag)
        rows += [{'s': s, 'turn': t} for s, t in sorted(last.items())]
        rows.sort(key=lambda r: (r['s'], r['turn']))
        obs = sm.get('luck_obs') or []
        for o in obs:   # the status line when an attributes window, a prayer or a sacrifice was seen
            if o['k'] in ('enl', 'pray', 'sac'):
                i = bisect.bisect_right(key, (o['s'], o['f'])) - 1
                if i >= 0 and key[i][0] == o['s']:
                    o['ctx'] = ctx[i]
        return dict(gid=gid, asc=g['death'].startswith('ascended'), complete=rec['complete'], final_turn=rec['final_turn'], snaps=b,
                    final_identified=len(sm.get('final_identified') or ()), final_contents=sm.get('final_contents'),
                    dl_inv=dl.get('inventory'), dl_cont=dl.get('containers'), iface=tl.header.get('interface'),
                    version=g['version'], turns=g['turns'], align=g['align'], align0=g['align0'], role=g['role'], death=g['death'],
                    sessions=len(bufs), obs=obs, rows=rows, span=[[s, first[s], last[s]] for s in sorted(last)],
                    skipped=[[i, x['skipped']] for i, x in enumerate(tl.header.get('sessions') or ()) if 'skipped' in x],
                    truth=truth(txt), dl_geno=dl.get('genocided'), dl_extinct=dl.get('extinct'),
                    marks=[[s['pt'], s['pv'], s['turn'], s.get('s'), s.get('unrec'), s.get('ll'), s.get('luck'),
                            (s.get('stats') or {}).get('dungeon'), (s.get('stats') or {}).get('depth')] for s in every],
                    sess=[x if 'skipped' in x else {k: x.get(k) for k in ('interface', 'rows', 'cols', 'frames', 'messages', 'windows', 'panels')}
                          for x in (tl.header.get('sessions') or [dict(tl.header, messages=sm.get('messages'), windows=sm.get('windows'), panels=sm.get('panels'))])],
                    rows_n=sm.get('turns'), rec={k: small(rec.get(k)) for k in ('status', 'inventory', 'containers', 'props', 'conduct', 'identities')},
                    conduct=sm.get('conduct'))
    except Exception:
        import traceback
        return dict(gid=gid, err=traceback.format_exc()[-800:])


if __name__ == '__main__':
    n, procs, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    start = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    cand = []
    for gd in sorted(glob.glob(sys.argv[5] if len(sys.argv) > 5 else f'{P}/scratch/games/*')):
        if not os.path.exists(f'{gd}/game.json'):
            continue
        g, fs, f = games.load(gd)
        if not f or not fs:
            continue
        if g['version'].startswith('3.6') and g['turns'] >= 20000 and 'Contents of' in open(f, errors='replace').read():
            cand.append(gd)
    print('candidates:', len(cand), file=sys.stderr)
    with mp.Pool(procs) as pool, gzip.open(out, 'wt') as o:
        for r in pool.imap_unordered(work, cand[start:start + n], chunksize=1):
            o.write(json.dumps(r, default=str) + '\n'); o.flush()
