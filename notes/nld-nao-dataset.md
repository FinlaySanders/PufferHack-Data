# The NLD-NAO snapshot dataset: player state at each point of human NetHack games (NLD-NAO)

## What it is

Every NetHack 3.6.x game in NLD-NAO, plus a deterministic 25% sample of the 3.4.3 games, read frame by frame by the
tracker (`tracker/`; its commit is on every record). Each game is cut
into **snapshots**: the player's stats, properties, conduct counters and full inventory at fixed points of the game.

Games are assembled exactly as NLE's `nle.dataset.populate_db.add_altorg_directory` builds NLD-NAO (same xlog parsing,
same gameids, same per-player ttyrec assignment, same purge of games with <= 10 turns that were quit or escaped and of
games with <= 0 turns). A game's ttyrec sessions are tracked in order through one tracker, so inventory, properties and
identifications carry across save/restore; items carried over a restore are marked uncertain (`u`) until the next
listing.

## Size and versions (final, 2026-11-14)

- 40 of 40 NLD-NAO parts: 802,062 games tracked (every 3.6 game + 25% of 3.4.3), 14.6M snapshots, 5 games skipped by the
  per-game guards (> 2 GB decompressed or > 20 min). 6.4 core-hours of tracking on 28 workers.
- Tracker versions: parts aa-ak `027db57`/`fec3a15`, al-am `fec3a15`, an-bn `d428279` (adds the 3.4.3 curses-patch status
  and vertical curses sidebars as fallbacks; byte-identical on every normally parsed game checked: 33 reference + 372/377
  human, the other 5 gained rows). For aa-am, the 6,952 games with no rows or < 95% coverage were re-tracked with `d428279`
  into `snap/PART_fix` / `quality/PART_fix`.
- **All 22,178 curses games were re-tracked with `1cb89b9`** into `snap/PART_fix2` / `quality/PART_fix2` (0 errors). Before it
  the tracker rejected common curses layouts (a message window taller than 12 rows on big terminals, a perm_invent panel
  larger than the map, a vertical status sidebar, a short map, a message window beside the map) and then read no
  inventory views at all: 56% of 3.6 and 80% of 3.4.3 curses games (>= 1000 turns) had none; now 1.2% and 8.2%, mostly
  players who never press `i` (their full views are drop menus, which a class filter can cut, so they never count as
  complete). 131/138 other games checked byte-identical; the 7 others only gained listings.
- **A game's latest generation replaces its earlier records** (`PART` < `PART_fix` < `PART_fix2`; aggregate.py `gen()`,
  acc_human.py).

## Files

| path | what |
|---|---|
| `games.sqlite` | every xlog row of the NLD-NAO xlogfiles (6,555,597), `gameid` = NLD's gameid, plus the source xlog |
| `snap/nld-nao-dir-XX*/w*.jsonl.gz` | snapshots, one JSON object per line (schema below); `_fix*` are re-run generations |
| `quality/nld-nao-dir-XX*.jsonl.gz` | one record per game: sessions, interface, rows, listings, runtime, errors, dumplog reconcile |
| `timelines/nld-nao-dir-XX/GAMEID.json.gz` | the full tracker timeline (every turn) for games with gameid % 200 == 0 |
| `done/nld-nao-dir-XX` | per part: games, snapshots, errors, 3.4.3 games not sampled, seconds, tracker commit |
| `profiles/counts.pkl`, `profiles/PROFILES.md`, `profiles/profile_rates.csv` | weighted aggregates and the report |
| `accuracy/ACC_SNAP.md`, `accuracy/ACC_HUMAN.md` | accuracy at the snapshot points (engine ground truth) and vs human dumplogs |

## Snapshot points (`pt`, `pv`)

| `pt` | `pv` | taken at |
|---|---|---|
| `maxdepth` | d | the first turn the player is at depth >= d (one snapshot per d; a fall past several levels gives each the same state) |
| `level` | `branch:depth` | first arrival on each (branch, depth) the status line shows (`main`, `quest`, `ludios`, `endgame`) |
| `branch` | name | first turn in that branch (the status line cannot tell the Mines, Sokoban or Gehennom from `main`) |
| `xl` | L | the first turn at experience level >= L |
| `turn` | T | the first shown turn >= T, T in 1K, 2K, 5K, 10K, 20K, 30K, 50K, 100K |
| `end` | null | the last tracked turn |

## Snapshot record

- game fields (copied from the xlog row): `gameid version role race gender0 align0 death turns maxlvl deathlev deathdnum
  achieve points starttime endtime xlog`; `w` = sampling weight (3.6: 1, sampled 3.4.3: 4). The xlog conduct bitfield
  is in `games.sqlite` (the record's `conduct` is the tracker's counters).
- `turn`, `s` (session index), `tracker` (commit).
- `stats`: `st st_raw dx co in wi ch align hp hpmax pw pwmax ac xl gold depth dungeon hunger enc conds` as the status
  line showed them (`st_raw`: 18/xx -> 18+xx, 18/** -> 118).
- `props`: `{"p": {property: [sources]}}`; sources `exper`/`race` (level tables), `outside` (gain message), `item:L` /
  `artifact:L` (equipment), `timed`, `status`, `form`, `proof`/`enlight`.
- `inv`: one object per letter: `l cls q` and, when known, `base` (singular name as shown), `otyp` (NLE object number when
  the name is a type), `buc spe chg named eroded worn`, `k` (provenance: `seen` menu/panel, `line`, `msg`, `template`,
  `placeholder`), `u` (may have changed silently), `qu` (count is a guess), `id` (true type from the dumplog),
  `n_in` (container contents count).
- `ll`: the turn of the last complete inventory view (full `i` listing, or a curses panel that is not cut); null = never.
  `turn - ll` is the confidence of item details (see Accuracy).

## Accuracy

- Engine ground truth at the same points (`accuracy/ACC_SNAP.md`): status 100%; with a full listing in the last 1000
  turns, item letters 99.3-100%, text 99.2-99.9%, quantity 99.6-99.9%, BUC 97%, enchantment 99.4%, worn 99.8%; with no
  listing ever, text 45-57% and quantity 64-75% (starting kits are known, later pickups are often seen only as a line).
  Intrinsics from level tables and announced gains 100%; silent gains ~26%; property claims 99.8% precise.
- Human end states vs dumplogs (`accuracy/ACC_HUMAN.md`, 993 games): item letters found 99.3% tty / 99.9% curses, type 98.6 /
  99.8%, BUC 99.2 / 99.6%, worn 99.1 / 99.7%, properties found 90.8 / 89.6% (complete games).
- Curses games with window borders off (`windowborders:0`, roughly 0.2% of games by a 60-game sample) are read as tty: their
  menus (`a) ...` items) are not parsed, so their items come from messages and the starting kit only and rarely enter item tables.
- Unidentified items keep their appearance (`base` without `otyp`); `id` is filled only for games with a dumplog.
  Rates of identified items are therefore lower bounds for item classes players often leave unidentified.

## Reproduce

```
python pipeline/stream.py             # all 40 parts: download, track, snapshot, delete (resumable)
python pipeline/rerun_norow.py 24     # PART_fix: no-row / partial games of parts tracked before d428279
python pipeline/rerun_curses.py 24 6  # PART_fix2: every curses game with the current tracker
python pipeline/fetch_dumplogs.py     # accuracy sample (<= 1 request/s, cached)
python pipeline/aggregate.py 8 && python pipeline/report.py
SCORE_SNAP=1 python eval/score_turns.py --corpus data/heldout --out eval/results_snap/heldout.json
python check/acc_snap.py && python check/acc_human.py
```
