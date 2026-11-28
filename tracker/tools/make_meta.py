#!/usr/bin/env python3
# Write tracker/catalog_meta.json: schema, wrappers, item grammar, status tokens,
# getobj verbs, enlightenment phrase map, role/race intrinsic tables (parsed from
# 3.6.6 attrib.c and 3.4.3 attrib.c).
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = '/puffertank/nle-stock/src'
sys.path.insert(0, os.path.join(ROOT, 'tracker'))
from spec_sync import GETOBJ_VERBS

ROLE = {'arc': 'Archeologist', 'bar': 'Barbarian', 'cav': 'Caveman', 'hea': 'Healer', 'kni': 'Knight',
        'mon': 'Monk', 'pri': 'Priest', 'ran': 'Ranger', 'rog': 'Rogue', 'sam': 'Samurai',
        'tou': 'Tourist', 'val': 'Valkyrie', 'wiz': 'Wizard', 'dwa': 'dwarf', 'elf': 'elf',
        'gno': 'gnome', 'orc': 'orc', 'hum': 'human'}
PROP = {'HStealth': 'STEALTH', 'HFast': 'FAST', 'HSearching': 'SEARCHING', 'HPoison_resistance': 'POISON_RES',
        'HWarning': 'WARNING', 'HSleep_resistance': 'SLEEP_RES', 'HSee_invisible': 'SEE_INVIS',
        'HFire_resistance': 'FIRE_RES', 'HCold_resistance': 'COLD_RES', 'HShock_resistance': 'SHOCK_RES',
        'HTeleport_control': 'TELEPORT_CONTROL', 'HInfravision': 'INFRAVISION'}


def abil_tables(path):
    txt = open(path, encoding='latin-1').read()
    out = {}
    for m in re.finditer(r'(\w\w\w)_abil\[\]\s*=\s*\{(.*?)\{\s*0,\s*0,\s*0,\s*0\s*\}', txt, re.S):
        rows = []
        for r in re.finditer(r'\{\s*(\d+),\s*&\(?(\w+)\)?,\s*"([^"]*)",\s*"([^"]*)"\s*\}', m.group(2)):
            rows.append({'level': int(r.group(1)), 'prop': PROP.get(r.group(2), r.group(2)),
                         'gain_msg': f"You feel {r.group(3)}!" if r.group(3) else '',
                         'lose_msg': (f"You feel {r.group(4)}!" if r.group(4) else
                                      f"You feel less {r.group(3)}!" if r.group(3) else '')})
        out[ROLE.get(m.group(1), m.group(1))] = rows
    return out


ENL = {
    'invulnerable': 'INVULNERABLE', 'magic-protected': 'ANTIMAGIC', 'fire resistant': 'FIRE_RES',
    'cold resistant': 'COLD_RES', 'sleep resistant': 'SLEEP_RES',
    'disintegration-resistant': 'DISINT_RES', 'shock resistant': 'SHOCK_RES',
    'poison resistant': 'POISON_RES', 'acid resistant': 'ACID_RES',
    'level-drain resistant': 'DRAIN_RES', 'immune to sickness': 'SICK_RES',
    'petrification resistant': 'STONE_RES', 'resist hallucinations': 'HALLUC_RES',
    'see invisible': 'SEE_INVIS', 'saw invisible': 'SEE_INVIS', 'telepathic': 'TELEPAT',
    'warned': 'WARNING', 'warned of undead': 'WARN_UNDEAD', 'automatic searching': 'SEARCHING',
    'clairvoyant': 'CLAIRVOYANT', 'infravision': 'INFRAVISION', 'invisible': 'INVIS',
    'invisible to others': 'INVIS', 'displaced': 'DISPLACED', 'stealthy': 'STEALTH',
    'aggravate monsters': 'AGGRAVATE_MONSTER', 'aggravated monsters': 'AGGRAVATE_MONSTER',
    'cause conflict': 'CONFLICT', 'caused conflict': 'CONFLICT', 'jump': 'JUMPING',
    'teleport': 'TELEPORT', 'teleport control': 'TELEPORT_CONTROL', 'levitating': 'LEVITATION',
    'flying': 'FLYING', 'walk on water': 'WWALKING', 'swim': 'SWIMMING',
    'survive without air': 'MAGICAL_BREATHING', 'breathe water': 'MAGICAL_BREATHING',
    'walk through walls': 'PASSES_WALLS', 'regenerate': 'REGENERATION', 'regenerated': 'REGENERATION',
    'slower digestion': 'SLOW_DIGESTION', 'protected from shape changers': 'PROT_FROM_SHAPE_CHANGERS',
    'polymorphing periodically': 'POLYMORPH', 'polymorph control': 'POLYMORPH_CONTROL',
    'not change from your current form': 'UNCHANGING', 'fast': 'FAST', 'very fast': 'VERY_FAST',
    'reflection': 'REFLECTING', 'free action': 'FREE_ACTION', 'fixed abilities': 'FIXED_ABIL',
    'hunger rapidly': 'HUNGER', 'hungered rapidly': 'HUNGER', 'fall asleep uncontrollably': 'SLEEPY',
    'fell asleep uncontrollably': 'SLEEPY', 'fumble': 'FUMBLING', 'fumbled': 'FUMBLING',
    'take half physical damage': 'HALF_PHDAM', 'took half physical damage': 'HALF_PHDAM',
    'take half spell damage': 'HALF_SPDAM', 'took half spell damage': 'HALF_SPDAM',
    'harmed by silver': 'HATE_SILVER', 'warded': 'MC1', 'guarded': 'MC2', 'protected': 'MC3',
    'recognize detrimental food': 'EDIBILITY', 'see': 'SEE_WHILE_BLIND', 'extra luck': 'LUCK_BONUS(+)', 'reduced luck': 'LUCK_BONUS(-)',
    'the Hand of Elbereth': 'CROWNED', 'the Envoy of Balance': 'CROWNED', 'the Glory of Arioch': 'CROWNED',
    'the Glory of Anhur': 'CROWNED', 'sensing the presence of monsters': 'DETECT_MONSTERS',
    'going to confuse monsters': 'UMCONF', 'charismatic': 'ADORNED', 'more charismatic': 'ADORNED',
    'less charismatic': 'ADORNED', 'visible': 'INVIS(blocked)', 'lay eggs': 'EGGS',
    'a small defense bonus': 'PROTECTION(1-2)', 'a moderate defense bonus': 'PROTECTION(3-5)',
    'a large defense bonus': 'PROTECTION(6-10)', 'a huge defense bonus': 'PROTECTION(11-20)',
    'an extreme defense bonus': 'PROTECTION(21+)', 'a small damage bonus': 'UDAMINC', 'a moderate damage bonus': 'UDAMINC',
    'a large damage bonus': 'UDAMINC', 'a small damage penalty': 'UDAMINC', 'a small bonus to hit': 'UHITINC',
}

ENL_PATTERNS = [
    # (regex over one enlightenment line, kind, value) -- both tenses; cmd.c:2620-2990
    (r"^You (?:are|were) (?P<p>.+?)(?: because of .+| \(.+\))?\.$", "phrase", "are"),
    (r"^You (?:have|had) (?P<p>.+?)(?: because of .+| \(.+\))?\.$", "phrase", "have"),
    (r"^You (?:can|could) (?P<p>.+?)(?: because of .+)?\.$", "phrase", "can"),
    (r"^You (?:see|saw) invisible(?: because of .+)?\.$", "prop", "SEE_INVIS"),
    (r"^You (?:will see|would have seen) invisible when not blind\.$", "prop", "SEE_INVIS"),
    (r"^You (?:regenerate|regenerated)(?: because of .+)?\.$", "prop", "REGENERATION"),
    (r"^You (?:aggravate|aggravated) monsters(?: because of .+)?\.$", "prop", "AGGRAVATE_MONSTER"),
    (r"^You (?:cause|caused) conflict(?: because of .+)?\.$", "prop", "CONFLICT"),
    (r"^You (?:resist|resisted) hallucinations(?: because of .+)?\.$", "prop", "HALLUC_RES"),
    (r"^You (?:take|took) half physical damage(?: because of .+)?\.$", "prop", "HALF_PHDAM"),
    (r"^You (?:take|took) half spell damage(?: because of .+)?\.$", "prop", "HALF_SPDAM"),
    (r"^You (?:fall|fell) asleep uncontrollably(?: because of .+)?\.$", "prop", "SLEEPY"),
    (r"^You (?:hunger|hungered) rapidly(?: because of .+)?\.$", "prop", "HUNGER"),
    (r"^You (?:fumble|fumbled)(?: because of .+)?\.$", "prop", "FUMBLING"),
    (r"^Your life (?:will be|would have been) saved\.$", "prop", "LIFESAVED"),
    (r"^(?P<p>Good|Bad) luck (?:does|did) not time out for you\.$", "luck_timeout", None),
    (r"^Your alignment (?:is|was) (?P<p>-?\d+)\.$", "align_record", None),
    (r"^(?P<p>.+?) (?:is|was) (?P<q>(?:extremely |very )?angry) with you\.$", "god_anger", None),
    (r"^You (?:can|could) (?P<q>not )?safely pray\.$", "can_pray", None),
    (r"^You (?:would|will) .+$", "blocked_or_conditional", None),
    (r"^You survived(?: after being killed .+)?\.$", "end", None),
    (r"^You (?:were|are) (?P<p>(?:extremely |very )?(?:un)?lucky)\.$", "luck", None),
    (r"^You (?:were|are) (?P<p>(?:piously|devoutly|fervently|stridently|haltingly|nominally|strayed|sinned|transgressed)(?: aligned)?)\.$", "alignment_word", None),
]

ITEM_GRAMMAR = {
    'doc': 'doname_base() objnam.c:~1000-1370 (3.6.6). Order: [count|a/an/the|some] [empty] '
           '[cursed|blessed|uncursed] [broken|locked|unlocked] [greased] [poisoned] '
           '[erosion: (very |thoroughly )(rusty|burnt|corroded|rotted)] [rustproof|fireproof|'
           'corrodeproof|rotproof|fixed|tempered] [+N|-N] [partly used|partly eaten|stale] <xname> '
           '[called X] [named Y] [(suffixes)]. "uncursed" is omitted when implicit_uncursed applies '
           '(fully known item, priest sees all BUC; option implicit_uncursed). xname() for '
           'unidentified items uses the appearance ("scroll labeled FOO", "pink potion", '
           '"ring called heal"/"pink potion called x" when type-called).',
    'quantity': r'^(?:(?P<count>\d+) |an? |the |some )',
    'buc': ['cursed', 'blessed', 'uncursed'],
    'container_state': ['broken', 'locked', 'unlocked', 'empty'],
    'erosion': {'adverbs': ['very', 'thoroughly'], 'kinds': ['rusty', 'burnt', 'corroded', 'rotted'],
                'src': 'objnam.c add_erosion_words'},
    'proof': ['rustproof', 'fireproof', 'corrodeproof', 'rotproof', 'fixed', 'tempered'],
    'enchant': r'(?P<spe>[+-]\d+)',
    'charges': r'\((?P<recharged>\d+):(?P<charges>-?\d+)\)',
    'suffixes': ['(being worn)', '(embedded in your skin)', '(being doffed)', '(being donned)',
                 '(something; slippery)', '(on left hand)', '(on right hand)', '(on left paw)',
                 '(weapon in hand)', '(weapon in hands)', '(tethered weapon in hand)', '(wielded)',
                 '(wielded in other hand)', '(alternate weapon; not wielded)', '(in quiver)',
                 '(in quiver pouch)', '(at the ready)', '(lit)', '(N candles attached)',
                 '(N candles, lit)', '(attached to <mon>)', '(chained to you)', '(laid by you)',
                 '(unpaid, N zorkmids)', '(contents, N zorkmids)', '(for sale, N zorkmids)',
                 '(no charge)', '(N aum)'],
    'containers': r' containing (?P<n>\d+) items?',
    'names': {'called': ' called ', 'named': ' named '},
    'note': 'Ring hand is body_part(HAND) so polymorphed forms say paw/claw/etc. "(weapon in hands)" '
            'for two-handed. 3.6.0 lacks some suffixes (see versions in item_tokens_versions).',
}

STATUS_TOKENS = {
    'hunger': ['Satiated', 'Hungry', 'Weak', 'Fainting', 'Fainted', 'Starved'],
    'encumbrance': [['Burdened', 'Burden', 'Brd'], ['Stressed', 'Stress', 'Strs'], ['Strained', 'Strain', 'Strn'],
                    ['Overtaxed', 'Overtax', 'Ovtx'], ['Overloaded', 'Overload', 'Ovld']],
    'conditions': {'Stone': ['Stone', 'Ston', 'Sto'], 'Slime': ['Slime', 'Slim', 'Slm'],
                   'Strngl': ['Strngl', 'Stngl', 'Str'], 'FoodPois': ['FoodPois', 'Fpois', 'Poi'],
                   'TermIll': ['TermIll', 'Ill', 'Ill'], 'Blind': ['Blind', 'Blnd', 'Bl'],
                   'Deaf': ['Deaf', 'Def', 'Df'], 'Stun': ['Stun', 'Stun', 'St'],
                   'Conf': ['Conf', 'Cnf', 'Cf'], 'Hallu': ['Hallu', 'Hal', 'Hl'],
                   'Lev': ['Lev', 'Lev', 'Lv'], 'Fly': ['Fly', 'Fly', 'Fl'], 'Ride': ['Ride', 'Rid', 'Rd']},
    'src': 'botl.c:160-200 (classic), win/tty/wintty.c:3670-3692 (3.6.2+ statusnew, abbreviations)',
    'versions': '3.4.3/3.6.0/3.6.1 classic botl: conditions Stone Slime Strngl FoodPois TermIll (3.6.0+), '
                'Blind Stun Conf Hallu Lev Fly Ride; 3.4.3 shows only Blind Stun Conf Hallu FoodPois Ill Slime. '
                'Deaf appears from 3.6.0. Abbreviations only in 3.6.2+ tty.',
}

WRAPPERS = {
    'You': 'You ', 'Your': 'Your ', 'You_cant': "You can't ", 'pline_The': 'The ', 'There': 'There ',
    'You_feel': "You feel | You dream that you feel (Unaware)",
    'You_hear': "You hear | You barely hear (underwater) | You dream that you hear (Unaware); suppressed when Deaf or !acoustics",
    'You_see': "You see | You sense (Blind) | You dream that you see (Unaware)",
    'verbalize': 'wrapped in double quotes; Deaf hero sees nothing for most speakers',
    'src': 'pline.c:296-430',
}

TTY_NOTES = [
    'Top line holds one message; long or multiple messages end with --More-- (wintty.c more()) '
    'and the next frame continues; the tracker joins top-line text across frames up to --More--.',
    'msg_window/^P history can re-show old messages: ignore re-displays (frame shows them in the '
    'message history window, not the top line).',
    'Prompts echo the typed key after the prompt text (yn_function/getobj).',
    'Hallucination randomises monster names and colours in many messages (hcolor(), rndmonnam()); '
    'colour-based reveals (altar flash, glow colours) are untrustworthy while Hallu is on the status line.',
    'Blindness suppresses sight messages (altar flashes, glows, "You see ...") and changes verbs '
    '(feel/vibrate); inventory names then lack dknown for new items.',
    'flags.verbose=FALSE (option !verbose) suppresses "You drop X.", "You were wearing X.", '
    '"You are now wearing X." and several others: those changes become silent.',
]


def main():
    meta = {
        'title': 'NetHack 3.6.x message catalogue for frame-to-state tracking',
        'generated_by': 'tools/build_catalog.py + tools/make_meta.py',
        'source_tree': '/puffertank/nle-stock/src (NetHack 3.6.6 game code, identical to the 3.6.6 '
                       'release for every file cited) ; versions checked: 3.4.3, 3.6.0-3.6.6 '
                       '(src_versions/)',
        'entry_schema': {
            'id': 'unique key', 'cat': 'inventory|identify|shop|stat|attribute|intrinsic|sync',
            'event': 'event type (see notes/messages.md)', 'regex': 'Python re, anchored, named groups',
            'fields': 'group name -> type (str|int|doname|letter)', 'fmt': 'printf format as in source',
            'src': '3.6.6 file:line of the call(s) (or hint)', 'located': 'exact|literal|chunk|hint',
            'det': 'det = effect fixed by the message; ctx = needs tracker context (selected letter, '
                   'previous slot state); amb = effect not fully determined',
            'silent': 'cases where the same state change happens with no message',
            'effect': 'machine-readable state update hint', 'versions': 'version -> format present '
                      '(exact text) or null when only a hint was available',
        },
        'wrappers': WRAPPERS,
        'item_grammar': ITEM_GRAMMAR,
        'status_tokens': STATUS_TOKENS,
        'getobj_verbs': GETOBJ_VERBS,
        'enlightenment': ENL,
        'enlightenment_patterns': ENL_PATTERNS,
        'level_intrinsics_3.6.6': abil_tables(os.path.join(SRC, 'attrib.c')),
        'level_intrinsics_3.4.3': abil_tables(os.path.join(ROOT, 'src_versions/v343/nethack-3.4.3/src/attrib.c')),
        'tty_notes': TTY_NOTES,
    }
    json.dump(meta, open(os.path.join(ROOT, 'tracker', 'catalog_meta.json'), 'w'), indent=1)
    print('meta ok', {k: len(v) for k, v in meta['level_intrinsics_3.6.6'].items()})


if __name__ == '__main__':
    main()
