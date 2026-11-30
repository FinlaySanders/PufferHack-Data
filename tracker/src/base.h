/* Shared by every file of the tracker: arena memory, byte-string slices, growing vectors, the JSON text buffer.
 * A string is screen bytes; a high byte is the CP437 character the Python sees (chars.inc has its classes). */
#ifndef TRACKER_BASE_H
#define TRACKER_BASE_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "chars.inc"

#define NONE (-99999)

/* ---------------------------------------------------------------- memory and strings */

typedef struct Blk { struct Blk *next; size_t used, cap; } Blk;
typedef struct { Blk *head; } Arena;

static void *aalloc(Arena *a, size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!a->head || a->head->used + n > a->head->cap) {
        size_t cap = n > (1 << 20) ? n : (1 << 20);
        Blk *b = malloc(sizeof(Blk) + cap);
        b->next = a->head; b->used = 0; b->cap = cap; a->head = b;
    }
    void *p = (char *)(a->head + 1) + a->head->used;
    a->head->used += n;
    return p;
}

static void afree(Arena *a) {
    for (Blk *b = a->head, *n; b; b = n) { n = b->next; free(b); }
    a->head = NULL;
}

static void areset(Arena *a) {
    if (!a->head) return;
    for (Blk *b = a->head->next, *n; b; b = n) { n = b->next; free(b); }
    a->head->next = NULL; a->head->used = 0;
}

typedef struct { const uint8_t *p; int n; } S;
static const S S0 = {(const uint8_t *)"", 0};

static S sdup(Arena *a, S s) { uint8_t *p = aalloc(a, s.n + 1); if (s.n) memcpy(p, s.p, s.n); return (S){p, s.n}; }
static S sc(const char *c) { return (S){(const uint8_t *)c, (int)strlen(c)}; }
static S scat(Arena *a, S x, S y) {
    uint8_t *p = aalloc(a, x.n + y.n + 1);
    if (x.n) memcpy(p, x.p, x.n);
    if (y.n) memcpy(p + x.n, y.p, y.n);
    return (S){p, x.n + y.n};
}
static S scat3(Arena *a, S x, S y, S z) { return scat(a, scat(a, x, y), z); }
static S sub(S s, int i, int j) {  /* s[i:j] */
    if (i < 0) i = 0;
    if (j > s.n) j = s.n;
    if (j < i) j = i;
    return (S){s.p + i, j - i};
}
static S rstrip(S s) { while (s.n && IS_SPACE[s.p[s.n - 1]]) s.n--; return s; }
static S lstrip(S s) { while (s.n && IS_SPACE[s.p[0]]) { s.p++; s.n--; } return s; }
static S strip(S s) { return lstrip(rstrip(s)); }
static int seq(S a, S b) { return a.n == b.n && (!a.n || !memcmp(a.p, b.p, a.n)); }
static int seqc(S a, const char *c) { return seq(a, sc(c)); }
static int starts(S a, S b) { return a.n >= b.n && (!b.n || !memcmp(a.p, b.p, b.n)); }
static int startsc(S a, const char *c) { return starts(a, sc(c)); }
static int ends(S a, S b) { return a.n >= b.n && (!b.n || !memcmp(a.p + a.n - b.n, b.p, b.n)); }
static int endsc(S a, const char *c) { return ends(a, sc(c)); }
static int at(S s, int i, const char *c) { int n = (int)strlen(c); return i >= 0 && i + n <= s.n && !memcmp(s.p + i, c, n); }
static int sfind(S s, S nd, int from) {
    int i = from < 0 ? 0 : from;
    if (!nd.n) return i <= s.n ? i : -1;
    for (; i + nd.n <= s.n; i++)
        if (s.p[i] == nd.p[0] && !memcmp(s.p + i, nd.p, nd.n)) return i;
    return -1;
}
static int has(S s, const char *c) { return sfind(s, sc(c), 0) >= 0; }
static int rfindch(S s, int c) { for (int i = s.n - 1; i >= 0; i--) if (s.p[i] == c) return i; return -1; }
static int isal(int c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
static int isdg(int c) { return c >= '0' && c <= '9'; }
/* the token up to the first space of a string that does not start with whitespace: s.split(' ')[0] */
static S first_word(S s) { int i = 0; while (i < s.n && s.p[i] != ' ') i++; return sub(s, 0, i); }
static int count_sub(S s, const char *c) {  /* non-overlapping occurrences */
    S nd = sc(c); int k = 0;
    for (int i = sfind(s, nd, 0); i >= 0; i = sfind(s, nd, i + nd.n)) k++;
    return k;
}
static S replace(Arena *a, S s, const char *from, const char *to) {
    S f = sc(from), t = sc(to);
    int k = count_sub(s, from);
    if (!k) return s;
    uint8_t *p = aalloc(a, s.n + k * (t.n > f.n ? t.n - f.n : 0) + 1), *q = p;
    for (int i = 0; i < s.n;) {
        if (i + f.n <= s.n && !memcmp(s.p + i, f.p, f.n)) { if (t.n) memcpy(q, t.p, t.n); q += t.n; i += f.n; }
        else *q++ = s.p[i++];
    }
    return (S){p, (int)(q - p)};
}
static int two_letters(S s) { for (int i = 0; i + 1 < s.n; i++) if (isal(s.p[i]) && isal(s.p[i + 1])) return 1; return 0; }
static int three_letters(S s) {
    for (int i = 0; i + 2 < s.n; i++) if (isal(s.p[i]) && isal(s.p[i + 1]) && isal(s.p[i + 2])) return 1;
    return 0;
}

#define VEC(T) struct { T *v; int n, cap; }
#define PUSH(vec, x) do { if ((vec).n == (vec).cap) { (vec).cap = (vec).cap ? (vec).cap * 2 : 16; \
    (vec).v = realloc((vec).v, (vec).cap * sizeof(*(vec).v)); } (vec).v[(vec).n++] = (x); } while (0)

/* growing text buffer for the JSON output */
typedef struct { char *p; int64_t n, cap; } Buf;
static void bput(Buf *b, const char *s, int64_t n) {
    if (b->n + n + 1 > b->cap) { b->cap = (b->cap + n) * 2 + 4096; b->p = realloc(b->p, b->cap); }
    if (n) memcpy(b->p + b->n, s, n);
    b->n += n;
    b->p[b->n] = 0;
}
static void bs(Buf *b, const char *s) { bput(b, s, strlen(s)); }
static void bi(Buf *b, int64_t v) { char t[32]; bput(b, t, snprintf(t, sizeof t, "%lld", (long long)v)); }
static void bin(Buf *b, int64_t v) { if (v == NONE) bs(b, "null"); else bi(b, v); }
static void bstr(Buf *b, S s) {
    bput(b, "\"", 1);
    for (int i = 0; i < s.n;) {
        int j = i;
        while (j < s.n && s.p[j] >= 32 && s.p[j] < 127 && s.p[j] != '"' && s.p[j] != '\\') j++;
        if (j > i) bput(b, (const char *)s.p + i, j - i);
        if (j < s.n) {
            uint8_t c = s.p[j++];
            char t[8];
            if (c >= 128) bs(b, U8[c]);
            else if (c == '"' || c == '\\') { t[0] = '\\'; t[1] = c; bput(b, t, 2); }
            else bput(b, t, snprintf(t, sizeof t, "\\u%04x", c));
        }
        i = j;
    }
    bput(b, "\"", 1);
}
static void braw(Buf *b, const uint8_t *p, int n) {  /* bytes as code points */
    bs(b, "\"");
    for (int i = 0; i < n; i++) {
        uint8_t c = p[i];
        char t[8];
        if (c == '"' || c == '\\') { t[0] = '\\'; t[1] = c; bput(b, t, 2); }
        else if (c < 32 || c >= 127) bput(b, t, snprintf(t, sizeof t, "\\u%04x", c));
        else bput(b, (char *)&c, 1);
    }
    bs(b, "\"");
}

/* ---------------------------------------------------------------- small pattern helpers */

static int skipws(S s, int j) { while (j < s.n && IS_SPACE[s.p[j]]) j++; return j; }
static int digits(S s, int j) { while (j < s.n && isdg(s.p[j])) j++; return j; }
static int num(S s, int j, int neg) {  /* -?\d+ at j: its end, or -1 */
    int k = j;
    if (neg && k < s.n && s.p[k] == '-') k++;
    int e = digits(s, k);
    return e > k ? e : -1;
}
static int64_t toint(S s) {
    int neg = s.n && s.p[0] == '-';
    int64_t v = 0;
    for (int i = neg; i < s.n; i++) { if (v > (int64_t)9e16) break; v = v * 10 + (s.p[i] - '0'); }
    return neg ? -v : v;
}

#endif
