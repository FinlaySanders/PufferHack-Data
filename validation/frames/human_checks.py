# human_checks.py [OUT.json]: frame-layer checks on the 9 local NAO ttyrecs (no engine ground truth for curses):
#  - inventory views agree: every inventory menu ('i', kind inventory) vs the curses perm_invent panel on the same frame
#    (panel = menu text without its article, cut at the panel width; cursinvt.c:96-138);
#  - the last panel of each complete game vs the dumplog's final inventory letters (and classes);
#  - the final parsed status vs the dumplog's final status lines; the turn counter is non-decreasing and ends at the
#    xlog turns;
#  - per-game timing.
import json, os, re, sys
sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.frames import process
from tracker import status as S

R = '/puffertank/experiments/nld-nao-route-20261006/'
PAIRS = json.load(open('/puffertank/experiments/nh-tracker-20261105/data/local_pairs.json'))


def strip_article(t):
    for a in ('a ', 'an ', 'the '):
        if t.lower().startswith(a):
            return t[len(a):]
    return t


def dumplog_inventory(path):
    lines = open(path, encoding='latin-1').read().splitlines()
    k = next(i for i, l in enumerate(lines) if l.strip() == 'Inventory:')
    out = {}
    for l in lines[k + 1:]:
        if not l.strip():
            break
        m = re.match(r'^\s+([a-zA-Z$#]) - (.*)$', l)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def main():
    rep = {}
    tot = {'menus': 0, 'menu_items': 0, 'panel_agree': 0, 'panel_missing': 0, 'panel_text_ok': 0}
    for p in PAIRS:
        path = R + 'recordings/' + p['ttyrec']
        g = process(path)
        F = g.frames
        r = {'ui': g.meta['interface'], 'frames': len(F['t']), 'sec': g.meta['sec'], 'messages': len(g.messages),
             'windows': len(g.windows), 'panels': len(g.panels), 'snapshots': g.meta.get('snapshots', 0)}
        # turn counter
        tv = F['turn'][F['turn'] >= 0]
        r['turn_last'] = int(tv[-1]) if len(tv) else None
        r['turn_decreases'] = int((tv[1:] < tv[:-1]).sum()) if len(tv) > 1 else 0
        r['xlog_turns'] = p['game']['turns']
        r['complete'] = p['complete']
        # final status vs dumplog (complete games)
        last = [st for f, st, partial in g.status if not partial][-1]
        if p['complete']:
            d = S.parse(p['dumplog_status'])
            keys = [k for k in ('st', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'gold', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl',
                                'exp', 'hd', 'turn', 'loc', 'hunger', 'enc', 'conds') if k in d or k in last]
            r['final_status_fields'] = len(keys)
            r['final_status_diff'] = {k: (last.get(k), d.get(k)) for k in keys if last.get(k) != d.get(k)}
        # inventory menus vs panel on the same frame
        panels_at = {}
        for pn in g.panels:
            panels_at[pn['f']] = pn
        pidx = sorted(panels_at)
        import bisect
        nm = ni = agree = miss = textok = 0
        bad = []
        for w in g.windows:
            if w['kind'] != 'inventory' or not g.panels:
                continue
            k = bisect.bisect_right(pidx, w['f']) - 1
            if k < 0:
                continue
            pn = panels_at[pidx[k]]
            pl = {it['letter']: it for it in pn['items'] if 'letter' in it}
            nm += 1
            for it in w['items']:
                if 'letter' not in it:
                    continue
                ni += 1
                q = pl.get(it['letter'])
                if q is None:
                    miss += 1
                    continue
                agree += 1
                want = strip_article(it['text'])
                if q['text'] == want or (q.get('cut') and want.startswith(q['text'])) or (it.get('cut') and q['text'].startswith(want)):
                    textok += 1
                elif len(bad) < 5:
                    bad.append((w['f'], it['letter'], it['text'], q['text']))
        r.update(inv_menus=nm, inv_menu_items=ni, in_panel=agree, not_in_panel=miss, panel_text_ok=textok, panel_text_bad=bad)
        for k, v in (('menus', nm), ('menu_items', ni), ('panel_agree', agree), ('panel_missing', miss), ('panel_text_ok', textok)):
            tot[k] += v
        # final panel vs dumplog inventory (complete games)
        if p['complete'] and g.panels:
            inv = dumplog_inventory(R + 'dumplogs/' + p['dumplog'])
            pn = g.panels[-1]
            pl = {it['letter']: it for it in pn['items'] if 'letter' in it}
            r['final_panel_letters'] = len(pl)
            r['dumplog_letters'] = len(inv)
            r['letters_only_panel'] = sorted(set(pl) - set(inv))
            r['letters_only_dumplog'] = sorted(set(inv) - set(pl))
            r['final_panel_full'] = pn['full']
        rep[p['ttyrec']] = r
        print(json.dumps({k: v for k, v in r.items() if k != 'panel_text_bad'}))
    print('TOTAL', json.dumps(tot))
    if len(sys.argv) > 1:
        json.dump({'games': rep, 'total': tot}, open(sys.argv[1], 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
