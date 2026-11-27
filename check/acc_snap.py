# acc_snap.py: accuracy of the tracker at the profile snapshot rows (score_turns.py SCORE_SNAP=1 results on the engine
# ground-truth sets) -> out/accuracy/ACC_SNAP.md. Per set: all snapshot rows, end rows, and by turns since the last full
# inventory listing the tracker read.
import json, os, sys, collections, glob

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
R = f'{paths.REPO}/eval/results_snap'
OUT = f'{paths.DATA}/out/accuracy'


def pct(a, b):
    return f'{100 * a / b:.1f}% ({b})' if b else '-'


def summarize(cells, sel):
    c = collections.Counter()
    for k, v in cells:
        if sel(k):
            c.update(v)
    return c


def lines_for(name, c):
    trkok = sum(v for k, v in c.items() if k.startswith('inv:trkok:'))
    row = {
        'snapshot rows': c['rows'],
        'status, all fields but score (command prompts)': pct(c['stc:all_ok_noscore'], c['stc:rows']),
        'inventory letters: recall': pct(c['inv:both'], c['inv:true']),
        'inventory letters: precision': pct(trkok, c['inv:trk']),
        'item text exact (of true items)': pct(c['txt:exact'], c['inv:true']),
        'item name right (of matched)': pct(c['name:ok'], c['inv:both']),
        'quantity right (of matched)': pct(c['quan:ok'], c['inv:both']),
        'BUC right (where truth shows it)': pct(c['buc:ok'], c['buc:known']),
        'enchantment right (where shown)': pct(c['spe:ok'], c['spe:known']),
        'worn exact (of matched)': pct(c['worn:exact'], c['inv:both']),
        'whole letter set exact (rows)': pct(c['inv:letterset_exact'], c['rows']),
        'whole inventory exact (rows)': pct(c['inv:state_exact'], c['rows']),
    }
    for cat in sorted({k.split(':', 2)[2] for k in c if k.startswith('pr:true:')}):
        row[f'property recall: {cat}'] = pct(c['pr:hit:' + cat], c['pr:true:' + cat])
    pt = sum(v for k, v in c.items() if k.startswith('pr:trk:'))
    pok = sum(v for k, v in c.items() if k.startswith('pr:trkok:'))
    row['property claims: precision'] = pct(pok, pt)
    return row


def recency(c):
    out = {}
    for b in ('0', '1-10', '11-100', '101-1000', '1000+', 'never'):
        t = c[f'sl:{b}:true']
        if t:
            out[b] = (c[f'sl:{b}:rows'], pct(c[f'sl:{b}:both'], t), pct(c[f'sl:{b}:exact'], t), pct(c[f'sl:{b}:quan'], c[f'sl:{b}:both']))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    md = ['# Tracker accuracy at the profile snapshot rows (engine ground truth)', '',
          'Snapshot rows = tools/snap.points: first arrival at each depth, level and branch; XL and turn checkpoints; end.',
          'Scored with nh-tracker eval/score_turns.py SCORE_SNAP=1 (same truth alignment and comparisons as the tracker',
          'evaluation). `_inv` sets have an `i` listing about every 100 turns, like players who check their inventory; the',
          'others have none. heldout* = never used for tracker development.', '']
    for f in sorted(glob.glob(f'{R}/*.json')):
        name = os.path.basename(f)[:-5]
        d = json.load(open(f))
        cells = [(k, v) for k, v in d['cells']]
        allc = summarize(cells, lambda k: True)
        endc = summarize(cells, lambda k: '|end' in k[0])
        a, e = lines_for(name, allc), lines_for(name, endc)
        md += [f'## {name} ({len(d["runtime"])} games, {len(d["errors"])} errors)', '', '| metric | all snapshot rows | end rows |',
               '|---|---|---|']
        md += [f'| {k} | {a.get(k, "-")} | {e.get(k, "-")} |' for k in a]
        md += ['', 'By turns since the last full inventory listing the tracker read (all snapshot rows):', '',
               '| since listing | rows | letters recall | text exact | quantity right |', '|---|---|---|---|---|']
        for b, (n, r, x, q) in recency(allc).items():
            md.append(f'| {b} | {n} | {r} | {x} | {q} |')
        md.append('')
    open(f'{OUT}/ACC_SNAP.md', 'w').write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
