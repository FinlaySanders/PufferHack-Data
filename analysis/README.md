# Analyses

What the tracked human games show. Each script reads the index and trajectories that `track.py` writes (PHDATA), takes
the same states as the start-state library (`library.select`: ascensions of 3.6.6 and 3.6.7 at a profile point, the
pack listed in full in the last 1,000 turns, no health flag), and writes a Markdown report. No engine is needed.
`--per-player` weights each state by 1 / that player's states, so that a few prolific players do not dominate.

| script | what it reports |
|---|---|
| `kits.py` | at each profile point from the Oracle to the Planes: turn, experience level, HP, AC, magic resistance, reflection, speed, telepathy, free action and five key items; by role at Medusa and the Castle: body armour, cloak, weapon |
| `routes.py POINT` | where the weapon wielded at the point, and the items giving magic resistance and reflection, came from: wish, altar gift, crowning, fountain dip, dragon scales enchanted, the Sokoban prize, Medusa's island, the quest, the starting kit, or found |
| `validate_routes.py POINT N` | how often those routes are borne out by the messages, on N states (a fixed draw by a hash of the game, which adding games does not reshuffle) |

## How the routes are inferred

The trajectories hold the hero's state at each step, not the messages, so `routes.py` reads each item's route off the
step where the item first appears: the wish counter, the prayer counter, the prayer timeout (an altar gift sets it
to about 300), what the same inventory letter held just before, and the level the hero is on. The rules are at the
top of `routes.py`. `validate_routes.py` runs the frame layer over the recordings of a sample and looks for the message
each route must print in the turns before the item appears ("For what do you wish?", "An object appears at your
feet!", the hand from the fountain, the scales merging).

Limits: "found" covers the floor, shops, monsters' drops, bones and polypiling alike. An item is traced from its
first appearance in the game, so an item that was stashed, lost and found again is credited to its first route. Only
the items in use at the point are traced; one wished for earlier and replaced is not counted.

## Results

Made from the local NAO set (`results/`); each report says how many games and which tracker commit. `make results`
remakes them all, with the accuracy table's second row (`results/accuracy.json`), from the games tracked under PHDATA:

```
python analysis/kits.py --out analysis/results/kits.md
python analysis/kits.py --per-player --out analysis/results/kits_per_player.md
python analysis/routes.py castle --out analysis/results/routes_castle.md
python analysis/routes.py castle --per-player --out analysis/results/routes_castle_per_player.md
python analysis/validate_routes.py castle 300 --out analysis/results/validation_castle.md
```
