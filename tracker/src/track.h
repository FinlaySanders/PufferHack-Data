/* The state tracker: the structures every rule module shares. One Tracker per game; everything it
 * owns lives in its arena. */
#ifndef TRACKER_TRACK_H
#define TRACKER_TRACK_H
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
    uint8_t u, qu, cut, in_partial, has_seen;  /* u: any field may have changed unseen */
    uint8_t uc;  /* only its charge count may have changed unseen: a use whose letter was never shown (spend_charge) */
    uint8_t ul, ub, ut, ue, ur;  /* only these may have: the letter (a predicted one), BUC, the type or its look, the enchantment,
                                   * a partly eaten remainder */
    int32_t qdn, qup;  /* the count may be up to qdn fewer or qup more than q: uses whose letter was never shown */
    uint8_t us;  /* not shown since a restored session began: no doubt of its own, the ledgers' (ledger.c carried) */
    uint8_t rk, idd;  /* the hero knows its proofing (kit item, identified); fully identified (enchantment/charges known too) */
    uint8_t load;  /* a lone gray stone lifted as only a loadstone is (rules.c lifted_load) */
    S t, why, rwhy;
    Name *d;
    int64_t q, f, in_seen[3];
    Strs *in;  /* shared with the stash entry or the slot it came from; NULL: contents never seen */
    int cid;  /* the container's own number once something was put in it as a container, 0 before */
    int32_t ug[6], gclear[3]; uint8_t nug;  /* the unseen events it may have been touched by (Tracker.doubts), while its flag for them stays;
                                             gclear: by kind (BUC, charges, count), the events there were when its flag was last seen clear */
} TItem;

/* an unseen event whose effect on the items the screen never settled, kept so a start can draw it by the game's rule: a curse
   (sit.c rndcurse; a: the non-gold items carried then), a charge spent by one of its candidates (a: 1) or charged to a guess (a:
   the letter guessed), a use of a items from one of its candidates or charged to a guess (b: the letter guessed) */
enum { DB_CURSE, DB_CHARGE, DB_CHARGE_GUESS, DB_USE, DB_USE_GUESS };
typedef struct { int k; int64_t t, a, b; } Doubt;

typedef struct { Strs *in; uint8_t in_partial; int into, cid; } StashEnt;  /* into: the cid of the container it sits in, 0 none */
typedef struct { BaseKey k; StashEnt *v; int n, cap; } Stash;
typedef struct { BaseKey k; StashEnt e; int64_t f; } Astray;  /* a list a listing showed belongs to an alike container */

/* a container named by the game: an inventory letter, or the stash key of one on the floor */
typedef struct { int kind; uint8_t l; BaseKey k; } CRef;  /* kind 0 none, 1 letter, 2 key */

/* a getobj prompt whose answer the screen may not show */
typedef struct Sel {
    S verb, how, dip_text;
    uint8_t cands[56], letter, dip_obj, wear_cands[56];
    int ncands, n_after, has_removed, answered, stale, confirmed, has_dip, nwear, displayed, dip_used, has_mix;  /* answered: -1 not yet */
    int64_t f, turn, removed_n, mix;
    TItem *removed;
    S learned; /* the type an identifying message named before the choice was known (ident.c) */
    int meal_pending; /* an eat answered, its item not yet known: the food conducts wait for it (meal_counted) */
    int rotten; /* ... and it was rotten food, which some of the candidates cannot be */
    int meal_guess; /* ... and what was counted for it meanwhile, plus 1 (meal_breaks) */
    int meal_part; /* ... and what the candidates partly eaten already would break, plus 1 */
    int meal_lo, meal_hi; /* ... and the least and most any candidate would break */
    int zap_pending; /* a zap answered, its wand not yet known: the charge waits for it (spend_charge); 2: a NODIR wand's only */
    uint64_t charge_u; /* ... and the candidates it flagged uc meanwhile, by letord */
    int map_done; /* scene.c looked at what the map showed of this read */
    uint8_t pen, pens; /* a write on: the magic marker applied (write.c dowrite); pens: one of several, not known which */
    uint8_t tie[56]; int ntie; /* the letter a guess among alike stacks (resolve_sel): the others may be the one used */
} Sel;
typedef struct { Sel *sel; int64_t n, f; S why; } Pending;
/* a throw of the last few: the stacks it may have left (one when the screen told which), the one charged (0: none), how
 * many of it still lie where they fell; named: a hit or miss line told its kind */
typedef struct { Sel *sel; uint8_t cands[56]; int ncands, letter, seen, named; int64_t n, out, hit, miss, f, turn; TItem *snap; } Toss;
typedef struct { int on, kind; S look, name; int64_t f; int more; } MapInf;  /* scene.c: a type the map showed, committed at the next message unless it contradicts */

/* the status values kept (Tracker.stats): numbers by the K_* of frames.h, has = which are set */
typedef struct {
    uint32_t has;
    int64_t v[NK];
    S st, title, loc;
    const char *align, *dungeon, *hunger, *enc;
    int has_st, has_title, has_loc, conds[13], nconds, any;
} TStats;

typedef struct { int on, f_set, fresh; int64_t f, ac0; uint8_t cands[56]; int ncands, wear; } AcWatch;  /* fresh: a status line with AC came since */

/* a container the game named, as the tracker holds it: the list is the item's or the kept one */
typedef struct { Strs **in; uint8_t *partial; TItem *it; int *into, *cid; } Cont;

typedef struct { int on, page, npages, sub; S title; const char *kind; int16_t start[256]; uint8_t start_has[256]; int64_t f; } WinCont;
typedef struct { int on, has_open; CRef c; int64_t f, open, turn; } CtxCont;  /* turn: when it opened */
typedef struct { int pg, sel, done; uint8_t l; S text; } LootRow;  /* sel 2: a count was typed */
typedef struct { int on, put, open, confirmed, more, stop; CRef c; int64_t turn; VEC(LootRow) rows; } LootSel;
typedef struct { int pg, cls; S text; } TakeRow;
typedef struct { int on, typed, types, type_menus; char set[24]; int64_t open; uint8_t page_has[256]; VEC(TakeRow) rows; } TakeView;  /* types 0 none, 1 all, 2 set; type_menus: one was seen */
typedef struct { int on, npages; CRef c; int64_t f; Strs *before; uint8_t page_has[256]; VEC(TakeRow) rows; } ContView;  /* a 'Contents of' window's pages */
typedef struct { int on; int64_t f, n; uint8_t lets[56]; int nlets; S verb; } GetObj;
typedef struct { int on; uint8_t pages[256], lets[256]; int npages; int64_t f_end; } Listing;
typedef struct { int letter; S text; } FinalItem;
typedef struct { S title; Strs in; } FinalCont;
typedef struct { int on; int64_t f; S verb, what; Msg *m; } FloorOffer;
typedef struct { int on; S verb; uint8_t lets[56]; int nlets; int64_t f; int answered; } WearLast;
typedef struct { int on, letter, floor; int64_t f; uint8_t cands[56]; int ncands; } Tin;

typedef struct { TItem *slot[54]; uint8_t order[54]; int n; } Inv;  /* a dict by letter that keeps insertion order */
typedef struct { S k, name, called; } Disco;
typedef struct { S k, v; } KV;

typedef struct { S role, race, gender, align; } Hero;
typedef struct { S species, name; int64_t seen, depth; const char *dungeon; int has_lvl, sure, tame; } Pet;  /* pets.c */
struct Props;
struct Luck;

typedef struct Tracker {
    Arena A, T;  /* T: scratch, emptied before each event */
    int64_t inv_ver, turn, pturn, f, last_full, lastinvnr;  /* pturn: the turn the frame before showed */
    int64_t restored;  /* a restored session's first turn not yet shown: the turn the one before ended on (NONE: none) */
    int inv_changed, wizard, curses, emit_ll;
    S version;
    Hero hero;
    struct Props *props;
    struct Luck *luck;
    Msg **msgs;
    int nmsgs;
    Inv inv;
    int hooa; int64_t hooa_t;  /* the letter of the helm a "Your mind oscillates" was said of (a helm of opposite alignment,
                                  known or not); the turn it was said while the wear was open */
    TItem *recent_removed[54], *lost[8];  /* lost: the last known items (rk, idd) that left the pack */
    int nlost;
    uint8_t ever[54], held[54], shown;  /* held: a real item was at the letter; shown: the line being set displays an item */
    int kit_min, kit_lo, kit_n;  /* letters every kit fills, letters seen to be kit, the first letter assigned after it (-1 unknown) */
    VEC(Stash) stash;
    Sel *sel;
    VEC(Pending *) pending;
    Sel *meals[4]; /* the meals whose conducts are a guess still */
    int nmeals;
    TStats stats;
    VEC(S) log;  /* one JSON object each */
    int last_throw;
    int64_t resume;
    Toss toss[12];
    int ntoss;
    int64_t back_f[54];  /* the frame a pick-up last put objects on the letter */
    int64_t whole_bite; /* the frame of a first bite's words that are said only of food not yet bitten (eat.c fprefx) */
    AcWatch ac_watch, worn_open[4];  /* worn_open: wears whose piece is one of several candidates, ac0 their AC bonus */
    VEC(Disco) disco;
    VEC(KV) called;
    Msg *cur_msg;
    int cur_i;  /* its index in msgs, -1 when it is not one of them */
    int64_t identify, adjust_bumped, poly_f, poly_turn;  /* frames, NONE */
    uint8_t pb0, pb1;  /* lift questions showed the pickup_burden option at Unencumbered, at most Burdened */
    VEC(S) disco_doubt;
    int64_t n_msgs, ended, end_f, end_turn, type_inventory, ac_at_prompt, score_ok, maxdepth;
    int end_q;  /* a disclosure question followed the end */
    int conduct[15]; /* CD_N */
    uint32_t cd_open; /* by CD_*: the counters that may have grown unseen (lower bounds) */
    int turn_seen;    /* a status line has shown the turn */
    int meal_slo[2], meal_shi[2]; /* how far below and above unvegan, unvegetarian the meals no line ever settled may leave them */
    int wish_open, wish_gap, wish_nothing; /* a wish asked (rules.c wish_prompt), its outcome shown, its answer so far nothing, nil or none */
    WinCont win_cont;
    CtxCont container;
    TakeView take_view;
    ContView cont_view;
    LootSel loot;
    int ncid, rumor;  /* rumor: 1 after "It reads:", 2 within the line read */
    int64_t rumor_page, rumor_f;
    VEC(Astray) astray;
    GetObj getobj;
    Listing listing;
    FloorOffer floor_offer;
    WearLast wear_last;
    Tin tin;
    uint8_t drop_sel[56];
    int ndrop_sel;  /* -1: none */
    VEC(FinalItem) final_identified;
    VEC(FinalCont) final_contents;
    VEC(S) final_attributes;
    int has_final_identified, has_final_contents, has_final_attributes;
    VEC(Pet) pets;
    int pets_changed;
    const Scene *scenes;  /* this session's, by frame (frames.c) */
    const StEnt *status;  /* this session's status lines, the one being read at st_i */
    int nstatus, st_i;
    int64_t nscenes;
    MapInf mapinf;
    int64_t pets_ranged;  /* the turn of the last throw, fire or direction prompt: a missile landing then was the hero's */
    /* container_alts */
    uint8_t alts[54];
    int nalts;
    int64_t alts_f;
    VEC(Doubt) doubts;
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
int armor_slot(Tracker *tr, S base);
void inv_put(Tracker *tr, TItem *it);
void inv_del(Tracker *tr, int l);
void set_item(Tracker *tr, TItem *it, S why);
void resfx(Tracker *tr, TItem *o);
TItem *tr_remove(Tracker *tr, int l, S why, int64_t n);
void restore(Tracker *tr, TItem *snap, int64_t n, S why);
int container_letter(Tracker *tr, S text, int empty);  /* empty: -1 unknown, 0, 1; returns a letter or 0 */
CRef container_ref(Tracker *tr, S text, int empty);
S drop_the(S t, int *mine);
void contents_add(Tracker *tr, CRef c, S text);
int contents_remove(Tracker *tr, CRef c, const Name *d);
void loot_mark(Tracker *tr, int put, const Name *d, const Msg *m);
void loot_msg(Tracker *tr, const Msg *m);
void loot_settle(Tracker *tr, int later);
int predict_letter(Tracker *tr);
void set_quan(Tracker *tr, TItem *it, int64_t q);
void may_lose(TItem *it, int64_t n);
int doubt_new(Tracker *tr, int k, int64_t a, int64_t b);
void doubt_tag(TItem *it, int id);
void unsure_clear(TItem *it);
void spend_charge(Tracker *tr, Sel *s, int nodir);
void charge_narrow(Tracker *tr, Sel *s, uint64_t fit);
void set_charges(Tracker *tr, TItem *it, int64_t r, int64_t c);
int nodir_wand(Tracker *tr, TItem *it);
TItem *copy_item(Tracker *tr, const TItem *it);
int is_container(Tracker *tr, S base);
int find(Tracker *tr, S text, const uint8_t *cands, int ncands, int loose, int xname, uint8_t *hits, Name *d);
int pick(Tracker *tr, const uint8_t *hits, int n);
void placeholder(Tracker *tr, int l, int cls, S why);
void learn_rename(Tracker *tr, TItem *old, TItem *new);
void rename_item(Tracker *tr, TItem *it, S base, S called);
void learn_type(Tracker *tr, S appearance, S name, S why);
void known_type(Tracker *tr, S name);
void meal_counted(Tracker *tr, Sel *s);   /* windows.c: the food conducts of an eat whose item is known */
void meal_gone(Tracker *tr, TItem *it);
void meal_named(Tracker *tr, Sel *s, S what);
void meal_bounds(Tracker *tr, int lo[2], int hi[2]);  /* windows.c: the meals' doubt on unvegan, unvegetarian (offsets) */
void meal_breaks_count(Tracker *tr, S what);
void call_type(Tracker *tr, S appearance, S name);
int cont(Tracker *tr, CRef c, Cont *o);
int cref_eq(const CRef *a, const CRef *b);
Strs *strs_new(Arena *a);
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
void check_ac(Tracker *tr, int final);
void worn_not(Tracker *tr, const uint8_t *lets, int n);
void log_ev(Tracker *tr, const char *ev, const char *key, S val);
void apply_pending(Tracker *tr, Pending *p, int l);
Pending *pending_of(Tracker *tr, Sel *s);
Toss *toss_of(Tracker *tr, Sel *s);
Toss *toss_set(Tracker *tr, Sel *s, const uint8_t *cands, int n);
void toss_charge(Tracker *tr, Toss *t, int l, S how);

/* ---- windows.c: menus, listings, the curses panel, prompts */
void on_window(Tracker *tr, Win *w);
void on_panel(Tracker *tr, Panel *p);
int prompt(Tracker *tr, Msg *m, S t);
void floor_answer(Tracker *tr, S t);
void after_answer(Tracker *tr, Msg *m);
void tin_done(Tracker *tr, int eaten, S x);  /* x: the message that ended it */
int expand_letters(S s, uint8_t *out, int *hands);
int in_use(Tracker *tr, S text);
int text_cls(Tracker *tr, S text);

enum { COND_BLIND = 5, COND_HALLU = 9, COND_LEV = 10 };  /* index in the status conditions (frames.c) */
enum { CD_WISHES, CD_PRAYERS, CD_ATE, CD_READ, CD_POLYSELF, CD_GENOCIDES, CD_ARTIFACT_WISHES, CD_ENGRAVED_ELBERETH, CD_KILLS, CD_LITERATE, CD_WEAPHIT, CD_GNOSTIC, CD_UNVEGAN, CD_UNVEGETARIAN, CD_POLYPILES, CD_N };

/* ---- props.c, luck.c */
void props_new(Tracker *tr);
void props_free(Tracker *tr);
void props_seed(Tracker *tr);
void props_level(Tracker *tr, int64_t xl, int force);
void props_conditions(Tracker *tr, const Status *st);
int props_rows(Tracker *tr, Buf *out);  /* the props of a row when they changed: 1 and the JSON */
void props_state(Tracker *tr, Buf *out); /* the props as they stand, and the timed ones */
void props_spells_json(Tracker *tr, Buf *b);
void props_enlightenment(Tracker *tr, Win *w);
void props_spells_window(Tracker *tr, Win *w);
void props_enhance_window(Tracker *tr, Win *w);
S props_enl_line(Tracker *tr, S ln);  /* the property an enlightenment line states; p == NULL none (tr unused) */
int props_reported(S p);              /* a property a dump can report */
int64_t cond_end(Tracker *tr, int cond);  /* track.c: the turn a later status line of this session first shows without it */
void lk_new(Tracker *tr);
void lk_free(Tracker *tr);
void lk_session(Tracker *tr, int si);
void lk_observe(Tracker *tr, S t);
void lk_frame(Tracker *tr);               /* luck.c: a frame's status read: a kill hidden behind --More-- shows as experience gained */
void pi_observe(Tracker *tr, S t);
void lk_json(Tracker *tr, Buf *b);
void lk_window(Tracker *tr, Win *w, int final);
void lk_obs(Tracker *tr, const char *k);
void wish_prompt(Tracker *tr, S t);
void wish_seen(Tracker *tr, S t);
void wish_close(Tracker *tr);
void rules_watch(Tracker *tr, S t, Msg *m);
int lk_meal(Tracker *tr, S what, int done, int64_t t0);
void lk_meal_let(Tracker *tr, int i, int let);
void lk_bite(Tracker *tr, S what);
int lk_unbitten(Tracker *tr);  /* an eat prompt's sitting has had no first bite's words yet */
void lk_mealitem(Tracker *tr, S text, int let, int64_t pf);
const char *cops_apply(Tracker *tr, S t);  /* a catalogue entry with an inventory effect: its id, or NULL */
int armed(Tracker *tr, Sel *s, int n);
const char *ident_check(Tracker *tr, S text);
const char *discovery_check(Tracker *tr, S text);

/* ---- scene.c: discoveries the map shows and no message names */
void map_use_check(Tracker *tr, S text);  /* a monster reading or zapping an unidentified scroll or wand in view */
void map_resolve(Tracker *tr, S text);    /* the pending inference: dropped when this next message contradicts it, else learned (text.p NULL: session end) */
int sc_jumped(Tracker *tr, int64_t f);    /* scene.c: the jump asked for at frame f was made */
void map_sel_done(Tracker *tr, Sel *s);   /* a read whose effect no message named: the hero's cell before and after */
int mon_sym(S name);                      /* ledger.c: a monster's map letter, 0 unknown */
int mon_quiet(S name);                    /* ledger.c: a silent species peaceful or hostile by peace_minded's odds */
int props_message(Tracker *tr, S t, Msg *m);
void props_watch(Tracker *tr, S t);
void lk_obs_what(Tracker *tr, const char *k, S what);
void props_spells_forgotten(Tracker *tr);
void props_spell_learned(Tracker *tr, S spell, int study);
void props_kit_spell(Tracker *tr, S spell);
void props_skill_advanced(Tracker *tr, S skill);

/* ---- pets.c */
void pt_start(Tracker *tr);
void pt_observe(Tracker *tr, S t);
void pt_level(Tracker *tr);
void pt_json(Tracker *tr, Buf *b);
S pt_species(Tracker *tr, S who);         /* pets.c: the species a pet message names, empty unknown */
S pt_last_species(Tracker *tr);           /* pets.c: the species of the pet seen last */
int pt_with(Tracker *tr, S species);      /* pets.c: a pet of this species is with the hero */

/* ---- track.c */
void *tk_new(const char *version, int wizard, int ll, const char *role, const char *race, const char *gender, const char *align);
void tk_session(void *h, const uint8_t *buf, int64_t n, Levels *lv, int si, int multi);
char *tk_json(void *h, int64_t *len);  /* the caller frees it; call once, last */
void tk_free(void *h);
void tk_every(void *h);  /* a step after every frame, not only at the end of each turn */
void tk_probe(void *h, const int64_t *frames, int n);  /* the state after the events of these frames into tk_json's probes */

/* ---- rules.c */
void wear(Tracker *tr, int l, int live);
void unwear(Tracker *tr, int l, int live);
void set_wielded(Tracker *tr, int l, S buc);
int rules_apply(Tracker *tr, S t, Msg *m);  /* 1 when a rule took the message */

#endif
