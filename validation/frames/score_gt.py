# score_gt.py DIR [--examples N] [--json OUT]: the frame layer (tracker/frames.py) on engine ground truth made by run_gt.sh.
# Per settled frame (one per input wait j, showing state K j-1):
#   status: every parsed field vs blstats at command waits (misc 0,0,0, no menu);
#   turn:   the frame's turn counter vs moves;
#   messages: the tracker's messages that first appear at wait j vs the message-window putstr calls of key j-1 (P lines),
#             compared joined with two spaces (the tty page) and message by message;
#   windows: a window is detected at every wait where the engine shows a tty menu ('(end)'/'(n of m)', K menu=1), and
#            inventory windows list exactly the engine's inventory strings (V i).
import collections, difflib, glob, json, os, sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gtload import load
from tracker.frames import process
from tracker import status as S

T0 = 1600000000
BL = {'st_raw': 3, 'dx': 4, 'co': 5, 'in': 6, 'wi': 7, 'ch': 8, 'score': 9, 'hp': 10, 'hpmax': 11, 'depth': 12, 'gold': 13,
      'pw': 14, 'pwmax': 15, 'ac': 16, 'hd': 17, 'xl': 18, 'exp': 19, 'turn': 20}
HUNGER = {0: 'Satiated', 1: None, 2: 'Hungry', 3: 'Weak', 4: 'Fainting', 5: 'Fainted', 6: 'Starved'}
ENC = {0: None, 1: 'Burdened', 2: 'Stressed', 3: 'Strained', 4: 'Overtaxed', 5: 'Overloaded'}
ALIGN = {-1: 'Chaotic', 0: 'Neutral', 1: 'Lawful', -128: 'Unaligned'}


def norm(s):
    return ' '.join(s.split())


def score_game(gtp, recp, C, ex, nex, capture=True):
    gt = load(gtp)
    g = process(recp, rows=24, cols=80, capture=capture)
    F = g.frames
    waits = (F['t'] // 1000000 - T0).tolist()
    stat_at = {}
    k = 0
    st_list = g.status
    cur = None
    for fi in range(len(waits)):
        while k < len(st_list) and st_list[k][0] <= fi:
            cur = st_list[k]
            k += 1
        stat_at[fi] = cur if cur is not None and cur[0] == fi or (cur is not None and F['status_ok'][fi] > 0) else None
    # messages per wait
    tm = collections.defaultdict(list)
    typed = collections.defaultdict(list)
    for m in g.messages:
        tm[waits[m['f']]].append(m['text'])
        typed[waits[m['f']]].append(bool(m.get('typed')))
    win_at = {fi: F['win'][fi] for fi in range(len(waits))}
    seq_g, seq_t = [], []
    for fi, j in enumerate(waits):
        st = gt.get(j - 1)
        if st is None or st['bl'] is None:
            continue
        C['frames'] += 1
        bl = st['bl']
        cmd = st['misc'] == (0, 0, 0) and not st['menu']
        # turn counter
        if cmd:
            C['turn_n'] += 1
            if F['turn'][fi] != bl[20]:
                C['turn_bad'] += 1
                if len(ex['turn']) < nex:
                    ex['turn'].append((os.path.basename(recp), fi, j, int(F['turn'][fi]), bl[20]))
        # status
        if cmd:
            sv = stat_at.get(fi)
            if sv is None or F['status_ok'][fi] != 2:
                C['status_missing'] += 1
                if len(ex['status_missing']) < nex:
                    ex['status_missing'].append((os.path.basename(recp), fi, j))
            else:
                d = sv[1]
                for f, b in BL.items():
                    if f not in d:
                        continue
                    want = bl[b]
                    if f == 'hd' and bl[17] == 0:
                        continue
                    C['f_' + f] += 1
                    if d[f] != want:
                        C['bad_' + f] += 1
                        if len(ex['field']) < nex:
                            ex['field'].append((os.path.basename(recp), fi, j, f, d[f], want))
                for f, want, got in (('hunger', HUNGER.get(bl[21]), d.get('hunger')), ('enc', ENC.get(bl[22]), d.get('enc')),
                                     ('conds', bl[25], S.cond_mask(d.get('conds'))), ('align', ALIGN.get(bl[26]), d.get('align'))):
                    C['f_' + f] += 1
                    if want != got:
                        C['bad_' + f] += 1
                        if len(ex['field']) < nex:
                            ex['field'].append((os.path.basename(recp), fi, j, f, got, want))
                if 'turn' not in d:
                    C['no_T'] += 1
        # messages
        gp = [t.strip() for a, t in st['P'] if t.strip()]
        tp = [t.strip() for t in tm.get(j, [])]
        # a getlin prompt's typed answer is on screen but not in the putstr call: compare the prompt part
        for q, ty in enumerate(typed.get(j, [])):
            if ty:
                for m in gp:
                    if tp[q].startswith(m) and tp[q] != m:
                        tp[q] = m
                        break
        if j <= 1:
            continue  # the hook is installed after nle_start: putstr calls begun inside it are not logged
        if gp or tp:
            C['msg_waits'] += 1
            if '  '.join(gp) == '  '.join(tp):
                C['msg_waits_ok'] += 1
            elif len(ex['msg']) < nex:
                ex['msg'].append((os.path.basename(recp), fi, j, gp, tp))
            joined = '  '.join(tp)
            for m in gp:
                C['gt_msgs'] += 1
                if m in joined:
                    C['gt_msgs_found'] += 1
            jg = '  '.join(gp)
            for m in tp:
                C['trk_msgs'] += 1
                if m in jg:
                    C['trk_msgs_ok'] += 1
        # windows
        if st['menu']:
            C['menu_waits'] += 1
            if win_at[fi] >= 0:
                C['menu_found'] += 1
            elif len(ex['menu']) < nex:
                ex['menu'].append((os.path.basename(recp), fi, j))
        elif win_at[fi] >= 0:
            C['win_no_gt_menu'] += 1
        if win_at[fi] >= 0:
            w = g.windows[win_at[fi]]
            C['win_kind_' + w['kind']] += 1
            if w['kind'] == 'inventory' and st['key'] == ord('i'):
                inv = {l: t for l, c, t in st['inv']}
                got = [(it['letter'], it['text']) for it in w['items'] if 'letter' in it]
                C['inv_windows'] += 1
                C['inv_items'] += len(got)
                C['inv_items_ok'] += sum(1 for l, t in got if inv.get(l) == t)
                C['inv_items_cut'] += sum(1 for it in w['items'] if it.get('cut'))
                C['inv_items_cut_prefix_ok'] += sum(1 for it in w['items'] if it.get('cut') and
                                                    (inv.get(it['letter']) or '').startswith(it['text']))
                if w['npages'] in (None, 1):
                    C['inv_windows_1page'] += 1
                    if sorted(got) == sorted(inv.items()):
                        C['inv_windows_1page_exact'] += 1
                    elif len(ex['inv']) < nex:
                        ex['inv'].append((os.path.basename(recp), fi, j, sorted(set(got) ^ set(inv.items()))[:6]))
                elif any(inv.get(l) != t for l, t in got) and len(ex['inv']) < nex:
                    ex['inv'].append((os.path.basename(recp), fi, j, [(l, t, inv.get(l)) for l, t in got if inv.get(l) != t][:6]))
    # every displayed GT message (all waits, also those that are not settled frames under --typeahead) and every tracker
    # message, each with its wait index
    for j in sorted(gt):
        if j + 1 >= 2:
            seq_g.extend((t.strip(), j + 1) for a, t in gt[j]['P'] if t.strip())
    prompts = sorted({t.strip() for j in gt for a, t in gt[j]['P'] if a & 32 and t.strip()}, key=len, reverse=True)
    for m in g.messages:
        w = waits[m['f']]
        if w >= 2:
            txt = m['text'].strip()
            for t in prompts:
                if txt.startswith(t + ' ') and (m.get('typed') or t == '#' or t.endswith(('?', ':'))):
                    txt = t  # a getlin answer is on screen, the putstr call has the prompt only
                    break
            seq_t.append((txt, w))
    # whole-game message sequence: alignment by text, then timing (a message whose putstr blocks in more() is logged at
    # the next wait, gtmsg/gt_hook.c), so a match within one wait counts
    sm = difflib.SequenceMatcher(None, [x for x, _ in seq_g], [x for x, _ in seq_t], autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for q in range(n):
            C['seq_match'] += 1
            dj = seq_t[b + q][1] - seq_g[a + q][1]
            C['seq_dt_%+d' % max(-2, min(2, dj))] += 1
            if abs(dj) > 1 and len(ex['seq_late']) < nex:
                ex['seq_late'].append((os.path.basename(recp), seq_g[a + q], seq_t[b + q]))
    C['seq_gt'] += len(seq_g)
    C['seq_trk'] += len(seq_t)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal' and len(ex['seq_diff']) < nex:
            ex['seq_diff'].append((os.path.basename(recp), tag, seq_g[i1:i2][:3], seq_t[j1:j2][:3]))
    return g


def main():
    d = sys.argv[1]
    nex = int(sys.argv[sys.argv.index('--examples') + 1]) if '--examples' in sys.argv else 5
    suffix = sys.argv[sys.argv.index('--suffix') + 1] if '--suffix' in sys.argv else '.v1.ttyrec.bz2'
    capture = '--no-capture' not in sys.argv
    C = collections.Counter()
    ex = collections.defaultdict(list)
    secs = []
    games = sorted(glob.glob(os.path.join(d, '*.gt.bz2')))
    for gtp in games:
        recp = gtp.replace('.gt.bz2', suffix)
        g = score_game(gtp, recp, C, ex, nex, capture)
        secs.append(g.meta['sec'])
        C['games'] += 1
    out = dict(C)
    out['sec_total'] = round(sum(secs), 2)
    print(json.dumps(out, sort_keys=True))
    for k, v in ex.items():
        print('==', k)
        for x in v:
            print('  ', x)
    if '--json' in sys.argv:
        json.dump({'counts': out, 'examples': ex}, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
