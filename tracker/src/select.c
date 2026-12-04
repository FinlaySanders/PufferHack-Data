/* Selections: a getobj prompt's answer is not on screen, so what was
 * used is worked out from the prompt's letter list and what follows. */
#include "track.h"

static const struct { const char *verb, *cls; } VERB_CLASSES[] = {  /* classes the prompt lists completely; NULL: every item */
    {"drink", "!"}, {"zap", "/"}, {"read", "?+"}, {"eat", "%"}, {"wield", ")"}, {"drop", NULL}, {"adjust", NULL}, {"name", NULL},
    {"throw", ")"}, {"dip into", "!"}};
static const struct { const char *verb; char cls; } VERB_SINGLE_CLASS[] = {
    {"drink", '!'}, {"zap", '/'}, {"wear", '['}, {"take off", '['}, {"quaff", '!'}, {"dip into", '!'}};
static const char NO_CLASS[] = "";

static int single_class(S verb) {
    for (int i = 0; i < 6; i++) if (seqc(verb, VERB_SINGLE_CLASS[i].verb)) return VERB_SINGLE_CLASS[i].cls;
    return 0;
}

void log_ev(Tracker *tr, const char *ev, const char *key, S val) {
    Buf b = {0};
    bs(&b, "{\"f\":"); bi(&b, tr->f); bs(&b, ",\"turn\":"); bi(&b, tr->turn); bs(&b, ",\"ev\":\""); bs(&b, ev); bs(&b, "\"");
    if (key) { bs(&b, ",\""); bs(&b, key); bs(&b, "\":"); bstr(&b, val); }
    bs(&b, "}");
    PUSH(tr->log, sdup(&tr->A, (S){(const uint8_t *)b.p, (int)b.n}));
    free(b.p);
}

/* tool wielded as a weapon (objects.c oc_skill != P_NONE); -1 when the display does not tell */
static int is_weptool(Tracker *tr, TItem *it) {
    if (!it->d) return -1;
    const Obj *ts[64];
    int n = dn_types_for(&tr->T, it->d->base, ts, 64), r = -1;
    for (int i = 0; i < n && i < 64; i++) {
        int w = ts[i]->cls == '(' && ts[i]->skill;
        if (r >= 0 && r != w) return -1;
        r = w;
    }
    return r;
}

int verb_member(Tracker *tr, S verb, TItem *it, const char *cls_full) {
    if (!it->c) return -1;
    if (strchr(cls_full, it->c)) return 1;
    if (seqc(verb, "wield") && it->c == '(') return is_weptool(tr, it);
    return 0;
}

/* base AC of an armor item if every object type consistent with its display shares one a_ac */
int armor_ac(Tracker *tr, TItem *it) {
    if (!it->d || it->c != '[') return NONE;
    const Obj *ts[64];
    int n = dn_types_for(&tr->T, it->d->base, ts, 64), ac = NONE;
    for (int i = 0; i < n && i < 64; i++) {
        if (ts[i]->ac == NONE) continue;
        if (ac != NONE && ac != ts[i]->ac) return NONE;
        ac = ts[i]->ac;
    }
    return ac;
}

void set_sel(Tracker *tr, S verb, const uint8_t *cands, int n, int64_t f, int ans) {
    if (tr->sel) map_sel_done(tr, tr->sel);
    Sel *s = tr->sel = aalloc(&tr->A, sizeof *s);
    memset(s, 0, sizeof *s);
    s->answered = -1;
    s->verb = sdup(&tr->A, verb); s->ncands = n; s->f = f; s->letter = ans; s->turn = tr->turn;
    if (n) memcpy(s->cands, cands, n);
    if (!ans && n == 1) { s->letter = cands[0]; s->how = sc("single"); }
    else if (ans) s->how = sc("echo");
}

static void pending_del(Tracker *tr, Pending *p) {
    int n = 0;
    for (int i = 0; i < tr->pending.n; i++) if (tr->pending.v[i] != p) tr->pending.v[n++] = tr->pending.v[i];
    tr->pending.n = n;
}
Pending *pending_of(Tracker *tr, Sel *s) {
    for (int i = 0; i < tr->pending.n; i++) if (tr->pending.v[i]->sel == s) return tr->pending.v[i];
    return NULL;
}

Toss *toss_of(Tracker *tr, Sel *s) {
    for (int i = tr->ntoss - 1; i >= 0; i--) if (tr->toss[i].sel == s) return &tr->toss[i];
    return NULL;
}

/* note the throw of a selection and the stacks it may have left (none given: the one charged) */
Toss *toss_set(Tracker *tr, Sel *s, const uint8_t *cands, int n) {
    Toss *t = toss_of(tr, s);
    Pending *p = pending_of(tr, s);
    if (!t) {
        if (tr->ntoss == 12) memmove(tr->toss, tr->toss + 1, --tr->ntoss * sizeof *t);
        t = &tr->toss[tr->ntoss++];
        *t = (Toss){.sel = s, .f = tr->f, .turn = tr->turn};
    }
    t->letter = s->letter; t->snap = s->removed; t->n = t->out = p ? p->n : s->has_removed ? s->removed_n : 1;
    t->ncands = 0;
    if (!n && s->letter) t->cands[t->ncands++] = s->letter;
    for (int i = 0; i < n; i++) if (letord(cands[i]) > 0) t->cands[t->ncands++] = cands[i];
    return t;
}

/* the throw left stack l (0: not known) and not the one charged */
void toss_charge(Tracker *tr, Toss *t, int l, S how) {
    Pending *p = pending_of(tr, t->sel);
    if (t->letter == l) return;
    if (t->letter && t->snap) restore(tr, t->snap, t->n, sc("throw-undo"));
    t->sel->letter = l; t->sel->how = how;
    if (p && l) apply_pending(tr, p, l);
    else { t->sel->removed = l ? tr_remove(tr, l, sc("throw"), t->n) : NULL; t->sel->removed_n = t->n; t->sel->has_removed = l != 0; }
    t->letter = l; t->snap = t->sel->removed;
    if (l) tr->last_throw = l;
}

/* a guess among several stacks: mode 1 the one thrown last, else the one picked up last; mode 2 (after it) the largest */
static int toss_guess(Tracker *tr, const uint8_t *c, int n, int mode) {
    int best = 0;
    if (mode & 1) {
        if (tr->last_throw && memchr(c, tr->last_throw, n) && inv_get(tr, tr->last_throw)) return tr->last_throw;
        for (int i = 0; i < n; i++) if (tr->back_f[letord(c[i])] > (best ? tr->back_f[letord(best)] : 0)) best = c[i];
    }
    if (!best && (mode & 2))
        for (int i = 0; i < n; i++) {
            TItem *a = inv_get(tr, c[i]), *b = best ? inv_get(tr, best) : NULL;
            if (a && (!b || (a->q == NONE ? 0 : a->q) > (b->q == NONE ? 0 : b->q))) best = c[i];
        }
    return best;
}

/* the throws since the last throw prompt that the screen did not tie to one stack (dothrow.c throwit: the object leaves
 * the inventory): a stack no longer listed is the one thrown, a listed one no larger than the throw is not */
static void toss_prompt(Tracker *tr, const uint8_t *lets, int n) {
    for (int i = 0; i < tr->ntoss; i++) {
        Toss *t = &tr->toss[i];
        int gone = 0, ng = 0, k = 0, seen = t->seen;
        t->seen = 1;
        if (seen || t->ncands < 2) continue;
        if (t->letter && !memchr(lets, t->letter, n)) { t->cands[0] = t->letter; t->ncands = 1; continue; }
        for (int j = 0; j < t->ncands; j++)
            if (!memchr(lets, t->cands[j], n) && inv_get(tr, t->cands[j])) { gone = t->cands[j]; ng++; }
        if (ng) {
            toss_charge(tr, t, ng == 1 ? gone : 0, sc("prompt-absent"));
            t->cands[0] = gone; t->ncands = 1;
            continue;
        }
        for (int j = 0; j < t->ncands; j++) {
            int c = t->cands[j];
            TItem *it = inv_get(tr, c);
            if (!memchr(lets, c, n)) continue;
            if (tr->back_f[letord(c)] <= t->f && (c == t->letter ? !it : it && it->q != NONE && it->q <= t->n)) continue;
            t->cands[k++] = c;
        }
        t->ncands = k;
        if (t->letter && !memchr(t->cands, t->letter, k)) toss_charge(tr, t, 0, S0);
        if (!t->letter && k) {
            int l = k == 1 ? t->cands[0] : toss_guess(tr, t->cands, k, t->named ? 3 : 1);
            toss_charge(tr, t, l, sc(k == 1 ? "listed" : "repeat"));
            if (k > 1) {  /* a guess: the stack charged may have kept them, the others may have lost them */
                int ev = doubt_new(tr, DB_USE_GUESS, t->n, l);
                for (int j = 0; j < k; j++) if (t->cands[j] != l && inv_get(tr, t->cands[j])) { may_lose(inv_get(tr, t->cands[j]), t->n); doubt_tag(inv_get(tr, t->cands[j]), ev); }
                if (inv_get(tr, l) && t->n > 0) { inv_get(tr, l)->qup += (int32_t)t->n; doubt_tag(inv_get(tr, l), ev); }
            }
        }
    }
}

/* a use settled: its candidates' counts are no longer in doubt for it */
static void pending_settled(Tracker *tr, Pending *p) {
    for (int i = 0; i < p->sel->ncands; i++) {
        TItem *it = inv_get(tr, p->sel->cands[i]);
        if (it) it->qdn = p->n == NONE || p->n >= it->qdn ? 0 : it->qdn - (int32_t)p->n;
    }
}

/* a use charged to a guess among alike stacks: the one charged may have kept them, the others may have lost them */
static void tie_doubt(Tracker *tr, Sel *s, int l, int64_t n) {
    int ev = s->ntie > 1 ? doubt_new(tr, DB_USE_GUESS, n == NONE ? 1 : n, l) : -1;
    for (int i = 0; s->ntie > 1 && i < s->ntie; i++) {
        TItem *it = inv_get(tr, s->tie[i]);
        if (!it) continue;
        if (s->tie[i] != l) may_lose(it, n);
        else if (n != NONE && n > 0) it->qup += (int32_t)n;
        doubt_tag(it, ev);
    }
}

void apply_pending(Tracker *tr, Pending *p, int l) {
    pending_del(tr, p);
    p->sel->removed = tr_remove(tr, l, p->why, p->n); p->sel->removed_n = p->n; p->sel->has_removed = 1;
    pending_settled(tr, p);
    tie_doubt(tr, p->sel, l, p->n);
}

void resolve_sel_letter(Tracker *tr, int l, S how) {
    Sel *s = tr->sel;
    if (!s || s->letter) return;
    s->letter = l; s->how = how;
    if (seqc(s->verb, "eat")) { TItem *it = inv_get(tr, l); if (it) lk_mealitem(tr, it->t, l, s->f); meal_counted(tr, s); } /* the hunger ledger, the food conducts */
    if (s->learned.p) { TItem *it = inv_get(tr, l); if (it && it->d) learn_type(tr, it->d->base, s->learned, sc("ident-late")); }
    if (seqc(s->verb, "throw")) tr->last_throw = l;
    if (s->zap_pending) spend_charge(tr, s, s->zap_pending == 2);
    Pending *ps[64];
    int n = tr->pending.n < 64 ? tr->pending.n : 64;
    if (n) memcpy(ps, tr->pending.v, n * sizeof *ps);
    for (int i = 0; i < n; i++) if (ps[i]->sel == tr->sel) apply_pending(tr, ps[i], l);
}

/* '^(?:the |your )?\d+ ' */
static int counted(S t) {
    if (startsc(t, "the ")) t = sub(t, 4, t.n);
    else if (startsc(t, "your ")) t = sub(t, 5, t.n);
    int e = digits(t, 0);
    return e > 0 && e < t.n && t.p[e] == ' ';
}

int resolve_sel(Tracker *tr, S text, S how, int xname) {
    Sel *s = tr->sel;
    if (!s || s->letter) return s ? s->letter : 0;
    uint8_t hits[56];
    Name d;
    int n = find(tr, text, s->cands, s->ncands, 1, xname, hits, &d), tie = 0;
    if (!n) return 0;
    if (n > 1) {
        TItem *its[56];
        int ni = n;
        for (int i = 0; i < n; i++) its[i] = inv_get(tr, hits[i]);
        if (counted(strip(text))) {
            int k = 0, l = 0;
            for (int i = 0; i < ni; i++) if (its[i]->q == d.quan) { k++; l = its[i]->l; }
            if (k == 1) { hits[0] = l; n = 1; }
        }
        if (n > 1 && tr->resume != NONE && tr->f - tr->resume <= 2)
            for (int i = 0; i < ni; i++) if (its[i]->d && its[i]->d->partly_eaten) { hits[0] = its[i]->l; n = 1; break; }
        if (n > 1 && tr->whole_bite == tr->f) {
            int k = 0;
            for (int i = 0; i < ni; i++) if (!(its[i]->d && its[i]->d->partly_eaten)) its[k++] = its[i];
            if (k) ni = k;
            if (k == 1) { hits[0] = its[0]->l; n = 1; }
        }
        if (n > 1 && seqc(s->verb, "throw")) { /* alike but for one in hand: the spare is the one thrown */
            int k = 0;
            for (int i = 0; i < ni; i++) if (!has_slot(its[i], W_WEAPON)) its[k++] = its[i];
            if (k) ni = k;
            if (k == 1) { hits[0] = its[0]->l; n = 1; how = scat(&tr->A, how, sc("-spare")); }
        }
        if (n > 1) {
            for (int i = 0; i < ni; i++) hits[i] = its[i]->l;
            int l = toss_guess(tr, hits, ni, seqc(s->verb, "throw") ? 3 : 2);
            for (int i = 0; i < ni; i++) if (hits[i] == l) { hits[i] = hits[0]; hits[0] = l; }
            how = scat(&tr->A, how, sc("-tie"));
            tie = ni;
            memcpy(s->tie, hits, ni); s->ntie = ni;
        }
    }
    resolve_sel_letter(tr, hits[0], how);
    if (seqc(s->verb, "throw") && s->has_removed) toss_set(tr, s, hits, tie)->named = 1;
    return hits[0];
}

void use_selected(Tracker *tr, S why, int64_t n, const char *verb) {
    Sel *s = tr->sel;
    if (!s || (verb && !seqc(s->verb, verb))) { log_ev(tr, "use_unknown", "why", why); return; }
    int thrown = seqc(s->verb, "throw"), sure = s->letter && !seqc(s->how, "missile-type");
    if (s->letter) { s->removed = tr_remove(tr, s->letter, why, n); s->removed_n = n; s->has_removed = 1; tie_doubt(tr, s, s->letter, n); }
    else {
        Pending *p = aalloc(&tr->A, sizeof *p);
        *p = (Pending){s, n, tr->f, why};
        PUSH(tr->pending, p);
        int ev = doubt_new(tr, DB_USE, n == NONE ? 1 : n, 0);
        for (int i = 0; i < s->ncands; i++) { TItem *it = inv_get(tr, s->cands[i]); if (it) { may_lose(it, n); doubt_tag(it, ev); } }
        changed(tr);
    }
    if (thrown) toss_set(tr, s, s->cands, sure ? 0 : s->ncands);
}

/* an unresolved use-up whose candidate letter is gone from a later complete list resolves to that letter */
static void pending_from_brackets(Tracker *tr, S verb, const uint8_t *lets, int n, const char *cls_full) {
    Pending *ps[64];
    int np = tr->pending.n < 64 ? tr->pending.n : 64;
    if (np) memcpy(ps, tr->pending.v, np * sizeof *ps);
    for (int k = 0; k < np; k++) {
        Sel *s = ps[k]->sel;
        int gone = 0, gl = 0;
        for (int i = 0; i < s->ncands; i++) {
            int c = s->cands[i];
            if (memchr(lets, c, n)) continue;
            TItem *it = inv_get(tr, c);
            if (!it && seqc(verb, "eat")) it = tr->recent_removed[letord(c)]; /* this very prompt's resync took it */
            int cls = it ? it->c : single_class(s->verb);
            int g = !cls_full || (cls_full[0] && cls && strchr(cls_full, cls));
            gone += g;
            if (g) gl = c;
        }
        if (gone == 1 && seq(verb, s->verb)) {
            TItem *it = gl ? inv_get(tr, gl) : NULL;
            if (!it && gl) it = tr->recent_removed[letord(gl)];
            if (seqc(verb, "eat") && it) lk_mealitem(tr, it->t, gl, s->f); /* the hunger ledger: what an earlier meal was */
            pending_del(tr, ps[k]);
            pending_settled(tr, ps[k]);
        }
    }
}

/* letters in a getobj prompt exist; for verbs that list a whole class, the class has exactly those letters */
void bracket_resync(Tracker *tr, S verb, const uint8_t *lets, int n) {
    const char *cls_full = NO_CLASS;
    for (int i = 0; i < 10; i++) if (seqc(verb, VERB_CLASSES[i].verb)) cls_full = VERB_CLASSES[i].cls;
    int single = single_class(verb);
    if (seqc(verb, "eat") && HAS(&tr->stats, K_HD)) cls_full = NO_CLASS;
    if (seqc(verb, "throw"))  /* slinging: gems and rocks are listed instead of weapons (dothrow.c bullets[]) */
        for (int i = 0; i < n; i++) { TItem *it = inv_get(tr, lets[i]); if (it && it->c == '*') cls_full = NO_CLASS; }
    int some = cls_full && cls_full[0];
    if (seqc(verb, "throw")) toss_prompt(tr, lets, n);
    for (int i = 0; i < n; i++) {
        int l = lets[i];
        TItem *it = inv_get(tr, l);
        if (!it) {
            TItem *snap = tr->recent_removed[letord(l)];
            if (snap && (!single || !snap->c || snap->c == single) &&
                (!some || !snap->c || verb_member(tr, verb, snap, cls_full) != 0)) {
                it = copy_item(tr, snap);
                inv_put(tr, it);
                it->k = K_RESTORED; it->u = 1; it->why = scat(&tr->A, sc("prompt-restore:"), verb);
                tr->recent_removed[letord(l)] = NULL;
                changed(tr);
                continue;
            }
            placeholder(tr, l, single, scat(&tr->A, sc("prompt:"), verb));
        } else if (some && l != '$' && verb_member(tr, verb, it, cls_full) == 0)
            placeholder(tr, l, single, scat(&tr->A, sc("prompt-class:"), verb));
    }
    uint8_t order[54];
    int no = tr->inv.n;
    memcpy(order, tr->inv.order, no);
    S absent = scat(&tr->A, sc("prompt-absent:"), verb);
    for (int i = 0; i < no; i++) {
        int l = order[i];
        if (memchr(lets, l, n)) continue;
        if (!cls_full) {
            if (l == '$' && (seqc(verb, "adjust") || (HAS(&tr->stats, K_GOLD) && tr->stats.v[K_GOLD] > 0))) continue;
            tr_remove(tr, l, absent, NONE);
        } else if (some && l != '$' && inv_get(tr, l) && verb_member(tr, verb, inv_get(tr, l), cls_full) == 1)
            tr_remove(tr, l, absent, NONE);
    }
    pending_from_brackets(tr, verb, lets, n, cls_full);
    /* a use still unresolved at the next prompt of its verb stays unknown ('u') */
    for (int i = tr->pending.n - 1; i >= 0; i--) if (seq(tr->pending.v[i]->sel->verb, verb)) pending_del(tr, tr->pending.v[i]);
}

/* keeps the candidates whose armour bonus the AC change can be and returns their count; the only one is the piece put
 * on or taken off and gets its enchantment */
static int ac_fit(Tracker *tr, uint8_t *cands, int n, int on, int64_t bonus) {
    int nfit = 0;
    int64_t fit_spe = NONE;
    for (int i = 0; i < n; i++) {
        TItem *it = inv_get(tr, cands[i]);
        if (!it || !it->d || it->c != '[') continue;
        int64_t base = armor_ac(tr, it), spe = NONE;
        Name *d = it->d;
        int64_t e1 = d->eros1 == NONE ? 0 : d->eros1, e2 = d->eros2 == NONE ? 0 : d->eros2, ero = e1 > e2 ? e1 : e2;
        int64_t m = base != NONE && ero > base ? base : ero;
        if (d->spe != NONE) { if (!(base == NONE || d->spe + base - m == bonus)) continue; }
        else if (base != NONE) { spe = bonus - base + m; if (spe < -10 || spe > 15) continue; }
        cands[nfit++] = cands[i]; fit_spe = spe;
    }
    if (nfit != 1) return nfit;
    int fit = cands[0];
    TItem *it = inv_get(tr, fit);
    if (n > 1) {
        if (on) { wear(tr, fit, 0); worn_not(tr, cands, 1); } else unwear(tr, fit, 0);
        Sel *s = tr->sel;
        if (s && (seqc(s->verb, "wear") || seqc(s->verb, "take off")) && !s->letter) { s->letter = fit; s->how = sc("ac-change"); }
    }
    if (fit_spe != NONE) {
        it->d->spe = fit_spe;
        it->t = dn_render(&tr->A, it->d, 1);
        it->k = K_AC_INFERRED; it->ue = 0;
        changed(tr);
    }
    return 1;
}

/* final: a wear or take off prompt, which comes after the status line of the change (allmain.c moveloop: bot before each
 * command) */
void check_ac(Tracker *tr, int final) {
    AcWatch *w = &tr->ac_watch;
    if (!w->on) return;
    int has = HAS(&tr->stats, K_AC);
    int64_t ac = tr->stats.v[K_AC];
    final |= tr->f - w->f > 3;
    if (!has || (ac == w->ac0 && !final)) return;
    if (ac == w->ac0 && !w->fresh) { w->on = 0; return; }  /* no status line drawn since: nothing to read the change from */
    w->on = 0;
    int64_t bonus = w->wear ? w->ac0 - ac : ac - w->ac0;
    w->ncands = ac_fit(tr, w->cands, w->ncands, w->wear, bonus);
    /* several fit: which one went on is not on screen (invent.c getobj does not echo the answer). The wear stays open */
    if (w->ncands > 1 && w->wear) {
        AcWatch *o = tr->worn_open;
        for (int i = 1; i < 4 && o->ncands; i++) o = &tr->worn_open[i];
        *o = *w; o->ac0 = bonus;
    }
}

/* an open wear put on one of its candidates: not these, which are shown not worn or went on by another wear. The only
 * one left is the piece, and the AC change of that time its bonus */
void worn_not(Tracker *tr, const uint8_t *lets, int n) {
    for (AcWatch *w = tr->worn_open; w < tr->worn_open + 4; w++) {
        int k = 0;
        for (int i = 0; i < w->ncands; i++) if (!memchr(lets, w->cands[i], n)) w->cands[k++] = w->cands[i];
        if (k == w->ncands) continue;
        w->ncands = k > 1 ? k : 0;
        uint8_t c = w->cands[0];
        TItem *it = k == 1 ? inv_get(tr, c) : NULL;
        if (!it || !it->d) continue;
        if (!it->nw) { wear(tr, c, 0); inv_get(tr, c)->k = K_INFERRED; }
        ac_fit(tr, &c, 1, 1, w->ac0);
        worn_not(tr, &c, 1);
    }
}
