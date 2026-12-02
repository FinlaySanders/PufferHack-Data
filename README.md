# PufferHack-Data

Recorded human NetHack games, turned into start states for [PufferHack](https://github.com/FinlaySanders/PufferHack).

A recording (ttyrec) shows what the player saw, not what they held. The tracker reads a game frame by frame and writes
the hero's state at every step: stats, inventory with what is inside the bags, spells, skills, intrinsics, Luck,
alignment, prayer timeout. The state at a landmark becomes a start-state spec, which PufferHack builds into a game.
It reads NetHack 3.6.6 and 3.6.7, the versions NLE plays.

```
make && make test                           # the tracker (build/phtrack) and its tests
python ingest.py nao 2023                   # a year's ascensions from archive.alt.org -> data/games/nao/PLAYER/STARTTIME/
python track.py                             # every game -> tracked/traj/GAMEID.jsonl.gz, tracked/games.sqlite
python library.py build LIB special medusa  # every ascension's state at Medusa -> specs, checkpoints, manifests
python library.py thin LIB LIB_THIN train   # the same starts with randomly thinned kits
python check.py                             # the accuracy table below, measured
python scoreboard.py sample                 # how right the tracker is, field by field, on 500 human games (docs/validation.md)
python groundtruth/corpus.py && python scoreboard.py engine   # the same against exact engine truth, as a built start
```

Each script prints its usage with `--help`.

| path | what |
|---|---|
| `ingest.py` | sources to game bundles: `game.json` (the xlogfile line, an id `SOURCE/PLAYER/STARTTIME`, the recordings in order), the recordings, `dump.txt` |
| `track.py` | bundles to trajectories and their index |
| `library.py` | states at a profile point to PufferHack specs and checkpoints; one player in ten held out |
| `check.py` | accuracy against the end-of-game dumps |
| `scoreboard.py` | accuracy field by field: the tracker's end state against the dumps (human games), and a start built from the tracker's state against the real hero's exact state (engine games): `docs/validation.md` section 1 |
| `groundtruth/` | games with exact truth: `replay.c` plays a PufferHack key log again and writes the recording and the hero's true state every turn; `corpus.py` makes the bundles |
| `tracker/` | the tracker, in C, with its Python binding and the trajectory reader: `tracker/README.md` |
| `nethack/` | what the tracker knows about NetHack (the message catalogue, object, monster and level tables) and the tools that make it from the NetHack sources: `nethack/README.md` |
| `docs/` | how it works: the inputs (`inputs.md`), the tracker (`tracker.md`), its outputs (`outputs.md`), the message catalogue (`messages.md`, `catalogue.md`, `properties.md`), and how right it is (`validation.md`) |
| `analysis/` | what the tracked games show: kits by profile point and role, where the key items came from, and how far that inference holds; results in `analysis/results/` |
| `engine/` | `build_ckpts.c`, the one file that uses PufferHack's API, which `library.py` runs to build checkpoints. `make engine` |
| `fixtures/` | ten whole NAO games (recordings and dumps) for `check.py` and CI |
| `tests/` | the tests; `tests/data/` holds the recordings and ground-truth extracts they read |

A trajectory is one gzipped JSON line per step holding what changed, after a first line with the game's fields and
the tracker's commit (`docs/outputs.md`). `tracker.trajectory.at(file, kind, value)` gives the full state at a profile
point. Trajectories and the index are enough to make start states; the recordings are needed only to track again.

## Settings

`paths.py` reads these from the environment, or from `local.env` at the root (`NAME=VALUE` lines, not in git):

| name | what | default |
|---|---|---|
| `PHDATA` | the data root: `data/games/`, `tracked/` | this checkout |
| `PUFFERHACK` | a built PufferHack checkout | |
| `PH_TOOLS` | where the built `build_ckpts` is | `engine/` |
| `PH_CORPORA` | PufferHack's key-log corpora (`pufferhack-corpus-*.tar.gz`), for `groundtruth/` | |

The tracker needs gcc, libbz2 and zlib; the scripts need Python, and the tests numpy and pytest. A checkpoint is valid
only in the PufferHack build that made it.

## Checks

| command | what |
|---|---|
| `make test` | the tests: the terminal emulator, the frame layer, the item-name grammar, every pattern against Python `re`, the state rules on synthetic streams and recorded games, the end state against dumps and engine ground truth |
| `make check` | the accuracy table below, on the fixture games |
| `make asan` | the tracker under AddressSanitizer and UndefinedBehaviorSanitizer over every fixture game |
| `make gen` | regenerate every generated file that needs no NetHack source |
| `make ci` | all of it, as CI (`.github/workflows/ci.yml`) runs it on every push: `make gen` must change nothing, then the tests, the sanitizers, the accuracy table and the analyses on the fixture games |
| `make track`, `make results` | track every game under PHDATA, then remake every measured number from them: the accuracy table's second row and `analysis/results/` |

## Accuracy

The tracker sees the recordings and never the dump; the dump then says what the hero really held when the game ended.
Only games recorded to their last turn count. An item the game never identified, carried or in a bag, is right when the
tracker has it with the right class. `check.py` measures this, and CI fails when the table is not what it measures.

<!-- accuracy: check.py --write -->
| games | recorded to the end | carried items right | bag stacks right | games with every bag stack right |
|---|---|---|---|---|
| `fixtures/` (CI, every push) | 10 of 10 | 389/393 = 99.0% | 530/568 = 93.3% | 1/10 |
| 7,981 NAO games with a dump, run locally (bcec9c7) | 7793 of 7981 | 282973/284327 = 99.5% | 515491/539718 = 95.5% | 867/7539 |
<!-- /accuracy -->

Most of what the bag column misses is out of the tracker's reach. In a sample of 300 games (20,629 bag stacks), 3.1% were
in bags the recording never showed in full (one page of a long menu, or a bag never opened on screen), against 1.4% the
tracker got wrong, mostly in bags whose contents changed after they were last shown. More measurements, and the
earlier ones, are in `docs/validation.md`.
