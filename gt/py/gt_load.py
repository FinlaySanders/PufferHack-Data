# gt_load.py: reading a corpus game the way the tracker's scorer will. Example:
#   from gt.py.gt_load import Game
#   g = Game('/puffertank/experiments/nh-tracker-20261105/data/corpus/late', 's203_0000')
#   fr = g.frames()                      # tracker decoder over NAME.nao.ttyrec.bz2 (settled frames, 24x80)
#   for j in range(len(fr)): s = g.state_at_frame(j)   # exact player state shown on settled frame j (None before the game)
#   g.per_turn()                         # one command-prompt state per game turn
#   python gt_load.py DIR NAME [FRAME]   prints the frame's screen and the state's headline
import bisect, gzip, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))


class Game:
    def __init__(self, d, name):
        self.dir, self.name = d, name
        with gzip.open(os.path.join(d, name + '.state.jsonl.gz'), 'rt') as f:
            self.header = json.loads(f.readline())
            self.states = [json.loads(l) for l in f]
        self._recs = [s['rec'] for s in self.states]

    def frames(self):
        from tracker.ttyrec import decode
        self.fr = decode(os.path.join(self.dir, self.name + '.nao.ttyrec.bz2'), rows=24, cols=80)
        return self.fr

    def state_at_rec(self, r):
        """the state on screen after v1 record r: the last state whose display record is <= r"""
        i = bisect.bisect_right(self._recs, r) - 1
        return self.states[i] if i >= 0 else None

    def state_at_frame(self, j):
        return self.state_at_rec(int(self.fr.rec[j]))

    def per_turn(self):
        """one settled state per game turn: the first command-prompt state at each turn value"""
        out, seen = [], set()
        for s in self.states:
            if s['wait'] == 'cmd' and s['turn'] not in seen:
                seen.add(s['turn'])
                out.append(s)
        return out

    def state_at_key(self, k):
        """the state after key k (k = -1: after the game started)"""
        ks = [s['k'] for s in self.states]
        i = bisect.bisect_right(ks, k) - 1
        return self.states[i] if i >= 0 else None


if __name__ == '__main__':
    g = Game(sys.argv[1], sys.argv[2])
    fr = g.frames()
    j = int(sys.argv[3]) if len(sys.argv) > 3 else len(fr) - 1
    print('\n'.join(l.rstrip() for l in fr.text(j)))
    s = g.state_at_frame(j)
    h = s['hero']
    print('frame %d rec %d -> state k=%d turn=%d wait=%s | %s %s XL%d HP%d/%d AC%s Dlvl%d %s | %d items, %d active properties'
          % (j, fr.rec[j], s['k'], s['turn'], s['wait'], h['role'], h['race'], h['xl'], h['hp'], h['hpmax'], h['ac'],
             h['dlevel'], h['branch'], len(s['inv']), sum(1 for p in s['props'].values() if p['active'])))
