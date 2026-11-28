"""gen_rx.py: every compiled pattern of the tracker modules -> rx_tab.inc and rx_tab.h for rx.c.
A pattern held in a module variable NAME of tracker/MOD.py becomes `RX_MOD_NAME`; inside a list, tuple or dict the
position is appended (`RX_luck_RULES_3_0`). Named groups get `RX_MOD_NAME__group` constants."""
import os
import re
import re._parser as sp
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from tracker import cops, ident, items, luck, piety, props, state  # noqa: E402
from tracker.ttyrec import _CP437  # noqa: E402

MODULES = (state, props, cops, luck, piety, ident, items)
OPS = ('CHAR', 'STR', 'ANY', 'SET', 'SPLIT', 'JMP', 'SAVE', 'BOL', 'EOL', 'EOS', 'WORDB', 'NWORDB', 'LOOK', 'MATCH', 'FAIL')
CHAR, STR, ANY, SET, SPLIT, JMP, SAVE, BOL, EOL, EOS, WORDB, NWORDB, LOOK, MATCH, FAIL = range(len(OPS))
CH = [chr(b) if b < 128 else _CP437[b - 128] for b in range(256)]  # the character each screen byte is decoded to
BYTE = {c: b for b, c in enumerate(CH)}
AT = {'AT_BEGINNING': BOL, 'AT_BEGINNING_STRING': BOL, 'AT_END': EOL, 'AT_END_STRING': EOS, 'AT_BOUNDARY': WORDB,
      'AT_NON_BOUNDARY': NWORDB}
CATEGORY = {'CATEGORY_DIGIT': r'\d', 'CATEGORY_NOT_DIGIT': r'\D', 'CATEGORY_SPACE': r'\s', 'CATEGORY_NOT_SPACE': r'\S',
            'CATEGORY_WORD': r'\w', 'CATEGORY_NOT_WORD': r'\W'}
sets, pool = [], bytearray()


def set_of(pred):
    bits = bytes(sum(1 << k for k in range(8) if pred(CH[8 * i + k])) for i in range(32))
    if bits not in sets:
        sets.append(bits)
    return sets.index(bits)


def in_set(av):
    neg, tests = False, []
    for op, a in av:
        op = str(op)
        if op == 'NEGATE':
            neg = True
        elif op == 'LITERAL':
            tests.append(lambda c, a=a: ord(c) == a)
        elif op == 'RANGE':
            tests.append(lambda c, a=a: a[0] <= ord(c) <= a[1])
        else:
            tests.append(lambda c, rx=re.compile(CATEGORY[str(a)]): bool(rx.match(c)))
    return set_of(lambda c: any(t(c) for t in tests) != neg)


def comp(seq, code):
    seq, i = list(seq), 0
    while i < len(seq):
        op, av = seq[i]
        op = str(op)
        i += 1
        if op == 'LITERAL':
            run = [av]
            while i < len(seq) and str(seq[i][0]) == 'LITERAL':
                run.append(seq[i][1])
                i += 1
            run = [BYTE.get(chr(c)) for c in run]
            if None in run:
                code.append(FAIL)  # a character no screen byte gives
            elif len(run) == 1:
                code += [CHAR, run[0]]
            else:
                k = pool.find(bytes(run))
                if k < 0:
                    k = len(pool)
                    pool.extend(run)
                code += [STR, k, len(run)]
        elif op == 'NOT_LITERAL':
            code += [SET, set_of(lambda c: ord(c) != av)]
        elif op == 'ANY':
            code.append(ANY)
        elif op == 'IN':
            code += [SET, in_set(av)]
        elif op == 'AT':
            code.append(AT[str(av)])
        elif op == 'SUBPATTERN':
            group, add, drop, p = av
            assert not add and not drop
            if group is not None:
                code += [SAVE, 2 * group]
            comp(p, code)
            if group is not None:
                code += [SAVE, 2 * group + 1]
        elif op == 'BRANCH':
            jumps = []
            for k, alt in enumerate(av[1]):
                if k < len(av[1]) - 1:
                    at = len(code)
                    code += [SPLIT, at + 3, 0]
                    comp(alt, code)
                    code += [JMP, 0]
                    jumps.append(len(code) - 1)
                    code[at + 2] = len(code)
                else:
                    comp(alt, code)
            for j in jumps:
                code[j] = len(code)
        elif op in ('MAX_REPEAT', 'MIN_REPEAT'):
            lo, hi, body = av
            first, second = (1, 2) if op == 'MAX_REPEAT' else (2, 1)  # which SPLIT arm enters the body
            for _ in range(lo):
                comp(body, code)
            if hi == sp.MAXREPEAT:
                assert body.getwidth()[0] > 0, 'unbounded repeat of something that can be empty'
                at = len(code)
                code += [SPLIT, 0, 0]
                code[at + first] = len(code)
                comp(body, code)
                code += [JMP, at]
                code[at + second] = len(code)
            else:
                splits = []
                for _ in range(hi - lo):
                    at = len(code)
                    splits.append(at)
                    code += [SPLIT, 0, 0]
                    code[at + first] = len(code)
                    comp(body, code)
                for at in splits:
                    code[at + second] = len(code)
        elif op in ('ASSERT', 'ASSERT_NOT'):
            assert av[0] == 1, 'lookbehind'
            at = len(code)
            code += [LOOK, int(op == 'ASSERT_NOT'), 0]
            comp(av[1], code)
            code.append(MATCH)
            code[at + 2] = len(code)
        else:
            raise ValueError('pattern construct %s' % op)


def first_set(seq):
    """(the characters a match of seq can start with, whether seq can match nothing)"""
    acc = set()
    for op, av in seq:
        op = str(op)
        if op == 'LITERAL':
            s, empty = {chr(av)}, False
        elif op == 'NOT_LITERAL':
            s, empty = {c for c in CH if ord(c) != av}, False
        elif op == 'ANY':
            s, empty = {c for c in CH if c != '\n'}, False
        elif op == 'IN':
            k = in_set(av)
            s, empty = {CH[b] for b in range(256) if sets[k][b >> 3] >> (b & 7) & 1}, False
        elif op == 'SUBPATTERN':
            s, empty = first_set(av[3])
        elif op == 'BRANCH':
            parts = [first_set(x) for x in av[1]]
            s, empty = set().union(*(x[0] for x in parts)), any(x[1] for x in parts)
        elif op in ('MAX_REPEAT', 'MIN_REPEAT'):
            s, empty = first_set(av[2])
            empty = empty or av[0] == 0
        else:
            s, empty = set(), True
        acc |= s
        if not empty:
            return acc, False
    return acc, True


def needed(seq):
    """the longest text every match of seq contains (plain characters that must follow one another), '' without one"""
    runs, cur = [], []

    def cut():
        if cur:
            runs.append(''.join(cur))
            cur.clear()

    def go(seq):
        for op, av in seq:
            op = str(op)
            if op == 'LITERAL' and 32 <= av < 127:
                cur.append(chr(av))
            elif op == 'SUBPATTERN' and not av[1] and not av[2]:
                go(av[3])
            elif op in ('MAX_REPEAT', 'MIN_REPEAT') and av[0] >= 1:
                cut()
                go(av[2])
                cut()
            else:
                cut()
    go(seq)
    cut()
    best = max(runs, key=len, default='')
    return best if len(best) >= 3 else ''


def program(rx):
    assert rx.flags == re.UNICODE, rx.flags
    assert rx.groups < 16
    code = [SAVE, 0]
    tree = sp.parse(rx.pattern, rx.flags)
    comp(tree, code)
    code += [SAVE, 1, MATCH]
    chars, empty = first_set(tree)
    first = -2 if code[2] == BOL else -1 if empty else set_of(lambda c: c in chars)
    return code, (first, needed(tree))


def walk(name, v, out, seen):
    if isinstance(v, re.Pattern):
        if id(v) not in seen:
            seen.add(id(v))
            out.append((name, v))
    elif isinstance(v, (list, tuple)):
        for i, x in enumerate(v):
            walk('%s_%d' % (name, i), x, out, seen)
    elif isinstance(v, dict):
        for i, x in enumerate(v.values()):
            walk('%s_%d' % (name, i), x, out, seen)


def patterns():
    out, seen = [], set()
    cops.rules()
    props.catalog_rules()
    for m in MODULES:
        mod = m.__name__.split('.')[-1]
        for k, v in vars(m).items():
            if not k.startswith('__') and not isinstance(v, type(re)):
                walk('%s_%s' % (mod, k.lstrip('_')), v, out, seen)
    return out


def rules_tab(pats):
    """state.HANDLERS as C: the rules of each first word in order, then the ones any message is tried against"""
    from tracker import state
    name = {id(rx): n for n, rx in pats}
    rules, firsts = [], []
    for first, lst in list(state.HANDLERS.items()) + [(None, state.HANDLERS_ANY)]:
        firsts.append((first, len(rules), len(rules) + len(lst)))
        rules += ['{&RX_%s, %s}' % (name[id(rx)], fn.__name__) for rx, fn in lst]
    out = ['/* generated by gen_rx.py */', 'static const Rule RULES[] = {%s};' % ', '.join(rules),
           'static const struct { const char *first; int lo, hi; } RULE_FIRST[] = {%s};' % ', '.join(
               '{%s, %d, %d}' % ('"%s"' % f if f else 'NULL', lo, hi) for f, lo, hi in firsts)]
    open(os.path.join(HERE, 'rules_tab.h'), 'w').write('\n'.join(out) + '\n')


SLOTS = ('weapon', 'swapweapon', 'quiver', 'worn', 'left_ring', 'right_ring', 'ball', 'amulet', 'blindfold', 'armor',
         'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt')  # track.h
COPS_GROUPS = ('item', 'obj', 'what', 'your_obj', 'rest', 'xname', 'mult', 'color', 'color2', 'dur', 'verb')


def cstr(v):
    return 'NULL' if v is None else '"%s"' % v.replace('\\', '\\\\').replace('"', '\\"')


def cops_tab(pats):
    """the catalogue entries cops.py executes: pattern, effect fields and the indices of the groups the ops read"""
    name = {id(rx): n for n, rx in pats}
    rules = cops.rules()
    ops = sorted({e['effect']['op'] for _, e in rules})
    targets = sorted({e['effect']['target'] for _, e in rules if e['effect'].get('target')})
    out = ['/* generated by gen_rx.py */', 'enum { %s };' % ', '.join('OP_' + o for o in ops),
           'enum { TG_none, %s };' % ', '.join('TG_' + t for t in targets),
           'enum { %s, CG_N };' % ', '.join('CG_' + g for g in COPS_GROUPS), 'static const CRule CRULES[] = {']
    for rx, e in rules:
        ef = e['effect']
        sl = cops.SLOT.get(ef.get('slot'))
        mask = sum(1 << SLOTS.index(x) for x in sl) if sl else 0
        otyps = (ef.get('otyps') or []) + [None]
        assert len(otyps) <= 3 and not set(ef) - {'op', 'slot', 'target', 'otyps', 'buc', 'by', 'scope', 'gold', 'otyp',
                                                  'delta', 'value', 'learn'}, ef
        out.append('    {&RX_%s, %s, OP_%s, 0x%x, %d, %d, TG_%s, %d, %s, {%s}, %d, %d, %s, {%s}},' % (
            name[id(rx)], cstr(e['id']), ef['op'], mask, ef.get('slot') == 'weapon', ef.get('slot') == 'rings_noncursed',
            ef.get('target') or 'none', bool(ef.get('by')), cstr(ef.get('otyp')), ', '.join(map(cstr, otyps)),
            'delta' in ef, ef.get('delta') or 0, cstr(ef.get('buc')),
            ', '.join(str(rx.groupindex.get(g, 0)) for g in COPS_GROUPS)))
    out.append('};')
    open(os.path.join(HERE, 'cops_tab.h'), 'w').write('\n'.join(out) + '\n')


def ident_tab(pats):
    name = {id(rx): n for n, rx in pats}
    out = ['/* generated by gen_rx.py */', 'static const IRule IRULES[] = {']
    for verbs, rx, nm, slot in ident.RULES:
        (verb,) = verbs
        out.append('    {%s, &RX_%s, %s},' % (cstr(verb), name[id(rx)], cstr(nm)))
    out.append('};')
    open(os.path.join(HERE, 'ident_tab.h'), 'w').write('\n'.join(out) + '\n')


CONDS = ('Stone', 'Slime', 'Strngl', 'FoodPois', 'TermIll', 'Blind', 'Deaf', 'Stun', 'Conf', 'Hallu', 'Lev', 'Fly',
         'Ride')  # frames.c COND_NAMES


def props_tab(pats):
    """the tables of props.py: message rules, level intrinsics, enlightenment lines, polymorph forms"""
    from tracker import doname
    name = {id(rx): n for n, rx in pats}
    rules = props.catalog_rules()
    ops = sorted({e['effect']['op'] for _, e in rules})
    out = ['/* generated by gen_rx.py */', 'enum { %s };' % ', '.join('PO_' + o for o in ops)]
    rows = []
    for i, (rx, e) in enumerate(rules):
        ef, lst = e['effect'], None
        op = ef['op']
        if op == 'intrinsic_map':
            lst = [x for k, v in ef['map'].items() for x in (k, v.lower())]
        elif op == 'intrinsics':
            lst = [x.lower() for x in ef['props']]
        if lst:
            out.append('static const char *const PL_%d[] = {%s, NULL};' % (i, ', '.join(map(cstr, lst))))
        value = bool(ef.get('value')) if op in ('status', 'lycanthropy') else bool(ef.get('value', True))
        prop = ef.get('prop')
        rows.append('    {&RX_%s, %s, PO_%s, %d, %s, %d, %s, %s},' % (
            name[id(rx)], cstr(e['id']), op, e['scope'] == 'prompt', cstr(prop.lower() if prop else None), value,
            cstr(ef.get('status')), 'PL_%d' % i if lst else 'NULL'))
    out += ['static const PRule PRULES[] = {'] + rows + ['};', 'static const PExtra PEXTRA[] = {']
    for rx, eff in props.EXTRA_RULES:
        out.append('    {&RX_%s, {%s}},' % (name[id(rx)], ', '.join('{%s, %d}' % (cstr(p), v) for p, v in eff)))
    out += ['};', 'static const PLevel PLEVELS[] = {']
    m = props.meta()
    for v34, key in ((0, 'level_intrinsics_3.6.6'), (1, 'level_intrinsics_3.4.3')):
        for who, lst in m.get(key, {}).items():
            out += ['    {%d, %s, %s, %d},' % (v34, cstr(who), cstr(e['prop'].lower()), e['level']) for e in lst]
    out += ['};', 'static const char *const PROLE_OUT[][2] = {%s};' % ', '.join(
        '{%s, %s}' % (cstr(r), cstr(p)) for r, ps in props.ROLE_OUTSIDE.items() for p in ps)]
    out.append('static const char *const COND_PROP[] = {%s};' % ', '.join(cstr(props.COND_PROP.get(c)) for c in CONDS))
    out.append('static const char *const STATUS_PROPS[] = {%s, NULL};' % ', '.join(map(cstr, sorted(props.STATUS_PROPS))))
    out.append('static const char *const STATUS_PHRASES[][2] = {%s};' % ', '.join(
        '{%s, %s}' % (cstr(k), cstr(v)) for k, v in props.STATUS_PHRASES.items()))
    enl, epats = props.enl_map()

    def phrase(p):
        if p == 'VERY_FAST':
            return 'fast'
        if p.startswith(('MC', 'LUCK', 'CROWNED', 'UMCONF', 'UDAMINC', 'UHITINC', 'INVIS(')):
            return None
        return 'protection' if p.startswith('PROTECTION(') else p.lower()
    out.append('static const char *const ENL_PHRASE[][2] = {%s};' % ', '.join(
        '{%s, %s}' % (cstr(k), cstr(phrase(v))) for k, v in enl.items()))
    out.append('static const EnlPat ENL_PAT[] = {')
    for rx, kind, arg in epats:
        res = arg.lower() if kind == 'prop' and not arg.startswith(('LUCK', 'PROTECTION(', 'INVIS(')) else None
        out.append('    {&RX_%s, %d, %s, %d},' % (name[id(rx)], kind == 'phrase', cstr(res),
                                                 rx.groupindex['p'] if kind == 'phrase' else 0))
    out.append('};')
    forms = doname.objdata()['forms']
    for i, (k, v) in enumerate(forms.items()):
        if v:
            out.append('static const char *const PF_%d[] = {%s, NULL};' % (i, ', '.join(map(cstr, v))))
    out.append('static const PForm PFORMS[] = {%s};' % ', '.join(
        '{%s, %s}' % (cstr(k), 'PF_%d' % i if v else 'NULL') for i, (k, v) in enumerate(forms.items())))
    open(os.path.join(HERE, 'props_tab.h'), 'w').write('\n'.join(out) + '\n')


def luck_tab(pats):
    """the message kinds of luck.py and piety.py"""
    name = {id(rx): n for n, rx in pats}
    out = ['/* generated by gen_rx.py */', 'static const LKind LUCK_P[] = {']
    out += ['    {%s, &RX_%s, %d, %s},' % (cstr(k), name[id(rx)], k in luck._OUTCOME, cstr(luck._ACCEPT.get(k))) for k, rx in luck._P]
    out += ['};', 'static const LKind PIETY_P[] = {']
    out += ['    {%s, &RX_%s, 0, NULL},' % (cstr(k), name[id(rx)]) for k, rx in piety._P]
    out.append('};')
    open(os.path.join(HERE, 'luck_tab.h'), 'w').write('\n'.join(out) + '\n')


def track_tab():
    """the hero tables of state.py: role and race words, rank titles, starting kits"""
    import json
    pair = lambda d: ', '.join('{%s, %s}' % (cstr(k), cstr(v)) for k, v in d.items())
    out = ['/* generated by gen_rx.py */', 'static const char *const ROLE_NAMES[][2] = {%s};' % pair(state.ROLE_NAMES),
           'static const char *const RACE_ADJ[][2] = {%s};' % pair(state.RACE_ADJ)]
    ranks = json.load(open(os.path.join(HERE, '..', 'tracker', 'ranks.json')))
    out.append('static const char *const RANKS[][2] = {%s};' % pair({k: v[0][0] for k, v in ranks.items()}))
    out.append('static const Kit KITS[] = {')
    for role, k in props.kits().items():
        for race, tm in k.items():
            out += ['    {%s, %s, %d, %d, %s, %d, %d, %d},' % (
                cstr(role), cstr(race), ord(e['l']), ord(e['c']) if e.get('c') else 0, cstr(e.get('text')), bool(e.get('opt')),
                e.get('text_share', 1) < 1, bool(e.get('quan_var'))) for e in tm]
    out.append('};')
    open(os.path.join(HERE, 'track_tab.h'), 'w').write('\n'.join(out) + '\n')


def main():
    pats = patterns()
    progs, body, head = {}, [], []
    for name, rx in pats:
        if rx.pattern not in progs:
            code, first = program(rx)
            progs[rx.pattern] = (len(progs), first)
            body.append('static const int32_t RXP_%d[] = {%s};' % (len(progs) - 1, ','.join(map(str, code))))
    for name, rx in pats:
        k, (first, lit) = progs[rx.pattern]
        body.append('const Rx RX_%s = {RXP_%d, %d, %d, "%s", %s, %d};' % (name, k, rx.groups, first, name, cstr(lit), len(lit)))
        head.append('extern const Rx RX_%s;' % name)
        if rx.groupindex:
            head.append('enum { %s };' % ', '.join('RX_%s__%s = %d' % (name, g, i) for g, i in rx.groupindex.items()))
    body.append('static const Rx *const RX_ALL[] = {%s};' % ', '.join('&RX_' + n for n, _ in pats))
    top = ['static const uint8_t RX_SETS[][32] = {%s};' % ','.join('{%s}' % ','.join(map(str, s)) for s in sets),
           'static const uint8_t RX_POOL[] = {%s};' % ','.join(map(str, pool))]
    note = '/* generated by gen_rx.py */\n'
    open(os.path.join(HERE, 'rx_tab.inc'), 'w').write(note + '\n'.join(top + body) + '\n')
    open(os.path.join(HERE, 'rx_tab.h'), 'w').write(note + '\n'.join(head) + '\n')
    rules_tab(pats)
    cops_tab(pats)
    ident_tab(pats)
    props_tab(pats)
    luck_tab(pats)
    track_tab()
    print('%d patterns, %d programs, %d sets, %d pool bytes' % (len(pats), len(progs), len(sets), len(pool)))


if __name__ == '__main__':
    main()
