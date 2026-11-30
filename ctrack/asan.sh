#!/bin/sh
# phtrack under AddressSanitizer and UBSan over every fixture game in each mode: fails on a memory error or a leak
set -e
cd "$(dirname "$0")"
T=$(mktemp -d)
SRC="vt.c frames.c doname.c rx.c items.c select.c windows.c rules.c cops.c ident.c props.c luck.c track.c jv.c levels.c reconcile.c ledger.c snap.c check.c game.c"
gcc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all $SRC phtrack.c -lbz2 -lz -lm -o "$T/phtrack"
for g in ../fixtures/*/*/*/; do
    "$T/phtrack" "$g" "$T/t.jsonl.gz" asan > /dev/null
    "$T/phtrack" "$g" --check > /dev/null
    "$T/phtrack" "$g" --messages > /dev/null
    echo "ok $g"
done
rm -rf "$T"
