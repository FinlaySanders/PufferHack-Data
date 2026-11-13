#!/bin/bash
# build.sh: gt_replay against the lean engine plain build (layout of 0f4efcabe); dump compiled against the same headers
set -e
G=/puffertank/experiments/nh-tracker-20261105/gt
F=${FORK_SRC:-/puffertank/experiments/nh-tracker-20261105/wt/lean}
L=${FORK_LIB:-/puffertank/experiments/engine-loop-20261101/plain/trk_lean}
CTX=/puffertank/pufferlib/vendor/fast-nle/build/_deps/deboost_context-src/include
D='-DDEFAULT_WINDOW_SYS="rl" -DDLB -DGCC_WARN -DHACKDIR="/root/nethackdir.nle" -DNOCLIPPING -DNOCWD_ASSUMPTIONS -DNOMAIL -DNOTPARMDECL'
gcc -O2 -g -c $D -DNH_POOL_ALLOC -DNH_TLS_INITIAL_EXEC -I$F/include -I$L/include -I$CTX -o $G/gt_dump.o $G/gt_dump.c
gcc -O1 -g -Wall -Wno-unused-result -I$F/include -I$CTX -o $G/gt_replay $G/gt_replay.c $G/gt_dump.o -L$L -lnethack -Wl,-rpath,$L -ldl
gcc -O1 -g -Wall -Wno-unused-result -I$F/include -I$CTX -o $G/scen9 $G/scen9.c -L$L -lnethack -Wl,-rpath,$L
echo BUILD_GT_OK
