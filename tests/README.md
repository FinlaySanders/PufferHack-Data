# tests

`make test` builds the tracker and runs these with pytest; `make ci` runs them with everything else CI checks.

| file | what it checks |
|---|---|
| `test_vt.py` | the terminal emulator (`tracker/src/vt.c`): cursor movement, erasing, scroll regions, character sets, colours, the alternate screen, escapes split across writes, UTF-8, and the frame decoding of a recording |
| `test_frames.py` | the frame layer (`tracker/src/frames.c`): status lines, splitting a line into messages, tty pages and `--More--`, typed answers, menus, and spot checks on recorded tty and curses games |
| `test_doname.py` | the item-name grammar (`tracker/src/doname.c`) on 34,964 texts, against what the Python tracker it was ported from made of each |
| `test_patterns.py` | the pattern matcher (`tracker/src/rx.c`): every pattern against Python `re`, match, search and fullmatch, all group spans |
| `test_state.py` | the state rules on synthetic tty streams (pick-up, drop, prompts, wear, throw, quaff, intrinsics), the trajectory writer and reader, recorded games against their dumps, and an engine game against its ground truth |
| `test_library.py` | kit thinning (`library.py thin_spec`) on a synthetic spec: the kits at f = 0 and 1, nested kits across fractions, a bag kept while anything in it is kept, every item kept at rate f in or out of bags |
| `test_fixes.py` | regressions: one or more for each fix the tracker's evaluation found, on recorded games, engine ground truth and synthetic streams |

`fixlib.py` holds `test_fixes.py`'s helpers: `python tests/fixlib.py RECORDING FRAME ...` prints the tracker's state
at those frames. `data/` holds what the tests read (`data/README.md`).
