#!/bin/sh
# builds ctrack/libctrack.so; run gen_tables.py first when the Python tables or tracker/objdata.json changed
cd "$(dirname "$0")" && gcc -O2 -Wall -Wno-unused-function -shared -fPIC frames.c doname.c rx.c items.c select.c windows.c rules.c cops.c ident.c props.c luck.c track.c ../tracker/vt.c -Wl,--no-undefined -o libctrack.so
