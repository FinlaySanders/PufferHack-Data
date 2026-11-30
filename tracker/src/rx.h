/* Python `re` patterns of the tracker, compiled by gen_rx.py and run by a backtracking matcher with the same
 * semantics (leftmost, alternatives and repeats tried in pattern order). */
#ifndef TRACKER_RX_H
#define TRACKER_RX_H
#include "base.h"

#define RX_MAXG 16
typedef struct { const int32_t *pg; int ngroups, first; const char *name, *lit; int nlit; } Rx;  /* first: the set of bytes a match starts with, -1 any, -2 a match starts at 0; lit: a text every match contains (nlit 0: none) */
typedef struct { int v[2 * RX_MAXG]; } Cap;                                      /* v[2g], v[2g+1]: span of group g, -1 unset */

int rx_match(const Rx *r, S s, int pos, Cap *c);   /* pattern.match(s, pos) */
int rx_search(const Rx *r, S s, int pos, Cap *c);  /* pattern.search(s, pos) */
int rx_full(const Rx *r, S s, Cap *c);             /* pattern.fullmatch(s) */
static inline S rx_group(S s, const Cap *c, int g) { return c->v[2 * g] < 0 ? (S){NULL, 0} : sub(s, c->v[2 * g], c->v[2 * g + 1]); }

#include "rx_tab.h"
#endif
