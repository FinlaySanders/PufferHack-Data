# The tracker: NetHack recordings to player state

A recording (ttyrec) holds what the player's terminal showed, nothing more. The tracker replays it screen by screen
and keeps a running account of what the hero holds and is, the way a careful spectator would: status-line stats, the
inventory letter by letter (count, BUC, enchantment, charges, worn slot, what is inside each bag, and how sure it is),
intrinsics and extrinsics with their source, spells, skills, Luck, alignment, prayer timeout and conduct. With the
game's end-of-game dump it also checks the final state and learns the true type of every appearance the game
identified.

This is the reference implementation in Python. `ctrack/` is the same tracker in C, which `track.py` runs.

## How it works

| layer | files | what it does |
|---|---|---|
| terminal | `ttyrec.py`, `vt.c` | reads the ttyrec records and replays them through a terminal emulator (`vt.c`, built on first use into `_vt.so`) |
| frames | `frames.py`, `status.py`, `levels.py`, `items.py` | waits for each screen to settle, then reads the messages (with `--More--` chains), the status lines, menus and text windows, the curses side panel, and the level and branch (`levels.py` matches the map against the fixed special levels) |
| state | `state.py` | a state machine over that stream: each message goes through the rules that change the item list; every full inventory listing resyncs it; the answer to a "what do you want to use?" prompt is not on screen, so the item used is inferred from what follows (a message naming it, its effect, the AC change, the next prompt's letters) |
| item names | `doname.py` | NetHack's object-name grammar both ways: "a blessed +2 gray dragon scale mail (being worn)" to its parts and back |
| properties | `props.py`, `ident.py`, `cops.py`, `luck.py`, `piety.py` | intrinsics from the level tables and gain/loss messages; identification; container operations; Luck, alignment and prayer bookkeeping |
| end of game | `dumplog.py`, `reconcile.py` | parses the dump and compares it with the final state; each appearance's true type is written back into the timeline |
| profile points | `snap.py` | the state at landmarks (first arrival at each special level and branch), item identities for unidentified stacks, and health flags (how long since the last full listing, unseen bags) |
| storage | `trajectory.py` | one line per step holding only what changed (`FORMAT.md`) |

The messages the tracker understands are catalogued in `catalog.json`: 568 message formats, each with its regex, the
NetHack source line that prints it and the versions that have it. Design notes are in `notes/`: `formats.md` (ttyrec,
dumplog and xlogfile formats), `frames.md`, `state.md`, `messages.md` (with the catalogue as appendices) and
`levels.md`.

## Use

```
from tracker.state import track, hero_from_xlog
tl = track(['s1.ttyrec.bz2', 's2.ttyrec.bz2'],      # the sessions of one game, in order
           dumplog='dump.txt',                     # optional: end-of-game check and true identities
           hero=hero_from_xlog('Val,Dwa,Fem,Law'),  # xlog role,race,gender0,align0
           version='3.6.6')
tl.rows[-1]['stats'], tl.summary['final_inv'], tl.summary['reconcile']
```

`ctrack.ctk.track` takes the same arguments and gives the same timeline. `python -m tracker.view FILE FRAME` prints
the decoded screen at a frame.

## Data files and how they are made

| file | what | made by |
|---|---|---|
| `catalog.json`, `catalog_meta.json` | the message catalogue | `tools/build_catalog.py` from `catalog/*.py` and `raw/`; `tools/make_meta.py SRC366 SRC343` |
| `raw/msgs_*.json` | every message format in each version's source | `tools/extract_msgs.py SRC OUT` |
| `joins.json` | message formats with an internal two-space break | `tools/build_joins.py` |
| `objdata.json`, `mon_class.json`, `mon_difficulty.json` | NetHack 3.6.6's objects, properties, artifacts and monsters | `tools/build_objdata.py NETHACK` (a built 3.6.6 tree) |
| `nle_objects.json` | object name to NLE object number | `tools/build_nle_otyp.py` (needs the `nle` package) |
| `level_maps.json` | the fixed maps of the special levels | `tools/gen_level_maps.py DAT_DIR` |
| `kits.json` | starting inventories per role and race | `tools/build_kits.py CORPUS` (911 engine games' first turns, from the first harness) |
| `ranks.json` | rank titles to role and experience level | `tools/build_ranks.py SRC` |

`notes/appendix_catalogue.md` and `notes/appendix_props.md` are made by `tools/render_appendix.py` and
`tools/render_props.py`. CI regenerates everything that needs no NetHack source and fails on any difference.

## First evaluation (2026-11-09)

Before the tracker handled bags, spells and skills, it was measured against exact engine ground truth: an engine
replayed agent and scenario key logs and wrote the true state at every key. The harness is in the history at commit
16777d3.

| | result |
|---|---|
| engine games, tty, inventory never opened (911 games, 572K command rows): letters recall / precision | 99.0 / 98.9 |
| the same: type known / text exact / quantity / worn | 85.2 / 75.9 / 87.4 / 84.3 |
| held-out engine games with the inventory paged at every turn (150): text / quantity / letter set / whole inventory exact | 99.7 / 99.8 / 95.9 / 90.4 |
| held-out human tty games at 859 full listings (35 NAO games): letters recall / precision / text exact | 99.7 / 98.9 / 97.4 |
| property claims precision | 99.22 |

The accuracy of the current tracker on human games, end state against the dump, is in the README at the repository
root.

## Known limits

- A player who never opens the inventory gives few resyncs: items are mostly right letter by letter, but a whole
  state is rarely exact. `snap.py` flags such states.
- Identifications that print no message, and intrinsics gained silently, are missed until the dump.
- A curses game played without the inventory panel starts with no kit, so the inventory is empty until a listing.
- Messages the player never saw (ESC at `--More--`, `msgtype=hide`) are lost; their effects show only at the next
  listing or prompt.
- 3.4.3 and 3.6.0-3.6.5 are handled by the same rules but not validated.
