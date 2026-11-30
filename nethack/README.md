# nethack: what the tracker knows about NetHack

Everything the tracker (`tracker/`) knows about NetHack 3.6.6 and 3.6.7, as data, and the tools that make it from the
NetHack sources. `tracker/gen_rx.py` and `tracker/gen_tables.py` turn it into the tracker's C tables (`make gen`).

| path | what |
|---|---|
| `catalog/*.py` | the message catalogue, written by hand: each message's id, category, format, fields, regex, source line, determinism, effect and note (`docs/messages.md`) |
| `catalog.json`, `catalog_meta.json` | the built catalogue (568 messages, each located in the sources, with whether 3.6.6 and 3.6.7 print it) and its meta block (wrapper prefixes, item grammar, status tokens, getobj verbs, enlightenment phrases, level intrinsics) |
| `raw/` | every message format and string literal in the 3.6.6, 3.6.7 and NLE sources |
| `joins.json` | the message formats with an internal two-space break, so a line is split into the right messages |
| `objdata.json`, `mon_class.json`, `mon_difficulty.json`, `nle_objects.json` | the objects, properties, artifacts and monsters, and NLE's object numbers |
| `level_maps.json`, `kits.json`, `ranks.json` | the fixed special-level maps, the starting kits, the rank titles |
| `tools/` | the generators below |

## How each file is made

| file | made by |
|---|---|
| `catalog.json` | `tools/build_catalog.py`, from `catalog/*.py`, `raw/` and `catalog_meta.json` (`make gen`) |
| `catalog_meta.json` | `tools/make_meta.py SRC` (SRC: the 3.6.6 `src/`) |
| `raw/msgs_3.6.6.json`, `raw/msgs_3.6.7.json`, `raw/msgs_nle.json` | `tools/extract_msgs.py TREE OUT` (TREE: the NetHack git tags `NetHack-3.6.6_Released`, `NetHack-3.6.7_Released`, and NLE's tree) |
| `joins.json` | `tools/build_joins.py`, from `raw/` (`make gen`) |
| `objdata.json`, `mon_class.json`, `mon_difficulty.json` | `tools/build_objdata.py NETHACK` (a built 3.6.6 tree) |
| `nle_objects.json` | `tools/build_nle_otyp.py` (needs the `nle` package) |
| `level_maps.json` | `tools/gen_level_maps.py DAT_DIR` (the 3.6.6 `dat/`) |
| `kits.json` | `tools/build_kits.py CORPUS` (911 engine games' first turns, from the first harness) |
| `ranks.json` | `tools/build_ranks.py SRC` |

`docs/catalogue.md` and `docs/properties.md` are rendered from the catalogue by `tools/render_appendix.py` and
`tools/render_props.py` (`make gen`). CI runs `make gen` and fails on any difference.
