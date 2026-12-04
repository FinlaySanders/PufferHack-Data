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

![demo](docs/demo.gif)

An engine game replayed: the screen on the left, what the tracker holds on the right, and the game's true values beside
it. Luck becomes a range when something shatters out of sight, the alignment record when the hero's spell kills its own
dog, and a corpse stack's count when a meal could have taken from either of two; each range holds the truth. A red
cross is a disagreement with the game (nutrition, on three turns here). `tracker/demo.py` makes such a clip from any
game.

It is measured, not assumed. `scoreboard.py` checks the tracker against the exact state of engine games replayed on
PufferHack, and against the end-of-game dumps of human games; how, and every field: `docs/validation.md`. The table below is
its current state, written by `scoreboard.py --write` and checked by CI.

`make && make test` builds the tracker (gcc, libbz2, zlib) and runs the tests; `make ci` runs what CI runs. `ingest.py`
fetches games from archive.alt.org, `track.py` tracks them and `library.py build` makes start states; each prints its usage
with `--help`. Settings are read from `local.env` (`docs/inputs.md`). How the tracker works: `docs/tracker.md`. What it
writes: `docs/outputs.md`.

<!-- status: scoreboard.py --write -->
On 140 engine games never used to write its rules, checked against the game's exact state, the tracker's exact values
are 99.8% correct and its ranges hold the real value 99.3% of the time. On 515 human games, checked against their
end-of-game dumps, 99.6% of the values it gives are right (tracker d69928d).

![status](docs/status.svg)

Each bar is what the screen lets anyone work out about that part of the hero. **Exact**: the screen settles the value
(HP on the status line). **Range**: hidden, but the game's rules bound it (a failed prayer cost 0 or 3 Luck).
**Unknown**: the hero never learned it (an unidentified ring's type), so the start builder draws it by the game's odds.
**Correct**: how often the tracker's exact values match the real game. **Covered**: how often the real value falls
inside its ranges. Red: under target (99.5% correct, 99% covered), or a range the tracker does not give yet. Bag
contents are measured on human games only: 99.9% of the stacks it lists are right. Not tracked: the world (level maps,
monsters, items on the floor, shops), story events and achievements, attribute exercise. Every number:
`docs/validation.md`.
<!-- /status -->
