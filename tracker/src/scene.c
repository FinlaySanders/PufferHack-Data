/* Discoveries the map shows and no message names (nethack/identify.json by_the_map_only): a monster reading an
 * unidentified scroll in view and vanishing (teleportation, muse.c mon_tele) or getting company (create monster, as one
 * zapping an unidentified wand not at itself), one zapping itself with an unidentified wand and vanishing
 * (teleportation), one zapping such a wand and leaving a hole where it stood (digging, when the ESC hid "has made a
 * hole"), and the hero reading an unidentified scroll and standing four or more cells away on the same level
 * (teleportation, teleds learns the scroll when the jump is far) or in place with a new monster beside (create
 * monster). The frame layer's Scene per frame gives the hero's cell and the map around it. Rules designed on 400
 * held-out engine replays (docs/tracker.md 2.2): a type already known never changes look. */
#include "track.h"

enum { MI_TELE = 1, MI_CREATE, MI_SELFTELE, MI_DIG, MI_ZCREATE };

static const Scene *scene(Tracker *tr, int64_t f) { return f >= 0 && f < tr->nscenes ? &tr->scenes[f] : NULL; }

/* the first frame from f on, within n, whose cursor sat on the hero */
static const Scene *hero_at(Tracker *tr, int64_t f, int n) {
    for (int64_t k = f; k <= f + n; k++) { const Scene *s = scene(tr, k); if (s && s->hy >= 0) return s; }
    return NULL;
}

static int cell_at(const Scene *s, int r, int c) {
    if (!s || s->cy < 0) return 0;
    int dr = r - s->cy + 3, dc = c - s->cx + 3;
    return dr >= 0 && dr < 7 && dc >= 0 && dc < 7 ? s->c[dr * 7 + dc] : 0;
}

/* apply.c jump: the hero stands two cells or more from where they were when the cursor is next on them after "Where do you
   want to jump?", within the jump's two moves (one refused or escaped leaves them there, and a step after it is one cell) */
int sc_jumped(Tracker *tr, int64_t f) {
    const Scene *a = NULL;
    for (int64_t k = f; k >= 0 && k > f - 8 && !a; k--) { const Scene *s = scene(tr, k); if (s && s->hy >= 0) a = s; }
    for (int64_t k = f + 1; a && k <= f + 400; k++) {
        const Scene *b = scene(tr, k);
        if (!b || b->depth != a->depth || b->turn > a->turn + 2) return 0;
        if (b->hy < 0 || (b->hy == a->hy && b->hx == a->hx)) continue;
        int dy = abs(b->hy - a->hy), dx = abs(b->hx - a->hx);
        return (dy > 1 || dx > 1) && cell_at(b, a->hy, a->hx) != '@';
    }
    return 0;
}

static int is_mon(int ch) { return isal(ch) || ch == '@' || ch == '&' || ch == '\'' || ch == ';' || ch == ':'; }

static int mons_in(const Scene *s) {
    int n = 0;
    for (int i = 0; i < 49; i++) n += i != 24 && is_mon(s->c[i]);
    return n;
}

static int type_known(Tracker *tr, S name) {
    for (int i = 0; i < tr->disco.n; i++) if (seq(tr->disco.v[i].name, name)) return 1;
    return 0;
}

/* an unidentified look of class cls (a shuffled appearance), or none */
static S use_look(Tracker *tr, S look, int cls) {
    const char *pre[] = {"blessed ", "cursed ", "uncursed ", "greased "};
    for (int i = 0; i < 4; i++) if (startsc(look, pre[i])) look = sub(look, (int)strlen(pre[i]), look.n);
    int sp = sfind(look, sc(" ("), 0);
    if (sp > 0) look = sub(look, 0, sp);
    look = dn_singular(&tr->T, strip(look));
    const Obj *ts[64];
    int n = dn_types_for(&tr->T, look, ts, 64);
    if (n <= 1 || !dn_is_desc(look) || ts[0]->cls != cls) return (S){0};
    return look;
}

/* the letter sym within 1 of (r, c) at s, the hero's cell excepted */
static int letter_near(const Scene *s, int r, int c, int sym, const Scene *h) {
    for (int rr = r - 1; rr <= r + 1; rr++)
        for (int cc = c - 1; cc <= c + 1; cc++)
            if (!(rr == h->hy && cc == h->hx) && cell_at(s, rr, cc) == sym) return 1;
    return 0;
}

static void infer(Tracker *tr, int kind, S look, const char *name, int64_t f) {
    if (type_known(tr, sc(name))) return;
    map_resolve(tr, (S){0});
    tr->mapinf = (MapInf){1, kind, sdup(&tr->A, look), sc(name), f, tr->cur_msg->more};
    log_ev(tr, "map", "type", sc(name));
}

void map_use_check(Tracker *tr, S text) {
    Cap c;
    if (!tr->cur_msg || !tr->nscenes || !rx_match(&RX_disco_MONUSE, text, 0, &c) || c.v[4] < 0) return;
    int read = has(text, " reads "), self = has(text, "self with "), zap = !read && has(text, " zaps ");
    if (!read && !zap) return;
    S mon = sub(text, c.v[2], c.v[3]);
    if (startsc(mon, "invisible ")) mon = sub(mon, 10, mon.n);
    int sym = mon_sym(mon);
    S look = use_look(tr, sub(text, c.v[4], c.v[5]), read ? '?' : '/');
    if (!sym || !look.p) return;
    int64_t f = tr->cur_msg->f;
    const Scene *h = hero_at(tr, f, 4), *b = scene(tr, f - 1), *a = scene(tr, f);
    if (!h || !b || !a) return;
    int rr = 0, rc = 0, n = 0;  /* the user: the one cell of its letter within 2 of the hero before the message */
    for (int r = h->hy - 2; r <= h->hy + 2; r++)
        for (int cc = h->hx - 2; cc <= h->hx + 2; cc++)
            if (!(r == h->hy && cc == h->hx) && cell_at(b, r, cc) == sym) { n++; rr = r; rc = cc; }
    if (n != 1) return;
    int gone = !is_mon(cell_at(a, rr, rc)) && !letter_near(a, rr, rc, sym, h);
    if (read && gone) { infer(tr, MI_TELE, look, "scroll of teleportation", f); return; }
    if (self && gone) { infer(tr, MI_SELFTELE, look, "wand of teleportation", f); return; }
    if (read && cell_at(a, rr, rc) == sym) {
        for (int r = rr - 2; r <= rr + 2; r++)
            for (int cc = rc - 2; cc <= rc + 2; cc++)
                if (!(r == h->hy && cc == h->hx) && cell_at(a, r, cc) != '@' && is_mon(cell_at(a, r, cc)) && !is_mon(cell_at(b, r, cc))) {
                    infer(tr, MI_CREATE, look, "scroll of create monster", f);
                    return;
                }
    }
    /* muse.c use_defensive MUSE_WAN_CREATE_MONSTER: no message, one more monster in view and it stands beside the zapper */
    if (zap && !self && cell_at(a, rr, rc) == sym && a->cy == b->cy && a->cx == b->cx && mons_in(a) > mons_in(b)) {
        for (int r = rr - 1; r <= rr + 1; r++)
            for (int cc = rc - 1; cc <= rc + 1; cc++)
                if (!(r == h->hy && cc == h->hx) && is_mon(cell_at(a, r, cc)) && !is_mon(cell_at(b, r, cc))) {
                    infer(tr, MI_ZCREATE, look, "wand of create monster", f);
                    return;
                }
    }
    if (zap && !self) {  /* the hole shows once the zapper fell through: at the hero's next move */
        const Scene *nx = hero_at(tr, f + 1, 8);
        if (nx && cell_at(nx, rr, rc) == '^' && !letter_near(nx, rr, rc, sym, nx)) infer(tr, MI_DIG, look, "wand of digging", f);
    }
}

/* "You kill it!", "It bites!": the vanished monster is still there, unseen (make invisible) */
static int it_talk(S t) { return startsc(t, "It ") || has(t, " it!") || has(t, " it.") || has(t, " it ") ; }

void map_resolve(Tracker *tr, S text) {
    MapInf *m = &tr->mapinf;
    Cap c;
    if (!m->on) return;
    if (m->kind == MI_ZCREATE) {
        int next = text.p && tr->cur_msg && tr->cur_msg->f == m->f + 1;
        if (m->more && !next) { m->on = 0; return; }  /* the --More-- held the effect's message and it was dismissed unseen */
        if (text.p && tr->cur_msg && rx_match(&RX_disco_STOPOCC, text, 0, &c)) {  /* comes before the wand's effect */
            m->f = tr->cur_msg->f; m->more = tr->cur_msg->more;
            return;
        }
    }
    m->on = 0;
    if (text.p && m->kind == MI_CREATE && startsc(text, "Call ")) return;  /* no created monster seen: read.c docall */
    if (text.p && m->kind == MI_SELFTELE && it_talk(text)) return;
    if (text.p && m->kind == MI_ZCREATE && rx_match(&RX_disco_ZAPFX, text, 0, &c)) return;  /* another wand's effect */
    learn_type(tr, m->look, m->name, sc("map"));
}

void map_sel_done(Tracker *tr, Sel *s) {
    if (!s || s->map_done || !tr->nscenes || !seqc(s->verb, "read") || s->learned.p || s->answered <= 0) return;
    s->map_done = 1;
    S name = sc("scroll of teleportation"), look = {0};
    if (s->letter) {  /* the scroll read, else any of the candidates (the look follows when the choice resolves, as ident.c) */
        TItem *it = s->has_removed && s->removed ? s->removed : inv_get(tr, s->letter);
        if (!it || !it->d || it->c != '?') return;
        look = dn_singular(&tr->T, it->d->base);
        if (!dn_is_desc(look)) return;
    }
    int alone = 0, hid = 0;  /* messages in the read's frame; a --More-- whose next message was dismissed unseen */
    for (int i = tr->cur_i; i >= 0 && i < tr->nmsgs && tr->msgs[i]->f > s->f; i--) {
        const Msg *x = tr->msgs[i];
        if (startsc(x->text, "Call ")) return;
        alone += x->f == s->f + 1;
        hid |= x->more && !(i + 1 < tr->nmsgs && tr->msgs[i + 1]->f == x->f + 1);
    }
    const Scene *b = NULL, *a = hero_at(tr, s->f + 1, 40);
    for (int64_t k = s->f - 1; k >= 0 && k >= s->f - 12 && !b; k--) { const Scene *x = scene(tr, k); if (x && x->hy >= 0) b = x; }
    if (!a || !b || a->depth != b->depth || a->depth < 0 || a->turn > s->turn + 1) return;
    int dr = a->hy - b->hy, dc = a->hx - b->hx;
    if (dr < 0) dr = -dr;
    if (dc < 0) dc = -dc;
    if ((dr > dc ? dr : dc) < 4) {  /* read.c seffects SCR_CREATE_MONSTER: known when a created monster is seen, beside the hero */
        const Scene *p = scene(tr, s->f), *q = scene(tr, s->f + 1);
        int new = 0;
        if (dr || dc || !p || !q || p->cy != b->hy || p->cx != b->hx || q->cy != b->hy || q->cx != b->hx || alone != 1 || hid) return;
        for (int k = 0; k < s->ncands && !look.p; k++) {  /* read.c doread: no Call prompt for a type the hero named */
            TItem *it = inv_get(tr, s->cands[k]);
            if (it && it->d && it->c == '?' && it->d->called.n) return;
        }
        for (int r = b->hy - 1; r <= b->hy + 1; r++)
            for (int cc = b->hx - 1; cc <= b->hx + 1; cc++)
                new |= !(r == b->hy && cc == b->hx) && is_mon(cell_at(q, r, cc)) && !is_mon(cell_at(p, r, cc));
        if (!new || mons_in(q) <= mons_in(p)) return;
        name = sc("scroll of create monster");
        for (int i = 0; i < tr->disco.n; i++) if (look.p && seq(tr->disco.v[i].k, look)) return;
    }
    if (type_known(tr, name)) return;
    if (look.p) learn_type(tr, look, name, sc("map"));
    else { known_type(tr, name); s->learned = name; }
    log_ev(tr, "map", "type", name);
}
