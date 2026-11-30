# tracker: what the tracker knows

The tracker itself is the C in `ctrack/` (how it works: `ctrack/README.md`). This directory holds what it knows about
NetHack 3.6.6 and 3.6.7, the tools that make that from the NetHack sources, the design notes, and the reader of the
trajectories it writes.

| path | what |
|---|---|
| `catalog/*.py`, `catalog.json`, `catalog_meta.json` | the message catalogue: 567 message formats, each with its regex, its effect on the state, the NetHack source line that prints it and whether 3.6.6 and 3.6.7 both have it |
| `trajectory.py`, `FORMAT.md` | the trajectory file: `read(path)` gives the game's fields, then the state at every step; `at(path, kind, value)` the state at a profile point |
| `notes/` | design notes: `formats.md` (ttyrec, dump and xlogfile), `frames.md`, `state.md`, `messages.md`, `levels.md`, and the catalogue and property tables as appendices |
| `tools/` | the generators below, and `view.py FILE FRAME`, which prints the decoded screen at a frame |

## Data files and how they are made

| file | what | made by |
|---|---|---|
| `catalog.json`, `catalog_meta.json` | the message catalogue | `tools/build_catalog.py` from `catalog/*.py` and `raw/`; `tools/make_meta.py SRC` |
| `raw/msgs_3.6.6.json`, `raw/msgs_3.6.7.json`, `raw/msgs_nle.json` | every message format in each source tree, the questions `safe_qbuf` composes included | `tools/extract_msgs.py SRC OUT` |
| `joins.json` | message formats with an internal two-space break | `tools/build_joins.py` |
| `objdata.json`, `mon_class.json`, `mon_difficulty.json` | NetHack 3.6.6's objects, properties, artifacts and monsters | `tools/build_objdata.py NETHACK` (a built 3.6.6 tree) |
| `nle_objects.json` | object name to NLE object number | `tools/build_nle_otyp.py` (needs the `nle` package) |
| `level_maps.json` | the fixed maps of the special levels | `tools/gen_level_maps.py DAT_DIR` |
| `kits.json` | starting inventories per role and race | `tools/build_kits.py CORPUS` (911 engine games' first turns, from the first harness) |
| `ranks.json` | rank titles to role and experience level | `tools/build_ranks.py SRC` |

`ctrack/gen_rx.py` and `ctrack/gen_tables.py` turn these into the C tables. `notes/appendix_catalogue.md` and
`notes/appendix_props.md` are made by `tools/render_appendix.py` and `tools/render_props.py`. CI regenerates
everything that needs no NetHack source and fails on any difference.

## First evaluation (2026-11-09)

Before the tracker handled bags, spells and skills, and while it was still in Python, it was measured against exact
engine ground truth: an engine replayed agent and scenario key logs and wrote the true state at every key. The harness
is in the history at commit 16777d3.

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
  state is rarely exact. The trajectory's health flags such states.
- Identifications that print no message, and intrinsics gained silently, are missed until the dump.
- A curses game played without the inventory panel starts with no kit, so the inventory is empty until a listing.
- Messages the player never saw (ESC at `--More--`, `msgtype=hide`) are lost; their effects show only at the next
  listing or prompt.
