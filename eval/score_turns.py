#!/usr/bin/env python3
"""Per-turn, per-field evaluation of the state tracker against the engine ground truth.

The tracker runs on NAME.nao.ttyrec.bz2 alone (the bytes a NAO server records). Each timeline row (one per shown
turn) is compared with the true state on the same settled frame (gt/py/gt2jsonl.py, last record with frame <= f).
Rows on wizard-mode keys, before the game and after the end-of-game disclosure are not scored.
    python eval/score_turns.py --corpus data/corpus --out eval/results/corpus.json [--jobs 24] [--limit N]
"""
import argparse
import bisect
import collections
import functools
import glob
import gzip
import json
import multiprocessing as mp
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# TRACKER_ROOT=snapshots/prefix scores the pre-fix tracker with this script (eval/FIXES.md)
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', ROOT)))
from tracker import doname as D  # noqa: E402
from tracker import frames as F  # noqa: E402
from tracker import props as P  # noqa: E402
from tracker import status as S  # noqa: E402
from tracker import state as TS  # noqa: E402
from tracker.state import track  # noqa: E402

CLS_SYM = {'weapon': ')', 'armor': '[', 'ring': '=', 'amulet': '"', 'tool': '(', 'food': '%', 'potion': '!',
           'scroll': '?', 'spellbook': '+', 'wand': '/', 'coin': '$', 'gem': '*', 'rock': '`', 'ball': '0',
           'chain': '_', 'venom': '.'}
INTR_SRC = {'exper', 'race', 'outside', 'proof', 'enlight'}
GOLD_NLE = next((x.get('nle_otyp') for x in D.objdata()['objects'] if x['name'] == 'gold piece'), None)
HAS_NLE_OTYP = 'nle_otyp' in D.objdata()['objects'][0]
LAG_FIELDS = ('present', 'text', 'name', 'quan', 'buc', 'spe', 'worn')
# SCORE_SNAP=1: score only the profile snapshot rows (nh-profiles tools/snap.points: first arrival at each depth, level and
# branch, XL and turn checkpoints, end), families suffixed |pt or |end
SNAP = os.environ.get('SCORE_SNAP') == '1'
if SNAP:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
    from snap import points as snap_points  # noqa: E402


def family(tier, name):
    if tier == 'early':
        return 'early-trainer' if name.startswith(('tr_', 'ht_')) else 'early-masked'  # ht_/hb_: held-out (data/heldout)
    if tier == 'mid':
        return 'mid-champion'
    return 'late-random' if name[1] == '1' else 'late-humankit'


def dbin(d):
    for hi, lab in ((2, '01-02'), (5, '03-05'), (10, '06-10'), (20, '11-20'), (30, '21-30')):
        if d <= hi:
            return lab
    return '31+'


def tbin(t):
    for hi, lab in ((500, '0-500'), (2000, '500-2K'), (10000, '2K-10K'), (30000, '10K-30K')):
        if t < hi:
            return lab
    return '30K+'


@functools.lru_cache(maxsize=200000)
def parse(t):
    return D.parse(t) if t else None


@functools.lru_cache(maxsize=200000)
def bkey(t):
    d = parse(t)
    return D.base_key(d) if d else None


@functools.lru_cache(maxsize=200000)
def strip(t):
    return D.strip_article(t) if t else None


def norm_worn(ws):
    return tuple(sorted(ws))


# ---------------------------------------------------------------- ground truth

class Truth:
    """compact per-state truth for one game"""

    def __init__(self, path):
        self.frames, self.st = [], []
        with gzip.open(path, 'rt') as f:
            self.head = json.loads(f.readline())
            last_inv_key, last_inv, last_known = None, None, None
            for ln in f:
                s = json.loads(ln)
                inv = s['inv']
                key = inv
                if key == last_inv_key:
                    ci = last_inv
                else:
                    ci = {}
                    for it in inv:
                        ci[it['let']] = (it['text'] or '', it['quan'], it['class'], norm_worn(it['worn']),
                                         it['bknown'], it['known'], it['name'], it['artifact'], it['buc'], it['spe'],
                                         tuple((c['otyp'], c['quan']) for c in it['contents'])
                                         if it.get('contents') is not None else None)
                    last_inv_key, last_inv = key, ci
                pr = {p: (tuple(v['intrinsic']), v['timeout'], tuple(v['extrinsic']))
                      for p, v in s['props'].items() if v['active']}
                bl = s['vis']['bl']
                c = s['conduct']
                self.frames.append(s['frame'] if s['frame'] is not None else -1)
                self.st.append({'k': s['k'], 'turn': s['turn'], 'wait': s['wait'], 'wiz': s.get('wiz', 0),
                                'msg': s['vis']['msg'], 'bl': bl, 'inv': ci, 'props': pr,
                                'form': s['hero']['form'] is not None, 'depth': bl['depth'] or 1,
                                'cond': (c['wishes'], c['gnostic'], c['food'], c['literate'], c['polyselfs']),
                                'known': None})
                kn = frozenset((k['name'], CLS_SYM.get(k['class']), k['desc']) for k in s['known']
                               if k['identified'] and k['desc'])
                if kn != last_known:
                    last_known = kn
                self.st[-1]['known'] = last_known
        self.end = len(self.st)
        for i, s in enumerate(self.st):
            if i > 0 and (s['msg'].startswith('Do you want your possessions identified') or s['bl']['time'] == 0):
                self.end = i
                break
        self.objects = {o['otyp']: o for o in self.head['objects']}

    def at_frame(self, f):
        i = bisect.bisect_right(self.frames, f) - 1
        return i


# ---------------------------------------------------------------- knowability of true properties

def rules_by_prop():
    out = collections.defaultdict(list)
    for rx, e in P.catalog_rules():
        ef = e['effect']
        op = ef.get('op')
        if op in ('intrinsic', 'timed', 'intrinsic_or_timed', 'has_property') and ef.get('value', True):
            out[P._pname(ef['prop'])].append(rx)
        elif op == 'intrinsic_map' and ef.get('value', True):
            for v in ef['map'].values():
                out[P._pname(v)].append(rx)
        elif op == 'intrinsics':
            for v in ef['props']:
                out[P._pname(v)].append(rx)
    for rx, eff in P.EXTRA_RULES:
        for p, v in eff:
            if v:
                out[p].append(rx)
    return out


_RULES = None


def gain_events(tru, msgs):
    """for each state index: {prop: category} for active props whose knowability depends on how they were gained.
    A gain of an 'outside' intrinsic or of a timed property is 'announced' when a catalogue message for that
    property was on screen between the previous command prompt and the next one (the frame layer's messages)."""
    global _RULES
    if _RULES is None:
        _RULES = rules_by_prop()
    mf = [m['f'] for m in msgs]
    cmd_frames = [tru.frames[i] for i, s in enumerate(tru.st) if s['wait'] == 'cmd']
    last = {}       # prop -> category of the latest gain
    prev_out, prev_timed = set(), set()
    out = []
    for i, s in enumerate(tru.st):
        cur_out = {p for p, v in s['props'].items() if 'outside' in v[0]}
        cur_timed = {p for p, v in s['props'].items() if v[1] and not v[0] and not v[2]}
        for p, kind in [(p, 'outside') for p in cur_out - prev_out] + [(p, 'timed') for p in cur_timed - prev_timed]:
            if i == 0:
                last[(p, kind)] = 'start'
                continue
            fr = tru.frames[i]
            j = bisect.bisect_left(cmd_frames, fr)
            lo = cmd_frames[j - 1] if j > 0 else -1
            hi = cmd_frames[j] if j < len(cmd_frames) else (1 << 40)
            a = bisect.bisect_right(mf, lo)
            b = bisect.bisect_right(mf, hi)
            ann = any(rx.match(msgs[q]['text']) for q in range(a, b) for rx in _RULES.get(p, ()))
            last[(p, kind)] = 'announced' if ann else 'silent'
        prev_out, prev_timed = cur_out, cur_timed
        out.append(dict(last))
    return out


def ext_known(p, v, inv, objects):
    """an extrinsic is knowable when a conferring worn/wielded item shows its identified type or is a named artifact"""
    slots = set(v[2])
    for l, it in inv.items():
        text, quan, cls, worn, bk, kn, name, art = it[:8]
        if not (set(worn) & slots) and not ('carried_artifact' in slots and art):
            continue
        d = parse(text)
        if d is None:
            continue
        x = D.obj_lookup(d['base'])
        if (x is not None and x['name'] == name) or (art and d.get('named')) or \
                (art and D.singular(d['base']) == D.singular(art.replace('The ', ''))):
            return True
    return False


def prop_category(p, v, gains, inv, objects):
    intr, tmo, ext = v
    if 'exper' in intr or 'race' in intr:
        return 'intr:level'
    if 'outside' in intr:
        g = gains.get((p, 'outside'), 'start')
        return 'intr:outside-' + g
    if 'form' in intr:
        return 'intr:form'
    if ext:
        return 'ext:known' if ext_known(p, v, inv, objects) else 'ext:hidden'
    if tmo:
        if p in P.STATUS_PROPS:
            return 'timed:status'
        return 'timed:' + gains.get((p, 'timed'), 'start')
    return 'other'


def trk_src_class(srcs):
    s = set(srcs)
    if s & {'exper', 'race'}:
        return 'level'
    if 'outside' in s:
        return 'outside'
    if s & {'proof', 'enlight'}:
        return 'proof/enlight'
    if any(x.startswith(('item:', 'artifact:')) for x in s):
        return 'equipment'
    if 'form' in s:
        return 'form'
    if 'status' in s:
        return 'status'
    return 'timed'


# ---------------------------------------------------------------- per-letter comparison (memoised)

@functools.lru_cache(maxsize=400000)
def cmp_item(t, k):
    """t: truth tuple or None; k: tracker tuple (t, q, w, c, k, u) or None -> tuple of metric names"""
    m = []
    if t is not None:
        tcls = CLS_SYM.get(t[2], '?')
        m.append('inv:true')
        m.append('inv:true:' + tcls)
    if k is not None:
        kcls = k[3] or 'unk'
        m.append('inv:trk')
        m.append('inv:trk:' + kcls)
        m.append('prov:n:' + str(k[4]))
    if t is None or k is None:
        if t is not None:
            m.append('err:missing')
        else:
            m.append('err:extra')
        return tuple(m)
    ttext, tq, _, tw, bk, kn, tname, tart, tbuc, tspe = t
    ktext, kq, kw, kc, kk, ku = k
    m += ['inv:both', 'inv:both:' + tcls]
    if kc == tcls:
        m.append('inv:both_cls:' + tcls)
        m.append('inv:trkok:' + kcls)
    tt = strip(ttext)
    dt = parse(ttext)
    dk = parse(ktext) if ktext else None
    wrong_text = True
    if ktext is None:
        m.append('txt:placeholder')
        m.append('err:placeholder')
    elif ktext == tt:
        m.append('txt:exact')
        m.append('txt:exact:' + tcls)
        m.append('prov:exact:' + str(kk))
        wrong_text = False
    elif bkey(ttext) == bkey(ktext):
        m.append('txt:same_name')
        m.append('err:detail')
    else:
        m.append('txt:other_name')
        m.append('err:name')
    if ktext is not None and bkey(ttext) == bkey(ktext):
        m.append('name:ok')
        m.append('name:ok:' + tcls)
        m.append('prov:name:' + str(kk))
    m.append('u:%d:n' % (1 if ku else 0))
    if wrong_text:
        m.append('u:%d:wrong' % (1 if ku else 0))
    if kq == tq:
        m.append('quan:ok')
        m.append('quan:ok:' + tcls)
    else:
        m.append('err:quan')
    # BUC: known to the player when the line shows it, or bknown (implicit uncursed)
    if dt.get('buc') is not None or bk:
        m.append('buc:known')
        kb = dk.get('buc') if dk else None
        if kb == dt.get('buc'):
            m.append('buc:ok')
        elif kb is None:
            m.append('buc:trk_none')
            m.append('err:buc_missing')
        else:
            m.append('buc:trk_wrong')
            m.append('err:buc_wrong')
    elif dk and dk.get('buc') is not None:
        m.append('buc:claim_unknown')
        if dk.get('buc') == tbuc:
            m.append('buc:claim_unknown_true')
    if dt.get('spe') is not None:
        m.append('spe:known')
        ks = dk.get('spe') if dk else None
        if ks == dt.get('spe'):
            m.append('spe:ok')
        elif ks is None:
            m.append('spe:trk_none')
            m.append('err:spe_missing')
        else:
            m.append('spe:trk_wrong')
            m.append('err:spe_wrong')
    elif dk and dk.get('spe') is not None:
        m.append('spe:claim_unknown')
        if dk.get('spe') == tspe:
            m.append('spe:claim_unknown_true')
    if dt.get('charges') is not None:
        m.append('chg:known')
        if dk and (dk.get('charges'), dk.get('recharged')) == (dt.get('charges'), dt.get('recharged')):
            m.append('chg:ok')
        else:
            m.append('err:charges')
    if dt.get('eros1') or dt.get('eros2'):
        m.append('eros:shown')
        if dk and (dk.get('eros1'), dk.get('eros2')) == (dt.get('eros1'), dt.get('eros2')):
            m.append('eros:ok')
        else:
            m.append('err:erosion')
    kws = tuple(sorted(kw))
    if tw:
        m.append('worn:true')
        if kws == tw:
            m.append('worn:true_ok')
        elif _armcls(kws) == _armcls(tw):
            m.append('worn:true_ok_cls')
        else:
            m.append('err:worn')
    elif kws:
        m.append('worn:false')
        m.append('err:worn_extra')
    if kws == tw:
        m.append('worn:exact')
    return tuple(m)


ARMOR_SLOTS = {'helmet', 'body', 'shield', 'gloves', 'boots', 'cloak', 'shirt', 'armor'}


@functools.lru_cache(maxsize=100000)
def cmp_contents(truth, trk):
    """container contents: truth ((nle otyp, quan), ...) vs the tracker's 'in' texts -> (stacks whose type the tracker
    text allows, same with the quantity). Truth otyps are NLE's (no MAIL): matched through objdata nle_otyp."""
    pool = []
    for t in trk:
        d = parse(t)
        if d is None:
            continue
        ts = {x.get('nle_otyp') for x in D.types_for(d['base'])}
        if d['base'].endswith(('gold piece', 'gold pieces')):
            ts = {GOLD_NLE}
        pool.append([ts, d.get('quan', 1), False])
    ty = tq = 0
    for otyp, q in truth:
        best = None
        for p in pool:
            if not p[2] and otyp in p[0]:
                if p[1] == q:
                    best = p
                    break
                best = best or p
        if best is not None:
            best[2] = True
            ty += 1
            tq += best[1] == q
    return ty, tq


def _armcls(ws):
    return tuple(sorted('armor' if w in ARMOR_SLOTS else w for w in ws))


STATUS_FIELDS = ('str', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'hd',
                 'exp', 'score', 'gold', 'depth', 'turn', 'hunger', 'enc', 'conds')


def cmp_status(st, turn, bl, polyd, opts):
    out = {}
    out['str'] = (st.get('st_raw'), bl['strength'])
    for a, b in (('dx', 'dexterity'), ('co', 'constitution'), ('in', 'intelligence'), ('wi', 'wisdom'),
                 ('ch', 'charisma'), ('hp', 'hitpoints'), ('hpmax', 'max_hitpoints'), ('pw', 'energy'),
                 ('pwmax', 'max_energy'), ('ac', 'armor_class'), ('gold', 'gold')):
        out[a] = (st.get(a), bl[b])
    out['align'] = (S.ALIGN_INDEX.get(st.get('align'), 'none'), bl['alignment'])
    if polyd:
        out['hd'] = (st.get('hd'), bl['monster_level'])
    else:
        out['xl'] = (st.get('xl'), bl['experience_level'])
        if opts['showexp']:
            out['exp'] = (st.get('exp'), bl['experience_points'])
    if opts['showscore']:
        out['score'] = (st.get('score'), bl['score'])
    if st.get('depth') is not None:
        out['depth'] = (st.get('depth'), bl['depth'])
    elif st.get('home') is not None:
        out['depth'] = (st.get('home'), bl['level_number'])
    else:
        out['depth'] = (st.get('dungeon'), bl['depth'])
    out['turn'] = (turn, bl['time'])
    out['hunger'] = (S.HUNGER_INDEX.get(st.get('hunger'), 'none'), bl['hunger_state'])
    out['enc'] = (S.ENC_INDEX.get(st.get('enc'), 'none'), bl['carrying_capacity'])
    out['conds'] = (S.cond_mask(st.get('conds')), bl['condition'])
    return out


# ---------------------------------------------------------------- one game

def lag_bucket(dt):
    if dt <= 0:
        return '0'
    if dt <= 1:
        return '1'
    if dt <= 10:
        return '2-10'
    if dt <= 100:
        return '11-100'
    return '101+'


def run_one(args):
    d, name, nex = args
    tier = os.path.basename(d)
    fam = family(tier, name)
    cells = collections.defaultdict(collections.Counter)
    ex = collections.defaultdict(list)
    exn = collections.Counter()

    def example(kind, x):
        exn[kind] += 1
        n = exn[kind]
        if len(ex[kind]) < nex and (n <= 2 or n % 211 == 0):
            ex[kind].append(x)
    t0 = time.time()
    try:
        tru = Truth(os.path.join(d, name + '.state.jsonl.gz'))
        t1 = time.time()
        del LISTED[:]
        g = F.process(os.path.join(d, name + '.nao.ttyrec.bz2'))
        t15 = time.time()
        tl = track(g, wizard=(tier == 'late'))
        t2 = time.time()
    except Exception:
        import traceback
        return name, None, traceback.format_exc()
    opts = tru.head['options']
    o = {'showexp': 'showexp' in opts and '!showexp' not in opts,
         'showscore': 'showscore' in opts and '!showscore' not in opts}
    gains = gain_events(tru, g.messages)
    keep = None
    if SNAP:
        assert all(r.get('type', 'turn') == 'turn' for r in tl.rows)
        keep = {}
        for kind, _, i in snap_points(tl.rows):
            keep.setdefault(i, set()).add(kind)
    lf = [x[0] for x in LISTED]
    t3 = time.time()
    inv_k, props_k, cond_k, disco_k = [], {}, {}, {}
    prev_t, prev_k = {}, {}
    prev_tp = {}
    open_ev = {}
    scored = 0
    skipped = collections.Counter()
    last_si = None
    for ri, r in enumerate(tl.rows):
        if 'inv' in r:
            inv_k = r['inv']
        if 'props' in r:
            props_k = r['props'].get('p', {})
        if 'conduct' in r:
            cond_k = r['conduct']
            disco_k = r.get('disco', disco_k)
        if keep is not None and ri not in keep:
            continue
        si = tru.at_frame(r['f'])
        if si < 0:
            skipped['pregame'] += 1
            continue
        if si >= tru.end:
            skipped['after_end'] += 1
            continue
        s = tru.st[si]
        if s['wiz']:
            skipped['wizard'] += 1
            continue
        scored += 1
        turn = s['turn']
        mid = s['wait'] != 'cmd'
        fam2 = fam if keep is None else fam + ('|end' if 'end' in keep[ri] else '|pt')
        cell = cells[(fam2 + (':mid' if mid else ''), dbin(s['depth']), tbin(turn))]
        cell['rows'] += 1
        cell['rows_wait:' + s['wait']] += 1
        # status as displayed
        stc = cmp_status(r['stats'], r['turn'], s['bl'], s['form'], o)
        allok = True
        for f_, (a, b) in stc.items():
            cell['st:n:' + f_] += 1
            if a == b:
                cell['st:ok:' + f_] += 1
            else:
                allok = False
                if a is None and f_ == 'score':
                    cell['st:unk:score'] += 1  # not readable from the screen (cut at the last column)
                    if s['wait'] == 'cmd':
                        cell['stc:unk:score'] += 1
                example('status:' + f_, (name, turn, s['wait'], a, b))
        cell['st:rows'] += 1
        if allok:
            cell['st:all_ok'] += 1
        allns = all(a == b for f_, (a, b) in stc.items() if f_ != 'score')
        if allns:
            cell['st:all_ok_noscore'] += 1
        if s['wait'] == 'cmd':
            cell['stc:rows'] += 1
            for f_, (a, b) in stc.items():
                cell['stc:n:' + f_] += 1
                if a == b:
                    cell['stc:ok:' + f_] += 1
            if allok:
                cell['stc:all_ok'] += 1
            if allns:
                cell['stc:all_ok_noscore'] += 1
        # inventory
        kd = {it['l']: (it.get('t'), it.get('q'), tuple(it.get('w') or ()), it.get('c'), it.get('k'),
                        1 if it.get('u') else 0) for it in inv_k}
        kin = {it['l']: it['in'] for it in inv_k if it.get('in') is not None}
        td = s['inv']
        letters = set(td) | set(kd)
        exact = True
        for l in letters:
            tt, kk = td.get(l), kd.get(l)
            ms = cmp_item(tt[:10] if tt else None, kk)
            cell.update(ms)
            for mname in ms:
                if mname.startswith('err:'):
                    exact = False
                    example(mname, (name, turn, l, tt[0] if tt else None, kk[0] if kk else None,
                                    kk[4] if kk else None))
            if 'txt:exact' not in ms:
                exact = False
        for l, tt in td.items():
            if tt[10] is None or not tt[10] or not HAS_NLE_OTYP:
                continue
            ki = kin.get(l)
            cell['cont:containers'] += 1
            cell['cont:true_stacks'] += len(tt[10])
            if ki is None:
                continue
            cell['cont:listed'] += 1
            cm = cmp_contents(tt[10], tuple(ki))
            cell['cont:type'] += cm[0]
            cell['cont:type_quan'] += cm[1]
            cell['cont:trk_stacks'] += len(ki)
            if cm[1] == len(tt[10]) == len(ki):
                cell['cont:exact'] += 1
        if set(td) == set(kd):
            cell['inv:letterset_exact'] += 1
        if exact:
            cell['inv:state_exact'] += 1
        # turns since the last full inventory listing the tracker read
        li = bisect.bisect_right(lf, r['f']) - 1
        sb = slbin(turn - LISTED[li][1]) if li >= 0 else 'never'
        cell['sl:%s:rows' % sb] += 1
        for l in letters:
            tt, kk = td.get(l), kd.get(l)
            if tt:
                cell['sl:%s:true' % sb] += 1
                if kk:
                    cell['sl:%s:both' % sb] += 1
                    if kk[0] == strip(tt[0]):
                        cell['sl:%s:exact' % sb] += 1
                    if kk[1] == tt[1]:
                        cell['sl:%s:quan' % sb] += 1
            if kk:
                cell['sl:%s:trk' % sb] += 1
        # properties
        tp = s['props']
        gs = gains[si]
        cats = {p: prop_category(p, v, gs, td, tru.objects) for p, v in tp.items()}
        for p, c in cats.items():
            cell['pr:true:' + c] += 1
            if p in props_k:
                cell['pr:hit:' + c] += 1
            else:
                cell['prmiss:%s:%s' % (c, p)] += 1
                example('prop_missed:' + c, (name, turn, p, tp[p]))
        for p, srcs in props_k.items():
            sc = trk_src_class(srcs)
            cell['pr:trk:' + sc] += 1
            if p in tp:
                cell['pr:trkok:' + sc] += 1
                if sc in ('level', 'outside', 'proof/enlight', 'form'):
                    if tp[p][0]:
                        cell['pr:trkok_intr:' + sc] += 1
            else:
                cell['prfalse:%s:%s' % (sc, p)] += 1
                example('prop_false:' + sc, (name, turn, p, srcs))
        # conduct counters (lower bounds by design)
        for nm, kv, tv in zip(('wishes', 'prayers', 'ate', 'read', 'polyself'),
                              (cond_k.get('wishes', 0), cond_k.get('prayers', 0), cond_k.get('ate', 0),
                               cond_k.get('read', 0), cond_k.get('polyself', 0)), s['cond']):
            cell['cd:n:' + nm] += 1
            if kv == tv:
                cell['cd:ok:' + nm] += 1
            elif kv < tv:
                cell['cd:low:' + nm] += 1
            else:
                cell['cd:high:' + nm] += 1
        # identified appearances
        for app, typ in disco_k.items():
            x = D.obj_lookup(typ)
            cell['disco:trk'] += 1
            if x is not None and any(nm == x['name'] and cs == x['cls'] and desc in app for nm, cs, desc in s['known']):
                cell['disco:ok'] += 1
            else:
                example('disco_wrong', (name, turn, app, typ))
        if mid:
            # mid-command waits: messages of the command may still be pending behind --More--; no lag bookkeeping
            continue
        # lag: per letter and field, turns from a true change until the tracker shows the new value
        cur_t, cur_k = {}, {}
        for l in letters:
            tt, kk = td.get(l), kd.get(l)
            cur_t[l] = _lagvals(tt[0] if tt else None, tt[1] if tt else None, tt[3] if tt else None, True)
            cur_k[l] = _lagvals(kk[0] if kk else None, kk[1] if kk else None, kk[2] if kk else None, False) \
                if kk else None
        for l in set(cur_t) | set(prev_t) | {x[0] for x in open_ev}:
            tv_new = cur_t.get(l, _ABSENT)
            tv_old = prev_t.get(l, _ABSENT)
            kv = cur_k.get(l) or _ABSENT
            if tv_new == tv_old and kv == (prev_k.get(l) or _ABSENT) and last_si is not None:
                continue
            for fi, fld in enumerate(LAG_FIELDS):
                a, b = tv_old[fi], tv_new[fi]
                key = (l, fld)
                if fld != 'present' and tv_new[0] is False:
                    if key in open_ev:
                        ev = open_ev.pop(key)
                        ev[3]['lag:%s:%s:superseded' % (fld, ev[2])] += 1
                    continue
                if a != b and last_si is not None:
                    if fld != 'present' and tv_old[0] is False:
                        pass
                    else:
                        if key in open_ev:
                            ev = open_ev.pop(key)
                            ev[3]['lag:%s:%s:superseded' % (fld, ev[2])] += 1
                        kind = ('add' if b else 'remove') if fld == 'present' else 'change'
                        open_ev[key] = (turn, ri, kind, cell)
                if key in open_ev and kv[fi] == b:
                    ev = open_ev.pop(key)
                    ev[3]['lag:%s:%s:%s' % (fld, ev[2], lag_bucket(turn - ev[0]))] += 1
                    ev[3]['lagsum:%s:%s' % (fld, ev[2])] += turn - ev[0]
        prev_t, prev_k = cur_t, cur_k
        # property lag
        tpk = set(tp)
        kpk = set(props_k)
        for p in tpk ^ set(prev_tp):
            key = ('prop', p)
            if last_si is None:
                break
            if key in open_ev:
                ev = open_ev.pop(key)
                ev[3]['lag:prop:%s:superseded' % ev[2]] += 1
            kind = ('gain:' + cats[p]) if p in tpk else ('loss:' + prev_tp[p])
            open_ev[key] = (turn, ri, kind, cell)
        for key in [x for x in open_ev if x[0] == 'prop']:
            p = key[1]
            if (p in tpk) == (p in kpk):
                ev = open_ev.pop(key)
                ev[3]['lag:prop:%s:%s' % (ev[2], lag_bucket(turn - ev[0]))] += 1
        prev_tp = cats
        last_si = si
    for key, ev in open_ev.items():
        fld = 'prop' if key[0] == 'prop' else key[1]
        ev[3]['lag:%s:%s:never' % (fld, ev[2])] += 1
    t4 = time.time()
    rt = {'name': name, 'family': fam, 'frames': tl.header['frames'], 'rows': len(tl.rows), 'scored': scored,
          'skipped': dict(skipped), 'states': len(tru.st), 'turns': tru.st[-1]['turn'] if tru.st else 0,
          'sec_frames': round(t15 - t1, 3), 'sec_state': tl.summary['sec']['state'],
          'sec_load_truth': round(t1 - t0, 3), 'sec_score': round(t4 - t2, 3),
          'bytes': os.path.getsize(os.path.join(d, name + '.nao.ttyrec.bz2'))}
    return name, ([[list(k), dict(v)] for k, v in cells.items()], dict(ex), dict(exn), rt), None


_ABSENT = (False, None, None, None, None, None, None)
LISTED = []
_orig_listing = TS.Tracker._listing


def _listing_hook(self, w, inv_items):
    if self.ctx.get('ended') is None:
        LISTED.append((self.f, self.turn))
    return _orig_listing(self, w, inv_items)


TS.Tracker._listing = _listing_hook


def slbin(dt):
    for hi, lab in ((0, '0'), (10, '1-10'), (100, '11-100'), (1000, '101-1000')):
        if dt <= hi:
            return lab
    return '1000+'


def _lagvals(text, q, w, truth):
    if text is None and q is None and w is None:
        return _ABSENT
    if not text:
        return (True, None, None, q, None, None, tuple(sorted(w or ())))
    d = parse(text)
    ws = tuple(sorted(w or ()))
    return (True, strip(text), bkey(text), q, d.get('buc'), d.get('spe'), ws)


def games(corpus, limit):
    out = []
    for t in ('early', 'mid', 'late'):
        dd = os.path.join(ROOT, corpus, t)
        names = sorted(os.path.basename(p)[:-len('.state.jsonl.gz')] for p in glob.glob(dd + '/*.state.jsonl.gz'))
        if limit:
            step = max(1, len(names) // limit)
            names = names[::step][:limit]
        out += [(dd, n) for n in names]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default='data/corpus')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--jobs', type=int, default=24)
    ap.add_argument('--examples', type=int, default=6)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    gl = [(dd, n, a.examples) for dd, n in games(a.corpus, a.limit)]
    # longest first so the pool drains evenly
    gl.sort(key=lambda x: -os.path.getsize(os.path.join(x[0], x[1] + '.state.jsonl.gz')))
    cells = collections.defaultdict(collections.Counter)
    ex = collections.defaultdict(list)
    exn = collections.Counter()
    rts, errs = [], []
    t0 = time.time()
    with mp.Pool(a.jobs, initializer=os.nice, initargs=(10,)) as pool:
        for i, (name, res, err) in enumerate(pool.imap_unordered(run_one, gl, chunksize=1)):
            if err:
                errs.append((name, err))
                print('ERROR', name, err.splitlines()[-1], file=sys.stderr)
                continue
            cl, e, en, rt = res
            for k, v in cl:
                cells[tuple(k)].update(v)
            for k, v in e.items():
                if len(ex[k]) < 3 * a.examples:
                    ex[k].extend(v[:2])
            exn.update(en)
            rts.append(rt)
            if (i + 1) % 50 == 0:
                print('%d/%d games, %.0f s' % (i + 1, len(gl), time.time() - t0), file=sys.stderr)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump({'corpus': a.corpus, 'cells': [[list(k), dict(v)] for k, v in cells.items()], 'examples': ex,
               'example_counts': exn, 'runtime': rts, 'errors': errs, 'wall': round(time.time() - t0, 1)},
              open(a.out, 'w'))
    print('games %d errors %d wall %.0f s' % (len(rts), len(errs), time.time() - t0), file=sys.stderr)


if __name__ == '__main__':
    main()
