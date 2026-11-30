#!/usr/bin/env python3
# Extract message format strings (pline family + prompts) from NetHack C sources.
import json, os, re, sys

CALLS = {
    'pline': '', 'Norep': '', 'You': 'You ', 'Your': 'Your ', 'You_feel': 'You feel ',
    'You_cant': "You can't ", 'pline_The': 'The ', 'There': 'There ', 'You_hear': 'You hear ',
    'You_see': 'You see ', 'verbalize': '"', 'custompline': '', 'raw_printf': '',
    'yn_function': '', 'ynq': '', 'yn': '', 'getlin': '', 'Sprintf': '', 'Strcpy': '',
    'Strcat': '', 'livelog_printf': '', 'putstr': '', 'impossible': '', 'urgent_pline': '',
    'You_buf': '', 'menu_add': '', 'add_menu': '', 'enl_msg': '', 'you_are': '', 'you_have': '',
    'you_can': '', 'you_have_been': '', 'you_have_never': '', 'you_have_X': '',
}
STR = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
IDENT = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*\(')
FUNCDEF = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)\s*\(')

def strip_comments(src):
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(''.join('\n' if ch == '\n' else ' ' for ch in src[i:j]))
            i = j
        elif src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif c == '"' or c == "'":
            q = c
            j = i + 1
            while j < n and src[j] != q:
                j += 2 if src[j] == '\\' else 1
            out.append(src[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)

def args_span(src, start):
    depth, i, n = 0, start, len(src)
    args, cur = [], start + 1
    while i < n:
        c = src[i]
        if c == '"' or c == "'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            i = j + 1
            continue
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if depth == 0:
                args.append(src[cur:i])
                return args, i
        elif c == ',' and depth == 1:
            args.append(src[cur:i])
            cur = i + 1
        i += 1
    return args, n

def unescape(s):
    return s.replace('\\"', '"').replace("\\'", "'").replace('\\n', '\n').replace('\\\\', '\\')

def literal_groups(arg):
    # adjacent literals concatenate; separate groups are alternatives (ternaries)
    groups, cur, last = [], [], None
    for m in STR.finditer(arg):
        if last is not None and arg[last:m.start()].strip() == '':
            cur.append(m.group(1))
        else:
            if cur:
                groups.append(''.join(cur))
            cur = [m.group(1)]
        last = m.end()
    if cur:
        groups.append(''.join(cur))
    return [unescape(g) for g in groups]

def scan_file(path, rel):
    raw = open(path, encoding='latin-1').read()
    src = strip_comments(raw)
    line_of = []
    ln = 1
    starts = [0]
    for i, ch in enumerate(src):
        if ch == '\n':
            starts.append(i + 1)
    import bisect
    funcs = []
    for i, l in enumerate(src.split('\n')):
        m = FUNCDEF.match(l)
        if m and m.group(1) not in ('if', 'while', 'for', 'switch', 'return', 'sizeof'):
            funcs.append((i + 1, m.group(1)))
    fl = [f[0] for f in funcs]
    recs = []
    bufs = {}  # (function, buffer) -> the formats the last Sprintf/Strcpy into that buffer wrote
    for m in IDENT.finditer(src):
        name = m.group(1)
        if name not in CALLS and name != 'safe_qbuf':
            continue
        lp = m.end() - 1
        args, end = args_span(src, lp)
        if not args:
            continue
        line = bisect.bisect_right(starts, m.start())
        k = bisect.bisect_right(fl, line) - 1
        func = funcs[k][1] if k >= 0 else ''
        if name == 'safe_qbuf':
            # objnam.c safe_qbuf(qbuf, prefix, suffix, obj, ...): the question is prefix + the object's name + suffix,
            # each piece a literal, nothing, or a buffer written earlier in the function
            if len(args) < 4:
                continue
            def piece(a):
                a = a.strip()
                if STR.search(a):
                    return literal_groups(a)
                if a in ('0', 'NULL', '(char *) 0', '(const char *) 0'):
                    return ['']
                return bufs.get((func, a), [''])
            for p in piece(args[1]):
                for q in piece(args[2]):
                    recs.append({'file': rel, 'line': line, 'func': func, 'call': name, 'prefix': '', 'fmt': p + '%s' + q,
                                 'nargs': 1, 'arg0': (args[1].strip() + ' + ' + args[2].strip())[:200]})
            continue
        # which arg is the format
        ai = 0
        if name in ('custompline', 'Sprintf', 'Strcpy', 'Strcat', 'putstr', 'enl_msg'):
            ai = 1 if name != 'putstr' else 2
        if name == 'add_menu':
            ai = 6
        if name in ('you_are', 'you_have', 'you_can', 'you_have_been', 'you_have_never', 'you_have_X'):
            ai = 0
        if ai >= len(args):
            continue
        groups = literal_groups(args[ai])
        if name in ('Sprintf', 'Strcpy') and groups:
            bufs[(func, args[0].strip())] = groups
        if name == 'enl_msg':
            groups = literal_groups(','.join(args[:4]))
        alltxt = literal_groups(','.join(args))
        for g in groups:
            recs.append({'file': rel, 'line': line, 'func': func, 'call': name,
                         'prefix': CALLS[name], 'fmt': g,
                         'nargs': len(args) - ai - 1, 'arg0': args[ai].strip()[:200]})
        if not groups:
            recs.append({'file': rel, 'line': line, 'func': func, 'call': name,
                         'prefix': CALLS[name], 'fmt': None, 'nargs': len(args) - ai - 1,
                         'arg0': args[ai].strip()[:200]})
    # every string literal too (tables, msg arrays), for lookup of table-driven messages
    lits = []
    for m in STR.finditer(src):
        line = bisect.bisect_right(starts, m.start())
        k = bisect.bisect_right(fl, line) - 1
        lits.append({'file': rel, 'line': line, 'func': funcs[k][1] if k >= 0 else '',
                     'lit': unescape(m.group(1))})
    return recs, lits

def main():
    root, out = sys.argv[1], sys.argv[2]
    recs, lits = [], []
    for sub in ('src',):
        d = os.path.join(root, sub)
        for f in sorted(os.listdir(d)):
            if f.endswith('.c'):
                r, l = scan_file(os.path.join(d, f), f'{sub}/{f}')
                recs += r
                lits += l
    json.dump({'calls': recs, 'literals': lits}, open(out, 'w'))
    print(out, len(recs), 'calls', len(lits), 'literals')

if __name__ == '__main__':
    main()
