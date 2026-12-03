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
static int pending_has(Tracker *tr, Pending *p) {
    for (int i = 0; i < tr->pending.n; i++) if (tr->pending.v[i] == p) return 1;
    return 0;
}

void apply_pending(Tracker *tr, Pending *p, int l) {
    pending_del(tr, p);
    p->sel->removed = tr_remove(tr, l, p->why, p->n); p->sel->removed_n = p->n; p->sel->has_removed = 1;
    for (int i = 0; i < p->sel->ncands; i++) {
        TItem *it = inv_get(tr, p->sel->cands[i]);
        if (it && p->sel->cands[i] != l) it->u = 0;
    }
}

void resolve_sel_letter(Tracker *tr, int l, S how) {
    Sel *s = tr->sel;
    if (!s || s->letter) return;
    s->letter = l; s->how = how;
    if (seqc(s->verb, "eat")) { TItem *it = inv_get(tr, l); if (it) lk_mealitem(tr, it->t, l, s->turn); meal_counted(tr, s); } /* the hunger ledger, the food conducts */
    if (s->learned.p) { TItem *it = inv_get(tr, l); if (it && it->d) learn_type(tr, it->d->base, s->learned, sc("ident-late")); }
    if (seqc(s->verb, "throw")) { tr->last_throw = l; tr->last_throw_f = tr->f; }
    if (s->zap_pending) spend_charge(tr, s);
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
    int n = find(tr, text, s->cands, s->ncands, 1, xname, hits, &d);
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
            int best = 0;
            for (int i = 1; i < ni; i++)
                if ((its[i]->q == NONE ? 0 : its[i]->q) > (its[best]->q == NONE ? 0 : its[best]->q)) best = i;
            hits[0] = its[best]->l;
            how = scat(&tr->A, how, sc("-tie"));
        }
    }
    resolve_sel_letter(tr, hits[0], how);
    return hits[0];
}

void use_selected(Tracker *tr, S why, int64_t n, const char *verb) {
    Sel *s = tr->sel;
    if (!s || (verb && !seqc(s->verb, verb))) { log_ev(tr, "use_unknown", "why", why); return; }
    if (s->letter) { s->removed = tr_remove(tr, s->letter, why, n); s->removed_n = n; s->has_removed = 1; return; }
    Pending *p = aalloc(&tr->A, sizeof *p);
    *p = (Pending){s, n, tr->f, why};
    PUSH(tr->pending, p);
    for (int i = 0; i < s->ncands; i++) { TItem *it = inv_get(tr, s->cands[i]); if (it) it->u = 1; }
    changed(tr);
}

/* an unresolved use-up whose candidate letter is gone from a later complete list resolves to that letter */
static void pending_from_brackets(Tracker *tr, S verb, const uint8_t *lets, int n, const char *cls_full) {
    Pending *ps[64];
    int np = tr->pending.n < 64 ? tr->pending.n : 64;
    if (np) memcpy(ps, tr->pending.v, np * sizeof *ps);
    for (int k = 0; k < np; k++) {
        Sel *s = ps[k]->sel;
        int gone = 0;
        for (int i = 0; i < s->ncands; i++) {
            int c = s->cands[i];
            if (memchr(lets, c, n)) continue;
            TItem *it = inv_get(tr, c);
            int cls = it ? it->c : single_class(s->verb);
            gone += !cls_full || (cls_full[0] && cls && strchr(cls_full, cls));
        }
        if (gone == 1 && seq(verb, s->verb)) {
            pending_del(tr, ps[k]);
            for (int i = 0; i < s->ncands; i++) { TItem *it = inv_get(tr, s->cands[i]); if (it) it->u = 0; }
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
    /* a use still unresolved at the next prompt of its verb: a throw whose hit/miss line was replaced (a kill, a
     * --More-- skipped) most likely threw what the last named throw did; anything else stays unknown ('u') */
    Pending *ps[64];
    int np = 0;
    for (int i = 0; i < tr->pending.n && np < 64; i++) if (seq(tr->pending.v[i]->sel->verb, verb)) ps[np++] = tr->pending.v[i];
    for (int k = 0; k < np; k++) {
        Pending *p = ps[k];
        int last = tr->last_throw;
        if (seqc(verb, "throw") && last && memchr(p->sel->cands, last, p->sel->ncands) && inv_get(tr, last) &&
            p->f - tr->last_throw_f < 200) {
            p->sel->letter = last; p->sel->how = sc("repeat");
            apply_pending(tr, p, last);
            if (inv_get(tr, last)) inv_get(tr, last)->u = 1;
        } else if (pending_has(tr, p)) pending_del(tr, p);
    }
}

void check_ac(Tracker *tr) {
    AcWatch *w = &tr->ac_watch;
    if (!w->on) return;
    int has = HAS(&tr->stats, K_AC), final = tr->f - w->f > 3;
    int64_t ac = tr->stats.v[K_AC];
    if (!has || (ac == w->ac0 && !final)) return;
    w->on = 0;
    int64_t bonus = w->wear ? w->ac0 - ac : ac - w->ac0;
    int nfit = 0, fit = 0;
    int64_t fit_spe = NONE;
    for (int i = 0; i < w->ncands; i++) {
        TItem *it = inv_get(tr, w->cands[i]);
        if (!it || !it->d || it->c != '[') continue;
        int64_t base = armor_ac(tr, it), spe = NONE;
        Name *d = it->d;
        int64_t e1 = d->eros1 == NONE ? 0 : d->eros1, e2 = d->eros2 == NONE ? 0 : d->eros2, ero = e1 > e2 ? e1 : e2;
        int64_t m = base != NONE && ero > base ? base : ero;
        if (d->spe != NONE) { if (!(base == NONE || d->spe + base - m == bonus)) continue; }
        else if (base != NONE) { spe = bonus - base + m; if (spe < -10 || spe > 15) continue; }
        nfit++; fit = w->cands[i]; fit_spe = spe;
    }
    if (nfit != 1) return;
    TItem *it = inv_get(tr, fit);
    if (w->ncands > 1) {
        if (w->wear) wear(tr, fit, 0); else unwear(tr, fit, 0);
        Sel *s = tr->sel;
        if (s && (seqc(s->verb, "wear") || seqc(s->verb, "take off")) && !s->letter) { s->letter = fit; s->how = sc("ac-change"); }
    }
    if (fit_spe != NONE) {
        it->d->spe = fit_spe;
        it->t = dn_render(&tr->A, it->d, 1);
        it->k = K_AC_INFERRED; it->u = 0;
        changed(tr);
    }
}
