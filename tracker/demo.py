#!/usr/bin/env python3
"""A clip of a game: each settled screen of a recording with what the tracker holds beside it (the hidden counters,
properties and their sources, equipment, inventory, knowledge, skills, conduct), and, for an engine game, the game's true
values of the counters. A value lights up when it changes. python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.gif [--fps N]
(Pillow and ffmpeg). 980 pixels wide, the width GitHub shows a README image at. The README's docs/demo.gif:
nao/AcEkim/1646846280, turns 43428-43457."""
import argparse
import bisect
import glob
import gzip
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
import track  # noqa: E402
from tracker import binding, trajectory  # noqa: E402
from tracker.view import DEC_TO_UNICODE  # noqa: E402

PAL = ['#1b1f24', '#ff7b72', '#3fb950', '#d29922', '#58a6ff', '#bc8cff', '#39c5cf', '#c9d1d9',
       '#6e7681', '#ffa198', '#56d364', '#e3b341', '#79c0ff', '#d2a8ff', '#56d4dd', '#f0f6fc']
BG, FG, MUTED, LIT = '#0d1117', '#c9d1d9', '#8b949e', '#1f3a5f'
EXACT, RANGE, UNKNOWN, BAD = '#3fb950', '#d29922', '#8b949e', '#ff7b72'
LOOKS = ')[="!?+/*('  # classes whose types have appearances
W, CW, CH, PAD, PX = 980, 8, 16, 10, 664  # width, screen cell, padding, the right column's left edge
ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk', 'Pri': 'Priest',
        'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard'}
RACE = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}
ALIGN = {'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}
PROP = {'antimagic': 'magic resistance', 'half_phdam': 'half physical damage', 'half_spdam': 'half spell damage', 'invis': 'invisible',
        'lifesaved': 'life saving', 'reflecting': 'reflection', 'see_invis': 'see invisible', 'telepat': 'telepathy',
        'infravision': 'infravision', 'searching': 'automatic searching', 'fast': 'speed', 'regeneration': 'regeneration'}
SOURCE = {'outside': 'gained', 'exper': 'level', 'race': 'race', 'role': 'role', 'proof': 'seen at work', 'enlight': 'enlightenment'}


def truths(path):
    """the engine's truth records (groundtruth/replay.c), each turn's last: the counters"""
    out, cur = {}, None
    for ln in gzip.open(path, 'rt', errors='replace'):
        k, _, v = ln.rstrip('\n').partition(' ')
        if k == 'K':
            cur = out[int(v.split()[1])] = {}
        elif cur is not None and k in ('luck', 'align', 'prayer', 'anger', 'nutrition', 'exp'):
            cur[k] = int(v.split()[0])
    return out


def screen(d, fr, i, font, bold):
    for r in range(fr.chars.shape[1]):
        for c in range(fr.chars.shape[2]):
            b, a, f, g = (int(p[i, r, c]) for p in (fr.chars, fr.attrs, fr.fg, fr.bg))
            txt = DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b)
            fc = FG if f == 255 else PAL[min(f + (8 if a & binding.ATTR_BOLD and f < 8 else 0), 15)]
            bc = None if g == 255 else PAL[min(g, 15)]
            if a & binding.ATTR_REV:
                fc, bc = bc or BG, fc
            x, y = PAD + c * CW, PAD + r * CH
            if bc:
                d.rectangle([x, y, x + CW - 1, y + CH - 1], fill=bc)
            if txt.strip():
                d.text((x, y), txt, fill=fc, font=bold if a & binding.ATTR_BOLD else font)


def item_name(it):
    spe = it.get('spe')
    words = [it.get('buc') or '', f'{spe:+d}' if spe is not None else '', it.get('base') or '?']
    return ' '.join(w for w in words if w) + (f" ({it['chg']})" if it.get('chg') is not None else '')


def counters(st, tr):
    """(name, text, colour, true value) for each counter NetHack never shows"""
    out = []
    for name, key, bk, tk in (('Luck', 'luck', 'luck_bounds', 'luck'), ('extra luck', 'moreluck', 'moreluck_bounds', None),
                              ('alignment record', 'record', 'record_bounds', 'align'), ("god's anger", 'anger', 'anger_bounds', 'anger'),
                              ('prayer timeout', 'prayer', None, 'prayer'), ('nutrition', 'nutrition', 'nutrition_bounds', 'nutrition'),
                              ('experience points', None, 'exp_bounds', 'exp')):
        b, v = st.get(bk), st.get(key) if key else (st.get('stats') or {}).get('exp')
        if key == 'prayer' and st.get('prayer_drawn'):
            text, col = f'~{v}, drawn', RANGE
        elif b:
            text, col = f'{b[0]:,} to {b[1]:,}', RANGE
        elif v is None:
            continue
        else:
            text, col = f'{v:+d}' if key == 'moreluck' else f'{v:,}', EXACT
        tv = (tr or {}).get(tk) if tk else None
        ok = None if tv is None or (key == 'prayer' and st.get('prayer_drawn')) else (b[0] <= tv <= b[1] if b else tv == v)
        out.append((name, text, col, tv, ok))
    return out


def properties(st):
    inv = {it.get('l'): it for it in st.get('inv') or []}
    out = []
    for p, srcs in sorted(((st.get('props') or {}).get('p') or {}).items()):
        names = []
        for s in srcs:
            k, _, l = s.partition(':')
            names.append(item_name(inv[l]).split(' named ')[-1] if l and l in inv else SOURCE.get(k, k))
        out.append((PROP.get(p, p.replace('_res', ' res').replace('_', ' ')), ', '.join(dict.fromkeys(names))))
    return out


class Lit:
    """frames since each line last changed, to light it up"""
    def __init__(self):
        self.last, self.at = {}, {}

    def __call__(self, key, text, n):
        if self.last.get(key) != text:
            self.last[key], self.at[key] = text, n
        return n - self.at[key] < 12 and n > 0


def frame(fr, i, st, tr, head, fonts, H, lit, n):
    mono, monob, sm, smb = fonts
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    screen(d, fr, i, mono, monob)

    def line(x, y, w, key, parts):
        text = ''.join(t for t, _ in parts)
        if lit(key, text, n):
            d.rectangle([x - 3, y - 1, x + w, y + 14], fill=LIT)
        for t, col in parts:
            d.text((x, y), t, fill=col, font=sm)
            x += d.textlength(t, font=sm)

    def title(x, y, t):
        d.text((x, y), t.upper(), fill=MUTED, font=smb)
        return y + 18

    y0 = PAD * 2 + fr.chars.shape[1] * CH
    y = title(PAD, y0, 'hidden counters' + ('  ·  game' if tr else ''))
    for name, text, col, tv, ok in counters(st, tr):
        parts = [(f'{name}  ', FG), (text, col)]
        if ok is not None:
            parts += [(f'   {tv:,} ', MUTED), ('✓' if ok else '✗', EXACT if ok else BAD)]
        line(PAD, y, 300, 'c' + name, parts)
        y += 16
    y = title(PAD + 330, y0, 'properties and their sources')
    props = properties(st)
    for k, (p, src) in enumerate(props):
        if y > H - PAD - 32 and k < len(props) - 1:
            d.text((PAD + 330, y), f'and {len(props) - k} more', fill=MUTED, font=sm)
            break
        line(PAD + 330, y, 300, 'p' + p, [(p, FG), (f'  {src}', MUTED)])
        y += 16

    x = PX
    y = title(x, PAD, 'hero')
    s = st.get('stats') or {}
    line(x, y, 300, 'hero', [(f"{RACE.get(head.get('race'), '')} {ROLE.get(head.get('role'), '')}, {(s.get('align') or '').lower()}, "
                               f"level {s.get('xl')}", FG)])
    y += 16
    sk = [(k, v) for k, v in ((st.get('props') or {}).get('skills') or {}).items() if v not in ('Unskilled', 'Restricted')]
    if sk:
        line(x, y, 300, 'skills', [('skills  ', MUTED), (', '.join(f'{k} {v}' for k, v in sk)[:48], FG)])
        y += 16
    y = title(x, y + 8, 'equipment')
    for it in st.get('inv') or []:
        if it.get('worn'):
            line(x, y, 300, 'w' + it['l'], [(f"{it['worn'][0].replace('_', ' ')}  ", MUTED), (item_name(it)[:40], FG)])
            y += 16
    inv = st.get('inv') or []
    y = title(x, y + 8, 'inventory')
    bags = [it for it in inv if it.get('in') is not None]
    unid = sum(it.get('otyp') is None and it.get('cls') in LOOKS for it in inv)
    doubt = sum(any(it.get(k) for k in ('uq', 'ub', 'ut', 'ue', 'uc', 'ul', 'ur')) for it in inv)
    line(x, y, 300, 'inv', [(f'{len(inv)} items, {len(bags)} bags holding {sum(len(b["in"]) for b in bags)}', FG)])
    y += 16
    line(x, y, 300, 'unid', [(f'{unid} unidentified', UNKNOWN), ('  ·  ', MUTED), (f'{doubt} in doubt', RANGE)])
    y += 16
    for e in st.get('eaten') or []:
        line(x, y, 300, 'eat' + e.get('let', ''), [('partly eaten  ', MUTED), (f"{e.get('base')}, {e.get('left')} left", FG)])
        y += 16
    y = title(x, y + 8, 'knowledge')
    disco = {k: v for k, v in (st.get('disco') or {}).items() if k != v}
    line(x, y, 300, 'disco', [(f'{len(disco)} appearances identified', FG)])
    y += 16
    c = st.get('conduct') or {}
    y = title(x, y + 8, 'conduct')
    opn = set(c.get('open') or ())
    for k in ('wishes', 'prayers', 'kills', 'genocides', 'polypiles'):
        if k in c:
            line(x, y, 300, 'k' + k, [(f'{k}  ', MUTED), (f"{c[k]:,}" + (' or more' if k in opn else ''), RANGE if k in opn else FG)])
            y += 16
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game')
    ap.add_argument('t0', type=int)
    ap.add_argument('t1', type=int)
    ap.add_argument('out')
    ap.add_argument('--fps', type=int, default=10)
    a = ap.parse_args()
    fonts = (ImageFont.truetype('DejaVuSansMono.ttf', 13), ImageFont.truetype('DejaVuSansMono-Bold.ttf', 13),
             ImageFont.truetype('DejaVuSans.ttf', 12), ImageFont.truetype('DejaVuSans-Bold.ttf', 11))
    tp = a.game + '/truth.txt.gz'
    with tempfile.TemporaryDirectory() as tmp:
        q, why = track.phtrack(a.game, f'{tmp}/t.jsonl.gz', track.version(), f'{tmp}/s.json', *(['--frames'] if os.path.exists(tp) else []))
        if not q or q.get('error'):
            sys.exit(f'tracking failed: {why or q}')
        it = trajectory.read(f'{tmp}/t.jsonl.gz')
        head = next(it)
        rows = [st for _, st in it if st.get('t') and st.get('turn') is not None]
        s = next(r for r in rows if r['turn'] >= a.t0)['s']
        rows = [r for r in rows if r['s'] == s]
        sessions = json.load(open(a.game + '/game.json')).get('sessions') or sorted(os.path.basename(f) for f in glob.glob(a.game + '/*.ttyrec*'))
        fr = binding.decode(binding.read(f'{a.game}/{sessions[s]}'))
        tr = truths(tp) if os.path.exists(tp) else {}
        t0 = next(r for r in rows if r['turn'] >= a.t0)['t']
        t1 = next((r for r in rows if r['turn'] >= a.t1), rows[-1])['t']
        rt = [r['t'] for r in rows]
        idx = [i for i in range(len(fr.t)) if t0 <= fr.t[i] <= t1]
        end = next((k for k, i in enumerate(idx) if any(m in fr.text(i)[0] for m in ('You ascend', 'You die', 'Do you want your'))), None)
        if end is not None:  # the game's end: its message, held, and not the disclosure windows after it
            idx = idx[:end + 1] + [idx[end]] * 2 * a.fps
        H = PAD * 3 + fr.chars.shape[1] * CH + 18 + 16 * 16
        lit = Lit()
        for n, i in enumerate(idx):
            st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            frame(fr, i, st, tr.get(st['turn']), head, fonts, H, lit, n).save(f'{tmp}/f{n:05d}.png')
        vf = 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle'
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', '-vf', vf, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
