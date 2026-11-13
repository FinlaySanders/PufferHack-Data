import sys, glob, os, re
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.ttyrec import *
R = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
for name in ('StellaSchnella', 'TouGDQ', 'ValkGDQ-2021-01-15', 'WizGDQ', 'aoei-2021-03-14'):
    p = glob.glob(R + name + '*.bz2')[0]
    fr = decode(p, planes=(True, True, False, False))
    i0 = None
    for i in range(len(fr) - 1, max(0, len(fr) - 400), -1):
        if 'possessions identified' in '\n'.join(fr.text(i)): i0 = i; break
    tags = []
    for i in range((i0 or len(fr) - 30), len(fr)):
        t = '\n'.join(screen_text(fr.chars[i], fr.attrs[i], unicode=False))
        for k in ('possessions identified', 'Weapons', 'Contents of', 'attributes', 'Final Attributes', 'vanquished', 'genocided', 'conduct', 'Voluntary', 'dungeon overview', 'Goodbye', 'Farvel', 'went to your reward', 'Be seeing'):
            if k in t and (not tags or tags[-1] != k): tags.append(k)
    print(os.path.basename(p)[:30], 'DYWYPI frame', i0, 'of', len(fr), 'sequence:', tags)
