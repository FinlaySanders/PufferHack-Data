# rerun_norow.py [WORKERS]: games a part's run (an older tracker) tracked with no rows or to < 95% of their xlog turns (status
# layouts read only since d428279) are re-tracked with the current tracker, reading only their ttyrecs from the remote NLD-NAO zip (HTTP range requests; the local
# zip when still on disk). Output: out/snap/PART_fix/, out/quality/PART_fix.jsonl.gz, out/done/PART_fix. A game's fix records
# replace its original ones (aggregate.py / acc_human.py drop originals whose gameid is in a fix quality file).
import io, os, sys, json, gzip, glob, time, zipfile, sqlite3, urllib.request, multiprocessing as mp
sys.path.insert(0, os.path.dirname(__file__))
import assemble, run_part, snap

P = assemble.P
URL = 'https://dl.fbaipublicfiles.com/nld/nld-nao/{}.zip'


class RangeFile(io.RawIOBase):
    """a seekable read-only file over HTTP range requests, with 4 MB block caching"""
    BS = 4 << 20

    def __init__(self, url):
        self.url, self.pos, self.cache = url, 0, {}
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=60) as r:
            self.size = int(r.headers['Content-Length'])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _block(self, b):
        if b not in self.cache:
            lo, hi = b * self.BS, min(self.size, (b + 1) * self.BS) - 1
            for attempt in range(5):
                try:
                    req = urllib.request.Request(self.url, headers={'Range': f'bytes={lo}-{hi}'})
                    with urllib.request.urlopen(req, timeout=120) as r:
                        self.cache[b] = r.read()
                    break
                except Exception:
                    time.sleep(2 + 3 * attempt)
            else:
                raise IOError(f'range read failed {self.url} {lo}-{hi}')
            if len(self.cache) > 64:
                self.cache.pop(next(iter(self.cache)))
        return self.cache[b]

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos))
        out = bytearray()
        while n > 0:
            b, o = divmod(self.pos, self.BS)
            chunk = self._block(b)[o:o + n]
            out += chunk
            self.pos += len(chunk); n -= len(chunk)
        return bytes(out)

    def readinto(self, buf):
        d = self.read(len(buf))
        buf[:len(d)] = d
        return len(d)


def open_part(part):
    local = f'{P}/data/{part}.zip'
    return zipfile.ZipFile(local if os.path.exists(local) else RangeFile(URL.format(part)))


def fix_part(part, workers):
    run = part + '_fix'
    if os.path.exists(f'{P}/out/done/{run}'):
        return
    Q = [json.loads(l) for l in gzip.open(f'{P}/out/quality/{part}.jsonl.gz', 'rt')]
    cur = run_part.tracker_version()
    ids = {q['gameid'] for q in Q if 'error' not in q and q.get('tracker', '').split('-')[0] != cur and
           (q.get('rows') == 0 or (q.get('last_turn') is not None and q['turns_xlog'] > 50 and q['last_turn'] < 0.95 * q['turns_xlog']))}
    if not ids:
        open(f'{P}/out/done/{run}', 'w').write(json.dumps({'games': 0}) + '\n'); return
    z = open_part(part)
    names = [n for n in z.namelist() if n.endswith('.ttyrec.bz2')]
    by = {}
    for n in names:
        by.setdefault(n.split('/')[-2].lower(), []).append(n)
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row; bl = assemble.blacklist()
    tmp = f'{P}/scratch/fix_{part}'; os.makedirs(tmp, exist_ok=True)
    jobs = []
    for gid in sorted(ids):
        g = dict(con.execute('SELECT * FROM games WHERE gameid=?', (gid,)).fetchone())
        pl = g['name'].lower()
        mem = dict(assemble.games_for(pl, by.get(pl, []), con, bl)).get(gid)
        if not mem:
            continue
        g['w'] = run_part.sample_weight(g, 0.25)
        paths = []
        for i, m in enumerate(mem):
            p = f'{tmp}/{gid}_{i:02d}.ttyrec.bz2'
            if not os.path.exists(p):
                with open(p + '.t', 'wb') as f:
                    f.write(z.read(m))
                os.rename(p + '.t', p)
            paths.append(p)
        jobs.append((g, paths))
    print(f'{part}: {len(jobs)} of {len(ids)} no-row games fetched', flush=True)
    for d in ('snap/' + run, 'quality'):
        os.makedirs(f'{P}/out/{d}', exist_ok=True)
    tv = run_part.tracker_version()
    o = gzip.open(f'{P}/out/snap/{run}/w00.jsonl.gz', 'wt'); qf = gzip.open(f'{P}/out/quality/{run}.jsonl.gz', 'wt')
    n = ns = err = 0
    with mp.Pool(workers, initializer=os.nice, initargs=(10,)) as pool:
        for snaps, q, _ in pool.imap_unordered(run_part.work, [(g, [(None, p) for p in paths], False) for g, paths in jobs]):
            q['tracker'] = tv; q['fix'] = 1
            for s in snaps:
                s['tracker'] = tv
                o.write(json.dumps(s, separators=(',', ':')) + '\n')
            qf.write(json.dumps(q, separators=(',', ':')) + '\n')
            n += 1; ns += len(snaps); err += 'error' in q
    o.close(); qf.close()
    for p in glob.glob(f'{tmp}/*'):
        os.remove(p)
    os.rmdir(tmp)
    open(f'{P}/out/done/{run}', 'w').write(json.dumps({'games': n, 'snapshots': ns, 'errors': err, 'tracker': tv}) + '\n')
    print(f'{part}: re-tracked {n}, {ns} snapshots, {err} errors', flush=True)


if __name__ == '__main__':
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    for d in sorted(glob.glob(f'{P}/out/done/nld-nao-dir-??')):
        fix_part(os.path.basename(d), workers)
