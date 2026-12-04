#!/usr/bin/env python3
"""A clip of a game in two labelled halves: the recording, its terminal exactly as the screen showed it, and the tracker,
the inventory it rebuilt (which the screen never shows), coloured word by word as the README's chart is: exact, a range
or doubt (marked ?), or unknown (the hero never learned it). In the colours and font of PufferLib's NetHack web shell
(ocean/nethack/web_shell.html). python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.webp [--fps N] [--scale K] (Pillow and
ffmpeg): lossless at twice the shell's pixels, or OUT.gif, or OUT.png for the last frame only. The README's docs/demo.webp:
nao/SpeedyCat8/1603152590, turns 3904-3911: of 150 sampled ascensions, those with at most one unidentified item 30 turns
from the end (the median has none), the one whose last 30 turns have the most messages."""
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

# the web shell: background, text, and the colour of each SGR code; a terminal colour 0-15 is SGR 30-37, then 90-97
BG, FG = (11, 11, 16), (200, 200, 207)
ANSI = [tuple(int(v[i:i + 2], 16) for i in (0, 2, 4)) for v in
        ('3a3a45', 'e05555', '4fb455', 'c8a03c', '5a78e0', 'b060c0', '3ab5b5', 'c8c8cf',
         '6a6a78', 'ff7a7a', '7ce07c', 'ffd75f', '8fa8ff', 'e08fe0', '6fe0e0', 'ffffff')]
# the chart's colours (scoreboard.status_svg), unknown darker so it stands apart from plain text
EXACT, RANGE, UNKNOWN = (45, 164, 78), (212, 167, 44), (125, 133, 144)
WIDTH, ROWS = 126, 26  # cells across; rows of the tracker's three columns
BOX = {'─': 'lr', '│': 'ud', '┌': 'rd', '┐': 'ld', '└': 'ur', '┘': 'ul', '┼': 'lrud', '┴': 'lru', '┬': 'lrd', '┤': 'udl', '├': 'udr'}
ORDER = '$")[%?+!=/(*`0_'  # the game's inventory order
CLASS = dict(zip(ORDER, ('Coins', 'Amulets', 'Weapons', 'Armor', 'Comestibles', 'Scrolls', 'Spellbooks', 'Potions', 'Rings', 'Wands',
                         'Tools', 'Gems/Stones', 'Boulders/Statues', 'Iron balls', 'Chains')))
ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk', 'Pri': 'Priest',
        'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard'}
LOOKS = ')[="!?+/*('  # classes whose types have appearances
PROP = {'antimagic': 'magic resistance', 'half_phdam': 'half physical damage', 'half_spdam': 'half spell damage', 'invis': 'invisible',
        'lifesaved': 'life saving', 'reflecting': 'reflection', 'see_invis': 'see invisible', 'telepat': 'telepathy',
        'searching': 'automatic searching', 'fast': 'speed', 'regeneration': 'regeneration'}
SOURCE = {'outside': 'intrinsic', 'exper': 'level', 'race': 'race', 'role': 'role', 'form': 'form', 'status': 'status', 'proof': 'seen',
          'enlight': 'enlightenment'}
WORN = {'weapon': 'wielded', 'alt': 'alternate weapon', 'quiver': 'quivered', 'left_ring': 'left hand', 'right_ring': 'right hand',
        'offhand': 'off hand'}


class Grid:
    """text cells, each with its colour, background, bold and reverse"""
    def __init__(self, rows):
        self.c = [[(' ', None, None, 0, 0)] * WIDTH for _ in range(rows)]

    def put(self, r, c, text, fg=None, bold=0, rev=0, bg=None, end=WIDTH):
        for ch in text:
            if c >= end:
                break
            self.c[r][c] = (ch, fg, bg, bold, rev)
            c += 1
        return c

    def box(self, r0, r1, title, right=()):
        """a box over rows r0..r1, its title on the top edge, and on the right of it [(text, colour)]"""
        self.put(r0, 0, '┌' + '─' * (WIDTH - 2) + '┐')
        self.put(r0, 1, f'─ {title} ', None, 1)
        c = WIDTH - 2 - sum(len(t) for t, _ in right)
        for t, col in right:
            c = self.put(r0, c, t, col)
        for y in range(r0 + 1, r1):
            self.put(y, 0, '│')
            self.put(y, WIDTH - 1, '│')
        self.put(r1, 0, '└' + '─' * (WIDTH - 2) + '┘')


def words(it):
    """the item as the game lists it, word by word, each coloured by what the tracker holds of it: exact, in doubt (amber,
    marked ?), or a type the hero never identified (grey)"""
    q, spe, uq = it.get('q') or 1, it.get('spe'), it.get('uq')
    w = lambda t, doubt, unknown=False: (t + ('?' if doubt else ''), RANGE if doubt else UNKNOWN if unknown else EXACT)  # noqa: E731
    out = [(f"{it['l']})", RANGE if it.get('ul') else EXACT)]
    out += [(f'{uq[0]} to {uq[1]}', RANGE)] if uq else [(str(q), EXACT)] if q > 1 else []
    out += [w(it['buc'], it.get('ub'))] if it.get('buc') else []
    out += [(it['pre'], EXACT, 1)] if it.get('pre') else []  # erosion, proofing, grease: the first words to go when short of room
    out += [w(f'{spe:+d}', it.get('ue'))] if spe is not None else []
    out += [w(it.get('base') or '?', it.get('ut'), it.get('otyp') is None and it.get('cls') in LOOKS)]
    out += [w(f"({it['chg']})", it.get('uc'))] if it.get('chg') is not None else []
    out += [(f"({it.get('n_in') or len(it['in'])} inside)", EXACT)] if it.get('in') else []
    return out + [(f"({WORN.get(x, 'worn')})", EXACT) for x in it.get('worn') or ()]


def value(st, key, bk):
    """(text, colour) of a value the screen never shows: exact, a range, or the prayer timeout's draw"""
    b, v = st.get(bk), st.get(key)
    if key == 'prayer' and st.get('prayer_drawn'):
        return f'about {v:,}, no range yet', RANGE
    if b:
        return f'{b[0]:,} to {b[1]:,}', RANGE
    return (f'{v:,}', EXACT) if v is not None else ('unknown', UNKNOWN)


def lines(st):
    """the tracker's lines, by section: the hidden stats, the intrinsics and where each comes from, then the inventory by
    class in the game's order; each (words, words set right, bold)"""
    out = [([('Hidden stats', None)], [], 1)]
    for label, key, bk in (('Luck', 'luck', 'luck_bounds'), ('nutrition', 'nutrition', 'nutrition_bounds'), ('prayer timeout', 'prayer', None),
                           ('alignment record', 'record', 'record_bounds'), ("god's anger", 'anger', 'anger_bounds')):
        out.append(([(label, None)], [value(st, key, bk)], 0))
    props = sorted(((st.get('props') or {}).get('p') or {}).items())
    out += [([('Intrinsics', None)], [], 1)] if props else []
    for p, srcs in props:
        where = ', '.join(dict.fromkeys(f"item {x.split(':')[1]}" if ':' in x else SOURCE.get(x, x) for x in srcs))
        out.append(([(PROP.get(p, p.replace('_res', ' resistance').replace('_', ' ')), None)], [(where, EXACT)], 0))
    inv = st.get('inv') or []
    for cls in ORDER:
        its = [it for it in inv if it.get('cls') == cls]
        if its:
            out.append(([(CLASS[cls], None)], [], 1))
        out += [(words(it), [], 0) for it in its]
    return out


def compose(fr, i, st, foot):
    sr, sc = fr.chars.shape[1:]
    g = Grid(sr + ROWS + 6)
    # the recording: every cell of the terminal as it was, and its cursor
    g.box(0, sr + 1, 'Recording')
    x0 = (WIDTH - sc) // 2
    cy, cx, cv = (int(v) for v in fr.cursor[i])
    for y in range(sr):
        for x in range(sc):
            b, a, f, bg = (int(p[i, y, x]) for p in (fr.chars, fr.attrs, fr.fg, fr.bg))
            ch = DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b)
            bold = a & binding.ATTR_BOLD
            fg = None if f == 255 else ANSI[min(f + (8 if bold and f < 8 else 0), 15)]
            rev = bool(a & binding.ATTR_REV) ^ (cv and (y, x) == (cy, cx))
            if ch.strip() or rev or bg != 255:
                g.put(1 + y, x0 + x, ch, fg, bold and f == 255, rev, None if bg == 255 else ANSI[min(bg, 15)])
    # the tracker: its lines in three columns
    r = sr + 3
    g.box(r, r + ROWS + 1, 'Tracker',
          [('■', EXACT), (' exact  ', None), ('■', RANGE), (' range ?  ', None), ('■', UNKNOWN), (' unknown ', None)])
    flat = lambda ws: [(ch, col) for j, (t, col, *_) in enumerate(ws) for ch in (' ' if j else '') + t]  # noqa: E731
    ls, cw, at, k = lines(st), (WIDTH - 4) // 3, [], 0
    for line in ls:  # a heading starts the next column rather than end this one
        k += line[2] and k % ROWS == ROWS - 1
        if k >= 3 * ROWS:
            break
        at.append((k, line))
        k += 1
    if len(at) < len(ls):
        at[-1] = (at[-1][0], ([(f'... +{len(ls) - len(at) + 1} more', UNKNOWN)], [], 0))
    for k, (left, right, bold) in at:
        y, x = r + 1 + k % ROWS, 2 + (k // ROWS) * (cw + 1)
        lc, rc = flat(left), flat(right)
        room = cw - 1 - (len(rc) + 1 if rc else 0)
        if len(lc) > room:
            lc = flat([w for w in left if len(w) < 3])
        if len(lc) > room:  # cut within the column, marked
            lc = lc[:room - 1] + [('…', lc[room - 2][1])]
        for j, (ch, col) in enumerate(lc):
            g.put(y, x + j, ch, col, bold)
        for j, (ch, col) in enumerate(rc):
            g.put(y, x + cw - 1 - len(rc) + j, ch, col)
    g.put(r + ROWS + 2, 0, foot, UNKNOWN)
    return g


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
            ch, fg, bg, b, rev = row[c]
            col, back = fg or FG, bg
            if rev:
                col, back = bg or BG, fg or FG
            if back:
                d.rectangle([X(c), y0, X(c + 1) - 1, y0 + lh - 1], fill=back)
            if ch in BOX:
                cx, cy, arms = X(c) + cw // 2 - k // 2, y0 + lh // 2 - k // 2, BOX[ch]
                if 'l' in arms or 'r' in arms:
                    d.rectangle([X(c) if 'l' in arms else cx, cy, (X(c + 1) if 'r' in arms else cx + k) - 1, cy + k - 1], fill=col)
                if 'u' in arms or 'd' in arms:
                    d.rectangle([cx, y0 if 'u' in arms else cy, cx + k - 1, (y0 + lh if 'd' in arms else cy + k) - 1], fill=col)
                c += 1
                continue
            e = c + 1
            while not (rev or bg) and e < WIDTH and row[e][1:] == row[c][1:] and row[e][0] not in BOX:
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
    ap.add_argument('--fps', type=int, default=20)
    ap.add_argument('--scale', type=int, default=2, help='pixels per CSS pixel of the shell; 2 for sharp text on high-density screens')
    ap.add_argument('--work', help='a directory to keep the tracking in, to draw again without it')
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
        foot = f"{head.get('id')}  |  {ROLE.get(head.get('role'), '')}, {head.get('death')} on turn {head.get('turns', 0):,}  |  {a.fps} Hz"
        if a.out.endswith('.png'):
            idx = idx[-1:]
        for n, i in enumerate(idx):
            st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            img = draw(compose(fr, i, st, foot), fonts, a.scale)
            if a.out.endswith('.png'):
                return img.save(a.out)
            img.save(f'{tmp}/f{n:05d}.png')
        enc = ['-c:v', 'libwebp_anim', '-lossless', '1', '-compression_level', '6', '-loop', '0'] if a.out.endswith('.webp') else \
            ['-vf', 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle']
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', *enc, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
