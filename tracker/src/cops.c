/* Catalogue entries executed by their effect op: worn armor destroyed or dropped (do_wear.c
 * destroy_arm, polyself.c break_armor), item destruction (zap.c destroy_item), slot changes, enchantment changes, shop
 * payment, dilution, BUC uncertainty. Each op acts on the tracked inventory. */
#include "track.h"

typedef struct {
    const Rx *rx;
    const char *id;
    int op;
    uint32_t slots;  /* a mask of slots, 0: any */
    int slot_weapon, noncursed, target, by;
    const char *otyp, *otyps[3];
    int has_delta, delta;
    const char *buc;
    int8_t g[11];
} CRule;
#include "cops_tab.h"

#define M(w) (1u << (w))
static const uint32_t ARMOR = M(S_BODY) | M(S_CLOAK) | M(S_HELMET) | M(S_GLOVES) | M(S_BOOTS) | M(S_SHIELD) | M(S_SHIRT) | M(S_ARMOR);

static int in_mask(const TItem *it, uint32_t mask) {
    for (int i = 0; i < it->nw; i++) if (mask & M(it->w[i])) return 1;
    return 0;
}

static int in_slot(Tracker *tr, uint32_t mask, uint8_t *out) {
    int n = 0;
    EACH(tr, it) if (mask ? in_mask(it, mask) : it->nw) out[n++] = it->l;
    return n;
}

/* the items a message names ('Your cloak', 'the wand'), the ones in the slots first */
static int by_name(Tracker *tr, S text, uint32_t mask, uint8_t *hits) {
    static const char *const ART[] = {"Your ", "The ", "your ", "the "};
    Name d;
    text = strip(text.p ? text : sc(""));
    for (int i = 0; i < 4; i++) if (startsc(text, ART[i])) { text = sub(text, strlen(ART[i]), text.n); break; }
    int n = find(tr, text, NULL, 0, 1, 1, hits, &d), k = 0;
    if (!mask) return n;
    for (int i = 0; i < n; i++) if (in_mask(inv_get(tr, hits[i]), mask)) hits[k++] = hits[i];
    return k ? k : n;
}

/* worn or wielded for an uncursed remove curse (read.c seffects), or a loadstone, or a leash in use */
static int uncursed_by_scroll(Tracker *tr, TItem *it) {
    S b = dn_singular(&tr->T, it->d->base);
    if (seqc(b, "loadstone") || (it->d->leashed.p && it->d->leashed.n)) return 1;
    for (int i = 0; i < it->nw; i++) {
        int w = it->w[i];
        if (w == W_BALL) continue;
        if (w == W_SWAPWEAPON) {
            for (int k = 0; k < it->d->nsfx; k++) if (seqc(it->d->sfx[k], "wielded in other hand")) return 1;
            continue;
        }
        if (w == W_QUIVER) {
            const Obj *o = dn_obj_lookup(&tr->T, it->d->base);
            if (it->c == ')' && o && o->merge) return 1;
            continue;
        }
        return 1;
    }
    return 0;
}

static void retext(Tracker *tr, TItem *it) {
    it->t = dn_render(&tr->A, it->d, 1);
    it->k = K_MSG;
}

static void op(Tracker *tr, const CRule *e, S t, Cap *c) {
    S g[CG_N], why = sc(e->id);
    uint8_t hits[56], cands[56];
    int n, nc;
    for (int i = 0; i < CG_N; i++) {
        g[i] = e->g[i] ? rx_group(t, c, e->g[i]) : (S){0};
        if (!g[i].n) g[i] = (S){0};
    }
    if (e->op == OP_destroy_container_and_item) {
        /* bag of holding explosion (pickup.c:2231): the bag and everything in it are gone, and the item put in */
        CtxCont *cc = &tr->container;
        int bag = cc->on && cc->c.kind == 1 && tr->f - cc->f < 30 ? cc->c.l : 0;
        if (!bag) {
            int nb = 0;
            EACH(tr, it) if (it->d) {
                S sb = dn_singular(&tr->T, it->d->base);
                if (seqc(sb, "bag of holding") || seqc(sb, "bag")) { nb++; bag = it->l; }
            }
            if (nb != 1) bag = 0;
        }
        if (bag) tr_remove(tr, bag, why, NONE);
        if (by_name(tr, g[CG_item], 0, hits)) tr_remove(tr, hits[0], why, 1);
        return;
    }
    if (((e->op == OP_equip || e->op == OP_buc) && e->slot_weapon) || (e->op == OP_buc && e->target == TG_uwep)) {
        /* a cursed weapon welds itself (wield.c:170, replaces the prinv): the selected item is wielded and cursed */
        Sel *s = tr->sel;
        int l = 0;
        if (e->op == OP_equip && s && seqc(s->verb, "wield")) {
            int k = 0, fresh = 0;
            n = by_name(tr, g[CG_obj], 0, hits);
            for (int i = 0; i < n; i++) if (memchr(s->cands, hits[i], s->ncands)) hits[k++] = hits[i];
            for (int i = 0; i < k && !fresh; i++) if (!has_slot(inv_get(tr, hits[i]), W_WEAPON)) fresh = hits[i];  /* newly wielded, not the old weapon */
            l = s->letter ? s->letter : fresh ? fresh : k ? hits[0] : 0;
        }
        if (!l) {
            if (in_slot(tr, M(W_WEAPON), hits) || by_name(tr, g[CG_obj].p ? g[CG_obj] : g[CG_what], 0, hits)) l = hits[0];
        }
        if (l) set_wielded(tr, l, sc("cursed"));
        return;
    }
    switch (e->op) {
    case OP_unequip_or_drop:
        n = in_slot(tr, M(W_WEAPON), hits);
        for (int i = 0; i < n; i++) tr_remove(tr, hits[i], why, NONE);  /* polyself.c drop_weapon: dropped when the new form cannot hold it */
        break;
    case OP_destroy_worn_armor: case OP_destroy_wielded: {
        uint32_t sl = e->op == OP_destroy_wielded ? M(W_WEAPON) : ARMOR;
        if (by_name(tr, g[CG_your_obj].p ? g[CG_your_obj] : g[CG_obj], sl, hits) || in_slot(tr, sl, hits))
            tr_remove(tr, hits[0], why, NONE);  /* over-enchanted (read.c:1091-1098, wield.c:809-813) */
        break;
    }
    case OP_destroy_worn: case OP_drop_worn:
        nc = in_slot(tr, e->slots, cands);
        if (g[CG_what].p && nc > 1 && (n = by_name(tr, g[CG_what], e->slots, hits))) { memcpy(cands, hits, n); nc = n; }
        if (e->noncursed) {
            int k = 0;
            for (int i = 0; i < nc; i++) {
                TItem *it = inv_get(tr, cands[i]);
                if (!it->d || !seqc(it->d->buc, "cursed")) cands[k++] = cands[i];
            }
            nc = k;
        } else if (nc > 1) nc = 1;
        for (int i = 0; i < nc; i++) {
            TItem *it = inv_get(tr, cands[i]);
            if (e->otyp && it && it->d) learn_type(tr, it->d->base, sc(e->otyp), why);
            tr_remove(tr, cands[i], why, NONE);
        }
        if (!strcmp(e->id, "break_armor_gloves") && g[CG_rest].p && has(g[CG_rest], "weapon")) {
            n = in_slot(tr, M(W_WEAPON), hits);
            for (int i = 0; i < n; i++) tr_remove(tr, hits[i], why, NONE);  /* 'You drop your gloves and weapon!' (polyself.c break_armor) */
        }
        break;
    case OP_unequip: case OP_worn_none:
        if (e->by && g[CG_what].p) {
            if (by_name(tr, g[CG_what], 0, hits)) unwear(tr, hits[0], 0);
            break;
        }
        n = in_slot(tr, e->slots, hits);
        for (int i = 0; i < n; i++) {
            TItem *it = inv_get(tr, hits[i]);
            int k = 0;
            for (int j = 0; j < it->nw; j++) if (e->slots && !(e->slots & M(it->w[j]))) it->w[k++] = it->w[j];
            it->nw = k;
            resfx(tr, it);
            changed(tr);
        }
        break;
    case OP_use_one:
        nc = 0;
        if (e->target == TG_uwep) nc = in_slot(tr, M(W_WEAPON), cands);
        else if (e->target == TG_lit_potion_of_oil) { EACH(tr, it) if (it->d && it->d->lit && it->c == '!') cands[nc++] = it->l; }
        /* a tin: rules.c h_tin, the tin being opened (eat.c context.tin), never the last selection */
        if (nc == 1) tr_remove(tr, cands[0], why, 1);
        break;
    case OP_remove_by_yname: case OP_remove_by_cxname:
        if (by_name(tr, g[CG_obj].p ? g[CG_obj] : g[CG_what], 0, hits)) tr_remove(tr, hits[0], why, strcmp(e->id, "candle_consumed") ? 1 : NONE);
        break;
    case OP_destroy_count_by_xname: {
        if (!by_name(tr, g[CG_xname], 0, hits)) break;
        S mult = g[CG_mult];
        if (mult.p && (seqc(mult, "Your") || seqc(mult, "All of your"))) tr_remove(tr, hits[0], why, NONE);
        else if (mult.p && seqc(mult, "Both of your")) tr_remove(tr, hits[0], why, 2);
        else if (mult.p && seqc(mult, "Some of your")) {  /* zap.c destroy_item: 2 to all but one of the stack */
            TItem *it = inv_get(tr, hits[0]);
            int64_t q0 = it ? it->q : NONE;
            tr_remove(tr, hits[0], why, q0 != NONE && q0 >= 3 ? 2 : 1);
            if ((it = inv_get(tr, hits[0])) && it->q != NONE && it->q > 1) it->qdn += (int32_t)(it->q - 1);
        } else tr_remove(tr, hits[0], why, 1);
        break;
    }
    case OP_remove_one_of_class:
        nc = 0;
        EACH(tr, it) if (it->d) {
            S sb = dn_singular(&tr->T, it->d->base);
            for (int k = 0; e->otyps[k]; k++) if (has(sb, e->otyps[k])) { cands[nc++] = it->l; break; }
        }
        if (nc == 1) tr_remove(tr, cands[0], why, 1);
        else { int ev = doubt_new(tr, DB_USE, 1, 0); for (int i = 0; i < nc; i++) { may_lose(inv_get(tr, cands[i]), 1); doubt_tag(inv_get(tr, cands[i]), ev); } }
        break;
    case OP_enchant: case OP_enchant_wielded: case OP_enchant_worn_armor: {
        if (!by_name(tr, g[CG_obj], e->op == OP_enchant_wielded ? M(W_WEAPON) : 0, hits)) break;
        TItem *it = inv_get(tr, hits[0]);
        /* wield.c chwepon, read.c SCR_ENCHANT_ARMOR: a weapon or weapon-tool, a piece of armor (read.c recharge glows alike) */
        if ((e->op == OP_enchant_wielded && it->c && it->c != ')' && it->c != '(') || (e->op == OP_enchant_worn_armor && it->c && it->c != '[')) break;
        Name *d = it->d;
        if (!d) break;
        int64_t delta = e->delta;
        int drawn = 0;
        if (!e->has_delta) {
            /* read.c SCR_ENCHANT_ARMOR, wield.c chwepon: "violently ... for a moment" is no change (0 at +9 or more), "for a
               while" a blessed rnd(3 - spe / 3) above 1, so 2 when that is rnd(2) (+3 to +5) and drawn otherwise */
            int black = (g[CG_color].p && has(g[CG_color], "black")) || (g[CG_color2].p && has(g[CG_color2], "black"));
            int a_while = g[CG_dur].p && seqc(g[CG_dur], "while");
            delta = has(t, " violently ") ? 0 : !a_while ? (black ? -1 : 1) : d->spe != NONE && d->spe >= 3 && d->spe <= 5 ? 2 : NONE;
            drawn = a_while && delta == NONE;
        }
        if (d->spe != NONE && delta != NONE) { d->spe += delta; retext(tr, it); }
        else if (drawn && d->spe != NONE) { d->spe = NONE; retext(tr, it); it->ue = 1; }
        else it->ue = 1;
        /* the scroll's own BUC goes to the piece (read.c SCR_ENCHANT_ARMOR): black is cursed, "for a while" blessed, the rest
           blessed or uncursed; a weapon's rise lifts a curse (wield.c chwepon) */
        if (d->buc.n && e->op == OP_enchant_worn_armor && !e->has_delta) {
            int black = (g[CG_color].p && has(g[CG_color], "black")) || (g[CG_color2].p && has(g[CG_color2], "black"));
            if (black || (g[CG_dur].p && seqc(g[CG_dur], "while"))) d->buc = sc(black ? "cursed" : "blessed");
            else if (!seqc(d->buc, "blessed")) it->ub = 1;
            retext(tr, it);
        } else if (d->buc.n && e->op == OP_enchant_wielded && (delta == NONE || delta > 0) && seqc(d->buc, "cursed")) { d->buc = sc("uncursed"); retext(tr, it); }
        changed(tr);
        break;
    }
    case OP_buc:
        if (e->target == TG_selected) {
            /* only right after a take off / remove answer: with one worn item T and R ask no question (do_wear.c),
             * and the last selection belongs to another command */
            Sel *s = tr->sel;
            int l = 0, n = 0;
            if (s && (seqc(s->verb, "take off") || seqc(s->verb, "remove")) && armed(tr, s, 3)) {
                if (s->letter) { l = s->letter; n = 1; }
                else for (int i = 0; i < s->ncands; i++) {  /* a candidate known not to be cursed is not the one */
                    TItem *c = inv_get(tr, s->cands[i]);
                    if (!c || !c->d || c->u || c->ub || !c->d->buc.n || seqc(c->d->buc, e->buc)) { l = s->cands[i]; n++; }
                }
            }
            TItem *it = n == 1 ? inv_get(tr, l) : NULL;
            if (it && !s->letter) resolve_sel_letter(tr, l, sc("cursed"));
            if (it && it->d) { it->d->buc = sc(e->buc); retext(tr, it); changed(tr); }
        }
        break;
    case OP_buc_maybe_uncurse: case OP_buc_maybe_curse: {
        /* read.c SCR_REMOVE_CURSE, the scroll read and its BUC known: a blessed one uncurses everything, an uncursed one
           what is worn or wielded (the other weapon only when wielded too, the quiver only mergeable weapons), a
           loadstone and a leash in use, a cursed one nothing; otherwise the cursed items may have changed */
        Sel *s = tr->sel;
        int reading = e->op == OP_buc_maybe_uncurse && s && seqc(s->verb, "read") && armed(tr, s, 3);
        if (reading && !s->letter) {  /* the read candidate that is a scroll */
            int k = 0, l = 0;
            for (int i = 0; i < s->ncands; i++) { TItem *c = inv_get(tr, s->cands[i]); if (c && c->c == '?') { k++; l = s->cands[i]; } }
            if (k == 1) resolve_sel_letter(tr, l, sc("remove-curse"));
        }
        TItem *rd = reading ? (s->has_removed && s->removed ? s->removed : s->letter ? inv_get(tr, s->letter) : NULL) : NULL;
        S sb = rd && rd->d && rd->c == '?' ? rd->d->buc : S0;
        int known = e->op == OP_buc_maybe_uncurse && sb.n;
        EACH(tr, it) {
            if (it->c == '$' || (e->op == OP_buc_maybe_curse) == (it->d && seqc(it->d->buc, "cursed"))) continue;  /* sit.c rndcurse leaves the cursed */
            if (!known) { it->ub = 1; continue; }
            if (seqc(sb, "cursed") || !(seqc(sb, "blessed") || uncursed_by_scroll(tr, it))) continue;
            it->d->buc = sc("uncursed");
            retext(tr, it);
        }
        changed(tr);
        break;
    }
    case OP_paid:
        if (by_name(tr, g[CG_item], 0, hits)) {
            TItem *it = inv_get(tr, hits[0]);
            Name *d = it->d;
            if (!d) break;
            int k = 0;
            for (int i = 0; i < d->nsfx; i++) if (!startsc(d->sfx[i], "unpaid") && !startsc(d->sfx[i], "contents")) d->sfx[k++] = d->sfx[i];
            d->nsfx = k;
            d->price_kind = (S){0}; d->price = NONE;
            retext(tr, it);
            changed(tr);
        }
        break;
    case OP_water_damage:
        if (by_name(tr, g[CG_obj], 0, hits)) {
            TItem *it = inv_get(tr, hits[0]);
            if (it->c == '!' && it->d && g[CG_verb].p && startsc(g[CG_verb], "dilute")) { it->d->diluted = 1; retext(tr, it); }
            else it->ut = 1;  /* trap.c water_damage: a scroll or book fades to blank */
            changed(tr);
        }
        break;
    case OP_otyp:
        if (by_name(tr, g[CG_obj], 0, hits)) {  /* trap.c water_damage: diluted again it is uncursed water */
            TItem *it = inv_get(tr, hits[0]);
            it->ut = it->ub = 1;
            changed(tr);
        }
        break;
    }
}

/* the first entry the message matches; the id of the one applied, or NULL */
const char *cops_apply(Tracker *tr, S t) {
    Cap c;
    for (int i = 0; i < (int)(sizeof CRULES / sizeof *CRULES); i++) {
        const CRule *e = &CRULES[i];
        if (!rx_match(e->rx, t, 0, &c)) continue;
        if (!strncmp(e->id, "break_armor", 11) || !strcmp(e->id, "drop_weapon_poly")) {
            /* polyself.c break_armor / drop_weapon run right after the form changes (one --More-- per line); the texts
             * are generic otherwise */
            if (tr->poly_f == NONE || tr->f - tr->poly_f > 12 || tr->turn > tr->poly_turn + 1) continue;
        }
        op(tr, e, t, &c);
        return e->id;
    }
    return NULL;
}
