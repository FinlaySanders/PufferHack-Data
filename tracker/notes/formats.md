# NAO human-game input formats (ttyrec, dumplog, xlogfile)

> Written during development (2026-11-05). The scripts and results it cites under `validation/`, `gt/`, `gtmsg/`, `eval/` and `data/` belonged to the tracker's first evaluation harness; they are no longer in the tree and are in the history at commit 16777d3. Line references `file.c:N` are to NetHack 3.6.6.

2026-11-05. Groundwork for the frame-to-state tracker (inventory, stats and intrinsics over time,
from human NAO / NLD-NAO games). This covers what the inputs contain, how to decode them, and
how ttyrecs pair with end-of-game truth. Code: `tracker/` (decoder), `validation/` (every number
below comes from a script there, with logs in `validation/results/`).

## 0. Summary

- NAO ttyrecs are ttyrec v1 (12-byte header, no input channel), bz2-compressed. Each record is
  one pty read of at most 4095 bytes. One game can span several files, one per session.
- There are two screen families, and they need different parsers:
  - **tty** (all 3.4.3 to 3.6.1 games, and 3.6.2+ games unless the player picks curses). The status lines are always
    rows 22-23, whatever the terminal height. Inventory appears only when the player opens a menu
    (`i`, pick-up, etc.): 0.1-3.3% of settled frames in the tty files.
  - **curses** (3.6.2+, chosen per player). Bordered windows: a message window holding 5-6 lines
    of history, an 80x21 map, a 2-line status, and on wide terminals a **persistent inventory
    panel (perm_invent) visible in 99.3-100% of frames**. Panel entries have no article, are cut
    at the panel width, and entries that do not fit the panel height are silently dropped.
- Terminals are not 24x80. Sizes seen: 24x80, 26x92, 33x140, 34x128, 35x135..150, 37x153,
  40x119, 51x143, 69x194. There are three symbol encodings (ASCII, DEC line drawing,
  IBM/CP437 bytes) and two colour modes (8-colour SGR with bold, or 256-colour `38;5;N`).
- **The NLE / NLD converter (libtmt) cannot be used for curses games.** Compared with the new
  decoder, only 0.1-3.7% of curses frames are exact (84-88% of cells agree), even at full
  terminal size. The cause is that libtmt has no scroll regions, scrolls the whole screen on
  SU/SD, and drops 256-colour codes. On tty games it matches exactly at full terminal size
  (100% of 7,201 frames) but loses menus at its default 24x80 crop (85.5% of frames exact).
- **New decoder** (`tracker/vt.c`, 574 lines of C via ctypes, plus `tracker/ttyrec.py`):
  - It matches pyte (an independent Python VT emulator, extended with SU/SD) cell for cell on
    every mid-game settled frame in 18 ttyrecs (151,432 frames), in both characters and cursor.
    The only differences are the last 1-3 frames of each file, after the alternate screen is
    left (pyte does not implement it).
  - It also matches pyte on colours and attributes for every cell checked (1.63M cells).
  - Speed: emulation runs at 377 MB/s, and decoding settled frames runs at 212 MB/s
    (245K frames/s). bz2 decompression (58 MB/s) dominates. A 1.5-hour curses game
    (~25 MB raw) takes about 0.5 s on one core.
- Pairing: all 9 local ttyrecs pair one-to-one with an xlog row and a local dumplog (ttyrec
  name = game `starttime` = dumplog name).
  - 5 are complete games: the last status turn equals the xlog `turns`, and **all 18 final
    status fields equal the dumplog's final status lines**.
  - 4 are only the first session (part 0) of multi-session games (PR, ValkGDQ-01-16,
    ValkGDQ-01-26, aoei-01-12).

## 1. Sources used for this note

| what | where | notes |
|---|---|---|
| 9 NAO ttyrecs (2020-2021, all 3.6.6, all ascensions) | `tests/data/human/recordings/` | 8 curses, 1 tty; heavily selected (speedrunners and strong players) |
| 391 NAO dumplogs (all ascensions) | `.../nld-nao-route-20261006/dumplogs/` | nh361 x128, nh363 x6, nh364 x25, nh366 x232; picked by an earlier no-Sokoban-prize query |
| NAO xlogfiles | `.../nld-nao_xlogfiles.zip`, extracted to `data/xlog/` | `xlogfile.nh360/361/362/363+` (tab-separated), `xlogfile.full.txt` (3.4.3 and older, `:`-separated) |
| 9 extra small ttyrecs + 5 dumplogs, 3.4.3..3.6.6 | `data/samples/` (`index.json` holds the xlog rows) | downloaded from archive.alt.org for format coverage. Only 9 of 56 tries succeeded: the server 403s whenever the guessed file name is wrong, and it lists no directories |
| pairing output | `data/local_pairs.json`, `validation/results/pair_local.log` | |

NLD-NAO (not downloaded): 41 zip parts of about 5.6 GB each (HEAD on
`dl.fbaipublicfiles.com/nld/nld-nao/nld-nao-dir-aa.zip` = 5,615,861,504 bytes), so about
225 GB of bz2 ttyrecs. bz2 expands the local ttyrecs 8-13x, so roughly 2-3 TB raw (an estimate). That works
out to about 15-20 core-hours of decompression plus emulation (§9).

## 2. ttyrec container

- **Record**: `int32 sec, int32 usec, uint32 len` (little-endian) followed by `len` bytes of
  terminal output. There is no channel byte and no keystrokes (NLE's own v2/v3 ttyrecs add
  those; NAO's do not). `tracker/ttyrec.py:record_index/iter_records`.
- **Times** are the server wall clock in UTC. The file name is the session start in UTC,
  `<player>/YYYY-MM-DD.HH:MM:SS.ttyrec.bz2`. The dgamelaunch banner in record 0 gives
  `Player:`, `Game: NetHack 3.6.6`, `Server:`, `Filename:` and `Time: (<epoch>)`
  (the first harness). The banner's version can be stale: needler's xlog
  row says 3.6.3 but the banner says 3.6.2. Treat the xlog/dumplog version as authoritative.
- **Records are capped at 4095 bytes.** Big redraws span several records less than 1 ms
  apart, and escape sequences can be split across records (the emulator keeps parser state
  between writes; test `test_split_escape_across_feeds`).
- **Bursts and settled frames**: inter-record gaps fall into two groups. Within a burst gaps
  are under 1 ms (31% of records in tty PR, 69-79% in curses files). Gaps between inputs are tens of ms to seconds. Burst
  counts barely move between 2 ms and 20 ms thresholds (Stella: 18,042 / 17,849 / 17,772 /
  17,731 at 2/5/10/20 ms; `validation/settle.py`). The decoder's default "settled" frame is
  therefore the last record before a gap of at least 5 ms.
  - Settled frames per game turn: about 1.24 (ValkGDQ), 1.4 (PR), 0.7-1.1 (samples).
  - In curses frames the cursor is visible in 79-96% of settled frames. Hidden-cursor frames
    are mostly popup menus or text windows (sampled from ValkGDQ-01-15; `validation/hidden_cursor.py`),
    plus a few direction prompts or animations.
  - `delay_output` animations (zaps, thrown objects) produce extra bursts inside a single
    action.
- **Start of file**: `ESC[2J` banner, then `ESC[?1049h` (alternate screen). On 3.6.2+ builds
  there are also stderr lines such as `/nh366.20200315-1/nethack...: libncurses.so.5: no
  version information available`, written to the main screen; the real terminal wraps them.
  Size inference therefore only uses alternate-screen extents (§3).
- **End of file**: the end-of-game disclosure (DYWYPI, attributes, conduct...), then
  `ESC[?1049l`, which restores the main screen, then `Be seeing you...` or `Goodbye`.
- **Multi-session games**: each restore after a save starts a new file. NLE assigns files
  to games with `nle/dataset/populate_db.py:assign_ttyrecs_to_games`: a ttyrec belongs to the
  player's game when its start lies between `starttime - 5 min` and `endtime`. This is
  reimplemented in `ingest.py`.

## 3. Terminal features used, and the decoder

Escape inventory (payload only, `validation/escape_survey.py`, `validation/sample_survey.py`):

| family | sequences seen |
|---|---|
| tty (all versions) | `CUP ESC[r;cH`, `ESC[H`, `ESC[K`, `ESC[nJ`, `ESC[A`, `ESC[C`, BS, CR, LF; SGR `0 1 7 4 24 30-37`; `?1049h/l`; DEC via `ESC(0`/`ESC(B` (and `ESC)0`+SO/SI); 256-colour `38;5;N`, N<8, under some terminfo (caymanjim 3.6.4) |
| curses (3.6.2+) | everything in the tty row, plus `ESC[t;br` (DECSTBM), `ESC[nS`/`ESC[nT` (scroll the region up/down), `ESC M` (RI), `ESC[nX` (ECH), `ESC[nd` (VPA), `ESC[nG` (CHA), `?25l/h`, `?12l`, `?7l/h` (autowrap), `?1h/l`, `ESC=`/`ESC>`, `ESC7/8`, SGR `0;1`, `0;7`, `0;1;7`, `39;49`, `44`/`48;5;4` backgrounds; 256-colour streams use `38;5;N` and OSC `ESC]4;N;rgb:..ESC\` (palette setup) |

No file in either set (18 files) used a sequence the decoder does not implement
(`vt_extent` unknown count = 0).

- **Symbols** (`dat/symbols`):
  - ASCII.
  - DECgraphics: walls are DEC `x q l k m j n t u v w`; floor, doorway and ice are `~`
    (centred dot); open doors are `a` (checkerboard); pools and lava are `` ` `` (diamond).
  - curses symset (`dat/symbols:535`): the same, but **corridors are DEC `a`** and doors are
    plain ASCII. Curses window borders are also DEC line drawing.
  - IBMgraphics: raw CP437 bytes (`0xB3 │`, `0xC4 ─`, `0xFA ·` room, `0xFE ■` door,
    `0xB0`/`0xB1` corridors, `0xF4` fountain, `0xF7` water). Seen in spiridion 3.6.1 and 3.6.2.
  - Curses sometimes prints a symbol's raw meta byte in message text, e.g. farlook output
    `0xFE  a doorway or the floor of a room...` in aoei-03-14.
  - The meaning of a DEC or CP437 cell therefore depends on the symset. The decoder keeps the
    raw letter or byte plus an `ATTR_DEC` flag, and the ASCII fold
    (`tracker/ttyrec.py:ascii_chars`) is only a default.
  - UTF-8 was not seen, but is auto-detected and folded to the same DEC/CP437 convention
    (`vt.c:fold_dec/put_cp`).
- **Colours**:
  - 8-colour streams (tty, and curses with COLORS<16): SGR 30-37, with bold meaning bright.
  - 256-colour curses (COLORS>16): `38;5;N` with N = NetHack colour 1-6 and 9-15. Colour 17 is
    `CURSES_DARK_GRAY` (`include/wincurs.h:39`, `win/curses/cursinit.c:396-401`), which
    stands in for CLR_BLACK. NetHack gray is drawn in the default colour, and NO_COLOR becomes
    terminal colour 7 (`clr_remap`, `cursinit.c:320-326`).
  - `tracker/ttyrec.py:nh_colors` turns these into NLE-style codes (0-15, +16 for reverse).
    The raw planes are kept.
  - Status highlighting (hitpointbar or statushilites colours) was on in every local file.
- **Terminal size**:
  - Rows come from explicit cursor addressing (CUP/VPA) and the full-screen DECSTBM
    `ESC[1;Nr` that curses emits.
  - Columns come from CUP/CHA and from cells written while on the alternate screen
    (`ttyrec.py:infer_size`). Using the main-screen extents would give 168 columns for every
    local file, because of the wrapped linker warnings.
  - No full-screen-region change (a resize) occurred in any file. Inferring the size per file
    is enough; mid-game resizes would show up in `vt_extent['full_region_changes']`.

Decoder API (`tracker/ttyrec.py`):
- `decode(path, mode='settled'|'all', gap_ms=5)` returns a `Frames` object:
  - `t` (µs), `chars`, `attrs`, `fg`, `bg` (uint8 [n, rows, cols]);
  - `cursor` (r, c, visible), `rec` (record index), `events` (show/hide-cursor, clear,
    alt-screen and margin bits accumulated since the previous frame);
  - `meta` (rows, cols, palette, utf8).
- `iter_frames(...)` streams the same data in batches with constant memory, for the 1M-game
  pass.
- `Terminal` is the raw emulator. Helpers: `screen_text`, `row_text`, `ascii_chars`,
  `nh_colors`, `infer_size`, `detect_utf8`.
- Viewer: `python -m tracker.view FILE [frame...] [--grep RE] [--ascii]`.
- Tests: `tests/test_vt.py`, 13 unit tests (wrap, ECH/DCH/ICH, scroll regions with
  SU/SD/RI/IL/DL, charsets, SGR 8/256, OSC skipping, alternate screen, split escapes, UTF-8,
  size inference).

Validation (`validation/results/`):
- `xcheck_pyte.py`: chars and cursor compared on every settled frame against pyte 0.8.2,
  extended with SU/SD (plain pyte lacks CSI S/T, which produced 4,667 false mismatches on
  ValkGDQ-01-15).
  - Local set: 132,530 frames. Sample set: 18,902 frames.
  - Mismatches occur only in the final 1-3 frames per file, after `?1049l`. pyte is fed
    latin-1 text, so raw CP437 or meta bytes compare byte for byte.
- `xcheck_color.py`: fg, bold, reverse, underline and blink on 1.63M non-blank cells of 3
  files. 0 mismatches.
- `xcheck_nle.py`: NLE `_pyconverter`.
  - tty (PR): 100% of frames exact at full size, 85.5% exact at 24x80.
  - curses (ValkGDQ-01-26, aoei-01-12): 0.1-0.2% of frames exact at 24x80, 1.2-3.7% at full
    size, 84-88% cell agreement.
  - libtmt faults: SGR flags test `P0(0)` instead of `P0(i)`
    (`third_party/libtmt/tmt.c:208`), so `38;5;1` clears bold and 38/48 are never parsed;
    DECSTBM is not handled (it falls to the unrecognised branch, `tmt.c:320`); `S`/`T` scroll
    the whole screen (`tmt.c:301-302`); RI is not handled; v1 files are converted with no
    wrap and an extra column (`converter/converter.c:205-210`).
  - The NLE fold of DEC `a` is `|`, because `stripgfx.c:355-356` checks the wrong index, so
    the last mapping wins. Curses-symset corridors therefore come out as walls.

## 4. Screen layouts

### 4.1 tty (win/tty)

- Row 0 is the message line, rows 1-21 the map (columns 0-79), and rows 22-23 the status:
  `offy = min(rows - statuslines, ROWNO + 1)` (`win/tty/wintty.c:1476-1482`). This holds at
  every observed height (24-69). `statuslines:3` (3.6.2+) would move the status to rows
  21-23; it was not seen.
- Menus and text windows are drawn over the map, right-aligned at a column offset (e.g.
  column 71 on PR's 140-column terminal; up to column 193 on a 194-wide one). Multi-page menus
  end with `(end)` or `(1 of 2)` on the row after the last entry. They can overwrite status
  row 22: `... Ch:11 Cha (end)`.
- Message line (`win/tty/topl.c:244-300 update_topl`):
  - A new message joins the current line after two spaces if it fits
    (`n0 + strlen(toplines) + 3 < CO - 8`, `topl.c:257`). Otherwise `--More--` is appended
    straight after the text (`You descend the stairs.--More--`, `topl.c:203-221 more()`) and
    the game waits for a key.
  - `You die...` always gets its own line.
  - Messages longer than the width wrap onto row 1.
  - A message stays on screen until it is overwritten or the message window is cleared
    (normally when the next command starts).
- Inventory listing (`i`): `Weapons` / `a - a blessed +1 quarterstaff (weapon in hands)`,
  with class headers, articles and full `doname` text.
  - Pick-up menus: `Pick up what?` with `a - ...` entries.
  - `Things that are here:` is a text window, ending in `--More--`.
  - Single-item pickups announce themselves on the message line: `o - 3 cream pies.`
  - Prompts list the valid letters: `What do you want to wield? [- ab or ?*]`.

### 4.2 curses (win/curses, 3.6.2+)

Window geometry, identical across the 8 curses files (`validation/geom.py`); boxes are given
as (top, left, bottom, right), inclusive:

| terminal | message window | map | status | perm_invent |
|---|---|---|---|---|
| 35 rows (135-150 cols) | (0,0)-(7,81): 6 lines x 80 | (8,0)-(30,81): 21 x 80 | (31,0)-(34,81): 2 lines | (0,82)-(34,cols-1): 33 lines x (cols-84) |
| 34 rows (128 cols) | (0,0)-(6,81): 5 lines | (7,0)-(29,81) | (30,0)-(33,81) | (0,82)-(33,127): 32 lines x 44 |

- The status window interior is 80 columns. Line 1 is cut at the border, so the title, the
  `S:` score and conditions get truncated: `Master Mind Fla]`, `Lawful S:3`, `Blin+`, `Dea+`.
  When a line is too long, curses squeezes the double spaces down to single ones.
- Message window (`win/curses/cursmesg.c:54-160`):
  - New messages are drawn in bold. They are added on the next line, or after two spaces on
    the same line if they fit. The window scrolls with DECSTBM + SU.
  - When full within one turn, the More prompt is `>>`, not `--More--`
    (`cursmesg.c:196-235`).
  - Old lines stay visible across turns, so **new messages must be found by diffing
    successive frames' message windows, not by reading the window**. `Unknown command '^M'`
    is frequent (players pressing Enter).
- Popup menus and text windows are bordered boxes over the map, entries ` a) a blessed ...`
  with article, paging `(Page 1 of 3) =>` / `<= (Page 2 of 2)`.
  `Things that are here:` and `Pick up what?` also appear as popups.
- **perm_invent** (`win/curses/cursinvt.c:58-148 curses_add_inv`):
  - Entries look like `a) blessed +1 quarterstaff (weapon in hands)`. The article is
    stripped (`cursinvt.c:114-119`), class headers are kept (in the player's `packorder`),
    and entries are cut at the panel width.
  - **Entries past the panel height are dropped with no marker** (`cursinvt.c:86-87`). The
    aoei Valkyrie's inventory exceeds 33 lines.
  - Menucolors apply (BUC colouring varies by player).
  - The panel is redrawn on every inventory change, so a frame-to-frame diff gives a direct
    letter-to-item timeline. Truncated names need completing from `i` menus or pick-up
    messages.

### 4.3 Status lines (`tracker/status.py`, all versions)

- Line 1: `[Name the Rank            ] St:18/01 Dx:11 Co:20 In:5 Wi:8 Ch:10 Lawful S:3`.
  - Brackets come from `hitpointbar` (3.6.1+, `doc/fixes36.1:817`). The HP fraction is shown
    as reverse video across the 30-column title (`botl.c:967 "%-30.30s"`).
  - Without hitpointbar (3.4.3, 3.6.0, and players who disable it), the title is padded with
    spaces.
  - Strength takes the forms `18`, `18/01`..`18/99`, or `18/**`.
  - `S:` (showscore) is optional.
- Line 2: `<loc> $:<gold> HP:<hp>(<max>) Pw:<pw>(<max>) AC:<ac> Xp:<lvl>[/<exp>] T:<turn> <conditions>`.
  - The `$` is the gold glyph, colour-coded.
  - `Xp:` becomes `HD:<n>` while polymorphed. `/exp` needs showexp. `T:` needs time (on in
    every file seen).
  - `<loc>` (`src/botl.c:386-407 describe_level`) is `Dlvl:N`, `Home N` (quest),
    `Fort Ludios`, or an endgame label: `Astral Plane` or `Earth`/`Air`/`Fire`/`Water` in
    3.6.2+; `Astral Plane`/`End Game` before (`doc/fixes36.2:393`).
  - Spacing: tty uses single spaces, curses double spaces, 3.4.3 a mix.
- Conditions seen: Satiated, Hungry, Weak, Fainted, Burdened, Stressed, Overloaded, Blind,
  Deaf, Conf, Stun, Hallu, TermIll, Lev, Fly. Stone, Strngl, Deaf, Lev, Fly and Ride arrived
  in 3.6.1 (`doc/fixes36.1:741`).
- Example 3.4.3 status: `Tmrykr the Thaumaturge    St:12 ... Neutral S:8802` /
  `Dlvl:7  $:1248 HP:0(61) Pw:6(84) AC:9  Xp:8/1811 T:2505`.
- Check: the parsed final status equals the dumplog's final status lines on all 18 fields for
  the 5 complete games (`validation/final_status_vs_dumplog.py`).

### 4.4 Other screens that carry state

- `^X` in normal play shows exact current stats. Pages: Background (role, level, alignment,
  god), Basics (HP, Pw, AC, gold, autopickup), Current Characteristics
  (`Your strength is 14.`), Current Status (`You are flying.`). Seen in Stella frame 5388.
  The intrinsics page (`attributes_enlightenment`) appears only with MAGICENLIGHTENMENT,
  that is in wizard/explore mode, under enlightenment, or at game end
  (`src/cmd.c:3165-3174, 1792-1811`).
- End-of-game disclosure is often skipped, so do not rely on it:
  - The disclosure sequence is DYWYPI (`Do you want your possessions identified? [ynq] (y)`,
    which shows the identified inventory), then attributes with Final Attributes, vanquished,
    genocided, conduct and dungeon overview.
  - The 3 complete GDQ speedrun ttyrecs end exactly at the DYWYPI prompt: the player hangs
    up, and the dumplog is written anyway.
  - Stella declined DYWYPI, then went through attributes (with Final Attributes),
    vanquished, genocided, conduct and overview.
  - aoei skipped it all.
  - So the identified inventory is never on screen in the 5 complete local games. The dumplog
    is the end-state truth (`validation/end_sequence.py`).
- Role selection screens at the start (`Pick a role or profession`), and the opening legend
  (`It is written in the Book of Anhur:` ... `--More--`).

## 5. Pairing (local data)

ttyrec name = xlog `starttime` (UTC, exact to the second for all 9 files) = dumplog file name
`<player>-<starttime>.nh366.txt`. "Complete" means the last record lies within 2 minutes of the
xlog `endtime`.

| ttyrec | ver | ui | size | role | records | settled | status T seen / xlog turns | game start->end (UTC) | last record | complete | dumplog |
|---|---|---|---|---|---|---|---|---|---|---|---|
| PR-2020-10-24.03:48:31 | 3.6.6 | tty | 33x140 | Wiz Elf | 7202 | 4926 | 1..3477 / 9666 | 10-24 03:48->10-27 04:09 | 10-24 04:22 | no | PR-1603511311.nh366.txt |
| StellaSchnella-2021-03-10.19:07:40 | 3.6.6 | curses | 34x128 | Wiz Elf | 75975 | 17849 | 1..6527 / 6527 | 03-10 19:07->03-11 00:30 | 03-11 00:31 | yes | StellaSchnella-1615403260.nh366.txt |
| TouGDQ-2021-02-16.20:32:28 | 3.6.6 | curses (256c) | 35x140 | Tou Hum | 109848 | 24400 | 1..22108 / 22108 | 02-16 20:32->21:54 | 02-16 21:54 | yes | TouGDQ-1613507548.nh366.txt |
| ValkGDQ-2021-01-15.00:56:59 | 3.6.6 | curses (256c) | 35x145 | Val Dwa | 91564 | 28261 | 1..22756 / 22756 | 01-15 00:56->02:25 | 01-15 02:25 | yes | ValkGDQ-1610672219.nh366.txt |
| ValkGDQ-2021-01-16.04:05:45 | 3.6.6 | curses (256c) | 35x145 | Val Dwa | 7604 | 1883 | 1..2332 / 16285 | 01-16 04:05->05:08 | 01-16 04:11 | no | ValkGDQ-1610769945.nh366.txt |
| ValkGDQ-2021-01-26.21:31:34 | 3.6.6 | curses (256c) | 35x145 | Val Dwa | 28919 | 6754 | 1..8759 / 21922 | 01-26 21:31->23:02 | 01-26 21:51 | no | ValkGDQ-1611696694.nh366.txt |
| WizGDQ-2021-01-31.03:40:51 | 3.6.6 | curses (256c) | 35x150 | Wiz Elf | 77932 | 16308 | 1..15117 / 15117 | 01-31 03:40->04:37 | 01-31 04:37 | yes | WizGDQ-1612064451.nh366.txt |
| aoei-2021-01-12.22:19:11 | 3.6.6 | curses | 35x135 | Val Dwa | 42433 | 11515 | 1..7996 / 14871 | 01-12 22:19->01-14 02:14 | 01-13 00:41 | no | aoei-1610489951.nh366.txt |
| aoei-2021-03-14.19:12:06 | 3.6.6 | curses | 34x128 | Pri Elf | 90765 | 20634 | 1..11813 / 11813 | 03-14 19:12->21:45 | 03-14 21:45 | yes | aoei-1615749126.nh366.txt |

- The 4 incomplete files are part 0 of multi-session games. The later parts cannot be found
  by name: archive.alt.org returns 403 for directory listings and for wrong names.
- For a partial game the dumplog is the truth only at the game's end, not at the file's end.
- All are ascensions. This set says nothing about typical games; it is format coverage only.

Multi-version samples (`data/samples/`, every one a complete single-session death):

| sample | xlog ver | banner | ui | size | symbols | records | settled | T seen / turns | dumplog |
|---|---|---|---|---|---|---|---|---|---|
| tmrykr-2011-01-01.11:40:05 | 3.4.3 | 3.4.3 | tty | 24x80 | ascii | 1935 | 1933 | 1..2505 / 2505 | yes (3.4.3 NAO format) |
| Jughead-2012-03-29.19:57:00 | 3.4.3 | 3.4.3 | tty | 40x119 | ascii | 1677 | 1669 | 1..2312 / 2312 | yes |
| MonMon-2018-05-31.12:19:02 | 3.6.0 | 3.6.0 | tty | 35x146 | ascii | 2342 | 2103 | 1..1992 / 1992 | no |
| spiridion-2018-10-31.22:29:22 | 3.6.1 | 3.6.1 | tty | 24x80 | IBM (CP437) | 2782 | 1631 | 1..2115 / 2115 | yes |
| AndyInNYC-2019-05-24.02:28:16 | 3.6.2 | 3.6.2 | tty | 37x153 | ascii | 4801 | 3068 | 1..4112 / 4112 | no |
| spiridion-2019-05-17.12:55:15 | 3.6.2 | 3.6.2 | tty | 24x80 | IBM (CP437) | 3967 | 2312 | 1..2821 / 2821 | no |
| needler-2019-09-16.16:37:55 | 3.6.3 | 3.6.2 | tty | 26x92 | ascii | 3718 | 1918 | 1..2565 / 2565 | no |
| caymanjim-2020-02-20.18:52:50 | 3.6.4 | 3.6.4 | tty | 69x194 | DEC | 3037 | 1824 | 1..1923 / 1923 | yes |
| DaveT-2021-12-17.02:35:48 | 3.6.6 | 3.6.6 | tty | 51x143 | ascii | 4488 | 2444 | 1..3402 / 3402 | yes |

Inventory visibility (`validation/inv_views.py`):
- Settled frames showing a multi-class item list (`i`, pick-up, DYWYPI): curses 1.2-6.4%;
  tty PR 3.3%; tty samples 0.1-2.4% (2-46 frames per game).
- perm_invent is on screen in 99.3-100% of curses frames.

## 6. Dumplogs (end-of-game truth; parser `tracker/dumplog.py`)

The 3.6.1+ built-in DUMPLOG (`doc/fixes36.1:884`) has these sections, in order. All 391 local
dumplogs parse with no missing core field.

1. Version line: `Unix NetHack Version 3.6.6-0 ...`.
2. `Game began YYYY-MM-DD HH:MM:SS, ended ...` (server-local time, which equals UTC on NAO;
   it matches the xlog).
3. Identity line: `<name>, <align> <gender> <race> <Role>`.
4. Final map, then the 2 tty-format status lines.
5. `Latest messages:`, the last messages (50 in the files checked). In 3.6.1 this includes the typed answers to
   prompts.
6. `Inventory:` with class headers (one-space indent; 3.6.1 sometimes adds `Wands    ('/')`)
   and `  x - <fully identified doname>` entries. This is the identified (DYWYPI) inventory:
   BUC, enchantment, charges `(0:5)`, `(being worn)` / `(weapon in hand)` / `(on left hand)`.
7. `Contents of the <container>[ named X]:` blocks, one per carried container whose
   contents are listed.
8. `<Name>'s attributes:`, made of:
   - Background: role, level, alignment, god, location, turns, phase of moon, experience
     points, score.
   - Basics: HP, Pw, AC, wallet, autopickup. Missing from all 128 nh361 files, present in all
     263 nh363-366 files.
   - Final Characteristics: `Your strength was 18/10 (limit:18/100)`, with peak and limit.
   - Final Status: hunger, encumbrance, wielded weapon and skill, blindness and similar.
   - **Final Attributes**: the intrinsic and extrinsic list (`fire resistant`,
     `telepathic`, `very fast`, `reflection`, luck, protection `(+9)`, `polymorph control`,
     life saving, deaths survived; 111 distinct phrasings across the 391 files).
9. `Vanquished creatures:` + `N creatures vanquished.`
10. `Genocided or extinct species:` (or `Genocided species:` / `Extinct species:`).
11. `Voluntary challenges:` (conduct text; wish counts).
12. Dungeon overview (`The Dungeons of Doom: levels 1 to 29`, branch levels, features,
    annotations).
13. Closing summary (`You went to your reward with N points,` ... `after M moves.`,
    `You were level L with a maximum of H hit points when you ascended.`).

The NAO 3.4.3 dumplog is a different, NAO-patched format (`data/samples/tmrykr-*.nh343.txt`).
It has `Your inventory`, `Final attributes` (no trailing periods, plus
`Your alignment was 22`), `Spells known in the end` (with fail %), `Vanquished creatures`,
conduct, a dungeon overview and `Game over:`. `tracker/dumplog.py` does not parse it yet.

**Truth is only at the end.** A dumplog or DYWYPI describes the final state with every item
identified. The ttyrec shows the player's view: unidentified appearances (`scroll labeled
ASHPD SODALG`), user names (`wand called van`, `bag called what`), and unknown BUC. To map
appearances to true identities, take the per-game appearance table that the end state
reveals (and the identifications seen during play), and apply it backwards. Items used up
before the end may never be identified.

## 7. xlogfile fields (end-of-game metadata; `ingest.py`)

- 3.6 files are tab-separated `key=value`; 3.4.3 and older (`xlogfile.full.txt`) use `:`.
- Keys in 3.6: version, points, deathdnum, deathlev, maxlvl, hp, maxhp, deaths, deathdate,
  birthdate, uid, role, race, gender, align, name, death, conduct, turns, achieve, realtime,
  starttime, endtime, gender0, align0, flags. `while` (helplessness) appears on about 4% of
  lines, and NLE appends it to `death`.
- Bitfields (`src/topten.c`):
  - `flags` (`:391 encodexlogflags`): 0x1 wizard, 0x2 explore, 0x4 no bones loaded. The local
    games are 0x4, except PR = 0x0 (a bones level was loaded).
  - `conduct` (`:406`): 0x1 foodless, 0x2 vegan, 0x4 vegetarian, 0x8 atheist, 0x10 weaponless,
    0x20 pacifist, 0x40 illiterate, 0x80 polypileless, 0x100 polyselfless, 0x200 wishless,
    0x400 artifact-wishless, 0x800 genocideless. A set bit means the conduct was kept.
  - `achieve` (`:439`): 0x1 bell, 0x2 Gehennom, 0x4 candelabrum, 0x8 book, 0x10 invoked,
    0x20 amulet, 0x40 in endgame, 0x80 on Astral, 0x100 ascended, 0x200 Mines luckstone,
    0x400 Sokoban prize, 0x800 killed Medusa, 0x1000+ roleplay (blind, nudist).
- End-of-game truth useful to the tracker:
  - role, race, gender and alignment, both start (`gender0`, `align0`) and final;
  - `turns`; `maxlvl`; `hp`/`maxhp`; `points`; the `death` text;
  - `starttime`/`endtime`/`realtime`, for pairing and completeness checks.
- No inventory or intrinsics. The conduct and achieve bits constrain the history (e.g.
  wishless means no wish events; achieve says whether the Sokoban prize or luckstone was
  obtained).

## 8. Version differences that matter for parsing (3.4.3 .. 3.6.6)

- curses exists only in 3.6.2+ (`doc/fixes36.2:718-727`). Everything older is tty.
- hitpointbar and the DUMPLOG compile option arrived in 3.6.1 (`fixes36.1:817,884`). NAO's
  3.4.3 dumplogs are its own patch.
- Status conditions Stone, Strngl, Deaf, Lev, Fly and Ride arrived in 3.6.1 (`fixes36.1:741`).
- Endgame location label changed in 3.6.2 (`fixes36.2:393`).
- `statuslines:3`, a 3-line status layout, arrived in 3.6.2 for both tty and curses
  (`fixes36.2:547,711-713`). Not seen in any file here, but the parser must allow it.
- tty no longer cuts status lines at 80 columns on wide terminals as of 3.6.0
  (`fixes36.0:959`).
- Message wording drifts across releases; consult `doc/fixes36.*` while building the message
  catalogue. The 3.6.6 source for that catalogue is the lean tree's `src/` or
  NetHack 3.6.6 `src/`.
- The banner version can lag the real binary (needler: banner 3.6.2, xlog 3.6.3, binary dir
  `nh362.20190528`).

## 9. Throughput (`validation/bench.py`, one core)

| step | rate |
|---|---|
| bz2 decompress (Python `bz2`) | 58 MB/s of output |
| size-inference pass (C, no snapshots) | ~350 MB/s |
| emulation only | 377 MB/s |
| settled frames, chars + attrs | 212 MB/s, 245K frames/s |
| settled frames, all 4 planes | ~130 MB/s |

- Per game: a 1.5-hour curses ascension (25 MB raw, 28K settled frames) takes about 0.5 s;
  short tty games take milliseconds.
- For NLD-NAO, 2-3 TB raw (estimated) is about 15-20 core-hours of decompression plus
  decoding, under an hour on 32 cores at nice 10.
- The tracker's per-frame Python work will dominate. At ~50 µs per frame it would run at about
  20K frames/s per core.

## 10. Implications for the tracker (next step)

1. Detect the interface per frame: `screen.is_curses` (DEC `l` at the origin). Parse the
   status with `screen.status`, which handles both interfaces and the 2-line forms of every
   version above (`statuslines:3` is not handled yet).
2. curses games give an almost continuous inventory listing (perm_invent diffs). Truncated
   names and dropped entries need completing from `i` menus, pick-up messages and
   end-of-game truth.
3. tty games need event tracking from messages: `x - item.` pickups, prompts listing letters,
   wear/wield/remove/drop/use messages. The occasional `i` snapshot acts as a resync point.
4. Find messages by diffing: tty row 0 (plus `--More--` continuations), and the curses message
   window (scrolling history, `>>`).
5. Intrinsics are not shown during play, except under enlightenment and at game end. They have
   to be inferred from messages (`You feel healthy.` / `You feel especially healthy.` at
   `src/eat.c:907`, `You feel a strange mental acuity.` at `eat.c:930`, ...) using a catalogue built from the 3.6.6 source, and checked against Final
   Attributes.
6. Validate: in-game stats against status and `^X`; the final state against DYWYPI or the
   dumplog, using complete single-file games or reassembled multi-part games.
