/* What the frame layer (frames.c) hands the state tracker: the messages, windows, panels, status readings and events of
 * one session. */
#ifndef TRACKER_FRAMES_H
#define TRACKER_FRAMES_H
#include "base.h"

typedef struct { int t, l, b, r; } Box;
typedef struct { Box msg, map, status, inv; } Layout;

typedef struct { int kind; uint8_t letter; S text; int sel, cls, cut; } Item;  /* kind 0 item, 1 header, 2 line */
typedef struct {
    const char *kind, *term;
    S title;
    Item *items;
    int nitems, page, npages, box[4];
    int64_t f, f_last, t, turn;
} Win;

typedef struct { int64_t f, t, turn; S text; int more, src, page, typed, dead, prompt; } Msg;  /* src 0 tty, 1 curses, 2 curses-dialog */

enum { K_ST_RAW, K_DX, K_CO, K_IN, K_WI, K_CH, K_HP, K_HPMAX, K_PW, K_PWMAX, K_AC, K_XL, K_EXP, K_HD, K_GOLD, K_DEPTH,
       K_SCORE, K_TURN, K_HOME, NK };
typedef struct {
    uint32_t has;
    int64_t v[NK], score_edge;
    S title, st, loc;
    const char *align, *dungeon, *hunger, *enc;
    int has_title, has_st, has_loc, has_score_edge, gold_sym, edge_cut, cond_more, truncated, tail[4], ntail, conds[13], nconds;
} Status;
#define SET(o, k, val) ((o)->has |= 1u << (k), (o)->v[k] = (val))
#define HAS(o, k) (((o)->has >> (k)) & 1)
extern const char *const COND_NAMES[13];

typedef struct { int64_t f, turn; int type; Layout lay; } Event;  /* 0 end, 1 layout, 2 restore, 3 new_game */
/* one per frame: the hero's cell when the cursor sat on the '@' in the map (else -1), and the 7x7 of map cells around
   the last such cell (cy, cx; 0 outside the map, a DEC wall as '|'), with the turn and depth shown then */
typedef struct { int32_t turn; int16_t hy, hx, cy, cx, depth; uint8_t c[49]; } Scene;
typedef struct { int64_t f, turn; Item *items; int n, full, width; } Panel;
typedef struct { int64_t f; Status *st; int partial; } StEnt;

typedef struct {
    int rows, cols, curses;
    int64_t nframes;
    const int64_t *t, *turn;  /* per frame */
    Msg **msgs;               /* by frame */
    Win **wins;
    Panel *panels;
    StEnt *status;
    Event **events;           /* by frame */
    Scene *scenes;            /* per frame */
    int nmsgs, nwins, npanels, nstatus, nevents;
    Arena A;                  /* owns every string above; the receiver may take it (and zero it here) to keep them */
} Game;
typedef void (*GameFn)(void *ud, Game *g);

typedef struct Levels Levels;
typedef struct { int64_t nframes; int64_t *cols; char *json; int64_t json_len; } CtOut;
CtOut *ct_process(const uint8_t *buf, int64_t n, int64_t max_frames, int capture, Levels *lv);
void ct_game(const uint8_t *buf, int64_t n, int64_t max_frames, Levels *lv, GameFn fn, void *ud);
void ct_free(CtOut *o);
const char *ct_status(S *lines, int n, const uint8_t *edge, int64_t *len);
void ct_size(const uint8_t *buf, int64_t n, int *rows, int *cols, int *utf8);  /* the screen a recording needs */
#endif
