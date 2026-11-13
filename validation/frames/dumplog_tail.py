# dumplog_tail.py: the message stream of the complete local NAO games vs the dumplog's "Latest messages" (the last
# DUMPLOG_MSG_COUNT plines, pline.c dumplogmsg), aligned with difflib against the tracker's last 150 messages
# (whitespace-normalised). The dumplog is written before Norep and msgtype=hide filtering (pline.c vpline, DUMPLOG
# hook), so repeats the game never showed are expected to stay unmatched.
import difflib, json, os, re, sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.frames import process

R = '/puffertank/experiments/nld-nao-route-20261006/'
GAMES = [('StellaSchnella-2021-03-10.19:07:40', 'StellaSchnella-1615403260.nh366.txt'),
         ('TouGDQ-2021-02-16.20:32:28', 'TouGDQ-1613507548.nh366.txt'),
         ('ValkGDQ-2021-01-15.00:56:59', 'ValkGDQ-1610672219.nh366.txt'),
         ('WizGDQ-2021-01-31.03:40:51', 'WizGDQ-1612064451.nh366.txt'),
         ('aoei-2021-03-14.19:12:06', 'aoei-1615749126.nh366.txt')]


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def latest(path):
    lines = open(path, encoding='latin-1').read().splitlines()
    k = next(i for i, l in enumerate(lines) if l.strip() == 'Latest messages:')
    out = []
    for l in lines[k + 1:]:
        if not l.startswith(' '):
            break
        out.append(l[1:])
    return out


def main():
    tot = ok = 0
    rep = {}
    for rec, dl in GAMES:
        g = process(R + 'recordings/' + rec + '.ttyrec.bz2')
        want = [norm(x) for x in latest(R + 'dumplogs/' + dl) if norm(x)]
        have = [norm(m['text']) for m in g.messages[-150:]]
        have = ['#' if h.startswith('# ') else h for h in have]  # the dumplog keeps the '#' prompt, not the typed command
        sm = difflib.SequenceMatcher(None, want, have, autojunk=False)
        found = sum(n for _, _, n in sm.get_matching_blocks())
        miss = [want[i] for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag in ('delete', 'replace') for i in range(i1, i2)]
        tot += len(want)
        ok += found
        rep[rec] = {'dumplog_msgs': len(want), 'matched': found, 'unmatched': miss, 'ui': g.meta['interface'], 'sec': g.meta['sec']}
        print(rec, g.meta['interface'], len(want), found, miss)
    print('TOTAL', tot, ok)
    if len(sys.argv) > 1:
        json.dump(rep, open(sys.argv[1], 'w'), indent=1)


if __name__ == '__main__':
    main()
