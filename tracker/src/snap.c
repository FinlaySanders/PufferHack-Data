/* snap.h */
#include <zlib.h>
#include "snap.h"
#include "doname.h"
#include "ledger.h"
#include "rx.h"

static const char *const STATS[] = {"st", "st_raw", "dx", "co", "in", "wi", "ch", "align", "hp", "hpmax", "pw", "pwmax", "ac", "xl", "hd",
    "exp", "gold", "depth", "dungeon", "hunger", "enc", "conds", "loc", "home", "branch", "special", "lv"};
static const int64_t TURNS[] = {1000, 2000, 5000, 10000, 20000, 30000, 50000, 100000};
#define BAG_MIS 20  /* health(): a bag's shown count may differ from the tracked list by this % of the stacks shown */
#define PIOUS 20    /* pray.c: the highest record the game tests for (crowning, the quest's entry) */
#define MISJUDGED 13 /* makemon.c set_malign: a weakly aligned species killed as a hostile (+3) that was born peaceful (-9, and the first blow's -1) */

/* ---------------------------------------------------------------- a cache by text */

typedef struct { S k; void *v; } Ent;
typedef struct { Ent *t; int cap, n; } Map;

static uint64_t hsh(S s) { uint64_t h = 1469598103934665603ULL; for (int i = 0; i < s.n; i++) h = (h ^ s.p[i]) * 1099511628211ULL; return h; }
static void **mget(Arena *a, Map *m, S k, int *found) {
    if (m->n * 2 >= m->cap) {
        Ent *old = m->t;
        int oc = m->cap;
        m->cap = oc ? oc * 2 : 1024;
        m->t = calloc(m->cap, sizeof *m->t);
        m->n = 0;
        for (int i = 0; i < oc; i++)
            if (old[i].k.p) { int f; *mget(a, m, old[i].k, &f) = old[i].v; }
        free(old);
    }
    uint64_t i = hsh(k) & (m->cap - 1);
    while (m->t[i].k.p && !seq(m->t[i].k, k)) i = (i + 1) & (m->cap - 1);
    *found = m->t[i].k.p != NULL;
    if (!*found) { m->t[i].k = (S){k.p ? sdup(a, k).p : (const uint8_t *)"", k.n}; if (!m->t[i].k.p) m->t[i].k.p = (const uint8_t *)""; m->n++; }
    return &m->t[i].v;
}

static void *mfind(const Map *m, S k, int *found) {  /* lookup only */
    *found = 0;
    if (!m->cap) return NULL;
    uint64_t i = hsh(k) & (m->cap - 1);
    while (m->t[i].k.p) {
        if (seq(m->t[i].k, k)) { *found = 1; return m->t[i].v; }
        i = (i + 1) & (m->cap - 1);
    }
    return NULL;
}
static int64_t imax0(int64_t x) { return x > 0 ? x : 0; }
static int64_t newuexp(int64_t lev) { return lev < 1 ? 0 : lev < 10 ? 10LL << lev : lev < 20 ? 10000LL << (lev - 10) : 10000000LL * (lev - 19); }  /* exper.c */

typedef struct { Arena *a, *o; Map canon, cin, pp, cands, label, ikey; int priest; } Ctx;  /* a: the game's caches; o: the step's output */

/* ---------------------------------------------------------------- items */

static Jv *prefix_of(Arena *a, const Name *d) {
    Buf b = {0};
    #define W(s) (b.n ? bput(&b, " ", 1) : (void)0, bs(&b, s))
    if (d->greased) W("greased");
    if (d->poisoned) W("poisoned");
    static const char *const DEG[] = {"", "very ", "thoroughly "};
    if (d->eros1 != NONE && d->eros1) { char t[64]; snprintf(t, sizeof t, "%s%.*s", DEG[(d->eros1 < 3 ? d->eros1 : 3) - 1], d->eros1_word.n, d->eros1_word.p); W(t); }
    if (d->eros2 != NONE && d->eros2) { char t[64]; snprintf(t, sizeof t, "%s%.*s", DEG[(d->eros2 < 3 ? d->eros2 : 3) - 1], d->eros2_word.n, d->eros2_word.p); W(t); }
    if (d->proof.p && d->proof.n) { Buf x = {0}; bput(&x, (const char *)d->proof.p, d->proof.n); bput(&x, "", 1); W(x.p); free(x.p); }
    if (d->diluted) W("diluted");
    if (d->partly_eaten) W("partly eaten"); /* ph_build: half the nutrition eaten, the weight with it */
    #undef W
    Jv *v = b.n ? jv_str(a, (S){(uint8_t *)b.p, (int)b.n}) : NULL;
    free(b.p);
    return v;
}

static S cut_base(Name *d) {  /* a call label cut at the screen edge; a T-shirt's slogan */
    S b = d->base;
    if (b.p && endsc(b, " called")) b.n -= 7;
    int k = b.p ? sfind(b, sc(" with text \""), 0) : -1;
    if (k >= 0) b.n = k;
    return b;
}

/* the type the base names: none for armour called by the player, shown by its kind's word (objnam.c xname: "helmet
   called X" is any helmet whose type is not known) */
static int64_t base_otyp(Arena *a, const Name *d) {
    static const char *const KIND[] = {"helmet", "boots", "gloves", "cloak", "shield", "armor", "pair of boots", "pair of gloves"};
    if (d->called.p && d->called.n)
        for (int i = 0; i < 8; i++) if (seqc(dn_singular(a, d->base), KIND[i])) return NONE;
    return dn_nle_otyp(a, d->base);
}

static void put_opt(Arena *a, Jv *o, const char *k, S s) { if (s.p) jv_set(a, o, k, jv_str(a, s)); }
static void put_num(Arena *a, Jv *o, const char *k, int64_t v) { if (v != NONE) jv_set(a, o, k, jv_int(a, v)); }

/* the BUC a listing implies when it shows none: "uncursed" is left out of an item whose enchantment or charges show,
   except armour and rings (objnam.c doname_base, the implicit_uncursed option; a priest sees every BUC, so the word is
   never left out for one); holy water is blessed water, unholy water cursed */
static int has_sub(S s, const char *c) { return s.p && sfind(s, sc(c), 0) >= 0; }

static S implied_buc(Arena *a, const Name *d, int priest) {
    if (d->buc.p && d->buc.n) return d->buc;
    S b = dn_singular(a, d->base);
    if (has_sub(b, "unholy water")) return sc("cursed");
    if (has_sub(b, "holy water")) return sc("blessed");
    int cls = d->base.p && d->base.n ? dn_classify(a, d->base) : 0;
    if (priest && cls && cls != '$') return sc("uncursed");
    if ((d->spe != NONE || d->charges != NONE) && cls && cls != '[' && cls != '=') return sc("uncursed");
    return (S){NULL, 0};
}

static Jv *canon_c(Ctx *x, S t) {  /* the part of canon() that depends on the text only */
    int f;
    void **slot = mget(x->a, &x->canon, t, &f);
    if (f) return *slot;
    Arena *a = x->a;
    Name d;
    dn_parse(a, t, &d);
    d.base = cut_base(&d);
    Jv *c = jv_obj(a);
    if (d.base.p && d.base.n) {
        jv_set(a, c, "base", jv_str(a, dn_base_key(a, &d).base));
        put_num(a, c, "otyp", base_otyp(a, &d));
    }
    put_opt(a, c, "buc", implied_buc(a, &d, x->priest));
    put_num(a, c, "spe", d.spe);
    put_num(a, c, "chg", d.charges);
    put_opt(a, c, "named", d.named);
    put_opt(a, c, "called", d.called);
    Jv *p = prefix_of(a, &d);
    if (p) jv_set(a, c, "pre", p);
    *slot = c;
    return c;
}

static Jv *canon_in(Ctx *x, S t, Jv *inside) {
    int f;
    void **slot = mget(x->a, &x->cin, t, &f);
    Arena *a = x->a;
    Jv *c;
    if (f) c = *slot;
    else {
        Name d;
        dn_parse(a, t, &d);
        c = jv_obj(a);
        int has = d.base.p && d.base.n;
        int cls = has ? dn_classify(a, d.base) : 0;
        if (cls) { char ch[2] = {(char)cls, 0}; jv_set(a, c, "cls", jv_strc(a, ch)); }
        jv_set(a, c, "q", jv_int(a, d.quan));
        if (has) jv_set(a, c, "base", jv_str(a, dn_base_key(a, &d).base));
        if (has) put_num(a, c, "otyp", base_otyp(a, &d));
        put_opt(a, c, "buc", implied_buc(a, &d, x->priest));
        put_num(a, c, "spe", d.spe);
        put_num(a, c, "chg", d.charges);
        put_opt(a, c, "named", d.named);
        put_opt(a, c, "called", d.called);
        Jv *p = prefix_of(a, &d);
        if (p) jv_set(a, c, "pre", p);
        *slot = c;
    }
    if (!inside) return c;
    Jv *lst = inside->t == J_ARR ? inside : jv_get(inside, "in"), *nest = inside->t == J_OBJ ? jv_get(inside, "nest") : NULL;
    if (!lst || lst->t != J_ARR) return c;
    Arena *ao = x->o;
    Jv *o = jv_copy(ao, c), *in = jv_arr(ao);
    for (int i = 0; i < lst->n; i++) {
        Jv *deeper = NULL;  /* a container inside this one, with its own list */
        for (int q = 0; nest && nest->t == J_OBJ && q < nest->n; q++) if (toint(nest->k[q]) == i) deeper = nest->v[q];
        jv_push(ao, in, canon_in(x, jv_s(lst->v[i]), deeper));
    }
    jv_set(ao, o, "in", in);
    return o;
}

static Jv *canon(Ctx *x, Jv *it) {
    Arena *a = x->o;
    Jv *out = jv_obj(a), *v;
    jv_set(a, out, "l", jv_get(it, "l") ? jv_get(it, "l") : &JNULL);
    jv_set(a, out, "cls", jv_get(it, "c") ? jv_get(it, "c") : &JNULL);
    jv_set(a, out, "q", jv_get(it, "q") ? jv_get(it, "q") : &JNULL);
    S t = jv_s(jv_get(it, "t"));
    if (t.p && t.n) {
        Jv *c = canon_c(x, t);
        for (int i = 0; i < c->n; i++) jv_setS(a, out, c->k[i], c->v[i]);
    }
    if (jv_truth(v = jv_get(it, "w"))) jv_set(a, out, "worn", v);
    static const char *const KEEP[] = {"k", "ul", "ub", "ut", "ue", "ur", "uq", "uc", "ug", "qu", "id", "cut", "rk", "idd", "load"};
    for (int i = 0; i < (int)(sizeof KEEP / sizeof *KEEP); i++) if (jv_truth(v = jv_get(it, KEEP[i]))) jv_set(a, out, KEEP[i], v);
    if (jv_truth(v = jv_get(it, "ua"))) jv_set(a, out, "u", v);  /* every field in doubt (the timeline's u is any doubt) */
    Jv *in = jv_get(it, "in");
    if (in && in->t != J_NULL) {
        jv_set(a, out, "n_in", jv_int(a, in->n));
        Jv *nest = jv_get(it, "nest"), *lst = jv_arr(a);
        for (int j = 0; j < in->n; j++) {
            Jv *inside = NULL;
            for (int q = 0; nest && nest->t == J_OBJ && q < nest->n; q++)
                if (toint(nest->k[q]) == j) inside = nest->v[q];
            jv_push(a, lst, canon_in(x, jv_s(in->v[j]), inside && (inside->t == J_ARR || inside->t == J_OBJ) ? inside : NULL));
        }
        jv_set(a, out, "in", lst);
        if (jv_truth(jv_get(it, "in_partial"))) jv_set(a, out, "in_partial", jv_int(a, 1));
    }
    if (jv_truth(v = jv_get(it, "in_seen"))) jv_set(a, out, "in_seen", v);
    return out;
}

typedef struct { S base, called; const Obj *x; int cls; } PP;

static PP *pp(Ctx *x, S t) {
    int f;
    void **slot = mget(x->a, &x->pp, t, &f);
    if (f) return *slot;
    Arena *a = x->a;
    PP *r = aalloc(a, sizeof *r);
    memset(r, 0, sizeof *r);
    Name d;
    dn_parse(a, t, &d);
    S b = d.base.p && d.base.n ? dn_base_key(a, &d).base : (S){NULL, 0};
    if (b.p && b.n) {
        r->base = b;
        r->called = d.called;
        r->x = dn_obj_lookup(a, r->base);
        r->cls = dn_classify(a, r->base);
    }
    *slot = r;
    return r;
}

/* ---------------------------------------------------------------- what an unidentified item can be */

typedef struct { const Obj **v; int n; } Cands;

static Cands *cands(Ctx *x, S base) {
    int f;
    void **slot = mget(x->a, &x->cands, base, &f);
    if (f) return *slot;
    Arena *a = x->a;
    Cands *c = aalloc(a, sizeof *c);
    c->v = aalloc(a, 600 * sizeof *c->v);
    c->n = 0;
    static const char *const GEN[][2] = {{"wand", "/"}, {"ring", "="}, {"potion", "!"}, {"scroll", "?"}, {"spellbook", "+"}, {"amulet", "\""}};
    static const char *const ARM[][2] = {{"pair of boots", "boots"}, {"pair of gloves", "gloves"}, {"cloak", "cloak"}, {"helmet", "helm"},
                                        {"shield", "shield"}, {"armor", "suit"}};
    int g = -1, ar = -1;
    for (int i = 0; i < 6; i++) { if (seqc(base, GEN[i][0])) g = i; if (seqc(base, ARM[i][0])) ar = i; }
    if (g >= 0 || ar >= 0 || seqc(base, "stone") || seqc(base, "gem")) {
        for (int i = 0; ; i++) {
            const Obj *o = dn_by_index(i);
            if (!o) break;
            int named = o->name && *o->name;
            if (g >= 0) { if (o->cls == GEN[g][1][0] && named) c->v[c->n++] = o; }
            else if (ar >= 0) { if (o->cls == '[' && o->armcat && !strcmp(o->armcat, ARM[ar][1])) c->v[c->n++] = o; }
            else if (o->cls == '*' && named && ((o->desc && !strcmp(o->desc, "gray")) == seqc(base, "stone")) && strcmp(o->name, "rock")) c->v[c->n++] = o;
        }
    } else c->n = dn_types_for(a, base, c->v, 600);
    if (c->n > 600) c->n = 600;
    *slot = c;
    return c;
}

static S lowered(Arena *a, const char *c) {
    int n = (int)strlen(c);
    uint8_t *p = aalloc(a, n + 1);
    for (int i = 0; i < n; i++) p[i] = c[i] >= 'A' && c[i] <= 'Z' ? c[i] + 32 : c[i];
    return (S){p, n};
}

static S kind_cut(Arena *a, S n) {  /* the name without the kind words that end it */
    static const char *const TAILS[] = {"lamp", "whistle", "boots", "gloves", "horn", "harp", "flute", "drum", "candle", "sack", "cloak", "helmet"};
    int start = 0, end = n.n;
    int w = 0;
    while (w < n.n && (IS_WORD[n.p[w]] || n.p[w] == '-')) w++;
    if (w > 0 && at(n, w, " of ")) start = w + 4;
    int cut = 0;
    for (int i = 0; i < 12 && !cut; i++) {
        int L = (int)strlen(TAILS[i]);
        if (n.n - L - 1 >= start && n.p[n.n - L - 1] == ' ' && at(n, n.n - L, TAILS[i])) { end = n.n - L - 1; cut = 1; }
    }
    if (!cut && n.n >= 9 && at(n, n.n - 5, "stone") && n.n - 5 >= start) {
        int ok = 1;
        for (int i = n.n - 9; i < n.n - 5; i++) if (!IS_WORD[n.p[i]]) ok = 0;
        if (ok) end = n.n - 5;
    }
    S r = sub(n, start, end < start ? start : end);
    (void)a;
    return strip(r);
}

typedef struct { S v[4]; int n; } Names;

static void names_of(Ctx *x, const Obj *o, Names *ns) {
    Arena *a = x->a;
    ns->n = 0;
    S base[2] = {lowered(a, o->name), lowered(a, o->full ? o->full : o->name)};
    #define ADD(s) do { S s_ = (s); int d_ = 0; for (int q = 0; q < ns->n; q++) if (seq(ns->v[q], s_)) d_ = 1; if (!d_ && s_.n) ns->v[ns->n++] = s_; } while (0)
    ADD(base[0]); ADD(base[1]);
    ADD(kind_cut(a, base[0])); ADD(kind_cut(a, base[1]));
    #undef ADD
}

typedef struct { int ok; S name; int64_t otyp; } Ident;

static Ident label_type_(Ctx *x, S base, S called);

static S pair_key(Arena *a, S x, S y) { return scat3(a, x.p ? x : S0, sc("\x01"), y.p ? y : S0); }

static Ident label_type(Ctx *x, S base, S called) {
    Ident none = {0};
    if (!called.p || !called.n) return none;
    int f;
    S k = pair_key(x->o, base, called);
    void **slot = mget(x->a, &x->label, k, &f);
    if (!f) { Ident *v = aalloc(x->a, sizeof *v); *v = label_type_(x, base, called); *slot = v; }
    return *(Ident *)*slot;
}

static Ident label_type_(Ctx *x, S base, S called) {
    Ident none = {0};
    Arena *a = x->a;
    Cands *cs = cands(x, base);
    uint8_t *lp = aalloc(a, called.n + 1);
    for (int i = 0; i < called.n; i++) lp[i] = called.p[i] >= 'A' && called.p[i] <= 'Z' ? called.p[i] + 32 : called.p[i];
    S lab = strip((S){lp, called.n});
    Cap c;
    if (cs->n < 2 || rx_search(&RX_snap_HEDGE, lab, 0, &c)) return none;
    uint8_t *q = aalloc(a, lab.n + 1);
    int k = 0;
    for (int i = 0; i < lab.n; i++) if ((lab.p[i] >= 'a' && lab.p[i] <= 'z') || lab.p[i] == ' ') q[k++] = lab.p[i];
    lab = strip((S){q, k});
    if (lab.n < 2) return none;
    Names *ns = aalloc(a, cs->n * sizeof *ns);
    for (int i = 0; i < cs->n; i++) names_of(x, cs->v[i], &ns[i]);
    const Obj *hit = NULL;
    int nh = 0;
    for (int i = 0; i < cs->n; i++) for (int j = 0; j < ns[i].n; j++) if (seq(ns[i].v[j], lab)) { if (!nh) hit = cs->v[i]; nh++; break; }
    if (!nh && lab.n >= 4) {
        for (int i = 0; i < cs->n; i++)
            for (int j = 0; j < ns[i].n; j++) {
                S n = ns[i].v[j];
                int m = 0, lim = n.n < lab.n ? n.n : lab.n;
                while (m < lim && n.p[m] == lab.p[m]) m++;
                int mx = n.n > lab.n ? n.n : lab.n;
                if (m == lab.n || (m >= 5 && m >= 0.75 * mx)) { if (!nh) hit = cs->v[i]; nh++; break; }
            }
    }
    if (!nh && sfind(lab, sc(" "), 0) < 0 && lab.n <= 5) {
        for (int i = 0; i < cs->n; i++)
            for (int j = 0; j < ns[i].n; j++) {
                S n = ns[i].v[j];
                if (sfind(n, sc(" "), 0) < 0) continue;
                uint8_t ini[64];
                int m = 0;
                for (int p = 0; p < n.n && m < 63; p++) if (n.p[p] != ' ' && (p == 0 || n.p[p - 1] == ' ')) ini[m++] = n.p[p];
                if (seq((S){ini, m}, lab)) { if (!nh) hit = cs->v[i]; nh++; break; }
            }
    }
    if (nh != 1) return none;
    return (Ident){1, sc(hit->full ? hit->full : hit->name), hit->nle_otyp};
}

static S ikey_(Ctx *x, S base, S called);

static S ikey(Ctx *x, S base, S called) {  /* NULL p: none */
    if (called.p && called.n) return scat3(x->a, scat(x->a, sc("called:"), base), sc(":"), called);
    if (!base.p || !base.n) return (S){NULL, 0};
    int f;
    void **slot = mget(x->a, &x->ikey, base, &f);
    if (!f) { S *v = aalloc(x->a, sizeof *v); *v = ikey_(x, base, called); *slot = v; }
    return *(S *)*slot;
}

static S ikey_(Ctx *x, S base, S called) {
    Arena *a = x->a;
    (void)called;
    const Obj *ts[600];
    int n = dn_types_for(a, base, ts, 600);
    if (n <= 1) return (S){NULL, 0};
    for (int i = 0; i < n && i < 600; i++) if (ts[i]->shuffle == NONE) return (S){NULL, 0};
    return base;
}

static int is_named(Arena *a, S base, const Obj *x) {
    if (!x) return 0;
    S b = dn_singular(a, base);
    int c = dn_desc_types(b);
    return !(c == 1 && !dn_by_name(b));
}

/* ---------------------------------------------------------------- identities */

typedef struct { int set, cls, named, j; Ident id; const Obj *x; } Slot;
typedef struct { uint8_t l; Ident id; } Got;
typedef struct { Got *v; int n; } Row;
typedef struct { S key; Ident *ids; int n, cap; } Vote;

static int ident_eq(Ident a, Ident b) { return a.ok == b.ok && seq(a.name, b.name) && a.otyp == b.otyp; }

typedef struct { Row *obj; int n; Map keys; Ident *keyv; int nk; } Ids;

static Ident *keys_get(Ids *I, S k) {
    if (!k.p) return NULL;
    int f;
    return mfind(&I->keys, k, &f);
}

static void identities(Ctx *x, Jv *rows, Jv *final, Jv *disco, Ids *I) {
    Arena *a = x->a;
    int nr = 0;
    for (int i = 0; i < rows->n; i++) if (jv_get(rows->v[i], "inv")) nr++;
    int nall = nr + (final && jv_truth(final) ? 1 : 0);
    typedef struct { uint8_t l; S t; int c; } It;
    It **inv = aalloc(a, (nall + 1) * sizeof *inv);
    int *ninv = aalloc(a, (nall + 1) * sizeof *ninv), j = 0;
    for (int i = 0; i < rows->n; i++) {
        Jv *iv = jv_get(rows->v[i], "inv");
        if (!iv) continue;
        inv[j] = aalloc(a, (iv->t == J_ARR ? iv->n : 0) * sizeof **inv + 1);
        ninv[j] = 0;
        for (int q = 0; iv->t == J_ARR && q < iv->n; q++) {
            Jv *it = iv->v[q];
            S t = jv_s(jv_get(it, "t")), l = jv_s(jv_get(it, "l")), c = jv_s(jv_get(it, "c"));
            if (!t.p || !t.n || !l.p || !l.n) continue;
            inv[j][ninv[j]++] = (It){l.p[0], t, c.p && c.n ? c.p[0] : 0};
        }
        j++;
    }
    if (nall > nr) {
        inv[nr] = aalloc(a, final->n * sizeof **inv + 1);
        ninv[nr] = 0;
        for (int q = 0; q < final->n; q++) {
            S t = jv_s(jv_get(final->v[q], "text")), l = jv_s(jv_get(final->v[q], "letter"));
            if (!t.p || !t.n || !l.p || !l.n) continue;
            inv[nr][ninv[nr]++] = (It){l.p[0], t, 0};
        }
    }
    /* the rows at which each type is first shown under its identified name, and each key's last row */
    int *first_named = aalloc(a, 4096 * sizeof *first_named);
    for (int i = 0; i < 4096; i++) first_named[i] = -1;
    Map key_last = {0};
    #define OTI(o) ((o) == NONE ? 4095 : (int)((o) & 4095))
    for (j = 0; j < nr; j++)
        for (int q = 0; q < ninv[j]; q++) {
            PP *p = pp(x, inv[j][q].t);
            if (!p->base.p) continue;
            if (!p->x) {
                S k = ikey(x, p->base, p->called);
                if (k.p) { int f; *mget(a, &key_last, k, &f) = (void *)(intptr_t)(j + 1); }
            } else if (is_named(a, p->base, p->x) && first_named[OTI(p->x->nle_otyp)] < 0) first_named[OTI(p->x->nle_otyp)] = j;
        }
    I->obj = aalloc(a, (nall + 1) * sizeof *I->obj);
    I->n = nr;
    Slot *nxt = calloc(256, sizeof *nxt), *cur = calloc(256, sizeof *cur);
    Vote *votes = NULL;
    int nv = 0, cv = 0;
    for (j = nall - 1; j >= 0; j--) {
        memset(cur, 0, 256 * sizeof *cur);
        Got *got = aalloc(a, (ninv[j] + 1) * sizeof *got);
        int ng = 0;
        for (int q = 0; q < ninv[j]; q++) {
            It *it = &inv[j][q];
            PP *p = pp(x, it->t);
            if (!p->base.p) continue;
            int c = it->c ? it->c : p->cls;
            if (p->x) {
                cur[it->l] = (Slot){1, c, 1, is_named(a, p->base, p->x) ? j : -1, (Ident){1, p->base, p->x->nle_otyp}, p->x};
                continue;
            }
            Slot *n = nxt[it->l].set ? &nxt[it->l] : NULL;
            Ident id = {0};
            if (n && n->id.ok && (!c || !n->cls || c == n->cls)) {
                Cands *ts = cands(x, p->base);
                int in = !ts->n;
                for (int t = 0; t < ts->n && !in; t++) in = ts->v[t] == n->x;
                if (in) id = n->id;
            }
            S k = ikey(x, p->base, p->called);
            if (id.ok && j < nr) {
                int fn = first_named[OTI(id.otyp)];
                if (fn >= 0 && fn <= j) id.ok = 0;
            }
            if (id.ok) {
                int kl = -1;
                if (k.p) { int f; void *v = mfind(&key_last, k, &f); kl = f ? (int)(intptr_t)v - 1 : -1; }
                if ((p->called.p && p->called.n && n->j < 0) || (k.p && 0 <= n->j && n->j < nr && kl >= n->j)) id.ok = 0;
            }
            cur[it->l] = (Slot){1, c, 0, id.ok ? n->j : -1, id, id.ok ? n->x : NULL};
            if (id.ok) {
                got[ng++] = (Got){it->l, id};
                if (k.p && n->named) {
                    int vi = -1;
                    for (int v = 0; v < nv; v++) if (seq(votes[v].key, k)) vi = v;
                    if (vi < 0) {
                        if (nv == cv) { cv = cv ? cv * 2 : 64; votes = realloc(votes, cv * sizeof *votes); }
                        votes[nv] = (Vote){sdup(a, k), NULL, 0, 0};
                        vi = nv++;
                    }
                    Vote *V = &votes[vi];
                    int have = 0;
                    for (int t = 0; t < V->n; t++) if (ident_eq(V->ids[t], id)) have = 1;
                    if (!have) {
                        if (V->n == V->cap) { V->cap = V->cap ? V->cap * 2 : 4; V->ids = realloc(V->ids, V->cap * sizeof *V->ids); }
                        V->ids[V->n++] = id;
                    }
                }
            }
        }
        I->obj[j] = (Row){got, ng};
        Slot *t = nxt; nxt = cur; cur = t;
    }
    free(nxt); free(cur);
    for (int v = 0; v < nv; v++) {
        if (votes[v].n == 1) {
            int f;
            Ident *id = aalloc(a, sizeof *id);
            *id = votes[v].ids[0];
            *mget(a, &I->keys, votes[v].key, &f) = id;
        }
    }
    for (int i = 0; disco && disco->t == J_OBJ && i < disco->n; i++) {
        S ap = disco->k[i], name = jv_s(disco->v[i]);
        const Obj *o = name.p && name.n ? dn_obj_lookup(a, name) : NULL;
        int voted = 0;
        for (int v = 0; v < nv; v++) if (seq(votes[v].key, ap)) voted = 1;
        if (o && !voted && ikey(x, ap, (S){NULL, 0}).p) {
            int f;
            Ident *id = aalloc(a, sizeof *id);
            *id = (Ident){1, dn_singular(a, name), o->nle_otyp};
            *mget(a, &I->keys, ap, &f) = id;
        }
    }
    for (int v = 0; v < nv; v++) free(votes[v].ids);
    free(votes);
    free(key_last.t);
    #undef OTI
}

/* ---------------------------------------------------------------- resolve */

static int64_t slime_mold(Arena *a) { static int64_t v = -1; if (v == -1) v = dn_nle_otyp(a, sc("slime mold")); return v; }

static Jv *resolve(Ctx *x, Jv *out, const Ident *ident, Ids *I, Map *fruit) {
    Arena *a = x->o;
    Jv *ot = jv_get(out, "otyp");
    S base = jv_s(jv_get(out, "base"));
    if ((ot && ot->t != J_NULL) || !base.p || !base.n) return out;
    int f;
    mfind(fruit, base, &f);
    if (f) {
        Jv *o = jv_copy(a, out);
        jv_set(a, o, "otyp", jv_int(a, slime_mold(a)));
        jv_set(a, o, "cls", jv_strc(a, "%"));
        return o;
    }
    S called = jv_s(jv_get(out, "called"));
    Ident lab = label_type(x, base, called), id = {0};
    const char *src = "item";
    if (ident && ident->ok) id = *ident;
    else {
        Ident *k = keys_get(I, ikey(x, base, called));
        if (k) id = *k;
        src = "key";
    }
    if (!id.ok) { id = lab; src = "label"; }
    if (!id.ok) {
        S end = jv_s(jv_get(out, "id"));
        if (end.p && end.n) { id = (Ident){1, end, dn_nle_otyp(a, end)}; src = "end"; }
    }
    if (!id.ok) return out;
    Jv *o = jv_copy(a, out);
    jv_set(a, o, "id", jv_str(a, id.name));
    jv_set(a, o, "id_otyp", id.otyp == NONE ? &JNULL : jv_int(a, id.otyp));
    jv_set(a, o, "id_src", jv_strc(a, src));
    if (lab.ok && lab.otyp == id.otyp) jv_set(a, o, "id_known", jv_int(a, 1));
    return o;
}

static Jv *resolve_in(Ctx *x, Jv *lst, Ids *I, Map *fruit) {
    Arena *a = x->o;
    Jv *out = jv_arr(a);
    for (int i = 0; i < lst->n; i++) {
        Jv *r = resolve(x, lst->v[i], NULL, I, fruit), *in = jv_get(lst->v[i], "in");
        if (jv_truth(in)) { r = r == lst->v[i] ? jv_copy(a, r) : r; jv_set(a, r, "in", resolve_in(x, in, I, fruit)); }
        jv_push(a, out, r);
    }
    return out;
}

static Jv *resolved(Ctx *x, Jv *it, const Ident *ident, Ids *I, Map *fruit) {
    Jv *c = canon(x, it), *out = resolve(x, c, ident, I, fruit), *in = jv_get(out, "in");
    if (jv_truth(in)) jv_set(x->o, out, "in", resolve_in(x, in, I, fruit));
    return out;
}

/* ---------------------------------------------------------------- the profile points of the rows */

typedef struct { const char *kind; Jv *val; int i; } Pt;

static int points(Arena *a, Jv *rows, Pt **out) {
    int cap = 256, n = 0;
    Pt *p = malloc(cap * sizeof *p);
    #define ADD(k, v, ix) do { if (n == cap) { cap *= 2; p = realloc(p, cap * sizeof *p); } p[n++] = (Pt){k, v, ix}; } while (0)
    int64_t maxdepth = 0, maxxl = 0;
    int ti = 0;
    Map levels = {0}, branches = {0}, specials = {0};
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *st = jv_get(r, "stats");
        if (!st || st->t != J_OBJ) st = NULL;
        Jv *d = st ? jv_get(st, "depth") : NULL, *xl = st ? jv_get(st, "xl") : NULL, *turn = jv_get(r, "turn");
        S br = jv_s(st ? jv_get(st, "branch") : NULL), dg = jv_s(st ? jv_get(st, "dungeon") : NULL);
        S dn = br.p && br.n ? br : dg;
        S sp = jv_s(st ? jv_get(st, "special") : NULL);
        int f;
        if (sp.p && sp.n) { mget(a, &specials, sp, &f); if (!f) ADD("special", jv_str(a, sp), i); }
        if (jv_isint(d) && d->i > maxdepth) { for (int64_t dd = maxdepth + 1; dd <= d->i; dd++) ADD("maxdepth", jv_int(a, dd), i); maxdepth = d->i; }
        if (jv_isint(d) && dn.p && dn.n) {
            char t[128];
            int k = snprintf(t, sizeof t, "%.*s:%lld", dn.n, dn.p, (long long)d->i);
            mget(a, &levels, (S){(uint8_t *)t, k}, &f);
            if (!f) ADD("level", jv_str(a, (S){(uint8_t *)t, k}), i);
        }
        if (dn.p && dn.n) { mget(a, &branches, dn, &f); if (!f) ADD("branch", jv_str(a, dn), i); }
        if (jv_isint(xl) && xl->i > maxxl) { for (int64_t L = maxxl + 1; L <= xl->i; L++) ADD("xl", jv_int(a, L), i); maxxl = xl->i; }
        if (jv_isint(turn)) while (ti < 8 && turn->i >= TURNS[ti]) { ADD("turn", jv_int(a, TURNS[ti]), i); ti++; }
    }
    if (rows->n) ADD("end", &JNULL, rows->n - 1);
    #undef ADD
    free(levels.t); free(branches.t); free(specials.t);
    *out = p;
    return n;
}

static Jv *health(Arena *a, Jv *rec) {
    int64_t shown = 0, mis = 0;
    Jv *inv = jv_get(rec, "inv");
    for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
        Jv *s = jv_get(inv->v[i], "in_seen");
        if (!jv_truth(s) || s->t != J_ARR || !s->n || !(s->v[0]->t == J_INT || s->v[0]->t == J_TRUE || s->v[0]->t == J_FALSE)) continue;
        int64_t x0 = s->v[0]->t == J_INT ? s->v[0]->i : s->v[0]->t == J_TRUE, x1 = s->n > 1 ? jv_i(s->v[1], 0) : 0;
        shown += x0;
        mis += llabs(x0 - x1);
    }
    Jv *fl = jv_arr(a), *ll = jv_get(rec, "ll"), *turn = jv_get(rec, "turn"), *rb = jv_get(rec, "record_bounds");
    int no_ll = !ll || ll->t == J_NULL;
    if (no_ll) jv_push(a, fl, jv_strc(a, "no listing"));
    if (100 * mis > BAG_MIS * shown) jv_push(a, fl, jv_strc(a, "bag count"));
    if (jv_truth(jv_get(rec, "anger"))) jv_push(a, fl, jv_strc(a, "god angry"));
    if (rb && rb->t == J_ARR && jv_i(jv_get(rec, "record"), 0) < PIOUS + MISJUDGED) jv_push(a, fl, jv_strc(a, "alignment unsettled"));
    Jv *h = jv_obj(a);
    jv_set(a, h, "stale", no_ll || !turn || turn->t == J_NULL ? &JNULL : jv_int(a, jv_i(turn, 0) - jv_i(ll, 0)));
    jv_set(a, h, "bag_shown", jv_int(a, shown));
    jv_set(a, h, "bag_mis", jv_int(a, mis));
    jv_set(a, h, "flags", fl);
    return h;
}

/* ---------------------------------------------------------------- the state at every row */

typedef void (*StateFn)(void *ud, Arena *a, Jv *row, Jv *st, Pt *marks, int nmarks);

static void states(Arena *a, Jv *rows0, Jv *sm, Jv *head, StateFn fn, void *ud, int only_last) {
    Ctx X = {a, a};
    Ctx *x = &X;
    S ro = jv_s(jv_get(head, "role"));
    if (!ro.p) ro = jv_s(jv_get(jv_get(sm, "hero"), "role"));
    x->priest = ro.p && startsc(ro, "Pri");
    Jv *rows = jv_arr(a);
    for (int i = 0; i < rows0->n; i++) {
        S ty = jv_s(jv_get(rows0->v[i], "type"));
        if (!ty.p || seqc(ty, "turn")) jv_push(a, rows, rows0->v[i]);
    }
    Pt *pts;
    int np = points(a, rows, &pts);
    Jv *final = jv_get(sm, "final_identified");
    if (!jv_truth(final)) {
        Jv *tn = jv_get(jv_get(sm, "reconcile"), "true_names");
        final = jv_arr(a);
        for (int i = 0; tn && tn->t == J_OBJ && i < tn->n; i++) {
            Jv *e = jv_obj(a);
            jv_set(a, e, "letter", jv_str(a, tn->k[i]));
            jv_set(a, e, "text", tn->v[i]);
            jv_push(a, final, e);
        }
    }
    Ids I = {0};
    identities(x, rows, final, jv_get(sm, "disco"), &I);
    Map fruit = {0};
    for (int i = 0; i < rows->n; i++) {
        Jv *inv = jv_get(rows->v[i], "inv");
        for (int q = 0; inv && inv->t == J_ARR && q < inv->n; q++) {
            Jv *it = inv->v[q];
            S c = jv_s(jv_get(it, "c")), t = jv_s(jv_get(it, "t"));
            if (!seqc(c, "%") || !t.p || !t.n) continue;
            PP *p = pp(x, t);
            if (p->base.p && p->base.n && !p->x && !p->cls && p->base.p[0] != '(') { int f; mget(a, &fruit, p->base, &f); }
        }
    }
    /* Luck, piety and hunger at every row with a turn: after what its session showed up to the row's frame (a session's last row:
       to its end) */
    Jv *obs = jv_get(sm, "luck_obs");
    int has_obs = obs && obs->t == J_ARR;
    const char *al = NULL;
    for (int i = rows->n - 1; i >= 0 && !al; i--) {
        S s = jv_s(jv_get(jv_get(rows->v[i], "stats"), "align"));
        if (s.p && s.n) { char *c = aalloc(a, 4); int k = s.n < 3 ? s.n : 3; memcpy(c, s.p, k); c[k] = 0; al = c; }
    }
    if (!al) { S s = jv_s(jv_get(head, "align0")); if (s.p) { char *c = aalloc(a, s.n + 1); memcpy(c, s.p, s.n); c[s.n] = 0; al = c; } }
    At *at = aalloc(a, (rows->n + 1) * sizeof *at);
    int nat = 0;
    for (int i = 0; i < rows->n; i++) {
        Jv *t = jv_get(rows->v[i], "turn");
        if (!jv_isint(t)) continue;
        if (nat && at[nat - 1].s != jv_i(jv_get(rows->v[i], "s"), 0)) at[nat - 1].f = INT64_MAX;
        at[nat++] = (At){jv_i(jv_get(rows->v[i], "s"), 0), t->i, jv_i(jv_get(rows->v[i], "f"), 0)};
    }
    if (nat) at[nat - 1].f = INT64_MAX;
    LuckAt *luck = aalloc(a, (nat + 1) * sizeof *luck);
    PietyAt *pi = aalloc(a, (nat + 1) * sizeof *pi);
    HungerAt *hu = aalloc(a, (nat + 1) * sizeof *hu);
    memset(luck, 0, (nat + 1) * sizeof *luck);
    memset(pi, 0, (nat + 1) * sizeof *pi);
    memset(hu, 0, (nat + 1) * sizeof *hu);
    {
        Arena L = {0};
        S rc = jv_s(jv_get(head, "race"));
        char race[8] = "";
        if (rc.p) { int k = rc.n < 7 ? rc.n : 7; memcpy(race, rc.p, k); race[k] = 0; }
        char role[8] = "";
        if (ro.p) { int k = ro.n < 7 ? ro.n : 7; memcpy(role, ro.p, k); role[k] = 0; }
        if (has_obs) {
            uint8_t *pk;
            const int64_t *prec = lg_piety(&L, a, obs, rows, al, role, race, at, nat, pi, &pk);
            lg_luck(&L, obs, rows, al, prec, pk, at, nat, luck);
        }
        lg_hunger(&L, a, has_obs ? obs : NULL, rows, race, role, at, nat, hu);
        afree(&L);
    }
    Geno *geno = lg_geno(a, has_obs ? obs : NULL);
    /* a step's state, and the inventory resolved for it, live until the next but one: the writer compares each step with
     * the one before */
    Arena T[2] = {{0}}, R[2] = {{0}};
    int nres = 0;
    Jv *inv = jv_arr(a), *props = jv_obj(a), *conduct = jv_obj(a), *disco = jv_obj(a), *pet = jv_arr(a), *res = NULL, *stb = NULL, *stbb = NULL;
    int j = -1, resj = -2, jq = 0, resq = 0, pi_ = 0, an = 0;
    int64_t unrec = 0, seen_s = NONE, seen_t = 1;
    for (int i = 0; i < rows->n; i++) {
        Jv *r = rows->v[i], *t = jv_get(r, "turn"), *v;
        int64_t s = jv_i(jv_get(r, "s"), 0);
        int ai = jv_isint(t) ? an++ : -1;
        if (jv_isint(t)) {
            if (s != seen_s) { unrec += imax0(t->i - seen_t); seen_s = s; }
            seen_t = t->i > seen_t ? t->i : seen_t;
        }
        if ((v = jv_get(r, "inv"))) { inv = v; j++; }
        else if ((v = jv_get(r, "invq"))) { inv = v; jq++; }  /* the same inventory, its doubts changed */
        if ((v = jv_get(r, "props"))) {  /* the strength base is its own part */
            props = v;
            stb = jv_get(v, "st_base"); stbb = jv_get(v, "st_base_bounds");
            if (stb || stbb) {
                props = jv_obj(X.a);
                for (int q = 0; q < v->n; q++) if (!startsc(v->k[q], "st_base")) jv_setS(X.a, props, v->k[q], v->v[q]);
            }
        }
        if ((v = jv_get(r, "conduct"))) conduct = v;
        if ((v = jv_get(r, "disco"))) disco = v;
        if ((v = jv_get(r, "pet"))) pet = v;
        while (pi_ < np && pts[pi_].i < i) pi_++;
        int m0 = pi_, m1 = pi_;
        while (m1 < np && pts[m1].i == i) m1++;
        if (only_last && i != rows->n - 1) continue;
        Arena *ta = only_last ? a : &T[i & 1];
        if (!only_last) areset(ta);
        if (resj != j || resq != jq) {
            Arena *ra = only_last ? a : &R[nres & 1];
            if (!only_last) areset(ra);
            nres++;
            x->o = ra;
            res = jv_arr(ra);
            const Row *ob = j >= 0 ? &I.obj[j] : NULL;
            for (int q = 0; inv->t == J_ARR && q < inv->n; q++) {
                Jv *it = inv->v[q];
                S l = jv_s(jv_get(it, "l"));
                const Ident *id = NULL;
                for (int g = 0; ob && l.p && l.n && g < ob->n; g++) if (ob->v[g].l == l.p[0]) id = &ob->v[g].id;
                jv_push(ra, res, resolved(x, it, id, &I, &fruit));
            }
            resj = j; resq = jq;
            x->o = a;
        }
        a = ta;
        Jv *st = jv_get(r, "stats"), *b = jv_obj(a);
        jv_set(a, b, "turn", t ? t : &JNULL);
        jv_set(a, b, "s", jv_int(a, s));
        Jv *ss = jv_obj(a);
        for (int q = 0; q < (int)(sizeof STATS / sizeof *STATS); q++) {
            Jv *x2 = st && st->t == J_OBJ ? jv_get(st, STATS[q]) : NULL;
            if (x2 && x2->t != J_NULL) jv_set(a, ss, STATS[q], x2);
        }
        jv_set(a, b, "stats", ss);
        /* exper.c: u.uexp stays within newuexp(u.ulevel - 1) .. newuexp(u.ulevel) - 1 (pluslvl caps a gain, a potion sets the
           low end, losexp the high end), unbounded above at level 30 */
        Jv *xl = jv_get(ss, "xl"), *eb = &JNULL;
        if (jv_isint(xl) && !jv_get(ss, "exp") && !jv_get(ss, "hd")) {
            eb = jv_arr(a);
            jv_push(a, eb, jv_int(a, newuexp(xl->i - 1)));
            jv_push(a, eb, xl->i < 30 ? jv_int(a, newuexp(xl->i) - 1) : &JNULL);
        }
        jv_set(a, b, "exp_bounds", eb);
        jv_set(a, b, "st_base", stb ? stb : &JNULL);
        jv_set(a, b, "st_base_bounds", stbb ? stbb : &JNULL);
        LuckAt *L = ai >= 0 ? &luck[ai] : NULL;
        #define OWN(v_) ((v_) - L->base < -10 ? -10 : (v_) - L->base > 10 ? 10 : (v_) - L->base)  /* less the day's base */
        jv_set(a, b, "luck", L && L->ok ? jv_int(a, OWN(L->uluck)) : &JNULL);
        Jv *lb = &JNULL;
        if (L && L->ok && L->lo != L->hi) { lb = jv_arr(a); jv_push(a, lb, jv_int(a, OWN(L->lo))); jv_push(a, lb, jv_int(a, OWN(L->hi))); }
        #undef OWN
        jv_set(a, b, "luck_day", L && L->ok ? jv_int(a, L->base) : &JNULL);
        jv_set(a, b, "moreluck", L && L->ok ? jv_int(a, L->more) : &JNULL);
        jv_set(a, b, "luck_bounds", lb);
        Jv *mb = &JNULL;
        if (L && L->ok && L->more_lo != L->more_hi) { mb = jv_arr(a); jv_push(a, mb, jv_int(a, L->more_lo)); jv_push(a, mb, jv_int(a, L->more_hi)); }
        jv_set(a, b, "moreluck_bounds", mb);
        jv_set(a, b, "unrec", jv_int(a, unrec));
        jv_set(a, b, "props", props);
        jv_set(a, b, "conduct", conduct);
        jv_set(a, b, "disco", disco);
        jv_set(a, b, "pet", pet);
        jv_set(a, b, "ll", (v = jv_get(r, "ll")) ? v : &JNULL);
        HungerAt *Hg = ai >= 0 ? &hu[ai] : NULL;
        Jv *inv2 = res; /* the hunger ledger's marks on its pieces (food): a remainder it is not sure of (or no piece for), rotten, rotten or
                           not unknown, whether the hero knows the proofing (from the stack it split from) known or not */
        for (int q = 0; Hg && Hg->ok && res && res->t == J_ARR && q < res->n; q++) {
            Jv *it = res->v[q];
            if (jv_truth(jv_get(it, "u")) || !seqc(jv_s(jv_get(it, "cls")), "%")) continue;
            S l = jv_s(jv_get(it, "l"));
            int let = l.p && l.n ? l.p[0] : 0, bit = let >= 'a' && let <= 'z' ? let - 'a' : let >= 'A' && let <= 'Z' ? 26 + let - 'A' : -1;
            int pe = has(jv_s(jv_get(it, "pre")), "partly eaten");
            int uns = bit >= 0 && (Hg->umask >> bit & 1) && (pe || jv_i(jv_get(it, "q"), 1) <= 1); /* eat.c touchfood: a stack splits, only its count in doubt (uq) */
            if (!uns && pe) {
                uns = 1;
                for (int e = 0; e < Hg->neat; e++) if (Hg->eat[e].let == let) uns = 0;
            }
            uint64_t m = bit >= 0 ? 1ull << bit : 0;
            int ur = uns && !jv_truth(jv_get(it, "ur")), rk = jv_truth(jv_get(it, "rk")), k1 = (Hg->k1 & m) && !rk, k0 = (Hg->k0 & m) && rk;
            if (!ur && !(Hg->rot & m) && !(Hg->rmask & m) && !(Hg->kmask & m) && !k1 && !k0) continue;
            if (inv2 == res) inv2 = jv_copy(a, res);
            Jv *c = jv_copy(a, it);
            if (ur) jv_set(a, c, "ur", jv_int(a, 1));
            if (Hg->rot & m) jv_set(a, c, "rot", jv_int(a, 1));
            if (Hg->rmask & m) jv_set(a, c, "uo", jv_int(a, 1));
            if (Hg->kmask & m) jv_set(a, c, "uk", jv_int(a, 1));
            if (k1 || k0) jv_set(a, c, "rk", jv_int(a, k1));
            inv2->v[q] = c;
        }
        jv_set(a, b, "inv", inv2);
        jv_set(a, b, "nutrition", Hg && Hg->ok ? jv_int(a, Hg->nutrition) : &JNULL);
        Jv *nb = &JNULL;
        if (Hg && Hg->ok && Hg->lo != Hg->hi) { nb = jv_arr(a); jv_push(a, nb, jv_int(a, Hg->lo)); jv_push(a, nb, jv_int(a, Hg->hi)); }
        jv_set(a, b, "nutrition_bounds", nb);
        Jv *ea = jv_arr(a);
        for (int q = 0; Hg && Hg->ok && q < Hg->neat; q++) {
            Jv *e = jv_obj(a);
            jv_set(a, e, "base", jv_str(a, Hg->eat[q].base));
            if (Hg->eat[q].let) { uint8_t l = (uint8_t) Hg->eat[q].let; jv_set(a, e, "let", jv_str(a, (S){&l, 1})); }
            jv_set(a, e, "left", jv_int(a, Hg->eat[q].left));
            jv_push(a, ea, e);
        }
        jv_set(a, b, "eaten", ea);
        PietyAt *P = ai >= 0 ? &pi[ai] : NULL;
        if (P && P->ok) {
            jv_set(a, b, "record", jv_int(a, P->record));
            Jv *rb = &JNULL;
            if (P->lo != P->hi) { rb = jv_arr(a); jv_push(a, rb, jv_int(a, P->lo)); jv_push(a, rb, jv_int(a, P->hi)); }
            jv_set(a, b, "record_bounds", rb);
            jv_set(a, b, "prayer", jv_int(a, P->timeout));
            jv_set(a, b, "prayer_drawn", jv_bool(P->drawn));
            Jv *pb = &JNULL, *po = jv_arr(a);
            if (P->plo != P->phi) { pb = jv_arr(a); jv_push(a, pb, jv_int(a, P->plo)); jv_push(a, pb, jv_int(a, P->phi)); }
            jv_set(a, b, "prayer_bounds", pb);
            static const char *const PO[] = {"set", "rnz", "addrnz", "add", "addrange", "sub", "maybe_rnz"};
            int nop = 0;
            for (const PrayOp *q = P->ops; q; q = q->prev) nop++;
            const PrayOp **v = aalloc(a, (nop + 1) * sizeof *v);
            for (const PrayOp *q = P->ops; q; q = q->prev) v[--nop] = q;
            for (const PrayOp *q = P->ops; q; q = q->prev) nop++;
            for (int i = 0; i < nop; i++) {  /* oldest first: [kind, turn, a, b] */
                Jv *x = jv_arr(a);
                jv_push(a, x, jv_str(a, sc(PO[v[i]->k]))); jv_push(a, x, jv_int(a, v[i]->t)); jv_push(a, x, jv_int(a, v[i]->a)); jv_push(a, x, jv_int(a, v[i]->b));
                jv_push(a, po, x);
            }
            jv_set(a, b, "prayer_draws", po);
            jv_set(a, b, "anger", jv_int(a, P->anger));
            Jv *ab = &JNULL;
            if (P->alo != P->ahi) { ab = jv_arr(a); jv_push(a, ab, jv_int(a, P->alo)); jv_push(a, ab, jv_int(a, P->ahi)); }
            jv_set(a, b, "anger_bounds", ab);
            jv_set(a, b, "devotion", jv_bool(P->devout));
            jv_set(a, b, "lycn", P->lycn.p ? P->lycn.n ? jv_str(a, P->lycn) : jv_bool(1) : &JNULL);
        }
        jv_set(a, b, "genocided", lg_genocided(a, geno, s, (t && t->t == J_INT ? t->i : 0) + 1));
        fn(ud, a, r, b, pts + m0, m1 - m0);
        a = X.a;
    }
    for (int k2 = 0; k2 < 2; k2++) { afree(&T[k2]); afree(&R[k2]); }
    free(pts);
    free(X.canon.t); free(X.cin.t); free(X.pp.t); free(X.cands.t); free(X.label.t); free(X.ikey.t); free(fruit.t); free(I.keys.t);
}

/* ---------------------------------------------------------------- the trajectory file (schema 2) */

typedef struct { Arena *a; gzFile f; Jv *last; int64_t n; Buf b; int err; } W;

static void write_step(void *ud, Arena *a, Jv *row, Jv *st, Pt *marks, int nm) {
    W *w = ud;
    jv_set(a, st, "f", jv_get(row, "f") ? jv_get(row, "f") : &JNULL);
    jv_set(a, st, "t", jv_get(row, "t") ? jv_get(row, "t") : &JNULL);
    Jv *d = jv_obj(a);
    for (int i = 0; i < st->n; i++) {
        S k = st->k[i];
        Jv *v = st->v[i], *old = w->last ? jv_getS(w->last, k) : NULL;
        if (seqc(k, "stats")) {
            Jv *ch = jv_obj(a);
            for (int q = 0; q < v->n; q++) {
                Jv *o = old ? jv_getS(old, v->k[q]) : NULL;
                if (!o || !jv_eq(o, v->v[q])) jv_setS(a, ch, v->k[q], v->v[q]);
            }
            for (int q = 0; old && q < old->n; q++) if (!jv_getS(v, old->k[q])) jv_setS(a, ch, old->k[q], &JNULL);
            if (ch->n) jv_setS(a, d, k, ch);
        } else if (!old || !jv_eq(old, v)) jv_setS(a, d, k, v);
    }
    if (nm) {
        Jv *ms = jv_arr(a);
        for (int i = 0; i < nm; i++) { Jv *m = jv_arr(a); jv_push(a, m, jv_strc(a, marks[i].kind)); jv_push(a, m, marks[i].val); jv_push(a, ms, m); }
        jv_set(a, d, "marks", ms);
        jv_set(a, d, "health", health(a, st));
    }
    w->last = st;
    w->b.n = 0;
    jv_dump(&w->b, d);
    bput(&w->b, "\n", 1);
    if (gzwrite(w->f, w->b.p, (unsigned)w->b.n) != (int)w->b.n) w->err = 1;
    w->n++;
}

int64_t sn_write(Arena *a, Jv *rows, Jv *summary, Jv *head, const char *path) {
    W w = {a};
    w.f = gzopen(path, "wb6");
    if (!w.f) return -1;
    Jv *h = jv_obj(a);
    jv_set(a, h, "schema", jv_int(a, 2));
    for (int i = 0; head && i < head->n; i++) jv_setS(a, h, head->k[i], head->v[i]);
    jv_dump(&w.b, h);
    bput(&w.b, "\n", 1);
    gzwrite(w.f, w.b.p, (unsigned)w.b.n);
    states(a, rows, summary, head, write_step, &w, 0);
    if (gzclose(w.f) != Z_OK) w.err = 1;
    free(w.b.p);
    return w.err ? -1 : w.n;
}

static void keep_last(void *ud, Arena *a, Jv *row, Jv *st, Pt *marks, int nm) { (void)a; (void)row; (void)marks; (void)nm; *(Jv **)ud = st; }

Jv *sn_end(Arena *a, Jv *rows, Jv *summary, Jv *head) {
    Jv *st = NULL;
    states(a, rows, summary, head, keep_last, &st, 1);
    return st;
}
