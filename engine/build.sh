#!/bin/sh
# builds engine/build_ckpts against a built PufferHack checkout: sh engine/build.sh /path/to/PufferHack
cd "$(dirname "$0")" && gcc -O2 build_ckpts.c -I"$1/include" -L"$1/build" -lpufferhack -Wl,-rpath,"$1/build" -o build_ckpts
