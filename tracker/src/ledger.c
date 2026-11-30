/* ledger.h */
#include "ledger.h"
#include "doname.h"
#include "rx.h"
#include "mon.inc"

#define LUCKMAX 10
#define LUCKADD 3
#define MAXVALUE 24
#define RECOVER 500
#define NMON ((int)(sizeof MON_CLASS / sizeof *MON_CLASS))
#define NDIFF ((int)(sizeof MON_DIFF / sizeof *MON_DIFF))

static const MonDiff *diff_of(S name) {
    for (int i = 0; i < NDIFF; i++) if (seqc(name, MON_DIFF[i].name)) return &MON_DIFF[i];
    return NULL;
}
static int has_sub(S s, const char *c) { return s.p && sfind(s, sc(c), 0) >= 0; }
static int srch(const Rx *r, S s) { Cap c; return s.p && rx_search(r, s, 0, &c); }
static int64_t clamp(int64_t x) { return x < -LUCKMAX ? -LUCKMAX : x > LUCKMAX ? LUCKMAX : x; }
static int64_t imax(int64_t a, int64_t b) { return a > b ? a : b; }
static int64_t imin(int64_t a, int64_t b) { return a < b ? a : b; }
static S lower(Arena *a, S s) {
    uint8_t *p = aalloc(a, s.n + 1);
    for (int i = 0; i < s.n; i++) p[i] = s.p[i] >= 'A' && s.p[i] <= 'Z' ? s.p[i] + 32 : s.p[i];
    return (S){p, s.n};
}
static S before_label(S t) {  /* re.split(' (?:called|named) ', t)[0] */
    Cap c;
    return t.p && rx_search(&RX_luck_CALLED_NAMED, t, 0, &c) ? sub(t, 0, c.v[0]) : t;
}
static S get_s(Jv *o, const char *k) { return jv_s(jv_get(o, k)); }

/* ---------------------------------------------------------------- what a Luck event is worth */

static int corpse(S what, S *name) {  /* the monster a corpse text names */
    Cap c;
    if (!what.p || !rx_match(&RX_luck_CORPSE, what, 0, &c)) return 0;
    *name = rx_group(what, &c, 1);
    return 1;
}

static void gem_gain(Arena *a, S what, Jv *cands, int out[3]) {
    #define ONE(t) (has_sub(before_label(t), "") && srch(&RX_luck_GEM_TAIL, before_label(t)) ? (srch(&RX_luck_CALLED_NAMED, t) ? 2 : 1) : 5)
    if (what.p && what.n) { int v = ONE(what); out[0] = out[1] = out[2] = v; return; }
    int v[256], n = 0;
    for (int i = 0; cands && i < cands->n && n < 256; i++) {
        S c = jv_s(cands->v[i]);
        if (!c.p || !c.n || srch(&RX_luck_NOT_GEM, c)) continue;
        v[n++] = ONE(c);
    }
    #undef ONE
    if (!n) { out[0] = 1; out[1] = 5; out[2] = 5; return; }
    int lo = v[0], hi = v[0], cnt[6] = {0};
    for (int i = 0; i < n; i++) { lo = v[i] < lo ? v[i] : lo; hi = v[i] > hi ? v[i] : hi; cnt[v[i]]++; }
    int mode = 1;
    for (int x = 1; x <= 5; x++) if (cnt[x] > cnt[mode]) mode = x;  /* max(set(v), key=v.count): the least of the commonest */
    out[0] = lo; out[1] = mode; out[2] = hi;
    (void)a;
}

static void catch_gain(Jv *o, const char *align, int out[3]) {
    S gem = get_s(o, "gem"), how = get_s(o, "how");
    if (!gem.p) gem = S0;
    if ((how.p && (seqc(how, "glass") || seqc(how, "junk"))) || srch(&RX_luck_CATCH_JUNK, gem)) { out[0] = out[1] = out[2] = 0; return; }
    int seen = how.p != NULL, buddy;
    if (!seen) {
        S by = get_s(o, "by");
        Cap c;
        int mm = by.p && rx_search(&RX_luck_UNICORN, by, 0, &c);
        const char *uni = NULL;
        if (mm) { S col = rx_group(by, &c, 1); uni = seqc(col, "white") ? "Law" : seqc(col, "gray") ? "Neu" : "Cha"; }
        buddy = !mm || !align || !strcmp(uni, align);
    } else buddy = seqc(how, "buddy");
    if (srch(&RX_luck_VALUABLE, gem)) {
        if (buddy) { out[0] = out[1] = out[2] = 5; } else { out[0] = -3; out[1] = 0; out[2] = 3; }
        return;
    }
    int v = srch(&RX_luck_CALLED_NAMED, gem) ? 2 : 1;
    if (buddy) {
        if (seen) { out[0] = out[1] = out[2] = v; } else { out[0] = 0; out[1] = v == 2 ? v : 0; out[2] = v; }
        return;
    }
    out[0] = -1; out[1] = 0; out[2] = 1;
}

static int cmp_int(const void *x, const void *y) { int a = *(const int *)x, b = *(const int *)y; return a - b; }

static void clover_gain(S what, int chaotic, Jv *cands, int out[3]) {
    if ((!what.p || !what.n) && cands && cands->n) {
        int g[256], n = 0;
        for (int i = 0; i < cands->n && n < 256; i++) {
            S x = jv_s(cands->v[i]);
            if (!x.p || !x.n || !has_sub(x, "corpse") || srch(&RX_luck_LIZARD, x)) continue;
            int o[3];
            clover_gain(x, chaotic, NULL, o);
            g[n++] = o[1];
        }
        if (n) {
            qsort(g, n, sizeof *g, cmp_int);
            out[0] = g[0]; out[1] = g[n / 2]; out[2] = g[n - 1];
            return;
        }
    }
    S name;
    const MonDiff *d = corpse(what, &name) ? diff_of(name) : NULL;
    if (!d) { out[0] = 1; out[1] = 2; out[2] = 5; return; }
    int v = d->diff + 1 + (d->undead && !chaotic ? 1 : 0) + (has_sub(name, "unicorn") ? 3 : 0);
    out[0] = out[1] = out[2] = v * LUCKMAX / 48;
}

static int is_luck_item(Arena *a, S t, int gray) {
    if (srch(&RX_luck_TYPED, before_label(t))) return 0;
    if (srch(&RX_luck_LUCKY, t)) return 1;
    Cap c;
    if (!t.p || !rx_search(&RX_luck_UNTYPED, t, 0, &c)) return 0;
    S g1 = rx_group(t, &c, 1), g2 = rx_group(t, &c, 2);
    Buf b = {0};
    if (g1.p && g1.n) bput(&b, (const char *)g1.p, g1.n);
    if (g2.p && g2.n) { if (b.n) bput(&b, " ", 1); bput(&b, (const char *)g2.p, g2.n); }
    S j = lower(a, (S){(uint8_t *)(b.p ? b.p : ""), (int)b.n});
    free(b.p);
    if (srch(&RX_luck_NOT_LUCK, j)) return 0;
    Buf nm = {0};  /* re.sub(r'\b(?:not?|non)[ -]?\w+|!\w+', '', j) */
    int pos = 0;
    while (pos <= j.n && rx_search(&RX_luck_NEG_WORD, j, pos, &c)) {
        bput(&nm, (const char *)j.p + pos, c.v[0] - pos);
        pos = c.v[1] > c.v[0] ? c.v[1] : c.v[1] + 1;
    }
    if (pos < j.n) bput(&nm, (const char *)j.p + pos, j.n - pos);
    S n = {(uint8_t *)(nm.p ? nm.p : ""), (int)nm.n};
    int r = has_sub(n, "luck") ? 1 : srch(&RX_luck_FTL, n) ? 0 : gray;
    free(nm.p);
    return r;
}

typedef struct { int have, sign, amulet, bonus; } Carry;
static int carry_eq(Carry x, Carry y) { return x.have == y.have && x.sign == y.sign && x.amulet == y.amulet && x.bonus == y.bonus; }

static Carry carried(Arena *a, Jv *inv, int gray) {
    Carry r = {0};
    int64_t bl = 0, al = 0;
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        Jv *it = inv->v[i];
        S t = get_s(it, "t");
        if (!t.p) t = S0;
        if (srch(&RX_luck_AMULET, t) && !has_sub(t, "cheap plastic")) r.amulet = 1;
        if (is_luck_item(a, t, gray)) {
            int64_t q = jv_i(jv_get(it, "q"), 0);
            if (!q) q = 1;
            int64_t d = srch(&RX_luck_CURSED, t) ? -q : srch(&RX_luck_BLESSED, t) ? q : 0;
            r.have = 1; bl += d; al += d ? d : q;
        }
    }
    r.sign = (bl > 0) - (bl < 0);
    r.bonus = !r.have ? 0 : al >= 0 ? LUCKADD : -LUCKADD;
    return r;
}

/* ---------------------------------------------------------------- the attributes window's pages as one reading */

static Jv *readings(Arena *a, Jv *obs) {
    Jv *out = jv_arr(a);
    static const char *const MERGE[] = {"band", "more", "good_stays", "bad_stays", "al", "pray", "anger", "crowned"};
    for (int i = 0; obs && i < obs->n; i++) {
        Jv *o = obs->v[i];
        if (seqc(get_s(o, "k"), "enl") && out->n && seqc(get_s(out->v[out->n - 1], "k"), "enl")) {
            Jv *p = out->v[out->n - 1];
            if (jv_eq(jv_get(p, "s") ? jv_get(p, "s") : &JNULL, jv_get(o, "s") ? jv_get(o, "s") : &JNULL) &&
                jv_eq(jv_get(p, "turn") ? jv_get(p, "turn") : &JNULL, jv_get(o, "turn") ? jv_get(o, "turn") : &JNULL) &&
                jv_i(jv_get(o, "page"), 0) > 1) {
                for (int k = 0; k < 8; k++) if (jv_get(o, MERGE[k])) jv_set(a, p, MERGE[k], jv_get(o, MERGE[k]));
                Jv *pm = jv_get(p, "magic");
                jv_set(a, p, "magic", jv_truth(pm) ? pm : (jv_get(o, "magic") ? jv_get(o, "magic") : &JNULL));
                jv_set(a, p, "page", jv_get(o, "page") ? jv_get(o, "page") : &JNULL);
                continue;
            }
        }
        jv_push(a, out, jv_copy(a, o));
    }
    for (int i = 0; i < out->n; i++) {
        Jv *o = out->v[i];
        if (!seqc(get_s(o, "k"), "enl")) continue;
        Jv *pg = jv_get(o, "page"), *np = jv_get(o, "npages");
        int last = !pg || pg->t == J_NULL || jv_eq(pg, np ? np : &JNULL);
        jv_set(a, o, "complete", jv_bool(jv_truth(jv_get(o, "magic")) && last));
    }
    return out;
}

/* ---------------------------------------------------------------- the events in (session, turn) order */

typedef struct { int64_t s, turn; int prio, i; Jv *o; } Ev;
static int cmp_ev(const void *x, const void *y) {
    const Ev *a = x, *b = y;
    if (a->s != b->s) return a->s < b->s ? -1 : 1;
    if (a->turn != b->turn) return a->turn < b->turn ? -1 : 1;
    if (a->prio != b->prio) return a->prio - b->prio;
    return a->i - b->i;
}
static int64_t ev_s(Jv *o) { Jv *s = jv_get(o, "s"); return s ? jv_i(s, 0) : 0; }
static int64_t ev_turn(Jv *o) { Jv *t = jv_get(o, "turn"); return t && t->t == J_INT ? t->i : 0; }

/* ---------------------------------------------------------------- u.uluck through the game */

typedef struct { int64_t s, t; Carry c; } St;

static const struct { int k; int lo, hi; } BAND[] = {{10, 10, 13}, {5, 5, 9}, {1, 1, 4}, {0, 0, 0}, {-1, -4, -1}, {-5, -9, -5}, {-10, -13, -10}};

typedef struct {
    St *st; int nst;
    int over_i, has_over; Carry over;
    int64_t u, base, turn;
    int angry;
} LS;

static Carry stone(LS *L, int64_t t, int64_t s, int *idx) {
    int i = -1;
    for (int j = 0; j < L->nst; j++) {
        if (L->st[j].s > s || (L->st[j].s == s && L->st[j].t > t)) break;
        i = j;
    }
    if (idx) *idx = i;
    if (L->has_over && L->over_i == i) return L->over;
    return i >= 0 ? L->st[i].c : (Carry){0};
}

static void run_to(LS *L, int64_t t, int64_t s) {
    if (t == NONE || t <= L->turn) return;
    for (int64_t k = L->turn / 300 + 1; k <= t / 300; k++) {
        if (L->u == L->base) break;
        Carry c = stone(L, k * 300, s, NULL);
        if (k % 2 && !(c.amulet || L->angry)) continue;
        if (L->u > L->base && (!c.have || c.sign < 0)) L->u--;
        else if (L->u < L->base && (!c.have || c.sign > 0)) L->u++;
    }
    L->turn = t;
}

static int gains(S what) {
    S name;
    const MonDiff *d = corpse(what, &name) ? diff_of(name) : NULL;
    return d && !d->undead && !has_sub(what, "unicorn") && !has_sub(what, "partly eaten") && (d->diff + 1) * LUCKMAX / 48 >= 1;
}

void lg_luck(Arena *a, Jv *obs, Jv *rows, const char *align, const At *at, int n, LuckAt *out) {
    memset(out, 0, n * sizeof *out);
    if (!obs || obs->t != J_ARR) return;
    int chaotic = align && !strcmp(align, "Cha");
    LS L = {0};
    L.turn = 1;
    L.st = aalloc(a, (rows->n + 1) * sizeof *L.st);
    Carry cur = {0};
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *inv = jv_get(r, "inv"), *t = jv_get(r, "turn");
        if (!inv || !t || t->t == J_NULL) continue;
        Carry c = carried(a, inv, 1);
        if (!carry_eq(c, cur)) { L.st[L.nst++] = (St){jv_i(jv_get(r, "s"), 0), jv_i(t, 0), c}; cur = c; }
    }
    int64_t *lt_s = aalloc(a, (rows->n + 1) * sizeof *lt_s), *lt_t = aalloc(a, (rows->n + 1) * sizeof *lt_t);
    int nlt = 0;
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *t = jv_get(r, "turn");
        if (!t || t->t == J_NULL) continue;
        int64_t s = jv_i(jv_get(r, "s"), 0);
        int k = 0;
        while (k < nlt && lt_s[k] != s) k++;
        if (k == nlt) { lt_s[nlt] = s; nlt++; }
        lt_t[k] = jv_i(t, 0);
    }
    Jv *rd = readings(a, obs);
    int ne = rd->n + n + nlt, m = 0;
    Ev *ev = aalloc(a, (ne + 1) * sizeof *ev);
    for (int i = 0; i < rd->n; i++) ev[m++] = (Ev){ev_s(rd->v[i]), ev_turn(rd->v[i]), 1, i, rd->v[i]};
    for (int i = 0; i < n; i++) ev[m++] = (Ev){at[i].s, at[i].turn, 0, i, NULL};
    int64_t smax = 0;
    for (int k = 0; k < nlt; k++) smax = k == 0 || lt_s[k] > smax ? lt_s[k] : smax;
    for (int k = 0; k < nlt; k++) ev[m++] = (Ev){lt_s[k], lt_t[k], 2, 0, NULL};
    qsort(ev, m, sizeof *ev, cmp_ev);
    int64_t cur_s = 0, pray_turn = NONE, last_pray = NONE;
    for (int e = 0; e < m; e++) {
        int64_t s = ev[e].s;
        Jv *o = ev[e].o;
        if (s != cur_s) {
            int64_t lt = NONE;
            for (int k = 0; k < nlt; k++) if (lt_s[k] == cur_s) lt = lt_t[k];
            run_to(&L, lt, cur_s);
            L.u = clamp(L.u - L.base);  /* save.c undoes the day's adjustment */
            L.base = 0; cur_s = s;
        }
        if (!o && ev[e].prio == 0) {
            run_to(&L, ev[e].turn, s);
            out[ev[e].i] = (LuckAt){1, L.u, L.base};
            continue;
        }
        if (!o) { run_to(&L, ev[e].turn, s); continue; }  /* the end of a session */
        Jv *ot = jv_get(o, "turn");
        if (ot && ot->t == J_INT) run_to(&L, ot->i, s);
        S k = get_s(o, "k");
        int g[3];
        #define MORE() (stone(&L, L.turn, s, NULL).bonus)
        if (seqc(k, "gem")) { catch_gain(o, align, g); L.u = clamp(L.u + g[1]); }
        else if (seqc(k, "sac")) {
            if (!jv_truth(jv_get(o, "out"))) {
                int all = 1;
                S what = get_s(o, "what");
                Jv *cands = jv_get(o, "cands");
                if (what.p && what.n) all = gains(what);
                else if (jv_truth(cands)) { for (int i = 0; i < cands->n; i++) if (!gains(jv_s(cands->v[i]))) { all = 0; break; } }
                else all = gains((S){NULL, 0});
                L.u = all ? LUCKMAX : imax(L.u, 0);
            }
        }
        else if (seqc(k, "gem_buddy")) { gem_gain(a, get_s(o, "what"), jv_get(o, "cands"), g); L.u = clamp(L.u + g[1]); }
        else if (seqc(k, "gem_cross")) { gem_gain(a, get_s(o, "what"), jv_get(o, "cands"), g); L.u = clamp(L.u + 0); }
        else if (seqc(k, "clover")) { clover_gain(get_s(o, "what"), chaotic, jv_get(o, "cands"), g); L.u = imax(0, clamp(L.u + g[1])); }
        else if (seqc(k, "hopeful") || seqc(k, "mollified_some") || seqc(k, "throne_up")) { if (L.u < 0) L.u++; }
        else if (seqc(k, "reconcile") || seqc(k, "mollified")) { L.u = imax(L.u, 0); L.angry = 0; }
        else if (seqc(k, "own_race") || seqc(k, "reject")) { L.u = clamp(L.u - 5); L.angry = 1; }
        else if (seqc(k, "altar_blood")) L.u = clamp(L.u + 2);
        else if (seqc(k, "power_up")) L.u = clamp(L.u + 1);
        else if (seqc(k, "power_down") || seqc(k, "fake_amulet") || seqc(k, "pet_died")) L.u = clamp(L.u - 1);
        else if (seqc(k, "convert")) L.u = clamp(L.u - 3);
        else if (seqc(k, "murder") || seqc(k, "mirror")) L.u = clamp(L.u - 2);
        else if (seqc(k, "guilty")) L.u = clamp(L.u - 5);
        else if (seqc(k, "cannibal")) L.u = clamp(L.u - 3);
        else if (seqc(k, "throne_curse")) { if (L.u + MORE() > 0) L.u = clamp(L.u - 1); }
        else if (seqc(k, "fullmoon")) { L.u = clamp(L.u + 1); L.base++; }
        else if (seqc(k, "friday13")) { L.u = clamp(L.u - 1); L.base--; }
        else if (seqc(k, "pray")) pray_turn = ot && ot->t == J_INT ? ot->i : NONE;
        else if (seqc(k, "pray_hell")) pray_turn = NONE;
        else if (seqc(k, "pray_ok")) { pray_turn = NONE; last_pray = ot && ot->t == J_INT ? ot->i : NONE; L.angry = 0; L.u = imax(L.u, -MORE()); }
        else if (seqc(k, "angry")) {
            int64_t t = ot && ot->t == J_INT ? ot->i : NONE;
            if (pray_turn != NONE && t != NONE && t - pray_turn <= 6) {
                if (!L.angry && L.u + MORE() >= 0) L.u = clamp(L.u - 3);
                else { int soon = last_pray != NONE && t - last_pray < 300; L.u = clamp(L.u - (soon ? 3 : 0)); }
                L.angry = 1; pray_turn = NONE; last_pray = t;
            }
        }
        if (seqc(k, "enl")) {
            int64_t nmore = MORE();
            if (jv_truth(jv_get(o, "complete"))) {
                int64_t mv = jv_i(jv_get(o, "more"), 0), mm = mv == 1 ? LUCKADD : mv == -1 ? -LUCKADD : 0;
                int64_t band = jv_get(o, "band") ? jv_i(jv_get(o, "band"), 0) : 0;
                int lo = 0, hi = 0;
                for (int b = 0; b < 7; b++) if (BAND[b].k == band) { lo = BAND[b].lo; hi = BAND[b].hi; }
                L.u = imin(imax(L.u, imax(-LUCKMAX, lo - mm)), imin(LUCKMAX, hi - mm));
                int idx;
                Carry c = stone(&L, L.turn, s, &idx);
                int good = jv_get(o, "good_stays") != NULL, bad = jv_get(o, "bad_stays") != NULL;
                Carry seen = {mm != 0, mm ? (good || bad ? good - bad : c.sign) : 0, c.amulet, (int)mm};
                if (!carry_eq(seen, (Carry){c.have, c.sign, c.amulet, (int)nmore})) { L.has_over = 1; L.over_i = idx; L.over = seen; }
            }
        }
        #undef MORE
    }
    (void)smax;
}

/* ---------------------------------------------------------------- the prayer timeout, anger and record */

static const char *const BANDS[] = {"transgressed", "sinned", "strayed", "nominally", "haltingly", "", "stridently", "fervently", "devoutly", "piously"};
static const int LO[] = {-99, -8, -3, 0, 1, 3, 4, 9, 14, 20};
static const int64_t PRAY_OK[] = {350, 1496, 2505};
#define SMITE 299
#define WISH 100

static int64_t cap(int64_t turn) { return 10 + (turn > 0 ? turn : 0) / 200; }

static int worth(S what, int chaotic, int *ok) {
    S name;
    const MonDiff *d = corpse(what, &name) ? diff_of(name) : NULL;
    *ok = d != NULL;
    if (!d) return 0;
    int v = d->diff + 1 + (d->undead && !chaotic ? 1 : 0) + (has_sub(name, "unicorn") ? 3 : 0);
    return v < MAXVALUE ? v : MAXVALUE;
}

static int out_has(Jv *outs, const char *k) {
    for (int i = 0; outs && outs->t == J_ARR && i < outs->n; i++) if (seqc(jv_s(outs->v[i]), k)) return 1;
    return 0;
}

void lg_piety(Arena *a, Jv *obs, int chaotic, const At *at, int n, PietyAt *out) {
    memset(out, 0, n * sizeof *out);
    if (!obs || obs->t != J_ARR) return;
    Jv *rd = readings(a, obs);
    int m = 0;
    Ev *ev = aalloc(a, (rd->n + n + 1) * sizeof *ev);
    for (int i = 0; i < rd->n; i++) ev[m++] = (Ev){ev_s(rd->v[i]), ev_turn(rd->v[i]), 1, i, rd->v[i]};
    for (int i = 0; i < n; i++) ev[m++] = (Ev){at[i].s, at[i].turn, 0, i, NULL};
    qsort(ev, m, sizeof *ev, cmp_ev);
    int64_t T = 300, tt = 1, rec = 0, since = 0, gifts = 0, pray_t = NONE, pray_T = NONE;
    int anger = 0, crowned = 0, demigod = 0, free_ = 1, has_pray = 0;
    #define RECORD(t) (free_ ? cap(t) : imin(rec, cap(t)))
    #define LOW(t, r) (free_ = 0, rec = (r), since = (t))
    #define GOOD() (anger = 0, (!free_ && rec < 0) ? (rec = 0) : 0)
    for (int e = 0; e < m; e++) {
        int64_t turn = ev[e].turn;
        Jv *o = ev[e].o;
        if (turn > tt) { T = imax(0, T - (turn - tt)); tt = turn; }
        if (!free_ && turn - since >= RECOVER) free_ = 1;
        if (!o) { out[ev[e].i] = (PietyAt){1, anger, free_, T, RECORD(turn)}; continue; }
        S k = get_s(o, "k");
        if (seqc(k, "pray")) { has_pray = 1; pray_t = turn; pray_T = T; }
        else if (seqc(k, "pray_ok")) { GOOD(); T = PRAY_OK[crowned + demigod]; has_pray = 1; pray_t = turn; pray_T = NONE; }
        else if (seqc(k, "crowned")) { crowned = 1; if (has_pray && turn - pray_t <= 5) T = PRAY_OK[crowned + demigod]; }
        else if (seqc(k, "wiz_dead")) demigod = 1;
        else if (seqc(k, "angry")) {
            if (has_pray && pray_T != NONE && pray_T && turn - pray_t <= 6) anger = 1;
            T = SMITE; has_pray = 0;
        }
        else if (seqc(k, "reject") || seqc(k, "own_race")) anger = 1;
        else if (seqc(k, "wish")) T += WISH;
        else if (seqc(k, "convert")) T += 300;
        else if (seqc(k, "sac")) {
            Jv *outs = jv_get(o, "out");
            int any = jv_truth(outs);
            int goodo = out_has(outs, "hopeful") || out_has(outs, "reconcile") || out_has(outs, "clover") || out_has(outs, "gift");
            if (goodo || !any) GOOD();
            int ok;
            if (out_has(outs, "hopeful")) {
                int v = worth(get_s(o, "what"), chaotic, &ok);
                T = imax(1, T - (ok && v ? v * (chaotic ? 500 : 300) / MAXVALUE : 0));
            } else if (out_has(outs, "reconcile")) T = 0;
            else if (out_has(outs, "gift")) { T = 300 + 50 * gifts; gifts++; }
            else if (out_has(outs, "clover") || !any) T = 0;
            else if (out_has(outs, "mollified")) anger = 0;
            else if (out_has(outs, "mollified_some") || out_has(outs, "inadequacy")) anger = 1;
            else if (out_has(outs, "absolved")) {
                int v = worth(get_s(o, "what"), chaotic, &ok);
                if (!ok || !v) v = 1;
                LOW(turn, imin(0, (free_ || rec >= 0 ? -1 : rec) + v));
            }
        }
        if (seqc(k, "helm_on") || seqc(k, "helm_off") || (seqc(k, "new_dir") && jv_truth(jv_get(o, "sudden")))) LOW(turn, 0);
        else if (seqc(k, "bad_idea") && !jv_truth(jv_get(o, "prob"))) LOW(turn, -(cap(turn) / 2) - 20);
        else if (seqc(k, "god_well")) free_ = 1;
        else if (seqc(k, "god_pleased")) { if (cap(turn) > 13 && (free_ || !(4 <= rec && rec <= 13))) LOW(turn, 4); }
        else if (seqc(k, "god_sat")) { if (free_ || !(0 <= rec && rec <= 3)) LOW(turn, 0); }
        else if (seqc(k, "enl")) {
            if (jv_truth(jv_get(o, "final"))) continue;
            if (jv_truth(jv_get(o, "crowned"))) crowned = 1;
            Jv *pr = jv_get(o, "pray");
            if (jv_truth(jv_get(o, "anger"))) anger = 1;
            else if (pr && pr->t != J_NULL) anger = 0;
            if (pr && pr->t == J_INT && pr->i == 1 && T > 200) T = 0;
            Jv *al = jv_get(o, "al");
            if (al && al->t == J_STR) {
                int bi = -1;
                for (int b = 0; b < 10; b++) if (seqc(al->s, BANDS[b])) bi = b;
                if (bi >= 0) {
                    int64_t lo = bi == 0 ? NONE : LO[bi], hi = bi == 9 ? NONE : LO[bi + 1] - 1;
                    if (bi == 9) free_ = 1;
                    else if (hi != NONE && cap(turn) > hi && (free_ || !((lo == NONE || rec >= lo) && rec <= hi))) LOW(turn, lo != NONE ? lo : hi);
                }
            }
        }
    }
    #undef RECORD
    #undef LOW
    #undef GOOD
}

/* ---------------------------------------------------------------- genocides */

static S species(Arena *a, S plural) {
    S p = strip(plural);
    while (p.n && (p.p[p.n - 1] == '.' || p.p[p.n - 1] == '!')) p.n--;
    p = strip(p);
    S lp = lower(a, p);
    for (int i = NMON - 1; i >= 0; i--) {  /* the last of the names with this plural, as a dict built in order keeps */
        S pl = lower(a, dn_plural(a, sc(MON_CLASS[i].name)));
        if (seq(pl, lp)) return sc(MON_CLASS[i].name);
    }
    return p;
}

static const MonClass *mon(S name) {
    for (int i = 0; i < NMON; i++) if (seqc(name, MON_CLASS[i].name)) return &MON_CLASS[i];
    return NULL;
}

typedef struct { int64_t s, turn; int cls; S name; const MonClass *mon; } GenoEv;
struct Geno { GenoEv *v; int n; };

Geno *lg_geno(Arena *a, Jv *obs) {
    Geno *g = aalloc(a, sizeof *g);
    g->n = 0;
    g->v = aalloc(a, ((obs && obs->t == J_ARR ? obs->n : 0) + 1) * sizeof *g->v);
    for (int i = 0; obs && obs->t == J_ARR && i < obs->n; i++) {
        Jv *o = obs->v[i];
        S k = get_s(o, "k");
        int cls = seqc(k, "geno_class");
        if (!cls && !seqc(k, "geno")) continue;
        GenoEv *e = &g->v[g->n++];
        e->s = jv_i(jv_get(o, "s"), 0);
        e->turn = jv_i(jv_get(o, "turn"), 0);
        e->cls = cls;
        e->name = cls ? S0 : species(a, get_s(o, "what"));
        e->mon = cls ? NULL : mon(e->name);
    }
    return g;
}

Jv *lg_genocided(Arena *a, const Geno *g, int64_t s, int64_t turn) {
    Jv *out = jv_arr(a);
    int64_t as = NONE, at_ = NONE;
    int sym = 0, asked = 0;
    for (int i = 0; g && i < g->n; i++) {
        const GenoEv *e = &g->v[i];
        if (e->s > s || (e->s == s && e->turn >= turn)) continue;
        if (e->cls) { asked = 1; as = e->s; at_ = e->turn; sym = 0; continue; }
        const MonClass *c = e->mon;
        int whole = 0;
        if (c && asked && as == e->s && 0 <= e->turn - at_ && e->turn - at_ <= 1) {
            if (!sym) sym = c->sym;
            if (c->sym == sym) whole = 1;
        }
        if (whole) {
            for (int j = 0; j < NMON; j++) {
                if (MON_CLASS[j].sym != c->sym || !MON_CLASS[j].geno) continue;
                int dup = 0;
                for (int q = 0; q < out->n; q++) if (seqc(out->v[q]->s, MON_CLASS[j].name)) dup = 1;
                if (!dup) jv_push(a, out, jv_strc(a, MON_CLASS[j].name));
            }
        } else {
            int dup = 0;
            for (int q = 0; q < out->n; q++) if (seq(out->v[q]->s, e->name)) dup = 1;
            if (!dup) jv_push(a, out, jv_str(a, e->name));
        }
    }
    return out;
}
