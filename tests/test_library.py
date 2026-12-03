"""library.py's kit thinning on a synthetic spec: what stays at f = 0 and 1, nested kits across fractions, a bag kept
while anything in it is kept, and every item kept at rate f wherever it is carried."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import library  # noqa: E402

SPEC = """skipbad
xl 14
item let=a blessed +2 long sword
item let=b bag of holding
item in=b potion of full healing
item in=b let=c sack
item in=c wand of death
item let=d Amulet of Yendor
level castle
"""
ITEMS = [ln[5:] for ln in SPEC.splitlines() if ln.startswith('item ')]


def kept(name, f):
    return library.thin_spec(name, SPEC, f, 0)[1]


def test_ends():
    text, k, total = library.thin_spec('castle_123', SPEC, 0.0, 3)
    assert total == 6 and k == ['let=d Amulet of Yendor']
    assert 'levelseed 123\nlevel castle' in text and text.endswith('protection 3\n')
    assert kept('castle_123', 1.0) == ITEMS


def test_nested_and_bags():
    for i in range(300):
        name = f'castle_{i}'
        prev = set(ITEMS)
        for f in library.TIERS:
            k = kept(name, f)
            assert set(k) <= prev
            prev = set(k)
            if 'in=c wand of death' in k:
                assert 'in=b let=c sack' in k
            if any(x.startswith('in=b') for x in k):
                assert 'let=b bag of holding' in k


def test_rate():
    n = 4000
    for item in ('let=a blessed +2 long sword', 'in=b potion of full healing', 'in=c wand of death'):
        rate = sum(item in kept(f'castle_{i}', 0.5) for i in range(n)) / n
        assert 0.47 < rate < 0.53, (item, rate)


def _rec(gameid, known=()):
    """a hero with two unidentified wands of one appearance, one of another, a called scroll and a red gem"""
    return {'gameid': gameid, 'known': list(known), 'inv': [
        {'l': 'a', 'cls': '/', 'q': 1, 'base': 'crystal wand'},
        {'l': 'b', 'cls': '/', 'q': 1, 'base': 'crystal wand'},
        {'l': 'c', 'cls': '/', 'q': 1, 'base': 'oak wand'},
        {'l': 'd', 'cls': '?', 'q': 1, 'base': 'scroll', 'called': 'foo'},
        {'l': 'e', 'cls': '*', 'q': 1, 'base': 'red gem'}]}


def _drawn(rec):
    library.draw_unknown(rec)
    return [it.get('drawn') for it in rec['inv']]


def test_unknown_draw():
    wands = next(g for g in library.GROUPS if library.BY_NLE[g[0]]['cls'] == '/')
    named = [t for t in wands if library.BY_NLE[t]['name']]
    a, b, c, d, e = _drawn(_rec(1))
    assert a == b and a != c and a in named and c in named  # one appearance one type, two appearances two types
    assert library.BY_NLE[d]['cls'] == '?' and library.BY_NLE[e]['desc'] == 'red'
    assert _drawn(_rec(1)) == [a, b, c, d, e]  # seeded by the game
    # a type the hero has identified is never drawn: with every wand but one known, both appearances cannot get it
    only = _drawn(_rec(1, [t for t in named if t != named[0]]))
    assert only[0] == named[0] and only[2] is None
    # NetHack's odds: over many games the common wand beats the rare one by about their oc_prob ratio
    n = {}
    for g in range(4000):
        t = _drawn(_rec(g))[2]
        n[t] = n.get(t, 0) + 1
    by = {library.BY_NLE[t]['name']: k for t, k in n.items()}
    assert by.get('striking', 0) > 8 * by.get('wishing', 0)  # oc_prob 75 against 5


def test_unknown_draw_leaves_the_amulet():
    rec = {'gameid': 7, 'known': [], 'inv': [{'l': 'm', 'cls': '"', 'q': 1, 'base': 'Amulet of Yendor'},
                                            {'l': 'n', 'cls': '"', 'q': 1, 'base': 'amulet', 'called': 'x'}]}
    library.draw_unknown(rec)
    assert 'drawn' not in rec['inv'][0]  # the builder's wish parser makes the real one
    assert library.BY_NLE[rec['inv'][1]['drawn']]['cls'] == '"'  # a called amulet: any of the group


def test_later_evidence_unused():
    """what the recording or the dump showed of an item after the start is not used: the type is drawn"""
    rec = {'gameid': 3, 'known': [], 'inv': [{'l': 'a', 'cls': '/', 'q': 1, 'base': 'oak wand', 'id': 'wand of wishing', 'id_otyp': 396, 'id_src': 'end'}]}
    library.draw_unknown(rec)
    line = library.item_line(rec['inv'][0])
    assert 'unid' in line and library.CANON.get(rec['inv'][0]['drawn']) in line


def test_knowledge_flags():
    """a kit item passes rknown, an identified one known too; shown charges are known (no noench)"""
    assert library.item_line({'l': 'a', 'cls': ')', 'q': 1, 'base': 'long sword', 'otyp': 37, 'buc': 'uncursed', 'spe': 1, 'rk': 1}) == 'item rknown let=a uncursed +1 long sword'
    assert library.item_line({'l': 'b', 'cls': '%', 'q': 3, 'base': 'egg', 'otyp': 241, 'buc': 'uncursed', 'rk': 1, 'idd': 1}) == 'item rknown known let=b 3 uncursed egg'
    assert library.item_line({'l': 'c', 'cls': '/', 'q': 1, 'base': 'wand of sleep', 'otyp': 404, 'chg': 4}) == 'item nobuc let=c wand of sleep (4)'
    assert library.item_line({'l': 'c', 'cls': '/', 'q': 1, 'base': 'wand of sleep', 'otyp': 404, 'chg': 0}) == 'item nobuc let=c wand of sleep (0)'  # worn out, charges known


def test_gray_stones_and_spell_ages():
    """mkobj.c never stacks luckstones, so two unidentified gray stones are flint, and one is a luckstone only where the tracker
    holds a luck item, a loadstone where it was lifted as one; a hero with no spell tracked has the fresh hero's spells aged
    once per turn after the first (spell.c age_spells: 20,000 - (T - 1) at the end of turn T)"""
    assert library.item_line({'l': 'E', 'cls': '*', 'q': 1, 'base': 'gray stone'}) == 'item nobuc unid let=E luckstone'
    assert library.item_line({'l': 'E', 'cls': '*', 'q': 1, 'base': 'gray stone'}, lucky=False) == 'item nobuc unid let=E flint'
    assert library.item_line({'l': 'E', 'cls': '*', 'q': 1, 'base': 'gray stone', 'load': 1}) == 'item nobuc unid let=E loadstone'
    assert library.item_line({'l': 'E', 'cls': '*', 'q': 2, 'base': 'gray stone'}) == 'item nobuc unid let=E 2 flint'
    assert library.spell_lines({}, 50) == ['spellage 49'] and library.spell_lines({}, 1) == []
    assert library.spell_lines({'spells': {'light': {'t': 1}}}, 50) == ['nospells', 'spell light 19951']


def test_eaten_left():
    """the ledger's nutrition left reaches the partly eaten item by letter, else by name, as left=N; an item the ledger never saw
    stop is left after a drawn number of bites (a lichen corpse: 134 or 68 of 200); a one-bite food and a whole one get no flag"""
    ration, apple = library.BY_NAME['food ration'], library.BY_NAME['apple']
    inv = [{'l': 'a', 'cls': '%', 'q': 1, 'base': 'lichen corpse', 'pre': 'partly eaten'},
           {'l': 'b', 'cls': '%', 'q': 1, 'base': 'lichen corpse', 'pre': 'partly eaten'},
           {'l': 'c', 'cls': '%', 'q': 1, 'base': 'food ration', 'otyp': ration, 'pre': 'partly eaten'},
           {'l': 'd', 'cls': '%', 'q': 1, 'base': 'apple', 'otyp': apple, 'pre': 'partly eaten'},
           {'l': 'e', 'cls': '%', 'q': 1, 'base': 'food ration', 'otyp': ration},
           {'l': 'f', 'cls': '%', 'q': 1, 'base': 'lichen corpse', 'pre': 'partly eaten'}]
    rec = {'gameid': 4, 'turn': 500, 'inv': inv, 'eaten': [{'base': 'lichen corpse', 'let': 'b', 'left': 68}, {'base': 'lichen corpse', 'let': 'x', 'left': 134},
                                                            {'base': 'food ration', 'left': 640}, {'base': 'food ration', 'let': 'e', 'left': 100}]}
    assert library.meal_of(inv[0]) == (200, 3) and library.meal_of(inv[2]) == (800, 5) and library.meal_of(inv[3])[1] == 1
    library.eaten_left(rec)
    lines = [library.item_line(it) for it in inv]
    assert 'left=134 partly eaten lichen corpse' in lines[0] and 'let=a' in lines[0]
    assert 'left=68 partly eaten lichen corpse' in lines[1]
    assert 'left=640 partly eaten' in lines[2]
    assert 'left=' not in lines[3] and 'partly eaten apple' in lines[3]
    assert 'left=' not in lines[4]
    assert inv[5]['left'] in (134, 68) and f"left={inv[5]['left']} partly eaten lichen corpse" in lines[5]


def test_pet_lines():
    rec = {'gameid': 7, 'turn': 300, 'pet': [{'species': 'kitten', 'name': 'Fluffy', 'seen': 120, 'sure': True}]}
    assert library.pet_lines(rec) == ['pet kitten name=Fluffy']
    rec['pet'].append({'species': None, 'name': None, 'seen': 1, 'sure': False})  # the starting pet, long unconfirmed: left out
    assert library.pet_lines(rec) == ['pet kitten name=Fluffy']
    rec['turn'] = 40  # within the window, its species drawn on the game's coin
    assert library.pet_lines(rec)[1] in ('pet kitten', 'pet little dog') and library.pet_lines(rec) == library.pet_lines(rec)
    assert 'pet kitten name=Fluffy' in library.spec(rec)


def test_lycn_lines():
    rec = {'gameid': 7, 'turn': 300, 'lycn': 'wererat'}
    assert library.lycn_lines(rec) == ['lycanthropy wererat'] and 'lycanthropy wererat' in library.spec(rec)
    rec['lycn'] = True  # no message named the were: drawn on the game's coin
    assert library.lycn_lines(rec)[0].split()[1] in library.LYCN_ODDS and library.lycn_lines(rec) == library.lycn_lines(rec)
    assert library.lycn_lines({'gameid': 7}) == []
