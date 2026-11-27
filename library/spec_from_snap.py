# spec_from_snap.py: a tracked snapshot (out/snap, out/ascension/run) -> PufferHack start state: NetHack options (the character)
# and a ph_build spec (src/ph_build.c). Unknown to the tracker and so set to defaults: base attributes hidden by gauntlets of
# power; divine protection comes from the AC (build_ckpts.c). What is inside the bags, the spells with the turns each is
# still known for, and the skill levels come from the tracker (take-out menus, the spell menu and study messages, #enhance);
# the free skill slots are what the levels gained leave after those advances. Luck, the alignment record, the prayer
# timeout, the god's anger and the genocided species come from the tracker's ledgers (luck.py, piety.py).
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import aggregate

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
           'vlad_1': 'tower1', 'vlad_2': 'tower2', 'vlad_3': 'tower3'}
PLANES = {'earth': 'earth', 'air': 'air', 'fire': 'fire', 'water': 'water', 'astral': 'astral'}
INTRINSIC_OK = {'fire_res', 'cold_res', 'sleep_res', 'disint_res', 'shock_res', 'poison_res', 'acid_res', 'stone_res', 'drain_res',
                'sick_res', 'see_invis', 'telepat', 'warning', 'searching', 'infravision', 'stealth', 'teleport', 'teleport_control',
                'polymorph_control', 'regeneration', 'energy_regeneration', 'protection', 'slow_digestion', 'fast', 'free_action',
                'reflecting', 'antimagic', 'halluc_res', 'jumping', 'invis', 'displaced'}


# PufferHack's default options (ph_config_default) with the character in the name, as NLE does
DEFAULT_REST = ('autopickup,color,disclose:+i +a +v +g +c +o,mention_walls,nobones,nocmdassist,nolegacy,nosparkle,'
                'pickup_burden:unencumbered,pickup_types:$?!/,runmode:teleport,showexp,showscore,time')


def options(rec):
    who = '-'.join(x.lower()[:3] for x in (rec['role'], rec['race'], rec['align0'], rec['gender0']))
    return f'name:Agent-{who},{DEFAULT_REST}'


KEEN = 20000  # spell.c: turns a spell is known for after its book is read
LETTERS = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
HOLDING = re.compile(r'\b(hold\w*|boh)\b', re.I)
BAG_FULL = 10  # stacks inside: unidentified bags at game end, 47 of 57 with this many are bags of holding, 3 of 12 below


def item_line(it, pre=()):
    flags, words = list(pre), []
    if (it.get('q') or 1) > 1:
        words.append(str(it['q']))
    if it.get('buc'):
        words.append(it['buc'])
    else:
        flags.append('nobuc')
    if it.get('pre'):  # 3.7 words the 3.6 wish parser does not know: tempered is its 'fixed', cracked has no 3.6 form
        words += [w for w in it['pre'].replace('tempered', 'fixed').split() if w != 'cracked']
    if it.get('spe') is not None:
        words.append(f"{it['spe']:+d}")
    elif it.get('cls') in ('[', ')', '=', '/') and it.get('otyp') is not None:
        flags.append('noench')
    base = it.get('base') or ''
    if not base or base.startswith('(') or it.get('k') == 'placeholder' or base.startswith('cheap plastic imitation'):
        return None
    art = aggregate.ART_LOWER.get(base.lower()) or aggregate.ART_LOWER.get((it.get('named') or '').lower())
    if art:
        name = art  # an artifact by its name
    elif it.get('otyp') is not None:
        name = aggregate.CANON.get(it['otyp'], base)  # the type's own name, not its appearance or the shown singular
    elif it.get('id'):
        # the type it turned out to be (snap.identities). The hero does not know it yet, unless their own call label says
        # that type: a label is knowledge the agent cannot read, so such an item is given identified
        if not it.get('id_known'):
            flags.append('unid')
        name = aggregate.CANON.get(it.get('id_otyp'), it['id'])
    else:
        flags.append('unid')
        m = re.match(r'^(\w+) (gem|stone)$', base)
        name = f'worthless piece of {m.group(1)} glass' if m and m.group(2) == 'gem' else base  # mostly glass, unidentified
        if base == 'gray stone':
            name = 'luckstone'  # what a carried one mostly is; the wish parser would make a loadstone one time in four
        n_in = it.get('n_in') or len(it.get('in') or []) or (it.get('in_seen') or [0])[0]
        if base == 'bag' and n_in:
            # a bag with things in it is not a bag of tricks; a well filled one is a bag of holding four times in five
            name = 'bag of holding' if n_in >= BAG_FULL or HOLDING.search(it.get('called') or '') else 'sack'
    words.append(name)
    if it.get('chg'):
        words.append(f"({it['chg']})")
    if it.get('named') and not art and it['named'].lower() != base.lower() and '(' not in it['named']:  # the wish parser cuts at '('
        words.append(f"named {it['named']}")
    for s in it.get('worn') or []:
        if s in WEAR:
            flags.append(WEAR[s])
    if it.get('l') and it['l'].isalpha():
        flags.append('let=' + it['l'])
    return 'item ' + ' '.join(dict.fromkeys(flags)) + (' ' if flags else '') + ' '.join(words)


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
    shown, the middle of the band, aged since. No spell tracked: the fresh hero's own, aged by the game's turns."""
    sp = props.get('spells') or {}
    if not sp:
        return [f'spellage {turn}'] if turn > 1 else []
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
    return '\n'.join(out + ['killed Medusa'] * bool(PAST_MEDUSA.match(level_line)) + [level_line]) + '\n'


RACE_MON = {'hum': 'human', 'elf': 'elf', 'dwa': 'dwarf', 'gno': 'gnome', 'orc': 'orc'}


def spec(rec, luck=None, align=None, prayer=None):
    st = rec.get('stats') or {}
    if luck is None:  # the snapshot's tracked u.uluck; a carried luckstone adds its 3 by itself
        luck = rec['luck'] if isinstance(rec.get('luck'), int) else 0
    if align is None:  # tracked u.ualign.record: the turn's cap unless something emptied it lately (tracker piety.py)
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
    inv = rec.get('inv') or []
    worn = {s: it for it in inv for s in it.get('worn') or []}
    bonus = {'in': 0, 'wi': 0, 'dx': 0, 'co': 0, 'ch': 0, 'st': 0}
    for s, it in worn.items():
        b, sp = (it.get('base') or ''), it.get('spe') or 0
        if 'helm of brilliance' in b:
            bonus['in'] += sp; bonus['wi'] += sp
        elif 'gauntlets of dexterity' in b:
            bonus['dx'] += sp
        elif 'ring of gain strength' in b:
            bonus['st'] += sp
        elif 'ring of gain constitution' in b:
            bonus['co'] += sp
        elif 'ring of adornment' in b:
            bonus['ch'] += sp
    gop = any('gauntlets of power' in (it.get('base') or '') for it in worn.values())
    for k, name in (('dx', 'Dx'), ('co', 'Co'), ('in', 'In'), ('wi', 'Wi'), ('ch', 'Ch')):
        if isinstance(st.get(k), int):
            out.append(f"attr {name} {min(25, max(3, st[k] - bonus[k]))}")
    if st.get('st') and not gop and not bonus['st']:
        out.append(f"attr St {st['st']}")
    props = (rec.get('props') or {}).get('p') or {}
    for p, src in sorted(props.items()):
        if p in INTRINSIC_OK and 'outside' in src:
            out.append(f'intrinsic {p}')
    if isinstance(rec.get('turn'), int) and rec['turn'] > 1:
        out.append(f"turn {rec['turn']}")
    out += [f'luck {luck}', f'align {align}', f'prayer {prayer}']
    if rec.get('anger'):  # the tracker knows that the god is angry, not how angry: 1 is the least
        out.append('anger 1')
    own = RACE_MON.get((rec.get('race') or '').lower()[:3])  # ph_build refuses the hero's own race
    out += [f'genocide {w}' for w in rec.get('genocided') or () if w != own]
    lines = []
    for it in inv:
        ln = item_line(it)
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
