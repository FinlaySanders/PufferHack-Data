/* reconcile.h */
#include "reconcile.h"
#include "doname.h"
#include "frames.h"
#include "rx.h"
#include "track.h"

static void ext_of(Arena *a, Jv *items, Jv *out);
static Jv *sorted_keys(Arena *a, Jv *set, Jv *minus, Jv *only);

static Jv *jstr(Arena *a, S s) { return jv_str(a, s); }

static int is_blank(S s) { return strip(s).n == 0; }
static S rstrip_colon(S s) { while (s.n && s.p[s.n - 1] == ':') s.n--; return s; }

static int split_lines(Arena *a, const char *p, int64_t n, S **out) {  /* str.splitlines on \n, \r\n and \r */
    int cap = 1024, k = 0;
    S *v = malloc(cap * sizeof *v);
    int64_t i = 0;
    while (i < n) {
        int64_t j = i;
        while (j < n && p[j] != '\n' && p[j] != '\r') j++;
        if (k == cap) { cap *= 2; v = realloc(v, cap * sizeof *v); }
        v[k++] = sdup(a, (S){(const uint8_t *)p + i, (int)(j - i)});
        if (j < n && p[j] == '\r' && j + 1 < n && p[j + 1] == '\n') j++;
        i = j + 1;
    }
    *out = v;
    return k;
}

static int match_contents(S s, S *name) {  /* 'Contents of (.+):$' */
    if (!startsc(s, "Contents of ") || s.n < 14 || s.p[s.n - 1] != ':') return 0;
    if (name) *name = sub(s, 12, s.n - 1);
    return 1;
}
static int indented(S s, int k) { for (int i = 0; i < k; i++) if (i >= s.n || s.p[i] != ' ') return 0; return 1; }

static int moves_line(S s, int64_t *gold, int64_t *moves) {  /* 'and (\d+) pieces? of gold, after (\d+) moves?\.' at the start */
    if (!startsc(s, "and ")) return 0;
    int j = 4, e = digits(s, j);
    if (e == j) return 0;
    int64_t g = toint(sub(s, j, e));
    j = e;
    if (at(s, j, " pieces of gold, after ")) j += 23;
    else if (at(s, j, " piece of gold, after ")) j += 22;
    else return 0;
    e = digits(s, j);
    if (e == j) return 0;
    int64_t m = toint(sub(s, j, e));
    j = e;
    if (at(s, j, " moves.")) j += 7;
    else if (at(s, j, " move.")) j += 6;
    else return 0;
    *gold = g; *moves = m;
    return 1;
}

static const char *const SECTION_KEYS[] = {"Background", "Basics", "Final Characteristics", "Final Status", "Final Attributes"};

Jv *rc_dump(Arena *a, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    int64_t len = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *txt = malloc(len + 1);
    if (fread(txt, 1, len, f) != (size_t)len) len = 0;
    fclose(f);
    S *L;
    int n = split_lines(a, txt, len, &L);
    free(txt);
    Jv *d = jv_obj(a);
    S vl = n ? L[0] : S0;
    jv_set(a, d, "version_line", jstr(a, vl));
    int vi = sfind(vl, sc("Version "), 0);
    Jv *ver = &JNULL;
    if (vi >= 0) {  /* 'Version (\d+\.\d+\.\d+)' */
        int j = vi + 8, e1 = digits(vl, j);
        if (e1 > j && e1 < vl.n && vl.p[e1] == '.') {
            int e2 = digits(vl, e1 + 1);
            if (e2 > e1 + 1 && e2 < vl.n && vl.p[e2] == '.') {
                int e3 = digits(vl, e2 + 1);
                if (e3 > e2 + 1) ver = jstr(a, sub(vl, j, e3));
            }
        }
    }
    jv_set(a, d, "version", ver);
    int i = 0;
    while (i < n) {  /* 'Game began ..., ended ...': the identity line follows */
        if (startsc(L[i], "Game began ")) {
            int j = i + 1;
            while (j < n && is_blank(L[j])) j++;
            i = j + 1;
            break;
        }
        i++;
    }
    int lm = -1;
    for (int k = 0; k < n; k++) if (seqc(L[k], "Latest messages:")) { lm = k; break; }
    if (lm >= 0) {
        int k = lm - 1;
        while (k > 0 && is_blank(L[k])) k--;
        Jv *st = jv_arr(a);
        jv_push(a, st, jstr(a, k >= 1 ? L[k - 1] : L[n - 1]));
        jv_push(a, st, jstr(a, L[k]));
        jv_set(a, d, "status", st);
    }
    Jv *inv = jv_arr(a), *conts = jv_obj(a), *attrs = jv_obj(a), *conduct = jv_arr(a);
    int64_t gold = NONE, moves = NONE;
    int k = 0;
    while (k < n) {
        S s = L[k];
        if (seqc(s, "Inventory:")) {
            k++;
            while (k < n && (indented(L[k], 1) || is_blank(L[k]))) {
                S t = L[k];
                if (is_blank(t)) {
                    if (k + 1 < n && !indented(L[k + 1], 1)) break;
                    k++;
                    continue;
                }
                if (indented(t, 2)) {  /* '\s+(\S) - (.*)$' */
                    int j = 0;
                    while (j < t.n && IS_SPACE[t.p[j]]) j++;
                    if (j > 0 && j + 3 <= t.n && !IS_SPACE[t.p[j]] && at(t, j + 1, " - ")) {
                        Jv *x = jv_obj(a);
                        jv_set(a, x, "letter", jstr(a, sub(t, j, j + 1)));
                        jv_set(a, x, "text", jstr(a, sub(t, j + 4, t.n)));
                        jv_push(a, inv, x);
                    }
                }
                k++;
            }
            continue;
        }
        S name;
        if (match_contents(s, &name)) {
            Jv *items = jv_arr(a);
            k++;
            while (k < n && indented(L[k], 2)) { jv_push(a, items, jstr(a, strip(L[k]))); k++; }
            Jv *lst = jv_getS(conts, name);
            if (!lst) { lst = jv_arr(a); jv_setS(a, conts, name, lst); }
            jv_push(a, lst, items);
            continue;
        }
        int sec = -1;
        if (s.n && s.p[s.n - 1] == ':')
            for (int q = 0; q < 5; q++) if (seq(rstrip_colon(s), sc(SECTION_KEYS[q]))) sec = q;
        if (sec >= 0 || seqc(s, "Voluntary challenges:")) {
            Jv *items = jv_arr(a);
            k++;
            while (k < n && indented(L[k], 1)) { jv_push(a, items, jstr(a, strip(L[k]))); k++; }
            if (sec >= 0) jv_set(a, attrs, SECTION_KEYS[sec], items);
            else conduct = items;
            continue;
        }
        if (seqc(s, "Genocided or extinct species:") || seqc(s, "Genocided species:") || seqc(s, "Extinct species:")) {
            k++;
            while (k < n && indented(L[k], 1)) k++;
            continue;
        }
        if (seqc(s, "Vanquished creatures:")) {
            k++;
            while (k < n && !is_blank(L[k])) {
                S t = strip(L[k]);
                int e = digits(t, 0);  /* '\d+ creatures? vanquished' */
                if (e > 0 && (at(t, e, " creatures vanquished") || at(t, e, " creature vanquished"))) break;
                k++;
            }
            continue;
        }
        if (startsc(s, "The Dungeons of Doom") || seqc(s, "The Elemental Planes:")) {
            while (k < n && !is_blank(L[k]) && !startsc(L[k], "Farvel") && !startsc(L[k], "Goodbye") && !startsc(L[k], "Fare thee well") &&
                   !startsc(L[k], "Sayonara") && !startsc(L[k], "Aloha"))
                k++;
            continue;
        }
        moves_line(strip(s), &gold, &moves);
        k++;
    }
    jv_set(a, d, "inventory", inv);
    jv_set(a, d, "containers", conts);
    jv_set(a, d, "attributes", attrs);
    jv_set(a, d, "conduct", conduct);
    if (moves != NONE) { jv_set(a, d, "gold", jv_int(a, gold)); jv_set(a, d, "moves", jv_int(a, moves)); }
    free(L);
    return d;
}

static const char *wclass(S w) {
    static const char *const ARM[] = {"worn", "armor", "body", "shield", "helmet", "gloves", "boots", "cloak", "shirt", "amulet", "blindfold"};
    for (int i = 0; i < 11; i++) if (seqc(w, ARM[i])) return "armor";
    return NULL;
}

static int cmp_s(const void *x, const void *y) {
    const S *a = x, *b = y;
    int n = a->n < b->n ? a->n : b->n, c = n ? memcmp(a->p, b->p, n) : 0;
    return c ? c : a->n - b->n;
}

static S wc(S w) { const char *c = wclass(w); return c ? sc(c) : w; }

static const char *relation(Arena *a, const Name *tb, const Name *db) {
    S ts = dn_singular(a, tb->base), ds = dn_singular(a, db->base);
    if (seq(ts, ds)) return "same";
    if (tb->called.p && tb->called.n) return "called";
    const Obj *tru = dn_obj_lookup(a, ds), *xs[512];
    int nx = dn_types_for(a, tb->base, xs, 512);
    for (int i = 0; i < nx && i < 512; i++) if (tru && xs[i]->otyp == tru->otyp) return "appearance";
    if (starts(ds, ts) || sfind(ds, ts, 0) >= 0) return "partial";
    if (db->named.p && db->named.n && tb->named.p && seq(tb->named, db->named)) return "named";
    return "mismatch";
}

static const char *const STATUS_FIELDS[] = {"st_raw", "dx", "co", "in", "wi", "ch", "align", "hp", "hpmax", "pw", "pwmax", "ac", "xl",
                                           "exp", "hd", "gold", "depth", "loc", "turn", "hunger", "enc"};

Jv *rc_reconcile(Arena *a, Jv *c, Jv *rows, Jv *d) {
    Jv *out = jv_obj(a);
    Jv *final = rows && rows->n ? rows->v[rows->n - 1] : NULL;
    Jv *moves = jv_get(d, "moves"), *ft = final ? jv_get(final, "turn") : NULL;
    jv_set(a, out, "version", jv_get(d, "version"));
    jv_set(a, out, "final_turn", ft ? ft : &JNULL);
    jv_set(a, out, "dumplog_moves", moves ? moves : &JNULL);
    jv_set(a, out, "complete", jv_bool(jv_isint(ft) && jv_isint(moves) && llabs(ft->i - moves->i) <= 1));
    Jv *st = jv_obj(a), *sl = jv_get(d, "status");
    if (sl && sl->n) {
        S ls[2] = {jv_s(sl->v[0]), jv_s(sl->v[1])};
        int64_t len;
        const char *js = ct_status(ls, 2, NULL, &len);
        Jv *p = jv_parse(a, js, len);
        if (p) st = p;
    }
    Jv *ts = final ? jv_copy(a, jv_get(final, "stats") && jv_get(final, "stats")->t == J_OBJ ? jv_get(final, "stats") : jv_obj(a)) : jv_obj(a);
    if (final) jv_set(a, ts, "turn", ft ? ft : &JNULL);
    int fields = 0, equal = 0, hd = jv_get(st, "hd") != NULL;
    for (int i = 0; i < (int)(sizeof STATUS_FIELDS / sizeof *STATUS_FIELDS); i++) {
        Jv *x = jv_get(ts, STATUS_FIELDS[i]), *y = jv_get(st, STATUS_FIELDS[i]);
        if (!x && !y) continue;
        if (hd && (!strcmp(STATUS_FIELDS[i], "xl") || !strcmp(STATUS_FIELDS[i], "exp"))) continue;  /* HD stands in for Xp on the dump's line; the tracker keeps the hero's own */
        fields++;
        equal += jv_eq(x ? x : &JNULL, y ? y : &JNULL);
    }
    Jv *so = jv_obj(a);
    jv_set(a, so, "fields", jv_int(a, fields));
    jv_set(a, so, "equal", jv_int(a, equal));
    jv_set(a, out, "status", so);
    /* the tracker's end inventory in its own order, and the dump's by letter */
    Jv *einv = jv_get(c, "end_inv"), *order = jv_get(c, "inv_order"), *dinv = jv_get(d, "inventory");
    Jv *dby = jv_obj(a), *tby = jv_obj(a);
    for (int i = 0; dinv && i < dinv->n; i++) jv_setS(a, dby, jv_s(jv_get(dinv->v[i], "letter")), dinv->v[i]);
    S ord = jv_s(order);  /* the letters in the order the tracker holds them */
    for (int i = 0; i < ord.n; i++) {
        S l = sub(ord, i, i + 1);
        for (int j = 0; einv && j < einv->n; j++) if (seq(jv_s(jv_get(einv->v[j], "l")), l)) jv_setS(a, tby, l, einv->v[j]);
    }
    int both = 0, quan_equal = 0, buc_shown = 0, buc_equal = 0, spe_shown = 0, spe_equal = 0, worn_equal = 0;
    Jv *ids = jv_obj(a), *tn = jv_obj(a), *types = jv_obj(a), *missing = jv_arr(a), *extra = jv_arr(a), *mism = jv_arr(a);
    Jv *quan_diff = jv_arr(a), *buc_conflict = jv_arr(a), *spe_conflict = jv_arr(a), *worn_diff = jv_arr(a);
    #define PAIR(x, y) (q_ = jv_arr(a), jv_push(a, q_, x), jv_push(a, q_, y), q_)
    #define TRIPLE(x, y, z) (q_ = jv_arr(a), jv_push(a, q_, x), jv_push(a, q_, y), jv_push(a, q_, z), q_)
    #define COUNT(o, k) jv_set(a, o, k, jv_int(a, jv_i(jv_get(o, k), 0) + 1))
    Jv *q_;
    for (int i = 0; i < dby->n; i++) {
        S l = dby->k[i], text = jv_s(jv_get(dby->v[i], "text"));
        Jv *jl = jv_str(a, l), *jt = jstr(a, text);
        Name dd;
        dn_parse(a, text, &dd);
        jv_setS(a, tn, l, jstr(a, dn_strip_article(text)));
        Jv *it = jv_getS(tby, l);
        if (!it) { jv_push(a, missing, PAIR(jl, jt)); continue; }
        both++;
        S t = jv_s(jv_get(it, "t"));
        if (!t.p) { COUNT(types, "placeholder"); continue; }
        Name td;
        dn_parse(a, t, &td);
        const char *rel = relation(a, &td, &dd);
        COUNT(types, rel);
        if (!strcmp(rel, "mismatch")) jv_push(a, mism, TRIPLE(jl, jv_str(a, t), jt));
        if (!strcmp(rel, "appearance")) jv_setS(a, ids, dn_singular(a, td.base), jstr(a, dn_singular(a, dd.base)));
        else if (!strcmp(rel, "called")) jv_setS(a, ids, scat(a, sc("called:"), td.called), jstr(a, dn_singular(a, dd.base)));
        Jv *q = jv_get(it, "q");
        if (jv_isint(q) && q->i == dd.quan) quan_equal++;
        else jv_push(a, quan_diff, TRIPLE(jl, q ? q : &JNULL, jv_int(a, dd.quan)));
        if (td.buc.p && td.buc.n) {
            buc_shown++;
            if (seq(td.buc, dd.buc.p && dd.buc.n ? dd.buc : sc("uncursed"))) buc_equal++;  /* identified and no BUC shown: uncursed */
            else jv_push(a, buc_conflict, TRIPLE(jl, jv_str(a, t), jt));
        }
        if (td.spe != NONE) {
            spe_shown++;
            if (td.spe == dd.spe) spe_equal++;
            else jv_push(a, spe_conflict, TRIPLE(jl, jv_str(a, t), jt));
        }
        S tw[16], dw[16];
        int ntw = 0, ndw = 0;
        Jv *w = jv_get(it, "w");
        for (int k = 0; w && k < w->n && ntw < 16; k++) tw[ntw++] = wc(jv_s(w->v[k]));
        for (int k = 0; k < dd.nworn && ndw < 16; k++) dw[ndw++] = wc(sc(WORN_NAME[dd.worn[k]]));
        qsort(tw, ntw, sizeof *tw, cmp_s);
        qsort(dw, ndw, sizeof *dw, cmp_s);
        int same = ntw == ndw;
        for (int k = 0; same && k < ntw; k++) same = seq(tw[k], dw[k]);
        if (same) worn_equal++;
        else jv_push(a, worn_diff, TRIPLE(jl, jv_str(a, t), jt));
    }
    for (int i = 0; i < tby->n; i++)
        if (!jv_getS(dby, tby->k[i])) jv_push(a, extra, PAIR(jv_str(a, tby->k[i]), jv_get(tby->v[i], "t") ? jv_get(tby->v[i], "t") : &JNULL));
    Jv *io = jv_obj(a);
    jv_set(a, io, "dumplog_items", jv_int(a, dby->n));
    jv_set(a, io, "tracker_items", jv_int(a, tby->n));
    jv_set(a, io, "both", jv_int(a, both));
    jv_set(a, io, "missing", missing);
    jv_set(a, io, "extra", extra);
    jv_set(a, io, "type", types);
    jv_set(a, io, "type_mismatch", mism);
    jv_set(a, io, "quan_equal", jv_int(a, quan_equal));
    jv_set(a, io, "quan_diff", quan_diff);
    jv_set(a, io, "buc_shown", jv_int(a, buc_shown));
    jv_set(a, io, "buc_equal", jv_int(a, buc_equal));
    jv_set(a, io, "buc_conflict", buc_conflict);
    jv_set(a, io, "spe_shown", jv_int(a, spe_shown));
    jv_set(a, io, "spe_equal", jv_int(a, spe_equal));
    jv_set(a, io, "spe_conflict", spe_conflict);
    jv_set(a, io, "worn_equal", jv_int(a, worn_equal));
    jv_set(a, io, "worn_diff", worn_diff);
    jv_set(a, out, "inventory", io);
    #undef PAIR
    #undef TRIPLE
    #undef COUNT
    jv_set(a, out, "identities", ids);
    jv_set(a, out, "true_names", tn);
    jv_set(a, out, "containers", jv_get(d, "containers"));
    /* the properties the dump's attributes state against the tracker's: as tracked, and with the end's identities */
    Jv *dp = jv_obj(a), *attrs = jv_get(d, "attributes");
    static const char *const SECS[] = {"Final Attributes", "Final Status"};
    for (int s2 = 0; s2 < 2; s2++) {
        Jv *lines = jv_get(attrs, SECS[s2]);
        for (int i = 0; lines && i < lines->n; i++) {
            S p = props_enl_line(NULL, jv_s(lines->v[i]));
            if (p.p && p.n) jv_setS(a, dp, p, jv_bool(1));
        }
    }
    Jv *tp = jv_obj(a), *all = jv_obj(a), *rp = jv_get(jv_get(jv_get(c, "end_props"), "rows"), "p");
    int defense = jv_truth(jv_get(jv_get(c, "end_props"), "defense"));  /* protection is reported only as a defense bonus */
    for (int i = 0; rp && i < rp->n; i++) {
        jv_setS(a, all, rp->k[i], jv_bool(1));
        if (props_reported(rp->k[i]) || (defense && seqc(rp->k[i], "protection"))) jv_setS(a, tp, rp->k[i], jv_bool(1));
    }
    Jv *po = jv_obj(a);
    jv_set(a, po, "dumplog", sorted_keys(a, dp, NULL, NULL));
    jv_set(a, po, "tracker", sorted_keys(a, tp, NULL, NULL));
    jv_set(a, po, "both", sorted_keys(a, dp, NULL, tp));
    jv_set(a, po, "missed", sorted_keys(a, dp, tp, NULL));
    jv_set(a, po, "extra", sorted_keys(a, tp, dp, NULL));
    Jv *unrep = jv_obj(a);
    for (int i = 0; i < all->n; i++) if (!props_reported(all->k[i])) jv_setS(a, unrep, all->k[i], jv_bool(1));
    jv_set(a, po, "unreported", sorted_keys(a, unrep, NULL, NULL));
    Jv *items = jv_arr(a), *ex = jv_obj(a), *ti = jv_copy(a, tp);
    for (int i = 0; i < tby->n; i++) {
        Jv *x = jv_obj(a), *nm = jv_getS(tn, tby->k[i]);
        jv_set(a, x, "t", jv_truth(nm) ? nm : (jv_get(tby->v[i], "t") ? jv_get(tby->v[i], "t") : &JNULL));
        jv_set(a, x, "w", jv_get(tby->v[i], "w") ? jv_get(tby->v[i], "w") : jv_arr(a));
        jv_push(a, items, x);
    }
    ext_of(a, items, ex);
    for (int i = 0; i < ex->n; i++) if (props_reported(ex->k[i])) jv_setS(a, ti, ex->k[i], jv_bool(1));
    Jv *wi = jv_obj(a);
    jv_set(a, wi, "both", jv_int(a, sorted_keys(a, dp, NULL, ti)->n));
    jv_set(a, wi, "missed", sorted_keys(a, dp, ti, NULL));
    jv_set(a, wi, "extra", sorted_keys(a, ti, dp, NULL));
    jv_set(a, po, "with_identities", wi);
    jv_set(a, out, "props", po);
    /* the wishes the dump's conduct says were made, against the tracker's count */
    Jv *co = jv_obj(a), *dc = jv_get(d, "conduct"), *tc = jv_get(c, "conduct");
    jv_set(a, co, "dumplog", dc ? dc : jv_arr(a));
    jv_set(a, co, "tracker", tc ? tc : jv_obj(a));
    int64_t used = NONE, never = 0;
    for (int i = 0; dc && i < dc->n && used == NONE; i++) {
        S t = jv_s(dc->v[i]);
        if (sfind(t, sc("used"), 0) < 0 || sfind(t, sc("wish"), 0) < 0) continue;
        int p = sfind(t, sc("You used "), 0);
        if (p < 0) break;  /* the first line naming a wish decides (next() over the lines) */
        S r = sub(t, p + 9, t.n);
        int e = digits(r, 0);
        if (startsc(r, "no wish")) used = 0;
        else if (e > 0 && at(r, e, " wish")) used = toint(sub(r, 0, e));
        break;
    }
    for (int i = 0; dc && i < dc->n; i++) if (sfind(jv_s(dc->v[i]), sc("never wished"), 0) >= 0) never = 1;
    if (used != NONE || never) {
        Jv *w = jv_arr(a);
        jv_push(a, w, jv_int(a, jv_i(jv_get(tc, "wishes"), 0)));
        jv_push(a, w, jv_int(a, used != NONE ? used : 0));
        jv_set(a, co, "wishes", w);
    }
    jv_set(a, out, "conduct", co);
    return out;
}

int rc_annotate(Arena *a, Jv *rows, Jv *identities) {
    if (!identities || !identities->n) return 0;
    int n = 0;
    for (int r = 0; r < rows->n; r++) {
        Jv *inv = jv_get(rows->v[r], "inv");
        for (int i = 0; inv && inv->t == J_ARR && i < inv->n; i++) {
            Jv *it = inv->v[i];
            S t = jv_s(jv_get(it, "t"));
            if (!t.p || !t.n) continue;
            Name d;
            dn_parse(a, t, &d);
            S sing = dn_singular(a, d.base), key = d.called.p && d.called.n ? scat(a, sc("called:"), d.called) : sing;
            Jv *name = jv_getS(identities, key);
            if (name && jv_truth(name) && !seq(jv_s(name), sing)) { jv_set(a, it, "id", name); n++; }
        }
    }
    return n;
}

/* the properties worn and wielded items confer, from the texts given for them */
static const char *const WORN_SLOTS[] = {"body", "shield", "helmet", "gloves", "boots", "cloak", "shirt", "armor", "left_ring",
                                         "right_ring", "amulet"};

static void ext_add(Arena *a, Jv *set, const char *p) { jv_setS(a, set, sc(p), jv_bool(1)); }

static void ext_of(Arena *a, Jv *items, Jv *out) {
    for (int i = 0; i < items->n; i++) {
        Jv *it = items->v[i], *w = jv_get(it, "w");
        S t = jv_s(jv_get(it, "t"));
        if (!t.p || !t.n) continue;
        int weapon = 0, worn = 0;
        for (int k = 0; w && k < w->n; k++) {
            S x = jv_s(w->v[k]);
            if (seqc(x, "weapon")) weapon = 1;
            for (int q = 0; q < 11; q++) if (seqc(x, WORN_SLOTS[q])) worn = 1;
        }
        Name d;
        dn_parse(a, t, &d);
        const Art *art = d.named.p && d.named.n ? dn_artifact(d.named) : NULL;
        if (!art) art = dn_artifact(d.base);
        if (art) {
            for (int k = 0; art->carried[k]; k++) ext_add(a, out, art->carried[k]);
            if (weapon || worn) for (int k = 0; art->wielded[k]; k++) ext_add(a, out, art->wielded[k]);
        }
        if (!worn) continue;
        const Obj *x = dn_obj_lookup(a, d.base);
        if (!x || !x->prop || !x->prop[0] || !x->name || !x->name[0]) continue;
        S sb = dn_singular(a, d.base), nm = sc(x->name);
        if (seqc(sb, x->full) || seq(sb, nm) || seq(sb, scat(a, sc("pair of "), nm)) || seq(sb, scat(a, sc("set of "), nm))) {
            ext_add(a, out, x->prop);
            if (!strcmp(x->name, "alchemy smock")) ext_add(a, out, "acid_res");
        }
    }
}

static int cmp_jstr(const void *x, const void *y) {
    S a = (*(Jv *const *)x)->s, b = (*(Jv *const *)y)->s;
    int n = a.n < b.n ? a.n : b.n, c = n ? memcmp(a.p, b.p, n) : 0;
    return c ? c : a.n - b.n;
}

static Jv *sorted_keys(Arena *a, Jv *set, Jv *minus, Jv *only) {  /* the keys of set, without minus's, within only's */
    Jv *out = jv_arr(a);
    for (int i = 0; i < set->n; i++) {
        if (minus && jv_getS(minus, set->k[i])) continue;
        if (only && !jv_getS(only, set->k[i])) continue;
        jv_push(a, out, jv_str(a, set->k[i]));
    }
    if (out->n > 1) qsort(out->v, out->n, sizeof *out->v, cmp_jstr);
    return out;
}
