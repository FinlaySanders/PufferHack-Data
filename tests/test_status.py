"""library.py's status lines: a hero shown Blind and food poisoned starts so, for a time drawn by the game's odds; a blindfold's
blindness is the blindfold's; the draw is one state for one start."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import library  # noqa: E402


def lines(props, conds):
    return library.status_lines({'gameid': 7, 'turn': 300, 'stats': {'conds': conds}}, props)


def test_blind_and_poisoned():
    out = lines({'blinded': ['status'], 'sick': ['status'], 'infravision': ['race']}, ['Blind', 'FoodPois'])
    assert [l.split()[1] for l in out] == ['blinded', 'foodpois'] and all(int(l.split()[2]) >= 1 for l in out)
    assert out == lines({'blinded': ['status'], 'sick': ['status'], 'infravision': ['race']}, ['Blind', 'FoodPois'])
    assert lines({'sick': ['status']}, ['TermIll'])[0].startswith('status ill ')


def test_items_blindness_is_theirs():
    assert lines({'blinded': ['status', 'item:b']}, ['Blind']) == []
    assert lines({'levitation': ['item:r']}, ['Lev']) == []
