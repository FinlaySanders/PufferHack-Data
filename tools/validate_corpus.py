#!/usr/bin/env python3
# Corpus checks for tracker/catalog.json:
#  A. dumplog 'Latest messages' coverage
#  B. ttyrec (curses) message-window lines, status rows, perm_invent rows
#  C. dumplog Inventory rows (menu_row) and Final Attributes lines (enlightenment map)
import collections, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from catalog_match import Catalog, segment

DUMP = '/puffertank/experiments/nld-nao-route-20261006/dumplogs'
RELEVANT = re.compile(r"\b(feel|Your|your|drop|pick|wear|wield|glow|cursed|bless|learn|gold|"
                      r"identif|stole|steal|turns? to|vanish|disappear|lighter|heavier|level|"
                      r"strong|weak|resist|invisible|fast|slow|speed|telepat|polymorph|turn into|"
                      r"sick|stone|slime|rust|burn|corrode|rot|enchant|charge|name|call|bought|sold|owe|"
                      r" - )")


def sections(path):
    lines = open(path, encoding='latin-1').read().split('\n')
    out, cur = {}, None
    for l in lines:
        if re.match(r'^[A-Z][A-Za-z ,]*:$', l) or re.match(r'^Contents of .+:$', l):
            cur = l[:-1]
            out.setdefault(cur, [])
        elif cur and l.startswith(' '):
            out[cur].append(l)
        elif cur and not l.strip():
            pass
        elif cur:
            cur = None
    return out


def ver_of(path):
    return path.split('.')[-2]


def cover(cat, lines, tag, rep):
    hit, miss, ids, ex = 0, collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    for ln in lines:
        for s, h in segment(cat, ln):
            if h:
                hit += 1
                for i, _ in h:
                    ids[i] += 1
                    ex[i][s] += 1
            else:
                miss[re.sub(r'\d+', 'N', s)] += 1
    tot = hit + sum(miss.values())
    rel = [(k, v) for k, v in miss.most_common() if RELEVANT.search(k)]
    rep[tag] = {'segments': tot, 'matched': hit, 'frac': round(hit / max(tot, 1), 4),
                'distinct_unmatched': len(miss), 'top_unmatched': miss.most_common(60),
                'relevant_unmatched': rel[:150], 'by_id': ids.most_common(),
                'examples': {k: v.most_common(3) for k, v in ex.items()}}
    return rep[tag]


def main():
    cat = Catalog()
    win = Catalog(scopes=('window', 'status'))
    rx = {e['id']: re.compile(e['regex']) for e in cat.cat['entries']}
    rep = {}
    # A
    msgs, inv_rows, attr_rows = [], [], []
    for f in sorted(glob.glob(DUMP + '/*.txt')):
        sec = sections(f)
        msgs += [l[1:] for l in sec.get('Latest messages', [])]
        inv_rows += [l.strip() for l in sec.get('Inventory', []) if l.startswith('  ')]
        attr_rows += [l.strip() for l in sec.get('Final Attributes', [])]
    a = cover(cat, msgs, 'dumplog_messages', rep)
    # C: inventory rows
    ok = sum(1 for l in inv_rows if rx['menu_row'].match(l))
    bad = [l for l in inv_rows if not rx['menu_row'].match(l)][:20]
    rep['dumplog_inventory_rows'] = {'rows': len(inv_rows), 'menu_row_parsed': ok, 'unparsed_examples': bad}
    # C: attributes -> enlightenment map
    enl = cat.cat['enlightenment']
    pats = [(re.compile(r), k, v) for r, k, v in cat.cat['enlightenment_patterns']]
    mapped, unm = 0, collections.Counter()
    for l in attr_rows:
        ok = False
        for crx, kind, v in pats:
            m = crx.match(l)
            if not m:
                continue
            if kind == 'phrase':
                ph = m.group('p')
                ok = (ph in enl or re.match(r'^(?:polymorphed into|an? .+?(?: in beast form)?$|aware of the presence of)', ph)
                      or re.match(r'^(?:(?:extremely |very )?(?:un)?lucky|(?:piously|devoutly|fervently|stridently|haltingly|nominally) aligned|strayed|sinned|transgressed)$', ph))
            else:
                ok = True
            if ok:
                break
        if ok:
            mapped += 1
        else:
            unm[l] += 1
    rep['dumplog_attributes'] = {'rows': len(attr_rows), 'mapped_to_prop': mapped,
                                 'unmapped': unm.most_common(80)}
    # B: ttyrecs (decoded with the sibling vt decoder via tools/msg_lines_vt.py)
    tmsg, srow1, srow2, irow = [], [], [], []
    uis = collections.Counter()
    for f in sorted(glob.glob(os.path.join(ROOT, 'validation', 'msgvt', '*.json'))):
        d = json.load(open(f))
        uis[d['ui']] += 1
        tmsg += d['msgs']
        srow1 += d['s1']
        srow2 += d['s2']
        irow += d['inv']
    rep['ttyrec_files'] = dict(uis)
    cover(cat, tmsg, 'ttyrec_message_lines', rep)
    def parse_rate(rows, key):
        rows = list(dict.fromkeys(rows))
        ok = [x for x in rows if rx[key].match(x)]
        return {'distinct_rows': len(rows), 'parsed': len(ok),
                'unparsed_examples': [x for x in rows if not rx[key].match(x)][:15]}
    rep['ttyrec_status1'] = parse_rate(srow1, 'botl1')
    rep['ttyrec_status2'] = parse_rate(srow2, 'botl2')
    inv_items = [x for x in dict.fromkeys(irow) if re.match(r'^[a-zA-Z$#]\) ', x) and not x.endswith('.')]
    rep['ttyrec_perm_invent'] = parse_rate(inv_items, 'menu_row')
    json.dump(rep, open(os.path.join(ROOT, 'validation', 'coverage.json'), 'w'), indent=1)
    for k, v in rep.items():
        print(k, {kk: vv for kk, vv in v.items() if isinstance(vv, (int, float, str))} if isinstance(v, dict) else v)


if __name__ == '__main__':
    main()
