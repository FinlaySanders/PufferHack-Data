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
