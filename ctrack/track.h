/* The state tracker (tracker/state.py): the structures every rule module shares. One Tracker per game; everything it
 * owns lives in its arena. */
#ifndef CTRACK_TRACK_H
#define CTRACK_TRACK_H
#include "doname.h"
#include "frames.h"
#include "rx.h"

/* slots: the W_* of doname.h, then the ones a worn suffix resolves to */
enum { S_AMULET = W_N, S_BLINDFOLD, S_ARMOR, S_BODY, S_CLOAK, S_HELMET, S_GLOVES, S_BOOTS, S_SHIELD, S_SHIRT, S_N };
extern const char *const SLOT_NAME[S_N];

/* how an item's text is known ('k') */
enum { K_LINE, K_LINEP, K_SEEN, K_SEEN_CUT, K_TEMPLATE, K_PLACEHOLDER, K_RENAMED, K_RESTORED, K_MSG, K_INFERRED, K_AC_INFERRED,
       K_PREDICTED, K_STATUS, K_N };
extern const char *const CONF_NAME[K_N];

typedef struct { S *v; int n, cap; } Strs;

typedef struct TItem {
    uint8_t l, c, k, nw, w[8];
    uint8_t u, qu, cut, in_partial, has_seen;
    S t, why, rwhy;
    Name *d;
    int64_t q, f, in_seen[3];
    Strs *in;  /* shared with the stash entry or the slot it came from; NULL: contents never seen */
} TItem;

typedef struct { Strs *in; int in_partial; int into; } StashEnt;  /* into: the letter it sits in, 0 none */
typedef struct { BaseKey k; StashEnt *v; int n, cap; } Stash;

/* a container named by the game: an inventory letter, or the stash key of one on the floor */
typedef struct { int kind; uint8_t l; BaseKey k; } CRef;  /* kind 0 none, 1 letter, 2 key */

/* a getobj prompt whose answer the screen may not show */
typedef struct Sel {
    S verb, how;
    uint8_t cands[56], letter;
    int ncands, n_after, has_removed;
    int64_t f, turn, removed_n;
    TItem *removed;
} Sel;
typedef struct { Sel *sel; int64_t n, f; S why; } Pending;

/* the status values kept (Tracker.stats): numbers by the K_* of frames.h, has = which are set */
typedef struct {
    uint32_t has;
    int64_t v[NK];
    S st, title, loc;
    const char *align, *dungeon, *hunger, *enc;
    int has_st, has_title, has_loc, conds[13], nconds, any;
} TStats;

typedef struct { int on, f_set; int64_t f, ac0; uint8_t cands[56]; int ncands, wear; } AcWatch;

typedef struct { TItem *slot[54]; uint8_t order[54]; int n; } Inv;  /* a dict by letter that keeps insertion order */
typedef struct { S k, name, called; } Disco;
typedef struct { S k, v; } KV;

typedef struct Tracker {
    Arena A, T;  /* T: scratch, emptied before each event */
    int64_t inv_ver, turn, f, last_full, lastinvnr;
    int inv_changed, v34, wizard, curses, emit_ll;
    S version;
    Msg **msgs;
    int nmsgs;
    Inv inv;
    TItem *recent_removed[54];
    uint8_t ever[54];
    VEC(Stash) stash;
    Sel *sel;
    VEC(Pending *) pending;
    TStats stats;
    VEC(S) log;  /* one JSON object each */
    int last_throw;
    int64_t last_throw_f, resume;
    AcWatch ac_watch;
    VEC(Disco) disco;
    VEC(KV) called;
    /* container_alts */
    uint8_t alts[54];
    int nalts;
    int64_t alts_f;
} Tracker;

static inline void changed(Tracker *tr) { tr->inv_changed = 1; tr->inv_ver++; }
#define EACH(tr, it) for (int i_ = 0; i_ < (tr)->inv.n; i_++) for (TItem *it = (tr)->inv.slot[letord((tr)->inv.order[i_])]; it; it = NULL)

/* ---- items.c: inventory primitives */
int let52(int c);    /* index in a-zA-Z, -1 */
int letord(int c);   /* index in INVLETS, -1 */
void strs_push(Arena *a, Strs *s, S x);
void strs_del(Strs *s, int j);
TItem *inv_get(Tracker *tr, int l);
TItem *mk_item(Tracker *tr, int l, S text, int conf, int cls, int cut, int64_t quan);
void slots(Tracker *tr, const Name *d, int cls, uint8_t *out, uint8_t *n);
void inv_put(Tracker *tr, TItem *it);
void inv_del(Tracker *tr, int l);
void set_item(Tracker *tr, TItem *it, S why);
void resfx(Tracker *tr, TItem *o);
TItem *tr_remove(Tracker *tr, int l, S why, int64_t n);
void restore(Tracker *tr, TItem *snap, int64_t n, S why);
int container_letter(Tracker *tr, S text, int empty);  /* empty: -1 unknown, 0, 1; returns a letter or 0 */
CRef container_ref(Tracker *tr, S text, int empty);
void contents_add(Tracker *tr, CRef c, S text);
int contents_remove(Tracker *tr, CRef c, const Name *d);
int predict_letter(Tracker *tr);
void set_quan(Tracker *tr, TItem *it, int64_t q);
TItem *copy_item(Tracker *tr, const TItem *it);
int is_container(Tracker *tr, S base);
int find(Tracker *tr, S text, const uint8_t *cands, int ncands, int loose, int xname, uint8_t *hits, Name *d);
int pick(Tracker *tr, const uint8_t *hits, int n);
void placeholder(Tracker *tr, int l, int cls, S why);
void learn_rename(Tracker *tr, TItem *old, TItem *new);
void rename_item(Tracker *tr, TItem *it, S base, S called);
void learn_type(Tracker *tr, S appearance, S name, S why);
void call_type(Tracker *tr, S appearance, S name);
int has_slot(const TItem *it, int w);
void del_slot(TItem *it, int w);
void add_slot(TItem *it, int w);

/* ---- select.c: getobj selections, prompt brackets, AC inference */
int verb_member(Tracker *tr, S verb, TItem *it, const char *cls_full);  /* 1, 0, -1 unknown */
int armor_ac(Tracker *tr, TItem *it);                                    /* NONE when the display does not tell */
void set_sel(Tracker *tr, S verb, const uint8_t *cands, int n, int64_t f, int ans);
void resolve_sel_letter(Tracker *tr, int l, S how);
int resolve_sel(Tracker *tr, S text, S how, int xname);
void use_selected(Tracker *tr, S why, int64_t n, const char *verb);
void bracket_resync(Tracker *tr, S verb, const uint8_t *lets, int n);
void check_ac(Tracker *tr);
void log_ev(Tracker *tr, const char *ev, const char *key, S val);

/* ---- rules.c */
void wear(Tracker *tr, int l, int live);
void unwear(Tracker *tr, int l, int live);

#endif
