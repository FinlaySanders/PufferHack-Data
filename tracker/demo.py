#!/usr/bin/env python3
"""A clip of a game in PufferLib's NetHack renderer (demo_render in ocean/nethack/nethack.c, drawn as its web shell draws
it): the message log and the map from the recording's own screen, the status lines and the inventory pane from the
tracker, and underneath, what the screen hides as the tracker estimates it, coloured as the README's chart is (exact,
range, unknown). python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.webp [--fps N] [--scale K] (Pillow and ffmpeg): lossless
at twice the shell's pixels, or OUT.gif, or OUT.png for the last frame only. The README's docs/demo.webp:
nao/AcEkim/1646846280, turns 43428-43457, a human player's last turns before ascending."""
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
from tracker import binding, trajectory  # noqa: E402
from tracker.view import DEC_TO_UNICODE  # noqa: E402

# the web shell (ocean/nethack/web_shell.html): background, text, and the colour of each SGR code the renderer prints
BG, FG, CYAN = (11, 11, 16), (200, 200, 207), (0, 187, 187)
SGR = {31: 'e05555', 32: '4fb455', 33: 'c8a03c', 34: '5a78e0', 35: 'b060c0', 36: '3ab5b5', 37: 'c8c8cf',
       90: '6a6a78', 91: 'ff7a7a', 92: '7ce07c', 93: 'ffd75f', 94: '8fa8ff', 95: 'e08fe0', 96: '6fe0e0', 97: 'ffffff'}
SGR = {k: tuple(int(v[i:i + 2], 16) for i in (0, 2, 4)) for k, v in SGR.items()}
TTY = [SGR[c] for c in (90, 31, 32, 33, 34, 35, 36, 37, 90, 91, 92, 93, 94, 95, 96, 97)]  # demo_ansi_clr
# the chart's colours (scoreboard.status_svg, dark mode)
EXACT, RANGE, UNKNOWN, RED = (45, 164, 78), (212, 167, 44), (175, 184, 193), (255, 123, 114)
COLS, ROWS, MSGS, INV_W = 79, 21, 10, 42  # NH_COLS, NH_ROWS, the message box, DEMO_INV_W
WIDTH = COLS + 2 + INV_W + 3
BOX = {'─': 'lr', '│': 'ud', '┌': 'rd', '┐': 'ld', '└': 'ur', '┘': 'ul', '┼': 'lrud', '┴': 'lru', '┬': 'lrd', '┤': 'udl', '├': 'udr'}
ARMS = {'lr': '─', 'ud': '│', 'rd': '┌', 'ld': '┐', 'ur': '└', 'ul': '┘', 'lrud': '┼', 'lru': '┴', 'lrd': '┬', 'lud': '┤', 'rud': '├',
        'l': '─', 'r': '─', 'u': '│', 'd': '│'}
ORDER = '$")[%?+!=/(*`0_'  # demo_inv_order
CLASS = dict(zip(ORDER, ('Coins', 'Amulets', 'Weapons', 'Armor', 'Comestibles', 'Scrolls', 'Spellbooks', 'Potions', 'Rings', 'Wands',
                         'Tools', 'Gems/Stones', 'Boulders/Statues', 'Iron balls', 'Chains')))
ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk', 'Pri': 'Priest',
        'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard'}
RACE = {'Hum': 'human', 'Elf': 'elven', 'Dwa': 'dwarven', 'Gno': 'gnomish', 'Orc': 'orcish'}
PROP = {'antimagic': 'magic resistance', 'half_phdam': 'half physical damage', 'half_spdam': 'half spell damage', 'invis': 'invisible',
        'lifesaved': 'life saving', 'reflecting': 'reflection', 'see_invis': 'see invisible', 'telepat': 'telepathy',
        'searching': 'automatic searching', 'fast': 'speed'}
WORN = {'weapon': 'weapon in hand', 'alt': 'alternate weapon; not wielded', 'quiver': 'in quiver', 'left_ring': 'on left hand',
        'right_ring': 'on right hand', 'offhand': 'wielded in other hand'}


class Grid:
    """the renderer's text cells, each with its SGR state (colour, bold, dim, reverse)"""
    def __init__(self, rows):
        self.c = [[(' ', None, 0, 0, 0)] * WIDTH for _ in range(rows)]

    def put(self, r, c, text, fg=None, bold=0, dim=0, rev=0, end=WIDTH):
        for ch in text:
            if c >= end:
                break
            self.c[r][c] = (ch, fg, bold, dim, rev)
            c += 1
        return c

    def edge(self, r, c, left, right, inner, title=None):
        """demo_box_edge"""
        self.put(r, c, left + '─' * inner + right)
        if title:
            self.put(r, c + 1, f'─ {title} ')

    def sides(self, r0, r1, c0, c1):
        for y in range(r0, r1):
            self.put(y, c0, '│')
            self.put(y, c1, '│')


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
    """demo_inv_pane: the inventory by class in the game's order, tinted by blessed/cursed"""
    out = []
    for cls in ORDER:
        its = [it for it in inv if it.get('cls') == cls]
        if its:
            out.append((CLASS[cls], None, 1))
        for it in its:
            fg = SGR[33] if cls == '$' else {'cursed': SGR[31], 'blessed': SGR[32], 'uncursed': SGR[37]}.get(it.get('buc'), SGR[36])
            out.append((f"{it['l']}) {name(it)}", fg, 0))
    return out


def walls(cells):
    """{(y, x): box character} for a map drawn in plain characters: a grey - or | is a wall, joined to the walls and doors
    beside it, as the renderer draws walls from their glyphs"""
    wall = {(y, x): ch for y, row in enumerate(cells) for x, (ch, f, a) in enumerate(row)
            if ch in '-|' and f in (7, 255) and not a & (binding.ATTR_DEC | binding.ATTR_REV)}
    door = {(y, x) for y, row in enumerate(cells) for x, (ch, f, a) in enumerate(row) if ch in '-|+' and f == 3}
    out = {}
    for (y, x), ch in wall.items():
        side, along = ('-|', '|') if ch == '-' else ('-', '-|')
        arms = ''.join(k for k, q, ok in (('l', (y, x - 1), side), ('r', (y, x + 1), side), ('u', (y - 1, x), along), ('d', (y + 1, x), along))
                       if q in door or wall.get(q, '.') in ok)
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


def value(st, key, bk):
    """(text, colour) of a value the screen hides: exact, a range, or the prayer timeout's draw"""
    b, v = st.get(bk), st.get(key)
    if key == 'prayer' and st.get('prayer_drawn'):
        return f'about {v:,}, no range yet', RANGE
    if b:
        return f'{b[0]:,} to {b[1]:,}', RANGE
    if v is None:
        return 'unknown', UNKNOWN
    return f'{v:+d}' if key == 'moreluck' else f'{v:,}', EXACT


def hidden(g, r, st, foot):
    """what the screen hides, as the tracker estimates it: the counters NetHack never shows, and the properties held"""
    g.edge(r, 0, '┌', '┐', WIDTH - 2, 'What the screen hides, as the tracker estimates it')
    c = WIDTH - 33
    g.put(r, c - 1, ' ')
    for t, col in (('■', EXACT), (' exact  ', None), ('■', RANGE), (' range  ', None), ('■', UNKNOWN), (' unknown ', None)):
        c = g.put(r, c, t, col, 0, col is None)
    g.sides(r + 1, r + 6, 0, WIDTH - 1)
    c = st.get('conduct') or {}
    exp = value({**st, 'exp': (st.get('stats') or {}).get('exp')}, 'exp', 'exp_bounds')
    wish = (f"{c['wishes']:,} or more", RANGE) if 'wishes' in (c.get('open') or ()) else (f"{c.get('wishes', 0):,}", EXACT)
    for k, (label, (text, col)) in enumerate((('Luck', value(st, 'luck', 'luck_bounds')), ('luckstone bonus', value(st, 'moreluck', 'moreluck_bounds')),
                                              ('alignment record', value(st, 'record', 'record_bounds')), ("god's anger", value(st, 'anger', 'anger_bounds')),
                                              ('prayer timeout', value(st, 'prayer', None)), ('nutrition', value(st, 'nutrition', 'nutrition_bounds')),
                                              ('experience points', exp), ('wishes made', wish))):
        y, x0, x1 = r + 1 + k % 4, 2 if k < 4 else 66, 58 if k < 4 else WIDTH - 4
        g.put(y, x0, label)
        g.put(y, x1 + 1 - len(text), text, col)
    props = [PROP.get(p, p.replace('_res', ' resistance').replace('_', ' ')) for p in sorted(((st.get('props') or {}).get('p') or {}))]
    c = g.put(r + 5, 2, 'properties')
    c = g.put(r + 5, 22, f'{len(props)} held: ')
    text = ', '.join(props)
    g.put(r + 5, c, text if c + len(text) <= WIDTH - 3 else text[:WIDTH - 4 - c].rsplit(',', 1)[0] + ', …', EXACT)
    g.edge(r + 6, 0, '└', '┘', WIDTH - 2)
    g.put(r + 7, 0, foot, None, 0, 1)


def compose(fr, i, st, head, msgs, foot):
    s = st.get('stats') or {}
    top = 2
    g = Grid(top + MSGS + 28 + 10)
    hdr = 'NetHack · a game replayed from its recording, and what the tracker makes of it'
    g.put(0, (WIDTH - len(hdr)) // 2, 'NetHack', SGR[33], 1)
    g.put(0, (WIDTH - len(hdr)) // 2 + 7, hdr[7:], None, 0, 1)
    # left column: message box, map box, status box (demo_render)
    g.edge(top, 0, '┌', '┐', COLS)
    g.sides(top + 1, top + 1 + MSGS, 0, COLS + 1)
    for k, m in enumerate([''] * (MSGS - len(msgs)) + msgs):
        g.put(top + 1 + k, 2, m, None, k == MSGS - 1, k < MSGS - 1, end=COLS)
    r = top + MSGS + 1
    g.edge(r, 0, '└', '┘', COLS)
    loc = s.get('loc') or ''
    g.edge(r + 1, 0, '┌', '┐', COLS, loc)
    g.sides(r + 2, r + 2 + ROWS, 0, COLS + 1)
    cr, cc = int(fr.cursor[i][0]), int(fr.cursor[i][1])
    cells = [[(lambda b, a, f: (DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b), f, a))(
        int(fr.chars[i, y + 1, x + 1]), int(fr.attrs[i, y + 1, x + 1]), int(fr.fg[i, y + 1, x + 1])) for x in range(COLS)] for y in range(ROWS)]
    plain = walls(cells)
    for y in range(ROWS):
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
    g.sides(r + 2, r + 4, 0, COLS + 1)
    hp, hpm = s.get('hp') or 0, max(1, s.get('hpmax') or 1)
    nm = f"{head.get('name')} the {ROLE.get(head.get('role'), 'Puffer')}"
    fill = min(len(nm), (hp * len(nm) + hpm - 1) // hpm)
    hc = SGR[32] if hp * 3 >= hpm * 2 else SGR[33] if hp * 3 >= hpm else SGR[31]
    c = g.put(r + 2, 1, ' [')
    c = g.put(r + 2, c, nm[:fill], hc, 0, 0, 1)
    c = g.put(r + 2, c, nm[fill:] + '] ')
    c = g.put(r + 2, c, f"{(s.get('align') or '').lower()} {'female' if head.get('gender0') == 'Fem' else 'male'} {RACE.get(head.get('race'), '')}",
              None, 0, 1, end=COLS + 1)
    g.put(r + 2, c, ' ' + ' '.join(f"{k.capitalize()}:{s.get(k)}" for k in ('st', 'dx', 'co', 'in', 'wi', 'ch')), end=COLS + 1)
    c = g.put(r + 3, 1, f" {loc} $:{s.get('gold', 0)} HP:{hp}({hpm}) Pw:{s.get('pw')}({s.get('pwmax')}) AC:{s.get('ac')} Xp:{s.get('xl')} "
              f"T:{st['turn']}", end=COLS + 1)
    if s.get('hunger') and s['hunger'] != 'Not Hungry':
        c = g.put(r + 3, c + 1, s['hunger'], SGR[33], end=COLS + 1)
    for cond in s.get('conds') or []:
        c = g.put(r + 3, c + 1, cond, SGR[31], 1, end=COLS + 1)
    g.edge(r + 4, 0, '└', '┘', COLS)
    # right column: the inventory pane, the left column's height
    pane, x0, last = inv_pane(st.get('inv') or []), COLS + 3, r + 4
    g.edge(top, x0, '┌', '┐', INV_W, 'Inventory')
    g.edge(last, x0, '└', '┘', INV_W)
    g.sides(top + 1, last, x0, x0 + INV_W + 1)
    room = last - top - 1
    for k, (t, fg, bold) in enumerate(pane[:room]):
        if k == room - 1 and len(pane) > room:
            g.put(top + 1 + k, x0 + 2, f'... +{len(pane) - room + 1} more', None, 0, 1)
        else:
            g.put(top + 1 + k, x0 + 2, t, fg, bold, end=x0 + INV_W)
    hidden(g, last + 2, st, foot)
    return g


def blend(c, a=0.45):
    return tuple(round(x * a + y * (1 - a)) for x, y in zip(c, BG))


def draw(g, fonts, k):
    """the cells at k times the shell's 13 px font: whole-pixel cells, box lines drawn as lines"""
    reg, bold = fonts
    cw, lh, pad = 8 * k, round(15.34 * k), 8 * k
    img = Image.new('RGB', (pad * 2 + WIDTH * cw, pad * 2 + len(g.c) * lh), BG)
    d = ImageDraw.Draw(img)
    X = lambda c: pad + c * cw  # noqa: E731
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
    with tempfile.TemporaryDirectory() as tmp:
        work = a.work or tmp
        os.makedirs(work, exist_ok=True)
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
        foot = f"{head.get('id')}  |  {ROLE.get(head.get('role'), '')}, {head.get('death')} on turn {head.get('turns', 0):,}  |  {a.fps} Hz"
        if a.out.endswith('.png'):
            idx = idx[-1:]
        for n, i in enumerate(idx):
            st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            img = draw(compose(fr, i, st, head, msgs[i], foot), fonts, a.scale)
            if a.out.endswith('.png'):
                return img.save(a.out)
            img.save(f'{tmp}/f{n:05d}.png')
        enc = ['-c:v', 'libwebp_anim', '-lossless', '1', '-compression_level', '6', '-loop', '0'] if a.out.endswith('.webp') else \
            ['-vf', 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle']
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', *enc, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
