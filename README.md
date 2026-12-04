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

## Use

```
make && make test # build and test the tracker
python ingest.py nao 2022 # fetch a year of NAO's recorded ascensions
python track.py # track every fetched game
python library.py build out/castle special castle # each ascension on reaching the Castle, as PufferHack start states
```

How the tracker works, what it writes and how it is measured: [`docs/`](docs/).
