# PufferHack-Data

Start [PufferHack](https://github.com/FinlaySanders/PufferHack) from any moment of a recorded human NetHack game. A tracker
replays each recording screen by screen and rebuilds the hero's whole state: every item and what the hero knows of it,
intrinsics, skills, conduct, and the counters NetHack never shows. Where the game hides a value, it keeps the range the
rules allow.

![demo](docs/demo.webp)

A human player's last turns before ascending. Above, the recording exactly as the screen showed it; below, what the
tracker rebuilt from it that the screen never shows: the hidden stats, every intrinsic and where it comes from, and the
inventory. Green where it knows a value, amber with a ? where the rules leave a doubt, grey where the hero never learned
it. Near the end an Angel casts a curse; the game does not say which items it cursed, so the tracker marks every item not
already cursed as maybe cursed.

<!-- status: scoreboard.py --write -->
On 140 engine games never used to write its rules, the tracker's exact values are 99.8% correct and its ranges hold the true value 99.3% of the time; on 515 human games, 99.6% of what it gives matches the end-of-game dump.

![status](docs/status.svg)

**Exact**: the screen settles it. **Range**: hidden, but the game's rules bound it. **Unknown**: the hero never learned it. **Correct**: exact values that match the game. **Covered**: ranges that hold the true value. Details: `docs/validation.md`.
<!-- /status -->

`ingest.py` fetches recorded games from NAO, `track.py` tracks them, and `library.py build` turns any moment into a
PufferHack start state. `make && make test` builds and tests the tracker; `docs/` covers how it works and how it is
measured.
