/* How right a tracked game's end state is (check.c, check.py): the dump's carried items and bag stacks the tracker
 * holds with the right object type; an item it holds unidentified is right when its class matches. */
#ifndef TRACKER_CHECK_H
#define TRACKER_CHECK_H
#include "game.h"

Jv *ck_game(Gm *g);  /* {games, complete, carried, carried_ok, bag, bag_ok, bag_games, bag_exact}; g tracked without the dump */
#endif
