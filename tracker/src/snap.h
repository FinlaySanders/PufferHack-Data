/* The hero's state at every step of a tracked game (snap.c) and its trajectory file
 * (tracker/trajectory.py, schema 2): items canonicalised by the item-name grammar, unidentified items given the type
 * they turn out to be later in the game, Luck, piety and genocides, the profile points and each one's health. */
#ifndef TRACKER_SNAP_H
#define TRACKER_SNAP_H
#include "jv.h"

/* writes the trajectory (header: head, a JSON object) to path, gzipped; the number of steps, -1 on an I/O error */
int64_t sn_write(Arena *a, Jv *rows, Jv *summary, Jv *head, const char *path);
/* the state at the last row ('end'), for check.c; NULL without rows */
Jv *sn_end(Arena *a, Jv *rows, Jv *summary, Jv *head);
#endif
