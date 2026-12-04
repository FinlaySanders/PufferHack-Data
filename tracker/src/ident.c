/* Messages that identify the object type the player just used (makeknown after an obvious effect). A
 * rule fires when the message follows a prompt for its verb; the selected item's appearance then names that type. When
 * the selection is not yet known, the candidates whose appearance group cannot hold the type are ruled out, which can
 * settle the selection. Sources: potion.c peffects, read.c seffects, zap.c (zapnodir, buzz), do_wear.c (*_on). */
#include "track.h"

typedef struct { const char *verb; const Rx *rx; const char *name; } IRule;
typedef struct { const Rx *rx; const char *name; int after_use; } DRule;  /* after_use 1: only in a turn a monster used or threw an item in view, 2: after a monster's zap */
#include "ident_tab.h"

/* a monster zapped since the hero's direction (muse.c mzapwand, mcastu.c buzzmu "zaps you with"): the ray is its */
static int monster_zap(Tracker *tr) {
    Cap c;
    for (int j = tr->cur_msg ? tr->cur_i - 1 : -1; j >= 0 && j >= tr->cur_i - 8; j--) {
        S t = tr->msgs[j]->text;
        if (seqc(t, "In what direction?") || startsc(t, "What do you want to zap?")) return 0;
        if (rx_match(&RX_ident_MZAP, t, 0, &c) || (has(t, " zaps ") && !startsc(t, "You "))) return 1;
    }
    return 0;
}

/* a selection's identifying messages come right after its answer: within n messages, before another command and,
 * unless the action takes several turns (wearing), by the next turn */
int armed(Tracker *tr, Sel *s, int n) {
    if (!s || s->stale || s->n_after > n) return 0;
    if (!seqc(s->verb, "wear") && !seqc(s->verb, "put on") && !seqc(s->verb, "take off") && s->turn != NONE && tr->turn > s->turn + 1) return 0;
    return 1;
}

/* apply an identifying message to the current selection; the type name learned, or NULL */
const char *ident_check(Tracker *tr, S text) {
    Sel *s = tr->sel;
    Cap c;
    /* a spellbook's study takes many turns before "You learn the spell": its rules stay armed through the study */
    int now = armed(tr, s, 4), study = s && !s->stale && seqc(s->verb, "read") && s->n_after <= 60;
    if (!now && !study) return NULL;
    for (int i = 0; i < (int)(sizeof IRULES / sizeof *IRULES); i++) {
        const IRule *r = &IRULES[i];
        if (!seqc(s->verb, r->verb) || !rx_match(r->rx, text, 0, &c)) continue;
        if (!now && !(study && !strncmp(r->name, "spellbook of ", 13))) continue;
        if (seqc(s->verb, "zap") && monster_zap(tr)) return NULL;  /* muse.c: '<mon> zaps a wand!' / 'You hear a nearby zap.' then its ray */
        S name = sc(r->name);
        int l = s->letter;
        if (!l) {
            const Obj *want = dn_obj_lookup(&tr->T, name), *ts[64];
            int nh = 0, h = 0, nx = 0, x = 0;
            uint64_t fit = 0;
            /* a candidate with no text (kit template, placeholder) can be any type of the prompt's class */
            for (int k = 0; k < s->ncands; k++) {
                TItem *it = inv_get(tr, s->cands[k]);
                int ok = 0;
                if (!it) continue;
                if (!want) ok = 1;
                else if (!it->d) ok = !it->c || it->c == want->cls;
                else {
                    int nt = dn_types_for(&tr->T, it->d->base, ts, 64);
                    for (int j = 0; j < nt && j < 64 && !ok; j++) ok = ts[j]->otyp == want->otyp;
                    if (ok && seq(dn_singular(&tr->T, it->d->base), name)) { nx++; x = s->cands[k]; }
                }
                if (ok) { nh++; h = s->cands[k]; fit |= 1ull << letord(s->cands[k]); }
            }
            /* a type shown by its name is discovered, so one still shown by its look is another type (objnam.c xname) */
            if (nx == 1) { nh = 1; h = x; }
            /* the effect right after the direction: the others' charges were not spent */
            int first = tr->cur_msg && tr->cur_i > 0 && seqc(tr->msgs[tr->cur_i - 1]->text, "In what direction?");
            if (nh > 1 && first) charge_narrow(tr, s, fit);
            if (nh == 1) {
                resolve_sel_letter(tr, h, sc("ident")); l = h;
                /* the effect follows "You finish your dressing maneuver." (hack.c unmul: nomovemsg, then afternmv), which named no piece */
                AcWatch *w = &tr->ac_watch;
                if (w->on && w->wear && seqc(s->verb, "wear") && memchr(w->cands, h, w->ncands)) wear(tr, h, 1);
            }
        }
        TItem *it = l ? inv_get(tr, l) : NULL;
        if (!it && s->has_removed && s->removed && s->removed->l == l) it = s->removed;
        if (it && it->d) {
            S ap = it->d->base;
            int called = it->d->called.p && it->d->called.n;
            if (called || !seq(dn_singular(&tr->T, ap), dn_singular(&tr->T, name))) learn_type(tr, ap, name, sc("ident"));
        } else { /* which item was used is not known yet: the type is, and its appearance follows when the choice resolves */
            known_type(tr, sdup(&tr->A, name));
            s->learned = sdup(&tr->A, name);
        }
        return r->name;
    }
    return NULL;
}

/* the look of the item a monster used or threw this turn ("The hill orc drinks a swirly potion!", "The orange potion
   evaporates."), or none; zap: a monster zapped, seen or heard (muse.c mzapwand). A --More-- holds the next message in
   the same action whatever turn the status line showed */
static S used_look(Tracker *tr, int *zap) {
    Cap c;
    S look = {0};
    int chain = 1;
    *zap = 0;
    for (int j = tr->cur_i - 1; j >= 0 && j >= tr->cur_i - 8; j--) {
        Msg *m = tr->msgs[j];
        chain &= m->more;
        if (!chain && tr->cur_msg && m->turn >= 0 && tr->cur_msg->turn >= 0 && m->turn < tr->cur_msg->turn - 1) break;
        *zap |= rx_match(&RX_ident_MZAP, m->text, 0, &c);
        if (look.p) continue;
        if (rx_match(&RX_disco_MONUSE, m->text, 0, &c) && c.v[4] >= 0) look = sub(m->text, c.v[4], c.v[5]);
        else if (rx_match(&RX_disco_THROWN, m->text, 0, &c) && c.v[2] >= 0) look = sub(m->text, c.v[2], c.v[3]);
    }
    return look;
}

/* zap.c learnwand: a wand never seen is not learned blind */
static int blind(Tracker *tr) {
    for (int i = 0; i < tr->stats.nconds; i++) if (tr->stats.conds[i] == COND_BLIND) return 1;
    return 0;
}

/* the look can be the type (a wand's look cannot be a potion) */
static int look_can_be(Tracker *tr, S look, S name) {
    const Obj *want = dn_obj_lookup(&tr->T, name), *ts[64];
    S lk = dn_singular(&tr->T, look);
    if (!want) return 0;
    if (seq(lk, dn_singular(&tr->T, name))) return 1;
    int n = dn_types_for(&tr->T, lk, ts, 64);
    for (int i = 0; i < n && i < 64; i++) if (ts[i] == want) return 1;
    return 0;
}

/* a message the engine showed only as a type became known (nethack/discovery.json, from replays with exact truth): the
   hero knows that type now. When a monster used or threw an item of some look this turn, the look is the type. A rule
   marked after_use holds only right after such a use, of an item whose look can be the type ("Suddenly you cannot see
   the leprechaun." after she zapped a wand is make invisible, after she drank is invisibility). The rules of rules.json
   disco come from the engine source (patterns.txt names each). The type the hero's own use identified is handled by
   ident_check first. */
const char *discovery_check(Tracker *tr, S text) {
    Cap c;
    for (int i = 0; i < (int)(sizeof DRULES / sizeof *DRULES); i++) {
        if (!rx_match(DRULES[i].rx, text, 0, &c)) continue;
        int zap;
        S name = sc(DRULES[i].name), look = used_look(tr, &zap);
        int fits = look.n && look_can_be(tr, look, name);
        if (DRULES[i].after_use == 2 ? !zap || blind(tr) : DRULES[i].after_use && !fits) continue;
        known_type(tr, name);
        if (fits) learn_type(tr, look, name, sc("disco"));
        return DRULES[i].name;
    }
    return NULL;
}
