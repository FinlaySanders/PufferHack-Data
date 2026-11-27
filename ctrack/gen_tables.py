# tables.inc for frames.c: character classes of a screen byte as Python sees its text (CP437 high bytes), and the
# message joins of tracker/joins.json as literal / any / integer segments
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
