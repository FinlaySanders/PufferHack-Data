#!/usr/bin/env python3
# build_identify.py CORPUS.jsonl -> nethack/identify.json: the messages that identify a type on use, from the corpus
# nethack/tools/identify_corpus.c writes (a hero using each potion, scroll, wand, ring, amulet and spellbook under varied
# conditions, every message shown, and whether the type became known). A message counts for a type when, within its class,
# it appeared only in trials where that type became known, in at least three of them, and is neither a prompt, an
# inventory line, a pet's doing nor a sound. Monster names, object names and numbers are generalised, so "Your ring mail
# glows silver for a moment." becomes a pattern for any armour. Each message line is split into messages as the tracker
# splits them (tracker/binding.py split_parts). The types no message identifies are listed too: the game marks them known
# by what the map shows (a dug corridor, a monster made), not by a message. gen_rx.py compiles the result into the
# tracker's identification rules beside the hand-written ones (tracker/rules.json "ident").
import json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tracker import binding

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MON = sorted(json.load(open(os.path.join(ROOT, 'nethack/mon_class.json'))), key=len, reverse=True)
MON_RX = re.compile(r'\b(?:' + '|'.join(re.escape(m) for m in MON) + r')\b')
OBJS = json.load(open(os.path.join(ROOT, 'nethack/objdata.json')))['objects']
NAMES = sorted({o['name'] for o in OBJS if o['name'] and len(o['name']) > 3 and o['cls'] in ')[(%'} | {'pair of ' + o['name'] for o in OBJS if o['name'] and o['cls'] == '['}, key=len, reverse=True)
OBJ_RX = re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in NAMES) + r')s?\b')
PET_RX = re.compile(r'^[A-Z][a-z]+ (?:drops|picks up|eats|is killed|misses|bites|yowls|barks|whinnies|growls|moves|swings|hits|begins|stops|turns|jumps)')
VERB = {'!': 'drink', '?': 'read', '+': 'read', '/': 'zap', '=': 'put on', '"': 'put on'}


def template(m):
    return OBJ_RX.sub('<obj>', MON_RX.sub('<mon>', re.sub(r'\b\d+\b', '<n>', m.strip())))


def noise(m):
    return ('? [' in m or m.rstrip().endswith(':') or re.match(r'^[a-zA-Z$] - ', m) or not m.strip() or PET_RX.match(m)
            or m.startswith(('Count:', 'Call ', 'What do you want', 'In what direction', 'Which ring', 'Really', 'You hear ', 'You see here', 'There is ')))


def regex(m):
    return '^' + re.escape(m).replace('<mon>', '.+').replace('<obj>', '.+').replace('<n>', r'\d+').replace(r'\ ', ' ') + '$'


def main(corpus):
    rows = [json.loads(l) for l in open(corpus)]
    rows = [r for r in rows if not r['known_before'] and r['known_after'] >= 0]
    seen, outs, cnt, nid = collections.defaultdict(set), collections.defaultdict(set), collections.Counter(), collections.Counter()
    cls_of = {}
    for r in rows:
        cls_of[r['name']] = r['cls']
        ms = {template(p) for line in r['messages'] for p in binding.split_parts(line)}
        for m in ms:
            if noise(m):
                continue
            seen[(r['cls'], m)].add(r['name']); outs[(r['name'], m)].add(r['known_after']); cnt[(r['name'], m)] += 1
        nid[r['name']] += r['known_after'] == 1
    out, by_map = {}, []
    for name in sorted(cls_of):
        if not nid[name]:
            continue
        msgs = sorted(m for (n, m), o in outs.items() if n == name and o == {1} and seen[(cls_of[name], m)] == {name} and cnt[(n, m)] >= max(3, nid[name] // 8))
        if msgs:
            out[name] = {'verb': VERB[cls_of[name]], 'patterns': [regex(m) for m in msgs]}
        else:
            by_map.append(name)
    never = sorted(n for n in cls_of if not nid[n])
    json.dump({'identifies': out, 'by_the_map_only': by_map, 'never_on_use': never}, open(os.path.join(ROOT, 'nethack/identify.json'), 'w'), indent=1, sort_keys=True)
    print(f'{len(out)} types with identifying messages ({sum(len(v["patterns"]) for v in out.values())} patterns); by the map only: {by_map}; never on use: {len(never)}')


def types():
    """the TYPES file for identify_corpus.c: every potion, scroll, wand, ring, amulet and spellbook, 'OTYP<tab>CLASS<tab>NAME'"""
    full = {'!': 'potion of ', '?': 'scroll of ', '/': 'wand of ', '=': 'ring of ', '+': 'spellbook of '}
    for o in OBJS:
        if o['cls'] in '!?/="+' and o['nle_otyp'] is not None and o['name'] and not o.get('unique') and 'Amulet of Yendor' not in o['name']:
            print(f"{o['nle_otyp']}\t{o['cls']}\t{full.get(o['cls'], '')}{o['name']}")


if __name__ == '__main__':
    types() if sys.argv[1] == 'types' else main(sys.argv[1])
