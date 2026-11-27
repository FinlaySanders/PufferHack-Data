# make_library.py OUTDIR [PER_POINT] [VERSION] [SRC_GLOB]: a start-state library from tracked human snapshots at landmarks:
# OUTDIR/specs/NAME.spec + manifest.tsv + meta.json, then build_ckpts (PufferHack ph_build) -> OUTDIR/ckpt/NAME.ckpt and
# results.tsv, and a fidelity report (built state against the human snapshot) -> OUTDIR/REPORT.md.
import os, re, sys, json, gzip, glob, collections, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
import spec_from_snap as S

P = paths.DATA
PH = paths.PH
POINTS = [('special', 'minetown'), ('branch', 'sokoban'), ('special', 'oracle'), ('special', 'medusa'), ('special', 'castle'),
          ('special', 'valley'), ('branch', 'vlad'), ('special', 'sanctum'), ('branch', 'endgame')]


def main():
    out = sys.argv[1]
    per = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    ver = sys.argv[3] if len(sys.argv) > 3 else '3.6'
    src = sys.argv[4] if len(sys.argv) > 4 else f'{P}/out/ascension/run/snap/*/w*.jsonl.gz'
    for d in ('specs', 'ckpt'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    got = collections.defaultdict(list)
    for f in sorted(glob.glob(src)):
        for line in gzip.open(f, 'rt'):
            r = json.loads(line)
            k = (r['pt'], r['pv'])
            if k in POINTS and r['version'].startswith(ver) and isinstance(r.get('turn'), int) and r.get('ll') is not None \
                    and r['turn'] - r['ll'] <= 1000 and len(got[k]) < per:
                got[k].append(r)
    meta = {}
    with open(f'{out}/manifest.tsv', 'w') as man:
        for k, rs in got.items():
            for r in rs:
                name = f"{k[1]}_{r['gameid']}"
                open(f'{out}/specs/{name}.spec', 'w').write(S.spec(r))
                man.write(f"{name}\t{S.options(r)}\t{out}/specs/{name}.spec\t{r['stats'].get('ac')}\n")
                meta[name] = {'xl': r['stats'].get('xl'), 'hpmax': r['stats'].get('hpmax'), 'ac': r['stats'].get('ac'), 'role': r['role'],
                              'ninv': sum(1 for it in r.get('inv') or [] if (it.get('base') or '') and not it['base'].startswith('('))}
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    with open(f'{out}/results.tsv', 'w') as o:
        subprocess.run([f'{paths.TOOLS}/build_ckpts', f'{PH}/build/dat', f'{out}/manifest.tsv', f'{out}/ckpt'],
                       stdout=o, stderr=subprocess.DEVNULL, check=False)
    report(out, meta)


def report(out, meta):
    per = collections.defaultdict(collections.Counter)
    fails, skipped = collections.Counter(), collections.Counter()
    for ln in open(f'{out}/results.tsv'):
        f = ln.rstrip('\n').split('\t')
        kv = dict(x.split('=', 1) for x in f[1:])
        m, kind = meta[f[0]], f[0].rsplit('_', 1)[0]
        c = per[kind]
        c['n'] += 1
        if kv['rc'] != '0':
            fails[kv['err'][:70]] += 1
            continue
        c['built'] += 1
        ac, inv = int(kv['ac']), int(kv['inv'])
        c['xl'] += int(kv['xl']) == m['xl']
        c['ac'] += ac == m['ac']
        c['ac2'] += abs(ac - (m['ac'] or 0)) <= 2
        c['inv'] += inv >= m['ninv']
        c['prot'] += kv['prot'] != '0'
        for s in re.findall(r'(?:skipped: |; )([^;]+)', kv.get('err', '')):
            skipped[re.sub(r'let=\S+ ', '', s)[:50]] += 1
    md = ['# Start-state library: built states against the human snapshots', '',
          '| landmark | specs | built | XL right | AC right | AC within 2 | every item | divine protection added |', '|---|---|---|---|---|---|---|---|']
    tot = collections.Counter()
    for kind, c in per.items():
        tot.update(c)
        b = max(1, c['built'])
        md.append(f"| {kind} | {c['n']} | {c['built']} | {100 * c['xl'] / b:.0f}% | {100 * c['ac'] / b:.0f}% | {100 * c['ac2'] / b:.0f}% | "
                  f"{100 * c['inv'] / b:.0f}% | {100 * c['prot'] / b:.0f}% |")
    b = max(1, tot['built'])
    md.append(f"| all | {tot['n']} | {tot['built']} | {100 * tot['xl'] / b:.0f}% | {100 * tot['ac'] / b:.0f}% | {100 * tot['ac2'] / b:.0f}% | "
              f"{100 * tot['inv'] / b:.0f}% | {100 * tot['prot'] / b:.0f}% |")
    md += ['', 'Build failures: ' + (', '.join(f'{k} ({v})' for k, v in fails.most_common(8)) or 'none'), '',
           'Items the wish parser could not make (skipped): ' + (', '.join(f'{k} ({v})' for k, v in skipped.most_common(15)) or 'none')]
    open(f'{out}/REPORT.md', 'w').write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
