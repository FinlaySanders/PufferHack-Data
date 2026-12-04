# How the tracker works

The tracker (`tracker/`) turns the recordings of a game into the hero's state at every turn. It sees only what the
player's terminal showed (`docs/inputs.md`), never the keys, so anything decided by an unseen key is inferred, and the
inference is flagged. Line references `file.c:N` are to NetHack 3.6.6.

```
recording -> vt.c (terminal emulator) -> frames.c (frames, messages, windows, panels, status, levels)
          -> track.c + rules (the state, one row a turn) -> levels.c, reconcile.c, ledger.c -> snap.c (trajectory)
```

## 1. Frames (`vt.c`, `frames.c`)

The emulator replays the records; a frame is the screen when it settles (the last record before a gap of at least
5 ms). Two additions to a plain emulator make the frame layer exact:

- **Touch planes.** For every row, the emulator records the lowest and highest column written or erased, and the lines
  scrolled through the row, since the previous frame. They decide whether a tty message page is new or the same, and
  let unchanged regions be skipped: the status, popups and the panel are re-read only when their cells were written.
- **Eviction capture.** The message cells are watched (tty rows 0-2, or the curses message window), and the emulator
  snapshots the screen just before text written since the last frame is destroyed. A player typing ahead skips the
  settled frame of many screens; their messages are recovered from these snapshots. tty snapshots are taken when the
  row is restarted at column 0 or a fresh cell is overwritten or erased (a per-cell bitmap keeps them consistent:
  whole old pages, never a half-written new one); curses snapshots only before scrolls, where ncurses' state is
  consistent.

From the frames, the frame layer reads:

- **Status** (both interfaces): the bottom lines are found by `HP:` with `St:`/`Dx:` one or two rows above (three for
  `statuslines:3`, wintty.c:3709-3717) and parsed by label, so spacing, hitpointbar brackets and highlighting need no
  special handling. Conditions, hunger and encumbrance accept the three tty shrink levels (wintty.c:3672-3694) and
  the curses `+` cuts (cursstat.c:1081-1087). `Home N` is the quest level, kept as `home`, not a depth. A line that
  reaches the window edge may have been cut there (tty writes at most CO-1 columns, wintty.c:2714): its last token is
  dropped when it could be partial (`S:83` for `S:8300`), or completed when only one condition, hunger or encumbrance
  word begins with it (`Satiat`). When a menu covers part of the bottom lines, only the text left of the menu is read
  and the reading is marked partial; a line-drawing cell (a window's border) is read as a blank. Hunger, encumbrance
  and the conditions follow the line's last field (botl.c bot2), so a partial reading, or one that shows none of `T:`,
  `Xp:`, `HD:` or `AC:`, leaves them as they were.
- **tty message line.** A page is row 0; it continues onto rows 1-3 only when the next word could not have fitted
  (update_topl breaks at the last space before CO-1, topl.c:283-296) or after a hard wrap. A trailing `--More--`
  (topl.c:212-221) sets `more`, and so does a trailing `>>`: curses with a one-line message window and no borders
  draws its More prompt there (cursmesg.c curses_block). A page is new when row 0 was written from column 0 since the
  previous frame, because redotoplin homes the cursor: the only way to see that `This door is locked.` was printed
  again. Writes past column 0 extend the page: a two-space append adds messages (topl.c:257-262); anything else is a
  getlin edit (typed text, backspace), which ends up as one message marked `typed`.
- **curses message window.** It keeps old lines, so the new text is what the window gained since the previous frame:
  the two windows are aligned by the smallest upward scroll that maps every earlier row onto the same text (the last
  may grow or shrink: an answer being typed or edited, whose message follows it); a window that cannot be aligned
  emits only the lines that do not follow the messages already emitted (60 back plus 4 per window row). Bold marks
  this input's messages (cursmesg.c:140-158; unbolded on every key, cursmisc.c:650-655): an old message never turns
  bold again, which settles alignments between repeated texts. A trailing unbolded row is the count window (`Count:
  N`, getpos descriptions), not a message (cursmesg.c:401-460), except the `# command` line (cursdial.c:388-470). `>>`
  at the end is the More prompt (cursmesg.c:180-240); long messages wrapped at the last space before width-2 are
  rejoined.
- **Splitting a page into messages.** Pages are split at two spaces after a non-blank, except when the parts are quoted
  speech or read-out text (an odd count of `"`), prinv with a prefix (`You steal:  q - a puce potion.`,
  invent.c:2440-2447), a composed fragment (`!  Lightning strikes`, artifact.c:1217), or one of the source formats
  with an internal two-space break (`nethack/joins.json`: every such format in the 3.6.6 and 3.6.7 sources, the
  questions `safe_qbuf` composes included, e.g. allmain.c:49 `You are lucky!  Full moon tonight.`). A tty page ending
  in a choice list is one prompt. The line after `It reads:` is read out (rumors.c outrumor prints the rumor
  unquoted, and one ends `You die...`), so it and the rest of its page are not taken as events.
- **Windows.** tty: a window is a terminator (`--More--`, `(end)`, `(n of m)`) not attached to message text, spanning
  rows 0 up to the terminator from the terminator's column (wintty.c:2229-2258), or the full screen; a window from row
  0 hides the message line. curses: windows are DEC line-drawing boxes, classified as status (holds `HP:`), map (at
  least 21x79 inside), message window (at least 40 wide, at most 12 high, spanning the map) and perm_invent (at least
  8 high, beside the map); any other box whose corner was touched this frame and whose inside is text is a popup (map
  rooms are the same boxes under the curses and DEC symsets). Entries are `x - text` / `x + text` (tty) or `x) text` /
  `<x> text` (curses), class headers carry their class symbol, and lines reaching the edge are marked `cut`. Each
  window gets a kind: inventory, pickup, here, contents, take_out, put_in, container, drop, identify, select, spells,
  discoveries, enhance, attributes, conduct, vanquished, genocided, overview, prevmsg, dialog, pregame, menu or text.
  A popup of at most 3 lines ending in a choice list is a dialog; its prompt also goes into the message stream. A
  window opens on page 1 (tty prints its title there only, wintty.c process_menu_window), so a later page of as many
  pages right after continues the window before, whatever kind its first line suggests (for a `Contents of` page
  that line is a row). A `Contents of` window paged back and forth keeps each page as last drawn: with every page
  seen the list is whole, else the kept rows not on the pages seen stay (end.c container_contents; curses drops the
  blank line tty puts under the title).
- **perm_invent.** The curses panel is read when its interior was written: entries are article-stripped and cut at the
  panel width (cursinvt.c:96-138); `full` means the panel filled up, so later entries may be missing (cursinvt.c:86-87).
- **Events**: `new_game` / `restore` from the welcome line (allmain.c:656-690), `layout` (a curses geometry change),
  `end` (the game left the alternate screen; nothing after it is read).
- **Levels**: what the map shows of the level at each arrival, for `levels.c` (section 4).

## 2. The state (`track.c`, `items.c`, `select.c`, `windows.c`, `rules.c`)

The frame layer's events are merged by frame (within a frame: events, then messages, windows, panels and the status)
and go through one state. A row is written each time the turn counter changes.

### 2.1 The inventory

The inventory maps a letter to an item: the description as shown (article stripped), its parse (`doname.c`; a
parenthesised group right after `named` is the name, not a suffix), class,
quantity, worn slots, where the description came from (`k`) and flags (what may have changed unseen, each set only for
the fields its rule can change, named by its engine source: `ua` any field, `ul` the letter, `ub` BUC, `ut` the type or
look, `ue` the enchantment, `uc` the charges, `uq` the count between bounds; a listing showing the item clears them, and
a row whose inventory differs only in them is `invq`, which the ledgers do not read;
`qu`: the count is a guess; `cut`; `rk`: the hero knows whether it is erodeproof, `idd`: identified, so the enchantment or charges are
known even where none shows; the library passes them as the spec flags `rknown` and `known`). Both are set on the kit
(u_init.c ini_inv) and on an identified item (invent.c fully_identify_obj). The kit fills the letters from a on, so in a
game seen from its start a letter first shown by a listing or prompt below the first letter a pick-up was given
(invent.c assigninvlet) holds a kit object; a pick-up at a letter every kit of the role and race fills has joined one.
Both stay with the letter while the same thing is shown there (same class, and a template, the same base, or an
appearance and a type that can have it), and return with an object that reads exactly as a known one that left the
pack. A weapon or armor shown has `idd` exactly when it shows its enchantment (objnam.c doname), a weapon `rk` too (on
a weapon only those two functions set `known`, and both set `rknown`); armor put on has `idd` (do_wear.c Armor_on and
the like). What sets an item, strongest first:

1. **Full listings.** An `i` menu with all its pages: listed letters are set exactly and other letters removed. The
   curses perm_invent panel: the same, except when the panel is full (cursinvt.c:86-87), where only letters of
   classes before the last one shown can be removed. A window right after a getobj prompt is that prompt's `?`
   candidate list, a subset, and only adds or updates. Multi-page windows carry the class header across the page
   break.
2. **Partial listings**: pick-up, drop, identify and put-in menus update the rows that belong to the inventory (rows
   under a class header, never floor or container lists).
3. **`x - item.` lines** (prinv, invent.c:2440). The count shown depends on the caller (`docs/messages.md` section 2):
   a pick-up prints the count picked up; wield, quiver, put on and identify print the whole stack. A line is taken as
   the whole stack when it follows a wield, ready, put on or adjust prompt, comes during identification (a scroll that
   covers every unidentified object asks nothing: its lines follow the read, invent.c identify_pack), carries an
   #adjust prefix, or pairs with another weapon line (a perm_invent class header between them is not a message).
   Otherwise, if the letter already holds the same object (same
   description apart from count and worn suffix: mergable() needs equal knowledge) of a type that merges at all
   (objects.c oc_merge: never rings, amulets, wands, armor or books), the count is added; a pick-up
   merged into the wielded stack prints no suffix (objnam.c:1186 mrg_to_wielded), so the stack keeps its worn state.
   A lone gray stone of no name is a loadstone (`load`) when its pick-up line shows the load rising with no question
   before it (pickup.c lift_object asks before any other object that takes the load past the pickup_burden option's
   level, and pickup_object prefixes "You have a little trouble lifting" exactly when Burdened): prefixed after a line of
   the same pick-up that was not, once a question answered into Burdened showed the option at Unencumbered, or bare after
   a prefixed one, once any such question showed it at most Burdened.
4. **Messages** naming an item: drop (do.c), altar drops, put in (pickup.c), theft, rot-away, offering, wear and take
   off (do_wear.c off_msg/on_msg and the simple names), erosion, BUC glows from dipping and prayer, wand dust, item and
   armor destruction (`cops.c`). Names are matched by full description first, by type only for xname texts (eating
   and missile messages have no BUC or enchantment). An enchanting scroll's "for a while" is a blessed rnd(3 - spe / 3)
   above 1: +2 from +3 to +5, otherwise drawn, so the enchantment is no longer known (`ue`); "violently ... for a moment"
   is no change (read.c SCR_ENCHANT_ARMOR, wield.c chwepon). The armor takes the scroll's BUC (black: cursed; "for a
   while": blessed; otherwise blessed or uncursed, `ub`), a weapon's rise lifts a curse; only armor or a weapon is
   meant (a recharged wand glows alike). A magic lamp rubbed until its djinni comes out is an oil
   lamp (apply.c dorub). A scroll of remove curse read, its BUC known, uncurses everything when blessed and what is
   worn or wielded when uncursed (the other weapon only two-weaponing, the quiver only mergeable weapons, a loadstone,
   a leash in use; read.c seffects); otherwise the cursed items are only in doubt.
5. **getobj prompts** (invent.c:1425-1700). The bracket list is every candidate letter, and every listed letter exists
   (a placeholder is made if needed). For verbs whose caller lists a whole class, the class has exactly those letters:
   drink (potions), zap (wands), read (scrolls, spellbooks), eat (food, unless polymorphed), wield (weapons), throw
   (weapons, and gold unless slinging, dothrow.c toss_objs), and drop, adjust, name (everything). Letters of that class
   missing from the list are removed; a listed letter removed by an ambiguous choice is restored.
6. **The starting kit** (new games): the role and race template (`nethack/kits.json`, from the first turns of 911
   engine games, which follow u_init.c ini_inv). Random items stay class-only placeholders; random counts are guesses.
7. **Gold** follows the status line's `$:`.

### 2.2 Which item was used

The answer to a getobj prompt is not on screen (win/tty/topl.c:526-529 rewrites only the history buffer). A prompt
opens a selection, settled by, in order: a single candidate; a later message naming the item; a throw candidate that
is the only non-gold or the only missile; the dip prompt `What do you want to dip X into?`; the `Call a ...:` prompt
(its appearance); an identifying effect only one candidate's appearance group allows, or whose type only one
candidate is shown by name as (a discovered type is never shown by its look, objnam.c xname) (`ident.c`); the AC
change after wearing; a thrown object picked back up into its letter. A use-up whose item stays unknown is kept
pending, each candidate's count bounded below by what the use takes (`uq`, invent.c useup); a later full or
class-complete list settles it. A use charged to a guess among alike stacks (a tie on the name, `resolve_sel`) leaves
the others' counts as low and the one charged as high as the use, until a listing shows them.

- **Zap** spends one charge of a wand whose count shows, none below 0 (zap.c zappable; a worn-out wand's zap does
  nothing), once "In what direction?" follows the prompt or the wand needs no direction (objects.c NODIR: light, secret
  door detection, create monster, enlightenment, wishing); a cancelled prompt prints nothing, so no other message
  counts. The charge waits when the wand is settled later; a zap of an unsettled wand followed by anything but a
  direction, "Nothing happens.", a last charge wrested, a backfire or the prompt shown again (a menu escaped) was a
  NODIR wand's, charged if the wand settled is one. Meanwhile the wands that can be the one (not NODIR when a direction
  was asked, NODIR or of an unknown type when none was; none shown at 0 or below) settle it when only one is left, else
  those whose count shows are flagged `uc` (the count alone unsure) until the wand is settled or listed (tty does not
  echo the answer, invent.c getobj). A zap at the hero that teleports her ("Where do you want to be teleported?", "A
  mysterious force prevents you from teleporting!", "You feel disoriented for a moment.", zap.c zapyourself), a temple
  priest resisting ("... resists your magic!") or the hero let out of an engulfer (teleport.c u_teleport_mon) settles on
  the one candidate that can be teleportation, learned under control; a door razed or a wall or rock that glows then
  fades is digging (dig.c zap_dig), a door crashing open striking, unlocking opening, locking locking (lock.c doorlock),
  each learned (zap.c weffects, bhit learnwand); a ray named right after the direction ("The death ray bounces!", zap.c
  buzz) settles on the one candidate that can be that wand, a kill there ("You kill ...!", spoken first only by a ray,
  undead turning, cancellation or an unseen system shock: buzz, bhitm) on the one that can be one of those, "The wand
  hits" or "Boing!" on striking, a speed change (worn.c mon_adjust_speed) on speed or slow monster, "... turns into
  ...!" or "... shudders!" on polymorph, a flash ("... is blinded by the flash!", uhitm.c flash_hits_mon) an apply's on
  the one camera; none shown at 0 or less counts, a look is never a type already discovered, and when several remain
  (here or for an identifying effect, `ident.c`) the others lose `uc`. Engraving with a wand spends one too (engrave.c
  doengrave zappable) unless the engraving stops first (no free hand, an altar, a grave's undead, engulfed); the fingers
  are always offered, so a lone letter is not the stylus until the line "You write in the dust with ..." (or "add to the
  writing", "scribble on", ...) names it ("your fingertip": none spent), and the wands whose count shows are flagged
  `uc` meanwhile. **Apply** spends one the same way when a direction is asked of a tool whose charges show (apply.c
  use_camera, dohorn), the cameras and fire or frost horns among the candidates flagged `uc` when the letter is not
  known (leashes, keys and other tools ask a direction too), and when a magic flute, harp or drum of earthquake plays
  its tune (music.c do_improvisation), a charged Bell of Opening rung ("You ring ...", not muffled, apply.c use_bell)
  and a crystal ball peered into or too much for the hero (detect.c use_crystal_ball; "The vision is unclear." is 0). A
  magic marker's writing costs a secret draw, so its count is no longer known after the outcome (write.c dowrite), 0 if
  it dries out; with several markers among the apply's candidates each one's count is flagged `uc`; engraving with it costs one per two letters, spaces not
  counted, at least one, or dries it to 0 (engrave.c). **Recharging** (read.c recharge) sets what its message fixes: a
  wand that glows a colour reached its limit (3 wishing, 15 NODIR, else 8; one at or above it goes one up), "vibrates
  briefly" strips to 0 (not blind), a marker, camera or tinning kit goes to 50 or 75 when every draw lands there, a
  crystal ball to 6 or one up; any other count is a secret draw and becomes unknown. A charge spent on a guess among
  alike items (a tie on the name) flags each of them `uc`.
- **Quaff** removes one potion when the prompt is answered (potion.c:585 useup); **read** on "As you read the scroll,
  it disappears." (read.c:387); **eat** removes one item, and an interrupted meal ("You stop eating") leaves a single
  item partly eaten or splits a stack, the partly eaten piece taking the letter invent.c:585 assigninvlet gives it
  (eat.c:341 touchfood) and the stack's `rk` and `idd` (mkobj.c splitobj copies the whole object), flagged `ul`; a stop
  whose item is not known bounds each candidate's count one lower.
- **Throw and fire**: one item leaves the stack per throw; "You throw/shoot N X." gives N and, like a hit or miss
  line, only X's type (dothrow.c:208 throw_obj prints xname: no erosion, BUC or enchantment). A bare "In what
  direction?" with a quivered stack is a fire, confirmed by a missile line naming the quiver's item. The last dozen
  throws are kept with the stacks each may have left (`Toss`). At the next throw prompt a candidate no longer
  listed was the one thrown, and a listed stack no larger than the throw with no pick-up since was not; a throw still
  open among several is charged to a guess (the stack thrown last, else the one picked up last, else for a named
  throw the largest), whose count may be the throw's higher and the others' lower (`uq`). An object picked back up returns to the stack it left (invent.c addinv,
  mergable), so a pick-up settles, in order: a throw charged to that letter whose objects surely still lie there
  (dothrow.c thitmonst: a projectile that hits may break without a message; one that misses, or flies on past a
  kill, does not), a named throw a guess had charged to a like stack, then the newest other throw of the last 20
  turns.
- **Wear**: a take-off prompt lists the worn armor, less a suit under a cloak and a shirt under a suit or cloak
  (invent.c getobj, do_wear.c inaccessible_equipment); a wear prompt lists the unworn armor whose slot is free
  (do_wear.c canwearobj). Each prompt sets the worn state of what it lists and omits, and the letter that left the
  list is the one worn or taken off. "You finish your dressing maneuver." is said only of armor that takes time to
  put on (do_wear.c accessory_or_armor_on), and an effect message after it ("You feel yourself speed up.", Boots_on;
  "You walk very quietly.", toggle_stealth: elven boots or an elven cloak, an appearance only while that type is not
  named) picks the candidate that can be that type, and the boots' words ("walk", "float imperceptibly": is_boots) make
  the boots worn elven boots however late they come (makeknown); "You finish taking off your helm." names the slot (armoroff), "You were
  wearing <name>." the piece with its enchantment and curse (off_msg), and "You can't.  It is cursed." curses the
  only candidate not known to be otherwise (cursed). Worn armor's enchantment becomes visible ("evident because of
  status line AC", do_wear.c:216/331/450/524/624): the tracker reads it from the AC change, ARM_BONUS = a_ac + spe -
  min(erosion, a_ac) (do_wear.c:2109 find_ac), when the appearance group shares one a_ac (an AC left unchanged counts
  only once a status line was drawn after the wear); the same check picks the
  worn candidate when several fit. When several still fit no letter is guessed: the wear stays open, a later prompt
  that shows candidates unworn, a wear that puts one on or a drop of one (a worn piece cannot be dropped, do.c
  canletgo) rules them out, and the only one left is the piece and takes the AC change of its wear. A helm of
  opposite alignment put on or taken off ("Your mind oscillates briefly.", "Your mind is back in sync with your body.")
  also ends divine protection (attrib.c uchangealign: u.ublessed = 0), so that AC change gives no enchantment; the
  piece is the candidate that can be that helm, and one put on uncursed that "glows black for a moment" is cursed
  (do_wear.c Helmet_on).
- **Identification** renames every item with that appearance: engrave-ID (engrave.c:754/777/788), "This is an
  identify scroll.", spellbook study (spell.c:380-420 makeknown), effect messages (`ident.c`), and listings that
  show a new name for the same letter. `Call X: name` gives that appearance the player's name. A type with a fixed
  look ("This tastes like water." for a clear potion, "This scroll seems to be blank." for an unlabeled one) has
  nothing to rename but is a discovery all the same (o_init.c discover_object). The effect messages
  come from the engine, not from reading its source:
  - `nethack/identify.json` (`nethack/tools/identify_corpus.c` + `build_identify.py`): a hero drinks, reads, zaps, puts
    on or studies every potion, scroll, wand, ring, amulet and spellbook type, 60 trials each under varied conditions
    (blind, hurt, fast, levitating, telepathic, with a pet); a message shown only in the trials where the type became
    known, within its class, is that type's rule, applied after the prompt for its verb (100 types, 216 patterns); a
    zap's, not once a monster has zapped since the direction (muse.c mzapwand, mcastu.c buzzmu). A type that never
    became known on use in any trial (booze, acid, restore ability, confuse monster, scare monster, 38 in all) keeps no
    rule, hand-written or not. 13 types become known only by what the map shows (teleportation, create monster,
    digging...) and have no message rule.
  - `nethack/discovery.json` (`build_discovery.py`): from 1,500 engine replays with exact truth (`groundtruth/corpus.py
    1500 60 PHDATA/groundtruth_rules`, logs 60-1559 of the agent corpus, apart from the scoreboard's 200: logs 0-59 and
    1560-1699), the messages
    shown as a type became known and otherwise only where it was already known: a monster drinking, zapping or
    reading in view, a potion thrown at the hero. A rule marked after_use holds only right after such a use of an
    item whose look can be the type ("The gnome lord looks better." after it drank is healing, after a spell it is
    not; "Suddenly you cannot see the leprechaun." after a wand is make invisible, after a potion is invisibility),
    and the look learns the type. The hero's own use says the same as a spell would, so those messages stay with the
    prompt-gated rules.
  - `rules.json` `disco`: the same kind of rule read off the engine source, for what the replays lacked: a monster
    that "suddenly mutates" drank polymorph (muse.c use_misc); "is suddenly moving faster" after zapping itself is
    speed monster (worn.c mon_adjust_speed); the ceiling that "rumbles above" a reader in view is earth (muse.c
    use_offensive); "A mysterious force prevents ... from teleporting!" is teleportation (muse.c mon_tele); a broken
    potion's vapors, "For an instant you couldn't see yourself!" and "You stiffen momentarily.", are invisibility and
    paralysis (potion.c potionbreathe); something shattering or crumbling after a monster's zap, seen or heard, is
    striking unless the hero is blind (zap.c bhito, learnwand). The use and its effect are one action when --More--
    joins them, whatever turn the status line showed. A potion's vapors after "You hear something shatter!" teach
    nothing (potionbreathe learns only a potion seen, obj->dknown). A monster's item named by its type ("The hill orc
    zaps a wand of create monster!") is a type the hero knows (objnam.c xname). The hero's own zap whose "The wand hits"
    or "misses" a monster is striking (zap.c bhitm learn_it); a confused "You identify this as an identify scroll." and
    "You sense a lack of food nearby." (detect.c food_detect: known unless confused) are read rules too. The answer's
    first message is the use's own even when a slow hero's status line jumped turns ("This tastes like water.").
  - `ident.c` self_zap and read_check, from muse.c: a monster seen zapping itself with an unidentified wand learns
    teleportation (use_defensive mon_tele, oseen) unless the next message of its burst is another wand's effect
    (make invisible, speed monster, fire's munslime) or a failed teleport; polymorph prints nothing of its own (use_misc
    newcham with no message) and is taken only where its new form sheds or dons gear (worn.c mon_break_armor, m_dowear,
    weapon.c possibly_unwield), so a silent polymorph is the one case read wrongly. A monster's read of an unidentified scroll
    with no effect line after it (earth rumbles, fire flames, a failed teleport, a Call prompt) is teleportation or
    create monster: teleportation learned when the reader was seen, create monster when a created monster was spotted,
    which no Call prompt shows unless the hero named the look (docall). Which one follows from where the other is known:
    discovered under another look, or a Call prompt right after a monster's read of another look (create monster's
    docall). An unseen reader ("You hear ... reading") learns only create monster, and only of a look so shown. A read
    left open is settled again when either type or such a Call prompt turns up later.
  - What the map shows (`scene.c`): the frame layer keeps a `Scene` per frame (the hero's cell when the cursor sat on
    the '@', the 7x7 of map cells around the last such cell, the turn and depth shown). A monster reading an
    unidentified scroll in view ("The gnome lord reads a scroll labeled ZELGO MER!", its class letter the one such
    letter within 2 of the hero before the message) that is gone from its cell and its surroundings in the message's
    frame read teleportation (muse.c mon_tele: no message); one still there with a new monster glyph within 2 read
    create monster, unless the next message is the "Call a scroll ..." prompt (read.c docall: no created monster was
    seen); one zapping an unidentified wand, not at itself, that leaves one more monster in view, a new one beside the
    zapper, zapped create monster (muse.c use_defensive MUSE_WAN_CREATE_MONSTER: no message, the monster made at
    enexto), unless the message after the zap, past "You stop searching." (muse.c mzapwand stop_occupation), is another
    wand's effect (a ray's name, zap.c buzz; "The wand hits", "Boing!", muse.c mbhitm; a hole made or a floor too hard,
    MUSE_WAN_DIGGING) or the zap's --More-- was dismissed with nothing after it.
    One zapping itself with an unidentified wand and vanishing used teleportation, unless the next message
    talks of "it" (make invisible, whose "Suddenly you cannot see" the ESC hid); one zapping such a wand and leaving a
    '^' where it stood by the hero's next move used digging ("has made a hole" hidden). The hero reading an
    unidentified scroll and standing 4 or more cells away on the same level by the next turn, with no Call prompt in
    between, read teleportation (teleport.c teleds learns the scroll when the jump is far); one left in place with only
    the read's own message, no Call prompt, one more monster in view and a new one beside the hero read create monster
    (read.c seffects SCR_CREATE_MONSTER; doread learns an unknown scroll the hero has not named or asks to call it).
    When the prompt's letter is unknown the type is known and the look follows the choice, as ident.c does. Designed on
    the 400 held-out replays: 94/94 monster reads that vanished, 54/55 that got company, 24/27 self-zaps, 24/24 holes,
    21/22 hero reads were the truth's new discovery; a type already known never changes look. Not inferred (too often
    wrong there): the hero's create monster wand, the hero's digging (dug cells beyond its sight stay dark). The two
    create monster rules above failed there on the map alone (other monsters walk up during fights, the agents cancel
    prompts); their message conditions were added without those replays and checked only on the 60 development games,
    where the wand rule fired 3 times and the read once, each the truth's new discovery.
  A carried item showing its own name is a type the hero knows (objnam.c xname), kept as a name -> name entry of the
  discoveries, and a kit oil lamp (u_init.c ini_inv: Archeologist 1 in 4 at letter i, Barbarian and Valkyrie 1 in 6
  at e, Monk 2 in 25 at j, Priest 1 in 10 at i, Healer 1 in 25 at k, the letter after the role's kit, one later where a
  kit stack came out split by its BUC) pre-identifies oil. What is still missed: effects an agent's ESC at --More--
  hid; a kit's random types before a listing shows them (u_init.c ini_inv discovers them at once); what amnesia
  forgot (read.c forget: one time in 3, rn2(25)% of the discoveries; `disco_doubt` holds them).

### 2.3 Properties, spells and skills (`props.c`, `luck.c`)

- Role and race level intrinsics from the attrib.c tables at the status line's level, the silent level-1 ones
  included, granted once per game (a restore keeps what was lost since); Knight jumping (u_init.c:709). adjabil applies
  only the elf and orc race tables: a dwarf's or gnome's infravision is the race form's (polyself.c set_uasmon), so in a
  polymorph form only the form's own list gives it.
- Gain, loss and proof messages: every catalogue entry with an intrinsic effect, and a few rules the catalogue does
  not carry (pet eating eat.c:704, cannibalism, sacrificing a pet pray.c:1453, stoning and sliming slowdown). What
  the hero dreams while asleep or fainted ("You dream that you feel ...", pline.c You_feel, You_hear, You_see) is read
  as the message itself.
- A proof (a resisted ray, a control prompt) or an enlightenment line that no known source explains is recorded as
  `proof` or `enlight`; if equipment that may give it was worn or wielded then (of a type not known one of whose
  possible types gives it, objects.c oc_oprop, or known only by an appearance one type has, as an apron), it lapses when
  one of those items comes off, and if the hero was polymorphed, when the form changes (the form's own properties explain
  a line). A line of a property no intrinsic can hold (none of the FROMOUTSIDE gains, timeouts or attrib.c level tables
  give it: drain resistance, regeneration, reflection, conflict, ...) with no such item is an item's the inventory has
  wrong: when any worn or wielded item comes off it is unsure, the screen not telling which was its source. Monster detection
  and seeing while blind are only ever timed: such a line starts them, to lapse as their causes allow. A farlook's
  "[seen: ...]" proves each sense it lists (pager.c look_at_monster, vision.c howmonseen: see invisible, infravision,
  telepathy, monster detection). A monster named "invisible" is one the hero spots (do_name.c x_monnam, else "it"): not
  blind about then (a status line within a turn, unless cut at the terminal's edge, a blinding or blind-only text just
  before, "You can see again." just after), with no
  extrinsic or possible telepathy (an unidentified amulet or helmet), no monster detection held or unsure, no warning of its kind and no
  form, that is see invisible (mondata.h mon_visible); texts that name it unseen (noit_Monnam) are left out, and a spell's
  "suddenly becomes transparent!" says the same (mcastu.c). "It locks on to your telepathy!" proves telepathy unless monster
  detection explains it (monmove.c dochug: sensemon). A resistance's own text proves it: a passive's mild chill, warmth or
  tingle (uhitm.c passive), "For some reason you are not affected." (reflection while blind, zap.c buzz), "You aren't
  affected." after a lightning ray (a death ray's: magic resistance; zap.c zhitu) and "You seem unaffected by it." after a
  freezing, flaming or shocking sphere explodes (mhitu.c explmu).
- Invisibility and see invisible: a stalker eaten while invisible gives both as intrinsics (eat.c cpostfx, whose "You
  feel hidden!" shows only when the invisibility was not intrinsic; the stalker's own "Gee! ..." undoes it; a tin's
  "You consume ... stalker." and a resumed meal's "You're finally finished." with a stalker corpse the last one an eating
  text named count); a timed "Gee! ..." lasts 31 to 45 turns
  from a potion or the spell (potion.c peffects), 50 to 149 from a stalker eaten while visible (eat.c cpostfx), and one
  that runs out without its end text (timeout.c nh_timeout: shown unless something else keeps the hero invisible or the
  hero is blind) is proved held, or unsure when a status line showed Blind, or was cut where Blind would be, since its
  least end, and ends unsaid in a mummy wrapping (worn.c w_blocks: BInvis); a cursed potion's "For some reason, you feel
  your presence is known." with no "Gee! ..." before it adds its 31 to 45 turns unseen (potion.c peffects: the hero was
  invisible, blind or wrapped); a ring's
  "Gee! ..." on putting it on is the ring's (do_wear.c Ring_on). Texts shown only with no invisibility left end every
  source of it ("Your body seems to unfade", "You are no longer invisible.", "You can no longer see through
  yourself."); texts shown only while invisible ("Suddenly you are transparent, but there!", "Suddenly you cannot see
  yourself.", the mummy wrapping's) prove it, and each text's wording proves or ends see invisible (do_wear.c,
  potion.c self_invis_message, timeout.c).
- Extrinsics from worn armor and accessories whose type is known (objects.c oc_oprop, and the alchemy smock's acid
  resistance; a worn artifact's own type's too, worn.c setworn: the Eye of the Aethiopica's ESP; the blindfold slot is
  worn) and from artifacts wielded or carried (artilist.h), and an artifact's invoked conflict or invisibility from its
  text on ("You feel like a rabble-rouser.", "Your body takes on a strange transparency...") to its text off, while it
  is carried (artifact.c arti_invoke, set_artifact_intrinsic). While a polymorph form shows, the slots it empties hold
  nothing (polyself.c break_armor, drop_weapon; do_wear.c canwearobj): a form that breaks out of or slips from armor loses
  suit, cloak and shirt (a hobbit keeps elven armor, worn.c racial_exception), one with horns a helmet that is not flimsy,
  one without hands or very small gloves, shield, helmet and weapon, and those and slithy forms and centaurs boots
  (`nethack/objdata.json form_sheds`); a death by sliming polymorphs the hero into a green slime first (timeout.c
  slimed_to_death).
- Fumbling: worn gloves or boots of a fumbling kind (gauntlets of fumbling, fumble boots) rearm its timeout with
  rnd(20) at each lapse, and a lapse at the end of a turn the hero stepped in trips the hero unless levitating
  (timeout.c nh_timeout, slip_or_trip; do_wear.c Gloves_on, Boots_on start it). A fumble message while only one worn
  piece may be of that kind is that piece's (ice fumbles once and says so); else the turns ended on a step since it went
  on, without one, are counted from the frames that show the hero's cell: half the squares crossed between two of them
  on one level (a Fast hero acts at most twice a turn), at most the turns passed, none while `Lev` shows. Exported as
  `props.fumble`; `library.py` draws the piece's type with the chance of what was seen (a step meets a lapse one time in 10.5).
- Monster detection is timed: a blessed potion (or a Skilled cast) adds rn1(40, 21) turns, 1 once 300 are left, so never
  more than 359 (potion.c peffects). A drink of a potion of monster detection shown blessed, or with neither of
  monster_detect's texts after it (detect.c: "You sense the presence of monsters.", "You feel threatened.", strange_feeling's),
  and "You feel lonely." (the blessed kind with no monster) start it, from the drink's turn; a drink whose answer is not
  shown waits for its potion (a later prompt, or the one candidate a listing leaves out with nothing else to explain it); a farlook or an enlightenment line proves it, then for up to 359.
- Unsure (`props.unsure`): a timed property whose least and most durations the engine fixes is held for certain through
  the sum of the least and may be held through the sum of the most: monster detection 21 to 60 a dose, see invisible
  from its potion 750 to 849, clairvoyance 500 to 999 a blessing; past the least it is unsure. A cast is not echoed (the
  spell menu's choice), so one that may be detect monsters (the hero knows it, the divination skill is not known below
  Skilled) leaves monster detection unsure for 60 turns, unless what follows tells it apart: a direction or position
  prompt, a failure, monster_detect's texts, or a text of the hero's that another spell gives. A juice taste from a
  potion of no known type is fruit juice or see invisible (potion.c peffects): see invisible is unsure for 849 turns, for
  good if the potion may have been blessed, and a later proof of it within them is that potion's (held 750 turns from
  the drink at least); held already by another source, only its timeout is unsure (`props.unsure_timed`). Tripe not to
  the hero's taste ("Yak - dog food!") sickens one time in two, rn1(2, 14) turns with no word until the countdown's (eat.c
  fprefx; never a Caveman): vomiting is unsure for 15 turns; a potion of see invisible whose blessing is not known (objnam.c doname: a Priest's are) is timed
  and then unsure for good. A drink whose answer is not shown is the prompt's potion that may be see invisible when only
  one may, else whatever all of them share. A whole enlightenment (every page of one with its "Current Attributes:" read; ^X's basic list has none, cmd.c doattributes) settles what is unsure. Play no recording holds (a
  recording that starts late, or more than 20 turns between sessions, as the ledger's) leaves every property not held
  unsure (`"*"`: it may have come), and every intrinsic held that something takes away (sit.c attrcurse, mon.c xkilled's
  murder, eat.c) may be gone, until a text, a proof (`props.since`) or a whole enlightenment shows it again.
- A whole corpse or a tin of a monster whose meal always conveys an intrinsic gives it (eat.c cpostfx, givit: the only
  one intrinsic_possible gives, at a level givit's chance never beats): a floating eye telepathy, the red, white, orange,
  black, blue and green dragons fire, cold, sleep, disintegration, shock and poison resistance, Medusa, Master Kaen and
  Scorpius poison and Ixoth fire resistance. A mind flayer's blast that locks on to latent telepathy proves it (monmove.c
  dochug); "You slow down.", its boots' and stoning's wordings leave no speed, and so does any stage of stoning or sliming
  past the one that zeroes HFast (timeout.c stoned_dialogue, slime_dialogue: "Your limbs are stiffening.", "You are
  turning into a green slime.", ...). "Your vision quickly clears." (decl.c vision_clears) follows a blinding that left
  the hero not Blind: seeing while blind until its brightening. Forms that hate silver (mondata.c hates_silver) give
  `hate_silver` (youprop.h Hate_silver).
- Divine protection (a priest's or a prayer's, intrinsic `protection`) ends where u.ublessed is zeroed: an angry god
  (pray.c angrygods: "You feel that ... is displeased.", "Thou must relearn thy lessons!", "Thou hast angered me.",
  "Thou durst ... me?"), a change of alignment (attrib.c uchangealign: conversion, a helm of opposite alignment on or
  off, and any change of the status line's alignment), the quest's refusal of that helm (do_wear.c) and the killing of
  a priest of the hero's god (mon.c xkilled: a temple's or a high priest, the god's alignment from the role's pantheon,
  role.c); an Astral high priest killed out of reach is named without his god (priest.c priestname), so divine
  protection is unsure after it.
- Status-line conditions give blinded, deaf, confusion, stunned, halluc, stoned, slimed, strangled, sick, levitation
  and flying. While `HD:` shows, the status title names the polymorph form, whose properties (polyself.c:56-98
  set_uasmon, and youprop.h's breathing and silver hatred, `nethack/objdata.json forms`) are added with source `form`.
- Timed conditions the status line never shows come from their messages (source `timed`): vomiting from the countdown's
  texts (timeout.c vomiting_dialogue: 14, 11, 8, 5 and 2 turns left), ended by "You vomit!" or a cure; wounded legs from
  each cause's message (a bear trap, a land mine, a xan's prick, a strained muscle, a fall from a steed), and from a kick
  that hurt ("Ouch!  That hurts!", dokick.c: one time in three) when Dx drops by one within a turn of it (do.c
  set_wounded_legs, unless already wounded), ended by "Your legs feel better."; see invisible from its potion (potion.c peffects), a drink that tastes like fruit juice and is
  named so, ends blindness at once ("You can see again.") or shows "You can see through yourself, but you are
  visible!", for 750 to 849 turns each, or as an intrinsic when blessed (the juice's taste: objnam.c fruitname "... juice.",
  hallucinating "... all-natural beverage.", not water's or castor oil's); a cure shows the potion's look is see
  invisible's (o_init.c: one look a type; the drink's "Call a cyan potion:" names it), so a later juice of that look is a dose; clairvoyance from each priest's blessing
  (priest.c priest_talk, 500 to 999 turns each). The agents' ESC hides many ends, so each
  lapses on its own once the longest duration its cause allows has passed (the catalogue effect's `max`, the
  countdown's turns left for vomiting), plus a few turns' slack for the status line's lag behind the messages.
- The turn a timed condition ends, where the recording shows it, is exported as `props.ends`: a status-line condition's
  is the first later status line of the session without it (timeout.c nh_timeout clears it as its timeout runs out); a
  message-timed one's the first later message of the session that ends it, within its longest duration (speed's "You
  feel yourself slowing down", "Your legs feel better.", "You vomit!"), and for vomiting the earliest its countdown's
  texts give too (each shows at most when its turns left say, as the screen's turn lags the game's). `library.py` sets
  the time left to it; a cure or a longer dose in between is not followed.
- Spells from the spell menu and study messages, with the turn each was learned (a spell is known for 20,000 turns,
  spell.c); skills from #enhance. The kit's spellbooks are spells known from turn 1 (u_init.c ini_inv initialspell): a
  listing that fills a kit template's letter with a "spellbook of X" names one, since a found book shows its type only
  once read, which is a study message. The spell is aged once per turn after the first (age_spells), so a hero at the end
  of turn T has it at 20,000 - (T - 1); `library.py` writes the same for a hero with no spell tracked (`spellage T - 1`).
- While `HD:` stands in for `Xp:` (polymorphed), the hero's own level and points are kept as last shown: u.ulevel and
  u.uexp do not change with the form, only gains made in it go unseen until it ends.
- Without showexp the points are never shown: they lie within the shown level's range, exper.c newuexp(XL - 1) to
  newuexp(XL) - 1 (pluslvl caps a gain at the next threshold less one, a potion of gain level sets the least, losexp the
  most), with no most at level 30 (`exp_bounds`, `snap.c`).
- Strength under gauntlets of power (`props.c`, `st_base`): the status line shows 25 whatever the base is (attrib.c acurr),
  so the base is carried from the last status line without them, less the worn rings of gain strength and Weak's loss. A
  25 the base and rings do not make names the worn gloves, or the one candidate of an unechoed wear that can be them
  (do_wear.c Gloves_on makes them known). Under them adjattrib sees no change and stays silent, so changes leave bounds
  (`st_base_bounds`): each exercise test (attrib.c exerchk, 800 to 999 turns apart) may move it one down while abuse is
  unspent (six tests; exercise(A_STR, FALSE): Weak on a turn divisible by 10, a kick that hurts, a blow at a passive acid
  monster, an explosion, a magic missile not bounced or reflected, choking...; spent by "You haven't been exercising
  properly."), one up at most six times to 18 while exercise made before them at St under 18 is; a giant eaten (eat.c
  cpostfx: gainstr's draw, or nothing), spinach (lost if cursed), royal jelly (one, down if cursed: its taste, or a lump
  an unechoed eat offered gone from the pack); a poisoning not resisted (attrib.c poisoned, losestr, potion.c sickness,
  a contact-poisoned book, a weakening spell); a unicorn horn or uncursed restore ability (toward AMAX, the highest base
  shown), a new man (polyself.c redist_attr, 2 either way). Exact: "Your innate strength has improved." (one), "...has
  declined." (one, or a throne's rn1(4, 3)), "as strong as you can get" (ATTRMAX), a blessed restore and the god's fixes
  (AMAX). Polymorphed nothing changes it (polyself.c saves the attributes); unrecorded play leaves it unknown.
- Luck and alignment: the messages that move or show Luck, the alignment record and the prayer timeout are collected
  (`luck.c`); `ledger.c` turns them into values at any point (section 5).
- Lycanthropy: "You feel feverish." (mhitu.c) sets it, "You feel purified." and holy water's "Your affinity to ... disappears!"
  clear it. Its species is the were a message named nearest before the fever, within 200 turns (the bite itself is often
  behind an ESC at --More--, the fight around it is not), and "You turn into a werewolf!" names the hero's own; exported as
  `"lycanthropy": SPECIES` (`true` while no message named one) in `props`. The ledger (`lg_piety`) carries it through
  prayers as the step's `lycn`: a prayer that can succeed (timeout <= 200, no anger, record and Luck not negative, pray.c
  can_pray) cures it, since its "You feel purified." is behind the agents' ESC (groundtruth_rules: 101 of 111 such prayers
  cured it, none of the others), unless the god's anger answers it (pray.c prayer_done: only pleased fixes a trouble).
  Eating up a were's corpse or tin gives that were's, silently ("You finish eating the werejackal corpse.", "You consume
  ... werejackal."; eat.c cpostfx: only the human forms leave a corpse, monst.c), unless hallucinating.

### 2.4 The conducts (`u.uconduct`)

Counted as the game counts them, at the message that marks each: kills ("You kill/destroy ...", mon.c xkilled); hits
with a wielded weapon or weapon-tool ("You hit/smite ...", and a killing blow, which prints only "You kill"; a kill right
after a throw, fire, zap or cast prompt was that missile's unless the missile already landed, "The dagger hits the
gnome.", since a killing throw prints no landing — uhitm.c hmon_hitmon); meals begun (the eat prompt answered or the
floor item's first bite, not a resumed meal; a tin when eaten, not one whose opening stopped) and what each breaks (eat.c eating_conducts: a corpse,
glob or tin's monster by its class, the flesh, eggs, pancakes, cookies, pies, candy, royal jelly), the hunger ledger's
classifier; literacy (scrolls read, spellbooks studied or their study resumed, read.c doread, engravings but a lone x, shirts and wrappers read, scrolls
written, fortune cookies); gnostic acts (prayers, every object but coins dropped on an altar, corpses sacrificed, #turn,
a priest's donation prompt); wishes (zap.c makewish: "You may wish for an object." and its prompt, a tty line or a
curses window, are one wish until its outcome shows, the item's line, "Oops!", an artifact's blast or refusal, or a new
command; one answered nothing, nil or none does not count, objnam.c readobjnam; a prompt with "(enter 'help' for
assistance)" only asks again within a wish, so after the outcome it is the screen drawn again, as is a failed try's
line joined to the "Nothing fitting" after it). A meal whose item no line showed takes
what most candidates break, with bounds from the least and most any would break, until a message names it ("This food
ration is delicious!", "You stop eating the food ration.") or a list tells which went. "You can't resist the
temptation to mimic ..." is a polyself (eat.c cpostfx); "You begin bashing monsters with ..." names the wielded object
(uhitm.c attack) for the blow that follows. A kit weapon at 'a' whose kind no line has shown (a Barbarian's, u_init.c) is the
wielded one until the hero is seen empty handed (ini_inv setuwep). Polypiles (zap.c bhito) are counted open, a lower
bound, after a zap of a wand that may be polymorph: the beam changes the objects in its path and no message tells. After
play no recording holds (a first recording after turn 1, a restored session after a gap) every counter is open. The
engine tier compares each count at every checkpoint, apart for open counters ('lower bound holds') and guessed meals
('bounds hold'); what an agent's ESC at --More-- hid is the residue.

### 2.5 Pets (`pets.c`)

The starting pet is with the hero from turn 1 (dog.c makedog: a pony for a Knight, a little dog for a Samurai or Caveman, a
kitten for a Wizard, otherwise the game's coin between kitten and little dog, which the library draws). A message that names
a monster as the hero's own confirms a pet and its species: "You swap places with your kitten", "You stop.  Your little dog
is in the way!", the default dog names of dog.c (Slasher, Hachi, Idefix, Sirius) and any name a swap shows, a djinni's
"Thank you for freeing me!" (potion.c: tamed), and a named pet acting ("Hachi yelps!"). A grown form seen later is the same
pet (little dog, dog, large dog; kitten, housecat, large cat; pony, horse, warhorse). A pet is dropped when the hero kills
it ("You kill the poor kitten!", "You hear the rumble of distant thunder"), when it dies out of sight ("You have a sad
feeling for a moment"), starves, or "is killed" in view, and when the hero's hits on it (uhitm.c hmon_hitmon abuse_dog:
tameness falls by one per hit from 10, 5 for a wild species) have used up its tameness. A pet stays where it was last
seen: it is dropped when the hero leaves that level (one that followed down the stairs is seen again at once; the alignment
ledger, section 5, hears of each drop as a pet that may go wild), and it is
exported only within PET_WINDOW turns of its last sighting, since a pet left behind on the same level drifts off and goes
wild unseen. The window, 300, was learned on the 400 held-out engine replays (fp 22, fn 72 of 21,749 checkpoints;
100 and 500 are worse, pets following on stairs and returns to a left pet's level do not help). An early "The kitten ..."
or "The little dog ..." names the unconfirmed starting pet's species (78 of 78 right within 50 turns on the held-out
replays). The library emits each exported pet as `pet SPECIES [name=NAME]`; the starting pet only within its first 50
turns until a message confirms it.

## 3. The end of the game (`reconcile.c`)

With a dump, the last state is compared with it: status fields, the inventory letter by letter (presence, type
relation, quantity, BUC and enchantment where the tracker had them, worn state), the Final Attributes and Final Status
(only properties enlightenment can report: no energy regeneration line exists, and protection shows only as a
defense bonus, cmd.c attributes_enlightenment, so the tracker's counts while it holds divine protection or a worn ring
of protection whose enchantment is known and not 0; the Final Status's other wordings, a death's own cause such as "You
died from terminal illness." and "You had wounded legs." are read as cmd.c status_enlightenment writes them), and the
wish count. The appearance-to-type pairs found this way are written into
every row as `id`: shuffled appearances are fixed for the whole game, so this holds for items held earlier too. The
end-of-game disclosure on screen is kept apart (`final_identified`, `final_attributes`) and never applied to the state.
The state is frozen at the first end message; life saving ("But wait...", "Your medallion begins to glow!", end.c
done savelife) lifts it, and so does a death with no disclosure after it while the turn counter goes on (its lines
missed).

## 4. Levels and branches (`levels.c`)

The status line shows the depth, the quest (`Home N`), Fort Ludios and the planes, but not the Gnomish Mines, Sokoban,
Gehennom or Vlad's Tower; they are recovered from the map.

**Identity.** Every change of the status location starts an arrival. The game redraws the remembered map of the level
arrived on, so the first clean frame (no window over the map) is compared with every level already seen at that
location: a level whose remembered map is redrawn unchanged (at least 70% of its cells, cells under a monster or
object left out) is a revisit. Fallbacks: the same stairs from the same level as before with nothing on screen
contradicting (a forgotten map: amnesia); a level seen as nothing (blind, dark) is reused; a visit too short to tell is
attached when the same stairs are taken again. A level's map is not overwritten by a frame that does not resemble it
(the next level's map can reach the screen one frame before the status line).

**Labels**, at the end of the game:
1. Quest, Ludios and the endgame from the status line.
2. The fixed special-level maps (`nethack/level_maps.json` from dat/*.des: Sokoban, Minetown 1/5/6, Mines' End 1/2,
   Medusa, the Castle, the Big Room, the Valley, the demon lairs, the Sanctum, the Wizard's Tower and its fakes,
   Vlad's Tower): wall and water cells correlated over all placements, contradicting cells (the level's walls on the
   template's floor, floor on its walls) charged 4 times. Sokoban must cover 70% (it is premapped) and be first
   entered going up; the Castle and the Big Room 20%; others 35%.
3. Landmark messages: the Valley arrival, Moloch's Sanctum, Delphi, the Rogue level, the quest leader's call (the
   portal level), the vibrating square; temples and shops (Minetown). Arrival messages printed before the status line
   changes go to the level entered.
4. The Oracle by its four fountains in a diamond.
5. Gehennom from the Valley (or the Castle + 1) down; the Castle is the level above the Valley; Vlad's Tower by its
   maps, by stairs from a tower level, or a small (at most 25 columns) second level at a Gehennom depth first entered
   going up.
6. Mines or main dungeon at depths 3-13: the share of horizontal wall in runs of at least 5 (rooms about 0.9, caves
   about 0.15; undecided when little is seen); mazes at 9-14 are the Catacombs (Mines' End 3); then the stairs, in the
   order they were first taken (below a Mines level is Mines, above a main-dungeon level is main dungeon; a conflict
   goes to the stronger evidence), one level of each per depth; temple or shop levels at 5-8 (Minetown) get no style
   vote.
7. Branch entrances from the transitions (`mines`, `sokoban`, `vlad`, `quest`).

Rows get `stats.lv` (the level), `stats.branch` and `stats.special`.

## 5. The ledgers (`ledger.c`)

- **Luck**: every message that changes Luck (prayer and sacrifice outcomes, unicorn gems, killing peacefuls, broken
  mirrors...) is applied from the game's start, with the base from the moon phase and Friday the 13th of the day it
  began; Luck times out toward the base every 300 turns as nh_timeout does, unless a carried luckstone holds it, and
  stays within -10..10. Enlightenment lines and prayer outcomes bound the account. The trajectory's `luck` is the
  account at each step, `null` where it cannot be settled. A gray stone of no known type counts as a luckstone under a
  name the hero gave its kind; alone and unnamed it is one about 3 times in 10 (objects.c: luckstone 10 of the gray
  stones' 38, flint and touchstones made alone 5 times in 6, a luckstone always, mkobj.c mksobj), so only the bounds take
  it, unless it was picked up on the Mines' End level (mines.des puts a luckstone on each variant) or its letter showed
  a luck item before (forgotten) or such a stone (picked up again, it gets its letter back: invent.c assigninvlet); a
  stack of them, or a loadstone (section 2.1), never. A mirror seen to shatter after
  the hero's own throw, kick, zap or spell costs 2 (dothrow.c breakobj). What the screen does not settle is a draw the
  ledger takes by its likeliest value, with `luck_bounds` holding the least and the most of every world those draws allow
  together, each world with its own Luck and anger (the timeout brings them to the base, twice as fast with the god angry):
  cannibalism costs 2 to 5 (eat.c, taken as 3), a failed prayer is too soon (-3 and anger) or too naughty (nothing) by a
  timeout drawn in secret, too naughty only where Luck, the anger or the record as the altar counts it may be below zero
  (pray.c can_pray: negated at the opposite god's altar, halved at another's, the god "You begin praying to" names) and
  too soon only while the counted timeout has not run out, and "You hear something shatter!" after the hero's own kick or
  zap names no mirror. A throne's curse costs 1 or 2 (sit.c), a gem of unsure worth given to a unicorn of another alignment adds
  or takes up to 3 (dothrow.c), and a sacrifice whose corpse went unnamed gains by the least and the most of the corpses
  it could have been. Killing a monster still peaceful costs 1 on a coin flip (mon.c xkilled), which only the lower bound
  takes, and only for a kill by a zap, a spell or a blast: a blow, a throw or a kick turns the victim hostile before it
  dies, as does a ray (zap.c dobuzz: zap_over_floor angers the monster before the ray hits it; a zap with no "The wand
  hits" or "The spell hits" in its command was a ray). The record's ledger says which kills those are, so the two agree: one surely born peaceful and not angered since,
  or one peaceful by a draw; not one that struck at the hero first, was angered before, or that no draw makes peaceful
  (always hostile, of another alignment, of a kind the hero's race hates: makemon.c peace_minded). What a monster's wand breaks ("You hear a nearby zap.", muse.c) is not the hero's doing.
  An own-race sacrifice adds 2, or takes 2 on Moloch's altar (pray.c dosacrifice): the ledger knows each level's altar
  from the last line that described it (under the hero, at the cursor, or "stained" after the blood), and for an altar
  never described takes both. An altar's wrath ("Thou shalt pay, infidel!", pray.c altar_wrath) costs none, 1 or 2.
  A curse that names nothing (a malignant aura, an angry god, a confused scroll) may have cursed the luck item, so the
  extra luck is held unsure (`moreluck_bounds`) until the item is shown again. Play no recording holds, a gap of more
  than 20 turns between sessions or before a recording that starts late, leaves Luck anything within its range.
  In Sokoban, breaking the rules costs 1 each time and prints nothing of it (trap.c sokoban_guilt): squeezing past a
  boulder, breaking one, a scroll of earth, recoil, a jump (told by the hero standing two cells or more away once the
  prompt is answered). The rules end with a level's last hole, which the ledger takes as filled once the hero has been
  on the level above it.
- **Piety**: the prayer timeout starts at 300 and falls by one a turn; a successful prayer resets it (to 350, more once
  crowned or after killing the Wizard), a smiting to 299, a wish adds 100 and a conversion 300, and sacrifices change
  it as pray.c does. The game draws those resets (rnz) and shows nothing, so from the first one `prayer` is the likeliest
  value and `prayer_drawn` says so, until a sacrifice tells the timeout ran out ("a feeling of reconciliation", the
  four-leaf clover). The god's anger (u.ugangr, counted) comes from failed prayers, a pet lost in a trap the hero moved
  it into ("You feel guilty about losing your pet like this.", hack.c: +1 and -15), rejections and the sacrifice outcomes.
  A failed prayer adds 1 when too soon (gods_upset) and nothing when too naughty (angrygods); unless a counted timeout over
  200 or run out settles it, which one is a draw, so `anger_bounds` holds both until a reconciliation or enlightenment meets them.
- **Prayers whose outcome the agents' ESC at --More-- hid**: pray.c dopray says "You are surrounded by a shimmering light."
  at once only when the prayer will succeed (p_type 3, hero not blind), so that line is a success even with "well-pleased"
  unseen; "You finish your prayer." standing alone (no shimmering light before it, no outcome message within two turns
  after it) is a failure. With both hidden, the status line two to eight turns on decides when the hero prayed in a
  major trouble (pray.c fix_worst_trouble): Weak or worse still Weak, or HP still at or below a seventh, is a failure;
  Not hungry with no meal begun since, or HP full, a success. A failure is "too soon" (gods_upset: Luck -3, anger +1)
  for certain when Luck, the record and anger allow nothing else (can_pray's order) or when the god's words need a
  maxanger too naughty cannot reach (pray.c angrygods: rn2 of 3 x anger plus -Luck, or -Luck/3 with Luck positive or the
  record at least 4; "Thou must relearn thy lessons!" needs 3, "Thou hast angered me." 5, "Thou durst call upon me?" 8),
  too naughty when too soon cannot reach it, otherwise too soon when the previous prayer
  was under 100 turns ago (groundtruth_rules: 11 of 16 such, 3 of 222 later); either way angrygods takes the priest's
  protection. An inferred outcome leaves the prayer timeout as it was: the truth's is a draw (rnz(300) after a failure,
  rnz(350) after a success) that the fixed 299 or 350 matches less often than the run-out 0 does (engine tier: 73.2%
  against 69.3% with it set), so drawing it belongs with the prayer row. The step's `devotion` (a priest's "Thou hast been rewarded for thy
  devotion." seen, no angry god since) is the only ground on which an AC the built hero cannot reach is filled with
  divine protection (library.py ac_column, engine/build_ckpts.c; none of the 460 engine games ever had any).
- **The alignment record** is counted from the role's at the start (role.c initrecord: 0 for the Caveman, Priest,
  Tourist, Valkyrie and Wizard, 10 for the rest) by attrib.c adjalign's rule: a gain never takes it past
  ALIGNLIM (10 + turn / 200), a loss is plain. Each kill ("You kill the X!") is worth what makemon.c set_malign gave the
  monster when it was made: its alignment against the hero's, always-hostile and always-peaceful species, Moloch's;
  the quest leader, nemesis and guardians as mon.c xkilled has them. A change of the hero's alignment wipes it to 0
  (attrib.c uchangealign): a conversion, and a helm of opposite alignment put on or taken off, told by its message, by
  the status line's alignment changing, or by that helm (the one "Your mind oscillates" was said of) coming off when the
  message was lost. Offering the Amulet on the high altar of the alignment the status line shows ascends (+10, pray.c
  dosacrifice) even when the recording ends before the choir. A monster the hero attacked while it was peaceful
  is known from the "Really attack?" prompt, from "gets angry!" and from the growl sounds.c prints (hiss, growl, roar,
  buzz, squeal, screech, neigh, wail, scream): each "gets angry!" is setmangry's -1, a growl only when the hero's blow
  landed on or missed that monster within the turn (a growl with no blow is a bystander's or a pet's: 599 of 610 growls
  with a blow moved the record by -1 in the held-out replays, 11 of 12 without did not; one without a blow is still
  charged if the kill follows, or the hero's own blast went off in the command: explode.c angers each monster it leaves
  alive), the prompt only when no anger or growl follows it in the turn and a blow at that monster does (a silent
  species; declined, no blow follows). Each "turns to flee." or exclamation ("Gasp!", "Uh-oh.", "Oh my!", "What?", "Why?") in an anger's turn (or on
  the next frame, when the status line's turn moved under the --More--, unless of the victim's own kind; not one told after
  the hero's next blow, which comes after setmangry's bystanders) is a
  peaceful humanoid that saw the attack and turned hostile too, -1 each (51 of 52 and 17 of 18), and it is remembered as
  angered: the next kill of its species is a born peaceful's worth, as is the next kill of a coaligned humanoid when it
  only exclaimed, or of any coaligned species within 50 turns of an anger by a monster unseen ("It gets angry!"). One
  that is no humanoid only flees (setmangry's same-class branch: no -1). One kill answers for one peaceful, the latest
  that fits; an angered one not killed then stays hostile with its born worth, so a later kill of its species past those
  windows, or after an unseen kill that may have been it, lies between a born peaceful's worth and a hostile's. A pet
  the hero strikes growls too, at no cost (dog.c abuse_dog): a growl of a species a pet with the hero has is skipped.
  setmangry growls once for its victim, before the blow's message; a second growl of the kind in that turn is a bystander
  of the same class at no cost. A growl after "Wait!  There's something there you can't see!" is an anger (uhitm.c
  attack_checks wakes the monster).
  A species that cannot growl (MS_SILENT, not always hostile or peaceful) gives no sign: when coaligned it was peaceful
  by makemon.c peace_minded's draw (3 in 4 or more when strongly aligned, 1 in 2 at alignment 0), so the first blow of a
  fight on one is taken as the -1 and its kill as a peaceful's worth when |alignment| >= 3, and as a hostile's
  otherwise, unless a bystander flees or exclaims in the same turn: only mon.c setmangry stirs bystanders, so the victim
  was peaceful, and each bystander costs -1 and keeps its peaceful worth for a later kill. Such a victim's bystanders
  are told before the blow's own message (uhitm.c hmon_hitmon wakes the victim first); one of the victim's own kind
  fleeing is the victim. A fight with one that struck first is still open while an earlier fight with its kind never
  ended in a kill. A missile that missed angers one time in three (dothrow.c tmiss), so the fight's first blow sure to
  anger after only such misses leaves the record one below the likeliest at most. A missile told landing ("The dagger hits the gnome.") is the hero's blow only after the hero aimed in
  that command and before a monster threw or shot (mthrowu.c thrwmu). makemon.c peace_minded makes some kinds peaceful
  or hostile for sure: always peaceful or of a kind the hero's race loves (role.c: dwarves and gnomes for dwarves and
  gnomes, elves for elves), always hostile or of a kind it hates (gnomes and orcs for humans, orcs for elves and dwarves,
  humans for gnomes; humans, elves and dwarves for orcs). One surely born peaceful that a zap, spell or blast kills
  outright with no anger before dies peaceful (-5 and its worth); a ray angers it first (-1), so of a ray's victims that
  said no anger only a silent beast can have been born peaceful. A pet left behind on a level (the pets' view loses it)
  may go wild keeping its tame worth (dog.c mon_catchup_elapsed_time): any later kill of its kind, or of a kind it grows
  into, lies between that worth and a hostile's. What the screen cannot tell
  leaves the record between two bounds around that value: both cases of a silent species (a kill that is the fight's
  first blow may have died still peaceful, xkilled's -5 in place of setmangry's -1, as may any coaligned victim of a
  zap, spell or blast that said no anger and had not struck at the hero), a victim unseen ("You kill it!") that had not struck at the hero (any
  coaligned peaceful's worth and -5 for a zap, spell or blast; for a blow only a kind that says nothing when angered, a
  silent beast, and -1), the draw of the Elbereth penalty when the record is low. The cap closes the bounds again as
  kills raise both to it. `record_bounds` holds the two while they differ (on the first 60 engine games 66% of the truth's
  keys are settled and 99.9% of those exact; the bounds hold for all the rest). A step carries the health flag
  "alignment unsettled" when the bounds differ and the record is under 33: 20 is the highest record the game tests for
  (crowning in pray.c, the quest's entry in quest.h), and 13 is what one misjudged kill of a weakly aligned species
  moves it (makemon.c set_malign: +3 as a hostile against -9 born peaceful and the first blow's -1). Above that the
  record plays alike wherever it lies in the bounds, but for the odds of a coaligned monster born hostile (makemon.c
  peace_minded, 1 in 16 + record) and of a minion at an altar's conversion. The lower bound itself is no guide: it
  takes every unsure kill at its worst and runs far below the record. On the first 60 engine games the flag marks 3.1%
  of steps, which hold every wrong band of an unsettled record (1,114); settled records have none. A pet killed is "You kill poor X!" (-15 and the pet's worth
  as a peaceful's, the pets' view naming a named one's species) or, when the kill message is hidden, "You hear the rumble
  of distant thunder" with the pet seen last, counted once; a pet gone wild and killed by its name is worth a peaceful's.
  A Monk's "You feel guilty." (eat.c violated_vegetarian; another hero's is read.c's confused punishment, at no cost), a Knight's "You caitiff!", a Samurai's dishonour and a
  lawful's "You feel like an evil coward for using a poisoned weapon." (uhitm.c) -1; a lawful hero's answer to a vault
  guard that is not the hero's name (vault.c, settled when the prompt shows no answer typed) -1; robbing a shop (but a
  Rogue), a Knight's "You feel like a common thief." and refusing to pay for damage (shk.c) -sgn(alignment). A kill
  that a life-saving amulet or a vampire's rising undid ("But wait...", "Maybe not...", mon.c xkilled) moves nothing. A
  minion of the hero's own god ("<kind> of <god>": an angel, an elemental, a demon) that the god's anger sent ("Thou durst
  call upon me?", pray.c angrygods) is made hostile after makemon.c set_malign gave it its kind's worth (minion.c
  summon_minion), peaceful as peace_minded drew it: an angel when the record was not negative, an elemental by a draw
  (other minions, priest.c mk_roamer's, get set_malign's own);
  attacking from an engraved Elbereth -5 (or less when the record is low); an alignment change resets it to 0. The
  god's answers to prayer (well-pleased, pleased, satisfied) and the enlightenment bands anchor it; an answer from a god
  not the hero's own (role.c's pantheon of the role, the alignment the status line shows; a Priest's is drawn, so never)
  was a prayer on that god's altar, pleased at -1 (pray.c pleased). A step's state holds
  the events of its own turn (the kill message and the status line's new T arrive on one frame; the engine's dump at that
  key has the kill: 44,083 of 45,228 record moves in the held-out replays sit on the message's turn). A kill whose message
  the agents' ESC at --More-- hid (a Ranger's volleys: 23% of their kills) shows as the status line's experience points
  rising with no kill message since they were last read (not after "You feel more experienced.", "Yak - dog food!" or a
  fountain's foul water, which give points without a kill): its victim is the monster the hero's blow landed on last
  within the turn (84% right by the record's move in the held-out replays), none when no blow was seen. A humanoid
  bystander that flees where the hero cannot see it (monmove.c monflee tells only what the hero sees) costs its -1 with no
  word: the lower bound takes one such for each anger the hero causes (mon.c setmangry runs its bystanders for every
  peaceful the hero angers); two or more in one anger go past it. A kill of a kind that grows from a smaller one (mondata.c
  grownups: a dwarf lord from a dwarf, an orc-captain from a hill orc) lies between the worths of the kinds it may have been
  born as (makemon.c grow_up keeps set_malign's worth). A chaotic hero seduced ("Time stands still...") +1 (mhitu.c
  doseduce).
- **Nutrition** (u.uhunger) is counted as eat.c gethungry spends it: one a turn unless slow digestion; on odd turns one
  more for regeneration not from an artifact or a polymorphed form (a lycanthrope's animal shape) and one for a load of
  Stressed or worse; on even turns one for the Hunger property, one for conflict not from an artifact, and every 20 turns
  one each for a left ring, an amulet, a right ring and the Amulet (rings only when charged or uncharged by nature); every
  melee attack spends a turn's worth again (hack.c overexertion: gethungry at the move and load of the screen the command
  was given at), a blow told in words of its own (uhitm.c: a bare-handed
  strike that staggers the monster) among them, and so does a kick at a monster (dokick.c maybe_kick_monster); a
  polymorphed form's blows ("You bite", "You sting", "You head butt", "Your tentacles suck") are attacks too, and an
  attack()'s messages (on one frame or the next past its --More--: a form's several blows, two weapons', a kill told
  after a form's blow, uhitm.c hmonas) spend once. Over one
  or two turns between two screens, the hero's action at the earlier one, the count spends and moves as the later one
  shows: a load, ring or property the hero changed holds from the next turn (allmain.c moveloop: gethungry after the
  hero's move); a longer gap is a count or an occupation, which such a change interrupts at its end, and spends as the
  earlier one showed, unless it is a load of Stressed or worse the hero's action took on, whose own slow move (allmain.c
  moveloop: 12 / its movement turns) is the gap. A change shown at a frame stopped at --More-- after the turn counter
  moved (moveloop's turn end: a polymorph, a lycanthrope's change) holds from that turn alone, and one shown on a later
  frame still before the turn's gethungry has the turn recounted, the count without it kept open (the monsters' moves,
  whose messages such frames show too, follow the turn's gethungry); a form lost to harm ("You return to human form!"
  after a blow, polyself.c rehumanize) on a screen of the row's own turn changes the load from the next turn. Meals give it back bite by bite with eat.c's own
  arithmetic (doeat, start_eating,
  bite): a sitting begins at its prompt on what is left of the item (rotten food halved, a rotten corpse quartered; a
  stale egg, "Ugh.  Rotten egg.", is eaten all the same: eat.c fprefx; an orc's whole lembas wafer is cut to 599:
  obj_nutrition), its time rounddiv(eating time x left / nutrition), each bite left / time; a finished meal gives
  exactly time x bite, never the remainder; a stopped one the bites its moves had time for, one a hero move from the
  prompt (a Fast hero's extra moves are a hidden draw, under a load too, which takes its share of both the turn's move
  and the extra one, and one move fewer when the interruption cuts it; a floor meal stopped with the hero elsewhere (a
  teleport) had no bite at the move that found its item gone (eat.c eatfood), one bite fewer, when the frame a --More--
  held before the stop's words already shows the hero gone, and open to it when no such frame shows the order; the turns
  a hero made helpless during a sitting (" seems to be holding you.", "You are frozen by": potion.c, uhitm.c, mhitu.c
  nomul) spent until "You can move again." or the stop have no bite (allmain.c moveloop: no occupation while multi < 0),
  the one it began in open; a stop shown at --More-- may count one turn on, so
  one bite less is open: the count is then the
  likeliest the status's range allows, and the meal's end makes its total exact; a stop seen later than the meal could
  have lasted shows the prompt's turn lagged, since allmain.c moveloop sets no time_botl while running, and opens its
  bites down to the turns since the first bite's screen); a meal the status line shows further on
  than its bites took the bites it needs (a Fast hero's); "You're having a hard time getting all of it down." is the bite
  that reached 1500 (with no first bite's words before it, a whole food ration's; one the count had not reached leaves
  it at 1500 to a bite less one past, eat.c lesshungry); "You resume your meal." goes on with
  the same meal, another prompt on the item begins a new one on what is left; a meal whose item is named only at its
  end, or only when a later eat prompt's letters show which item is gone, gives its bites from its start, less what the
  status line had already raised the count by meanwhile (from its prompt's screen on; a named meal's raises are given
  back at its end, whose bites they were; while it is under way, and to its end when it has no name or its item is a
  guess, the status floors the count but not the draws open, which hold none of its bites or another item's); a race's
  lembas and cram modifiers.
  Where the prompt's answer
  is not on the screen (or the end on the first bite's screen marks its letter a guess), a meal's end picks its item:
  the one taken for it, and when that was a known piece or cannot
  have been it the hero's other pieces of that name, a whole one the pack holds, or whole bites of a partly eaten one no
  piece is known for; the first whose total keeps the count in the status's range, by the time it took (a Fast hero's
  keeps the one taken while it can be). Every other item it can have been stays open: the hero's other pieces of that
  name when the letter is a guess or the piece taken was itself a guess, one the end's turn allows if it shows a turn
  behind (or, at --More--, ahead), and a partly eaten one of unknown remainder (or one whose bites a stop left open) as a
  span over every remainder whose eating time the turns allow (0 when it rounds to nothing).
  Food that is not a corpse says "You begin eating" a partly eaten one (eat.c doeat), so a sitting that ends with no
  first bite's words was of a whole one (fprefx is silent on a food ration at 700 and over), and one whose first bite's
  words are fprefx's ("This food really hits the spot!", "Yak - dog food!", "This X is delicious!") was of a whole one,
  whatever the pack shows of the item after. A meal resumed on a piece whose remainder was never known is open over every
  remainder whose eating time "the last bite" or its absence allows. "Blecch!  Rotten food!"
  names nothing: when the prompt's answer is not known, the first bite is one of those the items the prompt offered
  would give (not a lichen, lizard or Rider corpse, a fortune cookie, or a lembas wafer or cram ration known not cursed:
  eat.c nonrotting_corpse, nonrotting_food; rotten food halved, a corpse quartered; a meal left one bite long ends at
  once with no words:
  start_eating, done_eating(FALSE)), the one most of them give taken and the others open, undone when the meal is named
  after all or knocks the hero out. A knock-out on an unnamed item halves what is left of food that is not a corpse all
  the same (eat.c doeat: consume_oeaten after rottenfood): a partly eaten candidate is halved when it was the only one,
  else both remainders stay candidates until a meal's time picks one; the item becomes the one "You resume your meal."
  goes on with (context.victual.piece, its meal begun anew), one of the knock-out's candidates whose halved meal "the
  last bite" (one bite) or its absence allows, the others open. "You resume your meal." (more than the last bite left:
  usedtime + 1 < reqtime) or
  "the last bite of" rules out the stopped meal's bites that contradict it, counting every stop of the meal since (a
  later stop's bites open from the fewest the earlier ones may have left); with nothing open, the bites it implies the
  stop had, or took back, are open against the meal being another item. A drink gives what potion.c peffects says:
  uncursed water rnd(10) (a draw), booze 10 x (2 + bcsign) (cursed when the hero passes out), fruit juice the same,
  halved diluted ("reconstituted"), and see invisible, which says the same words, nothing; the item's text settles the
  type, blessing and dilution where it is known. A tin gives what "You consume <how> <monster>." names (eat.c
  consume_tin's tintxts; a rotten one nothing, the hero vomits instead), the status on its screen maybe the one
  before it (consume_tin's messages come before its lesshungry). A spell spends its hunger by the power it
  dropped (spell.c), not a drop that lowers the maximum too (exper.c losexp, a drain, or trap.c drain_en, "You feel your
  magical energy drain away"), and each "You fail to cast the spell correctly." a first-level spell's at the least
  (spelleffects spends the whole hunger before the failure, which drops half the power).
  A prayer that fixes hunger ("Your stomach feels content.", or Weak to Not hungry within a few turns of praying with no
  meal, named or not) sets 900 as it ends, three turns after it began (and "You are surrounded by a golden glow." raises
  it to 900 when below: pray.c pleased, init_uhunger), and a prayer in the shimmering light spends
  nothing for those turns (pray.c dopray: u.uinvulnerable), nor one the god is pleased with that a blind hero prayed
  (pleased: p_type 3, no light seen). A hero knocked out by rotten food (from the turn of the bite, the same turn
  included), fainted (for the faint's duration when its message waited at --More-- until it ended, any turn since the
  screen before it possibly unaware) or asleep (from the
  screen before the message that put them to sleep to the one that wakes them:
  timeout.c fall_asleep) spends a turn's first unit one turn in ten (gethungry: Unaware, a hidden draw): the likeliest
  count is taken. The other outcomes of these hidden draws, and the totals of the other items a meal can have been, are
  followed as offsets from the one taken, the draws open at once together as classes: the sum of those that only add (a
  span of offsets once classes are merged for room), and each stopped meal's bites apart, since its meal's end (through
  every stop and resumption) makes the count whole again and takes them out (another item's meal ends at its own
  total). A row's status range drops classes and cuts spans; the count follows the outcome taken while it holds, else
  the class most outcomes are in, and a stopped meal's piece is set by the bites all classes agree on; outcomes that fit
  worse than the one taken (another item by the letter's guess, an unknown remainder, a turn behind, the bite a --More--
  may hide) are kept for the bounds only, apart from the rest. `nutrition_bounds` is the least and most the classes
  allow at each row, narrowed again backwards from every later row through what the count may have moved by between the
  two (a status that set the count anew, a prayer, or no class left stops it), so a later change of status settles the
  rows before it too; the count is kept within them, and within its row's status where they allow. The hunger status on
  the status line is the anchor: whenever the count leaves the status's range (newuhs: Satiated above 1000, Not hungry
  151..1000, Hungry 51..150, Weak 1..50, Fainting at 0 and below) it is pulled back to the edge it crossed, so it is
  exact at every change of status; while a meal can still be under way, and on the turn it ends, the status shown may
  lag (eat.c newuhs holds it while eating), so only its lower edge holds then, and a frame stopped at --More-- after the
  turn counter moved and before the turn's gethungry (allmain.c moveloop: timeouts, sounds and the like come first)
  shows the status of the count before that turn's spending.
  The same ledger exports per step what is left on each partly eaten item (`eaten`: base, letter, left), its pieces kept
  to the pack's partly eaten items row by row (a piece whose letter is gone goes to an item of its name that has none,
  those whose item just went before those already waiting, the latest first; else it waits with no letter while its
  letter holds a whole one of its name or it is the meal "You resume your meal." goes on with, or is dropped, and comes
  back if an item of its name returns to its letter before another item takes it: invent.c assigninvlet keeps an
  object's letter), exported those with a letter first, which the library puts on the item as `left=N` so ph_build sets
  oeaten and the weight to match (a lichen corpse of 200 nutrition, eating time 3: 134 left after one bite, weight 13 of
  20); an item whose remainder it is not sure of is flagged `u` in the step's inventory (`docs/outputs.md`), among them
  the pieces a meal whose letter the screens did not show (or showed as a guess) may have been, the letter's own when
  the meal is taken for another; a stack's piece splits off to a letter of its own (eat.c touchfood), so a stack left
  whole doubts only its count. Each piece also carries whether it went rotten: eat.c rottenfood sets orotten only when
  the world spins, so the knock-out makes it rotten; a sitting begun with no "Blecch!" on food that is not a corpse shows
  it was not (doeat's test, once true of rotten food, stays true); found partly eaten, after a "Blecch!" whose end was
  not seen, or a candidate of an unechoed answer the world spun on (a single whole one until a listing shows it), it is
  not known; food that cannot rot never is (nonrotting_corpse, nonrotting_food, fortune cookies). And it carries the
  stacks it may have split from, as the pack before the sitting showed them (the answer's letter, else every whole one
  of its name, and kit letters not yet shown): mkobj.c splitobj copies bknown and rknown together, so the BUC word the
  piece shows picks which, and the hero knows its proofing where those agree; a partly eaten item no piece is known for
  takes the stacks of its name the pack showed before it appeared (not one a message announced). Where which item a
  piece of a name is was a guess, its pieces' marks hold only where all of them, and any item of the name no piece is
  known for, agree. A stop behind the
  agents' ESC at --More-- is taken where the count had it when the next meal begins; an item the ledger holds no piece
  for gets the bites drawn by their shares in the held-out replays (eating time 3: one bite 51, two 49; 5: 29/38/18/15),
  the game's odds for how far a meal gets before a monster interrupts it.
- **Genocides**: the species genocided by each point, from the genocide prompts and messages. A class prompt's last
  answer in its turn names the class (read.c do_class_genocide: a symbol, or a species' class): every G_GENO species of
  it is wiped; an answer not read takes the class of the first "Wiped out" line after it.

## 6. The trajectory (`snap.c`)

Each row becomes a step of the trajectory (`docs/outputs.md`): items canonicalised by the item-name grammar (the BUC a
listing implies when it shows none: "uncursed" is left out of a charged item whose enchantment or charges show, except
armour and rings; holy water blessed; a priest's listing shows every BUC, so an item of theirs without the word is
uncursed; armour the player called is shown by its kind's word, "helmet called X", whose type is not known: no
`otyp`, objnam.c xname), each unidentified item annotated with the type it turns out to be (from its own
identification later, another item with the same name, the player's own name for it, or the dump; the start-state
library does not use it), the identifications learned so far, the ledgers' values, the profile points and each one's
health. The hunger ledger's marks go on its pieces' items: `ur` a remainder it is not sure of (its letter in the ledger's
unsure mask, or a partly eaten item with no piece; not a stack left whole), `rot` rotten, `uo` rotten or not unknown, and
`rk` set or cleared, or `uk`, by the stacks the piece may have split from.

## 7. Limits

- **tty without inventory views is the hard case.** A player who never opens the inventory gives few resyncs: items
  are mostly right letter by letter, but a whole state is rarely exact. With an occasional `i`, or the curses panel,
  the inventory is close to exact. The trajectory's health flags such states.
- **Messages the player never saw are not recovered**: Norep, `msgtype=hide`, ESC at `--More--` (WIN_STOP). Their
  effects show only at the next listing or prompt.
- **Windows shown and dismissed between two frames** (type-ahead `i` then ESC) are not captured; only message cells
  are watched.
- **Which of several identical pieces was put on** is not on screen: the answer to the prompt is not echoed and
  "You are now wearing <name>." gives no letter (do_wear.c on_msg). It shows only when a later prompt lists them.
- **Silent identifications and gains** (makeknown on wearing a cloak of protection, crowning's resistances, lycanthropy
  from eating) are missed until a listing or the dump.
- **Container contents** are tracked from put-in and take-out messages and menus and "Contents of" windows, and are
  often partial; the dump's container blocks are the end truth.
  - *Put in*: a put-in joins a like stack inside only for a type that stacks at all (objects.c oc_merge; invent.c
    mergable): amulets, rings, wands, armor and spellbooks never do. The message names its container (in_container:
    the(xname)), so a differently named one overrides the open menu's.
  - *Take out*: a take-out that burdens the hero carries the prefix "You have a little/much trouble removing"
    (pickup.c out_container). Item lines (gold's `$ - N gold pieces.` too) are take-outs only while the container is
    open: within the turn after it opened, not during an identification, nor after a pick-up menu or a getobj prompt
    of another command (apply and stash aside). An object leaves as described inside, so it comes off the stack
    described alike (blessed/cursed, enchantment) before another of its kind, and a count beyond that stack comes off
    the next.
  - *Menus*: with menustyle full a take-out list follows a type menu unless the container holds a single category
    (pickup.c menu_loot, query_category), so without that menu on screen a list of several classes, or of one class
    while the kept list holds others, may be filtered: it gives the stacks it shows their counts and adds kinds not
    kept. The rows chosen in a put-in or take-out menu move one by one, each with its message; when the last such
    message waited at `--More--` and the next command began with rows unaccounted, an ESC there hid their messages
    (topl.c WIN_STOP), so those rows move too: not rows with a typed count (`#`), worn armor and accessories, the
    container itself, boxes, boulders, statues, loadstones, leashes, the invocation items, or what could blow up a bag
    of holding.
  - *Where*: a container set down, or opened on the floor without having been carried, keeps a list from then on
    (partial unless its name said empty, objnam.c doname), so #loot put-ins reach it when it is picked up; an #adjust
    swap carries a list to the new letter. A container put into another keeps its list under the outer one's number,
    so bags nested in bags are listed to any depth. Alike containers (same name) differ only in the counts listings
    show: a kept list a listing shows to be another alike container's moves there, the one put in is the one whose
    kept list has the count its name shows, and among alike empty ones put into without their menu seen any is as
    good as another.
  - *Losses*: a cursed bag of holding loses objects as it is opened (pickup.c boh_loss: "X has vanished!", "You see X
    disappear!"); they leave the carried bag of holding holding such an object, else the one on the floor just
    offered for #loot.
  - *Hidden*: the kept list holds one outcome where the screen shows none. "Water gets into your X!" names the
    container, then each scroll, spellbook and potion stack inside fades or dilutes, and iron rusts, unless (Luck + 5)
    > rn2(20), silently (trap.c water_damage); the list keeps them as they were. A put-in beside an alike stack merges
    only when the fields the screen hides agree (invent.c mergable: a blessed/cursed the hero does not know, a tin's
    contents, a scroll of scare monster's spe); the list merges by what shows. A found container holds what mkobj.c
    mkbox_cnts drew until it is opened. Lists carry no per-stack flag, so the scoreboard counts their stacks as they
    stand (`bag stack`), apart only where the list is partial.
- **Before curses borders are drawn**, the welcome line can scroll away: a curses game without the hero from its
  xlogfile line reads the role from the rank title, but not the race. A curses game played without the inventory
  panel starts with no kit, so the inventory is empty until a listing.
- **Not used**: price identification (shop quotes) and engrave hints that narrow a wand to a set of types.
- **Random and never shown**, so a rule in the start-state library rather than a count: the prayer timeout after a
  prayer (rnz), whether a bad prayer angered the god, the hidden fields of items never identified, the remaining
  duration of a timed effect whose end the recording does not show. Fields a draw or an unechoed answer may have changed
  since they were shown carry their own flags (2.1), never the whole item; a restored session flags every item only
  when turns before it went unrecorded (save.c and restore.c keep the objects as they were).
- **Agents' recordings** (groundtruth/) hide messages with ESC at `--More--`; players read on. The engine tier of the
  scoreboard is therefore a floor for message-dependent fields.
- **Conduct counters** count what was displayed: open (lower bounds) after play no recording holds, polypiles after a
  possible polymorph zap; the xlogfile's conduct bits are exact.
- **No turn counter without the `time` option**: rows are then keyed by frame, with `turn: null`.
