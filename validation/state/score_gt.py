#!/usr/bin/env python3
"""Score the state tracker against the engine ground truth (data/corpus, gt/py/gt2jsonl.py JSONL).

At every command-prompt state (wait == cmd, wiz == 0) the tracker state of that settled frame is compared with the
true state: inventory letters, visible text, quantity, worn slots, BUC as displayed; status stats; active properties.
    python validation/state/score_gt.py [--tiers early,mid,late] [--limit N] [--jobs 24] [--out results.json]
"""
import argparse
import collections
import glob
import gzip
import json
import multiprocessing as mp
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault('OMP_NUM_THREADS', '1')
from tracker import doname as D  # noqa: E402
from tracker.state import track  # noqa: E402

CORPUS = 'data/corpus'
WORN_MAP = {'helmet': 'helmet', 'body': 'body', 'shield': 'shield', 'gloves': 'gloves', 'boots': 'boots',
            'cloak': 'cloak', 'shirt': 'shirt', 'amulet': 'amulet', 'left_ring': 'left_ring',
            'right_ring': 'right_ring', 'weapon': 'weapon', 'swapweapon': 'swapweapon', 'quiver': 'quiver'}
ARMOR_SLOTS = {'helmet', 'body', 'shield', 'gloves', 'boots', 'cloak', 'shirt'}
STAT_MAP = [('hp', 'hp'), ('hpmax', 'hpmax'), ('pw', 'pw'), ('pwmax', 'pwmax'), ('ac', 'ac'), ('xl', 'xl'),
            ('exp', 'exp')]


def truth_states(path):
    with gzip.open(path, 'rt') as f:
        head = json.loads(f.readline())
        for ln in f:
            s = json.loads(ln)
            if s['wait'] != 'cmd' or s.get('wiz'):
                continue
            yield s


def norm_worn(ws):
    return sorted(WORN_MAP.get(w, w) for w in ws)


def tr_worn(ws):
    return sorted(ws)


def _diffkind(a, b):
    out = []
    for f in ('quan', 'buc', 'spe', 'eros1', 'eros2', 'proof', 'greased', 'poisoned', 'partly_eaten', 'charges',
              'recharged', 'lock', 'empty', 'contains', 'lit'):
        if a.get(f) != b.get(f):
            out.append(f)
    if a.get('sfx') != b.get('sfx'):
        out.append('sfx')
    return '+'.join(out) or 'other'


class Acc:
    def __init__(self):
        self.c = collections.Counter()
        self.ex = collections.defaultdict(list)

    def add(self, k, v=1):
        self.c[k] += v

    def example(self, k, x):
        n = self.c['_ex_' + k] = self.c['_ex_' + k] + 1
        if len(self.ex[k]) < 8 and (n < 3 or n % 97 == 0):
            self.ex[k].append(x)


def compare(acc, s, tr, name):
    inv_t = {it['let']: it for it in s['inv']}
    inv_k = tr.inv
    acc.add('states')
    tl, kl = set(inv_t), set(inv_k)
    acc.add('true_items', len(tl))
    acc.add('trk_items', len(kl))
    acc.add('letters_both', len(tl & kl))
    if tl == kl:
        acc.add('states_letterset_exact')
    all_text = tl == kl
    for l in tl - kl:
        acc.add('missing')
        snap = tr.recent_removed.get(l)
        acc.add('missing_why:%s' % (snap.get('rwhy') if snap else 'never'))
        acc.example('missing:%s' % (snap.get('rwhy') if snap else 'never'), (name, s['k'], s['turn'], l, inv_t[l]['text'], snap and snap.get('t')))
    for l in kl - tl:
        acc.add('extra')
        acc.example('extra', (name, s['k'], s['turn'], l, inv_k[l].get('t'), inv_k[l].get('why')))
    for l in tl & kl:
        t, k = inv_t[l], inv_k[l]
        tt = D.strip_article(t['text'])
        if k.get('t') is None:
            acc.add('placeholder')
            acc.add('placeholder_why:' + str(k.get('why')))
            acc.example('placeholder', (name, s['k'], s['turn'], l, tt, k.get('why'), k.get('c')))
            all_text = False
            continue
        if k['t'] == tt:
            acc.add('text_exact')
        else:
            all_text = False
            dt = D.parse(t['text'])
            if k.get('cut') and tt.startswith(k['t'].rstrip()):
                acc.add('text_cut_prefix')
            elif D.base_key(dt) == D.base_key(k['d']):
                acc.add('text_same_type')
                acc.add('same_type_why:%s:%s' % (k.get('why'), _diffkind(dt, k['d'])))
                acc.example('st:%s:%s' % (k.get('why'), _diffkind(dt, k['d'])), (name, s['k'], s['turn'], l, tt, k['t'], k.get('k')))
                acc.example('text_same_type', (name, s['k'], s['turn'], l, tt, k['t'], k.get('why'), k.get('k')))
            else:
                acc.add('text_other')
                acc.example('text_other', (name, s['k'], s['turn'], l, tt, k['t'], k.get('why'), k.get('k')))
        if k.get('q') == t['quan']:
            acc.add('quan_exact')
        else:
            acc.example('quan', (name, s['k'], s['turn'], l, tt, k['t'], k.get('why')))
        tw, kw = norm_worn(t['worn']), tr_worn(k['w'])
        kw2 = sorted('armor' if w in ARMOR_SLOTS else w for w in kw)
        tw2 = sorted('armor' if w in ARMOR_SLOTS else w for w in tw)
        if tw == kw:
            acc.add('worn_exact')
        elif tw2 == kw2:
            acc.add('worn_class')
        else:
            acc.example('worn', (name, s['k'], s['turn'], l, tt, k['t'], t['worn'], k['w']))
        if t['worn']:
            acc.add('true_worn_items')
            if tw2 == kw2:
                acc.add('true_worn_ok')
        db = D.parse(t['text']).get('buc')
        kb = k['d'].get('buc') if k.get('d') else None
        if db == kb:
            acc.add('buc_exact')
        acc.add('uncertain_flagged', 1 if k.get('u') else 0)
        if k.get('u') and k['t'] != tt:
            acc.add('uncertain_and_wrong')
        if not k.get('u') and k['t'] != tt:
            acc.add('certain_and_wrong')
    if all_text:
        acc.add('states_inv_exact')
    # stats
    h = s['hero']
    st = tr.stats
    form = h.get('form')
    for a, b in STAT_MAP:
        if b in st or a in ('hp',):
            acc.add('stat_n_' + a)
            want = form.get(a) if form and a in ('hp', 'hpmax') else h.get(a)
            if st.get(b) == want:
                acc.add('stat_ok_' + a)
    # properties
    tp = {p for p, v in s['props'].items() if v['active']}
    kp = set(tr.props.rows_dict())
    acc.add('props_true', len(tp))
    acc.add('props_trk', len(kp))
    acc.add('props_both', len(tp & kp))
    for p in tp - kp:
        v = s['props'][p]
        src = 'timed' if v['timeout'] and not v['intrinsic'] and not v['extrinsic'] else \
            ('extrinsic' if v['extrinsic'] and not v['intrinsic'] else 'intrinsic')
        acc.add('props_missed_' + src)
        acc.add('props_missed_p:' + p + ':' + src)
        acc.example('props_missed:' + p, (name, s['k'], s['turn'], v, tr.props.rows_dict().get(p)))
    for p in kp - tp:
        acc.add('props_false_p:' + p)
        acc.example('props_false', (name, s['k'], s['turn'], p, tr.props.rows_dict()[p]))
    for p in tp:
        v = s['props'][p]
        src = 'timed' if v['timeout'] and not v['intrinsic'] and not v['extrinsic'] else \
            ('extrinsic' if v['extrinsic'] and not v['intrinsic'] else 'intrinsic')
        acc.add('props_true_' + src)
        if p in kp:
            acc.add('props_hit_' + src)
        if src == 'extrinsic':
            # knowable from the screen: some conferring item shows its identified type (or is a named artifact)
            know = False
            for it in s['inv']:
                if not (set(it['worn']) & set(v['extrinsic'])) and not ('carried_artifact' in v['extrinsic'] and it['artifact']):
                    continue
                d = D.parse(it['text'])
                x = D.obj_lookup(d['base'])
                if (x is not None and x['name'] == it['name']) or (it['artifact'] and d.get('named')) or \
                        (it['artifact'] and D.singular(d['base']) == D.singular(it['artifact'].replace('The ', ''))):
                    know = True
            if know:
                acc.add('props_true_extrinsic_known')
                if p in kp:
                    acc.add('props_hit_extrinsic_known')
                else:
                    acc.example('extrinsic_known_missed', (name, s['k'], s['turn'], p, v['extrinsic'],
                                [(it['let'], it['text']) for it in s['inv'] if set(it['worn']) & set(v['extrinsic'])],
                                [(it['l'], it['t'], it['w']) for it in tr.inv.values() if it['w']]))


def run_one(args):
    d, name = args
    acc = Acc()
    t0 = time.time()
    states = list(truth_states(os.path.join(d, name + '.state.jsonl.gz')))
    frames = [s['frame'] for s in states]
    pos = [0]

    def on_frame(f0, f1, tr):
        i = pos[0]
        while i < len(frames) and frames[i] < f0:
            i += 1
        while i < len(frames) and frames[i] <= f1:
            compare(acc, states[i], tr, name)
            i += 1
        pos[0] = i
    try:
        tl = track(os.path.join(d, name + '.nao.ttyrec.bz2'), on_frame=on_frame, wizard=os.path.basename(d) == 'late')
    except Exception as e:
        import traceback
        return name, None, traceback.format_exc()
    sec = tl.summary['sec']
    acc.add('sec_frames_x1000', int(sec['frames'] * 1000))
    acc.add('sec_state_x1000', int(sec['state'] * 1000))
    acc.add('frames', tl.header['frames'])
    acc.add('games')
    return os.path.basename(d) + '/' + name, (dict(acc.c), {k: v for k, v in acc.ex.items()}), None


def games(tiers, limit):
    out = []
    for t in tiers:
        d = os.path.join(ROOT, CORPUS, t)
        names = sorted(os.path.basename(p)[:-len('.state.jsonl.gz')] for p in glob.glob(d + '/*.state.jsonl.gz'))
        if limit:
            step = max(1, len(names) // limit)
            names = names[::step][:limit]
        out += [(d, n) for n in names]
    return out


def report(tot, ex):
    c = tot
    def pct(a, b):
        return '%.2f%%' % (100.0 * c[a] / c[b]) if c[b] else 'n/a'
    lines = []
    lines.append('games %d, states %d (cmd, non-wizard), frames %d' % (c['games'], c['states'], c['frames']))
    lines.append('inventory: true items %d, tracker items %d, letters both %d (recall %s, precision %s)' % (
        c['true_items'], c['trk_items'], c['letters_both'], pct('letters_both', 'true_items'),
        pct('letters_both', 'trk_items')))
    lines.append('  states with exact letter set %s, exact whole inventory text %s' % (
        pct('states_letterset_exact', 'states'), pct('states_inv_exact', 'states')))
    lines.append('  per matched letter: text exact %s, same type %s, other %s, placeholder %s, cut prefix %s' % (
        pct('text_exact', 'letters_both'), pct('text_same_type', 'letters_both'), pct('text_other', 'letters_both'),
        pct('placeholder', 'letters_both'), pct('text_cut_prefix', 'letters_both')))
    lines.append('  quantity exact %s, BUC as shown %s, worn exact %s (+armor-class %s); true worn items with right slot class %s' % (
        pct('quan_exact', 'letters_both'), pct('buc_exact', 'letters_both'), pct('worn_exact', 'letters_both'),
        pct('worn_class', 'letters_both'), pct('true_worn_ok', 'true_worn_items')))
    lines.append('  wrong text flagged uncertain: %d, wrong text unflagged: %d' % (c['uncertain_and_wrong'], c['certain_and_wrong']))
    st = [k[7:] for k in c if k.startswith('stat_n_')]
    lines.append('stats: ' + ', '.join('%s %s' % (a, pct('stat_ok_' + a, 'stat_n_' + a)) for a in sorted(st)))
    lines.append('properties: true %d, tracker %d, both %d (recall %s, precision %s)' % (
        c['props_true'], c['props_trk'], c['props_both'], pct('props_both', 'props_true'), pct('props_both', 'props_trk')))
    for src in ('intrinsic', 'extrinsic', 'extrinsic_known', 'timed'):
        lines.append('  %s: recall %s of %d' % (src, pct('props_hit_' + src, 'props_true_' + src), c['props_true_' + src]))
    miss = sorted(((v, k) for k, v in c.items() if k.startswith('props_missed_p:')), reverse=True)[:25]
    lines.append('  most missed (state x prop): ' + ', '.join('%s %d' % (k[15:], v) for v, k in miss))
    mw = sorted(((v, k) for k, v in c.items() if k.startswith('missing_why:')), reverse=True)[:12]
    lines.append('  missing letters by last removal: ' + ', '.join('%s %d' % (k[12:], v) for v, k in mw))
    ph = sorted(((v, k) for k, v in c.items() if k.startswith('placeholder_why:')), reverse=True)[:12]
    lines.append('  placeholders by origin: ' + ', '.join('%s %d' % (k[16:], v) for v, k in ph))
    sw = sorted(((v, k) for k, v in c.items() if k.startswith('same_type_why:')), reverse=True)[:16]
    lines.append('  same-type text differences (origin:field): ' + ', '.join('%s %d' % (k[14:], v) for v, k in sw))
    fal = sorted(((v, k) for k, v in c.items() if k.startswith('props_false_p:')), reverse=True)[:20]
    lines.append('  most false: ' + ', '.join('%s %d' % (k[14:], v) for v, k in fal))
    lines.append('speed: frames layer %.1f s, state layer %.1f s over %d frames (%.1f us/frame state)' % (
        c['sec_frames_x1000'] / 1000, c['sec_state_x1000'] / 1000, c['frames'],
        1000.0 * c['sec_state_x1000'] / max(1, c['frames'])))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiers', default='early,mid,late')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--jobs', type=int, default=24)
    ap.add_argument('--out')
    ap.add_argument('--examples', type=int, default=6)
    ap.add_argument('--corpus', default='data/corpus')
    a = ap.parse_args()
    global CORPUS
    CORPUS = a.corpus
    gl = games(a.tiers.split(','), a.limit)
    tot = collections.Counter()
    ex = collections.defaultdict(list)
    by_tier = collections.defaultdict(collections.Counter)
    errs = []
    with mp.Pool(a.jobs, initializer=os.nice, initargs=(10,)) as pool:
        for name, res, err in pool.imap_unordered(run_one, gl, chunksize=1):
            if err:
                errs.append((name, err))
                continue
            c, e = res
            tot.update(c)
            tier = name.split('/')[0] + '/' + name.split('/')[1].split('_')[0][:2]
            by_tier[tier].update(c)
            for k, v in e.items():
                if len(ex[k]) < 40:
                    ex[k].extend(v[:2])
    print(report(tot, ex))
    for t in sorted(by_tier):
        print('\n== %s' % t)
        print(report(by_tier[t], ex))
    for k, v in sorted(ex.items(), key=lambda kv: -tot.get('_ex_' + kv[0], 0)):
        print('\n-- examples', k, tot.get('_ex_' + k, 0))
        for x in v[:a.examples]:
            print('   ', x)
    for n, e in errs[:5]:
        print('ERROR', n, e)
    print('errors:', len(errs))
    if a.out:
        json.dump({'total': tot, 'by_tier': by_tier, 'examples': ex, 'errors': errs}, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
