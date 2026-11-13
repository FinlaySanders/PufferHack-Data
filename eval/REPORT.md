# Tracker evaluation report (2026-11-06)

Written by the main loop from the evaluation agent's result (the agent could not write this file).
Tables: results/tables.md; raw results: results/*.json; scripts: score_turns.py, human_eval.py, tables.py.

## Headline numbers

Engine ground truth, 911 games, 571,912 command-prompt rows (no `i`):
- status: 100% on every field except score 24.4%, depth 99.98%, turn 99.99%, conds 99.98%
- letters: recall 98.8%, precision 98.4%
- text exact 70.0%, same name 83.1%, placeholders 12.0%
- quantity 79.8%, BUC (where known) 73.3%, enchantment 71.5%, charges 18.2%, worn 82.2%
- intrinsics: knowable 99.8% recall, silent 40.7% (1.4% of intrinsics)
- extrinsics: type shown 82.4%, unidentified 5.9%
- precision: intrinsic claims 99.3%, all property claims 98.41% (timed claims 46.2%, proof/enlightenment 82.9%)

corpus_inv, 42 games with `i` about every 100 turns (62,026 rows):
- letters 99.5% / 99.0%, text 91.8%, quantity 95.8%, BUC 99.7%, enchantment 99.6%, charges 98.8%, worn 99.3%
- extrinsics, type shown: 100%; all property claims 99.94% precise
- listing check calibration: listing letters equal truth letters at 100% of 5,878 listings; prediction vs listing and vs truth both 99.85% letter recall and 98.89% text exact

Lag (no `i`), share caught in the same row: letter appears 97.2%, letter removed 59.5%, worn 77.6%; identifications never learned 42.3%.

Human games, end state vs dumplog:
- 5 complete curses games: letters 219/219 (1 extra), 0 wrong types, quantity 218/219, BUC 112/112, enchantment 41/41, worn 217/219, status 86/86, properties 79/80 (1 extra), wishes equal in 4 of 5
- 5 complete tty games: letters 140/140, quantity 138/140, BUC 68/68, enchantment 24/24, worn 139/140, status 89/89, properties 9/9

Human listing prediction:
- tty: letters 89-100% recall, 96-100% precision; text 83-97%
- curses: 95-100% recall, 93-100% precision; text 96-99%
- subset lists read as the full inventory: 41 windows, 1,361 letters dropped
- page 2+ of titled menus read as inventory: 13

Runtime:
- engine games: 58 + 26 us/frame (24 processes in parallel); median 0.14 s, max 2.84 s per game
- human, one core: tty 0.04-0.12 ms per turn, curses 0.15-0.39 ms per turn
- all NAO xlog games (4.43B turns): about 90-250 core-hours

## Full evaluation text

I ran the evaluation but could not write eval/REPORT.md: the harness refuses report-file writes from a subagent ("Subagents should return findings as text"). The full report follows here, ready to be saved as that file. The tables come from eval/results/tables.md and eval/results/human_tables.md, which the scripts write. The tracker was not changed.

# State tracker evaluation (2026-11-06)

What this checks: the tracker (`tracker/state.py`) reads a ttyrec and nothing else, and writes one row per shown turn with the stats, the inventory and the properties.
- Every row is compared with the truth, field by field, on the 911 engine games in gt/data/corpus, where the true state is known at every key. 42 of them are also rebuilt with `i` views (`data/corpus_inv`).
- The end state of 14 human NAO games is compared with their dumplogs.
- Human games also get a per-turn check of their own: each time the player opened the full inventory, the tracker's inventory just before is compared with what the window showed.

Code:
- `eval/score_turns.py`: per-row scoring against the engine truth.
- `eval/human_eval.py`: end state vs dumplog, plus listing prediction; `--gt` runs the listing check on engine games.
- `eval/tables.py`: the tables.

Outputs: `eval/results/{corpus,corpus_inv,human,listing_gt}.json` with counts per (family, depth band, turn band), examples and per-game runtime; `eval/results/tables.md`; `eval/results/human_tables.md`; `eval/results/human_rows/` (the 18 human timelines).

References `state.py:N` and `status.py:N` are in tracker/; `file.c:N` is /puffertank/nle-stock/src (3.6.6).

## 1. Results in short

- **Status line: exact.** At command prompts every field is 100% right.
  - Score is the exception: 24% on 24x80 terminals (section 5, item 6). Human players rarely show it.
  - The rest of the shortfall is cases where the screen itself lacks the true value: Fort Ludios has no Dlvl number, conditions are cut at column 80, and `T:` is not redrawn while running.
- **Inventory depends on how often the player looks.**
  - **curses** (most 3.6.2+ NAO games; the inventory panel is always on screen): in 5 complete games the end state matches the dumplog almost exactly.
  - **tty, opening `i` now and then:** at each full listing, the inventory just before it is 92-100% right by letter and 83-97% exact in text. On engine games this check gives the same scores as scoring against the truth.
  - **tty with no `i` at all** (the engine agents, which also press ESC at `--More--`): letters 98.8% recall and 98.4% precision, but item text only 70% exact.
- **Properties.**
  - Intrinsics a player could know about: 99.8% recall. These come from the level tables, the starting kit, a gain message on screen, or the polymorph form.
  - Intrinsics gained silently: 41% recall. They are 1.4% of true intrinsics.
  - Extrinsics from items whose type shows: 82% recall without `i`, 100% with `i`.
  - Extrinsics from unidentified items: 6%. These cannot be read from the screen; the dumplog `id` annotation restores them afterwards when the item is still held at the end.
  - Precision of all property claims: 98.4%. The weak spots are timed claims (46%) and proof/enlightenment claims (83%).
- **Human games show two bugs the engine corpus never triggers** (section 5, items 1 and 2):
  - subset item lists get read as the whole inventory, dropping every other letter;
  - page 2 of a "Pick up what?" menu is read as inventory, adding floor items.
- **Speed:** 0.04-0.12 ms per game turn for tty and 0.15-0.39 ms for curses, on one core. All 6.0M NAO xlog games (4.43B turns) would take about 90-250 core-hours.

## 2. Method

### Engine ground truth
- **Data:** 911 games, all tty 24x80 NetHack 3.6.6.
  - early: 60 trainer and 40 masked-agent games;
  - mid: 100 champion games, up to 81K turns;
  - late: 320 random wizard-mode kits and 391 kits wished from the NAO dumplogs.
  - The tracker reads NAME.nao.ttyrec.bz2 only. `wizard=True` is passed for late games, so that wizard-mode teleport prompts are not taken as proof of teleport control.
- **Rows scored:**
  - Each timeline row is compared with the true state on the same settled frame (the last truth record with frame <= row.f).
  - Left out: rows on wizard keys (7,592), rows before the game, and rows after the end-of-game disclosure (819).
  - The 191,514 rows (25%) on mid-command waits (`yn`, `--More--`, getline, menu) are reported separately. There the game has often changed the state before printing the message.
  - The headline numbers use the 571,912 rows at command prompts.
- **corpus_inv:** `i` + ESC is inserted about every 100 turns. The ESC closes the menu after page 1, so page 2 of a big inventory is never resynced. This understates a human tty player, who pages through.
- **Fields:**
  - status is compared with NLE blstats (the status the game draws);
  - inventory: letters, exact `i` text, same name (ignoring count, BUC, enchantment and suffixes), quantity;
  - BUC is scored only where shown or `bknown` is set; enchantment, charges and erosion only where shown;
  - worn slots.
- **Property classes:**
  - level table, or held from turn 1;
  - an outside gain counts as "announced" when a catalogue gain or proof message for that property was on screen between the command prompts around the gain, and "silent" otherwise;
  - polymorph form;
  - extrinsic "known" (the conferring item shows its type or is a named artifact) or "hidden";
  - timed: status line, announced or silent.
  - "Announced" uses the tracker's own catalogue, so its 100% only shows the tracker acts on every gain message it sees. The real limits are the silent and hidden classes.
- **Lag** is counted in turns, from the first row where the truth changes to the first row where the tracker shows the new value. A change is "superseded" if the truth changes again first, and "never" if the game ends first.

### Human games
- **Games:** the 9 local NAO ttyrecs (8 curses, 1 tty; 5 complete, 4 first sessions of longer games) and the 9 tty samples (3.4.3-3.6.6, 5 with a dumplog).
- **End state:** compared with tracker/reconcile.py. The end-of-game identification listing is not used for the state (`state.py:664`).
- **Listing prediction:** a hook on `Tracker._listing` snapshots the inventory before a full listing and compares it once all pages are seen. Each window the tracker took as a full listing is labelled:
  - a candidate subset: the `?` list of a prompt shown in the 3 frames before, with letters inside the prompt's bracket and fewer than the inventory;
  - a class listing from `I`;
  - a real `i` listing.
- **Calibration on corpus_inv** (5,878 complete listings): the listing's letter set equals the true one at 100% of listings, and the prediction scores the same against the listing as against the truth. Letters 99.85% recall and text 98.89% exact either way. So the listing check is a fair per-turn measure on human data.

## 3. Engine ground truth (command-prompt rows; % of row x letter or row x property)

| metric | corpus (no `i`) | corpus_inv | early trainer | early masked | mid champion | late random | late human kit |
|---|---|---|---|---|---|---|---|
| rows | 571,912 | 62,026 | 8,967 | 70,694 | 337,423 | 38,962 | 115,866 |
| status, all fields but score | 99.9 | 100 | 100 | 100 | 100 | 100 | 99.8 |
| letters recall / precision | 98.8 / 98.4 | 99.5 / 99.0 | 98.9 / 95.8 | 98.6 / 98.3 | 98.5 / 98.7 | 98.7 / 94.1 | 99.6 / 98.3 |
| text exact / same name | 70.0 / 83.1 | 91.8 / 95.2 | 75.8 / 88.7 | 57.9 / 69.7 | 68.6 / 83.7 | 71.4 / 82.8 | 75.0 / 83.5 |
| placeholder (letter known, text not) | 12.0 | 1.1 | 11.3 | 30.1 | 11.6 | 10.8 | 10.4 |
| quantity | 79.8 | 95.8 | 84.1 | 61.4 | 77.5 | 84.8 | 87.7 |
| BUC (where known) | 73.3 | 99.7 | 80.8 | 57.7 | 78.8 | 74.1 | 68.4 |
| enchantment (where shown) | 71.5 | 99.6 | 97.1 | 87.5 | 73.6 | 81.0 | 61.0 |
| charges (where shown) | 18.2 | 98.8 | 43.5 | 4.0 | 5.9 | 10.0 | 34.9 |
| erosion (where shown) | 84.3 | 99.9 | - | 100 | 84.1 | 84.4 | 85.0 |
| worn slot of worn items | 82.2 | 99.3 | 92.5 | 89.2 | 76.4 | 88.7 | 88.7 |
| rows with exact letter set | 46.9 | 68.1 | 84.9 | 74.2 | 41.4 | 23.1 | 51.6 |
| intrinsics knowable: recall | 99.8 | 99.9 | 100 | 100 | 99.9 | 99.1 | 99.7 |
| intrinsics silent: recall | 40.7 | - | - | 0 | 47.0 | 18.5 | 14.8 |
| extrinsics, type shown: recall | 82.4 | 100 | 99.2 | 100 | 62.9 | 72.0 | 85.1 |
| extrinsics, unidentified: recall | 5.9 | 0.6 | 0 | 0 | 0 | 6.8 | 5.9 |
| intrinsic claims: precision | 99.3 | 100 | 100 | 100 | 99.9 | 99.2 | 97.8 |
| all property claims: precision | 98.41 | 99.94 | 98.33 | 100 | 99.37 | 96.71 | 97.42 |

Mid-command rows score within a point of these.

### Status fields (571,912 command rows)
Str (3..125 including 18/xx), Dx, Co, In, Wi, Ch, alignment, HP/HPmax, Pw/Pwmax, AC, XL (HD when polymorphed), Exp and gold are 100.00%. The rest:

| field | exact | why not 100% |
|---|---|---|
| depth | 99.98% | Fort Ludios shows no Dlvl |
| turn | 99.99% | `T:` not redrawn after runs |
| conds | 99.98% | cut at column 80: `...T:809 Fainting Brd Df Hl` drops Lev; `Brd B` is Blind |
| hunger, enc | 99.99-100% | same as conds |
| score | 24.42% | tracker problem (section 5, item 6) |

On mid-command rows the status line lags the game: 99.84-100%.

### Inventory by true class (no `i` / with `i`)

| class | letter recall | letter+class | precision | text exact | same name | quantity |
|---|---|---|---|---|---|---|
| weapon | 99.3/99.9 | 97.4/99.9 | 98.7/98.8 | 72.0/98.5 | 97.4/100 | 75.1/98.5 |
| armor | 98.2/99.9 | 95.0/99.7 | 97.1/95.0 | 59.0/98.5 | 83.8/99.3 | 92.5/99.4 |
| ring | 99.9/95.6 | 99.4/91.4 | 99.7/99.7 | 85.4/87.0 | 89.7/95.5 | 90.7/91.6 |
| amulet | 100/100 | 100/100 | 99.8/95.7 | 97.3/100 | 98.3/100 | 99.8/100 |
| tool | 97.9/96.4 | 77.3/80.3 | 99.2/100 | 75.0/82.7 | 78.1/83.2 | 80.2/98.9 |
| food | 98.3/99.6 | 70.3/95.6 | 94.5/97.9 | 43.3/86.6 | 62.1/94.0 | 52.6/92.6 |
| potion | 98.9/99.8 | 96.8/98.2 | 94.7/94.2 | 81.6/93.7 | 86.5/96.8 | 85.7/96.1 |
| scroll | 98.9/99.1 | 93.0/97.7 | 97.5/98.5 | 80.1/87.1 | 85.8/92.7 | 85.2/92.5 |
| spellbook | 97.7/99.9 | 78.0/99.8 | 98.5/99.8 | 50.0/99.2 | 50.3/99.2 | 59.1/99.6 |
| wand | 99.8/100 | 98.2/98.6 | 99.6/98.1 | 84.2/83.4 | 85.4/83.4 | 95.3/97.1 |
| gem/stone | 98.0/99.9 | 88.5/89.0 | 98.1/96.2 | 83.9/88.4 | 89.9/89.1 | 87.4/90.5 |
| gold | 100 | 100 | 100 | 100 | 100 | 100 |

The "letter+class" gaps are placeholders, mostly letters known only from a prompt.

### Lag after a true change (no `i`)

| change | n | same row | >100 turns | superseded | never |
|---|---|---|---|---|---|
| letter appears | 25,802 | 97.2% | 1.7% | 0.2% | 0% |
| letter disappears | 22,557 | 59.5% | 6.4% | 21.2% | 2.8% |
| quantity | 22,238 | 28.2% | 1.6% | 67.4% | 2.0% |
| name (identification) | 3,292 | 31.5% | 5.6% | 17.0% | 42.3% |
| BUC | 1,537 | 65.9% | 2.0% | 6.6% | 24.5% |
| enchantment | 1,621 | 46.5% | 7.0% | 26.0% | 15.9% |
| worn | 5,888 | 77.6% | 1.6% | 13.9% | 6.4% |
| announced property gain | 571 | 100% | | | |
| status-line timed gain | 3,096 | 98.4% | | | |
| form gain | 1,080 | 93.3% | | | |
| extrinsic gain, item type shown | 438 | 68.0% | | | |

When the tracker is late, it is because it never saw the change, not because the update came slowly. With `i`, text changes never learned drop from 9.0% to 0.6%.

### Properties (no `i`)

| true property class | count | tracker has it |
|---|---|---|
| level table | 1,188,442 | 100% |
| held from turn 1 | 48,303 | 100% |
| gain message on screen | 372,038 | 100% |
| silent gain | 25,794 | 40.7% |
| polymorph form | 182,690 | 98.1% |
| extrinsic, type shown | 600,012 | 82.4% |
| extrinsic, unidentified | 332,138 | 5.9% |
| timed, on the status line | 61,481 | 95.0% |
| timed, announced | 3,875 | 100% |
| timed, silent | 14,368 | 6.8% |

| tracker source of a claim | claims | true | true as an intrinsic |
|---|---|---|---|
| level table | 1,311,200 | 99.68% | 99.6% |
| gain message | 416,953 | 100% | 100% |
| proof / enlightenment | 40,736 | 82.89% | 20.9% |
| form | 53,442 | 97.78% | 97.8% |
| equipment | 512,454 | 97.20% | |
| status line | 60,962 | 96.99% | |
| timed message | 18,405 | 46.17% | |

- Silent intrinsics are mostly agents skipping `--More--`: telepathy from a floating eye, aggravate monster, poison resistance. 41% of them are recovered later from a proof message or enlightenment.
- Misses on extrinsics whose type shows are knock-on effects of inventory errors: a worn state or identification that was missed.

### Game phase and source
- **By depth** (no `i`): text exact goes from 68% (Dlvl 1-5) to 72-76% (Dlvl 11+), quantity from 76% to 86-88%; letters stay at 98.5-99.7%.
- **By turn:** text is 74% in the first 500 turns and 68% after 2K. With `i` it falls from 98-99% to 89-93% in the longest games, because page 2 is never seen.
- These are mostly differences between sources:
  - **Agent keys** (early + mid): hardest for the inventory (never `i`; the masked agent has 30% placeholders), easiest for properties (99.9% precise).
  - **Late scenarios:** most unidentified extrinsics, precision 96.7-97.4% (form flying after polymorphing back, race infravision while polymorphed, enlightenment proofs that lapse), BUC and enchantment 61-74% after bulk setup wearing.

### Provenance calibration (text exact, no `i` / with `i`)

| tag | text exact |
|---|---|
| seen | 90.8 / 98.0 |
| line | 85.9 / 89.8 |
| predicted | 91.5 / 93.8 |
| msg | 74.3 / 58.0 (same name 96.8) |
| ac-inferred | 74.3 / 68.6 |
| template | 46.8 / 74.5 |
| line+ | 46.0 / 72.2 (same name ~95) |
| restored | 36.7 / 17.8 |
| inferred | 11.8 / 1.7 |
| u=1 / u=0 | 55.9 / 76.2 (no `i`); 71.9 / 95.6 (with `i`) |

The `u` flag sorts items correctly by reliability: flagged items are wrong about twice as often.

### Conduct and identifications
- Counters: wishes 100% exact, polyself 98.7%, prayers 83.7%.
- `ate` 25%: floor meals are not counted.
- `read` 20%: the game's literate conduct also counts engraving.
- Identifications (disco): 84.2% of row-claims are right. At the last command prompt of every sixth game, 462 of 560 distinct claims are right; 43 name the right type before the game formally identified it, and 55 are wrong. Most of the wrong ones are a scenario artifact: a `^W` wish while a zap selection was open turned the wand into "wand of wishing".

## 4. Human games

### End state vs dumplog
- **5 complete curses games:**
  - letters 219/219, 1 extra (StellaSchnella N, a potion of holy water probably used at the end), 0 wrong types;
  - quantity 218/219, BUC 112/112, enchantment 41/41, worn 217/219;
  - status 86/86;
  - properties 79/80 with the dumplog identities (aoei misses detect_monsters), 1 extra (WizGDQ fixed_abil);
  - wishes equal in 4 games; ValkGDQ 7 vs 6.
- **5 complete tty games** (tmrykr 3.4.3, Jughead 3.4.3, spiridion 3.6.1, caymanjim 3.6.4, DaveT 3.6.6): letters 140/140, 0 extra, quantity 138/140, BUC 68/68, enchantment 24/24, worn 139/140, status 89/89, properties 9/9. Type relations: 103 same, 34 appearance, 1 called, 1 partial, 1 placeholder.
- **4 first-session files** (PR, ValkGDQ-01-16, ValkGDQ-01-26, aoei-01-12): they end 3.5K-13K turns before their dumplog, so they measure how far the game moved on, not the tracker (for example 4/18 status fields equal).

### Listing prediction, by real `i` listings

| game | listings | letters recall | letters precision | text exact | quantity |
|---|---|---|---|---|---|
| PR (tty 3.6.6) | 18 | 97.2 | 98.6 | 93.3 | 97.9 |
| tmrykr (3.4.3) | 2 | 89.1 | 100 | 82.9 | 85.4 |
| Jughead (3.4.3) | 6 | 100 | 98.3 | 96.5 | 97.3 |
| MonMon (3.6.0) | 5 | 92.8 | 97.0 | 90.6 | 90.6 |
| AndyInNYC (3.6.2) | 6 | 92.9 | 98.1 | 93.3 | 94.3 |
| spiridion-2019 (3.6.2) | 6 | 98.4 | 100 | 92.1 | 92.9 |
| needler (3.6.3) | 22 | 98.0 | 97.8 | 94.1 | 96.4 |
| caymanjim (3.6.4) | 7 | 97.0 | 98.5 | 84.5 | 96.9 |
| DaveT (3.6.6) | 7 | 92.2 | 95.6 | 93.8 | 94.6 |

- **curses games:** 95-100% recall and 93-100% precision; text exact 96-99%.
- **Turn-1 misses in tty:** the Wizard kit template lacks letters for random potions, scrolls and books that are not always present.

## 5. Error classes, examples and fixes

1. **Subset item lists read as the whole inventory.**
   - **Size:** 41 windows in 5 human games, 1,361 letter-instances dropped. 35 are the `?` list after "What do you want to dip X into?". None occur in the engine corpus.
   - **Example:** PR T2241, "dip 4 uncursed potions of water into? [fkG or ?*]": `?` shows 3 potions and 44 other letters are removed. DaveT T2806: the `I` class menu, followed by weapons only.
   - **Cause:**
     - the dip-into branch resolves the dip selection and returns without opening a new one (`state.py:775-778`);
     - the `?` window then fails the subset test (`state.py:604`), so the full-listing removal runs (`state.py:680`);
     - for `I`, `type_inventory` is set only when the class question is a message (`state.py:792`), not a menu title.
   - **Effect:** in curses the panel restores the letters within 1-10 frames. In tty they come back only from later prompts, as `restored` placeholders: DaveT went from 29 letters to 5 and was back to only 18 after 200 frames.
   - **Fix:** treat any inventory window within a few frames of a getobj prompt as that prompt's candidate list, and set `type_inventory` from a window title starting "What type/kind of object".
2. **Page 2+ of a titled menu read as inventory.**
   - **Size:** PR 9, needler 2, spiridion 1, StellaSchnella 1.
   - **Example:** PR T2024, page 2/2 of "Pick up what?" upserts floor items (engagement ring, balsa wand...) as letters a-g.
   - **Cause:** the continuation test needs equal titles (`state.py:581-582`), but the title is only on page 1. It is also only armed for inventory/select/identify/drop/put_in (`state.py:595`).
   - **Fix:** arm it for every multi-page menu kind and accept an empty title on later pages.
3. **Hidden pick-ups and uses.**
   - Without `i` this is the largest class: 12% placeholders. Agents ESC at `--More--`, so `x - item.` lines never show.
   - Example: s412_0000 T26 Q, 'a pick-axe' kept as a placeholder.
   - Humans rarely skip messages.
4. **Stack counts.**
   - 20% of quantities are wrong without `i` (food 47%, weapons 25%). Causes: silent throws plus autopickup merges, and eating from one of several same-type stacks.
   - Example: bo_g000381 T1409 h, '12 darts' vs '13 darts'.
5. **Starting kit.**
   - Random BUC and counts are unknown. Example: tr_g024279 T1 d, '36 blessed +0 arrows' vs '39 +0 arrows'.
   - tracker/kits.json keeps only letters present in every kit, so Wizard elves have no h, j, k.
   - Fix: add optional placeholders for the letters u_init can fill.
6. **Score stale on 80-column terminals.**
   - status.py:77-81 drops the last token of a line reaching column 79, and on_status (`state.py:545-549`) keeps the old value. Example: ch_g000000 T15, S:24 read as 4.
   - The same rule cuts the last condition ('Brd B' was Blind).
   - Fix: mark the field unknown instead of keeping the old value; accept a cut condition with a unique prefix.
7. **Worn state and enchantment of armor put on in bulk with messages skipped.**
   - Example: s425_0000 T15 q, '+1 gray dragon scale mail (being worn)' vs 'gray dragon scale mail'.
   - Neither `_wear_diff` (state.py:800) nor `_check_ac` (state.py:497) settles it. This drives worn 82% and enchantment 71.5%, and most extrinsic misses.
8. **Identifications with no message the tracker uses.**
   - Example: s412_0000 T17 q, cloak of invisibility still shown as 'piece of cloth'. Gauntlets of power are identified by the St:25 jump with no message.
   - 42% of identifications are never learned without a listing.
9. **Charges.** Only 18% right without `i`. Example: s234_0000 T637 U, '(0:6)' vs '(0:7)'.
10. **Timed expiry not catalogued.**
    - "You feel yourself slowing down%s." (timeout.c:595) and "You seem slower." are missing from tracker/catalog.json, so potion speed stays (s531_0000 T426). Potion invisibility behaves the same.
    - This is why timed claims are only 46% precise.
11. **Conduct counters.** Floor meals are not counted (`floor_offer` is stored at state.py:796, but only state.py:822 counts). `read` excludes engraving.
12. **Object numbering.**
    - tracker/objdata.json was compiled with MAIL (scroll of mail = otyp 339), so from there on its otyps are one higher than NLE's (blank paper 340 vs 339).
    - Harmless inside the tracker, which uses names. But start-state synthesis must map items to NLE objects by name, not otyp.
13. **Wizard-mode `^W` wish during an open zap selection** names the wand "wand of wishing" (s101_0000). Scenario games only.

## 6. Runtime

Engine corpus (24 processes in parallel at nice 10):

| family | games | frames | frame layer | state layer | median / max per game |
|---|---|---|---|---|---|
| early trainer | 60 | 72,774 | 52 us/frame | 21 us/frame | 0.03 / 0.54 s |
| early masked | 40 | 139,881 | 63 | 31 | 0.29 / 1.09 s |
| mid champion | 100 | 839,645 | 78 | 47 | 0.75 / 2.84 s |
| late random | 320 | 377,237 | 49 | 15 | 0.06 / 0.35 s |
| late human kit | 391 | 1,315,689 | 48 | 16 | 0.20 / 0.81 s |
| all | 911 | 2,745,226 | 58 | 26 | 0.14 / 2.84 s |

Human games (one process each):
- tty: frame layer 46-98 us/frame, state layer 10-30 us/frame; 0.11-0.40 s per game, 0.04-0.12 ms per game turn.
- curses: frame layer 87-99 us/frame, state layer 18-46 us/frame; 0.19-3.99 s per game, 0.15-0.39 ms per game turn. Every perm_invent redraw is parsed again.
- NAO xlog archive: 6.0M games, mean 737 turns, median 1, 4.43B turns in all. At these rates that is about 90-250 core-hours (3-8 hours on 32 cores), not counting download. The ~1.5M games that have ttyrecs are a fraction of that.

## 7. What this means for the start-state profiles

- **Stats** can be used at every turn.
- **Inventory:**
  - curses games are reliable at any turn;
  - for tty games, sample at or just after full listings (`k: seen`) or weight by `k` and `u`;
  - treat `restored`, `inferred` and `line+` items as type only, and use the dumplog `id` annotation for true types;
  - fix bugs 1 and 2 before a large NLD-NAO run: they hit exactly the menus human tty players use.
- **Intrinsics:** the level tables and announced gains are complete.
  - Silent gains and unidentified-gear extrinsics come from the dumplog Final Attributes at the end of the game.
  - For mid-game rows, `props.extrinsics_of` on the id-annotated inventory restores the gear-based ones.
- **Still unmeasured:** 3.4.3 tty per-turn accuracy beyond 2 games, curses ground truth, container contents, price identification.

## 8. Reproduce

```
cd /puffertank/experiments/nh-tracker-20261105
/puffertank/venv/bin/python -I eval/score_turns.py --corpus data/corpus --out eval/results/corpus.json   # 47 s on 24 cores
/puffertank/venv/bin/python -I eval/score_turns.py --corpus data/corpus_inv --out eval/results/corpus_inv.json
/puffertank/venv/bin/python -I eval/human_eval.py --out eval/results/human.json --rows eval/results/human_rows
/puffertank/venv/bin/python -I eval/human_eval.py --gt data/corpus_inv --out eval/results/listing_gt.json
python3 eval/tables.py > eval/results/tables.md; python3 eval/tables.py human > eval/results/human_tables.md
```

## Open issues (from the evaluation)

- eval/REPORT.md was not written: the harness blocks report-file writes from subagents. The full report text is in this result's summary, ready to be saved as eval/REPORT.md.
- Two tracker bugs show up only on human data and should be fixed before a large NLD-NAO run (I did not change the tracker): (1) getobj `?` candidate lists, mainly after 'dip X into?' (state.py:775-778, 604, 680), and the `I` class menu (state.py:792) are read as full listings and drop every other letter; (2) page 2+ of titled menus such as 'Pick up what?' and 'Put in what?' are read as inventory pages (state.py:581-582, 595).
- Smaller tracker gaps, also not fixed: score stays stale when status line 1 reaches column 79 (status.py:77-81 with state.py:545-549); timed-speed expiry messages are missing from the catalogue (timeout.c:595, 'You seem slower.'); floor meals are not counted in `ate`; the Wizard kit template is missing optional letters; `^W`-while-zapping misidentification (scenario games only).
- tracker/objdata.json uses MAIL-on numbering, so otyps from scroll of mail onward are NLE's +1. Start-state synthesis must map items to NLE objects by name.
- Evaluation limits: corpus_inv's injected `i`+ESC sees only page 1 of big inventories, which understates a human tty player; there is no curses or 3.4.3 per-turn ground truth (3.4.3 rests on 2 human games); 'announced' intrinsics are classified with the tracker's own catalogue regexes; engine runtimes were measured with 24 processes running in parallel.
