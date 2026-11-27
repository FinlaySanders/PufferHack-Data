# stream.py: all 40 NLD-NAO parts in order. Part i is processed with part i-1 as a second source (players split across the
# boundary get all their files) and skipping players that also appear in part i+1 (they are done in run i+1). At most three
# parts on disk (i-1, i, i+1); part i-1 is deleted once run i is done. Keeps >= 60 GB free. Resumable (done markers).
import os, sys, json, time, shutil, subprocess, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import assemble

P = assemble.P
URL = 'https://dl.fbaipublicfiles.com/nld/nld-nao/nld-nao-dir-{}.zip'
PARTS = [a + b for a in 'ab' for b in 'abcdefghijklmnopqrstuvwxyz'][:40]
PY = sys.executable
MIN_FREE = 60e9


def log(msg):
    line = f"{time.strftime('%m-%d %H:%M:%S', time.gmtime())} {msg}"
    print(line, flush=True)
    with open(f'{P}/logs/stream.log', 'a') as f:
        f.write(line + '\n')


def zpath(p):
    return f'{P}/data/nld-nao-dir-{p}.zip'


def size_of(p):
    req = urllib.request.Request(URL.format(p), method='HEAD')
    with urllib.request.urlopen(req, timeout=60) as r:
        return int(r.headers['Content-Length'])


def free():
    return shutil.disk_usage('/').free


def fetch(p):
    """start (or reuse) a background download of part p; returns the Popen or None when already complete"""
    want = size_of(p)
    if os.path.exists(zpath(p)) and os.path.getsize(zpath(p)) == want:
        return None
    while free() < MIN_FREE + want:
        log(f'waiting for disk before fetching {p}: {free() / 1e9:.0f} GB free')
        time.sleep(60)
    return subprocess.Popen(['curl', '-s', '-C', '-', '-o', zpath(p), URL.format(p)])


def complete(p, proc):
    want = size_of(p)
    for attempt in range(5):
        if proc is not None:
            proc.wait()
        if os.path.getsize(zpath(p)) == want:
            return
        if os.path.getsize(zpath(p)) > want:  # overlapping writers: start again
            log(f'{p}: {os.path.getsize(zpath(p))} bytes, more than {want}: deleted, downloading again')
            os.remove(zpath(p))
            proc = subprocess.Popen(['curl', '-s', '-o', zpath(p), URL.format(p)])
            continue
        log(f'{p}: {os.path.getsize(zpath(p))} of {want} bytes, resuming (attempt {attempt + 1})')
        proc = subprocess.Popen(['curl', '-s', '-C', '-', '-o', zpath(p), URL.format(p)])
    raise SystemExit(f'{p}: download failed')


def done(p):
    return os.path.exists(f'{P}/out/done/nld-nao-dir-{p}')


def main():
    assemble.build_games_db()
    procs = {}
    for i, p in enumerate(PARTS):
        nxt = PARTS[i + 1] if i + 1 < len(PARTS) else None
        prev = PARTS[i - 1] if i > 0 else None
        if done(p):
            continue
        for q in PARTS[i:i + 3]:  # p, the next (needed for the boundary check) and the one after download during this run
            if q not in procs:
                procs[q] = fetch(q)
        complete(p, procs.pop(p))
        procs[p] = None
        if nxt:
            complete(nxt, procs.pop(nxt))
            procs[nxt] = None
            shared = set(assemble.part_players(zpath(p))) & set(assemble.part_players(zpath(nxt)))
        else:
            shared = set()
        skip = f'{P}/logs/skip_{p}.txt'
        with open(skip, 'w') as f:
            f.write('\n'.join(sorted(shared)) + '\n')
        args = [PY, f'{P}/tools/run_part.py', zpath(p)]
        if prev and os.path.exists(zpath(prev)):
            args.append(zpath(prev))
        args += ['--skip-players', skip, '--timelines', '200']
        log(f'run {p}: shared with next {len(shared)}, prev source {bool(prev and os.path.exists(zpath(prev)))}, {free() / 1e9:.0f} GB free')
        t0 = time.time()
        r = subprocess.run(args, stdout=open(f'{P}/logs/run_{p}.log', 'w'), stderr=subprocess.STDOUT)
        if r.returncode != 0 or not done(p):
            log(f'run {p} FAILED rc={r.returncode}; see logs/run_{p}.log')
            raise SystemExit(1)
        log(f'run {p} done in {time.time() - t0:.0f} s: {open(f"{P}/out/done/nld-nao-dir-{p}").read().strip()}')
        if prev and os.path.exists(zpath(prev)):
            os.remove(zpath(prev))
            log(f'deleted part {prev}')
    last = PARTS[-1]
    if os.path.exists(zpath(last)) and done(last):
        os.remove(zpath(last))
    log('stream complete')


if __name__ == '__main__':
    main()
