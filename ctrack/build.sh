#!/bin/sh
# builds ctrack/phtrack (the tracker, what track.py runs) and ctrack/libctrack.so (the same code from Python, binding.py);
# run gen_tables.py and gen_rx.py first when tracker/*.json, patterns.txt or rules.json changed
cd "$(dirname "$0")" || exit 1
SRC="vt.c frames.c doname.c rx.c items.c select.c windows.c rules.c cops.c ident.c props.c luck.c track.c jv.c levels.c reconcile.c ledger.c snap.c check.c game.c"
gcc -O2 -Wall -Wno-unused-function $SRC phtrack.c -lbz2 -lz -lm -o phtrack &&
gcc -O2 -Wall -Wno-unused-function -shared -fPIC $SRC -Wl,--no-undefined -lbz2 -lz -lm -o libctrack.so
