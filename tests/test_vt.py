"""The terminal emulator (tracker/src/vt.c): cursor movement, erasing, scroll regions, character sets, colours, the alternate
screen, escapes split across writes, UTF-8, and the frame decoding of a recording."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.binding import ATTR_BOLD, ATTR_DEC, ATTR_REV, COL_DEFAULT, Terminal, decode, process  # noqa: E402


def term(data, rows=6, cols=10, utf8=False):
    t = Terminal(rows, cols, utf8)
    t.feed(data)
    return t


def lines(t):
    return [s.rstrip() for s in t.text()]


def test_print_and_deferred_wrap():
    t = term(b'0123456789')
    assert t.cursor()['col'] == 9 and t.cursor()['wrapnext'] == 1
    t.feed(b'A')
    assert lines(t)[:2] == ['0123456789', 'A']


def test_autowrap_off_overwrites_last_column():
    t = term(b'\x1b[?7l0123456789AB')
    assert lines(t)[0] == '012345678B'


def test_cup_erase_and_ech():
    t = term(b'abcdefghij\x1b[1;3H\x1b[2X\x1b[1;8H\x1b[K')
    assert lines(t)[0] == 'ab  efg'


def test_dch_ich():
    t = term(b'abcdef\x1b[1;2H\x1b[2P')
    assert lines(t)[0] == 'adef'
    t.feed(b'\x1b[1;2H\x1b[2@XY')
    assert lines(t)[0] == 'aXYdef'


def test_scroll_region_su_sd_ri():
    t = term(b'\x1b[1;1Hr0\x1b[2;1Hr1\x1b[3;1Hr2\x1b[4;1Hr3\x1b[5;1Hr4\x1b[2;4r\x1b[S')
    assert lines(t)[:5] == ['r0', 'r2', 'r3', '', 'r4']
    t.feed(b'\x1b[T')
    assert lines(t)[:5] == ['r0', '', 'r2', 'r3', 'r4']
    t.feed(b'\x1b[2;1H\x1bM')
    assert lines(t)[:5] == ['r0', '', '', 'r2', 'r4']
    t.feed(b'\x1b[4;1H\n')
    assert lines(t)[:5] == ['r0', '', 'r2', '', 'r4']


def test_il_dl_inside_region_only():
    t = term(b'\x1b[1;1Ha\x1b[2;1Hb\x1b[3;1Hc\x1b[4;1Hd\x1b[2;3r\x1b[2;1H\x1b[M')
    assert lines(t)[:4] == ['a', 'c', '', 'd']
    t.feed(b'\x1b[4;1H\x1b[L')
    assert lines(t)[:4] == ['a', 'c', '', 'd']


def test_charsets_dec_flag_only_for_graphics_range():
    t = term(b'\x1b(0lqk@1\x1b(Bq\x0e x\x0f')
    ch, at, _, _ = t.snapshot()
    assert ch[0, :7].tobytes() == b'lqk@1q '
    assert [bool(a & ATTR_DEC) for a in at[0, :6]] == [True, True, True, False, False, False]
    t.feed(b'\x1b)0\x0ex\x0f')
    ch, at, _, _ = t.snapshot()
    assert not at[0, 7] & ATTR_DEC and ch[0, 8] == ord('x') and at[0, 8] & ATTR_DEC


def test_sgr_8_and_256_colours():
    t = term(b'\x1b[0;1;31mA\x1b[0mB\x1b[38;5;17mC\x1b[38;5;9;48;5;4mD\x1b[7mE\x1b[39;49m\x1b[27mF')
    ch, at, fg, bg = t.snapshot()
    assert list(fg[0, :6]) == [1, COL_DEFAULT, 17, 9, 9, COL_DEFAULT]
    assert at[0, 0] & ATTR_BOLD and not at[0, 1] & ATTR_BOLD and at[0, 4] & ATTR_REV
    assert bg[0, 3] == 4 and bg[0, 5] == COL_DEFAULT


def test_osc_and_unknown_sequences_are_swallowed():
    t = term(b'\x1b]4;10;rgb:00/FF/00\x1b\\a\x1b]0;title\x07b\x1b[>c\x1b=\x1b>c\x1b[?1h\x1b[?12l')
    assert lines(t)[0] == 'abc'


def test_alt_screen_save_restore():
    t = term(b'main\x1b[?1049h\x1b[Halt')
    assert lines(t)[0] == 'alt'
    t.feed(b'\x1b[?1049l')
    assert lines(t)[0] == 'main' and t.cursor()['col'] == 4


def test_split_escape_across_feeds():
    t = term(b'\x1b[2')
    t.feed(b';3Hx\x1b')
    t.feed(b'[1mY')
    ch, at, _, _ = t.snapshot()
    assert chr(ch[1, 2]) == 'x' and chr(ch[1, 3]) == 'Y' and at[1, 3] & ATTR_BOLD


def test_utf8_folding():
    t = term('┌─┐·▒A≡'.encode(), utf8=True)
    ch, at, _, _ = t.snapshot()
    assert ch[0, :5].tobytes() == b'lqk~a' and all(at[0, :5] & ATTR_DEC)
    assert ch[0, 5] == ord('A') and ch[0, 6] == 0xF0


def test_decode_settled_frames_and_size(tmp_path):
    recs = [(100, 0, b'\x1b[?1049h\x1b[1;35r\x1b[1;1Hhello'), (100, 1000, b'\x1b[35;140H!'),
            (101, 0, b'\x1b[2;1Hworld')]
    raw = b''.join(struct.pack('<iiI', s, u, len(d)) + d for s, u, d in recs)
    m = process(raw).meta
    rows, cols = m['rows'], m['cols']
    assert (rows, cols) == (35, 140)
    fr = decode(raw, rows, cols)
    assert len(fr) == 2 and list(fr.rec) == [1, 2]
    assert fr.text(1)[1].rstrip() == 'world'
    fa = decode(raw, rows, cols, mode='all')
    assert len(fa) == 3 and fa.t[1] == 100 * 10**6 + 1000
