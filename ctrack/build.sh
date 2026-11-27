#!/bin/sh
# builds ctrack/libctrack.so; run gen_tables.py first when the Python tables or tracker/objdata.json changed
cd "$(dirname "$0")" && gcc -O2 -Wall -Wno-unused-function -shared -fPIC frames.c doname.c rx.c items.c ../tracker/vt.c -o libctrack.so
