# nh-tracker: NetHack frame-to-state tracker (2026-11-05 .. 11-09)

Human NetHack datasets (NAO and NLD-NAO) hold ttyrecs, and sometimes dumplogs, but no inventories. This tracker reads a
ttyrec the way the player saw it and writes the player state over time:
- status-line stats;
- the inventory letter by letter, with count, BUC, enchantment, charges, worn slot and how sure it is;
- intrinsics and extrinsics with their source;
- conduct counters and the identifications learned.

With a dumplog, it also compares the end state with the dumplog and writes each appearance's true type back into the
timeline.

The goal is profiles of what human players carry and are at a given depth or turn. Those profiles are for synthesizing
later-game start states.

Status: tracker and evaluation done; review fixes done (`eval/FIXES.md`). NLD-NAO is not downloaded yet.

## Run it

Python (`/puffertank/venv/bin/python`; the frame layer needs numpy and the bundled `tracker/_vt.so`):

```
import sys; sys.path.insert(0, '/puffertank/experiments/nh-tracker-20261105')
from tracker.state import track, load, hero_from_xlog
tl = track('game.ttyrec.bz2',                       # NAO/NLD ttyrec, tty or curses, NetHack 3.4.3-3.6.6
           dumplog='game.nh366.txt',                # optional: end-of-game comparison and true identities
           hero=hero_from_xlog('Val,Dwa,Fem,Law'),  # xlog role,race,gender0,align0: needed for curses games
           version='3.6.6')                         # xlog version: 3.4.x switches level tables and the gold rule
tl.rows[-1]['stats'], tl.summary['final_inv'], tl.summary['reconcile']['inventory']
tl.write('game.state.jsonl.gz')
header, rows, summary = load('game.state.jsonl.gz', parse=True)   # every row with the full inventory and props
```

Command line:

```
python -m tracker.state game.ttyrec.bz2 [--dumplog D] [--hero Val,Dwa,Fem,Law] [--version 3.6.6] \
    --out game.state.jsonl.gz [--print summary|final|rows]
```

A multi-session game is several ttyrecs. Each file is tracked on its own; carrying state across files is not done
yet (Next steps).

## Output (`tracker/FORMAT.md`)

One JSON line per shown turn (`T:` change), between a `game` header and a `summary`. A real row (PR, NAO 3.6.6 tty;
the inventory cut to 3 of its letters):

```
{"type":"turn","turn":2259,"f":3005,"t":1603512460701307,
 "stats":{"st":"10","st_raw":10,"dx":11,"co":14,"in":19,"wi":9,"ch":11,"align":"Chaotic","hp":19,"hpmax":42,"pw":5,
          "pwmax":63,"ac":5,"xl":6,"loc":"Dlvl:5","depth":5,"dungeon":"main","gold":25,"conds":[],"title":"PR the Thaumaturge"},
 "inv":[{"l":"a","t":"cursed rustproof athame named Magicbane (weapon in hand)","c":")","q":1,"w":["weapon"],"k":"seen","id":"Magicbane"},
        {"l":"k","t":"potion of holy water","c":"!","q":1,"w":[],"k":"seen","u":1},
        {"l":"G","t":"4 potions of holy water","c":"!","q":4,"w":[],"k":"seen","u":1}],
 "props":{"p":{"infravision":["race"],"telepat":["outside"],"sleep_res":["exper","race"],"fast":["outside"],
               "antimagic":["artifact:a","item:b"]}}}
```

- `inv` and `props` appear only when they change. `load()` carries them forward.
- `k` is the item's provenance: `seen` (menu or panel), `line` (an `x - item.` line), `msg`, `template` (starting kit),
  `placeholder` (letter known, item not)...
- `u` = the item may have changed silently; `qu` = the count is a guess.
- `id` is the true type from the dumplog.
- `props` sources: `exper`/`race` (level tables), `outside` (gain message), `item:<l>`/`artifact:<l>` (equipment),
  `timed`, `status`, `form`, `proof`/`enlight`.
- The summary has the final state, `reconcile` (the dumplog comparison) and `final_identified` / `final_attributes`.
  Those two are the end-of-game disclosure, kept apart and never applied to the state.
- `end_f` is the frame where the state froze.
- Object numbers: `tracker/objdata.json` `otyp` is the MAIL-on objects.c numbering. Use `nle_otyp` or
  `tracker/nle_objects.json` (by name) for NLE objects (FORMAT.md section 5).

## How it works (notes/frames.md, notes/state.md)

- **Frame layer** (`tracker/frames.py`, `tracker/ttyrec.py`, `tracker/vt.c`):
  - a C terminal emulator, settled frames (5 ms gap);
  - the message stream with `--More--` pages;
  - tty and curses windows with their pages, the curses perm_invent panel;
  - status lines.
- **State layer** (`tracker/state.py` with `props.py`, `ident.py`, `cops.py`, `doname.py`, `catalog.json`):
  - the inventory comes, strongest first, from:
    - full `i` listings and the curses panel;
    - pick-up, drop and identify menus;
    - `x - item.` lines;
    - 568 catalogued messages (drops, theft, wear, erosion, BUC glows, destruction...);
    - getobj prompts: their letter lists exist, and for class-complete verbs the class is exactly those letters;
    - the role kit.
  - The answer to a getobj prompt is never on screen. The used item is inferred from what follows: a message naming
    it, an identifying effect, the AC change, the next prompt's list. Uses that stay ambiguous flag their candidates
    `u`.
  - Properties come from the attrib.c level tables, gain/loss/proof messages, enlightenment, worn identified items and
    artifacts, status conditions and the polymorph form.
- **Reconcile** (`tracker/reconcile.py`): the end state against the dumplog; appearance -> true type is written into
  every row (`id`).

## Accuracy

Measured against exact engine ground truth (the lean engine replays agent and scenario key logs and dumps the true
state at every key; `notes/groundtruth.md`), and against human dumplogs and full listings.
Pre-fix numbers: `eval/REPORT.md`. Post-fix and the comparison: `eval/FIXES.md`.

| | pre-fix | post-fix |
|---|---|---|
| **engine GT, tty, `i` never opened** (911 games, 572K command rows) | | |
| letters recall / precision | 98.8 / 98.4 | 99.0 / 98.9 |
| type known (placeholders count as misses) / text exact | 82.1 / 70.0 | 85.2 / 75.9 |
| quantity / worn | 79.8 / 82.2 | 87.4 / 84.3 |
| rows with the exact letter set / whole inventory exact | 46.9 / 2.5 | 56.3 / 3.2 |
| property claims precision | 98.41 | 99.22 |
| **held-out engine games, `i` never opened** (150) | | |
| text / quantity / letter set exact | 67.4 / 74.7 / 46.1 | 75.8 / 84.9 / 55.6 |
| **held-out engine games, `i` paged to the end** (150) | | |
| text / quantity / letter set exact / whole inventory exact | 99.6 / 99.7 / 94.6 / 87.1 | 99.7 / 99.8 / 95.9 / 90.4 |
| **held-out human tty games, at 859 full listings** (35 NAO mid-game deaths) | | |
| letters recall / precision / text exact | 97.9 / 96.4 / 96.8 | 99.7 / 98.9 / 97.4 |
| **held-out human tty games, end state vs dumplog** (21 complete) | | |
| letters / quantity | 713 / 699 of 714 | 714 / 705 of 714 |

- **Status line:** exact at command prompts except the score. The score is exact where shown; where line 1 is cut at
  column 80 it is unknown (about half of the agent rows).
- **Where it is weak:**
  - tty players who never open `i` (and agents that ESC through `--More--`): items are per-letter mostly right, but a
    whole state is rarely exact;
  - identifications that print no message;
  - silently gained intrinsics (41% recall) and extrinsics of unidentified gear (8%). The dumplog `id` restores
    these when the item is held at the end.

## Speed

- One core: 0.07 ms per game turn in tty and 0.19 ms in curses, frame layer included (about 60 + 18 us per settled
  frame in tty, 97 + 45 in curses).
- A 5K-frame game takes about 0.4 s in tty and 0.7 s in curses. All 4.43B turns in the NAO xlog would take about
  90-250 core-hours, not counting download.
- Timelines are 18-330 KB gzipped per game.

## Known limits

- **curses without the inventory panel:** no kit is seeded, so the inventory stays empty until a listing (held out:
  Itadez, Loggers).
- **Games without `T:` on the status line** get few rows: the untimed mode writes a row only when the inventory or
  stats change.
- **Multi-session games:** each ttyrec is tracked alone. A tty restore starts with no inventory.
- **Mid-burst frames:** heavy output stalls (`data/var_stream`) make rows land in the middle of the next command's
  output. Row timing then degrades, and inventory does somewhat.
- **End-of-game windows in tty** are often missed by the frame layer. This is harmless, but `final_identified` is then
  empty.
- **No ground truth** for curses, 3.4.3, containers being looked into, `#call` or shops. These rest on human games
  and dumplogs only.
- **Starting kits** (`tracker/kits.json`) come from the engine corpus. Random kit items are class-only placeholders.
- **Messages the player never saw** (ESC at `--More--`, `msgtype=hide`) are lost. Their effects show up only at the
  next listing or prompt.

## Next steps

### (a) Streaming NLD-NAO

1. **Reader:** iterate NLD-NAO games from its ttyrec index (`nle.dataset`'s SQLite: game id -> ordered ttyrec parts,
   plus the xlog row). Pass `hero` from xlog role/race/gender0/align0 and `version`.
2. **Sessions:** run all parts of a game through one `Tracker`, in order. Extend `track()` to take a list of paths, so
   a restored session keeps the inventory, properties and identifications. Mark the state `u` at each restore until a
   listing or panel confirms it.
3. **Fix first** the open issues that hit human data at scale (`eval/FIXES.md` section 7):
   - seed the kit for curses games without a panel;
   - a turn clock for `!time` games;
   - write rows at input waits, not at the last frame before a `T:` change.
4. **Output:** one gzipped timeline per game, plus a per-game quality record:
   - interface, complete or not, number of full listings, share of rows within N turns of a listing;
   - share of `u` and placeholder items;
   - `end_f`, and whether a dumplog was matched.
   Shard by game id across cores at nice 10. Speed is about 0.07-0.19 ms per turn per core; storage about 100 KB per
   game.
5. **Sanity on a sample** before the full run: re-run `eval/human_eval.py` style listing checks on a few hundred
   streamed games stratified by version (3.4.3 is about half of NAO), interface and length. 3.4.3 has had little
   testing.

### (b) Profile distributions for synthesized start states

1. **Which rows to use:**
   - curses rows with a non-full panel;
   - tty rows within a few turns after a full listing;
   - other rows weighted by item provenance (`k`, `u`; FIXES.md section 4: listing-time accuracy is about 97-99% text
     exact).
   Rows at command prompts only.
2. **True types:** map appearances with the dumplog `id` annotation where a dumplog exists. Otherwise keep the
   appearance as "unidentified <class>" and let synthesis draw the type from the shuffled group. Map to NLE objects by
   name (`tracker/nle_objects.json`), never by `otyp`.
3. **Condition on what a start state needs:** role, race and alignment; Dlvl (first arrival at each level) and turn;
   XL.
   - Per condition, keep whole states, not independent marginals: a sampled start state should be a real player's
     inventory, intrinsics and stats at that point, with identities from the dumplog.
   - Also build marginals for checking: item type frequencies by class, counts, BUC and enchantment, worn slots,
     intrinsic rates, stat distributions.
4. **Biases to correct or report:**
   - survivorship: players who reach Dlvl N are better than average;
   - NAO accounts that play many games;
   - tty vs curses and version mix;
   - the agent-tuned kit templates.
5. **Validate:** hold out a set of human games and compare synthesized-state marginals with the held-out ones. Before
   using them as starts, check that NLE can build each sampled state (wizard-mode wishes or an init hook in the lean
   engine).

## Layout

| path | what |
|---|---|
| `tracker/` | the tracker (`state.py` entry point), data files (`catalog.json`, `kits.json`, `objdata.json`, `nle_objects.json`), `FORMAT.md` |
| `tests/` | 75 tests: frame layer, emulator, state rules, `test_fixes.py` (one or more per review fix) |
| `eval/` | `REPORT.md` (pre-fix evaluation), `REVIEW_0.md`, `REVIEW_1.md`, `FIXES.md` (fixes and post-fix evaluation), scripts, `results/` (pre-fix, REPORT.md), `results_pre/` and `results_post/` (both trackers on every set) |
| `snapshots/` | `prefix/` and `postfix/` trackers (the scored versions) |
| `notes/` | design notes: frames, state, messages, formats, ground truth |
| `gt/` | ground-truth tooling: replay, state dump, NAO stream converter, scenario generator, evaluation-set builders |
| `data/` | `corpus` (911 GT games), `corpus_inv`, `corpus_inv_paged`, `heldout`, `heldout_inv`, `heldout_human`, `var_*` stress sets, `samples` (tty human samples), kits, xlogs |
| `tools/` | catalogue, kits, object table builders, `fetch_heldout_human.py` |

Human recordings and dumplogs: `/puffertank/experiments/nld-nao-route-20261006/{recordings,dumplogs}`.

## Reproduce

```
cd /puffertank/experiments/nh-tracker-20261105
/puffertank/venv/bin/python -m pytest -q tests/
bash eval/run_fixes.sh     # every evaluation set, pre-fix and post-fix (eval/FIXES.md section 9 for the rest)
```
