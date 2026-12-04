#!/usr/bin/env python3
"""A clip of a game: each settled screen of a recording with the tracker's state beside it, and, for an engine game, the
game's true values. python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.gif [--fps N] (Pillow and ffmpeg). 980 pixels wide,
the width GitHub shows a README image at. The README's docs/demo.gif: nao/AcEkim/1646846280, turns 43428-43457."""
import argparse
import bisect
import glob
import gzip
import json
import os
import re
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
BG, FG, MUTED = '#0d1117', '#c9d1d9', '#8b949e'
EXACT, RANGE, UNKNOWN, BAD = '#3fb950', '#d29922', '#8b949e', '#ff7b72'
LOOKS = ')[="!?+/*('  # classes whose types have appearances
COUNTERS = (('Luck', 'luck', 'luck_bounds', 'luck'), ('alignment record', 'record', 'record_bounds', 'align'),
            ("god's anger", 'anger', 'anger_bounds', 'anger'), ('nutrition', 'nutrition', 'nutrition_bounds', 'nutrition'),
            ('prayer timeout', 'prayer', None, 'prayer'))
W, CW, CH, PAD, PX = 980, 8, 16, 10, 664  # width, screen cell, padding, the panel's left edge


def truths(path):
    """the engine's truth records (groundtruth/replay.c), each turn's last: counters and each letter's (otyp, count)"""
    out, cur = {}, None
    for ln in gzip.open(path, 'rt', errors='replace'):
        k, _, v = ln.rstrip('\n').partition(' ')
        if k == 'K':
            cur = out[int(v.split()[1])] = {'inv': {}}
        elif cur is not None and k in ('luck', 'align', 'prayer', 'anger', 'nutrition'):
            cur[k] = int(v.split()[0])
        elif cur is not None and k == 'inv':
            l, _, rest = v.partition(' ')
            text, _, otyp = rest.partition('\t')
            m = re.match(r'(\d+) ', text)
            cur['inv'][l] = (int(otyp) if otyp.strip().lstrip('-').isdigit() else None, int(m[1]) if m else 1)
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


def item_line(it):
    q, spe = it.get('q') or 1, it.get('spe')
    words = [str(q) if q > 1 else '', it.get('buc') or '', f'{spe:+d}' if spe is not None else '', it.get('base') or '?']
    line = f"{it.get('l')} " + ' '.join(w for w in words if w)
    line += f" ({it['chg']})" if it.get('chg') is not None else ''
    return line + (' (' + ', '.join(it['worn']) + ')' if it.get('worn') else '')


def item_tags(it):
    tags = [(f"{it['uq'][0]}–{it['uq'][1]}", RANGE)] if it.get('uq') else []
    tags += [(lab, RANGE) for k, lab in (('ub', 'BUC?'), ('ut', 'type?'), ('ue', 'ench?'), ('uc', 'charges?'), ('ul', 'letter?'),
                                         ('ur', 'left?')) if it.get(k)]
    if it.get('otyp') is None and it.get('cls') in LOOKS:
        tags.append(('unidentified', UNKNOWN))
    if it.get('in') is not None:
        tags.append((f"{len(it['in'])} inside" + ('+' if it.get('in_partial') else ''), MUTED))
    return tags


def fit(d, text, font, width):
    while d.textlength(text, font=font) > width and len(text) > 4:
        text = text[:-2] + '…'
    return text


def frame(fr, i, st, tr, fonts, H):
    mono, monob, sm, smb = fonts
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    screen(d, fr, i, mono, monob)
    # under the screen: the counters NetHack never shows, and the properties
    y = PAD * 2 + fr.chars.shape[1] * CH
    d.text((PAD, y), 'hidden counters', fill=MUTED, font=sm)
    if tr:
        d.text((PAD + 240, y), 'game', fill=MUTED, font=sm)
    y += 18
    for name, key, bk, tk in COUNTERS:
        b, v = st.get(bk) if bk else None, st.get(key)
        guess = key == 'prayer' and st.get('prayer_drawn')
        text, col = (f'{b[0]} to {b[1]}', RANGE) if b else (f'~{v}, drawn', RANGE) if guess else (str(v), EXACT)
        d.text((PAD, y), name, fill=FG, font=sm)
        d.text((PAD + 130, y), text, fill=col, font=sm)
        tv = tr.get(tk) if tr else None
        if tv is not None:
            ok = b[0] <= tv <= b[1] if b else tv == v
            d.text((PAD + 240, y), str(tv), fill=MUTED, font=sm)
            d.text((PAD + 290, y), '·' if guess else '✓' if ok else '✗', fill=MUTED if guess else EXACT if ok else BAD, font=sm)
        y += 16
    props = sorted((st.get('props') or {}).get('p') or {})
    if props:
        y0 = PAD * 2 + fr.chars.shape[1] * CH
        d.text((PAD + 330, y0), 'properties', fill=MUTED, font=sm)
        line, yy = '', y0 + 18
        for p in props:
            p = p.replace('_', ' ')
            if d.textlength(line + p + ', ', font=sm) > PX - PAD * 3 - 330:
                d.text((PAD + 330, yy), line.rstrip(', '), fill=FG, font=sm)
                line, yy = '', yy + 16
            line += p + ', '
        d.text((PAD + 330, yy), line.rstrip(', '), fill=FG, font=sm)
    # beside it: the inventory
    x, y = PX, PAD
    d.text((x, y), f"tracked · turn {st['turn']}", fill=FG, font=smb)
    y += 20
    for it in st.get('inv') or []:
        tags = item_tags(it)
        tw = sum(d.textlength(t, font=sm) + 5 for t, _ in tags)
        line = fit(d, item_line(it), sm, W - x - PAD - tw - (14 if tr else 0))
        d.text((x, y), line, fill=FG, font=sm)
        tx = x + d.textlength(line, font=sm) + 5
        for t, col in tags:
            d.text((tx, y), t, fill=col, font=sm)
            tx += d.textlength(t, font=sm) + 5
        tt = tr['inv'].get(it.get('l')) if tr else None
        if tt is not None:
            lo, hi = it.get('uq') or (it.get('q') or 1, it.get('q') or 1)
            unknown = it.get('otyp') is None and it.get('cls') in LOOKS
            ok = (tt[0] == it.get('otyp') or it.get('otyp') is None) and lo <= tt[1] <= hi
            d.text((W - PAD - 10, y), '·' if unknown else '✓' if ok else '✗', fill=MUTED if unknown else EXACT if ok else BAD, font=sm)
        y += 15
        if y > H - PAD - 14:
            break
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
             ImageFont.truetype('DejaVuSans.ttf', 12), ImageFont.truetype('DejaVuSans-Bold.ttf', 13))
    tp = a.game + '/truth.txt.gz'
    with tempfile.TemporaryDirectory() as tmp:
        q, why = track.phtrack(a.game, f'{tmp}/t.jsonl.gz', track.version(), f'{tmp}/s.json', *(['--frames'] if os.path.exists(tp) else []))
        if not q or q.get('error'):
            sys.exit(f'tracking failed: {why or q}')
        it = trajectory.read(f'{tmp}/t.jsonl.gz')
        next(it)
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
        most = max(len(rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)].get('inv') or []) for i in idx)
        H = max(PAD * 2 + fr.chars.shape[1] * CH + 120, PAD + 20 + 15 * most + PAD)
        for n, i in enumerate(idx):
            st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
            frame(fr, i, st, tr.get(st['turn']), fonts, H).save(f'{tmp}/f{n:05d}.png')
        vf = 'split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle'
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', '-vf', vf, a.out])
    print(f'{a.out}: {len(idx)} frames')


if __name__ == '__main__':
    main()
