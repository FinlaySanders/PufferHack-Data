"""End-of-game reconciliation of the tracked state with a NAO dumplog (tracker/dumplog.py): final status lines,
inventory (letters, types, counts, BUC, enchantment, worn state), Final Attributes and conduct. The dumplog lists
the inventory fully identified (DYWYPI), so it also gives the true type of every appearance still carried; those
identities are applied back to the timeline by annotate()."""
import re

from . import doname as D
from . import dumplog as DL
from . import props as P
from . import status as S

STATUS_FIELDS = ('st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp',
                 'hd', 'gold', 'depth', 'loc', 'turn', 'hunger', 'enc')


def _type_relation(tb, db):
    """tracker display base vs dumplog (identified) base -> same | appearance | called | partial | named | mismatch"""
    ts, ds = D.singular(tb['base']), D.singular(db['base'])
    if ts == ds:
        return 'same'
    if tb.get('called'):
        return 'called'
    true = D.obj_lookup(ds)
    for x in D.types_for(tb['base']):
        if true is not None and x['otyp'] == true['otyp']:
            return 'appearance'
    if ds.startswith(ts) or ts in ds:
        return 'partial'
    nm = db.get('named')
    if nm and tb.get('named') == nm:
        return 'named'
    return 'mismatch'


def reconcile(tr, tl, dumplog):
    d = DL.load(dumplog) if isinstance(dumplog, str) else dumplog
    out = {'dumplog': dumplog if isinstance(dumplog, str) else None, 'version': d.get('version')}
    final = tl.rows[-1] if tl.rows else None
    moves = d.get('moves')
    ft = final['turn'] if final else None
    out['final_turn'] = ft
    out['dumplog_moves'] = moves
    out['complete'] = bool(ft is not None and moves is not None and abs(ft - moves) <= 1)
    st = S.parse(d['status']) if d.get('status') else {}
    ts = dict(final['stats']) if final else {}
    if final:
        ts['turn'] = final['turn']
    cmp = {}
    for k in STATUS_FIELDS:
        if k in st or k in ts:
            cmp[k] = (ts.get(k), st.get(k))
    out['status'] = {'fields': len(cmp), 'equal': sum(1 for a, b in cmp.values() if a == b),
                     'diff': {k: v for k, v in cmp.items() if v[0] != v[1]}}
    dinv = {x['letter']: x for x in d.get('inventory', [])}
    tinv = {it['l']: it for it in tr.inv.values()}
    inv = {'dumplog_items': len(dinv), 'tracker_items': len(tinv), 'both': 0, 'missing': [], 'extra': [],
           'type': {}, 'type_mismatch': [], 'quan_equal': 0, 'quan_diff': [], 'buc_shown': 0, 'buc_equal': 0,
           'buc_conflict': [], 'spe_shown': 0, 'spe_equal': 0, 'spe_conflict': [], 'worn_equal': 0, 'worn_diff': []}
    identities = {}
    true_names = {}
    for l, x in dinv.items():
        dd = D.parse(x['text'])
        true_names[l] = D.strip_article(x['text'])
        it = tinv.get(l)
        if it is None:
            inv['missing'].append((l, x['text']))
            continue
        inv['both'] += 1
        if it.get('d') is None:
            inv['type']['placeholder'] = inv['type'].get('placeholder', 0) + 1
            continue
        td = it['d']
        rel = _type_relation(td, dd)
        inv['type'][rel] = inv['type'].get(rel, 0) + 1
        if rel == 'mismatch':
            inv['type_mismatch'].append((l, it['t'], x['text']))
        if rel == 'appearance':
            identities[D.singular(td['base'])] = D.singular(dd['base'])
        elif rel == 'called':
            identities['called:' + td['called']] = D.singular(dd['base'])
        if it.get('q') == dd['quan']:
            inv['quan_equal'] += 1
        else:
            inv['quan_diff'].append((l, it.get('q'), dd['quan']))
        if td.get('buc'):
            inv['buc_shown'] += 1
            # implicit_uncursed: an identified item shown without BUC is uncursed (objnam.c doname_base 1008-1028)
            if td['buc'] == (dd.get('buc') or 'uncursed'):
                inv['buc_equal'] += 1
            else:
                inv['buc_conflict'].append((l, it['t'], x['text']))
        if 'spe' in td:
            inv['spe_shown'] += 1
            if td['spe'] == dd.get('spe'):
                inv['spe_equal'] += 1
            else:
                inv['spe_conflict'].append((l, it['t'], x['text']))
        tw = sorted(_wclass(w) for w in it['w'])
        dw = sorted(_wclass(w) for w in dd.get('worn', []))
        if tw == dw:
            inv['worn_equal'] += 1
        else:
            inv['worn_diff'].append((l, it['t'], x['text']))
    for l, it in tinv.items():
        if l not in dinv:
            inv['extra'].append((l, it.get('t')))
    out['inventory'] = inv
    out['identities'] = identities
    out['true_names'] = true_names
    out['containers'] = d.get('containers', {})
    enl, pats = P.enl_map()
    dp = set()
    for sec in ('Final Attributes', 'Final Status'):
        for ln in d.get('attributes', {}).get(sec, []):
            p = P._enl_line(ln, enl, pats)
            if p:
                dp.add(p)
    rep = P.reported()
    tp = set(tr.props.rows_dict()) & rep
    out['props'] = {'dumplog': sorted(dp), 'tracker': sorted(tp), 'both': sorted(dp & tp),
                    'missed': sorted(dp - tp), 'extra': sorted(tp - dp), 'unreported': sorted(set(tr.props.rows_dict()) - rep)}
    # with the end-of-game identities, worn unidentified items give their extrinsics too
    ti = tp | (set(P.extrinsics_of([{'l': it['l'], 't': true_names.get(it['l']) or it.get('t'), 'w': it['w']}
                                     for it in tr.inv.values()])) & rep)
    out['props']['with_identities'] = {'both': len(dp & ti), 'missed': sorted(dp - ti), 'extra': sorted(ti - dp)}
    out['conduct'] = {'dumplog': d.get('conduct', []), 'tracker': dict(tr.conduct)}
    m = next((re.search(r'You used (\d+|no) wish', c) for c in d.get('conduct', []) if 'used' in c and 'wish' in c), None)
    if m:
        out['conduct']['wishes'] = (tr.conduct['wishes'], 0 if m.group(1) == 'no' else int(m.group(1)))
    elif any('never wished' in c for c in d.get('conduct', [])):
        out['conduct']['wishes'] = (tr.conduct['wishes'], 0)
    return out


def _wclass(w):
    return 'armor' if w in ('worn', 'armor', 'body', 'shield', 'helmet', 'gloves', 'boots', 'cloak', 'shirt',
                            'amulet', 'blindfold') else w


def annotate(rows, identities):
    """add 'id' (the true type from the end-of-game identities) to every row item showing that appearance"""
    if not identities:
        return 0
    n = 0
    for r in rows:
        for it in r.get('inv') or ():
            t = it.get('t')
            if not t:
                continue
            d = D.parse(t)
            key = 'called:' + d['called'] if d.get('called') else D.singular(d['base'])
            name = identities.get(key)
            if name and name != D.singular(d['base']):
                it['id'] = name
                n += 1
    return n
