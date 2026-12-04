/* Windows, the curses inventory panel and prompts. */
#include "track.h"
#include "ledger.h"  /* meal_breaks */

static const struct { const char *name; char cls; } CLASS_HEADERS[] = {
    {"Coins", '$'}, {"Weapons", ')'}, {"Armor", '['}, {"Rings", '='}, {"Amulets", '"'}, {"Tools", '('}, {"Comestibles", '%'},
    {"Potions", '!'}, {"Scrolls", '?'}, {"Spellbooks", '+'}, {"Wands", '/'}, {"Gems/Stones", '*'}, {"Gems", '*'},
    {"Boulders/Statues", '`'}, {"Iron Balls", '0'}, {"Chains", '_'}, {"Venoms", '.'}, {"Strange coins", '$'},
    {"Illegal objects", ']'}, {"Miscellaneous", '-'}};
static int class_header(S t) {
    for (int i = 0; i < 20; i++) if (seqc(t, CLASS_HEADERS[i].name)) return CLASS_HEADERS[i].cls;
    return 0;
}

static int kind_is(const char *k, const char *a) { return !strcmp(k, a); }
static int64_t f_last(Tracker *tr, Win *w) { return w->f_last == NONE ? tr->f : w->f_last; }

int text_cls(Tracker *tr, S text) {
    Name d;
    dn_parse(&tr->T, text, &d);
    return d.base.n ? dn_classify(&tr->T, d.base) : 0;
}

int in_use(Tracker *tr, S text) {
    Name d;
    dn_parse(&tr->T, text, &d);
    if (d.nworn || d.lit) return 1;
    for (int i = 0; i < d.nsfx; i++)
        if (seqc(d.sfx[i], "in use") || seqc(d.sfx[i], "attached to you") || seqc(d.sfx[i], "chained to you")) return 1;
    return 0;
}

/* getobj bracket text '- a-cfA-C or ?*' -> the letters in order; *hands: the hands are allowed */
int expand_letters(S s, uint8_t *out, int *hands) {
    static const char INVLETS[] = "$abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ#";
    Arena t = {0};
    int n = 0;
    uint8_t seen[54] = {0};
    /* a letter once: a bracket read off an overdrawn screen can repeat them past what out holds */
    #define ADD(k) do { if (!seen[k]) { seen[k] = 1; out[n++] = INVLETS[k]; } } while (0)
    s = strip(replace(&t, s, " or ?*", ""));
    *hands = 0;
    if (s.n && s.p[0] == '-') { *hands = 1; s = strip(sub(s, 1, s.n)); }
    if (!(seqc(s, "*") || !s.n))
        for (int i = 0; i < s.n;) {
            int a = letord(s.p[i]), b = i + 2 < s.n && s.p[i + 1] == '-' ? letord(s.p[i + 2]) : -1;
            if (a >= 0 && b >= 0) {
                for (int k = a; k <= b; k++) ADD(k);
                i += 3;
            } else {
                if (a >= 0) ADD(a);
                i++;
            }
        }
    #undef ADD
    afree(&t);
    return n;
}

/* ---------------------------------------------------------------- listed items */

/* a listed stack fewer than it was, or now partly eaten, or (OTHER) another thing at its letter: the meals still
   unsettled were of it */
static void meals_listed(Tracker *tr);
static void meal_shown(Tracker *tr, TItem *old, TItem *it, int other) {
    if (!tr->nmeals || !old || !old->d || !it->d) return;
    if (!seq(dn_singular(&tr->T, old->d->base), dn_singular(&tr->T, it->d->base))) { if (other) meal_gone(tr, old); return; }
    if (old->q == NONE || it->q == NONE) return;
    if (it->q == old->q && it->d->partly_eaten && !old->d->partly_eaten) meal_gone(tr, old);
    for (int64_t k = old->q - it->q; k > 0 && k <= tr->nmeals; k--) meal_gone(tr, old);
}

static void upsert_listed(Tracker *tr, const Item *x, const char *why) {
    if (letord(x->letter) < 0) return;  /* a menu choice ('* - (list everything)'), not an inventory letter */
    TItem *old = inv_get(tr, x->letter);
    if (!x->cut) {
        TItem *it = mk_item(tr, x->letter, x->text, K_SEEN, x->cls, 0, NONE);
        meal_shown(tr, old, it, 1);
        set_item(tr, it, sc(why));
        return;
    }
    S raw = rstrip(x->text);
    if (old && old->t.n && starts(old->t, raw)) { old->k = K_SEEN; old->f = tr->f; unsure_clear(old); return; }
    int sfx_known;
    S text = dn_complete_cut(&tr->A, raw, old ? old->d : NULL, &sfx_known);
    TItem *it = mk_item(tr, x->letter, text, K_SEEN_CUT, x->cls, 1, NONE);
    if (old && old->d && it->d && rfindch(raw, '(') < 0 && !sfx_known && old->d->nsfx &&
        seq(dn_singular(&tr->T, old->d->base), dn_singular(&tr->T, it->d->base))) {
        /* the suffix was cut off: keep the worn state the stack had (perm_invent rows carry no other marker) */
        Name *c = dn_copy(&tr->A, old->d);
        it->d->sfx = c->sfx; it->d->nsfx = c->nsfx; it->d->worn = c->worn; it->d->nworn = c->nworn; it->d->has_worn = 1;
        memcpy(it->w, old->w, sizeof it->w); it->nw = old->nw;
        it->t = dn_render(&tr->A, it->d, 1);
    }
    meal_shown(tr, old, it, 0);
    set_item(tr, it, sc(why));
}

static void clear_pending(Tracker *tr) { tr->pending.n = tr->ntoss = 0; }

/* a full inventory listing ('i'): every listed item is exact; with all pages seen, other letters are gone */
static void listing(Tracker *tr, Win *w, Item **items, int n) {
    for (int i = 0; i < n; i++) upsert_listed(tr, items[i], "listing");
    int np = w->npages == NONE ? 0 : w->npages, pg = w->page == NONE || !w->page ? 1 : w->page;
    Listing *lst = &tr->listing;
    if (!lst->on || lst->f_end < tr->f - 2 || pg == 1) { memset(lst, 0, sizeof *lst); lst->on = 1; lst->f_end = tr->f; }
    if (!lst->pages[pg & 255]) { lst->pages[pg & 255] = 1; lst->npages++; }
    for (int i = 0; i < n; i++) lst->lets[items[i]->letter] = 1;
    lst->f_end = f_last(tr, w);
    if (!np || lst->npages >= np) {
        if (tr->type_inventory != NONE && tr->f - tr->type_inventory < 4) return;
        uint8_t order[54];
        int no = tr->inv.n;
        memcpy(order, tr->inv.order, no);
        for (int i = 0; i < no; i++) if (!lst->lets[order[i]] && order[i] != '$') tr_remove(tr, order[i], sc("listing-absent"), NONE);
        clear_pending(tr);
        meals_listed(tr);
        EACH(tr, it) unsure_clear(it);
        tr->last_full = tr->turn;
    }
}

/* curses perm_invent: the whole inventory in display order, entries cut at the panel width; when full, items past the
 * last row are missing (cursinvt.c:86-87) */
void on_panel(Tracker *tr, Panel *p) {
    uint8_t shown[256] = {0}, order[64], cls_order[64];
    int nit = 0, nc = 0, last_cls = 0;
    for (int i = 0; i < p->n; i++) nit += p->items[i].kind == 0;
    if (tr->ended != NONE || !nit) return;
    for (int i = 0; i < p->n; i++) {
        const Item *x = &p->items[i];
        if (x->kind) continue;
        upsert_listed(tr, x, "panel");
        shown[x->letter] = 1;
        if (x->cls && x->cls != last_cls) { if (nc < 64) cls_order[nc++] = x->cls; last_cls = x->cls; }
    }
    int no = tr->inv.n;
    memcpy(order, tr->inv.order, no);
    if (!p->full) {
        for (int i = 0; i < no; i++) if (!shown[order[i]]) tr_remove(tr, order[i], sc("panel-absent"), NONE);
        clear_pending(tr);
        meals_listed(tr);
        tr->last_full = tr->turn;
    } else
        for (int i = 0; i < no; i++) {
            TItem *it = inv_get(tr, order[i]);
            if (!shown[order[i]] && it->c && nc > 1 && memchr(cls_order, it->c, nc - 1)) tr_remove(tr, order[i], sc("panel-absent"), NONE);
        }
    EACH(tr, it) if (shown[it->l]) unsure_clear(it);
}

static void discoveries(Tracker *tr, Win *w) {
    for (int i = 0; i < w->nitems; i++) {
        Cap c;
        S ln = w->items[i].kind == 2 ? w->items[i].text : S0;
        if (!rx_match(&RX_state_DISCO_LINE, ln, 0, &c)) continue;
        S ap = dn_singular(&tr->A, rx_group(ln, &c, 2));
        int k;
        for (k = 0; k < tr->disco.n; k++) if (seq(tr->disco.v[k].k, ap)) break;
        if (k == tr->disco.n) PUSH(tr->disco, ((Disco){ap, rx_group(ln, &c, 1), (S){0}}));
    }
}

/* ---------------------------------------------------------------- containers */

static S row_text(const Item *x) { return x->kind == 1 ? S0 : strip(x->text); }

/* the rows of a 'Contents of' window after its title, as item texts (the blank line tty puts first is skipped; curses
 * drops it, end.c container_contents) */
static void contents_rows(Tracker *tr, Win *w, Strs *out) {
    for (int i = 0; i < w->nitems; i++) {
        S t = row_text(&w->items[i]);
        if (t.n && w->items[i].kind != 1) strs_push(&tr->A, out, dn_strip_article(t));
    }
}

static int has_key(Tracker *tr, const BaseKey *ks, int n, S text) {
    Name d;
    dn_parse(&tr->T, text, &d);
    BaseKey k = dn_base_key(&tr->T, &d);
    for (int i = 0; i < n; i++) if (dn_base_key_eq(&ks[i], &k)) return 1;
    return 0;
}
static BaseKey *keys_of(Tracker *tr, const S *v, int n) {
    BaseKey *ks = aalloc(&tr->T, (n + 1) * sizeof *ks);
    for (int i = 0; i < n; i++) {
        Name d;
        dn_parse(&tr->T, v[i], &d);
        ks[i] = dn_base_key(&tr->T, &d);
    }
    return ks;
}

/* the take-out rows seen so far, in page order */
static int take_listed(Tracker *tr, TakeRow *out, int cap) {
    TakeView *v = &tr->take_view;
    int n = 0;
    for (int pg = 0; pg < 256; pg++)
        if (v->page_has[pg])
            for (int i = 0; i < v->rows.n && n < cap; i++) if (v->rows.v[i].pg == pg) out[n++] = v->rows.v[i];
    return n;
}
static int take_npages(TakeView *v) { int n = 0; for (int i = 0; i < 256; i++) n += v->page_has[i]; return n; }

/* of several carried containers a prompt could mean, the one a take-out menu fits best: first by the item count in its
 * name (the whole list has exactly that many, part of it at most), then by its kept list; a container never seen
 * inside sits halfway */
static int pick_container(Tracker *tr, const uint8_t *cands, int nc, int cur, S title, Item **items, int n, Win *w) {
    TakeView *v = &tr->take_view;
    int types = has(title, "type of objects"), nk = 0, whole = 0;
    char inside[32];
    int ni = 0;
    BaseKey *keys = NULL;
    if (types) {
        for (int i = 0; i < n; i++) {
            int c = class_header(items[i]->text);
            if (c && !memchr(inside, c, ni)) inside[ni++] = c;
        }
    } else {
        int pg = w->page == NONE || !w->page ? 1 : w->page, had = v->page_has[pg & 255];
        TakeRow rows[1024];
        S texts[1024];
        int nr = take_listed(tr, rows, 1024);
        for (int p = 0, done = 0; p < 256; p++) {
            if (p == (pg & 255)) {
                for (int i = 0; i < n && nk < 1024; i++) if (strip(items[i]->text).n) texts[nk++] = dn_strip_article(strip(items[i]->text));
                done = 1;
            } else if (v->page_has[p])
                for (int i = 0; i < nr && nk < 1024; i++) if (rows[i].pg == p) texts[nk++] = rows[i].text;
            (void)done;
        }
        keys = keys_of(tr, texts, nk);
        whole = take_npages(v) + !had == (w->npages == NONE || !w->npages ? 1 : w->npages) && (!v->typed || v->types == 1);
    }
    int best = -1, cur_in = 0;
    double bs0 = 0, bs1 = 0, cs0 = 0, cs1 = 0;
    for (int k = 0; k <= nc; k++) {
        int h = k < nc ? cands[k] : cur;
        if (k == nc && (cur_in || !inv_get(tr, cur))) break;
        TItem *it = inv_get(tr, h);
        int64_t cnt = it->d->empty ? 0 : it->d->contains;
        double s0, s1;
        if (types) {
            char b[32];
            int nb = 0, both = 0;
            if (it->in)
                for (int i = 0; i < it->in->n; i++) { int c = text_cls(tr, it->in->v[i]); if (c && !memchr(b, c, nb) && nb < 32) b[nb++] = c; }
            for (int i = 0; i < ni; i++) both += memchr(b, inside[i], nb) != NULL;
            int uni = ni + nb - both;
            s0 = cnt != 0; s1 = !it->in ? 0.5 : (double)both / (uni > 1 ? uni : 1);
        } else {
            BaseKey *have = it->in ? keys_of(tr, it->in->v, it->in->n) : NULL;
            int hits = 0;
            for (int i = 0; i < nk; i++)
                for (int j = 0; it->in && j < it->in->n; j++) if (dn_base_key_eq(&keys[i], &have[j])) { hits++; break; }
            s0 = cnt == NONE || (whole ? nk == cnt : nk <= cnt); s1 = !it->in ? 0.5 : (double)hits / (nk > 1 ? nk : 1);
        }
        if (h == cur) { cs0 = s0; cs1 = s1; if (k < nc) cur_in = 1; }
        if (k < nc && (best < 0 || s0 > bs0 || (s0 == bs0 && s1 > bs1))) { best = h; bs0 = s0; bs1 = s1; }
    }
    if (best < 0) return cur;
    return !cur_in || bs0 > cs0 || (bs0 == cs0 && bs1 > cs1) ? best : cur;
}

static int strs_same(const Strs *a, const S *v, int n) {
    if (!a || a->n != n) return 0;
    for (int i = 0; i < n; i++) if (!seq(a->v[i], v[i])) return 0;
    return 1;
}
static Strs *strs_from(Tracker *tr, const S *v, int n) {
    Strs *s = strs_new(&tr->A);
    for (int i = 0; i < n; i++) strs_push(&tr->A, s, v[i]);
    return s;
}

/* the take-out menus of a carried container show what is inside (pickup.c menu_loot): the type menu names every class
 * inside; the item menu lists every item of the chosen types, or everything when no type menu came first (query_category
 * skips it for a single class). A bless/curse filter makes the list a subset. */
static void take_out(Tracker *tr, Win *w, S title, Item **items, int n) {
    CtxCont *cc = &tr->container;
    Cont o;
    if (!cc->on || !cc->c.kind || !cont(tr, cc->c, &o) || !(0 <= tr->f - cc->f && tr->f - cc->f <= 10)) return;
    CRef c = cc->c;
    int64_t opened = cc->has_open ? cc->open : cc->f;
    TakeView *v = &tr->take_view;
    if (!v->on || v->open != opened) { v->on = 1; v->open = opened; v->typed = 0; v->types = 0; memset(v->page_has, 0, 256); v->rows.n = 0; }
    if (tr->nalts >= 0 && c.kind == 1 && memchr(tr->alts, c.l, tr->nalts) && 0 <= tr->f - tr->alts_f && tr->f - tr->alts_f <= 10) {
        uint8_t cands[54];
        int nc = 0;
        for (int i = 0; i < tr->nalts; i++) if (inv_get(tr, tr->alts[i])) cands[nc++] = tr->alts[i];
        c.l = pick_container(tr, cands, nc, c.l, title, items, n, w);
    }
    tr->container = (CtxCont){1, 1, c, tr->f, opened, tr->turn};  /* the menu stays up while the player picks */
    cont(tr, c, &o);
    Strs *old = *o.in;
    if (has(title, "type of objects")) {
        char inside[32], sel[32];
        int ni = 0, ns = 0, nsel = 0, other = 0, nonclass = 0;
        for (int i = 0; i < n; i++) {
            S t = items[i]->text;
            int c2 = class_header(t);
            if (c2 && !memchr(inside, c2, ni)) inside[ni++] = c2;
            if (!items[i]->sel) continue;
            nsel++;
            if (!c2) { nonclass = 1; if (!seqc(t, "All types") && !seqc(t, "Auto-select every item")) other = 1; }
            else if (ns < 23) sel[ns++] = c2;
        }
        v->typed = 1; memset(v->page_has, 0, 256); v->rows.n = 0;
        if (!nsel || other) v->types = 0;
        else if (nonclass) v->types = 1;
        else { v->types = 2; memcpy(v->set, sel, ns); v->set[ns] = 0; }
        if (ni && (w->npages == NONE || !w->npages) && old && old->n) {
            S keep[old->n];
            int nk = 0;
            for (int i = 0; i < old->n; i++) { int c2 = text_cls(tr, old->v[i]); if (!c2 || memchr(inside, c2, ni)) keep[nk++] = old->v[i]; }
            if (nk != old->n) { *o.in = strs_from(tr, keep, nk); changed(tr); }
        }
        return;
    }
    int pg = (w->page == NONE || !w->page ? 1 : w->page) & 255, npg = w->npages == NONE || !w->npages ? 1 : w->npages, k = 0;
    for (int i = 0; i < v->rows.n; i++) if (v->rows.v[i].pg != pg) v->rows.v[k++] = v->rows.v[i];
    v->rows.n = k;
    v->page_has[pg] = 1;
    for (int i = 0; i < n; i++) if (strip(items[i]->text).n) PUSH(v->rows, ((TakeRow){pg, items[i]->cls, dn_strip_article(strip(items[i]->text))}));
    TakeRow listed[1024];
    int nl = take_listed(tr, listed, 1024), types = v->typed ? v->types : 1, nn = 0;
    /* with menustyle full a take-out list follows a type menu unless the container holds a single category (pickup.c
     * menu_loot, query_category): a list of several classes, or of one while the kept list holds others, had one
     * not seen that may have filtered it */
    for (int i = 1; !v->typed && v->type_menus && i < nl; i++) if (listed[i].cls != listed[0].cls) types = 0;
    for (int i = 0; !v->typed && v->type_menus && types && nl && old && i < old->n; i++) {
        int c2 = text_cls(tr, old->v[i]);
        if (c2 && c2 != listed[0].cls) types = 0;
    }
    S new[1024 + (old ? old->n : 0)];
    if (take_npages(v) == npg && types) {
        if (types == 1) { for (int i = 0; i < nl; i++) new[nn++] = listed[i].text; *o.partial = 0; }
        else {
            for (int i = 0; old && i < old->n; i++) { int c2 = text_cls(tr, old->v[i]); if (!c2 || !strchr(v->set, c2)) new[nn++] = old->v[i]; }
            for (int i = 0; i < nl; i++) if (listed[i].cls && strchr(v->set, listed[i].cls)) new[nn++] = listed[i].text;
            if (!old) *o.partial = 1;
        }
    } else {
        /* a part of the contents: a listed row is that stack as it is now (a kept row described alike but for the
         * count takes its count); a kind not kept is added */
        BaseKey *have = old ? keys_of(tr, old->v, old->n) : NULL;
        for (int i = 0; old && i < old->n; i++) new[nn++] = old->v[i];
        uint8_t took[nn + nl + 1];
        memset(took, 0, nn + nl + 1);
        for (int i = 0; i < nl; i++) {
            Name ld, xd;
            dn_parse(&tr->T, listed[i].text, &ld);
            Key lk = dn_key(&tr->T, &ld);
            int j;
            for (j = 0; j < nn; j++) {
                if (took[j]) continue;
                dn_parse(&tr->T, new[j], &xd);
                Key xk = dn_key(&tr->T, &xd);
                if (dn_key_eq(&lk, &xk)) break;
            }
            if (j < nn) { new[j] = listed[i].text; took[j] = 1; }
            else if (!old || !has_key(tr, have, old->n, listed[i].text)) new[nn++] = listed[i].text;
        }
        if (!old) *o.partial = 1;
    }
    if (!strs_same(old, new, nn)) { *o.in = strs_from(tr, new, nn); changed(tr); }
}

/* the rows of a put-in or take-out item menu by page, as last drawn: what is chosen when it closes */
static void loot_menu(Tracker *tr, Win *w, Item **items, int n, int put) {
    LootSel *ls = &tr->loot;
    if (!ls->on || !ls->open || ls->put != put) {
        ls->on = ls->open = 1; ls->put = put; ls->confirmed = ls->more = ls->stop = 0; ls->rows.n = 0;
        ls->c = tr->container.c; ls->turn = tr->turn;
    }
    int pg = w->page == NONE || !w->page ? 1 : w->page, k = 0;
    for (int i = 0; i < ls->rows.n; i++) if (ls->rows.v[i].pg != pg) ls->rows.v[k++] = ls->rows.v[i];
    ls->rows.n = k;
    for (int i = 0; i < n; i++)
        if (!items[i]->kind && strip(items[i]->text).n)
            PUSH(ls->rows, ((LootRow){pg, items[i]->sel, 0, items[i]->letter, sdup(&tr->A, strip(items[i]->text))}));
}

/* an untitled inventory window right after a getobj prompt whose letters it stays within is that prompt's '?' candidate
 * list (a subset), not a full listing; so is the class list after the `I` menu */
static int candidate_list(Tracker *tr, Item **items, int n) {
    uint8_t lets[256] = {0};
    int nl = 0;
    for (int i = 0; i < n; i++) if (items[i]->letter != '-' && !lets[items[i]->letter]) { lets[items[i]->letter] = 1; nl++; }
    Sel *s = tr->sel;
    if (s && s->n_after == 0 && tr->f - s->f <= 3) {
        /* '?' lists the prompt's candidates; '*' lists the whole inventory (invent.c getobj): a full listing. With no
         * candidates ('[*]'), '?' lists the excluded items instead (altlets): a subset */
        if (!s->ncands) return 1;
        for (int c = 0; c < 256; c++) if (lets[c] && c != '$' && !memchr(s->cands, c, s->ncands)) return 0;
        return 1;
    }
    if (tr->type_inventory != NONE && tr->f - tr->type_inventory <= 3) return 1;
    int any = 0, all = 1, other = 0;
    for (int i = 0; i < n; i++) { int u = in_use(tr, items[i]->text); any |= u; all &= items[i]->cut || u; }
    EACH(tr, it) if (it->l != '$' && !lets[it->l] && !it->nw) other = 1;
    if (any && all && other) return 1;  /* '[', '=', '"', '(' show only what is worn or in use (invent.c doprarm/doprring/doprtool) */
    GetObj *g = &tr->getobj;
    if (!g->on || tr->f - g->f > 3 || g->n != tr->n_msgs) return 0;  /* a message since the prompt: it was answered */
    for (int c = 0; c < 256; c++) if (lets[c] && c != '$' && !memchr(g->lets, c, g->nlets)) return 0;
    return nl > 0;
}

/* end-of-game disclosure (end.c disclose): the identified inventory, what each carried container holds and the final
 * attributes are kept apart in the summary; they never change the tracked state */
static void end_window(Tracker *tr, Win *w, const char *kind, Item **items, int n) {
    if (kind_is(kind, "inventory")) {
        tr->has_final_identified = 1;
        for (int i = 0; i < n; i++) if (items[i]->cls) PUSH(tr->final_identified, ((FinalItem){items[i]->letter, items[i]->text}));
    } else if (kind_is(kind, "contents")) {
        Strs lst = {0};
        contents_rows(tr, w, &lst);
        tr->has_final_contents = 1;
        if (w->page == NONE || w->page == 1 || !tr->final_contents.n) PUSH(tr->final_contents, ((FinalCont){w->title.p ? w->title : S0, lst}));
        else {
            Strs *in = &tr->final_contents.v[tr->final_contents.n - 1].in;
            for (int i = 0; i < lst.n; i++) strs_push(&tr->A, in, lst.v[i]);
        }
    } else if (kind_is(kind, "attributes")) {
        lk_window(tr, w, 1);
        for (int i = 0; i < w->nitems; i++) {
            S ln = row_text(&w->items[i]);
            if (!startsc(ln, "You ") && !startsc(ln, "Your ")) continue;
            S p = props_enl_line(tr, ln);
            if (!p.p || !p.n) continue;
            tr->has_final_attributes = 1;
            int k;
            for (k = 0; k < tr->final_attributes.n; k++) if (seq(tr->final_attributes.v[k], p)) break;
            if (k == tr->final_attributes.n) PUSH(tr->final_attributes, p);
        }
    }
}

void on_window(Tracker *tr, Win *w0) {
    Win wv = *w0, *w = &wv;
    const char *kind = w->kind;
    S title = w->title.p ? w->title : S0;
    WinCont *cont_ = &tr->win_cont;
    int pg = w->page == NONE ? 0 : w->page, npg = w->npages == NONE ? 0 : w->npages, sub_ = 0, n = 0;
    Item **items = aalloc(&tr->T, (w->nitems + 1) * sizeof *items);
    /* a window opens on page 1, so a later page of as many pages right after continues it, whatever its first line
     * looks like (a contents page starting with an object name read as discoveries) */
    int cont_pg = cont_->on && pg && npg && pg > 1 && pg < 256 && cont_->start_has[pg] && npg == cont_->npages && tr->f - cont_->f <= 3;
    if (cont_pg) {
        /* a later page continues the previous one (tty prints the menu title on page 1 only, wintty.c
         * process_menu_window; on a curses text page the frame layer takes the first line for a title): it keeps that
         * menu's kind, and rows before its first class header keep that page's class. The same holds for a later page
         * drawn again (a selection toggled on it) or gone back to */
        S own = title;
        kind = cont_->kind; title = cont_->title; sub_ = cont_->sub;
        int cls = cont_->start[pg], k = 0;
        Item *fixed = aalloc(&tr->A, (w->nitems + 1) * sizeof *fixed);
        if ((kind_is(kind, "attributes") || kind_is(kind, "contents")) && own.n && !seq(own, title)) fixed[k++] = (Item){2, 0, own, 0, 0, 0};  /* a line, not a title */
        for (int i = 0; i < w->nitems; i++) {
            Item x = w->items[i];
            if (x.kind == 1) cls = x.cls;
            if (x.kind == 0 && !x.cls && cls) x.cls = cls;
            fixed[k++] = x;
        }
        w->items = fixed; w->nitems = k; w->kind = kind; w->title = title;
    }
    for (int i = 0; i < w->nitems; i++) if (w->items[i].kind == 0) items[n++] = &w->items[i];
    if (!cont_pg && kind_is(kind, "inventory") && !title.n) sub_ = candidate_list(tr, items, n);
    if (startsc(title, "What type of object") || startsc(title, "What kind of object")) tr->type_inventory = f_last(tr, w);
    if (tr->ended == NONE && startsc(title, "For what do you wish")) wish_prompt(tr, title);  /* curses getlin (wincurs getline.c) */
    if (npg) {
        int last = 0, p1 = pg ? pg : 1;
        for (int i = 0; i < w->nitems; i++) if (w->items[i].cls) last = w->items[i].cls;
        if (!cont_pg) { memset(cont_->start_has, 0, 256); memset(cont_->start, 0, sizeof cont_->start); }
        if (p1 + 1 < 256) { cont_->start[p1 + 1] = last ? last : cont_->start_has[p1] ? cont_->start[p1] : 0; cont_->start_has[p1 + 1] = 1; }
        cont_->on = 1; cont_->page = p1; cont_->npages = npg; cont_->title = title; cont_->kind = kind; cont_->sub = sub_;
        cont_->f = f_last(tr, w);
    }
    if (tr->ended != NONE) { end_window(tr, w, kind, items, n); return; }
    if ((kind_is(kind, "container") || kind_is(kind, "menu")) && title.n && endsc(title, "?") && has(title, "Do what with ")) {
        /* the what-to-do menu of a container (pickup.c use_container): 'your X' is carried, 'the X' is on the floor */
        Cap cp;
        if (rx_match(&RX_state_DO_WHAT, title, 0, &cp) || rx_match(&RX_state_EMPTY_DO_WHAT, title, 0, &cp)) {
            CRef c = container_ref(tr, rx_group(title, &cp, 1), !startsc(title, "Do what with "));
            CtxCont *cc = &tr->container;
            if (!cc->on || !cref_eq(&cc->c, &c) || !cc->has_open || !(0 <= tr->f - cc->f && tr->f - cc->f <= 10))
                *cc = (CtxCont){1, 1, c, tr->f, tr->f, tr->turn};
            else *cc = (CtxCont){1, 1, c, tr->f, cc->open, tr->turn};
            Cont o;
            if (c.kind && has(title, " is ") && cont(tr, c, &o) && !(*o.in && !(*o.in)->n)) {
                *o.in = strs_new(&tr->A); *o.partial = 0;
                changed(tr);
            }
        }
    }
    if ((kind_is(kind, "take_out") || kind_is(kind, "put_in")) && has(title, "what type of objects?")) tr->take_view.type_menus = 1;
    int loot = (kind_is(kind, "take_out") && seqc(title, "Take out what?")) || (kind_is(kind, "put_in") && seqc(title, "Put in what?"));
    if (tr->loot.on && !(loot && tr->loot.open)) loot_settle(tr, tr->turn > tr->loot.turn);
    if (kind_is(kind, "pickup")) tr->container.on = 0;  /* picking up from the floor: another command */
    if (kind_is(kind, "take_out")) take_out(tr, w, title, items, n);
    if (loot) loot_menu(tr, w, items, n, kind_is(kind, "put_in"));
    if (kind_is(kind, "inventory") || kind_is(kind, "select") || kind_is(kind, "identify") || kind_is(kind, "drop") ||
        kind_is(kind, "put_in") || kind_is(kind, "menu")) {
        Item **inv = aalloc(&tr->T, (n + 1) * sizeof *inv);
        int ni = 0;
        for (int i = 0; i < n; i++) if (items[i]->cls && items[i]->cls != '-' && items[i]->letter != '-') inv[ni++] = items[i];
        if (kind_is(kind, "inventory") && !title.n && ni && !sub_) listing(tr, w, inv, ni);
        else if (kind_is(kind, "inventory") && ni)
            for (int i = 0; i < ni; i++) upsert_listed(tr, inv[i], "menu:getobj");  /* a getobj '?' candidates menu shows a subset */
        else if (ni && !kind_is(kind, "menu")) {
            char why[32];
            snprintf(why, sizeof why, "menu:%s", kind);
            S ws = sdup(&tr->A, sc(why));
            for (int i = 0; i < ni; i++) upsert_listed(tr, inv[i], (const char *)ws.p);
            if (kind_is(kind, "drop")) {
                tr->ndrop_sel = 0;
                for (int i = 0; i < ni && tr->ndrop_sel < 56; i++) if (inv[i]->sel) tr->drop_sel[tr->ndrop_sel++] = inv[i]->letter;
            }
        }
    } else if (kind_is(kind, "contents")) {
        Cap cp;
        CRef c = {0};
        if (rx_match(&RX_state_CONTENTS_OF, title, 0, &cp)) {
            int l = container_letter(tr, dn_strip_article(rx_group(title, &cp, 1)), -1);
            if (l) c = (CRef){1, l, {{0}}};
        }
        CtxCont *cc = &tr->container;
        if (cc->on && tr->f - cc->f < 10 && (!c.kind || cc->c.kind == 2)) c = cc->c;
        Cont o;
        if (c.kind && cont(tr, c, &o)) {
            /* the pages of one display, paged back and forth: each as last drawn; with every page seen the list is
             * whole, else the kept rows not on the pages seen stay */
            ContView *v = &tr->cont_view;
            int pg = (w->page == NONE || !w->page ? 1 : w->page) & 255, npg = w->npages == NONE || !w->npages ? 1 : w->npages;
            if (!v->on || !cref_eq(&v->c, &c) || v->npages != npg || tr->f - v->f > 3) {
                v->on = 1; v->c = c; v->npages = npg; v->before = *o.in; v->rows.n = 0;
                memset(v->page_has, 0, 256);
            }
            v->f = tr->f;
            int k = 0;
            for (int i = 0; i < v->rows.n; i++) if (v->rows.v[i].pg != pg) v->rows.v[k++] = v->rows.v[i];
            v->rows.n = k;
            v->page_has[pg] = 1;
            Strs *lst = strs_new(&tr->A);
            contents_rows(tr, w, lst);
            for (int i = 0; i < lst->n; i++) PUSH(v->rows, ((TakeRow){pg, 0, lst->v[i]}));
            int seen = 0;
            for (int p2 = 1; p2 <= npg && p2 < 256; p2++) seen += v->page_has[p2];
            Strs *all = strs_new(&tr->A);
            for (int p2 = 1; p2 < 256; p2++)
                for (int i = 0; v->page_has[p2] && i < v->rows.n; i++) if (v->rows.v[i].pg == p2) strs_push(&tr->A, all, v->rows.v[i].text);
            if (seen < npg && v->before) {
                BaseKey *have = keys_of(tr, all->v, all->n);
                int nall = all->n;
                for (int i = 0; i < v->before->n; i++) if (!has_key(tr, have, nall, v->before->v[i])) strs_push(&tr->A, all, v->before->v[i]);
            }
            *o.in = all;
            *o.partial = seen < npg;
            changed(tr);
        }
    } else if (kind_is(kind, "attributes")) { props_enlightenment(tr, w); lk_window(tr, w, 0); }
    else if (kind_is(kind, "spells")) props_spells_window(tr, w);
    else if (kind_is(kind, "enhance")) props_enhance_window(tr, w);
    else if (kind_is(kind, "discoveries")) discoveries(tr, w);
}

/* ---------------------------------------------------------------- prompts */

static int armor_worn(const TItem *it) { for (int i = 0; i < it->nw; i++) if (it->w[i] >= S_ARMOR) return 1; return 0; }
static void put_off(Tracker *tr, TItem *it) { int l = it->l; unwear(tr, l, 0); inv_get(tr, l)->k = K_INFERRED; }

/* the armour a prompt lists (invent.c getobj; the answer letter is not on screen, topl.c:526-529). Take off lists the worn
 * armour, less a suit under a cloak and a shirt under a suit or cloak (do_wear.c inaccessible_equipment). Wear lists the
 * unworn armour that can go on (do_wear.c canwearobj): its slot is empty, with no cloak over a suit and no suit or cloak
 * over a shirt. A candidate that left the list since the last such prompt changed worn state. */
static void wear_diff(Tracker *tr, S verb, const uint8_t *lets, int n) {
    WearLast *last = &tr->wear_last;
    int is_wear = seqc(verb, "wear");
    if (!is_wear && !seqc(verb, "take off")) return;
    if (last->on && seq(last->verb, verb) && tr->f - last->f < 5000) {
        int gone = 0, k = 0;
        for (int i = 0; i < last->nlets; i++)
            if (!memchr(lets, last->lets[i], n) && inv_get(tr, last->lets[i])) { gone = last->lets[i]; k++; }
        if (k == 1 && last->answered && !(inv_get(tr, gone)->nw && is_wear)) {
            if (is_wear) wear(tr, gone, 0); else unwear(tr, gone, 0);
            inv_get(tr, gone)->k = K_INFERRED;
        }
    }
    last->on = 1; last->verb = sdup(&tr->A, verb); last->nlets = n; last->f = tr->f; last->answered = 0;
    if (n) memcpy(last->lets, lets, n);
    int over = 0, suit = 0;  /* a listed cloak or unknown piece may cover a suit; that or a suit, a shirt */
    for (int i = 0; i < n; i++) {
        TItem *it = inv_get(tr, lets[i]);
        int slot = it && it->d && it->c == '[' ? armor_slot(tr, it->d->base) : S_ARMOR;
        over |= slot == S_CLOAK || slot == S_ARMOR; suit |= slot == S_BODY;
        if (!it || !it->d || it->c != '[') continue;
        if (!is_wear) {
            if (!armor_worn(it)) { wear(tr, lets[i], 0); inv_get(tr, lets[i])->k = K_INFERRED; }
            continue;
        }
        if (armor_worn(it)) { put_off(tr, it); it = inv_get(tr, lets[i]); }
        if (slot == S_ARMOR) continue;
        EACH(tr, o) if (o != it && o->d && (has_slot(o, slot) || (has_slot(o, S_CLOAK) && (slot == S_BODY || slot == S_SHIRT))
                                            || (has_slot(o, S_BODY) && slot == S_SHIRT))) put_off(tr, o);
    }
    if (is_wear) { worn_not(tr, lets, n); return; }
    uint8_t off[56];
    int noff = 0;
    EACH(tr, o) {
        if (!o->d || o->c != '[' || memchr(lets, o->l, n)) continue;
        int slot = armor_slot(tr, o->d->base);
        if ((slot == S_BODY && over) || ((slot == S_SHIRT || slot == S_ARMOR) && (over || suit))) continue;
        off[noff++] = o->l;
        if (armor_worn(o)) put_off(tr, o);
    }
    worn_not(tr, off, noff);
}

/* a write on prompt comes of a magic marker applied (apply.c doapply, write.c dowrite): the apply's letter, else its only
   candidate that can be one */
static int marker_applied(Tracker *tr) {
    Sel *s = tr->sel;
    if (s && seqc(s->verb, "write on")) return s->pens ? -1 : s->pen;  /* the prompt shown again */
    if (!s || !seqc(s->verb, "use or apply")) return 0;
    if (s->letter) return s->letter;
    int n = 0, h = 0;
    for (int i = 0; i < s->ncands; i++) {
        TItem *c = inv_get(tr, s->cands[i]);
        if (c && c->d && seqc(dn_singular(&tr->T, c->d->base), "magic marker")) { n++; h = s->cands[i]; }
    }
    if (n == 1) resolve_sel_letter(tr, h, sc("write-on"));
    return n == 1 ? h : n > 1 ? -1 : 0;
}

int prompt(Tracker *tr, Msg *m, S t) {
    Cap g, dip;
    if (rx_match(&RX_state_GETOBJ, t, 0, &g)) {
        S verb = rx_group(t, &g, RX_state_GETOBJ__verb), a = rx_group(t, &g, RX_state_GETOBJ__ans);
        uint8_t lets[56];
        int hands, n = expand_letters(rx_group(t, &g, RX_state_GETOBJ__list), lets, &hands), ans = a.p ? a.p[0] : 0;
        tr->getobj = (GetObj){.on = 1, .f = tr->f, .n = tr->n_msgs, .nlets = n, .verb = verb};
        /* another command began: what follows is not taken out of the container last opened */
        if (!seqc(verb, "use or apply") && !seqc(verb, "stash")) tr->container.on = 0;
        memcpy(tr->getobj.lets, lets, n);
        if (rx_match(&RX_state_DIP_VERB, verb, 0, &dip)) {
            /* dodip (potion.c): the object dipped is named in the second prompt; the potion dipped into is the answer
             * to it, never shown */
            S what = rx_group(verb, &dip, 1);
            int obj_l = 0;
            if (tr->sel && seqc(tr->sel->verb, "dip")) obj_l = tr->sel->letter ? tr->sel->letter : resolve_sel(tr, what, sc("dip-prompt"), 0);
            bracket_resync(tr, sc("dip into"), lets, n);
            set_sel(tr, sc("dip into"), lets, n, tr->f, ans);
            tr->sel->has_dip = 1; tr->sel->dip_obj = obj_l; tr->sel->dip_text = what;
            return 1;
        }
        if (startsc(verb, "rub on the stone")) verb = sc("rub on the stone");
        int pen = seqc(verb, "write on") ? marker_applied(tr) : 0;
        if (tr->sel) map_sel_done(tr, tr->sel);
        tr->sel = NULL;
        if (!seqc(verb, "write on")) bracket_resync(tr, verb, lets, n);
        if (seqc(verb, "wear") || seqc(verb, "take off")) check_ac(tr, 1);
        wear_diff(tr, verb, lets, n);
        set_sel(tr, verb, lets, n, tr->f, ans);
        tr->sel->pen = pen > 0 ? pen : 0; tr->sel->pens = pen < 0;
        if (seqc(verb, "wear") || seqc(verb, "take off")) tr->ac_at_prompt = HAS(&tr->stats, K_AC) ? tr->stats.v[K_AC] : NONE;
        return 1;
    }
    if (startsc(t, "What type of object") || startsc(t, "What kind of object")) tr->type_inventory = tr->f;
    if (rx_match(&RX_state_FLOOR_OFFER, t, 0, &g)) {
        tr->floor_offer = (FloorOffer){1, tr->f, rx_group(t, &g, 2), rx_group(t, &g, 1), tr->cur_msg};
        return 1;
    }
    return 0;
}

/* 'There is X here; eat it?' (eat.c floorfood): the answer is not shown; the eat prompt follows a 'n', the meal follows
 * a 'y'; a hider the first bite revealed (mon.c "was hidden under") and its attack speak before the meal's own message */
void floor_answer(Tracker *tr, S t) {
    FloorOffer fo = tr->floor_offer;
    Cap g;
    if (seqc(fo.verb, "eat") && tr->f - fo.f <= 4 && !rx_match(&RX_state_TIN_START, t, 0, &g) && (has(t, " was hidden under ") || has(t, " hiding under ") || startsc(t, "The ")
                                                    || startsc(t, "A ") || startsc(t, "An ") || startsc(t, "It ") || startsc(t, "Wait!"))) return;
    tr->floor_offer.on = 0;
    if (!seqc(fo.verb, "eat")) return;
    if (rx_match(&RX_state_GETOBJ, t, 0, &g) && seqc(rx_group(t, &g, RX_state_GETOBJ__verb), "eat")) return;
    /* a meal may start in silence (eat.c fprefx: a food ration when not hungry), but not without its turn: time moved in
       the answer's frame */
    Name d;
    dn_parse(&tr->T, fo.what, &d);
    S b = d.base.p ? first_word(d.base) : S0;
    int moved = tr->f == fo.f + 1 && tr->f < tr->nscenes && tr->scenes[tr->f].turn > tr->scenes[fo.f].turn
                && !seqc(b, "tin") && !seqc(b, "tins") && !startsc(t, "You resume ");
    if (rx_match(&RX_state_TIN_START, t, 0, &g)) tr->tin = (Tin){.on = 1, .letter = 0, .floor = 1, .f = tr->f};
    else if (moved || rx_match(&RX_state_EAT_START, t, 0, &g)) { tr->conduct[CD_ATE]++; meal_breaks_count(tr, fo.what); }
    else if (!startsc(t, "You resume ")) return;
    if (tr->sel && seqc(tr->sel->verb, "eat")) tr->sel->stale = 1; /* the meal is the floor's now, not the last selection's */
}

/* the food conducts (eat.c eating_conducts, doeat) of a meal begun: what it breaks, by the hunger ledger's classifier */
void meal_breaks_count(Tracker *tr, S what) {
    int br = meal_breaks(&tr->T, what);
    tr->conduct[CD_UNVEGAN] += br > 0;
    tr->conduct[CD_UNVEGETARIAN] += br > 1;
}

/* "Blecch!  Rotten food!" (eat.c rottenfood) is never said of a tin, a fortune cookie, or the corpse of a lichen or a
   lizard, and of a cram ration or a lembas wafer only when cursed */
static int can_rot(Tracker *tr, TItem *it) {
    if (!it->d) return 1;
    S b = dn_singular(&tr->T, it->d->base);
    if (seqc(b, "cram ration") || seqc(b, "lembas wafer")) return !seqc(it->d->buc, "uncursed") && !seqc(it->d->buc, "blessed");
    return !seqc(first_word(b), "tin") && !seqc(b, "fortune cookie") && !seqc(b, "lichen corpse") && !seqc(b, "lizard corpse");
}

/* the conducts of the meal now known, in place of those guessed for it */
static void meal_settle(Tracker *tr, Sel *s, int br) {
    int g = s->meal_guess - 1;
    tr->conduct[CD_UNVEGAN] += (br > 0) - (g > 0);
    tr->conduct[CD_UNVEGETARIAN] += (br > 1) - (g > 1);
    s->meal_pending = s->meal_guess = 0;
}

/* the guess on a meal no line settled, as offsets below and above it (which candidate went is a choice the screen hid) */
static void meal_doubt(const Sel *s, int lo[2], int hi[2]) {
    if (!s->meal_pending || !s->meal_guess) return;
    int g = s->meal_guess - 1;
    lo[0] += (s->meal_lo > 0) - (g > 0); hi[0] += (s->meal_hi > 0) - (g > 0);
    lo[1] += (s->meal_lo > 1) - (g > 1); hi[1] += (s->meal_hi > 1) - (g > 1);
}
static void meal_unsettled(Tracker *tr, Sel *s) { meal_doubt(s, tr->meal_slo, tr->meal_shi); }

static S meal_text(TItem *it) { return it->t.p && it->t.n ? it->t : it->d ? it->d->base : (S){0}; }

/* an eat answered: its conducts once the item is known (now, or when the selection resolves). The letter never shown
   ("Blecch!  Rotten food!"): what most candidates of the prompt would break, until a list tells which went (meal_gone) */
void meal_counted(Tracker *tr, Sel *s) {
    TItem *it = s->letter ? inv_get(tr, s->letter) : NULL;
    if (!it && s->has_removed && s->removed && s->removed->l == s->letter) it = s->removed; /* already eaten up */
    if (!s->meal_pending) return;
    if (it) { meal_settle(tr, s, meal_breaks(&tr->T, meal_text(it))); return; }
    if (s->meal_guess) return;
    int n[3] = {0}, p[3] = {0}, k = 0;
    for (int i = 0; i < s->ncands; i++) {
        TItem *c = inv_get(tr, s->cands[i]);
        if (!c || (s->rotten && !can_rot(tr, c))) continue;
        int q = c->q == NONE || c->q < 1 ? 1 : (int) c->q, b = meal_breaks(&tr->T, meal_text(c)); /* each object as likely */
        n[b] += q; k += q;
        if (c->d && c->d->partly_eaten) p[b] += q;
    }
    if (!k) return;
    int br = n[2] >= n[1] && n[2] >= n[0] ? 2 : n[1] >= n[0] ? 1 : 0;
    if (n[br] == k) { meal_settle(tr, s, br); return; }
    meal_settle(tr, s, br);
    s->meal_pending = 1; s->meal_guess = br + 1;
    s->meal_part = p[0] + p[1] + p[2] ? (p[2] >= p[1] && p[2] >= p[0] ? 2 : p[1] >= p[0] ? 1 : 0) + 1 : 0;
    s->meal_lo = n[0] ? 0 : n[1] ? 1 : 2; s->meal_hi = n[2] ? 2 : n[1] ? 1 : 0;
    if (tr->nmeals == 4) { meal_unsettled(tr, tr->meals[0]); memmove(tr->meals, tr->meals + 1, 3 * sizeof *tr->meals), tr->nmeals--; }
    tr->meals[tr->nmeals++] = s;
}

void meal_bounds(Tracker *tr, int lo[2], int hi[2]) {
    for (int c = 0; c < 2; c++) lo[c] = tr->meal_slo[c], hi[c] = tr->meal_shi[c];
    for (int i = 0; i < tr->nmeals; i++) meal_doubt(tr->meals[i], lo, hi);
}

/* a message names the meal ("You stop eating the food ration.", eat.c): eating_conducts counts by the object eaten */
void meal_named(Tracker *tr, Sel *s, S what) {
    if (!s || !s->meal_pending || !what.p || !what.n) return;
    Name d;
    dn_parse(&tr->T, what, &d);
    const Obj *o = d.base.p && d.base.n ? dn_obj_lookup(&tr->T, d.base) : NULL;
    if ((o && o->cls == '%') || has(what, " corpse") || has(what, "glob of ")) meal_settle(tr, s, meal_breaks(&tr->T, what));
}

/* the whole pack listed and no candidate of an unsettled meal changed: the meal was of one partly eaten already (eat.c
   touchfood marks or splits off any other) */
static void meals_listed(Tracker *tr) {
    for (int i = 0; i < tr->nmeals; i++) {
        Sel *s = tr->meals[i];
        if (s->meal_pending && s->meal_part) meal_settle(tr, s, s->meal_part - 1);
        else meal_unsettled(tr, s);
    }
    tr->nmeals = 0;
}

/* a meal whose item was never shown, and a later list with one of its candidates gone or one fewer: that one was eaten */
void meal_gone(Tracker *tr, TItem *it) {
    for (int i = 0; i < tr->nmeals; i++) {
        Sel *s = tr->meals[i];
        if (!s->meal_pending || !memchr(s->cands, it->l, s->ncands) || (s->rotten && !can_rot(tr, it))) continue;
        meal_settle(tr, s, meal_breaks(&tr->T, meal_text(it)));
        return;
    }
}

/* zap.c weffects: a wand of polymorph's beam changes the objects in its path (bhitpile, bhito: u.uconduct.polypiles), which no
   message tells and the map shows only on top: a zap of a wand that may be one leaves the count open */
static int may_poly(Tracker *tr, TItem *it) {
    if (!it || it->c != '/') return 0;
    S b = it->d ? dn_singular(&tr->T, it->d->base) : (S){0};
    if (startsc(b, "wand of ")) return seqc(b, "wand of polymorph");
    for (int i = 0; i < tr->disco.n; i++) if (seqc(tr->disco.v[i].name, "wand of polymorph")) return 0;
    return 1;
}
static void poly_zap(Tracker *tr, Sel *s) {
    int any = s->letter ? may_poly(tr, inv_get(tr, s->letter)) : 0;
    for (int i = 0; !s->letter && i < s->ncands && !any; i++) any = may_poly(tr, inv_get(tr, s->cands[i]));
    if (any) tr->cd_open |= 1u << CD_POLYPILES;
}

static int missile(Tracker *tr, TItem *it) {
    Cap c;
    return it->d && rx_search(&RX_state_MISSILE, dn_singular(&tr->T, it->d->base), 0, &c);
}

/* engrave.c doengrave: these stop the engraving before the wand is zapped */
static int engrave_stops(S t) {
    return startsc(t, "You have no free ") || startsc(t, "You tickle ") || startsc(t, "You make a motion towards the altar")
        || seqc(t, "You disturb the undead!");
}

void after_answer(Tracker *tr, Msg *m) {
    Sel *s = tr->sel;
    Cap c;
    if (seqc(s->verb, "drink")) use_selected(tr, sc("quaff"), 1, "drink");
    else if (seqc(s->verb, "zap")) {
        /* a cancelled prompt prints nothing: the zap is real once a direction is asked, or a wand needing none acts (any
           message but "Nothing happens.", a last charge wrested, a backfire or the prompt shown again, zap.c dozap) */
        TItem *it = s->letter ? inv_get(tr, s->letter) : NULL;
        int acted = !seqc(m->text, "Nothing happens.") && !startsc(m->text, "You wrest ") && !endsc(m->text, " suddenly explodes!")
            && !rx_match(&RX_state_GETOBJ, m->text, 0, &c);
        if (seqc(m->text, "In what direction?")) { spend_charge(tr, s, 0); poly_zap(tr, s); }
        else if (acted && (!it || nodir_wand(tr, it))) spend_charge(tr, s, !it);
    } else if (seqc(s->verb, "use or apply")) {
        if (seqc(m->text, "In what direction?")) spend_charge(tr, s, 0); /* a camera or horn with its charges shown (apply.c) */
    } else if (seqc(s->verb, "write with")) {
        if (seqc(s->how, "single")) s->letter = 0;  /* engrave.c styluses: the fingers ('-') are offered too */
        if (!engrave_stops(m->text)) spend_charge(tr, s, 0);
    }
    else if (seqc(s->verb, "eat")) {
        if (rx_match(&RX_state_TIN_START, m->text, 0, &c)) {
            /* a tin is used up only once opened and eaten or discarded (eat.c consume_tin use_up_tin) */
            Tin tn = {.on = 1, .f = tr->f};
            for (int i = 0; i < s->ncands; i++) {
                TItem *it = inv_get(tr, s->cands[i]);
                S b = it && it->d ? first_word(it->d->base) : S0;
                if (it && (seqc(b, "tin") || seqc(b, "tins"))) tn.cands[tn.ncands++] = s->cands[i];
            }
            tn.letter = s->letter && memchr(tn.cands, s->letter, tn.ncands) ? s->letter : tn.ncands == 1 ? tn.cands[0] : 0;
            tr->tin = tn;
            return;
        }
        if (!startsc(m->text, "You resume ")) { tr->conduct[CD_ATE]++; s->meal_pending = 1; }  /* a resumed meal ("...the last bite of your meal") is not counted again (eat.c doeat) */
        s->rotten = startsc(m->text, "Blecch!  Rotten ");
        if (s->meal_pending && !s->letter) { /* eat.c fprefx: the first bite's words for some foods, whichever item it was */
            static const char *const BITES[][2] = {
                {"Ugh.  Rotten egg.", "egg"}, {"This food really hits the spot", "food ration"}, {"This satiates your ", "food ration"},
                {"This tripe ration is surprisingly good", "tripe ration"}, {"Mmm, tripe", "tripe ration"}, {"Yak - dog food", "tripe ration"},
                {"A little goes a long way", "lembas wafer"}, {"!#?&* elf kibble", "lembas wafer"}, {"Core dumped.", "apple"}};
            for (int i = 0; i < (int)(sizeof BITES / sizeof *BITES); i++) {
                if (!startsc(m->text, BITES[i][0]) && !(i == 8 && endsc(m->text, " -- core dumped."))) continue;
                tr->whole_bite = tr->f;
                if (tr->sel == s && !resolve_sel(tr, sc(BITES[i][1]), sc("eat-name"), 1) && i == 8) resolve_sel(tr, sc("pear"), sc("eat-name"), 1);
                if (s->meal_pending) meal_settle(tr, s, meal_breaks(&tr->T, sc(BITES[i][1])));
                break;
            }
        }
        meal_counted(tr, s); /* before the item is used up */
        use_selected(tr, sc("eat"), 1, "eat");
        TItem *fc = s->letter ? inv_get(tr, s->letter) : NULL;
        if (fc && fc->d && seqc(dn_singular(&tr->T, fc->d->base), "fortune cookie")) tr->conduct[CD_LITERATE]++; /* eat.c: its fortune is read */
    } else if (seqc(s->verb, "sacrifice")) {
        tr->conduct[CD_GNOSTIC]++; /* pray.c dosacrifice: a corpse offered counts whatever comes of it */
    } else if (seqc(s->verb, "throw")) {
        if (!s->letter) {
            uint8_t c1[56], m2[56];
            int n1 = 0, n2 = 0;
            for (int i = 0; i < s->ncands; i++) if (s->cands[i] != '$') c1[n1++] = s->cands[i];
            if (n1 == 1) { s->letter = c1[0]; s->how = sc("single-nongold"); }
            else {
                for (int i = 0; i < n1; i++) { TItem *it = inv_get(tr, c1[i]); if (it && missile(tr, it)) m2[n2++] = c1[i]; }
                if (n2 == 1) { s->letter = m2[0]; s->how = sc("missile-type"); }
            }
        }
        use_selected(tr, sc("throw"), 1, "throw");
    } else if (seqc(s->verb, "wear")) { memcpy(s->wear_cands, s->cands, s->ncands); s->nwear = s->ncands; }
}

/* the opened tin is used up (eat.c use_up_tin); eaten breaks the food conduct (eating_conducts) */
void tin_done(Tracker *tr, int eaten, S x) {
    Tin tn = tr->tin;
    tr->tin.on = 0;
    if (eaten) {
        tr->conduct[CD_ATE]++;
        /* eat.c consume_tin "You consume that <how> <monster>." (spinach: "This makes you feel like..."): the meat's monster,
           the last words that name one, as "<monster> meat" for the classifier */
        if (startsc(x, "You consume ")) {
            S w = sub(x, 12, x.n > 12 && x.p[x.n - 1] == '.' ? x.n - 1 : x.n);
            for (int k = 0; k < w.n; k++)
                if (k == 0 || w.p[k - 1] == ' ') {
                    S cand = sub(w, k, w.n);
                    if (meal_breaks(&tr->T, scat(&tr->T, cand, sc(" meat"))) != 2 || !memchr(cand.p, ' ', cand.n)) { meal_breaks_count(tr, scat(&tr->T, cand, sc(" meat"))); break; }
                }
        }
    }
    if (!tn.on || tn.floor) return;
    if (tn.letter) tr_remove(tr, tn.letter, sc("tin"), 1);
    else {
        int ev = doubt_new(tr, DB_USE, 1, 0);
        for (int i = 0; i < tn.ncands; i++) { TItem *it = inv_get(tr, tn.cands[i]); if (it) { may_lose(it, 1); doubt_tag(it, ev); } }
        changed(tr);
    }
}

/* for the tests (tracker/binding.py): the letters a prompt offers, as JSON [letters, hands too] */
const char *ct_expand_letters(const uint8_t *text, int n, int64_t *len) {
    static Buf b;
    uint8_t out[256];
    int hands = 0, k = expand_letters((S){text, n}, out, &hands);
    b.n = 0;
    bs(&b, "[\"");
    for (int i = 0; i < k; i++) { char c = (char)out[i]; bput(&b, &c, 1); }
    bs(&b, hands ? "\",true]" : "\",false]");
    *len = b.n;
    return b.p;
}
