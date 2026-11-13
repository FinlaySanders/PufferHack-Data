# Tracker fixes after review (2026-11-09)

What this covers:
- every blocker and major finding of `eval/REVIEW_0.md` (R1-R13) and `eval/REVIEW_1.md` (findings 1-8), most minor
  ones (R14-R16, findings 9-12), and the six tracker bugs listed in `eval/REPORT.md`'s open issues (K1-K6 below);
- a regression test per fix (`tests/test_fixes.py`, 29 tests; all 75 tests pass);
- a rerun of the evaluation, pre-fix and post-fix side by side, on the old sets and on new ones the reviews asked for:
  held-out engine games, held-out human games, `i` paged to the end, a long player name, the end-of-game disclosure,
  a harder byte stream.

`eval/REPORT.md` is unchanged and keeps the pre-fix report. Its numbers came from the pre-fix scripts; the tables
below score both trackers with the post-fix scripts. On the old sets the pre-fix column reproduces REPORT.md.
References `state.py:N`, `cops.py:N` etc. are files in `tracker/`. `file.c:N` is `/puffertank/nle-stock/src` (3.6.6).

## Held-out protocol (fixed before scoring)

- The tracker was frozen at 2026-11-09 16:26 UTC as `snapshots/postfix/tracker` (identical to `tracker/`). The pre-fix
  tracker is `snapshots/prefix/tracker`. Both are scored by the same post-fix scripts (`TRACKER_ROOT=snapshots/prefix`).
  The only later change to `tracker/` is the command line of `state.py main()` (`--hero`, `--version`, `--wizard`);
  `track()` is unchanged.
- Held-out engine games: `data/heldout` (150 games from key logs never used by the corpus or while fixing:
  60 champion games that reach Dlvl 6+ and T 5K+, 40 random champion games, 30 trainer games, 20 masked-agent games;
  `gt/py/evalsets.py select`, seed 20261109) and `data/heldout_inv` (the same games with `i` paged to the end at about
  1 in 4 command waits). No tracker change was made after these sets were scored.
- Held-out human games: `data/heldout_human` (35 NAO 3.6.1-3.6.6 deaths with 5K-30K turns and max depth 8-25 played in
  one sitting, with dumplogs; `tools/fetch_heldout_human.py`). Their end-state summary was printed once at 16:15 UTC,
  before the freeze. It showed two kinds of failure: a curses game with no inventory panel, and two games with no turn
  counter. Neither was fixed, so that the set stays held out. The two changes made between that look and the freeze
  came from in-sample games (PR, MonMon).
- Rule: compare held-out with in-sample per family (mid-champion, early-trainer, early-masked) on letters recall,
  letters precision, type-known recall, text exact, quantity, worn, rows with exact letter set and whole-inventory
  exact. A held-out value more than 2 points below the in-sample one, on any of these, is reported as a sign of
  overfitting to the development games.

## 1. Results in short

- **Engine ground truth, no `i`** (911 in-sample games, 572K command rows):
  - text exact 70.0 -> 75.9%; quantity 79.8 -> 87.4%; type-known recall (placeholders count as misses) 82.1 -> 85.2%;
  - letters 98.8/98.4 -> 99.0/98.9% (recall/precision); worn 82.2 -> 84.3%;
  - rows with the exact letter set 46.9 -> 56.3%; property-claim precision 98.41 -> 99.22%;
  - food conduct counter exact 24.9 -> 83.2%;
  - the score is now never stale: it is exact wherever it is shown (99.9%) and unknown where line 1 is cut (52% of rows).
- **Held out, no `i`** (150 games, 227K rows): text 67.4 -> 75.8%, quantity 74.7 -> 84.9%, rows with the exact letter
  set 46.1 -> 55.6%. The held-out gains are as large as the in-sample ones.
- **Held out, `i` paged to the end** (the human-like tty case, 227K rows):
  - text 99.7%, quantity 99.8%, letter set exact 95.9%, whole inventory exact 90.4% (87.1% pre-fix);
  - letters recall 99.9%.
- **Held-out human games** (35 NAO mid-game deaths; 21 complete tty games):
  - every dumplog letter is found (714/714); quantity 705/714; 9 type mismatches (11 pre-fix);
  - at the 859 tty full listings, the inventory just before is 99.7% recall, 98.9% precision and 97.4% text exact
    (pre-fix 97.9 / 96.4 / 96.8); whole inventory exact 60.5% (50.2%);
  - 94 later pages of titled menus were read as inventory pre-fix, 0 now.
- **Whole states are still rarely exact without `i`:** 3.2% of rows in-sample, 4.3% held out. Per event, a quantity change
  shows within one turn 43% of the time (28% pre-fix), a removal 69% (60%), an identification 31% (no change).
  This is the honest headline for tty games whose player never opens the inventory.
- **Held-out rule:** two values fall more than 2 points below in-sample. Early-trainer quantity is 86.2 held out vs
  89.9 in-sample. Early-masked whole-inventory exact is 8.4 vs 12.8. The other 22 comparisons are within 2 points or
  better (section 3).
- **Speed:** the state layer is 5-10% slower (tty 17 -> 18 us per settled frame, curses 41 -> 45). A game costs about
  0.07 ms per turn in tty and 0.19 ms in curses, on one core.

## 2. Engine ground truth, command-prompt rows: pre-fix -> post-fix

Full tables: `eval/results_post/tables_fixes.md` (this section), `eval/results_post/tables.md` (the REPORT.md layout).
Sets:
- corpus: the 911 in-sample games;
- corpus_inv: 42 games with `i` + ESC, page 1 only;
- corpus_inv_paged: 71 games with `i` paged to the end, 30 of them late-kit games;
- held-out: 150 games, no `i` and with `i` paged;
- long name: 35 early/mid games with a 14-letter name, so status line 1 overflows.

| metric | corpus (911, no i) | corpus_inv (42, i page 1) | corpus_inv_paged (71, i paged) | held-out (150, no i) | held-out (150, i paged) | long name (35) |
|---|---|---|---|---|---|---|
| rows (command prompts) | 571,912 | 62,026 | 67,388 | 227,092 | 227,097 | 77,302 |
| status, all fields but score | 99.9 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 |
| score exact where shown | 25.3 -> 99.9 | 30.9 -> 100.0 | 30.9 -> 100.0 | 30.3 -> 100.0 | 30.3 -> 100.0 | 25.1 -> 100.0 |
| score unknown (line 1 cut at column 80) | 3.5 -> 52.3 | 0.4 -> 49.5 | 0.4 -> 49.5 | 2.7 -> 50.6 | 2.7 -> 50.6 | 0.2 -> 48.7 |
| letters recall | 98.8 -> 99.0 | 99.5 -> 99.5 | 99.9 -> 99.9 | 98.3 -> 98.8 | 99.9 -> 99.9 | 98.2 -> 98.3 |
| letters precision | 98.4 -> 98.9 | 99.0 -> 99.3 | 99.9 -> 99.9 | 98.1 -> 98.5 | 99.8 -> 99.9 | 98.7 -> 98.9 |
| type known: recall (placeholders count as misses) | 82.1 -> 85.2 | 94.7 -> 94.8 | 99.9 -> 99.9 | 80.4 -> 85.2 | 99.8 -> 99.8 | 80.7 -> 82.9 |
| text exact | 70.0 -> 75.9 | 91.8 -> 92.9 | 99.6 -> 99.7 | 67.4 -> 75.8 | 99.6 -> 99.7 | 67.4 -> 73.3 |
| placeholder | 12.0 -> 9.2 | 1.1 -> 1.0 | 0.0 -> 0.0 | 15.4 -> 11.0 | 0.0 -> 0.1 | 13.6 -> 11.2 |
| quantity | 79.8 -> 87.4 | 95.8 -> 96.6 | 99.7 -> 99.8 | 74.7 -> 84.9 | 99.7 -> 99.8 | 75.8 -> 83.6 |
| BUC (where known) | 73.3 -> 73.7 | 99.7 -> 99.4 | 100.0 -> 99.9 | 70.6 -> 70.0 | 99.9 -> 99.8 | 71.9 -> 71.9 |
| enchantment (where shown) | 71.5 -> 73.9 | 99.6 -> 99.7 | 99.9 -> 99.9 | 79.8 -> 81.8 | 99.9 -> 99.9 | 77.9 -> 78.7 |
| worn slot | 82.2 -> 84.3 | 99.3 -> 99.3 | 99.7 -> 99.7 | 82.5 -> 84.9 | 99.8 -> 99.8 | 80.4 -> 81.3 |
| rows: letter set exact | 46.9 -> 56.3 | 68.1 -> 72.1 | 95.1 -> 96.5 | 46.1 -> 55.6 | 94.6 -> 95.9 | 43.1 -> 48.5 |
| rows: whole inventory exact | 2.5 -> 3.2 | 34.9 -> 38.4 | 87.3 -> 90.5 | 3.3 -> 4.3 | 87.1 -> 90.4 | 1.1 -> 1.3 |
| intrinsics gained silently: recall | 40.7 -> 40.7 | - | 0.0 -> 0.0 | 47.8 -> 47.8 | 37.8 -> 37.7 | - |
| extrinsics, item type shown: recall | 82.4 -> 89.5 | 100.0 -> 100.0 | 97.3 -> 97.3 | 57.2 -> 77.4 | 89.4 -> 89.6 | 74.9 -> 74.9 |
| all property claims: precision | 98.41 -> 99.22 | 99.94 -> 99.99 | 99.71 -> 99.78 | 99.57 -> 99.93 | 99.60 -> 99.96 | 98.18 -> 99.96 |
| food conduct counter exact | 24.9 -> 83.2 | 26.3 -> 78.7 | 27.7 -> 79.9 | 15.9 -> 84.9 | 15.9 -> 84.9 | 23.4 -> 73.6 |
| sanity: level-table, announced and form intrinsics recall | 99.8 -> 99.8 | 99.9 -> 99.9 | 99.9 -> 99.9 | 99.8 -> 99.8 | 99.8 -> 99.8 | 99.9 -> 99.9 |

Notes:
- "Score exact (all rows)" is 24.4 -> 47.7% in the corpus. The rest is unknown, not wrong: the screen shows only the
  first digits.
- Charges: 18.2 -> 17.8% in the corpus. The denominator grew, because the optional kit letters (K5) now count as known
  letters without charges. No charge display got worse.
- Identifications, checked against each game's object table (`eval/disco_check.py`, every identity the tracker learns):

  | set | pre-fix right / wrong | post-fix right / wrong |
  |---|---|---|
  | corpus | 2,677 / 162 (94.3%) | 1,783 / 35 (98.1%) |
  | held-out | 98 / 25 (79.7%) | 50 / 0 (100%) |

  The post-fix tracker no longer learns from renames at a letter outside identification (R6). The 34 remaining
  wrong ones in the corpus are scenario games; one agent game is left, where the tracker had the wrong potion text at
  the quaffed letter.
- Container contents (REVIEW_1 finding 5) are now scored (`score_turns.py:364 cmp_contents`, nle_otyp-based).
  The ground truth has filled containers in 53.6K corpus rows, but the replayed keys never look inside one. The
  tracker therefore has no contents list there (0%), which is correct. Container accuracy is still unmeasured against
  truth (section 7).
- Shops and `#call` are still absent from the ground truth: 0 `#call` and 5 games with an unpaid item. The human
  games carry these (held-out end states: 53 called types, all matched as "called").

### Per-event recall: a true change shown within N turns (superseded and never count as missed)

| set | change | true changes | pre: within 1 turn % | post: within 1 turn % | post: within 10 turns % |
|---|---|---|---|---|---|
| corpus | letter appears | 25,802 | 97.2 | 98.1 | 98.3 |
| corpus | letter disappears | 22,557 | 59.6 | 68.5 | 71.1 |
| corpus | quantity | 22,238 | 28.2 | 43.1 | 43.4 |
| corpus | name (identification) | 3,292 | 31.5 | 31.3 | 31.7 |
| corpus | BUC | 1,537 | 65.9 | 67.6 | 67.7 |
| corpus | enchantment | 1,621 | 46.6 | 48.4 | 49.4 |
| corpus | worn | 5,888 | 77.6 | 78.4 | 78.5 |
| held-out | letter disappears | 10,197 | 58.4 | 68.2 | 70.5 |
| held-out | quantity | 12,355 | 29.2 | 46.6 | 46.9 |
| held-out | name (identification) | 357 | 43.1 | 40.3 | 40.6 |
| held-out, `i` paged | letter disappears | 10,198 | 73.6 | 80.4 | 84.0 |
| held-out, `i` paged | quantity | 12,358 | 72.8 | 81.4 | 83.8 |
| held-out, `i` paged | name (identification) | 357 | 59.7 | 58.8 | 76.8 |

All kinds and sets: `eval/results_post/tables_fixes.md`. Identifications per event are 1-3 points lower. The
pre-fix tracker also renamed other letters when a listing showed a new name, and some of those renames were right
(R6 removed that learning).

### Flips: right -> wrong and wrong -> right caused by the tracker's own change (`eval/flips.py`)

| set | pre-fix breaks / repairs | post-fix breaks / repairs |
|---|---|---|
| corpus | 11,003 / 16,753 | 9,957 / 14,665 |
| held-out | 4,755 / 6,778 | 4,830 / 6,643 |

- REVIEW_0 counted 7,182 corpus "clean regressions" with its own script. `eval/review0/regress.py` gives 9,957 on the
  post-fix tracker, the same as `flips.py`.
- Post-fix breaks by field (corpus): quantity 1,992 -> 1,436, text 2,571 -> 1,962, worn 580 -> 482, presence
  5,860 -> 6,077.
- Presence breaks went up. The tracker now settles thousands of uses it left pending before (R1), and keeps optional
  kit letters (K5). Both act on more events, and a wrong guess there now registers as a break. Only 9 of the 313
  optional letters removed by a class prompt were really present.

## 3. Held-out vs in-sample (the rule of the protocol)

Held-out minus in-sample, post-fix (pre-fix in brackets), in points:

| family | letters recall | letters precision | type known | text | quantity | worn | letter set exact | whole exact |
|---|---|---|---|---|---|---|---|---|
| mid-champion | +0.1 (-0.2) | -0.5 (-0.6) | -0.7 (-2.1) | 0.0 (-1.3) | -0.8 (-2.7) | +5.4 (+5.0) | +3.0 (-0.6) | +0.6 (0.0) |
| early-trainer | -0.1 (+0.4) | +1.8 (+1.3) | +1.6 (+1.5) | +5.8 (+2.3) | **-3.7** (+0.6) | +6.0 (+0.5) | +4.8 (+4.1) | +3.4 (-0.2) |
| early-masked | +0.3 (-0.2) | -0.5 (-0.3) | +8.1 (+8.1) | +8.5 (+9.8) | +3.1 (+8.6) | +7.9 (+7.8) | +0.4 (+3.3) | **-4.4** (-1.6) |

- Mid-champion, 87% of the held-out rows and the regime the start states are for, passes on every field. Its held-out
  gains from the fixes are larger than the in-sample ones: text +8.8 vs +7.5, quantity +10.4 vs +8.5.
- Two flags, both on early games:
  - Trainer quantity gained 5.8 points in-sample but 1.5 held out. The optional kit letters (K5) come from the
    in-sample turn-1 inventories (`tools/build_kits.py`) and carry a count guess of 1. This is the overlap REVIEW_1
    finding 3 warned about.
  - Masked-agent whole-inventory exactness is 4.4 points lower held out, from 1.6 pre-fix. The cause is not
    established. The 20 held-out masked games are shorter, not longer (median 1,036 vs 1,912 turns). Their quantity
    gain is also smaller (+4.2 vs +9.7 points).

## 4. Human games

### In-sample (the 18 files): pooled over listings and complete games

| | tty pre -> post | curses pre -> post |
|---|---|---|
| full listings | 82 -> 81 | 650 -> 643 |
| letters recall % | 96.8 -> 99.8 | 98.5 -> 99.8 |
| letters precision % | 95.9 -> 99.2 | 96.6 -> 99.4 |
| text exact % | 90.4 -> 93.4 | 98.0 -> 98.5 |
| quantity % | 96.2 -> 96.6 | 99.4 -> 99.9 |
| listings with the exact letter set % | 57.3 -> 81.5 | 83.8 -> 91.6 |
| whole inventory exact % | 26.8 -> 51.9 | 46.9 -> 54.3 |
| later pages of titled menus read as inventory | 12 -> 0 | 0 -> 0 |

End states of the 5 complete tty games:
- letters 140/140; quantity 138 -> 140; worn 139 -> 140;
- types 103 same / 34 appearance / 1 called -> 92 / 42 / 5 (finding 1: caymanjim's 12 identified texts came from the
  disclosure);
- BUC where shown 68/68 -> 48/48 and enchantment 24/24 -> 20/20, coverage 48 of 140 letters (REVIEW_1 finding 9: these
  are precision, not coverage);
- properties 9/9 -> 8/9 tracker alone, 9/9 with the dumplog identities.

End states of the 5 complete curses games: letters 219/219, quantity 218 -> 219, worn 217 -> 218, extra letters 1 -> 0,
extra properties 1 (fixed_abil) -> 0, properties 76/80 tracker alone, 79/80 with identities.
Full tables: `eval/results_post/human_fixes.md`.

### Held out (35 NAO mid-game deaths, `data/heldout_human`)

| | tty pre -> post | curses pre -> post |
|---|---|---|
| full listings | 878 -> 859 | 43 -> 43 |
| letters recall % | 97.9 -> 99.7 | 99.0 -> 99.0 |
| letters precision % | 96.4 -> 98.9 | 99.3 -> 99.5 |
| text exact % | 96.8 -> 97.4 | 99.6 -> 99.7 |
| quantity % | 98.8 -> 99.1 | 99.9 -> 99.9 |
| listings with the exact letter set % | 74.9 -> 85.2 | 72.1 -> 79.1 |
| whole inventory exact % | 50.2 -> 60.5 | 65.1 -> 76.7 |
| later pages of titled menus read as inventory | 94 -> 0 | 0 -> 0 |

- 23 of the 35 files reach their game's end; the rest are first sessions.
- End states of the 21 complete tty games:
  - letters 713/714 -> 714/714, extra letters 25 -> 23;
  - quantity 699 -> 705, worn 705 -> 709;
  - types 411 same / 224 appearance / 53 called / 11 mismatch / 7 placeholder -> 414 / 227 / 53 / 9 / 4;
  - BUC 280/283 where shown, enchantment 123/123.
- Properties of those 21 games: 98 -> 95 of 106 tracker alone. The pre-fix count included properties read from the
  end-of-game attributes window (finding 2). For example, Ravenslayer's reflecting and telepat were `enlight` claims
  made after death. With the dumplog identities: 102 -> 100.
- Failures seen in held-out files, not fixed (section 7):
  - Itadez (curses, complete): no inventory panel, and no kit is seeded for curses. 1 of 48 letters at the end.
  - Loggers (curses): 0 of 32 letters, for the same reason.
  - fylion and wonderinginca: no `T:` on the status line, so the timeline has 0 and 25 rows.
  - maxmaxmaxmaxmax-2018-08-25: a 4-frame file.

### By turns since the previous full listing (tty, post-fix)

| turns since the previous listing | in-sample listings | text exact % | whole exact | held-out listings | text exact % | whole exact |
|---|---|---|---|---|---|---|
| first (turn-1 kit) | 9 | 23.6 | 0 of 9 | 26 | 51.4 | 1 of 26 |
| 0-10 | 29 | 98.7 | 18 of 29 | 334 | 98.9 | 237 of 334 |
| 11-100 | 11 | 95.2 | 4 of 11 | 218 | 98.4 | 146 of 218 |
| 100+ | 37 | 97.8 | 20 of 37 | 281 | 96.8 | 136 of 281 |

## 5. Stress variants

- **End-of-game disclosure** (`data/var_disclose`, 57 corpus games replayed with the disclosure prompted;
  `eval/disclose_check.py`):
  - The final inventory and properties equal those of the same game without disclosure in 57/57 games post-fix. Pre-fix
    it was 56/57: the gold went to the Magic Memory Vault after death and left the state.
  - This 3.6.6 tty variant never echoes the answer, so the pre-fix guard also held here. The leaks were in the 3.4.3 and
    3.6.0 echoed answers and in shop deaths. Those are tested on tmrykr, MonMon and caymanjim.
  - The identified list was captured as `final_identified` in 27 games. The other 30 disclosures, and every end-of-game
    attributes window in tty, are drawn in a form the frame layer misses (section 7). They cannot leak either.
- **Long player name** (`data/var_longname`, 35 games whose play is unchanged): status line 1 reaches column 80, so the
  score is unknown in 49% of rows and exact elsewhere. Every other number equals the same games' normal stream (letters
  98.3/98.9, text 73.3, quantity 83.6). The 45 games whose keys diverged with the longer name are left out
  (`data/excluded`).
- **Harder byte stream** (`data/var_stream`, 41 corpus games; reads cut at random bytes and 6-60 ms stalls inside 30%
  of output bursts, `gt/py/var_stream.py`; REVIEW_1 finding 11):
  - Inventory degrades moderately: letters recall 98.8 -> 96.2, text 77.5 -> 70.8, quantity 86.5 -> 81.8.
  - Row timing breaks down: `T:` matches the truth in 20% of rows and the food counter in 15%.
  - The stalls create settled frames in the middle of a command's output. The row for turn T is then written at a
    mid-burst frame that already holds the next command's effects. Real NAO streams are much milder (the human
    end-state and listing checks above). The measurement is new, and the fix belongs to the frame layer (section 7).

## 6. Fix by fix

Each item names the change, the test and the measured effect. Tests are in `tests/test_fixes.py` unless noted.

### The six bugs listed in REPORT.md

1. **getobj `?` lists, the `I` class menu and other subset lists read as full listings** (state.py:732
   `_candidate_list`, state.py:660-730 `on_window`, state.py:928-940 `_prompt`, items.py:14):
   - An untitled list right after a getobj prompt, with no message between them, is the prompt's `?` list when its
     letters stay within the bracket. Otherwise it is `*`, the whole inventory, read as a full listing.
   - With an empty bracket `[*]`, `?` shows the excluded items (invent.c getobj altlets), so the list is a subset.
   - The dip-into prompt now opens a selection like any other prompt.
   - A list after the `I` menu ("What type of object...", also as a menu title) is one class.
   - A list where every item is worn or in use is `[`, `=`, `"` or `(`, a subset (state.py:1049 `_in_use`).
   - "Miscellaneous" is the heading of the hands/fingers choice.
   - Tests: `test_k1_*` (5: PR F2939, PR F2959, DaveT F2001-2004, StellaSchnella F11698, StellaSchnella F1567-1568).
   - Effect: listing removals in the 18 human games 2,181 -> 157, and 1,957 -> 258 in the 35 held-out ones
     (`eval/results_*/why_*.json`).
2. **Page 2+ of titled menus read as inventory** (state.py:666-693):
   - Every multi-page window now arms the continuation.
   - A later page continues the previous one when it has no title, the same title, or a title the frame layer took from
     its first line (curses text pages).
   - Test: `test_k2_later_page_of_a_titled_menu` (PR F2261).
   - Effect: page misreads 12 -> 0 in-sample and 94 -> 0 held out.
3. **Stale score at column 79** (status.py:79-90 `score_edge`, state.py:646 `_edge_score`):
   - The digits at the edge are kept only when they are consistent with botl_score >= 4 x Exp + 50 x (deepest level - 1)
     and with the last complete score. Otherwise the score is unknown, never the old value.
   - A cut condition with a unique prefix is completed (status.py:86-90; `Brd B` is Blind).
   - The alignment is read after the title, so a player named "Chaotic" no longer sets it (status.py:124; R15).
   - Test: `test_k3_score_at_the_last_column` (ch_g000000 T15, ch_g000681 T31).
   - Effect: score exact where shown 25 -> 100%.
4. **Timed speed expiry not catalogued** (catalog.json `speed_timeout`, spec_intrinsics.py:139):
   - "You feel yourself slowing down[ a bit]." (timeout.c:595) ends the timed `fast`.
   - "You can no longer see through yourself." was already catalogued (`invis_timeout2`).
   - Test: `test_k4_speed_timeout` (s531_0000 T426, synthetic).
5. **Floor meals not counted; Wizard kit lacks optional letters**:
   - The food conduct counts floor meals: the answer is inferred from the next message (state.py:908 `_floor_answer`,
     state.py:57 `_EAT_START`). A resumed meal is not counted (eat.c doeat, state.py:988), and a tin counts when eaten.
   - `tools/build_kits.py:33-37` keeps letters present in at least half the kits of a role and race as optional
     class-only placeholders, flagged `u` with count 1 (state.py:2168).
   - Tests: `test_k5_floor_meals_counted` (3 champion games equal the truth), `test_k5_wizard_kit_optional_letters`.
   - Effect: food counter exact 24.9 -> 83.2%. Wizard turn-1 letters equal the truth in 3 of 4 GT Wizard games. The 4th
     has the blindfold that u_init.c:793-794 adds to 1 Wizard in 5.
6. **MAIL-on object numbering** (`tools/build_nle_otyp.py`, objdata.json `nle_otyp`, `tracker/nle_objects.json`,
   doname.py:563 `nle_otyp`, FORMAT.md section 5):
   - Every object carries NLE's index, matched on (name, description, class) against NLE's own table. The scroll of
     mail has None.
   - `nle_objects.json` maps identified names to NLE otyps for start-state synthesis.
   - Test: `test_k6_nle_object_numbering` (all 453 indices; names checked against `nle.nethack.objdescr`).

### REVIEW_0

- **R1 `resolve_sel` never settled a single match** (state.py:439-462):
  - A single matching candidate settles the use.
  - On a tie, an explicit count in the message picks the stack ("dip 4 uncursed potions of water").
  - A throw still unresolved at the next throw prompt goes to the last named thrown stack, flagged `u` (state.py:526).
    Its hit/miss line had been replaced by a kill message.
  - Other unresolved uses expire at the next prompt of their verb.
  - Test: `test_r1_single_candidate_settles` (synthetic; ch_g000638 pending uses 71 -> at most 2).
  - Effect: most of the GT quantity gain, 79.8 -> 87.4% with all fixes. REVIEW_0's A/B of R1 alone gave
    79.8 -> 84.3%.
- **R2 the wield prompt wiped weapon-tools** (state.py:1055 `_is_weptool`, 1068 `_verb_member`):
  - wield lists weapons and weapon-tools (wield.c wield_objs, invent.c:1531).
  - Test: `test_r2_wield_keeps_weapon_tools` (PR F1074, spiridion F420-422, ValkGDQ-01-15 F5565, synthetic).
  - Effect: wipes in human games 382 -> 0, held out 115 -> 0; GT regressions from `prompt-class:wield` 1,247 -> 10.
- **R3 `#adjust`** (state.py:1155 `_adjust`): Moving, Swapping, Splitting, the bumped "Moving:" after a split,
  "Splitting and merging:", Collecting and Merging each update both letters (invent.c:4184-4273). No identity is
  learned. Test: `test_r3_adjust` (caymanjim F1063 and 5 synthetic cases).
- **R4 pick-up into quivered or alternate stacks** (state.py:1137): only the wielded suffix marks a whole-stack display
  (objnam.c:1186). A quiver or alternate-weapon line adds the count picked up. Test: `test_r4_*` (synthetic).
- **R5 a picked-up missile resolved every stale throw** (state.py:1101-1110): only the newest matching pending throw is
  settled. Test: `test_r5_picked_back_resolves_one_throw` (ch_g000051 F3160 k: truth 4, pre-fix 1, now 4).
- **R6 false identifications from letter reuse** (state.py:179, 363 `_learn_rename`, 393 `learn_type`):
  - A new name at a letter is learned only from a prinv during identification.
  - Only for a shuffled appearance that can be that type: never a fixed appearance, never a bare "potion" seen blind.
  - Test: `test_r6_no_identity_from_letter_reuse` (ch_g000008, ch_g000107, ch_g000436, polymorph dip).
  - Effect: identification precision 94.3 -> 98.1% in-sample and 79.7 -> 100% held out.
- **R7 tins** (state.py:983-990 `_after_answer`, 1002 `tin_done`, 1886 `h_tin`; cops.py:152):
  - A tin is used up once, when it is eaten, discarded or found empty (eat.c use_up_tin). "You give up" keeps it.
  - A floor tin never touches the inventory. The catalogue's tin ops no longer act on the last selection.
  - Test: `test_r7_tins` (ValkGDQ-01-26 F260, TouGDQ F147 and F3112, synthetic).
- **R8 identification rules** (ident.py:84 `armed`, 94 `check`, 78 `_monster_zap`; cops.py:209):
  - A text-less candidate stays possible when its class allows the type.
  - Rules are armed for 4 messages, until the next turn (wear/put on excepted) and until a new command
    (state.py:53 `_NEW_COMMAND`: "# ", prayer). A monster's zap is not the hero's.
  - "You can't. It is cursed." needs a fresh take off / remove selection.
  - Test: `test_r8_identification_rules` (bo_g000525, ch_g000265, ch_g000220, prayer heal, cursed take-off).
- **R9 monster inventories** (items.py:78-79, 91): "...'s possessions:" / "armament:" is `minvent`. Any titled list
  that is not a question about the hero's inventory is `other`. Neither is read. Test:
  `test_r9_monster_inventory_window` (s109_0005). Effect: GT regressions from `menu:select` 75 -> 0.
- **R10 dipping never used up the potion dipped into** (state.py:1216 `_dip_used`, 1750-1885):
  - The dip-into answer is a selection, and the outcome settles which potion it was:
    - holy or unholy water glows (BUC from the colour);
    - dilution, fading and wetting (uncursed water);
    - "mixes with the X..." names it;
    - polymorph: the new object's prinv, or "Nothing seems to happen.";
    - oil, poison coating, towel.
  - Known-BUC water renders as (un)holy water.
  - Test: `test_r10_dip_uses_up_the_potion_dipped_into` (PR F2940: k 2 -> 1 holy water, as the F2948 list shows).
- **R11 intrinsics invented**:
  - "You feel momentarily weakened." proves antimagic, not sustain ability (catalog.json, spec_intrinsics.py:380,
    mcastu.c:446-450).
  - A level change grants or removes only the levels in between (props.py:124 `level`, attrib.c adjabil).
  - "Gee! ... can't see yourself" is permanent after a zap or a blessed potion (props.py:245 `_permanent_invis`).
  - Test: `test_r11_intrinsics` (WizGDQ F10268, attrcurse and stoning probes).
- **R12 theft, drop and put-in ignored the count** (state.py:1262 `_rank`): a stack with the message's count first.
  Worn armor and accessories are never dropped or put away. Test: `test_r12_theft_*` (ch_g000852 F7023).
- **R13 silent curses and amnesia** (state.py:1900 `h_rndcurse`, 1908 `h_confused_uncurse`, 1919 `h_amnesia`):
  - rndcurse triggers flag every item `u`.
  - Confused remove curse clears the BUC of worn items.
  - Amnesia and "Your brain is eaten!" flag identified and called items, and move the identifications to
    `disco_doubt` (summary).
  - Test: `test_r13_silent_curse_and_amnesia` (WizGDQ F6741, synthetic).
- **R14 (minor) catalogue effects** (cops.py:80-132):
  - Done: bag of holding explosion, weld (and `welded_msg`), armor/weapon evaporation, the forced weapon drop, "and
    weapon". The break_armor window is now 12 frames or one turn after the polymorph line.
  - Not done: dragon scales merge, glib_swapweapon, cursed_slippery, ring_stuck, fountain_uncurse, erode_item_max,
    the enchant_armor erosion changes, spell_book_explode.
  - Test: `test_minor_catalogue_effects`.
- **R15 (minor) other messages**:
  - Done:
    - a monster's missile after "In what direction?" (state.py:1698);
    - blind pick-ups and "You can see again." (state.py:1305, `find` class-word fallback);
    - "Your bag is empty.";
    - altar flashes in any colour, without double removal while levitating (state.py:1298);
    - rotten food that knocks you out (state.py:1314);
    - naming an object (state.py:1321);
    - the shopkeeper grabbing the pack (state.py:1338);
    - the alignment regex.
  - Not done: the "Continue eating?" answer, throw ties.
- **R16 (minor) the notes claimed 3.4.3/3.6.0 echo the getobj answer**: corrected in notes/state.md (sections 2.3, 5).
  The echoed end-of-game answers are handled by finding 1.

### REVIEW_1

1. **The disclosure leaked into the end state** (state.py:47-51, 849-860, 751 `_end_window`, 625, 638):
   - The state freezes at the first end message: "You die...", "You turn to stone...", any disclosure question with or
     without an echoed answer, including "Do you want to see what you had when you died?".
   - Life saving or a declined wizard-mode death undoes it.
   - After the end, the identified list goes to `final_identified` and the attributes to `final_attributes` (summary),
     never into the state. Panels, gold and status-based properties stop changing.
   - Tests: `test_end_disclosure_is_not_the_state` (caymanjim), `test_end_echoed_disclosure_answer` (tmrykr, MonMon),
     `test_end_disclosure_ground_truth_variant` (5 `var_disclose` games). Section 5 has the GT variant.
2. **End-of-game attributes into the properties**: the same guard, now that later pages are read (K2). Test:
   `test_end_attributes_are_not_properties` (StellaSchnella's 2-page Final Attributes; properties constant after
   `end_f`).
3. **No held-out data**: `data/heldout`, `data/heldout_inv`, `data/heldout_human`, the protocol above, and section 3.
4. **The target regime was missing**: 60 of the held-out engine games are champion games reaching Dlvl 6+ at T 5K+.
   The 35 held-out human games are NAO deaths at Dlvl 8-25 and T 5K-30K. A stronger-checkpoint engine run was not made
   (an eval run; ask first).
5. **Containers, #call and shops not scored**: container contents are scored now (section 2 notes). There is still no
   GT for any of the three (section 7).
6. **Metrics hid state-level failure**: whole-state exactness, type-known recall with placeholders as misses, per-event
   recall with superseded counted as missed, and the score split into shown and unknown are now in the tables
   (tables.py:54 `event_recall`, 420 `fixes_tables`). The level-table and announced intrinsic classes are reported only
   as a sanity row.
7. **corpus_inv saw page 1 only**:
   - `data/corpus_inv_paged` pages `i` to the end ('>' x3, then ESC; '>' on the last page does nothing,
     wintty.c:2088-2095) and adds 30 late-kit games (`gt/py/evalsets.py paged`).
   - Calibration (`eval/results_post/listing_corpus_inv_paged.json`): the listing's letter set equals the truth at all
     17,005 complete listings. The prediction scores the same against the listing and against the truth: 99.93%
     letters, 99.58% text.
8. **One configuration in the GT**:
   - Added: the long-name variant (status line 1 overflow), the disclosure variant and the harder stream.
   - Held-out human games add 3.6.1-3.6.6 tty (27 games) and curses (6).
   - Still missing: curses GT (path B), other terminal sizes, 3.4.3 GT, restored multi-session games.
9. **(minor) Human end states sit after a resync; answer-key inputs**:
   - `human_eval.py` now takes the hero from the xlog, not the dumplog (human_eval.py:198-233).
   - The tables give BUC and enchantment with their coverage, and properties for the tracker alone next to "with
     identities".
10. **(minor) Listings at player-chosen moments**: stratified by turns since the previous listing (section 4).
11. **(minor) Idealised streams**: measured with `data/var_stream` (section 5). It is not fixed.
12. **(minor) Late kits score bookkeeping**: not changed. The late families are reported separately as before.

Evaluation-script changes:
- `score_turns.py`:
  - `TRACKER_ROOT`; held-out families (`ht_`, `hb_`);
  - unknown scores; container contents.
- `human_eval.py`:
  - xlog hero, `--heldout`;
  - page misreads counted from what the tracker read, not from the frame layer's labels;
  - the candidate-list label requires the prompt to be the last message;
  - gap strata.
- `tables.py`: `--dir`, `fixes`, `human-fixes`.
- New scripts:
  - `compare.py`, `human_summary.py`;
  - `disclose_check.py`, `disco_check.py` (a copy of review0's with `TRACKER_ROOT`), `flips.py`, `why_counts.py`;
  - `run_fixes.sh`, `run_disco.sh`, `run_flips.sh`, `run_regress.sh`.

## 7. Still open

- **curses without an inventory panel** (held out: Itadez, Loggers): no kit is seeded, so the inventory is empty until
  a listing. Seed the kit whenever no panel is seen in the first frames.
- **No `T:` on the status line** (fylion, wonderinginca): the untimed mode writes few or no rows. Rows need another
  clock (message pages or moves).
- **Mid-burst frames** (section 5): rows should be written at input waits. The frame layer could mark them from the
  cursor and the prompt, not only from the 5 ms gap.
- **End-of-game windows in tty** are often missed by the frame layer: 30 of 57 identified lists and all attributes
  windows in the disclosure variant. They are only kept apart, so nothing leaks, but `final_identified` would be a free
  end-state truth for games without a dumplog.
- **No GT for containers, `#call` or shops; no curses or 3.4.3 GT.**
- **Without `i` the tracker is still mostly not whole-state exact** (3-4% of rows): hidden pick-ups behind ESC, silent
  throws and stacks eaten from are the bulk (REPORT.md section 5, items 3-4).
- **Optional kit letters** take their class from the in-sample kits. A wrong class guess is removed at the first class
  prompt: 9 of 313 removals were wrong.
- R14 and R15 leftovers listed above.

## 8. Speed

One core; the frame layer's cost did not change.

| | pre-fix | post-fix |
|---|---|---|
| tty, state layer us per settled frame (in-sample / held-out humans) | 17 / 17 | 18 / 19 |
| curses, state layer us per settled frame | 41 / 8 | 45 / 9 |
| tty, whole tracker ms per game turn | 0.067 / 0.071 | 0.071 / 0.074 |
| curses, whole tracker ms per game turn | 0.175 / 0.112 | 0.186 / 0.119 |
| engine corpus (24 processes), frame + state us per frame | 58 + 26 | 59 + 27 |

At these rates all 4.43B turns of the NAO xlog take about 90-250 core-hours, as before.

## 9. Reproduce

```
cd /puffertank/experiments/nh-tracker-20261105
bash gt/make_evalsets.sh          # data/heldout, heldout_inv, corpus_inv_paged, var_disclose, var_longname (~15 min)
/puffertank/venv/bin/python -I tools/fetch_heldout_human.py 80 0; /puffertank/venv/bin/python -I tools/fetch_heldout_human.py 220 80
xargs -L 1 -P 16 sh -c '/puffertank/venv/bin/python -I gt/py/var_stream.py $0 $1 data/var_stream' < data/var_stream_list.txt
bash eval/run_fixes.sh            # every set, pre-fix and post-fix, into eval/results_{pre,post} (~12 min)
bash eval/run_disco.sh; bash eval/run_flips.sh
/puffertank/venv/bin/python -I eval/disclose_check.py eval/results_post/disclose_check.json
python3 eval/tables.py fixes eval/results_pre eval/results_post > eval/results_post/tables_fixes.md
python3 eval/tables.py human-fixes eval/results_pre/heldout_human.json eval/results_post/heldout_human.json
/puffertank/venv/bin/python -m pytest -q tests/   # 75 tests, about 1 min
```
