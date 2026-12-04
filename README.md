# PufferHack-Data

Recorded human NetHack games, turned into start states for [PufferHack](https://github.com/FinlaySanders/PufferHack). A
tracker replays each recording screen by screen and keeps the hero's whole state, saying when the game hides a value
instead of guessing, so PufferHack can start a game from any moment of any recorded game.

![demo](docs/demo.webp)

A trained agent's game, one never used to write the tracker's rules, in PufferLib's NetHack renderer. Each turn the
tracker's state is checked against the game's own, as the chart below is measured: per part, the share of exact values
correct and of ranges holding the truth so far, the game's value beside each counter the screen hides, and any miss in red.

<!-- status: scoreboard.py --write -->
On 140 engine games never used to write its rules, the tracker's exact values are 99.8% correct and its ranges hold the true value 99.3% of the time; on 515 human games, 99.6% of what it gives matches the end-of-game dump.

![status](docs/status.svg)

**Exact**: the screen settles it. **Range**: hidden, but the game's rules bound it. **Unknown**: the hero never learned it. **Correct**: exact values that match the game. **Covered**: ranges that hold the true value. Details: `docs/validation.md`.
<!-- /status -->

`make && make test` builds and tests the tracker. How it works, what it writes and how it is measured: `docs/`.
