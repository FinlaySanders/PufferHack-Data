/* Intrinsics and extrinsics: role and race level tables (attrib.c), gain, loss and proof messages
 * (the catalogue), enlightenment windows, status-line conditions, and worn, wielded and carried items (objects.c
 * oc_oprop, artilist.h); spells and skills. */
#include "track.h"

typedef struct { const Rx *rx; const char *id; int op, prompt; const char *prop; int value; const char *status; const char *const *list; int max; } PRule;  /* max: the longest the timed property lasts, 0 unbounded */
typedef struct { const Rx *rx; struct { const char *p; int v; } e[3]; } PExtra;
typedef struct { const char *who, *prop; int level; } PLevel;
typedef struct { const Rx *rx; int phrase; const char *res; int g; } EnlPat;
typedef struct { const char *name; const char *const *props; int sheds; } PForm;  /* sheds: SHED_* (gen_rx.py, form_sheds) */
enum { SHED_BODY = 1, SHED_CLOAK = 2, SHED_SHIRT = 4, SHED_HELMET = 8, SHED_HORNS = 16, SHED_GLOVES = 32, SHED_SHIELD = 64, SHED_BOOTS = 128,
       SHED_WEAPON = 256 };
#include "props_tab.h"

#define LEN(a) ((int)(sizeof(a) / sizeof *(a)))
#define WERE_WINDOW 200  /* turns a named were stays the candidate biter */
#define TIMED_SLACK 3  /* a message's turn can lag the game's by a few (the status line redraws after the hero acts) */
#define FOREVER (INT64_MAX / 4)
#define UNREC_TURNS 20  /* a gap between sessions longer than a cut recording loses is play not recorded */
/* vomiting_dialogue (timeout.c): the turns left when each text shows; the end ("You vomit!") is often behind an ESC */
static const struct { const char *text; int left; } VOMIT_LEFT[] = {
    {"mildly nauseated", 14}, {"slightly confused", 11}, {"think straight", 8}, {"incredibly sick", 5}, {"about to vomit", 2},
    {"gag uncontrollably", 2}, {"about to hurl", 2}};
#define M(w) (1u << (w))
static const uint32_t WORN_SLOTS = M(S_BODY) | M(S_SHIELD) | M(S_HELMET) | M(S_GLOVES) | M(S_BOOTS) | M(S_CLOAK) | M(S_SHIRT) | M(S_ARMOR) |
                                   M(W_LEFT_RING) | M(W_RIGHT_RING) | M(S_AMULET) | M(S_BLINDFOLD);  /* worn.c: W_TOOL too */

/* intrinsic sources, in sorted order */
enum { SRC_ENLIGHT = 1, SRC_EXPER = 2, SRC_OUTSIDE = 4, SRC_PROOF = 8, SRC_RACE = 16 };
static const char *const SRC_NAME[] = {"enlight", "exper", "outside", "proof", "race"};
static const char *const SKILL_LEVELS[] = {"Restricted", "Unskilled", "Basic", "Skilled", "Expert", "Master", "Grand Master"};

typedef struct { S p; uint8_t src; } Intr;
typedef struct { S p; int msg; int64_t until, end, sure; } Timed;  /* msg: from a message, else from the status line; until: lapses after this turn (0: no bound); end: the turn it ends, as the recording shows it (0: not looked for, -1: not shown); sure: held for certain through this turn, unsure after it (0: not tracked) */
typedef struct { S p; int64_t until, from, tmax; } Maybe;  /* may be held through until (FOREVER: no end), the screen not telling; from: the drink that may have given it; tmax: a timeout it may have added runs at most through it (0: none) */
typedef struct { S k, s; int64_t v; } KV2;
typedef struct { S name, retention, school; int64_t t, wt, well, learned_f, level, fail, f; int has_ret; } Spell;
typedef struct { S p, sig, form; int all; } Proof;  /* form: the polymorph form at the proof, a possible source; all: proof_ex's */
typedef struct { const char *p; char src[14][12]; int n; } Ext;
typedef struct { uint8_t l, trip; int64_t moved; } Fumble;  /* worn gloves or boots that may fumble: tripped, the moved turns at the wear or last fumble */

struct Props {
    VEC(Intr) intr;
    VEC(Timed) timed;
    VEC(KV2) status, skills, skill_adv;  /* status -> turn, skill -> level word, skill -> advances no menu has shown */
    VEC(Spell) spells;
    VEC(Proof) proof_worn;
    VEC(Maybe) maybe;
    S form, lycn, were;  /* lycn: the lycanthropy's species; were: the last were named by a message, at were_turn */
    const char *align;  /* the status line's */
    int64_t stalker_t;  /* the turn a stalker eaten while invisible gave its intrinsics; stalker_si: see invisible among them */
    int stalker_si;
    int lycanthropy;
    int64_t were_turn;
    int64_t spells_doubt, skills_lost, xl, xl_max, ext_ver;
    const PForm *ext_fm;  /* the form extrinsics() last saw */
    uint8_t invoked[2];  /* the carried artifact whose invoked power is on (INVOKED), 0 none */
    Ext ext[64];
    int next;
    Fumble fum[2];  /* gloves, boots */
    const Scene *scenes;  /* moved: turns the hero ends on a step, counted in this session to frame scan_f; last_s: the last with the hero's cell */
    int64_t moved, scan_f;
    Scene last_s;
    int lev;  /* the status line shows Lev */
    int64_t ouch_t, dx, dx_drop_t, blind_t;
    Msg **msgs_cast;  /* the session and the first message after the last cast menu read */
    int cast_lo, new_sess;
    int64_t turn_last, unrec_t, blindish_t;  /* the last turn a status line showed; the turn the latest play no recording holds ended (0: none); the last turn a status line showed Blind or may have hidden it */
    VEC(S) since;  /* the properties a text or a proof has shown held or not since unrec_t */
    VEC(S) enl;  /* the properties the pages of the enlightenment being read have shown, enl_seen its pages (bits), of enl_np */
    uint64_t enl_seen;
    int enl_np, enl_magic;  /* enl_magic: a page showed "Current Attributes:" (cmd.c attributes_enlightenment) */
    int64_t enl_f;
    const StEnt *st_sess;  /* the session the timed conditions' ends (-1: none in it) were looked for in */  /* the turn of the last kick that hurt, of the last drop of the status line's Dx by one */
    Buf last, cur;
    int has_last;
    int64_t stb, stb_lo, stb_hi;  /* ABASE(A_STR): as the last status line not hidden by gauntlets of power showed it, carried through
                                     the draws since (the value no draw moved), and its bounds as of turn st_t0 (NONE: unknown) */
    int64_t stm_lo, stm_hi;  /* AMAX(A_STR)'s bounds (attrib.c adjattrib: a gain above it raises it, a loss leaves it) */
    int64_t st_t0, st_ab, st_ex;  /* the last turns strength may have been abused, exercised (NONE: never) */
    int64_t st_sit, st_quaff, st_nw;  /* the turns of the last throne sat on, of the last silent strength a gain ability's tries may
                                         have given, of the last status line not showing Weak */
    int st_hid, st_wk, st_mm, st_pend, st_plo, st_phi, st_up, st_upn;  /* st_up: the exercise tests that may have raised it, of six */  /* the status line shows St 25; a loss told by a message, pending the next (resisted or not) */
    int64_t rj_floor;  /* the turn a lump on the floor was offered to eat */
    Sel *dd;  /* a drink whose potion is not known yet, the session's messages and the first after it */
    Sel *si_cured, *si_juice;  /* a drink whose juice cured blindness, one whose juice may be see invisible, their look not known yet */
    S si_look;  /* the look of see invisible, as a cure showed it */
    int si_bl;
    Msg **dd_msgs;
    int dd_i;
    int rj[54], rj_eat[54], rj_msg;  /* lumps of royal jelly at each letter, whether an eat offered them; taste messages since the last count */
};

void props_new(Tracker *tr) {
    struct Props *P = aalloc(&tr->A, sizeof *P);
    memset(P, 0, sizeof *P);
    P->spells_doubt = P->xl = P->xl_max = P->stalker_t = P->ouch_t = P->dx = P->dx_drop_t = P->blind_t = NONE;
    P->stb = P->stb_lo = P->stb_hi = P->stm_lo = P->stm_hi = P->st_t0 = P->st_ab = P->st_ex = P->st_sit = P->st_quaff = P->st_nw = P->rj_floor = NONE;
    P->ext_ver = -1;
    P->last_s.hy = -1;
    P->turn_last = 1;
    tr->props = P;
}

void props_free(Tracker *tr) {
    struct Props *P = tr->props;
    free(P->intr.v); free(P->timed.v); free(P->status.v); free(P->skills.v); free(P->skill_adv.v); free(P->spells.v);
    free(P->proof_worn.v); free(P->maybe.v); free(P->since.v); free(P->enl.v); free(P->last.p); free(P->cur.p);
}

#define DEL(vec, i) do { memmove(&(vec).v[i], &(vec).v[(i) + 1], ((vec).n - (i) - 1) * sizeof *(vec).v); (vec).n--; } while (0)

static int intr_at(struct Props *P, S p) {
    for (int i = 0; i < P->intr.n; i++) if (seq(P->intr.v[i].p, p)) return i;
    return -1;
}
static int timed_at(struct Props *P, S p) {
    for (int i = 0; i < P->timed.n; i++) if (seq(P->timed.v[i].p, p)) return i;
    return -1;
}
static int kv_at(void *vec, S k) {
    VEC(KV2) *v = vec;
    for (int i = 0; i < v->n; i++) if (seq(v->v[i].k, k)) return i;
    return -1;
}

/* a property shown held or not since the latest unrecorded play */
static void shown(Tracker *tr, S p) {
    struct Props *P = tr->props;
    if (!P->unrec_t) return;
    for (int i = 0; i < P->since.n; i++) if (seq(P->since.v[i], p)) return;
    PUSH(P->since, sdup(&tr->A, p));
}

static void intr(Tracker *tr, S p, int src, int value) {
    struct Props *P = tr->props;
    shown(tr, p);
    for (int i = P->maybe.n - 1; i >= 0; i--) if (!P->maybe.v[i].from && seq(P->maybe.v[i].p, p)) DEL(P->maybe, i);  /* settled by this text */
    int i = intr_at(P, p);
    if (value) {
        if (i < 0) PUSH(P->intr, ((Intr){sdup(&tr->A, p), src}));
        else P->intr.v[i].src |= src;
    } else if (i >= 0) {
        P->intr.v[i].src &= src == SRC_OUTSIDE ? 0 : ~src;
        if (!P->intr.v[i].src) DEL(P->intr, i);
    }
}

static int held(Tracker *tr, S p);
static int verb(Tracker *tr, const char *v);
static int wrapped(Tracker *tr);
static int meal_of(Tracker *tr, S text, const char *mon);
static void proof(Tracker *tr, S p, int src);
static int blind_near(Tracker *tr);
static void detect_later(Tracker *tr);

/* ---------------------------------------------------------------- level tables and the status line */

/* attrib.c adjabil: a level gain grants the abilities of the levels in (old, new], a loss takes away those in
 * (new, old]; abilities removed since (attrcurse, stoning, quantum mechanic) are not given back otherwise */
void props_level(Tracker *tr, int64_t xl, int force) {
    struct Props *P = tr->props;
    if (xl == NONE || (xl == P->xl && !force)) return;
    int64_t old = force ? NONE : P->xl;
    if (old != NONE && xl < old && (P->skills.n || P->skill_adv.n)) P->skills_lost += old - xl;
    P->xl = xl;
    if (P->xl_max == NONE || xl > P->xl_max) P->xl_max = xl;
    for (int pass = 0; pass < 2; pass++) {
        S who = pass ? tr->hero.race : tr->hero.role;
        int src = pass ? SRC_RACE : SRC_EXPER;
        if (!who.p) continue;
        for (int k = 0; k < LEN(PLEVELS); k++) {
            const PLevel *e = &PLEVELS[k];
            if (!seqc(who, e->who)) continue;
            int gain = old == NONE ? e->level <= xl : old < e->level && e->level <= xl;
            int lose = old == NONE ? e->level > xl : xl < e->level && e->level <= old;
            int i = intr_at(P, sc(e->prop));
            if (gain) {
                if (i < 0) PUSH(P->intr, ((Intr){sc(e->prop), src}));
                else P->intr.v[i].src |= src;
            } else if (lose && i >= 0 && (P->intr.v[i].src & src)) {
                P->intr.v[i].src &= ~src;
                if (!P->intr.v[i].src) DEL(P->intr, i);
            }
        }
    }
}

/* level-1 role and race intrinsics are silent (attrib.c adjabil); role intrinsics set in u_init.c outside the tables */
void props_seed(Tracker *tr) {
    struct Props *P = tr->props;
    props_level(tr, P->xl != NONE && P->xl ? P->xl : 1, 1);
    if ((HAS(&tr->stats, K_TURN) ? tr->stats.v[K_TURN] : 1) <= 1 && tr->hero.role.p)
        for (int i = 0; i < LEN(PROLE_OUT); i++) if (seqc(tr->hero.role, PROLE_OUT[i][0])) intr(tr, sc(PROLE_OUT[i][1]), SRC_OUTSIDE, 1);
}

/* the polymorph form shown as the status title ('Vampire Lord', cut 'Master Mind Fla') -> monst.c name */
static const PForm *form_of(S name) {
    for (int i = 0; i < LEN(PFORMS); i++) if (seqc(name, PFORMS[i].name)) return &PFORMS[i];
    return NULL;
}
static S form_name(Tracker *tr, S part) {
    S t = strip(part);
    uint8_t *p = aalloc(&tr->A, t.n + 1);
    for (int i = 0; i < t.n; i++) p[i] = t.p[i] >= 'A' && t.p[i] <= 'Z' ? t.p[i] + 32 : t.p[i];
    t = (S){p, t.n};
    if (form_of(t)) return t;
    const char *one = NULL;
    int n = 0;
    if (t.n >= 4) for (int i = 0; i < LEN(PFORMS); i++) if (starts(sc(PFORMS[i].name), t)) { n++; one = PFORMS[i].name; }
    return n == 1 ? sc(one) : (S){0};
}

/* u.ublessed = 0: divine protection is gone, as enlightenment reports it */
static void unblessed(struct Props *P) {
    int i = intr_at(P, sc("protection"));
    if (i >= 0 && !(P->intr.v[i].src &= ~(SRC_OUTSIDE | SRC_ENLIGHT))) DEL(P->intr, i);
}

/* dokick.c ouch: set_wounded_legs one time in three, for 5 + rnd(5) turns, takes one from Dx (do.c, attrib.c ATEMP) unless the
 * legs were wounded already: a kick that hurt and a drop of Dx by one within a turn of each other */
static void ouch_legs(Tracker *tr) {
    struct Props *P = tr->props;
    if (P->ouch_t == NONE || P->dx_drop_t == NONE || llabs(P->ouch_t - P->dx_drop_t) > 1) return;
    P->ouch_t = P->dx_drop_t = NONE;
    int i = timed_at(P, sc("wounded_legs"));
    int64_t until = tr->turn + 10 + TIMED_SLACK;
    if (i < 0) PUSH(P->timed, ((Timed){sc("wounded_legs"), 1, until})); else { P->timed.v[i].msg = 1; P->timed.v[i].until = until; }
}

/* ---------------------------------------------------------------- stealth on */

/* a type the hero has seen named: on a carried piece, or learned */
static int type_named(Tracker *tr, const Obj *t) {
    EACH(tr, it) {
        if (!it->d) continue;
        S sb = dn_singular(&tr->T, it->d->base);
        if (seqc(sb, t->name) || seq(sb, scat(&tr->T, sc("pair of "), sc(t->name)))) return 1;
    }
    for (int i = 0; i < tr->disco.n; i++) if (seqc(tr->disco.v[i].name, t->name)) return 1;
    return 0;
}

/* the piece may be of type t: named so, or an appearance t can have (its own, or one of its shuffled group's while t is not
 * named: o_init.c) */
static int may_be(Tracker *tr, TItem *it, const Obj *t) {
    const Obj *x[16];
    int n = it->d ? dn_types_for(&tr->T, it->d->base, x, 16) : 0;
    if (!n) return 0;
    S sb = dn_singular(&tr->T, it->d->base), nm = sc(x[0]->name);
    if (seqc(sb, x[0]->full) || seq(sb, nm) || seq(sb, scat(&tr->T, sc("pair of "), nm))) return x[0] == t;
    for (int i = 0; i < n && i < 16; i++) if (x[i] == t) return t->shuffle == NONE || !type_named(tr, t);
    return 0;
}

/* do_wear.c Boots_on: toggle_stealth's words as elven boots go on ("You walk very quietly.", "You float imperceptibly.": boots,
 * is_boots; a cloak's are "You move ..."), which makes them known: the piece of a wear whose candidates the AC change is still
 * to tell apart is the one that can be such, else the boots worn */
static void stealth_on(Tracker *tr) {
    AcWatch *w = &tr->ac_watch;
    const Obj *eb = dn_by_name(sc("elven boots"));
    if (!eb) return;
    int n = 0;
    TItem *b = NULL;
    for (int i = 0; w->on && w->wear && i < w->ncands; i++) {
        TItem *it = inv_get(tr, w->cands[i]);
        if (it && may_be(tr, it, eb)) { n++; b = it; }
    }
    if (n > 1) return;
    if (b && w->ncands >= 2) wear(tr, b->l, 1);
    if (!b) EACH(tr, it) if (has_slot(it, S_BOOTS)) b = it;
    if (b && b->d && may_be(tr, b, eb)) learn_type(tr, b->d->base, sc("elven boots"), sc("stealth"));
}

/* ---------------------------------------------------------------- fumbling */

/* worn gloves or boots that may be of a fumbling kind (objects.c oc_oprop FUMBLING: gauntlets of fumbling, fumble boots):
 * named one, an appearance the shuffled kinds share (o_init.c), or called */
static int fumble_cand(Tracker *tr, TItem *it) {
    const Obj *x[4];
    if (!it->d) return 0;
    int n = dn_types_for(&tr->T, it->d->base, x, 4);
    if (!n) return 1;
    S sb = dn_singular(&tr->T, it->d->base), nm = sc(x[0]->name);
    if (seqc(sb, x[0]->full) || seq(sb, nm) || seq(sb, scat(&tr->T, sc("pair of "), nm))) return x[0]->prop && !strcmp(x[0]->prop, "fumbling");
    for (int i = 0; i < n && i < 4; i++) if (x[i]->shuffle != NONE) return 1;
    return 0;
}

/* turns that end on a step of the hero's (u.umoved at timeout.c nh_timeout): between two frames that show the hero's cell on
 * one level, half the squares crossed (a Fast hero acts at most twice a turn, allmain.c moveloop), at most the turns passed;
 * not while levitating, nor a move of more than two squares a turn (a teleport) */
static void fumble_moves(Tracker *tr) {
    struct Props *P = tr->props;
    if (P->scenes != tr->scenes) { P->scenes = tr->scenes; P->scan_f = -1; P->last_s.hy = -1; }
    for (int64_t f = P->scan_f + 1; f <= tr->f && f < tr->nscenes; f++) {
        const Scene *s = &tr->scenes[f], *a = &P->last_s;
        if (s->hy < 0) continue;
        int64_t k = s->turn - a->turn, dy = abs(s->hy - a->hy), dx = abs(s->hx - a->hx), d = dy > dx ? dy : dx;
        if (a->hy >= 0 && !P->lev && s->depth == a->depth && k > 0 && d && d <= 2 * k) P->moved += (d + 1) / 2 < k ? (d + 1) / 2 : k;
        P->last_s = *s;
    }
    if (tr->f > P->scan_f) P->scan_f = tr->f;
}

/* each slot's worn piece that may fumble, from its wear on */
static void fumble_worn(Tracker *tr) {
    struct Props *P = tr->props;
    static const int SL[2] = {S_GLOVES, S_BOOTS};
    fumble_moves(tr);
    for (int i = 0; i < 2; i++) {
        TItem *w = NULL;
        EACH(tr, it) if (has_slot(it, SL[i]) && fumble_cand(tr, it)) w = it;
        if (!w) P->fum[i].l = 0;
        else if (w->l != P->fum[i].l) P->fum[i] = (Fumble){w->l, 0, P->moved};
    }
}

/* a fumble is the worn piece's when it is the only one that may fumble (ice fumbles once, hack.c domove_core) */
static void fumbled(Tracker *tr) {
    struct Props *P = tr->props;
    fumble_worn(tr);
    int n = !!P->fum[0].l + !!P->fum[1].l;
    for (int i = 0; i < 2; i++) if (P->fum[i].l) { P->fum[i].moved = P->moved; P->fum[i].trip |= n == 1; }
}

/* ---------------------------------------------------------------- strength under gauntlets of power */

/* what worn rings of gain strength add to St (do_wear.c Ring_on: ABON(A_STR) += spe); NONE when an enchantment is unknown */
static int64_t st_rings(Tracker *tr) {
    int64_t b = 0;
    EACH(tr, it)
        if ((has_slot(it, W_LEFT_RING) || has_slot(it, W_RIGHT_RING)) && it->d && seqc(dn_singular(&tr->T, it->d->base), "ring of gain strength")) {
            if (it->d->spe == NONE) return NONE;
            b += it->d->spe;
        }
    return b;
}

/* the worn gloves when they may be gauntlets of power */
static TItem *gop_worn(Tracker *tr) {
    const Obj *g = dn_by_name(sc("gauntlets of power"));
    EACH(tr, it) {
        if (!has_slot(it, S_GLOVES) && !has_slot(it, S_ARMOR)) continue;
        const Obj *x = it->d ? dn_obj_lookup(&tr->T, it->d->base) : NULL;
        if (!has_slot(it, S_GLOVES) && !(x && x->armcat && !strcmp(x->armcat, "gloves"))) continue;
        return it->d && g && may_be(tr, it, g) ? it : NULL;
    }
    return NULL;
}

/* a wear whose piece the answer did not echo (invent.c getobj) and that only gauntlets of power among its candidates explain */
static void gop_wear(Tracker *tr) {
    const Obj *g = dn_by_name(sc("gauntlets of power"));
    AcWatch *w = &tr->ac_watch;
    uint8_t other[56];
    for (int k = -1; g && k < 4; k++) {
        AcWatch *o = k < 0 ? w : &tr->worn_open[k];
        if ((k < 0 && (!w->on || !w->wear)) || o->ncands < 2) continue;
        int n = 0, no = 0, l = 0;
        for (int i = 0; i < o->ncands; i++) {
            TItem *it = inv_get(tr, o->cands[i]);
            if (it && may_be(tr, it, g)) { n++; l = o->cands[i]; } else other[no++] = o->cands[i];
        }
        if (n != 1) continue;
        if (k < 0) wear(tr, l, 1);
        else worn_not(tr, other, no);
        return;
    }
}

#define ST_DECAY 6000  /* attrib.c exerchk: |AEXE| < 50 halves at each test and the tests come 800 to 999 turns apart: an exercise or abuse is spent within six */

static int64_t st_cap(Tracker *tr) { return seqc(tr->hero.race, "elf") ? 18 : seqc(tr->hero.race, "gnome") || seqc(tr->hero.race, "orc") ? 68 : 118; }  /* role.c ATTRMAX(A_STR) */
static int64_t st_tests(int64_t a, int64_t b) { return b < a ? 0 : (b - a) / 800 + 1; }
static int64_t clamp(int64_t v, int64_t lo, int64_t hi) { return v < lo ? lo : v > hi ? hi : v; }

/* the bounds now: under the gauntlets ACURR stays 125, so an exercise test (attrib.c exerchk) that moves the base by one tells
 * nothing; it moves down while abuse is unspent, up while exercise made before them is (ACURR under 18: exercise's
 * rn2(19) > ACURR; never past 18, nor more than six times) */
static void st_now(Tracker *tr, int64_t *lo, int64_t *hi) {
    struct Props *P = tr->props;
    int64_t T = tr->turn, d = 0, u = 0;
    if (P->st_ab != NONE && P->st_ab + ST_DECAY >= P->st_t0) d = T == NONE ? 999 : st_tests(P->st_t0, T < P->st_ab + ST_DECAY ? T : P->st_ab + ST_DECAY);
    if (P->st_ex != NONE && P->st_ex + ST_DECAY >= P->st_t0) u = T == NONE ? 6 : st_tests(P->st_t0, T < P->st_ex + ST_DECAY ? T : P->st_ex + ST_DECAY);
    *lo = P->stb_lo - d < 3 ? 3 : P->stb_lo - d;
    if (u > 6 - P->st_up) u = 6 - P->st_up;
    *hi = P->stb_hi >= 18 ? P->stb_hi : clamp(P->stb_hi + u, 3, 18);
    P->st_upn = u;
}

static void st_rebase(Tracker *tr) {
    struct Props *P = tr->props;
    st_now(tr, &P->stb_lo, &P->stb_hi);
    P->st_up += P->st_upn;
    if (tr->turn != NONE) P->st_t0 = tr->turn;
    if (P->stm_hi != NONE && P->stb_hi > P->stm_hi) P->stm_hi = P->stb_hi;
}

/* strength abused at turn t; abuse spent before it (ST_DECAY) left no drift from then to now */
static void st_abuse(Tracker *tr, int64_t t) {
    struct Props *P = tr->props;
    if (t == NONE) return;
    if (P->st_hid && P->stb != NONE && (P->st_ab == NONE || P->st_ab + ST_DECAY < t)) st_rebase(tr);
    P->st_ab = t;
}

/* a change of the hidden base by dlo..dhi (adjattrib: within 3..ATTRMAX, a gain above AMAX raising it); none polymorphed,
 * when the form's attributes stand in for the hero's (polyself.c polymon saves them, rehumanize restores them) */
static void st_event(Tracker *tr, int64_t dlo, int64_t dhi) {
    struct Props *P = tr->props;
    if (!P->st_hid || P->stb == NONE || P->form.n) return;
    st_rebase(tr);
    int64_t cap = st_cap(tr);
    P->stb_lo = clamp(P->stb_lo + dlo, 3, cap); P->stb_hi = clamp(P->stb_hi + dhi, 3, cap);
    P->stb = clamp(P->stb + (dlo > 0 ? dlo : dhi < 0 ? dhi : 0), P->stb_lo, P->stb_hi);
    if (P->stm_lo != NONE && P->stb_lo > P->stm_lo) P->stm_lo = P->stb_lo;
    if (P->stm_hi != NONE && P->stb_hi > P->stm_hi) P->stm_hi = P->stb_hi;
}

/* a restoration: the base to AMAX (sure), or toward it by up to most points if it was the attribute chosen */
static void st_restore(Tracker *tr, int sure, int64_t most) {
    struct Props *P = tr->props;
    if (!P->st_hid || P->stb == NONE || P->form.n) return;
    st_rebase(tr);
    int64_t mlo = P->stm_lo == NONE ? P->stb_lo : P->stm_lo, mhi = P->stm_hi == NONE ? st_cap(tr) : P->stm_hi;
    if (sure) {
        if (mlo > P->stb_lo) P->stb_lo = mlo;
        if (mhi > P->stb_hi) P->stb_hi = mhi;
        if (mlo > P->stb) P->stb = mlo;
    } else if (P->stb_hi < mhi) P->stb_hi = P->stb_hi + most < mhi ? P->stb_hi + most : mhi;
}

/* royal jelly eaten up: eat.c fpostfx gainstr(otmp, 1, TRUE), one up, down when cursed. A rotten lump (cursed ones always)
 * has no taste message ("This lump of royal jelly is delicious!", fprefx) and one left half eaten stays in the pack; lumps
 * an eat offered that leave the pack unexplained (the answer unechoed) may have been eaten */
static int is_rj(TItem *it) { return it && it->d && (startsc(it->d->base, "lump of royal jelly") || startsc(it->d->base, "lumps of royal jelly")); }
static void rj_count(Tracker *tr) {
    struct Props *P = tr->props;
    int n[54] = {0}, priest = startsc(tr->hero.role, "Pri");
    EACH(tr, it) if (is_rj(it) && it->q > 0 && letord(it->l) >= 0) n[letord(it->l)] += it->q;
    Sel *s = tr->sel;
    for (int i = 0; s && seqc(s->verb, "eat") && !s->stale && i < s->ncands; i++) if (letord(s->cands[i]) >= 0 && n[letord(s->cands[i])]) P->rj_eat[letord(s->cands[i])] = 1;
    for (int i = 0; i < 54; i++) {
        int k = P->rj[i] - n[i];
        P->rj[i] = n[i];
        if (k <= 0) continue;
        TItem *it = tr->inv.slot[i], *r = tr->recent_removed[i];
        S why = it ? it->why : r ? r->rwhy : S0;
        Name *d = it ? it->d : r ? r->d : NULL;
        int eat = seqc(why, "eat"), maybe = !eat && P->rj_eat[i] && !startsc(why, "drop") && !startsc(why, "put_in") && !startsc(why, "adjust") &&
            !startsc(why, "dip") && !seqc(why, "throw") && !seqc(why, "fire") && !seqc(why, "multishot") && !seqc(why, "stolen") && !seqc(why, "shk-grab");
        if (!n[i]) P->rj_eat[i] = 0;
        if (!eat && !maybe) continue;
        S buc = d ? d->buc : S0;
        int sure = eat ? k < P->rj_msg ? k : P->rj_msg : 0, cur = seqc(buc, "cursed"), unc = seqc(buc, "uncursed") || seqc(buc, "blessed") || (priest && !buc.n);
        P->rj_msg -= sure;  /* the tasted ones are counted already */
        k -= sure;
        if (k) st_event(tr, k * (maybe && !cur ? 0 : unc ? 1 : -1), k * (maybe && cur ? 0 : cur ? -1 : 1));
    }
    P->rj_msg = 0;
}

/* attrib.c acurr: St is ABASE + ABON + ATEMP within 3..125, and 125 whatever they are under gauntlets of power; ATEMP is
 * Weak's -1 (eat.c newuhs). Polymorphed, the form's attributes stand in for the hero's own (polyself.c polymon, polyman) */
static void st_status(Tracker *tr, const Status *st) {
    struct Props *P = tr->props;
    TStats *k = &tr->stats;
    int weak = k->hunger && (!strcmp(k->hunger, "Weak") || !strcmp(k->hunger, "Fainting") || !strcmp(k->hunger, "Fainted"));
    int wk = k->hunger && !strcmp(k->hunger, "Weak");
    if (tr->turn != NONE) {  /* attrib.c exerper: Weak abuses strength on the turns divisible by 10, here within the stretch since the last line not Weak */
        int64_t a = P->st_nw == NONE ? tr->turn : P->st_nw, b = wk ? tr->turn : tr->turn - 1;
        if ((wk || P->st_wk) && b / 10 * 10 >= a) st_abuse(tr, b);
        if (!wk) P->st_nw = tr->turn;
        P->st_wk = wk;
    }
    if (P->st_pend) { P->st_pend = 0; st_event(tr, P->st_plo, P->st_phi); }
    rj_count(tr);
    if (!k->has_st || !HAS(k, K_ST_RAW) || HAS(st, K_HD)) return;
    int64_t v = k->v[K_ST_RAW], r = st_rings(tr);
    if (v < 3) return;  /* a status line caught half drawn ("St:2" of a 25) */
    P->st_hid = v == 125;
    if (P->st_hid) {
        /* a 25 the base and rings do not make: gauntlets of power are on, known once worn (do_wear.c Gloves_on) */
        if (P->stb == NONE || r == NONE || P->stb_hi + r >= 125) return;
        TItem *g = gop_worn(tr);
        if (!g) { gop_wear(tr); g = gop_worn(tr); }
        if (g && !seqc(dn_singular(&tr->T, g->d->base), "pair of gauntlets of power")) learn_type(tr, g->d->base, sc("gauntlets of power"), sc("status"));
        return;
    }
    if (tr->turn != NONE) { P->st_t0 = tr->turn; if (v < 18) P->st_ex = tr->turn; }
    P->st_up = 0;
    P->stb = P->stb_lo = P->stb_hi = r == NONE ? NONE : v - r + weak;
    if (r == NONE) return;
    if (v == 3) P->stb_lo = 3;  /* the floor may hide a lower sum */
    if (P->stm_lo == NONE) { P->stm_lo = P->stb; P->stm_hi = P->unrec_t ? st_cap(tr) : P->stb; }  /* u_init.c: AMAX starts at ABASE */
    if (P->stb > P->stm_lo) P->stm_lo = P->stb;
    if (P->stb > P->stm_hi) P->stm_hi = P->stb;
}

/* mhitm.c: "The X's sting was poisoned!" of a monster's attack on another follows its hit on it ("The X stings the Y.") */
static int poison_at_monster(Tracker *tr, S t) {
    int i = sfind(t, sc("'s "), 0);
    if (i < 0 || tr->cur_i < 1) return 0;
    S prev = tr->msgs[tr->cur_i - 1]->text;
    return prev.n > i && !memcmp(prev.p, t.p, i) && endsc(prev, ".");
}

/* a loss a message told, unless the next says it was resisted */
static void st_pending(Tracker *tr, int64_t lo, int64_t hi) { struct Props *P = tr->props; P->st_pend = 1; P->st_plo = lo; P->st_phi = hi; }

/* the messages that change or may change the base, or abuse it (attrib.c exercise(A_STR, FALSE) callers) */
static void st_watch(Tracker *tr, S t) {
    struct Props *P = tr->props;
    if (P->st_pend) {
        P->st_pend = 0;
        if (!startsc(t, "The poison doesn't seem to affect ") && !seqc(t, "You seem unaffected by the poison.") && !startsc(t, "Perhaps it is runoff from the nearby ") &&
            !startsc(t, "The world spins and "))  /* eat.c rottenfood: knocked out, the meal not begun */
            st_event(tr, P->st_plo, P->st_phi);
    }
    int64_t cap = st_cap(tr), g = P->stb_hi >= 18 && P->stb_lo < 103 ? 10 : P->stb_lo < 18 ? 6 : 1;  /* attrib.c gainstr's draw */
    /* attrib.c adjattrib with a message (msgflg 0) when ACURR stays: by one, a throne's loss by rn1(4, 3) (sit.c) */
    if (seqc(t, "Your innate strength has improved.")) st_event(tr, 1, verb(tr, "drink") ? 6 : 1);  /* potion.c: an uncursed gain ability's earlier tries are silent */
    else if (seqc(t, "Your innate strength has declined.")) { if (P->st_sit == tr->turn) st_event(tr, -6, -3); else st_event(tr, -1, -1); }
    else if (seqc(t, "You're already as strong as you can get.") || seqc(t, "You're currently as strong as you can get.")) st_event(tr, cap, cap);
    else if (seqc(t, "You're already as weak as you can get.") || seqc(t, "You're currently as weak as you can get.")) st_event(tr, -cap, -cap);
    else if (verb(tr, "drink") && (seqc(t, "You feel smart!") || seqc(t, "You feel wise!") || seqc(t, "You feel agile!") || seqc(t, "You feel tough!") ||
                                   seqc(t, "You feel charismatic!")) && P->st_quaff != tr->turn) { P->st_quaff = tr->turn; st_event(tr, 0, 5); }
    else if (seqc(t, "You sit on the opulent throne.")) P->st_sit = tr->turn;
    /* eat.c cpostfx: a giant's strength, given or not (a chance among its intrinsics); fprefx, fpostfx: spinach (lost when the
     * tin is cursed), royal jelly by its blessing */
    else if (startsc(t, "You finish eating ") || startsc(t, "You consume ") || seqc(t, "You're finally finished.")) {
        static const char *const GIANT[] = {"giant", "stone giant", "hill giant", "fire giant", "frost giant", "storm giant", "Cyclops", "Lord Surtur"};
        for (int i = 0; i < LEN(GIANT); i++) if (meal_of(tr, t, GIANT[i])) { st_event(tr, 0, g); break; }
    } else if (seqc(t, "This makes you feel like Popeye!") || seqc(t, "This makes you feel like Swee'pea!")) st_event(tr, -g, g);
    else if (startsc(t, "This lump of royal jelly is ")) { st_event(tr, 1, 1); P->rj_msg++; }  /* fprefx: only an uncursed lump that is not rotten tastes */
    else if (startsc(t, "There is a lump of royal jelly here; ") || (startsc(t, "There are ") && has(t, " lumps of royal jelly here; "))) P->rj_floor = tr->turn;
    else if (seqc(t, "Blecch!  Rotten food!") && P->rj_floor == tr->turn) st_pending(tr, -1, 1);
    /* losses: attrib.c poisoned (silent here: adjattrib reports no change), losestr, potion.c's sickness */
    else if ((endsc(t, " was poisoned!") || endsc(t, " were poisoned!")) && !poison_at_monster(tr, t) && !held(tr, sc("poison_res"))) st_pending(tr, -4, 0);
    else if (startsc(t, "You are hit by ") && has(t, " poisoned ") && !held(tr, sc("poison_res"))) st_pending(tr, -1, 0);  /* mthrowu.c: a poisoned missile, no message of its own */
    else if (seqc(t, "Ecch - that must have been poisonous!") && !held(tr, sc("poison_res"))) st_pending(tr, -4, -1);
    else if (seqc(t, "The water is contaminated!") && !held(tr, sc("poison_res"))) st_pending(tr, -6, -3);
    else if (seqc(t, "The book was coated with contact poison!")) st_event(tr, -6, held(tr, sc("poison_res")) ? -1 : -3);
    else if (seqc(t, "You feel innately weaker.")) { int pr = held(tr, sc("poison_res")); st_event(tr, pr ? -1 : -6, pr ? -1 : -3); }
    else if (seqc(t, "You suddenly feel weaker!")) st_event(tr, -cap, -1);  /* mcastu.c: rnd of the caster's level less 6 */
    /* restorations to AMAX: apply.c use_unicorn_horn (up to 3), potion.c restore ability (blessed: every attribute), pray.c */
    else if (seqc(t, "This makes you feel great!") || seqc(t, "This makes you feel better!")) st_restore(tr, 0, 3);
    else if (seqc(t, "Wow!  This makes you feel good!")) st_restore(tr, 0, cap);
    else if (seqc(t, "Wow!  This makes you feel great!") || seqc(t, "Wow!  This makes you feel better!")) { st_restore(tr, 1, 0); st_event(tr, 0, 1); }  /* fountain.c: a gain may follow */
    else if (seqc(t, "You feel stronger.") || seqc(t, "You feel much stronger.") || (startsc(t, "You are surrounded by a") && endsc(t, " glow."))) st_restore(tr, 1, 0);
    /* polyself.c newman: redist_attr scales the base by AMAX's change of -2..2 */
    else if (startsc(t, "You feel like a new ") && endsc(t, "!")) {
        st_event(tr, -2, 2);
        if (P->stm_lo != NONE) { P->stm_lo = clamp(P->stm_lo - 2, 3, cap); P->stm_hi = clamp(P->stm_hi + 2, 3, cap); }
    }
    /* abuse (exercise(A_STR, FALSE)): dokick.c, trap.c b_trapped, ball.c, explode.c, read.c, sit.c, uhitm.c passive (any blow at
     * a passive acid monster), timeout.c choking, zap.c (a magic missile not bounced off) */
    if (P->st_mm) { P->st_mm = 0; if (!seqc(t, "The missiles bounce off!") && !startsc(t, "But it reflects from your ") &&
                                          !seqc(t, "For some reason you are not affected.")) st_abuse(tr, tr->turn); }
    if (seqc(t, "The magic missile hits you!")) P->st_mm = 1;
    static const char *const ACIDIC[] = {"acid blob", "spotted jelly", "ochre jelly", "green mold"};
    int acid = 0;
    int ranged = verb(tr, "throw") || verb(tr, "fire") || verb(tr, "zap");  /* a kill from afar is no blow (passive is uhitm.c's) */
    for (int i = 0; startsc(t, "You ") && i < LEN(ACIDIC); i++)
        acid |= has(t, ACIDIC[i]) && (startsc(t, "You hit ") || startsc(t, "You miss ") || ((startsc(t, "You kill ") || startsc(t, "You destroy ")) && !ranged) ||
                                      startsc(t, "You smite ") || startsc(t, "You kick ") || startsc(t, "You are splashed"));
    if (acid || seqc(t, "You are splashed!") || seqc(t, "Ouch!  That hurts!") || seqc(t, "Dumb move!  You strain a muscle.") || endsc(t, " was booby-trapped!") ||
        seqc(t, "The iron ball smacks into you!") || seqc(t, "The iron ball drags you downstairs!") || seqc(t, "You sit down on a spike.  Ouch!") ||
        seqc(t, "Your bones itch.") || seqc(t, "Your skin itches.") || ((seqc(t, "Your skin glows then fades.") || seqc(t, "Your skin feels warm for a moment.")) && verb(tr, "read")) ||
        seqc(t, "You bash yourself!") || seqc(t, "The acid burns!") || (startsc(t, "You are caught in the ") && endsc(t, "!")) || seqc(t, "The scroll erupts in a tower of flame!") ||
        (startsc(t, "Your ") && endsc(t, " explodes!")) || (startsc(t, "The ") && endsc(t, " suddenly explodes!")) ||
        ((startsc(t, "Your ") || startsc(t, "One of your ") || startsc(t, "Some of your ") || startsc(t, "Both of your ") || startsc(t, "All of your ")) && has(t, " boil") && has(t, " explode")) || seqc(t, "You find it hard to breathe.") || seqc(t, "You're gasping for air.") ||
        seqc(t, "You can no longer breathe.") || (startsc(t, "You're turning ") && endsc(t, ".")) || endsc(t, " is becoming constricted.") ||
        seqc(t, "Your blood is having trouble reaching your brain.") || startsc(t, "The pressure on your ") || seqc(t, "Your consciousness is fading."))
        st_abuse(tr, tr->turn);
    if (seqc(t, "You haven't been exercising properly.")) P->st_ab = NONE;  /* exerchk zeroes the abuse it acted on */
}

void props_conditions(Tracker *tr, const Status *st) {
    struct Props *P = tr->props;
    int lev = 0;
    detect_later(tr);
    for (int k = 0; k < st->nconds; k++) lev |= st->conds[k] == COND_LEV;
    for (int k = 0; HAS(st, K_TURN) && k < st->nconds; k++) if (st->conds[k] == COND_BLIND) P->blindish_t = st->v[K_TURN];
    if (HAS(st, K_TURN) && (st->edge_cut || st->cond_more)) P->blindish_t = st->v[K_TURN];  /* Blind may be cut off */
    if (P->st_sess != tr->status) {  /* a new session: the ends its status lines may show are looked for again */
        P->st_sess = tr->status;
        P->new_sess = 1;
        for (int i = 0; i < P->timed.n; i++) if (P->timed.v[i].end < 0) P->timed.v[i].end = 0;
    }
    /* turns no recording holds (more than a cut session loses, as ledger.c UNREC): any intrinsic may have come or gone */
    if (HAS(st, K_TURN)) {
        if (P->new_sess && st->v[K_TURN] - P->turn_last > UNREC_TURNS) {
            P->unrec_t = st->v[K_TURN]; P->since.n = 0;
            P->stb = P->stb_lo = P->stb_hi = P->stm_lo = P->stm_hi = NONE; P->st_ab = P->st_ex = P->unrec_t;
        }
        P->new_sess = 0;
        if (st->v[K_TURN] > P->turn_last) P->turn_last = st->v[K_TURN];
    }
    if (HAS(st, K_DX)) {
        if (P->dx != NONE && st->v[K_DX] == P->dx - 1) { P->dx_drop_t = tr->turn; ouch_legs(tr); }
        P->dx = st->v[K_DX];
    }
    st_status(tr, st);
    P->lev |= lev;  /* the frames since the last status line: levitating at either end counts none */
    fumble_worn(tr);
    P->lev = lev;
    /* attrib.c uchangealign, the only change of u.ualign.type, zeroes u.ublessed */
    if (st->align) { if (P->align && strcmp(P->align, st->align)) unblessed(P); P->align = st->align; }
    for (int i = P->timed.n - 1; i >= 0; i--) {
        if (P->timed.v[i].msg) {
            if (P->timed.v[i].until && tr->turn > P->timed.v[i].until) {
                /* timeout.c nh_timeout: timed invisibility running out says so unless something else keeps the hero invisible */
                int inv = seqc(P->timed.v[i].p, "invis") && P->timed.v[i].sure, quiet = P->blindish_t >= P->timed.v[i].sure;
                DEL(P->timed, i);
                if (inv && !held(tr, sc("invis")) && !wrapped(tr)) {  /* in a mummy wrapping (BInvis) it ends unsaid */
                    if (!quiet && !blind_near(tr)) proof(tr, sc("invis"), SRC_PROOF);
                    else PUSH(P->maybe, ((Maybe){sc("invis"), FOREVER, 0}));  /* blind, it may have ended unsaid */
                }
            }
            continue;
        }
        int k;
        for (k = 0; k < st->nconds; k++) if (COND_PROP[st->conds[k]] && seqc(P->timed.v[i].p, COND_PROP[st->conds[k]])) break;
        if (k == st->nconds) DEL(P->timed, i);
    }
    for (int k = 0; k < st->nconds; k++) {
        if (st->conds[k] == COND_BLIND) {  /* cmd.c: seeing while blind is Blinded without Blind */
            int i = timed_at(P, sc("see_while_blind"));
            if (i >= 0) DEL(P->timed, i);
        }
        const char *p = COND_PROP[st->conds[k]];
        if (!p) continue;
        int i = timed_at(P, sc(p));
        /* a property a message timed and the status line now shows is the status line's */
        if (i < 0) { PUSH(P->timed, ((Timed){sc(p), 0})); i = P->timed.n - 1; }
        else if (P->timed.v[i].msg) P->timed.v[i].msg = P->timed.v[i].end = 0;
        /* timeout.c nh_timeout: the condition ends as its timeout runs out, when a later status line first shows it gone */
        if (P->timed.v[i].end >= 0 && P->timed.v[i].end <= tr->turn) { int64_t e = cond_end(tr, st->conds[k]); P->timed.v[i].end = e == NONE ? -1 : e; }
    }
    S form = {0};
    if (HAS(st, K_HD)) {
        if (st->has_title && st->title.n) {
            int i = sfind(st->title, sc(" the "), 0);
            form = i < 0 ? st->title : sub(st->title, i + 5, st->title.n);
        } else form = sc("polymorphed");
        S f = form_name(tr, form);
        form = f.p ? f : sdup(&tr->A, form);
    }
    P->form = form;
}

/* ---------------------------------------------------------------- equipment */

static void ext_add(struct Props *P, const char *p, const char *kind, int l) {
    int i;
    for (i = 0; i < P->next; i++) if (!strcmp(P->ext[i].p, p)) break;
    if (i == LEN(P->ext)) return;
    if (i == P->next) { P->ext[i].p = p; P->ext[i].n = 0; P->next++; }
    if (P->ext[i].n < LEN(P->ext[i].src)) snprintf(P->ext[i].src[P->ext[i].n++], sizeof P->ext[i].src[0], "%s:%c", kind, l);
}

/* artifact.c arti_invoke: the powers an artifact's #invoke toggles, with their texts on and off; on until invoked again
 * or the artifact leaves the pack (set_artifact_intrinsic) */
static const struct { const char *inv, *prop, *on, *off; } INVOKED[] = {
    {"CONFLICT", "conflict", "You feel like a rabble-rouser.", "You feel the tension decrease around you."},
    {"INVIS", "invis", "Your body takes on a ", "Your body seems to unfade..."}};

/* the item worn (1) or wielded (2): what a slot the polymorph form empties held is gone while the form lasts (polyself.c
 * break_armor, drop_weapon; do_wear.c canwearobj keeps it empty) */
static int on_hero(Tracker *tr, TItem *it) {
    struct Props *P = tr->props;
    const PForm *fm = P->form.n ? form_of(P->form) : NULL;
    int sh = fm ? fm->sheds : 0, r = 0;
    const Obj *x = sh && it->d ? dn_obj_lookup(&tr->T, it->d->base) : NULL;
    for (int i = 0; i < it->nw; i++) {
        int w = it->w[i], s = 0;
        if (w == W_WEAPON) { if (!(sh & SHED_WEAPON)) r |= 2; continue; }
        if (!(WORN_SLOTS & M(w))) continue;
        if (w == S_ARMOR && x && x->armcat) {
            static const struct { const char *cat; int slot; } C[] = {{"suit", S_BODY}, {"cloak", S_CLOAK}, {"shirt", S_SHIRT},
                {"helm", S_HELMET}, {"gloves", S_GLOVES}, {"shield", S_SHIELD}, {"boots", S_BOOTS}};
            for (int k = 0; k < LEN(C); k++) if (!strcmp(x->armcat, C[k].cat)) w = C[k].slot;
        }
        s = w == S_BODY ? SHED_BODY : w == S_CLOAK ? SHED_CLOAK : w == S_SHIRT ? SHED_SHIRT : w == S_GLOVES ? SHED_GLOVES :
            w == S_SHIELD ? SHED_SHIELD : w == S_BOOTS ? SHED_BOOTS : 0;
        if (w == S_HELMET) s = sh & SHED_HELMET ? SHED_HELMET : x && x->mat > 7 ? SHED_HORNS : 0;  /* obj.h is_flimsy: LEATHER or less */
        if (s == SHED_BODY && x && seqc(P->form, "hobbit") && !strncmp(x->name, "elven ", 6)) s = 0;  /* worn.c racial_exception */
        if (!(sh & s)) r |= 1;
    }
    return r;
}

/* props conferred by the inventory: worn armor and accessories by objects.c oc_oprop, artifacts when wielded or worn,
 * or carried (artilist.h) */
static void extrinsics(Tracker *tr) {
    struct Props *P = tr->props;
    const PForm *fm = P->form.n ? form_of(P->form) : NULL;
    if (P->ext_ver == tr->inv_ver && P->ext_fm == fm) return;
    P->ext_ver = tr->inv_ver; P->ext_fm = fm;
    P->next = 0;
    EACH(tr, it) {
        Name *d = it->d;
        if (!d) continue;
        int o = on_hero(tr, it), worn = o & 1, weapon = o & 2;
        const Art *art = d->named.p && d->named.n ? dn_artifact(d->named) : NULL;
        if (!art) art = dn_artifact(d->base);
        if (art) {
            for (int i = 0; art->carried[i]; i++) ext_add(P, art->carried[i], "artifact", it->l);
            if (weapon || worn) for (int i = 0; art->wielded[i]; i++) ext_add(P, art->wielded[i], "artifact", it->l);
            /* worn.c setworn: a worn artifact named as such gives its type's oc_oprop too (the Eye of the Aethiopica's ESP) */
            const Obj *b = worn && dn_artifact(d->base) ? dn_by_name(sc(art->base)) : NULL;
            if (b && b->prop && b->prop[0]) ext_add(P, b->prop, "item", it->l);
            for (int k = 0; k < LEN(INVOKED); k++) if (P->invoked[k] == it->l && !strcmp(art->invoke, INVOKED[k].inv)) ext_add(P, INVOKED[k].prop, "artifact", it->l);
        }
        if (!worn) continue;
        const Obj *x = dn_obj_lookup(&tr->T, d->base);
        if (!x || !x->prop || !x->prop[0] || !x->name || !x->name[0]) continue;
        S sb = dn_singular(&tr->T, d->base), nm = sc(x->name);
        if (seqc(sb, x->full) || seq(sb, nm) || seq(sb, scat(&tr->T, sc("pair of "), nm)) || seq(sb, scat(&tr->T, sc("set of "), nm))) {
            ext_add(P, x->prop, "item", it->l);
            if (!strcmp(x->name, "alchemy smock")) ext_add(P, "acid_res", "item", it->l);
        }
    }
}

/* attrib.c adjabil applies only the elf and orc race tables: a dwarf's or gnome's infravision is set_uasmon's (polyself.c),
 * of the race's own monster unless polymorphed, so in a known form only the form's own list gives it */
static int race_form_gone(Tracker *tr, const Intr *x) {
    struct Props *P = tr->props;
    return x->src == SRC_RACE && P->form.n && form_of(P->form) && (seqc(tr->hero.race, "dwarf") || seqc(tr->hero.race, "gnome"));
}

static int held(Tracker *tr, S p) {
    struct Props *P = tr->props;
    int i = intr_at(P, p);
    if ((i >= 0 && !race_form_gone(tr, &P->intr.v[i])) || timed_at(P, p) >= 0) return 1;
    const PForm *fm = P->form.n ? form_of(P->form) : NULL;
    for (int i = 0; fm && fm->props && fm->props[i]; i++) if (seqc(p, fm->props[i])) return 1;
    extrinsics(tr);
    for (int i = 0; i < P->next; i++) if (seqc(p, P->ext[i].p)) return 1;
    return 0;
}

/* worn or wielded, and p may be its own while extrinsics() does not list it: of a type not known whose possible types
 * include one that gives p (objects.c oc_oprop, and the alchemy smock's acid resistance), or known only by an appearance
 * one type has: a possible unseen source of p */
static int may_give(Tracker *tr, TItem *it, S p) {
    if (!on_hero(tr, it)) return 0;
    if (!it->d) return 1;
    if (dn_artifact(it->d->base)) return 0;
    const Obj *x[64];
    int n = dn_types_for(&tr->T, it->d->base, x, 64);
    if (!n) return 1;
    if (n == 1) {
        S sb = dn_singular(&tr->T, it->d->base), nm = sc(x[0]->name);
        if (seqc(sb, x[0]->full) || seq(sb, nm) || seq(sb, scat(&tr->T, sc("pair of "), nm)) || seq(sb, scat(&tr->T, sc("set of "), nm))) return 0;
    }
    for (int i = 0; i < n && i < 64; i++)
        if ((x[i]->prop && seqc(p, x[i]->prop)) || (!strcmp(x[i]->name, "alchemy smock") && seqc(p, "acid_res"))) return 1;
    return 0;
}

static int unid_for(Tracker *tr, S p) {
    EACH(tr, it) if (may_give(tr, it, p)) return 1;
    return 0;
}

/* the items worn or wielded that may be p's source (all of them with all), with their slots: a proof (resisted ray,
 * control prompt) holds while each stays so */
static S worn_sig(Tracker *tr, Arena *a, int all, S pr) {
    uint8_t *p = aalloc(a, 54 * 10 + 1);
    int n = 0;
    EACH(tr, it) {
        if (all ? !on_hero(tr, it) : !may_give(tr, it, pr)) continue;
        p[n++] = it->l; p[n++] = it->nw;
        memcpy(p + n, it->w, it->nw); n += it->nw;
    }
    return (S){p, n};
}

static int sig_holds(Tracker *tr, S sig) {
    for (int k = 0; k + 1 < sig.n; k += 2 + sig.p[k + 1]) {
        TItem *it = inv_get(tr, sig.p[k]);
        if (!it || it->nw != sig.p[k + 1] || memcmp(it->w, sig.p + k + 2, it->nw)) return 0;
    }
    return 1;
}

static void timed_add(Tracker *tr, S p, int64_t lo, int64_t hi, int64_t cap);
/* all: the property only an item or the form gives, so any worn or wielded item may be its source */
static void proof_ex(Tracker *tr, S p, int src, int all) {
    struct Props *P = tr->props;
    /* a drink that may have been see invisible explains it: its potion's, held through 750 turns from it at least */
    for (int i = 0; i < P->maybe.n; i++)
        if (P->maybe.v[i].from && seq(P->maybe.v[i].p, p) && tr->turn <= P->maybe.v[i].from + 849 + TIMED_SLACK) {
            int64_t from = P->maybe.v[i].from;
            int k = timed_at(P, p);
            if (k < 0) { PUSH(P->timed, ((Timed){p, 1})); k = P->timed.n - 1; }
            Timed *t = &P->timed.v[k];
            t->msg = 1; t->until = from + 849 + TIMED_SLACK; t->sure = from + 750 > tr->turn ? from + 750 : tr->turn;
            shown(tr, p);
            return;
        }
    intr(tr, p, src, 1);  /* shown since any unrecorded play */
    if (!all && !unid_for(tr, p) && !P->form.n) return;
    /* an unidentified worn item or the polymorph form may be the source: holds while they stay */
    S sig = worn_sig(tr, &tr->A, all, p), form = P->form.n ? sdup(&tr->A, P->form) : (S){0};
    int i;
    for (i = 0; i < P->proof_worn.n; i++) if (seq(P->proof_worn.v[i].p, p)) break;
    if (i < P->proof_worn.n) { P->proof_worn.v[i].sig = sig; P->proof_worn.v[i].form = form; P->proof_worn.v[i].all = all; }
    else PUSH(P->proof_worn, ((Proof){sdup(&tr->A, p), sig, form, all}));
}
static void proof(Tracker *tr, S p, int src) { proof_ex(tr, p, src, 0); }

/* ---------------------------------------------------------------- messages */

/* a stalker corpse named in the last few messages (a meal of one just ended) */
static int stalker_near(Tracker *tr) {
    for (int i = tr->cur_i - 1; i >= 0 && i >= tr->cur_i - 12 && tr->msgs[i]->turn >= tr->turn - 50; i--)
        if (has(tr->msgs[i]->text, "stalker corpse")) return 1;
    return 0;
}

/* the selection just answered was for this verb */
static int verb(Tracker *tr, const char *v) { return tr->sel && tr->sel->n_after <= 4 && seqc(tr->sel->verb, v); }

/* self_invis_message (potion.c:455): a wand of make invisible zapped at yourself (zap.c:2394) or a blessed potion
 * (potion.c:744) give the intrinsic, anything else is timed */
static int permanent_invis(Tracker *tr) {
    Sel *s = tr->sel;
    if (!s || s->n_after > 4) return 0;
    if (seqc(s->verb, "zap")) return 1;
    if (!seqc(s->verb, "drink")) return 0;
    TItem *it = s->has_removed && s->removed ? s->removed : s->letter ? inv_get(tr, s->letter) : NULL;
    return it && it->d && seqc(it->d->buc, "blessed");
}

/* the turn a later message of this session within `within` turns first ends timed property p (a catalogue rule that takes
 * it away), NONE if none */
static int64_t msg_end(Tracker *tr, S p, int64_t within) {
    Cap c;
    const Rx *rx[8];
    int n = 0;
    for (int k = 0; k < LEN(PRULES) && n < 8; k++) if (PRULES[k].op == PO_timed && !PRULES[k].value && seqc(p, PRULES[k].prop)) rx[n++] = PRULES[k].rx;
    for (int i = tr->cur_i + 1; n && tr->cur_i >= 0 && i < tr->nmsgs && tr->msgs[i]->turn <= tr->turn + within; i++)
        for (int k = 0; k < n; k++) if (rx_match(rx[k], tr->msgs[i]->text, 0, &c)) return tr->msgs[i]->turn;
    return NONE;
}

static void apply(Tracker *tr, const PRule *e, S text, Cap *c) {
    struct Props *P = tr->props;
    S p = e->prop ? sc(e->prop) : (S){0};
    switch (e->op) {
    case PO_intrinsic: intr(tr, p, SRC_OUTSIDE, e->value); break;
    case PO_intrinsic_map: {
        const char *w = NULL;
        for (int g = 1; g <= e->rx->ngroups; g++) {
            S x = rx_group(text, c, g);
            if (!x.p || !x.n) continue;
            x = strip(x);
            for (int k = 0; e->list[k]; k += 2) if (seqc(x, e->list[k])) w = e->list[k + 1];
        }
        if (!w) for (int k = 0; e->list[k]; k += 2) if (has(text, e->list[k])) w = e->list[k + 1];
        if (w) intr(tr, sc(w), strncmp(e->id, "pray", 4) ? SRC_EXPER : SRC_OUTSIDE, e->value);
        break;
    }
    case PO_intrinsics:
        for (int k = 0; e->list[k]; k++) intr(tr, sc(e->list[k]), SRC_OUTSIDE, 1);
        break;
    case PO_has_property:
        if (tr->wizard && e->prompt) return;
        if (!held(tr, p)) proof(tr, p, SRC_PROOF);
        break;
    case PO_intrinsic_or_timed:
        if (P->stalker_t != NONE && tr->turn - P->stalker_t <= 1) {  /* the stalker's own message: the hero was not invisible */
            intr(tr, p, SRC_OUTSIDE, 0);
            if (P->stalker_si) intr(tr, sc("see_invis"), SRC_OUTSIDE, 0);
            P->stalker_t = NONE;
        }
        if (verb(tr, "put on")) break;  /* do_wear.c Ring_on: the ring's own */
        if (permanent_invis(tr)) { intr(tr, p, SRC_OUTSIDE, 1); break; }
        /* potion.c peffects (a potion or the spell): rn1(15, 31) turns; eat.c cpostfx: a stalker's rn1(100, 50) */
        if (seqc(p, "invis") && e->value) {
            int st = stalker_near(tr), drink = verb(tr, "drink");
            timed_add(tr, p, st ? 50 : 31, st ? 149 : drink ? 45 : 149, 0);
            int64_t end = msg_end(tr, p, (st || !drink ? 149 : 45) + TIMED_SLACK);
            if (end != NONE) P->timed.v[timed_at(P, p)].end = end;
            break;
        }
        /* fall through */
    case PO_timed: {
        for (int k = P->maybe.n - 1; k >= 0; k--) if (!P->maybe.v[k].from && seq(P->maybe.v[k].p, p)) DEL(P->maybe, k);  /* settled by this text */
        int i = timed_at(P, p);
        if (e->value) {
            int64_t until = e->max ? tr->turn + e->max + TIMED_SLACK : 0, end = msg_end(tr, p, e->max ? e->max + TIMED_SLACK : 1000);
            end = end == NONE ? 0 : end;
            /* a later message that ends it, and vomiting's countdown texts: each shows at most when the end is (the screen's
             * turn lags the game's), so the earliest */
            for (int k = 0; seqc(p, "vomiting") && k < LEN(VOMIT_LEFT); k++)
                if (has(text, VOMIT_LEFT[k].text)) { until = tr->turn + VOMIT_LEFT[k].left + TIMED_SLACK; if (!end || tr->turn + VOMIT_LEFT[k].left < end) end = tr->turn + VOMIT_LEFT[k].left; }
            if (end && i >= 0 && P->timed.v[i].end > tr->turn && P->timed.v[i].end < end) end = P->timed.v[i].end;
            if (i < 0) PUSH(P->timed, ((Timed){p, 1, until, end})); else { P->timed.v[i].msg = 1; P->timed.v[i].until = until; P->timed.v[i].end = end; }
        } else if (i >= 0) DEL(P->timed, i);
        break;
    }
    case PO_status: {
        int i = kv_at(&P->status, sc(e->status));
        if (e->value) { if (i < 0) PUSH(P->status, ((KV2){sc(e->status), {0}, tr->turn})); else P->status.v[i].v = tr->turn; }
        else if (i >= 0) DEL(P->status, i);
        break;
    }
    case PO_lycanthropy:
        P->lycanthropy = e->value;
        /* the biter: the were named nearest before (its bite message is often behind an ESC at --More--) */
        P->lycn = e->value && P->were.p && tr->turn - P->were_turn <= WERE_WINDOW ? P->were : (S){0};
        if (e->value) lk_obs_what(tr, "lycn", P->lycn.p ? P->lycn : sc("")); else lk_obs(tr, "lycn_off");  /* the ledger carries it through prayers */
        break;
    }
}

/* potion.c peffects POT_SEE_INVISIBLE: it tastes like fruit juice, and one not cursed ends blindness at once ("which will
 * help them identify the potion"); blessed gives the intrinsic, any other rn1(100, 750) more turns */
static void maybe_from(Tracker *tr, S p, int64_t until, int64_t tmax) {
    struct Props *P = tr->props;
    int i;
    for (i = 0; i < P->maybe.n; i++) if (seq(P->maybe.v[i].p, p)) break;
    if (i < P->maybe.n) { if (until > P->maybe.v[i].until) P->maybe.v[i].until = until; P->maybe.v[i].from = tr->turn; if (tmax > P->maybe.v[i].tmax) P->maybe.v[i].tmax = tmax; }
    else PUSH(P->maybe, ((Maybe){p, until, tr->turn, tmax}));
}

/* 1 blessed, 0 not, -1 not known: objnam.c doname names every known state but a Priest's uncursed */
static int blessed_of(Tracker *tr, TItem *it) {
    if (!it || !it->d) return -1;
    if (it->d->buc.n) return seqc(it->d->buc, "blessed");
    return tr->hero.role.p && seqc(tr->hero.role, "Priest") ? 0 : -1;
}

/* potion.c peffects: juice's taste ("This tastes like slime mold juice.", objnam.c fruitname; hallucinating "... all-natural
 * beverage.", when water's hliquid may be "fruit juice"; cursed "Yecch!  This tastes rotten."), not water's or castor oil's */
static int juice_taste(Tracker *tr, S t) {
    if (startsc(t, "Yecch!  This tastes ")) return 1;
    return startsc(t, "This tastes like ") && (endsc(t, " all-natural beverage.") || (endsc(t, " juice.") && !held(tr, sc("halluc"))));
}

/* the look a juice that cured blindness showed (potion.c peffects: only see invisible does; o_init.c: one look a type) */
static int si_look(Tracker *tr, TItem *it) {
    S look = tr->props->si_look;
    return look.n && it && it->d && seq(dn_singular(&tr->T, it->d->base), look);
}

/* see invisible from its potion: rn1(100, 750) more turns, blessed the intrinsic (bl: 1 blessed, 0 not, -1 not known) */
static void see_invis_dose(Tracker *tr, int bl) {
    S p = sc("see_invis");
    if (bl == 1) { intr(tr, p, SRC_OUTSIDE, 1); return; }
    timed_add(tr, p, 750, 849, 0);
    if (bl < 0) maybe_from(tr, p, FOREVER, 0);  /* blessed or not, the screen not telling */
}

static void see_invis_potion(Tracker *tr, S text) {
    struct Props *P = tr->props;
    Sel *s = tr->sel;
    if (!s || s->n_after > 4 || !seqc(s->verb, "drink")) return;
    /* do_name.c docall: "Call a cyan potion:" names the look of a potion the drink left unknown */
    if (startsc(text, "Call ") && endsc(text, ":") && (s == P->si_cured || s == P->si_juice)) {
        S look = sub(text, startsc(text, "Call an ") ? 8 : startsc(text, "Call a ") ? 7 : 5, text.n - 1);
        if (s == P->si_cured) P->si_look = sdup(&tr->A, look);
        else if (P->si_look.n && seq(look, P->si_look)) see_invis_dose(tr, P->si_bl);
        P->si_cured = P->si_juice = NULL;
        return;
    }
    TItem *it = s->has_removed && s->removed ? s->removed : s->letter ? inv_get(tr, s->letter) : NULL;
    int known = it && it->d && (seqc(dn_singular(&tr->T, it->d->base), "potion of see invisible") || si_look(tr, it));
    int bl = blessed_of(tr, it), typed = !it || !it->d || dn_obj_lookup(&tr->T, it->d->base);
    if (!it) {  /* the answer not shown: the prompt's potions that may be see invisible, all alike or not known */
        const Obj *si = dn_by_name(sc("potion of see invisible"));
        int n = 0, nk = 0, nt = 0, b = -2;
        for (int i = 0; si && i < s->ncands; i++) {
            TItem *c = inv_get(tr, s->cands[i]);
            if (!c || !c->d || !may_be(tr, c, si)) continue;
            int cb = blessed_of(tr, c);
            n++; nk += seqc(dn_singular(&tr->T, c->d->base), "potion of see invisible") || si_look(tr, c); nt += !!dn_obj_lookup(&tr->T, c->d->base);
            b = b == -2 || b == cb ? cb : -1;
        }
        if (s->ncands && !n) return;
        if (n) { known = nk == n; typed = nt == n; bl = b; }
    }
    int taste = juice_taste(tr, text);
    int cured = seqc(text, "You can see again.") && tr->cur_i > 0 && juice_taste(tr, tr->msgs[tr->cur_i - 1]->text);
    /* a juice taste from a potion of no known type: fruit juice or see invisible, the screen not telling which */
    if (!known && taste && !typed) {
        maybe_from(tr, sc("see_invis"), bl ? FOREVER : tr->turn + 849 + TIMED_SLACK, bl == 1 ? 0 : tr->turn + 849 + TIMED_SLACK);
        P->si_juice = s; P->si_bl = bl;
        return;
    }
    if (known ? !taste : !cured && !seqc(text, "You can see through yourself, but you are visible!")) return;
    if (!known && !typed) {  /* the look is see invisible's */
        if (it) P->si_look = sdup(&tr->A, dn_singular(&tr->T, it->d->base));
        else P->si_cured = s;
    }
    P->si_juice = NULL;
    see_invis_dose(tr, bl);
}

/* potion.c peffects POT_MONSTER_DETECTION, blessed (a Skilled cast of the spell too, spell.c): rn1(40, 21) more turns of it,
 * 1 once 300 are left, so never more than 359 */
#define DETECT_MAX 359
/* more turns of a timed property from turn t0, between lo and hi (incr_itimeout), held for certain through the sum of the
 * least, at most through the sum of the most (capped at cap turns from t0 when cap) */
static void timed_add_at(Tracker *tr, S p, int64_t lo, int64_t hi, int64_t cap, int64_t t0) {
    struct Props *P = tr->props;
    int i = timed_at(P, p);
    Timed *t = i >= 0 ? &P->timed.v[i] : NULL;
    int64_t until = (t && t->until > t0 ? t->until : t0 + TIMED_SLACK) + hi;
    int64_t sure = (t && t->msg && t->sure > t0 ? t->sure : t0) + lo;
    if (cap && until > t0 + cap + TIMED_SLACK) until = t0 + cap + TIMED_SLACK;
    if (cap && sure > t0 + cap) sure = t0 + cap;
    if (!t) PUSH(P->timed, ((Timed){p, 1, until, 0, sure}));
    else if (t->msg) { t->until = until; t->sure = sure; }
}
static void timed_add(Tracker *tr, S p, int64_t lo, int64_t hi, int64_t cap) { timed_add_at(tr, p, lo, hi, cap, tr->turn); }
static void detect_timed(Tracker *tr, int64_t lo, int64_t hi) { timed_add(tr, sc("detect_monsters"), lo, hi, DETECT_MAX); }

/* a drink of a potion of monster detection named so, the messages after it from msgs[i0]: blessed when shown so, or when
 * neither of monster_detect's texts (detect.c: an uncursed or cursed one, strange_feeling's) follows in the command */
static void detect_quaffed(Tracker *tr, Sel *s, TItem *it, int i0) {
    if (!it || !it->d || !seqc(dn_singular(&tr->T, it->d->base), "potion of monster detection")) return;
    if (!seqc(it->d->buc, "blessed")) {
        if (it->d->buc.n) return;
        for (int i = i0; i >= 0 && i < tr->nmsgs && i < i0 + 12 && tr->msgs[i]->turn <= s->turn + 1; i++) {
            S t = tr->msgs[i]->text;
            if (tr->msgs[i]->prompt || endsc(t, "]")) break;
            if (seqc(t, "You sense the presence of monsters.") || seqc(t, "You feel threatened.") || seqc(t, "You get the heebie jeebies.") ||
                (startsc(t, "You have a ") && endsc(t, " feeling for a moment, then it passes."))) return;
        }
    }
    timed_add_at(tr, sc("detect_monsters"), 21, 60, DETECT_MAX, s->turn);
}

/* the first message after a drink is answered; a drink whose potion is not known yet waits for it (select.c apply_pending) */
static void detect_drink(Tracker *tr, S text) {
    struct Props *P = tr->props;
    Sel *s = tr->sel;
    Cap c;
    if (!s || s->answered >= 0 || s->n_after || !seqc(s->verb, "drink") || rx_match(&RX_state_CANCEL, text, 0, &c)) return;
    TItem *it = s->has_removed && s->removed ? s->removed : s->letter ? inv_get(tr, s->letter) : NULL;
    if (it) detect_quaffed(tr, s, it, tr->cur_i);
    else { P->dd = s; P->dd_msgs = tr->msgs; P->dd_i = tr->cur_i; }
}
static void detect_later(Tracker *tr) {
    struct Props *P = tr->props;
    Sel *s = P->dd;
    if (!s) return;
    if (P->dd_msgs != tr->msgs || tr->turn > s->turn + 20) { P->dd = NULL; return; }
    TItem *it = s->has_removed ? s->removed : NULL;
    if (!s->has_removed) {  /* else the one candidate gone from the pack that nothing else explains (a later listing lacks it) */
        int n = 0, l = 0;
        for (int i = 0; i < s->ncands; i++) if (!inv_get(tr, s->cands[i])) { n++; l = s->cands[i]; }
        TItem *r = n == 1 && letord(l) >= 0 ? tr->recent_removed[letord(l)] : NULL;
        if (n > 1 || !r || !startsc(r->rwhy, "prompt-absent")) return;
        it = r;
    }
    P->dd = NULL;
    detect_quaffed(tr, s, it, P->dd_i);
}

/* pager.c look_at_monster, lookat: a farlook's "[seen: ...]" lists the senses that show the monster (vision.c howmonseen),
 * each held then: see invisible, infravision, telepathy (tp_sensemon; for the hero's own glyph, Unblind_telepat) and
 * monster detection (only ever timed: browse_map's one-shot kind never reaches a farlook) */
static void seen_by(Tracker *tr, S list) {
    static const char *const W[][2] = {{"see invisible", "see_invis"}, {"infravision", "infravision"}, {"telepathy", "telepat"},
                                       {"monster detection", "detect_monsters"}};
    for (int a = 0, b; a < list.n; a = b + 2) {
        for (b = a; b < list.n && list.p[b] != ','; b++) ;
        S w = sub(list, a, b);
        for (int k = 0; k < LEN(W); k++) {
            if (!seqc(w, W[k][0]) || held(tr, sc(W[k][1]))) continue;
            if (k == 3) detect_timed(tr, 0, DETECT_MAX); else proof(tr, sc(W[k][1]), SRC_PROOF);
        }
    }
}

/* the monster a text names after "invisible " (monst.c, as PFORMS; a temple's priest by priest.c priestname): 1 if one */
static int names_monster(S rest) {
    if (startsc(rest, "renegade ")) rest = sub(rest, 9, rest.n);
    if (startsc(rest, "priest") || startsc(rest, "high priest")) return 1;
    for (int i = 0; i < LEN(PFORMS); i++) {
        S n = sc(PFORMS[i].name);
        if (rest.n >= n.n && !memcmp(rest.p, n.p, n.n) && (rest.n == n.n || !((rest.p[n.n] | 32) >= 'a' && (rest.p[n.n] | 32) <= 'z'))) return 1;
    }
    return 0;
}

/* blind about now: a status line within a turn of it shows Blind (or is cut at the edge where Blind would be), or a text that
 * blinds came just before or one that ends blindness just after (the status line lags the messages); a telepath sees
 * invisible monsters then (display.h tp_sensemon) */
static int blind_near(Tracker *tr) {
    if (tr->props->blind_t >= tr->turn - 1) return 1;
    for (int i = tr->st_i - 2 < 0 ? 0 : tr->st_i - 2; tr->status && i < tr->nstatus; i++) {
        const Status *s = tr->status[i].st;
        if (!HAS(s, K_TURN) || s->v[K_TURN] < tr->turn - 1) continue;
        if (s->v[K_TURN] > tr->turn + 1) break;
        if (s->edge_cut || s->cond_more) return 1;  /* a line cut at the terminal's edge may hide Blind */
        for (int k = 0; k < s->nconds; k++) if (s->conds[k] == COND_BLIND) return 1;
    }
    for (int i = tr->cur_i + 1; tr->cur_i >= 0 && i < tr->nmsgs && i <= tr->cur_i + 8 && tr->msgs[i]->turn <= tr->turn + 1; i++)
        if (seqc(tr->msgs[i]->text, "You can see again.")) return 1;
    return 0;
}

/* do_name.c x_monnam: a monster the hero cannot spot (display.h canspotmon) is "it", so one named "invisible" is spotted:
 * not blind, with no telepathy that shows it (no extrinsic kind, no unidentified amulet or helmet that may be one), no
 * monster detection, held or unsure, and no warning of its kind (Sting, Orcrist, Grimtooth; a form's), it is seen (mondata.h mon_visible:
 * See_invisible). Texts that name it whether spotted or not (noit_Monnam: a pet's, a seducer's, the engulfer's, probing,
 * a saddle, a vampire rising) and a saddled one (the steed's) are left out; mcastu.c MGC_DISAPPEAR's "becomes transparent"
 * is See_invisible's own */
static void invisible_seen(Tracker *tr, S text) {
    Cap c;
    struct Props *P = tr->props;
    if (rx_search(&RX_props_BLINDED, text, 0, &c)) P->blind_t = tr->turn;  /* the status line shows Blind a step later */
    if (!rx_search(&RX_props_INVIS_MON, text, 0, &c) || rx_search(&RX_props_NOIT, text, 0, &c)) return;
    int i = sfind(text, sc("invisible "), 0);
    if ((i < 0 ? !endsc(text, " suddenly becomes transparent!") : !names_monster(sub(text, i + 10, text.n))) || held(tr, sc("see_invis"))) return;
    if (held(tr, sc("blinded")) || blind_near(tr) || held(tr, sc("detect_monsters")) || P->form.n) return;
    for (int k = 0; k < P->maybe.n; k++) if (seqc(P->maybe.v[k].p, "detect_monsters") && P->maybe.v[k].until >= tr->turn) return;  /* unsure */
    extrinsics(tr);
    for (int k = 0; k < P->next; k++) if (!strcmp(P->ext[k].p, "telepat")) return;
    EACH(tr, it) {
        if ((has_slot(it, S_AMULET) || has_slot(it, S_HELMET)) && may_give(tr, it, sc("telepat"))) return;
        const Art *a = has_slot(it, W_WEAPON) && it->d ? dn_artifact(it->d->named.n ? it->d->named : it->d->base) : NULL;
        if (a && (!strcmp(a->name, "Sting") || !strcmp(a->name, "Orcrist") || !strcmp(a->name, "Grimtooth"))) return;
    }
    proof(tr, sc("see_invis"), SRC_PROOF);
}

/* a resistance shown by its own text: uhitm.c passive (a mild chill, mildly warm, a mild tingle), zap.c buzz (Reflecting
 * while blind); zhitu's "aren't affected" after a lightning ray (a death ray's is magic resistance), mhitu.c explmu's
 * "unaffected by it" after the sphere named exploding just before */
static void resisted(Tracker *tr, S text) {
    static const char *const OWN[][2] = {{"You feel a mild chill.", "cold_res"}, {"You feel mildly warm.", "fire_res"},
                                         {"You feel a mild tingle.", "shock_res"}, {"For some reason you are not affected.", "reflecting"}};
    static const char *const AFTER[][3] = {{"You aren't affected.", "The bolt of lightning hits you!", "shock_res"},
                                           {"You aren't affected.", "The blast of lightning hits you!", "shock_res"},
                                           {"You aren't affected.", "The death ray hits you!", "antimagic"},
                                           {"You seem unaffected by it.", "The freezing sphere explodes!", "cold_res"},
                                           {"You seem unaffected by it.", "The flaming sphere explodes!", "fire_res"},
                                           {"You seem unaffected by it.", "The shocking sphere explodes!", "shock_res"}};
    const char *p = NULL;
    for (int k = 0; k < LEN(OWN); k++) if (seqc(text, OWN[k][0])) p = OWN[k][1];
    S prev = tr->cur_i > 0 ? tr->msgs[tr->cur_i - 1]->text : S0;
    for (int k = 0; !p && prev.p && k < LEN(AFTER); k++) if (seqc(text, AFTER[k][0]) && seqc(prev, AFTER[k][1])) p = AFTER[k][2];
    if (p && !held(tr, sc(p))) proof(tr, sc(p), SRC_PROOF);
}

/* a worn mummy wrapping blocks invisibility (worn.c w_blocks: BInvis) */
static int wrapped(Tracker *tr) {
    EACH(tr, it) if (it->nw && it->d && seqc(dn_singular(&tr->T, it->d->base), "mummy wrapping")) return 1;
    return 0;
}

static int eyes_worn(Tracker *tr) {
    EACH(tr, it) if (it->nw && it->d && (has(it->d->base, "Eyes of the Overworld") || has(it->d->named, "Eyes of the Overworld"))) return 1;
    return 0;
}

/* a meal of monster mon's corpse or tin ends with this text (eat.c done_eating, consume_tin, both calling cpostfx): "You
 * finish eating the mon corpse.", "You consume homemade mon.", or "You're finally finished." with mon's corpse the last
 * one an eating text named before */
static int meal_of(Tracker *tr, S text, const char *mon) {
    char the[64], own[64], tin[64], baby[64], any[64];
    snprintf(the, sizeof the, "the %s corpse", mon); snprintf(own, sizeof own, "%s's corpse", mon);
    snprintf(tin, sizeof tin, " %s.", mon); snprintf(baby, sizeof baby, "baby %s", mon); snprintf(any, sizeof any, " %s corpse", mon);
    if (startsc(text, "You finish eating ")) return has(text, the) || has(text, own);
    if (startsc(text, "You consume ")) return endsc(text, tin) && !has(text, baby);
    if (!seqc(text, "You're finally finished.")) return 0;
    for (int i = tr->cur_i - 1; i >= 0 && i >= tr->cur_i - 40 && tr->msgs[i]->turn >= tr->turn - 200; i--) {
        S t = tr->msgs[i]->text;
        if ((startsc(t, "There is ") && has(t, " corpse here; eat it?")) || (startsc(t, "This ") && has(t, " corpse tastes")) ||
            startsc(t, "You stop eating ") || startsc(t, "You begin eating ") || startsc(t, "You resume "))
            return (has(t, any) || has(t, own)) && !has(t, baby);
    }
    return 0;
}

/* eat.c cpostfx: the monsters whose meal always conveys an intrinsic: the only one intrinsic_possible gives, and a level
 * givit's chance never beats (floating eye: telepathy, chance 1; dragons and uniques: level 15 or more, chance 15) */
static const char *const CONVEY[][2] = {{"floating eye", "telepat"}, {"red dragon", "fire_res"}, {"white dragon", "cold_res"},
                                        {"orange dragon", "sleep_res"}, {"black dragon", "disint_res"}, {"blue dragon", "shock_res"},
                                        {"green dragon", "poison_res"}, {"Medusa", "poison_res"}, {"Ixoth", "fire_res"},
                                        {"Master Kaen", "poison_res"}, {"Scorpius", "poison_res"}};

/* eat.c cpostfx PM_STALKER: eaten while invisible, intrinsic invisibility and see invisible ("You feel hidden!" only when the
 * invisibility was not intrinsic); else timed invisibility, whose self_invis_message undoes this */
static void stalker_eaten(Tracker *tr) {
    struct Props *P = tr->props;
    if (!held(tr, sc("invis")) || wrapped(tr)) return;  /* youprop.h Invis: !BInvis */
    P->stalker_t = tr->turn; P->stalker_si = !held(tr, sc("see_invis"));
    intr(tr, sc("invis"), SRC_OUTSIDE, 1); intr(tr, sc("see_invis"), SRC_OUTSIDE, 1);
}

/* every message, before the rules take it: the were it names is the candidate biter */
void props_watch(Tracker *tr, S text) {
    Cap c;
    struct Props *P = tr->props;
    st_watch(tr, text);
    see_invis_potion(tr, text);
    detect_later(tr);
    detect_drink(tr, text);
    invisible_seen(tr, text);
    resisted(tr, text);
    if (seqc(text, "You feel lonely.")) detect_timed(tr, 21, 60);  /* potion.c peffects: a blessed detection that found no monster */
    if (rx_match(&RX_props_SEEN, text, 0, &c)) seen_by(tr, rx_group(text, &c, 1));
    /* monmove.c dochug: a psychic blast locks on to telepathy when the flayer is sensed (sensemon: telepathy, or monster
     * detection) */
    if (seqc(text, "It locks on to your telepathy!") && !held(tr, sc("telepat")) && !held(tr, sc("detect_monsters"))) proof(tr, sc("telepat"), SRC_PROOF);
    if (startsc(text, "You finish eating ") || startsc(text, "You consume ") || seqc(text, "You're finally finished.")) {
        if (meal_of(tr, text, "stalker")) stalker_eaten(tr);
        for (int k = 0; k < LEN(CONVEY); k++) if (meal_of(tr, text, CONVEY[k][0])) intr(tr, sc(CONVEY[k][1]), SRC_OUTSIDE, 1);
    }
    /* no speed left: mhitu.c u_slow_down and timeout.c stoned_dialogue zero HFast, do_wear.c Boots_off says so; a later
     * stage of stoning or sliming shows the stage that zeroed it has passed (timeout.c stoned_dialogue 5, slime_dialogue 3) */
    if (seqc(text, "You slow down.") || seqc(text, "Your quickness feels less natural.") || seqc(text, "You are slowing down.") ||
        seqc(text, "You feel yourself slow down.") || seqc(text, "Your limbs are stiffening.") || seqc(text, "Your extremities are stiffening.") ||
        seqc(text, "Your limbs have turned to stone.") || seqc(text, "Your extremities have turned to stone.") ||
        seqc(text, "You have turned to stone.") || seqc(text, "You are a statue.") || endsc(text, " are getting oozy.") ||
        seqc(text, "Your skin begins to peel away.") || startsc(text, "You are turning into ") || startsc(text, "You have become ")) {
        intr(tr, sc("fast"), SRC_OUTSIDE, 0);
        int i = timed_at(P, sc("fast"));
        if (i >= 0) DEL(P->timed, i);
    }
    /* eat.c fprefx: tripe not to the hero's taste sickens one time in two (not a Caveman, CANNIBAL_ALLOWED), rn1(reqtime, 14)
     * turns with no word of it until the countdown's (reqtime: oc_delay 2) */
    if (seqc(text, "Yak - dog food!") && !startsc(tr->hero.role, "Cav") && timed_at(P, sc("vomiting")) < 0) {
        int i;
        for (i = 0; i < P->maybe.n && !seqc(P->maybe.v[i].p, "vomiting"); i++) ;
        if (i == P->maybe.n) PUSH(P->maybe, ((Maybe){sc("vomiting"), 0}));
        P->maybe.v[i].until = tr->turn + 15 + TIMED_SLACK;
    }
    /* potion.c peffects: a cursed potion of invisibility's own text; its rn1(15, 31) turns are silent when the hero is
     * invisible already, blind or in a mummy wrapping (else self_invis_message's "Gee! ..." came first and counted them) */
    if (seqc(text, "For some reason, you feel your presence is known.")) {
        S prev = tr->cur_i > 0 ? tr->msgs[tr->cur_i - 1]->text : S0;
        if (verb(tr, "drink") && !startsc(prev, "Gee!") && !startsc(prev, "Far out")) timed_add(tr, sc("invis"), 31, 45, 0);
    }
    /* priest.c priest_talk: each blessing adds rn1(500, 500) turns of clairvoyance */
    if (seqc(text, "\"I bestow upon thee a blessing.\"")) timed_add(tr, sc("clairvoyant"), 500, 999, 0);
    /* monmove.c dochug: a mind flayer's psychic blast names latent telepathy only when the hero has it (Blind_telepat) */
    if (seqc(text, "It locks on to your latent telepathy!") && !held(tr, sc("telepat"))) proof(tr, sc("telepat"), SRC_PROOF);
    /* an invoked power's texts: the carried artifact that has it (the answer to #invoke is not always shown) */
    for (int k = 0; k < LEN(INVOKED); k++) {
        if (seqc(text, INVOKED[k].off)) { P->invoked[k] = 0; P->ext_ver = -1; }
        if (!startsc(text, INVOKED[k].on) || (k == 1 && !endsc(text, " transparency..."))) continue;
        EACH(tr, it) {
            const Art *a = it->d ? dn_artifact(it->d->named.n ? it->d->named : it->d->base) : NULL;
            if (a && !strcmp(a->invoke, INVOKED[k].inv)) P->invoked[k] = it->l;
        }
        P->ext_ver = -1;
    }
    /* do_wear.c Ring_off_or_gone, Cloak_off, timeout.c nh_timeout: shown only when no invisibility is left (artifact.c
     * arti_invoke's unfading is not) */
    int invoked = verb(tr, "invoke");
    if ((startsc(text, "Your body seems to unfade") && !invoked) || seqc(text, "Suddenly you can no longer see through yourself.") ||
        (seqc(text, "Suddenly you can see yourself.") && !verb(tr, "eat")) ||  /* eat.c cpostfx's (a ring of see invisible) is not */
        seqc(text, "You are no longer invisible.") || seqc(text, "You can no longer see through yourself.")) {
        intr(tr, sc("invis"), SRC_OUTSIDE, 0);
        int i = timed_at(P, sc("invis"));
        if (i >= 0) DEL(P->timed, i);
    }
    /* the same texts, potion.c self_invis_message and potionbreathe, do_wear.c Cloak_on, Ring_off and the mummy wrapping's:
     * worded for a hero who does not see invisible */
    if ((seqc(text, "Your body seems to unfade...") && !invoked) || seqc(text, "You are no longer invisible.") ||
        (endsc(text, "ou can't see yourself.") && (startsc(text, "Gee!") || startsc(text, "Far out"))) ||
        seqc(text, "Suddenly you cannot see yourself.") || seqc(text, "You can see yourself!") ||
        seqc(text, "You can no longer see yourself.") || seqc(text, "For an instant you couldn't see yourself!")) {
        intr(tr, sc("see_invis"), SRC_OUTSIDE, 0);
        int i = timed_at(P, sc("see_invis"));
        if (i >= 0) DEL(P->timed, i);
    }
    /* and for one who does */
    if ((has(text, "ou can see right through yourself.") || seqc(text, "You can no longer see through yourself.") ||
         seqc(text, "Your body seems to unfade completely.") || seqc(text, "Suddenly you can no longer see through yourself.") ||
         seqc(text, "Suddenly you can see through yourself.") || seqc(text, "You can see through yourself.") ||
         seqc(text, "You can no longer see through yourself!") || seqc(text, "For an instant you could see right through yourself!")) &&
        !held(tr, sc("see_invis")))
        proof(tr, sc("see_invis"), SRC_PROOF);
    /* do_wear.c Ring_on and Ring_off (see invisible), Cloak_off (mummy wrapping): shown only while the hero is invisible
     * (Cloak_on's is the cloak's own) */
    if ((seqc(text, "Suddenly you are transparent, but there!") || (seqc(text, "Suddenly you cannot see yourself.") && verb(tr, "remove")) ||
         seqc(text, "You can see through yourself.") || seqc(text, "You can no longer see yourself.")) && !held(tr, sc("invis")))
        proof(tr, sc("invis"), SRC_PROOF);
    /* potion.c make_blinded: blindness the Eyes of the Overworld override (Blinded, not Blind) is seeing while blind
     * (cmd.c), from a dimming, their putting on while blind or a blinding while they are worn (or whose vision clears at once)
 * to the brightening at its end */
    if (startsc(text, "Your vision seems to brighten for a moment")) {
        intr(tr, sc("see_while_blind"), SRC_OUTSIDE, 0);
        int i = timed_at(P, sc("see_while_blind"));
        if (i >= 0) DEL(P->timed, i);
    } else if (startsc(text, "Your vision seems to dim for a moment") || seqc(text, "You can see!") ||  /* do_wear.c Blindf_on */
               seqc(text, "Your vision quickly clears.") ||  /* decl.c vision_clears: blinded and still not Blind (mhitu.c, potion.c) */
               ((startsc(text, "You are blinded by ") || startsc(text, "You are momentarily blinded by ")) && eyes_worn(tr))) {
        int i = timed_at(P, sc("see_while_blind"));
        if (i < 0) PUSH(P->timed, ((Timed){sc("see_while_blind"), 1, 0}));
    }
    if (rx_match(&RX_props_UNBLESSED, text, 0, &c)) unblessed(P);
    /* mon.c xkilled: a priest of the hero's god killed (p_coaligned) zeroes u.ublessed; a temple's or a high priest is
     * one (ispriest), the Astral Plane's other priests are minions; the god's alignment from the role's pantheon (role.c,
     * a Priest's is drawn) against the status line's */
    if (rx_match(&RX_props_PRIEST_KILL, text, 0, &c) && P->align && tr->hero.role.p &&
        (rx_group(text, &c, 1).n || !tr->stats.has_loc || !startsc(tr->stats.loc, "Astral"))) {
        S god = rx_group(text, &c, 2);
        int al = !strcmp(P->align, "Lawful") ? 1 : !strcmp(P->align, "Neutral") ? 2 : !strcmp(P->align, "Chaotic") ? 3 : 0;
        for (int i = 0; al && i < LEN(PANTHEONS); i++)
            if (seqc(tr->hero.role, PANTHEONS[i][0]) && seqc(god, PANTHEONS[i][al])) unblessed(P);
    }
    /* priest.c priestname: an Astral high priest out of reach is named without his god, and one of the three may be the
     * hero's: divine protection is unsure */
    if ((seqc(text, "You kill the high priest!") || seqc(text, "You kill the high priestess!") || seqc(text, "You kill the invisible high priest!") ||
         seqc(text, "You kill the invisible high priestess!")) && tr->stats.has_loc && startsc(tr->stats.loc, "Astral")) {
        int i = intr_at(P, sc("protection"));
        if (i >= 0 && P->intr.v[i].src & (SRC_OUTSIDE | SRC_ENLIGHT)) {
            unblessed(P);
            for (i = 0; i < P->maybe.n && !seqc(P->maybe.v[i].p, "protection"); i++) ;
            if (i == P->maybe.n) PUSH(P->maybe, ((Maybe){sc("protection"), FOREVER, 0}));
        }
    }
    if (rx_match(&RX_props_FUMBLE, text, 0, &c)) fumbled(tr);
    if (seqc(text, "You walk very quietly.") || seqc(text, "You float imperceptibly.")) stealth_on(tr);
    if (rx_match(&RX_props_OUCH, text, 0, &c)) { P->ouch_t = tr->turn; ouch_legs(tr); }
    if (rx_match(&RX_props_EDIBLE, text, 0, &c)) intr(tr, sc("edibility"), SRC_OUTSIDE, 1);
    else if (rx_search(&RX_props_INEDIBLE, text, 0, &c)) intr(tr, sc("edibility"), SRC_OUTSIDE, 0);
    /* eat.c cpostfx: PM_HUMAN_WERE*, the only were forms that leave a corpse (monst.c G_NOCORPSE); a hallucinated name is any */
    if (rx_match(&RX_props_WERE_EATEN, text, 0, &c) && timed_at(P, sc("halluc")) < 0) {
        P->lycanthropy = 1; P->lycn = sdup(&tr->A, rx_group(text, &c, 1));
        lk_obs_what(tr, "lycn", P->lycn);
    }
    if (!rx_search(&RX_props_WERE, text, 0, &c)) return;
    P->were = sdup(&tr->A, rx_group(text, &c, 1)); P->were_turn = tr->turn;
    if (P->lycanthropy && startsc(text, "You turn into ")) { P->lycn = P->were; lk_obs_what(tr, "lycn", P->lycn); }  /* were.c you_were: the hero's own species */
}

/* the first rule the message matches; 1 when there is one */
int props_message(Tracker *tr, S text, Msg *m) {
    Cap c;
    for (int i = 0; i < LEN(PEXTRA); i++)
        if (rx_match(PEXTRA[i].rx, text, 0, &c)) {
            for (int k = 0; k < 3 && PEXTRA[i].e[k].p; k++) intr(tr, sc(PEXTRA[i].e[k].p), SRC_OUTSIDE, PEXTRA[i].e[k].v);
            return 1;
        }
    for (int i = 0; i < LEN(PRULES); i++)
        if (rx_match(PRULES[i].rx, text, 0, &c)) { apply(tr, &PRULES[i], text, &c); return 1; }
    return 0;
}

/* ---------------------------------------------------------------- windows */

/* the property an enlightenment line states (cmd.c attributes_enlightenment); p == NULL: none */
S props_enl_line(Tracker *tr, S ln) {
    Cap c;
    int a = startsc(ln, "You are ") ? 8 : startsc(ln, "You were ") ? 9 : 0;
    if (a && endsc(ln, ".") && ln.n > a + 1) {
        S ph = sub(ln, a, ln.n - 1);
        for (int i = 0; i < LEN(STATUS_PHRASES); i++) if (seqc(ph, STATUS_PHRASES[i][0])) return sc(STATUS_PHRASES[i][1]);
    }
    /* cmd.c status_enlightenment: a death's own cause, wounded legs, and a steed sharing the flight */
    for (int i = 0; i < LEN(STATUS_LINES); i++) if (seqc(ln, STATUS_LINES[i][0])) return sc(STATUS_LINES[i][1]);
    if (startsc(ln, "You and ")) {
        if (endsc(ln, " were flying.") || endsc(ln, " are flying.")) return sc("flying");
        if (endsc(ln, " were levitating.") || endsc(ln, " are levitating.")) return sc("levitation");
    }
    for (int i = 0; i < LEN(ENL_PAT); i++) {
        const EnlPat *e = &ENL_PAT[i];
        if (!rx_match(e->rx, ln, 0, &c)) continue;
        if (!e->phrase) return e->res ? sc(e->res) : (S){0};
        S ph = rx_group(ln, &c, e->g);
        for (int pass = 0; pass < 2; pass++) {
            for (int k = 0; k < LEN(ENL_PHRASE); k++) if (seqc(ph, ENL_PHRASE[k][0])) return ENL_PHRASE[k][1] ? sc(ENL_PHRASE[k][1]) : (S){0};
            if (startsc(ph, "very ")) ph = sub(ph, 5, ph.n);
            else if (startsc(ph, "extremely ")) ph = sub(ph, 10, ph.n);
            else break;
        }
        return (S){0};
    }
    return (S){0};
}

/* properties only ever timed: an enlightenment line starts them, to lapse as their causes allow (potion.c peffects:
 * blessed monster detection adds rn1(40, 21) while under 300 left; seeing while blind ends at its own message) */
static const struct { const char *p; int max; } ENL_TIMED[] = {{"detect_monsters", 359}, {"see_while_blind", 0}};

/* the properties the hero's own intrinsic can hold: the FROMOUTSIDE and FROMRACE gains (eat.c, pray.c, potion.c, sit.c,
 * fountain.c, zap.c, priest.c, u_init.c), the timeouts (incr_itimeout, set_itimeout) and attrib.c's level tables; any other
 * comes only from an item or the form */
static int intrinsic_can(S p) {
    static const char *const H[] = {"aggravate_monster", "cold_res", "disint_res", "fast", "fire_res", "fumbling", "invis", "jumping",
                                    "poison_res", "protection", "see_invis", "shock_res", "sleep_res", "sleepy", "stealth", "telepat",
                                    "teleport_control", "teleport", "warn_of_mon", "clairvoyant", "deaf", "detect_monsters", "levitation",
                                    "passes_walls", "confusion", "halluc", "stunned", "see_while_blind"};
    for (int i = 0; i < LEN(H); i++) if (seqc(p, H[i])) return 1;
    for (int i = 0; i < LEN(PLEVELS); i++) if (seqc(p, PLEVELS[i].prop)) return 1;
    for (int i = 0; i < LEN(PROLE_OUT); i++) if (seqc(p, PROLE_OUT[i][1])) return 1;
    return 0;
}

void props_enlightenment(Tracker *tr, Win *w) {
    S found[128];
    int n = 0;
    for (int i = 0; i < w->nitems; i++) {
        if (w->items[i].kind == 1) continue;
        S ln = strip(w->items[i].text);
        if (!startsc(ln, "You ") && !startsc(ln, "Your ")) continue;
        S p = props_enl_line(tr, ln);
        if (p.p && p.n && n < 128) found[n++] = p;
    }
    struct Props *P = tr->props;
    /* the pages of one enlightenment, read in turn: the whole list once every page has shown */
    int pg = w->page == NONE || w->page < 1 ? 1 : w->page, np = w->npages == NONE || w->npages < 1 ? 1 : w->npages;
    if (pg == 1 || np != P->enl_np || pg > 63 || w->f - P->enl_f > 3) { P->enl.n = 0; P->enl_seen = 0; P->enl_np = np; P->enl_magic = 0; }
    P->enl_seen |= 1ull << (pg & 63); P->enl_f = w->f_last;
    for (int i = 0; i < n; i++) PUSH(P->enl, found[i]);
    for (int i = 0; i < w->nitems; i++) P->enl_magic |= seqc(strip(w->items[i].text), "Current Attributes:");
    /* every property shown, held or not: the magic list (^X's basic one has none, cmd.c doattributes) */
    if (P->enl_magic && np < 63 && P->enl_seen == ((1ull << (np + 1)) - 2)) {
        P->unrec_t = 0; P->since.n = 0;
        for (int i = P->maybe.n - 1; i >= 0; i--) {
            int k;
            for (k = 0; k < P->enl.n; k++) if (seq(P->enl.v[k], P->maybe.v[i].p)) break;
            if (k == P->enl.n) DEL(P->maybe, i);
        }
    }
    for (int i = 0; i < n; i++) {
        int k;
        for (k = 0; STATUS_PROPS[k]; k++) if (seqc(found[i], STATUS_PROPS[k])) break;
        if (STATUS_PROPS[k] || held(tr, found[i])) continue;
        for (k = 0; k < LEN(ENL_TIMED); k++) if (seqc(found[i], ENL_TIMED[k].p)) break;
        if (k < LEN(ENL_TIMED)) {
            if (ENL_TIMED[k].max) timed_add(tr, sc(ENL_TIMED[k].p), 0, ENL_TIMED[k].max, ENL_TIMED[k].max);
            else PUSH(tr->props->timed, ((Timed){sc(ENL_TIMED[k].p), 1, 0}));
            continue;
        }
        if (unid_for(tr, found[i]) || P->form.n) proof(tr, found[i], SRC_ENLIGHT);
        else if (!intrinsic_can(found[i])) proof_ex(tr, found[i], SRC_ENLIGHT, 1);  /* an item's the tracker has wrong, or the form's */
        else intr(tr, found[i], SRC_ENLIGHT, 1);
    }
}

static Spell *spell(Tracker *tr, S name) {
    struct Props *P = tr->props;
    for (int i = 0; i < P->spells.n; i++) if (seq(P->spells.v[i].name, name)) return &P->spells.v[i];
    Spell s = {.name = sdup(&tr->A, name), .t = NONE, .wt = NONE, .well = NONE, .learned_f = NONE, .level = NONE, .fail = NONE, .f = NONE};
    PUSH(P->spells, s);
    return &P->spells.v[P->spells.n - 1];
}

/* spell.c spelleffects: the menu's choice is not echoed, so a cast that may be detect monsters at Skilled or better (a blessed
 * potion's effect, potion.c peffects: rn1(40, 21) turns, no text while monsters show) leaves monster detection unsure for 60
 * turns, unless what follows tells it apart: a direction or position prompt, a failure, monster_detect's own texts (detect.c:
 * below Skilled), "You feel lonely." (its own rule), or a text of the hero's that another spell gives */
static void cast_maybe(Tracker *tr, Win *w) {
    struct Props *P = tr->props;
    int k = kv_at(&P->skills, sc("divination spells"));
    if (k >= 0 && (seqc(P->skills.v[k].s, "Restricted") || seqc(P->skills.v[k].s, "Unskilled") || seqc(P->skills.v[k].s, "Basic"))) return;
    int lo = 0, hi = tr->nmsgs;
    while (lo < hi) { int mid = (lo + hi) / 2; if (tr->msgs[mid]->f <= w->f_last) lo = mid + 1; else hi = mid; }
    if (P->msgs_cast == tr->msgs && P->cast_lo == lo) return;  /* another page of the same menu */
    P->msgs_cast = tr->msgs; P->cast_lo = lo;
    for (int i = lo; i < tr->nmsgs && i < lo + 16 && tr->msgs[i]->turn <= tr->turn + 1; i++) {
        S t = tr->msgs[i]->text;
        if (seqc(t, "You feel the amulet draining your energy away.") || startsc(t, "You hear ")) continue;
        if (startsc(t, "You ") || startsc(t, "Your ") || seqc(t, "In what direction?") || startsc(t, "Where do you want") ||
            startsc(t, "To what position") || seqc(t, "Never mind.") || startsc(t, "This spell")) return;
        if (tr->msgs[i]->prompt || endsc(t, "]") || startsc(t, "# ")) break;
    }
    int i;
    for (i = 0; i < P->maybe.n; i++) if (seqc(P->maybe.v[i].p, "detect_monsters")) break;
    int64_t until = (i < P->maybe.n && P->maybe.v[i].until > tr->turn ? P->maybe.v[i].until : tr->turn + TIMED_SLACK) + 60;
    if (until > tr->turn + DETECT_MAX + TIMED_SLACK) until = tr->turn + DETECT_MAX + TIMED_SLACK;
    if (i < P->maybe.n) P->maybe.v[i].until = until; else PUSH(P->maybe, ((Maybe){sc("detect_monsters"), until, 0}));
}

void props_spells_window(Tracker *tr, Win *w) {
    struct Props *P = tr->props;
    S shown[64];
    int n = 0;
    Cap c;
    for (int i = 0; i < w->nitems; i++) {
        S t = w->items[i].text;
        if (w->items[i].kind != 0 || !t.p || !rx_match(&RX_props_SPELL_ROW, t, 0, &c)) continue;
        S name = strip(rx_group(t, &c, 1)), ret = rx_group(t, &c, 5);
        ret = ret.p ? strip(ret) : S0;
        if (n < 64) shown[n++] = name;
        Spell *s = spell(tr, name);
        if (!s->has_ret || !seq(s->retention, ret) || s->wt == NONE) s->wt = tr->turn;
        s->level = toint(rx_group(t, &c, 2)); s->school = sdup(&tr->A, rx_group(t, &c, 3)); s->fail = toint(rx_group(t, &c, 4));
        s->retention = sdup(&tr->A, ret); s->has_ret = 1; s->f = tr->f;
    }
    if (n && (w->npages == NONE || !w->npages)) {
        /* the whole list: a spell not in it is gone */
        for (int i = P->spells.n - 1; i >= 0; i--) {
            int k;
            for (k = 0; k < n; k++) if (seq(shown[k], P->spells.v[i].name)) break;
            if (k == n) DEL(P->spells, i);
        }
        P->spells_doubt = NONE;
    }
    int known = 0;
    for (int i = 0; i < P->spells.n; i++) known |= seqc(P->spells.v[i].name, "detect monsters");
    if (known && w->title.p && startsc(w->title, "Choose which spell to cast")) cast_maybe(tr, w);
}

/* spell.c study_book: a new spell or a refreshed one is known for KEEN turns from now; 'quite well already' leaves
 * the count alone (more than a tenth of KEEN left) */
void props_spell_learned(Tracker *tr, S name, int study) {
    Spell *s = spell(tr, name);
    s->learned_f = tr->f;
    *(study ? &s->t : &s->well) = tr->turn;
}

/* u_init.c ini_inv initialspell: a kit spellbook's spell is known from turn 1 (the kit's books differ from game to game) */
void props_kit_spell(Tracker *tr, S name) {
    Spell *s = spell(tr, name);
    if (s->t != NONE || s->well != NONE) return;
    s->t = 1; s->learned_f = tr->f;
}

void props_spells_forgotten(Tracker *tr) {
    if (tr->props->spells.n) tr->props->spells_doubt = tr->turn;
}

/* #enhance rows (weapon.c enhance_weapon_skill): every skill the role can train, with its level */
void props_enhance_window(Tracker *tr, Win *w) {
    struct Props *P = tr->props;
    Cap c;
    for (int i = 0; i < w->nitems; i++) {
        S t = w->items[i].text;
        if (w->items[i].kind == 1 || !t.p || !rx_match(&RX_props_SKILL_ROW, t, 0, &c)) continue;
        S name = rx_group(t, &c, 1), lvl = rx_group(t, &c, 2);
        int k = kv_at(&P->skills, name);
        if (k < 0) PUSH(P->skills, ((KV2){sdup(&tr->A, name), sdup(&tr->A, lvl), 0}));
        else if (!seq(P->skills.v[k].s, lvl)) P->skills.v[k].s = sdup(&tr->A, lvl);
        if ((k = kv_at(&P->skill_adv, name)) >= 0) DEL(P->skill_adv, k);
    }
    P->skills_lost = 0;
}

void props_skill_advanced(Tracker *tr, S name) {
    struct Props *P = tr->props;
    int k = kv_at(&P->skills, name);
    if (k >= 0)
        for (int i = 0; i < LEN(SKILL_LEVELS) - 1; i++)
            if (seqc(P->skills.v[k].s, SKILL_LEVELS[i])) { P->skills.v[k].s = sc(SKILL_LEVELS[i + 1]); return; }
    if ((k = kv_at(&P->skill_adv, name)) >= 0) P->skill_adv.v[k].v++;
    else PUSH(P->skill_adv, ((KV2){sdup(&tr->A, name), {0}, 1}));
}

/* ---------------------------------------------------------------- rows */

static int scmp(S a, S b) {
    int c = memcmp(a.p, b.p, a.n < b.n ? a.n : b.n);
    return c ? c : (a.n > b.n) - (a.n < b.n);
}
/* indices of n keys in sorted order: the output is canonical, so two states are equal when their text is */
static void order(const S *k, int n, int *ix) {
    for (int i = 0; i < n; i++) {
        int j = i;
        for (; j > 0 && scmp(k[ix[j - 1]], k[i]) > 0; j--) ix[j] = ix[j - 1];
        ix[j] = i;
    }
}

typedef struct { S p; const char *v[24]; int n; } PRow;
static PRow *prow(PRow *rows, int *n, S p) {
    for (int i = 0; i < *n; i++) if (seq(rows[i].p, p)) return &rows[i];
    if (*n == 160) return &rows[159];
    rows[*n] = (PRow){p, {0}, 0};
    return &rows[(*n)++];
}
static void prow_add(PRow *r, const char *v) { if (r->n < 24) r->v[r->n++] = v; }

static void spell_json(Buf *b, const Spell *s, int full) {
    const char *sep = "{";
    #define F(k, v) do { if ((v) != NONE) { bs(b, sep); bs(b, "\"" k "\":"); bi(b, v); sep = ","; } } while (0)
    if (full) F("learned_f", s->learned_f);
    F("t", s->t);
    if (s->has_ret) { bs(b, sep); bs(b, "\"retention\":"); bstr(b, s->retention); sep = ","; }
    F("wt", s->wt);
    F("well", s->well);
    if (full) {
        F("level", s->level); F("fail", s->fail); F("f", s->f);
        if (s->school.p) { bs(b, sep); bs(b, "\"school\":"); bstr(b, s->school); sep = ","; }
    }
    #undef F
    bs(b, *sep == '{' ? "{}" : "}");
}

/* every spell with everything known of it (the summary) */
void props_spells_json(Tracker *tr, Buf *b) {
    struct Props *P = tr->props;
    bs(b, "{");
    for (int i = 0; i < P->spells.n; i++) {
        if (i) bs(b, ",");
        bstr(b, P->spells.v[i].name); bs(b, ":"); spell_json(b, &P->spells.v[i], 1);
    }
    bs(b, "}");
}

static void kv_json(Tracker *tr, Buf *b, void *vec, int words) {
    VEC(KV2) *v = vec;
    S *k = aalloc(&tr->T, (v->n + 1) * sizeof *k);
    int *ix = aalloc(&tr->T, (v->n + 1) * sizeof *ix);
    for (int i = 0; i < v->n; i++) k[i] = v->v[i].k;
    order(k, v->n, ix);
    bs(b, "{");
    for (int i = 0; i < v->n; i++) {
        if (i) bs(b, ",");
        bstr(b, k[ix[i]]); bs(b, ":");
        if (words) bstr(b, v->v[ix[i]].s); else bi(b, v->v[ix[i]].v);
    }
    bs(b, "}");
}

/* the props as JSON into P->cur (proofs no longer worn are dropped first) */
static void props_build(Tracker *tr) {
    struct Props *P = tr->props;
    detect_later(tr);
    if (P->proof_worn.n) {
        for (int i = P->proof_worn.n - 1; i >= 0; i--) {
            if (sig_holds(tr, P->proof_worn.v[i].sig) && seq(P->proof_worn.v[i].form, P->form)) continue;
            int k = intr_at(P, P->proof_worn.v[i].p);
            if (k >= 0) {
                P->intr.v[k].src &= ~(SRC_PROOF | SRC_ENLIGHT);
                if (!P->intr.v[k].src) DEL(P->intr, k);
            }
            /* the source of a property only an item gives, which the inventory does not explain: whether the item that
             * came off was it the screen does not tell */
            if (P->proof_worn.v[i].all) {
                for (k = 0; k < P->maybe.n && !seq(P->maybe.v[k].p, P->proof_worn.v[i].p); k++) ;
                if (k == P->maybe.n) PUSH(P->maybe, ((Maybe){P->proof_worn.v[i].p, FOREVER, 0}));
                else P->maybe.v[k].until = FOREVER;
            }
            DEL(P->proof_worn, i);
        }
    }
    PRow *rows = aalloc(&tr->T, 160 * sizeof *rows);
    int n = 0;
    for (int i = 0; i < P->intr.n; i++) {
        if (!P->intr.v[i].src || race_form_gone(tr, &P->intr.v[i])) continue;
        PRow *r = prow(rows, &n, P->intr.v[i].p);
        for (int k = 0; k < 5; k++) if (P->intr.v[i].src & (1 << k)) prow_add(r, SRC_NAME[k]);
    }
    for (int i = 0; i < P->timed.n; i++) prow_add(prow(rows, &n, P->timed.v[i].p), P->timed.v[i].msg ? "timed" : "status");
    extrinsics(tr);
    for (int i = 0; i < P->next; i++) {
        PRow *r = prow(rows, &n, sc(P->ext[i].p));
        for (int k = 0; k < P->ext[i].n; k++) prow_add(r, P->ext[i].src[k]);
    }
    const PForm *fm = P->form.p ? form_of(P->form) : NULL;
    for (int i = 0; fm && fm->props && fm->props[i]; i++) {
        PRow *r = prow(rows, &n, sc(fm->props[i]));
        int k;
        for (k = 0; k < r->n; k++) if (!strcmp(r->v[k], "form")) break;
        if (k == r->n) prow_add(r, "form");
    }
    Buf *b = &P->cur;
    b->n = 0;
    S *keys = aalloc(&tr->T, (n + 1) * sizeof *keys);
    int *ix = aalloc(&tr->T, (n + 1) * sizeof *ix);
    for (int i = 0; i < n; i++) keys[i] = rows[i].p;
    order(keys, n, ix);
    bs(b, "{\"p\":{");
    for (int i = 0; i < n; i++) {
        PRow *r = &rows[ix[i]];
        if (i) bs(b, ",");
        bstr(b, r->p); bs(b, ":[");
        for (int k = 0; k < r->n; k++) { if (k) bs(b, ","); bstr(b, sc(r->v[k])); }
        bs(b, "]");
    }
    bs(b, "}");
    if (P->status.n) { bs(b, ",\"status\":"); kv_json(tr, b, &P->status, 0); }
    if (P->form.p && P->form.n) { bs(b, ",\"form\":"); bstr(b, P->form); }
    if (P->lycanthropy) { bs(b, ",\"lycanthropy\":"); if (P->lycn.p) bstr(b, P->lycn); else bs(b, "true"); }
    if (P->spells.n) {
        for (int i = 0; i < P->spells.n; i++) keys[0] = S0;
        S *sk = aalloc(&tr->T, P->spells.n * sizeof *sk);
        int *si = aalloc(&tr->T, P->spells.n * sizeof *si);
        for (int i = 0; i < P->spells.n; i++) sk[i] = P->spells.v[i].name;
        order(sk, P->spells.n, si);
        bs(b, ",\"spells\":{");
        for (int i = 0; i < P->spells.n; i++) {
            if (i) bs(b, ",");
            bstr(b, sk[si[i]]); bs(b, ":"); spell_json(b, &P->spells.v[si[i]], 0);
        }
        bs(b, "}");
    }
    if (P->spells_doubt != NONE) { bs(b, ",\"spells_doubt\":"); bi(b, P->spells_doubt); }
    if (P->skills.n) { bs(b, ",\"skills\":"); kv_json(tr, b, &P->skills, 1); }
    if (P->skill_adv.n) { bs(b, ",\"skill_adv\":"); kv_json(tr, b, &P->skill_adv, 0); }
    if (P->skills_lost) { bs(b, ",\"skills_lost\":"); bi(b, P->skills_lost); }
    int ne = 0;
    for (int i = 0; i < P->timed.n; i++) {
        if (P->timed.v[i].end <= 0) continue;
        bs(b, ne++ ? "," : ",\"ends\":{"); bstr(b, P->timed.v[i].p); bs(b, ":"); bi(b, P->timed.v[i].end);
    }
    if (ne) bs(b, "}");
    /* unsure: held or not, the screen not telling, at most through the turn given */
    for (int i = P->maybe.n - 1; i >= 0; i--) if (P->maybe.v[i].until < tr->turn) DEL(P->maybe, i);
    int nu = 0;
    for (int i = 0; i < P->timed.n; i++) {
        Timed *t = &P->timed.v[i];
        if (!t->msg || !t->sure || tr->turn <= t->sure) continue;
        bs(b, nu++ ? "," : ",\"unsure\":{"); bstr(b, t->p); bs(b, ":"); bi(b, t->until);
    }
    /* after unrecorded play: an intrinsic held from before it that something takes away (sit.c attrcurse, mon.c xkilled's
     * murder, eat.c's quantum mechanic) and not shown since may be gone; "*": any not held may have come */
    static const char *const LOSABLE[] = {"fire_res", "teleport", "poison_res", "telepat", "cold_res", "invis", "see_invis", "fast",
                                          "stealth", "protection", "aggravate_monster"};
    for (int i = 0; P->unrec_t && i < P->intr.n; i++) {
        S p = P->intr.v[i].p;
        int k;
        for (k = 0; k < LEN(LOSABLE); k++) if (seqc(p, LOSABLE[k])) break;
        if (k == LEN(LOSABLE)) continue;
        for (k = 0; k < P->since.n; k++) if (seq(P->since.v[k], p)) break;
        if (k < P->since.n || timed_at(P, p) >= 0 || !P->intr.v[i].src || race_form_gone(tr, &P->intr.v[i])) continue;
        const PForm *fm = P->form.n ? form_of(P->form) : NULL;
        for (k = 0; fm && fm->props && fm->props[k]; k++) if (seqc(p, fm->props[k])) break;
        if (fm && fm->props && fm->props[k]) continue;
        for (k = 0; k < P->next; k++) if (seqc(p, P->ext[k].p)) break;
        if (k < P->next) continue;
        bs(b, nu++ ? "," : ",\"unsure\":{"); bstr(b, p); bs(b, ":null");
    }
    if (P->unrec_t) { bs(b, nu++ ? "," : ",\"unsure\":{"); bs(b, "\"*\":"); bi(b, P->unrec_t); }
    int ut[16], nt = 0;  /* held for certain by another source, a timeout of it unsure */
    for (int i = 0; i < P->maybe.n; i++) {
        int k = timed_at(P, P->maybe.v[i].p), other = 1;
        if (k >= 0 && P->timed.v[k].msg && P->timed.v[k].sure) continue;  /* held for certain, or unsure by its own bound */
        if (intr_at(P, P->maybe.v[i].p) < 0) {
            const PForm *fm = P->form.n ? form_of(P->form) : NULL;
            for (k = 0; fm && fm->props && fm->props[k]; k++) if (seqc(P->maybe.v[i].p, fm->props[k])) break;
            if (!(fm && fm->props && fm->props[k])) {
                for (k = 0; k < P->next; k++) if (seqc(P->maybe.v[i].p, P->ext[k].p)) break;
                other = k < P->next && !seqc(P->maybe.v[i].p, "protection");  /* an item or the form gives it (an item's protection is no defense bonus, defense()) */
            }
        }
        if (other) { if (P->maybe.v[i].tmax >= tr->turn && timed_at(P, P->maybe.v[i].p) < 0 && nt < 16) ut[nt++] = i; continue; }
        bs(b, nu++ ? "," : ",\"unsure\":{"); bstr(b, P->maybe.v[i].p); bs(b, ":");
        if (P->maybe.v[i].until == FOREVER) bs(b, "null"); else bi(b, P->maybe.v[i].until);
    }
    if (nu) bs(b, "}");
    for (int i = 0; i < nt; i++) { bs(b, i ? "," : ",\"unsure_timed\":{"); bstr(b, P->maybe.v[ut[i]].p); bs(b, ":"); bi(b, P->maybe.v[ut[i]].tmax); }
    if (nt) bs(b, "}");
    if (P->unrec_t) {
        bs(b, ",\"since\":[");
        for (int i = 0; i < P->since.n; i++) { if (i) bs(b, ","); bstr(b, P->since.v[i]); }
        bs(b, "]");
    }
    fumble_worn(tr);
    for (int i = 0, nf = 0; i < 2; i++) {
        if (!P->fum[i].l) continue;
        bs(b, nf++ ? "," : ",\"fumble\":{"); bstr(b, (S){&P->fum[i].l, 1}); bs(b, ":");
        bi(b, P->fum[i].trip ? -1 : (P->moved - P->fum[i].moved) / 10 * 10);
        if (i == 1 || !P->fum[1].l) bs(b, "}");
    }
    rj_count(tr);
    if (P->stb != NONE) {
        int64_t lo = P->stb_lo, hi = P->stb_hi;
        if (P->st_hid) st_now(tr, &lo, &hi);
        bs(b, ",\"st_base\":"); bi(b, P->stb);
        if (lo != hi) { bs(b, ",\"st_base_bounds\":["); bi(b, lo); bs(b, ","); bi(b, hi); bs(b, "]"); }
    }
    bs(b, "}");
}

/* the props part of a row as JSON, when it differs from the last one given; 0 when it does not */
int props_rows(Tracker *tr, Buf *out) {
    struct Props *P = tr->props;
    props_build(tr);
    Buf *b = &P->cur;
    if (P->has_last && P->last.n == b->n && !memcmp(P->last.p, b->p, b->n)) return 0;
    P->last.n = 0;
    bput(&P->last, b->p, b->n);
    P->has_last = 1;
    bput(out, b->p, b->n);
    return 1;
}

/* cmd.c attributes_enlightenment: protection shows only as a defense bonus, the worn rings of protection's enchantment plus
 * u.ublessed while HProtection is intrinsic plus u.uspellprot; held for certain with divine protection (priest.c, pray.c
 * pleased: u.ublessed from rn1(3, 2)) or a worn ring whose enchantment is known and not 0 */
static int defense(Tracker *tr) {
    int i = intr_at(tr->props, sc("protection"));
    if (i >= 0 && tr->props->intr.v[i].src & (SRC_OUTSIDE | SRC_ENLIGHT)) return 1;
    EACH(tr, it)
        if ((has_slot(it, W_LEFT_RING) || has_slot(it, W_RIGHT_RING)) && it->d && it->d->spe != NONE && it->d->spe &&
            seqc(dn_singular(&tr->T, it->d->base), "ring of protection")) return 1;
    return 0;
}

/* the props as they stand, for a probe (track.c tk_probe): {rows: what a row would show, timed: prop -> msg | status,
 * defense: a defense bonus enlightenment would show} */
void props_state(Tracker *tr, Buf *out) {
    struct Props *P = tr->props;
    props_build(tr);
    bs(out, "{\"rows\":"); bput(out, P->cur.p, P->cur.n);
    if (defense(tr)) bs(out, ",\"defense\":true");
    bs(out, ",\"timed\":{");
    for (int i = 0; i < P->timed.n; i++) { if (i) bs(out, ","); bstr(out, P->timed.v[i].p); bs(out, P->timed.v[i].msg ? ":\"msg\"" : ":\"status\""); }
    bs(out, "}}");
}

/* a property an end-of-game dump can report */
int props_reported(S p) {
    for (int i = 0; REPORTED[i]; i++) if (seqc(p, REPORTED[i])) return 1;
    return 0;
}
