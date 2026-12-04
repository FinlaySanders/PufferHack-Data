# Trajectory and timeline formats

`build/phtrack DIR OUT TRACKER` writes a game's **trajectory**: the hero's state at every step, the file the start-state
library is built from. `phtrack DIR --timeline OUT` and `tracker/binding.py` give the **timeline** it is made from: one
row per turn as the tracker saw it, and a summary of the game. Both describe NetHack 3.6.6 and 3.6.7 games, tty or
curses.

## 1. Trajectory (schema 2)

A gzipped JSON-lines file. `tracker/trajectory.py` reads it: `read(path)` yields the game's fields, then
`(marks, state)` for every step, each state whole; `at(path, kind, value)` gives the state at one profile point.

**Line 1**: `schema` (2), the game's fields from its xlogfile line (`gameid`, `id`, `source`, `name`, `version`,
`role`, `race`, `gender0`, `align0`, `death`, `turns`, `maxlvl`, `deathlev`, `deathdnum`, `achieve`, `conduct`,
`points`, `starttime`, `endtime`) and `tracker`, the tracker's version (`track.py`: its commit).

**Each later line** is one step, a row of the timeline, holding only what changed since the line before: `turn`, `s`
(the recording session) and `f` (the frame in it) when they change, and each changed part of the state. A part is
replaced whole, except `stats`, which holds only the stats that changed (`null`: gone).

| part | what |
|---|---|
| `stats` | `st st_raw dx co in wi ch align hp hpmax pw pwmax ac xl exp gold depth dungeon hunger enc conds loc home` from the status lines (below), and `branch`, `special`, `lv` from the level classification (`levels.c`) |
| `exp_bounds` | without `exp` on the status line (no showexp): the least and most u.uexp can be at the shown `xl`, exper.c newuexp(xl - 1) .. newuexp(xl) - 1 (pluslvl caps a gain there, a potion sets the least, losexp the most), the most `null` at level 30; null with `exp` shown or polymorphed |
| `st_base` | ABASE(A_STR) on the `st_raw` scale: the last status line's St not hidden by gauntlets of power, less the worn rings of gain strength and Weak's loss (attrib.c acurr), carried while St shows their 25; null when no status line showed it since the recording began or play went unrecorded |
| `st_base_bounds` | its least and most while they differ (below: draws nothing showed under gauntlets of power); null when they meet |
| `inv` | the inventory, a list of items: `l`, `cls`, `q`, then the description's parts: `base` (the singular name, appearance or type), `otyp` (NLE's object number when the base names one type), `buc`, `spe`, `chg` (charges), `named`, `called`, `pre` (erosion, proofing, grease, poison, dilution words); `worn` (slots); `k`, `ul`, `ub`, `ut`, `ue`, `uq`, `uc`, `qu`, `cut` as in the timeline, `u` (the timeline's `ua`), `ur`, `uo`, `rot` and `uk`; for a container `in` (its contents, each item described the same way), `n_in`, `in_partial`, `in_seen` ([count the game showed, count listed, turn]); for an unidentified item the type it turns out to be: `id`, `id_otyp`, `id_src` (`item`: the end's identification of this item, `key`: of another item with the same name, `label`: the player's own name for it, `end`: the dump), `id_known` (1: the player's name for it already says that type) |
| `props` | `{p, status, spells, skills}`: properties with their sources (below), the countdowns, the spells known with the turns each is still known for, the skill levels |
| `conduct` | the conduct counters (below) |
| `disco` | appearance -> identified type, the identifications learned in play so far |
| `luck` | the Luck the messages account for (`ledger.c`), -10..10, less the day's adjustment (`luck_day`); `null` when it cannot be accounted |
| `luck_day` | the day's adjustment that `luck` leaves out: +1 in a session begun under a full moon, -1 on a Friday the 13th (u.uluck is their sum, within -10..10) |
| `moreluck` | the 3 a carried luck item adds or, cursed, takes (u.moreluck) as the ledger holds it: a luckstone or an artifact by its name, a gray stone under a name the hero gave it, or alone and unnamed when picked up on the Mines' End level or shown as a luck item before |
| `luck_bounds` | the ledger's two bounds on it while they differ, over the draws nothing showed (cannibalism's cost, a failed prayer too soon or too naughty, something heard to shatter, a throne's curse, a peaceful killed from afar, a gem or a corpse of unsure worth); null when they meet |
| `moreluck_bounds` | the two values `moreluck` may have while a curse that named nothing may have cursed the luck item, until the item is shown again, or while a lone unnamed gray stone not taken for a luckstone is carried |
| `nutrition` | u.uhunger as `ledger.c lg_hunger` counts it: NetHack's per-turn spending, meals, and the hunger status as the anchor |
| `nutrition_bounds` | the ledger's least and most for it while they differ, over the draws nothing showed (a Fast hero's bites, an unaware hero's turns, the item an eat prompt's unechoed answer took, what a drink gave) and narrowed by every status line before and after; null when they meet |
| `eaten` | the hero's partly eaten items by the same ledger, each `{base, let, left}`: what it is, its letter in the pack (absent when unknown) and the nutrition left on it (obj->oeaten) |
| `unrec` | turns not covered by any recording so far (sessions missing between those kept) |
| `ll` | the turn of the last full inventory listing |
| `record`, `record_bounds`, `prayer`, `anger` | the alignment record, the ledger's two bounds on it while they differ (null when they meet: nothing the screen left untold could have moved it), the prayer timeout and the god's anger (`ledger.c`) |
| `prayer_drawn` | whether the timeout holds a draw nothing showed (rnz after a prayer or a gift, a wish's addition): `prayer` is then the likeliest value, and counted exactly otherwise |
| `prayer_bounds` | the least and most the timeout may be while they differ: each draw since it was last known exactly at its extremes (rnd.c rnz at the hero's level's cap), one off each turn; null when they meet |
| `prayer_draws` | those draws, oldest first, `[kind, turn, a, b]` (ledger.c PrayOp): `set` a, `rnz` set to rnz(a) at cap b, `addrnz`, `add` a, `addrange` one of a..b, `sub` one of a..b (at least 1 left), `maybe_rnz` (a prayer whose end nothing showed: kept or set rnz(a)); `library.py sample` replays them |
| `anger_bounds` | the least and most the god's anger (`anger`, u.ugangr) may be while they differ: a failed prayer too soon (+1) or too naughty (none) by a timeout drawn in secret |
| `genocided` | the species genocided by this step; a lower bound when `conduct.open` has `genocides` |
| `lycn` | while the hero has lycanthropy: its species, `true` when no message named one (`props.c`, carried through prayers by `ledger.c`) |
| `pet` | the pets with the hero (`pets.c`): `species` (`null` when no message has named the starting pet and the role does not fix it), `name`, `seen` (the turn it was last named) and `sure` (a message named it as the hero's own; the starting pet is not sure until one does) |

**Profile points.** A step where the hero first reaches something carries `marks`, a list of `[kind, value]`:
`maxdepth` (a new deepest level, one mark per level), `level` (`branch:depth`, first arrival), `branch`, `special`
(a special level, as `levels.c` names it), `xl` (each new experience level), `turn` (1000, 2000, 5000, 10000, 20000,
30000, 50000, 100000) and `end` (the last step). A marked step also carries `health`, how far to trust its state:
`stale` (turns since the last full listing, `null` with none), `bag_shown` and `bag_mis` (the containers' item counts
the game showed, and how far the tracked contents are from them), and `flags`: `no listing`, `bag count` (more than
20% off), `god angry`, `alignment unsettled`.

## 2. Timeline

**`header`**: `interface` (`tty` or `curses`), `rows` and `cols` (terminal size), `version`, `hero` (`role`, `race`,
`gender`, `align`, from the welcome message or the caller), `frames` (settled frames), `sessions` (the sessions
kept, for a game of several).

**`rows`**: a row is written each time the status line's `T:` changes. It describes the state at the end of that
turn: after every event of every settled frame before the first frame showing the next turn. Several game turns can
pass between two frames (searching, running), so rows are keyed by the turn values that were shown, not by every
integer. Games without the `time` option (`T:` never shown) get one row per frame where the inventory or the status
changed, with `turn: null`.

| key | always | meaning |
|---|---|---|
| `type` | yes | `turn` |
| `turn` | yes | the `T:` value |
| `s`, `f` | yes | the recording session and its last settled frame of that turn |
| `t` | yes | that frame's time, microseconds (ttyrec timestamps, server UTC) |
| `stats` | yes | the bottom lines: `st` (display string), `st_raw` (3..125; 18/xx = 18+xx, 18/** = 118, 19..25 = 119..125), `dx co in wi ch`, `align` (`Lawful`...), `hp hpmax pw pwmax ac`, `xl` and `exp` (with showexp) or `hd` (polymorphed), `score` (showscore; absent while status line 1 is cut at the last column and the digits shown cannot be the whole score, never a stale value), `loc` (`Dlvl:N`, `Home N`, `Fort Ludios`, `Astral Plane`...), `depth` (Dlvl), `home` (quest level), `dungeon` (`main`/`quest`/`ludios`/`endgame`), `gold`, `hunger`, `enc`, `conds` (`Blind`, `Conf`, `Stun`, `Hallu`, `Lev`, `Fly`, `Ride`, `Stone`, `Slime`, `Strngl`, `FoodPois`, `TermIll`, `Deaf`), `title` |
| `inv` | when the inventory changed | the whole inventory, a list of items (below) |
| `invq` | when only the doubts on it changed | the same, under a key the ledgers do not read |
| `props` | when the property set changed | `{"p": {prop: [sources]}, "status": {...}, "form": ..., "lycanthropy": "wererat"}` (the species a message named, else `true`; below), and `st_base`, `st_base_bounds` (the trajectory's own parts) |
| `conduct` | when it changed | counters of conduct-breaking events seen, and `open`: those that are lower bounds (below) |
| `disco`, `called` | with `conduct` when knowledge changed | appearance -> identified type learned during play; appearance -> name the player gave it |
| `ll` | for a bundle | the turn of the last full inventory listing |
| `log` | when there is one | diagnostics: `use_unknown`, `remove_unmatched`, `partly_eaten` |

### Inventory items

| key | meaning |
|---|---|
| `l` | inventory letter (`$` is gold, kept equal to the status line's `$:`) |
| `t` | the item as the game shows it, without the article: `2 uncursed +0 daggers (alternate weapon; not wielded)`; `null` for a letter known to exist whose description was never seen (`k: placeholder`) |
| `c` | object class symbol `)[="(%!?+/$*`0_` when known |
| `q` | quantity |
| `w` | worn/wielded slots: `weapon`, `swapweapon`, `quiver`, `body`, `cloak`, `helmet`, `gloves`, `boots`, `shield`, `shirt`, `armor` (worn armor of unknown category), `amulet`, `left_ring`, `right_ring`, `blindfold`, `ball` |
| `k` | how the current description was obtained (`template` also marks a class-only letter that most starting kits of the role and race fill, flagged `u`; it may be absent): `seen` (inventory menu or curses side panel), `seen-cut` (panel row cut at the panel width, completed from the object table and the earlier row), `line` (an `x - item.` message line), `line+` (a pick-up merged into a stack: the count is the sum), `msg` (changed by a message: worn/unworn, erosion, BUC glow, ...), `renamed` (an identification renamed it), `ac-inferred` (armor enchantment from the AC change on wearing, do_wear.c), `inferred` (worn state from the next prompt's candidate list), `template` (role starting kit, `nethack/kits.json`), `placeholder`, `predicted` (a split-off stack whose letter follows invent.c assigninvlet), `restored` (an earlier removal undone by a later candidate list), `status` (gold) |
| `u` | 1: one of the doubts below is set, or the item has not been shown since a restored session began (what the ledgers read: a luck item may have left unseen, ledger.c carried) |
| `ua` | 1: every field may have changed without a visible message: play no recording holds before a restored session (its first turn later than the last one shown), a kit letter known by its class only or a kit text whose draws vary (u_init.c ini_inv), an item a later prompt listed again after a removal (`restored`) |
| `ul` | 1: the letter is a prediction (invent.c assigninvlet: a partly eaten piece split off, the stack an #adjust swap displaced); the item may be at another letter |
| `ub` | 1: only its BUC may have changed unseen: rndcurse (sit.c), a remove curse whose scroll's BUC is unknown or read confused (read.c seffects), an enchantment that blesses or uncurses by the scroll's own BUC, water diluted twice |
| `ut` | 1: only its type or look may have changed unseen: forget_objects (read.c), a look learnt silently on sight back (invent.c learn_unseen_invent), a scroll or book faded (trap.c water_damage), a mixture the screen did not name |
| `ue` | 1: only its enchantment may have changed unseen: an enchantment whose amount is drawn or applied to one not known (read.c, wield.c chwepon) |
| `uq` | [least, most]: only its count may have changed unseen, between these (0: maybe gone): uses whose letter the screen never showed take up to their count from each candidate (invent.c useup, splitobj), a throw charged to a guess among stacks (the one charged may have kept them), "Some of your" destroyed (zap.c destroy_item: 2 to all but one) |
| `ur` | 1: what a partly eaten piece has left (eat.c consume_oeaten) is in doubt: (trajectory) found partly eaten, one an eat prompt's unechoed answer may have been (a stop leaves one of the alike eaten into; a single whole one until a listing shows it), a stop whose bites stay open, or one the ledger holds no piece for; (timeline) a single item a stop with an unechoed answer may have eaten into. A stack's piece splits off (eat.c touchfood), so a stack left whole doubts only its count (`uq`) |
| `uo` | (trajectory only) 1: whether the piece went rotten is in doubt (eat.c rottenfood sets orotten, kept in oeroded, only when the world spins): one no piece is known for, found partly eaten and not eaten since with no "Blecch!", a "Blecch!" whose end was not seen, a candidate of an unechoed answer the world spun on (a single whole one until a listing shows it), or one of a name whose pieces the ledger cannot tell apart and that differ. Never on food that cannot rot (eat.c nonrotting_corpse, nonrotting_food, fortune cookies) |
| `rot` | (trajectory only) 1: the piece went rotten: the world spun as the hero began on it (eat.c doeat, eatcorpse) |
| `uk` | (trajectory only) 1: whether the hero knows the piece's proofing is in doubt: the stacks it may have split from (mkobj.c splitobj copies rknown, and bknown with it, so the piece's BUC word picks among them) differ |
| `uc` | 1: only its charge count may have changed unseen: a zap, engraving or apply whose letter the screen never showed may have spent one of it (`items.c spend_charge`); cleared when that use is settled, its effect rules the item out, or the item is shown again |
| `ug` | the unseen events behind its `ub`, `uc` or `uq`, while that flag stands: `[id, kind, turn, a, b]` (track.h Doubt); the items sharing an id are its candidates. Kinds: 0 a curse (sit.c rndcurse; a: the non-gold items carried then), 1 a charge spent by one candidate, 2 one charged to a guess (a: the letter guessed), 3 a use of a items from one candidate, 4 one charged to a guess (b: the letter guessed). `library.py sample` draws them |
| `qu` | 1: the count is a guess (random starting count); it is never taken below 1 |
| `cut` | 1: the panel row was cut |
| `rk` | 1: the hero knows whether the item is erodeproof though its text names no proofing (a starting-kit item, u_init.c; an identified one; a weapon showing its enchantment). The flag stays with the letter while the same item is shown there. On a partly eaten piece (trajectory) it is the stack's it split from, where those its BUC word picks agree |
| `idd` | 1: the item is a kit object or was identified (invent.c fully_identify_obj): the enchantment, charges or contents are known even where the text shows none (eggs) |
| `load` | 1: a lone gray stone lifted as only a loadstone is (pickup.c lift_object: the load rose with no question); it stays while the same item is shown there |
| `id` | the true type, added after the game from the dumplog's identified inventory (`reconcile.c rc_annotate`): an appearance or "called" name maps to the type it had in this game |
| `in` | container contents seen (put in / take out messages, "Contents of" windows), descriptions without articles |
| `in_partial` | 1: `in` is known to be incomplete (contents never listed, or the "containing N items" count differs) |
| `in_seen` | [the count the game last showed ("containing N items"), the count listed then, that turn] |
| `nest` | the containers put inside this one with their own contents: `{position in in: {"in": [...], "nest": {...}}}`, to any depth |

`binding.doname(t)` gives the item-name grammar's reading of a description (`doname.c`): `parse` (`quan`, `buc`, `spe`,
`eros1`/`eros2` with their words, `proof`, `greased`, `poisoned`, `partly_eaten`, `diluted`, `empty`, `lock`, `base`
(xname), `called`, `named`, `contains`, `recharged`/`charges`, `lit`, `price_kind`/`price`, `sfx`, `worn`), its
rendering, singular and plural, and `types`, the object types the base can be (one for an identified name, the whole
shuffled group for an appearance, o_init.c).

### Properties

`props.p` maps a property name (prop.h names in lower case: `fire_res`, `see_invis`, `telepat`, `fast`,
`reflecting`, `antimagic`, `levitation`, `blinded`, ...) to its sources:

| source | meaning |
|---|---|
| `exper` / `race` | role or race level table (attrib.c, `catalog_meta.json level_intrinsics`) at the current `xl` |
| `outside` | a gain message: corpse (eat.c givit), prayer gift, wand of speed monster, crowning, fountain, throne, starting kit (Knight jumping, u_init.c:709)... |
| `proof` | a message that shows the property is held (a resisted ray, a teleport-control prompt); when unidentified equipment was worn at the time, it lapses at the next equipment change |
| `enlight` | listed in an enlightenment window, not otherwise explained (same lapse rule) |
| `item:<l>` | worn armor/accessory `<l>` whose identified type has this property (objects.c oc_oprop) |
| `artifact:<l>` | artifact `<l>` wielded/worn or carried (artilist.h) |
| `form` | the polymorph form (status title while `HD:` shows) has it (polyself.c set_uasmon, monst.c flags) |
| `status` | shown on the status line (`Blind`, `Conf`, `Lev`, `Fly`, ...) |
| `timed` | a timed effect announced by a message (potion of speed, invisibility) |

`props.status` holds countdowns announced by messages (`stoned`, `slimed`, `strangled`, `sick`, ... with the turn
they started); `props.form` is the polymorph form while the status line shows `HD:`. `props.fumble` maps the letter of
worn gloves or boots that may be a fumbling kind to -1 when a fumble since they went on was theirs alone, else to the
turns ended on a step in them since then or the last fumble, in tens (`library.py draw_unknown` weighs their type by it).
`props.unsure` maps a property the recording leaves undecided (held or not) to the last turn it may still be held: a
timed one past the least its causes give, or monster detection after a cast that may have been detect monsters
(`docs/tracker.md` 2.3); after play no recording holds, `"*"` (the turn it ended) stands for every property not held, and
`props.since` lists those a text or a proof has shown since. `props.unsure_timed` maps a property held for certain by
another source to the last turn a timeout of it the screen did not show may run (a juice of no known type: see invisible's).
The scoreboard counts these apart (`property held: unsure`, `properties: unsure`; `property timed: unsure` takes
`unsure_timed` too), as it does what an item of a type the hero did not know gives or takes (`: drawn`, the start's draw,
also where wearing the drawn type made it known in the start, do_wear.c); the rest is `: settled`. A property the built
start holds only from a level table is the tracker's claim (ph_build grants the tables at the level and cannot take one
away, as sit.c attrcurse does).
An item's fields go to `item (unsure)` rows only where its own flags doubt them (`scoreboard.py doubts`); `item (unsure):
quantity: bounds hold` checks `uq`. Food keeps whether it went rotten in the erosion field (obj.h orotten), compared as `item: rotten (food)` against the
tracker's `rot` (ph_build sets no orotten: objnam.c readobjnam gives food no erosion). `item: weight` is split into the settled row, `(type drawn)` (a type the hero does not
know whose look's types weigh differently: o_init.c shuffles looks, not weights), `(contents unknown)` (a container never
listed in full) and the unsure row; `enc` into `settled`, `polymorphed form` (the status line shows `HD:`: hack.c
weight_cap by the form, and no start is polymorphed) and `unsure or drawn weights` (the weights' bounds reach another
level of hack.c calc_capacity).
`bag stack` rows pair each true container stack with a tracked one of its type (a corpse, egg or tin by its name), then
of the same name (the player's fruit), then of no known type by class, the same count and blessed/cursed first; a BUC
the hero does not know (`null`) fits any. A stack in a container the
tracker never listed, or listed only in part (`in_partial`), goes to `bag stack (partial list)`: mkobj.c mkbox_cnts
drew what a found container holds, and nothing shows it until it is opened.
`props.ends` maps a timed condition to the turn the recording shows it ending: the first later status line of the
session without it, the first later message that ends it, or vomiting's countdown texts (`library.py status_lines`
takes the time left from it).
Extrinsics of unidentified worn items are not listed (the player cannot know them); the end-of-game comparison adds
them from the true types (`reconcile.props.with_identities`).

### Conduct counters

`wishes` (one per wish prompt run, zap.c makewish), `prayers` ("You begin praying"), `ate` (meals started: eat prompts
answered, floor meals accepted, tins eaten; a resumed meal is not counted again, eat.c doeat), `unvegan`, `unvegetarian`,
`read`, `literate`, `gnostic`, `kills`, `weaphit`, `polyself`, `polypiles`, `genocides`, `engraved_elbereth`,
`artifact_wishes` (not filled yet): what the screen showed, counted as the game counts it (docs/tracker.md 2.4).
`open` lists the counters that may have grown unseen, which are then lower bounds: every counter after play no
recording holds (a first recording after turn 1, a session after a gap in the turns), `polypiles` after a zap of a
wand that may be polymorph (zap.c bhito changes the objects in the beam's path, which no message tells). `bounds`
gives `[lo, hi]` for `unvegan` and `unvegetarian` while a meal whose item no line showed holds a guess (what most
candidates would break).

**`summary`**

| key | meaning |
|---|---|
| `hero`, `turns` (rows), `final_turn`, `final_stats`, `final_inv`, `final_props` | the end of the recordings |
| `conduct`, `disco`, `called`, `spells` | knowledge at the end (`spells`: spell menu rows and learned spells) |
| `final_identified`, `final_contents` | the inventory and container listings shown at the end-of-game disclosure, if shown; never applied to the state |
| `final_attributes` | properties parsed from the end-of-game attributes window, if shown; never applied to the state |
| `luck_obs` | what the messages showed of Luck and the alignment record, for the ledgers |
| `end_f` | frame of the first end-of-game message (death, a disclosure question); the state is frozen after that frame, whose status lines still count; a later turn with no disclosure question undoes it (the text of a fortune's "You die...") |
| `disco_doubt` | identifications that an amnesia event (scroll, mind flayer) may have erased |
| `messages`, `windows`, `panels` | frame-layer counts |
| `reconcile` | with a dump: the comparison with it (below) |

`reconcile` (`reconcile.c`):
- `complete`: the recordings reach the dump's move count (otherwise they are part of a longer game and the comparison
  describes how far the state moved after them);
- `status`: fields compared and how many are equal;
- `inventory`: counts of letters in both, `missing`/`extra` letters, `type` (same, appearance, called, partial,
  mismatch, placeholder), `quan_equal`, `buc_shown`/`buc_equal`, `spe_shown`/`spe_equal`, `worn_equal`, with the
  disagreements;
- `identities`: appearance -> true type, from the letters present in both;
- `true_names`: letter -> identified description at the end;
- `containers`: the dump's container listings;
- `props`: the dump's Final Attributes and Final Status properties against the tracker's (only properties
  enlightenment can report), plain and `with_identities`;
- `conduct`: the dump's conduct lines, the tracker's counters, and `wishes` as (tracker, dump).

## 3. Object numbers

`nethack/objdata.json` `otyp` is the objects.c index with MAIL defined (stock 3.6.6 unixconf.h): from the scroll of
mail (otyp 339) on, it is one higher than NLE's (NLE is built without MAIL, 453 objects; blank paper is 339 there).
Every object also carries `nle_otyp` (None for the scroll of mail), and `nethack/nle_objects.json` maps identified
names to NLE otyps (`by_name`); the item-name grammar does the lookup for a display base that names one type (the
trajectory's `otyp`). Start-state synthesis must go through these, by name, never through `otyp` (nethack/tools/build_nle_otyp.py).
