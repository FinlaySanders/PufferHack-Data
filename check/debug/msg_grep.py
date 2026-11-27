# msg_grep.py GID REGEX [CONTEXT]: the messages of a game matching REGEX, as (session, turn, frame, text)
import os, sys, json, glob, bz2, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'pipeline')); import paths
P = paths.DATA
from tracker import frames as F
gid, rx = sys.argv[1], re.compile(sys.argv[2])
ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 0
gd = f'{P}/scratch/games/{gid}'
g = json.load(open(f'{gd}/game.json'))
for s, f in enumerate(sorted(glob.glob(f'{gd}/*.ttyrec.bz2'))):
    gg = F.process(bz2.decompress(open(f, 'rb').read()))
    ta = gg.frames['turn']; ms = gg.messages
    hit = [i for i, m in enumerate(ms) if rx.search(m['text'])]
    show = sorted({j for i in hit for j in range(max(0, i - ctx), min(len(ms), i + ctx + 1))})
    for j in show:
        m = ms[j]
        print(s, int(ta[m['f']]) if m['f'] < len(ta) else None, m['f'], ('* ' if j in hit else '  ') + m['text'][:int(os.environ.get('W', 200))])
