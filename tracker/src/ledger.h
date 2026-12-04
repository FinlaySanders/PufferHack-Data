/* The arithmetic over a game's luck and piety observations (ledger.c): u.uluck, the prayer timeout, the god's anger and the alignment record at given
 * points, and the species genocided by a point. A point (At) is a session's turn after what its frames up to F showed. */
#ifndef TRACKER_LEDGER_H
#define TRACKER_LEDGER_H
#include "jv.h"

typedef struct { int64_t s, turn, f; } At;
typedef struct { int ok; int64_t uluck, base, lo, hi; int more, more_lo, more_hi; } LuckAt;  /* lo, hi: u.uluck's bounds over the draws nothing showed; more: u.moreluck, the luck items' 3, and its bounds */
/* the prayer timeout's draws since it was last known exactly, newest first: set a; set rnz(a) at the hero's level's cap b (rnd.c
   rne); add rnz(a); add a; add one of a..b; less one of a..b, at least 1; either kept or set rnz(a) (a prayer whose end nothing
   showed). t: the turn; each turn takes 1 off while above 0 (allmain.c) */
enum { PO_SET, PO_RNZ, PO_ADDRNZ, PO_ADD, PO_ADDRANGE, PO_SUB, PO_MAYBE_RNZ };
typedef struct PrayOp { const struct PrayOp *prev; int k; int64_t t, a, b; } PrayOp;
typedef struct { int ok, anger, devout, drawn; int64_t timeout, record, lo, hi; S lycn; int alo, ahi; int64_t plo, phi; const PrayOp *ops; } PietyAt;  /* anger: u.ugangr; lo, hi: the record's bounds; devout: a priest rewarded the hero's
                                                                                            devotion and no god has been angry since (divine protection
                                                                                            possible); lycn: the lycanthropy's species, "" unnamed, NULL none */
typedef struct { S base; int let, left, id; } Eaten;  /* a partly eaten item: what it is, its letter (0 unknown), the nutrition left on it */
typedef struct { int ok; int64_t nutrition, lo, hi; int neat; Eaten *eat; uint64_t umask, rmask, rot, kmask, k1, k0; } HungerAt;  /* lo, hi: the nutrition's
   bounds over the draws nothing showed; by letter (a-z, A-Z): umask the remainder not known, rmask whether it went rotten not known,
   rot rotten, kmask whether the hero knows its proofing not known, k1 / k0 known to know it / not to */
int meal_breaks(Arena *a, S what);  /* eat.c: what a meal of this breaks, 0 nothing, 1 vegan, 2 vegetarian too */

void lg_luck(Arena *a, Jv *obs, Jv *rows, const char *align, const int64_t *prec, const uint8_t *pk, const At *at, int n, LuckAt *out);
int64_t *lg_piety(Arena *a, Arena *keep, Jv *obs, Jv *rows, const char *al, const char *role, const char *race, const At *at, int n, PietyAt *out, uint8_t **pk);  /* keep: where out's prayer draws live; pk: by observation, a kill that may have been a peaceful's; returns what the record's ledger knew as each prayer began (ledger.c PREC values each) */
void lg_hunger(Arena *a, Arena *o, Jv *obs, Jv *rows, const char *race, const char *role, const At *at, int n, HungerAt *out);  /* o holds out's eaten items;
                                                                                   at: one for each row with a turn, in the rows' order */
typedef struct Geno Geno;
Geno *lg_geno(Arena *a, Jv *obs);                         /* the genocide observations of a game, read once */
Jv *lg_genocided(Arena *a, const Geno *g, int64_t s, int64_t turn);  /* the species wiped out before (s, turn) */
#endif
