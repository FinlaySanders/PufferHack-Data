"""Catalogue entries executed by their effect op (tracker/catalog.json): worn armor destroyed or dropped (do_wear.c
destroy_arm, polyself.c break_armor), item destruction (zap.c destroy_item), slot changes, enchantment changes,
shop payment, dilution, BUC uncertainty. Each op acts on the tracked inventory; the rest of the message rules live in
tracker/state.py."""
import functools
import json
import os
import re

from . import doname as D

IDS = ('destroy_item', 'break_armor_body', 'break_armor_cloak_tear', 'break_armor_cloak_off', 'break_armor_falls',
       'break_armor_unsupported', 'break_armor_shrink', 'break_armor_helm_through', 'break_armor_falls_to',
       'break_armor_gloves', 'break_armor_shield', 'break_armor_boots', 'break_armor_boots2', 'break_armor_shirt',
       'break_armor_seep_shirt', 'break_armor_small_shirt', 'destroy_cloak', 'destroy_body', 'destroy_shirt',
       'destroy_helm', 'destroy_gloves', 'destroy_boots', 'destroy_shield', 'lifesave_glow', 'charm_remove',
       'seduce_remove', 'seducer_takes_off', 'disenchant', 'cursed_cant_remove', 'tin_consume', 'tin_discard',
       'shop_bought', 'shop_bought_id', 'dip_dilute', 'dip_dilute_further', 'malignant_aura', 'remove_curse_ok',
       'not_wearing_amulet', 'not_wearing_armor', 'not_wearing_rings', 'not_wearing_anything', 'no_secondary',
       'no_second_weapon', 'no_ammo', 'no_ammo2', 'glib_weapon', 'glib_rings', 'amulet_vanishes',
       'amulet_disintegrates', 'enchant_weapon', 'enchant_armor', 'erode_item_destroyed', 'force_weapon_broke',
       'candle_consumed', 'oil_burnt_away', 'egg_hatch_pack', 'egg_hatch_pack_see', 'corpse_revive_pack',
       'corpse_writhes', 'break_wand', 'boh_explode', 'weld', 'welded_msg', 'drop_weapon_poly', 'enchant_armor_evap',
       'enchant_weapon_evap')
SLOT = {'helm': ['helmet'], 'body': ['body'], 'cloak': ['cloak'], 'shirt': ['shirt'], 'gloves': ['gloves'],
        'boots': ['boots'], 'shield': ['shield'], 'amulet': ['amulet'], 'weapon': ['weapon'],
        'swapweapon': ['swapweapon'], 'quiver': ['quiver'], 'body_or_cloak': ['cloak', 'body'],
        'helm_or_shield': ['helmet', 'shield'], 'armor': ['body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt',
                                                          'armor'],
        'rings': ['left_ring', 'right_ring'], 'rings_noncursed': ['left_ring', 'right_ring'], 'all': None}
_RULES = None


def rules():
    global _RULES
    if _RULES is None:
        cat = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'catalog.json')))
        _RULES = [(re.compile(e['regex']), e) for e in cat['entries'] if e['id'] in IDS]
    return _RULES


def _in_slot(tr, slots):
    out = []
    for it in tr.inv.values():
        if slots is None and it['w']:
            out.append(it['l'])
        elif slots and set(it['w']) & set(slots):
            out.append(it['l'])
    return out


def _by_name(tr, text, slots=None):
    text = re.sub(r'^(?:Your|The|your|the) ', '', text.strip())
    hits, _ = tr.find(text, xname=True)
    if slots:
        hs = [h for h in hits if set(tr.inv[h]['w']) & set(slots)]
        hits = hs or hits
    return hits


@functools.lru_cache(maxsize=1 << 16)
def _hits(text):
    return tuple((e, m) for rx, e in rules() for m in (rx.match(text),) if m)


def apply(tr, text):
    for e, m in _hits(text):
        if e['id'].startswith('break_armor') or e['id'] == 'drop_weapon_poly':
            pf = tr.ctx.get('poly_f')
            # polyself.c break_armor / drop_weapon run right after the form changes (one --More-- per line);
            # the texts are generic otherwise
            if pf is None or tr.f - pf > 12 or tr.turn > tr.ctx.get('poly_turn', tr.turn) + 1:
                continue
        _op(tr, e, m)
        return e['id']
    return None


def _op(tr, e, m):
    ef = e['effect']
    op = ef.get('op')
    g = {k: v for k, v in m.groupdict().items() if v}
    slots = SLOT.get(ef.get('slot'), [ef.get('slot')] if ef.get('slot') else None)
    if op == 'destroy_container_and_item':
        # bag of holding explosion (pickup.c:2231): the bag and everything in it are gone, and the item put in
        cc = tr.ctx.get('container')
        bag = cc[0] if cc is not None and cc[0] is not None and tr.f - cc[1] < 30 else None
        if bag is None:
            bags = [it['l'] for it in tr.inv.values() if it.get('d') and
                    D.singular(it['d']['base']) in ('bag of holding', 'bag')]
            bag = bags[0] if len(bags) == 1 else None
        if bag is not None:
            tr.remove(bag, e['id'])
        hits = _by_name(tr, g.get('item', ''))
        if hits:
            tr.remove(hits[0], e['id'], 1)
        return
    if op in ('equip', 'buc') and ef.get('slot') == 'weapon' or (op == 'buc' and ef.get('target') == 'uwep'):
        # a cursed weapon welds itself (wield.c:170, replaces the prinv): the selected item is wielded and cursed
        from .state import _set_wielded
        s = tr.sel
        l = None
        if op == 'equip' and s is not None and s['verb'] == 'wield':
            hs = [h for h in _by_name(tr, g.get('obj', ''), None) if h in s['cands']]
            hs = [h for h in hs if 'weapon' not in tr.inv[h]['w']] or hs  # newly wielded, not the old weapon
            l = s.get('letter') or (hs[0] if hs else None)
        if l is None:
            l = (_in_slot(tr, ['weapon']) or _by_name(tr, g.get('obj', '') or g.get('what', '')) or [None])[0]
        if l is not None:
            _set_wielded(tr, l, 'cursed')
        return
    if op == 'unequip_or_drop':
        for c in _in_slot(tr, ['weapon']):
            tr.remove(c, e['id'])  # polyself.c drop_weapon: dropped when the new form cannot hold it
        return
    if op in ('destroy_worn_armor', 'destroy_wielded'):
        what = g.get('your_obj') or g.get('obj') or ''
        sl = ['weapon'] if op == 'destroy_wielded' else SLOT['armor']
        hits = _by_name(tr, what, sl) or _in_slot(tr, sl)
        if hits:
            tr.remove(hits[0], e['id'])  # over-enchanted (read.c:1091-1098, wield.c:809-813)
        return
    if op in ('destroy_worn', 'drop_worn'):
        cands = _in_slot(tr, slots)
        if g.get('what') and len(cands) > 1:
            cands = _by_name(tr, g['what'], slots) or cands
        if ef.get('slot') == 'rings_noncursed':
            cands = [c for c in cands if (tr.inv[c].get('d') or {}).get('buc') != 'cursed']
        elif len(cands) > 1:
            cands = cands[:1]
        for c in cands:
            it = tr.inv.get(c)
            if ef.get('otyp') and it is not None and it.get('d') is not None:
                tr.learn_type(it['d']['base'], ef['otyp'], e['id'])
            tr.remove(c, e['id'])
        if e['id'] == 'break_armor_gloves' and 'weapon' in (g.get('rest') or ''):
            for c in _in_slot(tr, ['weapon']):
                tr.remove(c, e['id'])  # 'You drop your gloves and weapon!' (polyself.c break_armor)
    elif op == 'unequip' or op == 'worn_none':
        if ef.get('by') and g.get('what'):
            from .state import _unwear
            for c in (_by_name(tr, g['what']) or [])[:1]:
                _unwear(tr, c, live=False)
            return
        for c in _in_slot(tr, slots):
            it = tr.inv[c]
            it['w'] = [w for w in it['w'] if slots is not None and w not in slots]
            if slots is None:
                it['w'] = []
            tr._resfx(it)
            tr.inv_changed = True
    elif op == 'use_one':
        tgt = ef.get('target')
        if tgt == 'uwep':
            cands = _in_slot(tr, ['weapon'])
        elif tgt == 'tin':
            cands = []  # state.py h_tin: the tin being opened (eat.c context.tin), never the last selection
        elif tgt == 'lit_potion_of_oil':
            cands = [it['l'] for it in tr.inv.values() if it.get('d') and it['d'].get('lit') and it.get('c') == '!']
        else:
            cands = []
        if len(cands) == 1:
            tr.remove(cands[0], e['id'], 1)
    elif op in ('remove_by_yname', 'remove_by_cxname'):
        hits = _by_name(tr, g.get('obj') or g.get('what') or '')
        if hits:
            tr.remove(hits[0], e['id'], None if e['id'] == 'candle_consumed' else 1)
    elif op == 'destroy_count_by_xname':
        hits = _by_name(tr, g.get('xname', ''))
        if not hits:
            return
        l = hits[0]
        it = tr.inv[l]
        mult = g.get('mult')
        if mult in ('Your', 'All of your'):
            tr.remove(l, e['id'])
        elif mult == 'Both of your':
            tr.remove(l, e['id'], 2)
        else:
            tr.remove(l, e['id'], 1)
            if mult == 'Some of your' and l in tr.inv:
                tr.inv[l]['u'] = 1
    elif op == 'remove_one_of_class':
        want = ef.get('otyps') or []
        cands = [it['l'] for it in tr.inv.values() if it.get('d') and any(w in D.singular(it['d']['base']) for w in want)]
        if len(cands) == 1:
            tr.remove(cands[0], e['id'], 1)
        else:
            for c in cands:
                tr.inv[c]['u'] = 1
    elif op in ('enchant', 'enchant_wielded', 'enchant_worn_armor'):
        hits = _by_name(tr, g.get('obj', ''), ['weapon'] if op == 'enchant_wielded' else None)
        if not hits:
            return
        it = tr.inv[hits[0]]
        d = it.get('d')
        if d is None:
            return
        delta = ef.get('delta')
        if delta is None:
            black = 'black' in (g.get('color') or '') + (g.get('color2') or '')
            delta = None if g.get('dur') == 'while' else (-1 if black else 1)
        if 'spe' in d and delta is not None:
            d['spe'] += delta
            it['t'] = D.render(d)
            it['k'] = 'msg'
        else:
            it['u'] = 1
        tr.inv_changed = True
    elif op == 'buc' and ef.get('target') == 'selected':
        # only right after a take off / remove answer: with one worn item T and R ask no question (do_wear.c), and the
        # last selection belongs to another command
        from .ident import armed
        s = tr.sel
        if s is not None and s['verb'] in ('take off', 'remove') and armed(tr, s, 3) and s.get('letter') and \
                s['letter'] in tr.inv and tr.inv[s['letter']].get('d') is not None:
            it = tr.inv[s['letter']]
            it['d']['buc'] = ef['buc']
            it['t'] = D.render(it['d'])
            it['k'] = 'msg'
            tr.inv_changed = True
    elif op in ('buc_maybe_uncurse', 'buc_maybe_curse'):
        for it in tr.inv.values():
            if op == 'buc_maybe_curse' or (it.get('d') or {}).get('buc') == 'cursed':
                it['u'] = 1
        tr.inv_changed = True
    elif op == 'paid':
        item = g.get('item', '')
        hits = _by_name(tr, item)
        for h in hits[:1]:
            it = tr.inv[h]
            d = it.get('d')
            if d is not None:
                d['sfx'] = [x for x in d.get('sfx', []) if not x.startswith(('unpaid', 'contents'))]
                if not d['sfx']:
                    d.pop('sfx')
                d.pop('price_kind', None)
                d.pop('price', None)
                it['t'] = D.render(d)
                it['k'] = 'msg'
                tr.inv_changed = True
    elif op == 'water_damage':
        hits = _by_name(tr, g.get('obj', ''))
        for h in hits[:1]:
            it = tr.inv[h]
            if it.get('c') == '!' and it.get('d') is not None and g.get('verb', '').startswith('dilute'):
                it['d']['diluted'] = True
                it['t'] = D.render(it['d'])
                it['k'] = 'msg'
            else:
                it['u'] = 1
            tr.inv_changed = True
    elif op == 'otyp':
        for h in _by_name(tr, g.get('obj', ''))[:1]:
            tr.inv[h]['u'] = 1
            tr.inv_changed = True
