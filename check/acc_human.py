# acc_human.py: tracker end state vs the NAO dumplog for the sampled human games the stream reconciled (quality.reconcile)
# -> out/accuracy/ACC_HUMAN.md. Pooled over games; also by interface and by whether the tracker reached the dumplog's turn.
import os, re, sys, gzip, glob, json, collections

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
P = paths.DATA


def pct(a, b):
    return f'{100 * a / b:.1f}% ({a:,}/{b:,})' if b else '-'


def main():
    by = {}
    gen = lambda f: int(re.search(r'_fix(\d*)\.', f).group(1) or 1) if '_fix' in f else 0
    for f in sorted(glob.glob(f'{P}/out/quality/nld-nao-dir-??*.jsonl.gz'), key=lambda f: (gen(f), f)):
        for line in gzip.open(f, 'rt'):
            q = json.loads(line)
            if q.get('reconcile'):
                by[q['gameid']] = q  # later re-run generations come last and replace earlier records
    G = list(by.values())
    md = ['# Tracker end state vs NAO dumplogs (human games)', '',
          f'{len(G)} reconciled games: a stratified sample of 3.6 games (max depth 1-9 / 10-24 / 25+) whose dumplog exists on',
          'archive.alt.org, scored when the stream processed their part. The dumplog is the game\'s true end state (identified).', '']
    groups = collections.OrderedDict()
    groups['all'] = G
    groups['complete (tracker reached the dumplog turn)'] = [q for q in G if q['reconcile'].get('complete')]
    for itf in ('tty', 'curses'):
        groups[f'{itf}, complete'] = [q for q in G if q.get('interface') == itf and q['reconcile'].get('complete')]
    md += ['| measure | ' + ' | '.join(groups) + ' |', '|---|' + '---|' * len(groups)]

    def s(gs, k):
        return sum((q['reconcile'].get(k) or 0) for q in gs)
    rows = [('games', lambda gs: f'{len(gs):,}'),
            ('status fields equal', lambda gs: pct(s(gs, 'status_equal'), s(gs, 'status_fields'))),
            ('dumplog letters found (recall)', lambda gs: pct(s(gs, 'both'), s(gs, 'dumplog_items'))),
            ('tracker letters in dumplog (precision)', lambda gs: pct(s(gs, 'both'), s(gs, 'tracker_items'))),
            ('type: same or appearance of it', lambda gs: pct(sum(sum(v for k, v in (q['reconcile'].get('type') or {}).items() if k != 'mismatch' and k != 'placeholder') for q in gs), s(gs, 'both'))),
            ('type mismatch', lambda gs: pct(s(gs, 'n_type_mismatch'), s(gs, 'both'))),
            ('placeholder (letter known, item not)', lambda gs: pct(sum((q['reconcile'].get('type') or {}).get('placeholder', 0) for q in gs), s(gs, 'both'))),
            ('quantity equal', lambda gs: pct(s(gs, 'quan_equal'), s(gs, 'both'))),
            ('BUC right where shown', lambda gs: pct(s(gs, 'buc_equal'), s(gs, 'buc_shown'))),
            ('enchantment right where shown', lambda gs: pct(s(gs, 'spe_equal'), s(gs, 'spe_shown'))),
            ('worn equal', lambda gs: pct(s(gs, 'worn_equal'), s(gs, 'both'))),
            ('properties: dumplog ones found', lambda gs: pct(s(gs, 'props_both'), s(gs, 'props_dumplog'))),
            ('properties: tracker ones confirmed', lambda gs: pct(s(gs, 'props_both'), s(gs, 'props_tracker'))),
            ('games whole letter set equal', lambda gs: pct(sum(1 for q in gs if not q['reconcile'].get('n_missing') and not q['reconcile'].get('n_extra')), len(gs)))]
    for name, fn in rows:
        md.append(f'| {name} | ' + ' | '.join(fn(gs) for gs in groups.values()) + ' |')
    rel = collections.Counter()
    for q in G:
        rel.update(q['reconcile'].get('type') or {})
    md += ['', 'Type relation of matched letters (tracker vs dumplog): ' + ', '.join(f'{k} {v:,}' for k, v in rel.most_common()), '',
           'Status fields that differ most often: ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(
               f for q in G for f in q['reconcile'].get('status_diff') or []).most_common(8))]
    open(f'{P}/out/accuracy/ACC_HUMAN.md', 'w').write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
