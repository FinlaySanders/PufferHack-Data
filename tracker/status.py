"""Bottom-line (status) parsing for NetHack 3.4.3-3.6.6, tty and curses, 2 or 3 lines.

Token based: fields are found by their labels wherever they sit, so spacing (tty single, curses
double), hitpointbar brackets, statushilites colours and the 3-line layout need no special cases.
Field formats: src/botl.c:60-160 (bot1str/bot2str), botl.c:516-541 (initblstats labels),
describe_level botl.c:386-407, endgamelevelname dungeon.c:2790-2815; tty condition and
encumbrance abbreviations win/tty/wintty.c:3672-3694, Dlvl->Dl shrink wintty.c:4258-4272;
curses conditions cut with '+' win/curses/cursstat.c:1025-1087, 'S:' stripped cursstat.c:464-469.
"""
import re

# canonical condition / hunger / encumbrance names, keyed by every spelling the interfaces print
_COND = {
    'Stone': ('Stone', 'Ston', 'Sto'), 'Slime': ('Slime', 'Slim', 'Slm'), 'Strngl': ('Strngl', 'Stngl', 'Str'),
    'FoodPois': ('FoodPois', 'Fpois', 'Poi'), 'TermIll': ('TermIll', 'Ill'), 'Blind': ('Blind', 'Blnd', 'Bl'),
    'Deaf': ('Deaf', 'Def', 'Df'), 'Stun': ('Stun', 'St'), 'Conf': ('Conf', 'Cnf', 'Cf'),
    'Hallu': ('Hallu', 'Hal', 'Hl'), 'Lev': ('Lev', 'Lv'), 'Fly': ('Fly', 'Fl'), 'Ride': ('Ride', 'Rid', 'Rd'),
}
_HUNGER = {'Satiated': 'Satiated', 'Hungry': 'Hungry', 'Weak': 'Weak', 'Fainting': 'Fainting',
           'Fainted': 'Fainted', 'Starved': 'Starved'}
_ENC = {
    'Burdened': ('Burdened', 'Burden', 'Brd'), 'Stressed': ('Stressed', 'Stress', 'Strs'),
    'Strained': ('Strained', 'Strain', 'Strn'), 'Overtaxed': ('Overtaxed', 'Overtax', 'Ovtx'),
    'Overloaded': ('Overloaded', 'Overload', 'Ovld'),
}
COND_WORDS = {s: k for k, v in _COND.items() for s in v}
ENC_WORDS = {s: k for k, v in _ENC.items() for s in v}
CONDITIONS = tuple(_COND)  # botl.h BL_MASK_* order
COND_BIT = {k: 1 << i for i, k in enumerate(CONDITIONS)}
HUNGER_INDEX = {'Satiated': 0, None: 1, 'Hungry': 2, 'Weak': 3, 'Fainting': 4, 'Fainted': 5, 'Starved': 6}
ENC_INDEX = {None: 0, 'Burdened': 1, 'Stressed': 2, 'Strained': 3, 'Overtaxed': 4, 'Overloaded': 5}
ALIGN_INDEX = {'Chaotic': -1, 'Neutral': 0, 'Lawful': 1, 'Unaligned': -128}

_RX = {
    'st': re.compile(r'(?<![A-Za-z])St:\s*(\d+)(?:/(\d+|\*\*))?'),
    'dx': re.compile(r'(?<![A-Za-z])Dx:\s*(\d+)'),
    'co': re.compile(r'(?<![A-Za-z])Co:\s*(\d+)'),
    'in': re.compile(r'(?<![A-Za-z])In:\s*(\d+)'),
    'wi': re.compile(r'(?<![A-Za-z])Wi:\s*(\d+)'),
    'ch': re.compile(r'(?<![A-Za-z])Ch:\s*(\d+)'),
    'hp': re.compile(r'(?<![A-Za-z])HP:\s*(-?\d+)\((-?\d+)\)'),
    'pw': re.compile(r'(?<![A-Za-z])Pw:\s*(-?\d+)\((-?\d+)\)'),
    'ac': re.compile(r'(?<![A-Za-z])AC:\s*(-?\d+)'),
    'xp': re.compile(r'(?<![A-Za-z])(?:Xp|Exp):\s*(\d+)(?:/(-?\d+))?'),
    'hd': re.compile(r'(?<![A-Za-z])HD:\s*(\d+)'),
    'turn': re.compile(r'(?<![A-Za-z])T:\s*(\d+)'),
    'score': re.compile(r'(?<![A-Za-z])S:\s*(\d+)'),
    'dlvl': re.compile(r'(?<![A-Za-z])(?:Dlvl|Dl):\s*(-?\d+)'),
    'home': re.compile(r'(?<![A-Za-z])Home\s+(\d+)'),
    'gold': re.compile(r'(?:^|\s)(\S):\s*(\d+)(?=\s+HP:|\s*$|\s)'),
    'align': re.compile(r'(?<![A-Za-z])(Lawful|Neutral|Chaotic|Unaligned)\b'),
}
_ENDGAME = re.compile(r'(?<![A-Za-z])(Astral Plane|End Game|(?:Plane of )?(?:Earth|Air|Fire|Water)(?= |$))')
_LUDIOS = re.compile(r'(?<![A-Za-z])Fort Ludios')
_BARE_SCORE = re.compile(r'(?:Lawful|Neutral|Chaotic|Unaligned)\s+(\d+)\s*\+?\s*$')
_TITLE = re.compile(r'^\s*\[?(.*?)\]?\s*St:')
# NAO's 3.4.3 curses patch: long labels (Str: Int: Wis: Dex: Con: Cha:), HP:15/15, Pw:3/3 and XP:<exp>/<level> (the level is
# second: 0/1 at turn 1, then 20/2, 41/3). Fallbacks only: a field is read this way when its standard label is absent.
_LONG = {'st': re.compile(r'(?<![A-Za-z])Str:\s*(\d+)(?:/(\d+|\*\*))?'), 'dx': re.compile(r'(?<![A-Za-z])Dex:\s*(\d+)'),
         'co': re.compile(r'(?<![A-Za-z])Con:\s*(\d+)'), 'in': re.compile(r'(?<![A-Za-z])Int:\s*(\d+)'),
         'wi': re.compile(r'(?<![A-Za-z])Wis:\s*(\d+)'), 'ch': re.compile(r'(?<![A-Za-z])Cha:\s*(\d+)'),
         'hp': re.compile(r'(?<![A-Za-z])HP:\s*(-?\d+)/(-?\d+)'), 'pw': re.compile(r'(?<![A-Za-z])Pw:\s*(-?\d+)/(-?\d+)'),
         'xp': re.compile(r'(?<![A-Za-z])XP:\s*(\d+)/(\d+)')}
_TITLE_LONG = re.compile(r'^\s*\[?(.*?)\]?\s*Str:')
# vertical status sidebars (curses), one field per line: NAO's 3.4.3 patch ('Hit Points:  12/12', 'Experience: <exp>/<level>')
# and 3.6 curses ('Hitpoints    : 12 (12)', 'Location : Dlvl:1', 'Experience : <level>/<exp>'); hunger, encumbrance and
# conditions as bare words. sidebar_lines() rewrites them as the two standard lines.
_SIDE_HP = re.compile(r'^\s*(Hit Points|Hitpoints)\s*:', re.M)
_SIDE_FIELD = re.compile(r'^\s*([A-Z][A-Za-z -]*?)\s*:\s*(.*?)\s*$')
_SIDE_KEY = {'strength': 'st', 'dexterity': 'dx', 'constitution': 'co', 'intelligence': 'in', 'wisdom': 'wi', 'charisma': 'ch',
             'alignment': 'align', 'dungeon level': 'dlvl', 'location': 'loc', 'gold': 'gold', 'hit points': 'hp',
             'hitpoints': 'hp', 'magic power': 'pw', 'power': 'pw', 'armor class': 'ac', 'armor-class': 'ac', 'experience': 'xp',
             'time': 'turn'}
_PAIR = re.compile(r'(-?\d+)\s*(?:/|\()\s*(-?\d+)')


def sidebar_lines(lines):
    """the standard two status lines for a vertical sidebar, or None when the lines are not one"""
    if not any(_SIDE_HP.search(x) for x in lines):
        return None
    patch = any(re.match(r'^\s*Hit Points\s*:', x) for x in lines)
    f, words, title = {}, [], None
    for x in lines:
        m = _SIDE_FIELD.match(x)
        if m and m.group(1).strip().lower() in _SIDE_KEY:
            f[_SIDE_KEY[m.group(1).strip().lower()]] = m.group(2)
        elif re.search(r'[A-Za-z]', x):
            t = x.strip().strip('[]').strip()
            if title is None and not f and ':' not in t:
                title = t
            elif f:
                words += t.split()
    if 'hp' not in f:
        return None
    l1 = f"{title or ''} St:{f.get('st', '')} Dx:{f.get('dx', '')} Co:{f.get('co', '')} In:{f.get('in', '')} Wi:{f.get('wi', '')} Ch:{f.get('ch', '')} {f.get('align', '')}"
    loc = f.get('loc') or ('Dlvl:' + f['dlvl'] if f.get('dlvl') else '')
    hp, pw, xp = _PAIR.search(f['hp']), _PAIR.search(f.get('pw', '')), _PAIR.search(f.get('xp', ''))
    l2 = loc + (f" $:{f['gold']}" if f.get('gold') else '')
    if hp:
        l2 += f' HP:{hp.group(1)}({hp.group(2)})'
    if pw:
        l2 += f' Pw:{pw.group(1)}({pw.group(2)})'
    if f.get('ac'):
        l2 += f" AC:{f['ac']}"
    if xp:
        lv, ex = (xp.group(2), xp.group(1)) if patch else (xp.group(1), xp.group(2))
        if 1 <= int(lv) <= 30:
            l2 += f' Xp:{lv}/{ex}'
    elif f.get('xp') and not patch and re.fullmatch(r'\d+', f['xp']) and 1 <= int(f['xp']) <= 30:
        l2 += f" Xp:{f['xp']}"  # the 3.6 sidebar shows the level first; a 3.4.3-patch value cut at the panel edge is the experience
                                 # points alone ('Experience: 520023' for 520023/16), so no level is read from it
    if f.get('turn'):
        l2 += f" T:{f['turn']}"
    return [l1.strip(), (l2 + ' ' + ' '.join(words)).strip()]


def parse(lines, edge=None):
    """Parse 2-3 status lines (top first). Returns a dict of the fields found; numbers are ints.
    Keys: title, st (display string), st_raw (3..125, 18/xx -> 18+xx, 18/** -> 118), dx co in wi ch,
    align, score, loc, depth (Dlvl number = depth), home (quest level shown as 'Home N', not a depth), dungeon ('main'|'quest'|'ludios'|'endgame'), gold,
    gold_sym, hp hpmax pw pwmax ac, xl exp (showexp), hd (polymorphed), turn, hunger, enc,
    conds (list), cond_more (curses '+': more conditions than shown), truncated (curses cut cond),
    edge_cut (edge[i]: line i reaches the window edge, so its last token was dropped as possibly cut)."""
    out = {}
    if not lines:
        return out
    side = sidebar_lines(lines) if len(lines) > 3 else None
    if side is not None:
        lines, edge = side, None
    if edge and any(edge):
        # a line that reaches the window edge may have been cut there (tty writes at most CO-1 columns,
        # wintty.c:2714; curses stops at the status window border): drop its last token when it can be partial.
        # Line 1 has no shrinking (S:83 for S:8300); lower lines shrink conditions to fit (wintty.c:3990-4020), so
        # only a labelled field there (T:12 for T:1234) is dropped.
        fixed = []
        for i, (ln, e) in enumerate(zip(lines, edge)):
            st = ln.rstrip()
            if e and ' ' in st.strip():
                head, last = st.rsplit(None, 1)
                if (i == 0 and last not in ALIGN_INDEX) or ':' in last:
                    st = head
                    out['edge_cut'] = True
                    m = re.match(r'^S:(\d+)$', last) if i == 0 else None
                    if m:
                        out['score_edge'] = int(m.group(1))  # the score, or the first digits of a longer one
                elif i > 0 and last not in COND_WORDS and last not in _HUNGER and last not in ENC_WORDS:
                    # a condition cut at the edge: keep it when its letters start exactly one condition
                    hit = {c for w, c in COND_WORDS.items() if w.startswith(last)}
                    if len(hit) == 1:
                        st = head + ' ' + min(w for w in _COND[hit.pop()] if w.startswith(last))
                        out['edge_cut'] = True
            fixed.append(st)
        lines = fixed
    l1 = lines[0]
    rest = ' '.join(lines[1:])
    full = l1 + ' ' + rest
    m = _TITLE.search(l1) or _TITLE_LONG.search(l1)
    if m:
        out['title'] = m.group(1).strip().rstrip(']').strip()
    for k in ('dx', 'co', 'in', 'wi', 'ch', 'ac', 'hd', 'turn'):
        m = _RX[k].search(full) or (_LONG[k].search(full) if k in _LONG else None)
        if m:
            out[k] = int(m.group(1))
    m = _RX['st'].search(full) or _LONG['st'].search(full)
    if m:
        base, ext = int(m.group(1)), m.group(2)
        out['st'] = m.group(0).split(':', 1)[1].strip()
        out['st_raw'] = (base if base <= 18 else base + 100) if ext is None else 18 + (100 if ext == '**' else int(ext))
    for k in ('hp', 'pw'):
        m = _RX[k].search(full) or _LONG[k].search(full)
        if m:
            out[k], out[k + 'max'] = int(m.group(1)), int(m.group(2))
    m = _RX['xp'].search(full)
    if m:
        out['xl'] = int(m.group(1))
        if m.group(2) is not None:
            out['exp'] = int(m.group(2))
    else:
        m = _LONG['xp'].search(full)
        if m and 1 <= int(m.group(2)) <= 30:
            out['xl'], out['exp'] = int(m.group(2)), int(m.group(1))
    m = _RX['score'].search(full)
    if m:
        out['score'] = int(m.group(1))
    else:
        m = _BARE_SCORE.search(l1)
        if m:
            out['score'] = int(m.group(1))
    ta = _TITLE.search(l1) or _TITLE_LONG.search(l1)
    m = _RX['align'].search(full, ta.end() if ta else 0)  # after the title: a player may be named 'Chaotic'
    if m:
        out['align'] = m.group(1)
    m = _RX['dlvl'].search(full)
    if m:
        out['loc'], out['depth'], out['dungeon'] = 'Dlvl:%s' % m.group(1), int(m.group(1)), 'main'
    else:
        m = _RX['home'].search(full)
        if m:
            out['loc'], out['home'], out['dungeon'] = 'Home %s' % m.group(1), int(m.group(1)), 'quest'
        elif _LUDIOS.search(full):
            out['loc'], out['dungeon'] = 'Fort Ludios', 'ludios'
        else:
            m = _ENDGAME.search(rest) or _ENDGAME.search(l1)
            if m:
                out['loc'], out['dungeon'] = m.group(1), 'endgame'
    hp = full.find('HP:')
    if hp > 0:
        pre = full[:hp].rstrip()
        m = re.search(r'(\S):\s*(\d+)$', pre)
        if m:
            out['gold_sym'], out['gold'] = m.group(1), int(m.group(2))
    # conditions, hunger and encumbrance: words after the last numeric field of the lower lines
    tail = rest
    m = _RX['turn'].search(rest)
    if m:
        tail = rest[m.end():]
    else:
        for k in ('xp', 'hd', 'ac'):
            m = _RX[k].search(rest) or (_LONG['xp'].search(rest) if k == 'xp' else None)
            if m:
                tail = rest[m.end():]
                break
    if len(lines) >= 3:
        tail = tail + ' ' + ' '.join(lines[1:2])  # 3-line tty: hunger/cap on line 2, conditions on line 3
    conds = []
    for w in tail.split():
        if w.endswith('/'):
            w = w[:-1]
        if w in COND_WORDS:
            c = COND_WORDS[w]
            if c not in conds:
                conds.append(c)
        elif w in _HUNGER:
            out['hunger'] = _HUNGER[w]
        elif w in ENC_WORDS:
            out['enc'] = ENC_WORDS[w]
        elif w.endswith('+'):
            out['cond_more'] = True
            stem = w[:-1]
            hit = [c for c in CONDITIONS if stem and c.startswith(stem)]
            if len(hit) == 1 and hit[0] not in conds:
                conds.append(hit[0])
                out['truncated'] = True
    out['conds'] = conds
    return out


def cond_mask(conds):
    m = 0
    for c in conds or ():
        m |= COND_BIT.get(c, 0)
    return m


def str_display(raw):
    """3..125 -> the status string (botl.c:22-38 get_strength_str: 19..117 = 18/01..18/99, 118 = 18/**)."""
    if raw > 118:
        return '%d' % (raw - 100)
    if raw == 118:
        return '18/**'
    if raw > 18:
        return '18/%02d' % (raw - 18)
    return '%d' % raw
