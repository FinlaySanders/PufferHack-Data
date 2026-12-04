#!/usr/bin/env python3
"""A clip of a game: each settled screen of a recording, drawn as PufferLib's NetHack terminal draws it, over a live table
of what the tracker holds, part by part as the README's chart has them: green exact, amber a range or a doubt, grey what
the hero never learned; a row lights up as it changes. For an engine game the counters also show the game's true values.
python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.gif [--fps N] (Pillow and ffmpeg). 980 pixels wide, the width GitHub
shows a README image at. The README's docs/demo.gif: nao/AcEkim/1646846280, turns 43428-43457."""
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

# PufferLib's NetHack terminal (ocean/nethack/web_shell.html): its background, text and ANSI colours
BG, FG, MUTED, RULE, LIT = '#0b0b10', '#c8c8cf', '#6a6a78', '#1c1c26', '#16233f'
ANSI = ['#3a3a45', '#e05555', '#4fb455', '#c8a03c', '#5a78e0', '#b060c0', '#3ab5b5', '#c8c8cf',
        '#6a6a78', '#ff7a7a', '#7ce07c', '#ffd75f', '#8fa8ff', '#e08fe0', '#6fe0e0', '#ffffff']
EXACT, RANGE, UNKNOWN, BAD = '#4fb455', '#c8a03c', '#6a6a78', '#e05555'
LOOKS = ')[="!?+/*('  # classes whose types have appearances
W, CW, CH, TOP = 980, 8, 15, 14  # width, terminal cell, the terminal's top margin
ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk', 'Pri': 'Priest',
        'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie', 'Wiz': 'Wizard'}
RACE = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}
PROP = {'antimagic': 'magic resistance', 'half_phdam': 'half physical damage', 'half_spdam': 'half spell damage', 'invis': 'invisible',
        'lifesaved': 'life saving', 'reflecting': 'reflection', 'see_invis': 'see invisible', 'telepat': 'telepathy',
        'searching': 'automatic searching', 'fast': 'speed'}
SOURCE = {'outside': 'gained', 'exper': 'level', 'race': 'race', 'role': 'role', 'proof': 'seen', 'enlight': 'enlightenment'}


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


def terminal(d, fr, i, font, bold, x0):
    for r in range(fr.chars.shape[1]):
        for c in range(fr.chars.shape[2]):
            b, a, f, g = (int(p[i, r, c]) for p in (fr.chars, fr.attrs, fr.fg, fr.bg))
            txt = DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b)
            fc = FG if f == 255 else ANSI[min(f + (8 if a & binding.ATTR_BOLD and f < 8 else 0), 15)]
            bc = None if g == 255 else ANSI[min(g, 15)]
            if a & binding.ATTR_REV:
                fc, bc = BG, fc
            x, y = x0 + c * CW, TOP + r * CH
            if bc:
                d.rectangle([x, y, x + CW - 1, y + CH - 1], fill=bc)
            if txt.strip():
                d.text((x, y), txt, fill=fc, font=bold if a & binding.ATTR_BOLD else font)


def name(it):
    spe = it.get('spe')
    n = (it.get('base') or '?').split(' named ')[-1]
    return n + (f' {spe:+d}' if spe is not None else '')


def value(st, key, bk, tr, tk):
    """[(text, colour)] for a counter: exact, a range, or the prayer timeout's draw; with the game's value when known"""
    b, v = st.get(bk) if bk else None, st.get(key) if key else (st.get('stats') or {}).get('exp')
    if key == 'prayer' and st.get('prayer_drawn'):
        parts = [(f'~{v}, drawn', RANGE)]
    elif b:
        parts = [(f'{b[0]:,} to {b[1]:,}', RANGE)]
    elif v is None:
        return [('–', MUTED)]
    else:
        parts = [(f'{v:+d}' if key == 'moreluck' else f'{v:,}', EXACT)]
    tv = (tr or {}).get(tk) if tk else None
    if tv is not None and not (key == 'prayer' and st.get('prayer_drawn')):
        ok = b[0] <= tv <= b[1] if b else tv == v
        parts += [(f'  game {tv:,} ', MUTED), ('✓' if ok else '✗', EXACT if ok else BAD)]
    return parts


def rows(st, tr, head):
    """the table: one row per part of the hero, as the README's chart has them"""
    s, P, inv = st.get('stats') or {}, st.get('props') or {}, st.get('inv') or []
    by = {it.get('l'): it for it in inv}
    sep = [('  ·  ', MUTED)]
    out = [('hero', [(f"{RACE.get(head.get('race'), '')} {ROLE.get(head.get('role'), '')}, {(s.get('align') or '').lower()}, "
                      f"level {s.get('xl')}, {s.get('loc') or ''}", EXACT)])]
    a = [(f"{k.capitalize()} {s.get(k)}", EXACT) for k in ('dx', 'co', 'in', 'wi', 'ch') if s.get(k) is not None]
    stb = st.get('st_base_bounds')
    out.append(('attributes', [(f"St {s.get('st')}", EXACT)] + [(' ', FG)] + [x for p in a for x in (p, (' ', FG))] +
                [(' base St ', MUTED), (f'{stb[0]} to {stb[1]}' if stb else str(st.get('st_base')), RANGE if stb else EXACT)]))
    out.append(('Luck', value(st, 'luck', 'luck_bounds', tr, 'luck') + [('   extra luck ', MUTED)] + value(st, 'moreluck', 'moreluck_bounds', None, None)))
    out.append(('alignment', [('record ', MUTED)] + value(st, 'record', 'record_bounds', tr, 'align') + [("   god's anger ", MUTED)] +
                value(st, 'anger', 'anger_bounds', tr, 'anger')))
    out.append(('prayer timeout', value(st, 'prayer', None, tr, 'prayer')))
    out.append(('nutrition', value(st, 'nutrition', 'nutrition_bounds', tr, 'nutrition') +
                ([('   partly eaten ', MUTED)] + [(f"{e['base']}, {e['left']} left", EXACT) for e in st.get('eaten')[:1]] if st.get('eaten') else [])))
    out.append(('experience points', value(st, None, 'exp_bounds', tr, 'exp')))
    props = []
    for p, srcs in sorted((P.get('p') or {}).items()):
        k, _, l = srcs[0].partition(':')
        props.append((PROP.get(p, p.replace('_res', ' res').replace('_', ' ')), name(by[l]) if l in by else SOURCE.get(k, k)))
    out.append(('properties', [(f'{len(props)}: ', MUTED)] + [x for i, (p, src) in enumerate(props)
                                                              for x in ((', ' if i else '', MUTED), (p, EXACT), (f' ({src})', MUTED))]))
    worn = [it for it in inv if it.get('worn')]
    out.append(('equipment', [x for i, it in enumerate(worn) for x in ((', ' if i else '', MUTED), (name(it), EXACT if it.get('otyp') is not None else UNKNOWN))]))
    bags = [it for it in inv if it.get('in') is not None]
    unid = sum(it.get('otyp') is None and it.get('cls') in LOOKS for it in inv)
    doubt = sum(any(it.get(k) for k in ('uq', 'ub', 'ut', 'ue', 'uc', 'ul', 'ur')) for it in inv)
    out.append(('inventory', [(f'{len(inv)} items', EXACT)] + sep + [(f"{len(bags)} bags holding {sum(len(b['in']) for b in bags)}", EXACT)] +
                sep + [(f'{doubt} in doubt', RANGE)] + sep + [(f'{unid} unidentified', UNKNOWN)]))
    disco = sum(k != v for k, v in (st.get('disco') or {}).items())
    out.append(('item knowledge', [(f'{disco} appearances identified', EXACT)]))
    sk = [f'{k} {v}' for k, v in (P.get('skills') or {}).items() if v not in ('Unskilled', 'Restricted')]
    sp = [f"{k} {v}%" if isinstance(v, int) else k for k, v in (P.get('spells') or {}).items()]
    out.append(('spells and skills', [(', '.join(sp + sk) or 'none', EXACT)]))
    c, opn = st.get('conduct') or {}, set((st.get('conduct') or {}).get('open') or ())
    out.append(('conduct', [x for i, k in enumerate(k for k in ('wishes', 'prayers', 'kills', 'genocides', 'polypiles') if k in c)
                            for x in (('  ·  ' if i else '', MUTED), (f'{k} ', MUTED),
                                      (f'{c[k]:,}' + (' or more' if k in opn else ''), RANGE if k in opn else EXACT))]))
    pets = st.get('pet') or []
    out.append(('pets', [(', '.join(p.get('species') or 'unnamed' for p in pets) or 'none', EXACT)]))
    return out


class Lit:
    """frames since each row last changed, to light it up"""
    def __init__(self):
        self.last, self.at = {}, {}

    def __call__(self, key, text, n):
        if self.last.get(key) != text:
            self.last[key], self.at[key] = text, n
        return 0 < n and n - self.at[key] < 12


def frame(fr, i, st, tr, head, fonts, H, lit, n):
    mono, monob, sans, label = fonts
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    terminal(d, fr, i, mono, monob, (W - fr.chars.shape[2] * CW) // 2)
    y = TOP * 2 + fr.chars.shape[1] * CH
    d.text((24, y), f"WHAT THE TRACKER HOLDS  ·  TURN {st['turn']:,}", fill=MUTED, font=label)
    y += 22
    for part, parts in rows(st, tr, head):
        d.line([(24, y - 3), (W - 24, y - 3)], fill=RULE)
        if lit(part, ''.join(t for t, _ in parts), n):
            d.rectangle([24, y - 2, W - 24, y + 17], fill=LIT)
        d.text((32, y), part, fill=MUTED, font=sans)
        x = 182
        for t, col in parts:
            if x + d.textlength(t, font=sans) > W - 32:
                d.text((x, y), '…', fill=MUTED, font=sans)
                break
            d.text((x, y), t, fill=col, font=sans)
            x += d.textlength(t, font=sans)
        y += 20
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
             ImageFont.truetype('DejaVuSans.ttf', 13), ImageFont.truetype('DejaVuSans-Bold.ttf', 11))
    tp = a.game + '/truth.txt.gz'
    with tempfile.TemporaryDirectory() as tmp:
        q, why = track.phtrack(a.game, f'{tmp}/t.jsonl.gz', track.version(), f'{tmp}/s.json', *(['--frames'] if os.path.exists(tp) else []))
        if not q or q.get('error'):
            sys.exit(f'tracking failed: {why or q}')
        it = trajectory.read(f'{tmp}/t.jsonl.gz')
        head = next(it)
        rows_ = [st for _, st in it if st.get('t') and st.get('turn') is not None]
        s = next(r for r in rows_ if r['turn'] >= a.t0)['s']
        rows_ = [r for r in rows_ if r['s'] == s]
        sessions = json.load(open(a.game + '/game.json')).get('sessions') or sorted(os.path.basename(f) for f in glob.glob(a.game + '/*.ttyrec*'))
        fr = binding.decode(binding.read(f'{a.game}/{sessions[s]}'))
        tr = truths(tp) if os.path.exists(tp) else {}
        t0 = next(r for r in rows_ if r['turn'] >= a.t0)['t']
        t1 = next((r for r in rows_ if r['turn'] >= a.t1), rows_[-1])['t']
        rt = [r['t'] for r in rows_]
        idx = [i for i in range(len(fr.t)) if t0 <= fr.t[i] <= t1]
        end = next((k for k, i in enumerate(idx) if any(m in fr.text(i)[0] for m in ('You ascend', 'You die', 'Do you want your'))), None)
        if end is not None:  # the game's end: its message, held, and not the disclosure windows after it
            idx = idx[:end + 1] + [idx[end]] * 2 * a.fps
        H = TOP * 2 + fr.chars.shape[1] * CH + 22 + 20 * 15 + 12
        lit = Lit()
        for n, i in enumerate(idx):
            st = rows_[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            frame(fr, i, st, tr.get(st['turn']), head, fonts, H, lit, n).save(f'{tmp}/f{n:05d}.png')
        vf = 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle'
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', '-vf', vf, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
