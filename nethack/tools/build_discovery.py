#!/usr/bin/env python3
# build_discovery.py GROUNDTRUTH_DIR [OUT.json]: the messages that mark a type discovered, learned from engine replays with exact
# truth (groundtruth/corpus.py: PHDATA/groundtruth_rules, logs 60-1559 of the trained-agent corpus, apart from the 200 the
# scoreboard measures, logs 0-59 and 1560-1699). A discovery is a type new in the hero's truth (ph_hero_dump's disco lines) at the end of a turn; the
# messages the tracker read in that turn and the one before are its candidates (the truth is written at each turn the hero
# acts in: after turns a paralysed or sleeping hero had no key in, every message since the truth before), in the tracker's own splitting
# (tracker/binding.py split_parts), with numbers, monster names and unidentified appearances generalised. A message becomes a
# rule for a type when it was shown at least three times as that type was discovered and otherwise only where the type was
# already known, allowing one showing in ten that fits neither (the turn a message belongs to is read off the status line,
# which lags a monster's move now and then). Prompts, inventory lines, sounds, a pet's doings and what the game says at the start are left out.
# Unlike nethack/identify.json's rules (what the hero's own use says, after the prompt for it), these fire on any message: a
# monster drinking, zapping or reading in view ("The gnome lord seems more experienced."), a potion thrown at the hero
# ("You feel rather tired."). A rule marked after_use holds only right after a monster used or threw an item of the type's
# class in view ("The gnome lord looks better." after it drank is healing; after it cast a spell it is not). What the
# hero's own use says is the prompt-gated rules' business (identify.json; a spell can say the same), so those messages are
# accepted here only after a use. gen_rx.py compiles them (tracker/tables/ident_tab.h DRULES); ident.c learns the type
# and, from the use message, the appearance.
import json, os, re, sys, gzip, glob, collections
from concurrent.futures import ProcessPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tracker import binding

OBJ = {o['nle_otyp']: o for o in json.load(open(os.path.join(ROOT, 'nethack/objdata.json')))['objects'] if o['nle_otyp'] is not None}  # the engine's numbering (no scroll of mail)
MON = sorted(json.load(open(os.path.join(ROOT, 'nethack/mon_class.json'))), key=len, reverse=True)
MON_RX = re.compile(r'\b(?:' + '|'.join(re.escape(m) for m in MON) + r')\b')
APS = sorted({o['desc'] for o in OBJ.values() if o.get('desc') and o['cls'] in '!?/="+' and len(o['desc']) > 2}, key=len, reverse=True)
AP_RX = re.compile(r'\b(?:' + '|'.join(re.escape(a) for a in APS) + r')\b')
def names_rx(classes):
    names = {o[k] for o in OBJ.values() for k in ('name', 'desc') if o.get(k) and len(o[k]) > 3 and o['cls'] in classes}
    names = sorted(names | {'pair of ' + n for n in names}, key=len, reverse=True)
    return re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in names) + r')s?\b')


ARM_RX, WEP_RX, OBJ_RX = names_rx('['), names_rx(')'), names_rx('(%')  # armour, weapons, tools and food by name or look
USE_RX = re.compile(r'^(?:[Tt]he )?.+ (?:drinks|reads|throws|hurls|zaps(?: (?:him|her|it)self with)?) (?:a|an|the|\d+) (.+)!$|^(?:A|An|The) (.+ potions?) (?:shatters|evaporates|breaks)')
USE_CLASS = [('potion', '!'), ('scroll', '?'), ('wand', '/'), ('ring', '='), ('amulet', '"'), ('spellbook', '+')]
HERO_USE = [re.compile(p) for v in json.load(open(os.path.join(ROOT, 'nethack/identify.json')))['identifies'].values() for p in v['patterns']]


def use_class(p):
    """the class of the item a monster used or threw in this message, or None"""
    m = USE_RX.match(p)
    look = m and (m.group(1) or m.group(2))
    return next((c for w, c in USE_CLASS if look and w in look), None)


def names_type(names, o):
    """the message showed the type's own name or look ("A dwarvish cloak; you sold it for 8 gold pieces."): the name is what
    tells, not the message, so it is no rule for the type (the template would stand for any sale)"""
    own = {x.rstrip('s') for x in (OBJ.get(o, {}).get('name'), OBJ.get(o, {}).get('desc')) if x}
    return any(re.sub(r'^pair of ', '', n).rstrip('s') in own for n in names)
NOISE = re.compile(r'^(?:You see here|There is|There are|You hear|Count:|What do you want|In what direction|Really|Call |Hello|Welcome|.* - |.*\? \[|[A-Z][a-z]+ (?:drops|picks up|eats|is killed|misses|bites|yowls|barks|whinnies|growls|moves|swings|hits|begins|stops|turns|jumps))')
MIN_HITS = 3
FULL = {'!': 'potion of ', '?': 'scroll of ', '/': 'wand of ', '=': 'ring of ', '+': 'spellbook of '}


def full_name(o):
    return FULL.get(o['cls'], '') + o['name']


def template(m):
    m = re.sub(r'\b\d+\b', '<n>', m.strip())
    m = MON_RX.sub('<mon>', m)
    m = ARM_RX.sub('<arm>', m)
    m = WEP_RX.sub('<wep>', m)
    m = OBJ_RX.sub('<obj>', m)
    m = AP_RX.sub('<ap>', m)
    return re.sub(r'scroll labeled [A-Z ]+', 'scroll labeled <ap>', m)


def regex(m):
    m = re.escape(m).replace(r'\ ', ' ')
    for k in ('<mon>', '<ap>', '<obj>', '<arm>', '<wep>'):
        m = m.replace(k, '.+')
    return '^' + m.replace('<n>', r'\d+') + '$'


def one(dd):
    """(events [(turn, otyp, turn of the truth before)], known {turn: set}, messages {turn: [templated]}) of one replay; the
    first two turns' knowledge is the start's"""
    blocks, cur, disco = [], None, set()
    for ln in gzip.open(dd + '/truth.txt.gz', 'rt'):
        if ln.startswith('K '):
            if cur is not None:
                blocks.append((cur, disco))
            cur, disco = int(ln.split()[2]), set()
        elif ln.startswith('disco '):
            disco.add(int(ln.split()[1]))
    if cur is not None:
        blocks.append((cur, disco))
    events, prev, known, t0 = [], set(), {}, 0
    for t, d in blocks:
        if blocks and t > blocks[0][0] + 1:
            events += [(t, o, t0) for o in d - prev]
        known[t], prev, t0 = d, d, t
    g = binding.process(glob.glob(dd + '/*.ttyrec.bz2')[0])
    msgs, used, named, hero = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set), set()
    last = max(known) if known else 0  # the last turn's own discoveries are never dumped (replay.c stops at the game's end)
    recent = []  # (turn, class) of the last use messages: a message's use context is the nearest within 8 messages
    for m in g.messages:
        if isinstance(m, dict) and m.get('turn') is not None and m['turn'] < last:
            for p in binding.split_parts(m['text']):
                p = p.strip()
                c = use_class(p)
                if c:
                    recent.append((m['turn'], c))
                elif p and not NOISE.match(p):
                    tm = template(p)
                    msgs[m['turn']].add(tm)
                    named[(m['turn'], tm)] |= {x.group(0) for rx in (ARM_RX, WEP_RX, OBJ_RX) for x in rx.finditer(p)}
                    if any(h.match(p) for h in HERO_USE):
                        hero.add(tm)  # what the hero's own use says: the prompt-gated rules' business (identify.json)
                    ctx = next((cc for (tt, cc) in reversed(recent) if tt >= m['turn'] - 1), None)
                    if ctx:
                        used[(m['turn'], tm)].add(ctx)
                recent = recent[-8:]
    return events, known, dict(msgs), dict(used), dict(named), hero


def main(gdir, out):
    dirs = sorted(glob.glob(gdir + '/g*'))
    with ProcessPoolExecutor(min(12, max(1, (os.cpu_count() or 8) - 4))) as ex:
        games = list(ex.map(one, dirs))
    shown, hits = collections.Counter(), collections.defaultdict(collections.Counter)
    # every message: shown n times; with the type new (a hit) or already known (consistent) at each. A rule needs MIN_HITS
    # hits and no other showing. Counted once over all showings and once per class of item a monster used or threw in
    # view that turn (the same message can mean the type then and something else otherwise: "looks better" after a
    # potion is healing, after a spell is not; "is suddenly moving faster" after a potion is speed, after a wand is speed
    # monster); a rule that holds only after a use of its class is marked after_use. A message the hero's own use says
    # (identify.json) is only accepted after a use: there the prompt-gated rules decide, and a spell can say the same
    newhits = collections.defaultdict(collections.Counter)
    hero = set().union(*(h for *_, h in games))
    for events, known, msgs, used, named, _ in games:
        new = collections.defaultdict(set)   # messages since the truth before explain a discovery at t
        for t, o, t0 in events:
            for x in range(min(t0, t - 1), t + 1):
                new[x].add(o)
        turns = sorted(known)
        for t, ms in msgs.items():
            k = known.get(t) or known.get(max((x for x in turns if x <= t), default=turns[0]), set())
            for m in ms:
                for c in (0, *used.get((t, m), ())):
                    shown[(m, c)] += 1
                    for o in new.get(t, ()):
                        if names_type(named.get((t, m), ()), o):
                            continue
                        if c == 0 or OBJ.get(o, {}).get('cls') == c:
                            hits[(m, c)][o] += 1
                            newhits[(m, c)][o] += 1
                    for o in k - new.get(t, set()):
                        hits[(m, c)][o] += 1

    def holds(m, c, o):
        k = newhits[(m, c)][o]
        if c and (k < 5 or shown[(m, 0)] > 20 * k):  # a use-conditioned rule needs more, and a message not common elsewhere
            return False                             # ("The gnome hits!" right after a scroll was read is no rule)
        return k >= MIN_HITS and (shown[(m, c)] - hits[(m, c)][o]) * 10 <= k
    rules = collections.defaultdict(list)
    for (m, c), n in shown.items():
        for o in newhits[(m, c)]:
            if o not in OBJ or not holds(m, c, o):
                continue
            if c == 0 and m not in hero:
                rules[full_name(OBJ[o])].append((m, newhits[(m, c)][o], n, 0))
            elif c == OBJ[o]['cls'] and not (m not in hero and holds(m, 0, o)):
                rules[full_name(OBJ[o])].append((m, newhits[(m, c)][o], n, 1))
    res = {name: {'patterns': [regex(m) for m, _, _, _ in sorted(v, key=lambda x: -x[1])], 'hits': [k for _, k, _, _ in sorted(v, key=lambda x: -x[1])],
                  'after_use': [a for _, _, _, a in sorted(v, key=lambda x: -x[1])]}
           for name, v in sorted(rules.items())}
    json.dump(res, open(out, 'w'), indent=1, sort_keys=True)
    total = sum(len(ev) for ev, *_ in games)
    covered = sum(1 for ev, known, msgs, *_ in games for t, o, t0 in ev if o in OBJ and any(m in msgs.get(x, ()) for x in range(min(t0, t - 1), t + 1) for m, _, _, _ in rules.get(full_name(OBJ[o]), ())))
    print(f'{len(games)} games, {total} discoveries after the start, {covered} with a rule message ({100 * covered / max(1, total):.1f}%); {len(res)} types, {sum(len(v["patterns"]) for v in res.values())} patterns')
    return res, games


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'nethack/discovery.json'))
