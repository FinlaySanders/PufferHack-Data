# PufferHack-Data

Start [PufferHack](https://github.com/FinlaySanders/PufferHack) from any moment of a recorded human NetHack game. A tracker
replays each recording and rebuilds everything the screen never shows: the inventory and what the hero knows of each item,
intrinsics, skills, conduct, and the counters NetHack keeps hidden.

![demo](docs/demo.avif)

A whole human game, from the first turn to ascending on turn 3,911, two turns a frame: above, the recording; below, the
tracker's state, filling in as the player loots, identifies and uses things. Each value is **exact** (green: the screen
settled it) or a **range** (amber, marked ?: hidden, but the game's rules bound it). An unidentified item is kept exactly
as the game showed it, "scroll labeled NR 9"; what it really is never showed, so it is **unknowable**, and the chart below
counts it apart. The amber at the end is an Angel's curse: the game never says which items it hit.

## How well it works

<!-- status: scoreboard.py --write -->
![status](docs/status.svg)

Per part of the hero: how much is exact, a range or unknowable, how often the exact values are **correct**, and how often the ranges **cover** the true value, on 140 engine games never used to write the tracker's rules, whose true state is known at every turn. What is unknowable is left out of both: no reader of the screen could know it, and a start state draws it as the game would. On 515 human games, 99.6% of what the tracker gives matches the end-of-game dump. Red is under target (99.5% correct, 99% covered). Details: `docs/validation.md`.
<!-- /status -->

## Start states

A start is the hero at one moment of a recorded game, built in PufferHack. Exact values go in as tracked. What the screen
left open is drawn, so that starts spread the way the real games could have been: by NetHack's own rule where it has one
(the prayer timeout after a prayer, a curse spell's picks, an unidentified item's type by the game's odds), and otherwise
by how the tracker's estimates fared on the 1,500 engine games its rules came from. `--draws K` builds each moment K ways.
Checked against the held-out games' truth, the prayer timeout and counts after unseen uses come out calibrated, and the
other hidden counters slightly too sure (`docs/validation.md`, section 2).

## Use

```
make && make test # build and test the tracker
python ingest.py nao YEAR [MAXLVL] # fetch NAO's recorded ascensions of a year, and with MAXLVL every game that deep
python track.py [WORKERS [GLOB]] # track the fetched games, or those matching GLOB
python library.py build OUT KIND VALUE [N] [--draws K] # start states at a profile point, the first N games, K draws each
```

A profile point is the first time a game reaches it: `special castle`, `branch gehennom`, `xl 14`, `turn 20000`. Each
script prints its full usage with `--help`; how the tracker works, what it writes and how it is measured: [`docs/`](docs/).
