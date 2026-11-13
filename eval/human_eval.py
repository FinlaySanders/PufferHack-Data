#!/usr/bin/env python3
"""Human games: the tracker's end state vs the paired dumplog, and inventory prediction at every full `i` listing.

Games: the 9 local NAO ttyrecs (data/local_pairs.json, 8 curses + 1 tty) and the 9 tty samples (data/samples,
3.4.3-3.6.6, 5 with a dumplog). Listing prediction: just before a full inventory listing is read, the tracker's
inventory (built from everything before it) is compared with what the listing shows; the listing then resyncs it.
The same test on data/corpus_inv (engine games with `i` inserted) also compares the prediction with the truth.
    python eval/human_eval.py --out eval/results/human.json
    python eval/human_eval.py --gt data/corpus_inv --out eval/results/listing_gt.json
"""
import argparse
import bisect
import collections
import re
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# TRACKER_ROOT=snapshots/prefix scores the pre-fix tracker with this script (eval/FIXES.md)
sys.path.insert(0, os.path.abspath(os.environ.get('TRACKER_ROOT', ROOT)))
sys.path.insert(0, os.path.join(ROOT, 'eval'))
from tracker import doname as D  # noqa: E402
from tracker import dumplog as DL  # noqa: E402
from tracker import frames as F  # noqa: E402
from tracker import state as TS  # noqa: E402

REC = '/puffertank/experiments/nld-nao-route-20261006/recordings'
DUMP = '/puffertank/experiments/nld-nao-route-20261006/dumplogs'
ROLE3 = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk',
         'Pri': 'Priest', 'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie',
         'Wiz': 'Wizard'}
RACE3 = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}

LISTINGS = []
LISTED_F = set()
_orig_listing = TS.Tracker._listing


def _snap_inv(tr):
    return {l: (it.get('t'), it.get('q'), tuple(sorted(it.get('w') or ())), it.get('k'), 1 if it.get('u') else 0)
            for l, it in tr.inv.items()}


def _listing_hook(self, w, inv_items):
    if self.ctx.get('ended') is not None:
        return _orig_listing(self, w, inv_items)
    LISTED_F.add(w['f'])
    np_, pg = w.get('npages'), w.get('page')
    lst = self.listing
    if lst is None or lst['f_end'] < self.f - 2 or (pg or 1) == 1:
        self._ev_snap = {'f': self.f, 'turn': self.turn, 'inv': _snap_inv(self), 'items': {}}
    snap = getattr(self, '_ev_snap', None)
    if snap is not None:
        for x in inv_items:
            snap['items'][x['letter']] = x
    r = _orig_listing(self, w, inv_items)
    if snap is not None and self.listing is not None and (not np_ or len(self.listing['pages']) >= np_):
        sub = self.ctx.get('type_inventory') is not None and self.f - self.ctx['type_inventory'] < 4
        if not sub:
            LISTINGS.append(snap)
        self._ev_snap = None
    return r


TS.Tracker._listing = _listing_hook


def score_listing(snap, truth_inv=None):
    """prediction (snapshot) vs listing; with truth_inv ({let: true text}) also prediction vs truth"""
    c = collections.Counter()
    pred = {l: v for l, v in snap['inv'].items() if l != '$'}
    lst = {l: x for l, x in snap['items'].items() if l != '$'}
    c['listings'] += 1
    c['listed'] += len(lst)
    c['pred'] += len(pred)
    c['both'] += len(set(pred) & set(lst))
    if set(pred) == set(lst):
        c['letterset_exact'] += 1
    allex = set(pred) == set(lst)
    errs = []
    for l in set(pred) | set(lst):
        p, x = pred.get(l), lst.get(l)
        if p is None or x is None:
            errs.append((l, 'missing' if p is None else 'extra', x and x['text'], p and p[0], p and p[3]))
            continue
        lt = D.strip_article(x['text'])
        if x.get('cut'):
            c['cut'] += 1
            ok = p[0] is not None and lt.rstrip() and p[0].startswith(lt.rstrip())
        else:
            ok = p[0] == lt
        if ok:
            c['text_exact'] += 1
        else:
            allex = False
            errs.append((l, 'text', lt, p[0], p[3]))
        dl = D.parse(lt)
        dp = D.parse(p[0]) if p[0] else {}
        if p[0] is None:
            c['placeholder'] += 1
        elif D.base_key(dl) == D.base_key(dp):
            c['name_ok'] += 1
        if p[1] == dl['quan']:
            c['quan_ok'] += 1
        if dl.get('buc') is not None:
            c['buc_shown'] += 1
            if dp.get('buc') == dl.get('buc'):
                c['buc_ok'] += 1
        if dl.get('spe') is not None:
            c['spe_shown'] += 1
            if dp.get('spe') == dl.get('spe'):
                c['spe_ok'] += 1
        if tuple(sorted(dl.get('worn') or ())) == tuple(sorted(dp.get('worn') or ())):
            c['worn_ok'] += 1
        c['u_n:%d' % p[4]] += 1
        if not ok:
            c['u_wrong:%d' % p[4]] += 1
    if allex:
        c['inv_exact'] += 1
    if truth_inv is not None:
        tset = {l for l in truth_inv if l != '$'}
        c['truth_both'] += len(set(pred) & tset)
        c['truth_n'] += len(tset)
        c['truth_text_exact'] += sum(1 for l in set(pred) & tset if pred[l][0] == D.strip_article(truth_inv[l]))
        c['listing_vs_truth_letters_equal'] += 1 if tset == set(lst) else 0
    return c, errs


_PROMPT = re.compile(r'\[([^\]]*?)(?: or)? ?\?\*\]\s*$')
_TYPE_Q = ('What type of object', 'What kind of object')


def listing_kind(snap, g, mf, wf):
    """what the window the tracker read as a full listing really was:
    'candidates': the '?' list of the getobj prompt shown in the 3 frames before (its letters are within the prompt's
    bracket list and fewer than the inventory); 'class': the item-class listing of `I` (the class question shown as a
    menu or message just before); otherwise 'plain' (a full `i` listing)"""
    f = snap['f']
    listed = set(snap['items']) - {'$'}
    pred = set(snap['inv']) - {'$'}
    a, b = bisect.bisect_left(mf, f - 3), bisect.bisect_right(mf, f)
    for i in range(a, b):
        t = g.messages[i]['text']
        if t.startswith(_TYPE_Q):
            return 'class'
        m = _PROMPT.search(t)
        if m and i == b - 1:  # the prompt is the last message before the window: its '?' list
            lets, _ = TS.expand_letters(m.group(1))
            if listed and listed <= set(lets) and len(listed) < len(pred):
                return 'candidates'
    a, b = bisect.bisect_left(wf, f - 3), bisect.bisect_right(wf, f)
    for i in range(a, b):
        if (g.windows[i].get('title') or '').startswith(_TYPE_Q):
            return 'class'
    return 'plain'


def page_misreads(g, listed=None):
    """later pages of a titled menu (the title is only on page 1) that the tracker read as an inventory listing
    (listed: frames of the windows it read as one; None counts every such page the frame layer shows)"""
    n, ex = 0, []
    prev = None
    for w in g.windows:
        if prev is not None and w.get('page') and w['page'] >= 2 and prev.get('page') == w['page'] - 1 and \
                prev.get('npages') == w.get('npages') and prev.get('title') and not w.get('title') and \
                w['kind'] == 'inventory' and prev['kind'] != 'inventory' and w['f'] - prev['f'] <= 3 and \
                (listed is None or w['f'] in listed):
            n += 1
            if len(ex) < 5:
                ex.append((w['f'], w.get('turn'), prev['kind'], prev['title'], [x.get('text') for x in w['items'] if 'letter' in x][:3]))
        prev = w
    return n, ex


def gap_bin(dt):
    for hi, lab in ((10, '0-10'), (100, '11-100')):
        if dt <= hi:
            return lab
    return '100+'


def hero_dl(d):
    h = {}
    if d.get('role'):
        h['role'] = TS.ROLE_NAMES.get(d['role'], d['role'])
    if d.get('race'):
        h['race'] = TS.RACE_ADJ.get(d['race'], d['race'])
    if d.get('gender'):
        h['gender'] = d['gender']
    if d.get('align'):
        h['align'] = d['align'].lower()
    return h


def heldout_games():
    """data/heldout_human (tools/fetch_heldout_human.py): NAO mid-game deaths never used while fixing the tracker"""
    out = []
    for e in json.load(open(os.path.join(ROOT, 'data/heldout_human/index.json'))):
        x = e['xlog']
        hero = {'role': ROLE3.get(x['role']), 'race': RACE3.get(x['race']),
                'gender': {'Mal': 'male', 'Fem': 'female'}.get(x.get('gender0')),
                'align': {'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}.get(x.get('align0'))}
        out.append({'set': 'heldout', 'ttyrec': os.path.join(ROOT, e['ttyrec']), 'dumplog': os.path.join(ROOT, e['dumplog']),
                    'hero': hero, 'version': x['version'], 'xlog_turns': int(x['turns']), 'death': x.get('death'),
                    'maxlvl': int(x['maxlvl'])})
    return out


def human_games():
    out = []
    for p in json.load(open(os.path.join(ROOT, 'data/local_pairs.json'))):
        dl = os.path.join(DUMP, p['dumplog'])
        x = p['game']
        # the hero from the xlog, as at scale (the dumplog is only the answer key, used after tracking)
        hero = {'role': ROLE3.get(x['role']), 'race': RACE3.get(x['race']),
                'gender': {'Mal': 'male', 'Fem': 'female'}.get(x.get('gender')),
                'align': {'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}.get(x.get('align'))}
        out.append({'set': 'local', 'ttyrec': os.path.join(REC, p['ttyrec']), 'dumplog': dl,
                    'hero': hero, 'version': x.get('version', '3.6.6'), 'complete_file': p.get('complete')})
    S = os.path.join(ROOT, 'data/samples')
    for e in json.load(open(os.path.join(S, 'index.json'))):
        x = e['xlog']
        tt = e.get('ttyrec')
        if not tt:
            continue
        tt = os.path.join(S, os.path.basename(tt))
        dl = e.get('dumplog')
        dl = os.path.join(S, os.path.basename(dl)) if dl else None
        hero = {'role': ROLE3.get(x['role']), 'race': RACE3.get(x['race']),
                'gender': {'Mal': 'male', 'Fem': 'female'}.get(x.get('gender0'))}
        out.append({'set': 'tty-sample', 'ttyrec': tt, 'dumplog': dl if dl and os.path.exists(dl) else None,
                    'hero': hero, 'version': x['version'], 'xlog_turns': x['turns'], 'death': x.get('death')})
    return out


def run_human(a):
    res = []
    for gm in (heldout_games() if a.heldout else human_games()):
        del LISTINGS[:]
        LISTED_F.clear()
        t0 = time.time()
        g = F.process(gm['ttyrec'])
        t1 = time.time()
        tl = TS.track(g, dumplog=gm['dumplog'], hero=gm['hero'], version=gm['version'])
        t2 = time.time()
        lc = collections.Counter()
        lerr = []
        mf = [m['f'] for m in g.messages]
        wf = [w['f'] for w in g.windows]
        prev_turn = None
        for snap in LISTINGS:
            lk = listing_kind(snap, g, mf, wf)
            c, e = score_listing(snap)
            if lk != 'plain':
                c['dropped'] += len(set(snap['inv']) - set(snap['items']) - {'$'})
            lc.update({lk + ':' + k: v for k, v in c.items()})
            if lk == 'plain':
                gap = 'first' if prev_turn is None else gap_bin(snap['turn'] - prev_turn)
                lc.update({'gap:%s:%s' % (gap, k): v for k, v in c.items()})
                prev_turn = snap['turn']
            for x in e:
                if len(lerr) < 80:
                    lerr.append((lk, snap['turn']) + x)
        pm = page_misreads(g, LISTED_F)
        fin = tl.rows[-1] if tl.rows else {}
        r = {'set': gm['set'], 'ttyrec': os.path.basename(gm['ttyrec']), 'dumplog': gm['dumplog'] and os.path.basename(gm['dumplog']),
             'interface': tl.header['interface'], 'size': [tl.header['rows'], tl.header['cols']], 'version': gm['version'],
             'frames': tl.header['frames'], 'rows': len(tl.rows), 'final_turn': fin.get('turn'),
             'sec_frames': round(t1 - t0, 3), 'sec_state': tl.summary['sec']['state'],
             'bytes': os.path.getsize(gm['ttyrec']), 'hero': tl.header['hero'],
             'final_stats': fin.get('stats'), 'final_inv': tl.summary.get('final_inv'),
             'final_props': tl.summary.get('final_props'), 'conduct': tl.summary.get('conduct'),
             'disco': tl.summary.get('disco'), 'listing': dict(lc), 'listing_errors': lerr,
             'page_misreads': pm[0], 'page_misread_examples': pm[1],
             'xlog_turns': gm.get('xlog_turns'), 'death': gm.get('death'), 'maxlvl': gm.get('maxlvl')}
        rc = tl.summary.get('reconcile')
        if rc:
            r['reconcile'] = rc
            r['annotated_items'] = tl.summary.get('annotated_items')
        if a.rows:
            os.makedirs(a.rows, exist_ok=True)
            tl.write(os.path.join(a.rows, r['ttyrec'].replace('.ttyrec.bz2', '.state.jsonl.gz')))
        res.append(r)
        print('%-46s %-6s %s frames %6d rows %5d turn %s %.2fs+%.2fs listings %d' % (
            r['ttyrec'][:46], r['interface'], r['version'], r['frames'], r['rows'], r['final_turn'], r['sec_frames'],
            r['sec_state'], lc['plain:listings']), file=sys.stderr)
    return res


def run_gt(a):
    import score_turns as ST
    res = []
    for p in sorted(glob.glob(os.path.join(ROOT, a.gt, '*', '*.state.jsonl.gz'))):
        d, name = os.path.dirname(p), os.path.basename(p)[:-len('.state.jsonl.gz')]
        del LISTINGS[:]
        LISTED_F.clear()
        tru = ST.Truth(p)
        g = F.process(os.path.join(d, name + '.nao.ttyrec.bz2'))
        TS.track(g, wizard=os.path.basename(d) == 'late')
        lc = collections.Counter()
        lerr = []
        mf = [m['f'] for m in g.messages]
        wf = [w['f'] for w in g.windows]
        for snap in LISTINGS:
            si = tru.at_frame(snap['f'])
            if si < 0 or si >= tru.end or tru.st[si]['wiz']:
                continue
            lk = listing_kind(snap, g, mf, wf)
            truth_inv = {l: v[0] for l, v in tru.st[si]['inv'].items()}
            c, e = score_listing(snap, truth_inv)
            lc.update({lk + ':' + k: v for k, v in c.items()})
            lerr += [(lk, snap['turn']) + x for x in e[:3]]
        pm = page_misreads(g, LISTED_F)
        res.append({'name': name, 'tier': os.path.basename(d), 'listing': dict(lc), 'listing_errors': lerr[:20],
                    'page_misreads': pm[0]})
        print(name, dict(lc).get('listings'), file=sys.stderr)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--rows')
    ap.add_argument('--gt')
    ap.add_argument('--heldout', action='store_true', help='the held-out NAO games in data/heldout_human')
    a = ap.parse_args()
    res = run_gt(a) if a.gt else run_human(a)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
