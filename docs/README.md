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

With `--draws K`, each start is built K times, each a draw of what the screen left open (`library.py sample`): by the
game's own rules where it has one (the prayer timeout replayed from its draws, a curse spell's picks), and by the odds the
1,500 rule games give where the doubt is what an unseen action did (`nethack/draw_odds.json`, refit with `scoreboard.py
calibrate fit`). `scoreboard.py calibrate heldout` checks the draws against the held-out games' truth
(`docs/validation.md`, Draws).

The tracker follows the hero: the status line, attributes, every item letter by letter with the contents of each bag,
what the hero knows of them, intrinsics and timed conditions, spells, skills, conduct, pets, and the counters NetHack never
shows (Luck, the alignment record, the prayer timeout, the god's anger, nutrition). It does not follow the world: level
maps, monsters, items on the floor and shops are left to the builder, which makes fresh levels; nor story events and
achievements, nor attribute exercise.

The README's clip is `python tracker/demo.py PHDATA/data/games/nao/SpeedyCat8/1603152590 docs/demo.avif`: a whole
human game, a frame every 2 turns at 50 a second, in two halves: the recording's terminal exactly as the screen showed it,
and what the tracker rebuilt that the screen never shows (the hidden stats, the intrinsics and their sources, the
inventory), coloured word by word: exact, or a range or doubt, in the colours and font of PufferLib's NetHack web shell. The game is
the one, of 150 sampled ascensions with at most one unidentified item 30 turns from the end (the median has none), whose
last 30 turns have the most messages. `--turns FROM TO` and `--step 0` draw a stretch screen by screen; `.webp` is the
lossless alternative to `.avif`, several times larger.
