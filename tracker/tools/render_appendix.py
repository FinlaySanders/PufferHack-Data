#!/usr/bin/env python3
# Render the catalogue as a markdown appendix (grouped by category/event).
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERS = ['3.4.3', '3.6.0', '3.6.1', '3.6.2', '3.6.3', '3.6.4', '3.6.5', '3.6.6']


def vstr(e):
    v = e['versions']
    if all(x is None for x in v.values()):
        return 'n/a'
    miss = [k for k in VERS if v.get(k) is False]
    return 'all' if not miss else 'not ' + ','.join(miss)


def esc(s):
    return s.replace('|', '\\|').replace('\n', ' ')


def main():
    c = json.load(open(os.path.join(ROOT, 'tracker', 'catalog.json')))
    out = ['## Appendix A: full catalogue (generated from tracker/catalog.json)', '',
           'Columns: id, message format as printed (wrapper prefix included), 3.6.6 source, '
           'det (det/ctx/amb), version presence of the exact format, effect/notes (abridged). '
           'Regexes and full notes are in catalog.json.', '']
    order = ['inventory', 'identify', 'shop', 'spell', 'stat', 'attribute', 'intrinsic', 'sync']
    for cat in order:
        es = [e for e in c['entries'] if e['cat'] == cat]
        if not es:
            continue
        out.append(f'### {cat} ({len(es)} entries)')
        out.append('')
        out.append('| id | message | src | det | versions | effect / note |')
        out.append('|---|---|---|---|---|---|')
        for e in sorted(es, key=lambda e: (e['event'], e['id'])):
            eff = e['effect']
            effs = ''
            if eff:
                effs = ' '.join(f"{k}={v}" for k, v in eff.items() if k in ('op', 'prop', 'value', 'slot', 'status', 'otyp', 'buc'))
            note = e['note'][:160] + ('...' if len(e['note']) > 160 else '')
            vv = e.get('version_variants', {})
            if vv:
                note += ' [older: ' + '; '.join(f"{k}: {x['fmt'][:50]}" for k, x in list(vv.items())[:2]) + ']'
            src = ', '.join(s.replace('src/', '') for s in e['src'][:3])
            out.append(f"| {e['id']} | `{esc(e['fmt'])}` | {src} | {e['det']} | {vstr(e)} | "
                       f"{esc(e['event'])}: {esc(effs)} {esc(note)} |")
        out.append('')
    sys.stdout.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
