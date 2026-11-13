"""tracker inventory (and truth if a corpus game) at frame F: python at.py PATH F [letters]"""
import sys, os, gzip, json
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.state import track
path, F = sys.argv[1], int(sys.argv[2])
lets = sys.argv[3] if len(sys.argv) > 3 else None
out = {}
def on_frame(f0, f1, tr):
    if f0 <= F <= f1:
        out['inv'] = {l: (it.get('t'), it.get('q'), it.get('k'), it.get('why'), it.get('u')) for l, it in tr.inv.items()}
        out['sel'] = {k: v for k, v in (tr.sel or {}).items() if k != 'removed'}
        out['pending'] = len(tr.pending)
track(path, on_frame=on_frame, wizard='/late/' in path)
st = path.replace('.nao.ttyrec.bz2', '.state.jsonl.gz')
truth = {}
if os.path.exists(st):
    with gzip.open(st, 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s['frame'] <= F:
                truth = {i['let']: i['text'] for i in s['inv']}
for l in sorted(set(out.get('inv', {})) | set(truth)):
    if lets and l not in lets:
        continue
    print(l, 'trk=', out['inv'].get(l), '| true=', truth.get(l))
print('sel', out.get('sel'), 'pending', out.get('pending'))
