# kit_thin_seg.py SRC OUT train|tiers [N]: a human-snapshot library (landmark_library.py) with each kit thinned. Every item of a
# start has one fixed uniform draw u; the kit at keep fraction f holds the items with u < f, so kits are nested across fractions and
# f = 1 is the human's kit. An item inside a bag has its own draw, and goes when its bag goes. The four quest items are never dropped. XL, HP, stats, intrinsics and divine protection (the full
# build's, SRC/results.tsv) stay the human's; AC follows the armour that is left.
#   train: every start of SRC/manifest_train.tsv once, f its own uniform draw -> OUT/manifest_train.tsv
#   tiers: the first N starts of SRC/manifest_heldout.tsv at f = 1 0.75 0.5 0.25 0 -> OUT/manifest_fNN.tsv
# Every state of a start is made on one map (levelseed = the start's number).
import os, sys, re, json, hashlib, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
SS = paths.TOOLS
PH = paths.PH
TIERS = (1.0, 0.75, 0.5, 0.25, 0.0)
QUEST = re.compile(r'Amulet of Yendor|Bell of Opening|Candelabrum of Invocation|Book of the Dead')
PROCS = int(os.environ.get('KIT_PROCS', 8))
U = lambda s: int(hashlib.sha1(s.encode()).hexdigest()[:13], 16) / 16.0 ** 13


FLAG = re.compile(r'^(?:worn|wield|swap|twoweap|quiver|lring|rring|unid|nobuc|noench|(let|in)=(.))$')


def flags(ln):
    """the letter an item line gives its item and the letter of the container it goes into"""
    fl = {}
    for tok in ln.split()[1:]:
        m = FLAG.match(tok)
        if not m:
            break
        if m.group(1):
            fl[m.group(1)] = m.group(2)
    return fl.get('let'), fl.get('in')


def thin(name, spec, f, prot):
    """every item line has its own draw, the ones inside a bag too; a bag that goes takes what it holds with it, and a
    bag holding a quest item stays"""
    lines = spec.splitlines()
    quest = lambda ln: QUEST.search(ln) and 'cheap plastic' not in ln
    stay, grew = {flags(ln)[1] for ln in lines if ln.startswith('item ') and quest(ln)}, True
    while grew:  # a container inside a container
        more = {flags(ln)[1] for ln in lines if ln.startswith('item ') and flags(ln)[0] in stay} - stay
        grew = bool(more - {None})
        stay |= more
    out, kept, i, gone = [], [], 0, set()
    for ln in lines:
        if ln.startswith('item '):
            i += 1
            let, box = flags(ln)
            if box in gone or not (U(f'{name}:{i}') < f or quest(ln) or (let and let in stay)):
                if let:
                    gone.add(let)
                continue
            kept.append(ln[5:])
        if ln.startswith('level '):
            out.append(f"levelseed {re.search(r'[0-9]+', name).group()}")
        out.append(ln)
    return '\n'.join(out) + f'\nprotection {prot}\n' * (prot > 0), kept, i


def main():
    src, out, mode = sys.argv[1].rstrip('/'), sys.argv[2].rstrip('/'), sys.argv[3]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    for d in ('specs', 'ckpt'):
        os.makedirs(f'{out}/{d}', exist_ok=True)
    prot = {l.split('\t')[0]: int(re.search(r'\tprot=(\d+)', l).group(1)) for l in open(f'{src}/results.tsv')}
    rows = [l.rstrip('\n').split('\t') for l in open(f"{src}/manifest_{'train' if mode == 'train' else 'heldout'}.tsv")]
    rows = rows[:n] if n > 0 else rows
    specf = {l.split('\t')[0]: l.split('\t')[2] for l in open(f'{src}/build_manifest.tsv')}
    meta, jobs = {}, []
    for name, opts, _ in rows:
        spec = open(specf[name]).read()
        for f in ((U(name + ':f'),) if mode == 'train' else TIERS):
            new = name if mode == 'train' else f'{name}_f{round(100 * f):02d}'  # the leading number seeds the map: one map per start
            text, kept, total = thin(name, spec, f, prot[name])
            open(f'{out}/specs/{new}.spec', 'w').write(text)
            meta[new] = {'src': name, 'f': f, 'items': total, 'kept': kept}
            jobs.append(f'{new}\t{opts}\t{out}/specs/{new}.spec\n')
    json.dump(meta, open(f'{out}/meta.json', 'w'))
    ps = []
    for k in range(PROCS):
        open(f'{out}/build_manifest.{k}.tsv', 'w').writelines(jobs[k::PROCS])
        ps.append(subprocess.Popen([f'{SS}/build_ckpts', f'{PH}/build/dat', f'{out}/build_manifest.{k}.tsv', f'{out}/ckpt'],
                                   stdout=open(f'{out}/results.{k}.tsv', 'w'), stderr=subprocess.DEVNULL))
    for p in ps:
        p.wait()
    res = {}
    with open(f'{out}/results.tsv', 'w') as o:
        for k in range(PROCS):
            for l in open(f'{out}/results.{k}.tsv'):
                o.write(l); res[l.split('\t')[0]] = dict(x.split('=', 1) for x in l.rstrip('\n').split('\t')[1:] if '=' in x)
            os.remove(f'{out}/results.{k}.tsv'); os.remove(f'{out}/build_manifest.{k}.tsv')
    open(f'{out}/build_manifest.tsv', 'w').writelines(jobs)
    ok = lambda new: res.get(new, {}).get('rc') == '0'  # as the source library: a skipped item is not a failed start
    if mode == 'train':
        good = [(name, opts) for name, opts, _ in rows if ok(name)]
        open(f'{out}/manifest_train.tsv', 'w').writelines(f'{n_}\t{o_}\t{out}/ckpt/{n_}.ckpt\n' for n_, o_ in good)
        print(f'{out}: {len(good)} of {len(rows)} built')
        return
    tag = lambda f: f'f{round(100 * f):02d}'
    good = [r for r in rows if all(ok(f'{r[0]}_{tag(f)}') for f in TIERS)]  # the same starts, in the same order, in every tier
    for f in TIERS:
        open(f'{out}/manifest_{tag(f)}.tsv', 'w').writelines(f'{r[0]}_{tag(f)}\t{r[1]}\t{out}/ckpt/{r[0]}_{tag(f)}.ckpt\n' for r in good)
    print(f'{out}: {len(good)} of {len(rows)} starts built in all tiers')


if __name__ == '__main__':
    main()
