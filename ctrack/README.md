# ctrack: the tracker in C

The same tracker as `tracker/`, in C; `track.py` and `check.py` run it. Over 1,368 games it took 2,295 s of CPU
against Python's 8,565 s, the parts still in Python included. The Python tracker stays the reference: each C file is
a port of one Python module with the same function names, and the two must give the same timeline byte for byte.

| C file | Python module | what it does |
|---|---|---|
| `base.h` | - | arena allocator, byte slices, JSON buffer, small string helpers |
| `frames.c` | `ttyrec.py`, `frames.py`, the level map of `levels.py` | bytes to settled frames, messages, status, windows |
| `doname.c` | `doname.py` | item text to its parts and back, plurals, the object table |
| `rx.c` | Python `re` | a small matcher that runs the tracker's own regular expressions |
| `items.c`, `select.c`, `windows.c` | the item half of `state.py` | the item list: slots, containers, prompts, menus |
| `rules.c`, `ident.c` | the message handlers of `state.py` | what each message does to the item list |
| `props.c`, `cops.c` | `props.py`, `cops.py` | intrinsics, spells and skills; container operations |
| `luck.c` | `luck.py`, `piety.py` | Luck, alignment and prayer bookkeeping |
| `track.c`, `ctk.py`, `cfront.py` | the rest of `state.py` | the per-session loop and the rows; `ctk.track` stands in for `state.track` |
| `tk_main.c` | - | a command-line driver over decompressed recordings, for sanitizers and profilers |

Still in Python for each game: the first-turn scan, level classification, the dump comparison and the writer.

## One source for patterns and tables

The tracker has 408 regular expressions and 65 message rules. They are not rewritten by hand: `gen_rx.py` reads
every compiled pattern from the Python modules and emits it as a program for `rx.c` (`rx_tab.inc`, `*_tab.h`), and
`gen_tables.py` writes the character classes, message joins and object table (`chars.inc`, `tables.inc`,
`objects.inc`) from the Python tables. A pattern changed in Python changes in C on the next generation; CI fails if a
generated file is stale.

## Checks

- `check.py` tracks every fixture game with both trackers and compares the whole timeline (the `C = Python` column of
  the accuracy table). Before the comparison scripts were removed (history, 16777d3), 1,368 of 1,368 local games and
  400 of 400 pilot games came out the same.
- `tests/test_cdoname.py` and `tests/test_crx.py` compare `doname.c` and `rx.c` with Python on recorded names and
  messages.
- `asan.sh` runs the C tracker under AddressSanitizer and UndefinedBehaviorSanitizer over every fixture game.

Conventions: strings are screen bytes (`S`, not NUL-terminated; bytes >= 128 are CP437 characters); a missing string
is `p == NULL`, a missing number is `NONE`; all per-game memory comes from an `Arena`.

Build: `sh ctrack/build.sh` (gcc only). Regenerate after changing the Python: `python ctrack/gen_tables.py` and
`python ctrack/gen_rx.py` (with `PYTHONHASHSEED=0`).
