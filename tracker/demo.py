#!/usr/bin/env python3
"""A clip of a game in PufferLib's NetHack renderer (demo_render in ocean/nethack/nethack.c, drawn as its web shell draws
it): the message log, the map from the recording's own screen, the status lines and the inventory pane, all but the map
filled from the tracker. Underneath, a live table, one row per part as the README's chart has them: green exact, amber a
range, grey what the hero never learned; a row lights up as it changes. On an engine game every turn of the clip is checked
as the scoreboard checks it (score_engine), so each part's correct and covered numbers accumulate as it plays, the game's
own value stands beside each hidden counter, and a miss shows in red. python tracker/demo.py GAME_DIR TURN0 TURN1
OUT.webp [--fps N] [--scale K] (Pillow and ffmpeg): lossless at twice the shell's pixels, or OUT.gif, or OUT.png for the
last frame only. The README's docs/demo.webp: groundtruth/g001681_1bc38af61e73a4e1 (held out), turns 70599-70639, the
40 turns of its last quarter with the most messages."""
import argparse
import bisect
import glob
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
import scoreboard  # noqa: E402
import track  # noqa: E402
from tracker import binding, trajectory  # noqa: E402
from tracker.view import DEC_TO_UNICODE  # noqa: E402

# the web shell (ocean/nethack/web_shell.html): background, text, and the colour of each SGR code the renderer prints
BG, FG, CYAN, LIT, MISS = (11, 11, 16), (200, 200, 207), (0, 187, 187), (22, 35, 63), (70, 22, 26)
SGR = {30: '3a3a45', 31: 'e05555', 32: '4fb455', 33: 'c8a03c', 34: '5a78e0', 35: 'b060c0', 36: '3ab5b5', 37: 'c8c8cf',
       90: '6a6a78', 91: 'ff7a7a', 92: '7ce07c', 93: 'ffd75f', 94: '8fa8ff', 95: 'e08fe0', 96: '6fe0e0', 97: 'ffffff'}
SGR = {k: tuple(int(v[i:i + 2], 16) for i in (0, 2, 4)) for k, v in SGR.items()}
TTY = [SGR[c] for c in (90, 31, 32, 33, 34, 35, 36, 37, 90, 91, 92, 93, 94, 95, 96, 97)]  # demo_ansi_clr
EXACT, RANGE, UNKNOWN = SGR[32], SGR[33], SGR[90]
COLS, ROWS, MSGS, INV_W = 79, 21, 10, 42  # NH_COLS, NH_ROWS, the message box, DEMO_INV_W
WIDTH = COLS + 2 + INV_W + 3
BOX = {'─': 'lr', '│': 'ud', '┌': 'rd', '┐': 'ld', '└': 'ur', '┘': 'ul', '┼': 'lrud', '┴': 'lru', '┬': 'lrd', '┤': 'udl', '├': 'udr'}
ORDER = '$")[%?+!=/(*`0_'  # demo_inv_order
CLASS = dict(zip(ORDER, ('Coins', 'Amulets', 'Weapons', 'Armor', 'Comestibles', 'Scrolls', 'Spellbooks', 'Potions', 'Rings', 'Wands',
                         'Tools', 'Gems/Stones', 'Boulders/Statues', 'Iron balls', 'Chains')))
LOOKS = ')[="!?+/*('  # classes whose types have appearances
ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk', 'Pri': 'Priest',
        'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard'}
RACE = {'Hum': 'human', 'Elf': 'elven', 'Dwa': 'dwarven', 'Gno': 'gnomish', 'Orc': 'orcish'}
WORN = {'weapon': 'weapon in hand', 'alt': 'alternate weapon; not wielded', 'quiver': 'in quiver', 'left_ring': 'on left hand',
        'right_ring': 'on right hand', 'offhand': 'wielded in other hand'}
PROP = {'antimagic': 'magic resistance', 'half_phdam': 'half physical damage', 'half_spdam': 'half spell damage', 'invis': 'invisible',
        'lifesaved': 'life saving', 'reflecting': 'reflection', 'see_invis': 'see invisible', 'telepat': 'telepathy',
        'searching': 'automatic searching', 'fast': 'speed'}
DOUBT = ('uq', 'ub', 'ut', 'ue', 'uc', 'ul', 'ur')


class Grid:
    """the renderer's text cells, each with its SGR state (colour, bold, dim, reverse), and what is drawn under them"""
    def __init__(self, rows):
        self.c = [[(' ', None, 0, 0, 0)] * WIDTH for _ in range(rows)]
        self.under = []

    def put(self, r, c, text, fg=None, bold=0, dim=0, rev=0, end=WIDTH):
        for ch in text:
            if c >= end:
                break
            self.c[r][c] = (ch, fg, bold, dim, rev)
            c += 1
        return c

    def edge(self, r, c, left, right, inner, title=None, fg=None):
        """demo_box_edge"""
        self.put(r, c, left + '─' * inner + right, fg)
        if title:
            self.put(r, c + 1, f'─ {title} ', fg)


def name(it):
    """the item as the game would list it (doname)"""
    q, spe = it.get('q') or 1, it.get('spe')
    words = [it.get('buc') or '', it.get('pre') or '', f'{spe:+d}' if spe is not None else '', it.get('base') or '?']
    text = ' '.join(w for w in words if w)
    art = str(q) if q > 1 else 'the' if (it.get('base') or 'a')[0].isupper() else 'an' if text[0] in 'aeiou' else 'a'
    text = f'{art} {text}' + (f" ({it['chg']})" if it.get('chg') is not None else '')
    for w in it.get('worn') or ():
        text += f" ({WORN.get(w, 'being worn')})"
    return text


def inv_pane(inv):
    """demo_inv_pane: the inventory by class in the game's order, tinted by blessed/cursed; an item the tracker is unsure of
    in amber"""
    out = []
    for cls in ORDER:
        its = [it for it in inv if it.get('cls') == cls]
        if its:
            out.append((CLASS[cls], None, None))
        for it in its:
            fg = SGR[33] if cls == '$' else {'cursed': SGR[31], 'blessed': SGR[32], 'uncursed': SGR[37]}.get(it.get('buc'), SGR[36])
            out.append((f"{it['l']}) {name(it)}", RANGE if any(it.get(k) for k in DOUBT) else fg, it['l']))
    return out


def counter(st, key, bk, game=None):
    """[(text, colour)] of a counter the game never shows, and the game's own value when there is one"""
    b, v = st.get(bk) if bk else None, st.get(key)
    if key == 'prayer' and st.get('prayer_drawn'):
        out = [(f'~{v}, drawn', RANGE)]
    elif b:
        out = [(f'{b[0]:,} to {b[1]:,}', RANGE)]
    elif v is None:
        out = [('?', UNKNOWN)]
    else:
        out = [(f'{v:+d}' if key == 'moreluck' else f'{v:,}', EXACT)]
    return out + ([(f' (game {game:,})', None)] if isinstance(game, int) else [])


def parts(st, t=None):
    """the table: per part, its fields as exact (e), range (r) or unknown (u) now, and what it holds; t, the game's own
    state (parse_dump), adds the game's value to each hidden counter"""
    t = t or {}
    s, P, inv = st.get('stats') or {}, st.get('props') or {}, st.get('inv') or []
    rg = lambda b: 'r' if b else 'e'  # noqa: E731
    sep = ('  ·  ', None)
    out = []
    xb = st.get('exp_bounds')
    out.append(('status line', 'e' * 9 + rg(xb), [('every field of the bottom two lines', EXACT)] +
                ([sep, ('experience points ', None)] + counter(st, None, 'exp_bounds', t.get('exp')) if xb else [])))
    out.append(('attributes', 'e' * 6 + rg(st.get('st_base_bounds')),
                [(' '.join(f"{k.capitalize()} {s.get(k)}" for k in ('st', 'dx', 'co', 'in', 'wi', 'ch')), EXACT), sep,
                 ('base strength ', None)] + counter(st, 'st_base', 'st_base_bounds')))
    f = ''
    for it in inv:
        f += 'r' if it.get('ul') else 'e'
        f += 'r' if it.get('uq') else 'e'
        f += 'u' if it.get('otyp') is None and it.get('cls') in LOOKS else 'r' if it.get('ut') else 'e'
        f += 'u' if not it.get('buc') else 'r' if it.get('ub') else 'e'
        if it.get('cls') in ')[':
            f += 'u' if it.get('spe') is None else 'r' if it.get('ue') else 'e'
        if it.get('cls') == '/':
            f += 'u' if it.get('chg') is None else 'r' if it.get('uc') else 'e'
    bags = [it for it in inv if it.get('in') is not None]
    unid = sum(it.get('otyp') is None and it.get('cls') in LOOKS for it in inv)
    out.append(('inventory', f or 'e', [(f'{len(inv)} items', EXACT), sep,
                                        (f"{len(bags)} bags holding {sum(it.get('n_in') or len(it['in']) for it in bags)}", EXACT), sep,
                                        (f'{sum(any(it.get(k) for k in DOUBT) for it in inv)} unsure', RANGE), sep,
                                        (f'{unid} of unknown type', UNKNOWN)]))
    disco = sum(k != v for k, v in (st.get('disco') or {}).items())
    out.append(('item knowledge', 'e', [(f'{disco} object types identified', EXACT)]))
    props = sorted((P.get('p') or {}).items())
    pl = []
    for i, (p, src) in enumerate(props):
        pl += [(', ' if i else '', None), (PROP.get(p, p.replace('_res', ' res').replace('_', ' ')), EXACT)]
    out.append(('properties', 'e' * max(1, len(props)), pl))
    sk = [f'{k} {v}' for k, v in (P.get('skills') or {}).items() if v not in ('Unskilled', 'Restricted')]
    sp = [k + (f" {v['retention']}" if isinstance(v, dict) and v.get('retention') else '') for k, v in (P.get('spells') or {}).items()]
    out.append(('spells and skills', 'e', [(', '.join(sp + sk) or 'none', EXACT)]))
    luck = t['luck'] - (t.get('moon') == 4) + t.get('friday13', 0) if isinstance(t.get('luck'), int) else None
    out.append(('Luck', rg(st.get('luck_bounds')) + rg(st.get('moreluck_bounds')),
                counter(st, 'luck', 'luck_bounds', luck) + [sep, ('extra luck ', None)] + counter(st, 'moreluck', 'moreluck_bounds', t.get('moreluck'))))
    out.append(('alignment', rg(st.get('record_bounds')) + rg(st.get('anger_bounds')),
                [('record ', None)] + counter(st, 'record', 'record_bounds', t.get('align')) + [sep, ("god's anger ", None)] +
                counter(st, 'anger', 'anger_bounds', t.get('anger'))))
    out.append(('prayer timeout', 'r' if st.get('prayer_drawn') else 'e', counter(st, 'prayer', None, t.get('prayer'))))
    out.append(('nutrition', rg(st.get('nutrition_bounds')), counter(st, 'nutrition', 'nutrition_bounds', t.get('nutrition')) +
                [x for e in (st.get('eaten') or [])[:1] for x in (sep, ('partly eaten ', None), (f"{e['base']}, {e['left']} left", EXACT))]))
    c = st.get('conduct') or {}
    opn = set(c.get('open') or ())
    keys = [k for k in ('wishes', 'prayers', 'kills', 'genocides', 'polypiles') if k in c]
    out.append(('conduct', ''.join('r' if k in opn else 'e' for k in keys) or 'e',
                [x for i, k in enumerate(keys) for x in ((sep if i else ('', None)), (f'{k} ', None),
                                                          (f'{c[k]:,}' + (' or more' if k in opn else ''), RANGE if k in opn else EXACT))]))
    pets = st.get('pet') or []
    out.append(('pets', 'e' * max(1, len(pets)), [(', '.join(p.get('species') or 'unnamed' for p in pets) or 'none', EXACT)]))
    return out


ARMS = {'lr': '─', 'ud': '│', 'rd': '┌', 'ld': '┐', 'ur': '└', 'ul': '┘', 'lrud': '┼', 'lru': '┴', 'lrd': '┬', 'lud': '┤', 'rud': '├',
        'l': '─', 'r': '─', 'u': '│', 'd': '│'}


def walls(cells):
    """{(y, x): box character} for a map drawn in plain characters: a grey - or | is a wall, joined to the walls and doors
    beside it, as the renderer draws walls from their glyphs"""
    wall = {(y, x): ch for y, row in enumerate(cells) for x, (ch, f, a) in enumerate(row)
            if ch in '-|' and f in (7, 255) and not a & (binding.ATTR_DEC | binding.ATTR_REV)}
    door = {(y, x) for y, row in enumerate(cells) for x, (ch, f, a) in enumerate(row) if ch in '-|+' and f == 3}
    out = {}
    for (y, x), ch in wall.items():
        joins = lambda q, ok: q in door or wall.get(q, '.') in ok  # noqa: E731
        side, along = ('-|', '|') if ch == '-' else ('-', '-|')
        arms = ''.join(k for k, q, ok in (('l', (y, x - 1), side), ('r', (y, x + 1), side), ('u', (y - 1, x), along), ('d', (y + 1, x), along))
                       if joins(q, ok))
        out[(y, x)] = ARMS.get(arms, '─' if ch == '-' else '│')
    return out


def messages(fr, idx):
    """demo_note_message over the recording: each new top line, a repaint that extends the last one replacing it"""
    ring, out = [], {}
    for i in idx:
        m = fr.text(i)[0].replace('--More--', '').rstrip()
        if m and not m[0].isspace() and (not ring or ring[-1] != m):
            if ring and len(m) > len(ring[-1]) and m.startswith(ring[-1]):
                ring[-1] = m
            else:
                ring.append(m)
        out[i] = ring[-MSGS:]
    return out


def compose(fr, i, st, head, msgs, lit, n, fps, chk=None):
    s = st.get('stats') or {}
    top = 2
    g = Grid(top + MSGS + 29 + (20 if chk else 17))
    hdr = ("NetHack · a trained agent's game, tracked from its recording and checked against the game" if chk else
           'NetHack · a human game, replayed from its recording and tracked')
    g.put(0, (WIDTH - len(hdr)) // 2, 'NetHack', SGR[33], 1)
    g.put(0, (WIDTH - len(hdr)) // 2 + 7, hdr[7:], None, 0, 1)
    # left column: message box, map box, status box (demo_render)
    g.edge(top, 0, '┌', '┐', COLS)
    for k, m in enumerate([''] * (MSGS - len(msgs)) + msgs):
        g.put(top + 1 + k, 0, '│')
        g.put(top + 1 + k, 2, m, None, k == MSGS - 1, k < MSGS - 1, end=COLS)
        g.put(top + 1 + k, COLS + 1, '│')
    r = top + MSGS + 1
    g.edge(r, 0, '└', '┘', COLS)
    loc = s.get('loc') or ''
    g.edge(r + 1, 0, '┌', '┐', COLS, loc)
    cr, cc = int(fr.cursor[i][0]), int(fr.cursor[i][1])
    cells = []
    for y in range(ROWS):
        cells.append([])
        for x in range(COLS):
            b, a, f = int(fr.chars[i, y + 1, x + 1]), int(fr.attrs[i, y + 1, x + 1]), int(fr.fg[i, y + 1, x + 1])
            cells[-1].append((DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b), f, a))
    plain = walls(cells)
    for y in range(ROWS):
        g.put(r + 2 + y, 0, '│')
        g.put(r + 2 + y, COLS + 1, '│')
        for x, (ch, f, a) in enumerate(cells[y]):
            if (y + 1, x + 1) == (cr, cc) and ch == '@':
                g.put(r + 2 + y, x + 1, '@', SGR[97], 1, 0, 1)
            elif (y, x) in plain:
                g.put(r + 2 + y, x + 1, plain[(y, x)], CYAN)
            elif ch in BOX and f in (7, 255):  # a wall; a coloured line is a ray
                g.put(r + 2 + y, x + 1, ch, CYAN)
            elif ch.strip():
                fg = FG if f == 255 else TTY[min(f + (8 if a & binding.ATTR_BOLD and f < 8 else 0), 15)]
                g.put(r + 2 + y, x + 1, '·' if ch == '.' else ch, fg, 0, 0, a & binding.ATTR_REV)
    r += ROWS + 2
    g.edge(r, 0, '└', '┘', COLS)
    g.edge(r + 1, 0, '┌', '┐', COLS)
    hp, hpm = s.get('hp') or 0, max(1, s.get('hpmax') or 1)
    nm = f"{head.get('name')} the {ROLE.get(head.get('role'), 'Puffer')}"
    fill = min(len(nm), (hp * len(nm) + hpm - 1) // hpm)
    hc = SGR[32] if hp * 3 >= hpm * 2 else SGR[33] if hp * 3 >= hpm else SGR[31]
    c = g.put(r + 2, 0, '│ [')
    c = g.put(r + 2, c, nm[:fill], hc, 0, 0, 1)
    c = g.put(r + 2, c, nm[fill:] + '] ')
    c = g.put(r + 2, c, f"{(s.get('align') or '').lower()} {'female' if head.get('gender0') == 'Fem' else 'male'} {RACE.get(head.get('race'), '')}",
              None, 0, 1, end=COLS + 1)
    g.put(r + 2, c, ' ' + ' '.join(f"{k.capitalize()}:{s.get(k)}" for k in ('st', 'dx', 'co', 'in', 'wi', 'ch')), end=COLS + 1)
    c = g.put(r + 3, 0, '│')
    c = g.put(r + 3, c, f" {loc} $:{s.get('gold', 0)} HP:{hp}({hpm}) Pw:{s.get('pw')}({s.get('pwmax')}) AC:{s.get('ac')} Xp:{s.get('xl')} "
              f"T:{st['turn']}", end=COLS + 1)
    if s.get('hunger') and s['hunger'] != 'Not Hungry':
        c = g.put(r + 3, c + 1, s['hunger'], SGR[33], end=COLS + 1)
    for cond in s.get('conds') or []:
        c = g.put(r + 3, c + 1, cond, SGR[31], 1, end=COLS + 1)
    for y in (r + 2, r + 3):
        g.put(y, COLS + 1, '│')
    g.edge(r + 4, 0, '└', '┘', COLS)
    # right column: the inventory pane, the left column's height
    pane, x0, last = inv_pane(st.get('inv') or []), COLS + 3, r + 4
    g.edge(top, x0, '┌', '┐', INV_W, 'Inventory')
    g.edge(last, x0, '└', '┘', INV_W)
    room = last - top - 1
    for k in range(room):
        y = top + 1 + k
        g.put(y, x0, '│')
        g.put(y, x0 + INV_W + 1, '│')
        if k == room - 1 and len(pane) > room:
            g.put(y, x0 + 2, f'... +{len(pane) - room + 1} more', None, 0, 1)
        elif k < len(pane):
            t, fg, l = pane[k]
            g.put(y, x0 + 2, t, fg, l is None, end=x0 + INV_W)
            if l and lit('inv' + l, t + str(fg), n):
                g.under.append(('lit', y, x0 + 1, INV_W, None))
    if chk:
        checked(g, last + 2, st, chk, lit, n, fps)
        return g
    # underneath: the tracker's table
    r = last + 2
    g.edge(r, 0, '┌', '┐', WIDTH - 2, f"What the tracker holds · turn {st['turn']:,}")
    c = WIDTH - 36
    g.put(r, c - 1, ' ')
    for t, col in (('■', EXACT), (' exact  ', None), ('■', RANGE), (' range  ', None), ('■', UNKNOWN), (' unknown ', None)):
        c = g.put(r, c, t, col, 0, col is None)
    for k, (part, f, vals) in enumerate(parts(st)):
        y = r + 1 + k
        g.put(y, 0, '│')
        g.put(y, WIDTH - 1, '│')
        g.put(y, 2, part, None, 0, 1)
        g.under.append(('bar', y, 21, 18, [(f.count(t) / len(f), col) for t, col in (('e', EXACT), ('r', RANGE), ('u', UNKNOWN))]))
        c = 42
        for t, col in vals:
            if c + len(t) > WIDTH - 3:
                c = g.put(y, c, t[:max(0, WIDTH - 4 - c)], col, 0, col is None)
                g.put(y, c, '…', None, 0, 1)
                break
            c = g.put(y, c, t, col, 0, col is None, end=WIDTH - 3)
        if lit(part, ''.join(t for t, _ in vals) + f, n):
            g.under.append(('lit', y, 1, WIDTH - 2, None))
    g.edge(r + 13, 0, '└', '┘', WIDTH - 2)
    g.put(r + 14, 0, f"{head.get('id')}  |  {head.get('death', '')} on turn {head.get('turns', 0):,}  |  replayed at {fps} Hz", None, 0, 1)
    return g


def checked(g, r, st, chk, lit, n, fps):
    """the table on an engine game: per part, the exact, range and unknown share of what was checked so far, its exact
    values' correct rate and its ranges' covered rate, and what it holds now beside the game's own values"""
    F, cur, T = chk['F'], chk['cur'], chk['turn']
    g.edge(r, 0, '┌', '┐', WIDTH - 2, f"Checked against the game · turn {T:,}" if T else 'Checked against the game')
    c = WIDTH - 36
    g.put(r, c - 1, ' ')
    for t, col in (('■', EXACT), (' exact  ', None), ('■', RANGE), (' range  ', None), ('■', UNKNOWN), (' unknown ', None)):
        c = g.put(r, c, t, col, 0, col is None)
    for y in range(r + 1, r + 17):
        g.put(y, 0, '│')
        g.put(y, WIDTH - 1, '│')
    for c, t in ((20, 'so far'), (35, 'correct'), (44, 'covered'), (54, "the tracker's values, the game's in brackets")):
        g.put(r + 1, c, t, None, 0, 1)
    vals = dict((p, v) for p, _, v in parts(chk['state'] or st, chk['truth']))  # the state that was checked, beside the truth
    missed = {k for k, v in cur.bad.items() if scoreboard.kind(k, cur.n)} if cur else set()
    for k, (part, rows, _, todo) in enumerate(scoreboard.PARTS):
        y = r + 2 + k
        ex, rg, un, cov = rows(F.n)
        cnt = [sum(F.n[x][0] for x in xs if x in F.n) for xs in (ex, rg, un)]
        tot = sum(cnt)
        cor, covd = scoreboard.rate(F.n, ex), scoreboard.rate(F.n, cov)
        if cur and missed & set(sum(rows(cur.n), [])):
            chk['flash'][part] = n
        if n - chk['flash'].get(part, -99) < 15:
            g.under.append(('lit', y, 1, WIDTH - 2, MISS))
        elif lit(part, ''.join(t for t, _ in vals[part]), n):
            g.under.append(('lit', y, 1, WIDTH - 2, LIT))
        g.put(y, 2, part, None, 0, 1)
        if tot:
            g.under.append(('bar', y, 20, 13, [(x / tot, col) for x, col in zip(cnt, (EXACT, RANGE, UNKNOWN))]))
        g.put(y, 35, f'{scoreboard.pct(cor):>6}' + ('%' if cor is not None else ' '), None, 0, cor is None)
        g.put(y, 44, 'no range yet' if todo else f'{scoreboard.pct(covd):>6}' + ('%' if covd is not None else ' '), None, 0, todo or covd is None)
        c = 54 + (5 if todo else 0)
        for t, col in vals[part]:
            if c + len(t) > WIDTH - 3:
                c = g.put(y, c, t[:max(0, WIDTH - 4 - c)], col, 0, col is None)
                g.put(y, c, '…', None, 0, 1)
                break
            c = g.put(y, c, t, col, 0, col is None, end=WIDTH - 3)
    cor, covd = scoreboard.overall(F.n)
    y = r + 2 + len(scoreboard.PARTS)
    n_ = sum(v[0] for k, v in F.n.items() if scoreboard.kind(k, F.n))
    c = g.put(y, 2, f"So far: {chk['turns']} turns, {n_:,} values checked  ·  ", None, 1)
    c = g.put(y, c, f'exact values {scoreboard.pct(cor)}% correct', EXACT, 1)
    c = g.put(y, c, '  ·  ', None, 1)
    g.put(y, c, f'ranges hold the true value {scoreboard.pct(covd)}%', RANGE, 1)
    miss = [(int(w.rsplit(' t', 1)[1]), k, note, tv, mv) for k, v in F.bad.items() if scoreboard.kind(k, F.n) for w, note, tv, mv in v]
    if miss:
        Tm, k, note, tv, mv = max(miss)
        what = f"{k}{' (' + str(note)[:32] + ')' if note else ''}"
        said = ('in the game, not in the tracker' if tv else 'in the tracker, not in the game') if isinstance(tv, bool) else \
            f'the game had {str(tv)[:24]}, the tracker {str(mv)[:24]}'
        g.put(y + 1, 2, f"{len(miss)} missed  ·  the latest, turn {Tm:,}: {what}: {said}", SGR[31], end=WIDTH - 3)
    else:
        g.put(y + 1, 2, 'Nothing missed so far', EXACT)
    g.edge(r + 17, 0, '└', '┘', WIDTH - 2)
    g.put(r + 18, 0, f"{chk['id'].split('_')[0]}  |  held out: never used to write the tracker's rules  |  turns {chk['t0']:,} to "
                     f"{chk['t1']:,}  |  {fps} Hz", None, 0, 1)


def blend(c, a=0.45):
    return tuple(round(x * a + y * (1 - a)) for x, y in zip(c, BG))


def draw(g, fonts, k):
    """the cells at k times the shell's 13 px font: whole-pixel cells, box lines drawn as lines"""
    reg, bold = fonts
    cw, lh, pad = 8 * k, round(15.34 * k), 8 * k
    img = Image.new('RGB', (pad * 2 + WIDTH * cw, pad * 2 + len(g.c) * lh), BG)
    d = ImageDraw.Draw(img)
    X = lambda c: pad + c * cw  # noqa: E731
    for kind, y, c, w, segs in g.under:
        y0 = pad + y * lh
        if kind == 'lit':
            d.rectangle([X(c), y0, X(c + w) - 1, y0 + lh - 1], fill=segs or LIT)
            continue
        x = X(c)
        for share, col in segs:
            if share:
                d.rectangle([round(x), y0 + 4 * k, round(x + share * w * cw) - 1, y0 + lh - 5 * k], fill=col)
                x += share * w * cw
    for y, row in enumerate(g.c):
        y0 = pad + y * lh
        c = 0
        while c < WIDTH:
            ch, fg, b, dim, rev = row[c]
            col = blend(fg or FG) if dim else (fg or FG)
            if rev:
                d.rectangle([X(c), y0, X(c + 1) - 1, y0 + lh - 1], fill=col)
                col = BG
            if ch in BOX:
                cx, cy, arms = X(c) + cw // 2 - k // 2, y0 + lh // 2 - k // 2, BOX[ch]
                if 'l' in arms or 'r' in arms:
                    d.rectangle([X(c) if 'l' in arms else cx, cy, (X(c + 1) if 'r' in arms else cx + k) - 1, cy + k - 1], fill=col)
                if 'u' in arms or 'd' in arms:
                    d.rectangle([cx, y0 if 'u' in arms else cy, cx + k - 1, (y0 + lh if 'd' in arms else cy + k) - 1], fill=col)
                c += 1
                continue
            e = c + 1
            while not rev and e < WIDTH and row[e][1:] == row[c][1:] and row[e][0] not in BOX:
                e += 1
            text = ''.join(x[0] for x in row[c:e])
            if text.strip():
                d.text((X(c), y0 + k), text, fill=col, font=bold if b else reg)
            c = e
    return img


class Lit:
    """frames since each row last changed, to light it up"""
    def __init__(self):
        self.last, self.at = {}, {}

    def __call__(self, key, text, n):
        if self.last.get(key) != text:
            self.last[key], self.at[key] = text, n if n else -99
        return n - self.at[key] < 12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game')
    ap.add_argument('t0', type=int)
    ap.add_argument('t1', type=int)
    ap.add_argument('out')
    ap.add_argument('--fps', type=int, default=10)
    ap.add_argument('--scale', type=int, default=2, help='pixels per CSS pixel of the shell; 2 for sharp text on high-density screens')
    ap.add_argument('--work', help='a directory to keep the tracking and the checks in, to draw again without them')
    a = ap.parse_args()
    size = 8 * a.scale / 0.60205  # DejaVu Sans Mono's advance: a cell of exactly 8 * scale pixels
    fonts = ImageFont.truetype('DejaVuSansMono.ttf', size), ImageFont.truetype('DejaVuSansMono-Bold.ttf', size)
    tp = a.game + '/truth.txt.gz'
    with tempfile.TemporaryDirectory() as tmp:
        work = a.work or tmp
        os.makedirs(work, exist_ok=True)
        per = scoreboard.score_engine(a.game, work, set(range(a.t0, a.t1 + 1))) if os.path.exists(tp) else None
        traj, why = scoreboard.run(a.game, work)
        if traj is None:
            sys.exit(f'tracking failed: {why}')
        it = trajectory.read(traj)
        head = next(it)
        rows = [st for _, st in it if st.get('t') and st.get('turn') is not None]
        s = next(r for r in rows if r['turn'] >= a.t0)['s']
        rows = [r for r in rows if r['s'] == s]
        sessions = json.load(open(a.game + '/game.json')).get('sessions') or sorted(os.path.basename(f) for f in glob.glob(a.game + '/*.ttyrec*'))
        fr = binding.decode(binding.read(f'{a.game}/{sessions[s]}'))
        t0 = next(r for r in rows if r['turn'] >= a.t0)['t']
        t1 = next((r for r in rows if r['turn'] >= a.t1), rows[-1])['t']
        rt = [r['t'] for r in rows]
        idx = [i for i in range(len(fr.t)) if t0 <= fr.t[i] <= t1]
        end = next((k for k, i in enumerate(idx) if any(m in fr.text(i)[0] for m in ('You ascend', 'You die', 'Do you want your'))), None)
        if end is not None:  # the game's end: its message, held, and not the disclosure windows after it
            idx = idx[:end + 1] + [idx[end]] * 2 * a.fps
        msgs = messages(fr, list(range(max(0, idx[0] - 2000), idx[0])) + idx)
        lit = Lit()
        if per is not None:  # each checked turn's checks, and the checks up to it
            turns, cum, F = sorted(per), [], scoreboard.Score()
            for T in turns:
                F.merge(per[T])
                cum.append(scoreboard.Score())
                cum[-1].merge(F)
            truth, dumps, at = scoreboard.truths(tp), {}, {r['t']: r for r in rows}
            state = {T: at.get(truth[T][0]) for T in turns}  # the tracker's state on the screen each truth was taken at
            chk = {'id': os.path.basename(a.game.rstrip('/')), 't0': a.t0, 't1': a.t1, 'flash': {}}
        if a.out.endswith('.png'):
            idx = idx[-1:]
        for n, i in enumerate(idx):
            st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            if per is not None:
                j = bisect.bisect_right(turns, st['turn']) - 1
                if j >= 0 and turns[j] not in dumps:
                    dumps[turns[j]] = scoreboard.parse_dump(truth[turns[j]][1])
                chk.update(F=cum[j] if j >= 0 else scoreboard.Score(), cur=per[turns[j]] if j >= 0 and turns[j] == st['turn'] else None,
                           turn=turns[j] if j >= 0 else None, turns=j + 1, truth=dumps.get(turns[j]) if j >= 0 else None,
                           state=state[turns[j]] if j >= 0 else None)
            img = draw(compose(fr, i, st, head, msgs[i], lit, n, a.fps, chk if per is not None else None), fonts, a.scale)
            if a.out.endswith('.png'):
                return img.save(a.out)
            img.save(f'{tmp}/f{n:05d}.png')
        enc = ['-c:v', 'libwebp_anim', '-lossless', '1', '-compression_level', '6', '-loop', '0'] if a.out.endswith('.webp') else \
            ['-vf', 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle']
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', *enc, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
