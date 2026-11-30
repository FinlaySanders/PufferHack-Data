/* JSON values for the post-processing of a tracked game (the rows and summary of track.c, the dump, the game's
 * fields): parsed from text, built, compared and written the way Python's json.dumps(separators=(',', ':')) does.
 * A string holds screen bytes: a byte >= 128 is its CP437 character (U8). Objects keep their insertion order. */
#ifndef CTRACK_JV_H
#define CTRACK_JV_H
#include "base.h"

enum { J_NULL, J_FALSE, J_TRUE, J_INT, J_STR, J_ARR, J_OBJ };
typedef struct Jv { int t, n, cap; int64_t i; S s; struct Jv **v; S *k; } Jv;

extern Jv JNULL;
Jv *jv_parse(Arena *a, const char *p, int64_t n);  /* NULL on a syntax error */
Jv *jv_int(Arena *a, int64_t i);
Jv *jv_bool(int b);
Jv *jv_str(Arena *a, S s);
Jv *jv_strc(Arena *a, const char *c);
Jv *jv_arr(Arena *a);
Jv *jv_obj(Arena *a);
Jv *jv_get(const Jv *o, const char *k);            /* NULL when absent or not an object */
Jv *jv_getS(const Jv *o, S k);
void jv_set(Arena *a, Jv *o, const char *k, Jv *v);  /* replaces in place, else appends */
void jv_setS(Arena *a, Jv *o, S k, Jv *v);
void jv_del(Jv *o, const char *k);
void jv_push(Arena *a, Jv *arr, Jv *v);
Jv *jv_copy(Arena *a, const Jv *v);                /* a shallow copy of an object or array */
int jv_eq(const Jv *x, const Jv *y);
int jv_truth(const Jv *v);                         /* Python truth: null, false, 0, '', [], {} are false */
int64_t jv_i(const Jv *v, int64_t d);              /* an int's value, else d */
S jv_s(const Jv *v);                               /* a string's bytes, else p == NULL */
int jv_isint(const Jv *v);
void jv_dump(Buf *b, const Jv *v);
#endif
