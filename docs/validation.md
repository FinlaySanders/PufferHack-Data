# Validation

How right the tracker is, and how that was measured. The current numbers come first; the earlier ones were measured
while the tracker was written, in Python, against engine ground truth and the local games. Their harnesses
(`validation/`, `eval/`, `gt/`, `gtmsg/`, `check/levels_dumplog.py`) are in the history at commit 16777d3; the tracker
has been extended since, so they describe the parts they measured, not today's whole tracker.

## 1. The scoreboard (current)

`scoreboard.py` measures every field a start state is made of, in two ways, and prints one table (right / no value / wrong
per field; every disagreement is kept in `PHDATA/scoreboard/TIER.json`, `--show FIELD` lists them):

- **Human games, against the dump** (`sample`: 515 local games in 3 minutes; `full`: all of them): the tracker's end
  state against every section of the end-of-game dump: items and bag stacks (type, count, blessed/cursed, enchantment,
  charges, erosion, worn), HP, energy, AC, gold, level, attributes and their bases, hunger, encumbrance, Luck and
  alignment bands, properties, genocides, wishes.
- **Engine games, against exact truth** (`engine`: 200 games in four minutes, logs 0-59 and 1560-1699 of the
  trained-agent corpus). The first 60 are development games, traced while rules were written; the 140 from logs
  1560-1699 never were, and the headline numbers come from them alone (the scoreboard's `heldout`).
  `groundtruth/replay.c` plays recorded trained-agent games again on PufferHack, with an inventory or spell-menu view
  every 25 keys as human players look at their pack, and writes the recording (NAO's format) and the hero's true state
  at the end of every turn (`ph_hero_dump`: every object's true fields, nutrition, timeouts, base attributes, Luck,
  alignment, prayer, flags, conduct, pets, lycanthropy, discoveries). The tracker reads only the recording. Every 50
  turns a start is built from its state exactly as `library.py` builds one, and the engine's description of the built
  hero is diffed against the real hero's: every line of the export, nothing picked by hand (a line kind the comparison
  does not know is reported as `unparsed`). Item fields the hero may not know are split by whether they knew; what they
  did not know, the start draws by a rule, and those rows are expected to differ.

The engine tier is the complete check: it covers fields no dump shows, and a gap anywhere in the pipeline (tracker,
`library.py`, `ph_build`) shows as a wrong field. The human tier shows the same tracker on real terminals and real play.
The baseline before the fixes (2026-12-02, tracker f40edd2) is in `PHDATA/scoreboard/engine_diff_baseline.json`.
Sources and checks stay apart: the tracker's identification rules are learned from other engine replays (logs 60-1559,
1,500 games in `PHDATA/groundtruth_rules`, `nethack/tools/build_discovery.py`) and from the engine using each type
(`identify_corpus.c`), never from the 140 held-out games. The same replays give the odds a start state draws
from where the game shows a fact but not its number: the time left on a timed condition (`nethack/timeouts.json`,
`build_timeouts.py`; the row `property timed` checks that the condition runs, `property timeout (drawn)` is the draw).
Three build-side artefacts the tier found (2026-12-03) are handled in `ph_build`: the spec's attributes are the status
line's values, so a Weak hero's St and a wounded-legged one's Dx are set one above them (the game shows ATEMP -1 on
the base); the build's own u_init rolls the role's kit, whose weapons start at Basic for free, so a skill the spec sets
below that level gives its slots back (a Barbarian's two-handed sword kit against the real battle-axe one, 117 wrong
`slots` rows in one game); and the arrival on the built level runs the game's autopickup, so it is off while the hero is
placed (gold and `$?!/` items lying on the arrival square were picked up, 15 wrong `gold` rows). A fourth is handled in
`library.py`: the wish parser cuts a monster's name off the front of a wish (objnam.c readobjnam), so "Uruk-hai shield"
made a random shield; the library writes that type by its appearance.

Every field, as `scoreboard.py --write` last wrote it from `docs/status.json` (the README's status table comes from the
same numbers):

<!-- fields: scoreboard.py --write -->
<!-- /fields -->

## 2. The end state against the dump

`check.py` tracks every game that has a dump and compares the tracker's end state with it: carried items and bag
stacks, letter by letter. An item the game never identified is right when the tracker has it with the right class.
CI measures the fixture games on every push, and `check.py --full` all local games.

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

## 3. The C tracker against the Python one (2026-11-29)

The tracker was ported from Python (`tracker/*.py`, last at commit dda3e9a) to C. On 310 games (the 10 fixture games
and 300 local 3.6.6 and 3.6.7 games with dumps) the C wrote the same trajectory line for line, the same health at
all 32,294 profile points and the same accuracy counts, except for 2 games where the Python's branch labels depended
on its set iteration order (`levels.c` now follows the order the stairs were taken). The item-name grammar was
compared on 34,964 texts (`tests/data/doname.jsonl.gz`, `tests/test_doname.py`), the patterns against Python `re`
on every pattern and test text (`tests/test_patterns.py`).

The one change made since then on purpose: NAO's 3.6.6 builds print 3.6.7's priest protection line
(`docs/inputs.md` section 6), which neither tracker read; with it, 208 of the 310 games gain divine protection where
the hero bought it, and nothing else changes.

## 4. Route inference (2026-11-29)

`analysis/routes.py` infers where each key item came from; `analysis/validate_routes.py` checks the inference against
the messages of the recordings. On 300 Castle states: `analysis/results/validation_castle.md`.

## 5. Levels and branches (2026-11-14)

- Engine ground truth, the branch of every tracked turn: early games 100%, mid 99.75% (Mines in 23 games), late
  99.62% (Gehennom in 318, Ludios, the quest); level purity 99.97-100%.
- 1,029 human NAO games tracked to the end against their dump's dungeon overview (levels visited per branch, found /
  confirmed): main 99.2 / 98.6%, Mines 97.2 / 97.7%, Sokoban 98.9 / 99.0%, Gehennom 99.5 / 98.7%, Vlad's 99.2 /
  98.5%. Landmarks found: Oracle 98%, Valley 99%, Sanctum 97%, Minetown 96%, Sokoban entrance 95%, Vlad's entrance
  90%, Mines entrance 92%, Rogue level 93%, Castle 90%, Big Room 85%, quest portal 86% (the call comes on arrival; the
  overview names the portal only once it is found).

## 6. First evaluation (2026-11-09)

Before the tracker handled bags, spells and skills, against exact engine ground truth: an engine replayed agent and
scenario key logs and wrote the true state at every key.

| | result |
|---|---|
| engine games, tty, inventory never opened (911 games, 572K command rows): letters recall / precision | 99.0 / 98.9 |
| the same: type known / text exact / quantity / worn | 85.2 / 75.9 / 87.4 / 84.3 |
| held-out engine games with the inventory paged at every turn (150): text / quantity / letter set / whole inventory exact | 99.7 / 99.8 / 95.9 / 90.4 |
| held-out human tty games at 859 full listings (35 NAO games): letters recall / precision / text exact | 99.7 / 98.9 / 97.4 |
| property claims precision | 99.22 |

## 7. The state (2026-11-06)

### 7.1 Human games against their dumps

The 5 complete curses games (Stella, TouGDQ, ValkGDQ-01-15, WizGDQ, aoei-03-14):

| game | letters | type | quantity | BUC shown | spe shown | worn | status | props found, missed / extra (with ids) | wishes trk/dump |
|---|---|---|---|---|---|---|---|---|---|
| StellaSchnella | 36/36 | 36 same | 36 | 24/24 | 8/8 | 36 | 17/17 | 15/15, - / - | 8/8 |
| TouGDQ | 52/52 | 47 same, 2 called, 2 appearance, 1 partial | 52 | 21/21 | 8/8 | 52 | 17/17 | 16/16, - / - | 10/10 |
| ValkGDQ-01-15 | 40/40 | 29 same, 7 appearance, 3 called, 1 placeholder | 39 | 22/22 | 8/8 | 39 | 18/18 | 18/18, - / - | 7/6 |
| WizGDQ | 40/40 | 39 same, 1 appearance | 40 | 27/27 | 8/8 | 40 | 17/17 | 16/16, - / fixed_abil | 10/10 |
| aoei-03-14 | 51/51 | 51 same | 51 | 18/18 | 9/9 | 50 | 17/17 | 14/15, detect_monsters (timed) / - | 10/10 |

"appearance" and "called" mean the tracker showed the item as the player saw it ("pearl ring", "wand called van")
and the dumplog names its type; these are the identities `annotate` writes back. The 4 incomplete files (first
sessions) are compared too, but their dumplog describes a later point of the game.

The one 3.6.6 tty sample with a dump, a complete death: DaveT 28/28 letters (18 same, 9 appearance, 1 called), a tty
game where the player opened the inventory now and then.

### 7.2 Engine ground truth

At every command-prompt state of an engine game (non-wizard keys only), the tracker's state at that settled frame was
compared with the true state: letters, visible text, quantity, BUC as shown, worn slots; status stats; active
properties split into intrinsic, extrinsic (and extrinsic whose source item shows its type), and timed. These games
are tty 24x80 3.6.6.

Two settings:
- the plain corpus: the agent key logs as they are. The agents never open the inventory, and they often press ESC at
  `--More--`, which hides the rest of the messages (WIN_STOP): pick-ups whose lines were never shown, gains never
  announced. This is the worst case for a tty tracker.
- the inventory corpus: 42 of those games rebuilt with `i` + ESC
  inserted at about 1 in 4 eligible command waits (never inside a count prefix); `i` takes no game
  time, and 39 of 42 games end on the same turn as the original (the 3 others are still exact ground truth for
  their own key log). Inventory views land about every 100 turns, which is less often than the tty human game PR
  (inventory windows in 3.3% of frames).

| | inventory corpus (42 games, 113K states) | plain corpus (911 games, 1.04M states) |
|---|---|---|
| letters recall / precision | 99.49% / 98.93% | 98.83% / 98.28% |
| text exact / same type / other / placeholder | 91.80% / 3.35% / 3.67% / 1.17% | 70.80% / 12.37% / 5.14% / 11.70% |
| quantity exact | 95.78% | 81.06% |
| BUC as shown | 98.55% | 87.21% |
| worn slots exact | 98.58% | 85.66% |
| stats (hp, hpmax, pw, pwmax, ac, xl, exp) | 100% | 100% |
| intrinsics recall / precision of all properties | 99.87% / 99.86% | 98.84% / 98.13% |
| extrinsics recall, all / source item shows its type | 65.3% / 99.93% | 55.9% / 83.4% |
| timed recall | 64.1% | 79.5% |

What the remaining differences are:
- Items whose pick-up line was hidden by ESC at `--More--` exist only as placeholders until a prompt or listing
  shows them (corpus `never`/`placeholder` categories).
- Stacks the agents throw one at a time with no message naming the missile (silent throws, then autopickup).
- Eating from one of several same-type stacks, where the messages do not tell which.
- Identifications with no message (makeknown on wear of a cloak of protection, helm of brilliance with spe != 0,
  zap effects on monsters) leave the old appearance until a listing.
- Timed properties without a status-line flag (see invisible from a potion, vomiting).
- Extrinsics of unidentified worn items: true but not knowable from the screen (the end's identities restore them
  after the game when the item is still held).

## 8. The frame layer (2026-11-06)

### 8.1 Engine ground truth (tty)

The engine logged every message string after its window call returned (reached the screen, or stopped by ESC at
`--More--`), and its own recording was converted to NAO's format, one settled frame per input wait.

Corpora:

| corpus | games | frames | what it tests |
|---|---|---|---|
| plain | 64 scen9 late-game (XL 8-16, DL 5-50) | 249,519 | status, messages (wizard setup, wishes, eating, quaffing, theft, polymorph...) |
| human | same games, `hitpointbar,showscore,statushilites:10,hilite_status:...` | 249,519 | status with hilites and bracketed titles |
| three | same games, `statuslines:3,!time,!showexp` | 249,235 | missing fields (on 24 rows the 3rd line is off screen) |
| inv | the 64 logs with 1,728 `i`/`:` + ESC inserted | 161,432 | inventory menus vs `inv_strs`; 43 games diverge where an inserted key lands in a getpos |
| champ | 24 champion-agent games, 2.1K-25K keys, up to 81K turns | 275,514 | natural play: shops, pick-up menus, spells, long runs |
| plain/champ `.ta` | 15% / 10% simulated type-ahead | 210,484 / 248,200 | eviction capture |

Results:

| check | result |
|---|---|
| messages, in order (difflib on the whole game), plain / human / three / inv / champ | 262,142/262,142, 262,142/262,142, 262,142/262,142, 148,782/148,792, 240,598/240,599 |
| tracker messages that are not engine messages | 0, 0, 0, 7, 1 |
| messages on the right wait (the rest are 1 wait early: the hook logs after a putstr that blocked in `--More--`) | 262,133 / 262,142 (plain) |
| type-ahead plain .ta / champ .ta, with capture | 262,142/262,142 / 240,598/240,599 |
| type-ahead without capture | 221,158 / 213,339 |
| status fields at command waits, plain: 21 fields x 43,408 | 20 mismatches: enc 14, hp/hpmax 3+3, all display lag |
| champ: 216,635 command waits | 42 mismatches: hunger 5, turn 37 (`T:25` shown while moves=29 during a multi-turn search), display lag |
| human (hitpointbar, statushilites) | 0 mismatches; `S:` compared on 1,131 frames, dropped as possibly cut on the others (80 columns) |
| tty menus detected at engine menu waits | 664/664, 1,121/1,121, 2,388/2,388 |
| inventory windows (inv) | 721 windows, 11,536 items; 11,509 exact, 27 cut at column 79 (114 flagged `cut`, all prefixes of the truth); 101/101 single-page windows exactly the engine's inventory |
| turn counter at command waits (plain / champ) | 0 / 37 off, all display lag |

- Remaining message differences:
  - inv: the `v` command's build date (`Thu Nov  5`, two spaces from the date); `It reads:` plus a
    quoted marker label kept as one message; 2 getlin prompts that were typed, erased and retyped.
  - champ: one prompt hard-wrapped after `XUXAXA.  ` keeps one space, not two.
  - three: `bad_conds` 18,257 and no `T:`, because the third status line is below row 24 of NLE's
    fixed terminal. Expected.

### 8.2 Human recordings

| check | result |
|---|---|
| final status vs dumplog final status lines, 5 complete games | 0 differences in 18-19 fields each |
| turn counter | never decreases; ends at the xlog turns on the 5 complete games; ends at the expected turn of each first-session file |
| dumplog "Latest messages" (last 50) vs message stream | 230/250. Unmatched: 12 Norep'd `Unknown command '^M'.` repeats (cmd.c:4950, never displayed) and 8 fight lines not visible in any recorded frame |
| inventory menus vs perm_invent on the same frame (2,611 menus) | 38,857/38,859 entries agree; 14,635 entries are beyond the panel height |
| final panel vs dumplog inventory letters | every panel letter is in the dumplog, except items used at the very end (the sacrificed Amulet `p`, 1 more each in 2 games); the panel lacks 11-28 letters because it was full |

## 9. The terminal emulator (2026-11-05)

- Against pyte 0.8.2 (an independent Python VT emulator, extended with SU/SD): characters and cursor equal on every
  mid-game settled frame of 18 recordings (151,432 frames); the only differences are the last 1-3 frames of each file,
  after the alternate screen is left (pyte does not implement it). Colours and attributes equal on 1.63M non-blank
  cells of 3 files.
- Against NLE's converter (libtmt): tty games 100% of frames exact at full size, 85.5% at its 24x80 crop; curses games
  0.1-3.7% exact (84-88% of cells), because libtmt has no scroll regions, scrolls the whole screen on SU/SD, and drops
  256-colour codes (`third_party/libtmt/tmt.c:208, 301-302, 320`). NLE's DEC fold maps corridor `a` to `|`
  (`stripgfx.c:355-356`), so curses-symset corridors come out as walls.

## 10. The catalogue against real messages (2026-11-05)

The "Latest messages" of 391 NAO dumps (3.6.1 to 3.6.6) and the message windows of 9 local recordings:

| corpus | segments | matched | share | entries hit |
|---|---|---|---|---|
| dumplog messages | 19,662 | 4,672 | 23.8% | 97 |
| ttyrec message lines | 231,595 | 45,867 | 19.8% | 282 |
| dumplog inventory rows (`menu_row`) | 14,854 | 14,853 | 100% | |
| dumplog Final Attributes lines | 9,906 | 9,906 | 100% | |
| ttyrec perm_invent rows (`menu_row`, curses `x) item`) | 5,093 distinct | 5,093 | 100% | |
| ttyrec status line 2 (`botl2`) | 51,710 distinct | 51,131 | 98.9% | |

The unmatched share is mostly combat, monster actions and level feelings, out of scope by design (the most frequent:
`The magic missile whizzes by you!`, `You hit the soldier!`).
- Gaps found this way were added: proofs, control prompts, engraving verbs, life saving, spells, pack hatching,
  `You are already wielding that!`, and the Amulet's `You feel the amulet draining your energy away.`.
- The leftovers do not affect the state: the bugle, `The door resists!`, `Some text has been burned into the floor
  here.`, `You sense your surroundings.` (#terrain), `You feel dizzy for a moment, but the sensation passes.`. Curses
  menus drawn over the message window (`| w) a blessed +N quarterstaff`) are window rows, not messages.
- One text is in no source: `Your eyes sting.` (50 recorded lines), in neither 3.6.6 nor 3.6.7, so probably a NAO
  patch.
