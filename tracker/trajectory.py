# trajectory.py: a game's canonical trajectory, the hero's state at every step of the recording (snap.states at every turn
# row), one gzipped JSON line per step holding only what changed. Line 1: {'schema', the game's fields}. A step line:
# 'turn', 's' (recording session) and 'f' (frame in it) when they change, 'marks' [[kind, value]] if the step is a
# profile point (snap.points), and each changed part of the state; 'stats' holds the changed stats (null: gone).
#   write(tl, game, path)   read(path) -> the game's fields, then one full state per step   at(path, kind, value)
# A state read back has the fields of a snapshot record (snap.snapshots), so library.spec takes it
import gzip, json
from . import snap
SCHEMA = 1


def write(tl, game, path, final=None):
    rows = [r for r in tl.rows if r.get('type', 'turn') == 'turn']
    last, n = {}, 0
    with gzip.open(path, 'wt') as o:
        o.write(json.dumps({'schema': SCHEMA, **game}, separators=(',', ':')) + '\n')
        for r, (marks, st) in zip(rows, snap.states(tl, game, final, every=True)):
            st['f'] = r.get('f')
            del st['health']  # derived on read (snap.health)
            d = {}
            for k, v in st.items():
                if k == 'stats':
                    old = last.get(k) or {}
                    ch = {a: b for a, b in v.items() if old.get(a) != b}
                    ch.update({a: None for a in old if a not in v})
                    if ch:
                        d[k] = ch
                elif k not in last or last[k] != v:
                    d[k] = v
            if marks:
                d['marks'] = [list(m) for m in marks]
            last = st
            o.write(json.dumps(d, separators=(',', ':')) + '\n')
            n += 1
    return n


def read(path, health=True):
    """the game's fields, then (marks, state) per step; each state is a new dict whose parts are shared with the last.
    health: at every step, else only at the steps with marks"""
    with gzip.open(path, 'rt') as f:
        head = json.loads(f.readline())
        assert head.pop('schema') == SCHEMA
        yield head
        cur = {}
        for line in f:
            d = json.loads(line)
            marks = [tuple(m) for m in d.pop('marks', ())]
            cur = dict(cur)
            for k, v in d.items():
                if k == 'stats':
                    s = dict(cur.get(k) or {})
                    for a, b in v.items():
                        if b is None:
                            s.pop(a, None)
                        else:
                            s[a] = b
                    cur[k] = s
                else:
                    cur[k] = v
            if health or marks:
                cur['health'] = snap.health(cur)
            yield marks, cur


def at(path, kind, value):
    """the snapshot record at a profile point (None: the game never reached it)"""
    it = read(path, health=False)
    game = next(it)
    for marks, st in it:
        if (kind, value) in marks:
            return {**game, 'pt': kind, 'pv': value, **st}
