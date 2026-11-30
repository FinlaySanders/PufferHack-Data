/* The end of a tracked game against its dump (reconcile.c): the dump's sections that are
 * used, whether the recording reaches the dump's last turn, the status lines, the inventory letter by letter, and the
 * true type of every appearance the hero still carried, written back into the rows. */
#ifndef TRACKER_RECONCILE_H
#define TRACKER_RECONCILE_H
#include "jv.h"

Jv *rc_dump(Arena *a, const char *path);         /* {version, status, inventory [{letter, text}], containers, moves}, NULL unreadable */
Jv *rc_reconcile(Arena *a, Jv *c, Jv *rows, Jv *dump);  /* c: the tracker's output (end_inv, inv_order) */
int rc_annotate(Arena *a, Jv *rows, Jv *identities);    /* the row items given an 'id' */
#endif
