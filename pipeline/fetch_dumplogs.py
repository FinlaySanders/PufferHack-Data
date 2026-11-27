# fetch_dumplogs.py [N]: end-of-game truth for an accuracy sample. Stratified random sample of NAO 3.6 games that ended
# before 2021 (NLD-NAO's recording window): N/3 each with max depth 1-9, 10-24 and 25+. Fetched from archive.alt.org at
# most 1 request/s, cached as data/dumplogs/GAMEID.txt (misses recorded in data/dumplogs/missing.txt), never re-fetched.
import os, sys, time, random, sqlite3, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
import assemble

P = assemble.P
OUT = f'{P}/data/dumplogs'
UA = 'nh-profiles accuracy sample (one-off, <=1 req/s)'


def url(g):
    return f"https://archive.alt.org/dumplog/{g['name']}/{g['starttime']}.nh{g['version'].replace('.', '')}.txt"


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    os.makedirs(OUT, exist_ok=True)
    con = sqlite3.connect(assemble.DB); con.row_factory = sqlite3.Row
    rng = random.Random(20261113)
    sample = []
    for lo, hi in ((1, 9), (10, 24), (25, 99)):
        rows = [dict(r) for r in con.execute(
            "SELECT gameid, name, starttime, version, maxlvl FROM games WHERE version LIKE '3.6.%' AND endtime < 1609459200 "
            "AND turns > 10 AND maxlvl BETWEEN ? AND ? ORDER BY gameid", (lo, hi))]
        sample += rng.sample(rows, min(n // 3, len(rows)))
    rng.shuffle(sample)
    missing = set(open(f'{OUT}/missing.txt').read().split()) if os.path.exists(f'{OUT}/missing.txt') else set()
    got = miss = 0
    for g in sample:
        path = f"{OUT}/{g['gameid']}.txt"
        if os.path.exists(path) or str(g['gameid']) in missing:
            continue
        t0 = time.time()
        try:
            req = urllib.request.Request(url(g), headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            with open(path + '.tmp', 'wb') as f:
                f.write(data)
            os.rename(path + '.tmp', path)
            got += 1
        except urllib.error.HTTPError as e:
            with open(f'{OUT}/missing.txt', 'a') as f:
                f.write(f"{g['gameid']}\n")
            miss += 1
            if e.code not in (404, 410):
                print('http', e.code, url(g), flush=True)
        except Exception as e:
            print('error', type(e).__name__, url(g), flush=True)
        if (got + miss) % 100 == 0:
            print(f'{got} fetched, {miss} missing', flush=True)
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))
    print(f'done: {got} fetched, {miss} missing', flush=True)


if __name__ == '__main__':
    main()
