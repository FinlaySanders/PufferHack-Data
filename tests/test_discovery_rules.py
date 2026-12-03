"""build_discovery.py's guards on a learned rule: a message that showed the discovered type's own name or look is no rule for it."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('build_discovery', os.path.join(ROOT, 'nethack/tools/build_discovery.py'))
bd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bd)
DWARVISH_CLOAK, MIRROR, ENCHANT_WEAPON = 120, 205, 303


def names_in(text):
    return {x.group(0) for rx in (bd.ARM_RX, bd.WEP_RX, bd.OBJ_RX) for x in rx.finditer(text)}


def test_sale_message_names_the_type_and_is_no_rule():
    # the template stands for any sale, so without the guard every sale would discover the cloak (1,500 replays: 11 cloaks, 7 mirrors)
    assert bd.regex(bd.template('A dwarvish cloak; you sold it for 8 gold pieces.')) == r'^A .+; you sold it for \d+ .+ pieces\.$'
    assert bd.names_type(names_in('A dwarvish cloak; you sold it for 8 gold pieces.'), DWARVISH_CLOAK)
    assert bd.names_type(names_in('Pakka Pakka offers 12 gold pieces for your hooded cloak.'), DWARVISH_CLOAK)
    assert bd.names_type(names_in('A mirror; you sold it for 7 gold pieces.'), MIRROR)
    assert not bd.names_type(names_in('A mirror; you sold it for 7 gold pieces.'), DWARVISH_CLOAK)


def test_an_item_named_in_a_message_about_another_type_is_still_a_rule():
    assert not bd.names_type(names_in('Your long sword glows blue for a moment.'), ENCHANT_WEAPON)
    assert not bd.names_type(set(), ENCHANT_WEAPON)
