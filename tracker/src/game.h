/* One tracked game (game.c): a bundle's recordings through the tracker, its levels classified, its timeline (rows and
 * summary) as JSON values for the steps after it (reconcile.c, snap.c). */
#ifndef TRACKER_GAME_H
#define TRACKER_GAME_H
#include "jv.h"
#include "frames.h"

typedef struct {
    Arena A;
    Jv *game, *rows, *summary, *c;
    char *dir, *dump;
    char err[256];
} Gm;

typedef struct {
    const char *version, *role, *race, *gender, *align;  /* NULL: unknown */
    int wizard, ll;
    int64_t turns;            /* the game's length, NONE unknown: a session past it belongs to another game */
    const char *dump;         /* the dump to reconcile the end with, NULL none */
    const int64_t *probe;     /* frames to snapshot the tracker at (tests) */
    int nprobe;
    int every;                /* a step after every frame (an engine recording: one frame for each key) */
} GmOpts;

/* 0, or -1 with err set ('no recording of this game', 'skipped: N decompressed bytes', ...) */
int gm_track(Gm *g, const char *dir, int64_t max_bytes, int use_dump, int every);
int gm_run(Gm *g, uint8_t **bufs, const int64_t *lens, int n, const GmOpts *o);  /* the sessions of one game, in order */
void gm_free(Gm *g);
/* the tests' entry (binding.py): recordings in memory and options as JSON -> rows, summary, header, end state, probes */
const char *ct_track(const uint8_t *const *bufs, const int64_t *lens, int n, const char *opts, int64_t optn, int64_t *len);
uint8_t *gm_read_session(const char *path, int64_t *len);  /* one bz2 recording, decompressed */
Levels *lv_new(void);
void lv_free(Levels *lv);
void lv_new_session(Levels *lv, int s);
const char *lv_export(Levels *l, const uint8_t **maps, int64_t *nmaps);
#endif
