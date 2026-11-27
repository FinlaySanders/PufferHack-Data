# gt_snap.py [TIER ...]: snapshots of the agent's engine ground-truth games (nh-tracker data/corpus/<tier>, exact state at every
# key) in the human snapshot schema, at the same points (snap.points over command-prompt states) -> out/agent/snap_<tier>/w00.jsonl.gz.
# Items carry their true type (id = the object's name), so agent rates are true possession, not what the agent identified.
import os, sys, json, gzip, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import snap

P = paths.DATA
CORPUS = f'{paths.REPO}/data/corpus'
CLS = {'weapon': ')', 'armor': '[', 'ring': '=', 'amulet': '"', 'tool': '(', 'food': '%', 'potion': '!', 'scroll': '?',
       'spellbook': '+', 'wand': '/', 'coin': '$', 'gem': '*', 'rock': '`', 'ball': '0', 'chain': '_', 'venom': '.'}
ROLE = {'Archeologist': 'Arc', 'Barbarian': 'Bar', 'Caveman': 'Cav', 'Cavewoman': 'Cav', 'Healer': 'Hea', 'Knight': 'Kni',
        'Monk': 'Mon', 'Priest': 'Pri', 'Priestess': 'Pri', 'Rogue': 'Rog', 'Ranger': 'Ran', 'Samurai': 'Sam', 'Tourist': 'Tou',
        'Valkyrie': 'Val', 'Wizard': 'Wiz'}


def rows_of(path):
    """command-prompt states as tracker-like rows (turn, stats) plus the full truth for the snapshot"""
    out = []
    with gzip.open(path, 'rt') as f:
        head = json.loads(f.readline())
        for ln in f:
            s = json.loads(ln)
            if s.get('wait') != 'cmd' or s.get('wiz'):
                continue
            bl, h = s['vis']['bl'], s['hero']
            if bl.get('time') == 0 or (s['vis'].get('msg') or '').startswith('Do you want your possessions identified'):
                break
            st = {'st_raw': s['attr']['Str']['cur'], 'dx': bl['dexterity'], 'co': bl['constitution'], 'in': bl['intelligence'],
                  'wi': bl['wisdom'], 'ch': bl['charisma'], 'hp': bl['hitpoints'], 'hpmax': bl['max_hitpoints'], 'pw': bl['energy'],
                  'pwmax': bl['max_energy'], 'ac': bl['armor_class'], 'xl': bl['experience_level'], 'gold': bl['gold'],
                  'depth': bl['depth'] or 1, 'dungeon': 'main'}
            out.append({'turn': s['turn'], 'stats': st, '_s': s, '_role': h['role']})
    return head, out


def truth_snapshot(r, game, kind, val):
    s = r['_s']
    inv = []
    for it in s['inv']:
        x = {'l': it['let'], 'cls': CLS.get(it['class'], '?'), 'q': it['quan'], 'base': it['name'], 'otyp': it['otyp'],
             'id': it['artifact'] or it['name'], 'k': 'truth'}
        if it.get('buc'):
            x['buc'] = it['buc']
        if it.get('spe') is not None and it['class'] in ('weapon', 'armor', 'ring', 'wand', 'tool'):
            x['spe'] = it['spe']
        if it.get('worn'):
            x['worn'] = it['worn']
        if it.get('artifact'):
            x['named'] = it['artifact']
        inv.append(x)
    props = {p: (v['intrinsic'] or []) + ['item:' + str(e) for e in (v['extrinsic'] or [])] for p, v in s['props'].items() if v['active']}
    rec = dict(game)
    rec.update({'pt': kind, 'pv': val, 'turn': r['turn'], 's': 0, 'stats': r['stats'], 'props': {'p': props},
                'conduct': s['conduct'], 'inv': inv, 'll': r['turn']})
    return rec


def main():
    tiers = sys.argv[1:] or ['mid']
    for tier in tiers:
        od = f'{P}/out/agent/snap_{tier}'
        os.makedirs(od, exist_ok=True)
        n = ns = 0
        with gzip.open(f'{od}/w00.jsonl.gz', 'wt') as o:
            for path in sorted(glob.glob(f'{CORPUS}/{tier}/*.state.jsonl.gz')):
                head, rows = rows_of(path)
                if not rows:
                    continue
                game = {'gameid': head['name'], 'version': '3.6.6', 'role': ROLE.get(rows[0]['_role'], rows[0]['_role']),
                        'race': None, 'gender0': None, 'align0': None, 'death': 'agent', 'turns': rows[-1]['turn'],
                        'maxlvl': max(r['stats']['depth'] for r in rows), 'w': 1.0, 'tracker': 'truth'}
                for kind, val, i in snap.points(rows):
                    o.write(json.dumps(truth_snapshot(rows[i], game, kind, val), separators=(',', ':')) + '\n')
                    ns += 1
                n += 1
        print(f'{tier}: {n} games, {ns} snapshots -> {od}')


if __name__ == '__main__':
    main()
