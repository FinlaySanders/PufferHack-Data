# Review 1: evaluation validity of the tracker report (2026-11-09)

Scope: eval/REPORT.md, eval/{score_turns,human_eval,tables}.py, eval/results/*, notes/{groundtruth,state,frames}.md,
tracker/{state,reconcile,props,items}.py, gt/, data/. Question: do the numbers say what the tracker will do on human
NAO games (options, interface, versions, play styles, lengths), is the ground truth independent of what the tracker
was tuned on, do the metrics hide failures, and is each dumplog compared with the right state.

Check scripts are in eval/review1/ (run with /puffertank/venv/bin/python -I). Nothing in tracker/ or the corpora was
changed. `state.py:N` etc. are tracker/ files; `end.c:N` is /puffertank/nle-stock/src.

## Verdict

The engine ground truth is exact and the comparisons are aligned to the right frames and games. But the evaluation
does not yet support the claims REPORT.md section 7 makes for the use case:
- One of the five "complete tty" end states is read from the end-of-game disclosure itself (finding 1).
- The guard that should prevent that is missing for 3.4.3, 3.6.0 and shop deaths, and the ground truth never shows a
  disclosure, so nothing in the evaluation could catch it.
- There is no held-out data (finding 3).
- The ground truth contains almost no natural mid-game play, the regime the start states are for (finding 4).
- Half of a late human inventory sits in containers, which nothing scores (finding 5).
- The headline per-letter numbers hide that whole inventories are almost never right (finding 6).
- The corpus_inv calibration of the listing check covers only single-page inventories (finding 7).

## Findings

### 1. End-of-game disclosure leaks into the end state and the listing check (major)
- The guard against the identified end-of-game listing (ctx `dywypi`) is set only by the exact text "Do you want your
  possessions identified?" (state.py:790), and only when the message reaches `_prompt` (state.py:748).
- Two cases miss it:
  - **Shop deaths.** When a shopkeeper inherits the inventory, the question is "Do you want to see what you had when you
    died?" (end.c:805).
  - **3.4.3 and 3.6.0.** The answer is echoed, so the frame layer marks the message `typed`, not `prompt`. It never
    reaches `_prompt`. Seen on tmrykr f=1927 and MonMon f=2100 (eval/review1/echo.py).
- **Concrete case: caymanjim 3.6.4 (tty, 69x194).** f=1819 shows "Do you want to see what you had when you died?
  [ynq] (y)", and f=1820 is the fully identified disclosure. The tracker reads it as an `i` listing. All 34 final items
  have their last update at f=1820 (eval/review1/cayman.py).
  - **Reconcile at the end:** 34/34 "same" types, BUC 33/33, enchantment 10/10.
  - **The tracker's own state before "You die..." (f < 1818):** 22 same, 8 appearance, 4 called; BUC 13/13;
    enchantment 5/5.
  - 20 of the 34 texts change at the disclosure, for example:
    - J 'scroll labeled HACKEM MUCHE' -> 'uncursed scroll of teleportation';
    - W 'potion called sinv/booze/sick/juice4' -> 'blessed potion of booze';
    - G '22 arrows' -> '22 cursed -3 arrows'.
- **Effect on the report.**
  - REPORT section 4's tty end-state totals (BUC 68/68, enchantment 24/24, "103 same") include these 34 items. Without
    them: BUC 48/48, enchantment 19/19, 91 same / 42 appearance / 5 called.
  - caymanjim's row in the listing-prediction table counts the disclosure as its 7th "listing". The prediction is
    unidentified and the listing identified, so text exact is 84.5% and BUC 75.5% there: a measurement artifact, not a
    tracker error.
- **The ground truth cannot catch this.** All 911 corpus games run with `disclose:-i -a -v -g -c -o` (the options line
  in every JSONL header), so no disclosure screen ever appears in the ground truth.
- **Production impact.**
  - 3.4.3 is 3,547,518 xlog games (data/xlog/xlogfile.full.txt) against 2,948,967 for all of 3.6.x. A 3.4.3 player who
    answers y gets dumplog-grade knowledge written into the last timeline rows.
  - The same happens after every shop death in any version.
- **Fix.**
  - Arm the guard on any disclosure question: both end.c:805-808 texts, with or without an echoed answer. A frame after
    "You die..." or another end message is enough.
  - Add a corpus variant with disclose on: it is display-only, the same games replayed.

### 2. A latent second leak: end-of-game attributes go into the properties unguarded (major, latent)
- **The code path.** `on_window` sends every 'attributes' window to `props.enlightenment` (state.py:631-632). There is
  no `dywypi` check, unlike `_listing` (state.py:666) and `on_panel` (state.py:691). The end-of-game "Name the Role's
  attributes:" window is classified 'attributes' (items.py:74-75).
- **Why it is quiet today.** StellaSchnella f=17826/17827 shows the final attributes over 2 pages. Page 2 holds
  "Final Attributes:", and its 14 lines parse to properties with props._enl_line ('You were magic-protected.' ->
  antimagic, 'You had reflection.' -> reflecting, ...; eval/review1/endleak.py). Page 2 is only ignored because it is
  classified 'text': the title-only-on-page-1 bug, REPORT section 5 item 2.
- **When it fires.**
  - REPORT section 5 item 2 recommends exactly that fix ("accept an empty title on later pages").
  - Taller terminals already show the window as one page (caymanjim 69 rows, DaveT 51). Those two recordings end
    before the window is drawn.
- After either change, the dumplog property comparison (reconcile.py:110-125) would partly score Final Attributes
  against Final Attributes.
- **Fix.** Gate the attributes, conduct and vanquished windows on the same end-of-game flag, and freeze the state
  scored against the dumplog at the frame of the first end message.

### 3. No held-out data; ground truth and human evaluation overlap the development set (major)
- **Engine corpus.** The 911-game corpus is both the development set and the evaluation set:
  - notes/state.md section 3.2 already reports tracker scores on "911 games, 1.04M command states" before the
    evaluation, and REPORT.md re-scores the same games;
  - tracker/kits.json is built from those games' turn-1 states (tools/build_kits.py:2);
  - the error-driven fixes (validation/state/first_diff.py, tools/trk_debug.py) were found on them.
- **Human games.** The 18 human files are the catalogue-coverage set (state.md section 3.3: "the 18 human files and
  28 corpus games"), the format-development set (formats.md section 5) and the human evaluation set.
- **Overlap with the kits.** Nine GT late kits are the dumplogs of the human evaluation games (data/kits/kit_map.txt
  lines 32, 48, 193, 221, 238-240, 259-260): WizGDQ, TouGDQ, PR, StellaSchnella, ValkGDQ x3, aoei x2. So the human
  end-state check scores item texts the tracker was already debugged on.
- **Fresh data is cheap.**
  - Engine games: keys_champ has 966 unused games, keys_both 693, keys_trainer about 114K, and scen9 takes new seeds.
  - Human games: more NAO ttyrec/dumplog pairs. archive.alt.org serves a file when the name equals the xlog
    starttime.
- **Proposal.** Freeze the tracker at a commit and generate a held-out set with the same recipe. Report held-out
  numbers next to in-sample ones, with a rule fixed in advance (for example, a drop of more than 2 points on any
  headline field means overfitting).

### 4. The ground truth does not contain the regime the start states are for (major)
Scored command rows by family and depth / turn bins (eval/results/corpus.json):

| family | DL 1-2 | 3-5 | 6-10 | 11-20 | 21-30 | 31+ | T 0-500 | 500-2K | 2K-10K | 10K-30K | 30K+ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mid-champion | 258,555 | 69,533 | 6,694 | 2,626 | 15 | 0 | 6,133 | 14,445 | 68,273 | 123,234 | 125,338 |
| late-humankit | 6,107 | 8,154 | 13,692 | 26,635 | 53,483 | 7,795 | 82,436 | 33,423 | 7 | 0 | 0 |
| late-random | 4,124 | 7,383 | 11,516 | 14,928 | 1,011 | 0 | 35,659 | 3,303 | 0 | 0 | 0 |
| early (both) | 79,646 | 7 | 1 | 6 | 1 | 0 | 17,297 | 35,366 | 26,998 | 0 | 0 |

- **Depth and turn never meet in natural play.**
  - Every row at Dlvl >= 6, except 9,335 champion rows, comes from a wizard-mode kit levelported deep before turn 2K.
  - Every row past T 10K is a champion game: 97% of them on DL 1-5, 77% on DL 1-2.
  - Natural play at DL 6+ is about 1.6% of the scored rows.
  - REPORT section 3's by-depth and by-turn differences are source differences, as it half-admits.
- **The kits are ascension kits.** All 391 local dumplogs are ascensions: every one has "hit points when you
  ascended" in its final line. So late-humankit is 391 Astral-Plane inventories (52-54 items, up to 8 artifacts)
  dropped onto DL 10-50 at turn about 0, not what players typically hold mid-game.
- **Human games fall into two clusters.**
  - 5 complete curses ascensions (6.5K-22.8K turns, 3 of them GDQ speedrun accounts).
  - 5 complete tty early deaths (1.9K-3.4K turns). The tty samples were chosen from candidates with 1,556-4,528 turns,
    480-2,352 s realtime and max depth 2-10 (data/sample_candidates.json). Only names guessable from the xlog
    starttime downloaded, so all are fresh single sessions.
- **What is missing.** There is no evaluated non-ascending game at DL 8-25 or T 5K-30K, human or engine, which is where
  "start later in the game" profiles come from.
- **Proposal.** Record natural deeper engine play (keylog_shim on a stronger checkpoint, groundtruth.md section 3;
  ask first: it is an eval run). Fetch NAO mid-game deaths (xlog maxlvl 8-25, turns 5K-30K) with dumplogs.

### 5. Containers, #call names and shops are not scored (major for the use case)
- **Containers hold most of a late inventory.** In the 391 dumplogs, a game has 48.8 container content lines and 38.0
  top-level items on average. The median game holds 56% of its item lines inside containers (eval/review1/cont.py).
- **Nothing scores them:**
  - score_turns.py never reads `contents`;
  - reconcile.py stores `containers` and never compares them;
  - the GT kits drop container contents and called names (groundtruth.md:299-301).
- **#call is absent from the ground truth.** 0 of 911 GT games ever hold a #called type. Grep for `"called":"` over
  every data/corpus JSONL. Human ends have them: caymanjim 4, ValkGDQ-01-15 3, TouGDQ 2, DaveT 1.
- **Shops are almost absent.** 5 of 911 GT games ever hold an unpaid item (`"unpaid":1`).
- So REPORT's inventory numbers cover the minority of a late human inventory. The naming and shop paths humans use
  most have no per-turn test.

### 6. Per-letter, per-row averages hide state-level failure (major)
- **Whole states are almost never exact.** From the same cells (cmd rows; `inv:state_exact` = every letter present
  with exact text and no field error):
  - without `i`: 2.5% of rows overall. late-humankit 0.0% of 115,866, mid-champion 0.7%, late-random 0.2%, early-masked
    9.8%, early-trainer 55.3%;
  - with `i`: 34.9% (mid-champion 16.6%);
  - exact letter set: 46.9% / 68.1%.
  - Start-state synthesis samples whole states, so this is the number to show next to "letters 98.8%".
- **Placeholders count as recalled letters.** "Letters recall 98.8%" counts the 12% placeholders (letter known, type
  unknown) as hits.
- **Rows are weighted by time.** One row per turn, so items that sit unchanged for thousands of turns dominate. The 100
  largest games (78 champion, 22 masked agent) give 64% of the scored rows.
- **Per event, the picture is worse.** From the lag table:
  - quantity changes are caught in the same row 28% of the time and 'superseded' 67%: the truth moved again before the
    tracker ever showed the new value, which is a miss, not lag;
  - identifications: 31.5% same row, 42% never;
  - letter removals: 59.5% same row.
- **Most property recall is free.** "Intrinsics knowable 99.8%" is 1.19M level-table property-rows, deterministic from
  role, race and XL, plus 372K "announced" rows. The second class is 100% by construction, since it is defined by the
  tracker's own catalogue (score_turns.py gain_events). Together they are 97% of the knowable rows.
  - Per event there are 571 announced outside gains and 38 silent ones. The silent ones are 0% same row and 63% never
    learned (lag:prop cells).
- **Proposal.** Headline per-event recall (changes caught within 1 / 10 turns, superseded counted as missed). Add
  whole-state exactness, and type-known recall with placeholders as misses. Drop the level-table and announced classes
  from "intrinsic recall", or report them as a sanity check only.

### 7. The corpus_inv calibration covers only single-page inventories (major)
- **Page 2 is never seen.** inject_i.py sends `i` then ESC, so page 2 never shows. The listing hook counts only
  listings whose pages were all seen (human_eval.py:57).
- **Counts in corpus_inv** (eval/review1/invpages.py):
  - mid games: 7,196 multi-page `i` views (page 1 only) against 664 single-page views;
  - late games: 694 against 174;
  - every multi-page view is left out of the calibration.
- **What the 5,878 listings are.** 3,998 come from 6 early masked games (mean 8.1 letters), 664 from champion games
  (mean 11.2). corpus_inv also has no late-humankit game.
- So the claims "listing letters equal truth at 100% of 5,878 listings" and "the listing check is a fair per-turn
  measure on human data" (REPORT section 2) hold only for small inventories.
- The "with `i`" column of REPORT section 3 is likewise small inventories plus page-1 resyncs.
- **Proposal.** Inject `i` and page through to the end (`>` or space until `(end)`). Include kit games.

### 8. One interface, one option set and one version in the ground truth; human coverage is thin where NAO is thick (major)
- **The ground truth is one configuration:**
  - interface and version: tty 24x80, NetHack 3.6.6;
  - identity and display: `name:Agent` (a short name, so status line 1 rarely overflows, unlike "StellaSchnella the
    Master Mind Flayer"), color, time, showexp;
  - behaviour options: runmode:teleport, !mention_walls, disclose off, no MSGTYPE, default menustyle and verbose, a
    fixed autopickup set.
- **Human games vary on every one of these:**
  - only 3 of the 10 human tty recordings are 24x80; the rest are 26x92 to 69x194;
  - 8 of the 9 local recordings are curses.
- **Versions.** 3.4.3 is about 54% of NAO xlog games but has 2 human games and 8 listings behind it; 3.6.0-3.6.4 have
  1-2 games each.
- **Curses has no per-turn ground truth.**
  - The perm_invent panel is full (cut) for 76-99% of frames in the 5 complete curses games: Stella 98.7%, TouGDQ
    98.8%, ValkGDQ-01-15 83.7%, WizGDQ 94.1%, aoei-03-14 75.9% (eval/review1/panelfull.py). So curses also leans on
    listings and inference, not a live full view.
  - On its own listing check, aoei-03-14 has 95.1% recall and 92.9% precision, and Stella 94.3% precision.
  - So "curses games are reliable at any turn" (section 7) is not supported.
- **Claims that rest on the local sample.**
  - "Most 3.6.2+ NAO games are curses" (section 1) generalizes from 8 recordings by 5 accounts.
  - "Humans rarely skip messages" (section 5 item 3) is unmeasured. frames.md section 0 found WizGDQ fight lines that
    never reached the screen (likely MSGTYPE=hide).
- **Restored sessions are untested.** All 18 human files start at T1, and the ground truth is single-session. NAO games
  past a few thousand turns usually span several ttyrecs, and a tty restore starts with no kit and no inventory.
- **Proposal.** Re-render existing GT games with display variants (optcheck.sh already proves several are
  state-neutral). Build path B (curses under a pty, groundtruth.md section 6) before trusting curses per-turn. Add
  3.4.3 human samples with dumplogs.

### 9. Human end-state checks sit right after a resync, and parts of them are trivial (minor)
- **tty end states are taken right after a listing** (eval/review1/lastlist.py):
  - Jughead's last `i` is on the final turn (T2312);
  - DaveT's is 74 turns before death, tmrykr's 139;
  - caymanjim's "last listing" is the disclosure (finding 1);
  - spiridion's comes from partial menus.
- **Curses end states** come from the panel plus frequent `i`: Stella has 257 listings, about one per 25 turns.
- So 140/140 and 219/219 measure parsing at a resync, not tracking far from one.
- **Trivial or answer-key-assisted parts:**
  - Status 86/86 and 89/89 compare the final status line with the dumplog's copy of the same line.
  - "BUC 112/112" and "enchantment 41/41" count only items where the tracker shows BUC or enchantment
    (reconcile.py:85, 92). They are precision, not coverage.
  - "Properties 79/80" is the `with_identities` number (reconcile.py:123-125). It adds extrinsics computed from the
    dumplog's identified items. The tracker alone gets 76/80: TouGDQ misses lifesaved and wwalking, ValkGDQ-01-15
    misses lifesaved, aoei-03-14 misses detect_monsters.
- **Inputs from the answer key.** human_eval.py:191 passes the dumplog's final identity as `hero`, and :216 passes the
  dumplog to track(). At scale, use the xlog's gender0/align0 and keep the dumplog out of the scored run.

### 10. The human listing check samples player-chosen moments, with small n (minor)
- tty has 79 plain listings in 9 games. Stratified by turns since the previous listing (eval/review1/listgap.py):
  - 100+ turns: 36 listings, letter recall 97.3%, text 95.3%, whole inventory exact 8 of 36;
  - first listings (turn-1 kit): 9 listings, recall 66.1%, text 35.1%.
- Players open `i` when they choose to, not at random. Report this as "accuracy at inventory checks", stratified by
  gap and with whole-inventory exactness, not as per-turn accuracy.

### 11. Idealised GT streams; the tracker is untested on harder streams (minor)
- **Timing is generated, not recorded.** gt/py/ttyrec_nao.py:7,31 draws a lognormal think gap clipped to >= 0.03 s
  per key, with bursts 0.05-0.5 ms apart. It was built so the frame layer's 5 ms settle rule gives exactly one frame
  per input wait.
- **What was checked.** The decoder, not the tracker, was checked on `--chunk --anim` and on 10-15% type-ahead.
- **What was not.** Tracker state on those variants, and on fast typists (the GDQ games run about 1.2 settled frames
  per turn), is unmeasured.
- Low risk, but cheap to run, since the variants already exist.

### 12. The late-kit family scores bookkeeping of an announced inventory, plus setup artifacts (minor)
- **The start is fully announced.** Every kit item is wished in wizard mode with a full `x - item.` line. Those rows
  are excluded from scoring but read by the tracker, so it starts from a fully announced 40-54-item inventory that no
  human game provides.
- **Setup is scored.** The following bulk wear and put-on keys are not wizard keys, so they are scored. REPORT section
  3 attributes the late BUC and enchantment of 61-74% to that setup.
- So this family measures maintenance of a known inventory plus a non-human setup burst, not reconstruction. Report
  it with the first N post-setup turns excluded.

## What would make the evaluation decision-grade

1. Fix the disclosure guard: both question texts, echoed answers, and attributes, conduct and vanquished windows.
   Freeze the dumplog-compared state at the first end message, and re-run human_eval.
2. Use a held-out GT set and held-out human games, with the tracker frozen first.
3. Headline per-event recall and whole-state exactness; count placeholders as type misses; count superseded as missed.
4. Add GT for the target regime: natural deeper play, containers, #call, shops, disclose on, display variants, paging
   `i`.
5. Add human mid-game deaths (non-ascensions, DL 8-25) with dumplogs, including restored multi-session games and 3.4.3.
