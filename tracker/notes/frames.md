# Frame layer of the tracker (2026-11-05/06)

> Written during development (2026-11-05/06). The scripts and results it cites under `validation/`, `gt/`, `gtmsg/`, `eval/` and `data/` belonged to the tracker's first evaluation harness; they are no longer in the tree and are in the history at commit 16777d3. Line references `file.c:N` are to NetHack 3.6.6.

The frame layer turns a NAO/NLD-NAO ttyrec into per-frame status, an ordered message stream with frame, time
and turn stamps, the menus and text windows that were shown (parsed into item lines), the curses side
inventory panel, and the turn counter. It is the input to the state machine that will apply
`tracker/catalog.json` (tracker/notes/messages.md). Code: `tracker/frames.py`, `tracker/status.py`,
`tracker/items.py`, `tracker/joins.json` (built by `tracker/tools/build_joins.py`), plus two additions to the
emulator (`tracker/vt.c`, `tracker/ttyrec.py`). Validation: `validation/frames/`, results in
`validation/results/frames/`, unit tests `tests/test_frames.py`.

Line references: `file.c:N` is NetHack 3.6.6 (NetHack 3.6.6); `frames.py:N` etc. are
`tracker/` in this work directory as of this note.

## 0. Summary

- tty, scored against the engine (lean engine = NLE 3.6.6, 24x80, every input wait a frame):
  - Messages: every displayed message of 88 games is recovered, in order, with the right text
    (262,142/262,142 on 64 late-game scen9 games; 240,598/240,599 on 24 natural champion games
    of up to 81K turns; the one miss is a double space inside a prompt hard-wrapped at column 79).
  - Type-ahead: when 10-15% of input waits are skipped (the player typed ahead, so that screen is
    never a settled frame), still 262,142/262,142 and 240,598/240,599. Without the new emulator
    capture it would be 221,158 and 213,339 (84% and 89%).
  - Status: 21 fields at 43,408 + 216,635 command waits. All mismatches (20 and 42) are display lag
    (the game had not redrawn the bottom lines yet), checked by hand. With hitpointbar, showscore and
    statushilites: 0 mismatches.
  - Inventory menus: 11,509 of 11,536 item lines equal the engine's inventory strings; the other 27
    are cut at the 80-column edge and flagged `cut` (all flagged lines are prefixes of the truth);
    every engine menu wait (4,173) has a detected window.
- curses (8 of the 9 local NAO ttyrecs; no engine ground truth exists for curses):
  - Final status equals the dumplog's final status lines on all 5 complete games (18-19 fields
    each).
  - The turn counter never decreases and ends at the xlog turns on all 9 games.
  - The last 50 messages of each complete game match the dumplog's "Latest messages" for 230 of
    250 lines. The other 20: 12 are repeats NetHack never displayed (Norep, pline.c vpline writes
    the dumplog before Norep), and 8 monster-fight lines never reached the screen in the recording
    (checked frame by frame for the WizGDQ ones; most likely msgtype=hide).
    Stella and aoei-03-14 match 50/50, including the end-of-game disclosure questions.
  - Inventory menus vs the perm_invent panel on the same frame: 38,857 of 38,859 entries agree.
    The 2 are the end-of-game identified inventory against the last in-game panel.
- Speed: 41-94 us per settled frame, 85 us average over 18 recordings. A 1.5-hour curses
  ascension (28K frames) takes 2.6 s on one core; short tty games take 0.1-0.2 s.

## 1. Use

```
from tracker.frames import process
g = process('/path/game.ttyrec.bz2')   # rows/cols inferred; process(path, rows=24, cols=80) to force
g.messages[:3]; g.windows[0]; g.panels[-1]; g.status[-1]; g.frames['turn']; g.events
python -m tracker.frames FILE --print messages|windows|status|panels|summary [--limit N] [--jsonl OUT.jsonl.gz]
```

Data model (`frames.py:1-30`, module docstring):
- `frames`: per settled frame, numpy arrays:
  - `t`, `rec`, `turn` (last `T:` seen; -1 before), `turn_seen`;
  - `status_ok` (0 none, 1 partly covered by a window, 2 full), `win` (window index or -1),
    `more` (`--More--` or `>>` showing), `kind` (0 before the first status line, 1 game, 2 after the
    game left the alternate screen);
  - the status numbers `st_raw dx co in wi ch hp hpmax pw pwmax ac xl exp hd gold depth score`
    (-99999 when not shown).
- `status`: `(frame, dict, partial)` at every change; dict keys in the `status.py:59` parse docstring.
- `messages`: `{f, t, turn, text, src, more, page, typed, prompt}`:
  - `src` is `tty`, `curses` or `curses-dialog` (a yes/no prompt shown in a popup);
  - `typed`: the text includes a getlin answer the player typed (`Call a scroll labeled FOO: ix`,
    `# offer`, wishes);
  - `prompt`: a question with a choice list. The answer key is not on screen in 3.6.1+
    (tracker/notes/messages.md section 3).
- `windows`: one record per distinct window content, with `f`/`f_last` (first and last frame shown):
  - `kind`: inventory, pickup, here, contents, take_out, put_in, container, drop, identify, select,
    spells, discoveries, enhance, attributes, conduct, vanquished, genocided, overview, prevmsg,
    dialog, pregame, menu or text (`items.py:49-91`);
  - `title`; `items` as `{letter, text, sel, cls[, cut]}`, `{header, cls}` or `{line}`; `page`/`npages`;
    `box`.
- `panels`: curses perm_invent snapshots `{f, t, turn, items, full, width}`, written when the panel
  changes. `full` means the panel was full, so later entries may be missing (cursinvt.c:86-87).
- `events`: `new_game` / `restore` (from the welcome line, allmain.c:656-690), `layout` (a curses
  window geometry change), `end`.
- `meta`: rows, cols, palette, interface, seconds, snapshot count.

## 2. tty rules

- **Status** (`frames.py:751-813`, `status.py`). Bottom lines are found by `HP:` with `St:`/`Dx:`
  1-2 rows above; a third row is accepted for `statuslines:3` (wintty.c:3709-3717).
  - Parsing is by label (`St: Dx: ... HP:(..) Pw:(..) AC: Xp:/ Exp: HD: T: S:`, `Dlvl:`/`Dl:`,
    `Home N`, endgame planes, Fort Ludios; `status.py:34-170`), so spacing, hitpointbar brackets and
    hilite colours need no special handling.
  - Conditions, hunger and encumbrance accept all three tty shrink levels (wintty.c:3672-3694) and
    curses `+` cuts (cursstat.c:1081-1087).
  - `Home N` is the quest level, not a depth: kept as `home` (the engine's depth there was 15 with
    `Home 1` shown).
  - A line that reaches the window edge may have been cut there (tty writes at most CO-1 columns,
    wintty.c:2714). Its last token is dropped when it could be partial: on line 1 anything but an
    alignment word (`S:83` for `S:8300`); on lower lines only a labelled field
    (`status.py:69-84`).
  - When a menu covers part of the bottom lines, only the text left of the menu is parsed, and the
    frame is marked partial.
- **Message line** (`TtyMessages`, `frames.py:399-534`).
  - A page is row 0. It continues onto rows 1-3 only when the next word could not have fitted
    (update_topl breaks at the last space before CO-1, topl.c:283-296), or after a hard wrap at
    CO-1. Map-symbol rows are never continuations.
  - A trailing `--More--` (topl.c:212-221, also alone at the start of the next row) sets `more`.
  - **New page vs same page** uses the emulator's touch planes: a page is new when row 0 was written
    from column 0 since the previous frame, because redotoplin homes the cursor. This is the only
    way to see that `This door is locked.` was printed again.
  - Writes past column 0 extend the current page: a two-space append (update_topl joins with
    `"  "`, topl.c:257-262) adds messages; anything else is a getlin edit (typed text, backspace),
    which ends up as one message with `typed`.
  - A page must start in column 0. A row 0 whose first cell is blank is an overlay window line.
- **Splitting a page into messages** (`split_parts`, `frames.py:355-397`). Pages are split at the two
  spaces after a non-blank. Parts are kept together when:
  - they are quoted speech or read-out text (an odd count of `"`);
  - they are prinv with a prefix (`You steal:  q - a puce potion.`, invent.c:2440-2447);
  - they are a composed fragment (`!  Lightning strikes`, artifact.c:1217);
  - they match one of 274 source formats with an internal two-space break (`tracker/joins.json`,
    from every version's pline extraction, e.g. allmain.c:49 `You are lucky!  Full moon tonight.`).
  - A tty page ending in a choice list is one prompt: tty_yn_function shows `--More--` before any
    prompt (topl.c).
  - Without these rules 1,470 of 262,142 engine messages came out as two or more parts.
- **Windows** (`tty_window`, `frames.py:206-238`). A window is a terminator (`--More--`, `(end)`,
  `(n of m)`) not attached to message text. The window spans rows 0 up to the terminator, from the
  terminator's column (overlay: column c-1 is blank on most rows, wintty.c:2229-2258), or the full
  screen.
  - Items: `x - text`, `x + text` (selected), class headers with their class symbol (`items.py`).
  - Lines that reach CO-1 are flagged `cut`.
  - A window from row 0 hides the message line; the menu clears it first (wintty.c:2365-2372).

## 3. curses rules

- **Layout** (`CursesLayout`, `frames.py:131-170`; `_curses_frame`, `frames.py:945-996`).
  - Windows are found as DEC line-drawing boxes (`l q k / x x / m q j`) and classified:
    - status: the box that holds `HP:`;
    - map: at least 21x79 inside;
    - message window: at least 40 wide, at most 12 high, above (else below) the map and spanning it;
    - when no box shows `HP:` (a status window redrawn empty for a frame), the at most 4-line spanning
      box below the map is the status window;
    - perm_invent: at least 8 high, beside the map.
  - The layout is kept until a permanent box loses its corners without a popup explaining it.
    Examples: the end-of-game full-width message window (an `event: layout`), or a resize.
  - Curses can be detected before any border is drawn: a DEC `x` left of the status text.
- **Popups**. A popup is any other box whose top-left corner is in a row touched this frame, and
  whose interior is text (a 3-letter word and under 10% DEC cells; `_popup_like`,
  `frames.py:1028-1038`).
  - With the curses and DEC symsets, map rooms are the same boxes. Without this filter, 655 room
    "windows" appeared in one game.
  - A popup that shares a corner with an intact permanent window is still found: the `^P` message
    history menu at the origin (kind `prevmsg`).
  - Popup contents: a prompt, then a blank line, then entries (cursdial.c:1118-1166), or a text
    window whose first line is the title. Entries are `x) text` or `<x> text` (selected), with any
    printable accelerator. Wrapped entries are rejoined. `(Page n of m)` gives the page.
  - A popup of at most 3 lines ending in a choice list is a `dialog`. Its prompt also goes into the
    message stream (`popup_dialog`, and the end-of-game disclosure questions).
- **Message window** (`CursesMessages`, `frames.py:537-704`).
  - The window keeps old lines, so new text is what the window gained since the previous frame. The
    two windows are aligned by the smallest upward scroll s that maps every earlier row onto the same
    text; the last written row may have been extended (`_align`). The emulator's scroll count is
    tried first.
  - Bold marks this input's messages (cursmesg.c:140-158; unbolded on every key, cursmisc.c:650-655
    and cursmesg.c:254-275). An old message never turns bold again; that settles alignments
    between repeated texts.
  - Unbolded new rows are kept only when a bold row follows: they were shown and unbolded between
    two frames (type-ahead `^M`). A trailing unbolded row is the count window (`Count: N`, getpos
    autodescribe such as `staircase down`), which is not a message (cursmesg.c:401-460). The
    exception is the unbolded `# command` line (cursdial.c:388-470), which is kept.
  - `>>` at the end is the More prompt (cursmesg.c:180-240).
  - Long messages wrap at the last space before width-2 and are rejoined when the row does not end
    a sentence and the next word could not have fitted (`_wrapped`, cursmesg.c:144-157).
  - A new geometry or a full redraw (curses_last_messages) falls back to "parts not already among
    the last 60 messages, in order" (`_unseen`).
- **perm_invent** (end of `_curses_frame`, `frames.py:984-996`). The panel is read when its interior was written. Entries
  are article-stripped and cut at the panel width (cursinvt.c:96-138): `cut` is set when an entry
  reaches the width. `full` means the panel filled up, so later entries may be missing
  (cursinvt.c:86-87; the 5 complete games end with 23-25 of 36-52 items on the panel).
- **End**. After the game leaves the alternate screen (exit_nhwindows), nothing more is parsed. That
  drops the linker-warning text on the main screen.

## 4. Emulator additions (`tracker/vt.c`, `tracker/ttyrec.py`)

- **Touch planes** (`vt.c:69-82`, `TOUCH2`). For every row, the emulator records the lowest and
  highest column written or erased, and the lines scrolled through the row, since the previous
  frame (`Frames.tmin/tmax/tscr`, `iter_frames(touch=True)`).
  - They decide new vs same tty pages.
  - They let unchanged regions be skipped: the status, popups and the panel are re-parsed only when
    their cells were written.
- **Eviction capture** (`vt.c:84-125`, `vt_watch`, `vt_cap_set`; `iter_frames(watch=, capture=)`).
  The message cells are watched: the tty rows 0-2, or the curses message window interior. The
  emulator snapshots the screen just before text written since the last frame or snapshot is
  destroyed. Each snapshot goes through the message stream before its frame (`FrameParser.snapshot`,
  `frames.py:825-839`).
  - tty (mode 2): a snapshot is taken when the row is restarted at column 0, or a fresh cell is
    overwritten or erased. A per-cell bitmap keeps snapshots consistent: it records whole old pages,
    never a half-written new one.
  - curses (mode 1): a snapshot is taken only before scrolls (SU/DL/LF), where ncurses' state is
    consistent.
  - A snapshot that caught a tty window half drawn has the window's title as its only "page"; it is
    dropped when the window shows up (`drop_window_title`).
  - In the local games this adds 4-47 snapshots per game.
- Both are off unless requested. `vt_decode` is unchanged, and the 13 emulator tests still pass.
  These are the only edits to files from the earlier formats step (`tracker/vt.c`, `tracker/ttyrec.py`;
  pre-edit copies in `scratch/fl/`). Everything else here is new: `tracker/frames.py`, `status.py`,
  `items.py`, `joins.json`, `tracker/tools/build_joins.py`, `gtmsg/`, `validation/frames/`,
  `data/frames_gt/`, `tests/test_frames.py`. `gt/` (owned by the ground-truth step) was only read.

## 5. Validation

### 5.1 Engine ground truth (tty)

- Tools (`gtmsg/`, `validation/frames/`):
  - `gtmsg/gt_replay_msg` is a copy of gt/gt_replay.c plus `gtmsg/gt_hook.c`. The hook wraps
    `windowprocs.win_putstr`, so every WIN_MESSAGE string is logged after its call returns: `P` if it
    reached the screen, `Q` if the window was stopped by ESC at `--More--`.
  - `run_gt.sh` produces, per key log, the GT text and the engine's ttyrec. `v3_to_v1.py` converts
    the ttyrec to NAO-style v1:
    - one settled frame per input wait, with the wait index in the timestamp;
    - LF becomes CR LF, as a pty's ONLCR does. Engine ttyrecs capture stdout before the line
      discipline, and tty's own `\n` (topl.c topl_putsym) otherwise leaves the cursor in its column.
    - `--typeahead P SEED` gives a fraction P of waits no think time.
  - `inject.py` inserts `i`/`:` + ESC at map-cursor command waits.
  - `score_gt.py` scores everything.
- Corpora (`data/frames_gt/`, `run_all.sh` re-runs everything):

| corpus | games | frames | what it tests |
|---|---|---|---|
| plain | 64 scen9 late-game (XL 8-16, DL 5-50) | 249,519 | status, messages (wizard setup, wishes, eating, quaffing, theft, polymorph...) |
| human | same games, `hitpointbar,showscore,statushilites:10,hilite_status:...` | 249,519 | status with hilites and bracketed titles |
| three | same games, `statuslines:3,!time,!showexp` | 249,235 | missing fields (on 24 rows the 3rd line is off screen) |
| inv | the 64 logs with 1,728 `i`/`:` + ESC inserted | 161,432 | inventory menus vs `inv_strs`; 43 games diverge where an inserted key lands in a getpos |
| champ | 24 champion-agent games, 2.1K-25K keys, up to 81K turns | 275,514 | natural play: shops, pick-up menus, spells, long runs |
| plain/champ `.ta` | 15% / 10% simulated type-ahead | 210,484 / 248,200 | eviction capture |

- Results (`validation/results/frames/gt_*.log`):

| check | result |
|---|---|
| messages, in order (difflib on the whole game), plain / human / three / inv / champ | 262,142/262,142, 262,142/262,142, 262,142/262,142, 148,782/148,792, 240,598/240,599 |
| tracker messages that are not engine messages | 0, 0, 0, 7, 1 |
| messages on the right wait (the rest are 1 wait early: the hook logs after a putstr that blocked in `--More--`) | 262,133 / 262,142 (plain) |
| type-ahead plain .ta / champ .ta, with capture | 262,142/262,142 / 240,598/240,599 |
| type-ahead without capture | 221,158 / 213,339 |
| status fields at command waits, plain: 21 fields x 43,408 | 20 mismatches: enc 14, hp/hpmax 3+3, all display lag |
| champ: 216,635 command waits | 42 mismatches: hunger 5, turn 37 (`T:25` shown while moves=29 during a multi-turn search), display lag |
| human (hitpointbar, statushilites) | 0 mismatches; `S:` compared on 1,131 frames, dropped as possibly cut on the others (80 columns) |
| tty menus detected at engine menu waits | 664/664, 1,121/1,121, 2,388/2,388 |
| inventory windows (inv) | 721 windows, 11,536 items; 11,509 exact, 27 cut at column 79 (114 flagged `cut`, all prefixes of the truth); 101/101 single-page windows exactly the engine's inventory |
| turn counter at command waits (plain / champ) | 0 / 37 off, all display lag |

- Remaining message differences:
  - inv: the `v` command's build date (`Thu Nov  5`, two spaces from the date); `It reads:` plus a
    quoted marker label kept as one message; 2 getlin prompts that were typed, erased and retyped.
  - champ: one prompt hard-wrapped after `XUXAXA.  ` keeps one space, not two.
  - three: `bad_conds` 18,257 and no `T:`, because the third status line is below row 24 of NLE's
    fixed terminal. Expected.

### 5.2 Human recordings (`validation/frames/human_checks.py`, `dumplog_tail.py`)

| check | result |
|---|---|
| final status vs dumplog final status lines, 5 complete games | 0 differences in 18-19 fields each |
| turn counter | never decreases; ends at the xlog turns on the 5 complete games; ends at the expected turn of each first-session file |
| dumplog "Latest messages" (last 50) vs message stream | 230/250. Unmatched: 12 Norep'd `Unknown command '^M'.` repeats (cmd.c:4950, never displayed) and 8 fight lines not visible in any recorded frame |
| inventory menus vs perm_invent on the same frame (2,611 menus) | 38,857/38,859 entries agree; 14,635 entries are beyond the panel height |
| final panel vs dumplog inventory letters | every panel letter is in the dumplog, except items used at the very end (the sacrificed Amulet `p`, 1 more each in 2 games); the panel lacks 11-28 letters because it was full |

Unit tests (`tests/test_frames.py`, 17 tests; 30 with the emulator tests) cover:
- status layouts and the edge cut;
- page splitting and joins;
- tty pages, appends, repeats, `--More--`, getlin edits, menus hiding the line;
- eviction capture, which is lost without it;
- spot checks on the local PR, ValkGDQ and Stella games (windows, panel, status, message runs,
  type-ahead rows, end-of-game prompts);
- turn counters for 7 games.

## 6. Speed (`validation/results/frames/timing.json`, one core, nothing else running)

| file | ui | size | frames | seconds | us/frame |
|---|---|---|---|---|---|
| PR | tty | 33x140 | 4,926 | 0.24 | 49 |
| StellaSchnella | curses | 34x128 | 17,849 | 1.67 | 94 |
| TouGDQ | curses | 35x140 | 24,400 | 2.23 | 91 |
| ValkGDQ-01-15 | curses | 35x145 | 28,261 | 2.59 | 92 |
| ValkGDQ-01-16 | curses | 35x145 | 1,883 | 0.16 | 82 |
| ValkGDQ-01-26 | curses | 35x145 | 6,754 | 0.58 | 85 |
| WizGDQ | curses | 35x150 | 16,308 | 1.52 | 93 |
| aoei-01-12 | curses | 35x135 | 11,515 | 0.98 | 85 |
| aoei-03-14 | curses | 34x128 | 20,634 | 1.80 | 87 |
| 9 multi-version tty samples (3.4.3-3.6.6) | tty | 24x80 .. 69x194 | 1,631-3,068 | 0.08-0.21 | 41-93 |

- Totals: 12.9 s for 151,432 frames. Decoding alone (bz2 plus emulation) is 0.39 s of ValkGDQ's
  2.6 s; the rest is Python.
- At NLD-NAO scale, games of about 5K frames take about 0.45 s each, so 1M games take about 125
  core-hours (4 h on 32 cores). This is an estimate: the length distribution of NLD-NAO games is not
  measured.
- Where to speed up if needed: per-row text decoding, status regexes and popup checks run per
  frame; skipping more untouched frames, or moving box finding into C, would cut most of it.

## 7. Limitations and open issues

- **Curses has no engine ground truth.** The lean engine renders tty at 24x80 only. Curses is
  checked only for internal consistency and against dumplogs (§5.2).
- **Before curses borders are drawn.** Messages from the first frames of a curses session (before
  the message window border is drawn) are emitted at the first framed frame. The welcome line can
  scroll away first: ValkGDQ-01-16 has no `new_game` event.
- **Windows shown and dismissed between two frames** (type-ahead `i` then ESC) are not captured.
  In champ `.ta`, 2,005 of 2,161 menu waits were seen. Only message cells are evicted.
- **Messages the player never saw are not recovered:** Norep, `msgtype=hide`, `ESC` at `--More--`
  (WIN_STOP).
- **Two-space joins.** Composed messages whose two-space break is not a literal in the source stay
  split. Remaining known cases: the `v` build date, and `It reads:` plus a quoted label (merged).
  The downstream catalog matcher should still try adjacent part pairs.
- **NLE-only quirks seen in ground truth:**
  - NLE's ttyrec has no ONLCR; `v3_to_v1.py` adds it.
  - NLE tty hard-wraps long yes/no prompts at CO-1 instead of at a space (update_topl's split did
    not apply). Handled, except when the wrap lands right after two spaces.
- **Status fields can be stale for a while** (display lag, as in the engine data). A tracker should
  take the latest frame at a command wait, and use the message stream for exact event timing.
- **Not exercised by any data:**
  - curses `align_status:left/right` (vertical status), `windowborders:0`, the message window at the
    bottom, `statuslines:3` on a real terminal;
  - 3.4.3 curses (it does not exist) and UTF-8 streams.
  - The parsers do not assume positions, but no file tested these cases.
- **Turn counter:** `T:` needs the `time` option, which was on in every file here. With `!time`,
  `turn` stays -1. The tracker would then need another clock, such as counting `T`-less turns from
  messages, which is not done.
- **Tracker state-machine questions not settled here:**
  - getobj answers are not on screen in 3.6.1+ (tracker/notes/messages.md section 3);
  - item truncation in the panel (`cut`) needs completing from menus or messages.
