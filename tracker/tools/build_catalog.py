#!/usr/bin/env python3
# Build tracker/catalog.json from tracker/catalog/*.py: regexes, verified source
# locations (3.6.6) and per-version presence (3.6.6, 3.6.7: the versions NLE plays).
import difflib, importlib, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
VERS = ['3.6.6', '3.6.7']
SPECS = ['inventory', 'identify', 'stats', 'intrinsics', 'sync']
SPEC = re.compile(r'%(?:%|[-+ #0]*\d*(?:\.\d+)?(?:l|ll|h)?[sdiucxf])')
WRAP = ['You ', 'Your ', 'You feel ', "You can't ", 'The ', 'There ', 'You hear ', 'You see ']


def load(v):
    d = json.load(open(os.path.join(ROOT, 'tracker', 'raw', f'msgs_{v}.json')))
    full, byfile = {}, {}
    for r in d['calls']:
        if r['fmt'] is None:
            continue
        t = r['prefix'] + r['fmt'] + ('"' if r['call'] == 'verbalize' else '')
        full.setdefault(t, []).append(r)
        full.setdefault('\0' + r['fmt'], []).append(r)
    lits = {}
    for r in d['literals']:
        lits.setdefault(r['lit'], []).append(r)
    return full, lits, d


def chunks(fmt):
    return [c for c in SPEC.split(fmt) if c.strip()]


def auto_regex(fmt, names, types):
    out, i, k = ['^'], 0, 0
    for m in SPEC.finditer(fmt):
        out.append(re.escape(fmt[i:m.start()]))
        sp = m.group(0)
        if sp == '%%':
            out.append('%')
        else:
            name = names[k] if k < len(names) else f'f{k}'
            k += 1
            t = types.get(name, '')
            if sp[-1] in 'diu' or t == 'int':
                out.append(f'(?P<{name}>-?\\d+)')
            elif sp[-1] == 'c':
                out.append(f'(?P<{name}>.)')
            else:
                out.append(f'(?P<{name}>.*?)')
        i = m.end()
    out.append(re.escape(fmt[i:]) + '$')
    return ''.join(out)


def sample(fmt):
    def rep(m):
        sp = m.group(0)
        return '%' if sp == '%%' else ('7' if sp[-1] in 'diu' else ('x' if sp[-1] == 'c' else 'foo bar'))
    return SPEC.sub(rep, fmt)


def locate(e, idx, strict_only=False):
    full, lits, d = idx
    hits = []
    f = e['fmt']
    if f in full:
        hits = full[f]
    else:
        for w in WRAP:
            if f.startswith(w) and '\0' + f[len(w):] in full:
                hits = [r for r in full['\0' + f[len(w):]] if r['prefix'] in ('', w)]
                if hits:
                    break
        if not hits and '\0' + f in full:
            hits = full['\0' + f]
    how = 'exact' if hits else ''
    if not hits:
        for cand in [f] + [f[len(w):] for w in WRAP if f.startswith(w)]:
            if cand in lits:
                hits = [dict(r, call='literal') for r in lits[cand]]
                how = 'literal'
                break
    if not hits and not strict_only:
        cs = sorted(chunks(f), key=len, reverse=True)
        if cs and len(cs[0]) >= 6:
            key = cs[0].strip()
            for t, rs in full.items():
                if key in t:
                    hits += rs
            if not hits:
                for t, rs in lits.items():
                    if key in t:
                        hits += [dict(r, call='literal') for r in rs]
            how = 'chunk' if hits else ''
    return hits, how


def main():
    idx = {v: load(v) for v in VERS}
    entries = []
    for m in SPECS:
        mod = importlib.import_module(f'tracker.catalog.{m}')
        for e in mod.ENTRIES:
            e = dict(e)
            e['spec'] = m
            entries.append(e)
    seen, problems, out = set(), [], []
    for e in entries:
        if e['id'] in seen:
            problems.append(f"dup id {e['id']}")
        seen.add(e['id'])
        fields = e['fields']
        if isinstance(fields, dict):
            names, types = list(fields), fields
        else:
            names, types = list(fields), {}
        rx = e['regex'] or auto_regex(e['fmt'], names, types)
        try:
            crx = re.compile(rx)
        except re.error as ex:
            problems.append(f"{e['id']}: bad regex {ex}")
            continue
        if not e['regex'] and not crx.match(sample(e['fmt'])):
            problems.append(f"{e['id']}: auto regex fails own sample")
        # a source given as VERSION:file:line is a message only that version prints; it is located in that version's tree
        vonly = sorted({x.split(':')[0] for x in e['src'] if re.match(r'^\d\.\d\.\d:', x)})
        home = vonly[0] if vonly else '3.6.6'
        hits, how = locate(e, idx[home])
        src = sorted({f"{h['file']}:{h['line']}" for h in hits})
        funcs = sorted({h['func'] for h in hits})
        hinted = []
        for s in e['src']:
            s = s.split(':', 1)[1] if vonly and re.match(r'^\d\.\d\.\d:', s) else s
            hinted.append(s if s.startswith('src/') else 'src/' + s)
        if hits and hinted:
            hf = {h.split(':')[0].replace('src/', '') for h in hinted}
            if not any(h['file'].replace('src/', '') in hf for h in hits):
                hits, how = [], 'hint'
                src, funcs = [], []
            else:
                hits = [h for h in hits if h['file'].replace('src/', '') in hf]
                hl = {x.replace('src/', '') for x in hinted}
                exact_lines = [h for h in hits if f"{h['file'].replace('src/', '')}:{h['line']}" in hl]
                if exact_lines:
                    hits = exact_lines
                src = sorted({f"{h['file']}:{h['line']}" for h in hits})
                funcs = sorted({h['func'] for h in hits})
        if not hits and not hinted:
            problems.append(f"{e['id']}: not located: {e['fmt']!r}")
        elif not hits:
            how = 'hint'
        if how == 'chunk' and len(src) > 6 and not hinted:
            problems.append(f"{e['id']}: chunk match ambiguous ({len(src)} sites)")
        pres, alt = {}, {}
        files = {h['file'] for h in hits}
        for v in VERS:
            h, hw = locate(e, idx[v], strict_only=(how in ('exact', 'literal')))
            pres[v] = bool(h) if how in ('exact', 'literal', 'chunk') else None
            if pres[v] is False and files:
                best, br = None, 0.0
                for t, rs in idx[v][0].items():
                    if t.startswith('\0'):
                        continue
                    if not any(r['file'] in files for r in rs):
                        continue
                    ratio = difflib.SequenceMatcher(None, e['fmt'], t).ratio()
                    if ratio > br:
                        best, br = (t, rs[0]), ratio
                if best and br >= 0.72:
                    alt[v] = {'fmt': best[0], 'src': f"{best[1]['file']}:{best[1]['line']}", 'sim': round(br, 2)}
        if vonly:
            pres = {v: (v in vonly) for v in VERS}
            src, hinted = [f'{home}:{x}' for x in src], [f'{home}:{x}' for x in hinted]
        rec = {
            'id': e['id'], 'cat': e['cat'], 'event': e['event'], 'scope': e.get('scope', 'message'), 'regex': rx,
            'fields': fields if isinstance(fields, dict) else {n: types.get(n, 'str') for n in names},
            'fmt': e['fmt'], 'src': (src[:8] if how in ('exact', 'literal') or not hinted else hinted),
            'src_func': funcs[:6], 'located': how, 'det': e['det'], 'silent': e['silent'],
            'effect': e['effect'], 'note': e['note'], 'versions': pres,
        }
        if e['alts']:
            rec['alts'] = e['alts']
        if alt:
            rec['version_variants'] = alt
        if e['versions_note']:
            rec['versions_note'] = e['versions_note']
        out.append(rec)
    # regex-level presence: does the entry regex match any message text of that version?
    texts = {}
    for v in VERS:
        full, lits, d = idx[v]
        ts = set()
        for t in full:
            if not t.startswith('\0'):
                ts.add(sample(t))
        for t in lits:
            if len(t) > 6 and t[-1:] in '.!?:"':
                ts.add(t)
        texts[v] = list(ts)
    for r in out:
        crx = re.compile(r['regex'])
        cs = sorted(chunks(r['fmt']), key=len, reverse=True)
        key = cs[0].strip() if cs and len(cs[0].strip()) >= 5 else None
        rp = {}
        for v in VERS:
            cand = [t for t in texts[v] if key in t] if key else texts[v]
            rp[v] = any(crx.match(t) for t in cand)
        r['versions_regex'] = rp if any(rp.values()) else None
    allfmt = {r['fmt'] for r in out}
    for r in out:
        vv = r.get('version_variants')
        if vv:
            for v in list(vv):
                if vv[v]['fmt'] in allfmt and vv[v]['fmt'] != r['fmt']:
                    del vv[v]
            if not vv:
                del r['version_variants']
    meta = json.load(open(os.path.join(ROOT, 'tracker', 'catalog_meta.json'))) \
        if os.path.exists(os.path.join(ROOT, 'tracker', 'catalog_meta.json')) else {}
    cat = dict(meta)
    cat['entries'] = out
    json.dump(cat, open(os.path.join(ROOT, 'tracker', 'catalog.json'), 'w'), indent=1)
    for p in problems:
        print('PROBLEM', p)
    by = {}
    for r in out:
        by[r['cat']] = by.get(r['cat'], 0) + 1
    print(len(out), 'entries', by)
    print('located:', {k: sum(1 for r in out if r['located'] == k) for k in ('exact', 'literal', 'chunk', 'hint', '')})


if __name__ == '__main__':
    main()
