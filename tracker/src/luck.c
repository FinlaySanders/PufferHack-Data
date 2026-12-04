/* Luck and alignment observations: what the messages and the attributes windows say that moves or shows Luck, the
 * alignment record and the prayer timeout. The accounting is in ledger.c. */
#include "track.h"

typedef struct { const char *k; const Rx *rx; int outcome; const char *accept; } LKind;
#include "luck_tab.h"

#define LEN(a) ((int)(sizeof(a) / sizeof *(a)))

typedef struct {
    int64_t s, f, turn, pt;  /* pt: the turn the frame before showed */
    const char *k, *how, *out[8];
    S by, gem, what, al, *cands;
    int has_what, has_cands, ncands, nout, sudden, prob;  /* ncands -1: null */
    int enl, final, magic;
    int64_t band, more, good_stays, bad_stays, pray, anger, crowned, page, npages;
    int meal, done, let, partial; int64_t t0;  /* meal: a meal observation, done 1 finished 0 stopped, t0 the turn it began (NONE
                                                   unknown); let the item's letter ('@' the floor, 0 unknown); partial: partly eaten */
    int moloch, un, same, other;  /* altar_blood: said after "You'll regret", so on Moloch's altar; altar: described as unaligned;
                              amulet_offer: the altar under the hero is of the alignment the status line shows; god_*: the
                              god pleased is not the hero's own; pray: the altar's god is of another alignment (2: the opposite) */
    int64_t pf;              /* the frame of the prompt that began the sitting */
    int rot, ko, res, held, guess, moved, whole;  /* the sitting's food was rotten; it knocked the hero out; the meal was resumed (2: its last bite);
                                       the frame stopped at a --More--; the letter is a guess among items alike; the hero left its floor item;
                                       a first bite's words said only of food not yet bitten (eat.c fprefx) */
    int sev; /* angry: the least rn2(maxanger) the god's words need (pray.c angrygods) */
    int nnut; int64_t nt, nlo[6], nhi[6];  /* drinknut: what a drink gave, NT the likeliest, NLO..NHI each outcome's span */
    int minion;  /* kill: "<kind> of <god>", the hero's own god's minion (minion.c summon_minion, sent by the hero's angry god) */
    int tmiss, saved, late;  /* blow: 1 a missile that missed, 2 the first blow sure to anger after such; kill: the victim lifesaved (mon.c xkilled
                                returns); bystander: told after the hero's next blow, so not of the last anger (the victim fleeing from it) */
    int pet, attacked, hidden, hostile, far, ray;  /* kill: 1 "poor X" (tame), 2 a pet gone wild by its name, hidden: inferred from the experience
                                            points, far: by a zap, a spell or a blast (the victim died as peaceful as it stood), ray: the zap
                                            was a ray (zap.c dobuzz: zap_over_floor angers a monster before it is hit); growl: the hero's blow
                                            landed on it this turn; blow: the species had struck at the hero */
} LObs;

struct Luck {
    VEC(LObs) obs;
    int64_t s, sac_f;
    S sac;
    int has_sac, offer, gem, booze;  /* offer, gem, booze (the last drink of it): indices in obs, -1 none */
    int ranged;               /* a throw, fire, zap or cast was asked for or landed in this command: a kill after it was not melee */
    int mzap;                 /* a monster zapped a wand in this command (muse.c mzapmsg): the wand's work after it is the monster's */
    int aim, mthrow;          /* the hero aimed a throw, shot or zap in this command; a monster threw or shot after it (mthrowu.c
                                 thrwmu): a missile told landing ("The dagger hits the gnome.") is the hero's only between the two */
    int zap;                  /* ... a zap or a cast: what it kills had no blow to turn hostile at first (zap.c bhitm, buzz wake it after) */
    int missile_resolved;     /* ... unless the missile already landed ("The dagger hits the gnome."): a kill after that is melee */
    int64_t msg_f, msg_f0;    /* the frame of the last message, and of the last on a frame before that one */
    int page, chain;          /* the top line (frames.c Page) of the last message, and whether that message left the command open
                                 (its --More--, or a question): the first message on a new top line after one that did not is
                                 another command's, and what was thrown or zapped before it has landed */
    int blast;                /* an explosion of the hero's making went off in this command: the kills after it are its, no blows */
    int imm;                  /* ... a zap or spell that strikes at once (zap.c bhitm: "The wand hits", "The spell hits", a shudder) */
    int said;                 /* a blow of this command was told in words of its own: a kill after it is that blow's end */
    int64_t atk_f; int atk_more; /* the frame the last attack's messages reached, and whether its last message waited at --More-- */
    int poison;               /* the last message was "The poison was deadly..." */
    int bare;                 /* the hero was seen empty handed: no kit weapon is wielded any more */
    int bash; int64_t bash_t; /* "You begin bashing monsters with ...": the wielded object is a weapon (1) or not (0), at that turn (NONE: none said) */
    int64_t eat_prompt, eat_f; /* the turn and the frame of the last prompt that began a meal (the frame before the meal's own) */
    int eat_floor, eat_partial; /* that prompt offered a floor item; it was partly eaten */
    S eat_what;                 /* the floor item as the prompt named it */
    int eat_on, eat_rot, eat_ko; /* the meal that prompt began: a bite was seen and no end yet; rotten; knocked out by it */
    S hit_sp[4]; int64_t hit_t[4]; int nhit, hit_o[4], hit_g[4]; /* the last monsters the hero's blows landed on or missed, with the turn, the
                                                       observations before it, and whether a growl was its anger */
    S blow_sp[4]; int64_t blow_t[4]; int nblow, blow_un[4]; /* the silent species the hero is fighting, with the turn of the last blow (one blow obs a fight,
                                                     and one more at the first blow sure to anger after missiles that missed: blow_un) */
    int64_t wait_f;           /* the frame of "Wait!  There's something there you can't see!" (uhitm.c attack_checks: wakeup angers it) */
    int64_t nmsg, blow_m, anger_m, blow_f; /* messages counted; the last blow message of the hero's (its count and frame) and the last anger's */
    S atk_sp[8]; int64_t atk_t[8]; int natk;    /* the monsters whose blows at the hero were last told, with the turn */
    int64_t exp_seen, exp_f, kill_f; int exp_msg, exp_hd; /* the experience points last read and their frame, the last kill message's frame,
                                                     "You feel more experienced." on this frame: a rise with no kill message is a hidden kill;
                                                     exp_hd: HD stood in for them since (polymorphed), so the next reading's rise is the form's unseen gains */
    int64_t regret_t;         /* the turn of "You'll regret this infamous offense!" */
    const char *altar_al;     /* the alignment of the altar last described under the hero */
    int64_t pray_t; int pray_major, pray_done, pray_lit; /* the prayer under way: its turn, the major trouble the status line showed at it (1 Weak
                                                  or worse, 2 HP low), whether its outcome is settled (a message, or the status line after it),
                                                  whether the shimmering light was told */
};

void lk_new(Tracker *tr) {
    struct Luck *L = aalloc(&tr->A, sizeof *L);
    memset(L, 0, sizeof *L);
    L->offer = L->gem = L->booze = -1;
    L->exp_seen = NONE; L->exp_f = L->kill_f = -1;
    L->pray_t = L->regret_t = L->bash_t = NONE;
    L->atk_f = -1;
    L->wait_f = L->blow_f = -10;
    tr->luck = L;
}

static int add(Tracker *tr, const char *k);
static void pray_inferred(Tracker *tr, const char *k) { int i = add(tr, k); tr->luck->obs.v[i].hidden = 1; tr->luck->pray_done = 1; }

static int hp_low(Tracker *tr) { /* pray.c in_trouble TROUBLE_HIT */
    return HAS(&tr->stats, K_HP) && HAS(&tr->stats, K_HPMAX) && (tr->stats.v[K_HP] <= 5 || tr->stats.v[K_HP] * 7 <= tr->stats.v[K_HPMAX]);
}
static int hunger_major(const char *h) { return h && (!strcmp(h, "Weak") || !strcmp(h, "Fainting") || !strcmp(h, "Fainted")); }

/* a prayer whose every outcome message the agents' ESC at --More-- hid: the status line a few turns on says whether the god
   fixed the major trouble the hero prayed in (pray.c fix_worst_trouble: Weak or worse becomes Not hungry, low HP becomes full).
   Still in trouble: the prayer failed (pray_end); fixed, with no meal begun since: it succeeded (pray_ok) */
static void pray_status(Tracker *tr) {
    struct Luck *L = tr->luck;
    if (L->pray_t == NONE || L->pray_done || tr->turn < L->pray_t + 2) return;
    if (tr->turn > L->pray_t + 8) { L->pray_done = 1; return; }
    if (L->pray_major == 1) {
        const char *h = tr->stats.hunger;
        if (hunger_major(h)) pray_inferred(tr, "pray_end");
        else if (!h && !(L->eat_prompt && L->eat_prompt >= L->pray_t)) pray_inferred(tr, "pray_ok");
    } else if (L->pray_major == 2 && HAS(&tr->stats, K_HP) && HAS(&tr->stats, K_HPMAX)) {
        if (hp_low(tr)) pray_inferred(tr, "pray_end");
        else if (tr->stats.v[K_HP] == tr->stats.v[K_HPMAX]) pray_inferred(tr, "pray_ok");
    }
}

/* a kill the agents' ESC at --More-- hid (mon.c xkilled's message after a volley's hits): the experience points rose on this
   frame with no kill message since they were last read; the victim is the monster the hero's blow landed on last within
   the turn (84% right by the record's move in the held-out replays), none when no blow was seen */
void lk_frame(Tracker *tr) {
    struct Luck *L = tr->luck;
    pray_status(tr);
    if (!HAS(&tr->stats, K_EXP)) return;
    if (HAS(&tr->stats, K_HD)) { L->exp_hd = 1; return; } /* polymorphed: the points shown are the ones kept from before */
    int64_t exp = tr->stats.v[K_EXP];
    if (L->exp_seen != NONE && exp > L->exp_seen && L->kill_f < L->exp_f && !L->exp_msg && !L->exp_hd && tr->ended == NONE) {
        int i = add(tr, "kill");
        L->obs.v[i].hidden = 1;
        S best = {0};
        int64_t bt = -1;
        for (int h = 0; h < L->nhit && h < 4; h++) if (L->hit_t[h] >= tr->turn - 1 && L->hit_t[h] >= bt && !seqc(L->hit_sp[h], "it")) { best = L->hit_sp[h]; bt = L->hit_t[h]; }
        if (best.n) {
            L->obs.v[i].has_what = 1; L->obs.v[i].what = best;
            if (best.p[0] >= 'A' && best.p[0] <= 'Z' && !mon_sym(best)) { /* a named pet: "You kill poor X!" was the hidden message */
                S sp = pt_species(tr, best);
                if (sp.n) { L->obs.v[i].pet = 1; L->obs.v[i].what = sp; }
            }
        }
    }
    L->exp_seen = exp; L->exp_f = tr->f; L->exp_msg = 0; L->exp_hd = 0;
}
void lk_free(Tracker *tr) { free(tr->luck->obs.v); }
void lk_session(Tracker *tr, int si) { tr->luck->s = si; }

static int add(Tracker *tr, const char *k) {
    struct Luck *L = tr->luck;
    LObs o = {.s = L->s, .f = tr->f, .turn = tr->turn, .pt = tr->pturn, .k = k, .ncands = -1};
    PUSH(L->obs, o);
    return L->obs.n - 1;
}
void lk_obs(Tracker *tr, const char *k) { add(tr, k); }
/* a blow of the hero's at a species that cannot growl (sounds.c: msound MS_SILENT), which gives no sign of having been
   peaceful: the first of a fight (blows no more than 30 turns apart) is an observation for the ledger, 'hostile' when the
   species had struck at the hero before it, as a peaceful never does */
static void quiet_blow(Tracker *tr, S target, int miss) {  /* miss: a missile that missed, which angers one time in three (dothrow.c tmiss) */
    struct Luck *L = tr->luck;
    if (!mon_quiet(target)) return;
    int q = -1, cont = 0;
    for (int j = 0; j < L->nblow && j < 4; j++)
        if (L->blow_t[j] >= tr->turn - 30 && seq(L->blow_sp[j], target)) q = j;
    if (q >= 0) {
        L->blow_t[q] = tr->turn;
        if (!L->blow_un[q] || miss) return;
        L->blow_un[q] = 0; cont = 1;
    } else {
        q = L->nblow++ % 4;
        L->blow_sp[q] = target; L->blow_t[q] = tr->turn; L->blow_un[q] = miss;
    }
    int i = add(tr, "blow");
    L->obs.v[i].has_what = 1; L->obs.v[i].what = target;
    L->obs.v[i].tmiss = cont ? 2 : miss;
    for (int h = 0; h < L->natk && h < 8; h++) if (L->atk_t[h] >= tr->turn - 30 && seq(L->atk_sp[h], target)) L->obs.v[i].hostile = 1;
}
/* uhitm.c attack_checks: "Really attack?" answered yes goes on to the blow, which says so; declined, nothing follows */
static void prompt_hit(Tracker *tr, S target) {
    struct Luck *L = tr->luck;
    for (int i = L->obs.n - 1; i >= 0 && L->obs.v[i].turn >= tr->turn - 1; i--)
        if (!strcmp(L->obs.v[i].k, "peace_prompt")) {
            S w = L->obs.v[i].what;
            if (startsc(w, "the ")) w = sub(w, 4, w.n);
            if (seq(w, target)) L->obs.v[i].attacked = 1;
            break;
        }
}
/* mon.c setmangry growls once for the monster it angers, before the blow's own message, and its bystanders of the same class
   may growl after it at no cost: a blow at TARGET marks the earliest of its kind's growls this turn not yet taken */
static int growl_hit(Tracker *tr, S target) {
    struct Luck *L = tr->luck;
    int k = -1, from = 0;  /* the growls since the hero's last blow at it: one before is that blow's or a bystander's */
    for (int h = 0; h < L->nhit && h < 4; h++) if (L->hit_t[h] >= tr->turn - 1 && seq(L->hit_sp[h], target) && L->hit_o[h] > from) from = L->hit_o[h];
    for (int i = L->obs.n - 1; i >= from && L->obs.v[i].turn >= tr->turn - 1; i--)
        if (!strcmp(L->obs.v[i].k, "growl") && L->obs.v[i].has_what && seq(L->obs.v[i].what, target) && !L->obs.v[i].attacked) k = i;
    if (k >= 0) L->obs.v[k].attacked = 1;
    return k >= 0;
}
void lk_obs_what(Tracker *tr, const char *k, S what) { int i = add(tr, k); tr->luck->obs.v[i].has_what = 1; tr->luck->obs.v[i].what = what; }

/* the hunger ledger: a meal's end, WHAT was eaten as the messages name it, finished or stopped; and its first bite */
/* the item the eat prompt chose, when the tracker can tell (the letter, or a single candidate): as it was before the bite */
static TItem *eat_item(Tracker *tr) {
    Sel *s = tr->sel;
    if (!s || !seqc(s->verb, "eat")) return NULL;
    if (s->has_removed && s->removed) return s->removed;
    return s->letter ? inv_get(tr, s->letter) : s->ncands == 1 ? inv_get(tr, s->cands[0]) : NULL;
}
static int eat_recent(Tracker *tr) {
    struct Luck *L = tr->luck;
    return L->eat_prompt && (L->eat_on || tr->turn - L->eat_prompt <= 60);
}
/* the item a meal is of: its letter when the eat prompt's choice is known, '@' for a floor item; partly eaten from the
   item's text or the floor prompt */
static void meal_item(Tracker *tr, LObs *o, S what) {
    struct Luck *L = tr->luck;
    Sel *s = tr->sel;
    if (eat_recent(tr) && L->eat_floor) { o->let = '@'; o->partial = L->eat_partial; }
    else if (s && seqc(s->verb, "eat") && s->letter) {
        TItem *it = eat_item(tr);
        o->let = s->letter;
        o->guess = has(s->how, "-tie");
        o->partial = it && it->d && it->d->partly_eaten;
    }
    if (what.p && has(what, "partly eaten")) o->partial = 1;
    o->pf = NONE;
    if (eat_recent(tr)) { o->rot = L->eat_rot; o->ko = L->eat_ko; o->pf = L->eat_f; }
    if (!what.p && o->let == '@') o->what = L->eat_what;
}
int lk_meal(Tracker *tr, S what, int done, int64_t t0) {
    struct Luck *L = tr->luck;
    int i = add(tr, "meal");
    LObs *o = &L->obs.v[i];
    if (eat_recent(tr) && (t0 == NONE || L->eat_prompt > t0)) t0 = L->eat_prompt;
    o->meal = 1; o->done = done; o->t0 = t0; o->has_what = 1; o->what = what;
    meal_item(tr, o, what);
    int last = tr->cur_i;  /* the frame's last message: a --More-- there holds the turn counter at the turn of the message */
    while (last >= 0 && last + 1 < tr->nmsgs && tr->msgs[last + 1]->f == tr->f) last++;
    o->held = last >= 0 && tr->msgs[last]->more;
    /* eat.c eatfood: a floor meal's item no longer under the hero (a teleport) stops the meal at its next move with no bite
       (1). The frame a --More-- held just before the stop's words shows whether the hero had left by then; with none, the stop
       may also have come first, the hero leaving after it (2) */
    if (!done && o->let == '@' && o->pf >= 0 && o->pf < tr->nscenes && tr->f < tr->nscenes) {
        const Scene *a = &tr->scenes[o->pf], *b = &tr->scenes[tr->f];
        if (a->cy >= 0 && b->hy >= 0 && (a->depth != b->depth || a->cy != b->hy || a->cx != b->hx)) {
            const Msg *pm = tr->cur_i > 0 ? tr->msgs[tr->cur_i - 1] : NULL;
            const Scene *c = pm && pm->more && pm->f == tr->f - 1 ? &tr->scenes[tr->f - 1] : NULL;
            o->moved = !c || c->depth != a->depth || c->cy != a->cy || c->cx != a->cx ? 2 : c->c[24] != '@';
        }
    }
    L->eat_on = 0;
    return i;
}
void lk_meal_let(Tracker *tr, int i, int let) {
    if (!let) return;
    tr->luck->obs.v[i].let = let;
    if (tr->sel && tr->sel->letter == let && has(tr->sel->how, "-tie")) tr->luck->obs.v[i].guess = 1;
}

/* the item an eat prompt turns out to have chosen (select.c resolve_sel_letter, often from a later listing): its text, for the
   sitting that prompt began */
void lk_mealitem(Tracker *tr, S text, int let, int64_t pf) {
    int i = add(tr, "mealitem");
    LObs *o = &tr->luck->obs.v[i];
    o->has_what = 1; o->what = text; o->let = let; o->partial = text.p && has(text, "partly eaten"); o->pf = pf;
}
/* a meal's first bite of a sitting; RES 1 "You resume your meal.", 2 its last bite */
static void bite(Tracker *tr, S what, int res) {
    struct Luck *L = tr->luck;
    int i = add(tr, "bite");
    LObs *o = &L->obs.v[i];
    o->has_what = 1; o->what = what; o->res = res; o->t0 = L->eat_prompt ? L->eat_prompt : NONE;
    o->whole = tr->whole_bite == tr->f;
    L->eat_on = 1;
    meal_item(tr, o, what);
}
void lk_bite(Tracker *tr, S what) { bite(tr, what, 0); }
static void fbite(Tracker *tr, S what) { bite(tr, what, 0); tr->luck->obs.v[tr->luck->obs.n - 1].whole = 1; } /* eat.c fprefx: not yet bitten */
int lk_unbitten(Tracker *tr) { return tr->luck->eat_prompt && !tr->luck->eat_on; }

static int verb_in(S v, const char *a, const char *b) { return seqc(v, a) || (b && seqc(v, b)); }

/* what the object of the current selection reads as: its text, or the candidates' texts when the letter is unknown */
static void sel_text(Tracker *tr, const char *va, const char *vb, LObs *o) {
    Sel *s = tr->sel;
    o->has_what = o->has_cands = 1;
    o->what = (S){0}; o->ncands = -1;
    if (!s || !verb_in(s->verb, va, vb) || s->stale) return;
    if (s->has_removed && s->removed) { o->what = s->removed->t; return; }
    TItem *it = s->letter ? inv_get(tr, s->letter) : NULL;
    if (it) { o->what = it->t; return; }
    o->cands = aalloc(&tr->A, (s->ncands + 1) * sizeof(S));
    o->ncands = 0;
    for (int i = 0; i < s->ncands; i++) if ((it = inv_get(tr, s->cands[i]))) o->cands[o->ncands++] = it->t;
}

/* the letter typed is not shown: one of the gems carried */
static void gems(Tracker *tr, LObs *o) {
    if (o->what.p) return;
    int n = 0;
    EACH(tr, it) n += it->c == '*';
    if (!n) return;
    o->cands = aalloc(&tr->A, n * sizeof(S));
    o->ncands = 0;
    EACH(tr, it) if (it->c == '*') o->cands[o->ncands++] = it->t;
}

static int word(S s, const char *w) {
    S nd = sc(w);
    for (int i = sfind(s, nd, 0); i >= 0; i = sfind(s, nd, i + 1))
        if ((!i || !IS_WORD[s.p[i - 1]]) && (i + nd.n == s.n || !IS_WORD[s.p[i + nd.n]])) return 1;
    return 0;
}

/* uhitm.c hmon_hitmon: a hit counts against the weaponless conduct when the wielded item is a weapon or a weapon-tool; a kit
   weapon at 'a' no line has shown (a Barbarian's draw) is the one u_init.c ini_inv wielded, until the hero is seen without it */
static int wielding_weapon(Tracker *tr) {
    EACH(tr, it) if (has_slot(it, W_WEAPON)) {
        S b = it->d ? dn_singular(&tr->T, it->d->base) : (S){0};
        return it->c == ')' || (b.p && (seqc(b, "pick-axe") || seqc(b, "unicorn horn") || seqc(b, "grappling hook")));
    }
    TItem *a = inv_get(tr, 'a');
    return a && a->k == K_TEMPLATE && a->c == ')' && !a->d && !tr->luck->bare;
}
/* uhitm.c attack: the first blow with a launcher, missile or non-weapon names it (yname), or the bare hands */
static int bash_weapon(Tracker *tr, S t) {
    S w = strip(sub(t, sfind(t, sc(" with "), 0) + 6, t.n - (endsc(t, ".") ? 1 : 0)));
    if (startsc(w, "your ")) w = sub(w, 5, w.n);
    if (endsc(w, " hands")) return 0;
    Name d;
    dn_parse(&tr->T, w, &d);
    S b = d.base.p ? dn_singular(&tr->T, d.base) : w;
    const Obj *o = b.p && b.n ? dn_obj_lookup(&tr->T, b) : NULL;
    return o && (o->cls == ')' || !strcmp(o->name, "pick-axe") || !strcmp(o->name, "unicorn horn") || !strcmp(o->name, "grappling hook"));
}

/* the corpse a sacrifice took: the one on the altar the hero said yes to, else the one chosen from the pack */
static void offered(Tracker *tr, LObs *o) {
    struct Luck *L = tr->luck;
    Sel *s = tr->sel;
    int sac = L->has_sac;
    L->has_sac = 0;
    if (sac && tr->f - L->sac_f <= 12 && !(s && seqc(s->verb, "sacrifice") && s->f > L->sac_f)) {
        o->has_what = o->has_cands = 1;
        o->what = L->sac; o->ncands = -1;
        tr->conduct[CD_GNOSTIC]++; /* pray.c dosacrifice: a corpse offered from the altar (one from the pack counts at its prompt) */
        return;
    }
    sel_text(tr, "sacrifice", NULL, o);
    int n = 0;
    for (int i = 0; i < o->ncands; i++) {
        S c = o->cands[i];
        if (c.p && c.n && has(c, "corpse") && !word(c, "lizard") && !word(c, "lichen")) o->cands[n++] = c;
    }
    if (o->ncands > 0) o->ncands = n;
}

/* potion.c peffects: what a drink gives the hunger count. Uncursed water rnd(10); booze 10 x (2 + bcsign), cursed when the hero
   passes out; fruit juice (diluted: "reconstituted") 10 x (2 + bcsign), halved diluted, and see invisible, which says the
   same, nothing. The potion's text, when the drink's item is known, settles type, blessing and dilution */
static void drink_nut(Tracker *tr, S t) {
    struct Luck *L = tr->luck;
    LObs x = {0};
    sel_text(tr, "drink", NULL, &x);
    S w = x.what;
    int known = w.p && w.n, bl = known && word(w, "blessed"), un = known && word(w, "uncursed"), cu = known && word(w, "cursed"),
        juice = known && has(w, "fruit juice"), seeinv = known && has(w, "see invisible"), dil = known && has(w, "diluted");
    int i = add(tr, "drinknut");
    LObs *o = &L->obs.v[i];
    if (startsc(t, "This tastes like water.")) { o->nt = 5; o->nlo[0] = 1; o->nhi[0] = 10; o->nnut = 1; return; }
    if (startsc(t, "Ooph!")) {
        L->booze = i;
        if (bl || un) { o->nt = o->nlo[0] = o->nhi[0] = bl ? 30 : 20; o->nnut = 1; }
        else if (cu) { o->nt = o->nlo[0] = o->nhi[0] = 10; o->nnut = 1; }
        else { o->nt = 20; o->nlo[0] = o->nhi[0] = 20; o->nlo[1] = o->nhi[1] = 30; o->nnut = 2; }
        return;
    }
    int rotten = startsc(t, "Yecch!"), d = has(t, "reconstituted") || dil, k = 0;
    int64_t v[6] = {0};
    if (!seeinv) {
        if (rotten) { v[k++] = d ? 5 : 10; if (!d && !known) v[k++] = 5; }
        else {
            if (!bl) v[k++] = d ? 10 : 20;
            if (!un) v[k++] = d ? 15 : 30;
        }
    }
    if (!juice) v[k++] = 0;
    o->nt = v[0];
    for (int j = 0; j < k; j++) o->nlo[j] = o->nhi[j] = v[j];
    o->nnut = k;
}

/* "You begin praying to X.": X is the altar's god (pray.c can_pray: p_aligntyp), so 1 one of another alignment (the record
   counts half), 2 the opposite one (the record counts negated), 0 the hero's own or a pantheon not known (a Priest's) */
static int pray_altar(Tracker *tr, S t) {
    const char *al = tr->stats.align;
    int ai = !al ? 0 : !strcmp(al, "Lawful") ? 1 : !strcmp(al, "Neutral") ? 2 : !strcmp(al, "Chaotic") ? 3 : 0;
    int k = sfind(t, sc("You begin praying to "), 0);
    if (!ai || k < 0 || !tr->hero.role.p) return 0;
    S god = sub(t, k + 21, t.n);
    if (god.n && god.p[god.n - 1] == '.') god.n--;
    for (int g = 0; g < LEN(GODS); g++) {
        if (!seqc(tr->hero.role, GODS[g][0])) continue;
        for (int j = 1; j <= 3; j++) if (j != ai && seqc(god, GODS[g][j])) return (j - ai == 2 || ai - j == 2) ? 2 : 1;
    }
    return 0;
}

/* priest.c priestname: "<kind> of <god>" with the god the hero's own (role.c's pantheon, the alignment the status line shows) */
static int own_god_minion(Tracker *tr, S who) {
    const char *al = tr->stats.align;
    int ai = !al ? 0 : !strcmp(al, "Lawful") ? 1 : !strcmp(al, "Neutral") ? 2 : !strcmp(al, "Chaotic") ? 3 : 0;
    for (int g = 0; ai && tr->hero.role.p && g < LEN(GODS); g++) {
        if (!seqc(tr->hero.role, GODS[g][0])) continue;
        int n = (int) strlen(GODS[g][ai]);
        return who.n > n + 4 && endsc(who, GODS[g][ai]) && !memcmp(who.p + who.n - n - 4, " of ", 4);
    }
    return 0;
}

void lk_observe(Tracker *tr, S t) {
    struct Luck *L = tr->luck;
    L->nmsg++;
    /* the hunger ledger: the first bite of a meal, by the messages eat.c fprefx prints for it (the "This X is delicious"
       family is a rule, h_eat_name); rotten food halves the meal (eat.c: consume_oeaten(otmp, 1) after "Blecch!") */
    /* an altar's alignment: under the hero (invent.c dfeature_at) or at the cursor (pager.c lookat) */
    int un = has(t, "altar to ") ? has(t, "(unaligned)") : has(t, "unaligned altar") || has(t, "unaligned high altar");
    if (un || (has(t, "altar to ") && has(t, ") here.")) || has(t, "chaotic altar") || has(t, "neutral altar") || has(t, "lawful altar") ||
        has(t, "chaotic high altar") || has(t, "neutral high altar") || has(t, "lawful high altar") ||
        startsc(t, "The altar is stained with ")) {  /* pray.c dosacrifice: stained, it is chaotic */
        int i = add(tr, "altar");
        L->obs.v[i].un = un;
    }
    if (has(t, "Thou shalt pay, infidel!")) add(tr, "infidel");  /* pray.c altar_wrath */
    if (has(t, "altar to ") && endsc(t, ") here.")) {
        static const char *const AL[] = {"lawful", "neutral", "chaotic", "unaligned"};
        L->altar_al = NULL;
        for (int q = 0; q < 4; q++) if (has(t, AL[q])) L->altar_al = AL[q];
    }
    if (startsc(t, "You offer the Amulet of Yendor to ")) {  /* pray.c dosacrifice: the god of the hero's own alignment grants ascension */
        int i = add(tr, "amulet_offer");
        L->obs.v[i].same = L->altar_al && tr->stats.align && !strcasecmp(L->altar_al, tr->stats.align);
    }
    if (startsc(t, "Your mind oscillates ")) {  /* do_wear.c Helmet_on: the helm being worn is one of opposite alignment */
        tr->hooa_t = tr->turn;
        for (int i = 0; i < tr->inv.n; i++) {
            TItem *it = inv_get(tr, tr->inv.order[i]);
            for (int k = 0; it && k < it->nw; k++) if (it->w[k] == S_HELMET) tr->hooa = tr->inv.order[i];
        }
    }
    if (startsc(t, "Your stomach feels content")) lk_obs(tr, "stomach"); /* a prayer fixed hunger: pray.c fix_worst_trouble, 900 */
    if (seqc(t, "You are surrounded by a golden glow.")) lk_obs(tr, "glow"); /* pray.c pleased: hunger raised to 900 (init_uhunger) */
    /* the prayer's outcome when its messages are hidden: pray.c dopray says "shimmering light" at once only when the prayer will
       succeed (p_type 3, not blind); "You finish your prayer." then stands alone before a hidden failure */
    if (startsc(t, "You begin praying to ")) {
        L->pray_t = tr->turn; L->pray_done = L->pray_lit = 0;
        L->pray_major = hunger_major(tr->stats.hunger) ? 1 : hp_low(tr) ? 2 : 0;
    } else if (startsc(t, "You are surrounded by a shimmering light") && L->pray_t != NONE && !L->pray_done) pray_inferred(tr, "pray_ok");
    else if (startsc(t, "You finish your prayer") && L->pray_t != NONE && !L->pray_done) {
        int blind = 0;
        for (int i = 0; i < tr->stats.nconds; i++) if (tr->stats.conds[i] == COND_BLIND) blind = 1;
        if (!blind) pray_inferred(tr, "pray_end");
    }
    if (startsc(t, "You feel guilty about losing your pet")) lk_obs(tr, "pet_lost"); /* hack.c: the pet died in a trap the hero moved it into, ugangr++ and -15 */
    if (has(t, "rewarded for thy devotion")) lk_obs(tr, "devotion"); /* priest.c: the only source of divine protection */
    if (startsc(t, "You're having a hard time getting all of it down")) { /* eat.c lesshungry: u.uhunger >= 1500 */
        if (eat_recent(tr) && !L->eat_on) { /* a meal fprefx had no word for: its bites began at the prompt */
            TItem *it = L->eat_floor ? NULL : eat_item(tr);
            S what = L->eat_floor ? L->eat_what : it ? it->t : (S){0};
            if (!what.p && !L->eat_floor) { /* fprefx is silent on a whole food ration at 700 and over, and on no other meal this long */
                LObs x = {0};
                sel_text(tr, "eat", NULL, &x);
                for (int i = 0; i < x.ncands && !what.p; i++) if (x.cands[i].p && has(x.cands[i], "food ration") && !has(x.cands[i], "partly eaten")) what = sc("food ration");
            }
            lk_bite(tr, what);
        }
        lk_obs(tr, "hardtime");
    }
    if (startsc(t, "You are surrounded by a shimmering light")) lk_obs(tr, "light"), L->pray_lit = 1; /* pray.c dopray: u.uinvulnerable, no hunger while praying */
    /* pray.c pleased: p_type 3 (or 2 at a cross-aligned altar) is pleased, and 3 was invulnerable as it prayed though a blind hero
       saw no light */
    if (startsc(t, "You feel that ") && L->pray_t != NONE && !L->pray_lit && tr->turn - L->pray_t <= 6 && !(L->altar_al && tr->stats.align && strcasecmp(L->altar_al, tr->stats.align))
        && (endsc(t, " is well-pleased.") || endsc(t, " is pleased.") || endsc(t, " is satisfied.") || endsc(t, " is pleased as punch.")
            || endsc(t, " is ticklish.") || endsc(t, " is full.")))
        lk_obs(tr, "light"), L->pray_lit = 1;
    if (startsc(t, "You faint from lack of food")) lk_obs(tr, "faint");
    /* potion.c potionbreathe, uhitm.c passive, mhitu.c AD_PLYS: helpless (nomul), so a meal's occupation has no move */
    if (endsc(t, " seems to be holding you.") || startsc(t, "You are frozen by ")) lk_obs(tr, "frozen");
    /* polyself.c rehumanize: a form lost to harm (mhitu.c and the like) changes the load after the turn's gethungry (allmain.c
       moveloop: once-per-turn things come before any move of the turn shown); a prayer's (pray.c fix_worst_trouble) spends none */
    if (startsc(t, "You return to ") && endsc(t, " form!") && !(tr->cur_i > 0 && seqc(tr->msgs[tr->cur_i - 1]->text, "You feel purified.")))
        lk_obs(tr, "late");
    if (startsc(t, "You regain consciousness") || startsc(t, "You are conscious again")) lk_obs(tr, "wake");
    /* timeout.c fall_asleep and its callers: asleep, the hero is Unaware (trap.c unconscious) until the wake-up message */
    if (startsc(t, "You are put to sleep") || has(t, " gaze makes you very sleepy") || startsc(t, "A cloud of gas puts you to sleep")
        || startsc(t, "The sleep ray hits you") || startsc(t, "You suddenly fall asleep") || startsc(t, "You fall asleep")
        || has(t, "as you fall asleep") || startsc(t, "This book is so dull") || startsc(t, "You pass out"))
        lk_obs(tr, "sleep");
    if (startsc(t, "You wake up") || startsc(t, "The combat suddenly awakens you") || startsc(t, "You awake with a headache")
        || startsc(t, "The explosion awakens you") || startsc(t, "Suddenly you wake up") || startsc(t, "You can move again"))
        lk_obs(tr, "wake");
    if (startsc(t, "What do you want to eat")) { L->eat_prompt = tr->turn; L->eat_f = tr->f; L->eat_floor = L->eat_partial = L->eat_on = L->eat_rot = L->eat_ko = 0; }
    else if ((startsc(t, "There is ") || startsc(t, "There are ")) && (has(t, "; eat it?") || has(t, "; eat one?"))) {
        L->eat_prompt = tr->turn; L->eat_floor = 1; L->eat_partial = has(t, "partly eaten"); /* the meal that follows began here */
        L->eat_on = L->eat_rot = L->eat_ko = 0; L->eat_f = tr->f;
        int a = startsc(t, "There is ") ? 9 : 10, z = sfind(t, sc(" here; eat "), 0);
        L->eat_what = z > a ? sub(t, a, z) : (S){0};
    }
    if (startsc(t, "This tastes like water.") || startsc(t, "Ooph!  This tastes like ") || (startsc(t, "This tastes like ") && endsc(t, " juice."))
        || startsc(t, "Yecch!  This tastes rotten."))
        drink_nut(tr, t);
    if (startsc(t, "You pass out.") && L->booze >= 0 && L->obs.v[L->booze].f >= tr->f - 2) { /* potion.c: cursed booze, 10 */
        LObs *o = &L->obs.v[L->booze];
        o->nt = o->nlo[0] = o->nhi[0] = 10; o->nnut = 1;
    }
    if (startsc(t, "You fail to cast the spell correctly")) lk_obs(tr, "castfail"); /* spell.c: half the power, the whole hunger */
    if (has(t, "draining your energy") || startsc(t, "You feel drained") || startsc(t, "You feel your magical energy drain away"))
        lk_obs(tr, "endrain"); /* power lost, no spell cast (trap.c drain_en) */
    if (startsc(t, "You resume the last bite")) bite(tr, (S){0}, 2);
    else if (startsc(t, "You resume your meal")) bite(tr, (S){0}, 1);
    /* eat.c doeat: a partly eaten item that is not the meal last stopped */
    else if (startsc(t, "You begin eating ") && has(t, "partly eaten")) lk_bite(tr, sub(t, 17, t.n - 1));
    else if (startsc(t, "You eat ") && has(t, "partly eaten")) lk_bite(tr, sub(t, 8, t.n - 1));
    else if (startsc(t, "This food really hits the spot") || startsc(t, "This satiates your ")) fbite(tr, sc("food ration"));
    else if (startsc(t, "Mmm, tripe") || startsc(t, "Yak - dog food")) fbite(tr, sc("tripe ration"));
    else if (startsc(t, "A little goes a long way") || startsc(t, "!#?&* elf kibble")) fbite(tr, sc("lembas wafer"));
    else if (startsc(t, "My, this is a ")) fbite(tr, sc("slime mold"));
    else if (seqc(t, "Core dumped.")) fbite(tr, sc("apple")); /* an apple or a pear: objects.c, the same meal */
    else if (startsc(t, "Ugh.  Rotten egg.") || startsc(t, "Ugh. Rotten egg.")) fbite(tr, sc("egg")); /* eat.c fprefx: a stale egg, eaten all the same */
    else if (startsc(t, "Blecch!  Rotten food!") || startsc(t, "Blecch! Rotten food!")) { /* eat.c rottenfood: no other first-bite message */
        TItem *it = L->eat_floor ? NULL : eat_item(tr);
        L->eat_rot = 1;
        lk_bite(tr, L->eat_floor ? L->eat_what : it ? it->t : (S){0});
        if (!L->eat_floor && !it) { /* the prompt's answer is not shown: the items it offered */
            LObs *o = &L->obs.v[L->obs.n - 1];
            sel_text(tr, "eat", NULL, o);
            o->has_what = 1; o->what = (S){0};
        }
    }
    else if (startsc(t, "The world spins and ")) { /* ... and no bite at all; a pack meal's end is h_rotten_dark's */
        L->eat_ko = 1;
        if (L->eat_floor && L->eat_on) lk_meal(tr, L->eat_what, 0, NONE);
    }
    else if (startsc(t, "You're finally finished")) lk_meal(tr, (S){0}, 1, NONE); /* eat.c done_eating after the hard-time warning */
    else if (seqc(t, "You vomit!")) lk_obs(tr, "vomit");
    /* the hunger ledger: each melee attack spends a turn's nutrition again (hack.c overexertion, called by attack()). A kill
       prints only "You kill": it was a melee attack unless a missile, ray or kick ("The dagger hits", "You kick") landed before
       it in the same command, or an explosion caught the monster */
    {
        Msg *m = tr->cur_msg;
        if (L->atk_f >= 0 && m->f != L->atk_f) L->atk_f = m->f == L->atk_f + 1 && L->atk_more ? m->f : -1; /* an attack's messages: one frame,
                                                                                   or the next after its --More-- */
        if (m->src == 0 && m->page != L->page) {
            if (!L->chain) L->ranged = 0, L->zap = 0, L->mzap = 0, L->blast = 0, L->said = 0, L->aim = 0, L->mthrow = 0, L->imm = 0;
            L->page = m->page;
        }
        L->chain = m->more || m->prompt || endsc(t, "?");
        /* ... as is one after a frame with no message that left the cursor on the hero: the game waited there for a command,
           and what a prompt before it began came to nothing it had words for (a missile's flight one cell west of the
           hero leaves the cursor there too, where a recording has a frame for each step of it) */
        if (tr->f != L->msg_f) { L->msg_f0 = L->msg_f; L->msg_f = tr->f; }
        if (tr->f > 0 && tr->f <= tr->nscenes && L->msg_f0 != tr->f - 1 && tr->scenes[tr->f - 1].hy >= 0) L->ranged = 0;
        /* explode.c: a gas spore the hero kills explodes (mon.c xkilled), and "You kill it!" is all an unseen victim prints; a seen
           one is first "caught in the gas spore's explosion!" */
        int blast = L->blast;
        if (seqc(t, "You kill the gas spore!") || has(t, " is caught in the ") || endsc(t, " is hit by a boulder!")) L->blast = 1; /* ... a scroll of earth's boulders (read.c drop_boulder_on_monster) */
        /* a missile or ray of the hero's landing: "The dagger hits the gnome.", not a monster's at the hero ("The wand misses you.").
           A thrown weapon that kills prints only "You kill" (uhitm.c hmon_hitmon), so a kill after a single missile's landing
           is the hero's next blow, in melee (a Fast hero acts twice a turn); a volley's "The 2nd dagger hits" and a ray's
           "The bolt of fire hits" may still be killing */
        if ((startsc(t, "You hear a ") && endsc(t, " zap.")) || (has(t, " zaps ") && !startsc(t, "You "))) L->mzap = 1;
        if (!startsc(t, "You ") && (has(t, " throws ") || has(t, " shoots "))) L->mthrow = 1;
        if (!L->mzap && (startsc(t, "The spell hits ") || startsc(t, "The spell misses ") || startsc(t, "The wand hits ") || startsc(t, "The wand misses ")
                         || endsc(t, " shudders!") || endsc(t, " suddenly seems weaker!"))) L->imm = 1;
        if (startsc(t, "What do you want to throw") || startsc(t, "What do you want to fire") || startsc(t, "What do you want to zap")
            || startsc(t, "In what direction") || startsc(t, "Choose which spell") || startsc(t, "You throw ") || startsc(t, "You shoot ")
            || startsc(t, "You fire ")) L->aim = 1, L->mthrow = 0;
        int landed = startsc(t, "The ") && (has(t, " hits ") || has(t, " hit ") || has(t, " misses ") || has(t, " miss "))
                     && !endsc(t, " you.") && !endsc(t, " you!") && !(L->mzap && startsc(t, "The wand "));
        int ray = landed && (has(t, "bolt of ") || has(t, " ray ") || has(t, "magic missile") || has(t, "spell ") || startsc(t, "The wand "));
        int volley = landed && t.n > 6 && t.p[4] >= '0' && t.p[4] <= '9';
        if (landed || startsc(t, "You kick ") || startsc(t, "You throw ") || startsc(t, "You shoot ") || startsc(t, "You fire ")
            || startsc(t, "What do you want to throw") || startsc(t, "What do you want to fire") || startsc(t, "What do you want to zap")
            || startsc(t, "In what direction") || startsc(t, "Choose which spell")) {
            L->ranged = 1; /* a killing throw prints only "You kill": the prompt is its sign */
            L->missile_resolved = landed && !ray && !volley;
            if (ray || startsc(t, "What do you want to zap") || startsc(t, "Choose which spell")) L->zap = 1;
        }
        /* dothrow.c breakobj: a mirror the hero's own throw, kick or force bolt broke (hero_breaks), as breakmsg tells one seen */
        int mine = L->ranged && !L->mzap;
        if (mine && endsc(t, " into a thousand pieces!") && (has(t, "mirror") || has(t, "looking glass"))) add(tr, "mirror");
        if (mine && seqc(t, "You hear something shatter!")) add(tr, "shatter");  /* ... and one unseen names nothing */
        /* sit.c rndcurse (a spell, the Wizard, an angry god, a spellbook), read.c's confused scroll, fountain.c's foul water */
        if (startsc(t, "You feel a malignant aura surround you") || endsc(t, " glow surrounds you.") || (startsc(t, "You notice a ") && endsc(t, " glow surrounding you."))
            || seqc(t, "You feel as if you need some help.") || seqc(t, "You feel like you need some help.") || seqc(t, "This water's no good!")) add(tr, "curse");
        /* trap.c sokoban_guilt: what costs Luck on a Sokoban level with holes left and says nothing of it (the ledger knows the
           level): squeezing past a boulder (hack.c), breaking one (zap.c fracture_rock), a scroll of earth (read.c), recoil
           (dothrow.c hurtle), a jump (apply.c) */
        if (seqc(t, "However, you can squeeze yourself into a small opening.") || (startsc(t, "However, you ") && has(t, "easily p"))
            || (!L->mzap && seqc(t, "The boulder falls apart.")) || (mine && seqc(t, "You hear a crumbling sound."))
            || (startsc(t, "The ") && (endsc(t, " rumbles around you!") || endsc(t, " rumbles above you!")))
            || seqc(t, "You hurtle in the opposite direction.") || seqc(t, "You float in the opposite direction.")
            || (startsc(t, "Where do you want to jump?") && sc_jumped(tr, tr->f))) add(tr, "soko");
        int kill = startsc(t, "You kill ") || startsc(t, "You destroy ");
        int melee_kill = kill && !blast && !(L->ranged && !L->missile_resolved);
        /* uhitm.c hmon_hitmon: a blow told in words of its own has no "You hit", and the "You kill" after it is the same blow: a
           two-handed one shattering the monster's weapon, a bare-handed one staggering it, a Rogue's from behind, a joust, a
           boomerang breaking */
        int said = endsc(t, " from the force of your blow!") || endsc(t, " from your powerful strike!") || (startsc(t, "You strike ") && endsc(t, " from behind!"))
                   || startsc(t, "You joust ") || (startsc(t, "As you hit ") && has(t, " breaks into splinters"));
        int divide = has(t, " divides as you hit it"); /* ... as a pudding dividing has none, and lives */
        int same = melee_kill && L->said;
        if (kill) L->said = 0;
        if (said) L->said = 1;
        int blow = startsc(t, "You hit ") || startsc(t, "You smite ") || (melee_kill && !same) || said || divide;
        int form = (startsc(t, "You bite ") && !startsc(t, "You bite right ")) || startsc(t, "You sting ") || startsc(t, "You head butt ")
                   || startsc(t, "Your tentacles suck "); /* uhitm.c hmonas: a polymorphed form's blows */
        if ((blow || form || startsc(t, "You miss ") || startsc(t, "You just miss")) && L->atk_f < 0) lk_obs(tr, "attack"), L->atk_f = m->f; /* once an
                                                                                   attack(): a form's or two weapons' blows, and a kill after a form's blow */
        /* dokick.c maybe_kick_monster: a kick at a monster spends as a blow does (overexertion), told as kick_monster tells it */
        if ((startsc(t, "You kick ") && endsc(t, ".") && !startsc(t, "You kick at ") && !seqc(t, "You kick the door.")
             && !seqc(t, "You kick the altar.") && !seqc(t, "You kick the fountain.") && !seqc(t, "You kick something.")
             && !has(t, " with your bare "))
            || seqc(t, "Your clumsy kick does no damage.") || startsc(t, "Floating in the air, you miss wildly")
            || startsc(t, "Your kick passes harmlessly through "))
            if (L->atk_f < 0) lk_obs(tr, "attack"), L->atk_f = m->f;
        if (L->atk_f == m->f) L->atk_more = m->more;
        /* the conducts (u.uconduct): every kill of the hero's own (mon.c xkilled killcount); a hit with a wielded weapon (a
           killing blow prints "You kill" in place of "You hit") */
        /* "The poison was deadly...": the hero's poisoned weapon killed with no other message (uhitm.c hmon_hitmon); a
           monster's that kills another is followed by "X is killed!" (mthrowu.c ohitmon) */
        if (startsc(t, "You are empty ") || startsc(t, "You are now empty ") || startsc(t, "You find you must ")) L->bare = 1; /* wield.c, polyself.c drop_weapon */
        int poison = seqc(t, "The poison was deadly...");
        if (L->poison && (endsc(t, " is killed!") || endsc(t, " is destroyed!"))) tr->conduct[CD_KILLS]--;
        L->poison = poison;
        if (kill || poison) tr->conduct[CD_KILLS]++;
        if (startsc(t, "You can't resist the temptation to mimic ")) tr->conduct[CD_POLYSELF]++;  /* eat.c cpostfx: a mimic's corpse */
        if (startsc(t, "You begin bashing monsters with ") || startsc(t, "You begin striking monsters with ")) { L->bash = bash_weapon(tr, t); L->bash_t = tr->turn; }
        if (blow && (L->bash_t != NONE && tr->turn - L->bash_t <= 1 ? L->bash : wielding_weapon(tr))) tr->conduct[CD_WEAPHIT]++;
    }
    /* the alignment ledger: a kill names its victim (mon.c xkilled adjusts the record by the monster's worth); the prompt before
       attacking a peaceful names one that was peaceful */
    if (startsc(t, "You kill ") || startsc(t, "You destroy ")) L->kill_f = tr->f;
    /* mon.c xkilled: a victim its amulet of life saving or a vampire's rising kept alive returns before the record and Luck move */
    if (seqc(t, "Maybe not...") || endsc(t, " medallion begins to glow!") || (has(t, " suddenly ") && has(t, " and rises as ")))
        for (int j = L->obs.n - 1; j >= 0 && L->obs.v[j].f >= tr->f - 2; j--)
            if (!strcmp(L->obs.v[j].k, "kill")) {
                S w = L->obs.v[j].what, w1 = startsc(w, "the ") ? sub(w, 4, w.n) : w;
                if (seqc(t, "Maybe not...") || (w1.n && sfind(t, w1, 0) >= 0)) L->obs.v[j].saved = 1;
                break;
            }
    if (startsc(t, "Wait!  There's ") && endsc(t, " there you can't see!")) L->wait_f = tr->f;
    /* vault.c invault: a lawful hero who answers the guard with other than the hero's name lied (-1); getlin asks again while
       the answer is empty, and an answer typed would follow the prompt on its line (prob: one shown, which may be the name) */
    if (startsc(t, "\"Hello stranger, who are you?\" -") || startsc(t, "You are required to supply your name. -")) {
        int n = L->obs.n;
        if (!(n && !strcmp(L->obs.v[n - 1].k, "liar") && L->obs.v[n - 1].turn == tr->turn)) {
            int i = add(tr, "liar");
            L->obs.v[i].prob = !endsc(t, " -");
        }
    }
    /* shk.c: robbing a shop (but a Rogue), a Knight digging in one, refusing to pay for damage: -sgn(alignment) */
    if (startsc(t, "You stole ") && endsc(t, " worth of merchandise.")) lk_obs(tr, "stole");
    if (seqc(t, "You feel like a common thief.")) lk_obs(tr, "thief");
    if (startsc(t, "Time stands still while you and ")) lk_obs(tr, "seduced");  /* mhitu.c doseduce: a chaotic +1 */
    if (seqc(t, "\"Oh, yes!  You'll pay!\"")) lk_obs(tr, "thief");
    if (startsc(t, "You feel more experienced") || startsc(t, "Yak - dog food!") || startsc(t, "Yuk, this water tastes awful"))
        L->exp_msg = 1; /* points gained with no kill: exper.c pluslvl, eat.c's tripe ration, fountain.c */
    if ((startsc(t, "You kill ") ? t.n > 10 : startsc(t, "You destroy ") && t.n > 13) && t.p[t.n - 1] == '!') {
        S what = sub(t, startsc(t, "You kill ") ? 9 : 12, t.n - 1);
        S who = startsc(what, "the ") ? sub(what, 4, what.n) : what;
        quiet_blow(tr, who, 0);  /* a kill with no blow told before it is the fight's first */
        int struck = 0;  /* the victim had struck at the hero: hostile as it died */
        for (int q = 0; q < L->nblow && q < 4; q++) if (seq(L->blow_sp[q], who)) L->blow_t[q] = -1000;
        for (int h = 0; h < L->natk && h < 8; h++) if (seq(L->atk_sp[h], who)) { struck |= L->atk_t[h] >= tr->turn - 30; L->atk_t[h] = -1000; }  /* its strikes spoke for it alone */
        growl_hit(tr, who);  /* the killing blow angered it first */
        prompt_hit(tr, who);
        int i = add(tr, "kill");
        L->blow_m = L->nmsg; L->blow_f = tr->f;
        L->obs.v[i].has_what = 1; L->obs.v[i].what = what;
        L->obs.v[i].far = L->zap || L->blast;
        L->obs.v[i].minion = own_god_minion(tr, who);
        L->obs.v[i].ray = L->zap && !L->blast && !L->imm;
        L->obs.v[i].hostile = struck;
        if (startsc(who, "poor ")) { /* mon.c xkilled names a tame victim so: the pets' view gives a named one's species */
            S sp = pt_species(tr, sub(who, 5, who.n));
            L->obs.v[i].pet = 1;
            if (sp.n) L->obs.v[i].what = sp;
        } else if (who.n && who.p[0] >= 'A' && who.p[0] <= 'Z' && !mon_sym(who)) { /* a name: a pet of the hero's gone wild */
            S sp = pt_species(tr, who);
            if (sp.n) { L->obs.v[i].pet = 2; L->obs.v[i].what = sp; }
        }
    } else if (startsc(t, "Really attack ") && t.n > 15) {
        int e = t.n;
        while (e > 14 && t.p[e - 1] != '?') e--;
        int i = add(tr, "peace_prompt");
        L->anger_m = L->nmsg;
        L->obs.v[i].has_what = 1; L->obs.v[i].what = sub(t, 14, e > 14 ? e - 1 : t.n);
        S sp = startsc(L->obs.v[i].what, "the ") ? sub(L->obs.v[i].what, 4, L->obs.v[i].what.n) : L->obs.v[i].what;
        if (pt_with(tr, sp)) L->obs.v[i].pet = 1;  /* mon.c setmangry leaves a tame monster be */
    } else if (startsc(t, "You hear the rumble of distant thunder")) { /* a pet killed, its kill message hidden: the pet seen last */
        int i = add(tr, "pet_killed");
        S sp = pt_last_species(tr);
        if (sp.n) { L->obs.v[i].has_what = 1; L->obs.v[i].what = sp; }
    } else if (t.n > 12 && endsc(t, " gets angry!")) { /* mon.c setmangry: a peaceful the hero attacked (humanoids, shopkeepers, guards) */
        int i = add(tr, "peace_attack");
        L->anger_m = L->nmsg;
        L->obs.v[i].has_what = 1; L->obs.v[i].what = sub(t, startsc(t, "The ") ? 4 : 0, t.n - 12);
    } else if ((startsc(t, "The ") && endsc(t, " turns to flee.")) || seqc(t, "\"Gasp!\"") || seqc(t, "\"Uh-oh.\"") || seqc(t, "\"Oh my!\"")
               || seqc(t, "\"What?\"") || seqc(t, "\"Why?\"")) {
        /* mon.c setmangry: a peaceful humanoid that saw the attack exclaims or flees and turns hostile (-1) with no "gets angry!" */
        int i = add(tr, "bystander");
        L->obs.v[i].late = L->blow_f == tr->f && L->blow_m > L->anger_m;  /* mon.c setmangry's bystanders come before the blow's own message */
        if (startsc(t, "The ")) { L->obs.v[i].has_what = 1; L->obs.v[i].what = sub(t, 4, t.n - 15); }
    } else if ((startsc(t, "The ") || startsc(t, "It ")) && t.n > 8 && t.p[t.n - 1] == '!') { /* or an animal's growl (sounds.c growl_sound) */
        static const char *const V[] = {" hisses!", " growls!", " roars!", " buzzes!", " squeals!", " screeches!", " neighs!", " wails!", " screams!", NULL};
        for (int v = 0; V[v]; v++)
            if (endsc(t, V[v]) && t.n > (startsc(t, "It ") ? 1 : 4) + (int) strlen(V[v])) {
                int i = add(tr, "growl");
                L->anger_m = L->nmsg;
                S sp = startsc(t, "It ") ? sc("it") : sub(t, 4, t.n - (int) strlen(V[v]));
                L->obs.v[i].has_what = 1; L->obs.v[i].what = sp;
                if (pt_with(tr, sp)) L->obs.v[i].pet = 1;
                for (int h = 0; h < L->nhit && h < 4; h++)  /* a miss tells itself before its wakeup (uhitm.c missum, dothrow.c tmiss) */
                    if (L->hit_t[h] >= tr->turn - 1 && seq(L->hit_sp[h], sp) && !L->hit_g[h]) { L->obs.v[i].attacked = 1; L->hit_g[h] = 1; break; }
                if (L->blast || tr->f - L->wait_f <= 1) L->obs.v[i].attacked = 1;  /* explode.c: the hero's blast angers each monster it leaves alive */
                break;
            }
    }
    if ((startsc(t, "The ") || startsc(t, "It ")) && t.p[t.n - 1] == '!') { /* mhitu.c hitmsg, missmu: a monster's blow at the hero */
        static const char *const AV[] = {" just misses!", " misses!", " bites!", " hits!", " kicks!", " stings!", " butts!", " touches you!", NULL};
        int o_ = startsc(t, "It ") ? 0 : 4;
        for (int v = 0; AV[v]; v++)
            if (endsc(t, AV[v]) && t.n > o_ + (int) strlen(AV[v])) {
                S sp = o_ ? sub(t, 4, t.n - (int) strlen(AV[v])) : sc("it");
                int h = L->natk % 8;
                for (int q = 0; q < L->natk && q < 8; q++) if (seq(L->atk_sp[q], sp)) h = q;
                if (h == L->natk % 8) L->natk++;
                L->atk_sp[h] = sp; L->atk_t[h] = tr->turn;
                break;
            }
    }
    {
        /* the monster the hero's blow landed on or missed ("You hit the pony!", "The dagger misses the pony."): a growl of its
           within the turn is setmangry's (-1); one with no blow is a bystander's or a pet's */
        S target = {0};
        if (startsc(t, "You hit ") || startsc(t, "You miss ") || startsc(t, "You just miss ") || startsc(t, "You smite ")) {
            int off = startsc(t, "You hit ") ? 8 : startsc(t, "You miss ") ? 9 : startsc(t, "You just miss ") ? 14 : 10;
            target = sub(t, off, t.n - 1);
        } else if (startsc(t, "The ") && t.n > 8 && (t.p[t.n - 1] == '.' || t.p[t.n - 1] == '!') && L->aim && !L->mthrow) {
            static const char *const HV[] = {" hits the ", " misses the ", " hit the ", " miss the ", NULL};
            for (int v = 0; HV[v]; v++) { int j = sfind(t, sc(HV[v]), 0); if (j > 0) { target = sub(t, j + (int) strlen(HV[v]), t.n - 1); break; } }
            if (!target.n && (endsc(t, " hits it.") || endsc(t, " misses it.") || endsc(t, " hit it.") || endsc(t, " miss it."))) target = sc("it");
        }
        if (startsc(target, "the ")) target = sub(target, 4, target.n);
        if (target.n) {
            int g = growl_hit(tr, target), h = L->nhit % 4;
            L->blow_m = L->nmsg; L->blow_f = tr->f;
            L->hit_sp[h] = target; L->hit_t[h] = tr->turn; L->hit_g[h] = g; L->nhit++;
            prompt_hit(tr, target);
            quiet_blow(tr, target, !startsc(t, "You ") && (has(t, " misses ") || has(t, " miss ")));
            L->hit_o[h] = L->obs.n;
        }
    }
    Cap cs, cc, cn, c;
    int sac = rx_match(&RX_luck_SAC, t, 0, &cs), catch = rx_search(&RX_luck_CATCH, t, 0, &cc), cons = rx_search(&RX_luck_CONSUMED, t, 0, &cn);
    S rest = cons ? sub(t, cn.v[1], t.n) : t;
    uint8_t ks[LEN(LUCK_P)];
    int nk = 0, outcome = 0;
    for (int i = 0; i < LEN(LUCK_P); i++) if (rx_search(LUCK_P[i].rx, rest, 0, &c)) { ks[nk++] = i; outcome |= LUCK_P[i].outcome; }
    if (!sac && !catch && !cons && !nk) { L->offer = -1; return; }
    if (sac) { L->sac = rx_group(t, &cs, 1); L->sac_f = tr->f; L->has_sac = 1; return; }
    if (catch) {
        S g1 = rx_group(t, &cc, 1), g2 = rx_group(t, &cc, 2);
        Sel *s = tr->sel;
        if (has(scat(&tr->T, g1.p ? g1 : S0, g2), "unicorn") ||
            (s && verb_in(s->verb, "throw", "fire") && tr->f - s->f <= 12)) {
            int k = add(tr, "gem");
            LObs *o = &L->obs.v[k];
            o->by = sdup(&tr->A, strip(scat3(&tr->T, g1.p ? g1 : S0, sc(" "), g2)));
            o->gem = rx_group(t, &cc, 3);
            sel_text(tr, "throw", "fire", o);
            gems(tr, o);
            L->gem = k;
        }
    }
    if (cons) {
        int k = add(tr, "sac");
        offered(tr, &L->obs.v[k]);
        L->offer = k;
    } else if (L->offer >= 0 && !outcome) L->offer = -1;  /* the next message says what came of it, if anything did */
    for (int i = 0; i < nk; i++) {
        const LKind *e = &LUCK_P[ks[i]];
        LObs *offer = L->offer >= 0 ? &L->obs.v[L->offer] : NULL, *gem = L->gem >= 0 ? &L->obs.v[L->gem] : NULL;
        if (e->outcome && offer && offer->nout < 8) offer->out[offer->nout++] = e->k;
        if (e->accept && gem && tr->f - gem->f <= 6 && !gem->how) { gem->how = e->accept; continue; }  /* said only to a hero who can see */
        int k = add(tr, e->k);
        LObs *o = &L->obs.v[k];
        if (!strcmp(e->k, "pray_ok") || !strcmp(e->k, "angry") || !strcmp(e->k, "pray_hell")) L->pray_done = 1;
        if (!strcmp(e->k, "pray")) o->other = pray_altar(tr, rest);
        if (!strcmp(e->k, "angry")) o->sev = has(rest, "relearn") ? 2 : has(rest, "angered me") ? 4 : has(rest, "durst") ? 7 : 0;
        if (!strcmp(e->k, "own_race")) L->regret_t = tr->turn;
        if (!strcmp(e->k, "altar_blood")) o->moloch = L->regret_t != NONE && L->regret_t == tr->turn;
        offer = L->offer >= 0 ? &L->obs.v[L->offer] : NULL;
        if (e->accept) { sel_text(tr, "throw", "fire", o); gems(tr, o); }
        else if (!strcmp(e->k, "clover")) {
            if (offer) { o->has_what = o->has_cands = 1; o->what = offer->what; o->cands = offer->cands; o->ncands = offer->ncands; }
            else offered(tr, o);
        }
    }
}

void pi_observe(Tracker *tr, S t) {
    struct Luck *L = tr->luck;
    Cap c;
    for (int i = 0; i < LEN(PIETY_P); i++) {
        if (!rx_search(PIETY_P[i].rx, t, 0, &c)) continue;
        int k_ = add(tr, PIETY_P[i].k);
        LObs *o = &L->obs.v[k_];
        if (!strcmp(o->k, "new_dir") && has(t, "sudden")) o->sudden = 1;
        else if (!strcmp(o->k, "god_well") || !strcmp(o->k, "god_pleased") || !strcmp(o->k, "god_sat")) {
            /* pray.c pleased: a god not the hero's own (prayed to on another's altar) is pleased all the same, at -1 */
            const char *al = tr->stats.align;
            int ai = !al ? 0 : !strcmp(al, "Lawful") ? 1 : !strcmp(al, "Neutral") ? 2 : !strcmp(al, "Chaotic") ? 3 : 0;
            int is = sfind(t, sc(" is "), 0);
            S god = startsc(t, "You feel that ") && is > 14 ? sub(t, 14, is) : (S){0};
            for (int g = 0; ai && god.n && tr->hero.role.p && g < LEN(GODS); g++)
                if (seqc(tr->hero.role, GODS[g][0]) && !seqc(god, GODS[g][ai])) o->other = 1;
        }
        else if (!strcmp(o->k, "bad_idea") && has(t, "probably")) o->prob = 1;  /* a guardian, or the leader once the quest is done */
    }
    for (int pos = 0; pos <= t.n && rx_search(&RX_piety_GENO, t, pos, &c); pos = c.v[1] > c.v[0] ? c.v[1] : c.v[1] + 1) {
        int k_ = add(tr, "geno");
        LObs *o = &L->obs.v[k_];
        o->has_what = 1; o->what = rx_group(t, &c, 1);
    }
    if (rx_match(&RX_piety_GENO_CLASS, t, 0, &c)) {  /* read.c do_class_genocide: the answer the prompt line shows */
        int k_ = add(tr, "geno_class");
        L->obs.v[k_].has_what = 1; L->obs.v[k_].what = strip(sub(t, c.v[1], t.n));
    }
}

/* the Luck, alignment, prayer, anger and crowning lines of an attributes window; only the magical kind (and the end of
 * the game) lists Luck at all */
void lk_window(Tracker *tr, Win *w, int final) {
    LObs o = {.band = NONE, .more = NONE, .good_stays = NONE, .bad_stays = NONE, .pray = NONE, .anger = NONE, .crowned = NONE, .ncands = -1};
    int any = 0, magic = final;
    Cap c;
    for (int i = 0; i < w->nitems; i++) {
        if (w->items[i].kind == 1 || !w->items[i].text.p) continue;
        S ln = strip(w->items[i].text), g;
        if (rx_match(&RX_luck_ENL_0_1, ln, 0, &c)) {
            g = rx_group(ln, &c, 1);
            o.band = (c.v[4] >= 0 ? -1 : 1) * (!g.p ? 1 : seqc(g, "extremely ") ? 10 : 5); any = 1;
        }
        if (rx_match(&RX_luck_ENL_1_1, ln, 0, &c)) { o.more = seqc(rx_group(ln, &c, 1), "extra") ? 1 : -1; any = 1; }
        if (rx_match(&RX_luck_ENL_2_1, ln, 0, &c)) { o.good_stays = 1; any = 1; }
        if (rx_match(&RX_luck_ENL_3_1, ln, 0, &c)) { o.bad_stays = 1; any = 1; }
        if (rx_match(&RX_piety_ENL_0_1, ln, 0, &c) || rx_match(&RX_piety_ENL_1_1, ln, 0, &c)) {
            g = strip(rx_group(ln, &c, 1));
            o.al = g.n ? sdup(&tr->A, g) : S0; any = 1;
        }
        if (rx_match(&RX_piety_ENL_2_1, ln, 0, &c)) { o.pray = c.v[2] < 0; any = 1; }
        if (rx_match(&RX_piety_ENL_3_1, ln, 0, &c)) {
            g = rx_group(ln, &c, 1);
            o.anger = seqc(g, "extremely ") ? 3 : seqc(g, "very ") ? 2 : 1; any = 1;
        }
        if (rx_match(&RX_piety_ENL_4_1, ln, 0, &c)) { o.crowned = 1; any = 1; }
        if (rx_match(&RX_luck_MAGIC, ln, 0, &c)) magic = 1;
    }
    if (!any && !magic) return;
    struct Luck *L = tr->luck;
    o.k = "enl"; o.enl = 1; o.s = L->s; o.f = tr->f; o.turn = tr->turn; o.final = !!final; o.magic = !!magic;
    o.page = w->page; o.npages = w->npages;
    PUSH(L->obs, o);
}

void lk_json(Tracker *tr, Buf *b) {
    struct Luck *L = tr->luck;
    bs(b, "[");
    for (int i = 0; i < L->obs.n; i++) {
        LObs *o = &L->obs.v[i];
        if (i) bs(b, ",");
        bs(b, "{\"s\":"); bi(b, o->s); bs(b, ",\"f\":"); bi(b, o->f); bs(b, ",\"turn\":"); bin(b, o->turn);
        bs(b, ",\"k\":"); bstr(b, sc(o->k));
        #define STR(key, v) do { bs(b, ",\"" key "\":"); if ((v).p) bstr(b, v); else bs(b, "null"); } while (0)
        #define NUM(key, v) do { if ((v) != NONE) { bs(b, ",\"" key "\":"); bi(b, v); } } while (0)
        if (o->by.p) STR("by", o->by);
        if (o->gem.p) STR("gem", o->gem);
        if (o->has_what) STR("what", o->what);
        if (o->pet) { bs(b, ",\"pet\":"); bi(b, o->pet); }
        if (o->attacked) bs(b, ",\"attacked\":true");
        if (o->hidden) bs(b, ",\"hidden\":true");
        if (o->hostile) bs(b, ",\"hostile\":true");
        if (o->far) bs(b, ",\"far\":true");
        if (o->ray) bs(b, ",\"ray\":true");
        if (o->tmiss) { bs(b, ",\"tmiss\":"); bi(b, o->tmiss); }
        if (o->saved) bs(b, ",\"saved\":true");
        if (o->late) bs(b, ",\"late\":true");
        if (o->minion) bs(b, ",\"minion\":true");
        if (o->moloch) bs(b, ",\"moloch\":true");
        if (o->same) bs(b, ",\"same\":true");
        if (!strcmp(o->k, "altar")) { bs(b, ",\"un\":"); bs(b, o->un ? "true" : "false"); }
        if ((!strcmp(o->k, "kill") || !strcmp(o->k, "sleep")) && o->pt != o->turn) { bs(b, ",\"pt\":"); bin(b, o->pt); }
        if (o->has_cands) {
            bs(b, ",\"cands\":");
            if (o->ncands < 0) bs(b, "null");
            else {
                bs(b, "[");
                for (int k = 0; k < o->ncands; k++) { if (k) bs(b, ","); if (o->cands[k].p) bstr(b, o->cands[k]); else bs(b, "null"); }
                bs(b, "]");
            }
        }
        if (o->nout) {
            bs(b, ",\"out\":[");
            for (int k = 0; k < o->nout; k++) { if (k) bs(b, ","); bstr(b, sc(o->out[k])); }
            bs(b, "]");
        }
        if (o->how) STR("how", sc(o->how));
        if (o->sudden) bs(b, ",\"sudden\":1");
        if (o->other) { bs(b, ",\"other\":"); bi(b, o->other); }
        if (o->sev) { bs(b, ",\"sev\":"); bi(b, o->sev); }
        if (o->meal) { bs(b, ",\"done\":"); bi(b, o->done); NUM("t0", o->t0); }
        else if (!strcmp(o->k, "bite")) NUM("t0", o->t0);
        if (o->meal || !strcmp(o->k, "bite") || !strcmp(o->k, "mealitem")) NUM("pf", o->pf);
        if (o->let) { bs(b, ",\"let\":"); bi(b, o->let); }
        if (o->partial) bs(b, ",\"partial\":1");
        if (o->rot) bs(b, ",\"rot\":1");
        if (o->ko) bs(b, ",\"ko\":1");
        if (o->res) { bs(b, ",\"res\":"); bi(b, o->res); }
        if (o->held) bs(b, ",\"held\":1");
        if (o->moved) { bs(b, ",\"moved\":"); bi(b, o->moved); }
        if (o->whole) bs(b, ",\"whole\":1");
        if (o->guess) bs(b, ",\"guess\":1");
        if (o->nnut) {
            NUM("nt", o->nt);
            bs(b, ",\"nut\":[");
            for (int k = 0; k < o->nnut; k++) { if (k) bs(b, ","); bs(b, "["); bin(b, o->nlo[k]); bs(b, ","); bin(b, o->nhi[k]); bs(b, "]"); }
            bs(b, "]");
        }
        if (o->prob) bs(b, ",\"prob\":1");
        if (o->enl) {
            NUM("band", o->band); NUM("more", o->more); NUM("good_stays", o->good_stays); NUM("bad_stays", o->bad_stays);
            if (o->al.p) STR("al", o->al);
            NUM("pray", o->pray); NUM("anger", o->anger); NUM("crowned", o->crowned);
            bs(b, ",\"final\":"); bi(b, o->final); bs(b, ",\"magic\":"); bi(b, o->magic);
            bs(b, ",\"page\":"); bin(b, o->page); bs(b, ",\"npages\":"); bin(b, o->npages);
        }
        #undef STR
        #undef NUM
        bs(b, "}");
    }
    bs(b, "]");
}
