# PufferHack-Data

Recorded human NetHack games, turned into start states for [PufferHack](https://github.com/FinlaySanders/PufferHack).

A recording (ttyrec) shows what the player saw, not what they held. The tracker here reads a game frame by frame and
writes the player's state at each point: stats, inventory with what is inside the bags, spells, skills, intrinsics, Luck,
alignment, prayer timeout. A snapshot of that state at a landmark becomes a start-state spec, which PufferHack builds
into a game.

```
recordings + dumps ──▶ game bundles ──▶ tracked snapshots ──▶ spec library ──▶ PufferHack
     (sources)          pipeline/        tracker/ pipeline/      library/        (ph_build)
```

The spec library is the only thing that leaves this repository: a folder of specs and a manifest with one row per
state. It holds no engine internals. Checkpoints are built from it by the engine, are valid for that engine build only,
and are never stored here.

## Layout

| path | what |
|---|---|
| `tracker/` | the tracker: `track()` in `state.py`; output format in `FORMAT.md`; its own `README.md` |
| `pipeline/` | sources to tracked games. `games.py`: the bundle form and the NAO archive adapter. `track_games.py`: track a list of bundles. `snap.py`: the snapshot points. `stream.py`, `rerun_*.py`, `fetch_*.py`: the NLD-NAO route |
| `library/` | snapshots to specs. `spec_from_snap.py`: one snapshot to a spec. `landmark_library.py`: every ascension at a landmark, one game in ten held out. `kit_thin_seg.py`: the same starts with thinned kits. `kit_*.py`: synthetic kits |
| `check/` | validation against dumps: `e2e_check.py` (snapshot to spec to built hero to dump), `track2.py` and the `*_score.py` files (Luck, alignment, prayer, genocide), `debug/` |
| `tests/` | tracker tests (75) |
| `notes/` | design notes; `nld-nao-dataset.md` describes the snapshot records |
| `gt/ gtmsg/ eval/ validation/ tools/` | the tracker's first evaluation harness. It still has the paths of the machine it was written on and replays games through an older engine fork. Kept for its results and reports; not needed for anything above |

## A game

One form for every source (`pipeline/games.py`):

- id: `SOURCE/PLAYER/STARTTIME`, the same in every record made from the game;
- bundle: `data/games/SOURCE/PLAYER/STARTTIME/` with `game.json` (the xlogfile line and the id), the recordings, and
  `dump.txt` when the server wrote one.

```
python pipeline/games.py nao 2023 3.6.6,3.6.7      # the ascensions of a year from archive.alt.org, as bundles
python pipeline/track_games.py LIST RUN           # track them: out/ascension/run/snap/RUN/w00.jsonl.gz
python library/landmark_library.py LIB special medusa   # a spec library, and its checkpoints, at a landmark
python check/e2e_check.py TRACK.jsonl.gz OUTDIR    # how right the built heroes are
```

## Settings

`pipeline/paths.py` reads these from the environment, or from `local.env` at the root (`NAME=VALUE` lines, not in git):

| name | what | default |
|---|---|---|
| `PHDATA` | the data root: `data/` (recordings, dumps, xlogfiles), `out/` (tracked games), `scratch/`, `logs/` | this checkout |
| `PUFFERHACK` | a built PufferHack checkout | |
| `PH_TOOLS` | where the built `build_dump` and `build_ckpts` are | `library/` |
| `NLE_SRC` | an NLE checkout, for the NLD-NAO index | |
| `TRACKER_ROOT` | another checkout to take the tracker from | this checkout |

No data is in git. The tracker needs Python and numpy; it compiles `tracker/vt.c` on first use.

## Accuracy

End state of the built hero against the dump, 168 human ascensions on 3.6 recorded to their last turn:

| | right |
|---|---|
| carried items | 6435 / 6513 = 98.8% |
| stacks inside bags | 10378 / 11331 = 91.6% |
| games with every bag stack right | 15 / 168 = 8.9% |

An unidentified item gets a stand-in of its class; that is not counted as an error. 3.4.3 games are not validated.

## To do

- `library/build_ckpts.c` and `build_dump.c` use the engine's API and move into PufferHack, behind a command-line tool.
  This repository then reaches the engine only through that tool.
- `pipeline/` still reads NLD-NAO through its own path (`run_part.py`, `stream.py`); it becomes one more adapter that
  writes bundles.
- Re-base the first evaluation harness on PufferHack.
