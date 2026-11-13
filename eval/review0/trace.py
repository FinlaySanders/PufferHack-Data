"""trace every inventory change of the tracker with the triggering event: python trace.py GAME [--wizard] [--version V]"""
import sys, json, argparse
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import state as S
from tracker import frames as F

def snap(tr):
    return {l: (it.get('t'), it.get('q'), tuple(it.get('w') or ()), it.get('k'), it.get('why')) for l, it in tr.inv.items()}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path'); ap.add_argument('--wizard', action='store_true'); ap.add_argument('--version')
    ap.add_argument('--hero')
    a = ap.parse_args()
    out = []
    orig = {n: getattr(S.Tracker, n) for n in ('on_message', 'on_window', 'on_panel', 'on_status')}
    def wrap(n):
        f = orig[n]
        def g(self, x, *args):
            b = snap(self)
            r = f(self, x, *args)
            aa = snap(self)
            if b != aa:
                desc = x.get('text') if n == 'on_message' else (('%s %r p%s/%s' % (x.get('kind'), x.get('title'), x.get('page'), x.get('npages'))) if n == 'on_window' else n)
                ch = []
                for l in sorted(set(b) | set(aa), key=lambda c: S.LETORD.get(c, 99)):
                    if b.get(l) != aa.get(l):
                        ch.append('%s: %s -> %s' % (l, b.get(l) and b[l][:2], (aa[l][0], aa[l][1], aa[l][3], aa[l][4]) if aa.get(l) else 'GONE:' + str((self.recent_removed.get(l) or {}).get('rwhy'))))
                out.append('F%-6d T%-6s %-8s %s\n      %s' % (self.f, self.turn, n[3:], (desc or '')[:150], '\n      '.join(ch)))
            return r
        return g
    for n in orig:
        setattr(S.Tracker, n, wrap(n))
    hero = json.loads(a.hero) if a.hero else None
    tl = S.track(a.path, wizard=a.wizard, version=a.version, hero=hero)
    for l in out:
        print(l)
main()
