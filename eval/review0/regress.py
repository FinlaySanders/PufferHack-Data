"""ground-truth regressions: letters correct at one command state and wrong at the next; records the tracker's why
and the messages between. python regress.py DIR NAME -> json lines"""
import gzip, json, os, sys, bisect
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import doname as D, frames as F
from tracker.state import track

def main(d, name):
    states = []
    with gzip.open(os.path.join(d, name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s['wait'] == 'cmd' and not s.get('wiz'):
                states.append(s)
    g = F.process(os.path.join(d, name + '.nao.ttyrec.bz2'))
    frames = [s['frame'] for s in states]
    pos = [0]
    prev = {}
    prevk = {}
    out = []
    ms = g.messages
    fs = [m['f'] for m in ms]
    lastf = [0]
    def on_frame(f0, f1, tr):
        i = pos[0]
        while i < len(frames) and frames[i] < f0:
            i += 1
        while i < len(frames) and frames[i] <= f1:
            s = states[i]
            ti = {it['let']: it for it in s['inv']}
            cur = {}
            for l in set(ti) | set(tr.inv):
                t = ti.get(l)
                k = tr.inv.get(l)
                if t is None and k is None:
                    continue
                st = {}
                st['present'] = (t is None) == (k is None)
                if t is not None and k is not None:
                    st['quan'] = k.get('q') == t['quan']
                    st['text'] = k.get('t') == D.strip_article(t['text'])
                    st['worn'] = sorted(k.get('w') or []) == sorted(t.get('worn') or [])
                cur[l] = st
                p = prev.get(l)
                if p:
                    for fld, ok in st.items():
                        if p.get(fld) and not ok:
                            j0 = bisect.bisect_right(fs, lastf[0]); j1 = bisect.bisect_right(fs, s['frame'])
                            out.append({'game': name, 'f': s['frame'], 'turn': s['turn'], 'l': l, 'field': fld,
                                        'true': t and t['text'], 'true_q': t and t['quan'], 'trk': k and k.get('t'), 'trk_q': k and k.get('q'),
                                        'prev': p, 'chg': prevk.get(l) != ((k.get('t'), k.get('q'), tuple(k.get('w') or ())) if k else None), 'why': (k and k.get('why')) or ((tr.recent_removed.get(l) or {}).get('rwhy')),
                                        'msgs': [ms[j]['text'] for j in range(max(j0, j1 - 8), j1)]})
            prev.clear(); prev.update(cur)
            prevk.clear(); prevk.update({l: (it.get('t'), it.get('q'), tuple(it.get('w') or ())) for l, it in tr.inv.items()})
            lastf[0] = s['frame']
            i += 1
        pos[0] = i
    track(g, on_frame=on_frame, wizard=os.path.basename(d.rstrip('/')) == 'late')
    for x in out:
        print(json.dumps(x))

main(sys.argv[1], sys.argv[2])
