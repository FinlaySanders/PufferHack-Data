"""Frame layer tests: synthetic streams for the message/status/window rules, and spot checks on the 9 local NAO
ttyrecs (frames identified by index in the default settled decoding, gap 5 ms)."""
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tracker.binding import process, split_parts, status  # noqa: E402

REC = os.path.join(ROOT, 'tests/data/human/recordings/')
T0 = 1600000000


def ttyrec(chunks):
    """[(seconds offset, bytes)] -> ttyrec v1 bytes"""
    out = b''
    for k, (dt, data) in enumerate(chunks):
        sec = T0 + int(dt)
        usec = int(round((dt - int(dt)) * 1e6))
        out += struct.pack('<iiI', sec, usec, len(data)) + data
    return out


STATUS = (b'\x1b[23;1HAgent the Stripling            St:16 Dx:12 Co:18 In:9 Wi:10 Ch:7 Lawful'
          b'\x1b[24;1HDlvl:1 $:0 HP:14(14) Pw:1(1) AC:6 Xp:1/0 T:%d\x1b[K')


def tty_game(pages):
    """a 24x80 tty stream: each item (dt, bytes written to the message line)"""
    ch = [(0.0, b'\x1b[2J\x1b[H' + (STATUS % 1) + b'\x1b[24;79H')]
    for i, (dt, b) in enumerate(pages):
        ch.append((dt, b + (STATUS % (i + 2))))
    ch.append((dt + 1, b'\x1b[24;79H'))
    return ttyrec(ch)


def msgs(g):
    return [m['text'] for m in g.messages]


# ---------------------------------------------------------------- status

def test_status_tty_curses_and_polymorph():
    d = status(['[ValkGDQ the Fighter           ] St:18/03 Dx:12 Co:18 In:9 Wi:10 Ch:7 Lawful 112',
                 'Dlvl:5  $:276  HP:81(81)  Pw:13(13)  AC:1  Xp:8/1523  T:6285  Satiated Blin+'])
    assert (d['title'], d['st_raw'], d['score'], d['depth'], d['gold'], d['xl'], d['exp'], d['turn']) == \
        ('ValkGDQ the Fighter', 21, 112, 5, 276, 8, 1523, 6285)
    assert d['hunger'] == 'Satiated' and d['conds'] == ['Blind'] and d['cond_more']
    d = status(['PR the Master Mind Flayer  St:25 Dx:13 Co:14 In:19 Wi:9 Ch:12  Chaotic',
                 'Astral Plane $:260 HP:55(56) Pw:126(126) AC:-40 HD:13 T:9666  Satiated Fly'])
    assert (d['st_raw'], d['hd'], d['ac'], d['dungeon'], d['conds']) == (125, 13, -40, 'endgame', ['Fly'])
    d = status(['Agent the Rhizotomist St:9 Dx:17 Co:9 In:9 Wi:8 Ch:12', 'Neutral $:1889 HP:13(13) Pw:4(4) AC:8 Xp:1/0 Hungry Brd',
                 'Dl:1 T:1 Stun Cf'])
    assert (d['align'], d['depth'], d['turn'], d['enc'], d['conds']) == ('Neutral', 1, 1, 'Burdened', ['Stun', 'Conf'])
    d = status(['Agent the Rhizotomist St:9 Dx:17 Co:9 In:9 Wi:8 Ch:12 Neutral', 'Home 3 $:0 HP:13(13) Pw:4(4) AC:8 Exp:1'])
    assert d['home'] == 3 and 'depth' not in d and d['xl'] == 1 and 'exp' not in d


def test_status_edge_cut_drops_partial_last_token():
    l1 = '[Wizard the Medica ossium      ] St:9 Dx:8 Co:12 In:14 Wi:15 Ch:17 Neutral S:83'
    d = status([l1, 'Dlvl:1 $:0 HP:96(96) Pw:131(131) AC:8 Xp:15/160000 T:1'], edge=[True, False])
    assert 'score' not in d and d['align'] == 'Neutral' and d['edge_cut']
    d = status(['[Wizard the Candidate          ] St:18/01 Dx:11 Co:14 In:11 Wi:12 Ch:11 Neutral', 'Dlvl:1 $:0 HP:9(9) Pw:1(1) AC:9 Xp:1/0 T:1'],
                edge=[True, False])
    assert d['align'] == 'Neutral'


# ---------------------------------------------------------------- message parts

def test_split_parts_joins_single_messages():
    assert split_parts('You are lucky!  Full moon tonight.') == ['You are lucky!  Full moon tonight.']
    assert split_parts('Oops!  The gremlin corpse drops to the floor!  You hit it.') == \
        ['Oops!  The gremlin corpse drops to the floor!', 'You hit it.']
    assert split_parts('The voice of Moloch booms:   "Thou art arrogant, mortal."') == \
        ['The voice of Moloch booms:', '"Thou art arrogant, mortal."']
    assert split_parts('"Doth pain excite thee?  Wouldst thou prefer the whip?"') == \
        ['"Doth pain excite thee?  Wouldst thou prefer the whip?"']
    assert split_parts('You steal:  q - a puce potion.') == ['You steal:  q - a puce potion.']


def test_split_parts_takes_cp437_screen_characters():
    # an engrave prompt echoing an agent's 8-bit keys (groundtruth_rules g000763 turn 5514): screen byte 0xF0 shows as U+2261
    t = 'What do you want to write in the dust here? 20sH20s≡y'
    assert split_parts(t) == [t]
    assert split_parts('Café au lait.  You hit it.') == ['Café au lait.', 'You hit it.']
    assert split_parts('You read: "|    n".  You hit it.') == ['You read: "|    n".', 'You hit it.']
    assert split_parts('Mmm, tripe... not bad!  You finish eating the tripe ration.') == \
        ['Mmm, tripe... not bad!', 'You finish eating the tripe ration.']


# ---------------------------------------------------------------- tty message stream

def test_tty_pages_appends_repeats_and_more():
    data = tty_game([
        (1.0, b'\x1b[HYou kill the newt!\x1b[K'),
        (2.0, b'\x1b[1;20H  You see here a newt corpse.'),           # appended on the same line
        (3.0, b'\x1b[HThis door is locked.\x1b[K'),
        (4.0, b'\x1b[H\x1b[K\x1b[HThis door is locked.\x1b[K'),           # same text, new page (written from column 0)
        (5.0, b'\x1b[HYou descend the stairs.--More--'),
        (6.0, b'\x1b[H\x1b[K'),
    ])
    g = process(data)
    assert msgs(g) == ['You kill the newt!', 'You see here a newt corpse.', 'This door is locked.', 'This door is locked.',
                       'You descend the stairs.']
    assert g.messages[-1]['more'] and not g.messages[0]['more']
    assert [m['turn'] for m in g.messages] == [2, 3, 4, 5, 6]


def test_tty_getlin_answer_is_one_message():
    # each typed key is echoed at the end of the prompt (topl.c hooked_tty_getlin), not from column 0
    ch = [(0.0, b'\x1b[2J\x1b[H' + (STATUS % 1)), (1.0, b'\x1b[HCall a scroll labeled FOO: \x1b[K')]
    col = 28
    for k, key in enumerate([b'i', b'd', b'\x08 \x08', b'x']):
        ch.append((1.0 + 0.5 * (k + 1), b'\x1b[1;%dH' % col + key))
        col += -1 if key.startswith(b'\x08') else 1
    ch += [(4.0, b'\x1b[H\x1b[K' + (STATUS % 2)), (5.0, b'\x1b[24;79H')]
    g = process(ttyrec(ch))
    assert msgs(g) == ['Call a scroll labeled FOO: ix'] and g.messages[0].get('typed')


def test_tty_eviction_capture_keeps_type_ahead_pages():
    # two pages replace each other inside one burst (no 5 ms gap): only the emulator's eviction snapshot sees the first
    data = tty_game([(1.0, b'\x1b[HThe gnu bites!--More--'), (1.0001, b'\x1b[HYou die...\x1b[K'), (2.0, b'\x1b[H\x1b[K')])
    assert msgs(process(data)) == ['The gnu bites!', 'You die...']
    assert msgs(process(data, capture=False)) == ['You die...']


def test_tty_menu_window_hides_message_line():
    menu = (b'\x1b[1;60H Pick up what?\x1b[K\x1b[2;60H\x1b[K\x1b[3;60H Weapons\x1b[K\x1b[4;60H a - a crude dagger\x1b[K'
            b'\x1b[5;60H b - 2 arrows\x1b[K\x1b[6;61H(end)\x1b[K')
    g = process(tty_game([(1.0, b'\x1b[HThere are several objects here.\x1b[K'), (2.0, menu), (3.0, b'\x1b[2J')]))
    w = [x for x in g.windows if x['kind'] == 'pickup'][0]
    assert [(i['letter'], i['text'], i['cls']) for i in w['items'] if 'letter' in i] == \
        [('a', 'a crude dagger', ')'), ('b', '2 arrows', ')')]
    assert msgs(g) == ['There are several objects here.']


# ---------------------------------------------------------------- engine recordings (groundtruth/corpus.py)

def test_engine_recording_in_naos_format(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, 'groundtruth'))
    import bz2
    import corpus
    recs = [(0, b'You hit it.--More--'), (1, b'\x1b'), (0, b'\x1b7You kill it!--More--'), (3, b' '), (0, b'\x1b8long\r'),
            (0, b'\nline\nnext'), (2, b'score'), (1, b'h'), (0, b'x')]
    src, dst = tmp_path / 'nle.ttyrec', tmp_path / 'out.ttyrec.bz2'
    src.write_bytes(b''.join(struct.pack('<iiIB', 0, 0, len(b), ch) + b for ch, b in recs))
    dur, at = corpus.nao(str(src), str(dst))
    data, i, out = bz2.open(dst).read(), 0, []
    while i < len(data):
        sec, usec, n = struct.unpack('<iiI', data[i:i + 12])
        out.append((round(sec - T0 + usec / 1e6, 4), data[i + 12:i + 12 + n]))
        i += 12 + n
    # output only; a key and the dismissal of a shown --More-- (channel 3) each a frame's gap; a bare line feed as a
    # terminal sends it, one split from its carriage return left alone
    assert out == [(0.0, b'\x1b[?1049h'), (0.0001, b'You hit it.--More--'), (0.2002, b'\x1b7You kill it!--More--'),
                   (0.4003, b'\x1b8long\r'), (0.4004, b'\nline\r\nnext'), (0.6005, b'x'), (0.8005, b'\x1b[?1049l')]
    # the time of the screen at each record's end in the engine's file: a key or a dismissal shows nothing new
    ends = [sum(13 + len(b) for _, b in recs[:k + 1]) for k in range(len(recs))]
    assert [round(at[e] / 1e6 - T0, 4) for e in ends] == [0.0001, 0.0001, 0.2002, 0.2002, 0.4003, 0.4004, 0.4004, 0.4004, 0.6005]


# ---------------------------------------------------------------- NAO games (tests/data)

def _game(name, cache={}):
    if name not in cache:
        p = REC + name + '.ttyrec.bz2'
        cache[name] = process(p)
    return cache[name]


def test_pr_tty_spot_checks():
    g = _game('PR-2020-10-24.03:48:31')
    assert g.meta['interface'] == 'tty'
    assert g.messages[0]['text'] == 'Hello PR, welcome to NetHack!  You are a chaotic male elven Wizard.'
    assert {'f': 6, 'event': 'new_game', 'turn': 1} in g.events
    inv = [w for w in g.windows if w['f'] == 7][0]
    assert inv['kind'] == 'inventory'
    assert [i['letter'] for i in inv['items'] if 'letter' in i] == list('abkjimlgfhdecn')
    assert inv['items'][1] == {'letter': 'a', 'text': 'a blessed +1 quarterstaff (weapon in hands)', 'sel': False, 'cls': ')'}
    assert g.frames['status_ok'][7] == 1  # the menu's (end) covers the right end of status line 1
    here = [w for w in g.windows if w['f'] == 605][0]
    assert here['kind'] == 'here' and [i['line'] for i in here['items']] == ['an angled poleaxe', '10 rocks']
    pick = [w for w in g.windows if w['f'] == 707][0]
    assert pick['kind'] == 'pickup' and [i['letter'] for i in pick['items'] if 'letter' in i] == ['a', 'b', 'c']
    st = [s for f, s, p in g.status if f <= 300][-1]
    assert (st['depth'], st['gold'], st['hp'], st['hpmax'], st['turn'], st['st'], st['align']) == (3, 15, 11, 11, 345, '9', 'Chaotic')
    m = [x for x in g.messages if x['f'] == 249][0]
    assert m['text'] == 'You descend the stairs.' and m['more']
    assert int(g.frames['turn'][-1]) == 3477


def test_valkgdq_curses_spot_checks():
    g = _game('ValkGDQ-2021-01-15.00:56:59')
    assert g.meta['interface'] == 'curses'
    st = [s for f, s, p in g.status if f <= 5000][-1]
    assert (st['turn'], st['hp'], st['xl'], st['exp'], st['st_raw'], st['align'], st['depth']) == (6285, 81, 8, 1523, 21, 'Lawful', 5)
    pn = [p for p in g.panels if p['f'] <= 5000][-1]
    items = {i['letter']: i['text'] for i in pn['items'] if 'letter' in i}
    assert items['a'] == 'blessed rustproof +4 Excalibur (weapon in hand)' and items['$'] == '276 gold pieces'
    here = [w for w in g.windows if w['f'] == 110][0]
    assert here['kind'] == 'here' and here['title'] == 'Things that are here:'
    assert [i['line'] for i in here['items']] == ['a kobold corpse', '10 darts']
    pick = [w for w in g.windows if w['f'] == 616][0]
    assert pick['kind'] == 'pickup' and [(i['letter'], i['text']) for i in pick['items'] if 'letter' in i] == \
        [('a', 'a scimitar'), ('b', 'an orcish helm'), ('c', 'a leather armor')]
    seq = [m['text'] for m in g.messages if 95 <= m['f'] <= 112]
    assert seq == ['Where do you want to travel to?', "(For instructions type a '?')", "Can't find dungeon feature '}'.",
                   'You descend the stairs.', 'What do you want to wield? [- ab or ?*]', 'You are already wielding that!',
                   'You kill the kobold!']  # 'staircase down' (getpos autodescribe, count window) is not a message
    # shown and unhighlighted between two frames (type-ahead ^M), kept because a bold row follows
    assert [m['text'] for m in g.messages if m['f'] == 28243][:2] == \
        ['The magic missile hits the Angel of Tyr.', "But it reflects from the Angel of Tyr's shield!"]
    tail = [m['text'] for m in g.messages[-6:]]
    assert tail[-2:] == ['You ascend to the status of Demigoddess...', 'Do you want your possessions identified? [ynq] (y)']
    assert int(g.frames['turn'][g.frames['turn'] >= 0][-1]) == 22756
    assert any(e['event'] == 'end' for e in g.events)


def test_stella_end_of_game_prompts_and_prevmsg():
    g = _game('StellaSchnella-2021-03-10.19:07:40')
    texts = [m['text'] for m in g.messages]
    for q in ('Do you want your possessions identified? [ynq] (y)', 'Do you want to see the dungeon overview? [ynq] (y)'):
        assert q in texts


@pytest.mark.parametrize('name,turns', [('StellaSchnella-2021-03-10.19:07:40', 6527), ('TouGDQ-2021-02-16.20:32:28', 22108),
                                        ('WizGDQ-2021-01-31.03:40:51', 15117), ('aoei-2021-03-14.19:12:06', 11813),
                                        ('aoei-2021-01-12.22:19:11', 7996), ('ValkGDQ-2021-01-16.04:05:45', 2332),
                                        ('ValkGDQ-2021-01-26.21:31:34', 8759)])
def test_turn_counter_monotone(name, turns):
    g = _game(name)
    tv = g.frames['turn'][g.frames['turn'] >= 0]
    assert int(tv[-1]) == turns and (tv[1:] >= tv[:-1]).all()
