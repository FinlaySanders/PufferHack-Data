# Ground truth for the frame-to-state tracker (2026-11-05)

Goal of this note: a way to run games on our engine that gives (a) a real ttyrec byte stream and (b) the exact player state
after every key: true inventory, the inventory strings the player sees, attributes, HP/Pw/AC/XL/exp, intrinsics and
extrinsics, conducts, depth and branch. The tracker reads (a). Its output is scored against (b).

Short version, corpus (section 10, added in a second pass on 2026-11-05). data/corpus holds 911 games with exact ground
truth: 3.09M keys and 2.67M state records, 1.11M of them at command prompts.
- early: 100 games (60 trainer, 40 masked agent).
- mid: 100 champion games, up to 81K turns.
- late: 711 games. 391 start from human kits wished from every local NAO dumplog: XL up to 30, DL up to 49, 52-54 items,
  up to 8 artifacts. 320 start from random late-game kits.
Each game has:
- the key log;
- the engine's ttyrec;
- a NAO-style ttyrec with ONLCR and human timing, which is what the tracker reads;
- a JSONL of the full true and visible player state at every key where something changes, with the settled frame
  each record is on.
Checks:
- Lean vs stock NLE 3.6.6: RNG and messages equal at every key in 911/911 games. All 24 state sections equal in 911/911;
  in 2 games only the glyph observation vectors differ.
- The tracker's decoder at all 3,087,821 input waits:
  - equals pyte (an independent emulator) at every wait;
  - equals the engine's own tty_chars at 99.2% of waits on the bytes NLE wrote. Every one of the 24,853 differences is
    libtmt's immediate line wrap.
- At command prompts the JSONL's visible inventory and status line agree with the true state everywhere.
Findings:
- NLE's tty_chars observation is not what a real terminal shows on 7.5% of waits: libtmt wraps at once and no ONLCR
  step is applied (section 8).
- All agent key corpora ran without status lines (!status_updates). The corpus replays them with status lines on,
  which does not change the game.

Short version of the first pass. Path A is built and checked. It replays any stock-diff key log on the lean engine (0f4efcabe) and writes the
engine's own NLE ttyrec plus a per-key state file. The state is the stock-diff snapshot, the same one the harness uses to
compare the lean engine with stock NLE. On every game tried, the lean engine matched stock NLE 3.6.6 at every key. That
covers RNG, messages and all 24 snapshot sections. The NLD converter also reproduces the engine's own screens from the
ttyrec at every key: in v3 mode, in NAO-style v1 mode, and with pty-like random chunking (on the 3 games tried; v1 mode
differs from the engine where libtmt's immediate wrap matters, section 10). The existing key corpora stop at
early or mid game. A new wizard-mode generator (`gt/scen9.c`, a prototype) produces late-game heroes and item and
intrinsic events. All 64 games of a first corpus are state-identical to stock.

The big gap is on the human side. 8 of the 9 local NAO ttyrecs are the curses interface on 118-144 column terminals, with
perm_invent. Our engine only renders tty at 80x24. That needs path B (section 6).

Everything lives in /puffertank/experiments/nh-tracker-20261105:
- `gt/`: the tools.
- `data/`: the corpora and census.
- `wt/lean`: a detached worktree at 0f4efcabe, never edited.
- The library is a plain build of that worktree at /puffertank/experiments/engine-loop-20261101/plain/trk_lean. Its layout
  key is fb3567c51148959d2, the same as fx37's.

## 1. What the tracker will see

Human data (local sample, `gt/py/human_layout.py`, output in `data/human_layout.txt`):

| ttyrec | interface | terminal addressed | perm_invent | status rows (0-based) |
|---|---|---|---|---|
| PR-2020-10-24 | tty | 33x132 (dgamelaunch menu); game at 24x80 | no | 22-23 |
| StellaSchnella, TouGDQ, ValkGDQ x3, WizGDQ, aoei x2 | curses (cursor hidden around updates, framed windows, DECgraphics `ESC ( 0`, 256 colours `38;5;N`) | 34-35 rows x 118-144 cols | on in >99% of sampled frames | 29-37, moving within one game (terminal resized) |

The sample is small and biased. It holds the players that have local dumplogs and includes the GDQ speedrun accounts. Still:
- 3.6.0 and 3.6.1 have no curses port. Curses entries first appear in /puffertank/nle-stock/doc/fixes36.2:532.
- 3.4.3 is tty only.
- So curses is possible only in 3.6.2+ games. Those are xlogfile.nh362 and xlogfile.nh363+ in nld-nao_xlogfiles.zip, about
  64% of the 3.6 xlog bytes.

What that means:
- Render human ttyrecs at the size they address. The NLD converter takes term_rows and term_cols
  (/puffertank/nle-stock/third_party/converter/converter.c:181-215). The 24x80 crop loses the curses status lines and the
  perm_invent panel.
- NAO ttyrecs are v1. One frame comes per pty read, with no keys and no channels (converter.c:292-296). The tracker gets
  partial screens between input waits and never sees the keys typed.
- tty does not echo a getobj or yn answer on screen. The answer is written only into the toplines buffer
  (wt/lean/win/tty/topl.c:577-588), so ^P shows it but the frames do not. Which item was used must be inferred from what
  follows. The ground truth has the real key, so this inference can be scored.
- `convert()` returns the number of unfilled frames. The number of frames filled is `B - r`
  (/puffertank/nle-stock/third_party/converter/pyconverter.cc:145). Reading it as a frame count silently drops or garbles
  frames.

## 2. Path A (built): lean engine + key logs -> ttyrec + per-key state

### Engine facts it rests on
- The lean engine writes an NLE ttyrec when nle_start gets a FILE. It is bz2-compressed (wt/lean/src/nle.c:293-302). The
  stream has three channels:
  - channel 0: terminal bytes at every flush (nle.c:424-442);
  - channel 1: the key, written just before each step (nle.c:1408-1411);
  - channel 2: the score, after each step and after start (nle.c:1417-1438, 699-706).
- The NLD converter in v3 mode emits one frame per channel-1 record: the screen the key was typed at (converter.c:274-336).
- The terminal is fixed at 24x80 (wt/lean/include/nletypes.h:19-20, not #ifndef-guarded).
- Binding observation buffers and writing the ttyrec do not move the game. The harness already showed this for every buffer
  (STOCKDIFF.md "Results"). It is re-checked here with ttyrec on, below.

### Tools (`gt/`)
- `gt_replay.c` + `gt_dump.c`, built by `build.sh`.
  - gt_replay.c is fork_replay.c (stock-diff) without probes or checkpoints. It adds `TTYREC_OUT` (passed to nle_start,
    gt_replay.c:139) and `GT_OUT`.
  - gt_dump.c is a copy of stock-diff state_dump.c with two changes. `sd_mask` limits text output to chosen sections
    (gt_dump.c:52, 62, 115). `gt_tables` prints the per-game tables once (gt_dump.c:500): object names with this game's
    shuffled descriptions, artifact, monster and dungeon names.
  - Every key is hashed per section (gt_replay.c:165). Only the sections that changed are printed. A `C` line names them
    first (gt_replay.c:172), so a section that became empty still registers.
  - The default sections are u, attr, prop, skill, spell, inv, oc and disco (`GT_SECTIONS`).
  - The visible side is printed when it changes: inventory strings, letters, classes and glyphs (`V i`, gt_replay.c:199),
    blstats (`V bl`), the message (`V msg`) and the cursor.
  - A `REACH` line goes to stderr (key count, turn, max depth, XL, dnum).
- `py/gtparse.py`: turns the delta stream into the full state after every key. `python gtparse.py GT [KEY]` prints a
  readable state: true name vs visible string per letter, knowledge flags, properties with their source bits, attributes,
  conduct and prayer timeout.
- `py/kl_options.py`: edits a key log's OPTIONS line, replacing rather than appending. 3.6.6 rejects a boolean option given
  twice in a config file (wt/lean/src/options.c:1868-1893, 4762).
- `py/ttyrec_v1.py`: v3 to classic v1 (NAO-like), plus a `.idx` file mapping each key to its frame. `--chunk SEED`
  re-splits writes at random byte offsets, including inside escape sequences.
- `py/ttycheck.py` and `py/ttycheck_v1.py` compare converter screens with the engine's tty_chars.
- `statecheck.sh`: full-state lean vs stock comparison. It uses the harness binaries read-only, with sjob.sh's commands
  minus its divergence copies.
- `optcheck.sh`: shows whether a display option leaves the game unchanged.
- `reach_one.sh`, `py/reach_summary.py`: the corpus census.
- `gen_late.sh` + `scen9.c`: section 4 (gen_late.sh is the first-pass driver; make_corpus.sh replaces it).
- Second pass (section 10):
  - gt_replay adds `menu=` to the K line (gt_replay.c:39, 180) and `GT_TTYC` (tty_colors per key, gt_replay.c:121).
  - gt_dump adds a `u hero` line: role, race, female, original alignment, uac (gt_dump.c:258).
  - `py/ttyrec_nao.py`: the NAO-style stream.
  - `py/gt2jsonl.py`: the JSONL.
  - `py/gt_load.py`: the reader.
  - `py/ttycheck_ref.py`: the screen checks. `py/ttycheck_trk.py` and `py/ttycheck_3way.py` are single-purpose versions;
    `ttyclass.sh` re-renders a game for them.
  - `py/dumplog_kit.py`: human kits.
  - `py/select_corpus.py`: the game list.
  - `corpus_one.sh` and `make_corpus.sh`: the builders.
  - Summaries: `py/corpus_checks.py`, `py/corpus_summary.py`, `py/jsonl_selfcheck.py`, `py/kit_fidelity.py`.
- `hack/`: the harness data directory (nethack-perf-20260917/dat) plus `symbols`. NLE data directories lack `symbols`, so
  `symset:` options fail with a config error.

### What one record means
In the GT file, `K i key moves=.. misc=yn,getline,more cur=r,c` is the state after key i (i = -1: after nle_start). In the
v3 converter output, frame j is the screen key j was typed at, which is state K j-1. The `.idx` from ttyrec_v1.py gives
the v1 frame for each key.

The state is taken at every input wait. That includes yn, getline, --More-- and menus inside one command. At those
mid-command waits two things are expected:
- The status line lags the truth. XL and HP update when botl is flushed.
- A stack is split while one of its objects is in use. For example, a quaffed potion of polymorph waits on "Become what
  kind of monster?" while two objects share one letter.

`py/selfcheck.py` over 264,157 keys found 304 XL lags and 100 split-stack quantity differences, all at mid-command waits.
At command prompts (misc 0,0,0) there were none. The visible letter set matched the true inventory letters at every key.
Clean labels are the command-prompt states. Mid-command states are still exact truth.

### Verification (all run 2026-11-05)
| check | games | result |
|---|---|---|
| gt_replay with ttyrec + GT + tty bound vs fresh stock_replay (core and display RNG, messages, every key) | champ g000001 + 64 scen9 | identical |
| full state, all 24 sections, every key (statecheck.sh: fork_replay_st_hot vs stock_replay_st + sd_stock.so) | 64 scen9 (data/late1) + champ g000620 | 65/65 IDENTICAL + STATE_IDENTICAL |
| NLD converter v3 frame j == engine tty_chars after key j-1 | champ g000001 (1776 keys), scen9 s91_0003, s95_0006 (4000 each) | 0 mismatches |
| converter v1 (NAO mode, no wrap) at each key's input wait, plain and `--chunk` | same 3 games (up to 21,641 v1 frames) | 0 mismatches (these 3 games never hit libtmt's immediate wrap; over the whole corpus v1 mode differs from the engine where it does: section 10) |
| display options re-render the same game (optcheck.sh, champ g000001) | `time`, `!time,!showexp,!showscore`, `!color`, `hilite_pet,lit_corridor`, `menucolors`, `msg_window:full`, `showrace`, `standout`, `symset:DECgraphics`, `symset:IBMgraphics` | RNG and messages identical |
| | `!mention_walls` | RNG identical, 212 message lines differ (expected) |

### Cost
- Replay only: 25,122 keys in 0.37 s (68K keys/s per core). That is champ g000075, 79,226 turns.
- With ttyrec and GT text: 5.4 s for the same game (4.6K keys/s). Output: 20.7 MB raw GT (0.62 MB bz2) and a 0.54 MB
  ttyrec.bz2.
- The text formatting dominates. The spell section changes every turn because retention ticks down, and skills change on
  every hit.
- The 64-game scen9 corpus (256K keys) takes 4.2 s wall on 24 processes: generation, ground truth and the stock check
  together.

## 3. Which corpora reach mid/late game

Census of every stock-diff corpus with gt_replay (`data/reach/*.txt`, `py/reach_summary.py`; max over the game):

| corpus | games | keys | turn p50/p90/max | depth p50/p90/max | XL p50/p90/max | depth>=10 | XL>=10 | T>=20K | left Dungeons of Doom |
|---|---|---|---|---|---|---|---|---|---|
| keys_champ (champion agent) | 1066 | 6.04M | 14204/37139/81348 | 2/7/27 | 7/9/11 | 55 | 89 | 381 | 181 |
| keys_trainer (head12 run) | 114827 | 70.2M | 145/1193/9634 | 1/1/28 | 1/1/5 | 421 | 0 | 0 | 42 |
| keys_both (masked agent) | 733 | 2.83M | 1734/5148/8081 | 1/3/27 | 2/4/6 | 54 | 0 | 0 | 5 |
| keys_scen, keys_cov, keys_cov7 (wizard) | 984 | 2.6M | p50 118-436 | max 2-6 | <=7 | 0 | 0 | 0 | 0 |
| keys_cov2..cov6 (wizard, level teleports) | 1974 | 5.9M | p50 351-512 | 19-30 / 29-49 / 50-53 | 1-2 / 3-4 / 5-7 | 1612 | 0 | 0 | 1063 |
| keys_fz2wiz / keys_fz2plain (fuzz) | 2880 / 2875 | 1.35M / 3.81M | 80 / 227 | 5 / 1 | 1 | 1251 / 0 | 0 | 0 | 501 / 0 |
| data/late1 (scen9, new) | 64 | 0.26M | 561/742/1045 | 30/43/50 | 12/15/16 | 62 | 51 | 0 | 51 |

Plain reading:
- Natural mid game exists only in keys_champ. The champion survives long (381 games past 20K turns, up to 81K) but stays
  shallow. The median max depth is 2, only 55 games reach DL 10 or deeper, and XL tops out at 11. Its inventories are
  real-play inventories, so it is the source for "early to mid game, natural item flow", not for late game.
- The trainer corpus is young: median 145 turns, XL 1.
- The wizard corpora reach deep levels (Gehennom, special levels) at XL 1-7 within a few hundred turns. They are good for
  display coverage, not for late-game player state.
- 129 trainer replays failed in the parallel census, interleaved across three concurrent batches. All 129 replay fine on a
  rerun, so it looks environmental. The census counts the reruns.

More natural games: keylog_shim.so (stock-diff src/keylog_shim.c, LD_PRELOAD with NH_KEYLOG_DIR) records any lean-engine
eval. Stronger checkpoints than keys_champ's (which one made keys_champ is not recorded in its logs) may go deeper.
That is not measured here, and it is an eval run, so ask before running it.

## 4. New generator: scen9 (prototype, built)

`gt/scen9.c` (479 lines). It is derived from stock-diff src/scen3.c and uses the same key-log format, seeding and engine
calls. `gt/gen_late.sh OUT "BASES" GAMES KEYS` runs it with one process per game. For each game it writes the key log,
`.plan`, ttyrec.bz2 and gt.bz2, plus the stock check.

Setup: wizard mode, once per game.
- `#levelchange` to XL 8-15.
- 8-17 wishes from a late-game list (scen9.c:29): dragon scale mails, speed/levitation/jumping boots, cloaks of magic
  resistance/protection, gauntlets of power, shields of reflection, 15 rings, 8 amulets, 8 artifacts, 14 wands including
  wishing, bag of holding, unicorn horn, magic marker, lamps, food, and bare class wishes ("potion", "ring", "wand"...)
  that arrive unidentified.
- Each wish is typed the way a human types it: random BUC, enchantment, erosion, erosion-proofing and grease
  (scen9.c `mod`).
- Then everything wearable is worn, put on and wielded (A_PUTON, scen9.c:417), and the hero level-teleports to DL 5-49.

Events (scen9.c:142 `new_plan`), each ordinary play after any wizard-mode placement:
- eating corpses (25 kinds, incl. intrinsic and level-changing ones);
- quaffing (22) and reading (23) potions and scrolls, known or unknown;
- engrave-testing unknown wands;
- zapping kit wands at placed monsters;
- nymph and leprechaun theft;
- dipping into holy and unholy water;
- altar drops (BUC flash) and picking the items back up;
- polymorph by potion, with polymorph control prompts;
- swapping rings and amulets; taking armor off and putting it back on;
- elemental attackers (item destruction) and eroders (rust, corrosion, disenchantment);
- scrolls of charging; more level teleports;
- prayer; thrones and fountains;
- reading spellbooks then casting; fighting and #enhance.

Prompts are answered from the prompt text. winrl's misc flags say yn, getline or --More-- (wt/lean/win/rl/winrl.cc:586-588):
- getobj takes the planned item letter;
- "For what do you wish?", "Become what kind of monster?", engrave text, and the XL and level numbers are answered from
  the plan;
- risky yes/no questions are answered no ("Still climb?", "here; eat it?", "Dip it into").

Menus have no flag, so the driver reads tty_chars: `(end)` or `(n of m)`, then the first `x - ` row or a wanted row
(scen9.c:180-205). A prompt that repeats more than 8 times gets ESC.

Realism rules and markers:
- Wizard-mode commands are used for setup only: ^W, ^G, ^V and #levelchange (wt/lean/src/cmd.c:3575, 3693, 3699, 3711).
- Never ^I, ^X (wizard enlightenment shows more than a player sees), ^F or #wizintrinsic.
- `.plan` has `key plan wiz` per key. wiz=1 marks wizard commands, their prompt answers, and the "Die? n" answers. A
  wizard-mode death asks "Die?". Answering n restores the hero, a state jump no human game has. Exclude or down-weight
  these frames when scoring.
- Wishes also count in the wish conduct.
- The 'v' version-banner filter applies only to command keys. The first version applied it to typed text and garbled
  "#levelchange" (fixed).

First corpus `data/late1`: 8 bases x 8 games x 4000 keys, rc `gt/rc_scen9`. That rc is human-like: autopickup `$` only,
no mention_walls, showexp, time, playmode:debug.
- All 64 games are identical to stock: RNG, messages and all 24 state sections at every key.
- Final-state summary (`gt/py/late_summary.py`, `data/late1_summary.txt`): median final XL 10, depth 25, 27 items, 12.5
  items of unidentified type, 19 with unknown BUC, 13 distinct properties held during the game.
- 53 of the 67 properties occur somewhere: poison/fire/cold/sleep/shock/drain/stone res, telepathy, see invisible,
  reflection, magic resistance, polymorph control, levitation, flying, lifesaved, stoned...
- Event counts in one game, s90_0000: 11 quaff, 11 eat, 8 read, 6 each spellbook/polymorph/furniture/elemental/charge/altar,
  5 levelport/erosion/engrave, 3 zap/theft/dip/armor_cycle.
- Typical lines: "x - a crystal plate mail.", "Your crystal plate mail violently glows silver for a while, then
  evaporates.", "Your marble wand glows blue for a moment." (charging), "There is a black flash..." and the visible-vs-true
  pairs in gtparse output.

Not built yet, in order of value:
1. Dumplog-seeded kits. The 391 local dumplogs list the final inventory fully identified, including container contents,
   artifacts, BUC, enchantment, erosion and charges, plus base attributes and limits, final status, and Final Attributes
   (intrinsics and extrinsics combined). See any `dumplogs/*.nh36x.txt`, e.g. ValkGDQ-1610576734.nh366.txt lines 81-239.
   - Turning each dumplog into wishes, #levelchange and a levelport gives human-shaped late-game inventories with exact
     ground truth.
   - It is also a prototype of the profile -> start-state path the user wants later. For training one would write that
     state through checkpoints rather than typing wishes, which costs about 25 keys per item and breaks wish conduct.
2. Special levels through the wizard ^V menu ('?' at the level prompt, wt/lean/src/teleport.c:833-840): Minetown shops
   and temple, Sokoban, Quest,
   Medusa, Castle, Vlad's.
   - Shops and price identification are not covered now. A shop only appears where a numeric level teleport happens to
     land.
3. Containers (#loot, apply bag menus), cursed bag of holding losses, shop selling offers.
4. Multi-session games: NAO games can span several ttyrecs through save/restore, with the "welcome back" redraw. NLE mode
   has no save/restore path tried here.
5. Re-rendered option variants of every game (section 5). They are free because the state is identical.

### Changes for the corpus (2026-11-05, second pass)
The first corpus (data/late1) had two problems, found while building the JSONL:
- Unlimited wizard-mode revivals. "Die?" was always answered n, and the heroes died 38-744 times per 4000-key game
  (median 145, min 38; `mort=` in data/late1/gt). After dozens of revivals and level drains the states are nothing a
  human game reaches. The bot also hit random directions with F and attacked thin air.
- Wizard-only questions answered y by the generic `[yn` rule: "Force the gods to be pleased?" (pray.c:1857) and
  "Advance skills without practice?" (weapon.c:1167) gave successes normal play does not.

scen9.c now:
- Answers the first SCEN_REVIVE deaths (default 2) with n (wiz=1 in the plan) and the next with y: the game ends, as
  a human game does. `hero.deaths` in the JSONL counts the revivals.
- Has a survival layer at the command prompt, ahead of the plan: pray at HP < 1/3 if not in Gehennom and the last
  prayer is 1000+ turns old (first one from turn 300; the plan's own pray event waits for the same condition); else
  engrave Elbereth in the dust (every 15 turns at most); else attack an adjacent non-pet monster, found in the glyph
  observation (monster glyphs 0..380, include/display.h:298-299; NLE's blstats x is u.ux - 1). It gives up on a target
  after 3 tries in one turn and answers "Really attack?" with n, so peacefuls are left alone. The plan's own fight
  event only waits now. Its keys are labelled survive_pray / survive_elbereth / survive_fight.
- Answers the wizard-only questions the way normal play goes: n to "Force the gods", "Advance skills without
  practice?", "Override?" (teleport.c:507), "Force the mount" and "Heal your legs?" (steed.c:178, 223). "Dry up
  fountain?" stays y: the ordinary 1-in-3 roll has already been made when it is asked (fountain.c:204).
- Levelports random heroes to DL 3 to XL+8 (was 5-49), and later level-teleport events stay within that cap.
- Leaves the amulet of strangulation out of the explicit kit list (bare "amulet" wishes can still produce one).
- SCEN_KIT=file: a human kit (py/dumplog_kit.py) replaces the random one. The dumplog's whole final inventory is wished
  in dumplog order, typed as the dumplog shows it (BUC, enchantment, erosion and proofing, poison, charges, names,
  artifacts). Container contents, T-shirt texts, "called" names and candle counts are dropped. The starting armor
  comes off first (T, answering with the prompt's first letter, 6 tries). Then the worn and wielded items go on in
  order: shirt, suit, cloak, other armor, amulet and eyewear, rings on the dumplog's hands, the alternate weapon
  (w then x), two-weapon (#twoweapon), the primary weapon and the quiver. #levelchange uses the dumplog's XL, and the
  level teleport goes to DL 10-50, capped at 2*XL+10. Role, race, gender and alignment come from the dumplog
  identity line. The final gender and alignment can differ from the start (amulet of change, helm of opposite
  alignment, conversion); an alignment the role/race cannot start with becomes random, and Valkyries are female.
- rc_scen9 no longer has !status_updates (section 10: the status lines were never drawn).

## 5. Rendering variety for free

Display-only options re-render the same game with the same ground truth. Verified so far on one game (table in section 2):
`time`/`showexp`/`showscore` (status line fields), `color`, `hilite_pet`, `lit_corridor`, `menucolors`, `msg_window`,
`showrace`, `standout`. mention_walls changes messages only.

Run `optcheck.sh` per game before relying on a variant. Options that change the game cannot vary on replay:
`number_pad` (keys mean other things), `autopickup`/`pickup_types`, `pickup_burden`, and role/race selection.

Symsets: in our build, DECgraphics comes out as raw high-bit bytes, without SO/SI or `ESC ( 0`. That is the
`putchar(ch)` branch of g_putch, wt/lean/win/tty/wintty.c:3441-3466. NAO's curses DECgraphics uses `ESC ( 0`, which the
converter's strip_gfx maps to ASCII. So symsets should stay ASCII in ground truth. Check the converter's DEC mapping
directly on the human ttyrecs instead (section 1 renders look right: walls `-|`, floor `.`).

## 6. Gap: curses, large terminals, perm_invent (path B, proposed)

Our engine cannot produce the dominant human format. The lean tree has only win/rl, win/share and win/tty. The terminal is
fixed at 24x80, and NetHack 3.6 tty has no perm_invent. Options:

- B1 (recommended): real NetHack 3.6.6 with tty and curses, run under a pty, with an in-process state hook. This is the
  NAO setup (dgamelaunch + termrec).
  - Build from /puffertank/nle-stock sources with sys/unix/hints/linux (present) and the curses port (win/curses present).
    Stub the light NLE hooks (nle_* in src/allmain.c end.c mkmaze.c mkroom.c files.c hacklib.c cmd.c mklev.c options.c
    topten.c sp_lev.c). Or use the vanilla 3.6.6 tarball.
  - Add a WINCHAIN interposer (win/chain exists in 3.6). On every nhgetch, yn_function, getlin, select_menu, get_ext_cmd
    and --More-- it does two things. It writes the state_dump sections: state_dump.c already compiles against stock headers,
    and only `disco` needs a static. Then it posts "WAIT k + prompt kind" on a fifo.
  - A Python driver owns the pty master. It sets the size with TIOCSWINSZ, and occasionally sends SIGWINCH resizes to match
    the 29-37 row drift seen. It uses TERM=xterm-256color. It reads the master until EAGAIN after each WAIT and writes
    ttyrec v1 frames. Keys come from a scenario script; scen9's plan logic moves over directly, because the prompt kind comes
    from the chain hook.
  - Options are drawn from real NAO rc files: curses, perm_invent, DECgraphics, statushilites, menucolors, windowborders,
    align_status... NAO publishes them per user under /userdata; fetch them only with the user's go-ahead.
  - The state comes from the same process, so no bit-exactness with the lean engine is needed. RNG seeding can stay
    vanilla.
  - Effort: about a day, plus scenario reuse.
- B2: port win/curses into a lean worktree (ncurses newterm onto NLE's outbuf, input from the NLE key path, winrl
  forwarding to curses_* instead of tty_*). It keeps lean speed and the misc flags. It is more invasive, and key logs still
  would not transfer, because curses menus and prompts take different keys.
- Not recommended: re-drawing lean states in a curses-like layout. It would not be real ncurses output.

Either way, frame conventions differ between the two ports: curses' message window keeps several lines, and perm_invent
lists `x) item` without articles. The tracker needs both parsers, and the ground truth needs both renderers.

## 7. Other gaps and caveats
- Versions: all ground truth is 3.6.6 text. NAO human games span 3.6.0-3.6.6, and older NLD-NAO games are 3.4.3 (for
  example `Exp:` instead of `Xp:` on the status line). Message differences need a source diff of the message catalogue
  across versions. Human dumplogs (end state) are the only check for older versions.
- Unobservable truth: NetHack keeps no record of what the player knows about intrinsics. The `prop` section is the truth,
  with source bits (FROMOUTSIDE, FROMEXPER, FROMRACE, FROMFORM, extrinsic worn masks). Score intrinsics either against the
  truth or against "announced" events; the `.plan` and `V msg` lines give both.
- Wizard mode leaves marks humans never produce: "Die?" revivals, ^G/^W prompts, wish conduct. The `.plan` wiz flag marks
  the keys.
- Human ttyrecs start with dgamelaunch and ttyrec headers ("Player: / Game: / Server:") and sometimes linker warnings
  (seen in PR-2020-10-24). The tracker must skip pre-game frames.

## 8. Findings outside the task
- Lean engine: an error in the options file at game start segfaults. The stack is config_error_done -> tty_wait_synch ->
  xwaitforspace -> NetHackRL::rl_nhgetch -> NetHackRL::fill_obs_full. Stock NLE shows the error and waits.
  - Repro: GT_RC_APPEND='OPTIONS=!time' on keys_champ g000001, a duplicate boolean.
  - Only an invalid rc reaches it, but a trainer given a bad rc would crash instead of stalling.
  - Not fixed: the engine tree is not mine to edit.
- NLE data directories (stock and ours) have no `symbols` file, so any `symset:` option is a config error ("Unable to load
  symbol set") and then hits the crash above. `gt/hack` adds the file.
- The stock-diff `div_champ10/*.stock` digests are old divergence copies, not references. They differ from a fresh
  stock_replay at key 1084 of g000001 (the getpos-era emulation). Compare against fresh stock runs.
- NLE's tty_chars and tty_colors are not the screen a terminal shows. This holds for stock NLE 0.9.0 and for the lean
  engine: they agree with every observation bound (statecheck with REPLAY_BIND_ALL, tr_g110192). There are two causes.
  - NLE's terminal is libtmt opened with wrap on (wt/lean/src/nle.c:315, /puffertank/nle-stock/src/nle.c:137). libtmt moves to the next line as soon
    as the last column is written (/puffertank/nle-stock/third_party/libtmt/tmt.c:435-439). A VT100 or xterm, and pyte,
    keep the cursor there until the next character. NetHack's cursor tracking expects the latter. Example: the welcome
    `--More--` ends at column 79, then `\r ESC[A ESC[K ESC[B ESC[K` clears the two message rows. libtmt clears rows 1-2
    instead, so the room's top wall is erased. In tr_g110192 it stays erased for 965 of 967 keys.
  - NLE feeds the game's bytes to libtmt and to its ttyrec without the pty's ONLCR. NetHack's message window writes a
    bare `\n` and assumes column 0 after it (win/tty/topl.c:347-368). In NLE, a wrapped message continues at the old
    column and `--More--` lands at column 72 of the next row instead of column 0.
  - Effect over this corpus: 7.5% of input waits (586 of 911 games) show a different screen in tty_chars than on a real
    terminal. On NLE's own bytes, all 24,853 decoder-vs-engine differences are the wrap rule alone.
  - Anything trained or evaluated on NLE tty_chars sees these artifacts. So does the NLD-AA data, which NLE produced:
    the converter's v3 mode also opens libtmt with wrap on (third_party/converter/converter.c:205-212).
  - Not fixed: the engine tree is not mine. The fix would be either wrap off plus a spare column, as the converter's v1
    mode does, or a pending-wrap flag in libtmt, plus ONLCR in nle_fflush.
- The NLD converter never emits the last record of a bz2 ttyrec. BZ2_bzRead returns BZ_STREAM_END on the read that
  reaches the end of the stream, and ttyread then drops the body it just read (converter.c:170-173). Every file in
  NLD-NAO and NLD-AA loses its final frame. Seen on every corpus stream: frames = records - 1.
- Every agent key corpus (keys_champ, keys_trainer, keys_both) ran with NLE's `!status_updates`, so its tty screens have
  no status lines (wt/lean/src/botl.c:283). Turning `status_updates` back on leaves RNG and messages identical. The
  corpus replays with status lines on and mention_walls off (section 10).
- `tracker.ttyrec.infer_size`: on streams with neither the alternate screen nor ONLCR (NLE's raw bytes), post-game
  topten lines run on without returning to column 0 and push the inferred width to 84-400 columns. With ONLCR all 911
  corpus streams infer 24x80. Human NAO games use the alternate screen and pass through a pty, so they should not be
  affected.
- First-pass scen9 artifacts are fixed in the second pass (section 4): unlimited wizard revivals (median 145 per game in
  data/late1), and the wizard-only "Force the gods to be pleased?" and "Advance skills without practice?" answered y.
- The stock-diff harness's stock-side glyph emulation differs from the lean engine's glyph observation in 2 kit games
  (obs.gl, obs.ig only; game state identical). It may be a gap in the appearance-canon mapping; not investigated.

## 9. How to run
```
cd /puffertank/experiments/nh-tracker-20261105
gt/build.sh                                   # gt_dump.o, gt_replay, scen9 against plain/trk_lean
gt/make_corpus.sh                             # the whole corpus (section 10), about 25 min on 24 cores
gt/corpus_one.sh /dev/shm/nhtrk_one late s203_0000 $PWD/data/late_kit/keys/s203_0000.keys $PWD/data/late_kit/keys/s203_0000.plan
/puffertank/venv/bin/python -I gt/py/gt_load.py data/corpus/late s203_0000 1500    # a frame and its state
/puffertank/venv/bin/python -I gt/py/gtparse.py data/corpus/late/s203_0000.gt.bz2 1500   # readable true vs visible
# one game by hand
W=/dev/shm/nhtrk_x; mkdir -p $W
TTYREC_OUT=out.ttyrec.bz2 GT_OUT=out.gt GT_TTY=out.tty gt/gt_replay KEYLOG /puffertank/experiments/nh-tracker-20261105/gt/hack $W
/puffertank/venv/bin/python -I gt/py/ttyrec_nao.py out.ttyrec.bz2 out.nao.ttyrec.bz2 [--raw] [--chunk] [--anim 0.3]
/puffertank/venv/bin/python -I gt/py/gt2jsonl.py out.gt out.state.jsonl.gz --keys KEYLOG --idx out.nao.ttyrec.bz2.idx
NETHACKDIR=$PWD/gt/hack SCEN_KIT=data/kits/s203_0000.kit gt/scen9 OUTDIR 203 1 6000 data/kits/s203_0000.rc 0
gt/statecheck.sh KEYLOG...                    # lean vs stock, full state
```
HACKSRC must be an absolute path. A relative one makes the game end at once (turn 0).

## 10. The corpus (data/corpus, built 2026-11-05)

### Layout
One directory per tier (`early/`, `mid/`, `late/`), six files per game NAME:

| file | what |
|---|---|
| NAME.keys (+ NAME.plan for late games) | the key log (stock-diff format). `.plan` = `key plan wiz` per key (section 4) |
| NAME.ttyrec.bz2 | NLE ttyrec v3 the engine wrote (channel 0 screen, 1 key, 2 score) |
| NAME.nao.ttyrec.bz2 + .idx | NAO-style ttyrec v1: what the tracker reads (below). `.idx`: v1 records written before each key, then `nrec=N` |
| NAME.state.jsonl.gz | exact player state, one record per key whose state, status, inventory text, message or wait kind changed |
| NAME.gt.bz2 | gt_replay's delta text (py/gtparse.py prints it readably) |
| NAME.res | the per-game check line (stock check, screen checks, reach, timings) |

Builders: `gt/make_corpus.sh` (everything from scratch), `gt/corpus_one.sh OUT TIER NAME KEYLOG [PLAN]` (one game).

### The NAO-style stream (py/ttyrec_nao.py)
- v1 records (12-byte headers), screen bytes only, as termrec writes them on a server. No keys.
- ONLCR is applied: every LF becomes CR LF. A pty does this to the game's output, because NetHack never clears
  OPOST/ONLCR (sys/share/unixtty.c setftty, /puffertank/nle-stock) and its message window writes a bare `\n` and then
  assumes column 0 (win/tty/topl.c:347-368). NLE writes the game's bytes to its ttyrec and its own terminal without
  that step. Local human tty recordings agree: in PR and the 9 tty samples (data/samples) every LF but one per file is CR LF; the curses games use bare LF.
- Timing: a think gap before each key (lognormal, median 0.3 s, 0.03-60 s); records of one output burst 0.05-0.5 ms
  apart. So the tracker's settled-frame rule (gap >= 5 ms) yields exactly one frame per input wait, plus the end.
- `--chunk` (random cuts inside writes, also inside escape sequences) and `--anim P` (6-60 ms pauses inside bursts, as
  delay_output and network stalls make) give harder variants; the corpus keeps the plain one and checks a variant.
- Terminal: 24x80, tty interface (the engine's only one). See section 6 for curses.

### JSONL schema (py/gt2jsonl.py, schema 1)
Line 1, `type: game`: name, tier, source (the key log), engine, term [24, 80], options (the rc text), nkeys,
`objects` (all 453 object types: otyp, class, true name, this game's shuffled description), `artifacts`
(id -> name), `monsters` (names by PM index), `dungeons` (dnum, name, depth_start).

Then `type: state` records. The state at key K is the last record with k <= K; every record is complete.
- `k` (the state after key k; -1 = after the game started), `key` (key code), `turn` (moves), `wait`
  (cmd | yn | getline | more | menu: what the game is waiting for; only `cmd` states are settled, section 2).
- `rec`: the v1 record after which this state is on screen (the next key is typed there); `frame`: the ordinal of
  that settled frame in NAME.nao.ttyrec.bz2 under `tracker.ttyrec.decode` defaults (checked: fr.rec[frame] == rec for
  all 122,883 states of 40 random games).
- late games: `plan` (the scenario event the key belongs to, e.g. eat_corpse, survive_fight) and `wiz` (1: a wizard-mode
  command or one of its answers; exclude these keys when scoring).
- `hero`: role, race, gender, align (+ align_orig, align_record), xl, xl_max, exp, hp, hpmax, pw, pwmax, ac, dnum,
  dlevel, branch, x, y, nutrition, hunger, luck (= luck_base + luck_bonus), god_anger, gifts, divine_protection,
  prayer_timeout, form (polymorph: monster, hp, hpmax, timeout) or null, base_monster, lycanthropy, spell_protection,
  swallowed, stuck_to, steed, trapped, trap_type, in_water, deaths (u.umortality, wizard revivals included), twoweap,
  multi, have (amulet, bell, book, menorah, questart).
- `conduct` (the 11 3.6 counters), `events`, `achieve`.
- `attr`: Str Int Wis Dex Con Cha, each cur/base/bonus/max/temp/time. Strength is NetHack's code: 3-18, 19-118 =
  18/01-18/100, 119-125 = 19-25.
- `props`: every property with any bit set: active, intrinsic sources (exper, race, outside, form), timeout, extrinsic
  (worn slots, carried_artifact, invoked_artifact), blocked, controllable.
- `skills` (not restricted: level, max, practice), `spells` (name, otyp, level, retention in turns).
- `inv`: per item let, o_id, otyp, name (true type), class, desc (appearance), type_known, called, quan, spe, buc,
  known, dknown, bknown, rknown, cknown, lknown, erosion [rust/burn, corrode/rot], erodeproof, greased, worn (slots),
  artifact, corpse (monster of corpses, tins, eggs, statues, figurines), recharged, lit, named, wt, age, eaten, unpaid,
  trapped, `text` (the inventory line the game shows: NLE inv_strs, cut at 80 characters), glyph, and `contents`
  (nested, same fields without let/text).
- `known`: every object type with an appearance that the player identified or named: otyp, name, desc, class,
  identified, prediscovered, called.
- `vis`: bl (NLE's 27 blstats by name, + decoded conditions), msg (the message line at this key), cursor.

Reading it: `gt/py/gt_load.py` (Game(dir, name): states, frames() through the tracker decoder, state_at_frame(j),
state_at_key(k)).
- One view per game turn: `Game.per_turn()` (the first `cmd` state at each turn value).

### What is in it (data/corpus_summary.txt, .tsv per game; quantiles p50/p90/max over games)
| family | games | keys | state records | turn | max depth | max XL | max inventory | artifacts | properties held |
|---|---|---|---|---|---|---|---|---|---|
| early/trainer (keys_trainer) | 60 | 75,102 | 71,890 | 273/2361/3933 | 1/1/21 | 1/1/2 | 8/13/15 | 0 | 3/5/7 |
| early/masked (keys_both) | 40 | 151,876 | 143,277 | 1912/4924/7336 | 1/2/23 | 2/4/6 | 13/18/29 | 0 | 3/6/9 |
| mid/champ (keys_champ: 35 longest, 35 deepest, 30 random) | 100 | 1,054,762 | 707,103 | 26178/65848/81348 | 4/17/27 | 9/11/11 | 53/53/54 | 0 | 9/14/21 |
| late/scen9 (random late kits) | 320 | 402,377 | 389,632 | 171/487/1612 | 14/19/23 | 12/15/16 | 25/32/45 | 1/2/5 | 8/13/23 |
| late/kit (the 391 NAO dumplogs) | 391 | 1,403,706 | 1,357,929 | 502/1031/2059 | 29/41/49 | 17/29/30 | 52/53/54 | 2/3/8 | 15/20/26 |
| all | 911 | 3,087,823 | 2,669,831 | | | | | | |

- Wait kinds over all records:
  - cmd 1,109,914;
  - getline 1,135,464 (mostly wish texts typed one character per key);
  - more 219,250;
  - yn 195,749;
  - menu 9,454.
- Wizard-mode keys (wiz=1):
  - 1,134,880 of the 3.09M keys, all in late games: 886,629 of the 1,403,706 kit keys and 248,956 of the 402,377 scen9
    keys.
  - Most are wishes typed one character per key and the kit setup.
  - The kit games still have 502,459 non-wizard keys after setup. Early and mid games have no wizard keys.
- All 13 roles and all 5 races appear. The 391 kits follow the dumplogs' role mix (96 Wizards, 59 Valkyries...).
- 64 of the 67 properties are active somewhere. They come from:
  - experience level, race and outside (corpses, potions, prayer, thrones, wishes);
  - polymorph form;
  - worn items and carried artifacts;
  - timeouts.
  The three never seen are invulnerable, glib and warn_undead. Every object class except venom, chain and illobj is held
  somewhere.
- Kit fidelity (py/kit_fidelity.py, data/kit_fidelity.txt):
  - 96.4% of the kit lines are in the inventory when setup ends. A kit of 48-52 lines loses about 12 items because the
    starting inventory takes letters.
  - 98.6% of the dumplogs' worn and wielded items are on: 4,004 of 4,059.
  - Setup takes 1,200 keys at p50. After it the games run 2,003 keys at p50 (4,605 at p90).
- The random scen9 heroes are weak and die early: 625 keys after setup at p50, final turn 171 at p50. See the open
  issues.

### Checks (data/corpus_checks.txt, data/statecheck_all.txt, data/jsonl_selfcheck.txt)
| check | scope | result |
|---|---|---|
| lean vs fresh stock NLE 3.6.6: core and display RNG, message, every key | 911 games, 3.09M keys | 911/911 identical |
| full state: all 24 snapshot sections + bound obs vectors, every key (statecheck.sh) | 911 games | 909 identical. In s420_0000 and s576_0000 only obs.gl (from key 1662) and obs.ig (from key 2695) differ, every game section identical: the harness's stock-side glyph emulation (state_dump.c sd_obs_emulate), not the game. Not chased further. |
| decoder(NAO) == pyte(NAO), at every input wait | 3,087,821 waits | 100% |
| decoder(NAO) == NLD converter v1 | same | 100% of the 3,087,810 the converter emits (it drops each file's last record: section 8) |
| decoder(RAW, NLE's bytes) == engine tty_chars | same | 99.195% (3,062,968). All 24,853 others: pyte with libtmt's immediate wrap fed RAW gives exactly the engine's screen |
| colours, where the characters agree | 3,062,968 | 100% (NLE colour codes vs `Frames.colors()`) |
| --chunk --anim 0.3 variant == plain, every wait | 3,087,821 | 100%, 0 waits without a settled frame |
| terminal size inferred by `infer_size` on the NAO streams | 911 | 24x80 in all |
| JSONL at command prompts: visible letters == true letters, visible quantity == true quantity, status HP/XL/AC/gold/dlevel == true | 1,109,914 cmd states | 0 differences. At mid-command waits the expected lags: 16,814 status fields, 644 quantities, 1 letter set |
| JSONL rec/frame vs the decoder's settled frames | 40 random games, 122,883 states | 0 differences |

Per game, the build costs (24 processes at nice 10, per key, summed over the corpus):
- replay with ttyrec, GT text and tty dumps: 0.28 ms;
- stock check: 0.13 ms;
- JSONL and bz2: 0.63 ms;
- the screen checks: 2.1 ms (pyte twice).
The whole corpus took about 25 minutes of wall time. It is 2.2 GB: JSONL 1.9 GB gz, ttyrecs 134 + 62 MB, GT text 80 MB.
The JSONL repeats the full inventory in every record. A 25K-key champion game is 473 MB raw (39 MB gz). Read it
streaming.

### Scoring notes
- Score the tracker at `wait == cmd` states. At yn/getline/more/menu waits the state is exact, but the status line lags
  and stacks in use are split (section 2).
- Exclude keys with wiz == 1. `hero.deaths` > 0 marks the states after a wizard revival or a life saving.
- The agents' key logs were replayed with human display options. kl_options.py turns the status lines on and
  mention_walls off. Neither changes the game: RNG was equal on 7 games checked before, and the stock check ran on all
  200 edited logs. data/keys_human/map.txt gives each edited log's original.
- All text is 3.6.6 tty at 24x80 with the options in the header; DECgraphics, curses and other versions are not
  covered (sections 6, 7).
