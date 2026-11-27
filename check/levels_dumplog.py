# levels_dumplog.py OUT.jsonl WORKERS [GAMEID...]: tracker levels (TRACKER_ROOT) of fetched human games (scratch/games) against
# the dumplog dungeon overview: per branch the levels visited, and the depth of landmark levels.
import os, re, sys, json, glob, collections, multiprocessing as mp
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import run_part
from tracker.state import track, hero_from_xlog

P = run_part.P
BR = {'The Dungeons of Doom': 'dungeons', 'Gehennom': 'gehennom', 'The Gnomish Mines': 'mines', 'Sokoban': 'sokoban',
      'The Quest': 'quest', 'Fort Ludios': 'ludios', "Vlad's Tower": 'vlad', 'The Elemental Planes': 'endgame'}
SPECIAL = [('oracle', 'Oracle of Delphi'), ('castle', 'The castle'), ('valley', 'Valley of the Dead'), ('sanctum', "Moloch's Sanctum"),
           ('rogue', 'A primitive area'), ('bigroom', 'A very big room'), ('quest_portal', 'Portal to The Quest'),
           ('mines_entrance', 'Stairs down to The Gnomish Mines'), ('sokoban_entrance', 'Stairs up to Sokoban'),
           ('vlad_entrance', "Stairs up to Vlad's Tower")]


def overview(text):
    lv, sp, cur, lvl = collections.defaultdict(set), {}, None, None
    for ln in text.split('\n'):
        m = re.match(r"^(The Dungeons of Doom|Gehennom|The Gnomish Mines|Sokoban|The Quest|Fort Ludios|Vlad's Tower|The Elemental Planes)(:|$)", ln)
        if m:
            cur, lvl = BR[m.group(1)], None
            continue
        if cur is None:
            continue
        m = re.match(r'^   Level (\d+):', ln)
        if m:
            lvl = int(m.group(1))
            lv[cur].add(lvl)
            continue
        if ln.startswith('      ') and lvl is not None:
            for k, s in SPECIAL:
                if s in ln:
                    sp[k] = (cur, lvl)
            if cur == 'mines' and 'temple' in ln and 'shop' in ln:
                sp['minetown'] = ('mines', lvl)
        elif ln.strip() and not ln.startswith(' '):
            cur = None
    return {k: sorted(v) for k, v in lv.items()}, sp


def one(gid):
    d = f'{P}/scratch/games/{gid}'
    dl = f'{P}/data/dumplogs/{gid}.txt'
    g = json.load(open(f'{d}/game.json'))
    bufs = [run_part._decode(open(p, 'rb').read()) for p in sorted(glob.glob(f'{d}/*.ttyrec.bz2'))]
    try:
        tl = track(bufs if len(bufs) > 1 else bufs[0], version=g['version'],
                   hero=hero_from_xlog(f"{g['role']},{g['race']},{g['gender0']},{g['align0']}"))
    except Exception as e:
        return {'gameid': gid, 'error': f'{type(e).__name__}: {e}'[:200]}
    lv, sp = overview(open(dl, errors='replace').read())
    tr, tsp = collections.defaultdict(set), {}
    for nd in tl.summary['levels']:
        if nd['branch'] in ('dungeons', 'mines', 'sokoban', 'gehennom', 'vlad') and nd['depth'] is not None:
            tr[nd['branch']].add(nd['depth'])
        if nd['special']:
            tsp.setdefault(nd['special'], (nd['branch'], nd['depth']))
        if nd.get('entrance') in ('mines', 'sokoban', 'vlad'):
            tsp.setdefault(nd['entrance'] + '_entrance', (nd['branch'], nd['depth']))
    rows = [r for r in tl.rows if r.get('type', 'turn') == 'turn']
    return {'gameid': gid, 'version': g['version'], 'turns': g['turns'], 'last_turn': rows[-1]['turn'] if rows else None,
            'interface': tl.header.get('interface'), 'dl': lv, 'dl_sp': sp, 'tr': {k: sorted(v) for k, v in tr.items()}, 'tr_sp': tsp,
            'levels': tl.summary['levels']}


if __name__ == '__main__':
    out, workers = sys.argv[1], int(sys.argv[2])
    ids = [int(x) for x in sys.argv[3:]] or sorted(int(os.path.basename(d)) for d in glob.glob(f'{P}/scratch/games/*')
                                                   if os.path.exists(f'{d}/game.json') and os.path.exists(f'{P}/data/dumplogs/{os.path.basename(d)}.txt'))
    with open(out, 'w') as o, mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool:
        for r in pool.imap_unordered(one, ids):
            o.write(json.dumps(r, default=list) + '\n')
    print(out, len(ids))
