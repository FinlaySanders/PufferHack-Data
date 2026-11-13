import sys, collections, json
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import state as S
cnt = collections.Counter()
orig = S.Tracker.resolve_sel
def rs(self, text, how, xname=False):
    if self.sel is not None and not self.sel.get('letter'):
        hits, _ = self.find(text, self.sel['cands'], xname=xname)
        cnt[(how, 'xname' if xname else 'full', min(len(hits), 2))] += 1
    return orig(self, text, how, xname)
S.Tracker.resolve_sel = rs
for p in sys.argv[1:]:
    S.track(p, wizard='/late/' in p)
print(json.dumps({'|'.join(map(str, k)): v for k, v in cnt.items()}))
