#!/usr/bin/env python3
"""Markdown tables from eval/results/*.json (score_turns.py, human_eval.py).
    python eval/tables.py > eval/results/tables.md"""
import collections
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, 'eval', 'results')
for _i, _a in enumerate(sys.argv):
    if _a == '--dir':
        R = os.path.abspath(sys.argv[_i + 1])  # results directory (default eval/results)
CLS_NAME = {')': 'weapon', '[': 'armor', '=': 'ring', '"': 'amulet', '(': 'tool', '%': 'food', '!': 'potion',
            '?': 'scroll', '+': 'spellbook', '/': 'wand', '$': 'gold', '*': 'gem/stone', '`': 'boulder/statue',
            '0': 'iron ball', '_': 'chain'}
FAMS = ('early-trainer', 'early-masked', 'mid-champion', 'late-random', 'late-humankit')
DBINS = ('01-02', '03-05', '06-10', '11-20', '21-30', '31+')
TBINS = ('0-500', '500-2K', '2K-10K', '10K-30K', '30K+')


def load(name):
    r = json.load(open(os.path.join(R, name)))
    return r


def agg(r, fam=None, d=None, t=None, fams=None, mid=False):
    c = collections.Counter()
    for (f_, d_, t_), v in r['cells']:
        if f_.endswith(':mid') != mid:
            continue
        f_ = f_.replace(':mid', '')
        if fam and f_ != fam or fams and f_ not in fams or d and d_ != d or t and t_ != t:
            continue
        c.update(v)
    return c


def pct(c, a, b):
    return '%.1f' % (100.0 * c[a] / c[b]) if c[b] else '-'


def pct2(c, a, b):
    return '%.2f' % (100.0 * c[a] / c[b]) if c[b] else '-'


KNOWN = ('intr:level', 'intr:outside-start', 'intr:outside-announced', 'intr:form')


EVB = ('0', '1', '2-10', '11-100', '101+', 'superseded', 'never')


def event_recall(c, fld, kind, within):
    """share of true changes the tracker showed within `within` turns ('0', '1', '10'); a change superseded before it
    was shown, or never shown, counts as missed"""
    pre = 'lag:%s:%s:' % (fld, kind)
    n = sum(c[pre + b] for b in EVB)
    ok = sum(c[pre + b] for b in {'0': ('0',), '1': ('0', '1'), '10': ('0', '1', '2-10')}[within])
    return (ok, n)


def headline(c):
    known_t = sum(c['pr:true:' + k] for k in KNOWN)
    known_h = sum(c['pr:hit:' + k] for k in KNOWN)
    trk_intr = sum(c['pr:trk:' + k] for k in ('level', 'outside', 'proof/enlight', 'form'))
    trk_intr_ok = sum(c['pr:trkok:' + k] for k in ('level', 'outside', 'proof/enlight', 'form'))
    trk_all = sum(v for k, v in c.items() if k.startswith('pr:trk:'))
    trk_all_ok = sum(v for k, v in c.items() if k.startswith('pr:trkok:'))
    return {
        'rows': c['rows'],
        'status_all': pct(c, 'stc:all_ok_noscore', 'stc:rows'),
        'let_rec': pct(c, 'inv:both', 'inv:true'), 'let_prec': pct(c, 'inv:both', 'inv:trk'),
        'text': pct(c, 'txt:exact', 'inv:both'), 'name': pct(c, 'name:ok', 'inv:both'),
        'plh': pct(c, 'txt:placeholder', 'inv:both'),
        'quan': pct(c, 'quan:ok', 'inv:both'), 'buc': pct(c, 'buc:ok', 'buc:known'),
        'spe': pct(c, 'spe:ok', 'spe:known'), 'chg': pct(c, 'chg:ok', 'chg:known'),
        'eros': pct(c, 'eros:ok', 'eros:shown'), 'worn': pct(c, 'worn:true_ok', 'worn:true'),
        'inv_exact': pct(c, 'inv:state_exact', 'rows'), 'letset': pct(c, 'inv:letterset_exact', 'rows'),
        'intr_known': '%.1f' % (100.0 * known_h / known_t) if known_t else '-',
        'intr_hidden': pct(c, 'pr:hit:intr:outside-silent', 'pr:true:intr:outside-silent'),
        'ext_known': pct(c, 'pr:hit:ext:known', 'pr:true:ext:known'),
        'ext_hidden': pct(c, 'pr:hit:ext:hidden', 'pr:true:ext:hidden'),
        'intr_prec': '%.1f' % (100.0 * trk_intr_ok / trk_intr) if trk_intr else '-',
        'all_prec': '%.2f' % (100.0 * trk_all_ok / trk_all) if trk_all else '-',
        'name_rec': pct(c, 'name:ok', 'inv:true'),
        'score_shown': '%.1f' % (100.0 * c['stc:ok:score'] / (c['stc:n:score'] - c['stc:unk:score']))
        if c['stc:n:score'] - c['stc:unk:score'] else '-',
        'score_unk': pct(c, 'stc:unk:score', 'stc:n:score'),
        'score': pct(c, 'stc:ok:score', 'stc:n:score'),
        'cont_listed': pct(c, 'cont:listed', 'cont:containers'),
        'cont_type': pct(c, 'cont:type', 'cont:true_stacks'),
        'cont_type_quan': pct(c, 'cont:type_quan', 'cont:true_stacks'),
        'containers': c['cont:containers'],
        'ate': pct(c, 'cd:ok:ate', 'cd:n:ate'),
        'disco': pct(c, 'disco:ok', 'disco:trk'),
    }


HCOLS = [('rows', 'rows'), ('status_all', 'status: all fields but score (command rows)'), ('let_rec', 'letters recall'),
         ('let_prec', 'letters precision'), ('text', 'text exact'), ('name', 'same name'), ('plh', 'placeholder'),
         ('quan', 'quantity'), ('buc', 'BUC (known)'), ('spe', 'ench (known)'), ('chg', 'charges (known)'),
         ('eros', 'erosion (shown)'), ('worn', 'worn slot'), ('letset', 'rows: letter set exact'),
         ('inv_exact', 'rows: inventory exact'), ('intr_known', 'intrinsics knowable: recall'),
         ('intr_hidden', 'intrinsics silent: recall'), ('ext_known', 'extrinsics item known: recall'),
         ('ext_hidden', 'extrinsics item unknown: recall'), ('intr_prec', 'intrinsic claims: precision'),
         ('all_prec', 'all property claims: precision')]


def table(rows, cols, head):
    out = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in rows:
        out.append('| ' + ' | '.join(str(x) for x in r) + ' |')
    return '\n'.join(out)


def headline_table(groups):
    """groups: [(label, counter)] -> metrics as rows, groups as columns"""
    hs = [(lab, headline(c)) for lab, c in groups]
    rows = []
    for k, lab in HCOLS:
        rows.append([lab] + [h[k] for _, h in hs])
    return table(rows, None, ['metric'] + [lab for lab, _ in hs])


def status_table(c):
    fields = ('str', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'hd', 'exp',
              'score', 'gold', 'depth', 'turn', 'hunger', 'enc', 'conds')
    rows = []
    for f in fields:
        if c['st:n:' + f] == 0:
            continue
        rows.append([f, c['stc:n:' + f], pct2(c, 'stc:ok:' + f, 'stc:n:' + f), c['st:n:' + f] - c['stc:n:' + f],
                     pct2(collections.Counter({'a': c['st:ok:' + f] - c['stc:ok:' + f],
                                               'b': c['st:n:' + f] - c['stc:n:' + f]}), 'a', 'b')])
    return table(rows, None, ['field', 'rows at a command prompt', 'exact %', 'rows mid-command', 'exact %'])


def class_table(c):
    rows = []
    for s in (')', '[', '=', '"', '(', '%', '!', '?', '+', '/', '*', '`', '0', '_', '$'):
        n = c['inv:true:' + s]
        if not n and not c['inv:trk:' + s]:
            continue
        rows.append([CLS_NAME[s], n, pct(c, 'inv:both:' + s, 'inv:true:' + s), pct(c, 'inv:both_cls:' + s, 'inv:true:' + s),
                     c['inv:trk:' + s], pct(c, 'inv:trkok:' + s, 'inv:trk:' + s),
                     pct(c, 'txt:exact:' + s, 'inv:both:' + s), pct(c, 'name:ok:' + s, 'inv:both:' + s),
                     pct(c, 'quan:ok:' + s, 'inv:both:' + s)])
    rows.append(['class unknown (placeholder)', '', '', '', c['inv:trk:unk'], pct(c, 'inv:trkok:unk', 'inv:trk:unk'),
                 '', '', ''])
    return table(rows, None, ['true class', 'true items', 'letter recall %', 'letter+class recall %', 'tracker items',
                              'precision %', 'text exact %', 'same name %', 'quantity %'])


def by_dim_table(r, dim, vals):
    groups = []
    for v in vals:
        c = agg(r, **{dim: v})
        if c['rows']:
            groups.append((v, c))
    keys = ['rows', 'status_all', 'let_rec', 'let_prec', 'text', 'name', 'quan', 'buc', 'spe', 'worn',
            'intr_known', 'intr_hidden', 'ext_known', 'ext_hidden', 'all_prec']
    lab = dict(HCOLS)
    hs = [(g, headline(c)) for g, c in groups]
    rows = [[lab[k]] + [h[k] for _, h in hs] for k in keys]
    return table(rows, None, ['metric'] + [g for g, _ in hs])


PROP_CATS = [('intr:level', 'intrinsic from the role/race level table'),
             ('intr:outside-start', 'intrinsic held from turn 1 (role kit)'),
             ('intr:outside-announced', 'intrinsic gained with a message on screen'),
             ('intr:outside-silent', 'intrinsic gained with no message on screen'),
             ('intr:form', 'intrinsic of the polymorph form'),
             ('ext:known', 'extrinsic, conferring item shows its type'),
             ('ext:hidden', 'extrinsic, conferring item unidentified'),
             ('timed:status', 'timed, shown on the status line'),
             ('timed:announced', 'timed, gained with a message on screen'),
             ('timed:silent', 'timed, no message on screen'),
             ('timed:start', 'timed, held from turn 1')]


def prop_table(c):
    rows = []
    for k, lab in PROP_CATS:
        if c['pr:true:' + k]:
            rows.append([lab, c['pr:true:' + k], pct(c, 'pr:hit:' + k, 'pr:true:' + k)])
    return table(rows, None, ['true active property (row x property)', 'count', 'tracker has it %'])


def prec_table(c):
    rows = []
    for k in ('level', 'outside', 'proof/enlight', 'form', 'equipment', 'status', 'timed'):
        if c['pr:trk:' + k]:
            strict = pct(c, 'pr:trkok_intr:' + k, 'pr:trk:' + k) if k in ('level', 'outside', 'proof/enlight', 'form') else ''
            rows.append([k, c['pr:trk:' + k], pct2(c, 'pr:trkok:' + k, 'pr:trk:' + k), strict])
    return table(rows, None, ['tracker source', 'claims (row x property)', 'true (any source) %', 'true as an intrinsic %'])


def top(c, prefix, n=12):
    xs = sorted(((v, k[len(prefix):]) for k, v in c.items() if k.startswith(prefix)), reverse=True)[:n]
    return ', '.join('%s %d' % (k, v) for v, k in xs)


LAGB = ('0', '1', '2-10', '11-100', '101+', 'superseded', 'never')


def lag_table(c):
    kinds = sorted({tuple(k.split(':')[1:-1]) for k in c if k.startswith('lag:')})
    rows = []
    order = {'present': 0, 'text': 1, 'name': 2, 'quan': 3, 'buc': 4, 'spe': 5, 'worn': 6, 'prop': 7}
    kinds.sort(key=lambda x: (order.get(x[0], 9), x[1:]))
    for kd in kinds:
        pre = 'lag:' + ':'.join(kd) + ':'
        n = sum(c[pre + b] for b in LAGB)
        if n < 50:
            continue
        rows.append([' '.join(kd), n] + ['%.1f' % (100.0 * c[pre + b] / n) for b in LAGB])
    return table(rows, None, ['field / change', 'changes'] + ['%s %%' % b for b in
                                                              ('same row', '1 turn', '2-10 turns', '11-100', '>100',
                                                               'superseded', 'never')])


def prov_table(c):
    rows = []
    for k in sorted({k[7:] for k in c if k.startswith('prov:n:')}, key=lambda x: -c['prov:n:' + x]):
        rows.append([k, c['prov:n:' + k], pct(c, 'prov:exact:' + k, 'prov:n:' + k), pct(c, 'prov:name:' + k, 'prov:n:' + k)])
    rows.append(['flag u=1 (may have changed)', c['u:1:n'], '%.1f' % (100.0 - 100.0 * c['u:1:wrong'] / c['u:1:n']) if c['u:1:n'] else '-', ''])
    rows.append(['flag u=0', c['u:0:n'], '%.1f' % (100.0 - 100.0 * c['u:0:wrong'] / c['u:0:n']) if c['u:0:n'] else '-', ''])
    return table(rows, None, ['provenance k', 'tracker items (row x letter, incl. extra)', 'text exact %', 'same name %'])


SLB = ('0', '1-10', '11-100', '101-1000', '1000+', 'never')


def since_table(c):
    rows = []
    for b in SLB:
        if not c['sl:%s:rows' % b]:
            continue
        rows.append([b, c['sl:%s:rows' % b], pct(c, 'sl:%s:both' % b, 'sl:%s:true' % b),
                     pct(c, 'sl:%s:both' % b, 'sl:%s:trk' % b), pct(c, 'sl:%s:exact' % b, 'sl:%s:both' % b),
                     pct(c, 'sl:%s:quan' % b, 'sl:%s:both' % b)])
    return table(rows, None, ['turns since the last full inventory listing', 'rows', 'letters recall %',
                              'letters precision %', 'text exact %', 'quantity %'])


def runtime_table(rts):
    rows = []
    by = collections.defaultdict(list)
    for x in rts:
        by[x['family']].append(x)
    allx = [x for x in rts]
    for fam in list(FAMS) + ['all']:
        xs = allx if fam == 'all' else by.get(fam, [])
        if not xs:
            continue
        fr = sum(x['frames'] for x in xs)
        sf = sum(x['sec_frames'] for x in xs)
        ss = sum(x['sec_state'] for x in xs)
        per = sorted(x['sec_frames'] + x['sec_state'] for x in xs)
        rows.append([fam, len(xs), fr, '%.0f' % (1e6 * sf / fr), '%.0f' % (1e6 * ss / fr),
                     '%.2f' % statistics.median(per), '%.2f' % per[-1],
                     '%.0f' % statistics.median(x['bytes'] / 1024 for x in xs)])
    return table(rows, None, ['family', 'games', 'settled frames', 'frame layer us/frame', 'state layer us/frame',
                              'median s/game', 'max s/game', 'median ttyrec KB (bz2)'])


def main():
    out = []
    cor = load('corpus.json')
    inv = load('corpus_inv.json')
    ca, ci = agg(cor), agg(inv)
    out.append('## Headline\n')
    out.append(headline_table([('corpus (911, no i)', ca), ('corpus_inv (42, i ~ every 100 turns)', ci)] +
                              [(f, agg(cor, fam=f)) for f in FAMS]))
    cm, cim = agg(cor, mid=True), agg(inv, mid=True)
    out.append('\n## Rows on mid-command waits (yn / --More-- / getline / menu), for reference\n')
    out.append(headline_table([('corpus mid-command rows', cm), ('corpus_inv mid-command rows', cim)]))
    sc = collections.Counter(ca)
    sc.update(cm)
    out.append('\n## Status fields (corpus)\n')
    out.append(status_table(sc))
    out.append('\n## Inventory by class (corpus)\n')
    out.append(class_table(ca))
    out.append('\n## Inventory by class (corpus_inv)\n')
    out.append(class_table(ci))
    out.append('\n## By depth (corpus)\n')
    out.append(by_dim_table(cor, 'd', DBINS))
    out.append('\n## By turn (corpus)\n')
    out.append(by_dim_table(cor, 't', TBINS))
    out.append('\n## By depth (corpus_inv)\n')
    out.append(by_dim_table(inv, 'd', DBINS))
    out.append('\n## By turn (corpus_inv)\n')
    out.append(by_dim_table(inv, 't', TBINS))
    for lab, c in (('corpus', ca), ('corpus_inv', ci), ('corpus agent keys (early+mid)', agg(cor, fams=FAMS[:3])),
                   ('corpus scenarios (late)', agg(cor, fams=FAMS[3:]))):
        out.append('\n## Properties: recall by how the property is held (%s)\n' % lab)
        out.append(prop_table(c))
        out.append('\n## Properties: precision by tracker source (%s)\n' % lab)
        out.append(prec_table(c))
        out.append('\nmost missed: ' + top(c, 'prmiss:'))
        out.append('\nmost false: ' + top(c, 'prfalse:'))
    out.append('\n## Lag after a true change (corpus)\n')
    out.append(lag_table(ca))
    out.append('\n## Lag after a true change (corpus_inv)\n')
    out.append(lag_table(ci))
    out.append('\n## Accuracy by turns since the last inventory listing (corpus_inv)\n')
    out.append(since_table(ci))
    out.append('\n## Provenance calibration (corpus)\n')
    out.append(prov_table(ca))
    out.append('\n## Provenance calibration (corpus_inv)\n')
    out.append(prov_table(ci))
    out.append('\n## Conduct counters (corpus): exact / lower / higher %\n')
    rows = []
    for nm in ('wishes', 'prayers', 'ate', 'read', 'polyself'):
        rows.append([nm, ca['cd:n:' + nm], pct(ca, 'cd:ok:' + nm, 'cd:n:' + nm), pct(ca, 'cd:low:' + nm, 'cd:n:' + nm),
                     pct(ca, 'cd:high:' + nm, 'cd:n:' + nm)])
    out.append(table(rows, None, ['counter', 'rows', 'exact %', 'tracker lower %', 'tracker higher %']))
    out.append('\nidentified appearances (disco): %d claims, %s%% correct' % (ca['disco:trk'], pct(ca, 'disco:ok', 'disco:trk')))
    out.append('\n## Error counts (row x letter, corpus)\n')
    out.append(', '.join('%s %d' % (k[4:], v) for k, v in sorted(ca.items(), key=lambda kv: -kv[1]) if k.startswith('err:')))
    out.append('\n## Runtime (corpus, one core per game)\n')
    out.append(runtime_table(cor['runtime']))
    sk = collections.Counter()
    for x in cor['runtime']:
        sk.update(x['skipped'])
    out.append('\nrows: %d written, %d scored; skipped %s' % (sum(x['rows'] for x in cor['runtime']),
                                                             sum(x['scored'] for x in cor['runtime']), dict(sk)))
    wt = collections.Counter({k[10:]: v for k, v in sc.items() if k.startswith('rows_wait:')})
    out.append('\nscored rows by the wait kind of their frame: %s' % dict(wt))
    print('\n'.join(out))



def human_tables():
    r = load('human.json')
    out = ['## Human games: end state vs dumplog\n']
    rows = []
    for g in r:
        rc = g.get('reconcile')
        name = g['ttyrec'].replace('.ttyrec.bz2', '')
        if not rc:
            continue
        inv = rc['inventory']
        ty = inv['type']
        pr = rc['props']
        wi = rc['conduct'].get('wishes')
        rows.append([name, g['interface'], rc.get('version') or g['version'], 'yes' if rc['complete'] else 'no (%s of %s turns)' % (rc['final_turn'], rc['dumplog_moves']),
                     '%d/%d' % (inv['both'], inv['dumplog_items']), len(inv['extra']),
                     ' '.join('%s %d' % (k, v) for k, v in sorted(ty.items(), key=lambda kv: -kv[1])),
                     '%d/%d' % (inv['quan_equal'], inv['both']), '%d/%d' % (inv['buc_equal'], inv['buc_shown']),
                     '%d/%d' % (inv['spe_equal'], inv['spe_shown']), '%d/%d' % (inv['worn_equal'], inv['both']),
                     '%d/%d' % (rc['status']['equal'], rc['status']['fields']),
                     '%d/%d' % (pr['with_identities']['both'], len(pr['dumplog'])),
                     ', '.join(pr['with_identities']['missed']) or '-', ', '.join(pr['with_identities']['extra']) or '-',
                     '%s/%s' % tuple(wi) if wi else '-'])
    out.append(table(rows, None, ['game', 'ui', 'version', 'file reaches the end', 'dumplog letters found', 'extra letters',
                                  'type relation', 'quantity', 'BUC (where tracker shows it)', 'ench (where shown)',
                                  'worn', 'status fields', 'properties found', 'missed', 'extra', 'wishes trk/dump']))
    out.append('\n## Human games: inventory prediction at each full listing\n')
    rows = []
    for g in r:
        L = collections.Counter({k[6:]: v for k, v in g['listing'].items() if k.startswith('plain:')})
        cand = g['listing'].get('candidates:listings', 0)
        cls = g['listing'].get('class:listings', 0)
        drop = g['listing'].get('candidates:dropped', 0) + g['listing'].get('class:dropped', 0)
        if not L['listings'] and not cand and not cls:
            continue
        rows.append([g['ttyrec'].replace('.ttyrec.bz2', ''), g['interface'], g['version'], L['listings'],
                     pct(L, 'both', 'listed'), pct(L, 'both', 'pred'), pct(L, 'text_exact', 'both'),
                     pct(L, 'name_ok', 'both'), pct(L, 'quan_ok', 'both'), pct(L, 'buc_ok', 'buc_shown'),
                     pct(L, 'spe_ok', 'spe_shown'), pct(L, 'worn_ok', 'both'), pct(L, 'letterset_exact', 'listings'),
                     '%d (%d letters dropped)' % (cand + cls, drop) if cand + cls else '0',
                     g.get('page_misreads', 0)])
    out.append(table(rows, None, ['game', 'ui', 'version', 'full listings', 'letters recall %', 'letters precision %',
                                  'text exact %', 'same name %', 'quantity %', 'BUC %', 'ench %', 'worn %',
                                  'listings with exact letter set %', 'subset lists read as the full inventory',
                                  'later pages of titled menus read as inventory']))
    out.append('\n## Human games: runtime (one core)\n')
    rows = []
    for g in r:
        fr = g['frames']
        rows.append([g['ttyrec'].replace('.ttyrec.bz2', ''), g['interface'], '%dx%d' % tuple(g['size']), fr, g['rows'],
                     g['final_turn'], '%.0f' % (g['bytes'] / 1024), '%.2f' % g['sec_frames'], '%.2f' % g['sec_state'],
                     '%.0f' % (1e6 * g['sec_frames'] / max(1, fr)), '%.0f' % (1e6 * g['sec_state'] / max(1, fr))])
    out.append(table(rows, None, ['game', 'ui', 'terminal', 'settled frames', 'rows', 'last turn', 'ttyrec KB',
                                  'frame layer s', 'state layer s', 'frame us/frame', 'state us/frame']))
    return '\n'.join(out)


# ---------------------------------------------------------------- eval/FIXES.md tables (pre-fix vs post-fix)

FIX_SETS = [('corpus', 'corpus (911, no i)'), ('corpus_inv', 'corpus_inv (42, i page 1)'),
            ('corpus_inv_paged', 'corpus_inv_paged (71, i paged)'), ('heldout', 'held-out (150, no i)'),
            ('heldout_inv', 'held-out (150, i paged)'), ('var_longname', 'long name (35)')]
FIX_KEYS = [('rows', 'rows (command prompts)'), ('status_all', 'status, all fields but score'),
            ('score', 'score exact (all rows)'), ('score_shown', 'score exact where shown'),
            ('score_unk', 'score unknown (cut at column 80)'), ('let_rec', 'letters recall'),
            ('let_prec', 'letters precision'), ('name_rec', 'type known: recall (placeholders count as misses)'),
            ('text', 'text exact'), ('name', 'same name'), ('plh', 'placeholder'), ('quan', 'quantity'),
            ('buc', 'BUC (known)'), ('spe', 'ench (known)'), ('chg', 'charges (known)'), ('worn', 'worn slot'),
            ('letset', 'rows: letter set exact'), ('inv_exact', 'rows: whole inventory exact'),
            ('intr_hidden', 'intrinsics gained silently: recall'), ('ext_known', 'extrinsics, item type shown: recall'),
            ('ext_hidden', 'extrinsics, item unidentified: recall'), ('intr_prec', 'intrinsic claims: precision'),
            ('all_prec', 'all property claims: precision'), ('ate', 'food conduct counter exact'),
            ('disco', 'identification claims (row x claim) formally known'),
            ('cont_listed', 'containers with contents: tracker has a list'),
            ('cont_type', 'container stacks: type allowed by the tracker text'),
            ('intr_known', 'sanity: level-table/announced/form intrinsics recall')]
EV_KINDS = [('present', 'add', 'letter appears'), ('present', 'remove', 'letter disappears'),
            ('quan', 'change', 'quantity'), ('name', 'change', 'name (identification)'), ('buc', 'change', 'BUC'),
            ('spe', 'change', 'enchantment'), ('worn', 'change', 'worn')]


def _load(d, n):
    p = os.path.join(d, n + '.json')
    return json.load(open(p)) if os.path.exists(p) else None


def fixes_tables(pre_dir, post_dir):
    out = ['## Engine ground truth, command-prompt rows: pre-fix -> post-fix\n']
    cols, groups = [], []
    for n, lab in FIX_SETS:
        a, b = _load(pre_dir, n), _load(post_dir, n)
        if b is None:
            continue
        cols.append(lab)
        groups.append((headline(agg(a)) if a else None, headline(agg(b))))
    rows = []
    for k, lab in FIX_KEYS:
        rows.append([lab] + ['%s -> %s' % (ha[k] if ha else '-', hb[k]) for ha, hb in groups])
    out.append(table(rows, None, ['metric'] + cols))
    out.append('\n## Per-event recall (a true change shown within N turns; superseded and never count as missed)\n')
    rows = []
    for n, lab in FIX_SETS:
        a, b = _load(pre_dir, n), _load(post_dir, n)
        if b is None:
            continue
        ca, cb = (agg(a) if a else None), agg(b)
        for fld, kind, klab in EV_KINDS:
            okb, nb = event_recall(cb, fld, kind, '1')
            if nb < 50:
                continue
            ok10, _ = event_recall(cb, fld, kind, '10')
            pa = ''
            if ca is not None:
                oka, na = event_recall(ca, fld, kind, '1')
                pa = '%.1f' % (100.0 * oka / na) if na else '-'
            rows.append([lab, klab, nb, pa, '%.1f' % (100.0 * okb / nb), '%.1f' % (100.0 * ok10 / nb)])
    out.append(table(rows, None, ['set', 'change', 'true changes', 'pre: within 1 turn %', 'post: within 1 turn %',
                                  'post: within 10 turns %']))
    out.append('\n## Containers (post-fix; rows x containers with contents)\n')
    rows = []
    for n, lab in FIX_SETS:
        b = _load(post_dir, n)
        if b is None:
            continue
        c = agg(b)
        if c['cont:containers']:
            rows.append([lab, c['cont:containers'], pct(c, 'cont:listed', 'cont:containers'), c['cont:true_stacks'],
                         pct(c, 'cont:type', 'cont:true_stacks'), pct(c, 'cont:type_quan', 'cont:true_stacks'),
                         pct(c, 'cont:exact', 'cont:containers')])
    out.append(table(rows, None, ['set', 'container rows', 'tracker has a list %', 'true stacks', 'type %',
                                  'type+quantity %', 'contents exact %']))
    out.append('\n## By family (post-fix, corpus / held-out)\n')
    for n in ('corpus', 'heldout'):
        b = _load(post_dir, n)
        if b is None:
            continue
        fams = [f for f in FAMS if agg(b, fam=f)['rows']]
        hs = [(f, headline(agg(b, fam=f))) for f in fams]
        keys = ['rows', 'let_rec', 'let_prec', 'name_rec', 'text', 'quan', 'worn', 'letset', 'inv_exact', 'all_prec']
        lab = dict(FIX_KEYS)
        out.append('%s:\n' % n)
        out.append(table([[lab[k]] + [h[k] for _, h in hs] for k in keys], None, ['metric'] + fams))
        out.append('')
    return '\n'.join(out)


def human_fix_tables(pre, post):
    a = {g['ttyrec']: g for g in json.load(open(pre))}
    b = json.load(open(post))
    out = ['## Human games: end state vs dumplog (pre-fix -> post-fix)\n']
    rows = []
    for g in b:
        rc = g.get('reconcile')
        if not rc:
            continue
        rp = (a.get(g['ttyrec']) or {}).get('reconcile') or {}
        inv, ip = rc['inventory'], rp.get('inventory') or {}

        def f(d, x, y):
            return '%d/%d' % (d[x], d[y]) if d else '-'
        ty = ' '.join('%s %d' % kv for kv in sorted(inv['type'].items(), key=lambda kv: -kv[1]))
        typ = ' '.join('%s %d' % kv for kv in sorted((ip.get('type') or {}).items(), key=lambda kv: -kv[1]))
        pr = rc['props']
        rows.append([g['ttyrec'].replace('.ttyrec.bz2', ''), g['interface'], 'yes' if rc['complete'] else 'no',
                     f(ip, 'both', 'dumplog_items') + ' -> ' + f(inv, 'both', 'dumplog_items'),
                     '%d -> %d' % (len(ip.get('extra') or []), len(inv['extra'])),
                     (typ or '-') + ' -> ' + ty, f(inv, 'quan_equal', 'both'),
                     f(inv, 'buc_equal', 'buc_shown') + ' (of %d)' % inv['both'], f(inv, 'spe_equal', 'spe_shown'),
                     f(inv, 'worn_equal', 'both'), '%d/%d' % (len(pr['both']), len(pr['dumplog'])),
                     '%d/%d' % (pr['with_identities']['both'], len(pr['dumplog'])),
                     ', '.join(pr['with_identities']['extra']) or '-'])
    out.append(table(rows, None, ['game', 'ui', 'complete', 'letters found', 'extra letters', 'type relation',
                                  'quantity', 'BUC where shown (of letters)', 'ench where shown', 'worn',
                                  'props tracker alone', 'props with dumplog ids', 'extra props']))
    out.append('\n## Human games: inventory just before each full listing (pre-fix -> post-fix)\n')
    rows = []
    for g in b:
        L = collections.Counter({k[6:]: v for k, v in g['listing'].items() if k.startswith('plain:')})
        P_ = collections.Counter({k[6:]: v for k, v in ((a.get(g['ttyrec']) or {}).get('listing') or {}).items()
                                  if k.startswith('plain:')})
        if not L['listings']:
            continue
        rows.append([g['ttyrec'].replace('.ttyrec.bz2', ''), g['interface'], g['version'],
                     '%d -> %d' % (P_['listings'], L['listings']),
                     '%s -> %s' % (pct(P_, 'both', 'listed'), pct(L, 'both', 'listed')),
                     '%s -> %s' % (pct(P_, 'both', 'pred'), pct(L, 'both', 'pred')),
                     '%s -> %s' % (pct(P_, 'text_exact', 'both'), pct(L, 'text_exact', 'both')),
                     '%s -> %s' % (pct(P_, 'quan_ok', 'both'), pct(L, 'quan_ok', 'both')),
                     '%s -> %s' % (pct(P_, 'inv_exact', 'listings'), pct(L, 'inv_exact', 'listings')),
                     '%d -> %d' % ((a.get(g['ttyrec']) or {}).get('page_misreads', 0), g.get('page_misreads', 0))])
    out.append(table(rows, None, ['game', 'ui', 'version', 'full listings', 'letters recall %', 'letters precision %',
                                  'text exact %', 'quantity %', 'whole inventory exact %',
                                  'later pages of titled menus read as inventory']))
    out.append('\n## Human tty games: by turns since the previous full listing (post-fix, all tty games pooled)\n')
    pooled = collections.Counter()
    for g in b:
        if g['interface'] == 'tty':
            pooled.update({k: v for k, v in g['listing'].items() if k.startswith('gap:')})
    rows = []
    for gp in ('first', '0-10', '11-100', '100+'):
        C = collections.Counter({k[len('gap:%s:' % gp):]: v for k, v in pooled.items() if k.startswith('gap:%s:' % gp)})
        if C['listings']:
            rows.append([gp, C['listings'], pct(C, 'both', 'listed'), pct(C, 'both', 'pred'), pct(C, 'text_exact', 'both'),
                         pct(C, 'quan_ok', 'both'), '%d of %d' % (C['inv_exact'], C['listings'])])
    out.append(table(rows, None, ['turns since the previous listing', 'listings', 'letters recall %',
                                  'letters precision %', 'text exact %', 'quantity %', 'whole inventory exact']))
    return '\n'.join(out)


if __name__ == '__main__':
    args = [x for i, x in enumerate(sys.argv[1:]) if x != '--dir' and (i == 0 or sys.argv[i] != '--dir')]
    if args and args[0] == 'human':
        print(human_tables())
    elif args and args[0] == 'fixes':
        print(fixes_tables(args[1], args[2]))
    elif args and args[0] == 'human-fixes':
        print(human_fix_tables(args[1], args[2]))
    else:
        main()
