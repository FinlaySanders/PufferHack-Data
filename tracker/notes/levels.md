# Levels and branches (tracker/levels.py)

> Written during development (2026-11). The scripts and results it cites under `validation/`, `gt/`, `gtmsg/`, `eval/` and `data/` belonged to the tracker's first evaluation harness; they are no longer in the tree and are in the history at commit 16777d3. Line references `file.c:N` are to NetHack 3.6.6.

The status line shows the depth (`Dlvl:N`), the quest (`Home N`), Fort Ludios and the planes, but not the Gnomish Mines,
Sokoban, Gehennom or Vlad's Tower. `LevelTracker` recovers them from the map.

**Identity.** Every change of the status location starts an arrival. The game redraws the remembered map of the level
arrived on (docrt), so the first clean frame (no window over the map) is compared with every level already seen at that
location: a level whose remembered map is redrawn unchanged (>= 70% of its cells; cells under a monster or object left out)
is a revisit. Fallbacks: the same stairs from the same level as before and nothing on screen contradicting (a forgotten
map: amnesia); a level seen as nothing (blind, dark) is reused; a visit too short to tell (left before anything was drawn)
is attached when the same stairs are taken again. A level's map is not overwritten by a frame that does not resemble it (the
next level's map can reach the screen one frame before the status line).

**Labels** (`classify()`, at the end of the game):
1. Quest, Ludios, endgame from the status line.
2. Fixed special-level maps (`level_maps.json` from dat/*.des: Sokoban, Minetown 1/5/6, Mines' End 1/2, Medusa, Castle,
   Big Room, Valley, the demon lairs, Sanctum, Wizard's Tower and fakes, Vlad's Tower): wall and water cells correlated over
   all placements, with contradicting cells (the level's walls on the template's floor, floor on its walls) charged 4x.
   Sokoban must cover 70% (premapped) and be first entered going up; the Castle and Big Room 20%; others 35%.
3. Landmark messages: Valley arrival, Moloch's Sanctum, Delphi, the Rogue level, the quest leader's call (the portal level),
   the vibrating square; temples and shops (Minetown). Arrival messages said before the status line changes go to the level
   entered.
4. The Oracle by its four fountains in a diamond.
5. Gehennom from the Valley (or the Castle + 1) down; the Castle is the level above the Valley; Vlad's Tower by its maps,
   by stairs from a tower level, or a small (<= 25 columns) second level at a Gehennom depth first entered going up.
6. Mines vs the main dungeon at depths 3-13: the share of horizontal wall in runs of >= 5 (rooms ~0.9, caves ~0.15;
   undecided when little is seen), mazes at 9-14 are the Catacombs (Mines' End 3); then the stairs (below a Mines level is
   Mines, above a main-dungeon level is main dungeon; a conflict goes to the stronger evidence), one level of each per
   depth; temple or shop levels at 5-8 (Minetown) get no style vote.
7. Branch entrances from the transitions (`entrance`: mines, sokoban, vlad, quest).

Rows get `stats.lv` (level id), `stats.branch`, `stats.special`; the summary has `levels`.

**Accuracy** (2026-11-14):
- engine ground truth, branch of every tracked turn: early 100%, mid 99.75% (Mines 23 games), late 99.62% (Gehennom 318,
  Ludios, quest); level purity 99.97-100%. `python -m eval.levels_gt data/corpus/<tier> all 24`.
- 1,029 human NAO games tracked to the end against their dumplog dungeon overview (levels visited per branch, found /
  confirmed): main 99.2 / 98.6%, Mines 97.2 / 97.7%, Sokoban 98.9 / 99.0%, Gehennom 99.5 / 98.7%, Vlad's 99.2 / 98.5%.
  Landmarks found: Oracle 98%, Valley 99%, Sanctum 97%, Minetown 96%, Sokoban entrance 95%, Vlad's entrance 90%,
  Mines entrance 92%, Rogue level 93%, Castle 90%, Big Room 85%, quest portal 86% (the call comes on arrival, the overview
  names the portal only once it is found). nh-profiles tracker/tools/levels_dumplog.py + levels_dumplog_sum.py.
- cost: +13% tracker time on long games.
