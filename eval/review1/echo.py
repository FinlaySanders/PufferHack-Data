import sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import frames as F, state as TS
R = '/puffertank/experiments/nh-tracker-20261105/data/samples/'
for n in ('tmrykr-2011-01-01.11:40:05.ttyrec.bz2', 'MonMon-2018-05-31.12:19:02.ttyrec.bz2', 'caymanjim-2020-02-20.18:52:50.ttyrec.bz2', 'needler-2019-09-16.16:37:55.ttyrec.bz2', 'DaveT-2021-12-17.02:35:48.ttyrec.bz2'):
    g = F.process(R + n)
    for m in g.messages:
        if m['text'].startswith('Do you want') and ('possessions' in m['text'] or 'what you had' in m['text']):
            t = m['text']
            called = bool(m.get('prompt') or t.endswith(']') or TS._GETOBJ.match(t))
            arms = called and t.startswith('Do you want your possessions identified?')
            print('%-14s f=%d prompt=%s typed=%s _prompt called=%s arms dywypi=%s %r' % (n[:14], m['f'], m.get('prompt'), m.get('typed'), called, arms, t))
