"""(copy of eval/review0/disco_check.py; TRACKER_ROOT selects the tracker) every identification the tracker learns (learn_type, _learn_rename, discoveries) checked against the game's own
object table: python disco_check.py DIR NAME"""
import gzip, json, os, sys
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from tracker import state as S, doname as D
d, name = sys.argv[1], sys.argv[2]
with gzip.open(os.path.join(d, name + '.state.jsonl.gz'), 'rt') as f:
    hdr = json.loads(f.readline())
objs = hdr['objects']
def truth(ap, nm):
    # objects whose (shuffled) desc renders to this appearance
    want = D.objdata()
    cands = want['by_desc'].get(D.singular(ap)) or []
    names = {D.full_name(x) for x in cands}
    # game table: otyp -> desc
    res = []
    for o in objs:
        if o.get('desc') is None or not o.get('name'):
            continue
        CL = {'weapon': ')', 'armor': '[', 'ring': '=', 'amulet': '"', 'tool': '(', 'food': '%', 'potion': '!', 'scroll': '?', 'spellbook': '+', 'wand': '/', 'gem': '*', 'rock': '`'}
        x = next((y for y in want['objects'] if y.get('name') == o['name'] and y.get('cls') == CL.get(o['class']) and y['desc'] is not None), None)
        if x is None:
            continue
        xx = dict(x); xx['desc'] = o['desc']
        if D.desc_name(xx) == D.singular(ap):
            res.append(D.full_name(x))
    return res
events = []
orig_lr, orig_lt = S.Tracker._learn_rename, S.Tracker.learn_type
def lr(self, old, new):
    before = dict(self.disco)
    orig_lr(self, old, new)
    for k, v in self.disco.items():
        if before.get(k) != v:
            events.append(('rename', self.f, self.turn, k, v[0], old.get('t'), new.get('t'), new['l']))
def lt(self, ap, nm, why):
    before = dict(self.disco)
    orig_lt(self, ap, nm, why)
    for k, v in self.disco.items():
        if before.get(k) != v:
            events.append(('learn:' + why, self.f, self.turn, k, v[0], None, None, None))
S.Tracker._learn_rename = lr
S.Tracker.learn_type = lt
S.track(os.path.join(d, name + '.nao.ttyrec.bz2'), wizard=os.path.basename(d.rstrip('/')) == 'late')
for e in events:
    tr_ = truth(e[3], e[4])
    ok = D.singular(e[4]) in tr_ or e[4] in tr_
    print(json.dumps({'game': name, 'how': e[0], 'f': e[1], 'turn': e[2], 'ap': e[3], 'name': e[4], 'truth': tr_, 'ok': ok, 'old': e[5], 'new': e[6], 'l': e[7]}))
