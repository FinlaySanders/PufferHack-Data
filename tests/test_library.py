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
