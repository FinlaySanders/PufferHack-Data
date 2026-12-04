/* Inventory primitives and type knowledge. */
#include "track.h"

const char *const SLOT_NAME[S_N] = {"weapon", "swapweapon", "quiver", "worn", "left_ring", "right_ring", "ball", "amulet",
                                    "blindfold", "armor", "body", "cloak", "helmet", "gloves", "boots", "shield", "shirt"};
const char *const CONF_NAME[K_N] = {"line", "line+", "seen", "seen-cut", "template", "placeholder", "renamed", "restored", "msg",
                                    "inferred", "ac-inferred", "predicted", "status"};

int let52(int c) { return c >= 'a' && c <= 'z' ? c - 'a' : c >= 'A' && c <= 'Z' ? c - 'A' + 26 : -1; }
int letord(int c) { return c == '$' ? 0 : c == '#' ? 53 : let52(c) < 0 ? -1 : let52(c) + 1; }
static int let_of52(int i) { return i < 26 ? 'a' + i : 'A' + i - 26; }

void strs_push(Arena *a, Strs *s, S x) {
    if (s->n == s->cap) {
        int cap = s->cap ? s->cap * 2 : 8;
        S *v = aalloc(a, cap * sizeof(S));
        if (s->n) memcpy(v, s->v, s->n * sizeof(S));
        s->v = v; s->cap = cap;
    }
    s->v[s->n++] = x;
}
void strs_del(Strs *s, int j) { memmove(s->v + j, s->v + j + 1, (s->n - j - 1) * sizeof(S)); s->n--; }
Strs *strs_new(Arena *a) { Strs *s = aalloc(a, sizeof *s); memset(s, 0, sizeof *s); return s; }

int has_slot(const TItem *it, int w) { for (int i = 0; i < it->nw; i++) if (it->w[i] == w) return 1; return 0; }
void del_slot(TItem *it, int w) {
    int n = 0;
    for (int i = 0; i < it->nw; i++) if (it->w[i] != w) it->w[n++] = it->w[i];
    it->nw = n;
}
void add_slot(TItem *it, int w) { if (it->nw < 8) it->w[it->nw++] = w; }

TItem *inv_get(Tracker *tr, int l) { int i = letord(l); return i < 0 ? NULL : tr->inv.slot[i]; }
void inv_put(Tracker *tr, TItem *it) {
    int i = letord(it->l);
    if (!tr->inv.slot[i]) tr->inv.order[tr->inv.n++] = it->l;
    tr->inv.slot[i] = it;
}
void inv_del(Tracker *tr, int l) {
    Inv *v = &tr->inv;
    int n = 0;
    for (int i = 0; i < v->n; i++) if (v->order[i] != l) v->order[n++] = v->order[i];
    v->n = n;
    v->slot[letord(l)] = NULL;
    for (AcWatch *w = tr->worn_open; w < tr->worn_open + 4; w++) if (memchr(w->cands, l, w->ncands)) w->ncands = 0;  /* its open wears end */
}

static S plural(Arena *a, S base) { return dn_plural(a, base); }

int is_container(Tracker *tr, S base) {
    static const char *const ENDS[] = {"bag", "sack", "box", "chest"};
    static const char *const ALL[] = {"ice box", "oilskin sack", "bag of holding", "bag of tricks"};
    S b = dn_singular(&tr->T, base);
    int r = 0;
    for (int i = 0; i < 4 && !r; i++) {
        S c = sc(ENDS[i]);
        r = seq(b, c) || (ends(b, c) && b.n > c.n && b.p[b.n - c.n - 1] == ' ') || seqc(b, ALL[i]);
    }
    return r;
}

TItem *copy_item(Tracker *tr, const TItem *it) {
    TItem *c = aalloc(&tr->A, sizeof *c);
    *c = *it;
    if (it->d) c->d = dn_copy(&tr->A, it->d);
    return c;
}

/* the armour slot every type a name can be shares, S_ARMOR when they differ */
int armor_slot(Tracker *tr, S base) {
    static const struct { const char *cat; int slot; } M[] = {
        {"suit", S_BODY}, {"shield", S_SHIELD}, {"helm", S_HELMET}, {"gloves", S_GLOVES}, {"boots", S_BOOTS},
        {"cloak", S_CLOAK}, {"shirt", S_SHIRT}};
    const Obj *ts[64];
    int k = dn_types_for(&tr->T, base.p ? base : S0, ts, 64), one = k > 0;
    if (k > 64) k = 64;
    for (int j = 1; j < k; j++)
        if (!ts[j]->armcat != !ts[0]->armcat || (ts[0]->armcat && strcmp(ts[j]->armcat, ts[0]->armcat))) one = 0;
    if (one && ts[0]->armcat)
        for (int j = 0; j < 7; j++) if (!strcmp(M[j].cat, ts[0]->armcat)) return M[j].slot;
    return S_ARMOR;
}

void slots(Tracker *tr, const Name *d, int cls, uint8_t *out, uint8_t *n) {
    *n = 0;
    if (!d || !d->has_worn) return;
    for (int i = 0; i < d->nworn && *n < 8; i++) {
        int w = d->worn[i];
        if (w == W_WORN) w = cls == '"' ? S_AMULET : cls == '(' ? S_BLINDFOLD : armor_slot(tr, d->base);
        out[(*n)++] = w;
    }
}

TItem *mk_item(Tracker *tr, int l, S text, int conf, int cls, int cut, int64_t quan) {
    TItem *it = aalloc(&tr->A, sizeof *it);
    memset(it, 0, sizeof *it);
    it->l = l; it->k = conf; it->f = tr->f; it->q = quan; it->cut = cut;
    if (text.p) {
        it->d = aalloc(&tr->A, sizeof(Name));
        dn_parse(&tr->A, text, it->d);
        if (!cls) cls = dn_classify(&tr->T, it->d->base);
        it->t = dn_render(&tr->A, it->d, 1);
        it->q = it->d->quan;
    }
    if (!cls && l == '$') cls = '$';
    it->c = cls;
    slots(tr, it->d, cls, it->w, &it->nw);
    return it;
}

/* the stash key of a name outlives the event: its strings are copied */
static BaseKey key_keep(Tracker *tr, BaseKey k) {
    k.base = sdup(&tr->A, k.base);
    if (k.called.p) k.called = sdup(&tr->A, k.called);
    if (k.named.p) k.named = sdup(&tr->A, k.named);
    return k;
}

static Stash *stash_of(Tracker *tr, const BaseKey *k, int make) {
    for (int i = 0; i < tr->stash.n; i++) if (dn_base_key_eq(&tr->stash.v[i].k, k)) return &tr->stash.v[i];
    if (!make) return NULL;
    PUSH(tr->stash, ((Stash){*k, NULL, 0, 0}));
    return &tr->stash.v[tr->stash.n - 1];
}
static void stash_push(Tracker *tr, Stash *s, StashEnt e) {
    if (s->n == s->cap) {
        int cap = s->cap ? s->cap * 2 : 4;
        StashEnt *v = aalloc(&tr->A, cap * sizeof *v);
        if (s->n) memcpy(v, s->v, s->n * sizeof *v);
        s->v = v; s->cap = cap;
    }
    s->v[s->n++] = e;
}
static int strs_eq(const Strs *a, const Strs *b) {
    if (a->n != b->n) return 0;
    for (int i = 0; i < a->n; i++) if (!seq(a->v[i], b->v[i])) return 0;
    return 1;
}

/* the kept list of a container coming back into the pack; n = the item count its name shows, NONE without one */
static int unstash(Tracker *tr, const BaseKey *k, int64_t n, StashEnt *out) {
    Stash *s = stash_of(tr, k, 0);
    if (!s || !s->n) return 0;
    int e = -1;
    if (n == NONE) e = s->n - 1;
    else if (n == 0) { for (int i = s->n - 1; i >= 0; i--) if (!s->v[i].in->n) { e = i; break; } }
    else {
        int64_t best = 0;
        for (int i = s->n - 1; i >= 0; i--) {
            int64_t dv = llabs((long long)(s->v[i].in->n - n));
            if (e < 0 || dv < best) { e = i; best = dv; }
        }
    }
    if (e < 0) return 0;
    *out = s->v[e];
    int j = 0;  /* list.remove: the first entry equal to it */
    while (!(strs_eq(s->v[j].in, out->in) && s->v[j].in_partial == out->in_partial && s->v[j].into == out->into && s->v[j].cid == out->cid)) j++;
    memmove(s->v + j, s->v + j + 1, (s->n - j - 1) * sizeof *s->v);
    s->n--;
    return 1;
}

void resfx(Tracker *tr, TItem *o) {
    Name *d = o->d;
    if (!d) return;
    int n = 0;
    for (int i = 0; i < d->nsfx; i++) {
        uint8_t ws[8];
        int k = dn_suffix_worn(d->sfx[i], ws), hit = 0;
        for (int j = 0; j < k; j++) {
            int w = ws[j] != W_WORN ? ws[j] : o->c == '"' ? S_AMULET : o->c == '(' ? S_BLINDFOLD : S_ARMOR;
            hit |= has_slot(o, w);
        }
        if (k && !hit) continue;
        d->sfx[n++] = d->sfx[i];
    }
    d->nsfx = n;
    n = 0;
    for (int i = 0; i < d->nworn; i++)
        if (d->worn[i] == W_WORN || d->worn[i] == W_BALL || has_slot(o, d->worn[i])) d->worn[n++] = d->worn[i];
    d->nworn = n; d->has_worn = 1;
    o->t = dn_render(&tr->A, d, 1);
}

static int kit_lamp_letter(S role) {
    static const struct { const char *role; int l; } T[] = {{"Archeologist", 'i'}, {"Barbarian", 'e'}, {"Healer", 'k'}, {"Monk", 'j'}, {"Priest", 'i'}, {"Valkyrie", 'e'}};
    for (int i = 0; i < 6; i++) if (seqc(role, T[i].role)) return T[i].l;
    return 0;
}

/* one object under two names: the same base, or an appearance and a type that can have it (learned or forgotten in between) */
static int same_thing(Tracker *tr, const Name *a, const Name *b) {
    S x = dn_singular(&tr->T, a->base), y = dn_singular(&tr->T, b->base);
    const Obj *ts[64], *o;
    if (seq(x, y)) return 1;
    for (int k = 0; k < 2; k++) {
        int n = dn_types_for(&tr->T, k ? y : x, ts, 64);
        if ((o = dn_obj_lookup(&tr->T, k ? x : y))) for (int i = 0; i < n && i < 64; i++) if (ts[i] == o) return 1;
    }
    return 0;
}

/* alike containers (same name) are told apart only by the count a listing shows ("containing N items", "empty";
 * objnam.c doname): a kept list whose size another alike container shows, while this one shows a different count,
 * was that one's all along (a menu named the container only by its kind) */
static void astray(Tracker *tr, TItem *it, int64_t n) {
    BaseKey k = dn_base_key(&tr->A, it->d);
    if (it->in && it->in->n) {
        EACH(tr, y) {
            if (y == it || !y->d || y->f != tr->f || y->d->contains != it->in->n || (y->in && y->in->n)) continue;
            BaseKey x = dn_base_key(&tr->T, y->d);
            if (!dn_base_key_eq(&k, &x)) continue;
            y->in = it->in; y->in_partial = it->in_partial; y->cid = it->cid;
            it->in = NULL; it->cid = 0;
            return;
        }
        if (n) return;  /* a list short of the count may be partial */
        PUSH(tr->astray, ((Astray){k, (StashEnt){it->in, it->in_partial, 0, it->cid}, tr->f}));
        it->in = NULL; it->cid = 0;
        return;
    }
    for (int i = tr->astray.n - 1; i >= 0; i--) {
        Astray *a = &tr->astray.v[i];
        if (tr->f - a->f > 3 || a->e.in->n != n || !dn_base_key_eq(&a->k, &k)) continue;
        it->in = a->e.in; it->in_partial = a->e.in_partial; it->cid = a->e.cid;
        tr->astray.v[i] = tr->astray.v[--tr->astray.n];
        return;
    }
}

void set_item(Tracker *tr, TItem *it, S why) {
    int l = it->l, kit = seqc(why, "kit") || seqc(why, "status");
    TItem *old = inv_get(tr, l);
    if (!old && let52(l) >= 0) {
        if (!tr->ever[letord(l)] && !kit) tr->lastinvnr = let52(l);
        tr->ever[letord(l)] = 1;
    }
    TItem *gone = old ? NULL : tr->recent_removed[letord(l)];
    tr->recent_removed[letord(l)] = NULL;
    /* u_init.c ini_inv: the hero knows each kit object (known, rknown) and the kit fills the letters from a on, so a letter
       first shown below the first one a pick-up was given (invent.c assigninvlet) holds a kit object */
    int got = it->k == K_LINE && seqc(why, "prinv") && !tr->shown;  /* an object arriving, not one displayed */
    int i52 = let52(l), fresh = tr->kit_min >= 0 && i52 >= 0 && !kit && !tr->held[letord(l)] && (!old || old->k == K_TEMPLATE), mine = 0, new_ = 0;
    if (fresh && (it->k == K_SEEN || it->k == K_SEEN_CUT || it->k == K_PLACEHOLDER || (it->k == K_LINE && tr->shown)))
        mine = tr->kit_n < 0 || i52 < tr->kit_n;
    else if (fresh && got) {
        mine = i52 < (tr->kit_min > tr->kit_lo ? tr->kit_min : tr->kit_lo);
        new_ = !mine;
        if (new_ && (tr->kit_n < 0 || i52 < tr->kit_n)) tr->kit_n = i52;
    }
    if (mine && i52 >= tr->kit_lo) tr->kit_lo = i52 + 1;
    if (i52 >= 0 && !kit) tr->held[letord(l)] = 1;
    /* invent.c fully_identify_obj sets both on an identified item; the flags stay with the letter while the same item is shown there */
    if (kit) it->rk = 1;
    if (mine || seqc(why, "kit")) it->rk = it->idd = 1;
    if (seqc(why, "prinv-identify")) it->rk = it->idd = 1;
    if (old && !new_ && (old->rk || old->idd) && (!old->c || !it->c || old->c == it->c)
        && (!old->d || !it->d || seqc(why, "prinv-identify") || (got ? seq(dn_singular(&tr->T, old->d->base), dn_singular(&tr->T, it->d->base)) : same_thing(tr, old->d, it->d)))) {
        it->rk |= old->rk; it->idd |= old->idd;
    }
    if (old && old->load && old->d && it->d && seq(dn_singular(&tr->T, old->d->base), dn_singular(&tr->T, it->d->base))) it->load = 1;
    /* an object picked up that reads exactly as a known one that left the pack is taken for that object */
    if (!old && it->d && got)
        for (int i = 0; i < 8; i++) {
            TItem *o = tr->lost[i];
            if (!o || o->c != it->c) continue;
            Key a = dn_key(&tr->T, o->d), b = dn_key(&tr->T, it->d);
            if (dn_key_eq(&a, &b)) { it->rk |= o->rk; it->idd |= o->idd; break; }
        }
    /* an object keeps its letter while that is free (invent.c assigninvlet): the same thing back at the letter it left is taken for that object */
    if (gone && (gone->rk || gone->idd) && gone->d && it->d && gone->c == it->c
        && seq(dn_singular(&tr->T, gone->d->base), dn_singular(&tr->T, it->d->base))) { it->rk |= gone->rk; it->idd |= gone->idd; }
    /* a weapon or armor shown shows its enchantment iff known (objnam.c doname); on a weapon only ini_inv and fully_identify_obj set it, with rknown */
    if (it->d && it->k <= K_SEEN_CUT && (it->c == ')' || it->c == '[')) {
        it->idd = it->d->spe != NONE;
        if (it->c == ')') it->rk = it->idd;
    }
    if (old && old->d && it->d && !seq(old->d->base, it->d->base) && seqc(why, "prinv-identify")) learn_rename(tr, old, it);
    if (it->d && !it->d->called.n) { /* a carried item showing its own name is a type the hero knows (objnam.c xname: nn) */
        S b = dn_singular(&tr->T, it->d->base);
        const Obj *x = dn_obj_lookup(&tr->T, b);
        if (x && x->desc && x->full && !dn_is_desc(b)) known_type(tr, sc(x->full));
        /* u_init.c ini_inv: a kit oil lamp pre-identifies oil; it takes the letter after the role's kit (Archeologist 1 in 4 at i,
           Barbarian and Valkyrie 1 in 6 at e, Monk 2 in 25 at j, Priest 1 in 10 at i, Healer 1 in 25 at k), one later where
           a stack of the kit came out split by its BUC */
        int kitl = mine || (old && (old->k == K_TEMPLATE || old->k == K_PLACEHOLDER) && old->rk && old->idd);  /* a letter the kit filled */
        if (seqc(b, "oil lamp") && (kit || (kitl && kit_lamp_letter(tr->hero.role)) || l == kit_lamp_letter(tr->hero.role) || (tr->turn >= 0 && tr->turn <= 10))) known_type(tr, sc("potion of oil"));
        /* u_init.c ini_inv initialspell: a kit spellbook (a listing filling a kit template's letter, its type shown as a kit
           book's is) is a spell known from turn 1 */
        if (old && old->k == K_TEMPLATE && it->k != K_TEMPLATE && b.n > 13 && !memcmp(b.p, "spellbook of ", 13)) props_kit_spell(tr, sub(b, 13, b.n));
    }
    for (int i = 0; i < it->nw; i++) {
        int w = it->w[i];
        if (!(w == W_WEAPON || w == W_SWAPWEAPON || w == W_QUIVER || w == W_LEFT_RING || w == W_RIGHT_RING || w == S_AMULET)) continue;
        EACH(tr, o) if (o != it && has_slot(o, w) && o->l != l) { del_slot(o, w); resfx(tr, o); }
    }
    if (old && old->qu && seqc(why, "prinv") && it->k == K_LINEP) it->qu = 1;
    if (it->d && is_container(tr, it->d->base)) {
        Strs *src_in = NULL;
        int src = 0, src_partial = 0, src_old = 0, cid = 0;
        if (old && old->in && old->d && is_container(tr, old->d->base)) { src = src_old = 1; src_in = old->in; src_partial = old->in_partial; cid = old->cid; }
        int64_t n = it->d->empty ? 0 : it->d->contains;
        if (!src && (!old || !old->in)) {
            BaseKey k = dn_base_key(&tr->T, it->d);
            StashEnt e;
            if (unstash(tr, &k, n, &e)) { src = 1; src_in = e.in; src_partial = e.in_partial; cid = e.cid; }
        }
        if (src && !it->in) {
            it->in = src_in; it->cid = cid;
            if (src_partial || (!src_old && n != NONE && n != src_in->n)) it->in_partial = 1;
        }
        if (it->f == tr->f && n != NONE && it->in && it->in->n != n) astray(tr, it, n);
        else if (it->f == tr->f && n != NONE && n > 0 && !it->in) astray(tr, it, n);
        if (n == 0 && (!it->in || (it->f == tr->f && it->in->n))) { it->in = strs_new(&tr->A); it->in_partial = 0; }  /* objnam.c doname: "empty" */
        if (n != NONE) { it->has_seen = 1; it->in_seen[0] = n; it->in_seen[1] = it->in ? it->in->n : NONE; it->in_seen[2] = tr->turn; }
        else if (old && old->has_seen) { it->has_seen = 1; memcpy(it->in_seen, old->in_seen, sizeof it->in_seen); }
    }
    inv_put(tr, it);
    it->why = why;
    changed(tr);
}

void set_quan(Tracker *tr, TItem *it, int64_t q) {
    it->q = q;
    Name *d = it->d;
    if (d) {
        if ((d->quan == 1) != (q == 1)) {
            S sg = dn_singular(&tr->A, d->base);
            d->base = q == 1 ? sg : plural(&tr->A, sg);
        }
        d->quan = q;
        it->t = dn_render(&tr->A, d, 1);
    }
    changed(tr);
}

/* the wand zaps without a direction (objects.c NODIR) */
int nodir_wand(Tracker *tr, TItem *it) {
    if (!it || !it->d) return 0;
    S b = dn_singular(&tr->T, it->d->base);
    return seqc(b, "wand of light") || seqc(b, "wand of secret door detection") || seqc(b, "wand of create monster")
        || seqc(b, "wand of enlightenment") || seqc(b, "wand of wishing");
}

/* the count an item shows as "(r:c)": r recharges, c charges; c NONE: no longer known, so the suffix goes and the
   uncursed it implied is written out (objnam.c doname) */
void set_charges(Tracker *tr, TItem *it, int64_t r, int64_t c) {
    if (!it || !it->d || it->d->charges == NONE) return;
    Name *d = dn_copy(&tr->A, it->d);
    char o[48], n[48];
    snprintf(o, sizeof o, "%lld:%lld", (long long)d->recharged, (long long)d->charges);
    snprintf(n, sizeof n, "%lld:%lld", (long long)r, (long long)c);
    int k = 0;
    for (int i = 0; i < d->nsfx; i++) {
        if (!seqc(d->sfx[i], o)) d->sfx[k++] = d->sfx[i];
        else if (c != NONE) d->sfx[k++] = sdup(&tr->A, sc(n));  /* the render keeps the suffixes as read */
    }
    d->nsfx = k;
    if (c == NONE && !d->buc.p && it->c != '[' && it->c != '=') d->buc = sc("uncursed");
    d->recharged = c == NONE ? NONE : r; d->charges = c;
    it->d = d;
    it->t = dn_render(&tr->A, d, 1);
    changed(tr);
}

/* the item can be the one a use whose letter was never shown spent a charge of: a zap that asked a direction a wand not
   NODIR, one that acted without a NODIR wand (zap.c dozap); an engraving a wand (engrave.c doengrave); an apply asking a
   direction a camera or a fire or frost horn (apply.c use_camera, music.c do_improvisation); none whose count shows 0 or
   less (zap.c zappable, use_camera); one not described may be any */
static int charge_fits(Tracker *tr, Sel *s, TItem *it, int nodir) {
    static const char *const NODIR[] = {"light", "secret door detection", "create monster", "enlightenment", "wishing", NULL};
    if (!it || !it->d) return 1;
    if (it->d->charges != NONE && it->d->charges <= 0) return 0;
    const Obj *ts[64];
    int n = dn_types_for(&tr->T, it->d->base, ts, 64), apply = seqc(s->verb, "use or apply"), zap = seqc(s->verb, "zap");
    if (n <= 0) return 1;
    for (int i = 0; i < n && i < 64; i++) {
        const char *nm = ts[i]->name;
        int nd = 0;
        for (const char *const *v = NODIR; *v; v++) nd |= !strcmp(nm, *v);
        if (apply ? !strcmp(nm, "expensive camera") || !strcmp(nm, "fire horn") || !strcmp(nm, "frost horn")
                  : ts[i]->cls == '/' && (!zap || nd == nodir)) return 1;
    }
    return 0;
}

/* a zap, an engraving with a wand or an apply spends a charge of an item whose count shows (zap.c zappable, engrave.c
   doengrave, apply.c consume_obj_charge: none below 0, a worn-out one does nothing); nodir: only a NODIR wand's. With the
   letter not shown (invent.c getobj does not echo it), a zap with one candidate that fits spent it; otherwise the charge
   waits for the letter and the candidates whose count shows are flagged uc until it comes */
void spend_charge(Tracker *tr, Sel *s, int nodir) {
    if (!s->letter) {
        uint8_t c[56];
        int n = 0;
        s->zap_pending = nodir ? 2 : 1;
        for (int i = 0; i < s->ncands; i++) if (charge_fits(tr, s, inv_get(tr, s->cands[i]), nodir)) c[n++] = s->cands[i];
        if (n == 1 && seqc(s->verb, "zap")) { resolve_sel_letter(tr, c[0], sc("charge-fit")); return; }
        int ev = n ? doubt_new(tr, DB_CHARGE, 1, 0) : -1;
        for (int i = 0; i < n; i++) {
            TItem *it = inv_get(tr, c[i]);
            if (it && it->d && it->d->charges != NONE && !it->uc) { it->uc = 1; s->charge_u |= 1ull << letord(c[i]); changed(tr); }
            if (it && it->d && it->d->charges != NONE) doubt_tag(it, ev);
        }
        return;
    }
    s->zap_pending = 0;
    if (s->charge_u) { EACH(tr, x) if (s->charge_u >> letord(x->l) & 1) x->uc = 0; s->charge_u = 0; changed(tr); }
    TItem *it = inv_get(tr, s->letter);
    if (!it || !it->d || it->d->charges == NONE || it->d->charges <= 0) return;
    if ((nodir && !nodir_wand(tr, it)) || (seqc(s->verb, "write with") && it->c != '/')) return;
    set_charges(tr, it, it->d->recharged, it->d->charges - 1);
    int ev = s->ntie > 1 ? doubt_new(tr, DB_CHARGE_GUESS, s->letter, 0) : -1;
    for (int i = 0; s->ntie > 1 && i < s->ntie; i++) {  /* charged to a guess among alike items: any of them may be the one */
        TItem *x = inv_get(tr, s->tie[i]);
        if (x && x->d && x->d->charges != NONE) { x->uc = 1; doubt_tag(x, ev); }
    }
}

/* a use's effect showed its item to be one of fit (by letord): the other candidates it flagged lose uc */
void charge_narrow(Tracker *tr, Sel *s, uint64_t fit) {
    if (!fit || !(s->charge_u & ~fit)) return;
    EACH(tr, x) if ((s->charge_u & ~fit) >> letord(x->l) & 1) x->uc = 0;
    s->charge_u &= fit;
    changed(tr);
}

/* a use whose letter the screen never showed may have taken up to n of it (invent.c useup, splitobj); NONE: all */
void may_lose(TItem *it, int64_t n) {
    if (!it) return;
    if (it->q != NONE && (n == NONE || n > it->q)) n = it->q;
    else if (n == NONE) n = 1;
    it->qdn += (int32_t)n;
}

/* an unseen event (Doubt), and an item it may have touched */
int doubt_new(Tracker *tr, int k, int64_t a, int64_t b) { Doubt d = {k, tr->turn, a, b}; PUSH(tr->doubts, d); return tr->doubts.n - 1; }
void doubt_tag(TItem *it, int id) {
    if (!it || id < 0) return;
    for (int i = 0; i < it->nug; i++) if (it->ug[i] == id) return;
    if (it->nug == 6) { memmove(it->ug, it->ug + 1, 5 * sizeof *it->ug); it->nug = 5; }
    it->ug[it->nug++] = id;
}

/* the item shown whole: none of its fields is in doubt */
void unsure_clear(TItem *it) { it->u = it->us = it->ul = it->ub = it->ut = it->ue = it->ur = 0; it->qdn = it->qup = 0; it->nug = 0; }

/* remove n (all if NONE) from slot l; returns a copy of the slot before the change */
TItem *tr_remove(Tracker *tr, int l, S why, int64_t n) {
    TItem *it = inv_get(tr, l);
    if (!it) return NULL;
    TItem *snap = copy_item(tr, it);
    if (n != NONE && it->qu && it->q != NONE && it->q <= n) { set_quan(tr, it, 1); it->why = why; }
    else if (n != NONE && it->q != NONE && it->q > n) { set_quan(tr, it, it->q - n); it->why = why; }
    else {
        inv_del(tr, l);
        snap->rwhy = why;
        if (has(why, "-absent")) meal_gone(tr, snap);
        tr->recent_removed[letord(l)] = snap;
        if (snap->d && snap->c != ')' && (snap->rk || (snap->idd && snap->c != '['))) tr->lost[tr->nlost++ & 7] = snap;  /* shown +N tells the rest */
        if (it->d && (it->in || is_container(tr, it->d->base))) {  /* a container set down keeps a list for what goes in later */
            BaseKey k = dn_base_key(&tr->A, it->d);
            stash_push(tr, stash_of(tr, &k, 1), (StashEnt){it->in ? it->in : strs_new(&tr->A), it->in ? it->in_partial : !it->d->empty, 0, it->cid});
        }
    }
    changed(tr);
    return snap;
}

void restore(Tracker *tr, TItem *snap, int64_t n, S why) {
    TItem *it = inv_get(tr, snap->l);
    if (it && it->d && snap->d) {
        Key a = dn_key(&tr->T, it->d), b = dn_key(&tr->T, snap->d);
        if (dn_key_eq(&a, &b)) set_quan(tr, it, (it->q == NONE ? 0 : it->q) + n);
    }
    if (!it) {
        it = copy_item(tr, snap);
        set_quan(tr, it, snap->q == NONE || n < snap->q ? n : snap->q);
        inv_put(tr, it);
    }
    it->why = why;
    changed(tr);
}

S drop_the(S t, int *mine) {
    t = strip(t);
    *mine = startsc(t, "your ") || startsc(t, "Your ");
    if (*mine || startsc(t, "the ") || startsc(t, "The ")) t = sub(t, sfind(t, sc(" "), 0) + 1, t.n);
    return t;
}

static int says_empty(TItem *it) { return it->d->empty && !(it->in && it->in->n); }
static int64_t in_len(TItem *it) { return it->in ? it->in->n : 0; }
static int64_t shown(TItem *it) { return it->d->contains == NONE ? 0 : it->d->contains; }

int container_letter(Tracker *tr, S text, int empty) {
    int mine, n = 0;
    S t = drop_the(text, &mine);
    uint8_t all[54], hits[54];
    Name d;
    int k = find(tr, t, NULL, 0, 1, 1, all, &d);
    for (int i = 0; i < k; i++) if (inv_get(tr, all[i])->c == '(') hits[n++] = all[i];
    tr->nalts = -1;
    if (n > 1 && mine) {
        memcpy(tr->alts, hits, n); tr->nalts = n; tr->alts_f = tr->f;
        uint8_t h2[54];
        int n2 = 0;
        if (empty == 0) {
            for (int i = 0; i < n; i++) if (!says_empty(inv_get(tr, hits[i]))) h2[n2++] = hits[i];
        } else if (empty == 1) {
            for (int i = 0; i < n; i++) if (says_empty(inv_get(tr, hits[i]))) h2[n2++] = hits[i];
            if (!n2) for (int i = 0; i < n; i++) if (!in_len(inv_get(tr, hits[i]))) h2[n2++] = hits[i];
        }
        if (n2) { memcpy(hits, h2, n2); n = n2; }
        int best = 0;
        for (int i = 1; i < n; i++) {
            TItem *a = inv_get(tr, hits[i]), *b = inv_get(tr, hits[best]);
            int64_t c = in_len(a) != in_len(b) ? in_len(a) - in_len(b) : shown(a) - shown(b);
            if (empty == 1 ? c < 0 : c > 0) best = i;
        }
        return hits[best];
    }
    if (n == 1 || (n && mine)) return hits[0];
    if (mine) {
        int c = 0, l = 0;
        EACH(tr, it) if (it->d && is_container(tr, it->d->base)) { c++; l = it->l; }
        if (c == 1) return l;
    }
    return 0;
}

CRef container_ref(Tracker *tr, S text, int empty) {
    int mine;
    S t = drop_the(text, &mine);
    if (!mine) {
        Name d;
        dn_parse(&tr->A, t, &d);
        if (!d.base.n) return (CRef){0};
        BaseKey k = dn_base_key(&tr->A, &d);
        Stash *s = stash_of(tr, &k, 0);
        if ((!s || !s->n) && is_container(tr, d.base)) {  /* one on the floor not carried before: its list starts here */
            k = key_keep(tr, k);
            stash_push(tr, s = stash_of(tr, &k, 1), (StashEnt){strs_new(&tr->A), !d.empty, 0, 0});
        }
        return s && s->n ? (CRef){2, 0, key_keep(tr, k)} : (CRef){0};
    }
    int l = container_letter(tr, text, empty);
    return l ? (CRef){1, l} : (CRef){0};
}

/* the contents list of a container reference: an inventory item's, or the kept one of the same-named set down last */
int cont(Tracker *tr, CRef c, Cont *o) {
    if (c.kind == 1) {
        TItem *it = inv_get(tr, c.l);
        if (!it) return 0;
        *o = (Cont){&it->in, &it->in_partial, it, NULL, &it->cid};
        return 1;
    }
    if (c.kind == 2) {
        Stash *s = stash_of(tr, &c.k, 0);
        if (!s || !s->n) return 0;
        *o = (Cont){&s->v[s->n - 1].in, &s->v[s->n - 1].in_partial, NULL, &s->v[s->n - 1].into, &s->v[s->n - 1].cid};
        return 1;
    }
    return 0;
}
int cref_eq(const CRef *a, const CRef *b) {
    return a->kind == b->kind && (a->kind == 0 || (a->kind == 1 ? a->l == b->l : dn_base_key_eq(&a->k, &b->k)));
}

/* a type whose objects never stack (objects.c oc_merge 0: amulets, rings, wands, armor, spellbooks, most tools) keeps
 * each one apart in a container too (invent.c mergable) */
static int never_stacks(Tracker *tr, const Name *d) {
    const Obj *t[64];
    int n = dn_types_for(&tr->T, d->base, t, 64);
    if (n <= 0) { int c = dn_classify(&tr->T, d->base); return c && strchr("\"=/+[", c); }
    for (int i = 0; i < n && i < 64; i++) if (t[i]->merge) return 0;
    return 1;
}

void contents_add(Tracker *tr, CRef c, S text) {
    Cont o;
    if (!cont(tr, c, &o)) return;
    if (!*o.in) { *o.in = strs_new(&tr->A); *o.partial = 1; }
    Strs **in = o.in;
    Strs *lst = *in;
    Name d, xd;
    dn_parse(&tr->T, text, &d);
    Key kd = dn_key(&tr->T, &d);
    int j;
    for (j = never_stacks(tr, &d) ? lst->n : 0; j < lst->n; j++) {
        dn_parse(&tr->T, lst->v[j], &xd);
        Key kx = dn_key(&tr->T, &xd);
        if (dn_key_eq(&kx, &kd)) {
            xd.quan += d.quan;
            xd.base = dn_plural(&tr->T, dn_singular(&tr->T, xd.base));
            lst->v[j] = dn_render(&tr->A, &xd, 1);
            break;
        }
    }
    if (j == lst->n) strs_push(&tr->A, lst, dn_render(&tr->A, &d, 1));
    changed(tr);
}

int contents_remove(Tracker *tr, CRef c, const Name *d) {
    Cont o;
    if (!cont(tr, c, &o) || !*o.in) return 0;
    Strs *lst = *o.in;
    BaseKey kd = dn_base_key(&tr->T, d);
    Key fk = dn_key(&tr->T, d);
    /* the object leaves as it is described inside (knowledge does not change on the way out): the stack described
     * alike first, then one of that kind with that count, then any of that kind; a count beyond the stack kept comes
     * off the next (the kept list split what the game held as one stack) */
    int64_t want = d->quan > 0 ? d->quan : 1;
    int any = 0;
    while (want > 0) {
        int pick[3] = {-1, -1, -1};
        for (int j = 0; j < lst->n; j++) {
            Name xd;
            dn_parse(&tr->T, lst->v[j], &xd);
            BaseKey kx = dn_base_key(&tr->T, &xd);
            if (!dn_base_key_eq(&kx, &kd)) continue;
            Key xk = dn_key(&tr->T, &xd);
            if (pick[0] < 0 && dn_key_eq(&xk, &fk)) pick[0] = j;
            if (pick[1] < 0 && xd.quan == want) pick[1] = j;
            if (pick[2] < 0) pick[2] = j;
        }
        int j = pick[0] >= 0 ? pick[0] : pick[1] >= 0 ? pick[1] : pick[2];
        if (j < 0) break;
        Name xd;
        dn_parse(&tr->T, lst->v[j], &xd);
        int64_t q = xd.quan - want;
        want = q < 0 ? -q : 0;
        if (q <= 0) strs_del(lst, j);
        else {
            xd.quan = q;
            if (q == 1) xd.base = dn_singular(&tr->T, xd.base);
            lst->v[j] = dn_render(&tr->A, &xd, 1);
        }
        any = 1;
    }
    if (any) changed(tr);
    return any;
}

/* a put-in or take-out menu's chosen rows (pickup.c menu_loot) are put in or taken out in turn, each with its message
 * (in_container, out_container); rows left without one when the last message waited at --More-- and the next command
 * began had them hidden by an ESC there (topl.c more: WIN_STOP until the next command) */
void loot_mark(Tracker *tr, int put, const Name *d, const Msg *m) {
    LootSel *ls = &tr->loot;
    if (!ls->on || ls->put != put) return;
    BaseKey k = dn_base_key(&tr->T, d);
    for (int i = 0; i < ls->rows.n; i++) {
        LootRow *r = &ls->rows.v[i];
        if (!r->sel || r->done) continue;
        Name x;
        dn_parse(&tr->T, r->text, &x);
        BaseKey kx = dn_base_key(&tr->T, &x);
        if (dn_base_key_eq(&k, &kx)) { r->done = 1; break; }
    }
    ls->confirmed = 1; ls->open = 0; ls->more = m->more; ls->turn = tr->turn;
}

void loot_msg(Tracker *tr, const Msg *m) {
    LootSel *ls = &tr->loot;
    if (!ls->on) return;
    ls->open = 0;
    S t = m->text;
    Cap c;
    if (ls->put ? startsc(t, "You put ") && has(t, " into ") : rx_match(&RX_state_PRINV, t, 0, &c)) return;
    if (has(t, "Continue?")) { ls->stop = 1; return; }  /* pickup.c lift_object: q stops the rest */
    loot_settle(tr, tr->turn > ls->turn);
}

/* in_container refuses worn armor and accessories, the ball, the container itself, the invocation items, boxes and
 * boulders; a bag of holding or wand of cancellation may blow up a bag of holding (mbag_explodes) */
static int loot_refused(Tracker *tr, LootSel *ls, LootRow *r, TItem *it, const Name *x) {
    static const char *const NO[] = {"Amulet of Yendor", "Candelabrum of Invocation", "Bell of Opening", "Book of the Dead",
                                     "large box", "chest", "ice box", "boulder", "loadstone", "leash", NULL};
    if (ls->c.kind == 1 && r->l == ls->c.l) return 1;
    for (int i = 0; i < it->nw; i++) if (it->w[i] != W_WEAPON && it->w[i] != W_SWAPWEAPON && it->w[i] != W_QUIVER) return 1;
    S b = dn_singular(&tr->T, x->base);
    for (int i = 0; NO[i]; i++) if (seqc(b, NO[i])) return 1;  /* a cheap plastic imitation goes in */
    if (startsc(b, "statue")) return 1;
    Cont o;
    if (cont(tr, ls->c, &o) && o.it && o.it->d && has(o.it->d->base, "holding"))
        if (is_container(tr, b) || has(b, "cancellation") || dn_classify(&tr->T, b) == '/') return 1;
    return 0;
}

void loot_settle(Tracker *tr, int later) {
    LootSel *ls = &tr->loot;
    if (!ls->on) return;
    ls->on = 0;
    Cont o;
    if (!later || !ls->confirmed || !ls->more || ls->stop || !cont(tr, ls->c, &o)) return;
    for (int i = 0; i < ls->rows.n; i++) {
        LootRow *r = &ls->rows.v[i];
        if (r->sel != 1 || r->done) continue;
        Name x;
        dn_parse(&tr->A, r->text, &x);
        if (!x.base.n) continue;
        if (!ls->put) { contents_remove(tr, ls->c, &x); continue; }
        if (r->l == '$') { contents_add(tr, ls->c, r->text); continue; }
        TItem *it = inv_get(tr, r->l);
        if (!it || !it->d) continue;
        BaseKey a = dn_base_key(&tr->T, it->d), b = dn_base_key(&tr->T, &x);
        if (!dn_base_key_eq(&a, &b) || loot_refused(tr, ls, r, it, &x)) continue;
        x.sfx = NULL; x.nsfx = 0; x.worn = NULL; x.nworn = 0; x.has_worn = 0;  /* put away, it is no longer worn or lit */
        contents_add(tr, ls->c, dn_render(&tr->A, &x, 1));
        tr_remove(tr, r->l, sc("put_in-unseen"), NONE);
    }
}

/* invent.c assigninvlet: the first free letter after lastinvnr, cyclic over a-zA-Z; 0 when none */
int predict_letter(Tracker *tr) {
    int64_t i = tr->lastinvnr;
    for (int k = 0; k < 52; k++) {
        i = ((i + 1) % 52 + 52) % 52;
        if (!inv_get(tr, let_of52(i))) return let_of52(i);
    }
    return 0;
}

static S last_word(S s) { int i = rfindch(s, ' '); return sub(s, i + 1, s.n); }

/* letters whose item matches a doname/xname text: exact knowledge first, then type identity (an xname text carries no
 * BUC, enchantment or count, so only the type is compared). ncands <= 0: the whole inventory */
int find(Tracker *tr, S text, const uint8_t *cands, int ncands, int loose, int xname, uint8_t *hits, Name *d) {
    static const char *const BARE[] = {"potion", "scroll", "wand", "ring", "spellbook", "amulet", "gem", "stone"};
    TItem *pool[56];
    int np = 0, n = 0;
    dn_parse(&tr->A, text, d);
    if (ncands > 0) { for (int i = 0; i < ncands; i++) { TItem *it = inv_get(tr, cands[i]); if (it) pool[np++] = it; } }
    else EACH(tr, it) pool[np++] = it;
    if (!xname) {
        Key k = dn_key(&tr->T, d);
        for (int i = 0; i < np; i++)
            if (pool[i]->d) { Key x = dn_key(&tr->T, pool[i]->d); if (dn_key_eq(&x, &k)) hits[n++] = pool[i]->l; }
        if (n || !loose) return n;
    }
    BaseKey bk = dn_base_key(&tr->T, d);
    for (int i = 0; i < np; i++)
        if (pool[i]->d) { BaseKey x = dn_base_key(&tr->T, pool[i]->d); if (dn_base_key_eq(&x, &bk)) hits[n++] = pool[i]->l; }
    if (n) return n;
    S sb = dn_singular(&tr->T, d->base);
    for (int pass = 0; pass < 2 && !n; pass++) {
        if (pass) {
            /* picked up blind: the item shows only its class word until sight returns (invent.c learn_unseen_invent) */
            S w = last_word(sb);
            int bare = 0;
            for (int i = 0; i < 8; i++) bare |= seqc(w, BARE[i]);
            if (!bare) break;
            sb = w;
        }
        for (int i = 0; i < np; i++) if (pool[i]->d && seq(dn_singular(&tr->T, pool[i]->d->base), sb)) hits[n++] = pool[i]->l;
    }
    return n;
}

int pick(Tracker *tr, const uint8_t *hits, int n) {
    if (!n) return 0;
    if (tr->sel) {
        int one = 0, k = 0;
        for (int i = 0; i < n; i++) if (tr->sel->letter && hits[i] == tr->sel->letter) return hits[i];
        for (int i = 0; i < n; i++) if (memchr(tr->sel->cands, hits[i], tr->sel->ncands)) { one = hits[i]; k++; }
        if (k == 1) return one;
    }
    return hits[0];
}

void placeholder(Tracker *tr, int l, int cls, S why) {
    TItem *it = mk_item(tr, l, (S){0}, K_PLACEHOLDER, cls, 0, NONE);
    it->c = cls;
    set_item(tr, it, why);
}

/* ---------------------------------------------------------------- knowledge */

void scroll_reads_settle(Tracker *tr);  /* ident.c */

static void disco_set(Tracker *tr, S k, S name, S called) {
    int had = 0, i;
    for (i = 0; i < tr->disco.n; i++) had |= seq(tr->disco.v[i].name, name);
    for (i = 0; i < tr->disco.n; i++)
        if (seq(tr->disco.v[i].k, k)) { tr->disco.v[i].name = name; tr->disco.v[i].called = called; break; }
    if (i == tr->disco.n) PUSH(tr->disco, ((Disco){k, name, called}));
    /* a monster's earlier read may be settled by it (ident.c read_check) */
    if (!had && (seqc(name, "scroll of teleportation") || seqc(name, "scroll of create monster"))) scroll_reads_settle(tr);
}

static int pair_of(S s) { return startsc(s, "pair of ") || startsc(s, "set of "); }

void rename_item(Tracker *tr, TItem *it, S base, S called) {
    Name *d = it->d;
    S old = dn_singular(&tr->A, d->base);
    if (pair_of(old) && !pair_of(base)) base = scat3(&tr->A, sub(old, 0, sfind(old, sc(" of "), 0)), sc(" of "), base);
    d->base = d->quan != 1 ? plural(&tr->A, base) : dn_singular(&tr->A, base);
    if (called.n) d->called = called;
    it->t = dn_render(&tr->A, d, 1);
    it->k = K_RENAMED;
    changed(tr);
}

/* an identification showed a new name at a letter (identify.c prinv): the old appearance is that type, when the type is
 * one the appearance can be (letter reuse, polymorph and #adjust change the base too) */
void learn_rename(Tracker *tr, TItem *old, TItem *new) {
    S ob = dn_singular(&tr->A, old->d->base), nb = dn_singular(&tr->A, new->d->base);
    if (old->c && new->c && old->c != new->c) return;
    const Obj *x = dn_obj_lookup(&tr->T, nb), *ts[64];
    int n = dn_types_for(&tr->T, ob, ts, 64), in = 0;
    for (int i = 0; i < n && i < 64; i++) in |= ts[i] == x;
    if (!dn_is_desc(ob) || !x || !in || n <= 1 || old->d->called.n) return;
    disco_set(tr, ob, nb, new->d->called);
    EACH(tr, it) {
        if (it == old || !it->d) continue;
        if (seq(dn_singular(&tr->T, it->d->base), ob) && !it->d->called.n) rename_item(tr, it, new->d->base, new->d->called);
    }
}

/* the game identified an object type: every carried item with that appearance shows the name. Only a shuffled appearance
 * that can be that type is learned (not a bare 'potion' seen blind, not a fixed appearance) */
void learn_type(Tracker *tr, S appearance, S name, S why) {
    S ap = dn_singular(&tr->A, appearance);
    if (seq(ap, dn_singular(&tr->T, name))) return;
    const Obj *x = dn_obj_lookup(&tr->T, name), *ts[64];
    int n = dn_types_for(&tr->T, ap, ts, 64), in = 0;
    for (int i = 0; i < n && i < 64; i++) in |= ts[i] == x;
    if (n == 1 && in && x->desc && x->full) known_type(tr, sc(x->full));  /* a fixed look (unlabeled, clear) is discovered too: o_init.c discover_object */
    if (n <= 1 || (x && !in)) return;
    disco_set(tr, ap, name, (S){0});
    EACH(tr, it)
        if (it->d && seq(dn_singular(&tr->T, it->d->base), ap)) {
            it->d->called = (S){0};
            rename_item(tr, it, name, (S){0});
            it->why = why;
        }
}

/* a type learned from the effect of using an item whose appearance is not known (which of several candidates was used):
   recorded under its own name, so the types the hero knows include it; the appearance follows when the choice resolves */
void known_type(Tracker *tr, S name) { disco_set(tr, name, name, (S){0}); }

void call_type(Tracker *tr, S appearance, S name) {
    S ap = dn_singular(&tr->A, appearance);
    int i;
    for (i = 0; i < tr->called.n; i++) if (seq(tr->called.v[i].k, ap)) { tr->called.v[i].v = name; break; }
    if (i == tr->called.n) PUSH(tr->called, ((KV){ap, name}));
    EACH(tr, it)
        if (it->d && seq(dn_singular(&tr->T, it->d->base), ap)) {
            it->d->called = name;
            it->t = dn_render(&tr->A, it->d, 1);
            changed(tr);
        }
}
