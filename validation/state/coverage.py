#!/usr/bin/env python3
"""Which catalogue entries (tracker/catalog.json) occur in real message streams and whether the state tracker acts on
them: per entry, messages matched, messages a tracker rule handled. Inputs: the 9 local NAO ttyrecs, the tty samples
and a sample of the ground-truth corpus.  python validation/state/coverage.py [--out validation/results/state/coverage.json]"""
import argparse, collections, glob, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
os.environ.setdefault('OMP_NUM_THREADS', '1')
from catalog_match import Catalog
from tracker import frames as F, state as S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'validation/results/state/coverage.json'))
    a = ap.parse_args()
    cat = Catalog()
    ent = {e['id']: e for e, _ in cat.entries}
    files = sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/recordings/*.ttyrec.bz2'))
    files += sorted(glob.glob(os.path.join(ROOT, 'data/samples/*.ttyrec.bz2')))
    files += sorted(glob.glob(os.path.join(ROOT, 'data/corpus/mid/*.nao.ttyrec.bz2')))[::10]
    files += sorted(glob.glob(os.path.join(ROOT, 'data/corpus/late/*.nao.ttyrec.bz2')))[::40]
    hit = collections.Counter()
    handled = collections.Counter()
    by = collections.defaultdict(collections.Counter)
    tags = collections.Counter()
    nmsg = 0
    orig = S.Tracker.on_message

    def wrap(self, m, nxt):
        tag = orig(self, m, nxt)
        m['_tag'] = tag
        return tag
    S.Tracker.on_message = wrap
    for p in files:
        g = F.process(p)
        S.track(g)
        for m in g.messages:
            nmsg += 1
            tags[m.get('_tag') or 'none'] += 1
            for eid, _ in cat.match(m['text']):
                hit[eid] += 1
                if m.get('_tag'):
                    handled[eid] += 1
                    by[eid][m['_tag']] += 1
    rows = []
    for eid, n in hit.most_common():
        e = ent[eid]
        rows.append({'id': eid, 'cat': e['cat'], 'event': e['event'], 'effect': e.get('effect'), 'matched': n,
                     'handled': handled[eid], 'by': dict(by[eid].most_common(3))})
    out = {'files': len(files), 'messages': nmsg, 'tags': dict(tags.most_common()), 'entries_seen': len(hit),
           'entries_handled': sum(1 for r in rows if r['handled']), 'entries': rows}
    json.dump(out, open(a.out, 'w'), indent=1)
    print('files %d messages %d; catalogue entries seen %d, acted on %d' % (len(files), nmsg, len(hit), out['entries_handled']))
    print('unhandled entries with an effect, by frequency:')
    for r in rows:
        if r['handled'] < 0.5 * r['matched'] and r['effect'] and r['effect'] != {'op': 'none'}:
            print('  %-28s %-10s %-20s %6d/%-6d %s' % (r['id'], r['cat'], r['event'], r['handled'], r['matched'], json.dumps(r['effect'])[:80]))


if __name__ == '__main__':
    main()
