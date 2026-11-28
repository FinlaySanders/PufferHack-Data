# State tracker: ttyrec -> player state over time (2026-11-06)

> Written during development (2026-11-06). The scripts and results it cites under `validation/`, `gt/`, `gtmsg/`, `eval/` and `data/` belonged to the tracker's first evaluation harness; they are no longer in the tree and are in the history at commit 16777d3. Line references `file.c:N` are to NetHack 3.6.6.

The state tracker is the layer above the frame layer (tracker/notes/frames.md). It turns a NAO/NLD-NAO ttyrec into a
timeline of what the player has and is: status-line stats, the inventory letter by letter (what the player sees,
with quantity, BUC/enchantment/charges when shown, worn state, and how sure the tracker is), intrinsics and
extrinsics with their source, conduct counters, the identifications learned, and, when a dumplog exists, a
comparison with the end-of-game truth plus the true identity of every appearance still carried at the end.
Output: one JSON line per turn change and a summary (tracker/FORMAT.md).

Code (all in this work directory):

| file | what |
|---|---|
| `tracker/state.py` | the tracker: event loop, inventory model, message handlers, timeline writer/reader (`track`, `load`) |
| `tracker/props.py` | intrinsics/extrinsics: level tables, catalogue gain/loss/proof rules, enlightenment, status conditions, equipment |
| `tracker/doname.py` | the object-name grammar: parse/render doname text, objnam.c plurals, appearance groups, cut-row completion |
| `tracker/ident.py` | messages that identify the type just used (makeknown after an obvious effect) |
| `tracker/cops.py` | catalogue entries executed by their effect op (armor destroyed, items destroyed, slot changes, ...) |
| `tracker/reconcile.py` | end-of-game comparison with a dumplog; identities applied back to the timeline |
| `tracker/dumplog.py` | dumplog parser, now also NAO's 3.4.3 format (`parse343`) |
| `tracker/objdata.json` | 3.6.6 objects[] (compiled from objects.c by `tracker/tools/objdump/dump_objects.c`), prop names, artifacts; `tracker/tools/build_objdata.py` |
| `tracker/kits.json` | starting-kit templates per role/race; `tracker/tools/build_kits.py` |
| `tracker/ranks.json` | rank title -> role (role.c roles[]) |
| `tracker/FORMAT.md` | the output format |
| `validation/state/` | `score_gt.py` (ground truth), `human.py`, `samples.py`, `coverage.py`, `timing.py`, `inject_i.py` + `build_inv_corpus.sh`, `first_diff.py`, `tracker/tools/trk_debug.py` |
| `tests/test_state.py` | 16 tests (46 with the frame and emulator tests) |

Source references `file.c:N` are NetHack 3.6.6 src/ (NetHack 3.6.6); `state.py:N` etc. are tracker/ here.

## 0. Results in short

| check | data | result |
|---|---|---|
| curses human games vs dumplog, the 5 complete games | ascensions, 6.5K-22.8K turns | every dumplog letter present (219/219, no extra), 0 type mismatches, quantity 218/219, BUC 112/112 where shown, enchantment 41/41 where shown, worn state 217/219, status 86/86 fields, wishes equal in 4 games and off by 1 in 1; properties (with the end identities) 79 of the dumplog's 80, 1 extra |
| tty human games vs dumplog, 5 complete deaths | 3.4.3 x2, 3.6.1, 3.6.4, 3.6.6 | 140/140 letters present, 0 type mismatches (1 partial name) |
| engine ground truth, tty, inventory viewed with `i` about every 100 turns (a tty human checks more often) | 42 games, 113K command states | letters 99.5% recall / 98.9% precision; text exact 91.8%; quantity 95.8%; BUC 98.6%; worn 98.6%; intrinsics 99.9% recall, all properties 99.9% precision; extrinsics of items whose type is shown 99.9% |
| engine ground truth, tty, inventory never opened (NLE agents, ESC at `--More--`) | 911 games, 1.04M command states | letters 98.8% / 98.3%; text exact 70.8%; quantity 81.1%; BUC 87.2%; worn 85.7%; intrinsics 98.8% recall, all properties 98.1% precision (section 3.2) |
| status-line stats | all ground truth | 100% at command states (the frame layer's result) |
| speed | 23 games | state layer 8-44 us per settled frame next to the frame layer's 24-95 us (+43% overall); 0.01-1.2 s per game |

## 1. Use

```
from tracker.state import track, load
tl = track('game.ttyrec.bz2', dumplog='game.nh366.txt', hero={'role': 'Valkyrie', 'race': 'dwarf'}, version='3.6.6')
tl.rows[-1]['stats'], tl.tracker.inv, tl.summary['reconcile']
tl.write('game.state.jsonl.gz')
header, rows, summary = load('game.state.jsonl.gz', parse=True)   # every row with full inv/props
python -m tracker.state FILE [--dumplog D] --out OUT.jsonl.gz
```

`hero` (from the xlogfile or dumplog) matters for curses games, where the welcome line is often not captured
(tracker/notes/frames.md section 7): without it the role is still read from the rank title on the status line
(`state.py:1545 role_from_title`), but race, and so race intrinsics, stay unknown. `version` selects the 3.4.3
level tables and the 3.4.3 gold rule (no gold object, `state.py:542 on_status`).

## 2. How it works

### 2.1 Event stream (`state.py:1583 track`)

The frame layer's messages, windows, curses panels, status changes and game events are merged by frame
(`events_of`): within a frame, events first, then messages, windows, panels and the status. The tracker keeps one
state; a timeline row is written when the turn counter changes (the state after every frame before the first frame
of the next turn, `state.py:1689 row`). Validation hooks in with `on_frame(f0, f1, tr)`.

### 2.2 The inventory model

`tr.inv` maps a letter to an item: the description as shown (article stripped), its parse (`doname.parse`),
class, quantity, worn slots, provenance `k` and flags (`u` may have changed silently, `qu` count is a guess, `cut`).
What sets an item, strongest first:

1. **Full listings.** An `i` menu with all its pages (`state.py:663 _listing`): listed letters are set exactly and
   other letters are removed. The curses perm_invent panel (`state.py:687 on_panel`): the same, except when the
   panel is full (cursinvt.c:86-87), where only letters of classes before the last shown class can be removed. A
   window right after a getobj prompt is that prompt's `?` candidate list, a subset, and only upserts
   (`state.py:576 on_window`). Multi-page windows carry the class header across the page break.
2. **Partial listings**: pick-up, drop, identify and put-in menus upsert the rows that belong to the inventory
   (rows under a class header, never floor/container lists).
3. **`x - item.` lines** (prinv, invent.c:2440; `state.py:879 h_prinv`). The count shown depends on the caller
   (tracker/notes/messages.md section 2): a pick-up prints the count picked up, wield/quiver/put on/identify print the whole
   stack. The tracker treats a line as a whole-stack display when it follows a wield/ready/put on/adjust prompt,
   comes during identification, carries an #adjust prefix, or pairs with another weapon line (`)` and `x` print
   the wielded and alternate weapons together, `state.py:928 _weapon_pair`). Otherwise, if the letter already holds
   the same object (same description apart from count and worn suffix, `doname.key`; mergable() needs equal
   knowledge flags), the count is added; a pick-up merged into the wielded stack prints no suffix
   (objnam.c:1186 mrg_to_wielded), so the stack keeps its worn state.
4. **Messages** naming an item: drop (do.c), altar drops, put in (pickup.c), theft, rot-away, offering, wear/take
   off (do_wear.c off_msg/on_msg and the 3.6.3+ simple names), erosion, BUC glows from dipping and prayer, wand
   dust, item destruction and armor destruction (`tracker/cops.py`). Names are matched by full description first
   and by type only for xname texts (eating and missile messages have no BUC or enchantment).
5. **getobj prompts** (invent.c:1425-1700). The bracket list is every candidate letter (compactified ranges,
   `state.py:47 expand_letters`); the answer is not on screen in 3.6.1+ (win/tty/topl.c:526-529). Every listed
   letter exists (a placeholder is made if needed). For verbs whose caller lists a whole class the class has
   exactly those letters (`state.py:33 VERB_CLASSES`): drink (potions), zap (wands), read (scrolls, spellbooks), eat
   (food, unless polymorphed), wield (weapons), throw (weapons and gold unless slinging, dothrow.c toss_objs), and
   drop/adjust/name (everything). Letters of that class missing from the list are removed; a listed letter that
   was removed by an ambiguous choice is restored (`state.py:442 _bracket_resync`).
6. **Starting kit** (tty new games): the role/race template (`state.py:1560 seed_kit`, `tracker/kits.json`, derived
   from the 911 corpus turn-1 inventories, which follow u_init.c ini_inv). Random items stay class-only
   placeholders; random counts are guesses (`qu`).
7. **Gold** follows the status line `$:` (3.6 only; 3.4.3 has no gold object).

### 2.3 Which item was used (the answer letter is not on screen)

A getobj prompt opens a selection (`state.py:379 _set_sel`). It is settled by, in order: a single candidate; an
echoed answer (never seen: 3.4.3 tty getobj calls yn_function with no choice list and returns before the
echo, src_versions/v343 win/tty/topl.c:357-360 vs 449-452; 0 of 323 prompts in the 9 tty samples carry one; corrected
2026-11-09, eval/FIXES.md R16); a later message naming the item (`resolve_sel`); a throw candidate that is the only
non-gold or the only missile-type item; the dip prompt `What do you want to dip X into?`; the `Call a ...:` prompt
(its appearance); an identifying effect that only one candidate's appearance group allows (`tracker/ident.py`);
the AC change after wearing (below); and a thrown object picked back up into its letter. A use-up whose item stays
unknown is kept pending and its candidates are flagged `u`; a later full or class-complete list settles it.

- **Quaff** removes one potion when the prompt is answered (potion.c:585 useup); **read** on "As you read the
  scroll, it disappears." (read.c:387); **eat** removes one item, and an interrupted meal ("You stop eating")
  restores a single item as partly eaten or splits a stack: the partly eaten piece gets a new letter
  (eat.c:341 touchfood, splitobj + addinv) predicted by invent.c:585 assigninvlet (`state.py:277 predict_letter`,
  tracking lastinvnr from new letters).
- **Throw/fire**: one item leaves the stack per throw; "You throw/shoot N X." gives N (dothrow.c:208). A bare
  "In what direction?" with a quivered stack is a fire candidate, confirmed by a missile line naming the quiver's
  item (`state.py:1293 h_missile`).
- **Wear**: the next wear/take off prompt omits/lists worn armor, so the letter that left the list is the one
  worn or taken off (`state.py:800 _wear_diff`). Worn armor's enchantment becomes visible
  (do_wear.c:216/331/450/524/624 "evident because of status line AC"): the tracker reads it from the AC change,
  ARM_BONUS = a_ac + spe - min(erosion, a_ac) (do_wear.c:2109 find_ac), when the appearance group shares one a_ac;
  the same check picks the worn candidate when several fit (`state.py:497 _check_ac`).
- **Identification**: renames propagate to every item with that appearance (`learn_type`), from engrave-ID
  (engrave.c:754/777/788), "This is an identify scroll.", spellbook study (spell.c:380-420 makeknown), effect
  messages (`ident.py`, 54 rules: healing potions, booze, sickness, hallucination, magic mapping, enchant
  armor/weapon, destroy armor, wand bolts, wishing, speed boots, levitation, helm of opposite alignment, cloak of
  displacement...), and listings that show a new name for the same letter (`state.py:331 _learn_rename`).
  `Call X: name` (typed) applies the called name to that appearance.

### 2.4 Properties (`tracker/props.py`)

- Role and race level intrinsics from the attrib.c tables at the status-line XL, including the silent level-1 ones
  (`props.py:124 level`); Knight jumping from u_init.c:709.
- Gain/loss and proof messages: every catalogue entry with an intrinsic effect (`props.py:183 _apply`), plus
  rules the catalogue does not carry (pet eating eat.c:704, cannibalism, sacrificing a pet pray.c:1453, stoning and
  sliming slowdown timeout.c; `props.py:24 EXTRA_RULES`).
- A proof (resisted ray, control prompt) or an enlightenment line that no known source explains is recorded as
  `proof`/`enlight`; if unidentified equipment was worn then, it lapses when the equipment changes
  (`props.py:253 _unid_worn`, `257 _worn_sig`).
- Extrinsics from worn armor and accessories whose type is identified (objects.c oc_oprop, plus the alchemy smock's
  acid resistance) and from artifacts wielded or carried (artilist.h; `props.py:392 extrinsics_of`).
- Status-line conditions give blinded, deaf, confusion, stunned, halluc, stoned, slimed, strangled, sick,
  levitation and flying. While `HD:` shows, the status title names the polymorph form, and the form's properties
  (polyself.c:56-98 set_uasmon, evaluated for every monst.c form into `objdata.json forms` by
  `tracker/tools/build_objdata.py`) are added with source `form`.

### 2.5 Reconciliation (`tracker/reconcile.py`)

Compares the last state with the dumplog: status fields, inventory letter by letter (presence, type relation,
quantity, BUC and enchantment where the tracker had them, worn state), Final Attributes and Final Status (only
properties enlightenment can report: no energy regeneration line exists, and divine protection shows only as a
defense bonus, cmd.c:2847-2858), and the wish count (zap.c:5333). The appearance -> true type pairs found this way
are added to every timeline item as `id` (`annotate`): shuffled appearances are fixed for the whole game, so this
also holds for items held earlier.

## 3. Validation

### 3.1 Human games vs dumplogs (`validation/state/human.py`, `samples.py`; results in `validation/results/state/`)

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

The tty samples with dumplogs, all complete deaths: tmrykr 3.4.3 33/33 letters (23 same, 9 appearance, 1
partial), Jughead 3.4.3 24/24 (14 same, 10 appearance), spiridion 3.6.1 21/21 (1 placeholder), caymanjim 3.6.4
34/34 (all same), DaveT 3.6.6 28/28 (18 same, 9 appearance, 1 called). The 3.4.3 ones use the new parser for NAO's
3.4.3 dump format. These five are tty games where the player opened the inventory now and then.

### 3.2 Engine ground truth (`validation/state/score_gt.py`)

At every command-prompt state of a game in data/corpus (non-wizard keys only), the tracker state of that settled
frame is compared with the true state (gt/py/gt2jsonl.py): letters, visible text, quantity, BUC as shown, worn
slots; status stats; active properties split into intrinsic, extrinsic (and extrinsic whose source item shows its
type), and timed. These games are tty 24x80 3.6.6.

Two settings:
- `data/corpus`: the agent key logs as they are. The agents never open the inventory, and they often press ESC at
  `--More--`, which hides the rest of the messages (WIN_STOP): pick-ups whose lines were never shown, gains never
  announced. This is the worst case for a tty tracker.
- `data/corpus_inv` (`validation/state/build_inv_corpus.sh 14 4`): 42 of those games rebuilt with `i` + ESC
  inserted at about 1 in 4 eligible command waits (`inject_i.py`, never inside a count prefix); `i` takes no game
  time, and 39 of 42 games end on the same turn as the original (the 3 others are still exact ground truth for
  their own key log). Inventory views land about every 100 turns, which is less often than the tty human game PR
  (inventory windows in 3.3% of frames).

| | corpus_inv (42 games, 113K states) | corpus (911 games, 1.04M states) |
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

What the remaining differences are (`validation/state/score_gt.py` breakdowns, `first_diff.py`, `tracker/tools/trk_debug.py`):
- Items whose pick-up line was hidden by ESC at `--More--` exist only as placeholders until a prompt or listing
  shows them (corpus `never`/`placeholder` categories).
- Stacks the agents throw one at a time with no message naming the missile (silent throws, then autopickup).
- Eating from one of several same-type stacks, where the messages do not tell which.
- Identifications with no message (makeknown on wear of a cloak of protection, helm of brilliance with spe != 0,
  zap effects on monsters) leave the old appearance until a listing.
- Timed properties without a status-line flag (see invisible from a potion, vomiting).
- Extrinsics of unidentified worn items: true but not knowable from the screen (the `id` annotation and
  `props.extrinsics_of` restore them after the game when the item is still held).

### 3.3 Catalogue coverage (`validation/state/coverage.py`)

Over 217K messages of 46 games (the 18 human files and 28 corpus games), 325 catalogue entries occur and the
tracker acts on 169 of them. The unhandled ones with an effect are listed in
`validation/results/state/coverage.txt`; the frequent ones are status-line duplicates (hunger, level up, attribute
changes, all read from the status line instead), shop price quotes, and rare events (fountain dips, two-weapon
toggles, wresting, engrave hints that narrow a wand to a set of types).

## 4. Speed (`validation/results/state/timing.json`, one core)

| file | interface | frames | rows | frame layer | state layer |
|---|---|---|---|---|---|
| PR | tty 33x140 | 4,926 | 2,216 | 0.24 s (48 us/f) | 0.13 s (27 us/f) |
| StellaSchnella | curses | 17,849 | 4,874 | 1.69 s (95) | 0.72 s (41) |
| TouGDQ | curses | 24,400 | 8,875 | 2.25 s (92) | 0.95 s (39) |
| ValkGDQ-01-15 | curses | 28,261 | 11,402 | 2.61 s (92) | 1.22 s (43) |
| aoei-03-14 | curses | 20,634 | 7,042 | 1.84 s (89) | 0.91 s (44) |
| 9 tty samples, 3.4.3-3.6.6 | tty | 1,631-3,068 | 948-2,559 | 0.08-0.21 s (41-95) | 0.02-0.04 s (8-20) |
| corpus champion games | tty 24x80 | 6,094-18,898 | 3,258-9,473 | 0.26-0.79 s (41-43) | 0.12-0.39 s (19-21) |

- 23 files, 194K frames: frame layer 14.8 s, state layer 6.3 s. The state layer costs most in curses games, where
  every perm_invent redraw is parsed into items again.
- Output: 18-330 KB gzipped per local NAO game.
- At NLD-NAO scale: a 5K-frame game takes about 0.45 + 0.15 s, so 1M games are about 170 core-hours (5-6 hours on
  32 cores at nice 10), not counting download. The length distribution of NLD-NAO games is not measured.

## 5. Limitations and next steps

- tty without inventory views is the hard case (section 3.2); with occasional `i`, or curses perm_invent, the
  inventory is close to exact. For NLD-NAO, games can be weighted by how often their inventory was resynced
  (`k` per item, `u`/`qu` flags).
- Container contents (`in`, `in_partial`) are tracked from put-in/take-out messages and "Contents of" windows but
  are often partial; the dumplog's container blocks are the end truth.
- Price identification (shop quotes) and engrave hints are not used; shopping only clears the unpaid suffix.
- Conduct counters are lower bounds (counted from what was displayed); the xlog conduct bits are exact.
- Curses games need `hero=` for race/alignment; NLD-NAO's xlogfile has these for every game.
- 3.4.3 tty games are handled by the same rules (the getobj answer is not echoed in 3.4.3 either: eval/FIXES.md R16);
  message wording differences are covered by the catalogue's version-tolerant regexes, but no 3.4.3 engine ground
  truth exists, only dumplogs.
- The tracker never sees keys; anything decided by an unseen key is inferred, and the inference is flagged.
