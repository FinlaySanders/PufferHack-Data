# gt2jsonl.py GT OUT.jsonl.gz [--keys KEYLOG] [--idx NAO.idx] [--plan PLAN] [--name N] [--tier T] [--source S]
# A gt_replay GT_OUT stream (optionally .bz2) as JSON lines: one "game" header, then one "state" record per key whose
# state, status, inventory text, message or wait kind changed (the state at key K is the last record with k <= K).
# Every state record is complete (no deltas). Schema: notes/groundtruth.md section 10.
import bisect, bz2, gzip, json, re, sys

PROPS = ('', 'fire_res', 'cold_res', 'sleep_res', 'disint_res', 'shock_res', 'poison_res', 'acid_res', 'stone_res', 'drain_res',
         'sick_res', 'invulnerable', 'antimagic', 'stunned', 'confusion', 'blinded', 'deaf', 'sick', 'stoned', 'strangled',
         'vomiting', 'glib', 'slimed', 'halluc', 'halluc_res', 'fumbling', 'wounded_legs', 'sleepy', 'hunger', 'see_invis',
         'telepat', 'warning', 'warn_of_mon', 'warn_undead', 'searching', 'clairvoyant', 'infravision', 'detect_monsters',
         'adorned', 'invis', 'displaced', 'stealth', 'aggravate_monster', 'conflict', 'jumping', 'teleport',
         'teleport_control', 'levitation', 'flying', 'wwalking', 'swimming', 'magical_breathing', 'passes_walls',
         'slow_digestion', 'half_spdam', 'half_phdam', 'regeneration', 'energy_regeneration', 'protection',
         'prot_from_shape_changers', 'polymorph', 'polymorph_control', 'unchanging', 'fast', 'reflecting', 'free_action',
         'fixed_abil', 'lifesaved')  # include/prop.h:16-89
CLASSES = ('', 'illobj', 'weapon', 'armor', 'ring', 'amulet', 'tool', 'food', 'potion', 'scroll', 'spellbook', 'wand', 'coin',
           'gem', 'rock', 'ball', 'chain', 'venom')  # include/objclass.h
SLOTS = ((0x1, 'body'), (0x2, 'cloak'), (0x4, 'helmet'), (0x8, 'shield'), (0x10, 'gloves'), (0x20, 'boots'), (0x40, 'shirt'),
         (0x100, 'weapon'), (0x200, 'quiver'), (0x400, 'swapweapon'), (0x1000, 'carried_artifact'),
         (0x2000, 'invoked_artifact'), (0x10000, 'amulet'), (0x20000, 'left_ring'), (0x40000, 'right_ring'),
         (0x80000, 'eyewear'), (0x100000, 'saddle'), (0x200000, 'ball'), (0x400000, 'chain'))  # include/prop.h:99-125
SKILLS = ('', 'dagger', 'knife', 'axe', 'pick-axe', 'short sword', 'broadsword', 'long sword', 'two-handed sword', 'scimitar',
          'saber', 'club', 'mace', 'morning star', 'flail', 'hammer', 'quarterstaff', 'polearms', 'spear', 'trident', 'lance',
          'bow', 'sling', 'crossbow', 'dart', 'shuriken', 'boomerang', 'whip', 'unicorn horn', 'attack spells',
          'healing spells', 'divination spells', 'enchantment spells', 'clerical spells', 'escape spells', 'matter spells',
          'bare handed combat', 'two weapon combat', 'riding')  # include/skills.h:24-65
SKILL_LV = ('restricted', 'unskilled', 'basic', 'skilled', 'expert', 'master', 'grand master')
HUNGER = ('satiated', 'not hungry', 'hungry', 'weak', 'fainting', 'fainted', 'starved')  # include/hack.h:48
ENCUMBRANCE = ('unencumbered', 'burdened', 'stressed', 'strained', 'overtaxed', 'overloaded')
ALIGN = {-1: 'chaotic', 0: 'neutral', 1: 'lawful', -128: 'none'}
ATTRS = ('Str', 'Int', 'Wis', 'Dex', 'Con', 'Cha')
BL = ('x', 'y', 'strength_percentage', 'strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma', 'score',
      'hitpoints', 'max_hitpoints', 'depth', 'gold', 'energy', 'max_energy', 'armor_class', 'monster_level',
      'experience_level', 'experience_points', 'time', 'hunger_state', 'carrying_capacity', 'dungeon_number', 'level_number',
      'condition', 'alignment')  # NLE blstats
CONDITIONS = ('stone', 'slime', 'strngl', 'foodpois', 'termill', 'blind', 'deaf', 'stun', 'conf', 'hallu', 'lev', 'fly',
              'ride')  # include/botl.h:57-69
CONDUCT = ('unvegetarian', 'unvegan', 'food', 'gnostic', 'weaphit', 'killer', 'literate', 'polypiles', 'polyselfs', 'wishes',
           'wisharti')
EVENTS = ('minor_oracle', 'major_oracle', 'read_tribute', 'qcalled', 'qexpelled', 'qcompleted', 'uheard_tune',
          'uopened_dbridge', 'invoked', 'gehennom_entered', 'udemigod', 'uvibrated', 'ascended', 'uhand_of_elbereth')
ACHIEVE = ('amulet', 'bell', 'book', 'menorah', 'enter_gehennom', 'ascended', 'mines_luckstone', 'finish_sokoban',
           'killed_medusa')
WORN = ('weapon', 'swapweapon', 'quiver', 'body', 'cloak', 'helmet', 'shield', 'gloves', 'boots', 'shirt', 'amulet',
        'left_ring', 'right_ring', 'eyewear', 'ball')
CORPSE_LIKE = {'corpse', 'tin', 'egg', 'statue', 'figurine'}
KV = re.compile(r'(\w+)=(\S*)')
DUMPS = dict(separators=(',', ':'), ensure_ascii=False)


def read_idx(p):
    """ttyrec_nao.py .idx: v1 records before each key, then 'nrec=N'"""
    v, n = [], None
    for l in open(p):
        if l.startswith('nrec='):
            n = int(l[5:])
        elif l.strip():
            v.append(int(l))
    return v, n


def opener(p):
    return bz2.open(p, 'rt', errors='replace') if p.endswith('.bz2') else open(p, errors='replace')


def slots(mask):
    return [n for b, n in SLOTS if mask & b]


def ints(s, sep=','):
    return [int(x) for x in s.split(sep)]


class Conv:
    def __init__(self):
        self.obj, self.art, self.pm, self.dgn = {}, {}, {}, {}
        self.sec = {}
        self.frag = {}
        self.oc_nk, self.oc_un, self.oc_pd = {}, {}, {}
        self.vis_inv, self.bl = [], None

    # --- sections -> JSON fragments (rebuilt only when a section changed)
    def f_hero(self):
        d = {}
        lines = self.sec.get('u', [])
        worn = []
        for l in lines:
            if l.startswith('worn '):
                worn = [int(x) for x in l.split()[1:]]
            elif l.startswith('hero '):
                d.update(KV.findall(l))
            else:
                d.update(KV.findall(l))
        self.worn_ids = dict(zip(WORN, worn))
        hp, hpmax = ints(d['hp'], '/')
        en, enmax = ints(d['en'], '/')
        lev, levmax = ints(d['lev'], '/')
        luck, moreluck = ints(d['luck'])
        atype, arec = ints(d['align'])
        bless, blesscnt = ints(d['bless'])
        umonnum, umonster = ints(d['mon'])
        mh, mhmax = ints(d['mh'], '/')
        dnum, dlevel = ints(d['dz'])
        x, y = ints(d['pos'])
        sprot = ints(d['sprot'])
        swl = ints(d['swallow'])
        trap = ints(d['trap'])
        lycn = int(d['lycn'])
        cond = ints(d['conduct'])
        have = ints(d['have'])
        ev, ach = d.get('event', ''), d.get('achieve', '')
        hero = {
            'role': d.get('role'), 'race': d.get('race'), 'gender': 'female' if d.get('female') == '1' else 'male',
            'align': ALIGN.get(atype, atype), 'align_orig': ALIGN.get(int(d.get('align0', atype)), None),
            'align_record': arec, 'xl': lev, 'xl_max': levmax, 'exp': int(d['exp']), 'hp': hp, 'hpmax': hpmax, 'pw': en,
            'pwmax': enmax, 'ac': int(d['uac']) if 'uac' in d else None, 'dnum': dnum, 'dlevel': dlevel,
            'branch': self.dgn.get(dnum, ('?', 0))[0], 'x': x, 'y': y, 'nutrition': int(d['hunger']),
            'hunger': HUNGER[int(d['hs'])] if 0 <= int(d['hs']) < len(HUNGER) else int(d['hs']), 'luck': luck + moreluck,
            'luck_base': luck, 'luck_bonus': moreluck, 'god_anger': int(d['gang']), 'gifts': int(d['gifts']),
            'divine_protection': bless, 'prayer_timeout': blesscnt, 'invulnerable': int(d['inv']),
            'form': None if umonnum == umonster else {'monster': self.pm.get(umonnum, umonnum), 'hp': mh, 'hpmax': mhmax,
                                                       'timeout': int(d['mtd'])},
            'base_monster': self.pm.get(umonster, umonster), 'lycanthropy': self.pm.get(lycn) if lycn >= 0 else None,
            'spell_protection': sprot[0], 'swallowed': swl[0], 'stuck_to': int(d['stuck']), 'steed': int(d['steed']),
            'trapped': trap[0], 'trap_type': trap[1] if trap[0] else None, 'in_water': int(d['inw']),
            'deaths': int(d['mort']), 'twoweap': int(d.get('twoweap', 0)), 'multi': int(d['multi']),
            'have': dict(zip(('amulet', 'bell', 'book', 'menorah', 'questart'), have)),
        }
        conduct = dict(zip(CONDUCT, cond))
        events = {k: int(c) for k, c in zip(EVENTS, ev)}
        achieve = {k: int(c) for k, c in zip(ACHIEVE, ach)}
        return '"hero":%s,"conduct":%s,"events":%s,"achieve":%s' % (json.dumps(hero, **DUMPS), json.dumps(conduct, **DUMPS),
                                                                    json.dumps(events, **DUMPS), json.dumps(achieve, **DUMPS))

    def f_attr(self):
        out = {}
        for l in self.sec.get('attr', []):
            if l.startswith('aexe'):
                continue
            i, vals = l.split()
            cur, base, bon, mx, tmp, tim = ints(vals, '/')
            out[ATTRS[int(i)]] = {'cur': cur, 'base': base, 'bonus': bon, 'max': mx, 'temp': tmp, 'time': tim}
        return '"attr":' + json.dumps(out, **DUMPS)

    def f_prop(self):
        out = {}
        for l in self.sec.get('prop', []):
            i, intr, extr, blk = (int(x) for x in l.split())
            src = [n for b, n in ((0x1000000, 'exper'), (0x2000000, 'race'), (0x4000000, 'outside'), (0x10000000, 'form'))
                   if intr & b]
            p = {'active': bool((intr & 0x17ffffff or extr) and not blk), 'intrinsic': src, 'timeout': intr & 0xffffff,
                 'extrinsic': slots(extr), 'blocked': slots(blk)}
            if intr & 0x20000000:
                p['controllable'] = True
            if extr & ~0x7f377f:
                p['extrinsic_other'] = extr & ~0x7f377f
            out[PROPS[i]] = p
        return '"props":' + json.dumps(out, **DUMPS)

    def f_skill(self):
        out = {}
        for l in self.sec.get('skill', []):
            if l.startswith('adv='):
                continue
            i, sk, mx, adv = (int(x) for x in l.split())
            if i and (sk or mx):
                out[SKILLS[i]] = {'level': SKILL_LV[sk], 'max': SKILL_LV[mx], 'practice': adv}
        return '"skills":' + json.dumps(out, **DUMPS)

    def f_spell(self):
        out = []
        for l in self.sec.get('spell', []):
            d = dict(KV.findall(l))
            sid = int(d['id'])
            out.append({'name': self.obj.get(sid, (0, '?', ''))[1], 'otyp': sid, 'level': int(d['lev']),
                        'retention': int(d['know'])})
        return '"spells":' + json.dumps(out, **DUMPS)

    def parse_oc(self):
        self.oc_nk, self.oc_un, self.oc_pd = {}, {}, {}
        for l in self.sec.get('oc', []):
            p = l.split(' ', 4)
            i, nk, pd = int(p[0]), int(p[1][3:]), int(p[3][3:])
            un = p[4] if len(p) > 4 and p[4] != '-' else None
            self.oc_nk[i], self.oc_pd[i] = nk, pd
            if un:
                self.oc_un[i] = un

    def f_known(self):
        out = []
        for i, (cls, name, desc) in sorted(self.obj.items()):
            if desc == '-':
                continue
            nk, un = self.oc_nk.get(i, 0), self.oc_un.get(i)
            if nk or un:
                out.append({'otyp': i, 'name': name, 'desc': desc, 'class': CLASSES[cls], 'identified': nk,
                            'prediscovered': self.oc_pd.get(i, 0), 'called': un})
        return '"known":' + json.dumps(out, **DUMPS)

    def obj_json(self, line):
        head, _, named = line.partition(' named=')
        d = dict(KV.findall(head))
        tag = head.split()[0]
        depth = int(tag[1:]) if tag[1:].isdigit() else 0
        typ = int(d['typ'])
        cls, name, desc = self.obj.get(typ, (int(d['cls']), '?', '-'))
        bc = d['bc']
        o = {'o_id': int(d['id']), 'otyp': typ, 'name': name, 'class': CLASSES[int(d['cls'])],
             'desc': None if desc == '-' else desc, 'type_known': self.oc_nk.get(typ, 0), 'called': self.oc_un.get(typ),
             'quan': int(d['q']), 'spe': int(d['spe']),
             'buc': 'blessed' if bc[0] == '1' else 'cursed' if bc[1] == '1' else 'uncursed',
             'known': int(d['kn']), 'dknown': int(d['dk']), 'bknown': int(d['bk']), 'rknown': int(d['rk']),
             'cknown': int(d['ck']), 'lknown': int(d['lk'])}
        er = ints(d['er'])
        o['erosion'] = er[:2]
        o['erodeproof'] = er[2]
        o['greased'] = int(d['gr'])
        o['worn'] = slots(int(d['worn']))
        art = int(d['art'])
        o['artifact'] = self.art.get(art, art) if art else None
        cnm = int(d['cnm'])
        o['corpse'] = self.pm.get(cnm, cnm) if name in CORPSE_LIKE and cnm >= 0 else None
        o['recharged'] = int(d['rech'])
        o['lit'] = int(d['lit'])
        o['named'] = named.strip() if named.strip() != '-' else None
        o['wt'] = int(d['wt'])
        o['age'] = int(d['age'])
        o['eaten'] = int(d['eat'])
        o['unpaid'] = int(d['ubill'])
        o['trapped'] = int(d['trap'])
        return depth, chr(int(d['let'])) if int(d['let']) else '', o

    def f_inv(self):
        vis = {v[0]: v for v in self.vis_inv}
        top, stack = [], []
        for l in self.sec.get('inv', []):
            depth, let, o = self.obj_json(l)
            if depth == 0:
                v = vis.get(let)
                o = {'let': let, **o, 'text': v[3] if v else None, 'glyph': v[2] if v else None}
                top.append(o)
                stack = [o]
            else:
                stack = stack[:depth]
                par = stack[-1] if stack else None
                if par is not None:
                    par.setdefault('contents', []).append(o)
                stack.append(o)
        true_lets = {o['let'] for o in top}
        extra = [{'let': v[0], 'text': v[3], 'glyph': v[2], 'class': CLASSES[v[1]] if v[1] < len(CLASSES) else v[1]}
                 for v in self.vis_inv if v[0] not in true_lets]
        s = '"inv":' + json.dumps(top, **DUMPS)
        if extra:  # visible rows with no true object (never seen at command prompts)
            s += ',"inv_vis_only":' + json.dumps(extra, **DUMPS)
        return s

    def f_vis(self, msg, cur):
        bl = self.bl or [0] * 27
        d = dict(zip(BL, bl))
        d['conditions'] = [n for j, n in enumerate(CONDITIONS) if bl[25] >> j & 1]
        return '"vis":' + json.dumps({'bl': d, 'msg': msg, 'cursor': cur}, **DUMPS)


def run(gt, out, keys=None, idx=None, plan=None, name='', tier='', source=''):
    c = Conv()
    plan_rows = {}
    if plan:
        for l in open(plan):
            p = l.split()
            if len(p) >= 3:
                plan_rows[int(p[0])] = (p[1], int(p[2]))
    idxv, nrec = read_idx(idx) if idx else (None, None)
    rc = ''
    if keys:
        for l in open(keys, errors='replace'):
            if l.startswith('R '):
                rc += l[2:]
            elif l.startswith('O ') and not l.startswith('O @'):
                rc = 'OPTIONS=' + l[2:]
            elif l.startswith('K'):
                break
    settled = sorted({i - 1 for i in idxv if i > 0} | {nrec - 1}) if idxv is not None else None
    fo = gzip.open(out, 'wt', compresslevel=6)
    header_done = False
    pend = None  # (k, key, moves, wait, cur) of the K line being read
    msg = ''
    changed = set()
    vis_changed = False
    prev_sig = None
    nstates = 0
    last_k = -2

    def header():
        objs = [{'otyp': i, 'class': CLASSES[cl], 'name': n, 'desc': None if d == '-' else d}
                for i, (cl, n, d) in sorted(c.obj.items())]
        h = {'type': 'game', 'schema': 1, 'name': name, 'tier': tier, 'source': source,
             'engine': 'lean 0f4efcabe (NetHack 3.6.6 = NLE 0.9.0, tty 24x80)', 'term': [24, 80], 'options': rc,
             'nkeys': len(idxv) if idxv is not None else None, 'objects': objs,
             'artifacts': {str(k): v for k, v in sorted(c.art.items())}, 'monsters': [c.pm[i] for i in sorted(c.pm)],
             'dungeons': [{'dnum': k, 'name': v[0], 'depth_start': v[1]} for k, v in sorted(c.dgn.items())]}
        fo.write(json.dumps(h, **DUMPS) + '\n')

    def frame_of(k):  # v1 record after which state k is on screen (key k+1 typed there), its settled-frame ordinal
        if idxv is None:
            return None, None
        r = idxv[k + 1] - 1 if k + 1 < len(idxv) else nrec - 1
        if r < 0:
            return None, None
        return r, bisect.bisect_left(settled, r)

    def flush():
        nonlocal prev_sig, nstates, changed, vis_changed
        if pend is None:
            return
        k, key, moves, wait, cur = pend
        if changed or vis_changed:
            if changed & {'u'}:
                c.frag['hero'] = c.f_hero()
            if 'attr' in changed:
                c.frag['attr'] = c.f_attr()
            if 'prop' in changed:
                c.frag['prop'] = c.f_prop()
            if 'skill' in changed:
                c.frag['skill'] = c.f_skill()
            if 'spell' in changed:
                c.frag['spell'] = c.f_spell()
            if 'oc' in changed:
                c.parse_oc()
                c.frag['known'] = c.f_known()
            if changed & {'inv', 'oc'} or vis_changed:
                c.frag['inv'] = c.f_inv()
        sig = (wait,)
        if not (changed or vis_changed or msg or sig != prev_sig or k < 0):
            return
        prev_sig = sig
        rec, frame = frame_of(k)
        pl = plan_rows.get(k)
        head = {'type': 'state', 'k': k, 'key': key, 'turn': moves, 'wait': wait, 'rec': rec, 'frame': frame}
        if pl:
            head['plan'], head['wiz'] = pl
        s = json.dumps(head, **DUMPS)[:-1]
        parts = [c.frag.get(x) for x in ('hero', 'attr', 'prop', 'skill', 'spell', 'inv', 'known')]
        fo.write(s + ',' + ','.join(p for p in parts if p) + ',' + c.f_vis(msg, cur) + '}\n')
        nstates += 1

    with opener(gt) as f:
        for line in f:
            line = line.rstrip('\n')
            t = line[:2]
            if t == 'K ':
                if not header_done:
                    header()
                    header_done = True
                flush()
                p = line.split()
                d = dict(KV.findall(line))
                m = ints(d['misc'])
                # NLE sets the xwaitforspace flag (misc[2]) in menus too: a menu on screen wins over 'more'
                wait = 'yn' if m[0] else 'getline' if m[1] else 'menu' if d.get('menu') == '1' else 'more' if m[2] else 'cmd'
                pend = (int(p[1]), int(p[2]), int(d['moves']), wait, ints(d['cur']))
                last_k = int(p[1])
                msg = ''
                changed = set()
                vis_changed = False
                continue
            if t == 'C ':
                for s in line.split()[1:]:
                    c.sec[s] = []
                    changed.add(s)
                continue
            if t == 'V ':
                if line.startswith('V bl '):
                    c.bl = [int(x) for x in line.split()[2:]]
                    vis_changed = True
                elif line.startswith('V msg '):
                    msg = line[6:]
                elif line == 'V inv':
                    c.vis_inv = []
                    vis_changed = True
                elif line.startswith('V i '):
                    p = line.split(' ', 5)
                    c.vis_inv.append((p[2], int(p[3]), int(p[4]), p[5] if len(p) > 5 else ''))
                continue
            if not header_done:
                if line.startswith('OBJ '):
                    _, i, cl, rest = line.split(' ', 3)
                    n, _, de = rest.partition('|')
                    c.obj[int(i)] = (int(cl), n, de)
                    continue
                if line.startswith('ART '):
                    _, i, n = line.split(' ', 2)
                    c.art[int(i)] = n
                    continue
                if line.startswith('PM '):
                    _, i, n = line.split(' ', 2)
                    c.pm[int(i)] = n
                    continue
                if line.startswith('DGN '):
                    _, i, d0, n = line.split(' ', 3)
                    c.dgn[int(i)] = (n, int(d0))
                    continue
            sec, _, rest = line.partition(' ')
            if sec in c.sec:
                c.sec[sec].append(rest)
        flush()
    fo.close()
    return nstates, last_k


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = {}
    pos = []
    j = 0
    while j < len(a):
        if a[j].startswith('--'):
            opt[a[j][2:]] = a[j + 1]
            j += 2
        else:
            pos.append(a[j])
            j += 1
    n, k = run(pos[0], pos[1], **opt)
    print('states', n, 'last_key', k)
