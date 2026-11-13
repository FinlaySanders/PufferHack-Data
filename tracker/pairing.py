"""Pair NAO ttyrecs with xlogfile games and dumplogs.

NAO ttyrec names are '<player>/<YYYY-MM-DD.HH:MM:SS>.ttyrec.bz2' (UTC session start; a game
spanning several sessions has several files). Assignment follows nle.dataset.populate_db:
a ttyrec belongs to the player's game with starttime - 5 min <= ttyrec start <= endtime.
NAO dumplogs are named by game starttime: dumplog/<player>/<starttime>.nh36x.txt.
"""
import bisect
import datetime as dt
import os
import re

FIVE_MINS = 300
_NAME = re.compile(r'(?:^|/)(?:(?P<p1>[^/]+)/|(?P<p2>[^/]+?)-)?(?P<ts>\d{4}-\d\d-\d\d\.\d\d[:_]\d\d[:_]\d\d)\.ttyrec(?:\.bz2|\.gz)?$')


def parse_ttyrec_name(path):
    m = _NAME.search(path)
    if not m:
        return None, None
    ts = m.group('ts').replace('_', ':')
    t = dt.datetime.strptime(ts, '%Y-%m-%d.%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp()
    return m.group('p1') or m.group('p2'), int(t)


def parse_xlog_line(line):
    d = {}
    sep = '\t' if '\t' in line else ':'
    for kv in line.rstrip('\n').split(sep):
        k, _, v = kv.partition('=')
        d[k] = v
    for k in ('points', 'deathdnum', 'deathlev', 'maxlvl', 'hp', 'maxhp', 'deaths', 'uid', 'turns',
              'realtime', 'starttime', 'endtime'):
        if k in d:
            try:
                d[k] = int(d[k])
            except ValueError:
                pass
    for k in ('conduct', 'achieve', 'flags'):
        if k in d:
            d[k + '_bits'] = int(d[k], 16) if d[k].startswith('0x') else int(d[k])
    if 'while' in d:
        d['death_full'] = d['death'] + ' while ' + d['while']
    return d


def load_xlog(path, players=None):
    want = None if players is None else {p.lower() for p in players}
    out = []
    with open(path, encoding='latin-1') as f:
        for line in f:
            if want is not None:
                m = re.search(r'(?:^|[\t:])name=([^\t:]*)', line)
                if not m or m.group(1).lower() not in want:
                    continue
            out.append(parse_xlog_line(line))
    return out


def assign(ttyrec_paths, games):
    """{ttyrec path: game dict or None}. games: xlog dicts of one or more players."""
    by_player = {}
    for g in games:
        by_player.setdefault(g['name'].lower(), []).append(g)
    for v in by_player.values():
        v.sort(key=lambda g: g['starttime'])
    out = {}
    for p in ttyrec_paths:
        player, t = parse_ttyrec_name(p)
        gs = by_player.get((player or '').lower(), [])
        starts = [g['starttime'] for g in gs]
        j = bisect.bisect_right(starts, t + FIVE_MINS) - 1
        out[p] = gs[j] if j >= 0 and gs[j]['endtime'] >= t else None
    return out


def dumplog_name(game):
    v = game['version'].replace('.', '')[:3]
    return '%s-%d.nh%s.txt' % (game['name'], game['starttime'], v)


def dumplog_url(game):
    return 'https://archive.alt.org/dumplog/%s/%d.nh%s.txt' % (game['name'], game['starttime'], game['version'].replace('.', '')[:3])


def ttyrec_header(buf):
    """dgamelaunch banner in the first record: Player/Game/Server/Filename/Time."""
    head = buf[:2048].decode('latin-1', 'replace')
    out = {}
    for k in ('Player', 'Game', 'Server', 'Filename', 'Time'):
        m = re.search(r'\n%s: ([^\r\n]*)' % k, head)
        if m:
            out[k.lower()] = m.group(1).strip()
    return out
