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

static const MonClass *mon(S name);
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
    /* dothrow.c thitmonst: a unicorn catches gems and stones; a pet its food (dog.c) and a quest leader the artifact say the same */
    int gemc = srch(&RX_luck_VALUABLE, gem) || has_sub(gem, "gem") || has_sub(gem, "stone") || has_sub(gem, "glass") || has_sub(gem, "rock");
    if (!gemc || (how.p && (seqc(how, "glass") || seqc(how, "junk"))) || srch(&RX_luck_CATCH_JUNK, gem)) { out[0] = out[1] = out[2] = 0; return; }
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
    int r = has_sub(n, "luck") ? 1 : srch(&RX_luck_FTL, n) ? 0 : !gray ? 0 : g1.p && g1.n ? 1 : 2;  /* 2: a gray stone the hero gave no name */
    free(nm.p);
    return r;
}

typedef struct { int have, sign, amulet, bonus; } Carry;
static int carry_eq(Carry x, Carry y) { return x.have == y.have && x.sign == y.sign && x.amulet == y.amulet && x.bonus == y.bonus; }

/* n, sure: how many luck items, and whether none of them may have left unseen (u); kind: each item's is_luck_item (a
   loadstone none); keep: by letter, the lone gray stones of no name taken as luckstones (NULL: all) */
static Carry carried(Jv *inv, const uint8_t *kind, const uint8_t *keep, int64_t *n, int *sure) {
    Carry r = {0};
    int64_t bl = 0, al = 0;
    if (n) *n = 0;
    if (sure) *sure = 1;
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        Jv *it = inv->v[i];
        S t = get_s(it, "t");
        if (!t.p) t = S0;
        if (srch(&RX_luck_AMULET, t) && !has_sub(t, "cheap plastic")) r.amulet = 1;
        int k = kind[i];
        if (k) {
            int64_t q = jv_i(jv_get(it, "q"), 0);
            if (!q) q = 1;
            if (k == 2 && q > 1) continue;  /* mkobj.c mksobj: flint and touchstones are made in twos, a luckstone never (a player's stack of them has a name) */
            S l = get_s(it, "l");
            if (k == 2 && keep && !keep[l.p && l.n ? l.p[0] & 127 : 0]) continue;
            int64_t d = srch(&RX_luck_CURSED, t) ? -q : srch(&RX_luck_BLESSED, t) ? q : 0;
            r.have = 1; bl += d; al += d ? d : q;
            if (n) *n += q;
            if (sure && jv_truth(jv_get(it, "u"))) *sure = 0;
        }
    }
    r.sign = (bl > 0) - (bl < 0);
    r.bonus = !r.have ? 0 : al >= 0 ? LUCKADD : -LUCKADD;
    return r;
}

/* a lone gray stone of no name is a luckstone about 3 times in 10 (objects.c oc_prob, mkobj.c mksobj): the likeliest pass
   takes one only if picked up on the Mines' End level (mines.des: a luckstone on each variant) or shown as a luck item
   before at its letter (forgotten); one dropped and picked up again gets its letter back (invent.c assigninvlet) */
static void plain_stones(Arena *a, Jv *inv, S special, uint8_t *kind, uint8_t *keep, uint8_t *was) {
    uint8_t now[128] = {0};
    int moved = 0;
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        S t = get_s(inv->v[i], "t"), l = get_s(inv->v[i], "l");
        int k = kind[i] = jv_truth(jv_get(inv->v[i], "load")) ? 0 : is_luck_item(a, t.p ? t : S0, 1);
        if (l.p && l.n) now[l.p[0] & 127] = k == 2 && jv_i(jv_get(inv->v[i], "q"), 1) > 1 ? 0 : k;
    }
    for (int l = 0; l < 128; l++) if (was[l] == 2 && now[l] != 2 && keep[l]) moved = 1;  /* #adjust takes it to another letter */
    for (int l = 0; l < 128; l++) if (now[l] == 2 && was[l] != 2) keep[l] = keep[l] || was[l] == 1 || moved || seqc(special, "mines_end");
    memcpy(was, now, sizeof now);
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

/* ---------------------------------------------------------------- the events in (session, turn, frame) order */

enum { P_OBS, P_AT, P_END };  /* an observation; a point, after its frame's observations; the end of a session */
typedef struct { int64_t s, turn, f; int prio, i; Jv *o; } Ev;
static int cmp_ev(const void *x, const void *y) {
    const Ev *a = x, *b = y;
    if (a->s != b->s) return a->s < b->s ? -1 : 1;
    if (a->turn != b->turn) return a->turn < b->turn ? -1 : 1;
    if (a->f != b->f) return a->f < b->f ? -1 : 1;
    if (a->prio != b->prio) return a->prio - b->prio;
    return a->i - b->i;
}
/* a prayer's outcome message within two turns after e: the end of a prayer inferred without one (pray_end) yields to it */
static int outcome_follows(const Ev *ev, int e, int m) {
    for (int j = e + 1; j < m && ev[j].s == ev[e].s && ev[j].turn <= ev[e].turn + 2; j++) {
        if (!ev[j].o) continue;
        S k = get_s(ev[j].o, "k");
        if (seqc(k, "angry") || seqc(k, "pray_ok") || seqc(k, "pray_hell")) return 1;
    }
    return 0;
}
static int64_t ev_s(Jv *o) { Jv *s = jv_get(o, "s"); return s ? jv_i(s, 0) : 0; }
static int64_t ev_turn(Jv *o) { Jv *t = jv_get(o, "turn"); return t && t->t == J_INT ? t->i : 0; }
static int64_t ev_f(Jv *o) { Jv *f = jv_get(o, "f"); return f && f->t == J_INT ? f->i : 0; }

/* ---------------------------------------------------------------- u.uluck through the game */

typedef struct { int64_t s, t, f; Carry c; int fresh; } St;  /* fresh: the luck items themselves changed or were shown again */

static const struct { int k; int lo, hi; } BAND[] = {{10, 10, 13}, {5, 5, 9}, {1, 1, 4}, {0, 0, 0}, {-1, -4, -1}, {-5, -9, -5}, {-10, -13, -10}};

typedef struct { int64_t s, t; int on; } Sk;
#define UNREC 20  /* a recording cut short loses a few turns; more between two sessions is play not recorded */

typedef struct { int64_t s, f, lv; int un; } Af;  /* a level from a frame on (un unused); what was learnt of the altar of a level */
typedef struct {
    St *st; int nst;
    Sk *sk; int nsk;
    Af *lv, *af; int nlv, naf;
    int64_t base, turn;
} LS;
/* one world the draws nothing showed may have left: u.uluck, whether the god is angry (u.ugangr > 0), and what an attributes
   window or a curse said against the inventory (over), which holds until the luck items next change or show */
typedef struct { int64_t u; int angry, has_over, over_i; Carry over; } W;
#define MAXW 4096

static int st_at(const LS *L, int64_t t, int64_t f, int64_t s) {  /* the luck items carried at (s, t, f): an index in st */
    int i = -1;
    for (int j = 0; j < L->nst; j++) {
        const St *p = &L->st[j];
        if (p->s > s || (p->s == s && (p->t > t || (p->t == t && p->f > f)))) break;
        i = j;
    }
    return i;
}
static Carry stone(const LS *L, W *w, int i) {
    Carry c = i >= 0 ? L->st[i].c : (Carry){0};
    for (int j = w->over_i + 1; w->has_over && j <= i; j++) if (L->st[j].fresh) w->has_over = 0;
    if (w->has_over) { int am = c.amulet; c = w->over; c.amulet = am; }
    return c;
}

/* on a Sokoban level with holes left: one the hero has not been above (trap.c maybe_finish_sokoban ends the rules with the last hole) */
static int soko(LS *L, int64_t t, int64_t s) {
    int on = 0;
    for (int j = 0; j < L->nsk; j++) {
        if (L->sk[j].s > s || (L->sk[j].s == s && L->sk[j].t > t)) break;
        on = L->sk[j].on;
    }
    return on;
}

static int64_t lv_at(const LS *L, int64_t s, int64_t f) {
    int64_t lv = NONE;
    for (int j = 0; j < L->nlv; j++) {
        if (L->lv[j].s > s || (L->lv[j].s == s && L->lv[j].f > f)) break;
        lv = L->lv[j].lv;
    }
    return lv;
}
/* whether the altar of the level at (s, f) is Moloch's: by what was last learnt of it, else by what was learnt next; -1 nothing */
static int altar_un(const LS *L, int64_t s, int64_t f) {
    int64_t lv = lv_at(L, s, f);
    int un = -1;
    for (int j = 0; lv != NONE && j < L->naf; j++) {
        const Af *p = &L->af[j];
        if (p->lv != lv) continue;
        int after = p->s > s || (p->s == s && p->f > f);
        if (after && un >= 0) break;
        un = p->un;
        if (after) break;
    }
    return un;
}

/* timeout.c nh_timeout: Luck moves one toward the day's base every 600 turns, every 300 with the Amulet or an angry god,
   unless a luck item holds it */
static void run_to(LS *L, W *ws, int nw, int64_t t, int64_t s) {
    if (t == NONE || t <= L->turn) return;
    for (int64_t k = L->turn / 300 + 1; k <= t / 300; k++) {
        int i = -2;
        for (int j = 0; j < nw; j++) {
            W *w = &ws[j];
            if (w->u == L->base) continue;
            if (i == -2) i = st_at(L, k * 300, INT64_MAX, s);
            Carry c = stone(L, w, i);
            if (k % 2 && !(c.amulet || w->angry)) continue;
            if (w->u > L->base && (!c.have || c.sign < 0)) w->u--;
            else if (w->u < L->base && (!c.have || c.sign > 0)) w->u++;
        }
    }
    L->turn = t;
}

/* pray.c angrygods: the god's words need rn2(maxanger) >= sev, so a failed prayer whose maxanger cannot reach it is ruled
   out. 1: too soon (p_type 0, Luck -3 and anger +1 first), -1: too naughty, 0 either; lk is Luck, ul u.uluck */
#define STRIDENT 4
static int64_t maxanger(int64_t anger, int64_t lk, int64_t rec) {
    int64_t m = 3 * anger + (lk > 0 || rec >= STRIDENT ? -lk / 3 : -lk);
    return m < 1 ? 1 : m > 15 ? 15 : m;
}
static int fail_kind(Jv *o, int64_t anger, int64_t ul, int64_t lk, int64_t rec) {
    int64_t sev = jv_i(jv_get(o, "sev"), 0);
    if (!sev) return 0;
    int n = maxanger(anger, lk, rec) > sev, s = maxanger(anger + 1, clamp(ul - 3) + lk - ul, rec) > sev;
    return s && !n ? 1 : n && !s ? -1 : 0;
}

/* what the record's ledger knew as each prayer began (lg_piety), PREC values a prayer: the record, its bounds, the anger and
   its upper bound, and the counted timeout's say (1 over 200: too soon whatever the trouble; -1 run out: never too soon) */
enum { PR_REC, PR_LO, PR_HI, PR_ANGER, PR_AHI, PR_SOON, PREC };
/* pray.c can_pray: the record counts negated at the opposite god's altar (alt 2), halved at another's (alt 1) */
static void pray_align(int alt, int64_t lo, int64_t hi, int64_t *alo, int64_t *ahi) {
    if (alt == 2) { *alo = -hi; *ahi = -lo; }
    else if (alt == 1) { *alo = lo / 2; *ahi = hi / 2; }
    else { *alo = lo; *ahi = hi; }
}

static int gains(S what) {
    S name;
    const MonDiff *d = corpse(what, &name) ? diff_of(name) : NULL;
    return d && !d->undead && !has_sub(what, "unicorn") && !has_sub(what, "partly eaten") && (d->diff + 1) * LUCKMAX / 48 >= 1;
}

static int cmp_w(const void *x, const void *y) {
    const W *a = x, *b = y;
    int64_t d[] = {a->u - b->u, a->angry - b->angry, a->has_over - b->has_over, a->has_over ? a->over_i - b->over_i : 0,
                   a->has_over ? a->over.have - b->over.have : 0, a->has_over ? a->over.sign - b->over.sign : 0,
                   a->has_over ? a->over.bonus - b->over.bonus : 0};
    for (int i = 0; i < 7; i++) if (d[i]) return d[i] < 0 ? -1 : 1;
    return 0;
}

/* set 0: each draw nothing showed by its likeliest value, one world; set 1: every world the draws allow, out holding the least
   and the most of each */
static void luck(Arena *a, Jv *obs, Jv *rows, const char *align, const int64_t *prec, const uint8_t *pk, const At *at, int n, int set, LuckAt *out) {
    memset(out, 0, n * sizeof *out);
    if (!obs || obs->t != J_ARR) return;
    int chaotic = align && !strcmp(align, "Cha");
    LS L = {0};
    L.turn = 1;
    L.st = aalloc(a, (rows->n + 1) * sizeof *L.st);
    Carry cur = {0};
    int64_t pn = 0;
    uint8_t keep[128] = {0}, was[128] = {0};
    for (int i = 0, ps = 1; i < rows->n; i++) {
        Jv *r = rows->v[i], *inv = jv_get(r, "inv"), *t = jv_get(r, "turn"), *st = jv_get(r, "stats");
        if (!inv || !t || t->t == J_NULL) continue;
        int64_t nn; int sure;
        uint8_t *kind = aalloc(a, inv->n + 1);
        plain_stones(a, inv, st && st->t == J_OBJ ? jv_s(jv_get(st, "special")) : S0, kind, keep, was);
        Carry c = carried(inv, kind, set ? NULL : keep, &nn, &sure);
        int fresh = c.have != cur.have || c.sign != cur.sign || c.bonus != cur.bonus || nn > pn || (sure && !ps);
        if (fresh || !carry_eq(c, cur)) { L.st[L.nst++] = (St){jv_i(jv_get(r, "s"), 0), jv_i(t, 0), jv_i(jv_get(r, "f"), 0), c, fresh}; cur = c; }
        pn = nn; ps = sure;
    }
    L.sk = aalloc(a, (rows->n + 1) * sizeof *L.sk);
    int64_t top = NONE;
    for (int i = 0, was = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *st = jv_get(r, "stats"), *t = jv_get(r, "turn");
        if (!st || st->t != J_OBJ || !t || t->t == J_NULL) continue;
        int64_t d = jv_i(jv_get(st, "depth"), 0);
        int in = seqc(jv_s(jv_get(st, "branch")), "sokoban"), on = in && (top == NONE || d <= top);
        if (in && (top == NONE || d < top)) top = d;
        if (on != was) { L.sk[L.nsk++] = (Sk){jv_i(jv_get(r, "s"), 0), jv_i(t, 0), on}; was = on; }
    }
    L.lv = aalloc(a, (rows->n + 1) * sizeof *L.lv);
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *st = jv_get(r, "stats"), *lv = st && st->t == J_OBJ ? jv_get(st, "lv") : NULL;
        int64_t id = lv && lv->t == J_INT ? lv->i : NONE;
        if (!L.nlv || L.lv[L.nlv - 1].lv != id) L.lv[L.nlv++] = (Af){jv_i(jv_get(r, "s"), 0), jv_i(jv_get(r, "f"), 0), id, 0};
    }
    /* an altar described; one the hero's god was at odds with (pray.c dosacrifice: to a chaotic hero whose own kind's blood covers it
       that is Moloch's); one just made the hero's own */
    L.af = aalloc(a, (obs->n + 1) * sizeof *L.af);
    for (int i = 0; i < obs->n; i++) {
        Jv *o = obs->v[i];
        S k = get_s(o, "k");
        int un = seqc(k, "altar") ? jv_truth(jv_get(o, "un")) : seqc(k, "conflict") ? 1 : seqc(k, "power_up") ? 0 : -1;
        if (un >= 0) L.af[L.naf++] = (Af){ev_s(o), ev_f(o), lv_at(&L, ev_s(o), ev_f(o)), un};
    }
    int64_t *lt_s = aalloc(a, (rows->n + 1) * sizeof *lt_s), *lt_t = aalloc(a, (rows->n + 1) * sizeof *lt_t), *ft_t = aalloc(a, (rows->n + 1) * sizeof *ft_t);
    int nlt = 0;
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *t = jv_get(r, "turn");
        if (!t || t->t == J_NULL) continue;
        int64_t s = jv_i(jv_get(r, "s"), 0);
        int k = 0;
        while (k < nlt && lt_s[k] != s) k++;
        if (k == nlt) { lt_s[nlt] = s; ft_t[nlt] = jv_i(t, 0); nlt++; }
        lt_t[k] = jv_i(t, 0);
    }
    Jv *rd = readings(a, obs);
    int ne = rd->n + n + nlt, m = 0;
    Ev *ev = aalloc(a, (ne + 1) * sizeof *ev);
    for (int i = 0; i < rd->n; i++) ev[m++] = (Ev){ev_s(rd->v[i]), ev_turn(rd->v[i]), ev_f(rd->v[i]), P_OBS, i, rd->v[i]};
    for (int i = 0; i < n; i++) ev[m++] = (Ev){at[i].s, at[i].turn, at[i].f, P_AT, i, NULL};
    for (int k = 0; k < nlt; k++) ev[m++] = (Ev){lt_s[k], lt_t[k], INT64_MAX, P_END, 0, NULL};
    qsort(ev, m, sizeof *ev, cmp_ev);
    W *ws = aalloc(a, MAXW * sizeof *ws), *nx = aalloc(a, MAXW * sizeof *nx);
    memset(ws, 0, sizeof *ws);
    int nw = 1;
    /* play no recording holds leaves anything: in the likeliest world nothing moved */
    #define ANY() do { if (set) { nw = 0; for (int64_t u_ = -LUCKMAX; u_ <= LUCKMAX; u_++) for (int a_ = 0; a_ < 2; a_++) { memset(&ws[nw], 0, sizeof *ws); ws[nw].u = u_; ws[nw].angry = a_; nw++; } } } while (0)
    int64_t cur_s = 0, pray_turn = NONE, last_pray = NONE, prev_pray = NONE;
    int pq = 0, pray_alt = 0;
    for (int k = 0; m && k < nlt; k++) if (lt_s[k] == ev[0].s && ft_t[k] > UNREC) { ANY(); if (set) L.turn = ft_t[k]; }  /* a recording that starts mid-game */
    for (int e = 0; e < m; e++) {
        int64_t s = ev[e].s;
        Jv *o = ev[e].o;
        if (s != cur_s) {
            int64_t lt = NONE, ft = NONE;
            for (int k = 0; k < nlt; k++) { if (lt_s[k] == cur_s) lt = lt_t[k]; if (lt_s[k] == s) ft = ft_t[k]; }
            run_to(&L, ws, nw, lt, cur_s);
            for (int i = 0; i < nw; i++) ws[i].u = clamp(ws[i].u - L.base);  /* save.c undoes the day's adjustment */
            L.base = 0; cur_s = s;
            if (lt != NONE && ft != NONE && ft - lt > UNREC) { ANY(); if (set) L.turn = ft; }
        }
        if (!o && ev[e].prio == P_AT) {
            run_to(&L, ws, nw, ev[e].turn, s);
            LuckAt *q = &out[ev[e].i];
            int ix = st_at(&L, L.turn, ev[e].f, s);
            for (int i = 0; i < nw; i++) {
                int mo = stone(&L, &ws[i], ix).bonus;
                if (!i) *q = (LuckAt){1, ws[i].u, L.base, ws[i].u, ws[i].u, mo, mo, mo};
                q->lo = imin(q->lo, ws[i].u); q->hi = imax(q->hi, ws[i].u);
                q->more_lo = mo < q->more_lo ? mo : q->more_lo; q->more_hi = mo > q->more_hi ? mo : q->more_hi;
            }
            continue;
        }
        if (!o) { run_to(&L, ws, nw, ev[e].turn, s); continue; }  /* the end of a session */
        Jv *ot = jv_get(o, "turn");
        if (ot && ot->t == J_INT) run_to(&L, ws, nw, ot->i, s);
        S k = get_s(o, "k");
        int64_t t = ot && ot->t == J_INT ? ot->i : NONE;
        /* what the events share across the worlds */
        int failed = 0;
        const int64_t *pr = NULL;
        if (seqc(k, "pray")) { prev_pray = last_pray; last_pray = pray_turn = t; pray_alt = (int) jv_i(jv_get(o, "other"), 0); pq++; }
        else if (seqc(k, "pray_hell")) pray_turn = NONE;
        else if (seqc(k, "angry") || (seqc(k, "pray_end") && !outcome_follows(ev, e, m))) {
            failed = pray_turn != NONE && t != NONE && t - pray_turn <= 8;
            pr = prec && pq > 0 ? prec + PREC * (pq - 1) : NULL;
        }
        int nn = 0, g[3], anyin = 0, ix = st_at(&L, L.turn, ev[e].f, s);  /* anyin: a world within the band an attributes window shows (else each is taken to its edge) */
        if (set && seqc(k, "enl") && jv_truth(jv_get(o, "complete")) && !jv_truth(jv_get(o, "final"))) {
            int64_t mv = jv_i(jv_get(o, "more"), 0), mm = mv == 1 ? LUCKADD : mv == -1 ? -LUCKADD : 0, band = jv_get(o, "band") ? jv_i(jv_get(o, "band"), 0) : 0;
            for (int b = 0; b < 7; b++) if (BAND[b].k == band) for (int i = 0; i < nw; i++) anyin |= ws[i].u >= imax(-LUCKMAX, BAND[b].lo - mm) && ws[i].u <= imin(LUCKMAX, BAND[b].hi - mm);
        }
        for (int wi = 0; wi < nw; wi++) {
            W w = ws[wi];
            int put = 0;
            #define PUT(x_) do { if (nn < MAXW) nx[nn++] = (x_); put = 1; } while (0)
            /* a draw: its likeliest value alone, or every value from lo to hi */
            #define DRAW(v_, lo_, hi_, mid_) for (int64_t v_ = set ? (lo_) : (mid_), v_##z = set ? (hi_) : (mid_); v_ <= v_##z; v_++)
            #define MORE() (stone(&L, &w, ix).bonus)
            #define ADD(d_) do { W x_ = w; x_.u = clamp(x_.u + (d_)); PUT(x_); } while (0)
            if (seqc(k, "gem")) { catch_gain(o, align, g); DRAW(d, g[0], g[2], g[1]) ADD(d); }
            else if (seqc(k, "sac")) {
                if (!jv_truth(jv_get(o, "out"))) {
                    int all = 1;
                    S what = get_s(o, "what");
                    Jv *cands = jv_get(o, "cands");
                    if (what.p && what.n) all = gains(what);
                    else if (jv_truth(cands)) { for (int i = 0; i < cands->n; i++) if (!gains(jv_s(cands->v[i]))) { all = 0; break; } }
                    else all = gains((S){NULL, 0});
                    if (set) { PUT(w); for (int64_t u = imax(w.u, 0); u <= LUCKMAX; u++) { W x = w; x.u = u; PUT(x); } }
                    else w.u = all ? LUCKMAX : imax(w.u, 0);
                }
            }
            else if (seqc(k, "gem_buddy")) { gem_gain(a, get_s(o, "what"), jv_get(o, "cands"), g); DRAW(d, g[0], g[2], g[1]) ADD(d); }
            else if (seqc(k, "gem_cross")) { gem_gain(a, get_s(o, "what"), jv_get(o, "cands"), g); int r = g[2] == 5 ? 3 : 1; DRAW(d, -r, r, 0) ADD(d); }  /* dothrow.c: rn2(7) - 3 a gem known, else rn2(3) - 1 */
            else if (seqc(k, "clover")) { clover_gain(get_s(o, "what"), chaotic, jv_get(o, "cands"), g); DRAW(d, g[0], g[2], g[1]) { W x = w; x.u = imax(0, clamp(w.u + d)); PUT(x); } }
            else if (seqc(k, "hopeful") || seqc(k, "mollified_some") || seqc(k, "throne_up")) { if (w.u < 0) w.u++; }
            else if (seqc(k, "reconcile") || seqc(k, "mollified")) { w.u = imax(w.u, 0); w.angry = 0; }
            else if (seqc(k, "own_race") || seqc(k, "reject")) { w.u = clamp(w.u - 5); w.angry = 1; }
            else if (seqc(k, "altar_blood")) {  /* pray.c dosacrifice: +2, on Moloch's altar -2; an altar never described is either */
                int un = jv_truth(jv_get(o, "moloch")) || !chaotic ? 1 : altar_un(&L, s, ev[e].f);
                if (un < 0 && set) { ADD(-2); ADD(2); }
                else ADD(un > 0 ? -2 : 2);
            }
            else if (seqc(k, "power_up")) w.u = clamp(w.u + 1);
            else if (seqc(k, "power_down") || seqc(k, "fake_amulet") || seqc(k, "pet_died")) w.u = clamp(w.u - 1);
            else if (seqc(k, "convert")) w.u = clamp(w.u - 3);
            else if (seqc(k, "murder") || seqc(k, "mirror")) w.u = clamp(w.u - 2);
            else if (seqc(k, "guilty")) w.u = clamp(w.u - 5);
            else if (seqc(k, "cannibal")) { DRAW(d, 2, 5, 3) ADD(-d); }  /* eat.c: -rn1(4, 2) */
            else if (seqc(k, "shatter")) { ADD(0); if (set) ADD(-2); }  /* heard, not seen: a mirror or not */
            else if (seqc(k, "throne_curse") && w.u + MORE() > 0) { int64_t l = w.u + MORE(); DRAW(d, 1, l > 1 ? 2 : 1, 1) ADD(-d); }  /* sit.c: -rnd(2) */
            else if (seqc(k, "curse") || seqc(k, "throne_curse")) {
                /* sit.c rndcurse and the like curse or unbless items nothing names: a luck item may be one until it is shown again */
                Carry c = stone(&L, &w, ix);
                PUT(w);
                if (set && c.have) { W x = w; x.has_over = 1; x.over_i = ix; x.over = (Carry){1, -1, c.amulet, -LUCKADD}; PUT(x); }
            }
            else if (seqc(k, "infidel")) {  /* pray.c altar_wrath: with Luck over -5, none (rn2(Luck + 6) == 0), else -1, or -2 one time in 20 */
                int64_t l = w.u + MORE();
                if (l > -5) { DRAW(d, 0, 2, 1) ADD(-d); }
            }
            else if (seqc(k, "soko")) { if (soko(&L, L.turn, s)) w.u = clamp(w.u - 1); }  /* trap.c sokoban_guilt */
            else if (seqc(k, "kill")) { ADD(0); if (set && pk && pk[ev[e].i]) ADD(-1); }  /* mon.c xkilled: a peaceful's death, one time in two */
            else if (seqc(k, "fullmoon")) w.u = clamp(w.u + 1);
            else if (seqc(k, "friday13")) w.u = clamp(w.u - 1);
            else if (seqc(k, "pray_ok")) { w.angry = 0; w.u = imax(w.u, -MORE()); }
            else if (failed) {
                /* the prayer failed (pray.c prayer_done): too soon (p_type 0) is -3 and anger, too naughty (p_type 1: Luck below 0,
                   the god angry or the record, as the altar counts it, below 0) angrygods' smiting alone. A counted timeout or the
                   god's words may rule one out; the likeliest world takes too soon when nothing else could fail it or the last prayer
                   was under 100 turns ago (groundtruth_rules: 11 of 16 such, 3 of 222 later) */
                int64_t lk = w.u + MORE(), alo = 0, ahi = 0;
                if (pr) pray_align(pray_alt, pr[PR_LO], pr[PR_HI], &alo, &ahi);
                int64_t ga = !pr ? (w.angry ? -1 : 0) : !set ? pr[PR_ANGER] : w.angry ? imax(1, pr[PR_AHI]) : 0;  /* the most it can be */
                int fk = ga < 0 ? 0 : fail_kind(o, ga, w.u, lk, pr ? pr[set ? PR_LO : PR_REC] : 0);
                int soon = fk >= 0 && !(pr && pr[PR_SOON] < 0), naughty = fk <= 0 && !(pr && pr[PR_SOON] > 0) && (lk < 0 || w.angry || alo < 0);
                if (!soon && !naughty) soon = naughty = set;
                if (!set) soon = soon && (!naughty || fk > 0 || (pr && pr[PR_SOON] > 0) || (prev_pray != NONE && pray_turn - prev_pray < 100));
                if (soon) { W x = w; x.u = clamp(w.u - 3); x.angry = 1; PUT(x); }
                if (naughty && (set || !soon)) PUT(w);
            }
            else if (seqc(k, "pet_lost")) w.angry = 1;
            if (seqc(k, "enl") && jv_truth(jv_get(o, "complete")) && !jv_truth(jv_get(o, "final"))) {  /* the end's disclosure is what the dump holds: a check, no source */
                int64_t nmore = MORE();
                int64_t mv = jv_i(jv_get(o, "more"), 0), mm = mv == 1 ? LUCKADD : mv == -1 ? -LUCKADD : 0;
                int64_t band = jv_get(o, "band") ? jv_i(jv_get(o, "band"), 0) : 0;
                int lo = 0, hi = 0;
                for (int b = 0; b < 7; b++) if (BAND[b].k == band) { lo = BAND[b].lo; hi = BAND[b].hi; }
                int64_t ulo = imax(-LUCKMAX, lo - mm), uhi = imin(LUCKMAX, hi - mm);
                if (anyin && (w.u < ulo || w.u > uhi)) continue;  /* a world the band rules out */
                w.u = imin(imax(w.u, ulo), uhi);
                Carry c = stone(&L, &w, ix);
                int good = jv_get(o, "good_stays") != NULL, bad = jv_get(o, "bad_stays") != NULL;
                Carry seen = {mm != 0, mm ? (good || bad ? good - bad : c.sign) : 0, c.amulet, (int)mm};
                if (!carry_eq(seen, (Carry){c.have, c.sign, c.amulet, (int)nmore})) { w.has_over = 1; w.over_i = ix; w.over = seen; }
            }
            if (!put) PUT(w);
            #undef PUT
            #undef DRAW
            #undef MORE
            #undef ADD
        }
        if (seqc(k, "fullmoon")) L.base++;
        else if (seqc(k, "friday13")) L.base--;
        else if (seqc(k, "pray_ok") || failed) pray_turn = NONE;
        if (set && nn > 1) {
            qsort(nx, nn, sizeof *nx, cmp_w);
            int u = 1;
            for (int i = 1; i < nn; i++) if (cmp_w(&nx[i], &nx[u - 1])) nx[u++] = nx[i];
            nn = u;
        }
        W *sw = ws; ws = nx; nx = sw; nw = nn;
    }
    #undef ANY
}

/* Luck, and its bounds over the draws nothing showed: cannibalism's -2..-5 (eat.c), a failed prayer too soon (-3) or too naughty
   (pray.c, by a timeout drawn in secret), something heard to shatter after the hero's own kick or zap (-2 if a mirror), a
   throne's curse (-1 or -2), an altar's wrath (none, -1 or -2), an own-race sacrifice on an altar never described (+2 or -2), a peaceful killed from afar (pk, from lg_piety: -1 one time in two), a gem of unsure worth
   given to a unicorn, a sacrifice whose end went unseen, a luck item cursed with others unnamed, turns not recorded. The
   bounds follow every world those draws allow at once (a prayer too soon angers the god, whose anger speeds the timeout) */
void lg_luck(Arena *a, Jv *obs, Jv *rows, const char *align, const int64_t *prec, const uint8_t *pk, const At *at, int n, LuckAt *out) {
    LuckAt *b = aalloc(a, (n + 1) * sizeof *b);
    luck(a, obs, rows, align, prec, pk, at, n, 0, out);
    luck(a, obs, rows, align, prec, pk, at, n, 1, b);
    for (int i = 0; i < n; i++) {
        if (!out[i].ok || !b[i].ok) continue;
        out[i].lo = imin(out[i].lo, b[i].lo); out[i].hi = imax(out[i].hi, b[i].hi);
        out[i].more_lo = b[i].more_lo < out[i].more_lo ? b[i].more_lo : out[i].more_lo; out[i].more_hi = b[i].more_hi > out[i].more_hi ? b[i].more_hi : out[i].more_hi;
    }
}

/* ---------------------------------------------------------------- the prayer timeout, anger and record */

static const char *const BANDS[] = {"transgressed", "sinned", "strayed", "nominally", "haltingly", "", "stridently", "fervently", "devoutly", "piously"};
static const int LO[] = {-99, -8, -3, 0, 1, 3, 4, 9, 14, 20};
static const int64_t PRAY_OK[] = {350, 1496, 2505};
/* rnd.c rnz(i): i * t / 1000 or i * 1000 / t, t in 1000..1999 times rne(4), at most the cap (5 below level 15, else level / 3) */
static int64_t rnz_lo(int64_t i, int cap) { return i * 1000 / (1999 * (int64_t) cap); }
static int64_t rnz_hi(int64_t i, int cap) { return i * 1999 * cap / 1000; }
#define SMITE 299
#define WISH 100

static int64_t cap(int64_t turn) { return 10 + (turn > 0 ? turn : 0) / 200; }
#define UNSEEN 1  /* bystanders the hero cannot see that each anger may turn silently (mon.c setmangry, monmove.c monflee): the lower bound takes one */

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

static S species(Arena *a, S plural);

/* the species a kill message names: "You kill the invisible newt!" -> newt */
static S kill_species(Arena *a, S what) {
    static const char *const SKIP[] = {"the ", "a ", "an ", "your ", "poor ", "invisible ", "saddled ", "little ", NULL};
    for (int again = 1; again;) {
        again = 0;
        for (int i = 0; SKIP[i]; i++)
            if (startsc(what, SKIP[i]) && what.n > (int) strlen(SKIP[i])) { what = sub(what, (int) strlen(SKIP[i]), what.n); again = 1; }
    }
    return species(a, what);
}

/* KILL is YOUNG or a form it grows into (makemon.c grow_up: a pet gone wild keeps growing) */
static int grown(S kill, S young) {
    static const char *const UP[][3] = {{"little dog", "dog", "large dog"}, {"kitten", "housecat", "large cat"}, {"pony", "horse", "warhorse"}};
    if (seq(kill, young)) return 1;
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 2; j++) if (seqc(young, UP[i][j])) for (int k = j + 1; k < 3; k++) if (seqc(kill, UP[i][k])) return 1;
    return 0;
}

/* mondata.c grownups: the kinds a monster grows up into (makemon.c grow_up), little and big */
static const char *const GROW[][2] = {{"chickatrice", "cockatrice"}, {"little dog", "dog"}, {"dog", "large dog"}, {"hell hound pup", "hell hound"},
    {"winter wolf cub", "winter wolf"}, {"kitten", "housecat"}, {"housecat", "large cat"}, {"pony", "horse"}, {"horse", "warhorse"},
    {"kobold", "large kobold"}, {"large kobold", "kobold lord"}, {"gnome", "gnome lord"}, {"gnome lord", "gnome king"}, {"dwarf", "dwarf lord"},
    {"dwarf lord", "dwarf king"}, {"mind flayer", "master mind flayer"}, {"orc", "orc-captain"}, {"hill orc", "orc-captain"},
    {"Mordor orc", "orc-captain"}, {"Uruk-hai", "orc-captain"}, {"sewer rat", "giant rat"}, {"cave spider", "giant spider"}, {"ogre", "ogre lord"},
    {"ogre lord", "ogre king"}, {"elf", "elf-lord"}, {"Woodland-elf", "elf-lord"}, {"Green-elf", "elf-lord"}, {"Grey-elf", "elf-lord"},
    {"elf-lord", "Elvenking"}, {"lich", "demilich"}, {"demilich", "master lich"}, {"master lich", "arch-lich"}, {"vampire", "vampire lord"},
    {"bat", "giant bat"}, {"baby gray dragon", "gray dragon"}, {"baby silver dragon", "silver dragon"}, {"baby red dragon", "red dragon"},
    {"baby white dragon", "white dragon"}, {"baby orange dragon", "orange dragon"}, {"baby black dragon", "black dragon"},
    {"baby blue dragon", "blue dragon"}, {"baby green dragon", "green dragon"}, {"baby yellow dragon", "yellow dragon"},
    {"red naga hatchling", "red naga"}, {"black naga hatchling", "black naga"}, {"golden naga hatchling", "golden naga"},
    {"guardian naga hatchling", "guardian naga"}, {"small mimic", "large mimic"}, {"large mimic", "giant mimic"}, {"baby long worm", "long worm"},
    {"baby purple worm", "purple worm"}, {"baby crocodile", "crocodile"}, {"soldier", "sergeant"}, {"sergeant", "lieutenant"},
    {"lieutenant", "captain"}, {"watchman", "watch captain"}, {"aligned priest", "high priest"}, {"student", "archeologist"},
    {"attendant", "healer"}, {"page", "knight"}, {"acolyte", "priest"}, {"apprentice", "wizard"}, {"manes", "lemure"},
    {"Keystone Kop", "Kop Sergeant"}, {"Kop Sergeant", "Kop Lieutenant"}, {"Kop Lieutenant", "Kop Kaptain"}};
/* the kinds a monster of kind NAME may have been born as, NAME's own first */
static int born_as(S name, const char *out[8]) {
    int n = 0;
    for (int i = 0; i < (int)(sizeof GROW / sizeof *GROW); i++) if (seqc(name, GROW[i][1]) && n < 8) out[n++] = GROW[i][0];
    for (int k = 0; k < n; k++)
        for (int i = 0; i < (int)(sizeof GROW / sizeof *GROW); i++) if (!strcmp(out[k], GROW[i][1]) && n < 8) out[n++] = GROW[i][0];
    return n;
}

/* what killing a monster is worth to the record (makemon.c set_malign, as set when it was made): its alignment against the
   hero's (ASGN: lawful 1, neutral 0, chaotic -1), always-hostile and always-peaceful species, and whether it was peaceful */
static int malign_of(const MonDiff *d, int asgn, int peaceful) {
    int mal = d->align, absmal = mal < 0 ? -mal : mal, co = (mal > 0) - (mal < 0) == asgn;
    if (mal == -128) return peaceful ? 0 : 20;                                    /* A_NONE: Moloch's */
    if (d->peaceful) return peaceful ? -3 * (absmal > 5 ? absmal : 5) : 3 * (absmal > 5 ? absmal : 5);
    if (d->hostile) return co ? 0 : (absmal > 5 ? absmal : 5);
    if (co) return peaceful ? -3 * (absmal > 3 ? absmal : 3) : (absmal > 3 ? absmal : 3);
    return absmal;
}

/* u.ualign.record, from the role's at the start (role.c initrecord: 0 for five roles, 10 for the rest) by attrib.c adjalign:
   a gain never takes it past ALIGNLIM (10 + turn / 200, the turn the command was given on), a loss is plain. Kills (mon.c
   xkilled: the monster's worth, the quest leader, nemesis and guardians), angering a peaceful (mon.c setmangry -1, seen as
   the "Really attack?" prompt or "gets angry!"), a pet killed (-15), a Knight's "You caitiff!" and a Samurai's dishonour
   (-1), attacking from an engraved Elbereth (-5, or -1..-5 when low). Alignment changes reset it to 0. The god's answers to
   prayer and the enlightenment bands anchor it. What the screen cannot tell leaves the record between two bounds (lo, hi)
   around the likeliest value: a coaligned species that cannot growl was peaceful or not by a draw nothing showed
   (makemon.c peace_minded), an unseen victim ("You kill it!") was worth anything, the Elbereth penalty is a draw when low.
   The cap closes the bounds again as kills raise both to it; 'known' is lo == hi. The prayer timeout, the god's
   anger and crowning as before. Lycanthropy ('lycn' with the species, 'lycn_off') is carried along: a prayer that can succeed
   (timeout <= 200 for a major trouble, no anger, record and Luck not negative: pray.c can_pray) cures it, as its "You feel
   purified." is behind the agents' ESC (groundtruth_rules: 101 of 111 such prayers cured it, none of the others), unless
   the god's anger answers it (pray.c prayer_done: only pleased fixes a trouble). */
static int64_t *piety(Arena *a, Arena *keep, Jv *obs, Jv *rows, const char *al, const char *role, const char *race, const int64_t *prec, uint8_t *pk, const At *at, int n, PietyAt *out) {
    int chaotic = al && !strcmp(al, "Cha"), asgn = al ? (!strcmp(al, "Law") ? 1 : chaotic ? -1 : 0) : 0;
    /* role.c races[]: the kinds the hero's race loves and hates (makemon.c peace_minded: race_peaceful, race_hostile) */
    enum { M2_HUMAN = 0x8, M2_ELF = 0x10, M2_DWARF = 0x20, M2_GNOME = 0x40, M2_ORC = 0x80 };  /* monflag.h */
    static const struct { const char *r; int love, hate; } RACE[] = {{"Hum", 0, M2_GNOME | M2_ORC}, {"Elf", M2_ELF, M2_ORC},
        {"Dwa", M2_DWARF | M2_GNOME, M2_ORC}, {"Gno", M2_DWARF | M2_GNOME, M2_HUMAN}, {"Orc", 0, M2_HUMAN | M2_ELF | M2_DWARF}};
    int love = 0, hate = 0;
    for (int i = 0; race && i < 5; i++) if (!strcmp(race, RACE[i].r)) love = RACE[i].love, hate = RACE[i].hate;
    Jv *rd = readings(a, obs);
    int np = 0, pq = 0;
    for (int i = 0; i < rd->n; i++) if (seqc(get_s(rd->v[i], "k"), "pray")) np++;
    At *pat = aalloc(a, (np + 1) * sizeof *pat);
    LuckAt *pl = aalloc(a, (np + 1) * sizeof *pl);
    memset(pl, 0, (np + 1) * sizeof *pl);
    np = 0;
    for (int i = 0; i < rd->n; i++) if (seqc(get_s(rd->v[i], "k"), "pray")) pat[np++] = (At){ev_s(rd->v[i]), ev_turn(rd->v[i]), ev_f(rd->v[i]) - 1};
    if (np && prec) luck(a, obs, rows, al, prec, NULL, pat, np, 0, pl);  /* Luck when each prayer began: after the frames before its own */
    int64_t *recs = aalloc(a, (PREC * np + PREC) * sizeof *recs);  /* what was known as each prayer began */
    int pass = prec ? 2 : 1;
    S lycn = {0}, lycn_pray = {0};  /* lycn_pray: what the last prayer took as cured */
    int m = 0;
    Ev *ev = aalloc(a, (rd->n + n + 1) * sizeof *ev);
    for (int i = 0; i < rd->n; i++) ev[m++] = (Ev){ev_s(rd->v[i]), ev_turn(rd->v[i]), ev_f(rd->v[i]), P_OBS, i, rd->v[i]};
    for (int i = 0; i < n; i++) ev[m++] = (Ev){at[i].s, at[i].turn, at[i].f, P_AT, i, NULL};
    qsort(ev, m, sizeof *ev, cmp_ev);
    int64_t T = 300, tt = 1, rec = role && strstr("Cav Pri Tou Val Wiz", role) && strlen(role) == 3 ? 0 : 10, lo = rec, hi = rec, gifts = 0, pray_t = NONE, pray_T = NONE, prev_pray = NONE, pet_t = NONE, turn = 1, ct = 1;
    int anger = 0, crowned = 0, demigod = 0, has_pray = 0, pray_lk = 1, devout = 0, npeace = 0, worst = 3;
    int alo = 0, ahi = 0, pray_drawn = 0, pray_alt = 0, sent = 0;  /* u.ugangr's bounds over failed prayers too soon or too naughty by a timeout drawn
                                                                       in secret; the prayer's altar (pray_align); minions the god's anger sent */
    int drawn = 0;  /* the timeout holds a draw nothing showed (rnz after a prayer or a gift, a wish's rn1) until the game says it ran out */
    int64_t hid_t = NONE;  /* the hero's last anger of a peaceful: a humanoid that saw it and was not seen turned hostile with no word */
    /* the prayer timeout's bounds and draws (PrayOp): exactly 300 at the start (u_init.c) */
    int64_t plo = 300, phi = 300, pray_cap_t = NONE;
    const PrayOp *ops = NULL;
    int pcap = 5;
    #define POP(k_, t_, a_, b_) do { PrayOp *o_ = aalloc(keep, sizeof *o_); *o_ = (PrayOp){ops, (k_), (t_), (a_), (b_)}; ops = o_; } while (0)
    POP(PO_SET, 1, 300, 0);
    /* the hero's level by turn, for rnz's cap (rnd.c rne: u.ulevel, kept while polymorphed) */
    int nxl = 0, xi = 0;
    int64_t *xl_t = aalloc(a, (rows->n + 1) * sizeof *xl_t), *xl_v = aalloc(a, (rows->n + 1) * sizeof *xl_v);
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *st = jv_get(r, "stats"), *t = jv_get(r, "turn"), *x = st && st->t == J_OBJ ? jv_get(st, "xl") : NULL;
        if (jv_isint(t) && jv_isint(x)) { xl_t[nxl] = t->i; xl_v[nxl] = x->i; nxl++; }
    }
    #define CAP() (xl_now() < 15 ? 5 : (int) (xl_now() / 3))
    #define xl_now() (nxl ? xl_v[xi] : 1)
    int quiet = 0;  /* ... and of a kind that says nothing when angered (a silent beast, not humanoid: mon.c setmangry), -1 none */
    for (int i = 0; i < NMON; i++) {  /* the most a born peaceful can cost, for a victim unseen */
        const MonDiff *d = &MON_DIFF[i];
        int ab = d->align < 0 ? -d->align : d->align;
        if (!d->hostile && d->align != -128 && (d->align > 0) - (d->align < 0) == asgn && ab > worst) worst = ab;
        if (!d->hostile && d->align != -128 && (d->align > 0) - (d->align < 0) == asgn && !d->sound && !d->humanoid && !(d->race & hate)) quiet = imax(quiet, imax(ab, 3));
    }
    enum { SEEN, ANGERED, FIGHT, FOE, LOST };
    struct { S name; int64_t turn; int owed, kind, used, guess, maybe, pend; } peace[64]; /* what is known of a species the hero met. SEEN: peaceful by the prompt;
        ANGERED: by "gets angry" or a growl (owed: the setmangry -1 still to apply, when a kill confirms the growl was an attack),
        named "it" when unseen and "?" for a bystander that only exclaimed: either answers for one kill of a species that fits;
        FIGHT: a silent one the hero struck, peaceful or not by a hidden draw (guess: taken as peaceful; pend: only missiles that missed so far,
        each angering one time in three); FOE: one that had struck first;
        LOST: a pet left behind on another level */
    #define ADJ1(x_, n_) do { int64_t d_ = (n_), nn_ = (x_) + d_; if (d_ < 0) { if (nn_ < (x_)) (x_) = nn_; } \
                              else if (nn_ > (x_)) { (x_) = nn_; if ((x_) > cap(ct)) (x_) = cap(ct); } } while (0)
    #define ADJ3(e_, l_, h_) do { ADJ1(rec, e_); ADJ1(lo, l_); ADJ1(hi, h_); } while (0)
    #define ADJ(n_) do { int64_t n1_ = (n_); ADJ3(n1_, n1_, n1_); } while (0)
    #define SET(v_) (rec = lo = hi = (v_))
    #define CLAMP(lo_, hi_) do { if (lo < (lo_)) lo = (lo_); if (hi > (hi_)) hi = (hi_); if (rec < (lo_)) rec = (lo_); if (rec > (hi_)) rec = (hi_); \
                                 if (lo > hi) lo = hi = rec; } while (0)
    #define GOOD() do { anger = alo = ahi = 0; if (rec < 0) rec = 0; if (lo < 0) lo = 0; if (hi < 0) hi = 0; } while (0)
    #define PEACE(name_, owed_, kind_) do { if ((name_).p && (name_).n) { if (npeace == 64) { int d_ = 0; while (d_ < 63 && !peace[d_].used) d_++; /* the oldest settled, else the oldest */ \
                                     memmove(peace + d_, peace + d_ + 1, (63 - d_) * sizeof *peace); npeace = 63; } \
                                     memset(&peace[npeace], 0, sizeof *peace); peace[npeace].name = name_; peace[npeace].turn = turn; \
                                     peace[npeace].owed = owed_; peace[npeace].kind = kind_; npeace++; } } while (0)
    #define LIVE(q_) (peace[q_].kind <= ANGERED && !peace[q_].used && (turn - peace[q_].turn <= 50 || (peace[q_].kind == ANGERED && turn - peace[q_].turn <= 1000)))  /* one peaceful answers for one kill */
    /* the same turn's later observations, from e: setmangry's bystanders (each "turns to flee." or exclamation of a peaceful that saw
       the attack is one more -1: 51 of 52 and 17 of 18 in the held-out replays), and whether the attack a prompt asked about followed */
    #define SAME_TURN(j_) for (int j_ = e + 1; j_ < m && ev[j_].s == ev[e].s && ev[j_].turn == turn; j_++) if (ev[j_].o)
    /* ... and on the next frame past a --More-- that the status line's turn moved under (the same command's messages; not
       the victim itself fleeing from the blow) */
    #define BYSTANDERS() for (int j = e + 1; j < m && ev[j].s == ev[e].s && (ev[j].turn == turn || (ev[j].turn == turn + 1 && ev[j].f <= ev[e].f + 1)); j++) \
                             if (ev[j].o && (ev[j].turn == turn || !seq(kill_species(a, get_s(ev[j].o, "what")), name))) BYSTANDER(ev[j].o)
    /* ... and its earlier ones, back to the turn's previous attack: a victim with no word of its own (a silent species) has
       its bystanders told before the blow that angered it (uhitm.c hmon_hitmon: wakeup first, the hit message last) */
    #define PRE_TURN(j_) for (int j_ = e - 1; j_ >= 0 && ev[j_].s == ev[e].s && ev[j_].turn == turn && !(ev[j_].o && \
                              (seqc(get_s(ev[j_].o, "k"), "blow") || seqc(get_s(ev[j_].o, "k"), "kill") || seqc(get_s(ev[j_].o, "k"), "growl") || \
                               seqc(get_s(ev[j_].o, "k"), "peace_attack") || seqc(get_s(ev[j_].o, "k"), "peace_prompt"))); j_--) if (ev[j_].o)
    /* a fleeing bystander that is no humanoid only flees (setmangry's same-class branch): no -1, still peaceful */
    #define BYSTANDER(b_) do { Jv *b1_ = (b_); if (seqc(get_s(b1_, "k"), "bystander") && jv_i(jv_get(b1_, "used"), 0) != pass && !jv_truth(jv_get(b1_, "late"))) { \
                             S w_ = get_s(b1_, "what"), bn_ = w_.n ? kill_species(a, w_) : sc("?"); \
                             const MonDiff *bd_ = w_.n ? diff_of(bn_) : NULL; \
                             jv_set(a, b1_, "used", jv_int(a, pass)); \
                             if (!bd_ || bd_->humanoid) { ADJ(-1); PEACE(bn_, 0, ANGERED); } } } while (0)
    #define ANGER() do { ADJ3(-1, -1 - UNSEEN, -1); hid_t = turn; BYSTANDERS(); } while (0)
    #define IT(q_) (seqc(peace[q_].name, "it") && peace[q_].kind <= ANGERED && !peace[q_].used && turn - peace[q_].turn <= 50)
    for (int e = 0; e < m; e++) {
        turn = ct = ev[e].turn;
        Jv *o = ev[e].o;
        if (turn > tt) { T = imax(0, T - (turn - tt)); plo = imax(0, plo - (turn - tt)); phi = imax(0, phi - (turn - tt)); tt = turn; }
        while (xi + 1 < nxl && xl_t[xi + 1] <= turn) xi++;
        if (!o) { out[ev[e].i] = (PietyAt){1, anger, devout, drawn, T, rec, lo, hi, lycn, alo, ahi, plo, phi, ops}; continue; }
        S k = get_s(o, "k");
        if (seqc(k, "kill")) {
            if (jv_truth(jv_get(o, "saved"))) continue;  /* lifesaved: mon.c xkilled returns before the record moves */
            S name = kill_species(a, get_s(o, "what"));
            const MonDiff *d = name.p && name.n ? diff_of(name) : NULL;
            int ko = !d && name.p && sent > 0 && jv_truth(jv_get(o, "minion")) ? sfind(name, sc(" of "), 0) : -1;
            const MonClass *mc = ko > 0 ? mon(sub(name, 0, ko)) : NULL;
            if (mc && (mc->sym == 'A' || mc->sym == 'E' || mc->sym == '&') && (d = diff_of(sub(name, 0, ko)))) {
                /* priest.c priestname: "<kind> of <god>" with the hero's own god, after its anger sent one ("Thou durst ...": pray.c
                   angrygods summon_minion), is a minion made hostile by minion.c summon_minion after makemon.c set_malign gave it its
                   kind's worth, peaceful as peace_minded drew it then: an angel when the record was not negative, an elemental by a draw */
                int co = d->align != -128 && (d->align > 0) - (d->align < 0) == asgn;
                int born = d->peaceful ? 1 : d->hostile || !co ? 0 : mc->sym == 'A' ? rec >= 0 : -1;
                if (born >= 0) ADJ(malign_of(d, asgn, born));
                else ADJ3(malign_of(d, asgn, 0), malign_of(d, asgn, 1), malign_of(d, asgn, 0));
                sent--;
                continue;
            }
            int pet = (int) jv_i(jv_get(o, "pet"), 0);  /* 1 "You kill poor X!" (mon.c xkilled: tame, -15), 2 a pet gone wild by its name */
            Jv *pt = jv_get(o, "pt");
            if (pt && pt->t == J_INT) ct = imax(pt->i, turn - 1);  /* the game's turn at the kill: the message came a frame later */
            if (pet == 1) { ADJ(-15); pet_t = turn; }
            if (d) {
                /* born peaceful for sure: always (M2_PEACEFUL), or of a kind the hero's race loves; born hostile: always, or hated */
                int ray = jv_truth(jv_get(o, "ray")), far = jv_truth(jv_get(o, "far")) && !ray;  /* a ray angers first, as a blow does */
                int rp = !d->hostile && (d->race & love), rh = !d->peaceful && !rp && (d->race & hate);
                int peaceful = d->peaceful || pet || rp, open = 0, fight = -1, live = -1, old = -1, lost = -1;  /* a pet's worth was set when it was tamed, as a peaceful's */
                int can = !d->hostile && !d->peaceful && !rp && !rh && d->align != -128 && (d->align > 0) - (d->align < 0) == asgn;  /* peaceful by a draw */
                for (int q = 0; q < npeace; q++) {  /* one peaceful answers for one kill: the latest that fits */
                    if (peace[q].kind == LOST && grown(name, peace[q].name)) { lost = q; continue; }
                    if (!seq(peace[q].name, name) || peace[q].used) continue;
                    if (peace[q].kind == LOST) continue;
                    if (peace[q].kind >= FIGHT) { if (fight < 0 || peace[q].kind == FIGHT || peace[fight].kind == FOE) fight = q; }
                    else if (LIVE(q) && !peace[q].maybe) { if (live < 0 || !peace[q].owed || peace[live].owed) live = q; }  /* one the blow angered before a growl with none */
                    else if (peace[q].kind == ANGERED || peace[q].maybe) old = q;
                }
                if (live >= 0) {
                    peaceful = 1;
                    peace[live].used = 1;
                    if (peace[live].owed && !far) { ADJ(-1); peace[live].owed = 0; }
                }
                /* killed outright by a zap, a spell or a blast with no anger before (zap.c bhitm wakes only a survivor, explode.c): one
                   surely born peaceful died so (xkilled -5, and Luck -1 one time in two) */
                int still = far && !pet && peaceful && !(live >= 0 && peace[live].kind == ANGERED);
                int first = 0;  /* the fight's first blow was this kill: it may have died still peaceful (xkilled -5, no setmangry -1) */
                /* a fight with one that struck first may still be with the one struck earlier in silence (an anger keeps its worth) */
                if (fight >= 0) { peace[fight].used = 1; if (!peaceful && peace[fight].kind == FIGHT) { open = 1; peaceful = peace[fight].guess; first = far ? 2 : peace[fight].turn == turn; } }
                else if (!peaceful && can) {
                    for (int q = 0; q < npeace && !peaceful; q++) {
                        int any = seqc(peace[q].name, "?") && !peace[q].used && d->humanoid && turn - peace[q].turn <= 1000;
                        if (!IT(q) && !any) continue;
                        peaceful = 1; peace[q].used = 1;
                        if (peace[q].owed) { ADJ(-1); peace[q].owed = 0; }
                    }
                    if (!peaceful && d->humanoid && hid_t != NONE && turn - hid_t <= 200) open = 1;  /* or one angered unseen */
                    /* a zap, spell or blast kills outright with no anger said: it may have died still peaceful (xkilled -5); a ray
                       angered it first (-1), and only one that says nothing then (a silent beast) can have been peaceful */
                    /* one that struck at the hero first was hostile as it died */
                    int foe = jv_truth(jv_get(o, "hostile"));
                    if (!peaceful && far && !foe) { open = 1; first = 2; }
                    else if (!peaceful && !open && ray && !foe && !d->sound && !d->humanoid) { open = 1; first = 3; }
                }
                /* one angered long ago, or perhaps killed unseen, is hostile now and keeps the worth it was made with (mon.c setmangry) */
                if (!peaceful && !open && old >= 0) { open = 1; peace[old].used = 1; }
                /* ... as does a pet left on this level gone wild: unseen, it may still be about (dog.c: it keeps its tame worth) */
                if (!peaceful && !open && lost >= 0) open = 1;
                if (d->sound == 31) { SET(-(cap(ct) / 2)); ADJ(-20); }           /* MS_LEADER: the quest leader */
                else {
                    if (d->sound == 32) ADJ(cap(ct) / 4);                         /* MS_NEMESIS */
                    else if (d->sound == 33) ADJ(-(cap(ct) / 8));                /* MS_GUARDIAN */
                    int pen = open ? (first == 2 ? 5 : first == 3 ? 1 : first ? 4 : 0) : still ? 5 : ray && peaceful && !pet && live < 0 ? 1 : 0;
                    int64_t w = malign_of(d, asgn, peaceful) - (open ? 0 : pen), wlo = open ? malign_of(d, asgn, 1) - pen : w, whi = open ? malign_of(d, asgn, 0) : w;
                    /* makemon.c grow_up keeps the worth set_malign gave the kind it was born as, smaller */
                    const char *ba[8];
                    for (int i = 0, nb = pet ? 0 : born_as(name, ba); i < nb; i++) {
                        const MonDiff *bd = diff_of(sc(ba[i]));
                        if (!bd) continue;
                        wlo = imin(wlo, malign_of(bd, asgn, open ? 1 : peaceful) - pen);
                        whi = imax(whi, malign_of(bd, asgn, open ? 0 : peaceful) - (open ? 0 : pen));
                    }
                    ADJ3(w, wlo, whi);
                }
                if (pk && (still || (open && first == 2))) pk[ev[e].i] = 1;  /* Luck's ledger: it may have died peaceful */
            } else if (!pet) {  /* a victim unseen or unnamed: any worth, a peaceful's when one angered could be it */
                int it = -1, owing = hid_t != NONE && turn - hid_t <= 200;
                for (int q = 0; q < npeace; q++) {
                    if (IT(q)) it = q;
                    if (peace[q].kind == ANGERED && !peace[q].used && turn - peace[q].turn <= 1000) owing = 1, peace[q].maybe = 1;  /* it may have been this one */
                }
                if (it >= 0) { peace[it].used = 1; if (peace[it].owed) { ADJ(-1); peace[it].owed = 0; } }
                /* one that had not struck at the hero may have been born peaceful: a blast or zap kills it still so (-5), a blow angers it
                   first (-1) and only a kind that says nothing then can be it */
                int far = jv_truth(jv_get(o, "far")) && !jv_truth(jv_get(o, "ray")), meek = !jv_truth(jv_get(o, "hostile")) && (far || quiet);
                int64_t low = imin(owing ? -3 * worst : 0, meek ? (far ? -5 - 3 * imax(worst, 3) : -1 - 3 * quiet) : 0);
                ADJ3(it >= 0 ? -9 : 0, low, 20);
                if (pk && far && meek) pk[ev[e].i] = 1;
            }
        }
        else if (seqc(k, "peace_attack") || seqc(k, "growl")) {
            S name = kill_species(a, get_s(o, "what"));
            int growl = seqc(k, "growl"), attacked = !growl || jv_truth(jv_get(o, "attacked"));
            if (seqc(name, "It")) name = sc("it");
            if (jv_truth(jv_get(o, "pet"))) continue;  /* dog.c abuse_dog: a pet the hero struck growls too, at no cost */
            PEACE(name, !attacked, attacked ? ANGERED : SEEN);
            if (attacked) ANGER(); /* setmangry: the hero's blow landed on it this turn (a growl with no blow is a bystander's or a pet's) */
        }
        else if (seqc(k, "peace_prompt")) { /* "Really attack?": the -1 comes with the attack's own "gets angry!" or growl; alone it was silent when a blow
                                               followed (attacked), else declined */
            if (jv_truth(jv_get(o, "pet"))) continue;
            S name = kill_species(a, get_s(o, "what"));
            int follows = 0;
            SAME_TURN(j) { S kk = get_s(ev[j].o, "k"); if (seqc(kk, "peace_attack") || (seqc(kk, "growl") && jv_truth(jv_get(ev[j].o, "attacked")))) follows = 1; }
            PEACE(name, 0, SEEN);
            if (!follows && jv_truth(jv_get(o, "attacked"))) ANGER();
        }
        else if (seqc(k, "blow")) { /* the first blow of a fight on a species that cannot growl: coaligned and not seen to be peaceful, it was
                                       by peace_minded's odds (3 in 4 or more when strongly aligned, 1 in 2 when neutral) unless it had struck first */
            S name = kill_species(a, get_s(o, "what"));
            const MonDiff *d = name.p && name.n ? diff_of(name) : NULL;
            int known = 0;
            for (int q = 0; q < npeace; q++) if (seq(peace[q].name, name) && LIVE(q)) known = 1;
            int tm = (int) jv_i(jv_get(o, "tmiss"), 0), foe = jv_truth(jv_get(o, "hostile"));
            if (tm == 2) {  /* the fight's first blow sure to anger after missiles that missed: a peaceful they left calm angers now, one
                               below the likeliest record at most (that took the anger at the first missile, or none) */
                for (int q = npeace - 1; q >= 0; q--)
                    if (seq(peace[q].name, name) && peace[q].kind == FIGHT && peace[q].pend && !peace[q].used) {
                        peace[q].pend = 0;
                        if (!foe) lo = imin(lo, rec - 1 - UNSEEN);
                        break;
                    }
                continue;
            }
            if (d && !known && (d->align > 0) - (d->align < 0) == asgn) {
                int guess = !foe && (d->align >= 3 || d->align <= -3), seen = 0, pre = 0;
                /* only setmangry stirs bystanders: it was peaceful (one of its own kind fleeing is the victim itself, struck) */
                #define OTHER(j_) (seqc(get_s(ev[j_].o, "k"), "bystander") && !seq(kill_species(a, get_s(ev[j_].o, "what")), name))
                SAME_TURN(j) if (OTHER(j)) seen = 1;
                PRE_TURN(j) if (OTHER(j) && jv_i(jv_get(ev[j].o, "used"), 0) != pass) pre = 1;
                #undef OTHER
                if ((seen || pre) && !foe) { PEACE(name, 0, ANGERED); ANGER(); PRE_TURN(j) BYSTANDER(ev[j].o); }
                else {
                    PEACE(name, 0, foe ? FOE : FIGHT);
                    peace[npeace - 1].guess = guess;
                    peace[npeace - 1].pend = tm == 1;  /* dothrow.c tmiss: a missile that missed angers one time in three */
                    if (!foe) ADJ3(-guess, -1 - UNSEEN, 0);
                }
            }
        }
        else if (seqc(k, "pet_left")) {
            int had = 0;
            for (int q = 0; q < npeace; q++) if (peace[q].kind == LOST && seq(peace[q].name, get_s(o, "what"))) had = 1;
            if (!had) PEACE(get_s(o, "what"), 0, LOST);
        }
        else if (seqc(k, "gets_angry") || seqc(k, "bystander")) {} /* luck.c's peace_attack carries the anger with its name; bystanders count at it */
        else if (seqc(k, "pet_killed")) {
            if (pet_t == NONE || turn - pet_t > 1) {  /* the kill message itself was hidden: -15 and the pet's worth */
                ADJ(-15);
                S name = kill_species(a, get_s(o, "what"));
                const MonDiff *d = name.p && name.n ? diff_of(name) : NULL;
                if (d) ADJ(malign_of(d, asgn, 1));
            }
            pet_t = turn;
        }
        else if ((seqc(k, "monk_meat") && role && !strncmp(role, "Mon", 3)) || seqc(k, "caitiff") || seqc(k, "dishonor") || seqc(k, "coward")) ADJ(-1);
            /* eat.c violated_vegetarian: a Monk's "You feel guilty." (read.c's confused punishment says it too, at no cost); uhitm.c a lawful's poisoned weapon */
        else if (seqc(k, "liar")) { if (asgn == 1) { if (jv_truth(jv_get(o, "prob"))) ADJ3(-1, -1, 0); else ADJ(-1); } }  /* vault.c: a lawful hero's false name */
        else if (seqc(k, "seduced")) { if (chaotic) ADJ(1); }  /* mhitu.c doseduce */
        else if (seqc(k, "stole") || seqc(k, "thief")) { if (seqc(k, "thief") || !role || strncmp(role, "Rog", 3)) ADJ(-asgn); }  /* shk.c: -sgn(alignment) */
        else if (seqc(k, "pet_lost")) { anger++; alo++; ahi++; ADJ(-15); } /* hack.c: "You feel guilty about losing your pet like this." */
        else if (seqc(k, "devotion")) devout = 1;
        else if (seqc(k, "hypocrite")) { /* mon.c setmangry: -5 above 5, else -rnd(5) */
            int64_t h = hi <= 5 ? hi - 1 : lo > 5 ? hi - 5 : imax(hi - 5, 4);
            rec -= rec > 5 ? 5 : 3; lo -= 5; hi = h;
        }
        else if (seqc(k, "lycn")) { S w = get_s(o, "what"); lycn = w.p ? w : sc(""); }
        else if (seqc(k, "lycn_off")) lycn = (S){0};
        else if (seqc(k, "pray")) {
            int lk_ok = pq < np ? !pl[pq].ok || pl[pq].uluck >= 0 : 1;
            if (pq < np) {
                int64_t *r = recs + PREC * pq;
                r[PR_REC] = rec; r[PR_LO] = lo; r[PR_HI] = hi; r[PR_ANGER] = anger; r[PR_AHI] = ahi;
                r[PR_SOON] = drawn ? 0 : T > 200 ? 1 : T <= 0 ? -1 : 0;
            }
            pq++;
            pray_alt = (int) jv_i(jv_get(o, "other"), 0);
            lycn_pray = lycn.p && T <= 200 && !anger && rec >= 0 && lk_ok ? lycn : (S){0};
            if (lycn_pray.p) lycn = (S){0};
            has_pray = 1; prev_pray = pray_t; pray_t = turn; pray_T = T; pray_lk = lk_ok; pray_drawn = drawn;
        }
        else if (seqc(k, "pray_ok")) { /* an outcome inferred (hidden) leaves the timeout: the truth is a draw (rnz(350)) the fixed value matches less often than the run-out does */
            GOOD(); if (!jv_truth(jv_get(o, "hidden"))) T = PRAY_OK[crowned + demigod];
            has_pray = 1; pray_t = turn; pray_T = NONE; drawn = 1;
            if (!pray_alt) {  /* pray.c pleased: rnz(350), and rnz(1000) more for each of the Wizard killed and the crown; on another
                                 god's altar it returns before (no change) */
                int kick = crowned + demigod;
                pcap = CAP(); pray_cap_t = turn;
                ops = NULL; POP(PO_RNZ, turn, 350, pcap);
                for (int q = 0; q < kick; q++) POP(PO_ADDRNZ, turn, 1000, pcap);
                plo = rnz_lo(350, pcap) + kick * rnz_lo(1000, pcap); phi = rnz_hi(350, pcap) + kick * rnz_hi(1000, pcap);
            }
        }
        else if (seqc(k, "crowned")) {
            crowned = 1;
            if (has_pray && turn - pray_t <= 5) T = PRAY_OK[crowned + demigod];
            if (has_pray && turn - pray_t <= 5 && pray_cap_t == pray_t) {  /* crowned by that prayer: its kick (pray.c pleased, after gcrownu) */
                POP(PO_ADDRNZ, pray_t, 1000, pcap); plo += rnz_lo(1000, pcap); phi += rnz_hi(1000, pcap);
            }
        }
        else if (seqc(k, "wiz_dead")) demigod = 1;
        else if (seqc(k, "angry") || (seqc(k, "pray_end") && !outcome_follows(ev, e, m))) {
            /* a failed prayer: too soon (pray.c p_type 0, gods_upset: ugangr++) for sure when the god's words rule too naughty out
               (fail_kind) or a counted timeout is over 200, too naughty when they rule too soon out; else too soon when nothing else
               could fail it or the last prayer was under 100 turns ago (as lg_luck), with anger_bounds holding both; angrygods takes
               the priest's protection either way */
            if (has_pray && pray_T != NONE && turn - pray_t <= 8) {
                const LuckAt *p = pq > 0 && pq <= np && pl[pq - 1].ok ? &pl[pq - 1] : NULL;
                int fk = p ? fail_kind(o, anger, p->uluck, p->uluck + p->more, rec) : 0;
                int ran = !pray_drawn && pray_T <= 0;  /* the counted timeout had run out: never too soon */
                int64_t plo, phi;
                pray_align(pray_alt, lo, hi, &plo, &phi);
                int sure = (fk != 0 || ran || (!pray_drawn && pray_T > 200)) && !(ran && fk > 0);
                int soon = !ran && (fk ? fk > 0 : sure || (!anger && plo >= 0 && pray_lk) || (prev_pray != NONE && pray_t - prev_pray < 100));
                anger += soon;
                if (sure) { alo += soon; ahi += soon; } else ahi++;
            }
            if (seqc(k, "angry")) T = SMITE; /* inferred (pray_end): the timeout stays, as for a hidden pray_ok */
            {  /* pray.c angrygods ends at rnz(300) (a prayer too soon's rnz(250) before it too); a prayer whose end nothing showed may
                  also have changed nothing (an undead's, one in Gehennom the god let be) */
                int c = CAP();
                if (seqc(k, "angry")) { ops = NULL; POP(PO_RNZ, turn, 300, c); plo = rnz_lo(300, c); phi = rnz_hi(300, c); }
                else { POP(PO_MAYBE_RNZ, turn, 300, c); plo = imin(plo, rnz_lo(300, c)); phi = imax(phi, rnz_hi(300, c)); }
            }
            if (seqc(k, "angry") && jv_i(jv_get(o, "sev"), 0) == 7) sent++;
            if (seqc(k, "angry") && has_pray && turn - pray_t <= 8 && lycn_pray.p) lycn = lycn_pray;  /* pray.c: only pleased fixes troubles */
            has_pray = 0; devout = 0; drawn = 1;
        }
        else if (seqc(k, "reject") || seqc(k, "own_race")) { if (!anger) anger = 1; alo = imax(alo, 1); ahi = imax(ahi, 1); devout = 0; }
        else if (seqc(k, "wish")) { T += WISH; drawn = 1; POP(PO_ADDRANGE, turn, 50, 149); plo += 50; phi += 149; }  /* zap.c makewish: rn1(100, 50) */
        else if (seqc(k, "convert")) { T += 300; SET(0); POP(PO_ADD, turn, 300, 0); plo += 300; phi += 300; }
        else if (seqc(k, "sac")) {
            Jv *outs = jv_get(o, "out");
            int any = jv_truth(outs);
            int goodo = out_has(outs, "hopeful") || out_has(outs, "reconcile") || out_has(outs, "clover") || out_has(outs, "gift");
            if (goodo || !any) GOOD();
            int ok;
            if (out_has(outs, "hopeful")) {  /* pray.c dosacrifice: less value * (500 or 300) / MAXVALUE, still above 0 */
                int v = worth(get_s(o, "what"), chaotic, &ok), unit = chaotic ? 500 : 300;
                T = imax(1, T - (ok && v ? v * unit / MAXVALUE : 0));
                int64_t rl = ok && v ? v * unit / MAXVALUE : unit / MAXVALUE, rh = ok && v ? rl : unit;
                POP(PO_SUB, turn, rl, rh); plo = imax(1, plo - rh); phi = imax(1, phi - rl);
            } else if (out_has(outs, "reconcile")) { T = 0, drawn = 0; ops = NULL; POP(PO_SET, turn, 0, 0); plo = phi = 0; }  /* pray.c dosacrifice: the timeout ran out, or had (the clover) */
            else if (out_has(outs, "gift")) {  /* rnz(300 + 50 * the artifacts that exist): at least the gifts so far, at most all 33 */
                int c = CAP();
                T = 300 + 50 * gifts; ops = NULL; POP(PO_RNZ, turn, 300 + 50 * gifts, c); plo = rnz_lo(300 + 50 * gifts, c); phi = rnz_hi(300 + 50 * 33, c);
                gifts++; drawn = 1;
            }
            else if (out_has(outs, "clover")) { T = 0, drawn = 0; ops = NULL; POP(PO_SET, turn, 0, 0); plo = phi = 0; }
            else if (!any) { T = 0; ops = NULL; POP(PO_SET, turn, 0, 0); plo = phi = 0; }
            else if (out_has(outs, "mollified")) anger = alo = ahi = 0;
            else if (out_has(outs, "mollified_some")) { anger = anger > 1 ? anger - 1 : 1; alo = alo > 1 ? alo - 1 : 1; ahi = ahi > 1 ? ahi - 1 : 1; }
            else if (out_has(outs, "inadequacy")) { if (!anger) anger = 1; alo = imax(alo, 1); ahi = imax(ahi, 1); }
            else if (out_has(outs, "absolved")) {
                int v = worth(get_s(o, "what"), chaotic, &ok);
                if (!ok || !v) v = 1;
                if (rec < 0) rec = imin(0, rec + v); /* pray.c: a negative record moves toward 0 by the sacrifice's value */
                if (lo < 0) lo = imin(0, lo + v);
                if (hi < 0) hi = imin(0, hi + v);
            }
        }
        if (seqc(k, "helm_on") || seqc(k, "helm_off") || seqc(k, "align_change") || (seqc(k, "new_dir") && jv_truth(jv_get(o, "sudden")))) SET(0);
        else if (seqc(k, "ascend")) ADJ(10);                           /* pray.c dosacrifice: the Amulet on the hero's own high altar */
        else if (seqc(k, "amulet_offer") && jv_truth(jv_get(o, "same"))) {  /* ... when the recording ends before the choir */
            int told = 0;
            SAME_TURN(j) { S kk = get_s(ev[j].o, "k"); if (seqc(kk, "ascend") || seqc(kk, "defect")) told = 1; }
            if (!told) ADJ(10);
        }
        else if (seqc(k, "defect")) ADJ(-99);                          /* on another god's */
        else if (seqc(k, "moloch")) CLAMP(-INT32_MAX, -99);            /* on Moloch's */
        else if (seqc(k, "god_well") || seqc(k, "god_pleased") || seqc(k, "god_sat")) {
            if (seqc(k, "god_well")) CLAMP(14, INT32_MAX);             /* "well-pleased": DEVOUT or more */
            else if (seqc(k, "god_pleased")) CLAMP(4, 13);             /* "pleased": STRIDENT .. FERVENT */
            else CLAMP(0, 3);                                          /* "satisfied": 0 .. 3 */
            if (jv_truth(jv_get(o, "other"))) ADJ(-1);                /* pray.c pleased: another's god, on its altar */
        }
        else if (seqc(k, "enl")) {
            if (jv_truth(jv_get(o, "final"))) continue;
            if (jv_truth(jv_get(o, "crowned"))) crowned = 1;
            Jv *pr = jv_get(o, "pray");
            if (jv_truth(jv_get(o, "anger"))) { if (!anger) anger = 1; alo = imax(alo, 1); ahi = imax(ahi, 1); }
            else if (pr && pr->t != J_NULL) anger = alo = ahi = 0;
            if (pr && pr->t == J_INT && pr->i == 1 && T > 200) T = 0;
            Jv *alv = jv_get(o, "al");
            if (alv && alv->t == J_STR) {
                int bi = -1;
                for (int b = 0; b < 10; b++) if (seqc(alv->s, BANDS[b])) bi = b;
                if (bi >= 0) {
                    int64_t bl = bi == 0 ? -999 : LO[bi], bh = bi == 9 ? 999999 : LO[bi + 1] - 1;
                    CLAMP(bl, bh);
                }
            }
        }
    }
    #undef ADJ
    #undef ADJ1
    #undef ADJ3
    #undef SET
    #undef LIVE
    #undef ANGER
    #undef IT
    #undef PEACE
    #undef SAME_TURN
    #undef PRE_TURN
    #undef BYSTANDER
    #undef BYSTANDERS
    #undef CLAMP
    #undef GOOD
    #undef POP
    #undef CAP
    #undef xl_now
    return recs;
}

/* The record when each prayer began, which no Luck moves, first: Luck's ledger tells a prayer too soon from one too naughty
   by it, and Luck at a prayer the anger of a failed one. Returns those records. */
int64_t *lg_piety(Arena *a, Arena *keep, Jv *obs, Jv *rows, const char *al, const char *role, const char *race, const At *at, int n, PietyAt *out, uint8_t **pk) {
    memset(out, 0, n * sizeof *out);
    *pk = NULL;
    if (!obs || obs->t != J_ARR) return NULL;
    *pk = aalloc(a, obs->n + 1);
    memset(*pk, 0, obs->n + 1);
    return piety(a, keep, obs, rows, al, role, race, piety(a, a, obs, rows, al, role, race, NULL, NULL, NULL, 0, NULL), *pk, at, n, out);
}

/* ---------------------------------------------------------------- nutrition */

/* u.uhunger, counted as eat.c gethungry() spends it turn by turn (one unit a turn unless slow digestion; on odd turns one
   more for regeneration not from an artifact and one for a load above Stressed; on even turns one for the Hunger property,
   one for conflict not from an artifact, and every 20 turns one each for a left ring, an amulet, a right ring and the
   Amulet; rings only when charged or uncharged by nature) and as meals give it back (the food's nutrition from
   objects.c, a corpse's from monst.c, a tin's from how it was prepared), bite by bite with eat.c's own arithmetic (Meal
   below): a finished meal gives its eating time x the whole nutrition a bite, never the remainder; a stopped one the
   bites it had, one a hero move from the prompt that began it (a move a turn; Fast 4/3, Very fast 5/3, a load less: the
   count is then an estimate, within what the eating time allows); a resumed one goes on from there, and its end makes
   the meal's total exact whatever the estimate was. The hunger status the status line shows is the anchor: whenever the
   count leaves the status's range (eat.c newuhs: Satiated above 1000, Not hungry 151..1000, Hungry 51..150, Weak 1..50,
   Fainting at 0 and below) it is pulled back to the edge it crossed, so the count is exact at every change of status and
   drifts at most a range between. A prayer that fixes hunger says "Your stomach feels content." and sets it to 900
   (pray.c fix_worst_trouble, init_uhunger). Every melee attack spends a turn's worth again (hack.c overexertion, from
   attack()): the "You hit / miss / kill" messages count them. A spell cast spends twice its power (spell.c: a Wizard with
   Int 17 or more none, 16 a quarter, 15 a half; never below 3 left), read from the power drop on the status line (a failed
   cast drops half the power but spends the whole hunger). "You vomit!" spends 20 (timeout.c vomiting_dialogue). A prayer in
   the shimmering light spends nothing for its three turns (pray.c dopray: u.uinvulnerable). A hero knocked out by rotten
   food or fainted spends the turn's first unit one turn in ten (gethungry: Unaware, a hidden draw): the likeliest count. */
static const struct { const char *txt; int nutrit; } TINS[] = {
    {"rotten", 0}, {"homemade", 50}, {"soup made from", 20}, {"french fried", 40}, {"pickled", 40}, {"boiled", 50},
    {"smoked", 50}, {"dried", 55}, {"deep fried", 60}, {"szechuan", 70}, {"broiled", 80}, {"stir fried", 80},
    {"sauteed", 95}, {"candied", 100}, {"pureed", 500}};

/* the kind of tin a meal's text begins with, -1 none */
static int tin_kind(S what) {
    for (int i = (int)(sizeof TINS / sizeof *TINS) - 1; i >= 0; i--) {
        int n = (int) strlen(TINS[i].txt);
        if (startsc(what, TINS[i].txt) && what.n > n && what.p[n] == ' ') return i;
    }
    return -1;
}
/* a meal's full nutrition and the turns it takes, from what the messages called it; 0 when unknown. RACE: eat.c
   obj_nutrition gives elves a quarter more of a lembas wafer, orcs a quarter less, dwarves a sixth more of a cram ration */
static int meal_value(Arena *a, S what, const char *race, int *reqtime) {
    *reqtime = 1;
    if (!what.p || !what.n) return 0;
    if (has_sub(what, "spinach")) return 600;
    int t = tin_kind(what);
    if (t >= 0) return TINS[t].nutrit; /* a tin's contents: "<how> <monster>" (eat.c consume_tin; a rotten one gives nothing, it makes the hero vomit) */
    S name;
    if (corpse(what, &name)) {
        const MonDiff *d = diff_of(name);
        if (!d) return 0;
        *reqtime = 3 + (d->wt >> 6);
        return d->nutrit;
    }
    Name d;
    dn_parse(a, what, &d);
    const Obj *o = d.base.p && d.base.n ? dn_obj_lookup(a, d.base) : NULL;
    if (!o || o->cls != '%') return 0;
    *reqtime = o->delay > 0 ? o->delay : 1;
    int nut = o->nutrition;
    if (race && !strcmp(o->name, "lembas wafer")) nut += !strncmp(race, "Elf", 3) ? nut / 4 : !strncmp(race, "Orc", 3) ? -nut / 4 : 0;
    else if (race && !strcmp(o->name, "cram ration") && !strncmp(race, "Dwa", 3)) nut += nut / 6;
    return nut;
}

/* mondata.h vegan() / vegetarian(): blobs, jellies, fungi, vortices, lights, elementals but the stalker, golems but the
   flesh and leather ones, ghosts and shades are vegan; puddings but the black one are vegetarian besides */
static int mon_vegan(const MonClass *c) {
    switch (c->sym) {
    case 'b': case 'j': case 'F': case 'v': case 'y': case ' ': return 1;
    case 'E': return strcmp(c->name, "stalker") != 0;
    case '\'': return strcmp(c->name, "flesh golem") != 0 && strcmp(c->name, "leather golem") != 0;
    }
    return 0;
}
static int mon_vegetarian(const MonClass *c) { return mon_vegan(c) || (c->sym == 'P' && strcmp(c->name, "black pudding") != 0); }
static int mon_breaks(const MonClass *c) { return !c ? 2 : mon_vegan(c) ? 0 : mon_vegetarian(c) ? 1 : 2; }

/* eat.c eating_conducts, doeat: what a meal breaks (0 nothing, 1 the vegan conduct, 2 the vegetarian one too): a corpse, a
   glob or a tin's meat by its monster; of the other food, the flesh (an egg is vegetarian), and pancakes, fortune cookies,
   cream pies, candy bars and royal jelly are not vegan */
int meal_breaks(Arena *a, S what) {
    S name;
    if (!what.p || !what.n || has_sub(what, "spinach")) return 0;
    if (has_sub(what, " meat")) {
        S w = what;
        for (int i = 0; i < (int)(sizeof TINS / sizeof *TINS); i++)
            if (startsc(w, TINS[i].txt)) { w = sub(w, (int) strlen(TINS[i].txt) + 1, w.n); break; }
        int k = sfind(w, sc(" meat"), 0);
        return mon_breaks(k > 0 ? mon(sub(w, 0, k)) : NULL);
    }
    if (corpse(what, &name)) return mon_breaks(mon(name));
    int k = sfind(what, sc("glob of "), 0);  /* "a small glob of gray ooze": the pudding */
    if (k >= 0) return mon_breaks(mon(sub(what, k + 8, what.n)));
    Name d;
    dn_parse(a, what, &d);
    const Obj *o = d.base.p && d.base.n ? dn_obj_lookup(a, d.base) : NULL;
    if (!o || o->cls != '%') return 0;
    if (!strcmp(o->name, "egg")) return 1;
    if (!strcmp(o->name, "meatball") || !strcmp(o->name, "meat ring") || !strcmp(o->name, "meat stick")
        || !strcmp(o->name, "huge chunk of meat") || !strcmp(o->name, "tripe ration")) return 2;
    if (!strcmp(o->name, "pancake") || !strcmp(o->name, "fortune cookie") || !strcmp(o->name, "cream pie")
        || !strcmp(o->name, "candy bar") || !strcmp(o->name, "lump of royal jelly")) return 1;
    return 0;
}

/* an item's nutrition and the meal eat.c context.victual counts on it: FULL nutrition and REQ0 moves to eat it whole, what
   is LEFT of it (oeaten), the meal's reqtime, nmod and usedtime */
typedef struct { int full, req0, left, req, nmod, used; } Meal;

/* eat.c doeat: a meal begins on what is left, of rotten food after half of it is gone (eatcorpse: three quarters); its time
   by hacklib.c rounddiv */
static void meal_begin(Meal *m, int shift) {
    if (shift && !(m->left >>= shift)) m->left = 1;
    long x = (long) m->req0 * m->left;
    m->req = m->full > 0 ? (int)(x / m->full + (2 * (x % m->full) >= m->full)) : 0;
    m->nmod = !m->req || !m->left ? 0 : m->left >= m->req ? -(m->left / m->req) : m->req % m->left;
    m->used = 0;
}
/* eat.c bite(), consume_oeaten: the nutrition of one bite */
static int meal_bite(Meal *m) {
    int v = m->nmod < 0 ? -m->nmod : m->nmod > 0 && m->used % m->nmod ? 1 : 0;
    if (!v) return 0;
    if (m->left > v) m->left -= v; else m->left = 1, m->req = m->used;
    return v;
}
/* up to K bites: eat.c start_eating's when the sitting begins (FIRST), then eatfood's, one a move; what they gave */
static int meal_bites(Meal *m, int first, int k) {
    int g = 0;
    for (; k > 0; k--, first = 0) {
        if (!first) { if (m->used >= m->req) break; m->used++; }
        g += meal_bite(m);
        if (first) m->used++;
    }
    return g;
}

/* a partly eaten item: its letter ('@' the floor, 0 unknown) and what it is, the meal on it and what that meal has given;
   vic: the meal "You resume your meal." goes on with (context.victual.piece) */
typedef struct { S base; int let, credited, vic, corpse, id, agd, unk, idg, bts, hv, kc; Meal m; uint8_t rot, rks; } Piece;  /* agd: what the bites all
   outcomes agree on add to the credit taken; unk: what was left when found is not known; idg: which item it is was a guess; bts: its
   bites are open; hv: an unnamed meal that knocked the hero out may have halved it, kc: may have been on it; rot: rotten (2 not
   known); rks: the stacks it may have split from, a bit for each (BUC word, rknown) (buc_rk) */
/* the sitting under way or last ended, by the frame of the prompt that began it: the piece before it began, as it began
   and now; on: bites still to come; named: the piece is known; ended: its end message was seen */
typedef struct { int64_t pf, t0, tb, clup, mup, prov, asl[16], ash[16], atop[16]; int on, named, ended, had, bites, gain, rot, res, partial, guess, let, whole, pe, moved, nalt, nasp, i0, prov_id, sure; Piece pre, p0, p; Meal alt[16]; uint8_t awk[16]; Jv *cands; } Sitting;  /* prov: what an unnamed rotten bite was taken to give, its draw PROV_ID;
   cands: the items the prompt of an unnamed bite offered; sure: its first bite's words are said only of food not yet bitten */
enum { NPART = 24, NSALT = 16 };
/* what a hidden draw left open (a Fast hero's bites, an unaware hero's turns, the other items a meal fits as well): the
   counts its outcomes give, as offsets from the one taken. The outcomes of the draws open at once are followed together
   as classes (H): the sum of the draws that only add (SLO..SHI, a span once merged), and each stopped meal's draw apart
   (C, its outcome; E, the draw), since the meal's end makes the count whole again; DLO..DHI what the draws added since the
   last row, N the outcomes a class holds. A row's status range drops classes and cuts spans; the count follows the
   outcome taken while it holds, else the class most outcomes are in (the clamps and that choice since: CL). A stopped
   meal's draw keeps its piece ID as it began (P0), the bites KK, the outcome taken TK and the piece its meal goes on as
   (CID; IN while that piece is eaten) */
enum { NALT = 24, NCH = 6, NHYP = 512 };
typedef struct { int i0, in, nd, tk, pk, id, cid, kk[NALT]; int64_t d[NALT], w[NALT], eo[NALT], ew[NALT]; uint8_t wk[NALT]; Piece p0; } UEv;  /* w: an outcome's width, a span
                                                                                                   from d; eo, ew: what it leaves when the meal ends; pk: the outcome its piece holds */
typedef struct { int64_t slo, shi, dlo, dhi; int n; uint8_t c[NCH], weak; } Hyp;  /* weak: from an outcome kept for the bounds only */
typedef struct { int on, ne, nh; UEv e[NCH]; Hyp h[NHYP]; Hyp *t; int64_t cl; } Unsure;
typedef struct { Arena *a; const char *race; int64_t h, gw_t, now; uint64_t gw; int mv, mlo, mhi, npart, nid, held, lag, ngone, moved, kov, nkw, frz; S kwb[8]; Piece part[NPART], gone[NPART]; Sitting sit; Jv *inv; Unsure un; S npb[52]; uint8_t npk[52]; uint64_t rw; int64_t rw_t; } Hunger;  /* mv: the hero's movement a turn on average, mlo..mhi its least and most; npb, npk: a partly eaten
   item no piece is known for, by letter: its name and the stacks it may have split from; rw: the single whole items the world may
   have spun on, until a listing (since RW_T) shows them; moved: the stop being counted found its floor item gone; kov: the meal
   "You resume your meal." goes on with is an unnamed one a knock-out stopped, KWB the whole items it may have been; frz: the
   turns of the stop being counted the hero was helpless for (-1 none) */

static int hyp_cmp(const void *x, const void *y) {
    const Hyp *a = x, *b = y;
    int c = memcmp(a->c, b->c, NCH);
    return c ? c : a->weak != b->weak ? a->weak - b->weak : (a->slo > b->slo) - (a->slo < b->slo);
}
static void un_open(Hunger *H) {
    Unsure *u = &H->un;
    if (u->on) return;
    u->on = 1; u->ne = 0; u->nh = 1; u->cl = 0;
    memset(&u->h[0], 0, sizeof u->h[0]); u->h[0].n = 1;
    for (int q = 0; q < H->npart; q++) H->part[q].agd = 0; /* the count is the base again: what agreements gave it is in both */
    H->sit.p.agd = H->sit.p0.agd = H->sit.pre.agd = 0;
}
/* a meal's draw out of the classes: its end (the count whole again: what it added goes) or, FOLD, kept in the sums */
static void un_drop(Unsure *u, int e, int fold) {
    for (int a = 0; a < u->nh; a++) {
        Hyp *x = &u->h[a];
        int c = x->c[e];
        int64_t d = u->e[e].d[c], eo = u->e[e].eo[c], ew = u->e[e].ew[c];
        if (fold) x->slo += d, x->shi += d;
        else x->slo += eo, x->shi += eo + ew, x->dlo += eo - d, x->dhi += eo + ew - d; /* another item's meal ends at its own total */
        memmove(x->c + e, x->c + e + 1, NCH - 1 - e); x->c[NCH - 1] = 0;
    }
    memmove(u->e + e, u->e + e + 1, (u->ne - 1 - e) * sizeof *u->e); u->ne--;
}
/* the N classes in T as the Unsure's: those with the same meals' outcomes whose spans meet are one, and while there are
   more than room for, the nearest; more meals than room for: the oldest is kept in the sums */
static void un_fit(Unsure *u, int n) {
    Hyp *t = u->t;
    for (;;) {
        qsort(t, n, sizeof *t, hyp_cmp);
        for (int64_t gap = 0;; gap = gap ? 2 * gap : 1) {
            int m = 0;
            for (int a = 0; a < n; a++) {
                Hyp *p = m ? &t[m - 1] : NULL;
                if (p && !memcmp(p->c, t[a].c, NCH) && (p->weak == t[a].weak || gap > (1 << 20)) && t[a].slo - p->shi <= gap) {
                    if (t[a].shi > p->shi) p->shi = t[a].shi;
                    p->weak &= t[a].weak;
                    if (t[a].dlo < p->dlo) p->dlo = t[a].dlo;
                    if (t[a].dhi > p->dhi) p->dhi = t[a].dhi;
                    p->n += t[a].n;
                } else t[m++] = t[a];
            }
            n = m;
            if (n <= NHYP || gap > (1 << 24)) break;
        }
        if (n <= NHYP || !u->ne) break;
        for (int a = 0; a < n; a++) {
            int64_t d = u->e[0].d[t[a].c[0]];
            t[a].slo += d; t[a].shi += d;
            memmove(t[a].c, t[a].c + 1, NCH - 1); t[a].c[NCH - 1] = 0;
        }
        memmove(u->e, u->e + 1, (u->ne - 1) * sizeof *u->e); u->ne--;
    }
    if (n > NHYP) n = NHYP;
    memcpy(u->h, t, n * sizeof *t); u->nh = n;
}
/* a draw that only adds: its outcomes as spans of offsets LO[k]..HI[k], WK those kept for the bounds only (the count and the
   pieces follow the others) */
static void un_sum(Hunger *H, int nd, const int64_t *lo, const int64_t *hi, const uint8_t *wk) {
    if (nd < 1 || (nd == 1 && !lo[0] && !hi[0])) return;
    Unsure *u = &H->un;
    un_open(H);
    int n = 0;
    for (int a = 0; a < u->nh; a++)
        for (int k = 0; k < nd; k++) {
            Hyp x = u->h[a];
            x.slo += lo[k]; x.shi += hi[k]; x.dlo += lo[k]; x.dhi += hi[k]; x.weak |= wk && wk[k];
            u->t[n++] = x;
        }
    un_fit(u, n);
}
static int letbit(int l) { return l >= 'a' && l <= 'z' ? l - 'a' : l >= 'A' && l <= 'Z' ? 26 + l - 'A' : -1; }
static int64_t meal_total(Meal m) { return m.nmod < 0 ? (int64_t) m.req * -m.nmod : meal_bites(&m, 1, 1 << 20); }
/* a stopped meal's draw, V: its outcomes' offsets */
static void un_meal(Hunger *H, UEv *v) {
    if (v->nd < 2) return;
    Unsure *u = &H->un;
    un_open(H);
    if (u->ne == NCH) un_drop(u, 0, 1);
    v->i0 = -1; v->in = 0; v->tk = -1;
    for (int k = 0; k < v->nd && v->tk < 0; k++) if (!v->d[k]) v->tk = k;
    v->pk = v->tk;
    int e = u->ne++, n = 0;
    u->e[e] = *v;
    for (int a = 0; a < u->nh; a++)
        for (int k = 0; k < v->nd; k++) {
            Hyp x = u->h[a];
            x.c[e] = (uint8_t) k; x.dlo += v->d[k]; x.dhi += v->d[k] + v->w[k]; x.shi += v->w[k]; x.weak |= v->wk[k]; /* a span's width stays with the sums */
            u->t[n++] = x;
        }
    un_fit(u, n);
}
/* D unaware turns that spent S0: each spent one in ten (eat.c gethungry: Unaware and rn2(10)), of W turns any of which may
   have been unaware */
static void un_turns(Hunger *H, int64_t d, int64_t s0, int64_t w) {
    int64_t lo = s0 - d, hi = (w > d ? w : d) - d + s0;
    un_sum(H, 1, &lo, &hi, NULL);
}

static S meal_base(Arena *a, S what) {
    Name d;
    dn_parse(a, what, &d);
    return d.base.p && d.base.n ? dn_singular(a, d.base) : what;
}
/* the BUC word a text shows (0 none, 1 uncursed, 2 blessed, 3 cursed) and the hero's knowledge of its proofing, as a bit */
static int buc_rk(Jv *it) {
    S t = jv_s(jv_get(it, "t"));
    int c = has_sub(t, "uncursed ") ? 1 : has_sub(t, "blessed ") ? 2 : has_sub(t, "cursed ") ? 3 : 0;
    return 1 << (2 * c + jv_truth(jv_get(it, "rk")));
}
/* mkobj.c splitobj copies bknown and rknown together: the stacks of BASE a piece may have split from, the one at LET when it
   holds one (else LET is the piece's own); a kit letter not yet shown (u_init.c ini_inv: rknown) may be any, the letter a name
   picked notwithstanding */
static int src_rks(Hunger *H, S base, int let) {
    int m = 0, any = 0;
    for (int i = 0; H->inv && H->inv->t == J_ARR && i < H->inv->n; i++) {
        Jv *it = H->inv->v[i];
        S t = jv_s(jv_get(it, "t")), l = jv_s(jv_get(it, "l"));
        if (!t.p) { if (seqc(jv_s(jv_get(it, "k")), "template")) m |= 0xAA; continue; }
        if (!l.p || !l.n || (let && l.p[0] != let)) continue;
        if (has_sub(t, "partly eaten") || !seq(meal_base(H->a, t), base)) continue;
        m |= buc_rk(it); any = 1;
    }
    return any || !let ? m : src_rks(H, base, 0);
}
/* eat.c: nonrotting_corpse, a fortune cookie never, nonrotting_food only cursed */
static int can_rot(S c) {
    S base;
    if (corpse(c, &base)) return !(seqc(base, "lichen") || seqc(base, "lizard") || seqc(base, "Death") || seqc(base, "Pestilence") || seqc(base, "Famine"));
    return !(has_sub(c, "fortune cookie") || ((has_sub(c, "lembas") || has_sub(c, "cram")) && !has_sub(c, " cursed") && !startsc(c, "cursed")
                                              && (has_sub(c, "uncursed") || has_sub(c, "blessed"))));
}
/* the marks at letter bit B: rotten (ROT 2 not known) and whether the hero knows its proofing, from the stacks it may have split
   from (RKS, 0 not known) as its BUC word picks them */
static void put_marks(HungerAt *o, Jv *inv, int b, int rot, int rks) {
    uint64_t bit = 1ull << b;
    int c = 0;
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        S l = jv_s(jv_get(inv->v[i], "l")), t = jv_s(jv_get(inv->v[i], "t"));
        if (!l.p || !l.n || letbit(l.p[0]) != b) continue;
        c = __builtin_ctz(buc_rk(inv->v[i])) / 2;
        if (t.p && !can_rot(t)) rot = 0;
    }
    if (rot == 1) o->rot |= bit; else if (rot == 2) o->rmask |= bit;
    if (!rks) return;
    int m = rks >> (2 * c) & 3; /* none: its BUC word is none of theirs (learned since, or the piece is another's) */
    if (m == 3) o->kmask |= bit; else if (m == 2) o->k1 |= bit; else if (m == 1) o->k0 |= bit;
}
/* the stacks a piece may have split from: its own, else what its letter's item was first taken to have split from */
static int piece_rks(const Hunger *H, const Piece *p) {
    int b = letbit(p->let);
    return p->rks ? p->rks : b >= 0 && H->npb[b].p && seq(H->npb[b], p->base) ? H->npk[b] : 0;
}
/* the pieces against the pack a row shows: one whose letter no longer holds a partly eaten item of its kind goes to such an
   item no piece has; else, while its letter holds a whole one of its kind (the pack had it elsewhere) or it is the meal
   "You resume your meal." would go on with, it waits for one with no letter; else it is gone with its item */
static void part_sync(Hunger *H, Jv *inv) {
    int lets[52], n = 0, claim[52] = {0}, at[NPART], wl[52], nw = 0, ix[52];
    S bases[52], wb[52];
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n && n < 52; i++) {
        S t = jv_s(jv_get(inv->v[i], "t")), l = jv_s(jv_get(inv->v[i], "l"));
        if (!t.p || !l.p || !l.n) continue;
        if (!has_sub(t, "partly eaten")) { if (nw < 52) wl[nw] = (unsigned char) l.p[0], wb[nw++] = meal_base(H->a, t); continue; }
        ix[n] = i; lets[n] = (unsigned char) l.p[0]; bases[n++] = meal_base(H->a, t);
    }
    for (int q = 0; q < H->npart; q++) {
        at[q] = -1;
        for (int j = 0; j < n && at[q] < 0; j++)
            if (!claim[j] && H->part[q].let == lets[j] && seq(H->part[q].base, bases[j])) claim[j] = 1, at[q] = j;
    }
    Piece back[52];
    int nb = 0;
    for (int g = H->ngone - 1; g >= 0; g--) { /* a letter another item took: that object is not coming back to it */
        int other = 0;
        for (int i = 0; i < nw && !other; i++) other = wl[i] == H->gone[g].let;
        for (int j = 0; j < n && !other; j++) other = lets[j] == H->gone[g].let && !seq(bases[j], H->gone[g].base);
        if (other) memmove(H->gone + g, H->gone + g + 1, (H->ngone - 1 - g) * sizeof *H->gone), H->ngone--;
    }
    for (int j = 0; j < n; j++) /* an item back at the letter whose piece went with it: invent.c assigninvlet keeps an object's letter */
        for (int g = H->ngone - 1; !claim[j] && g >= 0; g--)
            if (H->gone[g].let == lets[j] && seq(H->gone[g].base, bases[j])) {
                claim[j] = 1, back[nb++] = H->gone[g];
                memmove(H->gone + g, H->gone + g + 1, (H->ngone - 1 - g) * sizeof *H->gone); H->ngone--;
            }
    uint8_t drop[NPART] = {0};
    for (int pass = 0; pass < 2; pass++) /* the pieces whose item just went before those already waiting, the latest first */
        for (int r = 0; r < H->npart; r++) {
            int q = pass ? H->npart - 1 - r : r;
            Piece *p = &H->part[q];
            if (p->let == '@' || at[q] >= 0 || (p->let == 0) != pass) continue;
            int j = 0, more = 0;
            while (j < n && (claim[j] || !seq(p->base, bases[j]))) j++;
            for (int i = j + 1; i < n; i++) more |= !claim[i] && seq(p->base, bases[i]);
            if (more) p->idg = 1; /* one of several items it can be */
            if (j == n) {
                int keep = p->vic || !p->let;
                for (int i = 0; i < nw && !keep; i++) keep = wl[i] == p->let && seq(wb[i], p->base);
                if (!keep) {
                    if (H->ngone == NPART) memmove(H->gone, H->gone + 1, (NPART - 1) * sizeof *H->gone), H->ngone--;
                    H->gone[H->ngone++] = *p;
                    drop[q] = 1;
                    continue;
                }
                p->let = 0;
            } else claim[j] = 1, p->let = lets[j];
        }
    int k = 0;
    for (int q = 0; q < H->npart; q++) if (!drop[q]) H->part[k++] = H->part[q];
    for (int b = 0; b < nb && k < NPART; b++) H->part[k++] = back[b];
    H->npart = k;
    uint8_t held[52] = {0}; /* a partly eaten item no piece claims: the stacks it may have split from, as the pack before it showed
                               them, kept while its letter holds it */
    for (int j = 0; j < n; j++) {
        int b = letbit(lets[j]);
        if (b < 0) continue;
        if (H->npb[b].p && seq(H->npb[b], bases[j])) { held[b] = 1; continue; }
        if (claim[j]) continue;
        held[b] = 1;
        S kd = jv_s(jv_get(inv->v[ix[j]], "k"));
        H->npb[b] = bases[j]; H->npk[b] = kd.p && startsc(kd, "line") ? 0 : src_rks(H, bases[j], 0); /* one a message announced came from elsewhere */
    }
    for (int b = 0; b < 52; b++) if (!held[b]) H->npb[b] = (S){0};
}
static void part_push(Hunger *H, Piece p) {
    if (H->npart == NPART) { /* full: the oldest left on a floor goes first */
        int q = 0;
        while (q < NPART && H->part[q].let != '@') q++;
        if (q == NPART) q = 0;
        memmove(H->part + q, H->part + q + 1, (NPART - 1 - q) * sizeof *H->part); H->npart--;
    }
    if (p.vic) for (int q = 0; q < H->npart; q++) H->part[q].vic = 0;
    H->part[H->npart++] = p;
}
static int part_find(Hunger *H, S base, int let) {
    int pi = -1;
    for (int q = 0; q < H->npart; q++) if (seq(H->part[q].base, base) && let && H->part[q].let == let) pi = q;
    for (int q = 0; pi < 0 && q < H->npart; q++) if (seq(H->part[q].base, base) && (!let || !H->part[q].let)) pi = q;
    return pi;
}
/* the bites of the sitting by turn NOW: one a hero move from the prompt's turn */
static int sit_bite(Hunger *H) {
    Sitting *s = &H->sit;
    if (!s->on || !s->named || (s->bites && s->p.m.used >= s->p.m.req)) return 0;
    int g = meal_bites(&s->p.m, !s->bites, 1);
    H->h += g; s->gain += g; s->p.credited += g; s->bites++;
    return 1;
}
static void sit_advance(Hunger *H, int64_t now) {
    Sitting *s = &H->sit;
    if (!s->on || !s->named) return;
    int64_t target = (now - s->t0) * H->mv / 12;
    if (target < 1) target = 1;
    while (s->bites < target && sit_bite(H)) ;
    if (s->p.m.used >= s->p.m.req) s->on = 0;
}
/* eat.c rottenfood sets orotten only when the world spins (KO). A sitting begun with no "Blecch!" on food not a corpse shows it
   was not rotten (doeat's test, once true of a rotten one, stays true); a "Blecch!" whose end was not seen (HIDDEN) may have spun */
static void sit_rot(const Sitting *s, Piece *q, int ko, int hidden) {
    if (ko) q->rot = 1;
    else if (!s->rot && !s->res && !q->corpse) q->rot = 0;
    else if (s->rot && hidden && q->rot != 1) q->rot = 2;
}
/* a sitting left open by its end's message, when another begins: stopped where the count had it */
static void sit_close(Hunger *H) {
    Sitting *s = &H->sit;
    if (s->on && s->named && !s->ended) sit_rot(s, &s->p, 0, 1), part_push(H, s->p);
    s->on = 0;
}
/* the draw an unnamed rotten bite left open: undone when the meal turns out to be named (or knocked the hero out), kept when
   it never is (FOLD) */
static void sit_unprov(Hunger *H, int fold) {
    Sitting *s = &H->sit;
    Unsure *u = &H->un;
    for (int e = u->on ? u->ne - 1 : -1; e >= 0; e--)
        if (s->prov_id && u->e[e].id == s->prov_id) { un_drop(u, e, fold); memcpy(u->t, u->h, u->nh * sizeof *u->h); un_fit(u, u->nh); }
    if (!fold) H->h -= s->prov;
    s->prov = s->prov_id = 0;
}
/* eat.c doeat, rottenfood: "Blecch!  Rotten food!" names nothing, and a meal it leaves one bite long (the food halved, a corpse
   quartered: consume_oeaten) ends at once with no words (start_eating: done_eating(FALSE)). The bite one of the items the
   prompt offered: the first bite each would give, the one most of them give taken, the others open */
static void sit_prov(Hunger *H, Jv *cands) {
    Sitting *s = &H->sit;
    int64_t g[NALT];
    int ng = 0, cnt[NALT] = {0};
    for (int i = 0; cands && cands->t == J_ARR && i < cands->n; i++) {
        S c = jv_s(cands->v[i]), base;
        int req = 1, full = c.p ? meal_value(H->a, c, H->race, &req) : 0;
        if (full <= 0) continue;
        int crp = corpse(c, &base), left = full;
        if (!can_rot(c)) continue;
        if (has_sub(c, "partly eaten")) {
            int pi = part_find(H, meal_base(H->a, c), 0);
            left = pi >= 0 ? H->part[pi].m.left : (full + 1) / 2;
        }
        Meal m = {full, req, left};
        meal_begin(&m, crp ? 2 : 1);
        int64_t v = meal_bites(&m, 1, 1);
        int k = 0;
        while (k < ng && g[k] != v) k++;
        if (k == ng && ng < NALT) g[ng++] = v;
        if (k < ng) cnt[k]++;
    }
    if (!ng) return;
    int b = 0;
    for (int k = 1; k < ng; k++) if (cnt[k] > cnt[b]) b = k;
    UEv v = {.nd = ng, .id = -++H->nid};
    for (int k = 0; k < ng; k++) v.d[k] = g[k] - g[b];
    H->h += g[b];
    s->prov = g[b];
    if (ng > 1) { un_meal(H, &v); s->prov_id = v.id; }
}
/* the world spun on an item the screen did not name: any of the prompt's candidates that can rot (eat.c touchfood: a stack's
   piece takes a letter of its own, an item no piece is known for). eat.c doeat halves what is left of food that is not a
   corpse all the same (consume_oeaten(otmp, 1)): such a piece is halved or not, until a meal's time tells, unless it was
   the only candidate */
static void rot_cands(Hunger *H, Jv *cands) {
    int nr = 0;
    for (int i = 0; cands && cands->t == J_ARR && i < cands->n; i++) { S c = jv_s(cands->v[i]); nr += c.p && can_rot(c); }
    for (int q = 0; q < H->npart; q++) H->part[q].vic = H->part[q].kc = 0; /* eat.c doeat: context.victual.piece is the item knocked out on */
    H->kov = 1; H->nkw = 0;
    for (int i = 0; cands && cands->t == J_ARR && i < cands->n; i++) {
        S c = jv_s(cands->v[i]);
        if (!c.p || !can_rot(c)) continue;
        S mb = meal_base(H->a, c);
        if (has_sub(c, "partly eaten"))
            for (int q = 0; q < H->npart; q++) {
                Piece *p = &H->part[q];
                if (p->let == '@' || !seq(p->base, mb)) continue;
                if (p->rot != 1) p->rot = 2;
                p->kc = 1;
                if (p->corpse) continue;
                if (nr > 1) p->hv = 1;
                else if ((p->m.left >>= 1) < 1) p->m.left = 1;
            }
        else {
            if (H->nkw < 8) H->kwb[H->nkw++] = mb;
            for (int j = 0; H->inv && H->inv->t == J_ARR && j < H->inv->n; j++) {
                S t = jv_s(jv_get(H->inv->v[j], "t")), l = jv_s(jv_get(H->inv->v[j], "l"));
                if (t.p && seq(t, c) && l.p && l.n && letbit(l.p[0]) >= 0 && jv_i(jv_get(H->inv->v[j], "q"), 1) == 1) H->rw |= 1ull << letbit(l.p[0]), H->rw_t = H->now + 1;
            }
        }
    }
}
static int kv_whole(Hunger *H, S base) { for (int i = 0; i < H->nkw; i++) if (seq(H->kwb[i], base)) return 1; return 0; }
/* eat.c doeat: "You resume your meal." when more than the last bite is left (usedtime + 1 < reqtime), "the last bite of"
   otherwise (RES 1, 2): the bites the stopped meal on P had that it rules out go, and those all left agree on set P */
static int un_resume(Hunger *H, Piece *p, int res) {
    Unsure *u = &H->un;
    int es[NCH], ne = 0;
    for (int e = 0; u->on && e < u->ne; e++) if (u->e[e].cid && u->e[e].cid == p->id && u->e[e].tk >= 0) es[ne++] = e; /* its stops in order */
    if (!ne) return 0;
    const UEv *f = &u->e[es[0]];
    int k = 0, b = -1, agree = 1, ub = 0;
    for (int a = 0; a < u->nh; a++) {
        int all = 1, used = p->m.used; /* the bites every stop since had, against those the piece holds */
        for (int j = 0; j < ne; j++) { const UEv *v = &u->e[es[j]]; int c = u->h[a].c[es[j]]; all &= v->kk[c] > 0; used += v->kk[c] - v->kk[v->pk]; }
        if (all && (res == 2) != (used + 1 >= p->m.req)) continue;
        u->t[k++] = u->h[a];
        for (int j = 0; all && b >= 0 && j < ne; j++) agree &= u->h[b].c[es[j]] == u->h[a].c[es[j]];
        if (all && b < 0) b = a, ub = used;
    }
    if (!k) return 0;
    if (b >= 0 && agree) { /* all left agree: the piece as they have it */
        Meal m = f->p0.m;
        int64_t agd = 0;
        int g = meal_bites(&m, 1, ub - f->p0.m.used);
        for (int j = 0; j < ne; j++) agd += u->e[es[j]].d[u->h[b].c[es[j]]];
        p->m = m; p->credited = f->p0.credited + g; p->agd = f->p0.agd + (int) agd;
    }
    memcpy(u->h, u->t, k * sizeof *u->h); u->nh = k;
    return 1;
}
/* the sitting begins on WHAT (empty: the meal last stopped) */
static void sit_start(Hunger *H, S what, int64_t now) {
    Sitting *s = &H->sit;
    S base = what.p && what.n ? meal_base(H->a, what) : (S){0};
    int pi = -1, drawn = 0, kn = 0;
    Meal km[NSALT];
    if (s->res && H->kov) { /* eat.c doeat: the item knocked out on is context.victual.piece, its rest halved (not a corpse's:
                               eatcorpse) and its meal begun anew (usedtime 0); of the knock-out's candidates, those "the last bite" (a
                               meal of one bite) or its absence allows, the first taken and the others open */
        for (int q = H->npart - 1; q >= 0; q--) {
            Piece *c = &H->part[q];
            if (!c->kc || (base.p && !seq(c->base, base))) continue;
            Meal m = c->m;
            if (!c->corpse && (m.left >>= 1) < 1) m.left = 1;
            meal_begin(&m, 0);
            if ((m.req <= 1) != (s->res == 2)) continue;
            if (pi < 0) pi = q; else if (kn < NSALT) km[kn++] = m;
        }
        for (int i = 0; i < H->nkw; i++) {
            int rq = 1, full = base.p && !seq(H->kwb[i], base) ? 0 : meal_value(H->a, H->kwb[i], H->race, &rq);
            if (full <= 0) continue;
            Meal m = {full, rq, corpse(H->kwb[i], &(S){0}) ? full : full >> 1, 0, 0, 0};
            meal_begin(&m, 0);
            if ((m.req <= 1) != (s->res == 2)) continue;
            if (pi < 0 && !base.p) what = base = H->kwb[i];
            else if (kn < NSALT && (pi >= 0 || !seq(H->kwb[i], base))) km[kn++] = m;
        }
    } else if (s->res) {
        for (int q = 0; q < H->npart; q++) if (H->part[q].vic) pi = q;
        if (pi < 0) pi = base.p ? part_find(H, base, s->let) : H->npart - 1;
    } else if (s->partial && base.p) pi = part_find(H, base, s->let);
    Piece p;
    s->had = pi >= 0;
    if (pi >= 0) {
        if (s->prov || s->prov_id) sit_unprov(H, 0);
        p = H->part[pi];
        if (s->res && H->kov) { /* the knock-out halved it and began its meal anew */
            p.hv = p.kc = 0; p.credited = p.agd = 0;
            if (!p.corpse && (p.m.left >>= 1) < 1) p.m.left = 1;
            meal_begin(&p.m, 0);
        }
        if (s->res) drawn = un_resume(H, &p, s->res);
        else p.agd = 0; /* a new meal on what is left: the agreed bites are in its remainder, not a credit to settle */
        if (s->res && p.unk && !drawn && p.m.nmod < 0 && p.m.full > 0 && p.m.req0 > 0) { /* a meal resumed on a remainder never
            known: what is left of it over every remainder whose eating time (eat.c doeat: rounddiv) "the last bite" (usedtime + 1 >=
            reqtime) or its absence allows, against what the piece taken leaves */
            int64_t lo = INT64_MAX, hi = INT64_MIN, tk = (int64_t) (p.m.req - p.m.used) * -p.m.nmod;
            for (int64_t r = 1; r < p.m.full; r++) {
                int64_t x = (int64_t) p.m.req0 * r, R = x / p.m.full + (2 * (x % p.m.full) >= p.m.full);
                if (R < 1 || R <= p.m.used || (s->res == 2) != (R <= p.m.used + 1)) continue;
                int64_t t = (R - p.m.used) * (r / R);
                if (t < lo) lo = t;
                if (t > hi) hi = t;
            }
            uint8_t wk = 1;
            if (lo <= hi) lo -= tk, hi -= tk, un_sum(H, 1, &lo, &hi, &wk);
        }
        for (int e = 0; H->un.on && e < H->un.ne; e++) if (H->un.e[e].cid && p.id == H->un.e[e].cid) H->un.e[e].in = 1, H->un.e[e].cid = H->un.e[e].id = 0;
        memmove(H->part + pi, H->part + pi + 1, (H->npart - pi - 1) * sizeof *H->part); H->npart--;
    } else {
        int req = 1, full = base.p ? meal_value(H->a, what, H->race, &req) : 0;
        if (full <= 0) return;
        if (s->prov || s->prov_id) sit_unprov(H, 0);
        int kw = s->res && H->kov && kv_whole(H, base), left = kw ? corpse(what, &(S){0}) ? full : full >> 1 : s->partial || s->res ? (full + 1) / 2 : full; /* found
                                                                                   partly eaten: the rest is unknown; a whole one a knock-out halved */
        if (left == full && H->race && !strncmp(H->race, "Orc", 3) && seqc(base, "lembas wafer")) left--; /* eat.c obj_nutrition: an orc's
                                                                         whole wafer (600 of 800) is cut to 599 as doeat begins */
        p = (Piece){base, s->let, 0, 0, corpse(what, &(S){0}), 0, 0, (s->partial || s->res) && !kw, s->guess || (!s->let && !s->partial), 0, 0, 0, {full, req, left}};
        if (s->res) meal_begin(&p.m, 0);
        p.rot = s->partial || s->res ? 2 : 0; /* found partly eaten: what its meals did is not known */
        p.rks = s->partial || s->res || s->let == '@' ? 0 : src_rks(H, base, s->guess ? 0 : s->let);
    }
    for (int k = 0; k < kn; k++) s->alt[k] = km[k], s->awk[k] = 0;
    if (s->res && H->kov) s->nalt = kn;
    H->h -= s->clup; /* the status's raises while the meal had no name were its bites */
    s->clup = 0;
    s->pre = p;
    s->whole = s->pe = 0;
    for (int i = 0; p.let != '@' && H->inv && H->inv->t == J_ARR && i < H->inv->n; i++) { /* the pack's items of its kind */
        S t = jv_s(jv_get(H->inv->v[i], "t"));
        if (t.p && seq(meal_base(H->a, t), p.base)) { if (has_sub(t, "partly eaten")) s->pe++; else s->whole = 1; }
    }
    if (!s->res) { meal_begin(&p.m, s->rot ? p.corpse ? 2 : 1 : 0); p.credited = 0; }
    else if (drawn) ; /* the stopped meal's draw says how far it got */
    else if (s->res == 2 && p.m.used < p.m.req - 1) { /* "the last bite": the bites before it were had, or the meal is another item's */
        int g = meal_bites(&p.m, 0, p.m.req - 1 - p.m.used);
        int64_t d[2] = {0, -g};
        uint8_t wk[2] = {0, 1};
        H->h += g; p.credited += g;
        un_sum(H, 2, d, d, wk);
    } else if (s->res == 1 && p.m.nmod < 0 && p.m.req >= 2 && p.m.used > p.m.req - 2) { /* not the last bite: one more is left, or ... */
        int g = -p.m.nmod * (p.m.used - (p.m.req - 2));
        if (g > p.credited) g = p.credited;
        p.m.used = p.m.req - 2; p.m.left += g; p.credited -= g; H->h -= g;
        int64_t d[2] = {0, g};
        uint8_t wk[2] = {0, 1};
        un_sum(H, 2, d, d, wk);
    }
    p.vic = 1;
    if (s->let) p.let = s->let;
    s->p0 = s->p = p; s->named = s->on = 1; s->bites = s->gain = 0; H->kov = 0;
    sit_advance(H, now);
}
/* how far a meal begun on P is from the sitting the screen showed, 0 a fit, FAR and more one that cannot be. DONE: the
   moves to its end (eat.c start_eating, eatfood: its bites and one more, or one bite alone) against the SPAN turns it took:
   a move a turn, a Fast hero's turn one or two (allmain.c moveloop). Stopped: SPAN turns of bites and one more left */
enum { FAR = 1 << 20 };
static int64_t time_miss(Hunger *H, int req, int64_t span, int done) {
    if (!done) {
        int64_t need = H->mlo >= 12 ? span : span * H->mlo / 12;
        return req - 1 >= need ? 0 : FAR + need - (req - 1);
    }
    int64_t n = req >= 2 ? req + 1 : 1, d = n * 12 - span * H->mv;
    if (d < 0) d = -d;
    if (H->mhi > H->mlo) return n >= span * H->mlo / 12 && n <= (span * H->mhi + 11) / 12 + 1 ? d : FAR + d;
    return H->mv == 12 ? d ? FAR + d : 0 : d <= 12 ? d : FAR + d;
}
static int64_t fit_miss(Hunger *H, Piece p, int shift, int64_t span, int done) {
    meal_begin(&p.m, shift);
    return time_miss(H, p.m.req, span, done);
}
/* the bites a stopped sitting of SPAN turns had on M from the count BASE: the likeliest the status's range LO..HI allows
   (a move a turn; a Fast hero's turn one or two, allmain.c moveloop), -1 when none does */
static void stop_range(Hunger *H, Meal m, int64_t span, int64_t *k, int64_t *k0, int64_t *k1) {
    if (H->frz > 0 && H->frz < span) { /* FRZ turns helpless (allmain.c moveloop: no occupation while multi < 0), the move of the turn it
                                          began in maybe had */
        int f = H->frz;
        int64_t a, a0, a1, b, b0, b1;
        H->frz = -1;
        stop_range(H, m, span - f, &a, &a0, &a1); stop_range(H, m, span - f + 1, &b, &b0, &b1);
        H->frz = f;
        *k = a; *k0 = a0 < b0 ? a0 : b0; *k1 = a1 > b1 ? a1 : b1;
        return;
    }
    int64_t mx = m.req - 1 - m.used;
    *k = H->mv == 12 && H->mhi == H->mlo ? span : (span * H->mv + 6) / 12;
    if (H->mhi > H->mlo) *k0 = span * H->mlo / 12 - 1, *k1 = (span * H->mhi + 11) / 12 + 1; /* a Fast hero's moves a turn, under a load too,
                                                                                               and a move the interruption may cut */
    else if (H->mv == 12) *k0 = span - H->held, *k1 = span; /* a stop shown at --More--: the turn it counts may be one on */
    else *k0 = *k - 1, *k1 = *k + 1;
    if (H->moved == 1) *k -= 1, *k1 -= 1; /* eat.c eatfood: the move that found the floor item gone had no bite (2: it may have; a */
    if (H->moved) *k0 -= H->mhi == H->mlo;                                 /* Fast hero's least already lacks the move an interruption cuts) */
    if (*k0 > mx) *k0 = H->lag - !!H->moved; /* the meal would have ended by then: the prompt's turn shown lagged (allmain.c moveloop:
                                                   no time_botl while running), the bites since its first bite's screen at least */
    if (mx < 1) mx = 1;
    *k = *k > mx ? mx : *k < 1 ? 1 : *k; *k0 = *k0 < 1 ? 1 : *k0 > mx ? mx : *k0; *k1 = *k1 > mx ? mx : *k1 < *k0 ? *k0 : *k1;
}
static int64_t stop_bites(Hunger *H, Meal m, int64_t span, int64_t base, int64_t lo, int64_t hi) {
    int64_t k, k0, k1;
    stop_range(H, m, span, &k, &k0, &k1);
    for (int64_t d = 0; d <= k1 - k0; d++)
        for (int sg = -1; sg <= 1; sg += 2) {
            int64_t c = k + sg * d;
            if (c < k0 || c > k1) continue;
            Meal x = m;
            int64_t h = base + meal_bites(&x, 1, (int) c);
            if (h >= lo && h <= hi) return c;
        }
    return -1;
}
/* a piece whose remainder is not known (less than its whole nutrition, then halved or quartered by SHIFT for rot): what a
   sitting of SPAN turns gives over every remainder whose eating time (eat.c doeat: rounddiv(time x left / nutrition); 0 gives
   nothing at all) the turns allow, the total of a finished meal or a stopped one's bites, GLO..GHI; 0 when none can */
static int unk_gain(Hunger *H, Piece p, int shift, int64_t span, int done, int64_t *glo, int64_t *ghi) {
    int64_t full = p.m.full, d = p.m.req0, top = (full - 1) >> shift;
    int any = 0;
    for (int64_t r = 0; r <= d && full > 0; r++) {
        int64_t l0 = r ? ((2 * r - 1) * full + 2 * d - 1) / (2 * d) : 1, l1 = ((2 * r + 1) * full + 2 * d - 1) / (2 * d) - 1, a, b;
        if (l0 < 1) l0 = 1;
        if (l1 > top) l1 = top;
        if (l0 > l1 || time_miss(H, (int) r, span, done) >= FAR) continue;
        if (done) a = !r || l0 < r ? 0 : r * (l0 / r), b = !r ? 0 : l1 < r ? l1 : r * (l1 / r);
        else {
            int64_t k, k0, k1;
            Meal m = {(int) full, (int) d, (int) l1, (int) r};
            stop_range(H, m, span, &k, &k0, &k1);
            a = k0 * (l0 / r); b = k1 * (l1 >= r ? l1 / r : 1);
        }
        if (!any || a < *glo) *glo = a;
        if (!any || b > *ghi) *ghi = b;
        any = 1;
    }
    return any;
}
/* whether a sitting on P agrees with the status's range LO..HI at its end */
static int fit_status(Hunger *H, Piece p, int shift, int64_t span, int done, int64_t lo, int64_t hi) {
    meal_begin(&p.m, shift);
    int64_t base = H->h - H->sit.gain;
    if (!done) return stop_bites(H, p.m, span, base, lo, hi) >= 0;
    int64_t g = p.m.nmod < 0 ? (int64_t) p.m.req * -p.m.nmod : meal_bites(&p.m, 1, 1 << 20);
    return base + g >= lo && base + g <= hi;
}
/* the sitting's end says which item it was where the prompt's answer is not on the screen. Its candidates: the item taken
   for it; when that was a piece the ledger holds or cannot have been it, the hero's other pieces of that kind;
   a whole one the pack holds; whole bites of a partly eaten one no piece is known for. The first the status's range LO..HI
   allows whose time fits best; those that fit as well are kept (ALT) for the draws left open */
enum { NFIT = NPART + 130 };
static void sit_fit(Hunger *H, int64_t span, int done, int64_t lo, int64_t hi) {
    Sitting *s = &H->sit;
    int shift = s->rot ? s->pre.corpse ? 2 : 1 : 0, floor = s->pre.let == '@', npc = 0, nc = 0, from[NFIT];
    if (floor && !s->partial) return;
    Piece cand[NFIT];
    uint8_t ext[NFIT] = {0}; /* a piece only the unechoed answer makes a candidate: open, never taken over the one the letter names */
    cand[nc] = s->pre; from[nc++] = -1;
    int guess = s->guess || (!floor && (!s->pre.let || !s->let)); /* the prompt's answer is not on the screen: any item alike can be it */
    if (guess && !done) { /* a stop leaves one of them eaten into, the screen not saying which: the whole ones until a listing shows them */
        s->pre.idg = 1;
        for (int i = 0; !floor && H->inv && H->inv->t == J_ARR && i < H->inv->n; i++) {
            S t = jv_s(jv_get(H->inv->v[i], "t")), l = jv_s(jv_get(H->inv->v[i], "l"));
            int b = l.p && l.n ? letbit(l.p[0]) : -1;
            if (t.p && b >= 0 && !has_sub(t, "partly eaten") && seq(meal_base(H->a, t), s->pre.base)) H->gw |= 1ull << b, H->gw_t = H->now + 1;
        }
    }
    int none = fit_miss(H, s->pre, shift, span, done) >= FAR || !fit_status(H, s->pre, shift, span, done, lo, hi);
    for (int q = 0; q < H->npart; q++)
        if (seq(H->part[q].base, s->pre.base) && (H->part[q].let == '@') == floor) {
            npc++;
            if (!s->sure && (s->had || none || guess || s->pre.idg)) ext[nc] = !s->had && !none, cand[nc] = H->part[q], from[nc++] = q; /* ... or the piece taken
                                                                                       may hold another's remainder */
        }
    if (!floor && s->whole && s->pre.m.left != s->pre.m.full)
        cand[nc] = s->pre, cand[nc].m.left = s->pre.m.full, cand[nc].unk = cand[nc].rot = 0, cand[nc].rks = src_rks(H, s->pre.base, 0), from[nc++] = -2;
    int per = s->pre.m.req0 > 0 ? s->pre.m.full / s->pre.m.req0 : 0;
    int unk = per > 0 && !s->sure && (s->partial || (!floor && s->pe > npc + s->had)); /* a partly eaten one no piece is known for */
    for (int j = s->pre.m.req0 - 1; unk && j >= 1 && nc < NFIT; j--)
        cand[nc] = s->pre, cand[nc].m.left = s->pre.m.full - j * per, cand[nc].unk = 0, cand[nc].rot = 2, cand[nc].rks = 0, from[nc++] = -3;
    if (unk && nc < NFIT) ext[nc] = 1, cand[nc] = s->pre, cand[nc].unk = 1, cand[nc].rot = 2, cand[nc].rks = 0, from[nc++] = -3; /* and whatever it has left */
    int hv = 0;
    for (int i = 0, n0 = nc; i < n0 && nc < NFIT; i++) /* a piece a knock-out may have halved: both remainders */
        if (cand[i].hv && (!i || from[i] >= 0)) {
            cand[i].hv = 0; cand[nc] = cand[i]; ext[nc] = ext[i]; from[nc] = i ? from[i] : -5;
            if ((cand[nc++].m.left >>= 1) < 1) cand[nc - 1].m.left = 1;
            hv = 1;
        } else cand[i].hv = 0;
    int fast = H->mhi > H->mlo, best = 0, ok[NFIT];
    int64_t miss[NFIT], gl[NFIT], gh[NFIT];
    uint8_t late[NFIT] = {0};
    for (int i = 0; i < nc; i++) {
        ok[i] = fit_status(H, cand[i], shift, span, done, lo, hi), miss[i] = fit_miss(H, cand[i], shift, span, done);
        late[i] = miss[i] >= FAR && (fit_miss(H, cand[i], shift, span + 1, done) < FAR /* the turn the end shows may be one behind, */
                  || (H->held && fit_miss(H, cand[i], shift, span - 1, done) < FAR)); /* or not one on after all at --More-- */
        gl[i] = gh[i] = NONE;
        if ((cand[i].unk || cand[i].bts) && (unk_gain(H, cand[i], shift, span, done, &gl[i], &gh[i])
                || unk_gain(H, cand[i], shift, span + 1, done, &gl[i], &gh[i]) || (H->held && unk_gain(H, cand[i], shift, span - 1, done, &gl[i], &gh[i])))
            && cand[i].unk)
            ok[i] = 2; /* an unknown remainder: open as a span (one the ledger is not sure of, besides what it holds) */
    }
    int bok = ok[0];
    int64_t bmiss = miss[0];
    for (int i = 1; i < nc && (!bok || (fast ? bmiss >= FAR : bmiss)); i++) /* a Fast hero's moves leave the time loose: the one taken stays while it can be */
        if (!ext[i] && ((ok[i] && !bok) || (!ok[i] == !bok && miss[i] < bmiss))) best = i, bok = ok[i], bmiss = miss[i];
    s->nalt = s->nasp = 0;
    for (int i = 0; i < nc; i++) { /* the others that can be it too, and what an unknown remainder can give: open until the status tells */
        if (gl[i] != NONE && s->nasp < NSALT) s->asl[s->nasp] = gl[i], s->ash[s->nasp] = gh[i], s->atop[s->nasp++] = (cand[i].m.full - 1) >> shift;
        if (ok[i] == 2) continue;
        if (ext[i] && cand[i].unk) continue;
        if (bok ? !ok[i] || (miss[i] >= FAR && !late[i]) : ok[i] || miss[i] != bmiss) continue;
        if (i != best && s->nalt < NSALT) s->awk[s->nalt] = ext[i] || miss[i] != bmiss, s->alt[s->nalt] = cand[i].m, meal_begin(&s->alt[s->nalt++], shift); /* weak: not as good a fit */
        if (i != best && from[i] >= 0 && (guess || !done)) H->part[from[i]].idg = 1; /* a piece the stop may have eaten into, or the meal eaten */
    }
    s->pre.hv = s->p0.hv = s->p.hv = 0;
    if (hv && s->nalt) s->pre.idg = s->p0.idg = s->p.idg = 1; /* halved or not, the time did not tell */
    if (!best) return;
    Piece c = cand[best];
    if (guess) s->pre.idg = 1; /* the letter's piece may be the one eaten after all */
    if (from[best] == -5) c.hv = 0, c.idg |= hv && s->nalt; /* the piece taken, halved */
    else if (from[best] >= 0 && s->had) H->part[from[best]] = s->pre, H->part[from[best]].vic = 0;
    else { /* the piece taken for a whole item stays with its item as the pack shows it */
        if (s->had) s->pre.vic = 0, part_push(H, s->pre); /* its item is still the hero's */
        c.let = 0;
    }
    s->moved = 1;
    H->h -= s->gain;
    s->pre = s->p0 = c;
    meal_begin(&s->p0.m, shift); s->p0.credited = 0; s->p0.vic = 1;
    s->p = s->p0; s->gain = 0;
}
/* the sitting's end: finished, every bite of the meal; knocked out by rotten food, none (eat.c: a corpse whole, other food
   halved); stopped after the bites its moves had time for, the count the status's range LO..HI allows where a Fast hero's
   moves leave it open */
static void sit_end(Hunger *H, int done, int ko, int64_t span, int let, int64_t lo, int64_t hi) {
    Sitting *s = &H->sit;
    H->h -= s->mup; s->mup = 0; /* the status's raises while it was under way were bites its end gives */
    if (!ko && !s->res) sit_fit(H, span, done, lo, hi);
    Piece q = s->p0;
    int g = 0;
    if (ko) {
        q = s->pre;
        meal_begin(&q.m, q.corpse ? 0 : 1); q.credited = 0;
    } else if (done) {
        g = q.m.nmod < 0 ? q.m.req * -q.m.nmod - q.credited : meal_bites(&q.m, 1, 1 << 20);
        int64_t d[NALT] = {0}, dh[NALT] = {0};
        uint8_t wk[NALT] = {0};
        int nd = 1;
        for (int a = 0; a < s->nalt && nd < NALT; a++) {
            Meal m = s->alt[a];
            int64_t t = m.nmod < 0 ? (int64_t) m.req * -m.nmod : meal_bites(&m, 1, 1 << 20), dup = 0;
            for (int b = 0; b < nd; b++) if (d[b] == t - (g + q.credited) && dh[b] == d[b]) dup = 1, wk[b] &= s->awk[a];
            if (!dup) wk[nd] = s->awk[a], d[nd] = dh[nd] = t - (g + q.credited), nd++;
        }
        for (int a = 0; a < s->nasp && nd < NALT; a++) wk[nd] = 1, d[nd] = s->asl[a] - (g + q.credited), dh[nd++] = s->ash[a] - (g + q.credited);
        un_sum(H, nd, d, dh, wk);
    } else {
        int64_t k = stop_bites(H, q.m, span, H->h - s->gain, lo, hi), k0, k1, kl;
        if (k < 0) k = stop_bites(H, q.m, span, 0, INT64_MIN, INT64_MAX);
        Piece q0 = q;
        g = meal_bites(&q.m, 1, (int) k);
        q.credited += g;
        Meal mr = q0.m; /* the meal as its earlier stops may have left it, fewer bites in than taken */
        for (int e = 0; H->un.on && e < H->un.ne; e++) {
            const UEv *w = &H->un.e[e];
            int mn = 0;
            for (int b = 0; w->in && w->tk >= 0 && b < w->nd; b++) if (w->kk[b] && w->kk[b] - w->kk[w->pk] < mn) mn = w->kk[b] - w->kk[w->pk];
            mr.used += mn; if (mr.nmod < 0) mr.left += mn * mr.nmod;
        }
        if (mr.used < 0) mr.used = 0;
        stop_range(H, mr, span, &kl, &k0, &k1);
        q.id = ++H->nid;
        UEv v = {.id = q.id, .cid = q.id, .p0 = q0}; /* the other counts stay open until the status settles them */
        for (int64_t c = k0; c <= k1 && v.nd < NALT; c++) {
            Meal m = mr;
            v.wk[v.nd] = span - H->held <= q0.m.req - q0.m.used && ((H->held && H->mv == 12 && H->mhi == H->mlo && c < span) || (H->mhi > H->mlo && c < span * H->mlo / 12)); /* the bite one turn
                                                                                       less a --More-- may hide, or the interruption cut */
            v.kk[v.nd] = (int) c; v.d[v.nd++] = meal_bites(&m, 1, (int) c) - g;
        }
        int64_t tq = meal_total(q0.m);
        for (int a = 0; a < s->nalt; a++) { /* and the other items that fit, each to its own total when the meal ends */
            int64_t j, j0, j1, eo = meal_total(s->alt[a]) - tq;
            stop_range(H, s->alt[a], span, &j, &j0, &j1);
            for (int64_t c = j0; c <= j1 && v.nd < NALT; c++) {
                Meal m = s->alt[a];
                int64_t d = meal_bites(&m, 1, (int) c) - g, dup = 0;
                for (int b = 0; b < v.nd; b++) if (v.d[b] == d && !v.w[b] && v.eo[b] == eo && !v.ew[b]) dup = 1, v.wk[b] &= s->awk[a];
                if (!dup) v.kk[v.nd] = 0, v.wk[v.nd] = s->awk[a], v.eo[v.nd] = eo, v.d[v.nd++] = d;
            }
        }
        for (int a = 0; a < s->nasp && v.nd < NALT; a++)
            v.kk[v.nd] = 0, v.wk[v.nd] = 1, v.d[v.nd] = s->asl[a] - g, v.w[v.nd] = s->ash[a] - s->asl[a], v.eo[v.nd] = -tq, v.ew[v.nd++] = s->atop[a];
        un_meal(H, &v);
        q.bts = v.nd > 1;
    }
    Unsure *u = &H->un;
    for (int e = u->on ? u->ne - 1 : -1; e >= 0; e--) /* the meals the open draws were on: an end makes the count whole, a stop carries them on */
        if (u->e[e].in) {
            if (done && !ko) un_drop(u, e, 0);
            else u->e[e].in = 0, u->e[e].cid = q.id;
        }
    if (done && !ko && u->on) u->cl -= q.agd, memcpy(u->t, u->h, u->nh * sizeof *u->h), un_fit(u, u->nh); /* the count taken had the bites agreed on: the base has them now */
    if (g < 0) g = 0;
    H->h += g - s->gain;
    s->gain = g; s->on = 0; s->ended = 1;
    if (done && !ko) return;
    q.vic = 1;
    if (let && !s->moved) q.let = let;
    sit_rot(s, &q, ko, 0);
    s->p = q;
    part_push(H, q);
}

/* what the hero carries and holds that spends nutrition, from a row's status line and the pack and properties as they then
   stood (a row holds those two only when they changed) */
typedef struct { int slow, regen, conflict, hunger, strained, lring, rring, amulet, yendor; } Spend;
static int prop_from(Jv *p, const char *name, int item_only) {
    Jv *v = jv_get(p, name);
    if (!v || v->t != J_ARR) return 0;
    for (int i = 0; i < v->n; i++) {
        S s = jv_s(v->v[i]);
        if (startsc(s, "artifact") || seqc(s, "form")) continue; /* gethungry: HRegeneration & ~FROMFORM */
        if (item_only && !startsc(s, "item")) continue;
        return 1;
    }
    return 0;
}
static Spend spend_of(Arena *a, Jv *st, Jv *props, Jv *inv) {
    Spend sp = {0};
    Jv *p = props ? jv_get(props, "p") : NULL;
    if (p) {
        sp.slow = jv_get(p, "slow_digestion") != NULL;
        sp.regen = prop_from(p, "regeneration", 0);
        sp.conflict = prop_from(p, "conflict", 1);
        sp.hunger = jv_get(p, "hunger") != NULL;
    }
    S enc = st ? jv_s(jv_get(st, "enc")) : (S){0}; /* near_capacity() > SLT_ENCUMBER: Stressed or worse */
    sp.strained = enc.p && (seqc(enc, "Stressed") || seqc(enc, "Strained") || seqc(enc, "Overtaxed") || seqc(enc, "Overloaded"));
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        Jv *it = inv->v[i], *w = jv_get(it, "w");
        S t = jv_s(jv_get(it, "t"));
        if (t.p && has_sub(t, "Amulet of Yendor") && !has_sub(t, "cheap plastic")) sp.yendor = 1;
        for (int k = 0; w && w->t == J_ARR && k < w->n; k++) {
            S slot = jv_s(w->v[k]);
            if (seqc(slot, "amulet")) sp.amulet = 1;
            else if (seqc(slot, "left_ring") || seqc(slot, "right_ring")) {
                Name d;
                dn_parse(a, t, &d);
                const Obj *o = d.base.p && d.base.n ? dn_obj_lookup(a, d.base) : NULL;
                int eats = !o || !o->charged || (d.spe != NONE && d.spe != 0) || d.spe == NONE; /* unknown charge: assume it eats */
                if (seqc(slot, "left_ring")) sp.lring = eats; else sp.rring = eats;
            }
        }
    }
    return sp;
}

/* allmain.c moveloop: the movement a turn gives the hero, 12 a move: a Fast one a move more one turn in three, a Very fast
   one (speed from an item or a potion) two in three; a load takes a quarter, a half, three quarters, seven eighths. The
   average, and the least and most a turn (LO, HI) */
static int load_x12(S enc, int x) {
    if (!enc.p) return x;
    if (seqc(enc, "Burdened")) return x - x / 4;
    if (seqc(enc, "Stressed")) return x - x / 2;
    if (seqc(enc, "Strained")) return x - x * 3 / 4;
    if (seqc(enc, "Overtaxed") || seqc(enc, "Overloaded")) return x - x * 7 / 8;
    return x;
}
static int moves_x12(Jv *st, Jv *props, int *lo, int *hi) {
    Jv *p = props ? jv_get(props, "p") : NULL, *v = p ? jv_get(p, "fast") : NULL;
    int mv = 12, fast = v && v->t == J_ARR && v->n;
    if (fast) {
        mv = 16;
        for (int i = 0; i < v->n; i++) { S s = jv_s(v->v[i]); if (startsc(s, "item") || startsc(s, "timed")) mv = 20; }
    }
    S enc = st ? jv_s(jv_get(st, "enc")) : (S){0};
    *lo = load_x12(enc, 12); *hi = load_x12(enc, fast ? 24 : 12);
    if (enc.p && seqc(enc, "Burdened")) mv = mv * 3 / 4;
    else if (enc.p && seqc(enc, "Stressed")) mv /= 2;
    else if (enc.p && seqc(enc, "Strained")) mv /= 4;
    else if (enc.p && (seqc(enc, "Overtaxed") || seqc(enc, "Overloaded"))) mv /= 8;
    return mv;
}

/* spell.c: the hunger a cast costs, from its power (energy) and the hero's role and Int */
static int64_t cast_hunger(int64_t energy, const char *role, int64_t intel, int64_t h) {
    int64_t hungr = energy * 2;
    if (role && !strncmp(role, "Wiz", 3)) {
        if (intel >= 17) hungr = 0; else if (intel == 16) hungr /= 4; else if (intel == 15) hungr /= 2;
    }
    if (hungr > h - 3) hungr = h - 3;
    return hungr > 0 ? hungr : 0;
}

/* eat.c gethungry() for turn M under the spending SP */
static int64_t spend_turn(int64_t h, int64_t m, const Spend *sp) {
    if (!sp->slow) h--;
    if (m % 2) { if (sp->regen) h--; if (sp->strained) h--; }
    else {
        if (sp->hunger) h--;
        if (sp->conflict) h--;
        switch ((int)(m % 20)) {
        case 4: if (sp->lring) h--; break;
        case 8: if (sp->amulet) h--; break;
        case 12: if (sp->rring) h--; break;
        case 16: if (sp->yendor) h--; break;
        }
    }
    return h;
}

/* the status's range: the hunger word, or none for Not hungry */
static void hunger_range(S word, int64_t *lo, int64_t *hi) {
    *lo = 151, *hi = 1000;
    if (!word.p || !word.n) return;
    if (seqc(word, "Satiated")) *lo = 1001, *hi = 1999;
    else if (seqc(word, "Hungry")) *lo = 51, *hi = 150;
    else if (seqc(word, "Weak")) *lo = 1, *hi = 50;
    else if (seqc(word, "Fainting") || seqc(word, "Fainted")) *lo = -1000, *hi = 0;
}

void lg_hunger(Arena *a, Arena *o, Jv *obs, Jv *rows, const char *race, const char *role, const At *at, int n, HungerAt *out) {
    memset(out, 0, n * sizeof *out);
    if (!rows || rows->t != J_ARR || !rows->n) return;
    /* meals and prayers in order; the rows in order; a row holds what its session showed up to its point's frame */
    int nm = 0;
    Jv **ev = aalloc(a, ((obs && obs->t == J_ARR ? obs->n : 0) + 1) * sizeof *ev);
    for (int i = 0; obs && obs->t == J_ARR && i < obs->n; i++) {
        S k = get_s(obs->v[i], "k");
        if (seqc(k, "meal") || seqc(k, "bite") || seqc(k, "stomach") || seqc(k, "glow") || seqc(k, "attack") || seqc(k, "vomit") || seqc(k, "light")
            || seqc(k, "pray") || seqc(k, "castfail") || seqc(k, "endrain") || seqc(k, "hardtime") || seqc(k, "mealitem")
            || seqc(k, "faint") || seqc(k, "wake") || seqc(k, "sleep") || seqc(k, "drinknut") || seqc(k, "late") || seqc(k, "frozen"))
            ev[nm++] = obs->v[i];
    }
    Ev *evs = aalloc(a, (nm + 1) * sizeof *evs);  /* in (session, turn) order, as observed within a turn */
    for (int i = 0; i < nm; i++) evs[i] = (Ev){ev_s(ev[i]), ev_turn(ev[i]), ev_f(ev[i]), P_OBS, i, ev[i]};
    qsort(evs, nm, sizeof *evs, cmp_ev);
    for (int i = 0; i < nm; i++) ev[i] = evs[i].o;
    int64_t turn = 1, prayed = NONE, stomach = NONE, last_meal = NONE, pw_prev = NONE, int_prev = 10, pwmax_prev = NONE, light = NONE, una_t = NONE, una_n = 0, faint_t = NONE, faint_n = 0, faint_w = NONE, sleep_t = NONE;
    int e = 0, pre = 0;
    int64_t spent_t = 0, end_t = NONE;
    Hunger H = {.a = a, .race = race, .h = 900, .mv = 12, .mlo = 12, .mhi = 12, .frz = -1, .sit = {.pf = NONE}};
    int64_t frz_t = NONE, frz_f = -1, frz_e = NONE; /* the last helplessness told: its turn, frame and end */
    H.un.t = aalloc(a, NHYP * NALT * sizeof *H.un.t);
    int64_t *up = aalloc(a, (n + 1) * sizeof *up), *rowT = aalloc(a, (n + 1) * sizeof *rowT); /* up: the status's raises at each row */
    int64_t *dlo = aalloc(a, (n + 1) * sizeof *dlo), *dhi = aalloc(a, (n + 1) * sizeof *dhi), bprev = H.h; /* what the count may have moved by into each row */
    uint8_t *dun = aalloc(a, n + 1), *uon = aalloc(a, n + 1); /* no bound on that: the status or a prayer set the count anew */
    int64_t *slo = aalloc(a, (n + 1) * sizeof *slo), *shi = aalloc(a, (n + 1) * sizeof *shi); /* the range each row's status shows */
    memset(dun, 1, n + 1);
    Sitting *sit = &H.sit;
    Spend sp = {0}, sp_t = {0}; /* sp_t: what the turn's spending was counted with */
    S word = {0};
    Jv *props = NULL, *inv = NULL, *v;
    for (int r = 0, i = -1; r < rows->n; r++) {
        Jv *row = rows->v[r], *t = jv_get(row, "turn");
        if ((v = jv_get(row, "props"))) props = v;
        if ((v = jv_get(row, "inv"))) inv = v;
        if (!jv_isint(t)) continue;
        int64_t s = jv_i(jv_get(row, "s"), 0), T = t->i, F = ++i < n ? at[i].f : INT64_MAX;
        int reset = 0;
        int64_t gap = T - turn, spent = 0, pturn = turn; /* pturn, sp_at: the turn and spending of the screen the hero's command was given at */
        Spend sp_at = sp;
        H.now = T;
        /* the turns since the last row: one or two are the hero's action at the last, spent and moved as this row shows (what
           changed was its doing); a longer gap is a count or an occupation, which a change interrupts at its end */
        Spend sp_new = spend_of(a, jv_get(row, "stats"), props, inv);
        int mlo, mhi, mv_new = moves_x12(jv_get(row, "stats"), props, &mlo, &mhi), more = jv_truth(jv_get(row, "more"));
        int act = T - turn <= 2 || (!sp.strained && sp_new.strained && !more && T - turn <= (12 + mlo - 1) / mlo); /* a load the action took on
                                                                                   makes its own wait: a move under it takes 12 / movement turns */
        if (act || r == 0) H.mv = mv_new, H.mlo = mlo, H.mhi = mhi;
        int late = 0; /* a change told at this turn that came after its gethungry */
        for (int q = e; q < nm && ev_s(ev[q]) == s && ev_turn(ev[q]) <= T && ev_f(ev[q]) <= F; q++) late |= ev_turn(ev[q]) == T && seqc(get_s(ev[q], "k"), "late");
        for (int64_t m = turn + 1; m <= T && m - turn <= 100000; m++) {
            /* a change at a frame stopped at --More-- in the turn's end (a polymorph, a lycanthrope's change) holds from that turn */
            const Spend *u = m == T && late ? &sp : r == 0 || (m == T && (T - turn <= 2 || more)) || (act && !more) ? &sp_new : &sp;
            if (sit->on) { sit_advance(&H, m); last_meal = m; }
            if (light == NONE || m <= light || m > light + 3) spent = H.h, H.h = spend_turn(H.h, m, u), spent -= H.h, sp_t = *u;
        }
        if (gap > 0) spent_t = spent;
        else if (pre && memcmp(&sp_new, &sp_t, sizeof sp_t) && (light == NONE || T > light + 3)) { /* changed before the turn's gethungry */
            int64_t was_t = spent_t, d[2];
            uint8_t wk[2] = {0, 1};
            H.h += spent_t; spent_t = H.h; H.h = spend_turn(H.h, T, &sp_new); spent_t -= H.h; sp_t = sp_new;
            d[0] = 0, d[1] = spent_t - was_t; /* or after it: the monsters' moves follow the turn's once-a-turn things */
            un_sum(&H, 2, d, d, wk);
        }
        pre = more && (gap > 0 || pre);
        sp = sp_new; H.mv = mv_new; H.mlo = mlo; H.mhi = mhi;
        turn = T > turn ? T : turn;
        /* spells cast this turn: the power drop, unless the power was drained; a failed cast dropped half */
        Jv *st0 = jv_get(row, "stats");
        int64_t pw = st0 ? jv_i(jv_get(st0, "pw"), NONE) : NONE, failed = 0, drained = 0;
        for (int q = e; q < nm && ev_s(ev[q]) == s && ev_turn(ev[q]) <= T && ev_f(ev[q]) <= F; q++) {
            S kq = get_s(ev[q], "k");
            failed += seqc(kq, "castfail"); drained += seqc(kq, "endrain");
        }
        int64_t pwmax = st0 ? jv_i(jv_get(st0, "pwmax"), NONE) : NONE;
        if (pwmax != NONE && pwmax_prev != NONE && pwmax < pwmax_prev) drained = 1; /* a cast never lowers the maximum (exper.c losexp does) */
        if (pwmax != NONE) pwmax_prev = pwmax;
        if (pw != NONE && pw_prev != NONE && (pw_prev - pw >= 2 || failed) && !drained) {
            int64_t drop = pw_prev - pw, energy = failed ? drop * 2 : drop;
            energy = ((energy + 2) / 5) * 5;             /* 5 a spell level, give or take a turn's regeneration */
            if (energy < 5 * failed) energy = 5 * failed; /* each "You fail to cast the spell correctly." spent a spell's whole hunger */
            if (energy >= 5) H.h -= cast_hunger(energy, role, int_prev, H.h);
        }
        if (pw != NONE) pw_prev = pw;
        if (st0 && jv_isint(jv_get(st0, "in"))) int_prev = jv_i(jv_get(st0, "in"), 10);
        /* the meals and prayers of this turn */
        Jv *st = jv_get(row, "stats");
        S was = word;
        word = st ? jv_s(jv_get(st, "hunger")) : (S){0};
        int64_t lo, hi;
        hunger_range(word, &lo, &hi);
        if (i < n) slo[i] = lo, shi[i] = hi;
        if (pre) lo -= spent_t; /* a frame at --More-- after the turn began and before its gethungry (allmain.c moveloop: the
                                   timeouts, sounds and the like come first) shows the status of the count before it spent */
        for (; e < nm && (ev_s(ev[e]) < s || (ev_s(ev[e]) == s && ev_turn(ev[e]) <= T && ev_f(ev[e]) <= F)); e++) {
            Jv *o = ev[e];
            S k = get_s(o, "k");
            if (seqc(k, "attack")) { H.h = spend_turn(H.h, pturn, &sp_at); continue; } /* overexertion: a turn's worth again, at the command's move */
            if (seqc(k, "vomit")) { H.h -= 20; continue; }
            if (seqc(k, "drinknut")) { /* potion.c: what the drink gave, its other outcomes open */
                Jv *nu = jv_get(o, "nut");
                int64_t nt = jv_i(jv_get(o, "nt"), 0), dl[6], dh[6];
                int nd = 0;
                for (int q = 0; nu && nu->t == J_ARR && q < nu->n && nd < 6; q++, nd++)
                    dl[nd] = jv_i(nu->v[q]->v[0], 0) - nt, dh[nd] = jv_i(nu->v[q]->v[1], 0) - nt;
                H.h += nt;
                un_sum(&H, nd, dl, dh, NULL);
                continue;
            }
            if (seqc(k, "castfail") || seqc(k, "endrain") || seqc(k, "late")) continue;
            if (seqc(k, "frozen")) { frz_t = ev_turn(o); frz_f = ev_f(o); frz_e = NONE; continue; }
            if (seqc(k, "hardtime")) { /* eat.c lesshungry: the bite that reached 1500 */
                while (H.h < 1500 && sit_bite(&H)) ;
                if (H.h < 1500) {
                    int64_t b0 = 0, b1 = sit->named && sit->p.m.nmod < 0 ? -sit->p.m.nmod - 1 : 0; /* reached by that bite: 1500 to a bite less one past it */
                    H.h = 1500, H.un.on = 0, reset = 1, sit->mup = 0;
                    un_sum(&H, 1, &b0, &b1, NULL);
                }
                continue;
            }
            if (seqc(k, "stomach")) { /* "Your stomach feels content.": the prayer fixed hunger as it ended, three turns after it began */
                H.h = 900; stomach = T; H.un.on = 0; reset = 1; sit->mup = 0;
                for (int64_t m = prayed != NONE && T - prayed <= 6 ? prayed + 4 : T + 1; m <= T; m++) H.h = spend_turn(H.h, m, &sp);
                continue;
            }
            if (seqc(k, "glow")) { /* pray.c pleased, a pat on the head: init_uhunger when below 900, as the prayer ends */
                int64_t h9 = 900;
                for (int64_t m = prayed != NONE && T - prayed <= 6 ? prayed + 4 : T + 1; m <= T; m++) h9 = spend_turn(h9, m, &sp);
                if (H.h < h9) H.h = h9, stomach = T, H.un.on = 0, reset = 1, sit->mup = 0;
                continue;
            }
            if (seqc(k, "pray")) { prayed = T - gap; continue; } /* begun at the screen before: this one may show the prayer's end */
            if (seqc(k, "light")) { /* the prayer's three turns spend nothing: those already spent come back */
                light = prayed != NONE && T - prayed <= 3 ? prayed : T - 3;
                for (int64_t m = light + 1; m <= T && m <= light + 3; m++) H.h += H.h - spend_turn(H.h, m, &sp);
                continue;
            }
            if (seqc(k, "faint")) { /* eat.c newuhs: out for 10 turns and one more for each 10 below zero */
                int64_t d = 10;
                while (d < 60 && d < 10 + (5 - (H.h + d - 1 < 0 ? H.h + d - 1 : 0)) / 10) d++;
                faint_t = T; faint_n = d - 1 < gap ? d - 1 : gap; faint_w = T - gap; /* since the screen before, at the earliest */
                continue;
            }
            if (seqc(k, "sleep")) { sleep_t = jv_i(jv_get(o, "pt"), T); continue; } /* asleep from the screen before, at the latest */
            if (seqc(k, "wake")) {
                if (frz_t != NONE && frz_e == NONE) frz_e = ev_turn(o);
                int64_t d = 0;
                if (faint_t != NONE) d = T - faint_t > faint_n ? T - faint_t : faint_n, una_n = 0; /* a faint shown at --More-- shows its end */
                else if (una_t != NONE && T > una_t && T - una_t + una_n <= 10) d = T - una_t; /* the rest of a knock-out (eat.c rottenfood: at most 10 turns) */
                else if (sleep_t != NONE && T > sleep_t) d = T - sleep_t, una_n = 0; /* asleep (timeout.c fall_asleep) */
                if (d > 0 && d < 200 && !sp.slow) { /* zap.c: a sleep ray's d(6, 25) at the most */
                    int64_t s0 = (d + una_n + 1) / 10 - (una_n + 1) / 10;
                    H.h += d - s0;
                    un_turns(&H, d, s0, faint_t != NONE && faint_w != NONE ? T - faint_w : d);
                }
                una_t = faint_t = sleep_t = NONE;
                continue;
            }
            S what = get_s(o, "what");
            int let = (int) jv_i(jv_get(o, "let"), 0), partial = jv_truth(jv_get(o, "partial"));
            int64_t pf = jv_i(jv_get(o, "pf"), NONE), t0 = jv_i(jv_get(o, "t0"), NONE);
            if (seqc(k, "mealitem")) { /* the pack later showed what the sitting took */
                if (pf == NONE || sit->pf != pf) continue;
                if (sit->named) { if (!sit->p.let) sit->p.let = let; continue; }
                sit->let = let; sit->partial |= partial && !sit->sure; /* the pack shows it bitten since, not before */
                int64_t pv = sit->prov; /* the bite an unnamed rotten one was taken to give, from its row on */
                if (what.p && what.n && !sit->ended) sit_start(&H, what, T);
                for (int64_t j = sit->i0, r = pv, gp = 0; sit->named && j < i; j++) { /* the rows since it began: its bites by then, less the status's raises */
                    Meal m = sit->p0.m;
                    int64_t k0 = (rowT[j] - sit->t0) * H.mv / 12;
                    r += up[j];
                    int64_t g = meal_bites(&m, 1, (int) (k0 < 1 ? 1 : k0)) - r;
                    out[j].nutrition += g; out[j].lo += g; out[j].hi += g;
                    dlo[j] += g - gp; dhi[j] += g - gp; gp = g;
                    if (j == i - 1) bprev += g;
                }
                continue;
            }
            if (seqc(k, "meal") && what.p && (tin_kind(what) >= 0 || has_sub(what, "spinach"))) { /* a tin's contents, at once */
                int req;
                H.h += meal_value(a, what, race, &req); last_meal = end_t = T; /* the status shown may still be the one before it */
                continue;
            }
            if (pf == NONE || sit->pf != pf) { /* another sitting */
                if ((sit->prov || sit->prov_id) && !sit->named) sit_unprov(&H, 1);
                sit_close(&H);
                *sit = (Sitting){.pf = pf, .t0 = t0 != NONE ? t0 : T, .tb = NONE, .rot = jv_truth(jv_get(o, "rot")), .res = (int) jv_i(jv_get(o, "res"), 0),
                                 .partial = partial && !jv_truth(jv_get(o, "whole")), .guess = jv_truth(jv_get(o, "guess")), .let = let, .i0 = i < n ? i : n - 1};
                for (int j = (i < n ? i : n) - 1; pf != NONE && j >= 0 && at[j].s == s && at[j].f > pf; j--) sit->clup += uon[j] ? 0 : up[j]; /* the
                                                                                   status's raises on the screens since its prompt were its bites */
            }
            int sg = 0; /* the same screen's end says the letter was a guess among items alike */
            for (int q = e + 1; !sit->named && pf != NONE && q < nm && ev_s(ev[q]) == s && ev_turn(ev[q]) <= T && ev_f(ev[q]) <= F; q++) {
                if (jv_i(jv_get(ev[q], "pf"), NONE) != pf) continue;
                if (seqc(get_s(ev[q], "k"), "meal")) sg |= jv_truth(jv_get(ev[q], "guess"));
                if (seqc(get_s(ev[q], "k"), "mealitem")) { /* the same screen's pack names it */
                    if (!let) let = (int) jv_i(jv_get(ev[q], "let"), 0);
                    partial |= jv_truth(jv_get(ev[q], "partial"));
                    if (!what.p || !what.n) what = get_s(ev[q], "what");
                }
            }
            if (seqc(k, "bite")) { /* the meal begins (or begins again): the first bite now, one a move after */
                if (sit->named || sit->ended) continue;
                if (sit->tb == NONE) sit->tb = T;
                if (let) sit->let = let;
                sit->sure |= jv_truth(jv_get(o, "whole")); /* eat.c doeat: fprefx only when not already partly eaten */
                sit->partial |= partial && !sit->sure; sit->guess |= jv_truth(jv_get(o, "guess")) || sg;
                sit_start(&H, what, T);
                if (!sit->named && !sit->prov && !sit->prov_id && sit->rot && !sit->res) sit_prov(&H, jv_get(o, "cands"));
                if (!sit->named) sit->cands = jv_get(o, "cands");
                last_meal = T; /* a meal, named or not */
                continue;
            }
            /* the meal's end */
            if (sit->ended) continue;
            int ko = jv_truth(jv_get(o, "ko"));
            if (ko && (sit->prov || sit->prov_id)) sit_unprov(&H, 0); /* knocked out: no bite at all */
            if (ko && T >= sit->t0 && T - sit->t0 <= 10) { /* Unaware from the bite to here, or to "You are conscious again." */
                una_t = T; una_n = T - sit->t0;
                if (!sp.slow) H.h += una_n - (una_n + 1) / 10, un_turns(&H, una_n, (una_n + 1) / 10, una_n);
            }
            if (!sit->named) { /* its first bite had no message that named it */
                if (let) sit->let = let;
                sit->partial |= partial && !sit->sure; sit->guess |= jv_truth(jv_get(o, "guess"));
                sit_start(&H, what, T);
                if (!sit->named) { if (ko) rot_cands(&H, sit->cands); sit->ended = ko; last_meal = T; continue; }
            }
            sit->guess |= jv_truth(jv_get(o, "guess"));
            H.held = jv_truth(jv_get(o, "held")); H.lag = sit->tb != NONE && T > sit->tb ? T - sit->tb : 1;
            H.moved = (int) jv_i(jv_get(o, "moved"), 0);
            H.frz = frz_t != NONE && frz_f > sit->pf && frz_t < T ? (int) ((frz_e != NONE && frz_e < T ? frz_e : T + H.held) - frz_t) : -1;
            sit_end(&H, jv_truth(jv_get(o, "done")), ko, T + H.held - sit->t0, let, lo, INT64_MAX); /* the status shown may still be the meal's first */
            H.held = H.moved = 0; H.frz = -1;
            end_t = T;
            last_meal = T;
        }
        /* the status line anchors the count. Weak or worse, then Not hungry within a few turns of a prayer with no meal between:
           the prayer fixed hunger and its message was not seen (an agent's ESC at --More-- drops it) */
        if (was.p && (seqc(was, "Weak") || seqc(was, "Fainting") || seqc(was, "Fainted")) && (!word.p || !word.n || seqc(word, "Satiated"))
            && prayed != NONE && T - prayed <= 6 && (stomach == NONE || stomach < prayed) && (last_meal == NONE || last_meal < prayed))
            H.h = 900, H.un.on = 0, reset = 1, sit->mup = 0;
        while (H.h < lo && sit->on && sit->named && !sit->ended && sit_bite(&H)) ; /* a meal under way ran ahead of the moves counted (a Fast hero's) */
        int64_t h0 = H.h;
        int mid = sit->pf != NONE && !sit->ended && (sit->on || !sit->named || T - sit->t0 <= sit->p.m.req + 1);
        if (mid || T == end_t)
            hi = INT64_MAX; /* mid-meal and on the turn it ends the status shown may lag: eat.c newuhs holds it while eating */
        if (H.h < lo) H.h = lo;
        if (H.h > hi) H.h = hi;
        int unnamed = mid || (sit->pf != NONE && !sit->ended && (sit->guess || !sit->let)); /* the meal's bites are not all in the count yet,
                                                                                   or are another item's for all the screen says */
        if (unnamed && H.h > h0 && !H.un.on) { if (sit->named) sit->mup += H.h - h0; else sit->clup += H.h - h0; } /* its end gives them */
        if (i < n) up[i] = H.h > h0 ? H.h - h0 : 0, rowT[i] = T, uon[i] = H.un.on; /* with draws open the raise is theirs */
        Unsure *u = &H.un;
        int64_t flo = H.h, fhi = H.h;
        if (u->on && i < n) { /* the classes the status still allows, the count by the outcome taken or the class most outcomes are in */
            for (int e = 0; e < u->ne; e++) if (u->e[e].i0 < 0) u->e[e].i0 = i;
            u->cl += H.h - h0;
            int64_t xs = H.h - u->cl, dl = INT64_MAX, dh = INT64_MIN;
            int k = 0, best = -1, bweak = 0, anys = 0;
            int64_t boff = 0, bsc = 0;
            flo = INT64_MAX, fhi = INT64_MIN;
            for (int a = 0; a < u->nh; a++) {
                Hyp x = u->h[a];
                int64_t ch = 0;
                int taken = 1;
                for (int e = 0; e < u->ne; e++) ch += u->e[e].d[x.c[e]], taken &= x.c[e] == u->e[e].tk;
                if (!unnamed && xs + ch + x.slo < lo) x.slo = lo - xs - ch;
                if (hi != INT64_MAX && xs + ch + x.shi > hi) x.shi = hi - xs - ch;
                if (x.slo > x.shi) continue;
                if (xs + ch + x.slo < flo) flo = xs + ch + x.slo;
                if (xs + ch + x.shi > fhi) fhi = xs + ch + x.shi;
                if (x.dlo < dl) dl = x.dlo;
                if (x.dhi > dh) dh = x.dhi;
                int64_t off = ch + (x.slo > 0 ? x.slo : x.shi < 0 ? x.shi : 0), sc = taken && x.slo <= 0 && x.shi >= 0 ? INT64_MAX : x.n; /* the outcome taken, while it holds */
                if (best < 0 || x.weak < bweak || (x.weak == bweak && (sc > bsc || (sc == bsc && llabs(off) < llabs(boff)))))
                    best = k, bsc = sc, boff = off, bweak = x.weak; /* the outcomes kept for the bounds only, last */
                anys |= !x.weak;
                x.dlo = x.dhi = 0;
                u->h[k++] = x;
            }
            u->nh = k;
            if (!k) u->on = 0, flo = fhi = bprev = H.h, sit->prov_id = 0; /* none: what the screen left untold is not all here */
            else {
                dlo[i] = xs - bprev + dl, dhi[i] = xs - bprev + dh, dun[i] = reset;
                H.h = xs + boff; u->cl = boff;
                for (int e = 0; e < u->ne; e++) { /* a stopped meal's piece by the bites all classes it was in agree on */
                    UEv *v = &u->e[e];
                    int b = -1, agree = 1;
                    for (int a = 0; a < k; a++) if (v->kk[u->h[a].c[e]] && (!anys || !u->h[a].weak)) agree &= b < 0 || u->h[a].c[e] == b, b = u->h[a].c[e];
                    int all = b >= 0, chain = 0;
                    for (int a = 0; a < k && all; a++) all = u->h[a].c[e] == b;
                    for (int e2 = 0; e2 < u->ne; e2++) chain |= e2 != e && v->id && u->e[e2].cid == v->id; /* an earlier stop of the meal open too:
                                                                                   its piece waits for the meal's next sitting */
                    for (int q = 0; all && !chain && v->id && q < H.npart; q++) if (H.part[q].id == v->id) H.part[q].bts = 0; /* every class: the bites are known */
                    if (b < 0 || !agree || !v->d[b] || chain) continue;
                    Meal m = v->p0.m;
                    int g = meal_bites(&m, 1, v->kk[b]);
                    for (int j = v->i0; j < i; j++)
                        for (int q = 0; v->id && q < out[j].neat; q++) if (out[j].eat[q].id == v->id) out[j].eat[q].left = m.left;
                    for (int q = 0; v->id && q < H.npart; q++)
                        if (H.part[q].id == v->id) H.part[q].m = m, H.part[q].credited = v->p0.credited + g, H.part[q].agd = v->p0.agd + (int) v->d[b], v->pk = b;
                }
                if (flo == fhi) { /* one count left: the draws are settled into it */
                    for (int e = 0; e < u->ne; e++) if (sit->prov_id && u->e[e].id == sit->prov_id) sit->prov += u->e[e].d[u->h[0].c[e]];
                    u->on = 0; sit->prov_id = 0;
                }
                bprev = u->on ? xs : H.h;
            }
        } else if (i < n) {
            dlo[i] = dhi[i] = h0 - bprev, dun[i] = reset || H.h != h0;
            bprev = H.h;
        }
        if (jv_get(row, "inv")) part_sync(&H, inv);
        H.inv = inv;
        if (i < n) { /* the stopped meals and the one under way: what is left on each partly eaten item */
            int under = sit->on && sit->named && !sit->ended;
            Jv *ll = jv_get(row, "ll");
            if (ll && jv_isint(ll) && ll->i >= H.gw_t) H.gw = 0; /* a listing since shows which of them are whole */
            if (ll && jv_isint(ll) && ll->i >= H.rw_t) H.rw = 0;
            out[i] = (HungerAt){1, H.h, flo, fhi, 0, H.npart + under ? aalloc(o, (H.npart + under) * sizeof(Eaten)) : NULL, H.gw};
            Piece up = sit->p;
            if (under) sit_rot(sit, &up, 0, 0);
            uint64_t pl = 0; /* the letters a piece is at */
            for (int q = 0; q < H.npart + under; q++) { int b = letbit(q < H.npart ? H.part[q].let : up.let); if (b >= 0) pl |= 1ull << b; }
            for (int pass = 0; pass < 2; pass++) /* those with a letter first: one with none goes to any item of its name */
                for (int q = 0; q < H.npart + under; q++) {
                    Piece *p = q < H.npart ? &H.part[q] : &up;
                    if (p->let == '@' || (p->let == 0) != pass) continue; /* not one left on a floor */
                    out[i].eat[out[i].neat++] = (Eaten){sdup(o, p->base), p->let, p->m.left, p->id};
                    int b = letbit(p->let);
                    if (b < 0) continue;
                    if (p->unk || p->idg || p->bts || p->hv) out[i].umask |= 1ull << b;
                    int rot = p->rot, rks = piece_rks(&H, p), gs = 0;
                    for (int pass2 = 0; pass2 < 2; pass2++) /* which item one of its name is was a guess: any of them may be any other */
                        for (int x = 0; x < H.npart + under; x++) {
                            Piece *y = x < H.npart ? &H.part[x] : &up;
                            if (y->let == '@' || !seq(y->base, p->base)) continue;
                            if (!pass2) gs |= y->idg || y->unk;
                            else if (gs && y != p) rot = y->rot != rot ? 2 : rot, rks = rks && piece_rks(&H, y) ? rks | piece_rks(&H, y) : 0;
                        }
                    for (int x = 0; gs && x < 52; x++) if (H.npb[x].p && !(pl >> x & 1) && seq(H.npb[x], p->base)) rot = 2, rks = rks && H.npk[x] ? rks | H.npk[x] : 0;
                    put_marks(&out[i], H.inv, b, rot, rks);
                }
            for (int b = 0; b < 52; b++) {
                if (H.npb[b].p && !(pl >> b & 1)) put_marks(&out[i], H.inv, b, 2, H.npk[b]); /* no piece: its meals not known */
                else if (H.rw >> b & 1) put_marks(&out[i], H.inv, b, 2, 0);
            }
        }
    }
    for (int j = n - 1; j > 0; j--) { /* the bounds back from each row through what the count may have moved by into it */
        if (dun[j]) continue;
        int64_t l = out[j].lo - dhi[j], h = out[j].hi - dlo[j];
        if (l < out[j - 1].lo) l = out[j - 1].lo;
        if (h > out[j - 1].hi) h = out[j - 1].hi;
        if (l <= h) out[j - 1].lo = l, out[j - 1].hi = h;
    }
    for (int j = 0; j < n; j++) { /* the count within its bounds, and the status its row shows where they allow it */
        int64_t l = out[j].lo, h = out[j].hi;
        if (out[j].ok && slo[j] <= h && shi[j] >= l) l = l > slo[j] ? l : slo[j], h = h < shi[j] ? h : shi[j];
        out[j].nutrition = out[j].nutrition < l ? l : out[j].nutrition > h ? h : out[j].nutrition;
    }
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
int mon_sym(S name) { const MonClass *m = mon(name); return m ? m->sym : 0; }
/* a species that cannot growl (MS_SILENT) and is made peaceful or hostile by makemon.c peace_minded's odds, not always one or
   the other: a coaligned hero's attack on one says nothing of which it was */
int mon_quiet(S name) {
    const MonDiff *d = name.p && name.n ? diff_of(name) : NULL;
    return d && d->sound == 0 && !d->hostile && !d->peaceful && d->align != -128;
}

typedef struct { int64_t s, turn; int cls, sym; S name; const MonClass *mon; } GenoEv;  /* sym: the class a prompt's answer names */
struct Geno { GenoEv *v; int n; };

/* read.c do_class_genocide: name_to_monclass takes a class symbol, else a monster's name gives its class; the class is
   wiped only when some of it can be (G_GENO), else the prompt is asked again */
static int geno_sym(Arena *a, S ans) {
    int sym = 0;
    if (ans.n == 1) sym = ans.p[0];
    else if (ans.n > 1) { const MonClass *m = mon(species(a, ans)); sym = m ? m->sym : 0; }
    for (int j = 0; sym && j < NMON; j++) if (MON_CLASS[j].sym == sym && MON_CLASS[j].geno) return sym;
    return 0;
}

Geno *lg_geno(Arena *a, Jv *obs) {
    Geno *g = aalloc(a, sizeof *g);
    g->n = 0;
    g->v = aalloc(a, ((obs && obs->t == J_ARR ? obs->n : 0) + 1) * sizeof *g->v);
    for (int i = 0; obs && obs->t == J_ARR && i < obs->n; i++) {
        Jv *o = obs->v[i];
        S k = get_s(o, "k");
        int cls = seqc(k, "geno_class");
        if (!cls && !seqc(k, "geno")) continue;
        int64_t s = jv_i(jv_get(o, "s"), 0), turn = jv_i(jv_get(o, "turn"), 0);
        GenoEv *e = &g->v[g->n++];
        /* the same prompt again (an answer edited, or asked again after one that wiped nothing): its last answer */
        if (cls && g->n > 1 && e[-1].cls && e[-1].s == s && e[-1].turn == turn) e = &g->v[--g->n - 1];
        e->s = s; e->turn = turn;
        e->cls = cls;
        e->name = cls ? S0 : species(a, get_s(o, "what"));
        e->mon = cls ? NULL : mon(e->name);
        e->sym = cls ? geno_sym(a, strip(get_s(o, "what"))) : 0;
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
        if (e->cls) { asked = !e->sym; as = e->s; at_ = e->turn; sym = 0; }
        const MonClass *c = e->mon;
        int whole = e->cls && e->sym, wsym = e->sym;
        if (c && asked && as == e->s && 0 <= e->turn - at_ && e->turn - at_ <= 1) {  /* an answer not read: the first wiped line's class */
            if (!sym) sym = c->sym;
            if (c->sym == sym) whole = 1, wsym = sym;
        }
        if (e->cls && !whole) continue;
        if (whole) {
            for (int j = 0; j < NMON; j++) {
                if (MON_CLASS[j].sym != wsym || !MON_CLASS[j].geno) continue;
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

