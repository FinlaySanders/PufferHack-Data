#!/usr/bin/env python3
# build_objdata.py NETHACK: objects.c (via nethack/tools/objdump/dump_objects), prop.h, artilist.h and monst.c of a built
# NetHack 3.6.6 tree (include/onames.h and pm.h made) -> nethack/objdata.json, mon_class.json, mon_difficulty.json
# NLE is built without MAIL: run nethack/tools/build_nle_otyp.py afterwards to add nle_otyp
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NH = sys.argv[1]
CLS = {1: ']', 2: ')', 3: '[', 4: '=', 5: '"', 6: '(', 7: '%', 8: '!', 9: '?', 10: '+', 11: '/', 12: '$', 13: '*',
       14: '`', 15: '0', 16: '_', 17: '.'}
ARMCAT = {0: 'suit', 1: 'shield', 2: 'helm', 3: 'gloves', 4: 'boots', 5: 'cloak', 6: 'shirt'}
SPFX = {'SPFX_SEARCH': 'searching', 'SPFX_HALRES': 'halluc_res', 'SPFX_ESP': 'telepat', 'SPFX_STLTH': 'stealth',
        'SPFX_REGEN': 'regeneration', 'SPFX_EREGEN': 'energy_regeneration', 'SPFX_HSPDAM': 'half_spdam',
        'SPFX_HPHDAM': 'half_phdam', 'SPFX_TCTRL': 'teleport_control', 'SPFX_REFLECT': 'reflecting',
        'SPFX_PROTECT': 'protection'}
AD = {'AD_FIRE': 'fire_res', 'AD_COLD': 'cold_res', 'AD_ELEC': 'shock_res', 'AD_MAGM': 'antimagic',
      'AD_DISN': 'disint_res', 'AD_DRST': 'poison_res', 'AD_DRLI': 'drain_res'}


def props():
    txt = open(os.path.join(NH, 'include/prop.h')).read()
    return {int(v): k.lower() for k, v in re.findall(r'^\s+([A-Z_]+)\s*=\s*(\d+),?', txt, re.M)}


def objects(pnames):
    exe = os.path.join(ROOT, 'nethack/tools/objdump/dump_objects')
    if not os.path.exists(exe):
        subprocess.check_call(['gcc', '-O0', '-w', '-I' + NH + '/include', '-o', exe,
                               os.path.join(ROOT, 'nethack/tools/objdump/dump_objects.c'), NH + '/src/objects.c'])
    out = []
    for ln in subprocess.check_output([exe], text=True).splitlines():
        f = ln.split('\t')
        i, name, desc = int(f[0]), f[1], f[2] or None
        cls, prop, armcat, known, magic, charged, uk, mat, skill, merge, uniq, oc1, cost, wt, prob, delay, nutrition = map(int, f[3:])
        out.append({'otyp': i, 'name': name, 'desc': desc, 'cls': CLS[cls], 'prop': pnames.get(prop),
                    'armcat': ARMCAT.get(armcat) if cls == 3 else None, 'known': known, 'magic': magic,
                    'charged': charged, 'uses_known': uk, 'merge': merge, 'unique': uniq, 'skill': skill,
                    'ac': oc1 if cls == 3 else None, 'cost': cost, 'wt': wt, 'mat': mat, 'prob': prob, 'delay': delay, 'nutrition': nutrition})
    return out


def split_args(s):
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
            continue
        depth += ch == '('
        depth -= ch == ')'
        cur += ch
    out.append(cur.strip())
    return out


MAC = {'DRLI': 'drain_res', 'COLD': 'cold_res', 'FIRE': 'fire_res', 'ELEC': 'shock_res'}


def defense(s):
    m = re.match(r'(DFNS|CARY)\((AD_[A-Z]+)\)', s)
    if m:
        return [AD[m.group(2)]] if m.group(2) in AD else []
    m = re.match(r'([A-Z]+)\(', s)
    return [MAC[m.group(1)]] if m and m.group(1) in MAC else []


def artifacts(objs):
    txt = open(os.path.join(NH, 'include/artilist.h')).read()
    txt = re.sub(r'#if 0.*?#endif', '', txt, flags=re.S)
    txt = re.sub(r'/\*.*?\*/', '', txt, flags=re.S)
    byenum = {re.sub(r'[^A-Z0-9]', '_', o['name'].upper()): o['name'] for o in objs}
    out = []
    for m in re.finditer(r'\bA\(\s*"', txt):
        i, depth = m.end() - 1, 1
        j = txt.index('(', m.start()) + 1
        k = j
        while depth:
            depth += txt[k] == '('
            depth -= txt[k] == ')'
            k += 1
        a = split_args(txt[j:k - 1])
        name = a[0].strip('"')
        if not name:
            continue
        flags = lambda s: re.findall(r'SPFX_[A-Z0-9]+', s)
        s1, s2 = flags(a[2]), flags(a[3])
        def spfx(fl):
            p = [SPFX[x] for x in fl if x in SPFX]
            if 'SPFX_WARN' in fl:
                p.append('warn_of_mon' if any(x in fl for x in ('SPFX_DFLAG2', 'SPFX_DCLAS', 'SPFX_DFLAG1', 'SPFX_DMONS')) else 'warning')
            return p
        dfn = defense(a[6])
        cry = defense(a[7])
        base = byenum.get(a[1], a[1].lower().replace('_', ' '))
        out.append({'name': name, 'base': base, 'align': a[9], 'role': a[10], 'race': a[11],
                    'wielded': spfx(s1) + dfn,
                    'carried': spfx(s2) + cry, 'invoke': a[8], 'luck': 'SPFX_LUCK' in s1 + s2})
    return out


def shuffle_groups(objs):
    """o_init.c obj_shuffle_range/shuffle_all: the types whose appearances are permuted at game start"""
    idx = {o['name']: o['otyp'] for o in objs}
    groups = [('helmet', 'helm of telepathy'), ('leather gloves', 'gauntlets of dexterity'),
              ('cloak of protection', 'cloak of displacement'), ('speed boots', 'levitation boots')]
    out = []
    for a, b in groups:
        out.append(list(range(idx[a], idx[b] + 1)))
    bycls = {}
    for o in objs:
        bycls.setdefault(o['cls'], []).append(o)
    for c in '"!=?+/.':
        lst = bycls.get(c, [])
        if not lst:
            continue
        lo = lst[0]['otyp']
        if c == '!':
            hi = idx['water'] - 1
        elif c in '"?+':
            hi = lo
            for o in lst:
                if o['unique'] or not o['magic']:
                    break
                hi = o['otyp']
        else:
            hi = lst[-1]['otyp']
        out.append(list(range(lo, hi + 1)))
    return out


MR = [(0x01, 'fire_res'), (0x02, 'cold_res'), (0x04, 'sleep_res'), (0x08, 'disint_res'), (0x10, 'shock_res'),
      (0x20, 'poison_res'), (0x40, 'acid_res'), (0x80, 'stone_res')]
S_EYE, S_LIGHT, S_BAT, S_DRAGON, S_FUNGUS = 5, 25, 28, 30, 32
S_IMP, S_VORTEX, S_CENTAUR, S_VAMPIRE, S_GHOST = 9, 22, 29, 48, 54


def monsters():
    """mons[] of monst.c, one list of TSV fields per monster (nethack/tools/objdump/dump_monsters.c)"""
    exe = os.path.join(ROOT, 'nethack/tools/objdump/dump_monsters')
    if not os.path.exists(exe):
        subprocess.check_call(['gcc', '-O0', '-w', '-I' + NH + '/include', '-o', exe,
                               os.path.join(ROOT, 'nethack/tools/objdump/dump_monsters.c'), NH + '/src/monst.c'])
    return [ln.split('\t') for ln in subprocess.check_output([exe], text=True).splitlines()]


def monster_tables():
    """nethack/mon_class.json (name -> [class symbol, genocidable]) and nethack/mon_difficulty.json (name ->
    [difficulty, undead, corpse nutrition, alignment, weight, sound class, always hostile, always peaceful, humanoid, race]); race:
    the M2_HUMAN, M2_ELF, M2_DWARF, M2_GNOME, M2_ORC and M2_MINION bits of mflags2 (makemon.c peace_minded); class symbols from
    monsym.h"""
    txt = open(os.path.join(NH, 'include/monsym.h')).read()
    num = {k: int(v) for k, v in re.findall(r'\bS_([A-Z_]+)\s*=\s*(\d+)', txt)}
    sym = {num[k]: v[-1] for k, v in re.findall(r"#define DEF_([A-Z_]+)\s+'(\\?.)'", txt) if k in num}
    cls, diff = {}, {}
    for f in monsters():
        name, mlet, f1, f2, geno, d = f[1], int(f[2]), int(f[4]), int(f[5]), int(f[8]), int(f[9])
        cls[name] = [sym[mlet], int(bool(geno & 0x20))]
        diff[name] = [d, int(bool(f2 & 0x2)), int(f[10]), int(f[11]), int(f[12]), int(f[13]), int(bool(f2 & 0x100000)), int(bool(f2 & 0x200000)),
                      int(bool(f1 & 0x20000)), f2 & 0x10f8]
    json.dump(cls, open(os.path.join(ROOT, 'nethack/mon_class.json'), 'w'), indent=0, sort_keys=True)
    json.dump(diff, open(os.path.join(ROOT, 'nethack/mon_difficulty.json'), 'w'), sort_keys=True)


def form_props():
    """polyself.c set_uasmon PROPSET list and the youprop.h macros that read the form, evaluated per monster form
    (mondata.h macros) -> {name: [props]}"""
    out = {}
    for f in monsters():
        name, mlet, mr, f1, f2, f3 = f[1], int(f[2]), int(f[3]), int(f[4]), int(f[5]), int(f[6])
        ad = [int(x) for x in f[7].split(',')]
        p = [n for b, n in MR if mr & b]
        if f2 & (0x2 | 0x4 | 0x100):
            p.append('drain_res')  # resists_drli: undead, were, demon
        if 1 in ad or 242 in ad or name == 'baby gray dragon':
            p.append('antimagic')
        if mlet == S_FUNGUS or name == 'ghoul':
            p.append('sick_res')
        if name in ('stalker', 'bat', 'giant bat', 'vampire bat'):
            p.append('stunned')
        if 36 in ad:
            p.append('halluc_res')
        if f1 & 0x01000000:
            p.append('see_invis')
        if name in ('floating eye', 'mind flayer', 'master mind flayer'):
            p.append('telepat')
        if f3 & 0x0100:
            p.append('infravision')
        if name in ('stalker', 'black light'):
            p.append('invis')
        if f1 & 0x02000000:
            p.append('teleport')
        if f1 & 0x04000000:
            p.append('teleport_control')
        floater = mlet in (S_EYE, S_LIGHT)
        if floater:
            p.append('levitation')
        if f1 & 0x1 and not floater:
            p.append('flying')
        if f1 & 0x2:
            p.append('swimming')
        if f1 & 0x8:
            p.append('passes_walls')
        if f1 & (0x200 | 0x400):
            p.append('magical_breathing')  # youprop.h Breathless, Amphibious: breathless(), amphibious() of the form
        if f1 & 0x00800000:
            p.append('regeneration')
        if name == 'silver dragon':
            p.append('reflecting')
        if f2 & (0x4 | 0x100) or mlet == S_VAMPIRE or name == 'shade' or (mlet == S_IMP and name != 'tengu'):
            p.append('hate_silver')  # youprop.h Hate_silver: mondata.c hates_silver() of the form
        out[name] = p
    return out


def form_sheds():
    """polyself.c break_armor and drop_weapon per monster form (mondata.c breakarm, sliparm, num_horns; mondata.h nohands,
    verysmall, slithy, cantwield): the worn slots a polymorph into it empties, which do_wear.c canwearobj then keeps empty
    -> {name: [slots]}; 'horns': a helmet that is not flimsy, 'body': but a hobbit's elven armor (worn.c racial_exception)"""
    out = {}
    for f in monsters():
        name, mlet, f1, size = f[1], int(f[2]), int(f[4]), int(f[14])
        nohands, verysmall = f1 & 0x2000, size < 1
        slip = mlet in (S_VORTEX, S_GHOST) or name == 'air elemental' or size <= 1
        brk = not slip and (size >= 3 or (size > 1 and not f1 & 0x20000) or name in ('marilith', 'winged gargoyle'))
        s = ['body', 'cloak', 'shirt'] if slip or brk else []
        if name in ('horned devil', 'minotaur', 'Asmodeus', 'balrog', 'white unicorn', 'gray unicorn', 'black unicorn', 'ki-rin'):
            s.append('horns')
        if nohands or verysmall:
            s += ['gloves', 'shield', 'helmet', 'weapon']
        if nohands or verysmall or f1 & 0x80000 or mlet == S_CENTAUR:
            s.append('boots')
        out[name] = s
    return out


def main():
    pn = props()
    objs = objects(pn)
    for gi, g in enumerate(shuffle_groups(objs)):
        for i in g:
            objs[i]['shuffle'] = gi
    arts = artifacts(objs)
    json.dump({'source': 'NetHack 3.6.6 objects.c, prop.h, artilist.h, monst.c', 'props': [pn[k] for k in sorted(pn)],
               'objects': objs, 'artifacts': arts, 'forms': form_props(), 'form_sheds': form_sheds()},
              open(os.path.join(ROOT, 'nethack/objdata.json'), 'w'), indent=0)
    monster_tables()
    print(len(objs), 'objects', len(arts), 'artifacts')


if __name__ == '__main__':
    main()
