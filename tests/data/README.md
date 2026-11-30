# Test data

What the tests read, cut to what they use.

| path | what | from |
|---|---|---|
| `human/recordings/`, `human/dumplogs/` | 10 NAO recordings of 2020-2021 (NetHack 3.6.6: 9 from ascended games, 8 curses and 1 tty, and a short tty death) and two dumps | archive.alt.org |
| `corpus/early`, `mid`, `late` | engine games: an agent's or a scenario's keys replayed through the engine, recorded as ttyrecs, with the true state at every key (`*.state.jsonl.gz`) | the first evaluation harness |
| `corpus_inv/mid` | one of those games replayed with the inventory opened at every command | the same |
| `var_disclose/` | five of those games replayed with the end-of-game disclosure answered | the same |
| `messages.txt.gz`, `names.txt.gz` | the message, window and panel lines of 32 games, and every object, appearance and artifact name: the texts `test_patterns.py` runs every pattern on | the games above and `nethack/objdata.json` |
| `doname.jsonl.gz` | 34,964 item texts with what the Python tracker's item-name grammar made of each (commit dda3e9a), for `test_doname.py` | the Python tracker |

The ground-truth files under `corpus/` keep only the records the tests read: the header, the first and last states,
and the state in force at each frame a test checks. The harness that made the engine games is in the history at
commit 16777d3.
