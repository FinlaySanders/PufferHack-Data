/* game.h: a bundle (ingest.py: game.json, the recordings named in its sessions, dump.txt) tracked */
#include <bzlib.h>
#include "game.h"
#include "levels.h"
#include "reconcile.h"
#include "track.h"

static char *slurp(const char *path, int64_t *n) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    int64_t len = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *p = malloc(len + 1);
    if (fread(p, 1, len, f) != (size_t)len) { free(p); fclose(f); return NULL; }
    fclose(f);
    p[len] = 0;
    *n = len;
    return p;
}

/* every bz2 stream of a file, one after the other (a recording can be several concatenated) */
static uint8_t *bunzip(const char *src, int64_t n, int64_t *out_n, int64_t limit) {
    int64_t cap = n * 8 + (1 << 16), len = 0, pos = 0;
    uint8_t *out = malloc(cap);
    while (pos < n) {
        bz_stream z = {0};
        if (BZ2_bzDecompressInit(&z, 0, 0) != BZ_OK) break;
        z.next_in = (char *)src + pos; z.avail_in = (unsigned)(n - pos > 0x7fffffff ? 0x7fffffff : n - pos);
        int r;
        do {
            if (len == cap) { cap *= 2; out = realloc(out, cap); }
            z.next_out = (char *)out + len; z.avail_out = (unsigned)(cap - len > 0x7fffffff ? 0x7fffffff : cap - len);
            r = BZ2_bzDecompress(&z);
            len = (int64_t)((uint8_t *)z.next_out - out);
            if (len > limit) { BZ2_bzDecompressEnd(&z); *out_n = len; return out; }
        } while (r == BZ_OK);
        pos = (int64_t)(z.next_in - src);
        BZ2_bzDecompressEnd(&z);
        if (r != BZ_STREAM_END) break;
    }
    *out_n = len;
    return out;
}

/* the first turn a session's status line shows, from a short pass over its first frames, or NONE */
static int64_t first_turn(const uint8_t *buf, int64_t n) {
    CtOut *o = ct_process(buf, n, 2000, 0, NULL);
    int64_t t = NONE;
    if (o && o->json)
        for (int64_t i = 0; i < o->nframes; i++)
            if (o->cols[2 * o->nframes + i] > 0) { t = o->cols[2 * o->nframes + i]; break; }
    if (o) ct_free(o);
    return t;
}

/* the longest run of sessions whose first turns never go back, ending as late as it can */
static void session_chain(const int64_t *firsts, int n, int64_t turns, uint8_t *keep) {
    size_t sz = (size_t)(n > 0 ? n : 0) + 1;
    int *idx = malloc(sz * sizeof *idx), *best = calloc(sz, sizeof *best), *prev = malloc(sz * sizeof *prev), m = 0;
    for (int i = 0; i < n; i++) {
        keep[i] = firsts[i] == NONE;
        if (firsts[i] != NONE && (turns == NONE || firsts[i] <= turns)) idx[m++] = i;
    }
    int top = 0;
    for (int a = 0; a < m; a++) {
        int i = idx[a];
        best[i] = 1; prev[i] = -1;
        for (int b = 0; b < a; b++) {
            int j = idx[b];
            if (firsts[j] <= firsts[i] && best[j] + 1 >= best[i]) { best[i] = best[j] + 1; prev[i] = j; }
        }
        if (best[i] > top) top = best[i];
    }
    if (m) {
        int i = -1;
        for (int a = 0; a < m; a++) if (best[idx[a]] == top) i = idx[a];
        for (; i >= 0; i = prev[i]) keep[i] = 1;
    }
    free(idx); free(best); free(prev);
}

static const char *const XROLE[][2] = {{"Arc", "Archeologist"}, {"Bar", "Barbarian"}, {"Cav", "Caveman"}, {"Hea", "Healer"},
    {"Kni", "Knight"}, {"Mon", "Monk"}, {"Pri", "Priest"}, {"Rog", "Rogue"}, {"Ran", "Ranger"}, {"Sam", "Samurai"},
    {"Tou", "Tourist"}, {"Val", "Valkyrie"}, {"Wiz", "Wizard"}};
static const char *const XRACE[][2] = {{"Hum", "human"}, {"Elf", "elf"}, {"Dwa", "dwarf"}, {"Gno", "gnome"}, {"Orc", "orc"}};
static const char *const XGEN[][2] = {{"Mal", "male"}, {"Fem", "female"}};
static const char *const XALIGN[][2] = {{"Law", "lawful"}, {"Neu", "neutral"}, {"Cha", "chaotic"}};

static const char *xmap(Arena *a, const char *const (*t)[2], int n, Jv *v, int keep) {
    S s = jv_s(v);
    if (!s.p || !s.n) return NULL;
    for (int i = 0; i < n; i++) if (seqc(s, t[i][0])) return t[i][1];
    if (!keep) return NULL;
    char *c = aalloc(a, s.n + 1);
    memcpy(c, s.p, s.n); c[s.n] = 0;
    return c;
}

static const char *cstr0(Arena *a, S s) { char *c = aalloc(a, s.n + 1); memcpy(c, s.p, s.n); c[s.n] = 0; return c; }

int gm_track(Gm *g, const char *dir, int64_t max_bytes, int use_dump, int every) {
    Arena *A = &g->A;
    char path[4096];
    int64_t n;
    snprintf(path, sizeof path, "%s/game.json", dir);
    char *txt = slurp(path, &n);
    if (!txt) { snprintf(g->err, sizeof g->err, "no game.json"); return -1; }
    g->game = jv_parse(A, txt, n);
    free(txt);
    if (!g->game) { snprintf(g->err, sizeof g->err, "game.json does not parse"); return -1; }
    snprintf(path, sizeof path, "%s/dump.txt", dir);
    FILE *df = fopen(path, "rb");
    if (df) { fclose(df); g->dump = (char *)cstr0(A, sc(path)); }
    Jv *ss = jv_get(g->game, "sessions");
    int ns = ss ? ss->n : 0;
    if (!ns) { snprintf(g->err, sizeof g->err, "ValueError: no recording of this game"); return -1; }
    uint8_t **bufs = calloc(ns, sizeof *bufs);
    int64_t *lens = calloc(ns, sizeof *lens), total = 0;
    for (int i = 0; i < ns; i++) {
        S f = jv_s(ss->v[i]);
        snprintf(path, sizeof path, "%s/%.*s", dir, f.n, f.p);
        char *raw = slurp(path, &n);
        if (!raw) { snprintf(g->err, sizeof g->err, "cannot read %.*s", f.n, f.p); return -1; }
        bufs[i] = bunzip(raw, n, &lens[i], max_bytes - total);
        free(raw);
        total += lens[i];
        if (total > max_bytes) {
            for (int j = 0; j <= i; j++) free(bufs[j]);
            free(bufs); free(lens);
            snprintf(g->err, sizeof g->err, "GameTimeout: skipped: over %lld decompressed bytes", (long long)max_bytes);
            return -1;
        }
    }
    Jv *gm = g->game;
    S ver = jv_s(jv_get(gm, "version"));
    GmOpts o = {ver.p ? cstr0(A, ver) : NULL, xmap(A, XROLE, 13, jv_get(gm, "role"), 1), xmap(A, XRACE, 5, jv_get(gm, "race"), 1),
                xmap(A, XGEN, 2, jv_get(gm, "gender0"), 0), xmap(A, XALIGN, 3, jv_get(gm, "align0"), 0), 0, 1,
                jv_i(jv_get(gm, "turns"), NONE), use_dump ? g->dump : NULL, NULL, 0, every};
    int r = gm_run(g, bufs, lens, ns, &o);
    for (int i = 0; i < ns; i++) free(bufs[i]);
    free(bufs); free(lens);
    return r;
}

int gm_run(Gm *g, uint8_t **bufs, const int64_t *lens, int ns, const GmOpts *o) {
    Arena *A = &g->A;
    int multi = ns > 1;
    size_t nsz = ns > 0 ? (size_t)ns : 1;
    int64_t *firsts = malloc(nsz * sizeof *firsts);
    uint8_t *keep = malloc(nsz);
    for (int i = 0; i < ns; i++) firsts[i] = multi ? first_turn(bufs[i], lens[i]) : NONE;
    session_chain(firsts, ns, o->turns, keep);
    void *h = tk_new(o->version, o->wizard, o->ll, o->role, o->race, o->gender, o->align);
    if (o->nprobe) tk_probe(h, o->probe, o->nprobe);
    if (o->every) tk_every(h);
    Levels *lv = lv_new();
    for (int i = 0; i < ns; i++) {
        if (!keep[i]) continue;
        lv_new_session(lv, i);
        tk_session(h, bufs[i], lens[i], lv, i, multi);
    }
    int64_t jl;
    char *js = tk_json(h, &jl);
    tk_free(h);
    g->c = jv_parse(A, js, jl);
    free(js);
    if (!g->c) { lv_free(lv); snprintf(g->err, sizeof g->err, "tracker output does not parse"); return -1; }
    const uint8_t *maps;
    int64_t nmaps;
    const char *ex = lv_export(lv, &maps, &nmaps);
    Jv *exj = jv_parse(A, ex, strlen(ex));
    uint8_t *mcopy = aalloc(A, nmaps + 1);
    if (nmaps) memcpy(mcopy, maps, nmaps);
    lv_free(lv);
    Jv *c = g->c;
    g->rows = jv_get(c, "rows");
    LvClass *cls = lv_classify(A, exj, mcopy, jv_get(c, "lvmsgs"));
    lv_annotate(A, exj, cls, g->rows);
    /* the summary */
    Jv *sm = jv_obj(A), *last_inv = NULL, *last_props = NULL;
    for (int i = 0; i < g->rows->n; i++) {
        Jv *x;
        if ((x = jv_get(g->rows->v[i], "inv"))) last_inv = x;
        if ((x = jv_get(g->rows->v[i], "props"))) last_props = x;
    }
    Jv *lastrow = g->rows->n ? g->rows->v[g->rows->n - 1] : NULL;
    jv_set(A, sm, "hero", jv_copy(A, jv_get(c, "hero")));
    jv_set(A, sm, "turns", jv_int(A, g->rows->n));
    jv_set(A, sm, "final_turn", lastrow ? jv_get(lastrow, "turn") : &JNULL);
    jv_set(A, sm, "final_stats", lastrow ? jv_get(lastrow, "stats") : &JNULL);
    jv_set(A, sm, "final_inv", last_inv ? last_inv : &JNULL);
    jv_set(A, sm, "final_props", last_props ? last_props : &JNULL);
    static const char *const KEYS[] = {"conduct", "disco", "called", "spells", "final_identified", "final_contents",
        "final_attributes", "luck_obs", "end_f", "disco_doubt", "messages", "windows", "panels"};
    for (int i = 0; i < (int)(sizeof KEYS / sizeof *KEYS); i++) {
        Jv *x = jv_get(c, KEYS[i]);
        jv_set(A, sm, KEYS[i], x ? x : &JNULL);
    }
    g->summary = sm;
    free(firsts); free(keep);
    if (o->dump) {
        Jv *d = rc_dump(A, o->dump);
        if (d) {
            Jv *rec = rc_reconcile(A, c, g->rows, d);
            jv_set(A, sm, "reconcile", rec);
            jv_set(A, sm, "annotated_items", jv_int(A, rc_annotate(A, g->rows, jv_get(rec, "identities"))));
        }
    }
    return 0;
}

void gm_free(Gm *g) { afree(&g->A); }

uint8_t *gm_read_session(const char *path, int64_t *len) {
    int64_t n;
    char *raw = slurp(path, &n);
    if (!raw) return NULL;
    uint8_t *b = bunzip(raw, n, len, (int64_t)1 << 40);
    free(raw);
    return b;
}

static const char *ostr(Arena *a, Jv *o, const char *k) { S s = jv_s(jv_get(o, k)); return s.p ? cstr0(a, s) : NULL; }

const char *ct_track(const uint8_t *const *bufs, const int64_t *lens, int n, const char *opts, int64_t optn, int64_t *len) {
    static Buf out;
    Gm g = {0};
    Arena *A = &g.A;
    Jv *o = jv_parse(A, opts, optn), *pr = jv_get(o, "probes");
    int64_t *probe = aalloc(A, ((pr ? pr->n : 0) + 1) * sizeof *probe);
    for (int i = 0; pr && i < pr->n; i++) probe[i] = jv_i(pr->v[i], 0);
    GmOpts go = {ostr(A, o, "version"), ostr(A, o, "role"), ostr(A, o, "race"), ostr(A, o, "gender"), ostr(A, o, "align"),
                 jv_truth(jv_get(o, "wizard")), jv_truth(jv_get(o, "ll")), jv_i(jv_get(o, "turns"), NONE), ostr(A, o, "dump"),
                 probe, pr ? pr->n : 0, jv_truth(jv_get(o, "every"))};
    out.n = 0;
    if (gm_run(&g, (uint8_t **)bufs, lens, n, &go) < 0) {
        bs(&out, "{\"error\":"); bstr(&out, sc(g.err)); bs(&out, "}");
    } else {
        Jv *c = g.c, *r = jv_obj(A), *h = jv_obj(A), *t = jv_obj(A), *ss = jv_get(c, "sessions");
        Jv *s0 = ss && ss->n ? ss->v[0] : NULL;
        int64_t frames = 0;
        for (int i = 0; ss && i < ss->n; i++) frames += jv_i(jv_get(ss->v[i], "frames"), 0);
        static const char *const HK[] = {"interface", "rows", "cols"};
        for (int i = 0; i < 3; i++) jv_set(A, h, HK[i], s0 && jv_get(s0, HK[i]) ? jv_get(s0, HK[i]) : &JNULL);
        jv_set(A, h, "version", jv_get(c, "version"));
        jv_set(A, h, "hero", jv_get(c, "hero"));
        jv_set(A, h, "frames", jv_int(A, frames));
        if (n > 1) jv_set(A, h, "sessions", ss);
        static const char *const TK[] = {"end_inv", "inv_order", "disco", "conduct", "end_props", "end_pending", "end_f"};
        for (int i = 0; i < 7; i++) jv_set(A, t, TK[i], jv_get(c, TK[i]) ? jv_get(c, TK[i]) : &JNULL);
        jv_set(A, r, "header", h);
        jv_set(A, r, "rows", g.rows);
        jv_set(A, r, "summary", g.summary);
        jv_set(A, r, "tracker", t);
        jv_set(A, r, "probes", jv_get(c, "probes") ? jv_get(c, "probes") : jv_arr(A));
        jv_dump(&out, r);
    }
    gm_free(&g);
    *len = out.n;
    return out.p;
}
