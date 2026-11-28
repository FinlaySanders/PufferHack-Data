#!/bin/sh
# the C tracker under AddressSanitizer over every fixture game: fails on a memory error or a leak
set -e
cd "$(dirname "$0")"
T=$(mktemp -d)
gcc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all tk_main.c frames.c doname.c rx.c items.c select.c windows.c rules.c cops.c ident.c props.c luck.c track.c ../tracker/vt.c -o "$T/tk_main"
for g in ../fixtures/*/*/*/; do
    python3 -c "import json, sys; print('\n'.join(json.load(open(sys.argv[1] + 'game.json'))['sessions']))" "$g" > "$T/list"
    i=0
    while read -r s; do i=$((i + 1)); bzcat "$g$s" > "$T/s$i"; done < "$T/list"
    "$T/tk_main" $(seq -f "$T/s%g" 1 "$i") > /dev/null
    rm -f "$T"/s*
    echo "ok $g"
done
rm -rf "$T"
