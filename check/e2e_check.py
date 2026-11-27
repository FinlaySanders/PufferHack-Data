# e2e_check.py TRACK.jsonl.gz OUTDIR [PROCS]: every kept snapshot -> spec (spec_from_snap) -> a start state (build_dump) ->
# its read-back against the snapshot (did the builder make what the spec says) and, for the snapshot at the end of a game
# recorded to its last turn, against the dumplog (is the built hero what the human really held).
import os, sys, re, json, gzip, subprocess, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
P = paths.DATA
DAT = f'{paths.PH}/build/dat'
import spec_from_snap as SP
from astral_library import TRAIN_REST
from tracker import doname as D
LEV = {'unskilled': 1, 'basic': 2, 'skilled': 3, 'expert': 4, 'master': 5, 'grand master': 6}
C = collections.Counter


def otyp_of(text):
    d = D.parse(text)
    return D.nle_otyp(D.base_key(d)[0]) if d.get('base') else None


def want(it):
    return it.get('otyp') if it.get('otyp') is not None else it.get('id_otyp')


def flat(lst):
    for x in lst or ():
        yield x
        yield from flat(x.get('in'))


def multi(a, b):
    """stacks of a also in b, by object type"""
    return sum((C(a) & C(b)).values())


def main():
    src, out, procs = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 12
    for d in ('specs', 'dump'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    games, jobs, recs = {}, [], {}
    for line in gzip.open(src, 'rt'):
        g = json.loads(line)
        if 'err' in g:
            print('track error', g['gid'], g['err'][-200:]); continue
        games[g['gid']] = g
        for s in g['snaps']:
            name = f"{s['pv'] or 'end'}_{g['gid']}"
            text = SP.spec(s)
            if s['pt'] == 'end':  # where the game ended is no place the builder knows; the check is on the hero
                text = re.sub(r'(?m)^level .*$', 'level depth 2 at up', text)
            open(f'{out}/specs/{name}.spec', 'w').write(text)
            who = '-'.join(x.lower()[:3] for x in (s['role'], s['race'], s['align0'], s['gender0']))
            jobs.append(f"{name}\tname:Agent-{who},{TRAIN_REST}\t{out}/specs/{name}.spec\t{s['stats'].get('ac')}\n")
            recs[name] = (g, s, text)
    ps = []
    for k in range(procs):
        open(f'{out}/man.{k}.tsv', 'w').writelines(jobs[k::procs])
        ps.append(subprocess.Popen(['nice', '-n', '10', f'{paths.TOOLS}/build_dump', DAT, f'{out}/man.{k}.tsv', f'{out}/dump'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for p in ps:
        p.wait()
    rows = []
    for name, (g, s, text) in recs.items():
        r = {'name': name, 'gid': g['gid'], 'pt': s['pv'] or 'end', 'asc': g['asc'], 'complete': g['complete'], 'rc': None}
        rows.append(r)
        try:
            lines = open(f'{out}/dump/{name}.dump').read().split('\n')
        except OSError:
            r['rc'] = 'crash'; continue
        res = dict(x.split('=', 1) for x in lines[0].split('\t')[1:] if '=' in x)
        r['rc'], r['err'] = int(res['rc']), lines[1][4:]
        if r['rc'] != 0:
            continue
        binv, bin_, bsp, bsk, bnum, bgen = {}, [], {}, {}, {}, set()
        for ln in lines[2:]:
            if ln.startswith('inv '):
                binv[ln[4]] = (ln[6:].split('\t')[0], int(ln.rsplit('\t', 1)[1]))
            elif ln.startswith('in '):
                bin_.append(int(ln.rsplit('\t', 1)[1]))
            elif ln.startswith('spell '):
                bsp[ln[6:].rsplit(' ', 1)[0]] = int(ln.rsplit(' ', 1)[1])
            elif ln.startswith('skill '):
                bsk[ln[6:].rsplit(' ', 1)[0]] = int(ln.rsplit(' ', 1)[1])
            elif ln.startswith('slots '):
                r['slots'] = int(ln[6:])
            elif ln.startswith(('luck ', 'align ', 'prayer ', 'anger ')):
                bnum[ln.split(' ')[0]] = int(ln.split(' ')[1])
            elif ln.startswith('genocided '):
                bgen.add(ln[10:])
        r['xl'], r['hpmax'], r['ac'] = int(res['xl']), int(res['hp'].split('/')[1]), int(res['ac'])
        r['want_xl'], r['want_hpmax'], r['want_ac'] = s['stats'].get('xl'), s['stats'].get('hpmax'), s['stats'].get('ac')
        # 1 the carried items: the spec's lines against what the hero holds
        exp = {it['l']: it for it in s['inv'] if SP.item_line(it) and it.get('l') and it['l'].isalpha()}
        r['inv_want'] = len(exp)
        r['inv_made'] = sum(1 for l in exp if l in binv)
        have = {o for t, o in binv.values()}
        r['inv_merged'] = sum(1 for l, it in exp.items() if l not in binv and want(it) in have)
        r['inv_typed'] = sum(1 for l, it in exp.items() if want(it) is not None)
        r['inv_type_ok'] = sum(1 for l, it in exp.items() if want(it) is not None and l in binv and binv[l][1] == want(it))
        r['inv_bad'] = [(l, it.get('base'), binv.get(l, ('-',))[0]) for l, it in exp.items()
                        if (l not in binv and want(it) not in have) or (l in binv and want(it) is not None and binv[l][1] != want(it))][:12]
        r['src'] = dict(C(it.get('id_src') or 'none' for it in exp.values() if it.get('otyp') is None and it.get('cls') != '%'))
        r['unid'] = sum(1 for it in exp.values() if it.get('otyp') is None and it.get('cls') != '%')
        r['unid_id'] = sum(1 for it in exp.values() if it.get('otyp') is None and it.get('cls') != '%' and it.get('id_otyp') is not None)
        # 2 what the bags hold
        ein = [want(x) if want(x) is not None else x.get('base') for it in exp.values() for x in flat(it.get('in'))]
        r['in_want'], r['in_made'], r['in_ok'] = len(ein), len(bin_), multi([x for x in ein if isinstance(x, int)], bin_)
        r['in_typed'] = sum(1 for x in ein if isinstance(x, int))
        # the bag's own name says how many stacks it holds ('containing 7 items'): the count the last time it showed one,
        # against the stacks the tracker held then
        seen = [(x[0], x[1] or 0) for x in (it['in_seen'] for it in exp.values() if it.get('in_seen')) if isinstance(x[0], int)]
        r['bags'], r['bags_exact'] = len(seen), sum(1 for x in seen if x[0] == x[1])
        r['seen_stacks'], r['seen_held'] = sum(x[0] for x in seen), sum(min(x[0], x[1]) for x in seen)
        # 3 spells, 4 skills
        props = s.get('props') or {}
        esp = {ln.split(' ', 1)[1].rsplit(' ', 1)[0]: int(ln.rsplit(' ', 1)[1]) for ln in SP.spell_lines(props, s['turn'] if isinstance(s.get('turn'), int) else 1)
               if ln.startswith('spell ')}
        r['sp_want'], r['sp_ok'] = len(esp), sum(1 for k, v in esp.items() if bsp.get(k) == v)
        r['sp_extra'] = len(set(bsp) - set(esp)) if esp else 0
        esk = {n.lower(): LEV[v.lower()] for n, v in (props.get('skills') or {}).items() if v.lower() in LEV}
        r['sk_want'], r['sk_ok'] = len(esk), sum(1 for k, v in esk.items() if bsk.get(k) == v)
        r['sk_bad'] = [(k, v, bsk.get(k)) for k, v in esk.items() if bsk.get(k) != v][:6]
        # 5 Luck (the build day's full moon or Friday the 13th moves it by one), alignment record, prayer timeout, anger, genocides
        num = dict(ln.split(' ') for ln in text.split('\n') if ln.split(' ')[0] in ('luck', 'align', 'prayer', 'anger'))
        r['luck_d'] = bnum['luck'] - int(num['luck'])
        r['luck_edge'] = abs(int(num['luck'])) == 10
        r['piety_ok'] = [bnum[k] == int(num.get(k, 0)) for k in ('align', 'prayer', 'anger')]
        egen = {ln[9:] for ln in text.split('\n') if ln.startswith('genocide ')}
        r['geno_want'], r['geno_ok'], r['geno_extra'] = len(egen), len(egen & bgen), len(bgen - egen)
        r['geno_own'] = len(s.get('genocided') or ()) - len(egen)
        r['angry'] = bool(s.get('anger'))
        # 6 the end of the game: the built hero against the dumplog
        if r['pt'] == 'end' and g['complete']:
            dinv = {x['letter']: otyp_of(x['text']) for x in g['dl_inv'] or [] if x.get('letter') and x['letter'].isalpha()}
            r['dl_inv'] = len(dinv)
            r['dl_inv_ok'] = sum(1 for l, o in dinv.items() if l in binv and (o is None or binv[l][1] == o))
            r['dl_inv_bad'] = [(l, o, binv.get(l, ('-',))[0]) for l, o in dinv.items() if not (l in binv and (o is None or binv[l][1] == o))][:12]
            r['dl_inv_extra'] = len(set(binv) - set(dinv))
            din = [otyp_of(t) for lists in (g['dl_cont'] or {}).values() for items in lists for t in items]
            din = [x for x in din if x is not None]
            r['dl_in'], r['dl_in_ok'] = len(din), multi(din, bin_)
            r['dl_in_made'] = len(bin_)
    json.dump(rows, open(f'{out}/rows.json', 'w'))
    report(rows)


def report(rows):
    pct = lambda a, b: f'{a}/{b} = {100.0 * a / b:.1f}%' if b else f'{a}/0'
    tot = lambda rs, k: sum(r.get(k) or 0 for r in rs)
    for pt in ('medusa', 'castle', 'valley', 'end', 'all'):
        rs = [r for r in rows if pt in (r['pt'], 'all')]
        ok = [r for r in rs if r['rc'] == 0]
        print(f"== {pt}: built {pct(len(ok), len(rs))}; failed: {C(str(r.get('err'))[:70] for r in rs if r['rc'] != 0).most_common(4)}")
        if not ok:
            continue
        src = C()
        for r in ok:
            src.update(r.get('src') or {})
        print('   unidentified by source of type:', dict(src))
        print('   carried items made', pct(tot(ok, 'inv_made') + tot(ok, 'inv_merged'), tot(ok, 'inv_want')), f"(merged into a like stack {tot(ok, 'inv_merged')})", '| type right where known', pct(tot(ok, 'inv_type_ok'), tot(ok, 'inv_typed')),
              '| unidentified given a type', pct(tot(ok, 'unid_id'), tot(ok, 'unid')))
        print('   bag stacks made', pct(tot(ok, 'in_made'), tot(ok, 'in_want')), '| type right where known', pct(tot(ok, 'in_ok'), tot(ok, 'in_typed')),
              '| bags whose shown count equals the tracked list', pct(tot(ok, 'bags_exact'), tot(ok, 'bags')),
              '| stacks', pct(tot(ok, 'seen_held'), tot(ok, 'seen_stacks')))
        print('   spells exact', pct(tot(ok, 'sp_ok'), tot(ok, 'sp_want')), 'extra', tot(ok, 'sp_extra'), '| skills', pct(tot(ok, 'sk_ok'), tot(ok, 'sk_want')),
              '| xl', pct(sum(r['xl'] == r['want_xl'] for r in ok), len(ok)), '| hpmax', pct(sum(r['hpmax'] == r['want_hpmax'] for r in ok), len(ok)),
              '| ac', pct(sum(r['ac'] == r['want_ac'] for r in ok), len(ok)))
        ld = C(r['luck_d'] for r in ok if not r['luck_edge'])
        print('   Luck as the spec says', pct(ld[0], sum(ld.values())), f'full moon +1: {ld[1]}, Friday the 13th -1: {ld[-1]}, other: {sum(ld.values()) - ld[0] - ld[1] - ld[-1]}',
              '| alignment', pct(sum(r['piety_ok'][0] for r in ok), len(ok)), '| prayer', pct(sum(r['piety_ok'][1] for r in ok), len(ok)),
              '| anger', pct(sum(r['piety_ok'][2] for r in ok), len(ok)), f"(angry: {sum(1 for r in ok if r['piety_ok'][2] and r.get('angry'))})",
              '| genocides', pct(tot(ok, 'geno_ok'), tot(ok, 'geno_want')), 'extra', tot(ok, 'geno_extra'), "own race left out", tot(ok, 'geno_own'))
        e = [r for r in ok if 'dl_inv' in r]
        if e:
            print(f'   vs dumplog ({len(e)} games recorded to the end): carried', pct(tot(e, 'dl_inv_ok'), tot(e, 'dl_inv')), 'extra letters', tot(e, 'dl_inv_extra'),
                  '| bag stacks right', pct(tot(e, 'dl_in_ok'), tot(e, 'dl_in')), 'made', tot(e, 'dl_in_made'))
            for lab, sub in (('ascended', [r for r in e if r['asc']]), ('not', [r for r in e if not r['asc']])):
                if sub:
                    print(f'      {lab} ({len(sub)}): carried', pct(tot(sub, 'dl_inv_ok'), tot(sub, 'dl_inv')), '| bag stacks', pct(tot(sub, 'dl_in_ok'), tot(sub, 'dl_in')),
                          '| games with every bag stack right', pct(sum(r['dl_in_ok'] == r['dl_in'] == r['dl_in_made'] for r in sub), len(sub)))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        report(json.load(open(sys.argv[1])))
    else:
        main()
