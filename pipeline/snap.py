# snap.py: compact snapshots of a tracked game at the profile points: first arrival at each new maximum depth, at each
# (branch, level) and each branch; turn checkpoints; experience levels; end of game. Items are canonicalised with the
# tracker's own parser (doname): class, singular base name, NLE object number when the name is an identified type. An
# unidentified item also gets the type it turned out to be later in the game where the recording shows it (identities).
import sys
import os
import re
import paths
from tracker import doname

TURNS = (1000, 2000, 5000, 10000, 20000, 30000, 50000, 100000)
STATS = ('st', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'gold', 'depth',
         'dungeon', 'hunger', 'enc', 'conds', 'loc', 'home', 'branch', 'special', 'lv')
_item_cache = {}
_in_cache = {}


def prefix(d):
    """the words before the enchantment that change the object (objnam.c doname), as a wish takes them"""
    w = ['greased'] * bool(d.get('greased')) + ['poisoned'] * bool(d.get('poisoned'))
    for k in ('eros1', 'eros2'):
        if d.get(k):
            w.append(('', 'very ', 'thoroughly ')[min(d[k], 3) - 1] + d[k + '_word'])
    w += [d['proof']] if d.get('proof') else []
    w += ['diluted'] * bool(d.get('diluted'))
    return ' '.join(w) or None


def canon(it):
    t = it.get('t')
    c = _item_cache.get(t) if t else {}
    if c is None:
        d = doname.parse(t)
        if d.get('base', '').endswith(' called'):  # a call label cut off at the screen edge
            d['base'] = d['base'][:-7]
        if d.get('base') and ' with text "' in d['base']:
            d['base'] = d['base'].split(' with text "')[0]  # objnam.c: a T-shirt's slogan, shown once the game is over
        base = doname.base_key(d)[0] if d.get('base') else None
        otyp = doname.nle_otyp(d['base']) if d.get('base') else None
        c = {'base': base, 'otyp': otyp, 'buc': d.get('buc'), 'spe': d.get('spe'), 'chg': d.get('charges'),
             'named': d.get('named'), 'called': d.get('called'), 'pre': prefix(d)}
        if len(_item_cache) < 200000:
            _item_cache[t] = c
    out = {'l': it['l'], 'cls': it['c'], 'q': it['q'], **{k: v for k, v in c.items() if v is not None}}
    if it.get('w'):
        out['worn'] = it['w']
    for k in ('k', 'u', 'qu', 'id', 'cut'):
        if it.get(k):
            out[k] = it[k]
    if it.get('in') is not None:
        out['n_in'] = len(it['in'])
        nest = {int(j): v for j, v in (it.get('nest') or {}).items()}  # a JSON round trip makes the positions strings
        out['in'] = [canon_in(x, nest.get(j)) for j, x in enumerate(it['in'])]
        if it.get('in_partial'):
            out['in_partial'] = 1
    if it.get('in_seen'):
        out['in_seen'] = it['in_seen']  # [count the name last showed, items held then, turn]
    return out


def canon_in(t, inside=None):
    """an item inside a container (the tracker holds its text only); inside: the texts in it when it is a container"""
    c = _in_cache.get(t)
    if c is None:
        d = doname.parse(t)
        base = doname.base_key(d)[0] if d.get('base') else None
        c = {'cls': doname.classify(d['base']) if d.get('base') else None, 'q': d.get('quan', 1), 'base': base,
             'otyp': doname.nle_otyp(d['base']) if d.get('base') else None, 'buc': d.get('buc'), 'spe': d.get('spe'),
             'chg': d.get('charges'), 'named': d.get('named'), 'called': d.get('called'), 'pre': prefix(d)}
        c = {k: v for k, v in c.items() if v is not None}
        if len(_in_cache) < 200000:
            _in_cache[t] = c
    if inside is None:
        return c
    return dict(c, **{'in': [canon_in(x) for x in inside]})


_pp_cache = {}


def _pp(t):
    """(singular base, call label, object table entry when the name is one type, class) of an item text"""
    c = _pp_cache.get(t)
    if c is None:
        d = doname.parse(t)
        base = doname.base_key(d)[0] if d.get('base') else None
        c = (base, d.get('called'), doname.obj_lookup(base), doname.classify(base)) if base else (None, None, None, None)
        if len(_pp_cache) < 400000:
            _pp_cache[t] = c
    return c


SLIME_MOLD = doname.nle_otyp('slime mold')
_GENERIC = {'wand': '/', 'ring': '=', 'potion': '!', 'scroll': '?', 'spellbook': '+', 'amulet': '"'}
_ARMOR = {'pair of boots': 'boots', 'pair of gloves': 'gloves', 'cloak': 'cloak', 'helmet': 'helm', 'shield': 'shield', 'armor': 'suit'}
_KIND = re.compile(r'^(?:[\w-]+ of )|(?: (?:lamp|whistle|boots|gloves|horn|harp|flute|drum|candle|sack|cloak|helmet))$|(?<=\w{4})stone$')
_cand_cache = {}


def _cands(base):
    """the object types an unidentified display base can be. objnam.c xname shows a type the hero has called as the bare
    class word ('wand called dig', 'pair of boots called speed', 'stone called luck'), so that base stands for the whole
    class or kind; a fixed description stands for the types sharing it; () when the base says nothing."""
    c = _cand_cache.get(base)
    if c is None:
        O = doname.objdata()['objects']
        if base in _GENERIC:
            c = [x for x in O if x['cls'] == _GENERIC[base] and x['name']]
        elif base in _ARMOR:
            c = [x for x in O if x['cls'] == '[' and x.get('armcat') == _ARMOR[base]]
        elif base in ('stone', 'gem'):
            c = [x for x in O if x['cls'] == '*' and x['name'] and (x['desc'] == 'gray') == (base == 'stone') and x['name'] != 'rock']
        else:
            c = doname.types_for(base)
        c = _cand_cache[base] = tuple(c)
    return c


def _names(x):
    """lower-case names a player would write for a type: its name, the name with its class, and the part that tells it
    from the others of its kind ('holding', 'magic', 'luck', 'jumping', 'magic resistance')"""
    ns = {x['name'].lower(), doname.full_name(x).lower()}
    for n in list(ns):
        ns.add(_KIND.sub('', n).strip())
    ns.discard('')
    return ns


def label_type(base, called):
    """the object type a call label names, or None. A label is the player's own note; it is read only when it names one
    type of the item's kind exactly, by an unambiguous stem (4 or more letters: 'tele' on a wand, 'regenerate') or by the
    initials of the name ('boh', 'sm', 'mr'). Labels that hedge ('?', '/', 'not', a leading '!') are left alone."""
    cands = _cands(base) if called else ()
    lab = (called or '').lower().strip()
    if len(cands) < 2 or re.search(r"[?/]|\b(?:not?|non|or|maybe)\b|!\w", lab):
        return None
    lab = re.sub(r"[^a-z ]", '', lab).strip()
    if len(lab) < 2:
        return None
    names = [(x, _names(x)) for x in cands]
    hit = [x for x, ns in names if lab in ns]
    if not hit and len(lab) >= 4:
        def stem(n):
            k = 0
            while k < min(len(n), len(lab)) and n[k] == lab[k]:
                k += 1
            return k == len(lab) or (k >= 5 and k >= 0.75 * max(len(n), len(lab)))
        hit = [x for x, ns in names if any(stem(n) for n in ns)]
    if not hit and ' ' not in lab and len(lab) <= 5:
        ini = lambda n: ''.join(w[0] for w in n.split())
        hit = [x for x, ns in names if lab in {ini(n) for n in ns if ' ' in n}]
    return (doname.full_name(hit[0]), hit[0].get('nle_otyp')) if len(hit) == 1 else None


def _ikey(base, called):
    """what an unidentified name can be resolved under for the whole game: a call label (it belongs to the object type) or
    a shuffled appearance (one type per game). A fixed description several types share ('bag', 'lamp', 'gray stone') has no
    key: two such items can be different types."""
    if called:
        return f'called:{base}:{called}'
    ts = doname.types_for(base) if base else ()
    return base if len(ts) > 1 and all(y.get('shuffle') is not None for y in ts) else None


RULES = 3  # identities(): 1 = the type was not already shown identified, 2 = the key is not shown again afterwards


def _is_named(base, x):
    """the text is the type's identified name, not an appearance only that type has ('unlabeled scroll', 'clear potion')"""
    if x is None:
        return False
    o, b = doname.objdata(), doname.singular(base)
    c = o['by_desc'].get(b)
    return not (c and len(c) == 1 and b not in o['by_name'])


def identities(rows, final=None, disco=None):
    """what unidentified items turn out to be, from the game's own later frames. final: the identified inventory shown
    when the game ends ([{'letter', 'text'}]: the recording's disclosure, or a dumplog's list), taken as one more listing.
    Returns (obj, keys). obj[j][letter] = (name, NLE object number) for the j-th inventory row: the item at that letter
    shows that type later, with the letter held by an item of its class in every row between, and the appearance is one
    that type can have. A later name at the same letter is an identification only if it could not be anything else: an
    item dipped, blanked, polymorphed or swapped for another keeps the letter too. So the type must not have been shown
    under its identified name by then (an identified type never shows an appearance or a call label), and the call label
    or shuffled appearance must not be shown again once the letter has the name (identifying a type renames every item of
    it). keys: call label or shuffled appearance -> the same pair, where every such change in the game names one type;
    the tracker's own appearance -> type discoveries (disco) fill in the rest."""
    invrows = [[(it.get('l'), it.get('t'), it.get('c')) for it in r['inv'] if it.get('t') and it.get('l')]
               for r in rows if 'inv' in r]
    n_rows = len(invrows)
    if final:
        invrows.append([(x['letter'], x['text'], None) for x in final if x.get('text') and x.get('letter')])
    named, key_last, seen = [], {}, set()
    for j, row in enumerate(invrows[:n_rows]):
        for l, t, c in row:
            base, called, x, cls = _pp(t)
            if base is None:
                continue
            if x is None:
                k = _ikey(base, called)
                if k:
                    key_last[k] = j
            elif _is_named(base, x):
                seen.add(x.get('nle_otyp'))
        named.append(frozenset(seen))
    obj, votes, nxt = [None] * len(invrows), {}, {}
    for j in range(len(invrows) - 1, -1, -1):
        cur, out = {}, {}
        for l, t, c in invrows[j]:
            base, called, x, cls = _pp(t)
            if base is None:
                continue
            c = c or cls
            if x is not None:
                cur[l] = (c, (base, x.get('nle_otyp')), x, True, j if _is_named(base, x) else -1)
                continue
            n, ident = nxt.get(l), None
            if n is not None and n[1] is not None and (c is None or n[0] is None or c == n[0]):
                ts = _cands(base)
                if not ts or n[2] in ts:
                    ident = n[1]
            k = _ikey(base, called)
            if ident and RULES & 1 and j < n_rows and ident[1] in named[j]:
                ident = None
            if ident and RULES & 2 and ((called and n[4] < 0) or (k and 0 <= n[4] < n_rows and key_last.get(k, -1) >= n[4])):
                ident = None
            cur[l] = (c, ident, n[2] if ident else None, False, n[4] if ident else -1)
            if ident:
                out[l] = ident
                if k and n[3]:
                    votes.setdefault(k, set()).add(ident)
        obj[j], nxt = out, cur
    keys = {k: next(iter(v)) for k, v in votes.items() if len(v) == 1}
    identities.votes = dict(keys)
    for ap, name in (disco or {}).items():
        x = doname.obj_lookup(name) if name else None
        if x is not None and ap not in votes and _ikey(ap, None):
            keys[ap] = (doname.singular(name), x.get('nle_otyp'))
    return obj[:n_rows], keys


def _resolve(out, ident, keys, fruit=()):
    """the type an unidentified item is ('id', 'id_otyp', and where from in 'id_src'): its own later name ('item'), else
    its call label's or shuffled appearance's ('key'), else the type its call label names (label_type, 'label'), else the
    tracker's end-of-game annotation by appearance alone (reconcile.annotate, 'end'). 'id_known' marks a type the hero's
    own label already names. A name on the game's fruit list is the hero's named fruit (a slime mold)."""
    if out.get('otyp') is not None or not out.get('base'):
        return out
    if out['base'] in fruit:
        return dict(out, otyp=SLIME_MOLD, cls='%')
    src, lab = 'item', label_type(out['base'], out.get('called'))
    if ident is None:
        ident, src = keys.get(_ikey(out['base'], out.get('called'))), 'key'
    if ident is None:
        ident, src = lab, 'label'
    if ident is None and out.get('id'):
        ident, src = (out['id'], doname.nle_otyp(out['id'])), 'end'
    if ident is None:
        return out
    return dict(out, id=ident[0], id_otyp=ident[1], id_src=src, **({'id_known': 1} if lab and lab[1] == ident[1] else {}))


def _resolve_in(lst, keys, fruit):
    return [dict(_resolve(x, None, keys, fruit), **({'in': _resolve_in(x['in'], keys, fruit)} if x.get('in') else {})) for x in lst]


def _resolved(it, ident, keys, fruit):
    out = _resolve(canon(it), ident, keys, fruit)
    if out.get('in'):
        out['in'] = _resolve_in(out['in'], keys, fruit)
    return out


def fruits(rows):
    """the names the game's fruit went by (the fruit option; objnam.c shows a slime mold under it): what the inventory
    lists under Comestibles that is no object, corpse, egg or tin"""
    out = set()
    for r in rows:
        for it in r.get('inv') or ():
            if it.get('c') == '%' and it.get('t'):
                base, called, x, cls = _pp(it['t'])
                if base and x is None and cls is None and not base.startswith('('):
                    out.add(base)
    return out


def points(rows):
    """[(kind, value, row index)]: the profile points of a timeline's turn rows, in row order"""
    out = []
    maxdepth, maxxl, ti = 0, 0, 0
    levels, branches, specials = set(), set(), set()
    for i, r in enumerate(rows):
        st = r.get('stats') or {}
        d, dn, xl, turn = st.get('depth'), st.get('branch') or st.get('dungeon'), st.get('xl'), r.get('turn')
        sp = st.get('special')
        if sp and sp not in specials:  # first arrival at a special level (tracker levels.py)
            specials.add(sp)
            out.append(('special', sp, i))
        if isinstance(d, int) and d > maxdepth:
            for dd in range(maxdepth + 1, d + 1):
                out.append(('maxdepth', dd, i))
            maxdepth = d
        if isinstance(d, int) and dn and (dn, d) not in levels:
            levels.add((dn, d))
            out.append(('level', f'{dn}:{d}', i))
        if dn and dn not in branches:
            branches.add(dn)
            out.append(('branch', dn, i))
        if isinstance(xl, int) and xl > maxxl:
            for L in range(maxxl + 1, xl + 1):
                out.append(('xl', L, i))
            maxxl = xl
        if isinstance(turn, int):
            while ti < len(TURNS) and turn >= TURNS[ti]:
                out.append(('turn', TURNS[ti], i))
                ti += 1
    if rows:
        out.append(('end', None, len(rows) - 1))
    return out


def lucks(rows, sm, game, by_row):
    """{(session, turn): u.uluck without the day's moon or Friday adjustment} at the snapshot rows (tracker luck.py)"""
    obs = sm.get('luck_obs')
    if obs is None:
        return {}
    from tracker import luck as L
    al = next((r['stats']['align'][:3] for r in reversed(rows) if (r.get('stats') or {}).get('align')), game.get('align0'))
    at = sorted({(rows[i].get('s') or 0, rows[i]['turn']) for i in by_row if isinstance(rows[i].get('turn'), int)})
    stops = L.account(obs, rows, align=al, at=at)[2]
    return {k: max(-10, min(10, v['uluck'] - v.get('base', 0))) for k, v in zip(at, stops) if v}


def piety(rows, sm, game, by_row):
    """{(session, turn): {'record', 'record_known', 'prayer', 'anger'}} at the snapshot rows: the alignment record, whether
    nothing has emptied it lately, the prayer timeout and whether the god is angry (tracker piety.py)"""
    obs = sm.get('luck_obs')
    if obs is None:
        return {}
    from tracker import luck as L, piety as PI
    al = next((r['stats']['align'][:3] for r in reversed(rows) if (r.get('stats') or {}).get('align')), game.get('align0'))
    at = sorted({(rows[i].get('s') or 0, rows[i]['turn']) for i in by_row if isinstance(rows[i].get('turn'), int)})
    stops = PI.account(L.readings(obs), chaotic=al == 'Cha', at=at)[1]
    return {k: {'record': v['record'], 'record_known': v['known'], 'prayer': v['timeout'], 'anger': v['anger']}
            for k, v in zip(at, stops) if v}


BAG_MIS = 20  # health(): the bags' shown counts may differ from the tracked lists by this % of the stacks shown. Above it
# the end-of-game dump disagrees on half the bag stacks (45% dev, 52% held-out; 6-8% below it): 354 games, 2026-11-27


def health(rec):
    """what the snapshot itself says of how far to trust it, no dump needed. flags: the reasons to leave it out of a
    start-state library (empty: use it).
    no listing: the pack was never shown in full, so it is the starting kit and the messages alone;
    bag count: a bag's name says how many stacks it holds, and the tracked lists are off by more than BAG_MIS %;
    god angry, alignment unsettled: a state the builder cannot set, or one known only as a bound.
    stale: turns since the pack was last shown in full (kept for a stricter cut; carried stacks go wrong at 0.5% under 200
    turns and 4-6% past 500)"""
    seen = [it['in_seen'] for it in rec.get('inv') or () if it.get('in_seen') and isinstance(it['in_seen'][0], int)]
    shown, mis = sum(x[0] for x in seen), sum(abs(x[0] - (x[1] or 0)) for x in seen)
    flags = []
    if rec.get('ll') is None:
        flags.append('no listing')
    if 100 * mis > BAG_MIS * shown:
        flags.append('bag count')
    if rec.get('anger'):
        flags.append('god angry')
    if rec.get('record_known') is False:
        flags.append('alignment unsettled')
    return {'stale': None if rec.get('ll') is None or rec.get('turn') is None else rec['turn'] - rec['ll'],
            'bag_shown': shown, 'bag_mis': mis, 'flags': flags}


def states(tl, game, final=None, every=False):
    """(marks, state) at each profile point of a timeline, or with every at each of its turn rows: marks is the row's
    points [(kind, value)], state the hero there (stats, inventory with the types later learned, properties, conduct,
    Luck, alignment record, prayer timeout, genocides, health). final: an identified end-of-game inventory to use in
    place of the recording's own (identities)"""
    rows = [r for r in tl.rows if r.get('type', 'turn') == 'turn']
    by_row = {}
    for kind, val, i in points(rows):
        by_row.setdefault(i, []).append((kind, val))
    marks = by_row
    if every:
        by_row = dict.fromkeys(range(len(rows)))
    inv, props, conduct = [], {}, {}
    sm = getattr(tl, 'summary', None) or {}
    if final is None:
        final = sm.get('final_identified') or [{'letter': l, 'text': t}
                                               for l, t in ((sm.get('reconcile') or {}).get('true_names') or {}).items()]
    obj, keys = identities(rows, final, sm.get('disco'))
    fruit = fruits(rows)
    luck = lucks(rows, sm, game, by_row)
    pi = piety(rows, sm, game, by_row)
    from tracker import piety as PI
    j, res, resj = -1, None, None
    unrec, seen_s, seen_t = 0, None, 1  # game turns so far that no recording covers (before the first, between two)
    for i, r in enumerate(rows):
        if isinstance(r.get('turn'), int):
            if r.get('s', 0) != seen_s:
                unrec, seen_s = unrec + max(0, r['turn'] - seen_t), r.get('s', 0)
            seen_t = max(seen_t, r['turn'])
        if 'inv' in r:
            inv = r['inv']
            j += 1
        if 'props' in r:
            props = r['props']
        if 'conduct' in r:
            conduct = r['conduct']
        if i in by_row:
            st = r.get('stats') or {}
            base = {'turn': r.get('turn'), 's': r.get('s', 0), 'stats': {k: st[k] for k in STATS if st.get(k) is not None},
                    'luck': luck.get((r.get('s') or 0, r.get('turn'))), 'unrec': unrec,
                    'props': props, 'conduct': conduct, 'll': r.get('ll'),
                    'inv': res if resj == j else [_resolved(x, (obj[j] or {}).get(x.get('l')) if j >= 0 else None, keys, fruit)
                                                  for x in inv]}
            res, resj = base['inv'], j
            base.update(pi.get((base['s'], base['turn'])) or {})
            base['genocided'] = PI.genocided(sm.get('luck_obs') or (), upto=(base['s'], (base['turn'] or 0) + 1))
            base['health'] = health(base)
            yield marks.get(i, []), base


def snapshots(tl, game, final=None):
    """game: dict of per-game fields copied into every snapshot (gameid, version, role, ...); final as in states"""
    out = []
    for marks, base in states(tl, game, final):
        for kind, val in marks:
            rec = dict(game)
            rec.update({'pt': kind, 'pv': val})
            rec.update(base)
            out.append(rec)
    return out
