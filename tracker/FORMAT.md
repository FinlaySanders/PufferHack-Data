# Tracker timeline format (schema 1)

`tracker.state.track(path, dumplog=None, hero=None, version=None)` turns one ttyrec (tty or curses, NetHack
3.4.3-3.6.6) into a `Timeline`; `Timeline.write(out.jsonl[.gz])` writes it as JSON lines:

1. one `game` line (header);
2. one `turn` line per turn change, in order;
3. one `summary` line.

`tracker.state.load(path)` reads a file back and returns `(header, rows, summary)`. Every row it returns has the
full `inv` and `props` (carried forward from the last row that had them). Write and read with
`python -m tracker.state FILE --out OUT.jsonl.gz [--dumplog DUMPLOG]`.

## 1. `game` line

| key | meaning |
|---|---|
| `schema` | 1 |
| `source` | the ttyrec path |
| `interface` | `tty` or `curses` (frame layer, tracker/notes/frames.md) |
| `rows`, `cols` | terminal size |
| `version` | the NetHack version the caller passed (default 3.6.6); it selects the 3.4.3 level-intrinsic tables |
| `hero` | `role`, `race`, `gender`, `align`, from the welcome message (allmain.c:688-689) or the caller's `hero=` (xlog/dumplog) |
| `frames` | settled frames in the file |

## 2. `turn` lines

A row is written each time the status line's `T:` changes. It describes the state at the end of that turn: after
every event of every settled frame before the first frame showing the next turn. Several game turns can pass
between two frames (searching, running), so rows are keyed by the turn values that were shown, not by every
integer. Games without the `time` option (`T:` never shown) get one row per frame where the inventory or the
status changed, with `turn: null`.

| key | always | meaning |
|---|---|---|
| `turn` | yes | the `T:` value |
| `f` | yes | the last settled frame of that turn (index in `tracker.frames.process` / `tracker.ttyrec.decode` order) |
| `t` | yes | that frame's time, microseconds (ttyrec timestamps, server UTC) |
| `stats` | yes | the bottom lines (`tracker/status.py`): `st` (display string), `st_raw` (3..125; 18/xx = 18+xx, 18/** = 118, 19..25 = 119..125), `dx co in wi ch`, `align` (`Lawful`...), `hp hpmax pw pwmax ac`, `xl` and `exp` (with showexp) or `hd` (polymorphed), `score` (showscore; absent while status line 1 is cut at the last column and the digits shown cannot be the whole score, never a stale value), `loc` (`Dlvl:N`, `Home N`, `Fort Ludios`, `Astral Plane`...), `depth` (Dlvl), `home` (quest level), `dungeon` (`main`/`quest`/`ludios`/`endgame`), `gold`, `hunger`, `enc`, `conds` (`Blind`, `Conf`, `Stun`, `Hallu`, `Lev`, `Fly`, `Ride`, `Stone`, `Slime`, `Strngl`, `FoodPois`, `TermIll`, `Deaf`), `title` |
| `inv` | when the inventory changed | the whole inventory, a list of items (below) |
| `props` | when the property set changed | `{"p": {prop: [sources]}, "status": {...}, "form": ..., "lycanthropy": true}` (below) |
| `conduct` | when it changed | counters of conduct-breaking events seen (below) |
| `disco`, `called` | with `conduct` when knowledge changed | appearance -> identified type learned during play; appearance -> name the player gave it |
| `log` | when there is one | diagnostics: `use_unknown`, `remove_unmatched`, `partly_eaten` |

### Inventory items

| key | meaning |
|---|---|
| `l` | inventory letter (`$` is gold, kept equal to the status line's `$:`) |
| `t` | the item as the game shows it, without the article: `2 uncursed +0 daggers (alternate weapon; not wielded)`; `null` for a letter known to exist whose description was never seen (`k: placeholder`) |
| `c` | object class symbol `)[="(%!?+/$*`0_` when known |
| `q` | quantity |
| `w` | worn/wielded slots: `weapon`, `swapweapon`, `quiver`, `body`, `cloak`, `helmet`, `gloves`, `boots`, `shield`, `shirt`, `armor` (worn armor of unknown category), `amulet`, `left_ring`, `right_ring`, `blindfold`, `ball` |
| `k` | how the current description was obtained (`template` also marks a class-only letter that most starting kits of the role and race fill, flagged `u`; it may be absent): `seen` (inventory menu or curses side panel), `seen-cut` (panel row cut at the panel width, completed from the object table and the earlier row), `line` (an `x - item.` message line), `line+` (a pick-up merged into a stack: the count is the sum), `msg` (changed by a message: worn/unworn, erosion, BUC glow, ...), `renamed` (an identification renamed it), `ac-inferred` (armor enchantment from the AC change on wearing, do_wear.c), `inferred` (worn state from the next prompt's candidate list), `template` (role starting kit, `tracker/kits.json`), `placeholder`, `predicted` (a split-off stack whose letter follows invent.c assigninvlet), `restored` (an earlier removal undone by a later candidate list), `status` (gold) |
| `u` | 1: the item may have changed without a visible message (an unresolved use, a random starting count, ...) |
| `qu` | 1: the count is a guess (random starting count); it is never taken below 1 |
| `cut` | 1: the panel row was cut |
| `id` | the true type, added after the game from the dumplog's identified inventory (`tracker/reconcile.py annotate`): an appearance or "called" name maps to the type it had in this game |
| `in` | container contents seen (put in / take out messages, "Contents of" windows), descriptions without articles |
| `in_partial` | 1: `in` is known to be incomplete (contents never listed, or the "containing N items" count differs) |

`tracker.doname.parse(t)` splits a description into fields: `quan`, `buc`, `spe`, `eros1`/`eros2` (+`_word`),
`proof`, `greased`, `poisoned`, `partly_eaten`, `diluted`, `empty`, `lock`, `base` (xname), `called`, `named`, `contains`,
`recharged`/`charges`, `lit`, `price_kind`/`price`, `sfx` (the parenthesised suffixes) and `worn`.
`tracker.doname.types_for(base)` lists the object types a base can be (one for an identified name, the whole
shuffled group for an appearance, o_init.c).

### Properties

`props.p` maps a property name (prop.h names in lower case: `fire_res`, `see_invis`, `telepat`, `fast`,
`reflecting`, `antimagic`, `levitation`, `blinded`, ...) to its sources:

| source | meaning |
|---|---|
| `exper` / `race` | role or race level table (attrib.c, `catalog_meta.json level_intrinsics_*`) at the current `xl` |
| `outside` | a gain message: corpse (eat.c givit), prayer gift, wand of speed monster, crowning, fountain, throne, starting kit (Knight jumping, u_init.c:709)... |
| `proof` | a message that shows the property is held (a resisted ray, a teleport-control prompt); when unidentified equipment was worn at the time, it lapses at the next equipment change |
| `enlight` | listed in an enlightenment window, not otherwise explained (same lapse rule) |
| `item:<l>` | worn armor/accessory `<l>` whose identified type has this property (objects.c oc_oprop) |
| `artifact:<l>` | artifact `<l>` wielded/worn or carried (artilist.h) |
| `form` | the polymorph form (status title while `HD:` shows) has it (polyself.c set_uasmon, monst.c flags) |
| `status` | shown on the status line (`Blind`, `Conf`, `Lev`, `Fly`, ...) |
| `timed` | a timed effect announced by a message (potion of speed, invisibility) |

`props.status` holds countdowns announced by messages (`stoned`, `slimed`, `strangled`, `sick`, ... with the turn
they started); `props.form` is the polymorph form while the status line shows `HD:`.
Extrinsics of unidentified worn items are not listed (the player cannot know them); with `id` set,
`tracker.props.extrinsics_of(inv)` gives them.

### Conduct counters

`wishes` (one per wish prompt run, zap.c makewish), `prayers` ("You begin praying"), `ate` (meals started: eat prompts
answered, floor meals accepted, tins eaten; a resumed meal is not counted again, eat.c doeat),
`read`, `polyself`, `genocides`, `engraved_elbereth`, `artifact_wishes` (not filled yet). They count what was seen,
so they are lower bounds when messages were missed.

## 3. `summary` line

| key | meaning |
|---|---|
| `hero`, `turns` (rows), `final_turn`, `final_stats`, `final_inv`, `final_props` | the end of the file |
| `conduct`, `disco`, `called`, `spells` | knowledge at the end (`spells`: spell menu rows and learned spells) |
| `final_identified` | the inventory listing shown at the end-of-game disclosure (DYWYPI), if shown; never applied to the state |
| `final_attributes` | properties parsed from the end-of-game attributes window, if shown; never applied to the state |
| `end_f` | frame of the first end-of-game message (death, a disclosure question); the state is frozen from there |
| `disco_doubt` | identifications that an amnesia event (scroll, mind flayer) may have erased |
| `messages`, `windows`, `panels` | frame-layer counts |
| `sec` | `frames` (frame layer) and `state` (this layer) seconds |
| `reconcile` | with `dumplog=`: the comparison with the dumplog (below) |
| `annotated_items` | how many row items got an `id` |

`reconcile` (`tracker/reconcile.py`):
- `complete`: the file reaches the dumplog's move count (otherwise the file is one session of a longer game and the
  comparison describes how far the state moved after it);
- `status`: fields compared, equal, and the differing ones;
- `inventory`: counts of letters in both, `missing`/`extra` letters, `type` (same, appearance, called, partial,
  mismatch, placeholder), `quan_equal`, `buc_shown`/`buc_equal`, `spe_shown`/`spe_equal`, `worn_equal`, with
  examples of each disagreement;
- `identities`: appearance -> true type, from the letters present in both;
- `true_names`: letter -> identified description at the end;
- `props`: dumplog Final Attributes + Final Status properties vs the tracker's (only properties enlightenment can
  report), plain and `with_identities`;
- `conduct`: the dumplog's conduct lines, the tracker counters, and `wishes` as (tracker, dumplog).

## 4. Sizes and speed

- Rows: 1 per shown turn value (0.2-0.7 per game turn). Files: 18-330 KB gzipped for the 9 local NAO games
  (1-22K turns); inventory snapshots are written only when the inventory text changes.
- Speed (one core): the state layer adds 8-44 us per settled frame to the frame layer's 24-95 us
  (measured by the first evaluation harness, in the history at 16777d3).

## 5. Object numbers

`tracker/objdata.json` `otyp` is the objects.c index with MAIL defined (stock 3.6.6 unixconf.h): from the scroll of
mail (otyp 339) on, it is one higher than NLE's (NLE is built without MAIL, 453 objects; blank paper is 339 there).
Every object also carries `nle_otyp` (None for the scroll of mail), and `tracker/nle_objects.json` maps identified
names to NLE otyps (`by_name`); `tracker.doname.nle_otyp(base)` does the lookup for a display base that names one
type. Start-state synthesis must go through these, by name, never through `otyp` (tracker/tools/build_nle_otyp.py).
