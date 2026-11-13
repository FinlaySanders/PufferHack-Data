# gtparse.py: reads a gt_replay GT_OUT file (optionally .bz2) and yields the full ground-truth state after every key.
#   python gtparse.py GT [KEY]  prints the state at KEY (default: last) in readable form
import bz2, re, sys

PROPS = ('', 'fire_res', 'cold_res', 'sleep_res', 'disint_res', 'shock_res', 'poison_res', 'acid_res', 'stone_res', 'drain_res',
         'sick_res', 'invulnerable', 'antimagic', 'stunned', 'confusion', 'blinded', 'deaf', 'sick', 'stoned', 'strangled',
         'vomiting', 'glib', 'slimed', 'halluc', 'halluc_res', 'fumbling', 'wounded_legs', 'sleepy', 'hunger', 'see_invis',
         'telepat', 'warning', 'warn_of_mon', 'warn_undead', 'searching', 'clairvoyant', 'infravision', 'detect_monsters',
         'adorned', 'invis', 'displaced', 'stealth', 'aggravate_monster', 'conflict', 'jumping', 'teleport',
         'teleport_control', 'levitation', 'flying', 'wwalking', 'swimming', 'magical_breathing', 'passes_walls',
         'slow_digestion', 'half_spdam', 'half_phdam', 'regeneration', 'energy_regeneration', 'protection',
         'prot_from_shape_changers', 'polymorph', 'polymorph_control', 'unchanging', 'fast', 'reflecting', 'free_action',
         'fixed_abil', 'lifesaved')
CLASSES = {1: 'illobj', 2: 'weapon', 3: 'armor', 4: 'ring', 5: 'amulet', 6: 'tool', 7: 'food', 8: 'potion', 9: 'scroll',
           10: 'spellbook', 11: 'wand', 12: 'coin', 13: 'gem', 14: 'rock', 15: 'ball', 16: 'chain', 17: 'venom'}  # objclass.h
SKIP = {'u', 'attr', 'prop', 'skill', 'spell', 'inv', 'oc', 'disco'}
KV = re.compile(r'(\w+)=(\S*)')


def opener(p):
    return bz2.open(p, 'rt', errors='replace') if p.endswith('.bz2') else open(p, errors='replace')


def kv(s):
    return {k: v for k, v in KV.findall(s)}


def parse_obj(line):
    head, _, named = line.partition(' named=')
    d = kv(head)
    tag = head.split()[0]
    return {'depth': int(tag[1:]) if tag[1:].isdigit() else 0, 'o_id': int(d['id']), 'otyp': int(d['typ']),
            'oclass': int(d['cls']), 'quan': int(d['q']), 'spe': int(d['spe']), 'blessed': d['bc'][0] == '1',
            'cursed': d['bc'][1] == '1', 'known': d['kn'] == '1', 'dknown': d['dk'] == '1', 'bknown': d['bk'] == '1',
            'rknown': d['rk'] == '1', 'cknown': d['ck'] == '1', 'lknown': d['lk'] == '1',
            'eroded': [int(x) for x in d['er'].split(',')], 'greased': d['gr'] == '1', 'lit': d['lit'] == '1',
            'worn': int(d['worn']), 'invlet': chr(int(d['let'])) if int(d['let']) else '', 'artifact': int(d['art']),
            'age': int(d['age']), 'corpsenm': int(d['cnm']), 'owt': int(d['wt']), 'recharged': int(d['rech']),
            'unpaid': d['ubill'] == '1', 'name': named.strip() if named.strip() != '-' else ''}


class State:
    def __init__(self):
        self.obj, self.art, self.pm, self.dgn = {}, {}, {}, {}
        self.sec = {s: [] for s in SKIP}
        self.bl, self.vis_inv, self.msg = None, [], ''
        self.key = self.keyval = self.moves = None
        self.misc = self.cursor = None

    def truename(self, o):
        cls, name, descr = self.obj.get(o['otyp'], (0, '?', '?'))
        bits = []
        bits.append('blessed' if o['blessed'] else 'cursed' if o['cursed'] else 'uncursed')
        er = o['eroded']
        for lvl, word in ((er[0], 'burnt/rusty'), (er[1], 'rotted/corroded')):
            if lvl:
                bits.append(('', '', 'very ', 'thoroughly ')[lvl] + word)
        if er[2]:
            bits.append('fixed')
        if cls in (2, 3) or (cls == 4 and o['spe']):
            bits.append('%+d' % o['spe'])
        n = name
        prefix = {8: 'potion of ', 9: 'scroll of ', 10: 'spellbook of ', 11: 'wand of ', 4: 'ring of ', 5: ''}.get(cls, '')
        if prefix and not (cls == 9 and name == 'blank paper') and not (cls == 10 and name in ('blank paper', 'Book of the Dead', 'novel')):
            n = prefix + name
        if o['corpsenm'] >= 0 and o['otyp'] in self.corpse_like:
            n = '%s %s' % (self.pm.get(o['corpsenm'], '?'), n)
        s = '%d %s %s' % (o['quan'], ' '.join(bits), n)
        if cls == 11 or (cls == 6 and name in ('magic marker', 'horn of plenty', 'bag of tricks', 'can of grease', 'crystal ball', 'magic lamp', 'expensive camera', 'tinning kit', 'frost horn', 'fire horn', 'magic flute', 'magic harp', 'drum of earthquake')):
            s += ' (%d)' % o['spe']
        if o['artifact']:
            s += ' [%s]' % self.art.get(o['artifact'], '?')
        if o['name']:
            s += ' named ' + o['name']
        return s

    @property
    def corpse_like(self):
        return {i for i, (c, n, d) in self.obj.items() if n in ('corpse', 'tin', 'egg', 'statue', 'figurine')}

    def u(self):
        d = {}
        for l in self.sec['u']:
            d.update(kv(l))
        return d

    def attrs(self):
        out = []
        for l in self.sec['attr']:
            if l.startswith('aexe'):
                continue
            i, vals = l.split()
            cur, base, bon, mx, tmp, tim = (int(x) for x in vals.split('/'))
            out.append({'cur': cur, 'base': base, 'bonus': bon, 'max': mx, 'temp': tmp, 'time': tim})
        return out

    def props(self):
        out = {}
        for l in self.sec['prop']:
            i, intr, extr, blk = (int(x) for x in l.split())
            out[PROPS[i]] = {'timeout': intr & 0xffffff, 'fromexper': bool(intr & 0x1000000),
                             'fromrace': bool(intr & 0x2000000), 'fromoutside': bool(intr & 0x4000000),
                             'fromform': bool(intr & 0x10000000), 'extrinsic': extr, 'blocked': blk}
        return out

    def inventory(self):
        return [parse_obj(l) for l in self.sec['inv']]

    def known_types(self):
        out = {}
        for l in self.sec['oc']:
            parts = l.split(' ', 4)
            i, nk = int(parts[0]), int(parts[1][3:])
            uname = parts[4] if len(parts) > 4 else '-'
            if nk or uname != '-':
                out[i] = {'name_known': bool(nk), 'called': None if uname == '-' else uname}
        return out


def states(path):
    st = State()
    started = False
    with opener(path) as f:
        for line in f:
            line = line.rstrip('\n')
            if line.startswith('OBJ '):
                _, i, c, rest = line.split(' ', 3)
                name, _, descr = rest.partition('|')
                st.obj[int(i)] = (int(c), name, descr)
                continue
            if line.startswith('ART '):
                _, i, n = line.split(' ', 2)
                st.art[int(i)] = n
                continue
            if line.startswith('DGN '):
                _, i, d0, n = line.split(' ', 3)
                st.dgn[int(i)] = (n, int(d0))
                continue
            if line.startswith('PM '):
                _, i, n = line.split(' ', 2)
                st.pm[int(i)] = n
                continue
            if line.startswith('K '):
                if started:
                    yield st
                started = True
                p = line.split()
                st.key, st.keyval = int(p[1]), int(p[2])
                d = kv(line)
                st.moves = int(d['moves'])
                st.misc = tuple(int(x) for x in d['misc'].split(','))
                st.cursor = tuple(int(x) for x in d['cur'].split(','))
                st.msg = ''
                continue
            if line.startswith('C '):
                for s in line.split()[1:]:
                    st.sec[s] = []
                continue
            if line.startswith('V bl '):
                st.bl = [int(x) for x in line.split()[2:]]
                continue
            if line.startswith('V msg '):
                st.msg = line[6:]
                continue
            if line == 'V inv':
                st.vis_inv = []
                continue
            if line.startswith('V i '):
                p = line.split(' ', 5)
                st.vis_inv.append({'letter': p[2], 'oclass': int(p[3]), 'glyph': int(p[4]), 'text': p[5] if len(p) > 5 else ''})
                continue
            sec, _, rest = line.partition(' ')
            if sec in st.sec:
                st.sec[sec].append(rest)
    if started:
        yield st


def show(st):
    bl = st.bl or [0] * 27
    u = st.u()
    print('%s' % st.dgn.get(bl[23], ('?', 0))[0], end='  ')
    print('key %d moves %d  dlvl %d (dnum %d)  XL %d exp %d  HP %s  Pw %s  AC %d  gold %d  hunger %s  luck %s  align %s'
          % (st.key, st.moves, bl[12], bl[23], bl[18], bl[19], u.get('hp'), u.get('en'), bl[16], bl[13], u.get('hunger'),
             u.get('luck'), u.get('align')))
    print('conduct', u.get('conduct'), ' prayer(ublessed,ublesscnt)', u.get('bless'), ' poly', u.get('mon'), u.get('mtd'))
    print('attributes Str/Int/Wis/Dex/Con/Cha cur:', [a['cur'] for a in st.attrs()], 'max:', [a['max'] for a in st.attrs()])
    print('properties:')
    for k, v in st.props().items():
        src = [s for s in ('fromexper', 'fromrace', 'fromoutside', 'fromform') if v[s]]
        print('   %-18s timeout=%-6d %s extrinsic=0x%x%s' % (k, v['timeout'], ','.join(src), v['extrinsic'],
                                                           ' blocked=0x%x' % v['blocked'] if v['blocked'] else ''))
    vis = {v['letter']: v['text'] for v in st.vis_inv}
    print('inventory (true | visible):')
    for o in st.inventory():
        if o['depth']:
            print('      in container: %s' % st.truename(o))
            continue
        flags = ''.join(c for c, k in (('k', 'known'), ('d', 'dknown'), ('b', 'bknown'), ('r', 'rknown')) if o[k])
        print('   %s %-52s | %-50s [%s]' % (o['invlet'], st.truename(o), vis.get(o['invlet'], '?'), flags))
    kt = st.known_types()
    print('identified types: %d   called: %s' % (sum(1 for v in kt.values() if v['name_known']),
                                              {st.obj[i][1]: v['called'] for i, v in kt.items() if v['called']}))


if __name__ == '__main__':
    want = int(sys.argv[2]) if len(sys.argv) > 2 else None
    last = None
    for s in states(sys.argv[1]):
        last = s
        if want is not None and s.key == want:
            break
    show(last)
