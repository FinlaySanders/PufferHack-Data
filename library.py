# library.py: start states for PufferHack from tracked human games.
#   library.py build OUT KIND VALUE [N [LEVEL ...]] [--draws K]: every ascension's state at a profile point (track.py's index: first
#     arrival; versions VERSIONS; the pack listed in full in the last WINDOW turns; no health flag (the trajectory's health, tracker/src/snap.c)),
#     written as a ph_build spec (PufferHack src/ph_build.c) and built there with the trainer's options ->
#     OUT/manifest{,_train,_heldout}.tsv; one player in ten is held out. N: the first N only (0: all). LEVEL: spec level
#     lines; the same heroes are put there instead, each on one of them
#   library.py thin SRC OUT train|tiers|draws [N]: the specs of a built library with each kit thinned (built by `ckpts`).
#     Every item of a start has one fixed uniform draw u; the kit at keep fraction f holds the items with u < f, so kits
#     are nested across fractions and f = 1 is the human's kit. An item inside a bag has its own draw like any other, and
#     a bag stays while anything in it stays, so every item stays with probability f wherever it is carried. The four
#     quest items are never dropped. XL, HP, stats, intrinsics and divine protection (the full
#     build's, SRC/results.tsv) stay the human's; AC follows the armour that is left. Every state of a start is made on
#     one map (levelseed = the start's number).
#       train: every start of SRC/manifest_train.tsv once, f its own uniform draw -> OUT/manifest_train.tsv
#       tiers: the first N starts of SRC/manifest_heldout.tsv at f = 1 0.75 0.5 0.25 0 -> OUT/manifest_fNN.tsv
#       draws: the first N starts of SRC/manifest_heldout.tsv DRAWS times each, every time with its own draws and f
#         -> OUT/manifest_draws.tsv (item effects measured within a start)
#   library.py ckpts OUT: the checkpoints of a thinned library and its manifests, with this PufferHack build
# Unknown to the tracker and so set to defaults in a spec: base attributes hidden by a worn item of unknown enchantment
# (attr_bonus), or strength by gauntlets of power worn since before the recording (through a wear it saw begin the
# tracker carries the base, the value no unseen draw moved); experience points without showexp are drawn within the
# level's range; divine protection comes from the AC (engine/build_ckpts.c). What is inside
# the bags, the spells with the turns each is still known for and the skill levels come from the tracker (take-out
# menus, the spell menu and study messages, #enhance); the free skill slots are what the levels gained leave after those
# advances. Luck, the alignment record, the prayer timeout, the god's anger and the genocided species come from the
# tracker's ledgers (tracker/src/ledger.c). The hero knows every type they had shown identified before the point (know
# lines), and an item whose own label names its type. Every other item the hero had not identified gets a type drawn by
# NetHack's own odds among the types its appearance can hide and the hero has not identified (draw_unknown): one rule,
# whatever the recording or the dump showed of it later (the tracker's `id`).
import os, re, sys, copy, json, random, hashlib, sqlite3, subprocess, multiprocessing
import paths
from tracker import trajectory

MON = json.load(open(f'{paths.REPO}/nethack/mon_class.json'))  # monst.c: name -> [class symbol, genocidable]

VERSIONS = ('3.6.6', '3.6.7')
WINDOW = 1000  # turns since the pack was last listed in full
ARTIFACTS = {'Excalibur', 'Stormbringer', 'Mjollnir', 'Cleaver', 'Grimtooth', 'Orcrist', 'Sting', 'Magicbane', 'Frost Brand',
             'Fire Brand', 'Dragonbane', 'Demonbane', 'Werebane', 'Grayswandir', 'Giantslayer', 'Ogresmasher', 'Trollsbane',
             'Vorpal Blade', 'Snickersnee', 'Sunsword', 'The Orb of Detection', 'The Heart of Ahriman', 'The Sceptre of Might',
             'The Staff of Aesculapius', 'The Magic Mirror of Merlin', 'The Eyes of the Overworld', 'The Mitre of Holiness',
             'The Longbow of Diana', 'The Master Key of Thievery', 'The Tsurugi of Muramasa', 'The Platinum Yendorian Express Card',
             'The Orb of Fate', 'The Eye of the Aethiopica'}
ART_LOWER = {a.lower(): a for a in ARTIFACTS} | {a.lower()[4:]: a for a in ARTIFACTS if a.startswith('The ')}
CANON = {}  # NLE object number -> its class-qualified name ('wand of digging', not 'digging'): the longest one
for _k, _v in json.load(open(f'{paths.REPO}/nethack/nle_objects.json'))['by_name'].items():
    if len(_k) > len(CANON.get(_v, '')):
        CANON[_v] = _k
RACE = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}
GENDER = {'Mal': 'male', 'Fem': 'female'}
ALIGN = {'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}
WEAR = {'body': 'worn', 'cloak': 'worn', 'helmet': 'worn', 'gloves': 'worn', 'boots': 'worn', 'shield': 'worn', 'shirt': 'worn',
        'amulet': 'worn', 'blindfold': 'worn', 'left_ring': 'lring', 'right_ring': 'rring', 'weapon': 'wield', 'swapweapon': 'swap',
        'quiver': 'quiver'}
WEAR_ORDER = ['shirt', 'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'amulet', 'left_ring', 'right_ring', 'blindfold',
              'weapon', 'swapweapon', 'quiver']
SPECIAL = {'castle': 'castle', 'medusa': 'medusa', 'valley': 'valley', 'sanctum': 'sanctum', 'oracle': 'oracle', 'bigroom': 'bigrm',
           'minetown': 'minetn', 'mines_end': 'minend', 'wizard_tower': 'wizard1', 'fake_wizard': 'fakewiz1', 'juiblex': 'juiblex',
           'orcus': 'orcus', 'asmodeus': 'asmodeus', 'baalzebub': 'baalz', 'knox': 'knox', 'rogue': 'rogue',
           'sokoban_1': 'soko1', 'sokoban_2': 'soko2', 'sokoban_3': 'soko3', 'sokoban_4': 'soko4',
           'vlad_1': 'tower1', 'vlad_2': 'tower2', 'vlad_3': 'tower3', 'vibrating_square': 'gehennom:last'}
PLANES = {'earth': 'earth', 'air': 'air', 'fire': 'fire', 'water': 'water', 'astral': 'astral'}
# the timed conditions ph_build's `status NAME N` sets, by the tracker's property name; the engine's distribution of the time
# left on each (nethack/timeouts.json, build_timeouts.py) gives N: the game shows that the condition holds, never for how long
TIMED = {'blinded', 'confusion', 'stunned', 'halluc', 'vomiting', 'deaf', 'sick', 'slimed', 'stoned', 'wounded_legs', 'levitation',
         'see_invis', 'fast', 'invis', 'strangled', 'glib', 'sleepy', 'fumbling'}
TIMEOUTS = json.load(open(f'{paths.REPO}/nethack/timeouts.json'))['percentiles']
INTRINSIC_OK = {'fire_res', 'cold_res', 'sleep_res', 'disint_res', 'shock_res', 'poison_res', 'acid_res', 'stone_res', 'drain_res',
                'sick_res', 'see_invis', 'telepat', 'warning', 'searching', 'infravision', 'stealth', 'teleport', 'teleport_control',
                'polymorph_control', 'regeneration', 'energy_regeneration', 'protection', 'slow_digestion', 'fast', 'free_action',
                'reflecting', 'antimagic', 'halluc_res', 'jumping', 'invis', 'displaced', 'aggravate_monster'}


# the trainer's options, with the character in the name as NLE does
TRAIN_REST = ('autopickup,color,disclose:-i -a -v -g -c -o,!tombstone,mention_walls,nobones,nocmdassist,nolegacy,nosparkle,'
              'pickup_burden:unencumbered,pickup_types:$?!/,runmode:teleport,showexp,showscore,time,!status_updates')


def ac_column(rec):
    """the manifest's AC column: build_ckpts fills an AC the built hero cannot reach with divine protection, which only a
    priest's "Thou hast been rewarded for thy devotion." gives (priest.c) and an angry god takes away (pray.c angrygods);
    without that, an AC gap is unknown enchantment and the column stays empty"""
    ac = (rec.get('stats') or {}).get('ac')
    return ac if rec.get('devotion') and isinstance(ac, int) else ''


ART_BASE = {a['name'].lower(): a['base'] for a in json.load(open(f'{paths.REPO}/nethack/objdata.json'))['artifacts']}


def attr_bonus(inv, role, hunger=None, legs=False):
    """what worn items and passing losses add to each attribute the status line shows (attrib.c acurr: u.abon and
    u.atemp), None where an enchantment that adds is not known, and whether gauntlets of power show strength as 25:
    do_wear.c adj_abon (helm of brilliance, gauntlets of dexterity), Ring_on (gain strength, gain constitution, adornment)
    and Helmet_on (a cornuthaum: charisma +1 for a Wizard, else -1), an artifact counting as its base type; eat.c newuhs
    (strength -1 from Weak on) and do.c set_wounded_legs (dexterity -1)"""
    bonus = {'in': 0, 'wi': 0, 'dx': 0, 'co': 0, 'ch': 0, 'st': 0}
    gop = False

    def add(ks, v):
        for k in ks:
            bonus[k] = None if v is None or bonus[k] is None else bonus[k] + v
    for it in inv:
        w, b = it.get('worn') or [], (it.get('base') or '').lower()
        b = ART_BASE.get(b, ART_BASE.get('the ' + b, b))
        sp = it.get('spe')
        if 'helmet' in w and b == 'helm of brilliance':
            add(('in', 'wi'), sp)
        elif 'helmet' in w and b == 'cornuthaum':
            add(('ch',), 1 if role == 'Wizard' else -1)
        elif 'gloves' in w and b == 'pair of gauntlets of dexterity':
            add(('dx',), sp)
        elif 'gloves' in w and b == 'pair of gauntlets of power':
            gop = True
        elif ('left_ring' in w or 'right_ring' in w) and b in RING_ATTR:
            add((RING_ATTR[b],), sp)
    if hunger in ('Weak', 'Fainting', 'Fainted', 'Starved'):
        add(('st',), -1)
    if legs:
        add(('dx',), -1)
    return bonus, gop


def st_text(v):
    """strength on the internal scale (attrib.h STR18, STR19) as the status line shows it"""
    return str(v) if v <= 18 else f'18/{v - 18:02d}' if v < 118 else '18/**' if v == 118 else str(v - 100)


RING_ATTR = {'ring of gain strength': 'st', 'ring of gain constitution': 'co', 'ring of adornment': 'ch'}


def _rng(rec, *parts):
    """a draw's own random stream, seeded by the game, what is drawn and the start's draw (rec['draw'], when sample set it): a
    start is the same state every time it is built"""
    k = rec.get('draw')
    key = '|'.join([str(rec.get('gameid')), *map(str, parts)] + ([f'draw{k}'] if k is not None else []))
    return random.Random(hashlib.sha1(key.encode()).hexdigest())


def draw(rec, what, lo, hi):
    """a value the screen left within lo..hi, the same for a start every time"""
    if lo >= hi:
        return lo
    return _rng(rec, rec.get('turn'), what).randint(lo, hi)


def options(rec):
    who = '-'.join(x.lower()[:3] for x in (rec['role'], rec['race'], rec['align0'], rec['gender0']))
    return f'name:Agent-{who},{TRAIN_REST}'


KEEN = 20000  # spell.c: turns a spell is known for after its book is read
NUTRITION = {'Satiated': 1200, 'Hungry': 100, 'Weak': 25, 'Fainting': -10, 'Fainted': -10}  # eat.c newuhs bands; else Not hungry 150..1000
CONDUCT = {'wishes': 'wishes', 'artifact_wishes': 'wisharti', 'ate': 'food', 'literate': 'literate', 'polyself': 'polyselfs', 'gnostic': 'gnostic', 'kills': 'killer',
           'weaphit': 'weaphit', 'unvegan': 'unvegan', 'unvegetarian': 'unvegetarian', 'polypiles': 'polypiles'}
PLANE_LEVELS = ('earth', 'air', 'fire', 'water', 'astral')
LETTERS = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
HOLDING = re.compile(r'\b(hold\w*|boh)\b', re.I)
BAG_FULL = 10  # stacks inside: unidentified bags at game end, 47 of 57 with this many are bags of holding, 3 of 12 below

OBJS = [o for o in json.load(open(f'{paths.REPO}/nethack/objdata.json'))['objects'] if o.get('nle_otyp') is not None]
BY_NLE = {o['nle_otyp']: o for o in OBJS}
# objnam.c readobjnam cuts a monster's name off the front of a wish and "shield" alone is any shield (o_ranges): the
# appearance instead
WISH = {t: o['desc'] for t, o in BY_NLE.items() if o['name'] == 'Uruk-hai shield'}


def _shuffle_groups():
    """o_init.c obj_shuffle_range: the types that share their appearances in a game (NLE otyps)"""
    by = {}
    for o in OBJS:
        by.setdefault(o['cls'], []).append(o)
    out = []
    for c in '"?+':  # amulets, scrolls, spellbooks: from the first, up to the first non-magic or unique type
        out.append([])
        for o in by[c]:
            if o['unique'] or not o['magic']:
                break
            out[-1].append(o)
    out += [[o for o in by['!'] if o['name'] != 'water'], by['='], by['/']]
    arm = [o['name'] for o in by['[']]
    for a, b in (('helmet', 'helm of telepathy'), ('leather gloves', 'gauntlets of dexterity'),
                 ('cloak of protection', 'cloak of displacement'), ('speed boots', 'levitation boots')):
        out.append(by['['][arm.index(a):arm.index(b) + 1])
    return [[o['nle_otyp'] for o in g] for g in out]


GROUPS = _shuffle_groups()
APPEAR = {'/': r'(.+) wand', '=': r'(.+) ring', '"': r'(.+) amulet', '!': r'(.+) potion', '+': r'(.+) spellbook',
          '*': r'(.+) (?:gem|stone)', '?': r'scroll labeled (.+)'}  # the appearance word in an unidentified item's name
BARE = {'/': ('wand',), '=': ('ring',), '"': ('amulet',), '!': ('potion',), '+': ('spellbook',), '?': ('scroll',)}  # called: no appearance


def _candidates(it):
    """the types an unidentified item's appearance can hide: its shuffle group, or the types with that description (gems of
    one colour, candles); a name that shows no appearance (a called item) is its class's group. None: the name fixes the type"""
    c, base = it.get('cls'), re.sub(r'^pair of ', '', it.get('base') or '')
    if base in BARE.get(c, ()):
        return next((g for g in GROUPS if BY_NLE[g[0]]['cls'] == c), None)
    m = re.fullmatch(APPEAR[c], base) if c in APPEAR else None
    desc = m.group(1) if m else base
    same = [o['nle_otyp'] for o in OBJS if o['cls'] == c and o['desc'] == desc]
    return next((g for g in GROUPS if same and same[0] in g), None) or (same if len(same) > 1 else None)


def _walk(inv):
    for it in inv:
        yield it
        yield from _walk(it.get('in') or [])


def draw_unknown(rec):
    """gives each item the hero had not identified (no identified name shown, no label of their own naming the type) a type
    drawn by NetHack's own odds (objects.c oc_prob; equal where the class has none, as o_init.c makes them for rings) among
    the types its appearance can hide, leaving out every type the hero had identified (rec['known']) and the types the
    kit's other appearances drew: one draw per appearance, seeded by the game, so the same appearance is one type, kept
    with the chance of what the screen showed of it so far (worn gloves' or boots' fumbles, or steps without one; worn
    gloves still shown by their look are no gauntlets of power, which wearing identifies). The
    hero still does not know it (item_line's unidentified path). A carried gray stone and a bag keep item_line's own
    rules. What the recording or the dump showed of the item later (the tracker's `id`) is never used."""
    used = set(rec.get('known') or ())
    fum = (rec.get('props') or {}).get('fumble') or {}
    keys = {}
    for it in _walk(rec.get('inv') or []):
        if it.get('otyp') is not None or it.get('id_known') or it.get('k') == 'placeholder' or it.get('base') in ('gray stone', 'bag', 'Amulet of Yendor'):
            continue
        if ART_LOWER.get((it.get('base') or '').lower()) or ART_LOWER.get((it.get('named') or '').lower()):
            continue
        cand = _candidates(it)
        if cand:
            keys.setdefault((it['cls'], it.get('base') or '', it.get('called') or ''), []).append((it, cand))
    for key in sorted(keys):
        cand = [t for t in keys[key][0][1] if t not in used and BY_NLE[t]['name']]  # not objects.c's spare appearances
        if any(it.get('worn') for it, _ in keys[key]):  # do_wear.c Gloves_on: gauntlets of power put on are known
            cand = [t for t in cand if BY_NLE[t]['name'] != 'gauntlets of power']
        if not cand:
            continue
        w = [BY_NLE[t]['prob'] for t in cand]
        lik = [1.0] * len(cand)  # the chance of what the screen showed, by type
        ev = [fum[it['l']] for it, _ in keys[key] if it.get('l') in fum]
        fm = [BY_NLE[t].get('prop') == 'fumbling' for t in cand]
        if ev and any(fm):
            # worn gloves or boots (tracker props `fumble`): a fumble only they explain, else turns ended on a step in them with
            # none, each meeting a lapse of the timeout one time in 10.5 (timeout.c nh_timeout rearms it with rnd(20))
            lik = [float(g) for g in fm] if min(ev) < 0 else [(19 / 21) ** max(ev) if g else 1.0 for g in fm]
        rng = _rng(rec, *key)
        if max(lik) < 1:
            w, lik = [x * y for x, y in zip(w, lik)], [1.0] * len(cand)
        while True:  # by the odds, kept with the chance of the screen: a draw the screen does not bear on stays as it was
            i = rng.choices(range(len(cand)), weights=w if sum(w) else None)[0]
            if lik[i] >= 1 or rng.random() < lik[i]:
                break
        t = cand[i]
        used.add(t)
        for it, _ in keys[key]:
            it['drawn'] = t


BY_NAME = {k.lower(): v for k, v in json.load(open(f'{paths.REPO}/nethack/nle_objects.json'))['by_name'].items()}


def known_types(inv, disco=None):
    """the types whose own name the hero has seen on a carried item (not an appearance that happens to be one type, like a
    crude dagger), and the identifications learned in play (the tracker's disco: appearance -> type); a type with no
    appearance needs no discovering"""
    out = set()
    for x in _walk(inv):
        o = BY_NLE.get(x.get('otyp'))
        if o and o['desc'] and o['name'].lower() in (x.get('base') or '').lower():
            out.add(x['otyp'])
    for name in (disco or {}).values():
        t = BY_NAME.get(str(name).lower())
        if t is not None and BY_NLE.get(t, {}).get('desc'):
            out.add(t)
    return out


def at_known(path, kind, value):
    """trajectory.at, plus 'known': every type the hero had shown identified, carried or in a bag, before the profile point
    (their discoveries, as far as the recordings show them)"""
    it = trajectory.read(path)
    game, known, last = next(it), set(), None
    for marks, st in it:
        inv = st.get('inv')
        if inv is not None and inv is not last:
            last = inv
            known |= known_types(inv)
        known |= known_types([], st.get('disco'))
        if (kind, value) in marks:
            return {**game, 'pt': kind, 'pv': value, **st, 'known': sorted(known)}


def status_lines(rec, props):
    """`status NAME N` for each timed condition the hero is under: one a message started (the tracker's 'timed' source), or one
    of the status line (Blind, Conf, Stun, Deaf, FoodPois, Ill, Hallu, Lev..., its 'status' source) that nothing else gives. N is
    the turns to its end where the recording shows it (the tracker's `ends`: the status line's, vomiting's countdown), else
    drawn by the game's own odds of the time left (nethack/timeouts.json), seeded by the game and the turn so a start is one state"""
    out, conds = [], set((rec.get('stats') or {}).get('conds') or ())
    ends, turn = (rec.get('props') or {}).get('ends') or {}, rec.get('turn')
    for p, src in sorted(props.items()):
        if p not in TIMED or not src or ('timed' not in src and not all(s == 'status' for s in src)):
            continue
        name = p if p != 'sick' else ('foodpois' if 'FoodPois' in conds else 'ill')
        if isinstance(turn, int) and ends.get(p, 0) > turn:
            out.append(f'status {name} {ends[p] - turn}')
            continue
        q = TIMEOUTS.get(p) or TIMEOUTS.get('blinded')
        out.append(f'status {name} {max(1, q[_rng(rec, rec.get("turn"), p).randrange(len(q))])}')
    return out


def item_line(it, pre=(), lucky=True):
    flags, words = list(pre), []
    if (it.get('q') or 1) > 1:
        words.append(str(it['q']))
    if it.get('buc'):
        words.append(it['buc'])
    else:
        flags.append('nobuc')
    if it.get('pre'):
        words += it['pre'].split()
    if it.get('spe') is not None:
        words.append(f"{it['spe']:+d}")
    elif it.get('cls') in ('[', ')', '=', '/') and it.get('otyp') is not None and it.get('chg') is None:
        flags.append('noench')
    if it.get('rk'):
        flags.append('rknown')  # a kit or identified item: the hero knows its proofing though the text names none
    if it.get('idd'):
        flags.append('known')
    base = re.sub(r' (?:named|called)$', '', it.get('base') or '')  # a text cut just after the word
    if not base or base.startswith('(') or it.get('k') == 'placeholder' or base.startswith('cheap plastic imitation'):
        return None
    if base == 'Amulet of Yendor' and any(f.startswith('in=') for f in pre):
        return None  # in a container it is a fake: the real one "cannot be confined in such trappings" (pickup.c in_container)
    art = ART_LOWER.get(base.lower()) or ART_LOWER.get((it.get('named') or '').lower())
    if art:
        name = art  # an artifact by its name
        o = BY_NLE.get(BY_NAME.get((ART_BASE.get(art.lower()) or '').lower()))
        if o and o['desc'] and o['name'].lower() not in base.lower():
            flags.append('unid')  # its type shown by its look ("runed dagger named Sting"): not discovered
    elif it.get('otyp') is not None:
        name = WISH.get(it['otyp']) or CANON.get(it['otyp'], base)  # the type's own name, not the shown singular
        o = BY_NLE.get(it['otyp'])
        if o and o['desc'] and o['name'].lower() not in base.lower():
            flags.append('unid')  # an appearance that is one type (a crude dagger): the hero still has not seen the name
    elif it.get('id_known'):
        name = CANON.get(it.get('id_otyp'), it['id'])  # the hero's own label names the type: knowledge the agent cannot read
    elif it.get('drawn') is not None:
        flags.append('unid')
        name = WISH.get(it['drawn']) or CANON.get(it['drawn'], BY_NLE[it['drawn']]['name'])  # draw_unknown's type
    else:
        flags.append('unid')
        m = re.match(r'^(\w+) (gem|stone)$', base)
        name = f'worthless piece of {m.group(1)} glass' if m and m.group(2) == 'gem' else base  # mostly glass, unidentified
        if base == 'gray stone':  # a luckstone only where the tracker holds a luck item (the wish parser would make a loadstone one time in four);
            name = 'loadstone' if it.get('load') else 'luckstone' if (it.get('q') or 1) == 1 and lucky else 'flint'  # mkobj.c mksobj never makes a stack of luckstones
        n_in = it.get('n_in') or len(it.get('in') or []) or (it.get('in_seen') or [0])[0]
        if base == 'bag' and n_in:
            # a bag with things in it is not a bag of tricks; a well filled one is a bag of holding four times in five
            name = 'bag of holding' if n_in >= BAG_FULL or HOLDING.search(it.get('called') or '') else 'sack'
    if name == 'Uruk-hai shield':  # the wish parser takes the monster's name off it and makes any shield (objnam.c readobjnam)
        name = 'white-handed shield'
    words.append(name)
    if it.get('chg') is not None:  # 0 charges are shown charges
        words.append(f"({it['chg']})")
    if it.get('named') and not art and it['named'].lower() != base.lower() and '(' not in it['named']:  # the wish parser cuts at '('
        words.append(f"named {it['named']}")
    for s in it.get('worn') or []:
        if s in WEAR:
            flags.append(WEAR[s])
    if it.get('l') and it['l'].isalpha():
        flags.append('let=' + it['l'])
    if it.get('left') and 'partly eaten' in (it.get('pre') or ''):
        flags.append(f"left={it['left']}")
    return 'item ' + ' '.join(dict.fromkeys(flags)) + (' ' if flags else '') + ' '.join(words)


MON_DIFF = {k.lower(): v for k, v in json.load(open(f'{paths.REPO}/nethack/mon_difficulty.json')).items()}  # monst.c: [difficulty, undead, nutrition, align, weight, ...]
FOOD = {o['nle_otyp']: (o['nutrition'], o['delay']) for o in json.load(open(f'{paths.REPO}/nethack/objdata.json'))['objects'] if o.get('cls') == '%'}
BITES_ODDS = {2: (1,), 3: (51, 49), 5: (29, 38, 18, 15)}  # the 400 held-out replays: bites taken before a meal stopped, by eating time


def meal_of(it, race=None):
    """a food's full nutrition and eating time (eat.c obj_nutrition with the races' lembas and cram, doeat's reqtime): a corpse
    by its monster, else by its type; (0, 1) when unknown"""
    base = (it.get('base') or '').lower()
    if base.endswith(' corpse'):
        d = MON_DIFF.get(base[:-7])
        return (d[2], 3 + (d[4] >> 6)) if d else (0, 1)
    nut, delay = FOOD.get(it['otyp'] if it.get('otyp') is not None else it.get('drawn'), (0, 1))
    r = (race or '')[:3]
    if base == 'lembas wafer' and r in ('Elf', 'Orc'):
        nut += nut // 4 if r == 'Elf' else -(nut // 4)
    elif base == 'cram ration' and r == 'Dwa':
        nut += nut // 6
    return nut, max(delay, 1)


def eaten_left(rec):
    """the nutrition left on each partly eaten item, from the hunger ledger's record of the hero's stopped meals (the step's
    `eaten`: base, letter, left), put on the item (`left`) by its letter, else by its name; item_line builds it with left=N.
    An item the ledger never saw stop (the message behind the agents' ESC) is left after a number of bites drawn by their
    shares in the held-out replays (BITES_ODDS; uniform for other eating times), each bite nutrition / eating time as eat.c
    bite takes it, seeded by the game, the turn and the letter"""
    items = [it for it in _walk(rec.get('inv') or []) if 'partly eaten' in (it.get('pre') or '')]
    for e in rec.get('eaten') or ():
        a = (e.get('base') or '').lower()
        same = [it for it in items if 'left' not in it and a and (a in (it.get('base') or '').lower() or (it.get('base') or '').lower() in a)]
        if same and e.get('left'):
            next((it for it in same if it.get('l') == e.get('let')), same[0])['left'] = e['left']
    for it in items:
        full, req = meal_of(it, rec.get('race'))
        if 'left' not in it and full and req > 1:
            bites = _rng(rec, rec.get('turn'), 'eaten', it.get('l')).choices(range(1, req), weights=BITES_ODDS.get(req) or (1,) * (req - 1))[0]
            it['left'] = max(1, full - bites * (full // req))


PET_WINDOW = 50  # turns the starting pet is taken to be with the hero before a message names it


def pet_lines(rec):
    """`pet SPECIES [name=NAME]` for each pet the tracker holds with the hero (tracker/src/pets.c): the ones a message named
    as the hero's own, and the starting pet within PET_WINDOW turns of the start. A starting pet the role does not fix and no
    message has named is a kitten or a little dog on the game's coin (dog.c pet_type), drawn seeded by the game"""
    out, turn = [], rec['turn'] if isinstance(rec.get('turn'), int) else 1
    for p in rec.get('pet') or ():
        if not p.get('sure') and turn - (p.get('seen') or 1) > PET_WINDOW:
            continue
        sp = p.get('species') or ('kitten', 'little dog')[_rng(rec, 'pet').randrange(2)]
        if sp in MON:
            out.append(f'pet {sp}' + (f" name={p['name']}" if p.get('name') else ''))
    return out


LYCN_ODDS = {'werejackal': 80, 'wererat': 77, 'werewolf': 12}  # infections in the 400 groundtruth_rules replays


def lycn_lines(rec):
    """`lycanthropy SPECIES` while the tracker holds it (props.c, carried through prayers by ledger.c lg_piety): the were a
    message named, else drawn on the game's coin by the species' shares among the engine replays (groundtruth_rules)"""
    v = rec.get('lycn')
    if not v:
        return []
    if not isinstance(v, str):
        v = _rng(rec, 'lycn').choices(*zip(*LYCN_ODDS.items()))[0]
    return [f'lycanthropy {v}']


def skill_lines(props):
    """#enhance rows the tracker holds; an advance message for a skill no menu has shown is that many steps up"""
    sk = props.get('skills') or {}
    out = [f'skill {n} {lev.lower()}' for n, lev in sorted(sk.items()) if lev != 'Restricted']
    return out + [f'skill {n} +{min(k, 9)}' for n, k in sorted((props.get('skill_adv') or {}).items()) if n not in sk]


def _band(ret):
    if ret == '(gone)':
        return 0, 0
    m = re.match(r'^(\d+)%(?:-(\d+)%)?$', ret or '')
    return (int(m.group(1)), int(m.group(2) or m.group(1))) if m else None


def spell_lines(props, turn):
    """the spells the tracker holds, each with the turns it is still known for: KEEN from the turn its book was read (a
    spell never seen studied: from turn 1); where the spell menu's retention band disagreed with that count when it was
    shown, the middle of the band, aged since. No spell tracked: the fresh hero's own, aged once per turn after the first
    (spell.c age_spells: a hero at the end of turn T has aged T - 1 times, as KEEN - (T - 1) above)."""
    sp = props.get('spells') or {}
    if not sp:
        return [f'spellage {turn - 1}'] if turn > 1 else []
    out = ['nospells']
    for name, v in sp.items():
        t0 = v['t'] if isinstance(v.get('t'), int) else 1
        ret = KEEN - (turn - t0)
        b, wt = _band(v.get('retention')), v.get('wt')
        if b is not None and isinstance(wt, int) and wt >= t0:
            r = KEEN - (wt - t0)
            pc = 0 if r < 1 else 100 if r >= KEEN else (r - 1) // 200 + 1  # spell.c spellretention
            if not b[0] - 1 <= pc <= b[1] + 1:
                ret = (max(b[0] - 1, 0) + b[1]) * 100 - (turn - wt)
        out.append(f'spell {name} {max(0, min(KEEN, ret))}')
    return out


def bag_lines(inv):
    """what is inside each carried container, after every carried item: 'item in=L ...'; a container inside one gets a
    letter no carried item has, and its own contents follow it. Returns (lines, contents with no letter left for them)."""
    used = {it.get('l') for it in inv}
    free = [c for c in reversed(LETTERS) if c not in used] + ['@']
    out, lost = [], 0
    for it in inv:
        l = it.get('l')
        if not (l and l.isalpha()) or item_line(it) is None:
            lost += sum(1 + len(x.get('in') or ()) for x in it.get('in') or ())
            continue
        for x in it.get('in') or ():
            if x.get('in') and free:
                y = free.pop(0)
                out.append(item_line(x, (f'in={l}', f'let={y}')))
                out += [item_line(z, (f'in={y}',)) for z in x['in']]
            else:
                out.append(item_line(x, (f'in={l}',)))
                lost += len(x.get('in') or ())
    return [ln for ln in out if ln], lost


PAST_MEDUSA = re.compile(r'level (castle|valley|sanctum|wizard\d|fakewiz\d|juiblex|orcus|asmodeus|baalz|tower\d|earth|air|fire|water'
                         r'|astral|gehennom|vlad)\b')


def _finish(out, rec, level_line):
    # a hero below Medusa's level has passed her: one made later would otherwise wait alive one staircase up
    extra = ['killed Medusa'] * bool(PAST_MEDUSA.match(level_line))
    where = level_line.split()[1]
    if where in PLANE_LEVELS or where in ('valley', 'sanctum', 'gehennom', 'vlad', 'juiblex', 'orcus', 'asmodeus', 'baalz') or where.startswith(('wizard', 'fakewiz', 'tower', 'gehennom')):
        extra += ['event gehennom_entered 1', 'achieve enter_gehennom']  # Gehennom is entered through the Valley
    if where in PLANE_LEVELS:
        # the planes are reached only by the invocation, which needs the Bell (the quest nemesis killed) and the Book (the
        # Wizard killed, so his harassment is on) and the vibrating square
        extra += ['event udemigod 1', 'event invoked 1', 'event uvibrated 1', 'quest got_quest 1', 'quest killed_nemesis 1',
                  'achieve amulet']
    text = '\n'.join(out)
    for item, ach in (('Bell of Opening', 'bell'), ('Book of the Dead', 'book'), ('Candelabrum of Invocation', 'menorah')):
        if item in text:
            extra.append(f'achieve {ach}')
    return '\n'.join(out + extra + [level_line]) + '\n'


RACE_MON = {'hum': 'human', 'elf': 'elf', 'dwa': 'dwarf', 'gno': 'gnome', 'orc': 'orc'}


# the artifacts that resist a curse 8 times in 10 (artilist.h SPFX_INTEL; sit.c rndcurse)
INTEL = {'excalibur', 'stormbringer', 'the eye of the aethiopica', 'the eyes of the overworld', 'the heart of ahriman',
         'the longbow of diana', 'the magic mirror of merlin', 'the master key of thievery', 'the mitre of holiness',
         'the orb of detection', 'the orb of fate', 'the palantir of westernesse', 'the platinum yendorian express card',
         'the sceptre of might', 'the staff of aesculapius', 'the tsurugi of muramasa'}


# where no rule of the game draws a value the tracker held open (what an unseen action did), the odds the 400 rule games
# give (scoreboard.py calibrate fit): how far the truth fell from the tracker's own value, and how often an unseen use or
# charge left the items as the tracker holds them
ODDS = json.load(open(f'{paths.REPO}/nethack/draw_odds.json')) if os.path.exists(f'{paths.REPO}/nethack/draw_odds.json') else {}


def width_band(lo, hi):
    """how wide bounds are, in four bands (1-2, 3-9, 10-29, 30 or more): the odds are kept by band"""
    return sum(hi - lo >= w for w in (3, 10, 30))


def edge(v, lo, hi):
    """where the tracker's own value sits in its bounds: 0 at the least, 2 at the most, 1 between"""
    return 0 if v <= lo else 2 if v >= hi else 1


def _near(rng, est, lo, hi, key):
    """a value within lo..hi, as far from the tracker's own one as the truth fell in the rule games, with bounds as wide and
    the tracker's value at the same edge of them"""
    off, band = ODDS.get('offset') or {}, width_band(lo, hi)
    pick = off.get(f'{key}|{band}|{edge(est, lo, hi)}') if isinstance(est, int) else None
    hist = {int(o): n for o, n in (pick or off.get(f'{key}|{band}') or off.get(key) or {}).items() if lo <= est + int(o) <= hi}
    if not isinstance(est, int) or not hist:
        return rng.randint(lo, hi)
    return est + rng.choices(list(hist), weights=list(hist.values()))[0]


def _rnz(rng, i, cap):
    """rnd.c rnz(i), its rne(4) capped at cap (5 below level 15, else level / 3)"""
    tmp, r = 1000 + rng.randrange(1000), 1
    while r < cap and not rng.randrange(4):
        r += 1
    tmp *= r
    return i * tmp // 1000 if rng.randrange(2) else i * 1000 // tmp


def _prayer(rec, rng):
    """the prayer timeout drawn as the game drew it: the draws since it was last known exactly (ledger.c PrayOp), one off
    each turn while above 0 (allmain.c)"""
    ops, now, v, t0 = rec.get('prayer_draws'), rec.get('turn'), None, None
    if not ops or not isinstance(now, int):
        return rec.get('prayer')
    for k, t, a, b in ops:
        if v is not None:
            v = max(0, v - (t - t0))
        t0 = t
        if k == 'set':
            v = a
        elif k == 'rnz' or (k == 'maybe_rnz' and rng.randrange(2)):  # a prayer whose end nothing showed: changed or not, even odds
            v = _rnz(rng, a, b)
        elif k == 'addrnz':
            v = (v or 0) + _rnz(rng, a, b)
        elif k == 'add':
            v = (v or 0) + a
        elif k == 'addrange':
            v = (v or 0) + rng.randint(a, b)
        elif k == 'sub':  # pray.c dosacrifice: "hopeful", so still above 0
            v = max(1, (v or 0) - rng.randint(a, b))
    return max(0, v - (now - t0)) if v is not None else rec.get('prayer')


def _charges(it):
    c = str(it.get('chg') if it.get('chg') is not None else '')
    n = c.rpartition(':')[2]
    return int(n) if n.lstrip('-').isdigit() else None


def _set_charges(it, v):
    r, sep, _ = str(it['chg']).rpartition(':')
    it['chg'] = f'{r}{sep}{v}'


def _events(rec, rng):
    """the unseen events whose effect the screen never settled (the tracker's ug, track.h Doubt), oldest first, each drawn
    by the game's own rule: a curse (sit.c rndcurse: rnd(6 / (1 + magic resistance + half spell damage)) picks among the
    non-gold items, a cursed one left, an intelligent artifact resisting 8 in 10, blessed to uncursed, uncursed to cursed;
    Magicbane wielded stops it 19 in 20), a charge spent by one of its candidates (none below 0), a use of n from one of its
    candidates; those charged to a guess give it back when another was the one. Whether an unseen use or charge did what
    the tracker took it to (ODDS kept), else one of the others was the one, each as likely"""
    inv, ev = rec.get('inv') or [], {}
    for it in inv:
        for g in it.get('ug') or ():
            ev.setdefault(g[0], (g[1], g[3], g[4], []))[3].append(it)
    props = (rec.get('props') or {}).get('p') or {}
    mr, hsd = 'antimagic' in props, 'half_spdam' in props
    bane = any('weapon' in (it.get('worn') or ()) and 'magicbane' in f"{it.get('base') or ''} {it.get('named') or ''}".lower() for it in inv)
    gone = set()
    for eid in sorted(ev):
        kind, a, b, its = ev[eid]
        its = [it for it in its if id(it) not in gone]
        if not its:
            continue
        if kind == 0:
            if bane and rng.randrange(20):
                continue
            for _ in range(rng.randint(1, 6 // (1 + mr + hsd))):
                j = rng.randrange(max(a, len(its)))
                it = its[j] if j < len(its) else None
                if not it or it.get('buc') not in ('blessed', 'uncursed'):
                    continue
                if (it.get('base') or '').lower() in INTEL and rng.randrange(10) < 8:
                    continue
                it['buc'] = 'uncursed' if it['buc'] == 'blessed' else 'cursed'
        elif rng.random() < ((ODDS.get('kept') or {}).get('charge' if kind in (1, 2) else 'use') or 0):
            continue
        elif kind in (1, 2):
            g = next((x for x in its if x.get('l') == chr(a)), None) if kind == 2 else None
            it = rng.choice([x for x in its if x is not g] or its)
            if kind == 2 and (g is it or g is None or _charges(g) is None):
                continue
            if g is not None:
                _set_charges(g, _charges(g) + 1)
            if _charges(it) is not None and _charges(it) > 0:
                _set_charges(it, _charges(it) - 1)
        else:
            g = next((x for x in its if x.get('l') == chr(b)), None) if kind == 4 else None
            it = rng.choice([x for x in its if x is not g] or its)
            if kind == 4 and (g is it or g is None):
                continue
            if g is not None:
                g['q'] = (g.get('q') or 1) + a
            q = (it.get('q') or 1) - a
            if q > 0:
                it['q'] = q
            else:
                gone.add(id(it))
    rec['inv'] = [it for it in inv if id(it) not in gone]


def sample(rec, k):
    """draw k of a start: what the screen left open drawn by the game's rules, so starts are spread as the games they may
    have been: the prayer timeout from its draws, Luck, the alignment record, the god's anger and nutrition within their
    bounds by the rule games' odds (_near), base strength uniformly, the unseen events on items, and every draw spec makes (an unidentified item's type, experience points, a timeout, a meal's remainder, a pet)
    with this draw's own stream"""
    r = copy.deepcopy(rec)
    r['draw'] = k
    rng = _rng(r, r.get('turn'), 'sample')
    r['prayer'] = _prayer(r, rng)
    for key, bk in (('luck', 'luck_bounds'), ('record', 'record_bounds'), ('anger', 'anger_bounds'), ('nutrition', 'nutrition_bounds'),
                    ('st_base', 'st_base_bounds')):
        if r.get(bk):
            r[key] = _near(rng, r.get(key), r[bk][0], r[bk][1], key)
    _events(r, rng)
    return r


def spec(rec, luck=None, align=None, prayer=None):
    st = rec.get('stats') or {}
    if luck is None:  # the snapshot's tracked u.uluck; a carried luckstone adds its 3 by itself
        luck = rec['luck'] if isinstance(rec.get('luck'), int) else 0
    if align is None:  # tracked u.ualign.record: the turn's cap unless something emptied it lately (tracker/src/ledger.c)
        align = rec['record'] if isinstance(rec.get('record'), int) else 10
    if prayer is None:  # tracked prayer timeout
        prayer = rec['prayer'] if isinstance(rec.get('prayer'), int) else 300
    out = ['skipbad']
    if isinstance(st.get('xl'), int):
        out.append(f"xl {st['xl']}")
    out += skill_lines(rec.get('props') or {})  # after xl: the levels gained give the slots the advances use
    out += spell_lines(rec.get('props') or {}, rec['turn'] if isinstance(rec.get('turn'), int) else 1)
    if isinstance(st.get('hp'), int) and isinstance(st.get('hpmax'), int) and st['hp'] > 0:
        out.append(f"hp {st['hp']} {max(st['hp'], st['hpmax'])}")
    if isinstance(st.get('pw'), int) and isinstance(st.get('pwmax'), int):
        out.append(f"pw {st['pw']} {max(st['pw'], st['pwmax'])}")
    if isinstance(st.get('exp'), int):
        out.append(f"exp {st['exp']}")
    elif rec.get('exp_bounds'):  # no showexp: a draw within the level's range (exper.c newuexp), its least at level 30
        lo, hi = rec['exp_bounds']
        out.append(f"exp {draw(rec, 'exp', lo, lo if hi is None else hi)}")
    # u.uhunger as the tracker counts it (ledger.c lg_hunger); without a count, the middle of the status's range
    nut = rec.get('nutrition')
    out.append(f"nutrition {nut if isinstance(nut, int) else NUTRITION.get(st.get('hunger'), 575)}" + (' fainted' if st.get('hunger') == 'Fainted' else ''))
    for k, name in CONDUCT.items():  # the tracker's counts, 0 too: ph_build's own wishes (objnam.c readobjnam) would count an artifact
        if isinstance((rec.get('conduct') or {}).get(k), int):
            out.append(f"conduct {name} {rec['conduct'][k]}")
    inv = rec.get('inv') or []
    bonus, gop = attr_bonus(inv, rec.get('role'))  # ph_build takes Weak's and wounded legs' passing losses from the status
    for k, name in (('dx', 'Dx'), ('co', 'Co'), ('in', 'In'), ('wi', 'Wi'), ('ch', 'Ch')):
        if isinstance(st.get(k), int) and bonus[k] is not None:
            out.append(f"attr {name} {min(25, max(3, st[k] - bonus[k]))}")
    if isinstance(rec.get('st_base'), int):  # the tracker's base, carried under gauntlets of power (within st_base_bounds: the value no draw moved), less Weak's loss
        out.append(f"attr St {st_text(max(3, rec['st_base'] - (st.get('hunger') in ('Weak', 'Fainting', 'Fainted'))))}")
    elif isinstance(st.get('st_raw'), int) and st['st_raw'] != 125 and not gop and bonus['st'] is not None:
        out.append(f"attr St {st_text(min(125, max(3, st['st_raw'] - bonus['st'])))}")
    props = (rec.get('props') or {}).get('p') or {}
    for p, src in sorted(props.items()):
        if p in INTRINSIC_OK and 'outside' in src:
            out.append(f'intrinsic {p}')
    out += status_lines(rec, props)
    if isinstance(rec.get('turn'), int) and rec['turn'] > 1:
        out.append(f"turn {rec['turn']}")
    out += [f'luck {luck}', f'align {align}', f'prayer {prayer}']
    if rec.get('anger'):  # u.ugangr as the ledger counts it (a failed prayer too soon, a pet lost in a trap)
        out.append(f"anger {int(rec['anger'])}")
    own = RACE_MON.get((rec.get('race') or '').lower()[:3])  # ph_build refuses the hero's own race
    out += [f'genocide {w}' for w in rec.get('genocided') or () if w != own and w in MON]
    out += pet_lines(rec) + lycn_lines(rec)
    # the types the hero had identified (at_known), the ones a fresh game does not already name
    out += [f'know {CANON[t]}' for t in rec.get('known') or () if t in CANON and t in BY_NLE and not BY_NLE[t]['known']]
    draw_unknown(rec)
    eaten_left(rec)
    lines = []
    for it in inv:
        ln = item_line(it, lucky=bool(rec.get('moreluck')))
        if ln:
            order = min((WEAR_ORDER.index(s) for s in it.get('worn') or [] if s in WEAR_ORDER), default=len(WEAR_ORDER))
            lines.append((order, ln))
    out += [ln for _, ln in sorted(lines, key=lambda x: x[0])]
    out += bag_lines(inv)[0]
    br, sp, d = st.get('branch'), st.get('special'), st.get('depth')
    ENTRY = {'sokoban': 'soko4', 'mines': 'mines:1', 'gehennom': 'valley', 'vlad': 'tower3', 'quest': 'quest:1', 'endgame': 'earth',
             'ludios': 'knox'}
    if rec.get('pt') == 'special':
        sp = rec['pv']
    elif rec.get('pt') == 'branch' and rec['pv'] in ENTRY:
        return _finish(out, rec, f"level {ENTRY[rec['pv']]}" + ('' if rec['pv'] in ('endgame', 'ludios') else ' at up'))
    if sp in SPECIAL:
        return _finish(out, rec, f'level {SPECIAL[sp]} at up')
    elif br == 'endgame':
        loc = (st.get('loc') or '').lower()
        return _finish(out, rec, f"level {next((v for k, v in PLANES.items() if k in loc), 'earth')}")
    elif br in ('mines', 'gehennom', 'vlad', 'sokoban') and isinstance(d, int):
        return _finish(out, rec, f'level {br} depth {d} at up')
    elif br == 'quest':
        out.append(f"level quest:{st.get('home') or 1} at up")
    elif br == 'ludios':
        out.append('level knox')
    elif isinstance(d, int):
        out.append(f'level depth {d} at up')
    return '\n'.join(out) + '\n'


def _run(man, out):
    """build_ckpts over a manifest in parallel -> {name: its result fields}; OUT/results.tsv"""
    jobs, ps, res = open(man).readlines(), [], {}
    for k in range(PROCS):
        open(f'{man}.{k}', 'w').writelines(jobs[k::PROCS])
        ps.append(subprocess.Popen([f'{paths.TOOLS}/build_ckpts', f'{paths.PH}/build/dat', f'{man}.{k}', f'{out}/ckpt'],
                                   stdout=open(f'{out}/results.{k}.tsv', 'w'), stderr=subprocess.DEVNULL))
    for p in ps:
        p.wait()
    with open(f'{out}/results.tsv', 'w') as o:
        for k in range(PROCS):
            for l in open(f'{out}/results.{k}.tsv'):
                o.write(l); res[l.split('\t')[0]] = dict(x.split('=', 1) for x in l.rstrip('\n').split('\t')[1:] if '=' in x)
            os.remove(f'{out}/results.{k}.tsv'); os.remove(f'{man}.{k}')
    return res


PROCS = int(os.environ.get('KIT_PROCS', 8))
U = lambda s: int(hashlib.sha1(s.encode()).hexdigest()[:13], 16) / 16.0 ** 13
held = lambda player: int(hashlib.sha1(player.encode()).hexdigest(), 16) % 10 == 0


def select(pt, pv):
    """the ascensions of VERSIONS that reach a profile point with the pack listed in full in the last WINDOW turns:
    [(trajectory file, player, health flags at the point)], by game id"""
    db = sqlite3.connect(f'file:{paths.OUT}/games.sqlite?mode=ro', uri=True)
    return db.execute(f"""SELECT g.file, g.name, sum(m.flags != '') FROM marks m JOIN games g USING (gameid)
                       WHERE m.kind = ? AND m.value IS ? AND g.death LIKE 'ascended%' AND g.version IN ({','.join('?' * len(VERSIONS))})
                       AND m.stale <= ? GROUP BY g.gameid ORDER BY g.gameid""", (pt, pv, *VERSIONS, WINDOW)).fetchall()


def _specs(job):
    """one start's specs (one per draw), written to OUT/specs -> [(name, player, manifest row, meta)]"""
    f, player, pt, pv, draws, levels, out = job
    r0, res = at_known(f'{paths.OUT}/traj/{f}', pt, pv), []
    for k in range(draws) if draws else (None,):
        r = r0 if k is None else sample(r0, k)
        name = f"{pv}_{r['gameid']}" if k is None else f"{pv}_{k}{r['gameid']}"
        text = spec(r)
        if levels:
            text = re.sub(r'(?m)^level .*$', levels[int(hashlib.sha1(name.encode()).hexdigest(), 16) // 10 % len(levels)], text)
        open(f'{out}/specs/{name}.spec', 'w').write(text)
        st = r['stats']
        res.append((name, player, f"{name}\t{options(r)}\t{out}/specs/{name}.spec\t{ac_column(r)}\n",
                    {'xl': st.get('xl'), 'hpmax': st.get('hpmax'), 'ac': st.get('ac'), 'depth': st.get('depth'), 'role': r['role'],
                     'player': player, 'props': sorted(((r.get('props') or {}).get('p') or {}).keys()),
                     'inv': [it.get('base') for it in r.get('inv') or [] if it.get('base')]}))
    return res


def build(out, pt, pv, n=0, *levels):
    draws = 0
    if '--draws' in levels:  # K draws of each start (sample), named PV_KGAMEID: draw 0 keeps the start's own seed
        i = levels.index('--draws')
        draws, levels = int(levels[i + 1]), levels[:i] + levels[i + 2:]
    for d in ('specs', 'ckpt'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    q = select(pt, pv)
    flagged = sum(1 for r in q if r[2])
    recs = [r for r in q if not r[2]]
    recs = recs[:int(n)] if int(n) > 0 else recs
    meta, who = {}, {}
    jobs = [(f, player, pt, pv, draws, levels, out) for f, player, _ in recs]
    with open(f'{out}/build_manifest.tsv', 'w') as man, multiprocessing.get_context('fork').Pool(PROCS) as pool:
        for states in pool.imap(_specs, jobs, chunksize=4):
            for name, player, row, m in states:
                who[name] = player
                man.write(row)
                meta[name] = m
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    res = _run(f'{out}/build_manifest.tsv', out)
    ok = {k: v for k, v in res.items() if v.get('rc') == '0'}
    with open(f'{out}/manifest.tsv', 'w') as man, open(f'{out}/manifest_train.tsv', 'w') as tr, open(f'{out}/manifest_heldout.tsv', 'w') as ho:
        for ln in open(f'{out}/build_manifest.tsv'):
            name, opts = ln.split('\t')[:2]
            if name in ok:
                row = f'{name}\t{opts}\t{out}/ckpt/{name}.ckpt\n'
                man.write(row)
                (ho if held(who[name]) else tr).write(row)
    deps = sorted(int(v['depth']) for v in ok.values())
    print(f"{pt}:{pv}: {flagged} states left out on a health flag; {len(ok)} of {len(recs) * max(1, draws)} built ({len(recs)} starts), "
          f"{sum(held(who[k]) for k in ok)} held out ({len({who[k] for k in ok})} players); depth p10/p50/p90 "
          f"{deps[len(deps) // 10] if deps else '-'}/{deps[len(deps) // 2] if deps else '-'}/{deps[9 * len(deps) // 10] if deps else '-'}")


TIERS = (1.0, 0.75, 0.5, 0.25, 0.0)
DRAWS = 8
QUEST = re.compile(r'Amulet of Yendor|Bell of Opening|Candelabrum of Invocation|Book of the Dead')
FLAG = re.compile(r'^(?:worn|wield|swap|twoweap|quiver|lring|rring|unid|nobuc|noench|rknown|known|(let|in)=(.))$')


def flags(ln):
    """the letter an item line gives its item and the letter of the container it goes into"""
    fl = {}
    for tok in ln.split()[1:]:
        m = FLAG.match(tok)
        if not m:
            break
        if m.group(1):
            fl[m.group(1)] = m.group(2)
    return fl.get('let'), fl.get('in')


def thin_spec(name, spec, f, prot):
    """every item line has its own draw, the ones inside a bag too, and the quest items always stay; a bag stays while
    anything in it stays (and the bag holding that bag)"""
    lines = spec.splitlines()
    items = [ln for ln in lines if ln.startswith('item ')]
    quest = lambda ln: QUEST.search(ln) and 'cheap plastic' not in ln
    keep = [U(f'{name}:{i}') < f or bool(quest(ln)) for i, ln in enumerate(items, 1)]
    at = {flags(ln)[0]: k for k, ln in enumerate(items) if flags(ln)[0]}
    grew = True
    while grew:
        grew = False
        for k, ln in enumerate(items):
            box = at.get(flags(ln)[1])
            if keep[k] and box is not None and not keep[box]:
                keep[box] = grew = True
    out, kept, i = [], [], 0
    for ln in lines:
        if ln.startswith('item '):
            i += 1
            if not keep[i - 1]:
                continue
            kept.append(ln[5:])
        if ln.startswith('level '):
            out.append(f"levelseed {re.search(r'[0-9]+', name).group()}")
        out.append(ln)
    return '\n'.join(out) + f'\nprotection {prot}\n' * (prot > 0), kept, i


def thin(src, out, mode, n=0):
    """the starts of a built library with thinned kits: specs, build_manifest.tsv, meta.json; `ckpts OUT` builds them"""
    src, out, n = src.rstrip('/'), out.rstrip('/'), int(n)
    os.makedirs(f'{out}/specs', exist_ok=True)
    prot = {l.split('\t')[0]: int(re.search(r'\tprot=(\d+)', l).group(1)) for l in open(f'{src}/results.tsv') if '\tprot=' in l}
    rows = [l.rstrip('\n').split('\t') for l in open(f"{src}/manifest_{'train' if mode == 'train' else 'heldout'}.tsv")]
    rows = rows[:n] if n > 0 else rows
    specf = {l.split('\t')[0]: l.split('\t')[2] for l in open(f'{src}/build_manifest.tsv')}
    meta, jobs = {}, []
    for name, opts, _ in rows:
        text0 = open(specf[name]).read()
        # the leading number of a name seeds the map: one map per start
        if mode == 'train':
            states = [(name, name, U(name + ':f'))]
        elif mode == 'draws':
            states = [(f'{name}_d{k}', f'{name}_d{k}', U(f'{name}_d{k}:f')) for k in range(DRAWS)]
        else:
            states = [(f'{name}_f{round(100 * f):02d}', name, f) for f in TIERS]
        for new, seed, f in states:
            text, kept, total = thin_spec(seed, text0, f, prot[name])
            open(f'{out}/specs/{new}.spec', 'w').write(text)
            meta[new] = {'src': name, 'f': f, 'items': total, 'kept': kept}
            jobs.append(f'{new}\t{opts}\t{out}/specs/{new}.spec\n')
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    open(f'{out}/build_manifest.tsv', 'w').writelines(jobs)
    json.dump({'mode': mode, 'rows': rows}, open(f'{out}/thin.json', 'w'))
    print(f'{out}: {len(jobs)} specs')


def ckpts(out):
    """the checkpoints and manifests of a thinned library (thin), with the engine of PUFFERHACK and PH_TOOLS"""
    out = out.rstrip('/')
    os.makedirs(f'{out}/ckpt', exist_ok=True)
    t = json.load(open(f'{out}/thin.json'))
    mode, rows = t['mode'], t['rows']
    res = _run(f'{out}/build_manifest.tsv', out)
    ok = lambda new: res.get(new, {}).get('rc') == '0'  # as the source library: a skipped item is not a failed start
    if mode in ('train', 'draws'):
        names = [(name, opts) for name, opts, _ in rows] if mode == 'train' else \
            [(f'{name}_d{k}', opts) for name, opts, _ in rows for k in range(DRAWS)]
        good = [(n_, o_) for n_, o_ in names if ok(n_)]
        open(f'{out}/manifest_{mode}.tsv', 'w').writelines(f'{n_}\t{o_}\t{out}/ckpt/{n_}.ckpt\n' for n_, o_ in good)
        print(f'{out}: {len(good)} of {len(names)} built')
        return
    tag = lambda f: f'f{round(100 * f):02d}'
    good = [r for r in rows if all(ok(f'{r[0]}_{tag(f)}') for f in TIERS)]  # the same starts, in the same order, in every tier
    for f in TIERS:
        open(f'{out}/manifest_{tag(f)}.tsv', 'w').writelines(f'{r[0]}_{tag(f)}\t{r[1]}\t{out}/ckpt/{r[0]}_{tag(f)}.ckpt\n' for r in good)
    print(f'{out}: {len(good)} of {len(rows)} starts built in all tiers')


if __name__ == '__main__':
    cmds = {'build': build, 'thin': thin, 'ckpts': ckpts}
    if paths.want_help() or len(sys.argv) < 3 or sys.argv[1] not in cmds:
        paths.usage(__file__, 0 if paths.want_help() else 2)
    cmds[sys.argv[1]](*sys.argv[2:])
