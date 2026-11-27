# box_dbg.py GID S F...: boxes and the curses layout the frame layer would read from frame F alone
import os, sys, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker import frames as F
from tracker.ttyrec import iter_frames
import numpy as np
gid, S, want = sys.argv[1], int(sys.argv[2]), set(map(int, sys.argv[3:]))
buf = bz2.decompress(open(sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'))[S], 'rb').read())
fi = 0
for fr in iter_frames(buf, 'settled', 5.0, None, None, chunk=256, planes=(True, True, False, False), touch=True):
    for k in range(len(fr)):
        if fi in want:
            scr = F.Screen(fr.chars[k], fr.attrs[k], fr.cursor[k], fr.tmin[k], fr.tscr[k], fr.tmax[k], int(fr.events[k]))
            boxes = F.find_boxes(scr.ch, scr.at)
            lay = F.CursesLayout(scr, boxes)
            print(fi, 'boxes', boxes)
            print('   msg', lay.msg, 'map', lay.map, 'status', lay.status, 'inv', lay.inv, 'valid', lay.valid())
        fi += 1
    if fi > max(want): break
