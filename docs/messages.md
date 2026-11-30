# The message catalogue

The messages and screens that change or reveal the hero's inventory, stats and intrinsics, as the tracker reads them:
for each, its source location, its text, a regex and the state update. This note also lists what the game never says,
which messages need context, and which texts collide. Line references `file.c:N` are to NetHack 3.6.6.

## 0. Files

| file | what |
|---|---|
| `nethack/catalog/{inventory,identify,stats,intrinsics,sync}.py` | the hand-written catalogue: each entry's id, category, event, format, fields, regex, source, determinism, effect and note |
| `nethack/catalog.json` | the built catalogue (568 entries): what the tracker's tables are generated from (`tracker/gen_rx.py`) |
| `nethack/catalog_meta.json` | schema, wrapper prefixes, item-name grammar, status tokens, getobj verbs, enlightenment phrase map and line patterns, role and race level-intrinsic tables (parsed from `attrib.c`) |
| `nethack/raw/msgs_<version>.json` | every pline-family call, every question `safe_qbuf` composes, and every string literal, with file, line and function, for 3.6.6, 3.6.7 and the NLE tree (8.2K calls and 19.6K literals in 3.6.6) |
| `docs/catalogue.md`, `docs/properties.md` | every entry with its message, source, determinism and versions; an index by property of the gain, loss and "proves held" messages |

To change the catalogue: edit `nethack/catalog/*.py`, run `nethack/tools/build_catalog.py` (and
`nethack/tools/make_meta.py SRC` for the meta block), then regenerate the C tables and the appendices (`make gen`).

## 1. How the catalogue was built and checked

1. `nethack/tools/extract_msgs.py` walks every `src/*.c` with a small C tokenizer. It records the format string of each
   call to pline, You, Your, You_feel, You_cant, You_hear, You_see, pline_The, There, Norep, verbalize, custompline,
   yn_function/ynq/getlin, Sprintf/Strcpy/Strcat, add_menu, putstr and enl_msg/you_are/you_have, with the wrapper prefix
   (pline.c:296-430), the enclosing function and the line; ternary alternatives become separate records. A
   `safe_qbuf(buf, prefix, suffix, obj, ...)` call is recorded as the question it asks, prefix + the object's name +
   suffix, each piece a literal or a buffer filled earlier in the function (shk.c:1624 `%s for %ld %s.  Pay?`). It
   also records every string literal, which catches table-driven text such as `destroy_strings[]`, `stoned_texts[]`
   and the `attrib.c` ability tables.
2. Each catalogue entry gives the message as printed: wrapper prefix plus format, e.g. `You feel a momentary chill.`.
   `build_catalog.py` then:
   - locates it in the 3.6.6 source: 507 entries match a source format exactly, 25 a literal (formats passed as
     arguments, e.g. to hold_another_object), 12 a chunk, and 24 rely on a hand-given file:line for composed texts
     (status lines, menus, timeout tables). An entry whose source is given as `3.6.7:file:line` is a message only 3.6.7
     prints, located in 3.6.7's tree;
   - records whether that exact format exists in 3.6.6 and in 3.6.7 (`versions`), and whether the entry's regex
     matches that version's text (`versions_regex`; null when the check is inconclusive).
3. Regexes are generated from the format (`%s` lazy group, `%d`/`%ld` integer, `%c` one character); composed or
   ambiguous texts get hand-written ones. Every generated regex is tested against a sample built from its own format.
4. The catalogue was run against real data (`docs/validation.md`). Over-general regexes found that way were narrowed,
   and missing messages added.

Entry fields: `id, cat, event, scope (message|prompt|window|status), regex, fields, fmt, src, src_func, located, det,
silent, effect, note, versions, versions_regex[, alts]`. Categories: inventory 192, intrinsic 141, identify 84, stat
68, sync 35, shop 24, attribute 13, spell 11. Determinism: 465 entries are `det` (the message alone fixes the effect),
85 are `ctx` (they need tracker context, usually the selected letter or the prior slot state), and 18 are `amb` (the
effect is not fully determined even with context).

## 2. The inventory line `x - item.`: added count vs total (most important rule)

`prinv()` (invent.c:2440-2447) prints `"<prefix> x - <doname>."` via `xprname()`
(invent.c:2459-2491). When the caller passes a non-zero `quan`, xprname temporarily sets
`obj->quan = quan` (invent.c:2469-2472). So the count printed depends on the caller:

| caller | count shown | where |
|---|---|---|
| pickup_object (`,`, autopickup) | count just picked up | pickup.c:1548 |
| out_container (#loot / apply bag, take out) | count taken out | pickup.c:2340 |
| hold_another_object (wishes, mail, catches, steals, created items) | count of the new object | invent.c:1043 |
| ready_weapon, doswapweapon, quiver (`w`, `x`, `Q`) | whole stack | wield.c:191, 341, 500 |
| ring/amulet put on, touchstone ID, polymorph dip, foocubus ring | whole stack | do_wear.c:2061, apply.c:2417, potion.c:1987, mhitu.c:2553 |
| identify (scroll/spell), `)` and `"` commands, #adjust | whole stack | invent.c:2286, 3732-3734, 3825, 4271-4273 |

Stock NLE confirms it. In a wizard-mode Tourist, dropping 2 of 36 darts left 34; `,` then
printed `a - 2 +2 darts (at the ready).` while the stack went back to 36.

Tracker rule: in a pickup/take-out/hold context, if slot x already holds the same object (doname
minus count and worn suffix), add n to it; otherwise set the slot. In every other context, set
the slot from the line, which also carries the latest BUC, enchantment, erosion and "called"
knowledge. Prefixes are listed in `nethack/catalog/inventory.py` (`ITEM_PREFIXES`): the load prefixes
(pickup.c:65-66, 2340), "You find old loot:", "You ready:", the #adjust verbs
(invent.c:4184-4235), "You catch:", and "You steal: " (whose trailing space gives a double space).

## 3. Which item did the player act on? Prompts and the missing echo

Most use-up messages do not name the item. Examples: "As you read the scroll, it disappears.",
"You finish your dressing maneuver.", quaff effects, zap effects. The item is the letter
answered at the `getobj` prompt `What do you want to <verb>? [<letters> or ?*]`
(invent.c:1654-1670). `catalog_meta.getobj_verbs` maps the verbs to actions.

**The answer letter is not on screen.** tty_yn_function only rewrites the `toplines` buffer used
by ^P history and the dump (win/tty/topl.c:526-529: "addtopl(rtmp); -- rewrite toplines
instead"). The recordings agree: none of the 11,974 getobj prompt lines decoded from 9 local
games (1 tty, 8 curses) shows an answer key after the brackets. The dump's "Latest messages" does
keep the answer (`What do you want to use or apply? [fgkm-oruBGINYZ or ?*] u`). So the tracker
infers the letter from:
1. a follow-up message that names the item. Examples: "You drop X.", "You were wearing X.",
   "You finish eating X.", prinv after w/Q/P, the theft/destroy names, "You put X into Y.";
2. the candidate set in the prompt brackets. One candidate settles it; the brackets also show
   which slots hold eligible items;
3. the next inventory display: the curses perm_invent panel (visible in 99.3-100% of curses
   frames, see `docs/inputs.md`), an `i` menu, or a pick-up/drop menu row marked `+`;
4. the count prompt `Count: N` (cmd.c:5765), which is visible and gives split counts.

Floor items offered first show `There is <item> here; eat it? [ynq] (n)` (eat.c:3159-3165). Here,
too, the answer is only implied by what follows.

## 4. Inventory changes: what to read

The categories and their key entries are below. All are in Appendix A with file:line.

- **Add**: inv_line in a pickup context; `You snatch X!` (apply.c:2848); wish
  (`For what do you wish?` zap.c:5298, then prinv); dragon/artifact/sacrifice gifts land on the
  floor (`An object appears at your feet!` pray.c:757).
- **Remove by name** (doname, so the count is included):
  - `You drop X.` (do.c:648/659). Silent when the verbose option is off. On an altar it is
    replaced by `There is a <amber|black> flash as X hits the altar.` / `X lands on the altar.`
    (do.c:286/292), which also reveals BUC unless blind.
  - `You put X into Y.` (pickup.c:2264).
  - Theft: `<mon> stole X.` (steal.c:467, and the "removed your chain and" variant), `<mon> steals X!` (steal.c:163/605), `Your purse feels lighter.` for gold
    (steal.c:134; the amount comes from the $ field).
  - `You throw/shoot N <items>.` for volleys only (dothrow.c:174). N is an upper bound. **Single
    throws and fires are silent.**
- **Remove by xname or class** (ambiguous when stacks share a name):
  - destroy_item: `<Your|One of your|Some of your|Both of your|All of your> <xname>
    <freezes and shatters|boils and explodes|catches fire and burns|turns to dust and
    vanishes|breaks apart and explodes>!` (zap.c:4912-4922). "Some" means 1<n<N with n unknown.
  - Erosion destroy `Your X rusts away!` (trap.c erode_obj), hatching and revival from the pack
    (timeout.c:897/900, apply.c:2153/2156, do.c:1814/1816), candles consumed (timeout.c:1346),
    potion of oil burnt away (timeout.c:1189).
- **Worn and wielded state**:
  - `You are now wearing X.` (do_wear.c:79; xname, verbose only) or `You finish your dressing
    maneuver.` (do_wear.c:2035; not named).
  - `You were wearing X.` (do_wear.c:62), `You finish taking off your X.`.
  - prinv lines with `(weapon in hand)`, `(at the ready)`, `(on left hand)` and so on;
    `You are empty handed.`; slippery fingers (do_wear.c:2167-2229).
  - Armour destroyed or dropped by polymorph (polyself.c:898-995) and by destroy armor
    (do_wear.c:2714-2751).
- **Modified in place**:
  - Erosion `Your X rusts[| further| completely]!`, `... looks completely rusty.`, and
    `Somehow, your X is not affected by the oxidation.`, which means erodeproof (rknown) or a
    lucky blessed save.
  - Enchantment: armour `Your X glows silver for a moment/while.` (read.c:1125), weapon
    `Your X glows blue ...` (wield.c:820), evaporation (read.c:1091, wield.c:809), disenchanter
    `Your X seems less effective.` (mhitu.c:1682).
  - Water damage `Your X dilutes/fades.` (trap.c water_damage), grease, charging (read.c:419-636).
  - Wand charges: zapping costs one charge silently (zappable zap.c:2135-2142). The charge
    count is only visible once known, as `(0:N)`. `You wrest one last charge...` marks zero
    charges, and `<wand> turns to dust.` marks the wand gone.
- **Consumption tied to the selected letter**:
  - read (`As you read the scroll, it disappears.` read.c:387; `You read the scroll.` for fire
    or cursed remove curse; blank paper is not used up);
  - quaff (always useup, potion.c:585);
  - eat (`You finish eating X.` eat.c:466; an interrupted meal leaves the item partly eaten,
    `You stop eating X.` via allmain.c:538 with occtxt from eat.c:1779);
  - spellbooks (`You add "x" to your repertoire.` spell.c:417; `The spellbook crumbles to
    dust!` spell.c:564);
  - amulet of life saving (`Your medallion begins to glow!` end.c:1173).
- **Gold**: the status line `$:N` (botl.c:120-125) is authoritative for carried gold.
  `$ - N gold pieces.` is the count picked up.
- **Shops**: price quotes (shk.c:2694-2722) give the per-unit price, which is the basis of price
  identification. Buying and selling go through shk_names_obj (shk.c:2552-2584). When the
  shopkeeper identifies a non-magic item, the text becomes `X; you bought it for N gold
  pieces.`. The sell offer prompt is at shk.c:3253, and unpaid items carry
  `(unpaid, N zorkmids)`.

## 5. Identification and true identity

The tracker sees what the player sees. Unidentified items are named by appearance ("scroll
labeled FOO", "pink potion", "wand called poly"). How knowledge enters:

- makeknown is silent. The next display shows the new name.
- `Call a <thing>:` (do_name.c:1483) appears when the game did not identify a used item. The
  typed name shows later as `called X`.
- Identify (`What would you like to identify first?` invent.c:2301, then prinv), shopkeepers
  naming items, the touchstone (apply.c:2405-2475), and engrave-ID:
  - definite: digging, fire and lightning print `This <wand> is a wand of digging!` and similar
    (engrave.c:750-790);
  - hints: `The bugs on the floor stop moving!` (sleep or death), `The engraving on the floor vanishes!`
    (cancellation, teleportation, make invisible, cold on a burned engraving), `The floor is riddled by bullet holes!`
    (magic missile), plus the verbs `burn into` / `engrave in`.
- BUC reveals:
  - altar flash (do.c:286/292);
  - welding (wield.c:170, 875);
  - `You can't.  It is cursed.` (do_wear.c:1569);
  - food `This X is terrible!` = cursed (eat.c:1883);
  - holy and unholy water: amber/brown = became uncursed, `light blue aura` = blessed,
    `black aura` = cursed (potion.c:1240-1279);
  - prayer `Your X softly glows amber.` (pray.c:1137) and fountain `The water glows for a
    moment.` (fountain.c:427).
  - Silent BUC changes: rndcurse (`You feel a malignant aura surround you.` sit.c:337), remove
    curse (`You feel like someone is helping you.` read.c:1273, no bknown), the fountain curse
    branch (fountain.c:418, no message), and cursed armour from enchant armor.
- Full-state displays (scope `window`): inventory menus (`x - item`, or `x) item` in curses
  menus and the perm_invent panel), the discoveries window (`\`, o_init.c:428-460, each
  discovered type with its appearance: `* potion of healing (pink)`), the spell menu (`+`,
  spell.c:1655-1665), #enhance (weapon.c:1250), and `^X`.
- **True identity comes from the dump.** At the end of the game the dump's `Inventory:` section
  is fully identified. The dump has no discoveries section, so an item's identity before the end
  is known only through the discoveries window, if shown, or through later display names.

Item-name grammar: `catalog_meta.item_grammar` follows doname_base, objnam.c (count/article,
empty, BUC, lock state, greased, poisoned, erosion words, proofing, ±N, partly eaten, called and
named, the suffixes in parentheses, and the charges `(r:n)`).

## 6. Stats

- **Status lines** are authoritative and change every turn:
  - line 1 (botl.c:60-92): `Name the Title  St:x Dx Co In Wi Ch  Align [S:score]`;
  - line 2 (botl.c:96-200): `Dlvl/Home/Fort Ludios/<plane> $ HP(max) Pw(max) AC Xp:L/exp |
    Exp:L | HD:n  T:  conditions`.
  - `botl1`/`botl2` in catalog.json accept the tty layout and the curses layout (`[Name the
    Title   ]`, double spaces, `Xp:L` without points, score without `S:`). The
    abbreviations (Ston, Fpois, Brd, ...) are listed in `catalog_meta.status_tokens`
    (wintty.c:3675-3692).
  - On the 9 local ttyrecs they parse 855/882 distinct line-1 rows and 51,131/51,710 line-2 rows
    (98.9%). Every failure inspected was a menu or prompt drawn over the status row.
  - While polymorphed, the title is the monster name and `HD:` replaces Xp.
- **Attribute messages** confirm and explain the changes:
  - `You feel [very] strong|smart|wise|agile|tough|charismatic!` and the minus words
    weak/stupid/foolish/clumsy/fragile/repulsive (attrib.c:11-16, 187);
  - exercise `You must have been exercising diligently.` / `You haven't been ...`
    (attrib.c:517-524, 599);
  - `Your innate X has improved.`, `You're already as strong as you can get.`;
  - spinach, brain food, mind flayer `Your brain is eaten!`, foocubus effects (mhitu.c:2612-2679),
    potion/prayer/unicorn-horn restores.
- **Level**: `Welcome [back ]to experience level N.` (exper.c:312) and
  `Goodbye|Fare thee well|Sayonara|Aloha|Farvel level N.` (exper.c:215, role.c Goodbye). Level
  changes run adjabil, which prints the level intrinsics (§7).
- **Hidden stats with only hints**:
  - Luck: `You glimpse a four-leaf clover at your feet.` (pray.c:1782), `You murderer!` -2,
    unicorn `You feel guilty...` -5, throne `You feel your luck is changing.`. The dump and
    enlightenment line `You were extremely lucky.` and `Good luck did not time out` give the
    final state.
  - Alignment record: `You feel guilty.`, `You feel like a hypocrite.`, priest
    donation lines, and the conversion `You have a sudden sense of a new direction.`.
  - Prayer timeout and god anger: `You feel that Mitra is displeased.` (pray.c:930),
    `You have a hopeful feeling.`, `You feel the power of X increase.` (pray.c:1649).
  - Divine protection: `"Thy devotion has been rewarded."` (priest.c:625; 3.6.7: `"Thou hast
    been rewarded for thy devotion."`) and the prayer gift
    `"...gift of my protection!"`. AC on the status line moves with it.

## 7. Intrinsics and extrinsics

Appendix B lists every gain, loss and proof message by property. The main sources:

- **Corpses** (givit, eat.c:835-935): fire `You feel a momentary chill.`, sleep `You feel wide
  awake.`, cold `You feel full of hot air.`, disintegration `You feel very firm.`, shock `Your
  health currently feels amplified!`, poison `You feel [especially ]healthy.`, teleportitis
  `You feel very jumpy.`, teleport control `You feel in control of yourself.`, telepathy `You
  feel a strange mental acuity.`. Each has a hallucination variant.
  - A message means a NEW intrinsic. No message means the roll failed or the intrinsic was
    already held FROMOUTSIDE.
  - cpostfx (eat.c:944-1155): stalker `You feel hidden!` (INVIS+SEE_INVIS), quantum mechanic
    toggles FAST, chameleon polymorph, disenchanter (attrcurse), mind flayer Int, giants Str.
    **Lycanthropy from eating a were corpse is silent** (eat.c:1149); from a bite it is
    `You feel feverish.` (mhitu.c:1314).
- **Role/race level abilities** (attrib.c:22-104, adjabil attrib.c:940-966):
  - Gain is `You feel <word>!`, and loss on level drain is `You feel <lose|less word>!`. The full
    tables, parsed from source, are in `catalog_meta.level_intrinsics`.
  - **Level-1 intrinsics are silent.** The tracker must seed them from role and race at turn 1:
    Arc stealth+fast, Bar poison res, Mon fast+sleep res+see invisible, Val cold res+stealth,
    Sam fast, Ran searching, Rog stealth, Hea poison res, orc poison res, infravision for the
    non-human races.
- **attrcurse** (gremlin at night, disenchanter corpse, throne; sit.c:400-490): `You feel
  warmer.` (fire), `less jumpy.`, `a little sick!` (poison), `Your senses fail!` (telepathy),
  `cooler.` (cold), `paranoid.` (invisibility), `You thought you saw something!` (see invisible),
  `slower.`, `clumsy.` (stealth), `vulnerable.` (protection), `less attractive.` (aggravate).
  Nothing is printed when the chosen intrinsic was not held.
- **Speed**:
  - permanent: wand of speed monster at self `You speed up.` / `Your quickness feels more
    natural.` (zap.c:2405-2415), prayer `gift of Speed`;
  - temporary: potion/spell `You are suddenly moving [much ]faster.` (potion.c:945; temporary
    only in 3.6);
  - loss: `You slow down.` (mhitu.c:131-138).
- **Prayer/crowning**: `"...thus I grant thee the gift of Telepathy|Speed|Stealth|my
  protection!"` (pray.c:1149-1174). Crowning (`I crown thee...` and the other two lines,
  pray.c:799-813) silently grants see invisible and fire/cold/shock/sleep/poison resistance.
- **Worn items** (extrinsics): the property follows from the equipment state the tracker already
  keeps, once the item is identified. On-wear feedback:
  - speed boots `You feel yourself speed up.`, elven boots/cloak `You walk very quietly.`;
  - displacement (do_wear.c:151), levitation `You start to float in the air!` (trap.c:2891);
  - helm of opposite alignment `Your mind oscillates briefly.` + autocurse (do_wear.c:411-432);
  - amulet of strangulation `It constricts your throat!`, change `You are suddenly very
    feminine!`, invisibility (do_wear.c:306-371, 937, 1051-1058).
- **Polymorph**: `You turn into a X!` / `You feel like a new X!` (polyself.c:658), `You return
  to human form!` (polyself.c:1084), newman `You feel like a new man!` (polyself.c:367). The
  control prompt `Become what kind of monster? [type the name]` (polyself.c:423) proves
  POLYMORPH_CONTROL.
- **Proofs** that a property is held from any source (scope `message`, effect `has_property`):
  - resisted rays `You don't feel hot!`/`cold.`/`sleepy.`, `You are not disintegrated.`,
    `The missiles bounce off!` (zap.c zhitu 3770-3880);
  - `The fire doesn't feel hot!`, `You seem unaffected by the poison.`, `You feel a slight
    illness.` (sick res, mhitu.c:821);
  - teleport control prompts `Where do you want to be teleported?` (teleport.c:519) and `To what
    level do you want to teleport?` (teleport.c:801).
- **Timed statuses**:
  - stoning, sliming, strangling and vomiting countdowns (timeout.c:101-308 tables), sickness
    `You feel deathly sick.` / `You feel cured.  What a relief!` (potion.c:131-149);
  - blindness, confusion, stun, hallucination, deafness, levitation (potion.c:60-440,
    timeout.c:560-700). The status line mirrors most of them (Stone Slime Strngl FoodPois
    TermIll Blind Deaf Stun Conf Hallu Lev Fly Ride).
- **Enlightenment** gives the full property state at one moment. `You feel
  self-knowledgeable...` (potion.c:723, zap.c:2185, fountain.c:267) is followed by `Current
  Attributes:` lines (cmd.c:2620-2990), and the dump has `Final Attributes:` in the past
  tense.
  - The attribute lines map to a property or a known kind (luck, alignment, god anger,
    survival) through `catalog_meta.enlightenment` and `enlightenment_patterns`; all 9,906
    lines of 391 NAO dumps did (`docs/validation.md`).
  - Enlightenment does not separate intrinsic from extrinsic outside wizard/explore mode.
    Separating them needs the equipment state.

## 8. Silent changes and colliding texts

**Silent** (the state changes with no message):
- single throws and fires;
- wand charge use;
- engrave charge use;
- quaff, read and zap use-up are named only by the prompt (and the letter is not visible, §3);
- the `verbose` option off: drop, take-off and wear messages vanish (do.c:647/658,
  do_wear.c:61/70);
- level-1 role/race intrinsics;
- lycanthropy from eating;
- givit repeats;
- attrcurse picking an intrinsic that is not held;
- crowning intrinsics (only the crowning line);
- rndcurse and remove-curse subsets;
- the fountain curse;
- makeknown;
- amnesia's forgetting (the message is printed, the forgotten set is random);
- gold loss to a leprechaun (amount only on the status line);
- `Some of your X ...` counts;
- pets and monsters picking up floor items (not inventory);
- shop items becoming yours (`You stole N zorkmids worth of merchandise.`);
- blind-only verb changes (no glow colours);
- hallucination, which randomises colours (hcolor) and monster names.

**Same or similar text, different meaning**:
- `Your X glows blue for a moment.` is enchant weapon (wield.c:820) or scroll of charging
  (read.c:439). The black glow on a helm is either the HoOA/dunce-cap autocurse
  (do_wear.c:427) or cursed charging.
- `You feel weak.` is hunger (eat.c:3061); `You feel weak!` is Str loss (attrib.c:187).
- `You feel clumsy.` is lost stealth (sit.c:467); `You feel clumsy!` is Dex loss.
- `You feel healthy.` is poison res from a corpse; `You feel healthy!` is the Monk XL3 ability.
- `You feel warmer.` / `You feel cooler.` (attrcurse) vs `You feel warmer!` / `cooler!`
  (level-drain loss of Monk/Priest fire or Monk cold res). Same property, different source.
- `Nothing happens.` / `Nothing seems to happen.` / `You feel better.` are generic, with many
  sources.
- `You feel a strange sensation.` is take_gold with no gold (sit.c:26), as well as other uses.
- `%s is locked.` also matches doors.
- `You hear ...` is suppressed while Deaf (pline.c:375-388).
- `You feel ...` becomes `You dream that you feel ...` while Unaware (pline.c:321-331).

## 9. 3.6.6 and 3.6.7

The two sources differ in 9 message formats and 10 literals (`nethack/raw/msgs_3.6.6.json` against
`msgs_3.6.7.json`). One matters to the tracker: the priest's protection line, `"Thy devotion has been rewarded."` in
3.6.6 and `"Thou hast been rewarded for thy devotion."` in 3.6.7 (priest.c:625); the catalogue has both
(`priest_protection`, `priest_protection_367`), and NAO's 3.6.6 builds print the 3.6.7 line (`docs/inputs.md`
section 6). The rest are internal: 3.6.7 caps very long names in `called` texts
and inventory rows (`%.*s`, objnam.c:430, invent.c:2491), and builds the priced inventory row (`menu_row_cost`) from
a suffix, printing the same text. Of the 568 entries, 541 have their exact format in both versions.

## 10. Open issues

1. Some `amb` cases need probabilistic state: `Some of your X` counts, rndcurse subsets, multishot counts and
   engrave-ID candidate sets. The tracker flags the items (`u`) rather than guess.
2. Hallucination and blindness change many texts. Colour-based reveals (altar flashes, glows) are not yet gated on the
   status line's Hallu and Blind flags.
3. Curses-specific texts (cursmesg and cursdial wording of menus and prompts) were not audited; only the shared core
   messages are catalogued.
4. Combat, monster and level-feeling messages are out of scope by design; `nethack/raw/` lists them with file and line.
