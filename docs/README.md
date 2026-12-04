# Docs

| file | what |
|---|---|
| `inputs.md` | the recordings, dumps and xlogfile lines the tracker reads, and the settings (`local.env`) |
| `tracker.md` | how the tracker works, rule by rule, each from the NetHack source |
| `outputs.md` | what it writes: the trajectory's fields, including the ranges and doubt flags |
| `messages.md`, `catalogue.md`, `properties.md` | the message catalogue it matches |
| `validation.md` | how right it is and how that is measured, every field |

The scripts, in the order they run: `ingest.py` fetches game bundles from archive.alt.org, `track.py` tracks them into
trajectories, `library.py build` turns the state at a landmark into PufferHack start states (`engine/build_ckpts.c`),
`scoreboard.py` and `check.py` measure the tracker, and `groundtruth/` makes engine games with exact truth to measure it
against. Each prints its usage with `--help`.

The tracker follows the hero: the status line, attributes, every item letter by letter with the contents of each bag,
what the hero knows of them, intrinsics and timed conditions, spells, skills, conduct, pets, and the counters NetHack never
shows (Luck, the alignment record, the prayer timeout, the god's anger, nutrition). It does not follow the world: level
maps, monsters, items on the floor and shops are left to the builder, which makes fresh levels; nor story events and
achievements, nor attribute exercise.

The README's clip is `python tracker/demo.py PHDATA/groundtruth/g001681_1bc38af61e73a4e1 70599 70639 docs/demo.webp`:
a held-out engine game in PufferLib's NetHack renderer (`demo_render` in `ocean/nethack/nethack.c`, drawn as its web shell
draws it), the 40 turns of its last quarter with the most messages, chosen before any check ran. Each turn is checked as
`scoreboard.py` checks the engine games, and the chart underneath is the README's, over the turns checked so far. It needs
an engine game: a human game has nothing to check against until its end.
