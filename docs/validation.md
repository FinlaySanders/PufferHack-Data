# Validation

How right the tracker is, and how that was measured. The current numbers come first; the earlier ones were measured
while the tracker was written, in Python, against engine ground truth and the local games. Their harnesses
(`validation/`, `eval/`, `gt/`, `gtmsg/`, `check/levels_dumplog.py`) are in the history at commit 16777d3; the tracker
has been extended since, so they describe the parts they measured, not today's whole tracker.

## 1. The scoreboard (current)

`scoreboard.py` measures every field a start state is made of, in two ways, and prints one table (right / no value / wrong
per field; every disagreement is kept in `PHDATA/scoreboard/TIER.json`, `--show FIELD` lists them):

- **Human games, against the dump** (`sample`: 515 local games in 3 minutes; `full`: all of them): the tracker's end
  state against every section of the end-of-game dump: items and bag stacks (type, count, blessed/cursed, enchantment,
  charges, erosion, worn), HP, energy, AC, gold, level, attributes and their bases, hunger, encumbrance, Luck and
  alignment bands, properties, genocides, wishes.
- **Engine games, against exact truth** (`engine`: 200 games in four minutes, logs 0-59 and 1560-1699 of the
  trained-agent corpus). The first 60 are development games, traced while rules were written; the 140 from logs
  1560-1699 never were, and the headline numbers come from them alone (the scoreboard's `heldout`).
  `groundtruth/replay.c` plays recorded trained-agent games again on PufferHack, with an inventory or spell-menu view
  every 25 keys as human players look at their pack, and writes the recording (NAO's format) and the hero's true state
  at the end of every turn (`ph_hero_dump`: every object's true fields, nutrition, timeouts, base attributes, Luck,
  alignment, prayer, flags, conduct, pets, lycanthropy, discoveries). The tracker reads only the recording. Every 50
  turns a start is built from its state exactly as `library.py` builds one, and the engine's description of the built
  hero is diffed against the real hero's: every line of the export, nothing picked by hand (a line kind the comparison
  does not know is reported as `unparsed`). Item fields the hero may not know are split by whether they knew; what they
  did not know, the start draws by a rule, and those rows are expected to differ.

The engine tier is the complete check: it covers fields no dump shows, and a gap anywhere in the pipeline (tracker,
`library.py`, `ph_build`) shows as a wrong field. The human tier shows the same tracker on real terminals and real play.
The baseline before the fixes (2026-12-02, tracker f40edd2) is in `PHDATA/scoreboard/engine_diff_baseline.json`.
Sources and checks stay apart: the tracker's identification rules are learned from other engine replays (logs 60-1559,
1,500 games in `PHDATA/groundtruth_rules`, `nethack/tools/build_discovery.py`) and from the engine using each type
(`identify_corpus.c`), never from the 140 held-out games. The same replays give the odds a start state draws
from where the game shows a fact but not its number: the time left on a timed condition (`nethack/timeouts.json`,
`build_timeouts.py`; the row `property timed` checks that the condition runs, `property timeout (drawn)` is the draw).
Three build-side artefacts the tier found (2026-12-03) are handled in `ph_build`: the spec's attributes are the status
line's values, so a Weak hero's St and a wounded-legged one's Dx are set one above them (the game shows ATEMP -1 on
the base); the build's own u_init rolls the role's kit, whose weapons start at Basic for free, so a skill the spec sets
below that level gives its slots back (a Barbarian's two-handed sword kit against the real battle-axe one, 117 wrong
`slots` rows in one game); and the arrival on the built level runs the game's autopickup, so it is off while the hero is
placed (gold and `$?!/` items lying on the arrival square were picked up, 15 wrong `gold` rows). A fourth is handled in
`library.py`: the wish parser cuts a monster's name off the front of a wish (objnam.c readobjnam), so "Uruk-hai shield"
made a random shield; the library writes that type by its appearance.

Every field, as `scoreboard.py --write` last wrote it from `docs/status.json` (the README's status table comes from the
same numbers):

<!-- fields: scoreboard.py --write -->
By part, as the README's chart draws it:

| part | exact % | range % | unknowable % | correct % | covered % | human games right % |
|---|---|---|---|---|---|---|
| status line | 100.0 | 0.0 | 0.0 | 99.9 | – | 99.9 |
| attributes | 99.8 | 0.1 | 0.0 | 99.9 | 100.0 | 99.8 |
| inventory | 72.5 | 2.8 | 24.6 | 99.8 | 99.3 | 99.9 |
| item knowledge | 99.3 | 0.3 | 0.2 | 99.9 | – | – |
| properties | 99.5 | 0.0 | 0.4 | 100.0 | – | 99.5 |
| spells and skills | 100.0 | 0.0 | 0.0 | 99.9 | – | – |
| Luck | 96.7 | 3.2 | 0.0 | 99.9 | 100.0 | 99.0 |
| alignment | 77.0 | 22.9 | 0.0 | 99.9 | 99.3 | 99.8 |
| prayer timeout | 6.8 | 93.1 | 0.0 | 100.0 | 100.0 | – |
| nutrition | 77.8 | 22.1 | 0.0 | 99.6 | 98.6 | – |
| conduct | 97.9 | 2.0 | 0.0 | 99.7 | 99.9 | 99.3 |
| pets | 100.0 | 0.0 | 0.0 | 99.4 | – | – |

Every field, engine games held out from rule writing (140), tracker 9267659:

| field | compared | right | no value | wrong |
|---|---|---|---|---|
| games: tracked | 140 | 100.0% | 0.0% | 0.0% |
| Luck | 7,554 | 98.1% | 0.0% | 1.9% |
| Luck: bounds hold | 445 | 100.0% | 0.0% | 0.0% |
| Luck: settled | 7,109 | 99.9% | 0.0% | 0.1% |
| Luck: unsettled | 445 | 67.9% | 0.0% | 32.1% |
| align | 7,554 | 92.0% | 0.0% | 8.0% |
| align: bounds hold | 2,781 | 99.1% | 0.0% | 0.9% |
| align: settled | 4,773 | 99.9% | 0.0% | 0.1% |
| align: unsettled | 2,781 | 78.5% | 0.0% | 21.5% |
| alignment record (band) | 7,554 | 99.3% | 0.0% | 0.7% |
| anger | 7,554 | 99.3% | 0.0% | 0.7% |
| anger: bounds hold | 679 | 100.0% | 0.0% | 0.0% |
| anger: settled | 6,875 | 100.0% | 0.0% | 0.0% |
| anger: unsettled | 679 | 92.5% | 0.0% | 7.5% |
| attribute base | 45,324 | 100.0% | 0.0% | 0.0% |
| attribute base: bounds hold | 158 | 100.0% | 0.0% | 0.0% |
| attribute base: settled | 45,166 | 100.0% | 0.0% | 0.0% |
| attribute base: unsettled | 158 | 99.4% | 0.0% | 0.6% |
| attribute shown | 45,324 | 100.0% | 0.0% | 0.0% |
| bag stack (partial list): present | 155 | 0.0% | 0.0% | 100.0% |
| called type | 1 | 0.0% | 100.0% | 0.0% |
| conduct | 83,094 | 99.7% | 0.0% | 0.3% |
| conduct: bounds hold | 170 | 99.4% | 0.0% | 0.6% |
| conduct: lower bound holds | 1,503 | 100.0% | 0.0% | 0.0% |
| conduct: settled | 81,421 | 99.8% | 0.0% | 0.2% |
| discovery | 228,778 | 99.6% | 0.0% | 0.4% |
| enc | 7,554 | 98.3% | 0.0% | 1.7% |
| enc: polymorphed form | 35 | 8.6% | 0.0% | 91.4% |
| enc: settled | 5,042 | 99.8% | 0.0% | 0.2% |
| enc: unsure or drawn weights | 2,477 | 96.5% | 0.0% | 3.5% |
| exp | 7,554 | 100.0% | 0.0% | 0.0% |
| gold | 7,554 | 100.0% | 0.0% | 0.0% |
| hero | 7,554 | 100.0% | 0.0% | 0.0% |
| hp | 7,554 | 100.0% | 0.0% | 0.0% |
| hpmax | 7,554 | 100.0% | 0.0% | 0.0% |
| hunger | 7,554 | 100.0% | 0.0% | 0.0% |
| item (unsure): blessed/cursed (hero does not know) | 932 | 89.8% | 0.0% | 10.2% |
| item (unsure): blessed/cursed (hero knows) | 367 | 99.2% | 0.0% | 0.8% |
| item (unsure): charges (hero does not know) | 3 | 33.3% | 0.0% | 66.7% |
| item (unsure): charges (hero knows) | 13 | 69.2% | 0.0% | 30.8% |
| item (unsure): enchantment (hero does not know) | 124 | 66.1% | 0.0% | 33.9% |
| item (unsure): enchantment (hero knows) | 155 | 100.0% | 0.0% | 0.0% |
| item (unsure): erodeproof (hero does not know) | 900 | 100.0% | 0.0% | 0.0% |
| item (unsure): erodeproof (hero knows) | 309 | 100.0% | 0.0% | 0.0% |
| item (unsure): erosion | 327 | 100.0% | 0.0% | 0.0% |
| item (unsure): extra | 603 | 0.0% | 0.0% | 100.0% |
| item (unsure): greased | 1,209 | 100.0% | 0.0% | 0.0% |
| item (unsure): hero has seen | 1,233 | 100.0% | 0.0% | 0.0% |
| item (unsure): hero knows blessed/cursed | 1,299 | 100.0% | 0.0% | 0.0% |
| item (unsure): hero knows enchantment/charges/contents | 1,208 | 97.4% | 0.0% | 2.6% |
| item (unsure): hero knows enchantment/charges/contents (type drawn) | 1 | 100.0% | 0.0% | 0.0% |
| item (unsure): hero knows proofing | 1,263 | 100.0% | 0.0% | 0.0% |
| item (unsure): present | 12,725 | 99.1% | 0.0% | 0.9% |
| item (unsure): quantity | 18,572 | 91.8% | 0.0% | 8.2% |
| item (unsure): quantity: bounds hold | 17,851 | 99.3% | 0.0% | 0.7% |
| item (unsure): recharged (hero does not know) | 3 | 100.0% | 0.0% | 0.0% |
| item (unsure): recharged (hero knows) | 13 | 100.0% | 0.0% | 0.0% |
| item (unsure): rotten (food) | 2,238 | 96.1% | 0.0% | 3.9% |
| item (unsure): type (hero does not know) | 96 | 74.0% | 0.0% | 26.0% |
| item (unsure): type (hero knows) | 1,137 | 98.9% | 0.0% | 1.1% |
| item (unsure): weight | 39,152 | 85.4% | 0.0% | 14.6% |
| item (unsure): worn/wielded | 1,209 | 97.7% | 0.0% | 2.3% |
| item: blessed/cursed (hero does not know) | 207,728 | 72.9% | 0.0% | 27.1% |
| item: blessed/cursed (hero knows) | 78,859 | 100.0% | 0.0% | 0.0% |
| item: charges (hero does not know) | 16,458 | 13.1% | 0.0% | 86.9% |
| item: charges (hero knows) | 1,767 | 100.0% | 0.0% | 0.0% |
| item: enchantment (hero does not know) | 62,949 | 62.8% | 0.0% | 37.2% |
| item: enchantment (hero knows) | 41,158 | 99.9% | 0.0% | 0.1% |
| item: erodeproof (hero does not know) | 239,239 | 100.0% | 0.0% | 0.0% |
| item: erodeproof (hero knows) | 47,438 | 100.0% | 0.0% | 0.0% |
| item: erosion | 225,220 | 100.0% | 0.0% | 0.0% |
| item: extra | 178 | 0.0% | 0.0% | 100.0% |
| item: greased | 286,677 | 100.0% | 0.0% | 0.0% |
| item: hero has seen | 286,653 | 100.0% | 0.0% | 0.0% |
| item: hero knows blessed/cursed | 286,587 | 100.0% | 0.0% | 0.0% |
| item: hero knows enchantment/charges/contents | 282,994 | 99.9% | 0.0% | 0.1% |
| item: hero knows enchantment/charges/contents (type drawn) | 3,683 | 59.7% | 0.0% | 40.3% |
| item: hero knows proofing | 286,623 | 100.0% | 0.0% | 0.0% |
| item: present | 276,214 | 99.7% | 0.0% | 0.3% |
| item: quantity | 269,314 | 100.0% | 0.0% | 0.0% |
| item: recharged (hero does not know) | 16,458 | 100.0% | 0.0% | 0.0% |
| item: recharged (hero knows) | 1,767 | 100.0% | 0.0% | 0.0% |
| item: rotten (food) | 60,101 | 100.0% | 0.0% | 0.0% |
| item: type (hero does not know) | 111,299 | 35.9% | 0.0% | 64.1% |
| item: type (hero knows) | 175,354 | 100.0% | 0.0% | 0.0% |
| item: weight | 247,051 | 99.8% | 0.0% | 0.2% |
| item: weight (contents unknown) | 186 | 21.0% | 0.0% | 79.0% |
| item: weight (type drawn) | 1,497 | 64.1% | 0.0% | 35.9% |
| item: worn/wielded | 286,677 | 99.9% | 0.0% | 0.1% |
| lycanthropy | 7,554 | 100.0% | 0.0% | 0.0% |
| moreluck | 7,554 | 99.5% | 0.0% | 0.5% |
| moreluck: bounds hold | 49 | 100.0% | 0.0% | 0.0% |
| moreluck: settled | 7,505 | 100.0% | 0.0% | 0.0% |
| moreluck: unsettled | 49 | 24.5% | 0.0% | 75.5% |
| nutrition | 7,554 | 95.5% | 0.0% | 4.5% |
| nutrition: bounds hold | 1,674 | 98.6% | 0.0% | 1.4% |
| nutrition: settled | 5,880 | 99.7% | 0.0% | 0.3% |
| nutrition: unsettled | 1,674 | 80.8% | 0.0% | 19.2% |
| pets | 7,554 | 99.5% | 0.0% | 0.5% |
| prayer | 7,554 | 70.6% | 0.0% | 29.4% |
| prayer: bounds hold | 6,758 | 100.0% | 0.0% | 0.0% |
| prayer: counted | 514 | 100.0% | 0.0% | 0.0% |
| prayer: drawn | 7,040 | 68.5% | 0.0% | 31.5% |
| progress flag | 4 | 0.0% | 0.0% | 100.0% |
| property held | 23,649 | 99.3% | 0.0% | 0.7% |
| property held: drawn | 202 | 45.5% | 0.0% | 54.5% |
| property held: settled | 23,442 | 100.0% | 0.0% | 0.0% |
| property held: unsure | 5 | 0.0% | 0.0% | 100.0% |
| property timed | 178 | 91.6% | 0.0% | 8.4% |
| property timed: drawn | 18 | 44.4% | 0.0% | 55.6% |
| property timed: settled | 155 | 100.0% | 0.0% | 0.0% |
| property timed: unsure | 5 | 0.0% | 0.0% | 100.0% |
| property timeout (drawn) | 168 | 76.8% | 3.0% | 20.2% |
| protection | 7,554 | 100.0% | 0.0% | 0.0% |
| pw | 7,554 | 100.0% | 0.0% | 0.0% |
| pwmax | 7,554 | 100.0% | 0.0% | 0.0% |
| skill level | 169,905 | 99.9% | 0.0% | 0.1% |
| slots | 7,554 | 99.9% | 0.0% | 0.1% |
| spell known | 3,550 | 99.8% | 0.0% | 0.2% |
| spell retention | 3,542 | 99.8% | 0.0% | 0.2% |
| spellprot | 7,554 | 100.0% | 0.0% | 0.0% |
| starts: built | 7,555 | 100.0% | 0.0% | 0.0% |
| turn | 7,554 | 100.0% | 0.0% | 0.0% |
| xl | 7,554 | 100.0% | 0.0% | 0.0% |

Human games (515), against their dumps:

| field | compared | right | no value | wrong |
|---|---|---|---|---|
| games: recorded to the end | 515 | 98.3% | 0.0% | 1.7% |
| games: tracked | 515 | 100.0% | 0.0% | 0.0% |
| Luck (band) | 506 | 96.6% | 0.0% | 3.4% |
| Luck (band): bounds hold | 431 | 99.3% | 0.0% | 0.7% |
| Luck (band): settled | 75 | 98.7% | 0.0% | 1.3% |
| alignment record (band) | 506 | 99.8% | 0.0% | 0.2% |
| alignment record (band): bounds hold | 326 | 100.0% | 0.0% | 0.0% |
| alignment record (band): settled | 180 | 100.0% | 0.0% | 0.0% |
| armour class | 506 | 100.0% | 0.0% | 0.0% |
| attribute base | 2,982 | 92.1% | 7.6% | 0.3% |
| attribute base: bounds hold | 228 | 100.0% | 0.0% | 0.0% |
| attribute base: settled | 2,754 | 99.7% | 0.0% | 0.3% |
| attribute base: unsettled | 228 | 76.8% | 0.0% | 23.2% |
| attribute shown | 3,036 | 99.9% | 0.0% | 0.1% |
| bag stack (partial list): blessed/cursed | 16,891 | 82.4% | 17.6% | 0.0% |
| bag stack (partial list): present | 17,256 | 97.9% | 0.0% | 2.1% |
| bag stack (partial list): quantity | 16,891 | 98.7% | 0.0% | 1.3% |
| bag stack (partial list): type | 16,891 | 93.0% | 7.0% | 0.0% |
| bag stack: blessed/cursed | 18,350 | 84.5% | 15.5% | 0.0% |
| bag stack: present | 18,381 | 99.8% | 0.0% | 0.2% |
| bag stack: quantity | 18,350 | 99.8% | 0.0% | 0.2% |
| bag stack: type | 18,350 | 94.4% | 5.6% | 0.0% |
| encumbrance | 506 | 100.0% | 0.0% | 0.0% |
| energy points | 506 | 99.8% | 0.0% | 0.2% |
| experience level | 487 | 100.0% | 0.0% | 0.0% |
| experience points | 497 | 55.3% | 44.7% | 0.0% |
| experience points: bounds hold | 222 | 100.0% | 0.0% | 0.0% |
| experience points: settled | 275 | 100.0% | 0.0% | 0.0% |
| extra luck | 506 | 99.2% | 0.0% | 0.8% |
| extra luck: bounds hold | 169 | 100.0% | 0.0% | 0.0% |
| extra luck: settled | 337 | 99.1% | 0.0% | 0.9% |
| genocided species | 5,647 | 99.3% | 0.0% | 0.7% |
| genocided species: lower bound holds | 146 | 100.0% | 0.0% | 0.0% |
| genocided species: settled | 4,066 | 99.4% | 0.0% | 0.6% |
| god angry | 506 | 99.8% | 0.0% | 0.2% |
| gold | 506 | 100.0% | 0.0% | 0.0% |
| hit points | 506 | 99.8% | 0.0% | 0.2% |
| hunger status | 506 | 100.0% | 0.0% | 0.0% |
| item (unsure): blessed/cursed | 1,958 | 87.8% | 7.9% | 4.2% |
| item (unsure): charges | 711 | 84.5% | 0.1% | 15.3% |
| item (unsure): enchantment | 19 | 94.7% | 5.3% | 0.0% |
| item (unsure): erodeproof (hero does not know) | 38 | 100.0% | 0.0% | 0.0% |
| item (unsure): erodeproof (hero knows) | 11 | 100.0% | 0.0% | 0.0% |
| item (unsure): erosion | 49 | 100.0% | 0.0% | 0.0% |
| item (unsure): present | 143 | 100.0% | 0.0% | 0.0% |
| item (unsure): quantity | 164 | 95.7% | 0.0% | 4.3% |
| item (unsure): quantity: bounds hold | 115 | 100.0% | 0.0% | 0.0% |
| item (unsure): type | 142 | 57.7% | 42.3% | 0.0% |
| item (unsure): worn/wielded | 49 | 100.0% | 0.0% | 0.0% |
| item: blessed/cursed | 16,634 | 89.7% | 10.1% | 0.2% |
| item: charges | 4,470 | 72.0% | 27.9% | 0.1% |
| item: enchantment | 5,207 | 95.3% | 4.7% | 0.0% |
| item: erodeproof (hero does not know) | 13,005 | 99.6% | 0.0% | 0.4% |
| item: erodeproof (hero knows) | 5,538 | 100.0% | 0.0% | 0.0% |
| item: erosion | 18,543 | 100.0% | 0.0% | 0.0% |
| item: present | 18,466 | 99.9% | 0.0% | 0.1% |
| item: quantity | 18,428 | 99.9% | 0.0% | 0.1% |
| item: type | 18,450 | 94.4% | 5.6% | 0.0% |
| item: worn/wielded | 18,543 | 99.9% | 0.0% | 0.1% |
| max energy points | 506 | 100.0% | 0.0% | 0.0% |
| max hit points | 506 | 100.0% | 0.0% | 0.0% |
| properties | 9,309 | 98.6% | 0.0% | 1.4% |
| properties: drawn | 55 | 0.0% | 0.0% | 100.0% |
| properties: settled | 9,184 | 99.6% | 0.0% | 0.4% |
| properties: unsure | 70 | 48.6% | 0.0% | 51.4% |
| wishes made | 506 | 97.8% | 0.0% | 2.2% |
| wishes made: lower bound holds | 146 | 100.0% | 0.0% | 0.0% |
| wishes made: settled | 360 | 98.9% | 0.0% | 1.1% |
<!-- /fields -->

## 2. The draws (2026-12-04)

`library.py build --draws K` builds each start K times, each a draw of what the screen left open (`library.py sample`).
Where the game has a rule, the draw is the rule: the prayer timeout replays its draws since it was last known exactly
(`prayer_draws`: rnd.c rnz at the hero's level's cap, one off each turn), a curse spell picks as sit.c rndcurse does. Where
the doubt is what an unseen action did (which candidate an unseen use or zap took from, how far an unseen kill or meal
moved a counter), the draw takes the odds the 1,500 rule games give (`nethack/draw_odds.json`, `scoreboard.py calibrate
fit`): how far the truth fell from the tracker's own value, by the bounds' width and the edge the tracker's value sits at,
and how often an unseen use or charge left the items as the tracker holds them. Every other draw a spec makes (an
unidentified item's type, experience points, a timeout, a meal's remainder, a pet) takes the draw's own seed; draw 0 keeps
the start's own one.

`scoreboard.py calibrate heldout 20`: 20 draws at each point of the 140 held-out games where the tracker held a value
open, against the truth. A number's truth should fall in the draws' middle 80% four times in five (ties split at random);
an item doubt's outcomes the draws give p should come true p of the time. Tracker 6d83092.

| value | open points | truth in the draws' middle 80% | below, above it | the tracker's own value exact |
|---|---|---|---|---|
| prayer timeout | 6,759 | 80.3% | 10.6%, 9.1% | 67.1% |
| alignment record | 2,781 | 77.2% | 10.0%, 12.8% | 78.5% |
| god's anger | 680 | 76.8% | 9.6%, 13.7% | 92.5% |
| nutrition | 1,674 | 74.2% | 12.2%, 13.6% | 80.8% |
| Luck | 445 | 71.9% | 18.9%, 9.2% | 67.9% |

| count after an unseen use (28,921 doubted items): odds given | 5% | 12% | 22% | 32% | 42% | 52% | 62% | 72% | 83% | 96% |
|---|---|---|---|---|---|---|---|---|---|---|
| came true | 5.5% | 9.9% | 16.9% | 27.8% | 40.6% | 56.1% | 68.9% | 78.1% | 85.4% | 92.3% |

The prayer timeout, drawn by the game's own rule, is calibrated, and so are counts after unseen uses. The counters drawn
by the rule games' odds are a little too sure: their truth falls outside the draws' middle 80% a quarter of the time
rather than a fifth. Blessed or cursed after a curse spell (6 items) and charges after an unseen zap (13) are too few in
the held-out games to tell. A single value (the tracker's own) would put the truth in that middle 80% only where it is
exact, four times in five at best (63% for the alignment record).

## 3. The end state against the dump

`check.py` tracks every game that has a dump and compares the tracker's end state with it: carried items and bag
stacks, letter by letter. An item the game never identified is right when the tracker has it with the right class.
CI measures the fixture games on every push, and `check.py --full` all local games.

<!-- accuracy: check.py --write -->
| games | recorded to the end | carried items right | bag stacks right | games with every bag stack right |
|---|---|---|---|---|
| `fixtures/` (CI, every push) | 10 of 10 | 390/393 = 99.2% | 541/568 = 95.2% | 5/10 |
| 7,981 NAO games with a dump, run locally (bcec9c7) | 7793 of 7981 | 282973/284327 = 99.5% | 515491/539718 = 95.5% | 867/7539 |
<!-- /accuracy -->

Most of what the bag column misses is out of the tracker's reach. In a sample of 300 games (20,629 bag stacks), 3.1% were
in bags the recording never showed in full (one page of a long menu, or a bag never opened on screen), against 1.4% the
tracker got wrong, mostly in bags whose contents changed after they were last shown. More measurements, and the
earlier ones, are in `docs/validation.md`.

## 4. The C tracker against the Python one (2026-11-29)

The tracker was ported from Python (`tracker/*.py`, last at commit dda3e9a) to C. On 310 games (the 10 fixture games
and 300 local 3.6.6 and 3.6.7 games with dumps) the C wrote the same trajectory line for line, the same health at
all 32,294 profile points and the same accuracy counts, except for 2 games where the Python's branch labels depended
on its set iteration order (`levels.c` now follows the order the stairs were taken). The item-name grammar was
compared on 34,964 texts (`tests/data/doname.jsonl.gz`, `tests/test_doname.py`), the patterns against Python `re`
on every pattern and test text (`tests/test_patterns.py`).

The one change made since then on purpose: NAO's 3.6.6 builds print 3.6.7's priest protection line
(`docs/inputs.md` section 6), which neither tracker read; with it, 208 of the 310 games gain divine protection where
the hero bought it, and nothing else changes.

## 5. Route inference (2026-11-29)

`analysis/routes.py` infers where each key item came from; `analysis/validate_routes.py` checks the inference against
the messages of the recordings. On 300 Castle states: `analysis/results/validation_castle.md`.

## 6. Levels and branches (2026-11-14)

- Engine ground truth, the branch of every tracked turn: early games 100%, mid 99.75% (Mines in 23 games), late
  99.62% (Gehennom in 318, Ludios, the quest); level purity 99.97-100%.
- 1,029 human NAO games tracked to the end against their dump's dungeon overview (levels visited per branch, found /
  confirmed): main 99.2 / 98.6%, Mines 97.2 / 97.7%, Sokoban 98.9 / 99.0%, Gehennom 99.5 / 98.7%, Vlad's 99.2 /
  98.5%. Landmarks found: Oracle 98%, Valley 99%, Sanctum 97%, Minetown 96%, Sokoban entrance 95%, Vlad's entrance
  90%, Mines entrance 92%, Rogue level 93%, Castle 90%, Big Room 85%, quest portal 86% (the call comes on arrival; the
  overview names the portal only once it is found).

## 7. First evaluation (2026-11-09)

Before the tracker handled bags, spells and skills, against exact engine ground truth: an engine replayed agent and
scenario key logs and wrote the true state at every key.

| | result |
|---|---|
| engine games, tty, inventory never opened (911 games, 572K command rows): letters recall / precision | 99.0 / 98.9 |
| the same: type known / text exact / quantity / worn | 85.2 / 75.9 / 87.4 / 84.3 |
| held-out engine games with the inventory paged at every turn (150): text / quantity / letter set / whole inventory exact | 99.7 / 99.8 / 95.9 / 90.4 |
| held-out human tty games at 859 full listings (35 NAO games): letters recall / precision / text exact | 99.7 / 98.9 / 97.4 |
| property claims precision | 99.22 |

## 8. The state (2026-11-06)

### 8.1 Human games against their dumps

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

The one 3.6.6 tty sample with a dump, a complete death: DaveT 28/28 letters (18 same, 9 appearance, 1 called), a tty
game where the player opened the inventory now and then.

### 8.2 Engine ground truth

At every command-prompt state of an engine game (non-wizard keys only), the tracker's state at that settled frame was
compared with the true state: letters, visible text, quantity, BUC as shown, worn slots; status stats; active
properties split into intrinsic, extrinsic (and extrinsic whose source item shows its type), and timed. These games
are tty 24x80 3.6.6.

Two settings:
- the plain corpus: the agent key logs as they are. The agents never open the inventory, and they often press ESC at
  `--More--`, which hides the rest of the messages (WIN_STOP): pick-ups whose lines were never shown, gains never
  announced. This is the worst case for a tty tracker.
- the inventory corpus: 42 of those games rebuilt with `i` + ESC
  inserted at about 1 in 4 eligible command waits (never inside a count prefix); `i` takes no game
  time, and 39 of 42 games end on the same turn as the original (the 3 others are still exact ground truth for
  their own key log). Inventory views land about every 100 turns, which is less often than the tty human game PR
  (inventory windows in 3.3% of frames).

| | inventory corpus (42 games, 113K states) | plain corpus (911 games, 1.04M states) |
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

What the remaining differences are:
- Items whose pick-up line was hidden by ESC at `--More--` exist only as placeholders until a prompt or listing
  shows them (corpus `never`/`placeholder` categories).
- Stacks the agents throw one at a time with no message naming the missile (silent throws, then autopickup).
- Eating from one of several same-type stacks, where the messages do not tell which.
- Identifications with no message (makeknown on wear of a cloak of protection, helm of brilliance with spe != 0,
  zap effects on monsters) leave the old appearance until a listing.
- Timed properties without a status-line flag (see invisible from a potion, vomiting).
- Extrinsics of unidentified worn items: true but not knowable from the screen (the end's identities restore them
  after the game when the item is still held).

## 9. The frame layer (2026-11-06)

### 9.1 Engine ground truth (tty)

The engine logged every message string after its window call returned (reached the screen, or stopped by ESC at
`--More--`), and its own recording was converted to NAO's format, one settled frame per input wait.

Corpora:

| corpus | games | frames | what it tests |
|---|---|---|---|
| plain | 64 scen9 late-game (XL 8-16, DL 5-50) | 249,519 | status, messages (wizard setup, wishes, eating, quaffing, theft, polymorph...) |
| human | same games, `hitpointbar,showscore,statushilites:10,hilite_status:...` | 249,519 | status with hilites and bracketed titles |
| three | same games, `statuslines:3,!time,!showexp` | 249,235 | missing fields (on 24 rows the 3rd line is off screen) |
| inv | the 64 logs with 1,728 `i`/`:` + ESC inserted | 161,432 | inventory menus vs `inv_strs`; 43 games diverge where an inserted key lands in a getpos |
| champ | 24 champion-agent games, 2.1K-25K keys, up to 81K turns | 275,514 | natural play: shops, pick-up menus, spells, long runs |
| plain/champ `.ta` | 15% / 10% simulated type-ahead | 210,484 / 248,200 | eviction capture |

Results:

| check | result |
|---|---|
| messages, in order (difflib on the whole game), plain / human / three / inv / champ | 262,142/262,142, 262,142/262,142, 262,142/262,142, 148,782/148,792, 240,598/240,599 |
| tracker messages that are not engine messages | 0, 0, 0, 7, 1 |
| messages on the right wait (the rest are 1 wait early: the hook logs after a putstr that blocked in `--More--`) | 262,133 / 262,142 (plain) |
| type-ahead plain .ta / champ .ta, with capture | 262,142/262,142 / 240,598/240,599 |
| type-ahead without capture | 221,158 / 213,339 |
| status fields at command waits, plain: 21 fields x 43,408 | 20 mismatches: enc 14, hp/hpmax 3+3, all display lag |
| champ: 216,635 command waits | 42 mismatches: hunger 5, turn 37 (`T:25` shown while moves=29 during a multi-turn search), display lag |
| human (hitpointbar, statushilites) | 0 mismatches; `S:` compared on 1,131 frames, dropped as possibly cut on the others (80 columns) |
| tty menus detected at engine menu waits | 664/664, 1,121/1,121, 2,388/2,388 |
| inventory windows (inv) | 721 windows, 11,536 items; 11,509 exact, 27 cut at column 79 (114 flagged `cut`, all prefixes of the truth); 101/101 single-page windows exactly the engine's inventory |
| turn counter at command waits (plain / champ) | 0 / 37 off, all display lag |

- Remaining message differences:
  - inv: the `v` command's build date (`Thu Nov  5`, two spaces from the date); `It reads:` plus a
    quoted marker label kept as one message; 2 getlin prompts that were typed, erased and retyped.
  - champ: one prompt hard-wrapped after `XUXAXA.  ` keeps one space, not two.
  - three: `bad_conds` 18,257 and no `T:`, because the third status line is below row 24 of NLE's
    fixed terminal. Expected.

### 9.2 Human recordings

| check | result |
|---|---|
| final status vs dumplog final status lines, 5 complete games | 0 differences in 18-19 fields each |
| turn counter | never decreases; ends at the xlog turns on the 5 complete games; ends at the expected turn of each first-session file |
| dumplog "Latest messages" (last 50) vs message stream | 230/250. Unmatched: 12 Norep'd `Unknown command '^M'.` repeats (cmd.c:4950, never displayed) and 8 fight lines not visible in any recorded frame |
| inventory menus vs perm_invent on the same frame (2,611 menus) | 38,857/38,859 entries agree; 14,635 entries are beyond the panel height |
| final panel vs dumplog inventory letters | every panel letter is in the dumplog, except items used at the very end (the sacrificed Amulet `p`, 1 more each in 2 games); the panel lacks 11-28 letters because it was full |

## 10. The terminal emulator (2026-11-05)

- Against pyte 0.8.2 (an independent Python VT emulator, extended with SU/SD): characters and cursor equal on every
  mid-game settled frame of 18 recordings (151,432 frames); the only differences are the last 1-3 frames of each file,
  after the alternate screen is left (pyte does not implement it). Colours and attributes equal on 1.63M non-blank
  cells of 3 files.
- Against NLE's converter (libtmt): tty games 100% of frames exact at full size, 85.5% at its 24x80 crop; curses games
  0.1-3.7% exact (84-88% of cells), because libtmt has no scroll regions, scrolls the whole screen on SU/SD, and drops
  256-colour codes (`third_party/libtmt/tmt.c:208, 301-302, 320`). NLE's DEC fold maps corridor `a` to `|`
  (`stripgfx.c:355-356`), so curses-symset corridors come out as walls.

## 11. The catalogue against real messages (2026-11-05)

The "Latest messages" of 391 NAO dumps (3.6.1 to 3.6.6) and the message windows of 9 local recordings:

| corpus | segments | matched | share | entries hit |
|---|---|---|---|---|
| dumplog messages | 19,662 | 4,672 | 23.8% | 97 |
| ttyrec message lines | 231,595 | 45,867 | 19.8% | 282 |
| dumplog inventory rows (`menu_row`) | 14,854 | 14,853 | 100% | |
| dumplog Final Attributes lines | 9,906 | 9,906 | 100% | |
| ttyrec perm_invent rows (`menu_row`, curses `x) item`) | 5,093 distinct | 5,093 | 100% | |
| ttyrec status line 2 (`botl2`) | 51,710 distinct | 51,131 | 98.9% | |

The unmatched share is mostly combat, monster actions and level feelings, out of scope by design (the most frequent:
`The magic missile whizzes by you!`, `You hit the soldier!`).
- Gaps found this way were added: proofs, control prompts, engraving verbs, life saving, spells, pack hatching,
  `You are already wielding that!`, and the Amulet's `You feel the amulet draining your energy away.`.
- The leftovers do not affect the state: the bugle, `The door resists!`, `Some text has been burned into the floor
  here.`, `You sense your surroundings.` (#terrain), `You feel dizzy for a moment, but the sensation passes.`. Curses
  menus drawn over the message window (`| w) a blessed +N quarterstaff`) are window rows, not messages.
- One text is in no source: `Your eyes sting.` (50 recorded lines), in neither 3.6.6 nor 3.6.7, so probably a NAO
  patch.
