#!/bin/bash
# build_msg.sh: gt_replay_msg (gt_replay + message putstr capture) against the lean engine plain build
set -e
G=/puffertank/experiments/nh-tracker-20261105/gtmsg
F=${FORK_SRC:-/puffertank/experiments/nh-tracker-20261105/wt/lean}
L=${FORK_LIB:-/puffertank/experiments/engine-loop-20261101/plain/trk_lean}
CTX=/puffertank/pufferlib/vendor/fast-nle/build/_deps/deboost_context-src/include
D='-DDEFAULT_WINDOW_SYS="rl" -DDLB -DGCC_WARN -DHACKDIR="/root/nethackdir.nle" -DNOCLIPPING -DNOCWD_ASSUMPTIONS -DNOMAIL -DNOTPARMDECL'
gcc -O2 -g -c $D -DNH_POOL_ALLOC -DNH_TLS_INITIAL_EXEC -I$F/include -I$L/include -I$CTX -o $G/gt_hook.o $G/gt_hook.c
gcc -O2 -g -c $D -DNH_POOL_ALLOC -DNH_TLS_INITIAL_EXEC -I$F/include -I$L/include -I$CTX -o $G/gt_dump.o $G/gt_dump.c
gcc -O1 -g -Wall -Wno-unused-result -I$F/include -I$CTX -o $G/gt_replay_msg $G/gt_replay_msg.c $G/gt_dump.o $G/gt_hook.o -L$L -lnethack -Wl,-rpath,$L -ldl
echo BUILD_GT_MSG_OK
