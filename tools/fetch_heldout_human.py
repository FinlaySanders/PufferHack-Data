#!/usr/bin/env python3
"""Held-out human games in the start-state regime (REVIEW_1 findings 3-4): NAO 3.6.1-3.6.6 deaths (not ascensions or
quits) with 5K-30K turns and max depth 8-25, played in one sitting (endtime - starttime <= 4 h, so the first ttyrec,
named by the xlog starttime, holds the whole game), with their dumplog. archive.alt.org lists no directories and 403s
a wrong name, so most tries fail. python tools/fetch_heldout_human.py [N_TRIES] [OFFSET] -> data/heldout_human/
"""
import json
import os
import random
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data/heldout_human')
XL = ['data/xlog/xlogfile.nh361', 'data/xlog/xlogfile.nh362', 'data/xlog/xlogfile.nh363+']
USED = {'PR', 'StellaSchnella', 'TouGDQ', 'ValkGDQ', 'WizGDQ', 'aoei', 'tmrykr', 'Jughead', 'MonMon', 'spiridion',
        'AndyInNYC', 'needler', 'caymanjim', 'DaveT'}


def rows():
    for f in XL:
        for ln in open(os.path.join(ROOT, f), errors='replace'):
            sep = '\t' if '\t' in ln else ':'
            d = dict(kv.split('=', 1) for kv in ln.rstrip('\n').split(sep) if '=' in kv)
            try:
                t, ml, st, et = int(d['turns']), int(d['maxlvl']), int(d['starttime']), int(d['endtime'])
            except (KeyError, ValueError):
                continue
            if not d.get('version', '').startswith('3.6.') or d['version'] == '3.6.0':
                continue
            if 5000 <= t <= 30000 and 8 <= ml <= 25 and et - st <= 4 * 3600 and d['name'] not in USED and \
                    not d.get('death', '').startswith(('ascended', 'quit', 'escaped')):
                yield d


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'nh-tracker research (one-off sample)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    off = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    cand = list(rows())
    random.Random(20261109).shuffle(cand)
    os.makedirs(OUT, exist_ok=True)
    ip = os.path.join(OUT, 'index.json')
    idx = json.load(open(ip)) if os.path.exists(ip) and off else []
    tried = 0
    for d in cand[off:off + n]:
        tried += 1
        st = int(d['starttime'])
        tname = datetime.fromtimestamp(st, timezone.utc).strftime('%Y-%m-%d.%H:%M:%S')
        v = d['version'].replace('.', '')[:3]
        turl = 'https://archive.alt.org/ttyrec/%s/%s.ttyrec.bz2' % (d['name'], tname)
        durl = 'https://archive.alt.org/dumplog/%s/%d.nh%s.txt' % (d['name'], st, v)
        try:
            dl = get(durl)
            tt = get(turl)
        except Exception as e:
            print('miss', d['name'], tname, str(e)[:60], file=sys.stderr)
            time.sleep(1)
            continue
        tp = os.path.join(OUT, '%s-%s.ttyrec.bz2' % (d['name'], tname))
        dp = os.path.join(OUT, '%s-%d.nh%s.txt' % (d['name'], st, v))
        open(tp, 'wb').write(tt)
        open(dp, 'wb').write(dl)
        idx.append({'xlog': d, 'ttyrec': os.path.relpath(tp, ROOT), 'dumplog': os.path.relpath(dp, ROOT), 'url': turl})
        print('got', d['name'], tname, len(tt), file=sys.stderr)
        time.sleep(1)
    json.dump(idx, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
    print('tried %d got %d' % (tried, len(idx)))


if __name__ == '__main__':
    main()
