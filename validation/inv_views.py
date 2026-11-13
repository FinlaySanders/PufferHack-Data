import sys, re, json, glob, os
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
from tracker import screen
paths = sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/recordings/*.bz2')) + [e['ttyrec'] for e in json.load(open('data/samples/index.json'))]
hdr = re.compile(r'^\s*(Coins|Weapons|Armor|Amulets|Rings|Wands|Tools|Comestibles|Scrolls|Spellbooks|Potions|Gems/Stones)\s*$')
item_tty = re.compile(r'^ ?([a-zA-Z$#]) - .+')
item_cur = re.compile(r'^ ?([a-zA-Z$#])\) .+')
for p in paths:
    fr = decode(p, planes=(True, True, False, False))
    n_inv = 0; n_pick = 0; turns = set(); lastT = None; perm = 0
    for i in range(len(fr)):
        ch, at = fr.chars[i], fr.attrs[i]
        cur = screen.is_curses(ch, at)
        segs = []
        for r in range(ch.shape[0]):
            segs += [s for c0, s in screen.segments(ch, at, r) if c0 < 82 or not cur]
        heads = sum(1 for s in segs if hdr.match(s.strip()) or hdr.match(s))
        items = sum(1 for s in segs if (item_cur if cur else item_tty).match(s.strip()))
        if heads >= 2 and items >= 3: n_inv += 1
        if cur and ch.shape[1] > 82:
            right = [screen.segments(ch, at, r) for r in range(1, 4)]
            if any(any(c0 >= 82 and (hdr.match(s.strip()) or item_cur.match(s.strip())) for c0, s in rs) for rs in right): perm += 1
    print('%-44s frames %6d  inventory-menu frames %5d (%.1f%%)  perm_invent frames %.1f%%' % (os.path.basename(p)[:44], len(fr), n_inv, 100 * n_inv / len(fr), 100 * perm / len(fr)))
