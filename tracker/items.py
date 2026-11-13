"""Item-line and window-title grammar shared by the tty and curses window parsers.

Menu rows: tty 'a - text' / 'a + text' (selected) / 'a # text' (count given), win/tty/wintty.c
process_menu_window; curses ' a) text' / '<a> text' (selected), win/curses/cursdial.c:1135-1166;
curses perm_invent 'a) text' with the article stripped, win/curses/cursinvt.c:96-138; class
headers from invent.c let_to_name / names[] (objects.c def_oc_syms explanations)."""
import re

CLASS_HEADERS = {
    'Coins': '$', 'Weapons': ')', 'Armor': '[', 'Rings': '=', 'Amulets': '"', 'Tools': '(',
    'Comestibles': '%', 'Potions': '!', 'Scrolls': '?', 'Spellbooks': '+', 'Wands': '/',
    'Gems/Stones': '*', 'Gems': '*', 'Boulders/Statues': '`', 'Iron Balls': '0', 'Chains': '_',
    'Venoms': '.', 'Strange coins': '$', 'Illegal objects': ']',
    'Miscellaneous': '-',  # getobj menus with a hands/fingers/nothing choice (invent.c display_pickinv xtra_choice)
}
_HEADER = re.compile(r'^(%s)(?:\s+\(\'.\'\))?\s*$' % '|'.join(re.escape(k) for k in sorted(CLASS_HEADERS, key=len, reverse=True)))
# any printable accelerator ('-' bare hands, ':' look inside, digits in long menus); the selector column is fixed
_TTY_ITEM = re.compile(r'^([!-~]) ([-+#]) (.*)$')
_CUR_ITEM = re.compile(r'^\s?([!-~])\) (.*)$')
_CUR_SEL = re.compile(r'^<([!-~])> (.*)$')
_DISCO = re.compile(r'^\s*(\* )?[a-zA-Z][^()]* \([^()]+\)$')


def header_class(line):
    m = _HEADER.match(line.strip())
    return CLASS_HEADERS[m.group(1)] if m else None


def tty_item(line):
    """'a - text' -> (letter, text, selected) or None."""
    m = _TTY_ITEM.match(line)
    if not m:
        return None
    return m.group(1), m.group(3).rstrip(), m.group(2) != '-'


def curses_item(line):
    """' a) text' / '<a> text' -> (letter, text, selected) or None."""
    m = _CUR_ITEM.match(line)
    if m:
        return m.group(1), m.group(2).rstrip(), False
    m = _CUR_SEL.match(line.lstrip())
    if m:
        return m.group(1), m.group(2).rstrip(), True
    return None


# window title -> kind (first matching prefix wins); titles from pickup.c, invent.c, o_init.c,
# spell.c, weapon.c, cmd.c (enlightenment), end.c (disclosure), do_name.c, dokick.c, lock.c
_KINDS = [
    ('Pick up what?', 'pickup'), ('Pick an object', 'pickup'), ('What would you like to pick up?', 'pickup'),
    ('Things that are here:', 'here'), ('Things that you feel here:', 'here'), ('There is ', 'here'),
    ('There are ', 'here'), ('Things that are buried here:', 'here'), ('Contents of ', 'contents'),
    ('Take out what?', 'take_out'), ('Take out what type of objects?', 'take_out'),
    ('Put in what?', 'put_in'), ('Put in what type of objects?', 'put_in'),
    ('Do what with ', 'container'), ('What would you like to drop?', 'drop'), ('Drop what type of items?', 'drop'),
    ('What would you like to identify', 'identify'), ('What would you like to ', 'select'),
    ('What do you want to ', 'select'), ('Which ', 'select'), ('Choose which spell to cast', 'spells'),
    ('Currently known spells', 'spells'), ('Discoveries', 'discoveries'), ('Pick a skill to advance:', 'enhance'),
    ('Current skills:', 'enhance'), ('Background:', 'attributes'), ('Basics:', 'attributes'),
    ('Current Characteristics:', 'attributes'), ('Current Status:', 'attributes'),
    ('Current Attributes:', 'attributes'), ('Final Attributes:', 'attributes'), ('Final Characteristics:', 'attributes'),
    ('Final Status:', 'attributes'), ('Voluntary challenges:', 'conduct'), ('Vanquished creatures:', 'vanquished'),
    ('Genocided species:', 'genocided'), ('Extinct species:', 'genocided'), ('Genocided or extinct species:', 'genocided'),
    ('The Dungeons of Doom', 'overview'), ('Dungeon overview', 'overview'), ('Pick a role', 'pregame'),
    ('Pick a race', 'pregame'), ('Pick a gender', 'pregame'), ('Pick an alignment', 'pregame'),
    ('Is this ok?', 'pregame'), ('Select an inventory slot letter', 'select'), ('Weapon Skills:', 'enhance'),
    ('Inventory:', 'inventory'), ('Your inventory', 'inventory'), ('What do you want to adjust', 'select'),
    ('Extended Commands', 'other'), ('Message History', 'prevmsg'), ('Other things that are here:', 'here'),
]


def window_kind(title, items, n_lines):
    """Classify a window from its first line and contents."""
    t = (title or '').strip()
    if t.endswith("'s attributes:") or t.endswith("'s attributes"):
        return 'attributes'  # ^X / end-of-game disclosure (cmd.c enlightenment, 'Name's attributes:')
    if t.endswith((' possessions:', ' armament:')):
        return 'minvent'  # a monster's inventory (invent.c display_minventory: probing, stethoscope on a steed)
    if items is not None and sum(1 for it in items if it.get('line', '').strip() == '---') >= 2:
        return 'prevmsg'  # curses ^P message history menu, '---' between turns (cursmesg.c curses_prev_mesg)
    for prefix, kind in _KINDS:
        if t.startswith(prefix):
            return kind
    lines = [it['line'] for it in items or () if it.get('line', '').strip()]
    if lines and sum(1 for x in lines if _DISCO.match(x)) >= 0.6 * len(lines):
        return 'discoveries'  # a later page of the '\\' list (o_init.c:428-460): '* name (appearance)'
    if items and any(it.get('letter') for it in items) and any(it.get('cls') for it in items):
        if not t or header_class(t):
            return 'inventory'
        return 'other'  # a titled list that is not a question about the hero's inventory: never read as one
    if items and any(it.get('letter') for it in items):
        return 'menu'
    return 'text'
