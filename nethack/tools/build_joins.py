#!/usr/bin/env python3
# build_joins.py: nethack/joins.json, the message formats that contain an internal two-space break (e.g. allmain.c:49
# "You are lucky!  Full moon tonight."), from the raw pline extraction of every version (nethack/raw/msgs_*.json).
# tracker/src/frames.c uses it (through gen_tables.py) to rejoin the two-space parts of a tty page / curses line that belong to one message.
import glob, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAMILY = {'pline', 'You', 'Your', 'You_feel', 'You_hear', 'You_see', 'pline_The', 'There', 'Norep', 'verbalize', 'You_cant',
          'custompline', 'yn', 'ynq', 'yn_function', 'getlin', 'You_buf', 'urgent_pline', 'nhUse', 'safe_qbuf'}
SPEC = re.compile(r'%[-+ #0]*(\d+|\*)?(?:\.\d+)?(l|ll|h)?([sdcuixXf%])')


def lit_len(fmt):
    """literal (non-conversion, non-space) characters of a format"""
    return len(SPEC.sub('', fmt).replace(' ', ''))


def fmt_rx(fmt):
    out, pos = [], 0
    for m in SPEC.finditer(fmt):
        out.append(re.escape(fmt[pos:m.start()]))
        c = m.group(3)
        out.append('%' if c == '%' else r'-?\d+' if c in 'diux' else '.' if c == 'c' else '.*?')
        pos = m.end()
    out.append(re.escape(fmt[pos:]))
    return ''.join(out)


def main():
    rx = {}
    cont = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'nethack', 'raw', 'msgs_*.json'))):
        ver = os.path.basename(p)[5:-5]
        for c in json.load(open(p))['calls']:
            if c['call'] not in FAMILY or not c.get('fmt'):
                continue
            text = (c.get('prefix') or '') + c['fmt']
            core = text.strip()
            if '  ' not in core:
                continue
            segs = [s for s in core.split('  ') if s.strip()]
            if len(segs) < 2:
                continue
            r = fmt_rx('  '.join(segs))
            e = rx.setdefault(r, {'rx': r, 'n': len(segs), 'first': fmt_rx(segs[0]), 'src': '%s:%s' % (c['file'], c['line']),
                                  'versions': [], 'lit_first': lit_len(segs[0]), 'lit': lit_len(core)})
            if ver not in e['versions']:
                e['versions'].append(ver)
        # string constants passed as formats or composed into messages (hold_another_object, potion.c:459 ternaries):
        # keep those with a sentence break 'X!  Y'; a fragment that does not end a sentence matches as a prefix
        for c in json.load(open(p))['literals']:
            lit = c.get('lit') or ''
            m = re.match(r'^([.!?])  (\S.*)$', lit)
            if m:
                # a fragment that continues a composed message (artifact.c:1217 "!  Lightning strikes", pickup.c:1458)
                frag = m.group(2).split('%')[0].rstrip()
                if len(frag) >= 6:
                    cont.setdefault((m.group(1), frag), '%s:%s' % (c['file'], c['line']))
                continue
            if not re.search(r'[.!?]  \S', lit) or lit != lit.strip() or '\\n' in lit:
                continue
            segs = [s for s in lit.split('  ') if s.strip()]
            if len(segs) < 2:
                continue
            r = fmt_rx('  '.join(segs))
            frag = not re.search(r'[.!?"\')\]]$', lit)
            if frag:
                r += '.*'
            e = rx.setdefault(r, {'rx': r, 'n': len(segs), 'first': fmt_rx(segs[0]), 'src': '%s:%s' % (c['file'], c['line']),
                                  'versions': [], 'literal': True, 'lit_first': lit_len(segs[0]), 'lit': lit_len(lit)})
            if ver not in e['versions']:
                e['versions'].append(ver)
    out = sorted(rx.values(), key=lambda e: (-e['n'], e['rx']))
    out += [{'cont': f, 'punct': p, 'src': src} for (p, f), src in sorted(cont.items())]
    json.dump(out, open(os.path.join(ROOT, 'nethack', 'joins.json'), 'w'), indent=0)
    print(len(out), 'join formats')


if __name__ == '__main__':
    main()
