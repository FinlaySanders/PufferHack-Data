/* check.h */
#include "check.h"
#include "doname.h"
#include "reconcile.h"
#include "snap.h"

static int64_t otyp_of(Arena *a, S text, int *cls) {
    Name d;
    dn_parse(a, text, &d);
    if (!d.base.p || !d.base.n) { *cls = 0; return NONE; }
    S b = dn_base_key(a, &d).base;
    *cls = dn_classify(a, b);
    return dn_nle_otyp(a, b);
}
static int64_t want(Jv *it) { Jv *o = jv_get(it, "otyp"); if (o && o->t == J_INT) return o->i; o = jv_get(it, "id_otyp"); return o && o->t == J_INT ? o->i : NONE; }
static int cls_of(Jv *it) { S c = jv_s(jv_get(it, "cls")); return c.p && c.n ? c.p[0] : 0; }

typedef struct { int64_t o; int c; } OC;
static void flat(Jv *lst, OC **v, int *n, int *cap) {
    for (int i = 0; lst && lst->t == J_ARR && i < lst->n; i++) {
        if (*n == *cap) { *cap = *cap ? *cap * 2 : 64; *v = realloc(*v, *cap * sizeof **v); }
        (*v)[(*n)++] = (OC){want(lst->v[i]), cls_of(lst->v[i])};
        flat(jv_get(lst->v[i], "in"), v, n, cap);
    }
}

typedef struct { int64_t k; int n; } Cnt;
static int *cnt_at(Cnt *c, int *nc, int64_t k) {
    for (int i = 0; i < *nc; i++) if (c[i].k == k) return &c[i].n;
    c[*nc] = (Cnt){k, 0};
    return &c[(*nc)++].n;
}

Jv *ck_game(Gm *g) {
    Arena *a = &g->A;
    Jv *r = jv_obj(a);
    jv_set(a, r, "games", jv_int(a, 1));
    Jv *end = sn_end(a, g->rows, g->summary, g->game);
    Jv *d = g->dump ? rc_dump(a, g->dump) : NULL;
    if (!end || !d || !jv_truth(jv_get(rc_reconcile(a, g->c, g->rows, d), "complete"))) return r;
    jv_set(a, r, "complete", jv_int(a, 1));
    Jv *inv = jv_get(end, "inv"), *by = jv_obj(a);
    for (int i = 0; inv && i < inv->n; i++) {
        S l = jv_s(jv_get(inv->v[i], "l"));
        if (l.p && l.n) jv_setS(a, by, l, inv->v[i]);
    }
    int64_t carried = 0, carried_ok = 0;
    Jv *dinv = jv_get(d, "inventory");
    for (int i = 0; dinv && i < dinv->n; i++) {
        S l = jv_s(jv_get(dinv->v[i], "letter")), t = jv_s(jv_get(dinv->v[i], "text"));
        if (!l.p || l.n != 1 || !isal(l.p[0])) continue;
        int c;
        int64_t o = otyp_of(a, t, &c);
        Jv *it = jv_getS(by, l);
        carried++;
        carried_ok += it && (o == NONE || want(it) == o || (want(it) == NONE && cls_of(it) == c));
    }
    jv_set(a, r, "carried", jv_int(a, carried));
    jv_set(a, r, "carried_ok", jv_int(a, carried_ok));
    OC *din = NULL, *tin = NULL;
    int nd = 0, cd = 0, nt = 0, ct = 0;
    Jv *conts = jv_get(d, "containers");
    for (int i = 0; conts && i < conts->n; i++)
        for (int j = 0; j < conts->v[i]->n; j++)
            for (int k = 0; k < conts->v[i]->v[j]->n; k++) {
                int c;
                int64_t o = otyp_of(a, jv_s(conts->v[i]->v[j]->v[k]), &c);
                if (o == NONE) continue;
                if (nd == cd) { cd = cd ? cd * 2 : 64; din = realloc(din, cd * sizeof *din); }
                din[nd++] = (OC){o, c};
            }
    for (int i = 0; i < by->n; i++) flat(jv_get(by->v[i], "in"), &tin, &nt, &ct);
    Cnt *left = calloc(nt + 1, sizeof *left), *un = calloc(nt + 1, sizeof *un);
    int nl = 0, nu = 0;
    for (int i = 0; i < nt; i++) { (*cnt_at(left, &nl, tin[i].o))++; if (tin[i].o == NONE) (*cnt_at(un, &nu, tin[i].c))++; }
    /* the stacks whose type the tracker holds go first (sorted on the counts before any is taken), then the rest */
    uint8_t *first = calloc(nd + 1, 1);
    for (int i = 0; i < nd; i++)
        for (int q = 0; q < nl; q++) if (left[q].k == din[i].o && left[q].n > 0) first[i] = 1;
    int64_t ok = 0;
    for (int pass = 0; pass < 2; pass++)
        for (int i = 0; i < nd; i++) {
            if (first[i] != (pass == 0)) continue;
            int *L = NULL, *U = NULL;
            for (int q = 0; q < nl; q++) if (left[q].k == din[i].o) L = &left[q].n;
            for (int q = 0; q < nu; q++) if (un[q].k == din[i].c) U = &un[q].n;
            if (L && *L > 0) { (*L)--; ok++; }
            else if (U && *U > 0) { (*U)--; ok++; }
        }
    free(first);
    jv_set(a, r, "bag", jv_int(a, nd));
    jv_set(a, r, "bag_ok", jv_int(a, ok));
    jv_set(a, r, "bag_games", jv_int(a, nd > 0));
    jv_set(a, r, "bag_exact", jv_int(a, nd > 0 && ok == nd && nd == nt));
    free(din); free(tin); free(left); free(un);
    return r;
}
