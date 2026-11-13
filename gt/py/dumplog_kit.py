# dumplog_kit.py DUMPLOG OUT_KIT [RC_IN RC_OUT]: a NAO dumplog's final inventory as a scen9 kit file (SCEN_KIT), and
# optionally RC_IN with the dumplog's role, race, gender and alignment as RC_OUT: wish texts in the
# dumplog's order, the experience level, a level to teleport to, and the order to put the worn/wielded items on.
#   XL n / LEVEL n / I seq act hand text     (act: W wear, P put on, w wield, x alternate weapon, X other hand
#                                             (two-weapon), Q quiver, - carried; seq: put-on order, 0 for carried)
# Container contents are not reproduced (the container is wished empty); T-shirt texts, "called" names and candle
# counts are dropped; everything else (BUC, enchantment, erosion, proofing, charges, poison, names) is typed as shown.
import os, random, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from tracker import dumplog

ROLE_ALIGN = {'Archeologist': {'lawful', 'neutral'}, 'Barbarian': {'neutral', 'chaotic'}, 'Caveman': {'lawful', 'neutral'},
              'Healer': {'neutral'}, 'Knight': {'lawful'}, 'Monk': {'lawful', 'neutral', 'chaotic'},
              'Priest': {'lawful', 'neutral', 'chaotic'}, 'Rogue': {'chaotic'}, 'Ranger': {'neutral', 'chaotic'},
              'Samurai': {'lawful'}, 'Tourist': {'neutral'}, 'Valkyrie': {'lawful', 'neutral'},
              'Wizard': {'neutral', 'chaotic'}}  # src/role.c roles[]
RACE_ALIGN = {'human': {'lawful', 'neutral', 'chaotic'}, 'elf': {'chaotic'}, 'dwarf': {'lawful'}, 'gnome': {'neutral'},
              'orc': {'chaotic'}}  # src/role.c races[]
KEEP_PAREN = re.compile(r'^(-?\d+:-?\d+|lit)$')
CLOAKS = ('cloak', 'robe', 'smock', 'mummy wrapping')
SHIRTS = ('shirt',)
HATS = ('helm', 'hat', 'cap', 'cornuthaum', 'fedora', 'helmet')
GLOVES = ('gloves', 'gauntlets')
BOOTS = ('boots', 'shoes')
SHIELDS = ('shield',)


def wish_text(t):
    acts = re.findall(r'\(([^()]*)\)', t)
    s = re.sub(r'^(a|an|the) ', '', t)
    s = re.sub(r' containing \d+ items?', '', s)
    s = re.sub(r' with text ".*?"', '', s)
    s = re.sub(r' called .*?(?= named |\(|$)', ' ', s)
    s = re.sub(r'\s*\(([^()]*)\)', lambda m: ' (%s)' % m.group(1) if KEEP_PAREN.match(m.group(1)) else '', s)
    return re.sub(r'\s+', ' ', s).strip(), acts


def armor_rank(s):
    w = s.lower()
    if any(k in w for k in SHIRTS):
        return 1
    if any(k in w for k in CLOAKS):
        return 3
    if any(k in w for k in HATS + GLOVES + BOOTS + SHIELDS):
        return 4
    return 2  # body armor


def kit(d, rng):
    items = []
    for it in d['inventory']:
        text, acts = wish_text(it['text'])
        if not text:
            continue
        act, hand, rank = '-', '-', 0
        a = ' '.join(acts)
        if 'being worn' in a:
            if it['class'] == 'Armor':
                act, rank = 'W', armor_rank(text)
            else:
                act, rank = 'P', 5
        elif 'on left hand' in a or 'on right hand' in a:
            act, hand, rank = 'P', 'l' if 'left' in a else 'r', 5
        elif 'alternate weapon' in a:
            act, rank = 'x', 6
        elif 'wielded in other hand' in a:
            act, rank = 'X', 6
        elif 'weapon in hand' in a or 'tethered weapon' in a:
            act, rank = 'w', 7
        elif 'in quiver' in a or 'at the ready' in a:
            act, rank = 'Q', 8
        items.append([text, act, hand, rank])
    order = sorted((r, i) for i, (_, _, _, r) in enumerate(items) if r)
    seq = {i: k + 1 for k, (_, i) in enumerate(order)}
    m = re.search(r'Xp:(\d+)', ' '.join(d.get('status') or []))
    xl = int(m.group(1)) if m else 14
    level = rng.choice((rng.randint(10, 29), rng.randint(25, 50)))
    return xl, level, [(seq.get(i, 0), a, h, t) for i, (t, a, h, _) in enumerate(items)]


if __name__ == '__main__':
    d = dumplog.load(sys.argv[1])
    rng = random.Random(os.path.basename(sys.argv[1]))
    xl, level, its = kit(d, rng)
    with open(sys.argv[2], 'w') as f:
        f.write('XL %d\nLEVEL %d\n' % (min(xl, 30), level))
        for s, a, h, t in its:
            f.write('I %d %s %s %s\n' % (s, a, h, t))
    if len(sys.argv) > 4:
        race = {'elven': 'elf', 'dwarven': 'dwarf', 'gnomish': 'gnome', 'orcish': 'orc'}.get(d.get('race'), d.get('race'))
        role, gender, align = d.get('role'), d.get('gender'), d.get('align')
        if role in ('Priestess', 'Cavewoman'):
            role, gender = {'Priestess': 'Priest', 'Cavewoman': 'Caveman'}[role], 'female'
        if role == 'Valkyrie':
            gender = 'female'  # a dumplog shows the final gender (amulet of change, polymorph)
        ok = ROLE_ALIGN.get(role, set()) & RACE_ALIGN.get(race, set())
        if align not in ok:
            align = 'random'  # the final alignment (helm of opposite alignment, conversion) need not be a starting one
        want = {'role': role, 'race': race, 'gender': gender, 'align': align}
        rc = open(sys.argv[3]).read()
        for k, v in want.items():
            if v:
                rc = re.sub(r'\b%s:[^,\n]*' % k, '%s:%s' % (k, v), rc)
        open(sys.argv[4], 'w').write(rc)
    print(os.path.basename(sys.argv[1]), d.get('role'), d.get('race'), 'XL', xl, 'items', len(its),
          'worn', sum(1 for s, *_ in its if s))
