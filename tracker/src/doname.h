/* Item-name grammar: the text NetHack prints for an object <-> its parts, and the object table. */
#ifndef TRACKER_DONAME_H
#define TRACKER_DONAME_H
#include "base.h"

enum { W_WEAPON, W_SWAPWEAPON, W_QUIVER, W_WORN, W_LEFT_RING, W_RIGHT_RING, W_BALL, W_N };
extern const char *const WORN_NAME[W_N];

/* a parsed name. An absent string has p == NULL, an absent number is NONE, the flags are 0 or 1 */
typedef struct {
    int64_t quan;
    S article, buc, lock, eros1_word, eros2_word, proof, transit, leashed, price_kind, called, named, base;
    int64_t eros1, eros2, spe, contains, recharged, charges, price, candles;
    uint8_t quan_vague, empty, greased, poisoned, partly_used, partly_eaten, diluted, slippery, skin, lit, laid, no_charge;
    uint8_t has_worn;  /* the 'worn' key exists (it can be an empty list after a charges suffix) */
    S *sfx, *other_sfx;
    uint8_t *worn;
    int nsfx, nother, nworn;
} Name;

typedef struct {
    int otyp;
    const char *name, *desc, *full, *dname;  /* full: identified xname; dname: unidentified xname (NULL without one) */
    char cls;
    const char *prop, *armcat;
    int known, magic, charged, uses_known, merge, unique, skill, ac, cost, wt, mat, nle_otyp, shuffle, delay, nutrition;
} Obj;

typedef struct {
    const char *name, *base, *align, *role, *race, *invoke;
    const char *const *wielded, *const *carried;  /* NULL-terminated */
    int luck;
} Art;

void dn_parse(Arena *a, S text, Name *d);
S dn_render(Arena *a, const Name *d, int with_count);
S dn_strip_article(S text);
S dn_plural(Arena *a, S s);
S dn_singular(Arena *a, S s);

/* merge identity (key) and type identity (base_key) */
typedef struct { S base, called, named, buc, proof, lock; int64_t eros1, eros2, spe, charges, recharged; uint8_t greased, poisoned, partly_eaten, diluted; } Key;
typedef struct { S base, called, named; } BaseKey;
Key dn_key(Arena *a, const Name *d);
BaseKey dn_base_key(Arena *a, const Name *d);
int dn_key_eq(const Key *x, const Key *y);
int dn_base_key_eq(const BaseKey *x, const BaseKey *y);

const Obj *dn_obj_lookup(Arena *a, S base);
int dn_types_for(Arena *a, S base, const Obj **out, int cap);  /* the count; out gets at most cap */
int dn_classify(Arena *a, S base);                             /* class symbol or 0 */
const Art *dn_artifact(S name);
const Obj *dn_by_name(S name);
int dn_nle_otyp(Arena *a, S base);                             /* NONE without one */

int dn_is_desc(S s);                                           /* an unidentified xname of the object table */
int dn_desc_types(S s);                                        /* how many types that appearance can be */
const Obj *dn_by_index(int i);                                 /* the object table in order, NULL past its end */
int dn_suffix_worn(S x, uint8_t *out);                         /* the worn slots one parenthesised suffix gives */
Name *dn_copy(Arena *a, const Name *d);
S dn_complete_cut(Arena *a, S text, const Name *old, int *sfx_ok);

void dn_dump(Arena *a, S text, Buf *b);  /* everything above for one text, as JSON (tests/test_cdoname.py) */
#endif
