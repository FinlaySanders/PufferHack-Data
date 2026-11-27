# aggregate.py: weighted profile counts from the snapshot shards (out/snap/nld-nao-dir-??/) -> out/profiles/counts.pkl.
# Key = (cohort, split, point kind, point value). split: 'all', 'role:Val', 'out:ascended' / 'out:other'. Every game counts
# once per point with its sampling weight w (3.6: 1, sampled 3.4.3: 1/frac). Items are named by the dumplog identity (id)
# when known, by their identified name when the tracker's name is a type (otyp), else as an unidentified appearance.
import os, re, sys, math, json, gzip, glob, pickle, collections, multiprocessing as mp

import paths
P = paths.DATA
ARTIFACTS = {'Excalibur', 'Stormbringer', 'Mjollnir', 'Cleaver', 'Grimtooth', 'Orcrist', 'Sting', 'Magicbane', 'Frost Brand',
             'Fire Brand', 'Dragonbane', 'Demonbane', 'Werebane', 'Grayswandir', 'Giantslayer', 'Ogresmasher', 'Trollsbane',
             'Vorpal Blade', 'Snickersnee', 'Sunsword', 'The Orb of Detection', 'The Heart of Ahriman', 'The Sceptre of Might',
             'The Staff of Aesculapius', 'The Magic Mirror of Merlin', 'The Eyes of the Overworld', 'The Mitre of Holiness',
             'The Longbow of Diana', 'The Master Key of Thievery', 'The Tsurugi of Muramasa', 'The Platinum Yendorian Express Card',
             'The Orb of Fate', 'The Eye of the Aethiopica'}
ART_LOWER = {a.lower(): a for a in ARTIFACTS} | {a.lower()[4:]: a for a in ARTIFACTS if a.startswith('The ')}
SLOTS = ('armor', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt', 'amulet', 'left ring', 'right ring', 'weapon',
         'blindfold', 'quiver', 'alternate weapon')


def bin_(v, edges):
    for e in edges:
        if v <= e:
            return e
    return edges[-1] + 1


def logbin(v):
    """~12% steps (20 per decade), exact below 10"""
    if v < 10:
        return v
    return int(round(10 ** (round(math.log10(v) * 20) / 20)))


_BY = json.load(open(f'{paths.TRACKER}/tracker/nle_objects.json'))['by_name']
CANON = {}
for _k, _v in _BY.items():  # the longest name of an NLE object is its class-qualified one ('wand of digging', not 'digging')
    if len(_k) > len(CANON.get(_v, '')):
        CANON[_v] = _k


def item_name(it):
    if it.get('id'):
        return it['id']
    art = ART_LOWER.get((it.get('named') or '').lower()) or ART_LOWER.get((it.get('base') or '').lower())
    if art:  # an artifact keeps its name (Excalibur, not long sword)
        return art
    if it.get('otyp') is not None:
        nm = CANON.get(it['otyp'], it['base'])
        if nm == 'potion of water':
            b = it.get('base') or ''
            if 'unholy' in b or it.get('buc') == 'cursed':
                return 'potion of unholy water'
            if 'holy' in b or it.get('buc') == 'blessed':
                return 'potion of holy water'
        return nm
    if it.get('base'):
        return 'unidentified ' + (it.get('cls') or '?') + ' ' + it['base']
    return 'placeholder ' + (it.get('cls') or '?')


def add(c, key, w):
    c[key] = c.get(key, 0.0) + w


def gen(name):
    """re-run generation of a run name: PART 0, PART_fix 1 (rerun_norow.py), PART_fix2 2 (rerun_curses.py)"""
    m = re.search(r'_fix(\d*)$', name)
    return 0 if not m else int(m.group(1) or 1)


def fixed_ids():
    """gameid -> the latest re-run generation holding it: its records in earlier generations are superseded"""
    out = {}
    for f in glob.glob(f'{P}/out/quality/*_fix*.jsonl.gz'):
        g = gen(os.path.basename(f).split('.')[0])
        for line in gzip.open(f, 'rt'):
            gid = json.loads(line)['gameid']
            out[gid] = max(out.get(gid, 0), g)
    return out


FIXED = None


def one_part(d):
    global FIXED
    if FIXED is None:
        FIXED = fixed_ids()
    g = gen(os.path.basename(d))
    skip = {gid for gid, k in FIXED.items() if k > g}
    C = collections.defaultdict(dict)
    seen = set()
    for f in sorted(glob.glob(f'{d}/w*.jsonl.gz')):
        for line in gzip.open(f, 'rt'):
            r = json.loads(line)
            if r['gameid'] in skip:
                continue
            coh = '3.4.3' if r['version'].startswith('3.4') else '3.6'
            w = r.get('w') or 1.0
            pt = (r['pt'], r['pv'])
            if (r['gameid'],) + pt in seen:
                continue
            seen.add((r['gameid'],) + pt)
            outcome = 'ascended' if r['death'] == 'ascended' else 'other'
            st = r.get('stats') or {}
            props = (r.get('props') or {}).get('p') or {}
            ll, t = r.get('ll'), r.get('turn')
            conf = ll is not None and isinstance(t, int) and t - ll <= 1000  # a full listing / uncut panel within 1000 turns
            splits = ['all', 'role:' + r['role'], 'out:' + outcome]
            if conf:  # item tables are reported from these: without a recent listing items are often missing (ACC_SNAP / ACC_HUMAN)
                splits += ['all|conf', 'role:' + r['role'] + '|conf', 'out:' + outcome + '|conf']
            for split in splits:
                c = C[(coh, split) + pt]
                add(c, 'n', w)
                add(c, 'n_raw', 1)
                for k in ('xl', 'ac', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch'):
                    v = st.get(k)
                    if isinstance(v, int):
                        add(c, f'stat:{k}:{v}', w)
                for k in ('hpmax', 'pwmax', 'gold'):
                    v = st.get(k)
                    if isinstance(v, int):
                        add(c, f'stat:{k}:{logbin(v)}', w)
                if isinstance(r.get('turn'), int):
                    add(c, f'stat:turn:{logbin(r["turn"])}', w)
                for p, srcs in props.items():
                    add(c, 'prop:' + p, w)
                    kinds = {'item' if s.startswith(('item:', 'artifact:')) else 'intrinsic' for s in srcs}
                    for k in kinds:
                        add(c, f'propsrc:{p}:{k}', w)
                names, worn, classes, arts = set(), {}, collections.Counter(), set()
                ph = unc = 0
                for it in r.get('inv') or []:
                    nm = item_name(it)
                    names.add(nm)
                    classes[it.get('cls') or '?'] += it.get('q') or 1
                    for s in it.get('worn') or ():
                        worn[s] = nm
                    nmd = (it.get('named') or '').lower()
                    a = ART_LOWER.get(nmd) or (it['id'] if it.get('id') in ARTIFACTS else None)
                    if a:
                        arts.add(a)
                    ph += nm.startswith('placeholder')
                    unc += bool(it.get('u'))
                for nm in names:
                    add(c, 'has:' + nm, w)
                for s, nm in worn.items():
                    add(c, f'worn:{s}:{nm}', w)
                    add(c, f'wornslot:{s}', w)
                for cl, q in classes.items():
                    add(c, f'cls:{cl}', w * q)
                    add(c, f'clsany:{cl}', w)
                for a in arts:
                    add(c, 'art:' + a, w)
                add(c, 'items', w * len(r.get('inv') or []))
                add(c, 'placeholders', w * ph)
                add(c, 'uncertain', w * unc)
                ll, t = r.get('ll'), r.get('turn')
                rec = 'never' if ll is None or not isinstance(t, int) else bin_(t - ll, (0, 10, 100, 1000))
                add(c, f'since_listing:{rec}', w)
    return dict(C)


def main():
    parts = sorted(d for d in glob.glob(f'{P}/out/snap/nld-nao-dir-??') + glob.glob(f'{P}/out/snap/nld-nao-dir-??_fix*')
                   if os.path.exists(f'{P}/out/done/{os.path.basename(d)}'))
    os.makedirs(f'{P}/out/profiles', exist_ok=True)
    tot = collections.defaultdict(dict)
    with mp.Pool(min(len(parts), int(sys.argv[1]) if len(sys.argv) > 1 else 8)) as pool:
        for C in pool.imap_unordered(one_part, parts):
            for k, c in C.items():
                t = tot[k]
                for m, v in c.items():
                    t[m] = t.get(m, 0.0) + v
    pickle.dump({'parts': [os.path.basename(p) for p in parts], 'counts': dict(tot)}, open(f'{P}/out/profiles/counts.pkl', 'wb'))
    print(f'{len(parts)} parts, {len(tot)} keys')


if __name__ == '__main__':
    main()
