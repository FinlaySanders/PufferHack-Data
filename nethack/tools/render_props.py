#!/usr/bin/env python3
# Appendix B: per-property index of intrinsic gain/loss/proof messages.
import collections, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
c = json.load(open(os.path.join(ROOT, 'nethack', 'catalog.json')))
by = collections.defaultdict(lambda: {'gain': [], 'loss': [], 'proof': []})
for e in c['entries']:
    eff = e['effect'] or {}
    src = (e['src'][0].replace('src/', '') if e['src'] else '')
    txt = e['fmt']
    op = eff.get('op')
    if op in ('intrinsic', 'extrinsic', 'timed', 'intrinsic_or_timed') and eff.get('prop'):
        k = 'gain' if eff.get('value', True) not in (False,) else 'loss'
        by[eff['prop']][k].append(f"`{txt}` ({src}{', ' + op if op != 'intrinsic' else ''})")
    elif op == 'intrinsic_map':
        val = eff.get('value', True)
        for word, prop in eff['map'].items():
            k = 'gain' if val is not False else 'loss'
            t = txt.replace('%s', word, 1).replace('%s', '') if '%s' in txt else f"{txt} [{word}]"
            if e['id'] in ('abil_gain', 'abil_lose', 'abil_lose_less'):
                t = {'abil_gain': f'You feel {word}!', 'abil_lose': f'You feel {word}!',
                     'abil_lose_less': f'You feel less {word}!'}[e['id']]
            if e['id'] == 'pray_gift_intrinsic':
                t = f'"and thus I grant thee the gift of {word}!"'
            by[prop][k].append(f"`{t}` ({src}, {e['id']})")
    elif op == 'intrinsics':
        for prop in eff['props']:
            by[prop]['gain'].append(f"`{txt}` ({src}, crowning)")
    elif op == 'has_property':
        by[eff['prop']]['proof'].append(f"`{txt}` ({src})")
out = ['## Appendix B: messages by property (generated)', '',
       '| property | gain | loss | proves held (any source) |', '|---|---|---|---|']
for p in sorted(by):
    d = by[p]
    out.append(f"| {p} | {'<br>'.join(d['gain'])} | {'<br>'.join(d['loss'])} | {'<br>'.join(d['proof'])} |")
sys.stdout.write('\n'.join(out) + '\n')
