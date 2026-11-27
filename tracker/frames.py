"""Frame layer of the tracker: ttyrec -> settled screens -> per-frame status, a message stream,
windows (menus, text windows, the curses perm_invent panel) and the turn counter. notes/frames.md.

    from tracker.frames import process
    g = process(path)            # a Game
    python -m tracker.frames FILE [--jsonl OUT[.gz]] [--print summary|messages|windows|status|panels] [--limit N]

Game
  frames    per settled frame, numpy int64 arrays: t (us), rec (ttyrec record), turn (last T: seen, -1 before any),
            turn_seen (T: on this frame, -1 if not shown), status_ok (0 none, 1 partly covered by a window, 2 full),
            win (index into windows, -1), more (--More-- / >> showing), kind (0 before the first status line,
            1 game, 2 after the game left the alternate screen), and st_raw dx co in wi ch hp hpmax pw pwmax ac xl
            exp hd gold depth score (-99999 = not shown)
  status    [(frame, dict, partial)] whenever the parsed bottom lines change (tracker/status.py parse)
  messages  [{f, t, turn, text, src: tty|curses|curses-dialog, more, page (tty), typed (a getlin answer is
            part of text), prompt (a question with a choice list)}] in order
  windows   [{kind, title, items, page, npages, term, box, f, f_last, t, turn}] one per distinct content;
            items: {letter, text, sel, cls[, cut]} | {header, cls} | {line}
  panels    curses perm_invent snapshots [{f, t, turn, items, full, width}] when the panel changes
  events    new_game | restore | layout | end;  meta: rows, cols, palette, utf8, interface, sec, snapshots

Interfaces: tty (all versions) and curses (3.6.2+); see notes/frames.md for the rules and source references.
"""
import json
import os
import re
import sys
import time

import numpy as np

from . import items as I
from . import status as S
from .ttyrec import ATTR_BOLD, ATTR_DEC, EV_ALT_OFF, _CP437, _DEC_LUT, ascii_chars, iter_frames

_HI = {i: _CP437[i - 128] for i in range(128, 256)}
_UNTOUCHED = 0xffff
DEC_l, DEC_k, DEC_m, DEC_j, DEC_q, DEC_x = (ord(c) for c in 'lkmjqx')


class Screen:
    """One settled frame with lazily decoded row text (DEC folded to ASCII, CP437 high bytes) and the emulator's
    per-row touch spans since the previous frame (tracker/vt.c TOUCH2)."""
    __slots__ = ('ch', 'at', 'rows', 'cols', 'cur', 'tmin', 'tmax', 'tscr', 'ev', 'smin', 'smax', '_rows', '_b')

    def __init__(self, ch, at, cur, tmin, tscr, tmax, ev=0):
        self.ch, self.at, self.cur, self.tmin, self.tscr, self.tmax, self.ev = ch, at, cur, tmin, tscr, tmax, ev
        self.smin = self.smax = None  # message-row spans since the last eviction snapshot (None: same as tmin/tmax)
        self.rows, self.cols = ch.shape
        self._rows = {}
        self._b = None

    def row(self, r):
        s = self._rows.get(r)
        if s is None:
            if self._b is None:
                self._b = np.where(self.at & ATTR_DEC, _DEC_LUT[self.ch], self.ch).tobytes()
            c = self.cols
            s = self._b[r * c:(r + 1) * c].decode('latin-1')
            if not s.isascii():
                s = s.translate(_HI)
            self._rows[r] = s
        return s

    def span(self, r, c0, c1=None):
        return self.row(r)[c0:c1]

    def rows_with(self, needles):
        """Rows whose text contains one of the ASCII needles, in order. Exact on the raw (DEC-folded) bytes: the high-byte
        translation (_HI) never produces ASCII, so an ASCII needle in a row's text is the same needle in its bytes."""
        if self._b is None:
            self._b = np.where(self.at & ATTR_DEC, _DEC_LUT[self.ch], self.ch).tobytes()
        b, c, out = self._b, self.cols, set()
        for nd in needles:
            p = b.find(nd)
            while p != -1:
                if p // c == (p + len(nd) - 1) // c:
                    out.add(p // c)
                p = b.find(nd, p + 1)
        return sorted(out)

    def touched(self, r0, r1, c0=0, c1=None, msg=False):
        """Any cell of rows [r0, r1) x columns [c0, c1) written, erased or scrolled since the previous frame (msg: since
        the previous frame or eviction snapshot, for the message window)."""
        if c1 is None:
            c1 = self.cols
        lo, hi = (self.smin, self.smax) if msg and self.smin is not None else (self.tmin, self.tmax)
        return bool(((lo[r0:r1] < c1) & (hi[r0:r1] > c0)).any())

    def msg_tmin(self, r):
        return int(self.smin[r] if self.smin is not None else self.tmin[r])

    def bold(self, r, c0, c1):
        return (self.at[r, c0:c1] & ATTR_BOLD) != 0


# ---------------------------------------------------------------- curses boxes

def find_boxes(ch, at, rows=None, known=()):
    """Bordered boxes (top, left, bottom, right), inclusive, whose top-left DEC 'l' lies in `rows` (corners in
    `known`, a set of (row, col), are skipped)."""
    if rows is None:
        cand = np.argwhere((ch == DEC_l) & ((at & ATTR_DEC) != 0))
    else:
        rows = np.asarray(rows)
        sub = np.argwhere((ch[rows] == DEC_l) & ((at[rows] & ATTR_DEC) != 0))
        cand = np.stack([rows[sub[:, 0]], sub[:, 1]], 1) if len(sub) else sub
    out = []
    if not len(cand):
        return out
    dec = (at & ATTR_DEC) != 0
    R, C = ch.shape
    for r, c in cand.tolist():
        if (r, c) in known:
            continue
        if c + 1 >= C or r + 1 >= R:
            continue
        top = dec[r, c + 1:] & (ch[r, c + 1:] == DEC_q)
        nz = np.flatnonzero(~top)
        if not len(nz):
            continue
        right = c + 1 + int(nz[0])
        if not (dec[r, right] and ch[r, right] == DEC_k):
            continue
        side = dec[r + 1:, c] & (ch[r + 1:, c] == DEC_x)
        nz = np.flatnonzero(~side)
        if not len(nz):
            continue
        bot = r + 1 + int(nz[0])
        if not (dec[bot, c] and ch[bot, c] == DEC_m and dec[bot, right] and ch[bot, right] == DEC_j):
            continue
        out.append((r, c, bot, right))
    return out


def box_ok(ch, at, b, corners=4):
    t, l, bt, r = b
    ok = 0
    for rr, cc, want in ((t, l, DEC_l), (t, r, DEC_k), (bt, l, DEC_m), (bt, r, DEC_j)):
        if at[rr, cc] & ATTR_DEC and ch[rr, cc] == want:
            ok += 1
    return ok >= corners


_SIDEBAR_HP = re.compile(r'(Hit Points|Hitpoints)\s*:')


class CursesLayout:
    """The permanent curses windows: msg, map, status, inv (boxes or None)."""

    def __init__(self, scr, boxes):
        self.msg = self.map = self.status = self.inv = None
        rest = []
        for b in boxes:
            t, l, bt, r = b
            if self.status is None and (bt - t - 1 <= 4 and any('HP:' in scr.span(rr, l + 1, r) for rr in range(t + 1, bt))
                                        or any(_SIDEBAR_HP.search(scr.span(rr, l + 1, r)) for rr in range(t + 1, bt))):
                self.status = b  # horizontal status lines, or a vertical sidebar (status.py sidebar_lines)
            else:
                rest.append(b)
        # the map window is capped at ROWNO x COLNO (curswins.c): a perm_invent panel on a big terminal can be larger;
        # on a terminal under ~30 rows the map is shorter and the message window minimal
        wide = [b for b in rest if b[3] - b[1] - 1 >= 79]
        big = [b for b in wide if b[2] - b[0] - 1 >= 21]
        if big:
            self.map = min(big, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        elif wide and max(b[2] - b[0] - 1 for b in wide) >= 10:
            self.map = max(wide, key=lambda b: b[2] - b[0])
        if self.map is not None:
            rest.remove(self.map)
        m = self.map
        # windows above/below the map spanning its width: the message window (above by default, align_message), and,
        # when no box shows HP: (a redrawn status window can be empty for a frame), the status window below it
        span = [b for b in rest if m is not None and b[3] - b[1] - 1 >= 40 and b[2] - b[0] - 1 >= 1
                and b[1] <= m[1] + 1 and b[3] >= m[3] - 1 and (b[2] <= m[0] or b[0] >= m[2])]
        above = [b for b in span if b[2] <= m[0]]
        below = [b for b in span if b[0] >= m[2]]
        if span:
            self.msg = (above or below)[-1 if above else 0]
            if self.status is None:
                st = [b for b in below if b != self.msg and b[2] - b[0] - 1 <= 4]
                self.status = st[0] if st else None
        if self.msg is None and m is not None:
            # align_message left/right: a side window holding text that is not an inventory listing
            for b in rest:
                t, l, bt, r = b
                if b != self.status and bt - t - 1 >= 8 and (l > m[3] or r < m[1]):
                    lines = [scr.span(rr, l + 1, r).strip() for rr in range(t + 1, bt)]
                    if any(lines) and not any(I.header_class(x) or I.curses_item(x) for x in lines if x):
                        self.msg = b
                        break
        for b in rest:
            t, l, bt, r = b
            if b in (self.msg, self.status):
                continue
            if m is not None and self.inv is None and bt - t - 1 >= 8 and (l > m[3] or r < m[1]):
                self.inv = b
        self.boxes = {b for b in (self.msg, self.map, self.status, self.inv) if b is not None}

    def valid(self):
        return self.map is not None and self.status is not None

    def key(self):
        return (self.msg, self.map, self.status, self.inv)


# ---------------------------------------------------------------- windows

_TERM = re.compile(r'(--More--|\(end\)|\((\d+) of (\d+)\))\s*$')
_PAGE = re.compile(r'(?:<=)?\s*\(Page (\d+) of (\d+)\)\s*(?:=>)?\s*$')


def _items_from_lines(lines, curses, width=None):
    """Menu/text-window lines -> list of item dicts {letter, text, sel, cls[, cut]} and plain text lines. cut: the line
    reaches the window edge (width), so its text may be truncated (tty menus at the terminal edge, curses perm_invent
    entries cut at the panel width, cursinvt.c:136)."""
    out = []
    cls = None
    for ln in lines:
        cut = width is not None and len(ln) >= width - 1  # a cut that lands after a space leaves one trailing blank
        if not ln.strip():
            continue
        h = I.header_class(ln)
        if h is not None:
            cls = h
            out.append({'header': ln.strip(), 'cls': h})
            continue
        it = I.curses_item(ln) if curses else I.tty_item(ln)
        if it:
            out.append({'letter': it[0], 'text': it[1], 'sel': it[2], 'cls': cls})
            if cut:
                out[-1]['cut'] = True
        elif curses and out and 'letter' in out[-1] and ln.startswith('    ') and ln.strip():
            out[-1]['text'] += ' ' + ln.strip()  # wrapped entry (cursdial.c:1196-1210)
        else:
            out.append({'line': ln.rstrip()})
    return out


def tty_window(scr):
    """A tty menu/text window on screen: dict(top, col, bottom, term, page, npages, lines, width) or None.
    Message-line '--More--' (attached to text on rows 0-3) is not a window."""
    for r in scr.rows_with((b'--More--', b'(end)', b' of ')):
        s = scr.row(r)
        if '--More--' not in s and '(end)' not in s and ' of ' not in s:
            continue
        st = s.rstrip()
        m = _TERM.search(st)
        if not m:
            continue
        c = m.start(1)
        if c > 0 and st[c - 1] != ' ':
            continue  # 'text--More--': message line
        if c == 0 and 1 <= r <= 3 and len(scr.row(r - 1).rstrip()) >= scr.cols - 9:
            continue  # message wrapped, then --More-- on its own row (topl.c more())
        top = 0
        lines = []
        for rr in range(top, r):
            t = scr.row(rr)
            lines.append(t[c:].rstrip() if c > 0 else t.rstrip())
        if c > 0:
            # overlay: column c-1 is the blank the window prints before each line
            blanks = sum(1 for rr in range(top, r) if scr.row(rr)[c - 1] == ' ')
            if blanks < max(1, (r - top) * 0.8):
                continue
        page = npages = None
        if m.group(2):
            page, npages = int(m.group(2)), int(m.group(3))
        return {'top': top, 'col': c, 'bottom': r, 'term': m.group(1) if not m.group(2) else 'page',
                'page': page, 'npages': npages, 'lines': lines, 'width': scr.cols - c - 1}  # menu rows stop at CO-1
    return None


def curses_window(scr, box):
    """Contents of a curses popup box."""
    t, l, bt, r = box
    lines = [scr.span(rr, l + 1, r).rstrip() for rr in range(t + 1, bt)]
    page = npages = None
    if lines:
        m = _PAGE.search(lines[-1])
        if m:
            page, npages = int(m.group(1)), int(m.group(2))
            lines = lines[:-1]
    return {'top': t, 'col': l, 'bottom': bt, 'right': r, 'term': 'box', 'page': page, 'npages': npages, 'lines': lines,
            'width': r - l - 1}


def window_record(w, curses):
    lines = w['lines']
    title_lines = []
    body = lines
    if curses:
        # a menu prompt (possibly wrapped) is followed by a blank line before the entries (cursdial.c:1118-1127); a text
        # window has no prompt, its first line is the title
        if lines and lines[0].strip() and not I.curses_item(lines[0]) and not I.header_class(lines[0]):
            k = 0
            while k < len(lines) and lines[k].strip() and not I.curses_item(lines[k]) and not I.header_class(lines[k]):
                k += 1
            if k < len(lines) and k <= 3 and not lines[k].strip() and any(x.strip() for x in lines[k:]):
                title_lines, body = lines[:k], lines[k:]
            else:
                title_lines, body = lines[:1], lines[1:]
    else:
        if lines and lines[0].strip() and not I.tty_item(lines[0]) and not I.header_class(lines[0]):
            title_lines, body = lines[:1], lines[1:]
    title = ' '.join(x.strip() for x in title_lines)
    if curses and len([x for x in lines if x.strip()]) <= 3 and _CHOICES.search(' '.join(x.strip() for x in lines)):
        # a yn prompt in a popup (curses_character_input_dialog with popup_dialog, cursdial.c:270-285, and the end-of-game
        # disclosure questions)
        return {'kind': 'dialog', 'title': ' '.join(x.strip() for x in lines if x.strip()), 'items': [], 'page': None,
                'npages': None, 'term': w['term'], 'box': (w['top'], w['col'], w['bottom'], w.get('right'))}
    its = _items_from_lines(body, curses, w.get('width'))
    kind = I.window_kind(title, its, len(lines))
    if kind == 'text' and title.startswith('Things'):
        kind = 'here'
    return {'kind': kind, 'title': title, 'items': its, 'page': w['page'], 'npages': w['npages'],
            'term': w['term'], 'box': (w['top'], w['col'], w['bottom'], w.get('right'))}


# ---------------------------------------------------------------- messages

_CHOICES = re.compile(r'\[[^\]]*\](?: \(.\))?\s*$')  # yn_function choice list, topl.c tty_yn_function
_WELCOME = re.compile(r'(?:Hello|Salutations|Welcome|Aloha|Greetings|Velkommen|Konnichi wa|Ahoy)\s.*?welcome( back)? to NetHack!')


class _Page:
    __slots__ = ('id', 'f', 't', 'turn', 'text', 'first', 'parts', 'more', 'edits', 'src', 'snap')

    def __init__(self, pid, f, t, turn, text, src):
        self.id, self.f, self.t, self.turn, self.src = pid, f, t, turn, src
        self.snap = False
        self.text = self.first = text
        # tty_yn_function shows --More-- for any pending message before its prompt (topl.c), so a page that ends in a
        # choice list '[..]' is one prompt, whatever two-space breaks its query has
        if src == 'tty' and _CHOICES.search(text):
            self.parts = [(text, f, t, turn)]
        else:
            self.parts = [(p, f, t, turn) for p in split_parts(text)]
        self.more, self.edits = False, 0


_CONT = []  # (punctuation, fragment): '<...><punct>  <fragment>...' is one composed message


def _load_joins():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'joins.json')
    try:
        js = json.load(open(path))
    except OSError:
        return None, {}
    ents = []
    for e in js:
        if 'cont' in e:
            _CONT.append((e['punct'], e['cont']))
            continue
        if e.get('lit_first', 0) < 4 or e.get('lit', 0) < 10:
            continue  # mostly %s conversions ('%s, %s!  %s.'): too generic to decide a join
        ents.append((re.compile(e['first']), re.compile(e['rx']), e['n'], _lit_prefix(e['first'])))
    first = re.compile('|'.join('(?:%s)' % f.pattern for f, _, _, _ in ents)) if ents else None
    buckets = {}
    for f, full, n, pre in ents:
        buckets.setdefault(pre[:3] if len(pre) >= 3 else '', []).append((f, full, n))
    return first, buckets


def _lit_prefix(rx):
    out = []
    i = 0
    while i < len(rx):
        c = rx[i]
        if c == '\\' and i + 1 < len(rx) and not rx[i + 1].isalnum():
            out.append(rx[i + 1])
            i += 2
        elif c in '.*+?()[]{}|^$\\':
            break
        else:
            out.append(c)
            i += 1
    return ''.join(out)


_JOIN_FIRST, _JOINS = _load_joins()
_NONE = []
_INVLINE = re.compile(r'[a-zA-Z$#] - \S')
_WORDY = re.compile(r'[A-Za-z]{2}|^[A-Za-z0-9"\'(\[]')
_SEP = re.compile(r'(?<=\S)  ')  # the two spaces after a message (a message may itself end in a space)


def split_parts(text):
    """Two-space separated parts of a page/line (topl.c:257-262 and cursmesg.c:135-140 join messages with "  "),
    keeping as one message: quoted speech and read-out text (verbalize "%s", 'You read: "..."'), and parts that match a
    source format with an internal two-space break (tracker/joins.json from tools/build_joins.py, e.g. allmain.c:49
    "You are lucky!  Full moon tonight.")."""
    raw = _SEP.split(text.strip())
    if len(raw) < 2:
        return [x.strip() for x in raw if x.strip()]
    parts = []
    for p in raw:
        if parts and parts[-1].count('"') % 2 == 1:
            parts[-1] += '  ' + p
        else:
            parts.append(p)
    parts = [p for p in parts if p.strip()]
    # prinv with a prefix: '<prefix>: x - item.' (invent.c:2440-2447, e.g. "You steal: " + " " + xprname)
    k = 1
    while k < len(parts):
        if parts[k - 1].rstrip().endswith(':') and _INVLINE.match(parts[k].lstrip()):
            parts[k - 1:k + 1] = [parts[k - 1] + '  ' + parts[k]]
        else:
            k += 1
    k = 1
    while k < len(parts):
        nxt = parts[k].lstrip()
        if any(nxt.startswith(f) and parts[k - 1].rstrip().endswith(p) for p, f in _CONT):
            parts[k - 1:k + 1] = [parts[k - 1] + '  ' + parts[k]]
        else:
            k += 1
    if len(parts) < 2 or _JOIN_FIRST is None:
        return [p.strip() for p in parts]
    out, i = [], 0
    st = [p.strip() for p in parts]
    while i < len(parts):
        best = 1
        if i + 1 < len(parts) and _JOIN_FIRST.fullmatch(st[i]):
            for f, full, n in _JOINS.get(st[i][:3], _NONE) + _JOINS.get('', _NONE):
                if n > best and i + n <= len(parts) and f.fullmatch(st[i]) and full.fullmatch('  '.join(st[i:i + n])):
                    best = n
        out.append('  '.join(parts[i:i + best]).strip())
        i += best
    return out


class TtyMessages:
    """tty message line (row 0 + wrap rows) -> pages -> messages."""

    def __init__(self, out):
        self.out, self.page, self.npage = out, None, 0
        self.closed = []
        self.in_snapshot = False

    def drop_window_title(self, fi, title):
        """A window drawn from row 0 was caught mid-draw by an eviction snapshot: its first line is not a message."""
        t = title.strip()
        if not t:
            return
        def same(text):  # the title alone, or the title plus map cells the window had not yet cleared
            text = text.strip()
            return text == t or (text.startswith(t) and not re.search('[A-Za-z]{2}', text[len(t):]))

        if self.page is not None and self.page.snap and same(self.page.text):
            self.page = None
            return
        for p in self.closed[::-1]:
            if p.snap and same(p.text):
                ids = p.id
                self.out[:] = [m for m in self.out if not (m.get('page') == ids and m.get('src') == 'tty')]
                self.closed.remove(p)
                return

    def _close(self):
        p = self.page
        if p is None:
            return
        self.page = None
        self.closed.append(p)
        if len(self.closed) > 8:
            self.closed.pop(0)
        typed = p.edits > 0 and p.text != p.first
        for k, (txt, f, t, turn) in enumerate(p.parts):
            rec = {'f': f, 't': t, 'turn': turn, 'text': txt.strip(), 'page': p.id, 'more': p.more and k == len(p.parts) - 1,
                   'src': 'tty'}
            if typed and k == len(p.parts) - 1:
                rec['typed'] = True
            self.out.append(rec)

    def message_rows(self, scr):
        rows = [0]
        cols = scr.cols
        for r in range(1, 4):
            prev = scr.row(r - 1).rstrip()
            cur = scr.row(r)
            cs = cur.strip()
            if not cs or (cur[0] == ' ' and len(prev) != cols - 1):
                break
            if cs.startswith('--More--'):
                rows.append(r)  # more() moved to a new row (topl.c:212-216); the rest of that row is map
                break
            first = cs.split(' ')[0]
            if len(prev) != cols - 1 and not _WORDY.search(first) and not (
                    first.endswith(']') and prev.rfind('[') > prev.rfind(']')):  # the '?*]' of a choice list
                break  # map symbols, not text
            # update_topl breaks at the last space before CO-1 (topl.c:283-296): the next word did not fit
            if len(prev) + 1 + len(first.replace('--More--', '')) >= cols - 1 or len(prev) == cols - 1:
                rows.append(r)
            else:
                break
        return rows

    @staticmethod
    def row_text(scr, r):
        s = scr.row(r).rstrip()
        if r > 0 and s.startswith('--More--'):
            return '--More--'
        return s

    def update(self, fi, t, turn, scr, hidden):
        if hidden:
            self._close()
            return
        if not scr.touched(0, 4, msg=True) and self.page is not None:
            return
        if scr.row(0)[:1] == ' ':
            self._close()  # pages start in column 0 (topl.c redotoplin homes the cursor): an overlay window line is not one
            return
        rows = self.message_rows(scr)
        segs = [self.row_text(scr, r) for r in rows]
        text = segs[0]
        for k in range(1, len(segs)):
            # a prompt is put out whole, so it can wrap at CO-1 in mid-word (topl.c topl_putsym); messages break at a space
            hard = len(segs[k - 1]) == scr.cols - 1 and _CHOICES.search(''.join(segs).replace('--More--', ''))
            text += segs[k] if hard else ' ' + segs[k]  # the break replaced one space; a second one starts the row
        text = text.strip()
        text = text.replace(' --More--', '--More--') if text.endswith(' --More--') and len(rows) > 1 else text
        more = text.endswith('--More--')
        if more:
            text = text[:-8].rstrip()
        if not text:
            self._close()
            return
        p = self.page
        fresh = scr.msg_tmin(0) == 0
        if p is None or fresh:
            self._close()
            self.npage += 1
            self.page = _Page(self.npage, fi, t, turn, text, 'tty')
            self.page.more = more
            self.page.snap = self.in_snapshot
            return
        if text == p.text:
            p.more = p.more or more
            return
        if text.startswith(p.text):
            suf = text[len(p.text):]
            if suf.startswith('  ') and not p.text.endswith(' '):
                for part in split_parts(suf):
                    p.parts.append((part, fi, t, turn))
            else:
                p.edits += 1
                last, f0, t0, u0 = p.parts[-1] if p.parts else ('', fi, t, turn)
                p.parts[-1:] = [(last + suf, f0, t0, u0)]
            p.text = text
        elif p.text.startswith(text):
            p.edits += 1
            cut = len(p.text) - len(text)
            last, f0, t0, u0 = p.parts[-1]
            p.parts[-1] = (last[:max(0, len(last) - cut)], f0, t0, u0)
            p.text = text
        else:
            self._close()
            self.npage += 1
            self.page = _Page(self.npage, fi, t, turn, text, 'tty')
        self.page.more = self.page.more or more

    def finish(self):
        self._close()


_GETPOS = re.compile(r'(Where do you want to travel to\?|Pick an object|Pick a monster|Pick a location|'
                     r'Where do you want to|What do you want to look at|Select a location|\(For instructions type a \?\))')


class CursesMessages:
    """curses message window -> messages. New text is whatever the window gained since the previous frame, found by
    aligning the two windows (the window only scrolls up, cursmesg.c scroll_window); bold marks this input's messages
    (cursmesg.c:140-158, unhighlighted on the next key, cursmesg.c:254-275), which decides alignments between repeated
    texts. The count window (Count: N, getpos autodescribe; cursmesg.c:401-460) overlays the last row without bold and
    without history: it is not a message."""

    def __init__(self, out):
        self.out = out
        self.prev = None  # list of [text, bold, countwin] per interior row
        self.box = None
        self.last = None  # index into out of the newest message (for in-place extensions)

    def _rows(self, scr, box):
        t, l, bt, r = box
        b = (scr.at[t + 1:bt, l + 1:r] & ATTR_BOLD) != 0
        first = np.where(b.any(axis=1), b.argmax(axis=1), 1 << 20).tolist()  # first bold column of each row
        rows = []
        for k, rr in enumerate(range(t + 1, bt)):
            st = scr.span(rr, l + 1, r).rstrip()
            rows.append([st, first[k] < len(st), False])
        return rows

    def _emit(self, fi, t, turn, text, more):
        text = text.strip()
        if not text:
            return
        self.out.append({'f': fi, 't': t, 'turn': turn, 'text': text, 'more': more, 'src': 'curses'})
        self.last = len(self.out) - 1

    @staticmethod
    def _align(prev, cur, hint):
        """Smallest scroll s (tscr hint first) with cur[k - s] == prev[k] for every written prev row in range; the
        last written prev row may have been extended. Returns (s, ext) or (None, None)."""
        h = len(cur)
        written = [k for k, (txt, b, cw) in enumerate(prev) if txt and not cw]
        if not written:
            return 0, None
        lastk = written[-1]
        for s_ in sorted(range(lastk + 1), key=lambda x: (x != hint, x)):
            ok = True
            for k in written:
                i = k - s_
                if i < 0:
                    continue
                ps, pb = prev[k][0], prev[k][1]
                cs, cb = cur[i][0], cur[i][1]
                if cs != ps and not (k == lastk and cs.startswith(ps)):
                    ok = False
                    break
                if cb and not pb:
                    ok = False  # an old (normal) message never turns bold again
                    break
            if ok:
                i = lastk - s_
                ext = cur[i][0][len(prev[lastk][0]):] if i >= 0 and len(cur[i][0]) > len(prev[lastk][0]) else None
                return s_, ext
        return None, None

    def update(self, fi, t, turn, scr, box, occluded):
        if box is None:
            return
        if box != self.box:
            self.box, self.prev = box, None
        if occluded:
            return
        t0, l, bt, r = box
        if self.prev is not None and not scr.touched(t0 + 1, bt, l + 1, r, msg=True):
            return
        cur = self._rows(scr, box)
        more = False
        for k in range(len(cur) - 1, -1, -1):
            if cur[k][0]:
                if cur[k][0].endswith('>>'):
                    cur[k][0] = cur[k][0][:-2].rstrip()
                    more = True
                break
        # count window on the last row: not bold, after a getpos prompt or 'Count:'
        lr = cur[-1]
        if lr[0] and not lr[1] and (lr[0].startswith('Count:') or
                                    (self.last is not None and _GETPOS.search(self.out[self.last]['text']))):
            lr[2] = True
        prev = self.prev
        self.prev = cur
        width = r - l - 1
        s_ = None
        if prev is not None:
            hint = int(scr.tscr[t0 + 1:bt].max()) if scr.tscr is not None else 0
            s_, ext = self._align(prev, cur, hint)
        if s_ is None:
            # first frame, a new window geometry, or a redraw (curses_last_messages, cursmesg.c:276-320): the parts
            # that are not, in order, among the most recent messages already emitted are new
            self._unseen(fi, t, turn, cur, width, more)
            return
        written = [k for k, (txt, b, cw) in enumerate(prev) if txt and not cw]
        last = (written[-1] - s_) if written else -1
        new_rows = [k for k in range(max(0, last + 1), len(cur)) if cur[k][0] and not cur[k][2]]
        # new text is bold; unbolded new rows are kept only when a bold row follows (shown and unhighlighted between
        # two frames). A trailing unbolded row is the count window (autodescribe, Count: N). The extended-command line
        # ('# pray', curses_ext_cmd, cursdial.c:388-470) is drawn unbolded: keep it.
        while new_rows and not cur[new_rows[-1]][1] and not cur[new_rows[-1]][0].startswith('#'):
            cur[new_rows[-1]][2] = True
            new_rows.pop()
        if ext:
            if ext.startswith('  ') or self.last is None:
                for part in split_parts(ext):
                    self._emit(fi, t, turn, part, False)
            else:
                m = self.out[self.last]
                m['text'] = (m['text'] + ext).strip()
                m['typed'] = True
        msgs = []
        for k in new_rows:
            txt = cur[k][0]
            if msgs and k - 1 in new_rows and _wrapped(msgs[-1][1], txt, width):
                msgs[-1] = (msgs[-1][0], msgs[-1][1] + ' ' + txt.strip())
            else:
                msgs.append((k, txt))
        for j, (k, txt) in enumerate(msgs):
            parts = split_parts(txt)
            for q, part in enumerate(parts):
                self._emit(fi, t, turn, part, more and j == len(msgs) - 1 and q == len(parts) - 1)

    def _unseen(self, fi, t, turn, cur, width, more):
        msgs = []
        for k, (txt, b, cw) in enumerate(cur):
            if not txt or cw:
                continue
            if msgs and msgs[-1][0] == k - 1 and _wrapped(msgs[-1][1], txt, width):
                msgs[-1] = (k, msgs[-1][1] + ' ' + txt.strip())
            else:
                msgs.append((k, txt))
        parts = [p for _, txt in msgs for p in split_parts(txt)]
        recent = [m['text'] for m in self.out[-60:] if m.get('src') == 'curses']
        # longest suffix of `recent` that the window's parts start from (in order)
        best = 0
        for start in range(len(parts)):
            n = 0
            pos = None
            for q in range(start, len(parts)):
                try:
                    pos = recent.index(parts[q], pos + 1 if pos is not None else 0)
                except ValueError:
                    break
                n += 1
            if n and start + n > best:
                best = start + n
        for q, part in enumerate(parts[best:]):
            self._emit(fi, t, turn, part, more and q == len(parts) - best - 1)

    def finish(self):
        pass


def _wrapped(prev, cur, width):
    """curses_message_win_puts breaks a long message at the last space before width-2 and puts the
    rest on the next row (cursmesg.c:144-157); a new message only moves down when it does not fit."""
    p = prev.rstrip()
    if not p or p[-1] in '.!?)]"\'':
        return False
    first = cur.strip().split(' ')[0]
    return len(p) + 1 + len(first) > width - 2


# ---------------------------------------------------------------- driver

STATUS_KEYS = ('st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp', 'hd',
               'gold', 'depth', 'score')


class Game:
    def __init__(self):
        self.meta = {}
        self.frames = {}      # name -> np.array per frame
        self.status = []      # (frame, dict) whenever the parsed status changes
        self.messages = []
        self.windows = []
        self.panels = []      # curses perm_invent snapshots (frame, t, turn, items, full)
        self.events = []

    def summary(self):
        f = self.frames
        n = len(f.get('t', ()))
        tv = f['turn'][f['turn'] >= 0] if n else np.zeros(0)
        return {'frames': n, 'interface': self.meta.get('interface'), 'size': '%dx%d' % (self.meta.get('rows', 0), self.meta.get('cols', 0)),
                'status_frames': int((f['status_ok'] > 0).sum()) if n else 0, 'turn_first': int(tv[0]) if len(tv) else None,
                'turn_last': int(tv[-1]) if len(tv) else None, 'messages': len(self.messages), 'windows': len(self.windows),
                'panels': len(self.panels), 'sec': self.meta.get('sec')}


class FrameParser:
    def __init__(self, rows, cols, levels=None):
        self.rows, self.cols = rows, cols
        self.levels = levels
        self.g = Game()
        self.curses = None
        self.layout = None
        self.popups = []
        self.status_rows = None
        self.st_cache_key = None
        self.st_cache = None
        self.st_cut = None
        self.tty_msgs = TtyMessages(self.g.messages)
        self.cur_msgs = CursesMessages(self.g.messages)
        self.win_key = None
        self.panel_key = None
        self.popup_cache = None
        self.more_now = 0
        self.turn = -1
        self.cols_arrays = {k: [] for k in ('t', 'rec', 'turn', 'turn_seen', 'status_ok', 'win', 'more', 'kind') + STATUS_KEYS}
        self.last_status = None
        self.started = False
        self.ended = False

    # -- status
    def _status_scan(self, scr, hp_rx, above):
        """bottom-up search for the HP line (hp_rx) with a label of above on one of the two lines over it"""
        for r in range(scr.rows - 1, 0, -1):
            s = scr.row(r)
            if 'HP:' not in s:
                continue
            m = re.search(hp_rx, s)
            if not m:
                continue
            c0, c1 = 0, scr.cols
            if self.curses:
                bars = [i for i, ch in enumerate(s) if ch == '|' and scr.at[r, i] & ATTR_DEC]
                left = [b for b in bars if b < m.start()]
                right = [b for b in bars if b > m.start()]
                c0 = left[-1] + 1 if left else 0
                c1 = right[0] if right else scr.cols
            rr = [r]
            for up in (1, 2):
                if r - up >= 0 and (above[0] in scr.span(r - up, c0, c1) or above[1] in scr.span(r - up, c0, c1)):
                    rr = list(range(r - up, r + 1))
                    break
            if r + 1 < scr.rows and len(rr) == 2:
                nxt = scr.span(r + 1, c0, c1)
                if 'T:' in nxt or re.search(r'Dl(vl)?:', nxt):
                    rr.append(r + 1)  # 3-line layout: Dlvl/T/conditions below HP (wintty.c:3709-3717)
            if len(rr) >= 2:
                return (rr, c0, c1)
        return None

    def _sidebar_scan(self, scr):
        """a vertical status sidebar (curses): the rows of the box around a 'Hit Points:' / 'Hitpoints :' label and the
        columns between its side bars (status.py sidebar_lines reads them)"""
        for r in range(scr.rows):
            s = scr.row(r)
            m = re.search(r'(Hit Points|Hitpoints)\s*:', s)
            if not m:
                continue
            bars = [i for i, ch in enumerate(s) if ch == '|' and scr.at[r, i] & ATTR_DEC]
            left = [b for b in bars if b < m.start()]
            right = [b for b in bars if b > m.start()]
            c0 = left[-1] + 1 if left else 0
            c1 = right[0] if right else scr.cols
            side = lambda rr: c0 > 0 and scr.row(rr)[c0 - 1] == '|' and scr.at[rr, c0 - 1] & ATTR_DEC
            top, bot = r, r
            while top > 0 and side(top - 1):
                top -= 1
            while bot + 1 < scr.rows and side(bot + 1):
                bot += 1
            return (list(range(top, bot + 1)), c0, c1)
        return None

    def _status_lines(self, scr):
        """(rows, c0, c1) of the status lines, cached; None if absent."""
        if self.status_rows is not None:
            rr, c0, c1 = self.status_rows
            j = ''.join(scr.span(r, c0, c1) for r in rr)
            if 'HP:' in j or 'St:' in scr.span(rr[0], c0, c1) or 'Str:' in scr.span(rr[0], c0, c1) or 'Hit Points' in j or 'Hitpoints' in j:
                return self.status_rows
        if self.curses and self.layout is not None and self.layout.status is not None:
            t, l, bt, r = self.layout.status
            cand = (list(range(t + 1, bt)), l + 1, r)
            if any('HP:' in scr.span(x, l + 1, r) for x in cand[0]):
                self.status_rows = cand
                return cand
        found = self._status_scan(scr, r'HP:-?\d+\(', ('St:', 'Dx:'))
        if found is None:  # NAO's 3.4.3 curses patch: HP:15/15 under Str:/Dex: (status.py _LONG); only when the standard scan finds nothing
            found = self._status_scan(scr, r'HP:-?\d+/-?\d+', ('Str:', 'Dex:'))
        if found is None:  # vertical sidebars (status.py sidebar_lines), last
            found = self._sidebar_scan(scr)
        self.status_rows = found
        return found

    def _status(self, scr, cut):
        loc = self.status_rows
        if loc is not None and self.st_cache_key is not None and cut == self.st_cut \
                and not scr.touched(loc[0][0], loc[0][-1] + 1, loc[1], loc[2]):
            return self.st_cache, cut is not None and cut < loc[2]  # status rows not written since the last frame
        self.st_cut = cut
        loc = self._status_lines(scr)
        if loc is None:
            return None, False
        rr, c0, c1 = loc
        c1 = min(c1, cut) if cut is not None else c1
        lines = tuple(scr.span(r, c0, c1).rstrip() for r in rr)
        if lines == self.st_cache_key:
            return self.st_cache, cut is not None and cut < loc[2]
        edge = [len(x) >= c1 - c0 - 1 for x in lines] if cut is None or cut >= loc[2] else None
        d = S.parse(list(lines), edge)
        if 'hp' not in d and 'dx' not in d:
            d = None
        self.st_cache_key, self.st_cache = lines, d
        return d, cut is not None and cut < loc[2]

    # -- per frame
    def watch_rows(self):
        """Message cells for the emulator's eviction capture: the tty top line (+ wrap rows), or the curses message
        window interior."""
        if self.curses and self.layout is not None and self.layout.msg is not None:
            t, l, bt, r = self.layout.msg
            return (tuple(range(t + 1, bt)), l + 1, r, 1)
        if self.curses:
            return None
        return ((0, 1, 2), 0, self.cols, 2)

    def snapshot(self, fi, t, scr):
        """An eviction snapshot taken before frame fi: only the message stream reads it."""
        self.g.meta['snapshots'] = self.g.meta.get('snapshots', 0) + 1
        if not self.started or self.ended:
            return
        if self.curses:
            box = self.layout.msg if self.layout is not None else None
            if box is None or not _box_clean(scr, box):
                return
            self.cur_msgs.update(fi, t, self.turn, scr, box, False)
        elif self.curses is False:
            w = tty_window(scr)
            self.tty_msgs.in_snapshot = True
            self.tty_msgs.update(fi, t, self.turn, scr, w is not None and w['top'] == 0)
            self.tty_msgs.in_snapshot = False

    def _detect_curses(self, scr):
        """curses: the top-left window corner at the origin, or a DEC border just left of the status text."""
        if scr.at[0, 0] & ATTR_DEC and scr.ch[0, 0] == DEC_l:
            return True
        for r in range(scr.rows - 1, 0, -1):
            c = scr.row(r).find('HP:')
            if c > 0:
                return bool((((scr.at[r, :c] & ATTR_DEC) != 0) & (scr.ch[r, :c] == DEC_x)).any())
        return None

    def frame(self, fi, t, rec, scr):
        g = self.g
        if self.ended:
            self._append(fi, t, rec, None, False, -1)
            return
        if scr.ev & EV_ALT_OFF and self.started:
            self.ended = True  # the game left the alternate screen: exit_nhwindows at game end (or hangup)
            g.events.append({'f': fi, 'event': 'end'})
            self._append(fi, t, rec, None, False, -1)
            return
        if self.curses is None:
            self.curses = self._detect_curses(scr)
        is_curses = bool(self.curses)
        win = None
        hide_msg = False
        occluded_msg = False
        cut = None
        if is_curses:
            win = self._curses_frame(scr)
            if self.layout is not None and self.layout.msg is not None:
                for p in self.popups:
                    if _overlap(p, self.layout.msg):
                        occluded_msg = True
        else:
            w = tty_window(scr)
            if w is not None:
                win = window_record(w, False)
                win['raw'] = w
                if w['top'] == 0:
                    hide_msg = True
                    if w['lines']:
                        self.tty_msgs.drop_window_title(fi, w['lines'][0])
                if w['col'] > 0:
                    cut = w['col'] - 1
                else:
                    cut = 0 if w['bottom'] >= 21 else None
        st, partial = self._status(scr, cut)
        if st is not None:
            self.started = True
            if 'turn' in st and not partial:
                self.turn = st['turn']
            elif 'turn' in st and self.turn < 0:
                self.turn = st['turn']
        turn = self.turn
        if self.levels is not None and self.started and (self.levels.want_map() or (st is not None and not partial)):
            self._level_frame(fi, scr, is_curses, win, None if partial else st)
        self.more_now = 0
        if self.started and not is_curses and not hide_msg:
            self.more_now = int('--More--' in scr.row(0) or '--More--' in scr.row(1)[:9])
        elif self.started and is_curses and self.layout is not None and self.layout.msg is not None and not occluded_msg:
            t0_, l_, bt_, r_ = self.layout.msg
            self.more_now = int(any(scr.span(rr, l_ + 1, r_).rstrip().endswith('>>') for rr in range(t0_ + 1, bt_)))
        if not self.started:
            pass  # dgamelaunch banner/menus and role selection: no message stream before the first status line
        elif is_curses:
            box = self.layout.msg if self.layout is not None else None
            self.cur_msgs.update(fi, t, turn, scr, box, occluded_msg)
        else:
            self.tty_msgs.update(fi, t, turn, scr, hide_msg)
        # windows: one record per distinct content
        wid = -1
        if win is not None:
            key = (win['kind'], win['title'], tuple((x.get('letter'), x.get('text'), x.get('line'), x.get('sel')) for x in win['items']),
                   win['page'])
            if key != self.win_key:
                win.pop('raw', None)
                win.update({'f': fi, 't': t, 'turn': turn, 'f_last': fi})
                g.windows.append(win)
                self.win_key = key
                if win['kind'] == 'dialog' and self.started:
                    g.messages.append({'f': fi, 't': t, 'turn': turn, 'text': win['title'], 'more': False, 'src': 'curses-dialog'})
            else:
                g.windows[-1]['f_last'] = fi
            wid = len(g.windows) - 1
        else:
            self.win_key = None
        if st is not None and st is not self.last_status:
            g.status.append((fi, st, partial))
            self.last_status = st
        self._append(fi, t, rec, st, partial, wid)

    def _level_frame(self, fi, scr, is_curses, win, st):
        """the map area (folded to ASCII) for levels.LevelTracker; None while a window or popup covers it"""
        if is_curses:
            lay = self.layout
            if lay is None or lay.map is None or any(_overlap(p, lay.map) for p in self.popups):
                self.levels.frame(fi, st, None, None)
                return
            t, l, bt, r = lay.map
            r0, r1, c0, c1 = t + 1, bt, l + 1, r
        else:
            if win is not None or self.rows < 23:
                self.levels.frame(fi, st, None, None)
                return
            r0, r1, c0, c1 = 1, 22, 0, min(80, self.cols)
        if not self.levels.pending and not scr.touched(r0, r1, c0, c1) and self.levels.cur is not None:
            self.levels.frame(fi, st, self.levels.nodes[self.levels.cur]['map'], None)
            return
        mp = ascii_chars(scr.ch[r0:r1, c0:c1], scr.at[r0:r1, c0:c1])
        cy, cx = int(scr.cur[0]) - r0, int(scr.cur[1]) - c0
        self.levels.frame(fi, st, mp, (cy, cx) if 0 <= cy < r1 - r0 and 0 <= cx < c1 - c0 else None)

    def _append(self, fi, t, rec, st, partial, wid):
        turn = self.turn
        A = self.cols_arrays
        A['t'].append(t)
        A['rec'].append(rec)
        A['turn'].append(turn)
        A['turn_seen'].append(st.get('turn', -1) if st is not None and not partial else -1)
        A['status_ok'].append(0 if st is None else (1 if partial else 2))
        A['win'].append(wid)
        A['more'].append(self.more_now)
        A['kind'].append(2 if self.ended else 1 if self.started else 0)
        for k in STATUS_KEYS:
            v = st.get(k) if st is not None else None
            A[k].append(-99999 if v is None else v)

    def _curses_frame(self, scr):
        g = self.g
        lay = self.layout
        broken = lay is None or any(b is not None and not box_ok(scr.ch, scr.at, b, 3)
                                    and not any(_overlap(p, b) and not _contains(p, b) for p in self.popups)
                                    for b in lay.key())
        if broken:
            boxes = find_boxes(scr.ch, scr.at)
            nl = CursesLayout(scr, boxes)
            if nl.valid() and nl.msg is not None and (lay is None or nl.key() != lay.key()):
                if lay is not None:
                    g.events.append({'f': len(self.cols_arrays['t']), 'event': 'layout', 'layout': [list(b) if b else None for b in nl.key()]})
                self.layout = lay = nl
                self.status_rows = None
        if lay is None:
            return None
        # popups: boxes that are not permanent windows
        touched_rows = np.flatnonzero((scr.tmin != _UNTOUCHED) | (scr.tscr > 0))
        keep = [p for p in self.popups if p not in lay.boxes and box_ok(scr.ch, scr.at, p, 4)]
        if len(touched_rows):
            # skip the corners of intact boxes; a popup can share a permanent window's corner (the ^P message history
            # menu at the origin, cursmesg.c curses_prev_mesg), and then that window's other corners are gone
            known = {(b[0], b[1]) for b in lay.boxes if box_ok(scr.ch, scr.at, b, 4)} | {(b[0], b[1]) for b in keep}
            newb = [b for b in find_boxes(scr.ch, scr.at, touched_rows, known)
                    if b not in lay.boxes and b not in keep and _popup_like(scr, b)]
            keep = keep + newb
            m = lay.map
            if lay.inv is None and m is not None and any(b[2] - b[0] - 1 >= 8 and (b[1] > m[3] or b[3] < m[1]) for b in newb):
                # perm_invent turned on beside a map already at its full width: no window moved, so nothing broke
                nl = CursesLayout(scr, find_boxes(scr.ch, scr.at))
                if nl.valid() and nl.msg is not None and nl.inv is not None:
                    g.events.append({'f': len(self.cols_arrays['t']), 'event': 'layout', 'layout': [list(b) if b else None for b in nl.key()]})
                    self.layout = lay = nl
                    self.status_rows = None
                    keep = [p for p in keep if p not in lay.boxes]
        # drop popups nested inside other popups' borders only if identical
        self.popups = sorted(set(keep))
        win = None
        if self.popups:
            # the largest popup (menus are drawn over smaller ones; a nested box is part of a text window)
            p = max(self.popups, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
            if self.popup_cache is not None and self.popup_cache[0] == p and not scr.touched(p[0], p[2] + 1, p[1], p[3] + 1):
                win = dict(self.popup_cache[1])
            else:
                win = window_record(curses_window(scr, p), True)
                self.popup_cache = (p, dict(win))
        else:
            self.popup_cache = None
        if lay.inv is not None and box_ok(scr.ch, scr.at, lay.inv, 2):
            t, l, bt, r = lay.inv
            if scr.touched(t + 1, bt, l + 1, r) or self.panel_key is None:
                occl = [p for p in self.popups if _overlap(p, lay.inv)]
                if not occl:
                    lines = tuple(scr.span(rr, l + 1, r).rstrip() for rr in range(t + 1, bt))
                    if lines != self.panel_key:
                        self.panel_key = lines
                        its = _items_from_lines(lines, True, r - l - 1)
                        n_used = sum(1 for x in lines if x.strip())
                        g.panels.append({'f': len(self.cols_arrays['t']), 't': None, 'turn': self.turn, 'items': its,
                                         'full': n_used >= len(lines), 'width': r - l - 1})
        return win

    def finish(self, meta):
        self.tty_msgs.finish()
        self.cur_msgs.finish()
        g = self.g
        g.messages.sort(key=lambda m: m['f'])
        for m in g.messages:
            if _CHOICES.search(m['text']):
                m['prompt'] = True  # a yn/getobj question with its choice list (the answer is not shown, topl.c:526-529)
            w = _WELCOME.search(m['text'])
            if w:
                # welcome() (allmain.c:656-690): 'welcome back' starts a restored session of a saved game
                g.events.append({'f': m['f'], 'event': 'restore' if w.group(1) else 'new_game', 'turn': m['turn']})
        g.events.sort(key=lambda e: e['f'])
        A = self.cols_arrays
        g.frames = {k: np.array(v, np.int64) for k, v in A.items()}
        t = g.frames['t']
        for p in g.panels:
            p['t'] = int(t[p['f']]) if p['f'] < len(t) else None
        g.meta.update(meta)
        g.meta['interface'] = 'curses' if self.curses else 'tty'
        return g


def _overlap(a, b):
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


_WORD3 = re.compile(r'[A-Za-z]{3}')


def _popup_like(scr, box):
    """A box drawn by a curses popup, not a room of the map: with the curses/DEC symsets room walls are the same line
    characters, but a room's interior holds map cells (DEC floor dots, single-letter monsters), a popup's holds text."""
    t, l, bt, r = box
    if bt - t < 2 or r - l < 3:
        return False
    inner_at = scr.at[t + 1:bt, l + 1:r]
    if ((inner_at & ATTR_DEC) != 0).mean() > 0.1:
        return False
    return any(_WORD3.search(scr.span(rr, l + 1, r)) for rr in range(t + 1, bt))


def _box_clean(scr, box):
    """All four borders of the box intact (no popup drawn across it)."""
    t, l, bt, r = box
    dec = (scr.at & ATTR_DEC) != 0
    if not (dec[t, l + 1:r].all() and dec[bt, l + 1:r].all() and dec[t + 1:bt, l].all() and dec[t + 1:bt, r].all()):
        return False
    return bool((scr.ch[t, l + 1:r] == DEC_q).all() and (scr.ch[bt, l + 1:r] == DEC_q).all()
                and (scr.ch[t + 1:bt, l] == DEC_x).all() and (scr.ch[t + 1:bt, r] == DEC_x).all())


def _contains(a, b):
    """box a encloses box b (a permanent window that grew, e.g. the end-of-game full-width message window)"""
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def process(path_or_buf, gap_ms=5.0, rows=None, cols=None, max_frames=None, capture=True, levels=None):
    """Run the frame layer over one ttyrec. Returns a Game. capture: also read the emulator's eviction snapshots of
    the message window (text shown and replaced between two settled frames, e.g. type-ahead past --More--/>>)."""
    t0 = time.time()
    holder = {}
    fi = 0
    meta = {}

    def watch():
        fp = holder.get('fp')
        return fp.watch_rows() if fp is not None else ((0, 1, 2), 0, 4096, 2)

    for fr in iter_frames(path_or_buf, 'settled', gap_ms, rows, cols, chunk=256, planes=(True, True, False, False),
                          touch=True, watch=watch if capture else None, capture=256 if capture else 0):
        fp = holder.get('fp')
        if fp is None:
            meta = dict(fr.meta)
            fp = holder['fp'] = FrameParser(meta['rows'], meta['cols'], levels)
        caps = fr.caps
        ci = 0
        ncap = len(caps['frame']) if caps is not None else 0
        if caps is not None and caps['overflow']:
            fp.g.meta['capture_overflow'] = fp.g.meta.get('capture_overflow', 0) + 1
        for k in range(len(fr)):
            while ci < ncap and caps['frame'][ci] <= fi:
                fp.snapshot(fi, int(fr.t[k]), Screen(caps['ch'][ci], caps['at'][ci], None, caps['tmin'][ci],
                                                     np.zeros(fp.rows, np.uint8), caps['tmax'][ci]))
                ci += 1
            scr = Screen(fr.chars[k], fr.attrs[k], fr.cursor[k], fr.tmin[k], fr.tscr[k], fr.tmax[k], int(fr.events[k]))
            if capture:
                scr.smin, scr.smax = fr.smin[k], fr.smax[k]
            fp.frame(fi, int(fr.t[k]), int(fr.rec[k]), scr)
            fi += 1
            if max_frames and fi >= max_frames:
                break
        if max_frames and fi >= max_frames:
            break
    fp = holder.get('fp')
    if fp is None:
        return Game()
    meta.pop('extent', None)
    g = fp.finish(meta)
    g.meta['sec'] = round(time.time() - t0, 3)
    return g


def to_jsonl(g, path):
    """One JSON object per line: meta, then status changes, messages, windows, panels, events in frame order."""
    recs = []
    for f, st, partial in g.status:
        recs.append((f, 0, {'type': 'status', 'f': f, 'partial': partial, **st}))
    for m in g.messages:
        recs.append((m['f'], 1, {'type': 'message', **m}))
    for w in g.windows:
        recs.append((w['f'], 2, {'type': 'window', **{k: v for k, v in w.items() if k != 'box'}, 'box': list(w['box'])}))
    for p in g.panels:
        recs.append((p['f'], 3, {'type': 'panel', **p}))
    for e in g.events:
        recs.append((e['f'], 4, {'type': 'event', **e}))
    recs.sort(key=lambda x: (x[0], x[1]))
    op = open(path, 'w') if not path.endswith('.gz') else __import__('gzip').open(path, 'wt')
    with op as f:
        f.write(json.dumps({'type': 'meta', **{k: v for k, v in g.meta.items() if isinstance(v, (int, float, str, bool, type(None)))},
                            **g.summary()}) + '\n')
        for _, _, r in recs:
            f.write(json.dumps(r, default=int) + '\n')


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--jsonl')
    ap.add_argument('--print', choices=('messages', 'windows', 'status', 'panels', 'summary'), default='summary')
    ap.add_argument('--limit', type=int, default=50)
    ap.add_argument('--max-frames', type=int)
    a = ap.parse_args()
    g = process(a.path, max_frames=a.max_frames)
    if a.jsonl:
        to_jsonl(g, a.jsonl)
    if a.print == 'summary':
        print(json.dumps(g.summary()))
    elif a.print == 'messages':
        for m in g.messages[:a.limit]:
            print('%6d T%-6s %s%s' % (m['f'], m['turn'], m['text'], ' [More]' if m.get('more') else ''))
    elif a.print == 'windows':
        for w in g.windows[:a.limit]:
            print('%6d-%-6d T%-6s %-11s %r page %s/%s' % (w['f'], w['f_last'], w['turn'], w['kind'], w['title'], w['page'], w['npages']))
            for it in w['items'][:40]:
                print('        ', it)
    elif a.print == 'status':
        for f, st, partial in g.status[:a.limit]:
            print(f, 'partial' if partial else '', st)
    elif a.print == 'panels':
        for p in g.panels[:a.limit]:
            print(p['f'], p['turn'], 'full' if p['full'] else '', [(x.get('letter'), x.get('text')) for x in p['items'] if 'letter' in x])


if __name__ == '__main__':
    sys.exit(main())
