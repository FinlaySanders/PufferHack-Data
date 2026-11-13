"""Screen-level helpers: interface detection, status-line extraction and parsing (3.6.x tty/curses)."""
import re

import numpy as np

from .ttyrec import ATTR_DEC

# botl.c describe_level: 'Dlvl:N', 'Home N' (quest), 'Fort Ludios', endgame: 3.6.2+ 'Astral Plane'
# or the bare element ('Earth', 'Air', 'Fire', 'Water'); <=3.6.1 'Astral Plane' or 'End Game'.
_L2 = re.compile(
    r'(?P<loc>Dlvl:\s*\d+|Home\s+\d+|Fort Ludios|Astral Plane|Plane of \w+|End Game|Earth|Air|Fire|Water)\s+'
    r'\S:\s*(?P<gold>\d+)\s+HP:\s*(?P<hp>-?\d+)\((?P<hpmax>\d+)\)\s+Pw:\s*(?P<pw>-?\d+)\((?P<pwmax>\d+)\)\s+'
    r'AC:\s*(?P<ac>-?\d+)'
    r'(?:\s+(?:Xp:\s*(?P<xl>\d+)(?:/(?P<exp>\d+))?|HD:\s*(?P<hd>\d+)))?'
    r'(?:\s+T:\s*(?P<turn>\d+))?'
    r'(?P<rest>.*)$')
_L1 = re.compile(
    r'(?P<title>.*?)\s*St:\s*(?P<st>\d+(?:/(?:\d+|\*\*))?)\s+Dx:\s*(?P<dx>\d+)\s+Co:\s*(?P<co>\d+)\s+'
    r'In:\s*(?P<in_>\d+)\s+Wi:\s*(?P<wi>\d+)\s+Ch:\s*(?P<ch>\d+)'
    r'(?:\s+(?P<align>Lawful|Neutral|Chaotic|Unaligned))?(?:\s+S:\s*(?P<score>\d+))?')
CONDITIONS = ('Stone', 'Slime', 'Strngl', 'FoodPois', 'TermIll', 'Satiated', 'Hungry', 'Weak', 'Fainting',
              'Fainted', 'Burdened', 'Stressed', 'Strained', 'Overtaxed', 'Overloaded', 'Blind', 'Deaf',
              'Stun', 'Conf', 'Hallu', 'Lev', 'Fly', 'Ride')


def is_curses(chars, attrs):
    """curses windows have DEC box borders; tty screens never draw DEC 'l' at the origin."""
    return bool(attrs[0, 0] & ATTR_DEC) and chars[0, 0] == ord('l')


def segments(chars, attrs, r):
    """Row r split at DEC vertical bars (curses window borders) -> list of (col0, text)."""
    row, at = chars[r], attrs[r]
    bar = ((at & ATTR_DEC) != 0) & ((row == ord('x')) | (row == ord('k')) | (row == ord('j'))
                                    | (row == ord('l')) | (row == ord('m')) | (row == ord('q')))
    out, c0 = [], 0
    txt = np.where((at & ATTR_DEC) != 0, ord('?'), row).astype(np.uint8).tobytes().decode('latin-1')
    for c in np.flatnonzero(bar).tolist() + [len(row)]:
        if c > c0:
            out.append((c0, txt[c0:c]))
        c0 = c + 1
    return out


def find_status(chars, attrs):
    """(row, col0, line1, line2) of the two status lines, searching bottom-up; None if absent."""
    rows = chars.shape[0]
    for r in range(rows - 1, 0, -1):
        for c0, s in segments(chars, attrs, r):
            if 'HP:' in s and _L2.search(s):
                for c1, s1 in segments(chars, attrs, r - 1):
                    if c1 == c0 and 'St:' in s1:
                        return r - 1, c0, s1, s
    return None


def parse_status(l1, l2):
    out = {}
    m = _L1.search(l1)
    if m:
        out.update({k: v for k, v in m.groupdict().items() if v is not None})
        out['title'] = out.get('title', '').strip().strip('[]').strip()
    m = _L2.search(l2)
    if m:
        g = {k: v for k, v in m.groupdict().items() if v is not None}
        rest = g.pop('rest', '')
        out.update(g)
        out['conditions'] = [w for w in rest.split() if w.rstrip('+') in CONDITIONS or w.endswith('+')]
    for k in ('gold', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp', 'hd', 'turn', 'dx', 'co', 'in_', 'wi',
              'ch', 'score'):
        if k in out:
            out[k] = int(out[k])
    if 'loc' in out:
        m = re.match(r'(?:Dlvl:|Home)\s*(\d+)', out['loc'])
        out['depth_label'] = int(m.group(1)) if m else None
    return out


def status(chars, attrs):
    f = find_status(chars, attrs)
    if not f:
        return None
    r, c0, l1, l2 = f
    d = parse_status(l1, l2)
    d['_row'], d['_col'] = r, c0
    return d
