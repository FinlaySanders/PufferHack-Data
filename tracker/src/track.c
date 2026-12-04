/* The tracker's driver: the events of each session in frame order
 * through the rules, one row a game turn. tk_new, tk_session a session, tk_json, tk_free. */
#include <ctype.h>
#include "track.h"

typedef struct { const char *role, *race; uint8_t l, c; const char *text; int opt, u, qu; } Kit;
#include "track_tab.h"

#define LEN(a) ((int)(sizeof(a) / sizeof *(a)))

typedef struct {
    Tracker tr;
    Buf rows, sessions, lvmsgs, einv, tmp, sig, esig, probes, pscratch, epet, efk, ftmp, ibody;
    int64_t *probe;
    uint8_t *probe_done;
    int nprobe, nprobes, every;
    int nrows, nsessions, nlv, kit_seeded, props_seeded, has_einv, has_ekn, has_sig, si, multi, mi;
    int64_t ekn[CD_N + 7], sig_ver, messages, windows, panels;
    Game *g;
    VEC(Arena) keep;
} Tk;

static const char *const CONDUCT[] = {"wishes", "prayers", "ate", "read", "polyself", "genocides", "artifact_wishes", "engraved_elbereth",
                                      "kills", "literate", "weaphit", "gnostic", "unvegan", "unvegetarian", "polypiles"};

/* the conduct counters, and "open": those that may have grown unseen */
static void conduct_json(Tracker *tr, Buf *b) {
    bs(b, "{");
    for (int i = 0; i < CD_N; i++) { bs(b, i ? ",\"" : "\""); bs(b, CONDUCT[i]); bs(b, "\":"); bi(b, tr->conduct[i]); }
    if (tr->cd_open) {
        bs(b, ",\"open\":[");
        for (int i = 0, n = 0; i < CD_N; i++) if (tr->cd_open >> i & 1) { bs(b, n++ ? ",\"" : "\""); bs(b, CONDUCT[i]); bs(b, "\""); }
        bs(b, "]");
    }
    int lo[2], hi[2], cd[2] = {CD_UNVEGAN, CD_UNVEGETARIAN};
    meal_bounds(tr, lo, hi);
    if (lo[0] || hi[0] || lo[1] || hi[1]) {
        bs(b, ",\"bounds\":{");
        for (int c = 0, n = 0; c < 2; c++) {
            if (!lo[c] && !hi[c]) continue;
            bs(b, n++ ? ",\"" : "\""); bs(b, CONDUCT[cd[c]]); bs(b, "\":["); bi(b, tr->conduct[cd[c]] + lo[c]); bs(b, ","); bi(b, tr->conduct[cd[c]] + hi[c]); bs(b, "]");
        }
        bs(b, "}");
    }
    bs(b, "}");
}

/* ---------------------------------------------------------------- the hero */

static const char *lookup(const char *const (*tab)[2], int n, S k) {
    for (int i = 0; i < n; i++) if (seqc(k, tab[i][0])) return tab[i][1];
    return NULL;
}

static void hero_from_welcome(Tracker *tr, S text) {
    Cap c;
    S rest = {0};
    if (rx_search(&RX_state_WELCOME, text, 0, &c)) rest = rx_group(text, &c, 1);
    else if (rx_search(&RX_state_WELCOME_BACK, text, 0, &c)) rest = strip(rx_group(text, &c, 1));
    S ws[16];
    int n = 0;
    for (int i = 0; i < rest.n && n < 16;) {
        while (i < rest.n && isspace(rest.p[i])) i++;
        int j = i;
        while (j < rest.n && !isspace(rest.p[j])) j++;
        if (j > i) ws[n++] = sub(rest, i, j);
        i = j;
    }
    if (!n) return;
    S last = ws[n - 1];
    const char *role = lookup(ROLE_NAMES, LEN(ROLE_NAMES), last);
    if (!role) return;
    tr->hero.role = sc(role);
    if (seqc(last, "Cavewoman") || seqc(last, "Priestess") || seqc(last, "Valkyrie")) tr->hero.gender = sc("female");
    else if (seqc(last, "Caveman") || seqc(last, "Priest")) tr->hero.gender = sc("male");
    for (int i = 0; i < n - 1; i++) {
        const char *race = lookup(RACE_ADJ, LEN(RACE_ADJ), ws[i]);
        if (race) tr->hero.race = sc(race);
        else if (seqc(ws[i], "lawful") || seqc(ws[i], "neutral") || seqc(ws[i], "chaotic")) tr->hero.align = sdup(&tr->A, ws[i]);
        else if (seqc(ws[i], "male") || seqc(ws[i], "female")) tr->hero.gender = sdup(&tr->A, ws[i]);
    }
}

/* 'Name the Rank' -> role (role.c rank titles; a title cut at the status window edge matches by prefix) */
static const char *role_from_title(S title) {
    int i = sfind(title, sc(" the "), 0);
    if (i < 0) return NULL;
    S rank = strip(sub(title, i + 5, title.n));
    const char *r = lookup(RANKS, LEN(RANKS), rank), *one = NULL;
    if (r || rank.n < 4) return r;
    for (int k = 0; k < LEN(RANKS); k++)
        if (starts(sc(RANKS[k][0]), rank)) {
            if (one && strcmp(one, RANKS[k][1])) return NULL;
            one = RANKS[k][1];
        }
    return one;
}

/* the kit the role and race start with (nethack/kits.json), until a listing shows the real one */
static void seed_kit(Tracker *tr) {
    if (!tr->hero.role.p) return;
    const char *race = NULL;
    for (int pass = 0; pass < 3 && !race; pass++)
        for (int i = 0; i < LEN(KITS) && !race; i++) {
            if (!seqc(tr->hero.role, KITS[i].role)) continue;
            if (pass == 2 || (pass == 0 ? tr->hero.race.p && seqc(tr->hero.race, KITS[i].race) : !strcmp(KITS[i].race, "human"))) race = KITS[i].race;
        }
    if (!race) return;
    int sure = 0;  /* opt 2: a letter some kits of the role and race lack */
    for (int i = 0; i < LEN(KITS); i++) {
        const Kit *e = &KITS[i];
        if (!seqc(tr->hero.role, e->role) || strcmp(e->race, race) || inv_get(tr, e->l)) continue;
        TItem *it;
        if (e->opt) {
            /* a letter most starting kits of this role and race fill: class only, may be absent */
            it = mk_item(tr, e->l, (S){0}, K_TEMPLATE, e->c, 0, 1);
            it->u = it->qu = 1;
        } else if (e->text) {
            it = mk_item(tr, e->l, sc(e->text), K_TEMPLATE, e->c, 0, NONE);
            if (e->u) it->u = 1;
            if (e->qu) it->qu = 1;
        } else it = mk_item(tr, e->l, (S){0}, K_TEMPLATE, e->c, 0, NONE);
        set_item(tr, it, sc("kit"));
        if (let52(e->l) > tr->lastinvnr) tr->lastinvnr = let52(e->l);
        tr->ever[letord(e->l)] = 1;
        if (e->opt != 2 && let52(e->l) == sure) sure++;
    }
    tr->kit_min = sure;
}

/* ---------------------------------------------------------------- events */

/* status line 1 reaches the last column (tty writes CO-1 columns, wintty.c:2714), so S:<v> may be the first digits of
 * a longer score. botl_score (botl.c) is at least 4 x experience points plus 50 per level below the deepest reached,
 * and changes little between status updates: v when it is consistent with both, otherwise NONE (never the stale value) */
static int64_t edge_score(Tracker *tr, int64_t v, const Status *st) {
    int64_t depth = HAS(st, K_DEPTH) && st->v[K_DEPTH] ? st->v[K_DEPTH] : 1, md = tr->maxdepth == NONE ? 1 : tr->maxdepth;
    int64_t lo = 4 * (HAS(st, K_EXP) ? st->v[K_EXP] : 0) + 50 * ((md > depth ? md : depth) - 1), prev = tr->score_ok;
    if (v < lo) return NONE;
    if (prev != NONE) {
        char a[24], b[24];
        if (v < (prev >= 0 ? prev / 2 : -((-prev + 1) / 2)) || snprintf(a, 24, "%lld", (long long)v) < snprintf(b, 24, "%lld", (long long)prev)) return NONE;
    }
    return tr->score_ok = v;
}

/* the turn the status line first shows the hero without condition cond after the one being read, in this session (its
 * conditions follow the line's last field, botl.c bot2, so a line that shows the turn shows them); NONE when none does */
int64_t cond_end(Tracker *tr, int cond) {
    for (int i = tr->st_i + 1; i >= 1 && i < tr->nstatus; i++) {
        const Status *s = tr->status[i].st;
        if (tr->status[i].partial || !HAS(s, K_TURN)) continue;
        int k;
        for (k = 0; k < s->nconds; k++) if (s->conds[k] == cond) break;
        if (k == s->nconds) return s->v[K_TURN];
    }
    return NONE;
}

static void on_status(Tracker *tr, const Status *st, int partial) {
    /* end.c done: no turn passes after a death, whose disclosure questions follow; a later turn with none shows the end
       message was text (a fortune's "You die...") */
    if (tr->ended != NONE && !tr->end_q && tr->end_turn != NONE && HAS(st, K_TURN) && !partial && st->v[K_TURN] > tr->end_turn + 1)
        tr->ended = NONE;
    static const int NUM[] = {K_DX, K_CO, K_IN, K_WI, K_CH, K_HP, K_HPMAX, K_PW, K_PWMAX, K_AC, K_XL, K_EXP, K_HD, K_TURN, K_DEPTH, K_HOME, K_GOLD};
    TStats *k = &tr->stats;
    k->any = 1;
    if (tr->loot.on && !tr->loot.open && tr->turn > tr->loot.turn) loot_settle(tr, 1);
    if (tr->restored != NONE && HAS(st, K_TURN) && !partial) {
        if (st->v[K_TURN] > tr->restored) { EACH(tr, it) it->u = 1; changed(tr); tr->cd_open = (1u << CD_N) - 1; }
        tr->restored = NONE;
    }
    /* play no recording holds (a first recording after turn 1, a session after a gap): every counter may have grown */
    if (!tr->turn_seen && HAS(st, K_TURN) && !partial) { tr->turn_seen = 1; if (st->v[K_TURN] > 1) tr->cd_open = (1u << CD_N) - 1; }
    for (int i = 0; i < LEN(NUM); i++) if (HAS(st, NUM[i])) SET(k, NUM[i], st->v[NUM[i]]);
    if (st->has_st) { k->has_st = 1; k->st = st->st; SET(k, K_ST_RAW, st->v[K_ST_RAW]); }
    if (st->align) {  /* u.ualign.type changed (a helm of opposite alignment, a conversion): attrib.c uchangealign wipes the record */
        if (k->align && strcmp(k->align, st->align)) lk_obs(tr, "align_change");
        k->align = st->align;
    }
    if (st->has_loc) { k->has_loc = 1; k->loc = st->loc; }
    if (st->dungeon) k->dungeon = st->dungeon;
    if (st->has_title) { k->has_title = 1; k->title = st->title; }
    if (HAS(st, K_SCORE)) { SET(k, K_SCORE, st->v[K_SCORE]); tr->score_ok = st->v[K_SCORE]; }
    else if (st->has_score_edge) {
        int64_t v = edge_score(tr, st->score_edge, st);
        if (v == NONE) k->has &= ~(1u << K_SCORE);
        else SET(k, K_SCORE, v);
    }
    if (st->has_loc || HAS(st, K_DEPTH) || HAS(st, K_HOME) || st->dungeon) {
        if (!st->has_loc) k->has_loc = 0;
        if (!HAS(st, K_DEPTH)) k->has &= ~(1u << K_DEPTH);
        if (!HAS(st, K_HOME)) k->has &= ~(1u << K_HOME);
        if (!st->dungeon) k->dungeon = NULL;
    }
    /* HD in place of Xp: polymorphed, the hero's own level and points stay (u.ulevel, u.uexp), gains go unseen */
    if (HAS(st, K_XL) || HAS(st, K_EXP))
        for (int i = K_XL; i <= K_HD; i++) if (!HAS(st, i)) k->has &= ~(1u << i);
    if (HAS(st, K_DEPTH) && st->dungeon && !strcmp(st->dungeon, "main") && (tr->maxdepth == NONE || st->v[K_DEPTH] > tr->maxdepth))
        tr->maxdepth = st->v[K_DEPTH] > 1 ? st->v[K_DEPTH] : 1;
    /* hunger, encumbrance and the conditions follow the line's last field (botl.c bot2): with none of those shown, or the
       line cut by a window, they are covered, not absent */
    int tail = !partial && (HAS(st, K_TURN) || HAS(st, K_EXP) || HAS(st, K_XL) || HAS(st, K_HD) || HAS(st, K_AC));
    if (tail) {
        k->hunger = st->hunger; k->enc = st->enc;
        k->nconds = st->nconds;
        memcpy(k->conds, st->conds, sizeof k->conds);
    }
    /* after death the gold goes to the Magic Memory Vault (end.c): the end state keeps it */
    if (HAS(st, K_GOLD) && tr->ended == NONE) {
        int64_t g = st->v[K_GOLD];
        TItem *it = inv_get(tr, '$');
        if (g > 0 && (!it || it->q != g)) {
            char t[48];
            snprintf(t, sizeof t, "%lld gold piece%s", (long long)g, g == 1 ? "" : "s");
            set_item(tr, mk_item(tr, '$', sdup(&tr->A, sc(t)), K_STATUS, '$', 0, NONE), sc("status"));
        } else if (g == 0 && it) tr_remove(tr, '$', sc("status"), NONE);
    }
    if (!tr->hero.role.p && st->has_title && st->title.n && HAS(st, K_XL)) {
        const char *role = role_from_title(st->title);
        if (role) { tr->hero.role = sc(role); props_seed(tr); }
    }
    if (tr->ended != NONE && tr->f != tr->end_f) return;  /* the end state is frozen after the frame of the first end message (disclosure windows cover the status lines) */
    if (HAS(st, K_XL)) props_level(tr, st->v[K_XL], 0);
    if (tail) props_conditions(tr, st);
    pt_level(tr);
    lk_frame(tr);
    if (tr->ac_watch.on && HAS(st, K_AC) && !partial) tr->ac_watch.fresh = 1;
    if (tr->ac_watch.on) check_ac(tr, 0);
}

static void on_message(Tracker *tr, Msg *m, int i) {
    S t = m->text;
    Cap c;
    tr->cur_msg = m; tr->cur_i = i;
    tr->n_msgs++;
    /* asleep or fainted, the hero dreams what is felt, heard or seen (pline.c You_feel, You_hear, You_see: Unaware) */
    if (startsc(t, "You dream that you ")) {
        uint8_t *p = aalloc(&tr->A, t.n - 14);
        memcpy(p, "You ", 4); memcpy(p + 4, t.p + 19, t.n - 19);
        t = (S){p, t.n - 15};
    }
    /* rumors.c outrumor: the line after "It reads:" is the rumor read out, not an event (one ends "You die...") */
    if (tr->rumor && (tr->rumor == 1 || (m->src == 0 ? m->page == tr->rumor_page : m->f == tr->rumor_f))) {
        if (tr->rumor == 1) { tr->rumor = 2; tr->rumor_page = m->page; tr->rumor_f = m->f; }
        return;
    }
    tr->rumor = seqc(t, "It reads:");
    wish_seen(tr, t);
    if (rx_match(&RX_state_END_UNDO, t, 0, &c)) tr->ended = tr->end_turn = NONE;  /* life saved (end.c:1171), or wizard mode declined to die */
    else if (rx_match(&RX_state_END_Q, t, 0, &c) || rx_match(&RX_state_END_MSG, t, 0, &c)) {
        if (tr->ended == NONE) { tr->ended = tr->end_f = tr->f; tr->end_turn = tr->turn; tr->end_q = 0; }
        if (rx_match(&RX_state_END_Q, t, 0, &c)) tr->end_q = 1;
        return;
    }
    if (tr->ended != NONE) return;
    loot_msg(tr, m);
    map_resolve(tr, t);
    props_watch(tr, t);
    if (tr->ac_watch.on) check_ac(tr, 0);
    if (tr->floor_offer.on && tr->floor_offer.m != m) floor_answer(tr, t);
    if (tr->sel) {
        Sel *s = tr->sel;
        s->n_after++;
        if (s->n_after == 1 && s->answered < 0) {
            s->answered = !rx_match(&RX_state_CANCEL, t, 0, &c);
            if (!s->answered) tr->sel = NULL;
            else {
                if (tr->wear_last.on && seq(tr->wear_last.verb, s->verb)) tr->wear_last.answered = 1;
                after_answer(tr, m);
            }
        } else if (rx_match(&RX_state_NEW_COMMAND, t, 0, &c)) { map_sel_done(tr, s); s->stale = 1; }  /* another command began: no later message belongs to this selection */
        else if (tr->turn > s->turn + 1) map_sel_done(tr, s);
    }
    lk_observe(tr, t);
    pi_observe(tr, t);
    pt_observe(tr, t);
    if (seqc(t, "In what direction?") && (!tr->sel || tr->sel->n_after > 1)) {
        uint8_t q[54];
        int n = 0;
        EACH(tr, it) if (has_slot(it, W_QUIVER)) q[n++] = it->l;
        set_sel(tr, sc("fire"), q, n, tr->f, 0);
        tr->sel->answered = 1; tr->sel->how = sc("quiver");
        return;
    }
    if (!(tr->sel && ident_check(tr, t)) && !discovery_check(tr, t)) map_use_check(tr, t);
    rules_watch(tr, t, m);
    if ((m->prompt || endsc(t, "]") || rx_match(&RX_state_GETOBJ, t, 0, &c)) && prompt(tr, m, t)) return;
    if (rules_apply(tr, t, m) || cops_apply(tr, t)) return;
    props_message(tr, t, m);
}

/* ---------------------------------------------------------------- rows */

static void stats_json(Tracker *tr, Buf *b, int all) {
    static const struct { int k; const char *name; } ORD[] = {
        {K_ST_RAW, "st_raw"}, {K_DX, "dx"}, {K_CO, "co"}, {K_IN, "in"}, {K_WI, "wi"}, {K_CH, "ch"}, {K_HP, "hp"}, {K_HPMAX, "hpmax"},
        {K_PW, "pw"}, {K_PWMAX, "pwmax"}, {K_AC, "ac"}, {K_XL, "xl"}, {K_EXP, "exp"}, {K_HD, "hd"}, {K_SCORE, "score"},
        {K_DEPTH, "depth"}, {K_HOME, "home"}, {K_GOLD, "gold"}, {K_TURN, "turn"}};
    TStats *k = &tr->stats;
    int first = 1;
    #define KEY(name) (bs(b, first ? "\"" : ",\""), bs(b, name), bs(b, "\":"), first = 0)
    bs(b, "{");
    if (k->has_st) { KEY("st"); bstr(b, k->st); }
    for (int i = 0; i < LEN(ORD) - !all; i++) if (HAS(k, ORD[i].k)) { KEY(ORD[i].name); bi(b, k->v[ORD[i].k]); }
    if (k->align) { KEY("align"); bstr(b, sc(k->align)); }
    if (k->has_loc) { KEY("loc"); bstr(b, k->loc); }
    if (k->dungeon) { KEY("dungeon"); bstr(b, sc(k->dungeon)); }
    if (k->hunger) { KEY("hunger"); bstr(b, sc(k->hunger)); }
    if (k->enc) { KEY("enc"); bstr(b, sc(k->enc)); }
    if (k->any) {
        KEY("conds"); bs(b, "[");
        for (int i = 0; i < k->nconds; i++) { if (i) bs(b, ","); bstr(b, sc(COND_NAMES[k->conds[i]])); }
        bs(b, "]");
    }
    if (k->has_title) { KEY("title"); bstr(b, k->title); }
    bs(b, "}");
    #undef KEY
}

static void nstr(Buf *b, S s) { if (s.p) bstr(b, s); else bs(b, "null"); }

/* the containers put inside one (cid): their own contents by position in its list, and theirs in turn */
static int nest_json(Tracker *tr, const Strs *in, int cid, Buf *b, StashEnt **used, int *nused, int depth) {
    int any = 0;
    for (int j = 0; cid && depth < 16 && j < in->n; j++) {
        Name xd;
        dn_parse(&tr->T, in->v[j], &xd);
        if (!xd.contains || xd.empty || !xd.base.p || !xd.base.n || !is_container(tr, xd.base)) continue;
        BaseKey k = dn_base_key(&tr->T, &xd);
        StashEnt *best = NULL;
        int64_t bd = 0;
        for (int s = 0; s < tr->stash.n; s++) {
            Stash *st = &tr->stash.v[s];
            if (!dn_base_key_eq(&st->k, &k)) continue;
            for (int e = 0; e < st->n; e++) {
                StashEnt *x = &st->v[e];
                int u = 0;
                for (int q = 0; q < *nused; q++) u |= used[q] == x;
                if (u || !x->in || !x->in->n || x->into != cid) continue;
                int64_t d = xd.contains == NONE ? 0 : llabs(x->in->n - xd.contains);
                if (!best || d < bd) { best = x; bd = d; }
            }
        }
        if (!best) continue;
        if (*nused < 256) used[(*nused)++] = best;
        bs(b, any ? ",\"" : "{\""); bi(b, j); bs(b, "\":{\"in\":[");
        for (int q = 0; q < best->in->n; q++) { if (q) bs(b, ","); bstr(b, best->in->v[q]); }
        bs(b, "]");
        int64_t n0 = b->n;
        bs(b, ",\"nest\":");
        if (!nest_json(tr, best->in, best->cid, b, used, nused, depth + 1)) b->n = n0;
        bs(b, "}");
        any = 1;
    }
    if (any) bs(b, "}");
    return any;
}

/* the inventory as a row gives it; key: the part of it whose change makes a row carry the inventory again */
/* key: what the rows compare to tell a new inventory, the doubts only as u (any, or not shown since a restore: what the
 * ledgers read); fkey, when given: the doubts field by field (ua: every field) */
static void inv_json(Tracker *tr, Buf *b, Buf *key, Buf *fkey) {
    int first = 1;
    bs(b, "[");
    for (int i = 0; i < 54; i++) {
        TItem *it = tr->inv.slot[i];
        if (!it) continue;
        uint8_t l = it->l, c = it->c;
        int64_t k0 = key->n, b0;
        bs(b, first ? "{\"l\":" : ",{\"l\":"); bstr(b, (S){&l, 1});
        first = 0;
        b0 = b->n;
        bs(b, ",\"t\":"); nstr(b, it->t);
        bs(b, ",\"q\":"); bin(b, it->q);
        bs(b, ",\"w\":[");
        for (int w = 0; w < it->nw; w++) { if (w) bs(b, ","); bstr(b, sc(SLOT_NAME[it->w[w]])); }
        bs(b, "]");
        if (it->u || it->us || it->ul || it->ub || it->ut || it->ue || it->ur || it->qdn || it->qup) bs(b, ",\"u\":1");
        if (it->uc) bs(b, ",\"uc\":1");
        if (it->qu) bs(b, ",\"qu\":1");
        if (it->in) {
            bs(b, ",\"in\":[");
            for (int j = 0; j < it->in->n; j++) { if (j) bs(b, ","); bstr(b, it->in->v[j]); }
            bs(b, "]");
        }
        bput(key, (char *)&l, 1); bput(key, b->p + b0, b->n - b0);
        /* an empty list and no list are the same to the key */
        if (it->in && !it->in->n) key->n -= 8;
        (void)k0;
        int64_t f0 = b->n;
        if (it->u) bs(b, ",\"ua\":1");
        if (it->ul) bs(b, ",\"ul\":1");
        if (it->ub) bs(b, ",\"ub\":1");
        if (it->ut) bs(b, ",\"ut\":1");
        if (it->ue) bs(b, ",\"ue\":1");
        if (it->ur) bs(b, ",\"ur\":1");
        if ((it->qdn || it->qup) && it->q != NONE) {
            bs(b, ",\"uq\":["); bi(b, it->q > it->qdn ? it->q - it->qdn : 0); bs(b, ","); bi(b, it->q + it->qup); bs(b, "]");
        }
        {  /* the unseen events it may have been touched by, those since its flag for them was last clear: [id, kind, turn, a, b] */
            static const int FAM[] = {0, 1, 1, 2, 2};
            int live[3] = {it->ub, it->uc, it->qdn || it->qup}, ng = 0;
            for (int f = 0; f < 3; f++) if (!live[f]) it->gclear[f] = tr->doubts.n;
            for (int g = 0; g < it->nug; g++) {
                const Doubt *d = &tr->doubts.v[it->ug[g]];
                if (!live[FAM[d->k]] || it->ug[g] < it->gclear[FAM[d->k]]) continue;
                bs(b, ng++ ? ",[" : ",\"ug\":[["); bi(b, it->ug[g]); bs(b, ","); bi(b, d->k); bs(b, ","); bi(b, d->t); bs(b, ",");
                bi(b, d->a); bs(b, ","); bi(b, d->b); bs(b, "]");
            }
            if (ng) bs(b, "]");
        }
        if (fkey) { bput(fkey, (char *)&l, 1); bput(fkey, b->p + f0, b->n - f0); }
        bs(b, ",\"c\":"); if (c) bstr(b, (S){&c, 1}); else bs(b, "null");
        bs(b, ",\"k\":"); bstr(b, sc(CONF_NAME[it->k]));
        if (it->in) {
            if (it->in_partial || (it->d && it->d->contains != NONE && it->d->contains != it->in->n)) bs(b, ",\"in_partial\":1");
        }
        if (it->has_seen) {
            bs(b, ",\"in_seen\":["); bin(b, it->in_seen[0]); bs(b, ","); bin(b, it->in_seen[1]); bs(b, ","); bin(b, it->in_seen[2]); bs(b, "]");
        }
        if (it->in && it->in->n && tr->stash.n && it->cid) {
            StashEnt *used[256];
            int nused = 0;
            int64_t n0 = b->n;
            bs(b, ",\"nest\":");
            if (!nest_json(tr, it->in, it->cid, b, used, &nused, 0)) b->n = n0;
        }
        if (it->cut) bs(b, ",\"cut\":1");
        if (it->rk) bs(b, ",\"rk\":1");
        if (it->idd) bs(b, ",\"idd\":1");
        if (it->load) bs(b, ",\"load\":1");
        bs(b, "}");
    }
    bs(b, "]");
}

static void emit(Tk *k, int64_t f, int64_t turn) {
    Tracker *tr = &k->tr;
    Game *g = k->g;
    Buf *b = &k->rows;
    if (k->nrows++) bs(b, ",");
    bs(b, "{\"type\":\"turn\",\"turn\":"); bin(b, turn); bs(b, ",\"f\":"); bi(b, f);
    bs(b, ",\"t\":"); if (f < g->nframes) bi(b, g->t[f]); else bs(b, "null");
    bs(b, ",\"stats\":"); stats_json(tr, b, 0);
    int more = 0; /* the frame waits at --More--: the game stopped partway (allmain.c: the turn's spending may still be to come) */
    while (k->mi < g->nmsgs && g->msgs[k->mi]->f < f) k->mi++;
    for (int i = k->mi; i < g->nmsgs && g->msgs[i]->f == f; i++) more = g->msgs[i]->more;
    if (more) bs(b, ",\"more\":1");
    if (tr->inv_changed) {
        /* a new inventory goes out as inv; one whose doubts alone changed as invq, which the ledgers do not read */
        Buf *key = &k->tmp, *fk = &k->ftmp, *body = &k->ibody;
        key->n = fk->n = body->n = 0;
        inv_json(tr, body, key, fk);
        int same = k->has_einv && k->einv.n == key->n && !memcmp(k->einv.p, key->p, key->n);
        if (!same || k->efk.n != fk->n || memcmp(k->efk.p, fk->p, fk->n)) {
            bs(b, same ? ",\"invq\":" : ",\"inv\":"); bput(b, body->p, body->n);
        }
        if (!same) { k->einv.n = 0; bput(&k->einv, key->p, key->n); k->has_einv = 1; }
        k->efk.n = 0; bput(&k->efk, fk->p, fk->n);
        tr->inv_changed = 0;
    }
    int64_t b0 = b->n;
    bs(b, ",\"props\":");
    if (!props_rows(tr, b)) b->n = b0;
    int64_t kn[CD_N + 7];
    int mlo[2], mhi[2];
    meal_bounds(tr, mlo, mhi);
    for (int i = 0; i < CD_N; i++) kn[i] = tr->conduct[i];
    kn[CD_N] = tr->disco.n; kn[CD_N + 1] = tr->called.n; kn[CD_N + 2] = tr->cd_open;
    kn[CD_N + 3] = mlo[0]; kn[CD_N + 4] = mhi[0]; kn[CD_N + 5] = mlo[1]; kn[CD_N + 6] = mhi[1];
    if (!k->has_ekn || memcmp(kn, k->ekn, sizeof kn)) {
        memcpy(k->ekn, kn, sizeof kn); k->has_ekn = 1;
        bs(b, ",\"conduct\":");
        conduct_json(tr, b);
        if (tr->disco.n || tr->called.n) {
            bs(b, ",\"disco\":{");
            for (int i = 0; i < tr->disco.n; i++) { if (i) bs(b, ","); bstr(b, tr->disco.v[i].k); bs(b, ":"); nstr(b, tr->disco.v[i].name); }
            bs(b, "},\"called\":{");
            for (int i = 0; i < tr->called.n; i++) { if (i) bs(b, ","); bstr(b, tr->called.v[i].k); bs(b, ":"); nstr(b, tr->called.v[i].v); }
            bs(b, "}");
        }
    }
    {
        Buf *pb = &k->tmp;  /* the pets with the hero: a sighting's window runs out with the turns, so every row is checked */
        pb->n = 0;
        pt_json(tr, pb);
        if (k->epet.n != pb->n || memcmp(k->epet.p, pb->p, pb->n)) {
            bs(b, ",\"pet\":"); bput(b, pb->p, pb->n);
            k->epet.n = 0; bput(&k->epet, pb->p, pb->n);
        }
    }
    if (tr->log.n) {
        bs(b, ",\"log\":[");
        for (int i = 0; i < tr->log.n; i++) { if (i) bs(b, ","); bput(b, (const char *)tr->log.v[i].p, tr->log.v[i].n); }
        bs(b, "]");
        tr->log.n = 0;
    }
    if (tr->emit_ll) { bs(b, ",\"ll\":"); bin(b, tr->last_full); }
    if (k->multi) { bs(b, ",\"s\":"); bi(b, k->si); }
    bs(b, "}");
}

/* a recording without a turn counter: a row when the inventory or the status changed */
static void emit_untimed(Tk *k, int64_t f) {
    Tracker *tr = &k->tr;
    k->sig.n = 0;
    stats_json(tr, &k->sig, 1);
    if (k->has_sig && k->sig_ver == tr->inv_ver && k->sig.n == k->esig.n && !memcmp(k->sig.p, k->esig.p, k->sig.n)) return;
    k->has_sig = 1; k->sig_ver = tr->inv_ver;
    k->esig.n = 0; bput(&k->esig, k->sig.p, k->sig.n);
    emit(k, f, NONE);
}

/* ---------------------------------------------------------------- a session */

/* fixlib.states: the tracker after the events of frame f0, which it is for every frame up to f1 */
static void probe_range(Tk *k, int64_t f0, int64_t f1) {
    Tracker *tr = &k->tr;
    for (int i = 0; i < k->nprobe; i++) {
        if (k->probe_done[i] || k->probe[i] < f0 || k->probe[i] > f1) continue;
        k->probe_done[i] = 1;
        Buf *b = &k->probes;
        if (k->nprobes++) bs(b, ",");
        bs(b, "{\"f\":"); bi(b, k->probe[i]); bs(b, ",\"s\":"); bi(b, k->si);
        k->pscratch.n = 0;
        bs(b, ",\"inv\":"); inv_json(tr, b, &k->pscratch, NULL);
        bs(b, ",\"props\":"); props_state(tr, b);
        bs(b, ",\"conduct\":");
        conduct_json(tr, b);
        bs(b, ",\"disco\":{");
        for (int d = 0; d < tr->disco.n; d++) { if (d) bs(b, ","); bstr(b, tr->disco.v[d].k); bs(b, ":"); nstr(b, tr->disco.v[d].name); }
        bs(b, "},\"pending\":"); bi(b, tr->pending.n);
        bs(b, ",\"end_f\":"); bin(b, tr->end_f);
        bs(b, "}");
    }
}

void tk_probe(void *h, const int64_t *frames, int n) {
    Tk *k = h;
    k->probe = realloc(k->probe, (n + 1) * sizeof *k->probe);
    k->probe_done = realloc(k->probe_done, n + 1);
    memcpy(k->probe, frames, n * sizeof *frames);
    memset(k->probe_done, 0, n + 1);
    k->nprobe = n;
}

void tk_every(void *h) { ((Tk *)h)->every = 1; }

typedef struct { int64_t f; int order, i; } Ev;
static int ev_cmp(const void *a, const void *b) {
    const Ev *x = a, *y = b;
    return x->f != y->f ? (x->f > y->f) - (x->f < y->f) : x->order != y->order ? x->order - y->order : x->i - y->i;
}

static void session(void *ud, Game *g) {
    Tk *k = ud;
    Tracker *tr = &k->tr;
    k->g = g;
    if (!k->nsessions) tr->curses = g->curses == 1;
    else {
        /* a restored session (save.c, restore.c keep the objects as they were): turns before it no recording holds leave
           every carried item in doubt until a listing or panel shows it */
        tr->restored = HAS(&tr->stats, K_TURN) ? tr->stats.v[K_TURN] : 0;
        EACH(tr, it) it->us = 1;
    }
    Buf *b = &k->sessions;
    if (k->nsessions++) bs(b, ",");
    bs(b, "{\"interface\":"); bs(b, g->curses == 1 ? "\"curses\"" : "\"tty\""); bs(b, ",\"rows\":"); bi(b, g->rows); bs(b, ",\"cols\":"); bi(b, g->cols);
    bs(b, ",\"frames\":"); bi(b, g->nframes); bs(b, ",\"messages\":"); bi(b, g->nmsgs); bs(b, ",\"windows\":"); bi(b, g->nwins);
    bs(b, ",\"panels\":"); bi(b, g->npanels); bs(b, "}");
    k->messages += g->nmsgs; k->windows += g->nwins; k->panels += g->npanels;
    for (int i = 0; i < g->nmsgs; i++) {
        if (k->nlv++) bs(&k->lvmsgs, ",");
        bs(&k->lvmsgs, "["); bi(&k->lvmsgs, k->si); bs(&k->lvmsgs, ","); bi(&k->lvmsgs, g->msgs[i]->f); bs(&k->lvmsgs, ",");
        bstr(&k->lvmsgs, g->msgs[i]->text); bs(&k->lvmsgs, "]");
    }
    tr->msgs = g->msgs; tr->nmsgs = g->nmsgs; k->mi = 0;
    tr->scenes = g->scenes; tr->nscenes = g->nframes;
    tr->status = g->status; tr->nstatus = g->nstatus; tr->st_i = -1;
    lk_session(tr, k->si);

    int n = 0, nev = g->nmsgs + g->nwins + g->npanels + g->nstatus + g->nevents;
    Ev *ev = malloc((nev + 1) * sizeof *ev);
    for (int i = 0; i < g->nmsgs; i++) ev[n++] = (Ev){g->msgs[i]->f, 0, i};
    for (int i = 0; i < g->nwins; i++) ev[n++] = (Ev){g->wins[i]->f, 1, i};
    for (int i = 0; i < g->npanels; i++) ev[n++] = (Ev){g->panels[i].f, 2, i};
    for (int i = 0; i < g->nstatus; i++) if (!g->status[i].partial) ev[n++] = (Ev){g->status[i].f, 3, i};
    for (int i = 0; i < g->nevents; i++) ev[n++] = (Ev){g->events[i]->f, -1, i};
    qsort(ev, n, sizeof *ev, ev_cmp);

    int64_t nfr = g->nframes, cur_turn = NONE, last_f = -1, fc = 1, maxturn = -1;
    int has_cur = 0, ei = 0;
    for (int64_t i = 0; i < nfr; i++) if (g->turn[i] > maxturn) maxturn = g->turn[i];
    int no_clock = !nfr || maxturn < 0;
    k->has_sig = 0;
    #define NEXT_CHANGE() while (!k->every && fc < nfr && g->turn[fc] == g->turn[fc - 1]) fc++
    NEXT_CHANGE();
    while (ei < n || fc < nfr) {
        if (fc < nfr && (ei == n || fc <= ev[ei].f)) {
            /* the turn counter moves at frame fc: the state after the frames before it is the end of the turn (tk_every: a
               step after each frame) */
            if (has_cur && cur_turn >= 0) emit(k, fc - 1, cur_turn);
            cur_turn = g->turn[fc]; has_cur = 1;
            fc++;
            NEXT_CHANGE();
            continue;
        }
        Ev e = ev[ei++];
        int64_t f = e.f;
        if (no_clock && f != last_f && last_f >= 0 && tr->stats.any) emit_untimed(k, last_f);
        if (k->nprobe && f != last_f && last_f >= 0) probe_range(k, last_f, f - 1);
        last_f = f;
        tr->f = f;
        if (f < nfr) { tr->turn = g->turn[f]; tr->pturn = g->turn[f ? f - 1 : 0]; }
        if (!has_cur && nfr) { cur_turn = g->turn[f < nfr ? f : nfr - 1]; has_cur = 1; }
        areset(&tr->T);
        switch (e.order) {
        case -1: {
            Event *x = g->events[e.i];
            if (x->type != 2 && x->type != 3) break;
            for (int i = 0; i < g->nmsgs; i++)
                if (g->msgs[i]->f == x->f && has(g->msgs[i]->text, "NetHack!")) { hero_from_welcome(tr, g->msgs[i]->text); break; }
            if (x->type == 3 && !k->kit_seeded && g->curses != 1) { tr->kit_min = 0; seed_kit(tr); k->kit_seeded = 1; }
            /* a restored game keeps its properties: the level tables are not granted again (attrib.c adjabil) */
            if (x->type == 3 || !k->props_seeded) props_seed(tr);
            k->props_seeded = 1;
            break;
        }
        case 0: on_message(tr, g->msgs[e.i], e.i); break;
        case 1: on_window(tr, g->wins[e.i]); break;
        case 2: on_panel(tr, &g->panels[e.i]); break;
        case 3: tr->st_i = e.i; on_status(tr, g->status[e.i].st, g->status[e.i].partial); break;
        }
    }
    if (k->nprobe && last_f >= 0) probe_range(k, last_f, nfr - 1 > last_f ? nfr - 1 : last_f);
    map_resolve(tr, (S){0});
    if (tr->sel) map_sel_done(tr, tr->sel);
    tr->scenes = NULL; tr->nscenes = 0; tr->status = NULL; tr->nstatus = 0;
    if (has_cur && cur_turn >= 0 && nfr) emit(k, nfr - 1, cur_turn);
    else if (no_clock && last_f >= 0 && tr->stats.any) emit_untimed(k, last_f);
    free(ev);
    PUSH(k->keep, g->A);
    g->A = (Arena){0};
}

/* ---------------------------------------------------------------- the interface */

void *tk_new(const char *version, int wizard, int ll, const char *role, const char *race, const char *gender, const char *align) {
    Tk *k = calloc(1, sizeof *k);
    Tracker *tr = &k->tr;
    #define OPT(s) ((s) && *(s) ? sdup(&tr->A, sc(s)) : (S){0})
    tr->version = version && *version ? sdup(&tr->A, sc(version)) : sc("3.6.6");
    tr->wizard = wizard; tr->emit_ll = ll;
    tr->hero = (Hero){OPT(role), OPT(race), OPT(gender), OPT(align)};
    #undef OPT
    tr->ended = tr->end_f = tr->end_turn = tr->type_inventory = tr->resume = tr->whole_bite = tr->identify = tr->adjust_bumped = tr->poly_f = tr->poly_turn = tr->ac_at_prompt =
        tr->last_full = tr->score_ok = tr->maxdepth = tr->restored = NONE;
    tr->turn = tr->f = tr->lastinvnr = -1;
    tr->kit_min = tr->kit_n = -1;
    tr->nalts = tr->ndrop_sel = tr->cur_i = -1;
    tr->pets_ranged = NONE;
    tr->inv_changed = 1; tr->inv_ver = 1;
    props_new(tr);
    lk_new(tr);
    pt_start(tr);
    return k;
}

/* one session (ttyrec) of the game; si: its index among the game's sessions, multi: the game has several */
void tk_session(void *h, const uint8_t *buf, int64_t n, Levels *lv, int si, int multi) {
    Tk *k = h;
    k->si = si; k->multi = multi;
    ct_game(buf, n, 0, lv, session, k);
}

static int s_cmp(const void *a, const void *b) {
    const S *x = a, *y = b;
    int c = memcmp(x->p, y->p, x->n < y->n ? x->n : y->n);
    return c ? c : x->n - y->n;
}

/* rows, sessions and what the summary takes from the tracker, as one JSON object the caller frees; the rows,
 * sessions and probes are handed over (freed as they are copied), so call it once, last */
char *tk_json(void *h, int64_t *len) {
    Tk *k = h;
    Tracker *tr = &k->tr;
    Buf out = {0}, *b = &out;
    #define HAND(x) (bput(b, (x).p, (x).n), free((x).p), (x) = (Buf){0})
    bs(b, "{\"version\":"); bstr(b, tr->version);
    bs(b, ",\"hero\":{");
    S *hv[] = {&tr->hero.role, &tr->hero.race, &tr->hero.gender, &tr->hero.align};
    static const char *const HK[] = {"role", "race", "gender", "align"};
    for (int i = 0, any = 0; i < 4; i++) if (hv[i]->p) { bs(b, any++ ? ",\"" : "\""); bs(b, HK[i]); bs(b, "\":"); bstr(b, *hv[i]); }
    bs(b, "},\"rows\":["); HAND(k->rows);
    bs(b, "],\"sessions\":["); HAND(k->sessions);
    bs(b, "],\"lvmsgs\":["); HAND(k->lvmsgs);
    bs(b, "],\"conduct\":");
    conduct_json(tr, b);
    bs(b, ",\"disco\":{");
    for (int i = 0; i < tr->disco.n; i++) { if (i) bs(b, ","); bstr(b, tr->disco.v[i].k); bs(b, ":"); nstr(b, tr->disco.v[i].name); }
    bs(b, "},\"called\":{");
    for (int i = 0; i < tr->called.n; i++) { if (i) bs(b, ","); bstr(b, tr->called.v[i].k); bs(b, ":"); nstr(b, tr->called.v[i].v); }
    bs(b, "},\"spells\":"); props_spells_json(tr, b);
    bs(b, ",\"final_identified\":");
    if (!tr->has_final_identified) bs(b, "null");
    else {
        bs(b, "[");
        for (int i = 0; i < tr->final_identified.n; i++) {
            uint8_t l = tr->final_identified.v[i].letter;
            bs(b, i ? ",{\"letter\":" : "{\"letter\":"); bstr(b, (S){&l, 1}); bs(b, ",\"text\":"); bstr(b, tr->final_identified.v[i].text); bs(b, "}");
        }
        bs(b, "]");
    }
    bs(b, ",\"final_contents\":");
    if (!tr->has_final_contents) bs(b, "null");
    else {
        bs(b, "[");
        for (int i = 0; i < tr->final_contents.n; i++) {
            FinalCont *c = &tr->final_contents.v[i];
            bs(b, i ? ",{\"title\":" : "{\"title\":"); bstr(b, c->title); bs(b, ",\"in\":[");
            for (int j = 0; j < c->in.n; j++) { if (j) bs(b, ","); bstr(b, c->in.v[j]); }
            bs(b, "]}");
        }
        bs(b, "]");
    }
    bs(b, ",\"final_attributes\":");
    if (!tr->has_final_attributes) bs(b, "null");
    else {
        bs(b, "[");
        for (int i = 0; i < tr->final_attributes.n; i++) { if (i) bs(b, ","); bstr(b, tr->final_attributes.v[i]); }
        bs(b, "]");
    }
    bs(b, ",\"luck_obs\":"); lk_json(tr, b);
    bs(b, ",\"end_f\":"); bin(b, tr->end_f);
    int64_t n0 = k->esig.n;  /* the inventory as it stands, and the order its letters were taken in */
    bs(b, ",\"end_inv\":"); inv_json(tr, b, &k->esig, NULL);
    k->esig.n = n0;
    bs(b, ",\"inv_order\":"); bstr(b, (S){tr->inv.order, tr->inv.n});
    bs(b, ",\"end_props\":"); props_state(tr, b);
    bs(b, ",\"end_pending\":"); bi(b, tr->pending.n);
    bs(b, ",\"probes\":["); HAND(k->probes); bs(b, "]");
    #undef HAND
    if (tr->disco_doubt.n) qsort(tr->disco_doubt.v, tr->disco_doubt.n, sizeof(S), s_cmp);
    bs(b, ",\"disco_doubt\":[");
    for (int i = 0; i < tr->disco_doubt.n; i++) { if (i) bs(b, ","); bstr(b, tr->disco_doubt.v[i]); }
    bs(b, "],\"messages\":"); bi(b, k->messages); bs(b, ",\"windows\":"); bi(b, k->windows); bs(b, ",\"panels\":"); bi(b, k->panels);
    bs(b, "}");
    *len = b->n;
    return b->p;
}

void tk_free(void *h) {
    Tk *k = h;
    Tracker *tr = &k->tr;
    props_free(tr); lk_free(tr);
    free(tr->pets.v);
    free(k->probe); free(k->probe_done); free(k->probes.p); free(k->pscratch.p);
    for (int i = 0; i < k->keep.n; i++) afree(&k->keep.v[i]);
    free(k->keep.v);
    free(tr->stash.v); free(tr->doubts.v); free(tr->pending.v); free(tr->log.v); free(tr->disco.v); free(tr->called.v); free(tr->disco_doubt.v);
    free(tr->final_identified.v); free(tr->final_contents.v); free(tr->final_attributes.v); free(tr->take_view.rows.v); free(tr->loot.rows.v); free(tr->cont_view.rows.v); free(tr->astray.v);
    afree(&tr->A); afree(&tr->T);
    free(k->efk.p); free(k->ftmp.p); free(k->ibody.p);
    free(k->rows.p); free(k->sessions.p); free(k->lvmsgs.p); free(k->einv.p); free(k->tmp.p); free(k->epet.p); free(k->sig.p); free(k->esig.p);
    free(k);
}
