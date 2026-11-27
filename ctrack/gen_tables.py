# chars.inc (character classes of a screen byte as Python sees its text, CP437 high bytes) and tables.inc for frames.c:
# the message joins of tracker/joins.json as literal / any / integer segments
import json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from tracker.ttyrec import _CP437

HERE = os.path.dirname(os.path.abspath(__file__))
ch = [chr(b) if b < 128 else _CP437[b - 128] for b in range(256)]
out = []
out.append('static const uint8_t IS_SPACE[256] = {%s};' % ','.join('1' if c.isspace() else '0' for c in ch))
out.append('static const uint8_t IS_WORD[256] = {%s};' % ','.join('1' if c.isalnum() or c == '_' else '0' for c in ch))
out.append('static const char *const U8[256] = {%s};' % ','.join(
    '"%s"' % ''.join('\\x%02x' % x for x in c.encode()) if b >= 128 else '0' for b, c in enumerate(ch)))

out.append('static const uint8_t IS_ALPHA[256] = {%s};' % ','.join('1' if c.isalpha() else '0' for c in ch))
open(os.path.join(HERE, 'chars.inc'), 'w').write('\n'.join(out) + '\n')
out = []


def cstr(s):
    return '"%s"' % ''.join('\\x%02x' % x for x in s.encode('latin-1'))


def segs(rx):
    o, lit, i = [], [], 0

    def flush():
        if lit:
            o.append(('L', ''.join(lit)))
            lit.clear()
    while i < len(rx):
        if rx.startswith('.*?', i):
            flush(); o.append(('A', '')); i += 3
        elif rx.startswith('.*', i):
            flush(); o.append(('A', '')); i += 2
        elif rx.startswith('-?\\d+', i):
            flush(); o.append(('I', '')); i += 5
        elif rx[i] == '\\' and not rx[i + 1].isalnum():
            lit.append(rx[i + 1]); i += 2
        else:
            assert rx[i] not in '.*+?()[]{}|^$\\', (rx, i)
            lit.append(rx[i]); i += 1
    flush()
    return o


js = json.load(open(os.path.join(HERE, '..', 'tracker', 'joins.json')))
cont = [(e['punct'], e['cont']) for e in js if 'cont' in e]
ents = [e for e in js if 'cont' not in e and not (e.get('lit_first', 0) < 4 or e.get('lit', 0) < 10)]
pool = []


def emit(rx):
    s = segs(rx)
    k = len(pool)
    pool.extend(s)
    return k, len(s)


rows = []
for e in ents:
    a, an = emit(e['first'])
    b, bn = emit(e['rx'])
    rows.append('{%d,%d,%d,%d,%d}' % (a, an, b, bn, e['n']))
out.append('typedef struct { char k; const char *s; int n; } JSeg;')
out.append('static const JSeg JSEG[] = {%s};' % ','.join("{'%s',%s,%d}" % (k, cstr(s), len(s)) for k, s in pool))
out.append('typedef struct { int f, fn, r, rn, n; } JEnt;')
out.append('static const JEnt JENT[] = {%s};' % ','.join(rows))
out.append('#define NJENT %d' % len(rows))
out.append('static const char *const CONT[][2] = {%s};' % ','.join('{%s,%s}' % (cstr(p), cstr(f)) for p, f in cont))
out.append('#define NCONT %d' % len(cont))
open(os.path.join(HERE, 'tables.inc'), 'w').write('\n'.join(out) + '\n')
print(len(rows), 'joins', len(pool), 'segments', len(cont), 'continuations')

# objects.inc for doname.c: tracker/objdata.json and the lookup dictionaries doname.objdata() builds from it
from tracker import doname as D
o = D.objdata()
q = lambda s: 'NULL' if s is None else cstr(s)
iv = lambda v: 'NONE' if v is None else str(int(v))
idx = {id(x): i for i, x in enumerate(o['objects'])}
aidx = {id(a): i for i, a in enumerate(o['artifacts'])}
out = ['static const Obj OBJ[] = {']
for x in o['objects']:
    out.append('{%s},' % ','.join([iv(x['otyp']), q(x['name']), q(x['desc']), q(D.full_name(x)), q(D.desc_name(x) if x['desc'] else None),
                                   "'%s'" % x['cls'].replace('\\', '\\\\').replace("'", "\\'"), q(x['prop']), q(x['armcat'])]
                                  + [iv(x.get(k)) for k in ('known', 'magic', 'charged', 'uses_known', 'merge', 'unique', 'skill',
                                                            'ac', 'cost', 'wt', 'mat', 'nle_otyp', 'shuffle')]))
out.append('};')
strs = lambda l: '(const char *const[]){%s}' % ','.join([cstr(s) for s in l] + ['NULL'])
out.append('static const Art ART[] = {')
for a in o['artifacts']:
    out.append('{%s,%s,%s,%s,%s,%s,%s,%s,%d},' % (q(a['name']), q(a['base']), q(a['align']), q(a['role']), q(a['race']), q(a['invoke']),
                                                 strs(a['wielded']), strs(a['carried']), a['luck']))
out.append('};')
bk = lambda kv: kv[0].encode('latin-1')
out.append('static const NameIx BY_NAME[] = {%s};' % ','.join('{%s,%d}' % (cstr(k), idx[id(x)]) for k, x in sorted(o['by_name'].items(), key=bk)))
out.append('static const NameIx ARTI[] = {%s};' % ','.join('{%s,%d}' % (cstr(k), aidx[id(a)]) for k, a in sorted(o['arti'].items(), key=bk)))
pool, rows = [], []
for k, l in sorted(o['by_desc'].items(), key=bk):
    rows.append('{%s,%d,%d}' % (cstr(k), len(pool), len(l)))
    pool += [idx[id(x)] for x in l]
out.append('static const int16_t DESC_POOL[] = {%s};' % ','.join(map(str, pool)))
out.append('static const DescIx BY_DESC[] = {%s};' % ','.join(rows))
out.append('static const char *const ALL_NAMES[] = {%s};' % ','.join(cstr(n) for n in sorted(D._all_names(), key=lambda n: n.encode('latin-1'))))
open(os.path.join(HERE, 'objects.inc'), 'w').write('\n'.join(out) + '\n')
print(len(o['objects']), 'objects', len(o['by_name']), 'names', len(o['by_desc']), 'appearances', len(o['arti']), 'artifact names')
