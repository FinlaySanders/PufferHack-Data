"""Messages that identify the object type the player just used (makeknown after an obvious effect). A rule fires
when the message follows a prompt for one of its verbs; the selected item's appearance then names that type. When
the selection is not yet known, the candidates whose appearance group cannot hold the type are ruled out, which can
settle the selection. Sources: potion.c peffects, read.c seffects, zap.c (zapnodir, buzz), do_wear.c (*_on)."""
import re

# (verbs, regex, type name, slot restriction for worn items)
_RULES = [
    (('drink',), r"^You feel better\.$", 'potion of healing', None),
    (('drink',), r"^You feel much better\.$", 'potion of extra healing', None),
    (('drink',), r"^You feel completely healed\.$", 'potion of full healing', None),
    (('drink',), r"^Ooph!  This tastes like liquid fire!", 'potion of booze', None),
    (('drink',), r"^Yecch!  This stuff tastes like poison\.", 'potion of sickness', None),
    (('drink',), r"^Huh, What\?  Where am I\?$", 'potion of confusion', None),
    (('drink',), r"^Oh wow!  Everything (?:looks|seems) so cosmic!$", 'potion of hallucination', None),
    (('drink',), r"^(?:Wow!  This makes you feel (?:great|good)!|Ulch!  This makes you feel mediocre!)$",
     'potion of restore ability', None),
    (('drink',), r"^A cloud of darkness falls upon you\.$", 'potion of blindness', None),
    (('drink',), r"^Gee!  All of a sudden, you can't see yourself\.$", 'potion of invisibility', None),
    (('drink',), r"^You are suddenly moving (?:much )?faster\.$", 'potion of speed', None),
    (('drink',), r"^You start to float in the air!$", 'potion of levitation', None),
    (('drink',), r"^(?:Magical energies course through your body\.|You feel lackluster\.)$", 'potion of gain energy',
     None),
    (('drink',), r"^You feel self-knowledgeable\.\.\.$", 'potion of enlightenment', None),
    (('drink',), r"^You fall asleep\.$", 'potion of sleeping', None),
    (('drink',), r"^Your feet are frozen to the .+!$", 'potion of paralysis', None),
    (('drink',), r"^This burns!$", 'potion of acid', None),
    (('drink',), r"^You rise up, through the ceiling!$", 'potion of gain level', None),
    (('read',), r"^A map coalesces in your mind!$", 'scroll of magic mapping', None),
    (('read',), r"^You are being punished for your misbehavior!$", 'scroll of punishment', None),
    (('read',), r"^Your .+ glows silver for (?:a moment|a while)\.$", 'scroll of enchant armor', None),
    (('read',), r"^Your .+ is covered by a (?:shimmering golden|mottled black) (?:shield|glow)!$",
     'scroll of enchant armor', None),
    (('read',), r"^Your .+ glows blue for (?:a moment|a while)\.$", 'scroll of enchant weapon', None),
    (('read',), r"^Your .+ (?:crumbles and turns to dust|turns to dust and (?:falls to the|is blown away)|"
                r"vanish(?:es)?|disintegrate|crumbles away|crumbles into tiny threads and falls apart)!?",
     'scroll of destroy armor', None),
    (('read',), r"^The scroll erupts in a tower of flame!$", 'scroll of fire', None),
    (('read',), r"^What monster do you want to genocide\?", 'scroll of genocide', None),
    (('read',), r"^Your hands begin to glow ", 'scroll of confuse monster', None),
    (('read',), r"^You hear (?:maniacal laughter|sad wailing) ", 'scroll of scare monster', None),
    (('read',), r"^A lit field surrounds you!$", 'scroll of light', None),
    (('read',), r"^(?:Who was that Maud person anyway\?|Thinking of Maud you forget everything else\.|"
                r"As your mind turns inward on itself, you forget everything else\.|"
                r"Your mind releases itself from mundane concerns\.)$", 'scroll of amnesia', None),
    (('read',), r"^The ceiling rumbles (?:above|around) you!$", 'scroll of earth', None),
    (('read',), r"^Where do you want to center the cloud\?", 'scroll of stinking cloud', None),
    (('read',), r"^You feel charged up!$", 'scroll of charging', None),
    (('zap',), r"^You feel self-knowledgeable\.\.\.$", 'wand of enlightenment', None),
    (('zap',), r"^For what do you wish\?", 'wand of wishing', None),
    (('zap',), r"^A lit field surrounds you!$", 'wand of light', None),
    (('zap',), r"^The bolt of fire ", 'wand of fire', None),
    (('zap',), r"^The bolt of cold ", 'wand of cold', None),
    (('zap',), r"^The bolt of lightning ", 'wand of lightning', None),
    (('zap',), r"^The sleep ray ", 'wand of sleep', None),
    (('zap',), r"^The death ray ", 'wand of death', None),
    (('zap',), r"^The magic missile ", 'wand of magic missile', None),
    (('zap',), r"^You (?:dig a pit in the|dig through|pierce|loosen a rock from)", 'wand of digging', None),
    (('zap',), r"^Boing!$", 'wand of striking', None),
    (('wear',), r"^You feel yourself speed up", 'speed boots', 'boots'),
    (('wear',), r"^You (?:walk very quietly|float imperceptibly)\.$", 'elven boots', 'boots'),
    (('wear',), r"^You start to float in the air!$", 'levitation boots', 'boots'),
    (('wear',), r"^Your mind oscillates ", 'helm of opposite alignment', 'helmet'),
    (('wear',), r"^You feel that monsters have difficulty pinpointing your location\.$", 'cloak of displacement',
     'cloak'),
    (('wear',), r"^Suddenly you can(?:'t| no longer) see yourself\.$", 'cloak of invisibility', 'cloak'),
    (('put on',), r"^You start to float in the air!$", 'ring of levitation', None),
    (('put on',), r"^Suddenly you can(?:'t| no longer) see yourself\.$", 'ring of invisibility', None),
    (('put on',), r"^It constricts your throat!$", 'amulet of strangulation', None),
    (('put on',), r"^You are suddenly very (?:feminine|masculine)!$", 'amulet of change', None),
]
RULES = [(set(v), re.compile(r), name, slot) for v, r, name, slot in _RULES]


_MZAP = re.compile(r'^(?:You hear a (?:nearby )?zap\.|(?!You ).+ zaps (?:a|an|the|her|his|its) .+!)$')


def _monster_zap(tr):
    m = tr.cur_msg
    i = m.get('_i') if m else None
    return bool(i and tr.msgs is not None and _MZAP.match(tr.msgs[i - 1]['text']))


def armed(tr, s, n=4):
    """a selection's identifying messages come right after its answer: within n messages, before another command
    (state.py _NEW_COMMAND) and, unless the action takes several turns (wearing), by the next turn"""
    if s is None or s.get('stale') or s.get('n_after', 99) > n:
        return False
    if s['verb'] not in ('wear', 'put on', 'take off') and tr.turn > s.get('turn', tr.turn) + 1:
        return False
    return True


def check(tr, text):
    """apply an identifying message to the current selection; returns the type name learned, or None"""
    s = tr.sel
    if not armed(tr, s):
        return None
    for verbs, rx, name, slot in RULES:
        if s['verb'] not in verbs or not rx.match(text):
            continue
        if s['verb'] == 'zap' and _monster_zap(tr):
            return None  # muse.c: '<mon> zaps a wand!' / 'You hear a nearby zap.' then its ray
        from . import doname as D
        l = s.get('letter')
        if l is None:
            want = D.obj_lookup(name)
            # a candidate with no text (kit template, placeholder) can be any type of the prompt's class
            cands = [c for c in s['cands'] if c in tr.inv]
            if want is not None:
                cands = [c for c in cands if (tr.inv[c].get('d') is None and tr.inv[c].get('c') in (None, want['cls']))
                         or (tr.inv[c].get('d') is not None and
                             any(x['otyp'] == want['otyp'] for x in D.types_for(tr.inv[c]['d']['base'])))]
            if len(cands) == 1:
                tr.resolve_sel_letter(cands[0], 'ident')
                l = cands[0]
        it = tr.inv.get(l) if l else None
        if it is None:
            snap = (s.get('removed') or (None,))[0]
            it = snap if snap is not None and snap.get('l') == l else None
        if it is not None and it.get('d') is not None:
            ap = it['d']['base']
            if D.singular(ap) != D.singular(name) and not it['d'].get('called'):
                tr.learn_type(ap, name, 'ident')
            elif it['d'].get('called'):
                tr.learn_type(ap, name, 'ident')
        return name
    return None
