# health_points.py T.jsonl.gz: the health flags, alignment, prayer and genocides at the snapshot points start states come from
import sys, json, gzip, collections, statistics
C = collections.Counter
rows = collections.defaultdict(list)
for ln in gzip.open(sys.argv[1], 'rt'):
    g = json.loads(ln)
    if 'err' in g:
        continue
    for s in g['snaps']:
        if s['pt'] in ('special', 'branch', 'end') or (s['pt'] == 'turn' and s['pv'] in (5000, 20000)):
            rows[(s['pt'], str(s['pv']))].append(s)
print(f"{'point':22s} {'n':>4s}  no-list  stale>1000  bag-count  angry  unsettled  any-flag  usable |  prayer=0  median>0  record<20  genocides>0")
for k in sorted(rows, key=lambda k: -len(rows[k])):
    R = rows[k]
    if len(R) < 60:
        continue
    n = len(R)
    f = lambda name: 100 * sum(1 for s in R if name in s['health']['flags']) / n
    stale = 100 * sum(1 for s in R if s['health']['stale'] is not None and s['health']['stale'] > 1000) / n
    anyf = 100 * sum(1 for s in R if s['health']['flags']) / n
    use = 100 * sum(1 for s in R if not s['health']['flags'] and s['health']['stale'] is not None and s['health']['stale'] <= 1000) / n
    pr = [s['prayer'] for s in R if isinstance(s.get('prayer'), int)]
    pos = [p for p in pr if p > 0]
    rec = [s['record'] for s in R if isinstance(s.get('record'), int)]
    print(f"{k[0] + ':' + k[1]:22s} {n:4d}  {f('no listing'):6.1f}%  {stale:9.1f}%  {f('bag count'):8.1f}%  {f('god angry'):4.1f}%  {f('alignment unsettled'):8.1f}%  {anyf:7.1f}%  {use:5.1f}% |"
          f"  {100 * sum(1 for p in pr if p == 0) / max(1, len(pr)):6.1f}%  {statistics.median(pos) if pos else 0:8.0f}  {100 * sum(1 for r in rec if r < 20) / max(1, len(rec)):8.1f}%"
          f"  {100 * sum(1 for s in R if s.get('genocided')) / n:10.1f}%")
