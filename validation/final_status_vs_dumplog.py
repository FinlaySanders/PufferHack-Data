import sys, json
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker import screen, dumplog
D = '/puffertank/experiments/nld-nao-route-20261006/dumplogs/'
keys = ('loc', 'gold', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp', 'hd', 'turn', 'st', 'dx', 'co', 'in_', 'wi', 'ch', 'align')
for r in json.load(open('/puffertank/experiments/nh-tracker-20261105/data/local_pairs.json')):
    if not r['complete']: continue
    d = dumplog.load(D + r['dumplog'])
    ds = screen.parse_status(*d['status'])
    ts = r['final_status']
    diff = {k: (ts.get(k), ds.get(k)) for k in keys if ts.get(k) != ds.get(k)}
    print(r['ttyrec'][:34], 'fields equal %d/%d' % (sum(ts.get(k) == ds.get(k) for k in keys), len(keys)), 'diff', diff)
