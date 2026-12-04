# PufferHack-Data

PufferHack-Data turns recorded human NetHack games into start states for [PufferHack](https://github.com/FinlaySanders/PufferHack).
A recording shows what the player saw, not what they held, so a tracker replays each game screen by screen and writes the
hero's state at every step. `library.py` turns the state at a landmark (Medusa, the Castle, the Astral Plane) into a spec
that PufferHack builds into a live game. It reads NetHack 3.6.6 and 3.6.7, the versions NLE plays.

The tracker follows the hero: the status line, attributes, every item letter by letter with the contents of each bag, what
the hero knows about them, intrinsics and timed conditions, spells, skills, conduct and pets, and the counters NetHack never
shows: Luck, the alignment record, the prayer timeout, the god's anger and nutrition. Where the game hides a value it gives
a range or marks the field unsure instead of guessing. It does not follow the world: level maps, monsters, items on the
floor and shops are left to the builder, which makes fresh levels.

It is measured, not assumed. `scoreboard.py` checks the tracker against the exact state of engine games replayed on
PufferHack, and against the end-of-game dumps of human games; how, and every field: `docs/validation.md`. The table below is
its current state, written by `scoreboard.py --write` and checked by CI.

`make && make test` builds the tracker (gcc, libbz2, zlib) and runs the tests; `make ci` runs what CI runs. `ingest.py`
fetches games from archive.alt.org, `track.py` tracks them and `library.py build` makes start states; each prints its usage
with `--help`. Settings are read from `local.env` (`docs/inputs.md`). How the tracker works: `docs/tracker.md`. What it
writes: `docs/outputs.md`.

<!-- status: scoreboard.py --write -->
<!-- /status -->
