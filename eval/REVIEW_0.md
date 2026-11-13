# Tracker review 0: correctness of the message and prompt rules (2026-11-09)

Lens: message patterns the tracker mishandles, status parsing, and intrinsics it misses or invents. Everything below
was checked against the NetHack source (`file.c:N` is /puffertank/nle-stock/src, 3.6.6, unless a version is named)
and reproduced: synthetic tty streams in `eval/review0/probes.py`, real frames from the human games and the engine
ground truth (GT) corpus. `state.py:N` etc. are tracker/ in this directory. The tracker was not changed.

Tools left in `eval/review0/` (all read-only on the tracker):
- `probes.py`: 28 synthetic cases, each printing the source-true state next to the tracker's (`python -I eval/review0/probes.py`).
- `trace.py GAME`: every inventory change with the message, window or panel that caused it.
- `regress.py DIR NAME`: GT states where a letter was right at one command state and the tracker's own change made it
  wrong at the next. `gt_regressions_clean.json` is that list for all 911 corpus games (7,182 events).
- `disco_check.py DIR NAME`: every identification the tracker learns, checked against the game's object table.
  `gt_identifications.jsonl` is the result for the corpus.
- `rs_count.py`, `at.py` (tracker vs truth at a frame), `msgs.py` (messages and windows in a frame range).
- `ab_patch_p12.diff`: the two-line test patch used for the A/B in R1/R2 (not applied to tracker/).

## Summary

| id | severity | finding | size |
|---|---|---|---|
| R1 | blocker | `resolve_sel` never settles a selection with exactly one matching candidate, and never settles one for full-name texts | most eats, throws, `Call` prompts and dips stay unresolved; a 3-line fix moves GT text exact 70.0 -> 74.8%, quantity 79.8 -> 84.3% |
| R2 | blocker | the wield prompt wipes every weapon-tool (pick-axe, unicorn horn, grappling hook) to a class-less placeholder | 382 wipes in 9 of 18 human games; 1,247 clean GT regressions |
| R3 | major | `#adjust` (Moving/Swapping/Splitting/Merging/Collecting) never updates the source letter; a swap of two same-class items invents an identification | 91 adjust lines in 10 of 18 human games |
| R4 | major | a pick-up that merges into a quivered or alternate-weapon stack is read as a display of the whole stack when the count equals the old count or the old worn state differs | source + probes |
| R5 | major | a picked-up missile resolves every stale pending throw that listed its letter, wiping the stack | ch_g000051 F3160: truth 4 crude daggers, tracker 1 (19 pending uses) |
| R6 | major | `_learn_rename` learns identities from any letter whose base changed (letter reuse, polymorph dip, `#adjust`) | 29 of 104 such identifications wrong on agent games |
| R7 | major | tins: used up twice, giving up never restores, and `tin_consume`/`tin_discard` remove from a stale selection of any verb | ValkGDQ-01-26 F260 removes a bag; TouGDQ F147 a dart, F3112 a food ration |
| R8 | major | identification rules skip text-less candidates and stay armed for 8 messages across commands | 3 of 7 wrong message identifications on agent games; prayer heal identifies a quaffed potion |
| R9 | major | monster inventories ("The water nymph's possessions:") are upserted into the hero's inventory | 75 GT regressions; trigger seen in WizGDQ (Magicbane probe) |
| R10 | major | potion dips never use up the potion dipped into (water, holy/unholy water, polymorph) | every holy-water making/blessing |
| R11 | major | intrinsics invented: "You feel momentarily weakened." is mapped to FIXED_ABIL (it proves magic resistance); level tables re-add intrinsics the game removed | WizGDQ's one extra property; probes |
| R12 | major | theft/drop/put-in pick the first matching letter and ignore the count in the message | ch_g000852 F7023 |
| R13 | major | silent curses (rndcurse) and amnesia are never applied | WizGDQ has 3 curse-items casts; any mind flayer or scroll of amnesia |
| R14 | minor | catalogue entries whose effect is never executed: bag of holding explosion, welding, armor/weapon evaporation, forced weapon drop on polymorph, "and weapon", dragon scales | probes |
| R15 | minor | other mishandled messages (listed in section R15) | probes, source |
| R16 | minor | the notes say 3.4.3/3.6.0 echo the getobj answer; they do not | 0 of 323 prompts in the 9 tty samples |

GT A/B for R1 and R2 (911 corpus games, command-prompt rows, `eval/score_turns.py` unchanged; baseline reproduces
REPORT.md exactly):

| | baseline | R1 fix | R1 + R2 fix |
|---|---|---|---|
| letters recall / precision | 98.8 / 98.4 | 98.8 / 98.8 | 98.8 / 98.8 |
| text exact | 70.0 | 74.8 | 75.5 |
| placeholders | 12.0 | 9.8 | 9.0 |
| quantity | 79.8 | 84.3 | 85.1 |
| worn | 82.2 | 82.3 | 83.1 |
| rows with exact letter set | 46.9 | 53.6 | 53.7 |
| corpus_inv text / quantity / letter set | 91.8 / 95.8 / 68.1 | | 92.9 / 96.5 / 71.9 |

## R1 (blocker). `resolve_sel` only works for ties

`state.py:396-415`: the selection is set only inside `if len(hits) > 1 and xname:`; with one hit, or with any
`xname=False` caller, it returns None and nothing is applied.

- Callers that therefore never settle anything: `h_eat_name`/`h_finish_eating`/`h_stop_eating` with one matching
  food, `h_missile` with one matching missile, and every full-name caller: `h_call` ("Call a pink potion:"),
  `h_write_with`, the dip prompt (`state.py:778`), `h_buc_glow` dip branch, `h_multishot` ("You throw 2 daggers.").
- Counts (`rs_count.py`): 40 mid champion games: eat 892 unique hits unresolved vs 304 ties resolved; missiles 4,778
  vs 3,657; multishot 1,080 all unresolved. The 10 tty human games: eat 43 unique vs 2 ties; `Call` 20; dip 5.
- Effect: the use stays in `tr.pending` and every candidate gets `u`; the stack is never decremented. Pending entries
  are never dropped in tty games without `i`, which feeds R5.
- Probe R1: "e - 2 apples." / "What do you want to eat? [de or ?*]" / "This apple is delicious!" / "You finish
  eating the apple." -> tracker e = 2 apples, 1 pending (truth 1 apple).
- Fix: after the tie branch, `if len(hits) == 1: self.resolve_sel_letter(hits[0], how)`. This alone gives the
  "R1 fix" column above.

## R2 (blocker). Wield prompt wipes weapon-tools

`state.py:33` lists wield as class-complete for `)`, and `state.py:467` replaces any listed letter whose class is not
`)` by a placeholder. But wield lists weapon-tools: `wield_objs` = ALL_CLASSES, ALLOW_NONE, WEAPON_CLASS, TOOL_CLASS
(wield.c:247-249); getobj drops only non-weptools (invent.c:1531-1532). 3.4.3 is the same (invent.c:844/861).

- Human games (`trace.py`): 382 wipes in 9 of 18 games: wielded pick-axe 113, unicorn horn 120, alternate-weapon
  pick-axe 106. Examples: PR F1073 "What do you want to wield? [- aevDJ or ?*]" turns e (pick-axe) into a
  placeholder; spiridion-2018 F420 z "+0 pick-axe (weapon in hand)"; ValkGDQ-01-15 F5564 g "pick-axe".
- A wielded pick-axe loses its worn slot, so `weapon` is empty until a listing (tty) or the next panel (curses).
- GT: 579 text, 579 quantity and 89 worn regressions caused by `prompt-class:wield`.
- Fix: accept `(` items in the wield list without wiping them (the one-line change in `ab_patch_p12.diff`);
  better, check `is_weptool` from objdata.

## R3 (major). `#adjust` only updates the destination letter

doorganize prints only the moved stack (invent.c:4271) with "Moving:", "Swapping:" (the displaced stack goes to the
source letter, invent.c:4218), "Splitting:" (source keeps the rest), "Merging:"/"Collecting" (other stacks are merged
away, invent.c:4207) and "Splitting and merging:". `h_prinv` (state.py:898) treats all of them as a display of one
letter.

- Probes: swap f/g leaves the dagger at both letters and loses the potion; move duplicates; split leaves 5 + 2 darts
  (truth 3 + 2); collect leaves g.
- Swap of two same-class items also runs `_learn_rename` (R6): f "ruby potion" swapped with g "potion of healing"
  -> disco `ruby potion = potion of healing`, h (another ruby potion) renamed. Truth: nothing identified.
- Human: caymanjim F1063 "Swapping: w - a dagger named S." overwrites the potion at w; at F1064 the wield prompt then
  removes the stale duplicate at W. PR F1064 "Swapping: e - a pick-axe." overwrites the ring of teleport control.
  91 adjust lines in 10 of 18 human games.
- Fix: find the source letter (the other letter whose key equals the moved item, or the getobj candidate list), then
  swap/move/subtract/delete accordingly.

## R4 (major). Pick-up merges into quiver and alternate-weapon stacks

`state.py:909`: `if nw and (ow != nw or it['q'] == old['q']): pass` treats the line as a whole-stack display. Only
the wielded slot hides its suffix on a merge (objnam.c:1186 mrg_to_wielded); the quiver and alternate-weapon
suffixes are printed (objnam.c:1207, 1213), and addinv merges into the quiver first (invent.c:908). prinv then shows
the count picked up, not the stack.

- Probe: "e - 2 +0 daggers (at the ready)", fire one, pick it up ("e - a +0 dagger (at the ready).") -> tracker 1,
  truth 2. Same with "(alternate weapon; not wielded)".
- Also wrong when the tracker did not know the stack was quivered (`ow != nw`): the count resets to the picked-up
  count.
- Fix: decide display vs pick-up from context (a prompt, `)`/`x` pair, identify), never from the suffix.

## R5 (major). "Picked back" resolves every stale pending throw

`state.py:887-892`: for each pending throw/fire whose candidates include the picked-up letter, the use is applied to
that letter. With R1 the pending list grows without bound.

- ch_g000051 F3160 "k - a crude dagger.": 19 pending uses, 14 of them throws listing k; k goes 3 -> deleted -> 1.
  Truth 4. ch_g000638 F11087 "o - a crude dagger (at the ready).": 71 pending uses, 51 throws listing o; o goes
  3 -> 1, truth 4.
- Fix: resolve at most the newest pending throw (and only one per item picked up), and expire pending uses at the
  next prompt of the same verb.

## R6 (major). False identifications from letter reuse

`_learn_rename` (state.py:331-342) runs on every `set_item` whose base changed and learns `old appearance = new
name` if the class matches. A changed base at a letter does not mean the object was identified: the tracker missed
a removal and the letter was reused, the object was polymorphed (potion.c:1986-1987 prints the new object with
prinv), or `#adjust` swapped it in (R3).

- GT (`disco_check.py`): 29 of 104 such identifications on agent games are wrong, e.g. ch_g000008 F10080
  "J - 2 daggers." over a stale runed dagger -> `runed dagger = dagger` (truth elven dagger) and every runed dagger
  renamed; ch_g000107 F13612 `brown potion = potion of healing` (truth object detection); ch_g000436 F11615
  `scroll labeled STRC PRST SKRZ KRK = blank paper` (truth gold detection).
- Even fixed appearances are "learned" (runed dagger, crude dagger, broad pick, forked polearm): `by_desc` includes
  non-shuffled descriptions.
- Probe R6: dip g "ruby ring" into polymorph, "g - a ring of conflict." -> h renamed, `ruby ring = ring of conflict`.
- Fix: learn only when the new name is in `types_for(old appearance)` and the change came from an identifying context
  (listing after identify, prinv during identify, makeknown messages); otherwise treat it as a different object.

## R7 (major). Tins

- The eat answer already removes one item (`_after_answer`, state.py:815-822); "You consume ...", "You discard the open
  tin." and "It turns out to be empty." (`cops.py:105-108`, target `tin`) remove another. Source: the tin is used up
  once, at `use_up_tin` (eat.c:1427-1431). Probe: 3 tins -> tracker 1, truth 2.
- "You give up your attempt to open the tin." (eat.c:1445): the tin stays; the tracker keeps it removed (probe: 2,
  truth 3).
- `cops.py:106` takes `tr.sel['letter']` without checking that the selection is an eat, so a floor tin ("There is a
  tin here; eat it?") removes one of the last selected item of any verb:
  - ValkGDQ-2021-01-26 F260 "You consume boiled newt." removes w (bag);
  - TouGDQ F147 "You consume homemade jackal." takes a dart from a ("31 +2 darts" -> 30);
  - TouGDQ F3112 "You consume smoked kobold lord." takes a food ration from s.
- Conduct: `ate` is counted at the answer; a discarded or given-up tin does not break the food conduct.

## R8 (major). Identification rules

`ident.check` (ident.py:75-104):

- Text-less candidates are dropped (`ident.py:87`, `d is not None`), so when the used item is a kit template,
  placeholder or restored letter, the only text-bearing candidate is identified. All 3 cases on agent games are this:
  - bo_g000525 F95-96 "[defl]" + "You feel much better." -> `cyan potion = extra healing` (truth levitation; the
    Healer drank kit potion e, a text-less template);
  - ch_g000265 F1443-1444 "[iH]" (i restored, text-less) -> `purple-red potion = extra healing` (truth sleeping);
  - ch_g000220 F3953-3954 "[defrI]" -> `golden potion = extra healing` (truth hallucination).
  Fix: keep text-less candidates (any type of the prompt's class).
- The rule stays armed for 8 messages, across commands. pray.c:385 prints "You feel much better." (also pray.c:374
  "You feel better.", artifact.c:1462). Probe R9: quaff an unknown potion ("This tastes like water."), pray,
  "You feel much better." -> `pink potion = potion of extra healing`. Fix: only the first message(s) after the answer,
  and never after another command's prompt.
- Same stale-selection pattern elsewhere: `cursed_cant_remove` (cops.py:161) marks the selected item cursed. With one
  worn item T asks no prompt (do_wear.c), so "You can't.  It is cursed." lands on the last selection: probe R9b marks
  a quaffed potion stack cursed.

## R9 (major). Monster inventories read as the hero's

display_minventory titles its menu "The water nymph's possessions:" (or "armament"); `window_kind` (items.py:85-88)
returns `select` for a titled window with class headers, and `on_window` (state.py:610-612) upserts its rows.

- s109_0005 F1399-1402: "The magic-absorbing blade probes the water nymph!" ... window `'a', 'a potion of object
  detection'` -> the hero's a (+1 dagger) becomes a potion of object detection. 51 text + 21 worn + 3 quantity GT
  regressions from `menu:select`, all of this kind.
- Human trigger exists: WizGDQ F9792 "The magic-absorbing blade probes the owlbear!" (Magicbane, wands of probing).
- Fix: upsert only from windows whose title is a getobj/pick-up/identify/drop/put-in question about the hero's
  inventory; never from "...'s possessions:"/"armament:".

## R10 (major). Dipping never uses up the potion dipped into

The dip-into prompt is consumed without a selection (state.py:775-779; REPORT item 1 notes the `?` side). In dodip
the water potion is used up whenever H2Opotion_dip changed something (potion.c:1958-1959 -> poof, potion.c:2290
useup), and the polymorph potion when the object changed (potion.c:1986). "Interesting..." keeps it (potion.c:2287).

- Probe: "f - 2 uncursed potions of water", dip the pink potion into f, "Your pink potion dilutes." -> f still 2
  (truth 1). Making holy water by dipping water into holy water, blessing items, and polypiling all hit this.
- Fix: open a `dip into` selection on the second prompt (single candidate is common) and use it up on the
  glow/dilute/polymorph outcomes.

## R11 (major). Intrinsics invented

- "You feel momentarily weakened." is catalogued as proof of FIXED_ABIL (catalog `monster_spell_weaker_fixed`,
  spec_intrinsics.py:378). The source prints it when the weaken spell is blocked by Antimagic (mcastu.c:446-450; 3.4.3
  the same). WizGDQ F10268 T12038 ("The Wizard of Yendor casts a spell at you!") is exactly REPORT.md's one extra
  property (`fixed_abil`); the dumplog shows a worn cloak of magic resistance. The claim should be `antimagic`.
- Level tables re-add removed intrinsics. `Props.level` (props.py:124-149) recomputes the full table for the new XL
  and re-adds `exper`/`race` whenever XL changes. The game re-grants only abilities whose level lies in (old, new]
  (attrib.c adjabil). Removals that clear FROMEXPER: attrcurse (sit.c, "You feel cooler." etc.), stoning stage 5
  (timeout.c:124-125 HFast = 0), u_slow_down (mhitu.c:135-137), quantum mechanic (eat.c:1056). Probe R8: Valkyrie
  "You feel cooler." then "Welcome to experience level 2." -> cold_res back as `exper`; stoned at XL7 then XL8 ->
  `fast` back.
- Classification: "Gee!  All of a sudden, you can't see yourself." is `intrinsic_or_timed` but always stored as
  timed (props.py `op in ('timed', 'intrinsic_or_timed')`); a blessed potion of invisibility or a wand of make
  invisible zapped at self gives the permanent intrinsic.

## R12 (major). Theft, drop and put-in ignore the count

`h_stolen` (state.py:970-978), `h_drop` (state.py:949-963) and `h_put_in` (state.py:982-997) call `tr._pick(hits)`, which takes the
first matching letter. Theft always takes a whole stack (steal.c:467 doname after freeinv), so the count in the
message picks the stack.

- ch_g000852 F7023 "The water nymph stole 3 smoky potions.": candidates T (1), b (3), e (2) -> T removed; truth b.
- 141 present + 30 text/quantity GT regressions from `stolen`, 555 from `drop`.
- Worn armor and accessories cannot be dropped ("You cannot drop something you are wearing."), which would break
  some ties: bo_g000433 F3277 "You drop a +0 orcish helm." with j and k both "+0 orcish helm" in the tracker removes
  j; truth j is the worn one (the tracker had lost its worn state) and k went.
- Fix: rank hits by exact quantity, then by not-worn (drop/put-in), then by the next prompt's candidate list.

## R13 (major). Silent curses and amnesia

- rndcurse (sit.c:332) curses 1-6 random items with no message. Its triggers print: "You feel as if you need some
  help." (mcastu.c:434, 580; not in the catalogue at all), "A black glow surrounds you." (pray.c:719-721), "You notice
  a black glow surrounding you." (wizard.c:694-696), a cursed spellbook (spell.c:173, silent), the throne curse
  (sit.c:233). Only "You feel a malignant aura surround you." (Antimagic) is handled, as `buc_maybe_curse`. curse()
  keeps bknown, so known-uncursed items now display "cursed" while the tracker still says uncursed.
  WizGDQ F6741, F8263, F11104 are curse-items casts (each with MR); a hero without MR gets only the first line.
- "You feel like you need some help." (confused remove curse, read.c:1273-1277) randomizes BUC and clears bknown on
  worn items; catalogued with no effect.
- Amnesia: forget_objects (read.c:765-790, scroll via read.c:911; mind flayer "Your brain is eaten!" eat.c:513 then
  mhitu.c:1176) clears oc_name_known and called names, so identified items show their appearance again. The
  catalogue's `forget_discoveries` op (amnesia_1..4) is never executed (not in cops.IDS, no state.py handler);
  `brain_eaten` has no effect.
- Fix: flag BUC `u` on all items (or worn items) after these lines; after amnesia mark every identified or called item
  `u` and drop `disco` entries, since which 25% were forgotten is not shown.

## R14 (minor). Catalogue effects that never run

cops.IDS (cops.py:11-20) and the state.py handlers leave these catalogued effects unexecuted:

- `boh_explode` "As you put X inside, you are blasted by a magical explosion!" (pickup.c:2231): the bag and its
  contents are destroyed; probe R12 keeps both.
- `weld` "The long sword welds itself to your hand!" (wield.c:170): replaces the prinv, so the new weapon is never
  marked wielded or cursed, and the old one stays "(weapon in hand)".
- `enchant_armor_evap` "... for a while, then evaporates." (read.c:1091-1098) and `enchant_weapon_evap`
  (wield.c:809-813): the item stays worn or wielded, with its extrinsics.
- `drop_weapon_poly` "You find you must drop your weapon!" (polyself.c drop_weapon), and `break_armor_gloves`
  ignores "and weapon" in "You drop your gloves and weapon!".
- `dragon_scales_merge` (read.c:1109), `glib_swapweapon`, `cursed_slippery`, `ring_stuck`, `welded_msg`,
  `fountain_uncurse`, `erode_item_max`, `enchant_armor_conf`/`as_good_as_new` (erodeproof/erosion changes),
  `spell_book_explode` (spell.c: book used up without "crumbles to dust").
- The break_armor rules only fire within 3 frames of the polymorph line (cops.py:63). Each `--More--` is a frame, so a
  nohands form's 5th drop is missed: probe R11, "Your boots are pushed off your feet!" 5 frames later leaves speed
  boots worn and `fast` claimed.

## R15 (minor). Other mishandled messages

- "In what direction?" with no fresh getobj opens a `fire` selection on the quiver (state.py:740). Kick, open, close,
  #force and spell directions all ask it; a following monster missile ("The dagger misses the little dog.") removes
  one from the quiver (probe R10).
- Throw ties go to the larger stack (`resolve_sel` tie branch), and when the next throw prompt shows the other letter
  vanished, only that letter is removed; the wrong decrement stays. DaveT F2353-2357: y 2 -> 1, u removed by prompt;
  the `?` list at F2358 shows y = 2.
- Blindness: items picked up blind show no appearance ("f - a potion."); "You can see again." runs
  learn_unseen_invent (potion.c:350, invent.c:2383-2401), so the inventory silently becomes "pink potion". The tracker
  keeps "potion" and later "You drop a pink potion." is `remove_unmatched` (probe R13).
- "Your bag is empty." (pickup.c:2578 Ysimple_name2): `container_letter` only strips lowercase "your " (state.py:225),
  so `h_container_empty` never clears `in` (probe R13).
- Altar drops: the flash colour is hcolor(), random while hallucinating, and `h_altar` accepts only amber/black
  (state.py:1426), so the drop is missed (drop() prints no "You drop" on altars, do.c:658). Blind altar drops print
  nothing (do.c doaltarobj returns early). Dropping while levitating over an altar prints both "You drop X."
  (do.c:648) and the altar line (dothrow.c hitfloor), removing twice.
- Food that is not consumed: rotten food ending in "The world spins and goes dark." sets dont_start (eat.c
  rottenfood), and "Continue eating? [yn] (n) n" stops without "You stop eating"; both keep the item, which the
  tracker removed at the answer.
- Naming one object ("What do you want to name this dagger?", do_name.c) is not tracked; naming an elven dagger Sting
  or an elven broadsword Orcrist makes the artifact, whose extrinsics the tracker misses until a listing.
- A shopkeeper grabbing the pack (shk.c:4030-4033 "... grabs your backpack!") empties the inventory; not catalogued.
- Status: the alignment regex takes the first Lawful/Neutral/Chaotic/Unaligned token of both lines (status.py:51), so
  a player named e.g. "Chaotic" sets the wrong alignment.

## R16 (minor). The getobj answer is never echoed in 3.4.3

notes/state.md section 2.3 and section 5 say 3.4.3/3.6.0 echo the getobj answer and that this settles selections.
In 3.4.3 tty, getobj calls yn_function with no choice list, which takes `goto clean_up` before the echo
(src_versions/v343 win/tty/topl.c:357-360 vs 449-452). In the 9 tty samples (3.4.3-3.6.6), 0 of 323 getobj prompts
carry an answer. 3.4.3 games therefore rely on the same inference as 3.6.1+, and the `echo` path (state.py
`_set_sel` how=echo) is untested.

## Checked and found correct

- Theft messages (steal.c:116, 163, 467, 605) all reach `h_stolen`, including "She removed your chain and stole X.".
- Drop on an altar does not double count in the normal case (do.c:658 skips "You drop" on altars).
- "Interesting..." keeps the potion (potion.c:2287), as the tracker does.
- Read, drink, zap, eat and drop prompts list whole classes as VERB_CLASSES says (invent.c:1458-1632, beverages,
  zap_syms, readable with the fortune-cookie check at invent.c:1468, drop_types); throw lists gold and all weapons
  unless slinging (dothrow.c:23-27).
- Prompt-absent removals on the human games that looked wrong (eat removing a ring, throw removing a corpse) all
  came from a wrong class the tracker already held, not from the prompt rule.
- Hallucinatory intrinsic texts (eat.c:869-930) have no collisions with other sources in 3.4.3-3.6.6.
- Status: tty condition abbreviations match wintty.c:3672-3692; curses conditions match cursstat.c:2152-2158.

## Reproduce

```
cd /puffertank/experiments/nh-tracker-20261105
/puffertank/venv/bin/python -I eval/review0/probes.py
/puffertank/venv/bin/python eval/review0/trace.py /puffertank/experiments/nld-nao-route-20261006/recordings/PR-2020-10-24.03:48:31.ttyrec.bz2 | grep prompt-class
/puffertank/venv/bin/python eval/review0/regress.py data/corpus/mid ch_g000051 | grep '"l": "k"'
/puffertank/venv/bin/python eval/review0/at.py data/corpus/mid/ch_g000852.nao.ttyrec.bz2 7020 Tbe
```
The A/B: copy tracker/ and eval/score_turns.py into a scratch root, apply `eval/review0/ab_patch_p12.diff`, run
`score_turns.py --corpus <abs path>/data/corpus` (47 s on 24 cores).
