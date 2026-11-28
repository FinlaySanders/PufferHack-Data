#!/usr/bin/env python3
# Debug view: messages/windows of a corpus game in a frame range, with the tracker's and the truth's item at letters L.
#   python tools/trk_debug.py data/corpus/early tr_g078345 --keys 380-410 --letters a
import argparse, gzip, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tracker import frames as F
from tracker.state import track


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('name')
    ap.add_argument('--keys')
    ap.add_argument('--frames')
    ap.add_argument('--letters', default='')
    ap.add_argument('--props', default='')
    a = ap.parse_args()
    states = []
    with gzip.open(os.path.join(a.dir, a.name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            states.append(json.loads(ln))
    if a.keys:
        k0, k1 = map(int, a.keys.split('-'))
        fs = [s['frame'] for s in states if k0 <= s['k'] <= k1]
        f0, f1 = min(fs), max(fs)
    else:
        f0, f1 = map(int, a.frames.split('-'))
    g = F.process(os.path.join(a.dir, a.name + '.nao.ttyrec.bz2'))
    by_f = {}
    for s in states:
        by_f.setdefault(s['frame'], []).append(s)
    out = []

    def on_frame(fa, fb, tr):
        for f in range(max(fa, f0), min(fb, f1) + 1):
            for s in by_f.get(f, []):
                ti = {it['let']: it['text'] for it in s['inv']}
                line = 'F%-6d k=%-5d T%-5d %-7s key=%-4s ' % (f, s['k'], s['turn'], s['wait'], s['key'])
                for l in a.letters:
                    it = tr.inv.get(l)
                    line += ' | %s: true=%r trk=%r(%s,%s)' % (l, ti.get(l), it and it.get('t'), it and it.get('k'), it and it.get('why'))
                for p in a.props.split(',') if a.props else []:
                    line += ' | %s true=%s trk=%s' % (p, p in s['props'] and s['props'][p]['active'], tr.props.rows_dict().get(p))
                out.append((f, 1, line))
    track(g, on_frame=on_frame)
    for m in g.messages:
        if f0 <= m['f'] <= f1:
            out.append((m['f'], 0, '        msg F%-6d %s%s' % (m['f'], m['text'], ' [More]' if m.get('more') else '')))
    for w in g.windows:
        if f0 <= w['f'] <= f1:
            out.append((w['f'], 0, '        win F%-6d %s %r %s' % (w['f'], w['kind'], w['title'], [(x.get('letter'), x.get('text') or x.get('line')) for x in w['items']][:12])))
    out.sort(key=lambda x: (x[0], x[1]))
    for _, _, l in out:
        print(l[:400])


if __name__ == '__main__':
    main()
