# scr_dbg.py GID S F...: the settled screen of session S at each frame F
import os, sys, json, glob, bz2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker.ttyrec import iter_frames
gid, S, want = sys.argv[1], int(sys.argv[2]), set(map(int, sys.argv[3:]))
buf = bz2.decompress(open(sorted(glob.glob(f'{P}/scratch/games/{gid}/*.ttyrec.bz2'))[S], 'rb').read())
fi = 0
for fr in iter_frames(buf, 'settled', 5.0, None, None, chunk=256, planes=(True, True, False, False)):
    for k in range(len(fr)):
        if fi in want:
            print(f'---- frame {fi} ({fr.chars[k].shape})')
            for row in fr.chars[k]:
                ln = ''.join(chr(c) if 32 <= c < 0x110000 else ' ' for c in row).rstrip()
                print('|' + ln)
        fi += 1
    if fi > max(want): break
