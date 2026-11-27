# try_norow.py [N]: run the working tracker on saved no-row games; report rows, coverage of the xlog turns, messages, items
import sys, glob, json, time
import os, paths
from tracker.state import track, hero_from_xlog
from tracker import ttyrec as T
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
ver = sys.argv[2] if len(sys.argv) > 2 else None
out = []
for gj in sorted(glob.glob(f'{paths.DATA}/scratch/norow/*/game.json')):
    g = json.load(open(gj))
    if ver and not g['version'].startswith(ver):
        continue
    files = sorted(glob.glob(gj.replace('game.json', '*.ttyrec.bz2')))
    bufs = [T.read_bytes(f) for f in files]
    t0 = time.time()
    try:
        tl = track(bufs if len(bufs) > 1 else bufs[0], version=g['version'],
                   hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"), ll=True)
        rows = [r for r in tl.rows]
        inv = next((r['inv'] for r in reversed(rows) if 'inv' in r), [])
        out.append((g['gameid'], g['version'], tl.header.get('interface'), g['turns'], len(files), len(rows),
                    rows[-1]['turn'] if rows else None, tl.summary.get('messages'), len(inv), sum(1 for r in rows if r.get('ll') == r.get('turn')), round(time.time() - t0, 1)))
    except Exception as e:
        out.append((g['gameid'], g['version'], 'ERROR', g['turns'], len(files), type(e).__name__ + ': ' + str(e)[:80]))
    if len(out) >= n:
        break
print('gameid version interface xlog_turns files(saved) rows last_turn messages final_items listings sec')
for o in out:
    print(*o)
