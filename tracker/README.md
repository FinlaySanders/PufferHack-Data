# tracker

A recording (ttyrec) holds what the player's terminal showed, nothing more. The tracker replays it screen by screen
and keeps a running account of what the hero holds and is, the way a careful spectator would: status-line stats, the
inventory letter by letter (count, BUC, enchantment, charges, worn slot, what is inside each bag, and how sure it is),
intrinsics and extrinsics with their source, spells, skills, Luck, alignment, prayer timeout and conduct. With the
game's end-of-game dump it also checks the final state and learns the true type of every appearance the game
identified. It reads NetHack 3.6.6 and 3.6.7, the versions NLE plays. How it works, in full: `docs/tracker.md`.

The C is in `src/`, by layer:

| layer | files | what it does |
|---|---|---|
| terminal | `vt.c` | replays the ttyrec records through a terminal emulator |
| frames | `frames.c` | waits for each screen to settle, then reads the messages (with `--More--` chains), the status lines, menus and text windows, the curses side panel, and what the map shows of the level |
| state | `track.c`, `items.c`, `select.c`, `windows.c`, `rules.c` | a state machine over that stream: each message goes through the rules that change the item list; every full inventory listing resyncs it; the answer to a "what do you want to use?" prompt is not on screen, so the item used is inferred from what follows (a message naming it, its effect, the AC change, the next prompt's letters) |
| item names | `doname.c` | NetHack's object-name grammar both ways: "a blessed +2 gray dragon scale mail (being worn)" to its parts and back |
| properties | `props.c`, `ident.c`, `cops.c`, `luck.c` | intrinsics from the level tables and gain and loss messages; identification; the catalogue's inventory operations; what moves or shows Luck, the alignment record and the prayer timeout |
| levels | `levels.c` | the branch and special level of every level visited: the fixed special-level maps, landmark messages, the stairs graph, the map style |
| end of game | `reconcile.c` | parses the dump and compares it with the final state; each appearance's true type is written back |
| ledgers | `ledger.c` | Luck, the prayer timeout, the god's anger and the alignment record at any point, and the species genocided by then |
| trajectory | `snap.c` | the state at every step with item identities, the profile points (first arrival at each special level and branch) and each one's health (how long since the last full listing, bags not seen), written as `docs/outputs.md` says |
| accuracy | `check.c` | the end of a game against its dump, counted as `check.py` reports it |
| driver | `game.c`, `phtrack.c` | a bundle's sessions in order (the longest chain whose first turns never go back), the summary; the command line |
| support | `base.h`, `jv.c`, `rx.c` | arena allocator, byte slices and JSON values; the matcher for the tracker's regular expressions |

## Use

```
make                                   # build/phtrack and build/libtracker.so (gcc, libbz2, zlib)
build/phtrack DIR OUT TRACKER          # a bundle (ingest.py) -> its trajectory; how it went on stdout, as JSON
build/phtrack DIR --check              # the end of the game against its dump
build/phtrack DIR --messages           # every message, TURN<TAB>TEXT
build/phtrack DIR --timeline OUT       # the rows and summary as JSON
```

`track.py` and `check.py` run `phtrack`. From Python, `binding.py` reaches the same code through `libtracker.so`, for
the tests and the generator tools, and `trajectory.py` reads the trajectories (`docs/outputs.md`):

```
from tracker import binding
tl = binding.bundle('data/games/nao/PLAYER/STARTTIME')             # as phtrack tracks it
tl = binding.track(['s1.ttyrec.bz2', 's2.ttyrec.bz2'],             # or recordings, in order
                   dumplog='dump.txt', hero=binding.hero_from_xlog('Val,Dwa,Fem,Law'), version='3.6.6')
tl.rows[-1]['stats'], tl.summary['final_inv'], tl.summary['reconcile']
st, tl = binding.states('s1.ttyrec.bz2', [100, 200])               # the tracker after frames 100 and 200
```

`python tracker/view.py FILE FRAME` prints a recording's decoded screen at a frame.

## Patterns and tables are data

The tracker matches 423 regular expressions: 229 written by hand in `patterns.txt` (`NAME<TAB>pattern`, Python `re`
syntax) and the catalogue's (`nethack/catalog.json`). `gen_rx.py` compiles them into programs for `rx.c` and writes
the rule tables from `rules.json` and the catalogue; `gen_tables.py` writes the character classes, message joins,
object table, special-level maps and monster table from `nethack/*.json`. Both write into `tables/`, which nothing
else writes. After changing a pattern, a rule or a data file, run `make gen` and `make`; CI fails if a generated file
is stale.

## Checks

`make test` (everything in `tests/`), `make check` (accuracy against the end-of-game dumps, the table in the root
README) and `make asan` (`phtrack` under AddressSanitizer and UndefinedBehaviorSanitizer over every fixture game, in
every mode). The tracker was first written in Python (at commit dda3e9a) and ported to C; how the two were compared is
in `docs/validation.md`.

Conventions: strings are screen bytes (`S`, not NUL-terminated; bytes >= 128 are CP437 characters); a missing string
is `p == NULL`, a missing number is `NONE`; all per-game memory comes from an `Arena`.
