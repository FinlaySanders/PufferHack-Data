#define _GNU_SOURCE
/* The pattern matcher. Programs come from gen_rx.py (rx_tab.inc); tests/test_crx.py compares every pattern with
 * Python `re` on recorded texts. */
#include "rx.h"

enum { OP_CHAR, OP_STR, OP_ANY, OP_SET, OP_SPLIT, OP_JMP, OP_SAVE, OP_BOL, OP_EOL, OP_EOS, OP_WORDB, OP_NWORDB, OP_LOOK,
       OP_MATCH, OP_FAIL };
#include "rx_tab.inc"

typedef struct { const int32_t *pg; const uint8_t *s; int n, full; int *cap; } Run;

static int run(Run *c, int pc, int i) {
    const int32_t *pg = c->pg;
    const uint8_t *s = c->s;
    int n = c->n;
    for (;;) switch (pg[pc]) {
    case OP_CHAR: if (i < n && s[i] == pg[pc + 1]) { i++; pc += 2; continue; } return 0;
    case OP_STR: {
        int l = pg[pc + 2];
        if (i + l <= n && !memcmp(s + i, RX_POOL + pg[pc + 1], l)) { i += l; pc += 3; continue; }
        return 0;
    }
    case OP_ANY: if (i < n && s[i] != '\n') { i++; pc++; continue; } return 0;
    case OP_SET: if (i < n && (RX_SETS[pg[pc + 1]][s[i] >> 3] >> (s[i] & 7) & 1)) { i++; pc += 2; continue; } return 0;
    case OP_SPLIT: if (run(c, pg[pc + 1], i)) return 1; pc = pg[pc + 2]; continue;
    case OP_JMP: pc = pg[pc + 1]; continue;
    case OP_SAVE: {
        int k = pg[pc + 1], old = c->cap[k];
        c->cap[k] = i;
        if (run(c, pc + 2, i)) return 1;
        c->cap[k] = old;
        return 0;
    }
    case OP_BOL: if (!i) { pc++; continue; } return 0;
    case OP_EOL: if (i == n || (i == n - 1 && s[i] == '\n')) { pc++; continue; } return 0;
    case OP_EOS: if (i == n) { pc++; continue; } return 0;
    case OP_WORDB: case OP_NWORDB: {
        int b = (i > 0 && IS_WORD[s[i - 1]]) != (i < n && IS_WORD[s[i]]);
        if (b == (pg[pc] == OP_WORDB)) { pc++; continue; }
        return 0;
    }
    case OP_LOOK: {  /* neg, end; the assertion's program follows and ends in MATCH */
        int full = c->full, keep[2 * RX_MAXG], ok;
        memcpy(keep, c->cap, sizeof keep);
        c->full = 0;
        ok = run(c, pc + 3, i);
        c->full = full;
        if (ok == pg[pc + 1]) { memcpy(c->cap, keep, sizeof keep); return 0; }
        if (ok) memcpy(c->cap, keep, sizeof keep);
        pc = pg[pc + 2];
        continue;
    }
    case OP_MATCH: return !c->full || i == n;
    default: return 0;
    }
}

static void unset(Cap *c) { for (int k = 0; k < 2 * RX_MAXG; k++) c->v[k] = -1; }
/* a failed run leaves the groups as it found them */
static int at_pos(const Rx *r, S s, int pos, int full, Cap *c) {
    Run q = {r->pg, s.p, s.n, full, c->v};
    return run(&q, 0, pos);
}
/* no match can lie in s[pos:]: the text every match contains is not there */
static inline int lacks(const Rx *r, S s, int pos) {
    return r->nlit && (pos > s.n - r->nlit || !memmem(s.p + pos, s.n - pos, r->lit, r->nlit));
}
static inline int starts_ok(const Rx *r, S s, int pos) {
    if (r->first < 0) return 1;
    return pos < s.n && (RX_SETS[r->first][s.p[pos] >> 3] >> (s.p[pos] & 7) & 1);
}
int rx_match(const Rx *r, S s, int pos, Cap *c) { unset(c); return starts_ok(r, s, pos) && !lacks(r, s, pos) && at_pos(r, s, pos, 0, c); }
int rx_full(const Rx *r, S s, Cap *c) { unset(c); return starts_ok(r, s, 0) && !lacks(r, s, 0) && at_pos(r, s, 0, 1, c); }
int rx_search(const Rx *r, S s, int pos, Cap *c) {
    unset(c);
    if (lacks(r, s, pos)) return 0;
    if (r->first == -2) return !pos && at_pos(r, s, 0, 0, c);
    if (r->first < 0) {
        for (int i = pos; i <= s.n; i++) if (at_pos(r, s, i, 0, c)) return 1;
        return 0;
    }
    const uint8_t *set = RX_SETS[r->first];
    for (int i = pos; i < s.n; i++) if ((set[s.p[i] >> 3] >> (s.p[i] & 7) & 1) && at_pos(r, s, i, 0, c)) return 1;
    return 0;
}

/* ---------------------------------------------------------------- test entry points */

int rx_count(void) { return (int)(sizeof RX_ALL / sizeof *RX_ALL); }
const char *rx_name(int k) { return RX_ALL[k]->name; }
int rx_ngroups(int k) { return RX_ALL[k]->ngroups; }
/* one text per line -> the spans of groups 0..ngroups of each (2 ints a group, -1 without a match); mode 0 match,
 * 1 search, 2 fullmatch; the caller frees the result with rx_free */
int32_t *rx_test(int k, const uint8_t *buf, int64_t n, int mode) {
    const Rx *r = RX_ALL[k];
    int w = 2 * (r->ngroups + 1), lines = 1;
    for (int64_t i = 0; i < n; i++) lines += buf[i] == '\n';
    int32_t *out = malloc((size_t)lines * w * sizeof *out), *o = out;
    for (int64_t i = 0, b = 0; i <= n; i++)
        if (i == n || buf[i] == '\n') {
            S s = {buf + b, (int)(i - b)};
            Cap c;
            int ok = mode == 0 ? rx_match(r, s, 0, &c) : mode == 1 ? rx_search(r, s, 0, &c) : rx_full(r, s, &c);
            for (int g = 0; g < w; g++) *o++ = ok ? c.v[g] : -1;
            b = i + 1;
        }
    return out;
}
void rx_free(void *p) { free(p); }
