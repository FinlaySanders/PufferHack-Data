# PufferHack-Data

Recorded human NetHack games, turned into start states for [PufferHack](https://github.com/FinlaySanders/PufferHack).

A recording (ttyrec) shows what the player saw, not what they held. The tracker reads a game frame by frame and writes
the hero's state at every step: stats, inventory with what is inside the bags, spells, skills, intrinsics, Luck,
alignment, prayer timeout. The state at a landmark becomes a start-state spec, which PufferHack builds into a game.

```
python ingest.py nao 2023 3.6.6,3.6.7       # a year's ascensions from archive.alt.org -> data/games/nao/PLAYER/STARTTIME/
python track.py                             # every game -> tracked/traj/GAMEID.jsonl.gz, tracked/games.sqlite
python library.py build LIB special medusa  # every ascension's state at Medusa -> specs, checkpoints, manifests
python library.py thin LIB LIB_THIN train   # the same starts with randomly thinned kits
python check.py                             # the accuracy table below, measured
```

| path | what |
|---|---|
| `ingest.py` | sources to game bundles: `game.json` (the xlogfile line, an id `SOURCE/PLAYER/STARTTIME`, the recordings in order), the recordings, `dump.txt` |
| `track.py` | bundles to trajectories and their index |
| `library.py` | states at a profile point to PufferHack specs and checkpoints; one player in ten held out |
| `check.py` | accuracy against the end-of-game dumps |
| `analysis/` | what the tracked games show: kits by profile point and role, where the key items came from, and how far that inference holds; results in `analysis/results/` |
| `tracker/` | the tracker in Python, the reference; how it works, its data files and the generators that make them: `tracker/README.md` |
| `ctrack/` | the same tracker in C, which `track.py` runs; `ctrack/README.md`. `sh ctrack/build.sh` |
| `engine/` | `build_ckpts.c`, the one file that uses PufferHack's API. `sh engine/build.sh /path/to/PufferHack` |
| `fixtures/` | ten whole NAO games (recordings and dumps) for `check.py` |
| `tests/` | the tracker's tests; `tests/data/` holds the recordings and ground-truth extracts they read |

A trajectory is one gzipped JSON line per step holding what changed, after a first line with the game's fields, the
player and the tracker's commit. `tracker.trajectory.at(file, kind, value)` gives the full state at a profile point.
Trajectories and the index are enough to make start states; the recordings are needed only to track again.

## Settings

`paths.py` reads these from the environment, or from `local.env` at the root (`NAME=VALUE` lines, not in git):

| name | what | default |
|---|---|---|
| `PHDATA` | the data root: `data/games/`, `tracked/` | this checkout |
| `PUFFERHACK` | a built PufferHack checkout | |
| `PH_TOOLS` | where the built `build_ckpts` is | `engine/` |

The tracker needs Python, numpy and gcc. A checkpoint is valid only in the PufferHack build that made it.

## Checks

CI (`.github/workflows/ci.yml`) runs on every push: it regenerates every generated file and fails on a difference,
builds the C tracker, runs the tests, runs the C tracker under AddressSanitizer and UndefinedBehaviorSanitizer over
the fixture games (`ctrack/asan.sh`), and measures the accuracy table below.

## Accuracy

The tracker sees the recordings and never the dump; the dump then says what the hero really held when the game ended.
Only games recorded to their last turn count. An item the game never identified, carried or in a bag, is right when the
tracker has it with the right class. `check.py` measures this, and CI fails when the table is not what it measures.

<!-- accuracy: check.py --write -->
| games | recorded to the end | carried items right | bag stacks right | games with every bag stack right | C = Python |
|---|---|---|---|---|---|
| `fixtures/` (CI, every push) | 10 of 10 | 389/393 = 99.0% | 530/568 = 93.3% | 1/10 | 10/10 |
| 7,981 NAO games with a dump, run locally (f8dc32b) | 7793 of 7981 | 282973/284327 = 99.5% | 515491/539718 = 95.5% | 867/7539 | - |
<!-- /accuracy -->

Most of what the bag column misses is out of the tracker's reach. In a sample of 300 games (20,629 bag stacks), 3.1% were
in bags the recording never showed in full (one page of a long menu, or a bag never opened on screen), against 1.4% the
tracker got wrong, mostly in bags whose contents changed after they were last shown. Versions 3.6.6 and 3.6.7 only; 3.4.3 games are not validated. The checks of Luck, alignment, prayer timeout and genocides
against the dump, the round trip through the engine (spec to built hero to dump), the NLD-NAO route and the tracker's
first evaluation harness are in the history, last at commit 16777d3.
