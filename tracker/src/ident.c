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
    /* the answer's first message is the use's own, whatever turn a slow hero's status line jumped to */
    int now = armed(tr, s, 4) || (s && !s->stale && s->n_after == 1), study = s && !s->stale && seqc(s->verb, "read") && s->n_after <= 60;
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

/* a monster's item as the message names it, singular, without its BUC or charges (muse.c mzapwand, mreadmsg doname) */
static S mon_item(Tracker *tr, S text, int a, int b) {
    const char *pre[] = {"blessed ", "cursed ", "uncursed "};
    S s = sub(text, a, b);
    for (int i = 0; i < 3; i++) if (startsc(s, pre[i])) s = sub(s, (int)strlen(pre[i]), s.n);
    int sp = sfind(s, sc(" ("), 0);
    if (sp > 0) s = sub(s, 0, sp);
    return dn_singular(&tr->T, strip(s));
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
        if (rx_match(&RX_disco_MONUSE, m->text, 0, &c) && c.v[4] >= 0) look = mon_item(tr, m->text, c.v[4], c.v[5]);
        else if (rx_match(&RX_disco_THROWN, m->text, 0, &c) && c.v[2] >= 0) look = mon_item(tr, m->text, c.v[2], c.v[3]);
    }
    return look;
}

/* potion.c potionbreathe learns only a potion seen (obj->dknown): dothrow.c breakobj's vapors after "You hear something
   shatter!" (breakmsg out of sight) are of a potion not seen breaking */
static int heard_break(Tracker *tr) {
    for (int j = tr->cur_i - 1; j >= 0 && j >= tr->cur_i - 3; j--) {
        S t = tr->msgs[j]->text;
        if (seqc(t, "You hear something shatter!")) return 1;
        if (!seqc(t, "You smell a peculiar odor...") && !endsc(t, " water.")) return 0;
    }
    return 0;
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

/* the message after msgs[i] in its burst (the same frame, or the next one after a --More--), or NULL; hidden: a --More--
   dismissed with nothing after it */
static const Msg *burst_next(Tracker *tr, int i, int *hidden) {
    const Msg *m = tr->msgs[i], *n = i + 1 < tr->nmsgs ? tr->msgs[i + 1] : NULL;
    int next = n && (n->f == m->f || (m->more && n->f == m->f + 1));
    *hidden = m->more && !next;
    return next ? n : NULL;
}

static int type_known(Tracker *tr, const char *name) {
    for (int i = 0; i < tr->disco.n; i++) if (seqc(tr->disco.v[i].name, name)) return 1;
    return 0;
}

/* muse.c use_defensive MUSE_WAN_TELEPORTATION_SELF: a monster seen zapping itself with a wand of unknown look is learned
   teleportation (mon_tele makeknown, oseen) unless its next message, in the same burst, is the effect of another wand
   zapped that way or a teleport that failed; polymorph prints nothing of its own (use_misc newcham, msg FALSE) but its
   new form may shed or don gear. A --More-- dismissed with nothing after it hid the effect */
static const char *self_zap(Tracker *tr, S text) {
    Cap c;
    int hidden;
    if (!tr->cur_msg || tr->cur_i < 0 || !has(text, "self with ") || !rx_match(&RX_disco_MONUSE, text, 0, &c) || c.v[4] < 0) return NULL;
    S look = mon_item(tr, text, c.v[4], c.v[5]);
    const Obj *ts[64];
    if (!dn_is_desc(look) || dn_types_for(&tr->T, look, ts, 64) < 2 || ts[0]->cls != '/') return NULL;
    const Msg *n = burst_next(tr, tr->cur_i, &hidden);
    if (hidden || (n && rx_match(&RX_disco_SELFZAP_OTHER, n->text, 0, &c))) return NULL;
    const char *name = n && rx_match(&RX_disco_SELFZAP_POLY, n->text, 0, &c) ? "wand of polymorph" : "wand of teleportation";
    if (type_known(tr, name)) return NULL;
    known_type(tr, sc(name));
    learn_type(tr, look, sc(name), sc("disco"));
    return name;
}

/* the unknown scroll a monster read at msgs[i] (muse.c mreadmsg: "reads" in view, "You hear ... reading" unseen), or none */
static S mon_read(Tracker *tr, int i, int *heard) {
    Cap c;
    S t = tr->msgs[i]->text, look = {0};
    const Obj *ts[64];
    *heard = 0;
    if (!has(t, " read")) return look;
    if (rx_match(&RX_disco_HEARD_READ, t, 0, &c)) { look = mon_item(tr, t, c.v[4], c.v[5]); *heard = 1; }
    else if (has(t, " reads ") && rx_match(&RX_disco_MONUSE, t, 0, &c) && c.v[4] >= 0) look = mon_item(tr, t, c.v[4], c.v[5]);
    if (!look.p || !dn_is_desc(look) || dn_types_for(&tr->T, look, ts, 64) < 2 || ts[0]->cls != '?') return (S){0};
    return look;
}

/* muse.c use_defensive MUSE_SCR_CREATE_MONSTER: docall when no created monster was spotted, so a Call prompt right after a
   monster's read is create monster's (its fire's docall follows "Oh, what a pretty fire!"): the looks so shown before i */
static int create_looks(Tracker *tr, int upto, S *out, int max) {
    Cap c;
    int n = 0, heard;
    for (int j = 1; j < upto && n < max; j++) {
        S t = tr->msgs[j]->text;
        if (!startsc(t, "Call ") || !rx_match(&RX_disco_MUSE_CALL, t, 0, &c)) continue;
        S look = mon_read(tr, j - 1, &heard), l2 = dn_singular(&tr->T, sub(t, c.v[2], c.v[3]));
        if (look.p && seq(look, l2)) out[n++] = look;
    }
    return n;
}

/* a monster's read of an unknown scroll with no effect line after it in its burst (muse.c: earth rumbles, fire flames,
   a failed teleport says so) is teleportation or create monster. Teleportation is learned when the reader was seen
   (mon_tele, level teleport: oseen); create monster when a created monster was spotted, which the absence of the Call
   prompt shows unless the hero named the look (docall). Which of the two it was follows from where the other is
   known: discovered under another look, or a Call prompt after a monster's read. msgs[i] is the read */
static const char *read_check(Tracker *tr, int i) {
    Cap c;
    int heard, hidden;
    S look = mon_read(tr, i, &heard);
    if (!look.p) return NULL;
    for (int k = 0; k < tr->disco.n; k++) if (seq(tr->disco.v[k].k, look)) return NULL;
    const Msg *n = burst_next(tr, i, &hidden);
    if (hidden || (n && rx_match(&RX_disco_READFX, n->text, 0, &c))) return NULL;
    if (i + 1 < tr->nmsgs && startsc(tr->msgs[i + 1]->text, "Call ")) return NULL;  /* its docall, however the screen split it */
    int tele = 0, create = 0;  /* 1: the look is that type, -1: it is not */
    for (int k = 0; k < tr->disco.n; k++) {
        Disco *d = &tr->disco.v[k];
        int t = seqc(d->name, "scroll of teleportation");
        if (!t && !seqc(d->name, "scroll of create monster")) continue;
        if (seq(d->k, d->name) && i != tr->cur_i) return NULL;  /* learned since with its look unknown: it may be this one */
        *(t ? &tele : &create) = -1;  /* a known type is never shown by its look (objnam.c xname) */
    }
    S cl[16];
    int ncl = create_looks(tr, tr->cur_i >= 0 ? tr->cur_i + 1 : i, cl, 16);
    for (int k = 0; k < ncl; k++) {
        int v = seq(cl[k], look) ? 1 : -1;
        if (create && create != v) return NULL;
        create = v;
    }
    int cm = create == 1 || (tele == -1 && create == 0), tp = create == -1 && tele == 0;
    if (heard ? create != 1 : !cm && !tp) return NULL;
    if (cm) for (int k = 0; k < tr->called.n; k++) if (seq(tr->called.v[k].k, look)) return NULL;
    const char *name = cm ? "scroll of create monster" : "scroll of teleportation";
    learn_type(tr, look, sc(name), sc("disco"));
    return name;
}

/* the reads before now that read_check left open, settled by what is known since (a Call prompt, a type discovered) */
void scroll_reads_settle(Tracker *tr) {
    if (tr->cur_i < 0 || (type_known(tr, "scroll of teleportation") && type_known(tr, "scroll of create monster"))) return;
    for (int j = 0; j < tr->cur_i; j++) if (has(tr->msgs[j]->text, " read")) read_check(tr, j);
}

/* a message the engine showed only as a type became known (nethack/discovery.json, from replays with exact truth): the
   hero knows that type now. When a monster used or threw an item of some look this turn, the look is the type. A rule
   marked after_use holds only right after such a use, of an item whose look can be the type ("Suddenly you cannot see
   the leprechaun." after she zapped a wand is make invisible, after she drank is invisibility). The rules of rules.json
   disco come from the engine source (patterns.txt names each). The type the hero's own use identified is handled by
   ident_check first. */
const char *discovery_check(Tracker *tr, S text) {
    Cap c;
    /* objnam.c xname: a monster's item shown by its type's name is a type the hero knows */
    if (rx_match(&RX_disco_MONUSE, text, 0, &c) && c.v[4] >= 0) {
        S b = mon_item(tr, text, c.v[4], c.v[5]);
        const Obj *x = dn_obj_lookup(&tr->T, b);
        if (x && x->desc && x->full && !dn_is_desc(b)) known_type(tr, sc(x->full));
    }
    const char *z = self_zap(tr, text);
    if (z) return z;
    if (tr->cur_i >= 0 && has(text, " read") && (z = read_check(tr, tr->cur_i))) return z;
    if (startsc(text, "Call ") && rx_match(&RX_disco_MUSE_CALL, text, 0, &c)) scroll_reads_settle(tr);
    for (int i = 0; i < (int)(sizeof DRULES / sizeof *DRULES); i++) {
        if (!rx_match(DRULES[i].rx, text, 0, &c)) continue;
        int zap;
        S name = sc(DRULES[i].name), look = used_look(tr, &zap);
        int fits = look.n && look_can_be(tr, look, name);
        if (DRULES[i].after_use == 2 ? !zap || blind(tr) : DRULES[i].after_use && !fits) continue;
        if (!fits && !strncmp(DRULES[i].name, "potion of ", 10) && rx_match(&RX_disco_VAPOR, text, 0, &c) && heard_break(tr)) continue;
        known_type(tr, name);
        if (fits) learn_type(tr, look, name, sc("disco"));
        return DRULES[i].name;
    }
    return NULL;
}
