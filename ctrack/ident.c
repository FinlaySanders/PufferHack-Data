/* Messages that identify the object type the player just used (tracker/ident.py: makeknown after an obvious effect). A
 * rule fires when the message follows a prompt for its verb; the selected item's appearance then names that type. When
 * the selection is not yet known, the candidates whose appearance group cannot hold the type are ruled out, which can
 * settle the selection. Sources: potion.c peffects, read.c seffects, zap.c (zapnodir, buzz), do_wear.c (*_on). */
#include "track.h"

typedef struct { const char *verb; const Rx *rx; const char *name; } IRule;
#include "ident_tab.h"

static int monster_zap(Tracker *tr) {
    Cap c;
    return tr->cur_msg && tr->cur_i > 0 && rx_match(&RX_ident_MZAP, tr->msgs[tr->cur_i - 1]->text, 0, &c);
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
    if (!armed(tr, s, 4)) return NULL;
    for (int i = 0; i < (int)(sizeof IRULES / sizeof *IRULES); i++) {
        const IRule *r = &IRULES[i];
        if (!seqc(s->verb, r->verb) || !rx_match(r->rx, text, 0, &c)) continue;
        if (seqc(s->verb, "zap") && monster_zap(tr)) return NULL;  /* muse.c: '<mon> zaps a wand!' / 'You hear a nearby zap.' then its ray */
        S name = sc(r->name);
        int l = s->letter;
        if (!l) {
            const Obj *want = dn_obj_lookup(&tr->T, name), *ts[64];
            int nh = 0, h = 0;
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
                }
                if (ok) { nh++; h = s->cands[k]; }
            }
            if (nh == 1) { resolve_sel_letter(tr, h, sc("ident")); l = h; }
        }
        TItem *it = l ? inv_get(tr, l) : NULL;
        if (!it && s->has_removed && s->removed && s->removed->l == l) it = s->removed;
        if (it && it->d) {
            S ap = it->d->base;
            int called = it->d->called.p && it->d->called.n;
            if (called || !seq(dn_singular(&tr->T, ap), dn_singular(&tr->T, name))) learn_type(tr, ap, name, sc("ident"));
        }
        return r->name;
    }
    return NULL;
}
