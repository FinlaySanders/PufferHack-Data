#!/usr/bin/env python3
"""A clip of a game: each settled screen of a recording with the tracker's state beside it, and, for an engine game, the
game's true values. python tracker/demo.py GAME_DIR TURN0 TURN1 OUT.gif [--fps N] (Pillow and ffmpeg). The README's
docs/demo.gif is engine game g000007, turns 10860-11100."""
import argparse
import bisect
import glob
import gzip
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


def truths(path):
    """the engine's truth records (groundtruth/replay.c), each turn's last: counters and each letter's (otyp, count)"""
    out, cur = [], None
    for ln in gzip.open(path, 'rt', errors='replace'):
        k, _, v = ln.rstrip('\n').partition(' ')
        if k == 'K':
            cur = {'turn': int(v.split()[1]), 'inv': {}}
            out.append(cur)
        elif cur is not None and k in ('luck', 'align', 'prayer', 'anger', 'nutrition'):
            cur[k] = int(v.split()[0])
        elif cur is not None and k == 'inv':
            l, _, rest = v.partition(' ')
            text, _, otyp = rest.partition('\t')
            m = re.match(r'(\d+) ', text)
            cur['inv'][l] = (int(otyp) if otyp.strip().lstrip('-').isdigit() else None, int(m[1]) if m else 1)
    return out


def at(by_turn, turn):
    """the truth of the turn the screen shows, if the game waited for a command in it (not inside a long action)"""
    return by_turn.get(turn)


def screen(d, fr, i, x0, y0, cw, ch, font, bold):
    for r in range(fr.chars.shape[1]):
        for c in range(fr.chars.shape[2]):
            b, a, f, g = (int(p[i, r, c]) for p in (fr.chars, fr.attrs, fr.fg, fr.bg))
            txt = DEC_TO_UNICODE.get(chr(b), chr(b)) if a & binding.ATTR_DEC else binding.CP437[b - 128] if b >= 128 else chr(b)
            fc = FG if f == 255 else PAL[min(f + (8 if a & binding.ATTR_BOLD and f < 8 else 0), 15)]
            bc = None if g == 255 else PAL[min(g, 15)]
            if a & binding.ATTR_REV:
                fc, bc = bc or BG, fc
            if bc:
                d.rectangle([x0 + c * cw, y0 + r * ch, x0 + (c + 1) * cw - 1, y0 + (r + 1) * ch - 1], fill=bc)
            if txt.strip():
                d.text((x0 + c * cw, y0 + r * ch), txt, fill=fc, font=bold if a & binding.ATTR_BOLD else font)


def item_line(it):
    q, spe = it.get('q') or 1, it.get('spe')
    words = [str(q) if q > 1 else '', it.get('buc') or '', f'{spe:+d}' if spe is not None else '', it.get('base') or '?']
    line = f"{it.get('l')} - " + ' '.join(w for w in words if w)
    line += f" ({it['chg']})" if it.get('chg') is not None else ''
    return line + (' (' + ', '.join(it['worn']) + ')' if it.get('worn') else '')


def item_tags(it):
    tags = [(f"count {it['uq'][0]}–{it['uq'][1]}", RANGE)] if it.get('uq') else []
    tags += [(lab, RANGE) for k, lab in (('ub', 'BUC?'), ('ut', 'type?'), ('ue', 'enchantment?'), ('uc', 'charges?'),
                                         ('ul', 'letter?'), ('ur', 'left?')) if it.get(k)]
    if it.get('otyp') is None and it.get('cls') in LOOKS:
        tags.append(('type unknown', UNKNOWN))
    if not it.get('buc'):
        tags.append(('BUC unknown', UNKNOWN))
    return tags


def frame(fr, i, st, tr, fonts):
    font, bold, sans, head, small = fonts
    cw, ch, pad, pw = 9, 18, 16, 540
    rows, cols = fr.chars.shape[1:]
    W, H = pad * 3 + cols * cw + pw, pad * 2 + max(rows * ch, 560)
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    screen(d, fr, i, pad, pad, cw, ch, font, bold)
    x, y = pad * 2 + cols * cw, pad
    d.text((x, y), f"tracked from the screen · turn {st['turn']}", fill=FG, font=head)
    y += 30
    d.text((x, y), 'hidden counters', fill=MUTED, font=small)
    if tr:
        d.text((x + 250, y), 'game', fill=MUTED, font=small)
    y += 20
    for name, key, bk, tk in COUNTERS:
        b, v = st.get(bk) if bk else None, st.get(key)
        guess = key == 'prayer' and st.get('prayer_drawn')
        text, col = (f'{b[0]}–{b[1]}', RANGE) if b else (f'~{v} (drawn)', RANGE) if guess else (str(v), EXACT)
        d.text((x, y), name, fill=FG, font=sans)
        d.text((x + 140, y), text, fill=col, font=sans)
        tv = tr.get(tk) if tr else None
        if tv is not None:
            ok = b[0] <= tv <= b[1] if b else tv == v
            d.text((x + 250, y), str(tv), fill=MUTED, font=sans)
            d.text((x + 300, y), '·' if guess else '✓' if ok else '✗', fill=MUTED if guess else EXACT if ok else BAD, font=sans)
        y += 22
    y += 14
    d.text((x, y), 'inventory', fill=MUTED, font=small)
    y += 20
    for it in st.get('inv') or []:
        line = item_line(it)[:54]
        d.text((x, y), line, fill=FG, font=small)
        tx = x + d.textlength(line, font=small) + 8
        for lab, col in item_tags(it):
            d.text((tx, y), lab, fill=col, font=small)
            tx += d.textlength(lab, font=small) + 6
        tt = tr['inv'].get(it.get('l')) if tr else None
        if tt is not None:
            unknown = it.get('otyp') is None and it.get('cls') in LOOKS
            lo, hi = it.get('uq') or (it.get('q') or 1, it.get('q') or 1)
            ok = (tt[0] == it.get('otyp') or it.get('otyp') is None) and lo <= tt[1] <= hi
            d.text((x + pw - 24, y), '·' if unknown else '✓' if ok else '✗', fill=MUTED if unknown else EXACT if ok else BAD, font=small)
        y += 17
        if y > H - pad - 20:
            break
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game')
    ap.add_argument('t0', type=int)
    ap.add_argument('t1', type=int)
    ap.add_argument('out')
    ap.add_argument('--fps', type=int, default=3)
    a = ap.parse_args()
    fonts = (ImageFont.truetype('DejaVuSansMono.ttf', 14), ImageFont.truetype('DejaVuSansMono-Bold.ttf', 14),
             ImageFont.truetype('DejaVuSans.ttf', 14), ImageFont.truetype('DejaVuSans-Bold.ttf', 15), ImageFont.truetype('DejaVuSans.ttf', 12))
    with tempfile.TemporaryDirectory() as tmp:
        tp = a.game + '/truth.txt.gz'
        q, why = track.phtrack(a.game, f'{tmp}/t.jsonl.gz', track.version(), f'{tmp}/s.json', *(['--frames'] if os.path.exists(tp) else []))
        if not q or q.get('error'):
            sys.exit(f'tracking failed: {why or q}')
        it = trajectory.read(f'{tmp}/t.jsonl.gz')
        next(it)
        rows = [st for _, st in it if st.get('t')]
        fr = binding.decode(binding.read(sorted(glob.glob(a.game + '/*.ttyrec*'))[0]))
        tr = {x['turn']: x for x in truths(tp)} if os.path.exists(tp) else {}
        t0 = next(r for r in rows if r['turn'] >= a.t0)['t']
        t1 = next(r for r in rows if r['turn'] >= a.t1)['t']
        rt = [r['t'] for r in rows]
        n = 0
        for i in range(len(fr.t)):
            if t0 <= fr.t[i] <= t1:
                st = rows[max(0, bisect.bisect_right(rt, fr.t[i]) - 1)]
                frame(fr, i, st, at(tr, st['turn']), fonts).save(f'{tmp}/f{n:05d}.png')
                n += 1
        vf = 'scale=1000:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle'
        subprocess.check_call(['ffmpeg', '-loglevel', 'error', '-y', '-framerate', str(a.fps), '-i', f'{tmp}/f%05d.png', '-vf', vf, a.out])
    print(f'{a.out}: {n} frames')


if __name__ == '__main__':
    main()
