# trajectory.py: a game's trajectory as ctrack/phtrack writes it (schema 2), the hero's state at every step of its
# recordings, one gzipped JSON line per step holding only what changed. Line 1: {'schema', the game's fields, 'tracker'}.
# A step line: 'turn', 's' (recording session) and 'f' (frame in it) when they change, each changed part of the state
# ('stats' holds the changed stats, null: gone), and at a profile point 'marks' [[kind, value]] and 'health' (how far to
# trust the state: stale, bag_shown, bag_mis, flags).
#   read(path) -> the game's fields, then (marks, state) per step   at(path, kind, value)
import gzip, json
SCHEMA = 2


def read(path):
    """the game's fields, then (marks, state) per step; each state is a new dict whose parts are shared with the last;
    'health' only at the steps with marks"""
    with gzip.open(path, 'rt') as f:
        head = json.loads(f.readline())
        assert head.pop('schema') == SCHEMA, path
        yield head
        cur = {}
        for line in f:
            d = json.loads(line)
            marks = [tuple(m) for m in d.pop('marks', ())]
            health = d.pop('health', None)
            cur = dict(cur)
            cur.pop('health', None)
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
            if health is not None:
                cur['health'] = health
            yield marks, cur


def at(path, kind, value):
    """the snapshot record at a profile point (None: the game never reached it)"""
    it = read(path)
    game = next(it)
    for marks, st in it:
        if (kind, value) in marks:
            return {**game, 'pt': kind, 'pv': value, **st}
