# Test data

What the tests read, cut to what they use.

| path | what | from |
|---|---|---|
| `human/recordings/`, `human/dumplogs/` | 9 NAO recordings from ascended games of 2020-2021 (NetHack 3.6.6, 8 curses, 1 tty) and two dumps | archive.alt.org |
| `samples/` | 5 small NAO recordings of 2011-2021 (3.4.3 to 3.6.x) and one dump | archive.alt.org |
| `corpus/early`, `mid`, `late` | engine games: an agent's or a scenario's keys replayed through the engine, recorded as ttyrecs, with the true state at every key (`*.state.jsonl.gz`) | the first evaluation harness |
| `corpus_inv/mid` | one of those games replayed with the inventory opened at every command | the same |
| `var_disclose/` | five of those games replayed with the end-of-game disclosure answered | the same |

The ground-truth files under `corpus/` keep only the records the tests read: the header, the first and last states,
and the state in force at each frame a test checks. The harness that made the engine games is in the history at
commit 16777d3.
