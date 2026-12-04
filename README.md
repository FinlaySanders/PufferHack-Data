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
On 140 engine games never used to write rules, checked against the game's exact state, 99.8% of the values the tracker claims to know are right, and where the game hides a value its range holds the truth 99.3% of the time. On 515 human games, checked against their end-of-game dumps, 99.6% of the values it gives are right (tracker d69928d).

| | part | tracked | certainty | settled right % | ranges hold % | unsettled % | human games right % |
|---|---|---|---|---|---|---|---|
| 🟢 | status line | HP, Pw, AC, level, experience, gold, hunger, encumbrance | exact; experience a range without showexp | 99.9 | – | – | 99.9 |
| 🟢 | attributes | shown and base | exact; base a range under gauntlets of power | 99.9 | 100.0 | 0.3 | 99.8 |
| 🟢 | inventory | every item: type, count, BUC, enchantment, charges, erosion, worn, weight | a doubt flag per field; counts a range | 99.8 | 99.3 | 4.4 | 99.9 |
| 🟢 | item knowledge | identified types, names called, what the hero knows of each item | exact | 99.9 | – | – | – |
| 🟢 | bags | contents, nested to any depth | lists marked partial | – | – | – | 99.9 |
| 🟢 | properties | intrinsics with their sources, timed conditions, lycanthropy, protection | unsure where no message settles it | 100.0 | – | – | 99.5 |
| 🟢 | spells and skills | spells and their retention, skill levels and slots | exact | 99.9 | – | – | – |
| 🟡 | Luck | Luck and the luck items | a range | 99.9 | 100.0 | 5.8 | 99.0 |
| 🟢 | alignment | the alignment record and the god's anger | a range | 99.9 | 99.3 | 36.8 | 99.8 |
| 🟡 | prayer timeout | counted from each prayer | flagged when drawn; no range yet | 100.0 | – | 93.1 | – |
| 🟡 | nutrition | u.uhunger and what partly eaten food has left | a range | 99.6 | 98.6 | 22.1 | – |
| 🟡 | conduct | the conduct counters, wishes, genocides | lower bounds after play no recording holds | 99.7 | 99.9 | – | 99.3 |
| 🟡 | pets | the pets with the hero | species unnamed until a message names it | 99.4 | – | – | – |
| ⚪ | the world | level maps, monsters, items on the floor, shops: the builder makes fresh levels | not tracked | | | | |
| ⚪ | story events | the quest, entering Gehennom, the invocation, uniques killed, achievements | not tracked | | | | |
| ⚪ | attribute exercise | the counters behind attribute gains, which the game never shows | not tracked | | | | |

🟢 settled and human values 99.5% right or better, ranges holding 99%; 🟡 under that, or no range where one is needed; 🔴 under 98%; ⚪ not tracked. Every field: `docs/validation.md`.
<!-- /status -->
