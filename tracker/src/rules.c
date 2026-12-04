/* Message rules: what each line the game prints does to the inventory. The table at the end
 * (rules_tab.h, generated from HANDLERS) maps a message's first word to the patterns tried in order. */
#include "track.h"

typedef void Handler(Tracker *tr, S t, Cap *mm, Msg *m);
#define H(name) static void name(Tracker *tr, S t, Cap *mm, Msg *m)
#define G(i) rx_group(t, mm, i)

static int in_list(S s, const char *const *v) { for (; *v; v++) if (seqc(s, *v)) return 1; return 0; }
static int64_t quan1(const Name *d) { return d->quan == NONE ? 1 : d->quan; }
static int64_t quan_known(const Name *d) { return d->quan_vague ? NONE : quan1(d); }
static int base_eq(Tracker *tr, const Name *a, const Name *b) {
    BaseKey x = dn_base_key(&tr->T, a), y = dn_base_key(&tr->T, b);
    return dn_base_key_eq(&x, &y);
}
static int key_eq(Tracker *tr, const Name *a, const Name *b) {
    Key x = dn_key(&tr->T, a), y = dn_key(&tr->T, b);
    return dn_key_eq(&x, &y);
}
static void unmatched(Tracker *tr, S text) { log_ev(tr, "remove_unmatched", "text", text); }
/* '12 gold pieces' */
static int gold_count(S s) {
    int i = 0;
    while (i < s.n && s.p[i] >= '0' && s.p[i] <= '9') i++;
    return i && (seqc(sub(s, i, s.n), " gold piece") || seqc(sub(s, i, s.n), " gold pieces"));
}
static Msg *msg_at(Tracker *tr, Msg *m, int d) {
    if (m != tr->cur_msg || tr->cur_i < 0 || !tr->msgs) return NULL;
    int j = tr->cur_i + d;
    return j >= 0 && j < tr->nmsgs ? tr->msgs[j] : NULL;
}

/* ---------------------------------------------------------------- inventory lines */

/* the potion dipped into is used up (potion.c dodip 'poof'); can_be(item) narrows the candidates */
static int dip_used(Tracker *tr, int (*can_be)(Tracker *, TItem *, const char *), const char *arg, const char *name) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "dip into") || s->dip_used) return 0;
    s->dip_used = 1;
    int l = s->letter;
    if (!l) {
        int n = 0, h = 0;
        for (int i = 0; i < s->ncands; i++) { TItem *c = inv_get(tr, s->cands[i]); if (c && can_be(tr, c, arg)) { h = s->cands[i]; n++; } }
        if (n == 1) { l = h; resolve_sel_letter(tr, l, sc("dip-outcome")); }
    }
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (name && it && it->d) learn_type(tr, it->d->base, sc(name), sc("dip"));
    use_selected(tr, sc("dip"), 1, "dip into");
    return l;
}
static int can_any(Tracker *tr, TItem *c, const char *arg) { return 1; }
static int can_be_type(Tracker *tr, TItem *c, const char *name) {
    const Obj *ts[64];
    if (!c->d) return 1;
    int n = dn_types_for(&tr->T, c->d->base, ts, 64);
    for (int i = 0; i < n && i < 64; i++) if (!strcmp(ts[i]->name, name)) return 1;
    return 0;
}

/* ')' (doprwep) and 'x' (doswapweapon) print the wielded and the alternate weapon stacks together; a lone pick-up
 * merging into a wielded stack prints only the count picked up */
static int class_header(S t) {  /* invent.c names[]: a perm_invent header the message line picked up, not a message */
    static const char *const N[] = {"Coins", "Amulets", "Weapons", "Armor", "Rings", "Tools", "Comestibles", "Potions", "Scrolls",
        "Spellbooks", "Wands", "Gems/Stones", "Boulders/Statues", "Iron balls", "Chains", NULL};
    return in_list(t, N);
}
static int weapon_pair(Tracker *tr, Msg *m, TItem *it) {
    static const char *const EMPTY[] = {"You are empty handed.", "You are now empty handed.", "You have no secondary weapon readied.", NULL};
    if (!has_slot(it, W_WEAPON) && !has_slot(it, W_SWAPWEAPON)) return 0;
    for (int d = -1; d <= 1; d += 2) {
        Msg *o = msg_at(tr, m, d);
        if (o && class_header(o->text)) o = msg_at(tr, m, 2 * d);
        Cap c;
        if (!o || o->f - m->f > 1 || m->f - o->f > 1) continue;
        if (rx_search(&RX_state_WEPSFX, o->text, 0, &c) && (o->text.n ? o->text.p[0] : -1) != (m->text.n ? m->text.p[0] : -1) && seqc(sub(o->text, 1, 4), " - ")) return 1;
        if (in_list(o->text, EMPTY)) return 1;
    }
    return 0;
}

/* #adjust (invent.c doorganize): the line shows the stack now at l; the source letter is not shown. Moving: the stack
 * left its letter; Swapping: the stack at l went to the source letter; Splitting: the source keeps the rest (an
 * incompatible stack at l is bumped and printed next with 'Moving:'); Splitting and merging: part of the source joined
 * the stack at l; Collecting / Merging: l itself, compatible stacks merged into it */
static int adj_match(Tracker *tr, int c, TItem *it, int exact) {
    TItem *o = inv_get(tr, c);
    if (!o || !o->d || !it->d) return 0;
    return exact ? key_eq(tr, o->d, it->d) : base_eq(tr, o->d, it->d);
}
static void adjust(Tracker *tr, S prefix, int l, TItem *it, Msg *m) {
    TItem *old = inv_get(tr, l);
    int64_t n = it->q == NONE || !it->q ? 1 : it->q, oq = old && old->q != NONE ? old->q : 0, bumped = tr->adjust_bumped;
    int moving = seqc(prefix, "Moving:"), swapping = seqc(prefix, "Swapping:"), splitting = seqc(prefix, "Splitting:"),
        splitmerge = seqc(prefix, "Splitting and merging:"), src = 0, no = 0;
    tr->adjust_bumped = NONE;
    if (moving && bumped != NONE && tr->f - bumped <= 1) { set_item(tr, it, sc("adjust")); return; }  /* the stack the split bumped */
    uint8_t others[54];
    EACH(tr, o) if (o->l != l && o->l != '$') others[no++] = o->l;
    for (int exact = 1; exact >= 0; exact--) {
        int nh = 0, h = 0, neq = 0, heq = 0;
        for (int i = 0; i < no; i++) {
            int c = others[i];
            if (!adj_match(tr, c, it, exact)) continue;
            int64_t q = inv_get(tr, c)->q, q0 = q == NONE ? 0 : q;
            if (moving || swapping) { nh++; h = h ? h : c; if (q == n) { neq++; heq = heq ? heq : c; } }
            else if ((splitting && q0 > n) || (splitmerge && q0 > n - oq)) { nh++; h = h ? h : c; }
        }
        if (neq) { nh = neq; h = heq; }
        if (nh == 1) src = h;
        if (nh) break;
    }
    if (moving && src) { tr_remove(tr, src, sc("adjust-move"), NONE); tr->recent_removed[letord(src)] = NULL; }
    else if (swapping && src && old) {
        TItem *s = inv_get(tr, src);
        if (s->in && !it->in) { it->in = s->in; it->in_partial = s->in_partial; it->cid = s->cid; }  /* a container keeps its contents */
        TItem *o = copy_item(tr, old);
        o->l = src; o->why = sc("adjust-swap");
        inv_put(tr, o);
    } else if (swapping && old) old->ul = 1;  /* the displaced stack went to the source letter, which is not known */
    else if (splitting && src) {
        set_quan(tr, inv_get(tr, src), inv_get(tr, src)->q - n);
        if (old) tr->adjust_bumped = tr->f;
    } else if (splitmerge && src) set_quan(tr, inv_get(tr, src), inv_get(tr, src)->q - (n - oq));
    else if (seqc(prefix, "Merging:"))
        for (int i = 0; i < no; i++)
            if (adj_match(tr, others[i], it, 1)) { tr_remove(tr, others[i], sc("adjust-merge"), NONE); tr->recent_removed[letord(others[i])] = NULL; }
    set_item(tr, it, sc("adjust"));
}

/* a projectile that may break when it hits (dothrow.c thitmonst: a launcher's or dart's skill, not magic) */
static int breaks(Tracker *tr, TItem *it) {
    const Obj *o = it->d ? dn_obj_lookup(&tr->T, it->d->base) : NULL;
    return o && o->skill < 0 && o->skill > -26 && !o->magic;
}

/* a thrown object picked back up returns to the stack it left (invent.c addinv, mergable). It lies within a dozen squares
 * (dothrow.c throwit: range), so of the last 20 turns' throws that may have left this letter: first those charged to it
 * whose objects surely lie there (dothrow.c thitmonst: one that hits may break; one that misses, or flies on past a
 * kill, does not), then those a line named and a guess charged to a like stack, then the rest, newest first */
static void toss_back(Tracker *tr, int l, TItem *it) {
    TItem *o = inv_get(tr, l);
    int brk = breaks(tr, it);
    int64_t k = it->q == NONE ? 1 : it->q;
    tr->back_f[letord(l)] = tr->f;
    for (int pass = 0; pass < 3; pass++)
        for (int i = tr->ntoss - 1; i >= 0 && k > 0; i--) {
            Toss *t = &tr->toss[i];
            int64_t b = pass || !brk ? t->out : t->out - t->hit - (t->hit + t->miss < t->n);
            if (b <= 0 || tr->turn - t->turn > 20 || !memchr(t->cands, l, t->ncands)) continue;
            if (pass == 0 ? t->letter != l : pass == 1 && (!t->named || t->letter == l)) continue;
            if (t->letter != l) {
                if (!o || !o->d || !base_eq(tr, o->d, it->d)) continue;
                toss_charge(tr, t, l, sc("picked-back"));
            }
            t->cands[0] = l; t->ncands = 1;
            if (b > k) b = k;
            t->out -= b; k -= b;
        }
}

/* pickup.c lift_object asks before an object takes the load past the hero's level and pickup_burden's, never before a
   loadstone; pickup_object prefixes the line exactly when Burdened. A lone gray stone whose line shows the load rising
   with no question, once a question showed pickup_burden below that level, is a loadstone */
static int lifted_load(Tracker *tr, Msg *m, TItem *it, int pre, S text) {
    static const char *const LIFT = "You have a little trouble lifting";
    Msg *p = msg_at(tr, m, -1);
    if (p && has(p->text, "Continue?") && startsc(p->text, LIFT)) {
        tr->pb1 = 1;
        if (pre && sfind(p->text, text, 0) == (int) strlen(LIFT) + 1) tr->pb0 = 1;  /* this object's question, answered into Burdened */
    }
    if (!it->d || !seqc(dn_singular(&tr->T, it->d->base), "gray stone") || quan1(it->d) != 1 || it->d->called.n || it->d->named.n) return 0;
    Cap c;
    int line = p && rx_match(&RX_state_PRINV, p->text, 0, &c), same = line && p->turn == m->turn && (p->more || p->f == m->f);
    S pp = same ? rx_group(p->text, &c, RX_state_PRINV__prefix) : S0;
    if ((line && !same) || (same && pp.n && !seqc(pp, LIFT))) return 0;
    if (pre) return tr->pb0 && (same ? !pp.n : !(p && has(p->text, "Continue?")) && !tr->stats.enc);  /* unburdened before: the pick-up's line before, or the status */
    return same && pp.n && tr->pb1;
}

/* the items a container command takes out are listed within the turn it takes (pickup.c out_container; the status
 * line may show the next turn by the frame they are seen in); a line later, such as gold picked up walking on, is not
 * one of them */
static int same_turn(Tracker *tr) { return tr->turn < 0 || tr->container.turn < 0 || tr->turn <= tr->container.turn + 1; }

H(h_prinv) {
    static const char *const ADJUST[] = {"Moving:", "Splitting:", "Merging:", "Swapping:", "Splitting and merging:", "Collecting", NULL};
    static const char *const DISPLAY_VERBS[] = {"wield", "ready", "put on", "adjust", "identify", "rub", "call", "name", NULL};
    S prefix = G(RX_state_PRINV__prefix), text = G(RX_state_PRINV__item);
    int l = G(RX_state_PRINV__letter).p[0], pre = prefix.p && prefix.n;
    if (l == '$') {  /* gold taken out prints its line too (pickup.c out_container); the status line counts the purse */
        CtxCont *cc = &tr->container;
        Name gd;
        dn_parse(&tr->T, text, &gd);
        if (cc->on && cc->c.kind && tr->f - cc->f <= 6 && same_turn(tr) && (!pre || has(prefix, "removing")) && contents_remove(tr, cc->c, &gd)) {
            cc->f = tr->f;
            loot_mark(tr, 0, &gd, m);
        }
        return;
    }
    TItem *it = mk_item(tr, l, text, K_LINE, 0, 0, NONE);
    Sel *s = tr->sel;
    if (pre && in_list(prefix, ADJUST)) { adjust(tr, prefix, l, it, m); return; }
    if (!pre || seqc(prefix, "You have a little trouble lifting")) it->load = lifted_load(tr, m, it, pre, text);
    if (!pre) toss_back(tr, l, it);
    TItem *old = inv_get(tr, l);
    if (s && seqc(s->verb, "dip into") && s->n_after <= 3 && !pre && (!s->dip_obj || s->dip_obj == l) && old && old->d &&
        !base_eq(tr, old->d, it->d)) {
        /* dipped into polymorph (potion.c:1986-1987): the object changed type, the potion is used up and known */
        set_item(tr, it, sc("poly-dip"));
        dip_used(tr, can_be_type, "polymorph", "potion of polymorph");
        return;
    }
    CtxCont *cc = &tr->container;
    int identifying = tr->identify != NONE && tr->f - tr->identify <= 3;
    /* invent.c identify_pack: a scroll that covers every unidentified object asks nothing, identify prints each right after the read */
    if (!identifying && !pre && old && old->q == it->q && tr->cur_i > 0) {
        Msg *p = tr->msgs[tr->cur_i - 1];
        Cap c;
        identifying = (p->f == m->f || (p->more && m->f - p->f <= 2)) &&
            (rx_match(&RX_state_HANDLERS_64_0_0, p->text, 0, &c) || rx_match(&RX_state_HANDLERS_68_1_0, p->text, 0, &c));
    }
    /* a take-out prints a prefix when it burdens the hero (pickup.c out_container) */
    if (cc->on && cc->c.kind && tr->f - cc->f <= 6 && same_turn(tr) && (!pre || has(prefix, "removing")) && !identifying &&
        contents_remove(tr, cc->c, it->d)) {
        cc->f = tr->f;  /* the next item taken out prints a few frames on */
        loot_mark(tr, 0, it->d, m);
    }
    int by_prompt = s && in_list(s->verb, DISPLAY_VERBS) && s->n_after <= 2 && !s->displayed;
    int display = seqc(prefix, "You ready:") || by_prompt || identifying || weapon_pair(tr, m, it);
    if (by_prompt) {
        s->displayed = 1;
        if (!s->letter) { s->letter = l; s->how = sc("prinv"); }
    }
    if (old && old->d && it->d && !display && !base_eq(tr, old->d, it->d)) meal_gone(tr, old); /* its letter was free */
    const Obj *ot = it->d ? dn_obj_lookup(&tr->T, it->d->base) : NULL;
    int merges = ot ? ot->merge : !(it->c && strchr("=\"/[+", it->c));  /* invent.c mergable: objects.c oc_merge; rings, amulets, wands, armor, books never */
    if (old && old->d && !display && merges && key_eq(tr, old->d, it->d)) {
        if (has_slot(it, W_WEAPON)) ;  /* a pick-up merged into the wielded stack prints no suffix (objnam.c:1186): this shows the stack */
        else if (old->q != NONE) {
            if (!it->nw && old->nw) {
                /* pick-up merged into a worn/wielded stack prints no suffix (objnam.c mrg_to_wielded) */
                Name *c = dn_copy(&tr->A, old->d);
                it->d->sfx = c->sfx; it->d->nsfx = c->nsfx; it->d->worn = c->worn; it->d->nworn = c->nworn; it->d->has_worn = 1;
                memcpy(it->w, old->w, sizeof it->w); it->nw = old->nw;
            }
            /* quiver and alternate-weapon suffixes are printed on a merge (objnam.c:1207, 1213; addinv merges into the
             * quiver first, invent.c:908): the line shows the count picked up */
            set_quan(tr, it, old->q + it->q);
            it->k = K_LINEP;
            it->u = old->u; it->ul = old->ul; it->ub = old->ub; it->ut = old->ut; it->ue = old->ue; it->ur = old->ur;  /* the merged stack keeps the doubts */
            it->qdn = old->qdn; it->qup = old->qup;
            for (int g = 0; g < old->nug; g++) doubt_tag(it, old->ug[g]);
        }
    }
    tr->shown = display;
    set_item(tr, it, sc(identifying ? "prinv-identify" : "prinv"));
    tr->shown = 0;
    if (identifying) tr->identify = tr->f;
}

/* ---------------------------------------------------------------- losing items */

/* the letter a message's object most likely is: a stack whose count equals the message's (theft takes a whole stack,
 * steal.c:467), not worn armor or accessories when dropping or putting away (do.c canletgo), then the open selection */
static int worn_only(const TItem *it) {
    for (int i = 0; i < it->nw; i++)
        if (it->w[i] != W_WEAPON && it->w[i] != W_SWAPWEAPON && it->w[i] != W_QUIVER && it->w[i] != W_WORN && it->w[i] != W_BALL) return 1;
    return 0;
}
static int rank(Tracker *tr, const uint8_t *hits, int n, const Name *d, int whole, int worn_ok) {
    uint8_t a[56], b[56];
    int na = 0, nb = 0;
    if (n <= 1) return n ? hits[0] : 0;
    if (!worn_ok) for (int i = 0; i < n; i++) if (!worn_only(inv_get(tr, hits[i]))) a[na++] = hits[i];
    if (!na) { memcpy(a, hits, n); na = n; }
    int64_t q = quan_known(d);
    if (q != NONE) {
        for (int i = 0; i < na; i++) if (inv_get(tr, a[i])->q == q) b[nb++] = a[i];
        if (!nb && whole) for (int i = 0; i < na; i++) if (inv_get(tr, a[i])->q == NONE) b[nb++] = a[i];
    }
    return nb ? pick(tr, b, nb) : pick(tr, a, na);
}

static void drop(Tracker *tr, S text) {
    uint8_t hits[56];
    Name d;
    if (has(text, "gold pieces") || endsc(text, " gold piece")) return;
    int n = find(tr, text, tr->drop_sel, tr->ndrop_sel, 1, 0, hits, &d);
    if (!n && tr->ndrop_sel > 0) n = find(tr, text, NULL, 0, 1, 0, hits, &d);
    int l = rank(tr, hits, n, &d, 0, 0);
    if (!l) { unmatched(tr, text); return; }
    /* a worn piece cannot be dropped (do.c canletgo): an open wear put on a candidate other than the one named, or than
     * whichever of its candidates the message can be */
    uint8_t c = l;
    int sure = n == 1;
    for (AcWatch *w = tr->worn_open; w < tr->worn_open + 4 && !sure; w++) {
        int in = 0;
        for (int i = 0; i < n; i++) in += memchr(w->cands, hits[i], w->ncands) != NULL;
        sure = in == n;
    }
    if (sure) worn_not(tr, &c, 1);
    tr_remove(tr, l, sc("drop"), quan_known(&d));
    if (tr->sel && seqc(tr->sel->verb, "drop") && !tr->sel->letter) tr->sel->letter = l;
}
H(h_drop) { drop(tr, G(1)); }

H(h_altar) {
    Msg *p = msg_at(tr, m, -1);
    if (!has(G(1), "gold piece")) tr->conduct[CD_GNOSTIC]++; /* do.c doaltarobj: every object but coins dropped on an altar */
    if (p && tr->cur_i > 0 && seq(p->text, scat3(&tr->T, sc("You drop "), G(1), sc(".")))) return;  /* dropped while levitating over the altar: 'You drop' (do.c:648) already removed it */
    drop(tr, G(1));
}

/* sight back: items picked up blind learn their appearance silently (invent.c learn_unseen_invent) */
H(h_sight_back) {
    static const char *const BARE[] = {"potion", "scroll", "wand", "ring", "spellbook", "amulet", "gem", "stone", NULL};
    EACH(tr, it) if (it->d && in_list(dn_singular(&tr->T, it->d->base), BARE)) { it->ut = 1; changed(tr); }
}

/* #name an object (do_name.c do_oname): the typed name; naming an elven dagger Sting makes the artifact */
H(h_name_one) {
    if (!m->typed) return;
    S name = strip(G(2));
    Sel *s = tr->sel;
    int l = 0;
    if (s && seqc(s->verb, "name")) l = s->letter ? s->letter : resolve_sel(tr, G(1), sc("name-prompt"), 1);
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (it && it->d && name.n) {
        it->d->named = sdup(&tr->A, name);
        it->t = dn_render(&tr->A, it->d, 1);
        it->k = K_MSG;
        changed(tr);
    }
}

/* a shopkeeper takes the pack of a hero who dies or digs out of the shop (shk.c:4030): everything not worn */
H(h_shk_grab) {
    uint8_t order[54];
    int no = tr->inv.n;
    memcpy(order, tr->inv.order, no);
    for (int i = 0; i < no; i++) {
        TItem *it = inv_get(tr, order[i]);
        int worn = 0;
        for (int k = 0; k < it->nw; k++) worn |= it->w[k] != W_SWAPWEAPON && it->w[k] != W_QUIVER;
        if (order[i] != '$' && !worn) tr_remove(tr, order[i], sc("shk-grab"), NONE);
    }
}

/* the word gold, not a gold ring, amulet, wand or bracelet */
static int says_gold(S t) {
    static const char *const NOT[] = {"ring", "amulet", "wand", "bracelet"};
    int any = 0;
    for (int i = sfind(t, sc("gold"), 0); i >= 0; i = sfind(t, sc("gold"), i + 1)) {
        if ((i && IS_WORD[(uint8_t)t.p[i - 1]]) || (i + 4 < t.n && IS_WORD[(uint8_t)t.p[i + 4]])) continue;
        any = 1;
        for (int k = 0; k < 4; k++) if (startsc(sub(t, i + 4, t.n), " ") && startsc(sub(t, i + 5, t.n), NOT[k])) return 0;
    }
    return any;
}

H(h_stolen) {
    S text = G(2);
    uint8_t hits[56];
    Name d;
    if (says_gold(text)) return;
    int n = find(tr, text, NULL, 0, 1, 0, hits, &d), l = rank(tr, hits, n, &d, 1, 1);
    if (!l) { unmatched(tr, text); return; }
    tr_remove(tr, l, sc("stolen"), quan1(&d));
}

/* ---------------------------------------------------------------- containers */

/* the put-in message names its container (pickup.c in_container: the(xname(current_container))): an open menu's
 * container unless the names differ, as when the menu that opened another went unseen */
static int names_ctx(Tracker *tr, CRef c, S text) {
    int mine;
    Name d;
    dn_parse(&tr->T, drop_the(text, &mine), &d);
    BaseKey k = dn_base_key(&tr->T, &d), x;
    if (c.kind == 2) x = c.k;
    else if (c.kind == 1 && inv_get(tr, c.l) && inv_get(tr, c.l)->d) x = dn_base_key(&tr->T, inv_get(tr, c.l)->d);
    else return 1;
    if (dn_base_key_eq(&k, &x)) return 1;
    /* an unidentified bag may since have been named by its type */
    BaseKey k2 = k, x2 = x;
    k2.base = x2.base = sc("bag");
    return (seqc(k.base, "bag") || seqc(x.base, "bag")) && dn_base_key_eq(&k2, &x2);
}

/* of several carried containers of the message's name, none the open menu's: the one put in is not it, and alike ones
 * with nothing kept inside are one as good as another */
static CRef alike_container(Tracker *tr, S text, int excl) {
    int mine, n = 0, l = 0;
    Name d;
    dn_parse(&tr->T, drop_the(text, &mine), &d);
    BaseKey k = dn_base_key(&tr->T, &d);
    EACH(tr, it) {
        if (it->l == excl || !it->d || !is_container(tr, it->d->base)) continue;
        BaseKey x = dn_base_key(&tr->T, it->d);
        if (!dn_base_key_eq(&k, &x)) continue;
        if (it->in && it->in->n) return (CRef){0};
        if (!l) l = it->l;
        n++;
    }
    return n ? (CRef){1, l, {{0}}} : (CRef){0};
}

H(h_put_in) {
    S text = G(1);
    CtxCont *cc = &tr->container;
    CRef c;
    Cont o;
    if (cc->on && 0 <= tr->f - cc->f && tr->f - cc->f <= 10 && names_ctx(tr, cc->c, G(2))) {
        c = cc->c;       /* the container whose menu is open (one on the floor that was carried before has a kept list) */
        cc->f = tr->f;   /* the next item put in prints a few frames on */
    } else {
        int l = container_letter(tr, G(2), -1);
        c = l ? (CRef){1, l, {{0}}} : (CRef){0};
    }
    int later = !c.kind;
    if (c.kind && cont(tr, c, &o)) contents_add(tr, c, text);
    Name pd;
    dn_parse(&tr->T, text, &pd);
    loot_mark(tr, 1, &pd, m);
    if (gold_count(text)) {
        if (later && (c = alike_container(tr, G(2), 0)).kind && cont(tr, c, &o)) contents_add(tr, c, text);
        return;
    }
    uint8_t hits[56], hs[56];
    Name d;
    int n = find(tr, text, NULL, 0, 1, 0, hits, &d), nh = 0;
    for (int i = 0; i < n; i++) if (!(c.kind == 1 && hits[i] == c.l)) hs[nh++] = hits[i];
    if (nh > 1 && (d.empty || (d.contains != NONE && d.contains > 0))) {  /* a container: the one whose kept list has that count */
        int64_t want = d.empty ? 0 : d.contains;
        uint8_t hc[56];
        int nc = 0;
        for (int i = 0; i < nh; i++) { TItem *x = inv_get(tr, hs[i]); if (x->in && x->in->n == want) hc[nc++] = hs[i]; }
        if (nc) { memcpy(hs, hc, nc); nh = nc; }
    }
    int l = rank(tr, hs, nh, &d, 0, 0);
    if (later && (c = alike_container(tr, G(2), l)).kind && cont(tr, c, &o)) contents_add(tr, c, text);
    if (!l) { unmatched(tr, text); return; }
    TItem *snap = tr_remove(tr, l, sc("put_in"), quan1(&d));
    Cont po;
    if (snap && snap->d && is_container(tr, snap->d->base) && !inv_get(tr, l) && c.kind && cont(tr, c, &po)) {
        CRef k = {2, 0, dn_base_key(&tr->T, snap->d)};
        if (cont(tr, k, &o)) {  /* a container put inside another: its list goes with it, kept under the outer one's number */
            if (!*po.cid) *po.cid = ++tr->ncid;
            *o.into = *po.cid;
        }
    }
}

/* a cursed bag of holding loses each object inside one time in 13 as it is opened or tipped (pickup.c boh_loss,
 * mbag_item_gone): "X has vanished!", or "You see X disappear!" when its look was not known. The bag is the carried
 * one of that kind holding such an object, else the one on the floor just opened */
H(h_bag_gone) {
    S g = G(1).p ? G(1) : G(2);
    uint8_t *p = (uint8_t *)sdup(&tr->T, g).p;
    if (g.n && p[0] >= 'A' && p[0] <= 'Z') p[0] += 'a' - 'A';  /* Doname2 */
    Name d;
    dn_parse(&tr->T, (S){p, g.n}, &d);
    if (!d.base.n) return;
    BaseKey k = dn_base_key(&tr->T, &d);
    CRef c = {0};
    int n = 0;
    EACH(tr, it) {
        if (!it->d || !it->in || !(has(it->d->base, "bag of holding") || seqc(dn_singular(&tr->T, it->d->base), "bag"))) continue;
        int hold = 0;
        for (int j = 0; j < it->in->n && !hold; j++) {
            Name x;
            dn_parse(&tr->T, it->in->v[j], &x);
            BaseKey kx = dn_base_key(&tr->T, &x);
            hold = dn_base_key_eq(&kx, &k);
        }
        if (hold) { c = (CRef){1, it->l, {{0}}}; n++; }
    }
    CtxCont *cc = &tr->container;
    if (n != 1) c = cc->on && cc->c.kind == 2 && 0 <= tr->f - cc->f && tr->f - cc->f <= 10 ? cc->c : (CRef){0};
    if (c.kind) contents_remove(tr, c, &d);
}

/* 'Do what with your X?' (pickup.c use_container) / 'You open your X...': take-outs that follow come from X */
H(h_container_ctx) { tr->container = (CtxCont){1, 0, container_ref(tr, G(1), -1), tr->f, 0, tr->turn}; }

H(h_container_empty) {
    CtxCont *cc = &tr->container;
    /* 'The bag is empty.' names the container just opened (pickup.c use_container), which may lie on the floor */
    S g = G(1), w = g;
    int sp = sfind(g, sc(" "), 0);
    Name d;
    Cont o;
    if (sp >= 0) w = sub(g, sp + 1, g.n);
    dn_parse(&tr->T, w, &d);
    if (!is_container(tr, d.base.n ? d.base : w)) return;  /* 'Your wallet is empty.' */
    CRef c = cc->on && 0 <= tr->f - cc->f && tr->f - cc->f <= 3 ? cc->c : container_ref(tr, g, -1);
    if (c.kind && cont(tr, c, &o)) { *o.in = strs_new(&tr->A); changed(tr); }
}

H(h_read_disappears) { use_selected(tr, sc("read"), 1, "read"); tr->conduct[CD_READ]++; tr->conduct[CD_LITERATE]++; }
H(h_book_gone) { use_selected(tr, sc("book"), 1, "read"); }

/* ---------------------------------------------------------------- eating */

/* the eat prompt's selection, while a meal can still be its own */
static Sel *eat_sel(Tracker *tr) { Sel *s = tr->sel; return s && seqc(s->verb, "eat") && !s->stale ? s : NULL; }

H(h_eat_name) {
    Sel *s = eat_sel(tr);
    static const char *const WHOLE[] = {" is delicious!", " is bland.", " is terrible!", " is gnarly!", " is grody!", " is surprisingly good!", NULL};
    if (!has(G(1), "corpse") && !has(G(1), "glob of ")) for (int i = 0; WHOLE[i]; i++) if (endsc(t, WHOLE[i])) tr->whole_bite = tr->f;
    if (s && !s->letter) resolve_sel(tr, G(1), sc("eat-name"), 1);
    if (s && s->n_after <= 4) meal_named(tr, s, G(1));
    lk_bite(tr, G(1)); /* the first bite: the meal begins (the item now resolved, if it could be) */
}

H(h_eat_yummy) { /* eat.c fprefx "My, this is a yummy <fruit>!": the ledger's bite is lk_observe's */
    Sel *s = eat_sel(tr);
    if (s && !s->letter) resolve_sel(tr, G(1), sc("eat-name"), 1);
}

/* eat.c doeat: food that is not a corpse says "You begin eating" a partly eaten one; a sitting with no first bite's words was
   of a whole one (fprefx is silent on a food ration at 700 and over) */
static void silent_whole(Tracker *tr, Sel *s, S what) {
    if (s && !s->letter && what.p && !has(what, "corpse") && !has(what, "glob of ") && lk_unbitten(tr)) tr->whole_bite = tr->f;
}

H(h_finish_eating) {
    Sel *s = eat_sel(tr);
    silent_whole(tr, s, G(1));
    int mi = lk_meal(tr, G(1), 1, s ? s->turn : NONE);
    if (s) { resolve_sel(tr, G(1), sc("eat-name"), 1); meal_named(tr, s, G(1)); lk_meal_let(tr, mi, s->letter); }
}

/* an interrupted meal is not used up: a single item stays as 'partly eaten'; one eaten from a stack is split off and
 * re-added under a new letter (eat.c touchfood: splitobj + addinv) */
static void stop_eating(Tracker *tr, S text) {
    Sel *s = eat_sel(tr);
    int eat = s != NULL;
    if (startsc(text, "You stop eating ") && text.n > 17) silent_whole(tr, s, sub(text, 16, text.n - 1));
    /* the hunger ledger: the meal stops, named when the message names it (a floor meal has no selection: "You stop eating.") */
    int mi = lk_meal(tr, startsc(text, "You stop eating ") && text.n > 17 ? sub(text, 16, text.n - 1)
                     : eat && s->has_removed && s->removed ? s->removed->t : (S){0}, 0, eat ? s->turn : NONE);
    if (!eat) return;
    if (startsc(text, "You stop eating ") && endsc(text, ".") && text.n > 17 && !s->letter)
        resolve_sel(tr, sub(text, 16, text.n - 1), sc("eat-name"), 1);
    if (startsc(text, "You stop eating ") && text.n > 17) meal_named(tr, s, sub(text, 16, text.n - 1));
    lk_meal_let(tr, mi, s->letter);
    for (int i = 0; i < tr->pending.n; i++)
        if (tr->pending.v[i]->sel == s) {
            memmove(&tr->pending.v[i], &tr->pending.v[i + 1], (tr->pending.n - i - 1) * sizeof *tr->pending.v);
            tr->pending.n--;
            int ev = doubt_new(tr, DB_USE, 1, 0);
            for (int k = 0; k < s->ncands; k++) { TItem *c = inv_get(tr, s->cands[k]); if (c) may_lose(c, 1), c->ur |= c->q == NONE || c->q <= 1, doubt_tag(c, ev); }  /* eat.c touchfood: one partly eaten, or a stack one fewer */
            return;
        }
    TItem *snap = s->has_removed ? s->removed : NULL;
    if (!snap) return;
    if ((snap->d && snap->d->partly_eaten) || snap->q == NONE || snap->q <= 1) {
        TItem *it = copy_item(tr, snap);
        if (it->d) {
            it->d->partly_eaten = 1; it->d->quan = 1;
            it->q = 1;
            it->t = dn_render(&tr->A, it->d, 1);
        }
        it->k = K_MSG; it->why = sc("eat-stop");
        inv_put(tr, it);
    } else {
        int l2 = predict_letter(tr);
        if (l2 && snap->d) {
            Name *d = dn_copy(&tr->A, snap->d);
            d->partly_eaten = 1; d->quan = 1;
            d->base = dn_singular(&tr->A, d->base);
            d->nsfx = d->nworn = d->has_worn = 0;
            TItem *it = aalloc(&tr->A, sizeof *it);
            memset(it, 0, sizeof *it);
            it->l = l2; it->t = dn_render(&tr->A, d, 1); it->d = d; it->c = snap->c; it->q = 1; it->k = K_PREDICTED; it->f = tr->f; it->ul = 1;
            it->rk = snap->rk; it->idd = snap->idd;  /* mkobj.c splitobj copies the whole object, the hero's knowledge with it */
            set_item(tr, it, sc("eat-split"));
            lk_meal_let(tr, mi, l2); /* the ledger's piece is the one split off */
        }
    }
    changed(tr);
    s->removed = NULL; s->has_removed = 0;
    char l[2] = {snap->l, 0};
    log_ev(tr, "partly_eaten", "letter", sdup(&tr->T, sc(l)));
}
H(h_stop_eating) { stop_eating(tr, m->text); }

/* rotten food knocks you out before the meal starts (eat.c rottenfood, dont_start): the food is not used up */
H(h_rotten_dark) {
    Sel *s = eat_sel(tr);
    if (s && s->n_after <= 4) stop_eating(tr, sc("You stop eating."));
}

/* ---------------------------------------------------------------- wearing and wielding */

static void sfx_add(Tracker *tr, Name *d, const char *x) {
    S *v = aalloc(&tr->A, (d->nsfx + 1) * sizeof *v);
    if (d->nsfx) memcpy(v, d->sfx, d->nsfx * sizeof *v);
    v[d->nsfx++] = sc(x);
    d->sfx = v;
}
static void worn_add(Tracker *tr, Name *d, int w) {
    uint8_t *v = aalloc(&tr->A, d->nworn + 1);
    if (d->nworn) memcpy(v, d->worn, d->nworn);
    v[d->nworn++] = w;
    d->worn = v; d->has_worn = 1;
}

/* worn armor's +N is shown once worn (do_wear.c: 'evident because of status line AC'); the AC change gives it
 * (ARM_BONUS = a_ac + spe - min(erosion, a_ac), do_wear.c find_ac) and tells candidates apart */
static void ac_watch(Tracker *tr, const uint8_t *cands, int n, int on) {
    if (tr->ac_at_prompt == NONE) return;
    AcWatch *w = &tr->ac_watch;
    memset(w, 0, sizeof *w);
    w->on = 1; w->ac0 = tr->ac_at_prompt; w->wear = on; w->f = tr->f; w->ncands = n;
    if (n) memcpy(w->cands, cands, n);
    check_ac(tr, 0);
}

/* do_wear.c Helmet_on/Helmet_off: a helm of opposite alignment changes the alignment (uchangealign), which wipes the record,
   whether or not its message is seen */
static int hooa(Tracker *tr, int l, TItem *it) {
    const Obj *ts[2];
    return l == tr->hooa || (it && it->d && dn_types_for(&tr->T, it->d->base, ts, 2) == 1 && !strcmp(ts[0]->name, "helm of opposite alignment"));
}

void wear(Tracker *tr, int l, int live) {
    TItem *it = inv_get(tr, l);
    uint8_t c = l;
    if (!it || !it->d) return;
    if (it->c == '[' && live) { ac_watch(tr, &c, 1, 1); it = inv_get(tr, l); }
    Name *d = it->d;
    int worn = 0;
    for (int i = 0; i < d->nsfx; i++) worn |= seqc(d->sfx[i], "being worn");
    if (!worn) { sfx_add(tr, d, "being worn"); worn_add(tr, d, W_WORN); if (live && hooa(tr, l, it)) lk_obs(tr, "helm_on"); }
    slots(tr, d, it->c, it->w, &it->nw);
    for (int k = 0; tr->hooa_t > 0 && tr->hooa_t == tr->turn && k < it->nw; k++) if (it->w[k] == S_HELMET) tr->hooa = l;
    if (it->c == '[') it->idd = 1;  /* do_wear.c Armor_on, Helmet_on...: known is set once the armor is on */
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_MSG;
    changed(tr);
    if (live) worn_not(tr, &c, 1);
}

void unwear(Tracker *tr, int l, int live) {
    TItem *it = inv_get(tr, l);
    uint8_t c = l;
    if (live) memset(tr->worn_open, 0, sizeof tr->worn_open);  /* the piece of an open wear may be the one that came off */
    if (!it || !it->d) return;
    if (it->c == '[' && live) { ac_watch(tr, &c, 1, 0); it = inv_get(tr, l); }
    Name *d = it->d;
    int k = 0;
    for (int i = 0; live && i < d->nsfx; i++) if (seqc(d->sfx[i], "being worn") && hooa(tr, l, it)) { lk_obs(tr, "helm_off"); break; }
    for (int i = 0; i < d->nsfx; i++)
        if (!startsc(d->sfx[i], "being worn") && !startsc(d->sfx[i], "being d") && !startsc(d->sfx[i], "on left") && !startsc(d->sfx[i], "on right"))
            d->sfx[k++] = d->sfx[i];
    d->nsfx = k;
    k = 0;
    for (int i = 0; i < d->nworn; i++) if (d->worn[i] != W_WORN && d->worn[i] != W_LEFT_RING && d->worn[i] != W_RIGHT_RING) d->worn[k++] = d->worn[i];
    d->nworn = k; d->has_worn = 1;
    slots(tr, d, it->c, it->w, &it->nw);
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_MSG;
    changed(tr);
}

H(h_wear_now) {
    S text = G(1);
    Sel *s = tr->sel;
    int nc = s && (seqc(s->verb, "wear") || seqc(s->verb, "put on")) ? s->ncands : 0;
    uint8_t hits[56];
    Name d;
    int n = find(tr, text, s ? s->cands : NULL, nc, 1, 0, hits, &d);
    if (!n) n = find(tr, text, NULL, 0, 1, 0, hits, &d);
    if (!n && nc) {
        /* Armor_on identified the type (do_wear.c makeknown, e.g. cloak of displacement): the candidate whose
         * appearance can be it */
        const Obj *x = dn_obj_lookup(&tr->T, d.base), *ts[64];
        int nh = 0, h = 0;
        for (int i = 0; x && i < nc; i++) {
            TItem *c = inv_get(tr, s->cands[i]);
            if (!c || !c->d) continue;
            int nt = dn_types_for(&tr->T, c->d->base, ts, 64);
            for (int k = 0; k < nt && k < 64; k++) if (ts[k] == x) { nh++; h = s->cands[i]; break; }
        }
        if (x && nh == 1) {
            learn_type(tr, inv_get(tr, h)->d->base, sc(x->full), sc("wear-name"));
            hits[0] = h; n = 1;
        }
    }
    int l = pick(tr, hits, n);
    if (n == 1 || (l && tr->sel && tr->sel->letter == l)) wear(tr, l, 1);
    else if (l) ac_watch(tr, hits, n, 1);
}

/* armour that takes time to put on (objects.c oc_delay), as far as its name tells */
static int slow_on(Tracker *tr, TItem *it) {
    const Obj *ts[64];
    int n = it->d ? dn_types_for(&tr->T, it->d->base, ts, 64) : 0, slow = !n;
    for (int i = 0; i < n && i < 64; i++) slow |= ts[i]->delay > 0;
    return slow;
}

/* said only of armour that takes time to put on (do_wear.c accessory_or_armor_on); the rest is named at once */
H(h_dressing_done) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "wear")) return;
    if (s->letter) { wear(tr, s->letter, 1); return; }
    uint8_t c[56];
    int n = 0;
    for (int i = 0; i < s->ncands; i++) { TItem *it = inv_get(tr, s->cands[i]); if (it && slow_on(tr, it)) c[n++] = s->cands[i]; }
    if (n == 1) { resolve_sel_letter(tr, c[0], sc("delay")); wear(tr, c[0], 1); return; }
    ac_watch(tr, c, n, 1);
}

/* 'You were wearing <doname>.' (do_wear.c off_msg): a piece that was worn, and the name tells its enchantment and curse */
H(h_were_wearing) {
    uint8_t hits[56], on[56];
    Name d;
    int non = 0;
    EACH(tr, it) if (it->d && it->nw) on[non++] = it->l;
    int n = non ? find(tr, G(1), on, non, 1, 0, hits, &d) : 0;
    if (!n) n = find(tr, G(1), NULL, 0, 1, 0, hits, &d);
    if (!n) {
        S b = dn_singular(&tr->T, d.base);
        EACH(tr, it) if (it->d && it->nw && seq(dn_singular(&tr->T, it->d->base), b)) hits[n++] = it->l;
    }
    int l = pick(tr, hits, n);
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (!it || !it->d) return;
    if (d.spe != NONE) it->d->spe = d.spe;
    if (d.buc.n) it->d->buc = sdup(&tr->A, d.buc);
    unwear(tr, l, 1);
}

/* 'You finish taking off your <simple name>' (do_wear.c armoroff: helm_simple_name and the like; 'helmet' before 3.6.2) */
H(h_takeoff_done) {
    static const struct { const char *w; int slot; } SIMPLE_SLOT[] = {
        {"boots", S_BOOTS}, {"shoes", S_BOOTS}, {"gloves", S_GLOVES}, {"gauntlets", S_GLOVES}, {"helmet", S_HELMET}, {"helm", S_HELMET},
        {"hat", S_HELMET}, {"cloak", S_CLOAK}, {"robe", S_CLOAK}, {"apron", S_CLOAK}, {"smock", S_CLOAK}, {"wrapping", S_CLOAK}, {"shield", S_SHIELD},
        {"shirt", S_SHIRT}, {"suit", S_BODY}, {"mail", S_BODY}, {"armor", S_BODY}, {"jacket", S_BODY}, {"coat", S_BODY}};
    S text = G(1);
    Sel *s = tr->sel;
    int l = s && seqc(s->verb, "take off") ? s->letter : 0;
    if (!l) {
        uint8_t hits[56], h2[56];
        Name d;
        int n = find(tr, text, NULL, 0, 1, 0, hits, &d), k = 0;
        for (int i = 0; i < n; i++) if (inv_get(tr, hits[i])->nw) h2[k++] = hits[i];
        if (!k) {
            int sp = rfindch(text, ' '), slot = -1;
            S last = sp < 0 ? text : sub(text, sp + 1, text.n);
            for (int i = 0; i < 19; i++) if (seqc(last, SIMPLE_SLOT[i].w)) slot = SIMPLE_SLOT[i].slot;
            if (slot >= 0) EACH(tr, it) if (has_slot(it, slot)) h2[k++] = it->l;
            if (!k) EACH(tr, it) if (has_slot(it, S_ARMOR) && it->d && ends(dn_singular(&tr->T, it->d->base), last)) h2[k++] = it->l;
        }
        l = pick(tr, h2, k);
    }
    if (l) unwear(tr, l, 1);
}

static void gone_named(Tracker *tr, S text, const char *why) {
    uint8_t hits[56];
    Name d;
    int l = pick(tr, hits, find(tr, text, NULL, 0, 1, 1, hits, &d));
    if (l) tr_remove(tr, l, sc(why), NONE);
}
H(h_rot_away) { gone_named(tr, G(1), "rot"); }
H(h_offer) { gone_named(tr, G(1), "offer"); }

H(h_now_wield) {
    uint8_t hits[56];
    Name d;
    int l = pick(tr, hits, find(tr, G(1), NULL, 0, 1, 0, hits, &d));
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (!it || !it->d || has_slot(it, W_WEAPON)) return;
    sfx_add(tr, it->d, "weapon in hand"); worn_add(tr, it->d, W_WEAPON);
    add_slot(it, W_WEAPON);
    it->t = dn_render(&tr->A, it->d, 1);
    it->k = K_MSG;
    set_item(tr, it, sc("wield-msg"));
}

void set_wielded(Tracker *tr, int l, S buc) {
    TItem *it = inv_get(tr, l);
    if (!it || !it->d) return;
    EACH(tr, o) if (o != it && has_slot(o, W_WEAPON)) { del_slot(o, W_WEAPON); resfx(tr, o); }
    Name *d = it->d;
    if (buc.p && buc.n) d->buc = buc;
    if (!has_slot(it, W_WEAPON)) { sfx_add(tr, d, "weapon in hand"); worn_add(tr, d, W_WEAPON); add_slot(it, W_WEAPON); }
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_MSG;
    changed(tr);
}

H(h_empty_handed) {
    EACH(tr, it) if (has_slot(it, W_WEAPON)) { del_slot(it, W_WEAPON); resfx(tr, it); changed(tr); }
}

H(h_turn_to_dust) {
    uint8_t hits[56];
    Name d;
    int l = pick(tr, hits, find(tr, G(1), NULL, 0, 1, 0, hits, &d));
    if (l) tr_remove(tr, l, sc("dust"), 1);
}

/* ---------------------------------------------------------------- naming and learning */

H(h_call) {
    S ap = G(1), ans = strip(G(2));
    Name d;
    dn_parse(&tr->T, ap, &d);
    if (tr->sel) resolve_sel(tr, ap, sc("call-prompt"), 0);
    if (ans.n && m->typed) call_type(tr, d.base, ans);
}

static void learn_selected(Tracker *tr, const char *name) {
    TItem *it = tr->sel && tr->sel->letter ? inv_get(tr, tr->sel->letter) : NULL;
    if (it && it->d) learn_type(tr, it->d->base, sc(name), sc("learn"));
}
H(h_learn_identify) { learn_selected(tr, "scroll of identify"); }
H(h_learn_charging) { learn_selected(tr, "scroll of charging"); }
H(h_learn_blank) { learn_selected(tr, "scroll of blank paper"); }
H(h_engrave_id) { learn_type(tr, G(1), G(2), sc("engrave-id")); }

/* zap.c makewish: "You may wish for an object." (verbose), then the prompt, asked again after "Nothing fitting that
   description exists in the game."; the wish counts (u.uconduct.wishes) unless the last answer was nothing, nil or none
   (objnam.c readobjnam: an escaped prompt makes a random object). A curses prompt is a window (windows.c). A wish line
   after the wish's outcome (invent.c hold_another_object: the item's line or "Oops!", artifact.c touch_artifact, objnam.c
   readobjnam: an artifact refused) is the next wish; any other line between is the same screen drawn again */
static int eqci(S a, const char *c) { int n = (int)strlen(c); return a.n == n && !strncasecmp((const char *)a.p, c, n); }
static int wish_line(S t) {
    return startsc(t, "For what do you wish") || seqc(t, "Nothing fitting that description exists in the game.")
        || startsc(t, "You may wish for an object");
}
void wish_close(Tracker *tr) {
    if (!tr->wish_open) return;
    tr->wish_open = 0;
    if (tr->wish_nothing) return;
    tr->conduct[CD_WISHES]++;
    lk_obs(tr, "wish");
}
/* a new command ends the asking (a getobj prompt, an extended command, a throne sat on, a djinni or water demon freed:
   zap.c dozap, sit.c dosit, potion.c djinni_from_bottle, fountain.c dowaterdemon), as does the game's end */
void wish_seen(Tracker *tr, S t) {
    Cap c;
    if (!tr->wish_open || wish_line(t)) return;
    if (startsc(t, "What do you want to ") || rx_match(&RX_state_NEW_COMMAND, t, 0, &c) || startsc(t, "You sit on ")
        || has(t, "I will grant one wish!") || has(t, "grants you a wish!") || rx_match(&RX_state_END_Q, t, 0, &c)
        || rx_match(&RX_state_END_MSG, t, 0, &c)) wish_close(tr);
    else if (rx_match(&RX_state_PRINV, t, 0, &c) || startsc(t, "Oops!") || startsc(t, "You are blasted by ") || endsc(t, " your grasp!")
        || startsc(t, "For a moment, you feel ")) tr->wish_gap = 1;
}
/* t: the prompt with its answer so far, or another wish line. Once the wish's outcome showed, a prompt is the screen drawn
   again when it has "(enter 'help' for assistance)" (asked only after a failed try) or a failed try's answer joined to the
   line after it */
void wish_prompt(Tracker *tr, S t) {
    int ask = startsc(t, "For what do you wish");
    if (ask && (!tr->wish_open || tr->wish_gap)
        && (startsc(t, "For what do you wish (") || has(t, " Nothing fitting that description exists in the game."))) return;
    if (tr->wish_open && tr->wish_gap) wish_close(tr);
    if (!tr->wish_open) { tr->wish_open = 1; tr->wish_nothing = 0; }
    tr->wish_gap = 0;
    if (!ask) return;
    S a = strip(sub(t, sfind(t, sc("?"), 0) + 1, t.n));
    tr->wish_nothing = eqci(a, "nothing") || eqci(a, "nil") || eqci(a, "none");
}
H(h_wish) { wish_prompt(tr, t); }

/* zap.c zapyourself: a wand zapped at the hero that teleports her (teleport.c scrolltele) is teleportation, learned
   under teleport control (the destination asked); so is one a temple priest resists or that frees the hero from an
   engulfer (bhitm, teleport.c u_teleport_mon) */
H(h_zap_tele) {
    Sel *s = tr->sel;
    Msg *p = tr->cur_i > 0 ? msg_at(tr, m, -1) : NULL;
    if (!s || s->stale || !seqc(s->verb, "zap") || s->n_after > 3 || !p || !seqc(p->text, "In what direction?")) return;
    S name = sc("wand of teleportation");
    int l = s->letter;
    if (!l) {
        int n = 0, h = 0, nx = 0, x = 0;
        for (int i = 0; i < s->ncands; i++) {
            TItem *c = inv_get(tr, s->cands[i]);
            if (!c || !can_be_type(tr, c, "teleportation")) continue;
            n++; h = s->cands[i];
            if (c->d && seq(dn_singular(&tr->T, c->d->base), name)) { nx++; x = h; }
        }
        if (nx == 1) n = 1, h = x;  /* a type shown by its name is discovered: one shown by its look is another (ident.c) */
        if (n == 1) resolve_sel_letter(tr, l = h, sc("zap-tele"));
    }
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (startsc(t, "Where ") && it && it->d && (it->d->called.n || !seq(dn_singular(&tr->T, it->d->base), name)))
        learn_type(tr, it->d->base, name, sc("zap-tele"));
}

/* the effect right after the direction names the item a zap or apply used: a wand's ray (zap.c buzz flash_types); a
   kill, which only a ray's, turning's, cancellation's or an unseen system shock's hit speaks first (buzz, bhitm: xkilled;
   striking says "The wand hits" before, the rest kill nothing); striking's hit, miss or "Boing!" (bhitm, zapyourself);
   a speed change (worn.c mon_adjust_speed, zapyourself); a polymorph (mon.c newcham, bhitm's system shock); a camera's
   flash (apply.c use_camera, uhitm.c flash_hits_mon). The candidates that can be such a type and act (a count shown at
   0 or less does not, zap.c zappable, use_camera, unless a last charge was wrested; a look is not a type discovered,
   shown by its name or on the discoveries list, as h_zap_tele): the only one settles the use, the others lose uc */
H(h_use_shown) {
    static const char *const RAY[][2] = {{"magic missile", "magic missile"}, {"bolt of fire", "fire"}, {"bolt of cold", "cold"},
        {"sleep ray", "sleep"}, {"death ray", "death"}, {"bolt of lightning", "lightning"}};
    static const char *const KILL[] = {"magic missile", "fire", "cold", "death", "lightning", "undead turning", "cancellation",
        "polymorph", NULL};
    Sel *s = tr->sel;
    Msg *p = tr->cur_i > 0 ? msg_at(tr, m, -1) : NULL;
    if (!s || s->stale || s->letter || s->n_after > 3 || !p || !seqc(p->text, "In what direction?")) return;
    const char *ty[9] = {0};
    int apply = 0;
    if (startsc(t, "You kill ") || startsc(t, "You destroy ")) memcpy(ty, KILL, sizeof KILL);
    else if (G(1).p) { for (int i = 0; i < 6; i++) if (seqc(G(1), RAY[i][0])) ty[0] = RAY[i][1]; }
    else if (startsc(t, "The wand ") || seqc(t, "Boing!") || seqc(t, "You bash yourself!")) ty[0] = "striking";
    else if (has(t, " faster.") || seqc(t, "You speed up.") || seqc(t, "Your quickness feels more natural.")) ty[0] = "speed monster";
    else if (has(t, " slower.") || seqc(t, "You slow down.") || seqc(t, "Your quickness feels less natural.")) ty[0] = "slow monster";
    else if (has(t, " turns into ") || endsc(t, " shudders!")) ty[0] = "polymorph";
    else ty[0] = "expensive camera", apply = 1;
    if (!ty[0] || !seqc(s->verb, apply ? "use or apply" : "zap")) return;
    Msg *w = msg_at(tr, m, -2);
    int wrest = w && startsc(w->text, "You wrest "), n = 0, h = 0;
    char full[9][64];
    uint8_t named[9] = {0};
    for (int k = 0; ty[k]; k++) {
        snprintf(full[k], sizeof full[k], apply ? "%s" : "wand of %s", ty[k]);
        for (int i = 0; i < s->ncands; i++) {
            TItem *c = inv_get(tr, s->cands[i]);
            named[k] |= c && c->d && seqc(dn_singular(&tr->T, c->d->base), full[k]);
        }
        for (int i = 0; i < tr->disco.n; i++) named[k] |= seqc(tr->disco.v[i].name, full[k]);
    }
    uint64_t fit = 0;
    for (int i = 0; i < s->ncands; i++) {
        TItem *c = inv_get(tr, s->cands[i]);
        if (!c || (c->d && c->d->charges != NONE && (wrest ? c->d->charges != 0 : c->d->charges <= 0))) continue;
        int can = 0;
        for (int k = 0; ty[k]; k++)
            can |= can_be_type(tr, c, ty[k]) && (!named[k] || (c->d && seqc(dn_singular(&tr->T, c->d->base), full[k])));
        if (can) n++, h = s->cands[i], fit |= 1ull << letord(s->cands[i]);
    }
    if (n == 1) resolve_sel_letter(tr, h, sc("effect"));
    else charge_narrow(tr, s, fit);
}

/* ---------------------------------------------------------------- throwing */

/* the quivered stack fired from */
static void fired(Tracker *tr, Sel *s, int64_t n) {
    s->removed = tr_remove(tr, s->letter, sc("fire"), n); s->removed_n = n; s->has_removed = 1;
    toss_set(tr, s, NULL, 0);
}

H(h_multishot) {
    int64_t n = toint(G(2));
    Sel *s = tr->sel;
    if (!s || (!seqc(s->verb, "throw") && !seqc(s->verb, "fire"))) return;
    if (seqc(s->verb, "fire") && !s->confirmed) {
        s->confirmed = 1;
        if (s->letter) fired(tr, s, n);
        return;
    }
    Pending *p = pending_of(tr, s);
    if (p) { p->n = n; resolve_sel(tr, G(3), sc("throw-name"), 1); return; }
    if (s->letter && seqc(s->verb, "throw")) {
        tr_remove(tr, s->letter, sc("multishot"), n - 1);
        s->removed_n = n;
        toss_set(tr, s, s->cands, seqc(s->how, "missile-type") ? s->ncands : 0);
    }
}

/* '2nd dagger' -> 'dagger' */
static S drop_ordinal(S s) {
    int i = 0;
    while (i < s.n && s.p[i] >= '0' && s.p[i] <= '9') i++;
    if (i && (at(s, i, "st ") || at(s, i, "nd ") || at(s, i, "rd ") || at(s, i, "th "))) return sub(s, i + 3, s.n);
    return s;
}
static S parsed_singular(Tracker *tr, S what) {
    Name d;
    dn_parse(&tr->T, what, &d);
    return dn_singular(&tr->T, d.base);
}

/* hero's missile hit/miss lines name the thrown object (uhitm.c, dothrow.c tmiss/hit) */
H(h_missile) {
    S what = drop_ordinal(G(1));
    Sel *s = tr->sel;
    Cap c;
    if (!s || (!seqc(s->verb, "throw") && !seqc(s->verb, "fire")) || s->n_after > 8 || s->stale) return;
    Msg *p = tr->cur_i > 0 ? msg_at(tr, m, -1) : NULL;
    if (p && rx_match(&RX_state_MON_MISSILE, p->text, 0, &c)) return;  /* a monster's missile (mthrowu.c m_throw: '<mon> throws a dagger!' then the hit/miss line) */
    if (seqc(s->verb, "fire")) {
        TItem *it = s->letter ? inv_get(tr, s->letter) : NULL;
        if (!s->confirmed && it && it->d) {
            S w = parsed_singular(tr, what);
            int sp = rfindch(w, ' ');
            if (sfind(dn_singular(&tr->T, it->d->base), sp < 0 ? w : sub(w, sp + 1, w.n), 0) >= 0) { s->confirmed = 1; fired(tr, s, 1); }
        }
        return;
    }
    if (!s->letter) resolve_sel(tr, what, sc("missile-name"), 1);
    else if (seqc(s->how, "missile-type") && s->has_removed && s->removed) {
        TItem *snap = s->removed;
        int64_t n = s->removed_n;
        if (snap->d && sfind(dn_singular(&tr->T, snap->d->base), parsed_singular(tr, what), 0) < 0) {
            uint8_t cands[56], hits[56];
            Name d;
            int nc = 0;
            for (int i = 0; i < s->ncands; i++) if (s->cands[i] != snap->l && inv_get(tr, s->cands[i])) cands[nc++] = s->cands[i];
            int nh = find(tr, what, cands, nc, 1, 1, hits, &d);
            if (nh) { /* several of that name: resolve_sel picks */
                restore(tr, snap, n, sc("throw-undo"));
                s->letter = 0; s->how = S0; s->removed = NULL; s->has_removed = 0;
                memcpy(s->cands, hits, nh); s->ncands = nh;
                use_selected(tr, sc("throw"), n, "throw");
                resolve_sel(tr, what, sc("missile-name"), 1);
            }
        } else toss_set(tr, s, NULL, 0)->named = 1;
    }
    Toss *ts = toss_of(tr, s);
    if (ts && ts->hit + ts->miss < ts->n) *(sfind(m->text, sc(" miss"), 0) >= 0 ? &ts->miss : &ts->hit) += 1;
}

/* ---------------------------------------------------------------- erosion, BUC and dipping */

H(h_eros) {
    static const char *const E1[] = {"rusts", "rust", "burns", "burn", "smoulders", "smoulder", NULL};
    S verb = G(2), deg = G(3);
    uint8_t hits[56];
    Name d;
    int n = find(tr, G(1), NULL, 0, 1, 0, hits, &d), h = 0;
    if (!n) return;
    for (int i = 0; i < n && !h; i++) if (inv_get(tr, hits[i])->nw) h = hits[i];
    TItem *it = inv_get(tr, h ? h : hits[0]);
    Name *dd = it->d;
    int first = in_list(verb, E1);
    const char *word = startsc(verb, "rust") ? "rusty" : startsc(verb, "burn") || startsc(verb, "smoulder") ? "burnt" : startsc(verb, "corrode") ? "corroded" : "rotted";
    int64_t *k = first ? &dd->eros1 : &dd->eros2, lvl = *k == NONE ? 0 : *k;
    *k = deg.p && has(deg, "completely") ? 3 : lvl + 1 < 3 ? lvl + 1 : 3;
    *(first ? &dd->eros1_word : &dd->eros2_word) = sc(word);
    it->t = dn_render(&tr->A, dd, 1);
    it->k = K_MSG;
    changed(tr);
}

/* could the item be a potion of water of that BUC (NULL: uncursed water, 'any': any)? */
static int maybe_water(Tracker *tr, TItem *it, const char *buc) {
    Name *d = it->d;
    if (!d) return !it->c || it->c == '!';
    if (!can_be_type(tr, it, "water")) return 0;
    S sb = dn_singular(&tr->T, d->base), b = d->buc.p && d->buc.n ? d->buc : has(sb, "unholy") ? sc("cursed") : has(sb, "holy water") ? sc("blessed") : S0;
    if ((buc && !strcmp(buc, "any")) || !b.n) return 1;
    return seqc(b, buc ? buc : "uncursed");
}

static int hallu(Tracker *tr) {
    for (int i = 0; i < tr->stats.nconds; i++) if (tr->stats.conds[i] == COND_HALLU) return 1;
    return 0;
}

H(h_buc_glow) {
    S who = G(1), col = G(2);
    Sel *s = tr->sel;
    int hal = hallu(tr), dip = s && seqc(s->verb, "dip into") && s->n_after <= 3, l = 0;
    if (dip) {
        /* holy water uncurses (amber) or blesses (light blue), unholy water unblesses (brown) or curses (black); the
         * water is used up (potion.c H2Opotion_dip, dodip poof) */
        const char *want = hal ? NULL : seqc(col, "light blue") || seqc(col, "amber") ? "blessed" : seqc(col, "black") || seqc(col, "brown") ? "cursed" : NULL;
        dip_used(tr, maybe_water, want, NULL);
        l = s->dip_obj;
    }
    const char *buc = seqc(col, "amber") || seqc(col, "brown") ? "uncursed" : seqc(col, "light blue") ? "blessed" : seqc(col, "black") ? "cursed" : NULL;
    if (!buc || hal) return;
    if (!l && s && seqc(s->verb, "dip")) l = s->letter ? s->letter : resolve_sel(tr, who, sc("dip-glow"), 0);
    if (!l) {
        uint8_t hits[56];
        Name d;
        l = pick(tr, hits, find(tr, who, NULL, 0, 1, 0, hits, &d));
    }
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (!it || !it->d) return;
    Name *d = it->d;
    S sb = dn_singular(&tr->T, d->base);
    if (seqc(sb, "potion of water") || seqc(sb, "potion of holy water") || seqc(sb, "potion of unholy water")) {
        /* objnam.c xname: water whose BUC is known shows as holy/unholy water */
        const char *w = !strcmp(buc, "blessed") ? "holy water" : !strcmp(buc, "cursed") ? "unholy water" : "water";
        d->base = scat(&tr->A, sc(it->q != NONE && it->q && it->q != 1 ? "potions of " : "potion of "), sc(w));
        d->buc = !strcmp(buc, "uncursed") ? sc(buc) : (S){0};
    } else d->buc = sc(buc);
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_MSG;
    changed(tr);
}

/* do_wear.c Helmet_on: a helm of opposite alignment or a dunce cap put on uncursed glows black (any colour hallucinating,
   vibrates blind) and is cursed */
H(h_helm_curse) {
    uint8_t hits[56];
    Name d;
    int n = find(tr, G(1), NULL, 0, 1, 1, hits, &d);
    for (int i = 0; i < n; i++) {
        TItem *it = inv_get(tr, hits[i]);
        if (!it || !it->d || it->c != '[' || !it->nw) continue;
        it->d->buc = sc("cursed");
        it->t = dn_render(&tr->A, it->d, 1);
        it->k = K_MSG;
        changed(tr);
        return;
    }
}

/* attrib.c uchangealign: a helm of opposite alignment put on or taken off ends divine protection (u.ublessed = 0), so
   the AC change is not the helm's alone; the piece is the one that can be that helm */
H(h_align_flip) {
    AcWatch *w = &tr->ac_watch;
    if (!w->on) return;
    w->on = 0;
    int n = 0, h = 0, nx = 0, x = 0;
    for (int i = 0; i < w->ncands; i++) {
        TItem *c = inv_get(tr, w->cands[i]);
        if (!c || !can_be_type(tr, c, "helm of opposite alignment")) continue;
        n++; h = w->cands[i];
        if (c->d && seqc(dn_singular(&tr->T, c->d->base), "helm of opposite alignment")) { nx++; x = h; }
    }
    if (nx == 1) n = 1, h = x;
    if (n != 1) return;
    uint8_t c = h;
    if (w->wear) { wear(tr, h, 0); worn_not(tr, &c, 1); } else unwear(tr, h, 0);
    Sel *s = tr->sel;
    if (s && (seqc(s->verb, "wear") || seqc(s->verb, "take off")) && !s->letter) { s->letter = h; s->how = sc("align-flip"); }
}

static int blind(Tracker *tr) {
    for (int i = 0; i < tr->stats.nconds; i++) if (tr->stats.conds[i] == COND_BLIND) return 1;
    return 0;
}

/* read.c recharge, its outcome named: p_glow2 "glows <colour> for a moment" (blind, "vibrates for a moment"), p_glow1
   "glows briefly", stripspe "vibrates briefly" (to 0; blind, p_glow1 says the same). A wand's p_glow2 means it reached
   its limit (3 wishing, 15 NODIR, else 8): one below it or less ends there, one at it or above goes one up. A marker,
   camera or tinning kit goes to 50 when the largest draw (blessed blue 30, uncursed white 20) stays at or under it, a
   blessed one to 75 when the draw from 15 to 30 must pass 50 and stay at or under 75; a crystal ball blessed to 6,
   uncursed one up. Any other count is drawn in secret (rn1, rnd, d) */
H(h_recharged) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "charge") || s->stale || s->n_after > 3) return;
    S how = G(2);
    int l = s->letter ? s->letter : resolve_sel(tr, G(1), sc("charge-name"), 1);
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (it && endsc(s->how, "-tie")) {  /* a guess among alike items: the count of each may be the one recharged */
        for (int i = 0; i < s->ntie; i++) { TItem *c = inv_get(tr, s->tie[i]); if (c && c->d && c->d->charges != NONE) c->uc = 1; }
        changed(tr);
        return;
    }
    if (!it || !it->d || it->d->charges == NONE) return;
    Name *d = it->d;
    int strip = !blind(tr) && seqc(how, "vibrates briefly"), glow2 = endsc(how, "for a moment");
    int64_t old = d->charges, r = d->recharged, nw = NONE;
    const Obj *o = dn_obj_lookup(&tr->T, d->base);
    const char *ty = o ? o->name : "";
    if (it->c == '/') {
        int64_t lim = !strcmp(ty, "wishing") ? 3 : nodir_wand(tr, it) ? 15 : 8;
        nw = strip ? 0 : glow2 ? (old < lim ? lim : old + 1) : NONE;
        r = r == NONE ? NONE : r + 1;
    } else if (it->c == '(') {
        if (r != NONE && r < 7) r++;
        int mx = hallu(tr) ? 0 : has(how, " blue ") ? 30 : has(how, " white ") ? 20 : 0;
        if (strip) nw = 0;
        else if (glow2 && mx && (!strcmp(ty, "magic marker") || !strcmp(ty, "expensive camera") || !strcmp(ty, "tinning kit")))
            nw = old + mx <= 50 ? 50 : mx == 30 && old + 15 > 50 && old + mx <= 75 ? 75 : NONE;
        else if (!strcmp(ty, "crystal ball")) nw = glow2 ? 6 : seqc(how, "glows briefly") ? old + 1 : NONE;
    } else return;
    set_charges(tr, it, r, nw);
}

/* music.c do_improvisation: a magic flute, harp or drum of earthquake with charges, played neither stunned nor confused,
   spends one (consume_obj_charge) */
H(h_magic_tune) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "use or apply") || s->stale || s->n_after > 4) return;
    const char *ty = has(t, "attractive") || has(t, "soothing") ? "magic harp" : has(t, "music") ? "magic flute" : "drum of earthquake";
    int l = s->letter;
    if (!l) {
        int n = 0, h = 0;
        for (int i = 0; i < s->ncands; i++) { TItem *c = inv_get(tr, s->cands[i]); if (c && c->d && can_be_type(tr, c, ty)) { n++; h = s->cands[i]; } }
        if (n == 1) resolve_sel_letter(tr, l = h, sc("tune"));
    }
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (it && it->d && it->d->charges != NONE && it->d->charges > 0) set_charges(tr, it, it->d->recharged, it->d->charges - 1);
}

/* apply.c use_bell: a Bell of Opening with charges rung spends one unless the sound is muffled; detect.c use_crystal_ball:
   one too much for the hero (its five outcomes) or peered into spends one, "The vision is unclear." one at 0 or less */
H(h_charged_use) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "use or apply") || s->stale || s->n_after > 4) return;
    S what = G(1).p ? G(1) : G(2);
    int l = s->letter ? s->letter : resolve_sel(tr, what, sc("charged-use"), 1);
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (!it || !it->d || it->d->charges == NONE) return;
    Msg *nx = msg_at(tr, m, 1);
    S after = nx ? nx->text : S0;
    if (startsc(t, "You ring ") && seqc(after, "But the sound is muffled.")) return;
    if (startsc(t, "You peer into ") && seqc(after, "The vision is unclear.")) { set_charges(tr, it, it->d->recharged, it->d->charges > 0 ? 0 : it->d->charges); return; }
    if (it->d->charges > 0) set_charges(tr, it, it->d->recharged, it->d->charges - 1);
}

/* write.c dowrite: the marker's ink goes once the scroll or book is written, failed or not, by a draw (rn1) unless it
   dries out ("Your marker dries out!", to 0); the new scroll's line is an outcome too */
static void pen_outcome(Tracker *tr, S t) {
    Sel *s = tr->sel;
    Cap c;
    if (!s || !seqc(s->verb, "write on") || !(s->pen || s->pens) || s->stale || s->n_after > 4) return;
    int dry = seqc(t, "Your marker dries out!");
    if (!dry && !rx_match(&RX_state_PEN_SPENT, t, 0, &c) && !rx_match(&RX_state_PRINV, t, 0, &c)) return;
    if (s->pens) {  /* one of several markers wrote: each one's count may be the one spent */
        EACH(tr, x) if (x->d && x->d->charges != NONE && seqc(dn_singular(&tr->T, x->d->base), "magic marker")) x->uc = 1;
        s->pens = 0;
        changed(tr);
        return;
    }
    TItem *it = inv_get(tr, s->pen);
    if (it && it->d) set_charges(tr, it, it->d->recharged, dry ? 0 : NONE);
    s->pen = 0;
}

/* apply.c dorub: a magic lamp rubbed (wielded to rub it) that lets its djinni out is an oil lamp from then on */
static void lamp_spent(Tracker *tr) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "rub")) return;
    TItem *it = s->letter ? inv_get(tr, s->letter) : NULL;
    if (!it) EACH(tr, x) if (has_slot(x, W_WEAPON)) it = x;
    if (!it || !it->d || !seqc(dn_singular(&tr->T, it->d->base), "magic lamp")) return;
    Name *d = dn_copy(&tr->A, it->d);
    d->base = sc("oil lamp");
    it->d = d;
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_MSG;
    changed(tr);
}

/* messages watched without being taken from the rules, the catalogue and the properties that follow */
void rules_watch(Tracker *tr, S t, Msg *m) {
    Cap c;
    if (rx_match(&RX_state_WISH_MAY, t, 0, &c)) wish_prompt(tr, t);
    else if (rx_match(&RX_state_ZAP_TELE, t, 0, &c)) h_zap_tele(tr, t, &c, m);
    else if (rx_match(&RX_state_HELM_CURSE, t, 0, &c)) h_helm_curse(tr, t, &c, m);
    else if (rx_match(&RX_state_ALIGN_FLIP, t, 0, &c)) h_align_flip(tr, t, &c, m);
    else if (rx_match(&RX_state_RECHARGED, t, 0, &c)) h_recharged(tr, t, &c, m);
    else if (rx_match(&RX_state_MAGIC_TUNE, t, 0, &c)) h_magic_tune(tr, t, &c, m);
    else if (rx_match(&RX_state_CHARGED_USE, t, 0, &c)) h_charged_use(tr, t, &c, m);
    else if (rx_match(&RX_state_USE_SHOWN, t, 0, &c)) h_use_shown(tr, t, &c, m);
    else if (rx_match(&RX_state_DJINNI_OUT, t, 0, &c)) lamp_spent(tr);
    pen_outcome(tr, t);
}

/* uncursed water: the dipped object is damaged (trap.c water_damage: dilutes, fades, gets wet); the water is used up */
H(h_dip_water) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "dip into") || s->n_after > 3) { cops_apply(tr, m->text); return; }  /* water damage from other sources */
    dip_used(tr, maybe_water, NULL, NULL);
    TItem *it = has(m->text, "dilute") && s->dip_obj ? inv_get(tr, s->dip_obj) : NULL;
    if (it && it->d) {
        it->d->diluted = 1;
        it->t = dn_render(&tr->A, it->d, 1);
        it->k = K_MSG;
        changed(tr);
    }
}

/* dodip outcomes that use up the potion dipped into (potion.c: polymorph 'Nothing seems to happen.', oil, poison
 * coating, towel) */
H(h_dip_used) {
    Sel *s = tr->sel;
    S x = m->text;
    if (!s || !seqc(s->verb, "dip into") || s->n_after > 3) { if (!cops_apply(tr, x)) props_message(tr, x, m); return; }
    if (seqc(x, "Nothing seems to happen.")) dip_used(tr, can_be_type, "polymorph", "potion of polymorph");
    else if (has(x, "oil") || has(x, "less rusty") || has(x, "less corroded")) dip_used(tr, can_be_type, "oil", NULL);
    else if (has(x, "coating")) dip_used(tr, can_any, NULL, NULL);
    else dip_used(tr, maybe_water, "any", NULL);
}

/* '[N of] the X mix(es) with [one of] the Y...' (potion.c:142): Y is used up; X may have been split off */
H(h_dip_mix) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "dip into") || s->n_after > 3) return;
    if (!s->letter) resolve_sel(tr, G(3), sc("dip-mix"), 1);
    dip_used(tr, can_any, NULL, NULL);
    s->has_mix = 1; s->mix = G(1).p ? toint(G(1)) : NONE;
}

/* the mixture (potion.c:149-201): explodes or evaporates (the dipped potions are gone) or becomes another potion,
 * unidentified and with BUC unknown */
H(h_dip_mix_result) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "dip into") || !s->has_mix) return;
    int l = s->dip_obj;
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (!it) return;
    S x = m->text;
    int64_t n = s->mix, q = it->q == NONE ? 0 : it->q;
    if (has(x, "explode") || has(x, "evaporates")) { tr_remove(tr, l, sc("dip-mix"), n); return; }
    if (n != NONE && q > n) {
        set_quan(tr, it, it->q - n);  /* the mixed part was split off and re-added (hold_another_object) */
        return;
    }
    Name *d = it->d;
    if (d) {
        d->buc = (S){0};
        if (startsc(x, "The mixture looks ") && endsc(x, ".") && x.n > 19) {
            d->base = scat(&tr->A, sub(x, 18, x.n - 1), sc(q > 1 ? " potions" : " potion"));
            d->diluted = 1;
        } else {
            d->base = sc(q > 1 ? "potions of water" : "potion of water");
            d->diluted = 0;
        }
        it->t = dn_render(&tr->A, d, 1);
    }
    it->k = K_MSG;
    if (!startsc(x, "The mixture looks ") && !startsc(x, "The mixture bubbles")) it->ut = 1;  /* potion.c mixtype: blind, unnamed */
    changed(tr);
}

/* the end of opening a tin (eat.c consume_tin): eaten, discarded or empty, the tin is used up */
H(h_tin) {
    S x = m->text;
    if (startsc(x, "You give up your attempt")) { tr->tin.on = 0; return; }
    if (startsc(x, "The tin slips from your")) {
        Tin tn = tr->tin;
        tr->tin.on = 0;
        if (tn.on && !tn.floor && tn.letter) tr_remove(tr, tn.letter, sc("tin-dropped"), 1);
        return;
    }
    if (startsc(x, "You consume ") && x.n > 13) lk_meal(tr, sub(x, 12, x.n - 1), 1, NONE); /* "<how> <monster> meat" */
    else if (startsc(x, "This makes you feel like")) lk_meal(tr, sc("spinach"), 1, NONE);
    tin_done(tr, startsc(x, "You consume") || startsc(x, "This makes you feel like"), x);
}

/* ---------------------------------------------------------------- silent changes */

/* rndcurse (sit.c:337) curses or unblesses random items silently: the BUC of any not known cursed may have changed */
H(h_rndcurse) {
    int nobj = 0;
    EACH(tr, it) if (it->c != '$') nobj++;
    int ev = doubt_new(tr, DB_CURSE, nobj, 0);
    EACH(tr, it) if (it->c != '$' && !(it->d && seqc(it->d->buc, "cursed"))) { it->ub = 1; doubt_tag(it, ev); }
    changed(tr);
}

/* confused remove curse (read.c:1273-1320): worn items get a random BUC and lose bknown */
H(h_confused_uncurse) {
    EACH(tr, it) if (it->nw && it->d) {
        it->d->buc = (S){0};
        it->t = dn_render(&tr->A, it->d, 1);
        it->ub = 1; it->k = K_MSG;
    }
    changed(tr);
}

/* forget_objects (read.c:765, mhitu.c:1176): an unknown share of identified types and called names is forgotten, so
 * identified items may show their appearance again */
H(h_amnesia) {
    if (!startsc(t, "Your")) props_spells_forgotten(tr);  /* the scroll (read.c forget ALL_SPELLS unless blessed); a mind flayer leaves spells alone */
    for (int i = 0; i < tr->disco.n; i++) {
        int k;
        for (k = 0; k < tr->disco_doubt.n; k++) if (seq(tr->disco_doubt.v[k], tr->disco.v[i].k)) break;
        if (k == tr->disco_doubt.n) PUSH(tr->disco_doubt, tr->disco.v[i].k);
    }
    EACH(tr, it) {
        Name *d = it->d;
        const Obj *ts[64];
        if (!d) continue;
        const Obj *x = dn_obj_lookup(&tr->T, d->base);
        if ((d->called.p && d->called.n) ||
            (it->c && strchr("!?/=\"+[(", it->c) && x && x->desc && x->desc[0] && dn_types_for(&tr->T, dn_singular(&tr->T, d->base), ts, 64) == 1))
            it->ut = 1;
    }
    changed(tr);
}

H(h_identify_prompt) { tr->identify = tr->f; }
H(h_prayer) { tr->conduct[CD_PRAYERS]++; tr->conduct[CD_GNOSTIC]++; }
H(h_genocide) { tr->conduct[CD_GENOCIDES]++; }
H(h_resume) { tr->resume = tr->f; }
H(h_skill_advanced) { props_skill_advanced(tr, G(1)); }

H(h_poly) {
    tr->conduct[CD_POLYSELF]++;
    tr->poly_f = tr->f; tr->poly_turn = tr->turn;
    props_message(tr, m->text, m);
}

/* studying a book makes its type known (spell.c learn: makeknown(booktype)), whatever the outcome */
H(h_spell_learn) {
    S spell = G(1), name = scat(&tr->A, sc("spellbook of "), spell);
    props_spell_learned(tr, spell, !has(t, "quite well already"));
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "read")) return;
    int l = s->letter;
    if (!l) {
        const Obj *want = dn_obj_lookup(&tr->T, name), *ts[64];
        int nh = 0, h = 0;
        for (int i = 0; want && i < s->ncands; i++) {
            TItem *c = inv_get(tr, s->cands[i]);
            if (!c || c->c != '+' || !c->d) continue;
            int nt = dn_types_for(&tr->T, c->d->base, ts, 64);
            for (int k = 0; k < nt && k < 64; k++) if (ts[k]->otyp == want->otyp) { nh++; h = s->cands[i]; break; }
        }
        if (nh == 1) { resolve_sel_letter(tr, h, sc("spell-name")); l = h; }
    }
    TItem *it = l ? inv_get(tr, l) : NULL;
    if (it && it->d) learn_type(tr, it->d->base, name, sc("spell"));
}

H(h_write_with) {
    if (!tr->sel || !seqc(tr->sel->verb, "write with")) return;
    if (startsc(G(1), "your ")) resolve_sel_letter(tr, '-', sc("fingers"));  /* engrave.c doengrave: the body part */
    else resolve_sel(tr, G(1), sc("engrave-name"), 0);
}

H(h_engrave_text) {
    S g = G(1);
    if (!m->typed) return;
    /* engrave.c doengrave: a magic marker spends a charge per two letters (spaces not counted, at least one), and dries
       out to 0 when the text needs more than it has */
    Sel *s = tr->sel;
    TItem *pen = s && seqc(s->verb, "write with") && s->letter ? inv_get(tr, s->letter) : NULL;
    int len = 0;
    for (int i = 0; i < g.n; i++) len += g.p[i] != ' ';
    if (pen && pen->d && pen->d->charges != NONE && pen->d->charges > 0 && len && seqc(dn_singular(&tr->T, pen->d->base), "magic marker")) {
        int64_t c = pen->d->charges;
        set_charges(tr, pen, pen->d->recharged, len > 2 * c ? 0 : c - (len > 1 ? len >> 1 : 1));
    }
    if (!(g.n == 1 && (g.p[0] == 'x' || g.p[0] == 'X'))) tr->conduct[CD_LITERATE]++; /* engrave.c: all but an illiterate's 'x' */
    for (int i = 0; i + 8 <= g.n; i++) if (!strncasecmp((const char *)g.p + i, "elbereth", 8)) { tr->conduct[CD_ENGRAVED_ELBERETH]++; return; }
}

/* ---------------------------------------------------------------- the other conducts (u.uconduct) */
H(h_turn_undead) { tr->conduct[CD_GNOSTIC]++; }                      /* pray.c doturn */
H(h_priest_offer) { tr->conduct[CD_GNOSTIC]++; }                     /* priest.c priest_talk: the donation prompt */
H(h_study_start) { tr->conduct[CD_LITERATE]++; }                     /* read.c doread: a spellbook but the Book of the Dead */
H(h_read_item) { tr->conduct[CD_LITERATE]++; }                       /* read.c: a shirt, a wrapper, a marker, a coin, the Orb */
H(h_write_type) { if (m->typed) tr->conduct[CD_LITERATE]++; }        /* write.c dowrite: counted once the type is named */
H(h_write_unknown) { if (tr->conduct[CD_LITERATE]) tr->conduct[CD_LITERATE]--; } /* ... unless the type was not known */

/* ---------------------------------------------------------------- the table */

typedef struct { const Rx *rx; Handler *fn; } Rule;
#include "rules_tab.h"

static int try_rules(Tracker *tr, S t, Msg *m, int lo, int hi) {
    Cap c;
    for (int i = lo; i < hi; i++)
        if (rx_match(RULES[i].rx, t, 0, &c)) { RULES[i].fn(tr, t, &c, m); return 1; }
    return 0;
}

/* the first rule of the message's first word that matches, then the first of the rules any message is tried against */
int rules_apply(Tracker *tr, S t, Msg *m) {
    int sp = sfind(t, sc(" "), 0), n = sizeof RULE_FIRST / sizeof *RULE_FIRST;
    S first = sp > 0 ? sub(t, 0, sp) : t;
    for (int i = 0; i < n - 1; i++)
        if (seqc(first, RULE_FIRST[i].first)) { if (try_rules(tr, t, m, RULE_FIRST[i].lo, RULE_FIRST[i].hi)) return 1; break; }
    return try_rules(tr, t, m, RULE_FIRST[n - 1].lo, RULE_FIRST[n - 1].hi);
}
