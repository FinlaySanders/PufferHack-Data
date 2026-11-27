"""Levels and branches. The status line shows only the depth ('Dlvl:N'), so the Gnomish Mines, Sokoban, Gehennom and Vlad's
Tower look like the main dungeon. LevelTracker follows the map: at each change of the status location the game redraws the
remembered map of the level arrived on, and that map either matches a level already seen at the same location (a revisit)
or starts a new level. At the end classify() labels every level with its branch and special level from, in order: the fixed
special-level maps of dat/*.des (level_maps.json), landmark messages, the Oracle's fountains, the stairs graph and the map
style (Mines caves have no long straight walls). notes/levels.md."""
import functools
import json
import os
import re

import numpy as np

from .ttyrec import ascii_chars

_STRUCT = np.zeros(256, bool)
for _c in '-|#+.<>{}_\\':
    _STRUCT[ord(_c)] = True
_WALL = np.zeros(256, bool)
for _c in '-|':
    _WALL[ord(_c)] = True
_WATER = np.zeros(256, bool)
_WATER[ord('}')] = True

BRANCHES = ('dungeons', 'mines', 'sokoban', 'quest', 'ludios', 'gehennom', 'vlad', 'endgame')
_TEMPLATE_LEVEL = {'soko': ('sokoban', None), 'minetn': ('mines', 'minetown'), 'minend': ('mines', 'mines_end'),
                   'medusa': ('dungeons', 'medusa'), 'castle': ('dungeons', 'castle'), 'bigrm': ('dungeons', 'bigroom'),
                   'valley': ('gehennom', 'valley'), 'juiblex': ('gehennom', 'juiblex'), 'orcus': ('gehennom', 'orcus'),
                   'asmodeus': ('gehennom', 'asmodeus'), 'baalz': ('gehennom', 'baalzebub'), 'sanctum': ('gehennom', 'sanctum'),
                   'wizard': ('gehennom', 'wizard_tower'), 'fakewiz': ('gehennom', 'fake_wizard'), 'tower': ('vlad', None),
                   'knox': ('ludios', 'knox')}
# depth ranges a template can appear at (dat/dungeon.def), loose
_TEMPLATE_DEPTH = {'soko': (1, 9), 'minetn': (4, 9), 'minend': (9, 14), 'medusa': (20, 26), 'castle': (24, 30), 'bigrm': (9, 13),
                   'valley': (25, 31), 'juiblex': (28, 40), 'orcus': (34, 50), 'asmodeus': (26, 40), 'baalz': (30, 46),
                   'sanctum': (40, 60), 'wizard': (36, 58), 'fakewiz': (36, 58), 'tower': (33, 50), 'knox': (0, 99)}
_MSG = [('valley', re.compile(r'You arrive at the Valley of the Dead')),
        ('gehennom_entry', re.compile(r'It is hot here\.  You smell smoke')),
        ('sanctum', re.compile(r"you have entered Moloch's Sanctum|Moloch's Sanctum")),
        ('oracle', re.compile(r'welcome to Delphi|You\'re in Delphi')),
        ('rogue', re.compile(r'older, more primitive world')),
        ('quest_portal', re.compile(r'You receive a faint telepathic message from')),
        ('vibrating', re.compile(r'You feel a strange vibration')),
        ('temple', re.compile(r'Pilgrim, you enter a sacred place|forbidding feeling|sense of peace')),
        ('shop', re.compile(r"Welcome to [^!]*'s [^!]*!|Welcome again to [^!]*'s"))]
_ARRIVAL = {'valley', 'gehennom_entry', 'rogue', 'quest_portal'}
_MAPS = None


def _templates():
    global _MAPS
    if _MAPS is None:
        raw = json.load(open(os.path.join(os.path.dirname(__file__), 'level_maps.json')))
        _MAPS = []
        for name, maps in raw.items():
            key = re.match(r'[a-z]+', name).group(0)
            for rows in maps:
                w = max(len(r) for r in rows)
                a = np.array([[ord(c) for c in r.ljust(w)] for r in rows], np.uint8)
                wall = np.isin(a, np.frombuffer(b'-|S', np.uint8))
                water = np.isin(a, np.frombuffer(b'}PWL', np.uint8))
                area = a != ord('x')
                _MAPS.append({'name': name, 'key': key, 'wall': wall, 'water': water, 'other': area & ~wall & ~water
                              & ~np.isin(a, np.frombuffer(b'+DB', np.uint8)), 'n': int(wall.sum() + water.sum()),
                              'solid': wall & ~np.isin(a, np.frombuffer(b'S', np.uint8))})
    return _MAPS


def _corr(a, t):
    """valid cross-correlation of 2-d arrays a (H x W) and t (h x w) -> (H-h+1) x (W-w+1)"""
    H, W = a.shape
    h, w = t.shape
    s = (H + h - 1, W + w - 1)
    full = np.fft.irfft2(np.fft.rfft2(a, s) * np.fft.rfft2(t[::-1, ::-1], s), s)
    return np.rint(full[h - 1:H, w - 1:W])


def match_template(mp, depth):
    """best fixed special-level map for a level's remembered map: (name, matched cells, contradicting cells) or None"""
    wall = _WALL[mp].astype(float)
    water = _WATER[mp].astype(float)
    floor = ((mp == ord('.')) | (mp == ord('#'))).astype(float)
    if wall.sum() + water.sum() < 20:
        return None
    best = None
    for t in _templates():
        lo, hi = _TEMPLATE_DEPTH[t['key']]
        if depth is not None and not lo <= depth <= hi:
            continue
        h, w = t['wall'].shape
        if h > mp.shape[0] or w > mp.shape[1]:
            continue
        tp = _corr(wall, t['wall'].astype(float)) + _corr(water, t['water'].astype(float))
        fp = _corr(wall + water, t['other'].astype(float)) + _corr(floor, t['solid'].astype(float))
        score = tp - 4 * fp
        k = np.unravel_index(int(np.argmax(score)), score.shape)
        tpk, fpk = int(tp[k]), int(fp[k])
        # Sokoban is premapped: all of it is on screen from the arrival; the Castle and the Big Room are unique enough
        # to be told from a smaller part
        cover = 0.7 if t['key'] == 'soko' else 0.2 if t['key'] in ('castle', 'bigrm') else 0.35
        if tpk >= max(30, cover * t['n']) and fpk <= max(2, 0.05 * tpk) and (best is None or tpk - 4 * fpk > best[1] - 4 * best[2]):
            best = (t['name'], tpk, fpk)
    return best


def oracle_fountains(mp):
    """the Oracle's centre: four fountains in a diamond around the Oracle (dat/oracle.des 'delphi')"""
    f = mp == ord('{')
    if f.sum() < 4:
        return False
    H, W = f.shape
    d = f[:H - 2, 1:W - 1] & f[1:H - 1, :W - 2] & f[1:H - 1, 2:] & f[2:, 1:W - 1]
    return bool(d.any())


def style(mp):
    """map style: fraction of horizontal wall cells in runs of >= 5 (rooms), corridor cells, closed doors"""
    h = mp == ord('-')
    nh = int(h.sum())
    long_ = 0
    for row in h:
        run = 0
        for v in list(row) + [False]:
            if v:
                run += 1
            else:
                if run >= 5:
                    long_ += run
                run = 0
    return {'h': nh, 'long': long_ / nh if nh else None, 'corr': int((mp == ord('#')).sum()), 'door': int((mp == ord('+')).sum()),
            'floor': int((mp == ord('.')).sum()), 'altar': int((mp == ord('_')).sum()), 'up': int((mp == ord('<')).sum()),
            'down': int((mp == ord('>')).sum())}


def _common(a, n):
    """two maps cut to their common top-left area (a game's sessions can differ in terminal layout)"""
    if a.shape == n.shape:
        return a, n
    h, w = min(a.shape[0], n.shape[0]), min(a.shape[1], n.shape[1])
    return a[:h, :w], n[:h, :w]


def similarity(a, n):
    """the share of a level's remembered map (n) that the map drawn on arrival (a) redraws unchanged: a revisit redraws all
    of it (docrt); cells now under a monster or object are left out, new cells in view do not count"""
    a, n = _common(a, n)
    sa, sn = _STRUCT[a], _STRUCT[n]
    denom = sn & (sa | (a == 32))
    agree = int((denom & (a == n)).sum())
    d = int(denom.sum())
    return (agree / d if d else 0.0), int(sa.sum()), d


def consistent(a, n):
    """cells drawn on arrival that the level's remembered map also has: the share that agree (a forgotten map, amnesia,
    redraws little, but what it shows must not contradict)"""
    a, n = _common(a, n)
    both = _STRUCT[a] & _STRUCT[n]
    k = int(both.sum())
    return (int((both & (a == n)).sum()) / k if k else 1.0), k


@functools.lru_cache(maxsize=1 << 16)
def _msg_kinds(t):
    return tuple(kind for kind, rx in _MSG if rx.search(t))


class LevelTracker:
    """fed every settled frame by frames.FrameParser (frame()), across the sessions of one game (new_session())"""

    def __init__(self):
        self.nodes = []
        self.trans = []
        self.tmap = {}
        self.cur = None
        self.loc = None
        self.depth = None
        self.pending = None
        self.s = 0
        self.pos = None
        self.msgs = []
        self.unresolved = []

    def new_session(self, s):
        if self.cur is not None:
            self.pending = {'loc': self.loc, 'kind': self.nodes[self.cur]['kind'], 'depth': self.depth, 'frm': self.cur,
                            'pos': self.pos, 'dir': 0, 'f0': 0, 'tries': 0, 'how': 'restore'}
        self.cur = None
        self.s = s

    def want_map(self):
        return self.pending is not None or self.cur is not None

    def frame(self, fi, st, mp, cur):
        """st: the parsed status (full, not cut) or None; mp: the map area folded to ASCII (None if a window covers it);
        cur: the cursor in map coordinates (the hero at a command prompt) or None"""
        loc = st.get('loc') if st is not None else None
        if loc is not None and loc != self.loc:
            if self.cur is not None:
                self.nodes[self.cur]['visits'][-1][2] = fi - 1
            elif self.pending is not None and self.pending['how'] != 'restore':
                # left again before the level could be told apart (dark, nothing drawn): attach it when the same
                # stairs are taken again
                q = self.pending
                self.unresolved.append((q['frm'], q['pos'], q['dir'], q['loc'], [self.s, q['f0'], fi - 1]))
            depth = st.get('depth') if st.get('depth') is not None else st.get('home')
            d = 0 if depth is None or self.depth is None else (1 if depth > self.depth else -1 if depth < self.depth else 0)
            self.pending = {'loc': loc, 'kind': st.get('dungeon'), 'depth': depth, 'frm': self.cur, 'pos': self.pos, 'dir': d,
                            'f0': fi, 'tries': 0, 'how': 'stairs' if abs((depth or 0) - (self.depth or 0)) == 1 else 'other'}
            self.loc, self.depth, self.cur = loc, depth, None
        if mp is None:
            return
        if self.pending is not None:
            self._decide(fi, mp)
        if self.cur is not None:
            nd = self.nodes[self.cur]
            # a frame can show the next level's map before the status line changes: keep the level's own map
            if nd['map'] is None or mp is nd['map'] or (mp.shape == nd['map'].shape and int(np.count_nonzero(mp != nd['map'])) < 40) \
                    or int(_STRUCT[nd['map']].sum()) < 8 or similarity(mp, nd['map'])[0] >= 0.5:
                nd['map'] = mp
            nd['visits'][-1][2] = fi
            if cur is not None:
                self.pos = cur

    def _decide(self, fi, mp):
        p = self.pending
        best, bs = None, 0.0
        n = int(_STRUCT[mp].sum())
        for nd in self.nodes:
            if nd['loc'] == p['loc'] and nd['map'] is not None:
                s, _, d = similarity(mp, nd['map'])
                if d >= 8 and s > bs:
                    best, bs = nd, s
        blank = [nd for nd in self.nodes if nd['loc'] == p['loc'] and (nd['map'] is None or int(_STRUCT[nd['map']].sum()) < 8)]
        known = self.tmap.get((p['frm'], p['pos'], p['dir']))
        kn = self.nodes[known] if known is not None and self.nodes[known]['loc'] == p['loc'] else None
        if best is not None and (bs >= 0.7 or (known == best['id'] and bs >= 0.4) or (p['how'] == 'restore' and best['id'] == p['frm'] and bs >= 0.4)):
            node = best
        elif n < 12 and p['tries'] < 30:
            p['tries'] += 1
            return
        elif kn is not None and (kn['map'] is None or consistent(mp, kn['map'])[0] >= 0.8):
            node = kn  # the same stairs as before, and nothing on screen says otherwise
        elif blank:
            node = blank[-1]  # a level seen as nothing (blind, dark) cannot be told apart: the same one
        else:
            node = {'id': len(self.nodes), 'loc': p['loc'], 'kind': p['kind'], 'depth': p['depth'], 'map': None, 'visits': [],
                    'first': (self.s, p['f0'])}
            self.nodes.append(node)
        node['visits'].append([self.s, p['f0'], fi])
        if p['how'] != 'restore':
            self.trans.append((p['frm'], node['id'], p['dir'], p['how'], self.s, p['f0']))
            if p['frm'] is not None and p['pos'] is not None:
                self.tmap[(p['frm'], p['pos'], p['dir'])] = node['id']
        self.cur = node['id']
        key = (p['frm'], p['pos'], p['dir'])
        for u in [u for u in self.unresolved if u[:3] == key and u[3] == node['loc']]:
            node['visits'].append(u[4])
            self.unresolved.remove(u)
        self.pending = None

    def add_messages(self, s, messages):
        for m in messages:
            for kind in _msg_kinds(m['text']):
                self.msgs.append((s, m['f'], kind))

    def node_at(self, s, f):
        for nd in self.nodes:
            for vs, f0, f1 in nd['visits']:
                if vs == s and f0 <= f <= f1:
                    return nd
        return None

    def index(self):
        """(session, frame) -> node lookup over sorted visit intervals"""
        iv = sorted((vs, f0, f1, nd['id']) for nd in self.nodes for vs, f0, f1 in nd['visits'])
        return iv

    # ------------------------------------------------------------------ classification
    def classify(self):
        nodes = self.nodes
        for nd in nodes:
            nd['branch'] = nd['special'] = None
            nd['why'] = None
            nd['msgs'] = set()
        starts = sorted((vs, f0, nd['id']) for nd in nodes for vs, f0, _ in nd['visits'])
        for s, f, kind in self.msgs:
            nd = self.node_at(s, f)
            if kind in _ARRIVAL and nd is None:  # said on arrival, possibly before the status line shows the new level
                nd = next((nodes[i] for vs, f0, i in starts if vs == s and f <= f0 <= f + 6), None)
            if nd is not None:
                nd['msgs'].add(kind)
        main = []
        for nd in nodes:
            k = nd['kind']
            if k == 'quest':
                nd['branch'], nd['why'] = 'quest', 'status'
                nd['special'] = 'quest_home' if nd['depth'] == 1 else None
            elif k == 'ludios':
                nd['branch'], nd['special'], nd['why'] = 'ludios', 'knox', 'status'
            elif k == 'endgame':
                nd['branch'], nd['special'], nd['why'] = 'endgame', (nd['loc'] or '').lower().replace(' ', '_'), 'status'
            else:
                main.append(nd)
        for nd in main:
            mp = nd['map']
            nd['style'] = style(mp) if mp is not None else None
            t = match_template(mp, nd['depth']) if mp is not None else None
            entry = next((x for x in self.trans if x[1] == nd['id']), None)
            if t is not None and t[0].startswith('soko') and not (entry is not None and entry[2] == -1):
                t = None  # every Sokoban level is first entered going up
            nd['template'] = t
            if t is not None:
                key = re.match(r'[a-z]+', t[0]).group(0)
                br, sp = _TEMPLATE_LEVEL[key]
                if key == 'soko':
                    sp = 'sokoban_' + t[0][4]  # soko1 = the top (prize) level, soko4 = the entry level
                elif key == 'tower':
                    sp = 'vlad_' + t[0][5]
                nd['branch'], nd['special'], nd['why'] = br, sp, 'map'
            m = nd['msgs']
            if 'valley' in m:
                nd['branch'], nd['special'], nd['why'] = 'gehennom', 'valley', 'message'
            elif 'sanctum' in m:
                nd['branch'], nd['special'], nd['why'] = 'gehennom', 'sanctum', 'message'
            elif nd['branch'] is None and ('oracle' in m or (mp is not None and oracle_fountains(mp))):
                nd['branch'], nd['special'], nd['why'] = 'dungeons', 'oracle', 'message' if 'oracle' in m else 'map'
            elif nd['branch'] is None and 'rogue' in m:
                nd['branch'], nd['special'], nd['why'] = 'dungeons', 'rogue', 'message'
            elif nd['branch'] is None and 'quest_portal' in m:
                nd['branch'], nd['special'], nd['why'] = 'dungeons', 'quest_portal', 'message'
            if 'vibrating' in m and nd['branch'] in (None, 'gehennom'):
                nd['branch'], nd['special'] = 'gehennom', nd['special'] or 'vibrating_square'
                nd['why'] = nd['why'] or 'message'
        # Gehennom: from the Valley (or the first 'It is hot here') down; Vlad's Tower: a second level at a Gehennom depth
        # entered by going up
        hell = [nd['depth'] for nd in main if nd['branch'] == 'gehennom' and nd['depth'] is not None]
        hell += [nd['depth'] for nd in main if 'gehennom_entry' in nd['msgs'] and nd['depth'] is not None]
        castle = [nd['depth'] for nd in main if nd['special'] == 'castle']
        vdepth = min(hell) if hell else (castle[0] + 1 if castle else None)
        if vdepth is not None:
            # the Castle is the main dungeon's last level, right above the Valley
            for nd in main:
                if nd['depth'] == vdepth - 1 and nd['branch'] in (None, 'dungeons') and nd['special'] is None:
                    nd['branch'], nd['special'], nd['why'] = 'dungeons', 'castle', nd['why'] or 'graph'
            # Vlad's Tower: a level next to a tower-map level by stairs, at the depth of a Gehennom level already seen
            ids = {nd['id']: nd for nd in main}
            for _ in range(3):
                for frm, to, d, how, _, _ in self.trans:
                    a, b = ids.get(frm), ids.get(to)
                    if a is None or b is None or how != 'stairs':
                        continue
                    for x, y in ((a, b), (b, a)):
                        if x['branch'] == 'vlad' and y['branch'] is None and y['depth'] is not None and y['depth'] >= vdepth \
                                and any(o['branch'] == 'gehennom' and o['depth'] == y['depth'] and o['id'] != y['id'] for o in main):
                            y['branch'], y['why'] = 'vlad', 'graph'
            # or a second level at a Gehennom depth first entered going up from a Gehennom level (the tower's stairs)
            for nd in sorted(main, key=lambda x: x['first']):
                if nd['branch'] is not None or nd['depth'] is None or nd['depth'] < vdepth:
                    continue
                entry = next((t for t in self.trans if t[1] == nd['id']), None)
                frm = ids.get(entry[0]) if entry is not None and entry[0] is not None else None
                cols = np.flatnonzero(_STRUCT[nd['map']].any(0)) if nd['map'] is not None else []
                small = len(cols) >= 5 and cols[-1] - cols[0] <= 25  # the tower stands alone in solid rock
                if small and entry is not None and entry[2] == -1 and frm is not None and frm['branch'] in ('gehennom', 'vlad', None) \
                        and any(o['id'] != nd['id'] and o['depth'] == nd['depth'] and o['first'] < nd['first'] for o in main):
                    nd['branch'], nd['why'] = 'vlad', 'graph'
                else:
                    nd['branch'], nd['why'] = 'gehennom', 'depth'
        # Mines against the main dungeon at depths 3-13. Map style first (the share of horizontal wall in long runs: rooms vs
        # caves); then the stairs: below a Mines level is Mines, above a main dungeon level is the main dungeon (the
        # entrance level has both below it); a conflict goes to the stronger style; undecided levels follow their neighbours
        cand = {nd['id']: nd for nd in main if nd['branch'] is None and nd['depth'] is not None and 3 <= nd['depth'] <= 13
                and nd['style'] is not None}
        for nd in cand.values():
            ms = maze_score(nd['map']) if nd['map'] is not None else None
            if ms is not None and ms >= 0.3 and 9 <= nd['depth'] <= 14:
                nd['branch'], nd['special'], nd['why'] = 'mines', 'mines_end', 'maze'  # the Catacombs (minend-3)
        cand = {i: nd for i, nd in cand.items() if nd['branch'] is None}
        sure_dod = {nd['depth'] for nd in main if nd['branch'] == 'dungeons' and nd['why'] in ('map', 'message')}
        sure_mines = {nd['depth'] for nd in main if nd['branch'] == 'mines'}
        m = {}
        for i, nd in cand.items():
            st = nd['style']
            lng = 1.0 if st['long'] is None else st['long']
            weak = st['h'] < 20 or st['floor'] < 25  # too little seen for the style to say anything
            m[i] = 0.0 if weak else 0.45 - lng
            if weak and st['floor'] >= 15 and st['h'] >= 4 and lng == 0:
                m[i] = 0.05  # floor in view and no straight wall at all: a lit room would show one
            if 5 <= nd['depth'] <= 8 and (({'temple', 'shop'} & nd['msgs']) or st['altar']):
                m[i] = 0.0  # Minetown's buildings look like rooms: its stairs neighbours decide
        edges = set()
        for frm, to, d, how, _, _ in self.trans:
            if how == 'stairs' and frm in cand and to in cand and frm != to:
                u, l = (frm, to) if cand[frm]['depth'] < cand[to]['depth'] else (to, frm)
                edges.add((u, l))
        for _ in range(20):
            changed = False
            for u, l in edges:
                if m[u] > 0 and m[l] <= 0:  # Mines above: Mines below, unless the level below is the surer one
                    if m[l] < 0 and -m[l] > m[u]:
                        m[u] = -0.001
                    else:
                        m[l] = max(0.001, m[l])
                    changed = True
                elif m[l] < 0 and m[u] >= 0 and not (m[u] > 0):  # main dungeon below: main dungeon above
                    m[u] = -0.001
                    changed = True
            if not changed:
                break
        for i, nd in cand.items():  # one main dungeon level and one Mines level per depth
            if nd['depth'] in sure_dod and nd['depth'] not in sure_mines:
                m[i] = max(m[i], 0.3)
            elif nd['depth'] in sure_mines and nd['depth'] not in sure_dod:
                m[i] = min(m[i], -0.3)
        by_depth = {}
        for i, nd in cand.items():
            by_depth.setdefault(nd['depth'], []).append(i)
        for lst in by_depth.values():
            if len(lst) == 2 and (m[lst[0]] > 0) == (m[lst[1]] > 0):
                a_, b_ = sorted(lst, key=lambda i: -m[i])
                m[a_], m[b_] = max(m[a_], 0.001), min(m[b_], -0.001)
        for i, nd in cand.items():
            nd['mines_m'] = m[i]
            if m[i] > 0:
                nd['branch'], nd['why'] = 'mines', 'style'
        # Minetown: a Mines level with a temple or shops
        for nd in sorted(main, key=lambda x: x['depth'] or 0):
            if nd['branch'] == 'mines' and nd['special'] is None and (({'temple', 'shop'} & nd['msgs'])
                                                                      or (nd['style'] and nd['style']['altar'])):
                if not any(o['special'] == 'minetown' for o in main):
                    nd['special'] = 'minetown'
        for nd in main:
            if nd['branch'] is None:
                nd['branch'], nd['why'] = 'dungeons', 'default'
        # branch entrances: the level a branch was entered from
        for frm, to, d, how, _, _ in self.trans:
            if frm is None or to is None:
                continue
            a, b = nodes[frm], nodes[to]
            if (a['branch'], b['branch']) in (('dungeons', 'mines'), ('dungeons', 'sokoban'), ('gehennom', 'vlad'), ('dungeons', 'quest')):
                a['entrance'] = b['branch']

    def summary(self):
        out = []
        for nd in self.nodes:
            out.append({'id': nd['id'], 'loc': nd['loc'], 'depth': nd['depth'], 'branch': nd.get('branch'), 'special': nd.get('special'),
                        'entrance': nd.get('entrance'),
                        'why': nd.get('why'), 'visits': len(nd['visits']), 'first': list(nd['first']),
                        'template': list(nd['template']) if nd.get('template') else None,
                        'style': nd.get('style'), 'msgs': sorted(nd.get('msgs') or ())})
        return out


def maze_score(mp):
    """share of floor cells in one-wide passages (wall on both sides, across or along): mazes ~0.5+, rooms and caves less"""
    fl = mp == ord('.')
    w = _WALL[mp] | (mp == ord(' '))
    n = int(fl[1:-1, 1:-1].sum())
    if n < 30:
        return None
    lr = fl[1:-1, 1:-1] & w[1:-1, :-2] & w[1:-1, 2:]
    ud = fl[1:-1, 1:-1] & w[:-2, 1:-1] & w[2:, 1:-1]
    return float((lr | ud).sum()) / n
