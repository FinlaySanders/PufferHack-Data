/* phtrack: a game bundle (ingest.py) through the tracker.
 *   phtrack DIR OUT TRACKER        the game's trajectory to OUT (gzipped, schema 2; TRACKER: the tracker's version, kept
 *                                  in its header) and one line of JSON on stdout: how it went, and the end against the dump
 *   phtrack DIR OUT TRACKER SUMMARY [--frames]   and the timeline's summary to SUMMARY (scoreboard.py); --frames: a step
 *                                  after every frame, not one a turn (an engine recording has a frame for each key)
 *   phtrack DIR --check            the end of the game against its dump (check.py): one line of JSON
 *   phtrack DIR --messages         every message of the recordings with its turn, one 'TURN<TAB>TEXT' line each
 *   phtrack DIR --timeline OUT     the rows and summary as JSON (development) */
#include <time.h>
#include "game.h"
#include "snap.h"
#include "check.h"
#include "frames.h"

#define MAX_BYTES ((int64_t)2 << 30)  /* decompressed bytes of a game: bigger games are skipped */

static const char *const HEAD[] = {"gameid", "id", "source", "name", "version", "role", "race", "gender0", "align0", "death", "turns",
    "maxlvl", "deathlev", "deathdnum", "achieve", "conduct", "points", "starttime", "endtime"};

static int has_flag(int argc, char **argv, const char *f) { for (int i = 2; i < argc; i++) if (!strcmp(argv[i], f)) return 1; return 0; }

static void print(Jv *v) { Buf b = {0}; jv_dump(&b, v); bput(&b, "\n", 1); fwrite(b.p, 1, b.n, stdout); free(b.p); }

static int messages(const char *dir) {
    Arena A = {0}, B = {0};  /* the game's fields; each session's frames */
    char path[4096];
    snprintf(path, sizeof path, "%s/game.json", dir);
    FILE *f = fopen(path, "rb");
    if (!f) return 1;
    Buf t = {0};
    char buf[1 << 16];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f))) bput(&t, buf, n);
    fclose(f);
    Jv *g = jv_parse(&A, t.p, t.n), *ss = jv_get(g, "sessions");
    free(t.p);
    for (int i = 0; ss && i < ss->n; i++) {
        S s = jv_s(ss->v[i]);
        snprintf(path, sizeof path, "%s/%.*s", dir, s.n, s.p);
        int64_t len;
        uint8_t *b = gm_read_session(path, &len);
        if (!b) continue;
        CtOut *o = ct_process(b, len, 0, 1, NULL);
        free(b);
        Jv *j = o && o->json ? jv_parse(&B, o->json, o->json_len) : NULL;
        Jv *ms = jv_get(j, "messages");
        Buf out = {0};
        for (int k = 0; ms && k < ms->n; k++) {
            Jv *m = ms->v[k], *tu = jv_get(m, "turn");
            if (tu && tu->t == J_INT) bi(&out, tu->i); else bs(&out, "-");
            bput(&out, "\t", 1);
            S x = jv_s(jv_get(m, "text"));
            for (int c = 0; c < x.n; c++) { char ch = x.p[c] == '\n' || x.p[c] == '\t' ? ' ' : (char)x.p[c]; bput(&out, &ch, 1); }
            bput(&out, "\n", 1);
        }
        fwrite(out.p, 1, out.n, stdout);
        free(out.p);
        if (o) ct_free(o);
        areset(&B);
    }
    afree(&A);
    afree(&B);
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: phtrack DIR OUT TRACKER [SUMMARY [--frames]] | phtrack DIR --timeline OUT\n"); return 2; }
    if (!strcmp(argv[2], "--messages")) return messages(argv[1]);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    Gm g = {0};
    Arena *A = &g.A;
    Jv *q = jv_obj(A);
    jv_set(A, q, "dir", jv_strc(A, argv[1]));
    int check = !strcmp(argv[2], "--check");
    if (gm_track(&g, argv[1], MAX_BYTES, !check && !has_flag(argc, argv, "--no-dump"), has_flag(argc, argv, "--frames")) < 0) {
        if (check) { printf("{\"games\":1,\"errors\":1}\n"); fprintf(stderr, "%s %s\n", argv[1], g.err); gm_free(&g); return 0; }
        if (g.game) { jv_set(A, q, "gameid", jv_get(g.game, "gameid")); jv_set(A, q, "id", jv_get(g.game, "id")); }
        jv_set(A, q, "error", jv_strc(A, g.err));
        print(q);
        gm_free(&g);
        return 1;
    }
    if (check) {
        print(ck_game(&g));
        gm_free(&g);
        return 0;
    }
    if (!strcmp(argv[2], "--timeline")) {
        Jv *o = jv_obj(A);
        jv_set(A, o, "rows", g.rows);
        jv_set(A, o, "summary", g.summary);
        Buf b = {0};
        jv_dump(&b, o);
        FILE *f = fopen(argv[3], "w");
        fwrite(b.p, 1, b.n, f);
        fclose(f);
        free(b.p);
        gm_free(&g);
        return 0;
    }
    jv_set(A, q, "gameid", jv_get(g.game, "gameid") ? jv_get(g.game, "gameid") : &JNULL);
    jv_set(A, q, "id", jv_get(g.game, "id") ? jv_get(g.game, "id") : &JNULL);
    Jv *rec = jv_get(g.summary, "reconcile");
    if (rec) {
        Jv *inv = jv_get(rec, "inventory"), *st = jv_get(rec, "status"), *items = jv_obj(A);
        jv_set(A, q, "complete", jv_get(rec, "complete"));
        jv_set(A, q, "final_turn", jv_get(rec, "final_turn"));
        jv_set(A, q, "status_equal", jv_get(st, "equal") ? jv_get(st, "equal") : &JNULL);
        static const char *const K[] = {"dumplog_items", "tracker_items", "both"};
        for (int i = 0; i < 3; i++) jv_set(A, items, K[i], jv_get(inv, K[i]) ? jv_get(inv, K[i]) : &JNULL);
        jv_set(A, q, "items", items);
    }
    Jv *head = jv_obj(A);
    for (int i = 0; i < (int)(sizeof HEAD / sizeof *HEAD); i++) jv_set(A, head, HEAD[i], jv_get(g.game, HEAD[i]) ? jv_get(g.game, HEAD[i]) : &JNULL);
    jv_set(A, head, "tracker", jv_strc(A, argc > 3 ? argv[3] : ""));
    char tmp[4096];
    snprintf(tmp, sizeof tmp, "%s.t", argv[2]);
    int64_t n = sn_write(A, g.rows, g.summary, head, tmp);
    if (n < 0 || rename(tmp, argv[2])) {
        jv_set(A, q, "error", jv_strc(A, "OSError: cannot write the trajectory"));
        print(q);
        gm_free(&g);
        return 1;
    }
    jv_set(A, q, "steps", jv_int(A, n));
    if (argc > 4) { /* SUMMARY: the timeline's summary (the end-of-game comparison with the dump among it), for scoreboard.py */
        Buf sb = {0};
        jv_dump(&sb, g.summary);
        FILE *f = fopen(argv[4], "w");
        if (!f || fwrite(sb.p, 1, sb.n, f) != (size_t)sb.n)
            jv_set(A, q, "error", jv_strc(A, "OSError: cannot write the summary"));
        if (f) fclose(f);
        free(sb.p);
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    jv_set(A, q, "ms", jv_int(A, (int64_t)((t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_nsec - t0.tv_nsec) / 1000000)));
    print(q);
    gm_free(&g);
    return 0;
}
