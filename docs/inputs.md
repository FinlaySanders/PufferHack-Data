# The inputs: ttyrecs, dumps and xlogfiles

What a NAO game leaves behind, and what the tracker reads from each part. Line references `file.c:N` are to the
NetHack 3.6.6 source.

- **ttyrec**: the terminal output of each session, bz2-compressed, one file per session. This is all the tracker sees
  during play.
- **dump**: the end-of-game dump (`dump.txt` in a bundle), the hero's true state when the game ended. The tracker
  checks its end state against it and learns the true types of the appearances the hero carried.
- **xlogfile line**: the game's metadata (`game.json` in a bundle): role, race, gender and alignment, turns, times,
  conduct and achievement bits.

## 1. ttyrec

- **Record**: `int32 sec, int32 usec, uint32 len` (little-endian) followed by `len` bytes of terminal output. There
  is no channel byte and no keystrokes (NLE's own ttyrecs add those; NAO's do not).
- **Times** are the server wall clock in UTC. The file name is the session start in UTC,
  `<player>/YYYY-MM-DD.HH:MM:SS.ttyrec.bz2`. The dgamelaunch banner in record 0 gives `Player:`, `Game: NetHack
  3.6.6`, `Server:`, `Filename:` and `Time: (<epoch>)`. The banner's version can be stale; the xlogfile's is the
  game's.
- **Records are capped at 4095 bytes.** Big redraws span several records less than 1 ms apart, and escape sequences
  can be split across records, so the emulator keeps its parser state between writes.
- **Settled frames.** Gaps between records fall into two groups: under 1 ms inside a burst (one screen update), tens
  of ms to seconds between inputs. Burst counts barely move between 2 ms and 20 ms thresholds (17,731 to 18,042 bursts
  in one 6,527-turn game), so a settled frame is the last record before a gap of at least 5 ms: about 0.7 to 1.4 per
  game turn. `delay_output` animations (zaps, thrown objects) add bursts inside one action.
- **Start of file**: `ESC[2J` and the banner, then `ESC[?1049h` (alternate screen). NAO's builds also write linker
  warnings (`libncurses.so.5: no version information available`) to the main screen, where the real terminal wraps
  them, so the screen size is inferred from the alternate screen only (section 2).
- **End of file**: the end-of-game disclosure (possessions, attributes, conduct...), then `ESC[?1049l`, which restores
  the main screen, then `Be seeing you...` or `Goodbye`.
- **Several sessions**: each restore after a save starts a new file. A ttyrec belongs to a player's game when its start
  lies between `starttime - 5 min` and `endtime` (NLE's `populate_db.py:assign_ttyrecs_to_games`, reimplemented in
  `ingest.py`). A bundle lists its sessions in order; the tracker keeps the longest chain whose first turns never go
  back (`game.c`).

## 2. Terminal features

The sequences the recordings use:

| family | sequences |
|---|---|
| tty | `CUP ESC[r;cH`, `ESC[H`, `ESC[K`, `ESC[nJ`, `ESC[A`, `ESC[C`, BS, CR, LF; SGR `0 1 7 4 24 30-37`; `?1049h/l`; DEC graphics via `ESC(0`/`ESC(B` (and `ESC)0` with SO/SI); 256-colour `38;5;N`, N < 8, under some terminfo |
| curses | everything in the tty row, plus `ESC[t;br` (DECSTBM), `ESC[nS`/`ESC[nT` (scroll the region up/down), `ESC M` (RI), `ESC[nX` (ECH), `ESC[nd` (VPA), `ESC[nG` (CHA), `?25l/h`, `?12l`, `?7l/h` (autowrap), `?1h/l`, `ESC=`/`ESC>`, `ESC7/8`, SGR `0;1`, `0;7`, `0;1;7`, `39;49`, `44`/`48;5;4` backgrounds; 256-colour streams use `38;5;N` and OSC `ESC]4;N;rgb:..ESC\` (palette setup) |

`tracker/src/vt.c` implements all of them; no recording checked used a sequence it does not know.

- **Symbols** (`dat/symbols`):
  - ASCII.
  - DECgraphics: walls are DEC `x q l k m j n t u v w`; floor, doorway and ice are `~` (centred dot); open doors are
    `a` (checkerboard); pools and lava are `` ` `` (diamond).
  - the curses symset (`dat/symbols:535`): the same, but corridors are DEC `a` and doors are plain ASCII. Curses
    window borders are also DEC line drawing.
  - IBMgraphics: raw CP437 bytes (`0xB3`, `0xC4`, `0xFA` room, `0xFE` door, `0xB0`/`0xB1` corridors, `0xF4` fountain,
    `0xF7` water).
  - Curses sometimes prints a symbol's raw meta byte in message text (farlook: `0xFE  a doorway or the floor of a
    room...`).
  - So a DEC or CP437 cell means different things under different symsets. The emulator keeps the raw letter or byte
    with an `ATTR_DEC` flag; UTF-8 output is detected and folded to the same convention.
- **Colours**: 8-colour streams (tty, and curses with fewer than 16 colours) use SGR 30-37 with bold as bright;
  256-colour curses uses `38;5;N` with N = NetHack colour 1-6 and 9-15, 17 standing in for black
  (`CURSES_DARK_GRAY`, `include/wincurs.h:39`, `win/curses/cursinit.c:396-401`). The tracker reads text, not colour.
- **Terminal size** is not 24x80: 24x80, 26x92, 33x140, 34x128, 35x135..150, 37x153, 40x119, 51x143 and 69x194 were
  seen. Rows come from cursor addressing (CUP, VPA) and the full-screen DECSTBM `ESC[1;Nr` curses emits; columns from
  CUP and CHA and from cells written on the alternate screen (`frames.c ct_size`). No recording checked resized the
  terminal mid-game.

## 3. Screen layouts

### 3.1 tty (win/tty)

- Row 0 is the message line, rows 1-21 the map (columns 0-79), and rows 22-23 the status:
  `offy = min(rows - statuslines, ROWNO + 1)` (`win/tty/wintty.c:1476-1482`), at every height seen. `statuslines:3`
  would move the status to rows 21-23; it was not seen.
- Menus and text windows are drawn over the map, right-aligned at a column offset (column 71 on a 140-column
  terminal, up to column 193 on a 194-wide one). Multi-page menus end with `(end)` or `(1 of 2)` on the row after the
  last entry, and can overwrite status row 22: `... Ch:11 Cha (end)`.
- Message line (`win/tty/topl.c:244-300 update_topl`):
  - A new message joins the current line after two spaces if it fits (`n0 + strlen(toplines) + 3 < CO - 8`,
    `topl.c:257`). Otherwise `--More--` is appended straight after the text (`You descend the stairs.--More--`,
    `topl.c:203-221 more()`) and the game waits for a key.
  - `You die...` always gets its own line. Messages longer than the width wrap onto row 1.
  - A message stays on screen until it is overwritten or the message window is cleared (normally when the next
    command starts).
- Inventory listing (`i`): `Weapons` / `a - a blessed +1 quarterstaff (weapon in hands)`, with class headers,
  articles and the full `doname` text. Pick-up menus are `Pick up what?` with `a - ...` entries; `Things that are
  here:` is a text window ending in `--More--`; single-item pickups announce themselves on the message line (`o - 3
  cream pies.`); prompts list the valid letters (`What do you want to wield? [- ab or ?*]`).

### 3.2 curses (win/curses)

Window geometry; boxes are (top, left, bottom, right), inclusive:

| terminal | message window | map | status | perm_invent |
|---|---|---|---|---|
| 35 rows (135-150 cols) | (0,0)-(7,81): 6 lines x 80 | (8,0)-(30,81): 21 x 80 | (31,0)-(34,81): 2 lines | (0,82)-(34,cols-1): 33 lines x (cols-84) |
| 34 rows (128 cols) | (0,0)-(6,81): 5 lines | (7,0)-(29,81) | (30,0)-(33,81) | (0,82)-(33,127): 32 lines x 44 |

- The status window interior is 80 columns. Line 1 is cut at the border, so the title, the `S:` score and conditions
  get truncated: `Master Mind Fla]`, `Lawful S:3`, `Blin+`, `Dea+`. When a line is too long, curses squeezes the double
  spaces down to single ones.
- Message window (`win/curses/cursmesg.c:54-160`): new messages are drawn in bold, added on the next line or after two
  spaces on the same line if they fit; the window scrolls with DECSTBM + SU. When it fills within one turn the More
  prompt is `>>`, not `--More--` (`cursmesg.c:196-235`). Old lines stay visible across turns, so **new messages are
  found by diffing successive frames' message windows, not by reading the window**. `Unknown command '^M'` is frequent
  (players pressing Enter).
- Popup menus and text windows are bordered boxes over the map, entries ` a) a blessed ...` with the article, paging
  `(Page 1 of 3) =>` / `<= (Page 2 of 2)`.
- **perm_invent** (`win/curses/cursinvt.c:58-148 curses_add_inv`), on screen in 99.3-100% of curses frames:
  - Entries look like `a) blessed +1 quarterstaff (weapon in hands)`: the article is stripped
    (`cursinvt.c:114-119`), class headers are kept (in the player's `packorder`), and entries are cut at the panel
    width.
  - **Entries past the panel height are dropped with no marker** (`cursinvt.c:86-87`); a big inventory exceeds 33
    lines.
  - The panel is redrawn on every inventory change, so a frame-to-frame diff gives a letter-to-item timeline. Cut
    names are completed from the object table, the earlier row, `i` menus and pick-up messages.

### 3.3 Status lines

- Line 1: `[Name the Rank            ] St:18/01 Dx:11 Co:20 In:5 Wi:8 Ch:10 Lawful S:3`. The brackets come from
  `hitpointbar`; the HP fraction is shown as reverse video across the 30-column title (`botl.c:967 "%-30.30s"`).
  Without hitpointbar the title is padded with spaces. Strength is `18`, `18/01`..`18/99` or `18/**`; `S:`
  (showscore) is optional.
- Line 2: `<loc> $:<gold> HP:<hp>(<max>) Pw:<pw>(<max>) AC:<ac> Xp:<lvl>[/<exp>] T:<turn> <conditions>`. The `$` is the
  gold glyph; `Xp:` becomes `HD:<n>` while polymorphed; `/exp` needs showexp and `T:` the time option. `<loc>`
  (`src/botl.c:386-407 describe_level`) is `Dlvl:N`, `Home N` (the quest), `Fort Ludios`, or `Astral Plane`,
  `Earth`, `Air`, `Fire`, `Water`. tty separates fields by single spaces, curses by double spaces.
- Conditions: Satiated, Hungry, Weak, Fainting, Fainted; Burdened, Stressed, Strained, Overtaxed, Overloaded; Stone,
  Slime, Strngl, FoodPois, TermIll, Blind, Deaf, Stun, Conf, Hallu, Lev, Fly, Ride, and their abbreviations when the
  line is long (`catalog_meta.json status_tokens`).

### 3.4 Other screens that carry state

- `^X` shows the current stats: Background (role, level, alignment, god), Basics (HP, Pw, AC, gold, autopickup),
  Current Characteristics (`Your strength is 14.`), Current Status (`You are flying.`). The intrinsics page appears
  only under enlightenment and at the end of the game (`src/cmd.c:3165-3174, 1792-1811`).
- The end-of-game disclosure is often skipped, so nothing relies on it: `Do you want your possessions identified?
  [ynq] (y)` shows the identified inventory, then the attributes (with Final Attributes), vanquished, genocided,
  conduct and the dungeon overview. Speedrunners hang up at the first question; the dump is written anyway. The
  tracker keeps what the disclosure shows apart from the state (`final_identified`, `final_attributes`).

## 4. Dumps

NetHack's DUMPLOG has these sections, in order:

1. Version line: `Unix NetHack Version 3.6.6-0 ...`.
2. `Game began YYYY-MM-DD HH:MM:SS, ended ...` (server time, UTC on NAO; it matches the xlogfile).
3. Identity line: `<name>, <align> <gender> <race> <Role>`.
4. The final map, then the 2 tty-format status lines.
5. `Latest messages:`, the last messages.
6. `Inventory:` with class headers (one-space indent) and `  x - <fully identified doname>` entries: the identified
   inventory, with BUC, enchantment, charges `(0:5)`, `(being worn)`, `(weapon in hand)`, `(on left hand)`.
7. `Contents of the <container>[ named X]:` blocks, one per carried container whose contents are listed.
8. `<Name>'s attributes:`: Background (role, level, alignment, god, location, turns, phase of the moon, experience
   points, score); Basics (HP, Pw, AC, wallet, autopickup); Final Characteristics (`Your strength was 18/10
   (limit:18/100)`); Final Status (hunger, encumbrance, wielded weapon and skill, blindness and the like); **Final
   Attributes**, the intrinsics and extrinsics (`fire resistant`, `telepathic`, `very fast`, `reflection`, Luck,
   protection `(+9)`, `polymorph control`, life saving, deaths survived).
9. `Vanquished creatures:` and `N creatures vanquished.`
10. `Genocided or extinct species:` (or `Genocided species:` / `Extinct species:`).
11. `Voluntary challenges:` (the conduct, with the wish count).
12. The dungeon overview (`The Dungeons of Doom: levels 1 to 29`, branch levels, features, annotations).
13. The closing summary (`You went to your reward with N points,` ... `after M moves.`, `You were level L with a
    maximum of H hit points when you ascended.`).

`reconcile.c` reads sections 1, 4, 6, 7, 8, 11 and 13.

**Truth is only at the end.** A dump describes the final state with every item identified. The recording shows the
player's view: unidentified appearances (`scroll labeled ASHPD SODALG`), the player's own names (`wand called van`,
`bag called what`) and unknown BUC. The game's appearance table, which the end reveals, maps appearances back to true
types for the whole game; items used up before the end may never be identified.

## 5. xlogfile lines

- Tab-separated `key=value`: version, points, deathdnum, deathlev, maxlvl, hp, maxhp, deaths, deathdate, birthdate,
  uid, role, race, gender, align, name, death, conduct, turns, achieve, realtime, starttime, endtime, gender0, align0,
  flags; `while` (helplessness) on about 4% of lines.
- Bit fields (`src/topten.c`):
  - `flags` (`:391 encodexlogflags`): 0x1 wizard, 0x2 explore, 0x4 no bones loaded.
  - `conduct` (`:406`): 0x1 foodless, 0x2 vegan, 0x4 vegetarian, 0x8 atheist, 0x10 weaponless, 0x20 pacifist, 0x40
    illiterate, 0x80 polypileless, 0x100 polyselfless, 0x200 wishless, 0x400 artifact-wishless, 0x800 genocideless. A
    set bit means the conduct was kept.
  - `achieve` (`:439`): 0x1 bell, 0x2 Gehennom, 0x4 candelabrum, 0x8 book, 0x10 invoked, 0x20 amulet, 0x40 in the
    endgame, 0x80 on Astral, 0x100 ascended, 0x200 Mines luckstone, 0x400 Sokoban prize, 0x800 killed Medusa, 0x1000+
    roleplay (blind, nudist).
- The tracker takes the hero (`role`, `race`, `gender0`, `align0`), `version` and `turns` from it; `ingest.py` uses
  `starttime`, `endtime` and `death` to find the recordings and choose the games.

## 6. 3.6.6 and 3.6.7

NAO's games are 3.6.6 from March 2020 and 3.6.7 from 17 February 2023 (a game started on 3.6.6 is finished on it).
The two differ in fixes, not formats: the screen layouts, status lines and dump sections above are the same, and the
catalogue records which messages each version has (`nethack/raw/msgs_3.6.6.json`, `msgs_3.6.7.json`).

NAO's 3.6.6 is not the 3.6.6 release: its dumps say `Version 3.6.6-0 post-release`, built from the NetHack-3.6 branch
(36ee1849 in 2020) and later from master (68a0ebdf), so it already prints some of 3.6.7's text. The priest's
protection line is one: 3.6.6 games on NAO print 3.6.7's `"Thou hast been rewarded for thy devotion."`. The tracker
therefore accepts both versions' wording in every game.

## 7. Settings

`paths.py` reads these from the environment, or from `local.env` at the root (`NAME=VALUE` lines, not in git):

| name | what | default |
|---|---|---|
| `PHDATA` | the data root: `data/games/`, `tracked/` | this checkout |
| `PUFFERHACK` | a built PufferHack checkout | |
| `PH_TOOLS` | where the built `build_ckpts` is | `engine/` |
| `PH_CORPORA` | PufferHack's key-log corpora (`pufferhack-corpus-*.tar.gz`), for `groundtruth/` | |

The tracker needs gcc, libbz2 and zlib; the scripts need Python, and the tests numpy and pytest. A checkpoint is valid
only in the PufferHack build that made it.
