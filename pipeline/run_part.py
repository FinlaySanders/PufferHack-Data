# run_part.py ZIP [ZIP2] [--only-players F] [--skip-players F] [--tag T] [--limit N] [--timelines K]: track the NLD games
# of the players in ZIP (members of a player may also come from ZIP2, for players split across two parts) and write
# snapshots (out/snap/RUN/w*.jsonl.gz) and one quality record per game (out/quality/RUN.jsonl.gz). RUN = part name + tag.
# Resumable: a run with out/done/RUN is skipped. Games NLD purges (<= 10 turns quit/escaped, or <= 0 turns) are skipped as
# NLD does. Sampling: every 3.6 game; 3.4.3 games whose gameid hash is below --frac343 (weight 1/frac on their records).
import os, sys, json, gzip, time, zipfile, sqlite3, argparse, subprocess, traceback, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import assemble, snap, trajectory
import paths
TRACKER = paths.TRACKER
from tracker.state import hero_from_xlog
if os.environ.get('PH_TRACKER') == 'py':  # the reference tracker; the default is its C port (ctrack/)
    from tracker.state import track
else:
    from ctrack.ctk import track
import bz2, signal

MAX_BYTES = 2 << 30   # decompressed ttyrec bytes per game: bigger games are skipped (recorded, re-run later if needed)
MAX_SEC = 1200        # per-game wall clock in a worker


class GameTimeout(Exception):
    pass


TRAJ = None  # a directory: work() also writes each game's trajectory there (trajectory.py), GAMEID.jsonl.gz


def _alarm(signum, frame):
    raise GameTimeout(f'game over {MAX_SEC} s')

P = assemble.P
GCOLS = ('gameid', 'version', 'role', 'race', 'gender0', 'align0', 'death', 'turns', 'maxlvl', 'deathlev', 'deathdnum',
         'achieve', 'conduct', 'points', 'starttime', 'endtime', 'xlog')


def _decode(raw):
    if raw[:3] == b'BZh':
        d = bz2.BZ2Decompressor(); out = [d.decompress(raw)]
        while d.eof and d.unused_data:
            rest = d.unused_data; d = bz2.BZ2Decompressor(); out.append(d.decompress(rest))
        return b''.join(out)
    return raw


def tracker_version():
    v = subprocess.run(['git', '-C', TRACKER, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', '-C', TRACKER, 'status', '--porcelain', '--untracked-files=no'], capture_output=True, text=True).stdout.strip()
    return v + ('-dirty' if dirty else '')


def sample_weight(g, frac343):
    """1 for 3.6 games; 1/frac343 for 3.4.3 games in the deterministic sample; None when not sampled"""
    if not g['version'].startswith('3.4'):
        return 1.0
    h = (g['gameid'] * 2654435761) % 4294967296 / 4294967296.0
    return 1.0 / frac343 if h < frac343 else None


_zips = {}


def work(args):
    """one game: (game dict, [(zip, member), ...], keep timeline) -> (snapshots, quality, timeline)"""
    game, members, keep = args
    q = {'gameid': game['gameid'], 'sessions': len(members), 'version': game['version'], 'turns_xlog': game['turns'],
         'w': game['w']}
    t0 = time.time()
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(MAX_SEC)
    try:
        bufs = []
        for zp, m in members:
            if zp is None:  # a local ttyrec file (rerun_norow.py)
                bufs.append(_decode(open(m, 'rb').read()))
                continue
            z = _zips.get(zp)
            if z is None:
                z = _zips[zp] = zipfile.ZipFile(zp)
            bufs.append(_decode(z.read(m)))
        q['bytes'] = sum(len(b) for b in bufs)
        if q['bytes'] > MAX_BYTES:
            raise GameTimeout(f"skipped: {q['bytes']} decompressed bytes")
        hero = hero_from_xlog(f"{game['role']},{game['race']},{game['gender0']},{game['align0']}")
        dl = game.get('dump') or f"{P}/data/dumplogs/{game['gameid']}.txt"
        dl = dl if os.path.exists(dl) else None
        tl = track(bufs if len(bufs) > 1 else bufs[0], version=game['version'], hero=hero, ll=True, dumplog=dl, turns=game.get('turns'))
        if dl:
            q['reconcile'] = rec_summary(tl.summary.get('reconcile') or {})
        rows = [r for r in tl.rows if r.get('type', 'turn') == 'turn']
        q.update({'interface': tl.header.get('interface'), 'rows': len(rows),
                  'skipped': [i for i, x in enumerate(tl.header.get('sessions') or ()) if 'skipped' in x],
                  'last_turn': rows[-1]['turn'] if rows else None, 'end_f': tl.summary.get('end_f'),
                  'listings': sum(1 for r in rows if r.get('ll') is not None and r['ll'] == r.get('turn')),
                  'with_ll': sum(1 for r in rows if r.get('ll') is not None)})
        snaps = snap.snapshots(tl, {k: game[k] for k in GCOLS + ('w',)})
        if TRAJ:
            trajectory.write(tl, {k: game[k] for k in GCOLS + ('w',)}, f"{TRAJ}/{game['gameid']}.jsonl.gz.t")
            os.rename(f"{TRAJ}/{game['gameid']}.jsonl.gz.t", f"{TRAJ}/{game['gameid']}.jsonl.gz")
        q['snaps'] = len(snaps)
        q['flagged'] = sum(1 for x in snaps if x['health']['flags'])
        timeline = None
        if keep:
            timeline = {'header': tl.header, 'rows': tl.rows, 'summary': {k: v for k, v in tl.summary.items() if k != 'sec'}}
    except Exception as e:
        snaps, timeline = [], None
        q['error'] = f'{type(e).__name__}: {e}'[:300]
        q['tb'] = traceback.format_exc()[-800:]
    signal.alarm(0)
    q['sec'] = round(time.time() - t0, 3)
    return snaps, q, timeline


def rec_summary(rec):
    """compact end state vs dumplog (tracker/reconcile.py); the timeline rows carry the dumplog identities (id) after it"""
    inv, pr, st = rec.get('inventory') or {}, rec.get('props') or {}, rec.get('status') or {}
    out = {'complete': rec.get('complete'), 'final_turn': rec.get('final_turn'), 'moves': rec.get('dumplog_moves'),
           'status_fields': st.get('fields'), 'status_equal': st.get('equal'), 'status_diff': sorted(st.get('diff') or {}),
           'identities': len(rec.get('identities') or {})}
    for k in ('dumplog_items', 'tracker_items', 'both', 'quan_equal', 'buc_shown', 'buc_equal', 'spe_shown', 'spe_equal', 'worn_equal'):
        out[k] = inv.get(k)
    for k in ('missing', 'extra', 'type_mismatch', 'buc_conflict', 'spe_conflict', 'worn_diff'):
        out['n_' + k] = len(inv.get(k) or [])
    out['type'] = inv.get('type')
    for k in ('dumplog', 'tracker', 'both'):
        out['props_' + k] = len(pr.get(k) or [])
    return out


def plan(zp, zp2, only, skip, frac343, timelines):
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row
    bl = assemble.blacklist()
    by = {pl: [(zp, m) for m in mem] for pl, mem in assemble.part_players(zp).items()}
    if zp2:
        for pl, mem in assemble.part_players(zp2).items():
            if pl in by:
                by[pl] += [(zp2, m) for m in mem]
    if only is not None:
        by = {k: v for k, v in by.items() if k in only}
    if skip:
        by = {k: v for k, v in by.items() if k not in skip}
    jobs, skipped = [], 0
    for pl, mem in by.items():
        src = dict((m, z) for z, m in mem)
        for gid, members in assemble.games_for(pl, [m for _, m in mem], con, bl):
            g = dict(con.execute('SELECT * FROM games WHERE gameid = ?', (gid,)).fetchone())
            if (g['turns'] <= 10 and g['death'] in ('escaped', 'quit')) or g['turns'] <= 0:
                continue
            g['w'] = sample_weight(g, frac343)
            if g['w'] is None:
                skipped += 1
                continue
            jobs.append((g, [(src[m], m) for m in members], bool(timelines) and gid % timelines == 0))
    return jobs, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('zip'); ap.add_argument('zip2', nargs='?')
    ap.add_argument('--only-players'); ap.add_argument('--skip-players')
    ap.add_argument('--frac343', type=float, default=0.25); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--timelines', type=int, default=0, help='keep full timelines of games with gameid %% K == 0 (0 = none)')
    ap.add_argument('--workers', type=int, default=max(1, os.cpu_count() - 4)); ap.add_argument('--tag', default='')
    a = ap.parse_args()
    run = os.path.basename(a.zip).replace('.zip', '') + (('_' + a.tag) if a.tag else '')
    done = f'{P}/out/done/{run}'
    if os.path.exists(done):
        print('done already', run); return
    tv = tracker_version()
    if tv.endswith('-dirty') and not a.tag:
        sys.exit(f'tracker tree has uncommitted changes ({tv}): commit before a full part, or pass --tag for a trial')
    for d in ('snap/' + run, 'quality', 'done', 'timelines/' + run):
        os.makedirs(f'{P}/out/{d}', exist_ok=True)
    assemble.build_games_db()
    rd = lambda f: set(open(f).read().split()) if f else None
    jobs, skipped = plan(a.zip, a.zip2, rd(a.only_players), rd(a.skip_players), a.frac343, a.timelines)
    if a.limit:
        jobs = jobs[:a.limit]
    jobs.sort(key=lambda j: -j[0]['turns'])  # longest first: better load balance
    print(f'{run}: {len(jobs)} games ({skipped} 3.4.3 not sampled), {a.workers} workers, tracker {tv}', flush=True)
    t0 = time.time()
    outs = [gzip.open(f'{P}/out/snap/{run}/w{i:02d}.jsonl.gz', 'wt') for i in range(8)]
    qf = gzip.open(f'{P}/out/quality/{run}.jsonl.gz', 'wt')
    n = ns = err = 0
    with mp.Pool(a.workers, initializer=os.nice, initargs=(10,)) as pool:
        for snaps, q, timeline in pool.imap_unordered(work, jobs, chunksize=2):
            q['tracker'] = tv
            o = outs[n % 8]
            for s in snaps:
                s['tracker'] = tv
                o.write(json.dumps(s, separators=(',', ':')) + '\n')
            qf.write(json.dumps(q, separators=(',', ':')) + '\n')
            if timeline is not None:
                with gzip.open(f"{P}/out/timelines/{run}/{q['gameid']}.json.gz", 'wt') as f:
                    json.dump(timeline, f, default=str)
            n += 1; ns += len(snaps); err += 'error' in q
            if n % 5000 == 0:
                print(f'  {n}/{len(jobs)} games, {ns} snapshots, {err} errors, {time.time() - t0:.0f} s', flush=True)
    for o in outs:
        o.close()
    qf.close()
    with open(done, 'w') as f:
        f.write(json.dumps({'games': n, 'snapshots': ns, 'errors': err, 'skipped343': skipped, 'sec': round(time.time() - t0),
                            'tracker': tv}) + '\n')
    print(f'{run}: {n} games, {ns} snapshots, {err} errors, {time.time() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    main()
