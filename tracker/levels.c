/* levels.h: the branch and special level of every level a game visited, from
 * in order: the fixed special-level maps (levels.inc), landmark messages, the Oracle's fountains, the stairs graph and
 * the map style (Mines caves have no long straight walls) */
#include "levels.h"
#include "rx.h"
#include "levels.inc"

enum { M_VALLEY, M_GEHENNOM_ENTRY, M_SANCTUM, M_ORACLE, M_ROGUE, M_QUEST_PORTAL, M_VIBRATING, M_TEMPLE, M_SHOP, M_N };
static const Rx *const MSG_RX[M_N] = {&RX_levels_MSG_valley, &RX_levels_MSG_gehennom_entry, &RX_levels_MSG_sanctum,
                                     &RX_levels_MSG_oracle, &RX_levels_MSG_rogue, &RX_levels_MSG_quest_portal,
                                     &RX_levels_MSG_vibrating, &RX_levels_MSG_temple, &RX_levels_MSG_shop};
static const int ARRIVAL[M_N] = {1, 1, 0, 0, 1, 1, 0, 0, 0};

/* the templates' (branch, special) and depth range, by the letters their name starts with (dat/dungeon.def, loose) */
static const struct { const char *key, *branch, *special; int lo, hi; } TKEY[] = {
    {"soko", "sokoban", NULL, 1, 9}, {"minetn", "mines", "minetown", 4, 9}, {"minend", "mines", "mines_end", 9, 14},
    {"medusa", "dungeons", "medusa", 20, 26}, {"castle", "dungeons", "castle", 24, 30}, {"bigrm", "dungeons", "bigroom", 9, 13},
    {"valley", "gehennom", "valley", 25, 31}, {"juiblex", "gehennom", "juiblex", 28, 40}, {"orcus", "gehennom", "orcus", 34, 50},
    {"asmodeus", "gehennom", "asmodeus", 26, 40}, {"baalz", "gehennom", "baalzebub", 30, 46},
    {"sanctum", "gehennom", "sanctum", 40, 60}, {"wizard", "gehennom", "wizard_tower", 36, 58},
    {"fakewiz", "gehennom", "fake_wizard", 36, 58}, {"tower", "vlad", NULL, 33, 50}, {"knox", "ludios", "knox", 0, 99}};
#define NTKEY ((int)(sizeof TKEY / sizeof *TKEY))
#define NTPL ((int)(sizeof LV_TPL / sizeof *LV_TPL))

static int is_struct(int c) { return c && strchr("-|#+.<>{}_\\", c) != NULL; }
static int is_wall(int c) { return c == '-' || c == '|'; }

typedef struct { int h, w, key, n; uint8_t *wall, *water, *other, *solid; } Tpl;
static Tpl TPLS[NTPL];

static int tkey(const char *name) {
    int n = 0;
    while (name[n] >= 'a' && name[n] <= 'z') n++;
    for (int k = 0; k < NTKEY; k++)
        if ((int)strlen(TKEY[k].key) == n && !strncmp(TKEY[k].key, name, n)) return k;
    return -1;
}

static void tpl_init(void) {
    static int done;
    if (done) return;
    done = 1;
    for (int i = 0; i < NTPL; i++) {
        const LvTpl *t = &LV_TPL[i];
        Tpl *p = &TPLS[i];
        int m = t->h * t->w;
        p->h = t->h; p->w = t->w; p->key = tkey(t->name);
        p->wall = calloc(m, 1); p->water = calloc(m, 1); p->other = calloc(m, 1); p->solid = calloc(m, 1);
        for (int j = 0; j < m; j++) {
            int c = (uint8_t)t->cells[j];
            p->wall[j] = c == '-' || c == '|' || c == 'S';
            p->water[j] = c == '}' || c == 'P' || c == 'W' || c == 'L';
            p->other[j] = c != 'x' && !p->wall[j] && !p->water[j] && c != '+' && c != 'D' && c != 'B';
            p->solid[j] = p->wall[j] && c != 'S';
            p->n += p->wall[j] + p->water[j];
        }
    }
}

typedef struct { const uint8_t *p; int h, w; } Map;

/* sum over the template of a[y+i][x+j] * t[i][j]: the valid cross-correlation at (y, x) */
static int corr_at(const uint8_t *a, int W, const uint8_t *t, int h, int w, int y, int x) {
    int s = 0;
    for (int i = 0; i < h; i++) {
        const uint8_t *ar = a + (y + i) * W + x, *tr = t + i * w;
        for (int j = 0; j < w; j++) s += ar[j] & tr[j] ? ar[j] : 0;
    }
    return s;
}

/* best fixed special-level map for a level's remembered map: index into LV_TPL (-1 none), matched and contradicting cells */
static int match_template(Map mp, int64_t depth, int *tp_out, int *fp_out) {
    int H = mp.h, W = mp.w, m = H * W, nw = 0;
    uint8_t *wall = malloc(m), *water = malloc(m), *ww = malloc(m), *floor_ = malloc(m);
    for (int j = 0; j < m; j++) {
        int c = mp.p[j];
        wall[j] = is_wall(c); water[j] = c == '}'; ww[j] = wall[j] + water[j]; floor_[j] = c == '.' || c == '#';
        nw += wall[j] + water[j];
    }
    int best = -1, btp = 0, bfp = 0;
    if (nw >= 20)
        for (int i = 0; i < NTPL; i++) {
            Tpl *t = &TPLS[i];
            if (depth != NONE && !(TKEY[t->key].lo <= depth && depth <= TKEY[t->key].hi)) continue;
            if (t->h > H || t->w > W) continue;
            int bk = -1, ktp = 0, kfp = 0, bscore = 0;
            for (int y = 0; y + t->h <= H; y++)
                for (int x = 0; x + t->w <= W; x++) {
                    int tp = corr_at(wall, W, t->wall, t->h, t->w, y, x) + corr_at(water, W, t->water, t->h, t->w, y, x);
                    int fp = corr_at(ww, W, t->other, t->h, t->w, y, x) + corr_at(floor_, W, t->solid, t->h, t->w, y, x);
                    if (bk < 0 || tp - 4 * fp > bscore) { bk = 1; bscore = tp - 4 * fp; ktp = tp; kfp = fp; }
                }
            const char *key = TKEY[t->key].key;
            double cover = !strcmp(key, "soko") ? 0.7 : !strcmp(key, "castle") || !strcmp(key, "bigrm") ? 0.2 : 0.35;
            double need = cover * t->n > 30 ? cover * t->n : 30, slack = 0.05 * ktp > 2 ? 0.05 * ktp : 2;
            if (ktp >= need && kfp <= slack && (best < 0 || ktp - 4 * kfp > btp - 4 * bfp)) { best = i; btp = ktp; bfp = kfp; }
        }
    free(wall); free(water); free(ww); free(floor_);
    *tp_out = btp; *fp_out = bfp;
    return best;
}

static int oracle_fountains(Map mp) {
    int n = 0;
    for (int j = 0; j < mp.h * mp.w; j++) n += mp.p[j] == '{';
    if (n < 4) return 0;
    for (int i = 0; i + 2 < mp.h; i++)
        for (int j = 0; j + 2 < mp.w; j++) {
            const uint8_t *r0 = mp.p + i * mp.w, *r1 = r0 + mp.w, *r2 = r1 + mp.w;
            if (r0[j + 1] == '{' && r1[j] == '{' && r1[j + 2] == '{' && r2[j + 1] == '{') return 1;
        }
    return 0;
}

typedef struct { int h, floor, altar; double lng; int has_lng; } Style;

static Style style(Map mp) {
    Style st = {0};
    int lng = 0;
    for (int i = 0; i < mp.h; i++) {
        int run = 0;
        for (int j = 0; j <= mp.w; j++) {
            int v = j < mp.w && mp.p[i * mp.w + j] == '-';
            if (v) { run++; st.h++; }
            else { if (run >= 5) lng += run; run = 0; }
        }
    }
    for (int j = 0; j < mp.h * mp.w; j++) { st.floor += mp.p[j] == '.'; st.altar += mp.p[j] == '_'; }
    st.has_lng = st.h > 0;
    st.lng = st.h ? (double)lng / st.h : 0;
    return st;
}

static double maze_score(Map mp, int *ok) {  /* share of floor cells in one-wide passages */
    int n = 0, k = 0;
    *ok = 0;
    #define CELL(i, j) mp.p[(i) * mp.w + (j)]
    #define WL(i, j) (is_wall(CELL(i, j)) || CELL(i, j) == ' ')
    for (int i = 1; i + 1 < mp.h; i++)
        for (int j = 1; j + 1 < mp.w; j++)
            if (CELL(i, j) == '.') {
                n++;
                k += (WL(i, j - 1) && WL(i, j + 1)) || (WL(i - 1, j) && WL(i + 1, j));
            }
    #undef CELL
    #undef WL
    if (n < 30) return 0;
    *ok = 1;
    return (double)k / n;
}

typedef struct {
    int id, nvis, first_s, first_f, msgs, has_map, has_style, has_tpl, tpl;
    int64_t depth;
    S loc;
    const char *kind, *branch, *special, *why;
    Map map;
    Style st;
    double mines_m;
    int64_t (*vis)[3];
} Nd;
typedef struct { int frm, to, dir, stairs, s, f0; } Tr;

static int first_lt(const Nd *a, const Nd *b) { return a->first_s != b->first_s ? a->first_s < b->first_s : a->first_f < b->first_f; }

static int cmp_first(const void *x, const void *y) {  /* stable on equal keys by id */
    const Nd *a = *(Nd *const *)x, *b = *(Nd *const *)y;
    if (first_lt(a, b)) return -1;
    if (first_lt(b, a)) return 1;
    return a->id - b->id;
}
static int cmp_depth(const void *x, const void *y) {
    const Nd *a = *(Nd *const *)x, *b = *(Nd *const *)y;
    int64_t da = a->depth == NONE ? 0 : a->depth, db = b->depth == NONE ? 0 : b->depth;
    return da != db ? (da < db ? -1 : 1) : a->id - b->id;
}

static const char *astr(Arena *a, S s) { char *c = aalloc(a, s.n + 1); memcpy(c, s.p, s.n); c[s.n] = 0; return c; }

LvClass *lv_classify(Arena *a, Jv *ex, const uint8_t *maps, Jv *lvmsgs) {
    tpl_init();
    Jv *jn = jv_get(ex, "nodes"), *jt = jv_get(ex, "trans");
    int N = jn ? jn->n : 0, T = jt ? jt->n : 0;
    Nd *nd = aalloc(a, (N + 1) * sizeof *nd);
    memset(nd, 0, (N + 1) * sizeof *nd);
    for (int i = 0; i < N; i++) {
        Jv *x = jn->v[i], *m = jv_get(x, "map"), *vs = jv_get(x, "visits"), *fi = jv_get(x, "first");
        Nd *d = &nd[i];
        d->id = (int)jv_i(jv_get(x, "id"), i);
        d->loc = jv_s(jv_get(x, "loc"));
        S k = jv_s(jv_get(x, "kind"));
        d->kind = k.p ? astr(a, k) : NULL;
        d->depth = jv_i(jv_get(x, "depth"), NONE);
        if (m && m->t == J_ARR) { d->has_map = 1; d->map = (Map){maps + jv_i(m->v[2], 0), (int)jv_i(m->v[0], 0), (int)jv_i(m->v[1], 0)}; }
        d->nvis = vs ? vs->n : 0;
        d->vis = aalloc(a, (d->nvis + 1) * sizeof *d->vis);
        for (int k2 = 0; k2 < d->nvis; k2++) for (int c = 0; c < 3; c++) d->vis[k2][c] = jv_i(vs->v[k2]->v[c], 0);
        d->first_s = (int)jv_i(fi->v[0], 0); d->first_f = (int)jv_i(fi->v[1], 0);
    }
    Tr *tr = aalloc(a, (T + 1) * sizeof *tr);
    for (int i = 0; i < T; i++) {
        Jv *x = jt->v[i];
        tr[i] = (Tr){x->v[0]->t == J_INT ? (int)x->v[0]->i : -1, (int)jv_i(x->v[1], -1), (int)jv_i(x->v[2], 0),
                     seqc(jv_s(x->v[3]), "stairs"), (int)jv_i(x->v[4], 0), (int)jv_i(x->v[5], 0)};
    }
    /* the landmark messages, each to the level it was said on */
    for (int i = 0; lvmsgs && i < lvmsgs->n; i++) {
        Jv *m = lvmsgs->v[i];
        int s = (int)jv_i(m->v[0], 0);
        int64_t f = jv_i(m->v[1], 0);
        S t = jv_s(m->v[2]);
        Cap c;
        for (int k = 0; k < M_N; k++) {
            if (!t.p || !rx_search(MSG_RX[k], t, 0, &c)) continue;
            Nd *on = NULL;
            for (int j = 0; j < N && !on; j++)
                for (int v = 0; v < nd[j].nvis; v++)
                    if (nd[j].vis[v][0] == s && nd[j].vis[v][1] <= f && f <= nd[j].vis[v][2]) { on = &nd[j]; break; }
            if (ARRIVAL[k] && !on) {  /* said on arrival, possibly before the status line shows the new level */
                int64_t best_f = 0; int best_id = -1;
                for (int j = 0; j < N; j++)
                    for (int v = 0; v < nd[j].nvis; v++) {
                        int64_t f0 = nd[j].vis[v][1];
                        if (nd[j].vis[v][0] == s && f <= f0 && f0 <= f + 6 && (best_id < 0 || f0 < best_f || (f0 == best_f && nd[j].id < best_id)))
                            { best_f = f0; best_id = j; }
                    }
                if (best_id >= 0) on = &nd[best_id];
            }
            if (on) on->msgs |= 1 << k;
        }
    }
    Nd **main_ = aalloc(a, (N + 1) * sizeof *main_);
    int nm = 0;
    for (int i = 0; i < N; i++) {
        Nd *d = &nd[i];
        const char *k = d->kind;
        if (k && !strcmp(k, "quest")) { d->branch = "quest"; d->why = "status"; d->special = d->depth == 1 ? "quest_home" : NULL; }
        else if (k && !strcmp(k, "ludios")) { d->branch = "ludios"; d->special = "knox"; d->why = "status"; }
        else if (k && !strcmp(k, "endgame")) {
            char *sp = aalloc(a, d->loc.n + 1);
            for (int j = 0; j < d->loc.n; j++) { int c = d->loc.p[j]; sp[j] = c == ' ' ? '_' : c >= 'A' && c <= 'Z' ? c + 32 : c; }
            sp[d->loc.n] = 0;
            d->branch = "endgame"; d->special = sp; d->why = "status";
        } else main_[nm++] = d;
    }
    for (int i = 0; i < nm; i++) {
        Nd *d = main_[i];
        if (d->has_map) { d->st = style(d->map); d->has_style = 1; }
        int tp, fp, t = d->has_map ? match_template(d->map, d->depth, &tp, &fp) : -1;
        int entry = -1;
        for (int j = 0; j < T; j++) if (tr[j].to == d->id) { entry = j; break; }
        if (t >= 0 && !strncmp(LV_TPL[t].name, "soko", 4) && !(entry >= 0 && tr[entry].dir == -1)) t = -1;  /* Sokoban is entered going up */
        if (t >= 0) {
            const char *name = LV_TPL[t].name;
            int k = TPLS[t].key;
            const char *sp = TKEY[k].special;
            if (!strcmp(TKEY[k].key, "soko")) { char *x = aalloc(a, 10); snprintf(x, 10, "sokoban_%c", name[4]); sp = x; }
            else if (!strcmp(TKEY[k].key, "tower")) { char *x = aalloc(a, 8); snprintf(x, 8, "vlad_%c", name[5]); sp = x; }
            d->branch = TKEY[k].branch; d->special = sp; d->why = "map";
        }
        int m = d->msgs;
        if (m & 1 << M_VALLEY) { d->branch = "gehennom"; d->special = "valley"; d->why = "message"; }
        else if (m & 1 << M_SANCTUM) { d->branch = "gehennom"; d->special = "sanctum"; d->why = "message"; }
        else if (!d->branch && ((m & 1 << M_ORACLE) || (d->has_map && oracle_fountains(d->map))))
            { d->branch = "dungeons"; d->special = "oracle"; d->why = m & 1 << M_ORACLE ? "message" : "map"; }
        else if (!d->branch && (m & 1 << M_ROGUE)) { d->branch = "dungeons"; d->special = "rogue"; d->why = "message"; }
        else if (!d->branch && (m & 1 << M_QUEST_PORTAL)) { d->branch = "dungeons"; d->special = "quest_portal"; d->why = "message"; }
        if ((m & 1 << M_VIBRATING) && (!d->branch || !strcmp(d->branch, "gehennom"))) {
            d->branch = "gehennom"; d->special = d->special ? d->special : "vibrating_square";
            d->why = d->why ? d->why : "message";
        }
    }
    #define IS(x, v) ((x) && !strcmp((x), (v)))
    /* Gehennom: from the Valley (or the first 'It is hot here') down; Vlad's Tower: a second level at a Gehennom depth
     * entered by going up */
    int64_t vdepth = NONE, hell = NONE, castle = NONE;
    for (int i = 0; i < nm; i++) {
        Nd *d = main_[i];
        if (d->depth != NONE && (IS(d->branch, "gehennom") || (d->msgs & 1 << M_GEHENNOM_ENTRY)) && (hell == NONE || d->depth < hell)) hell = d->depth;
    }
    for (int i = 0; i < nm && castle == NONE; i++) if (IS(main_[i]->special, "castle")) castle = main_[i]->depth;
    vdepth = hell != NONE ? hell : castle != NONE ? castle + 1 : NONE;
    if (vdepth != NONE) {
        for (int i = 0; i < nm; i++) {  /* the Castle is the main dungeon's last level, right above the Valley */
            Nd *d = main_[i];
            if (d->depth == vdepth - 1 && (!d->branch || IS(d->branch, "dungeons")) && !d->special)
                { d->branch = "dungeons"; d->special = "castle"; d->why = d->why ? d->why : "graph"; }
        }
        for (int pass = 0; pass < 3; pass++)  /* Vlad's Tower: a level next to a tower-map level by stairs, at a seen Gehennom depth */
            for (int j = 0; j < T; j++) {
                if (!tr[j].stairs || tr[j].frm < 0 || tr[j].to < 0) continue;
                Nd *A = NULL, *B = NULL;
                for (int i = 0; i < nm; i++) { if (main_[i]->id == tr[j].frm) A = main_[i]; if (main_[i]->id == tr[j].to) B = main_[i]; }
                if (!A || !B) continue;
                Nd *xy[2][2] = {{A, B}, {B, A}};
                for (int q = 0; q < 2; q++) {
                    Nd *x = xy[q][0], *y = xy[q][1];
                    if (!IS(x->branch, "vlad") || y->branch || y->depth == NONE || y->depth < vdepth) continue;
                    int other = 0;
                    for (int i = 0; i < nm; i++) if (IS(main_[i]->branch, "gehennom") && main_[i]->depth == y->depth && main_[i]->id != y->id) other = 1;
                    if (other) { y->branch = "vlad"; y->why = "graph"; }
                }
            }
        Nd **byf = aalloc(a, (nm + 1) * sizeof *byf);
        memcpy(byf, main_, nm * sizeof *byf);
        qsort(byf, nm, sizeof *byf, cmp_first);
        for (int i = 0; i < nm; i++) {
            Nd *d = byf[i];
            if (d->branch || d->depth == NONE || d->depth < vdepth) continue;
            int entry = -1;
            for (int j = 0; j < T; j++) if (tr[j].to == d->id) { entry = j; break; }
            Nd *frm = NULL;
            if (entry >= 0 && tr[entry].frm >= 0) for (int k = 0; k < nm; k++) if (main_[k]->id == tr[entry].frm) frm = main_[k];
            int c0 = -1, c1 = -1, ncol = 0;
            if (d->has_map)
                for (int x = 0; x < d->map.w; x++) {
                    int any = 0;
                    for (int y = 0; y < d->map.h && !any; y++) any = is_struct(d->map.p[y * d->map.w + x]);
                    if (any) { if (c0 < 0) c0 = x; c1 = x; ncol++; }
                }
            int small = ncol >= 5 && c1 - c0 <= 25;  /* the tower stands alone in solid rock */
            int older = 0;
            for (int k = 0; k < nm; k++) if (main_[k]->id != d->id && main_[k]->depth == d->depth && first_lt(main_[k], d)) older = 1;
            if (small && entry >= 0 && tr[entry].dir == -1 && frm && (!frm->branch || IS(frm->branch, "gehennom") || IS(frm->branch, "vlad")) && older)
                { d->branch = "vlad"; d->why = "graph"; }
            else { d->branch = "gehennom"; d->why = "depth"; }
        }
    }
    /* Mines against the main dungeon at depths 3-13: map style first, then the stairs, then one of each per depth */
    Nd **cand = aalloc(a, (nm + 1) * sizeof *cand);
    int nc = 0;
    for (int i = 0; i < nm; i++) {
        Nd *d = main_[i];
        if (!d->branch && d->depth != NONE && d->depth >= 3 && d->depth <= 13 && d->has_style) cand[nc++] = d;
    }
    for (int i = 0; i < nc; i++) {
        int ok;
        double ms = cand[i]->has_map ? maze_score(cand[i]->map, &ok) : (ok = 0, 0);
        if (ok && ms >= 0.3 && cand[i]->depth >= 9 && cand[i]->depth <= 14)
            { cand[i]->branch = "mines"; cand[i]->special = "mines_end"; cand[i]->why = "maze"; }  /* the Catacombs */
    }
    int k2 = 0;
    for (int i = 0; i < nc; i++) if (!cand[i]->branch) cand[k2++] = cand[i];
    nc = k2;
    for (int i = 0; i < nc; i++) {
        Nd *d = cand[i];
        Style *st = &d->st;
        double lng = d->st.has_lng ? st->lng : 1.0;
        int weak = st->h < 20 || st->floor < 25;
        d->mines_m = weak ? 0.0 : 0.45 - lng;
        if (weak && st->floor >= 15 && st->h >= 4 && lng == 0) d->mines_m = 0.05;
        if (d->depth >= 5 && d->depth <= 8 && ((d->msgs & (1 << M_TEMPLE | 1 << M_SHOP)) || st->altar)) d->mines_m = 0.0;
    }
    int (*edges)[2] = aalloc(a, (T + 1) * sizeof *edges);
    int ne = 0;
    for (int j = 0; j < T; j++) {
        if (!tr[j].stairs || tr[j].frm == tr[j].to) continue;
        int fi = -1, ti = -1;
        for (int i = 0; i < nc; i++) { if (cand[i]->id == tr[j].frm) fi = i; if (cand[i]->id == tr[j].to) ti = i; }
        if (fi < 0 || ti < 0) continue;
        int u = cand[fi]->depth < cand[ti]->depth ? fi : ti, l = u == fi ? ti : fi;
        int dup = 0;
        for (int e = 0; e < ne; e++) if (edges[e][0] == u && edges[e][1] == l) dup = 1;
        if (!dup) { edges[ne][0] = u; edges[ne][1] = l; ne++; }
    }
    /* the stairs edges in the order they were first taken, so the propagation is the same on every run */
    for (int it = 0; it < 20; it++) {
        int changed = 0;
        for (int e = 0; e < ne; e++) {
            double *mu = &cand[edges[e][0]]->mines_m, *ml = &cand[edges[e][1]]->mines_m;
            if (*mu > 0 && *ml <= 0) {
                if (*ml < 0 && -*ml > *mu) *mu = -0.001;
                else *ml = *ml > 0.001 ? *ml : 0.001;
                changed = 1;
            } else if (*ml < 0 && *mu >= 0 && !(*mu > 0)) { *mu = -0.001; changed = 1; }
        }
        if (!changed) break;
    }
    for (int i = 0; i < nc; i++) {  /* one main dungeon level and one Mines level per depth */
        int64_t dp = cand[i]->depth;
        int dod = 0, mines = 0;
        for (int k = 0; k < nm; k++) {
            if (main_[k]->depth != dp) continue;
            if (IS(main_[k]->branch, "dungeons") && (IS(main_[k]->why, "map") || IS(main_[k]->why, "message"))) dod = 1;
            if (IS(main_[k]->branch, "mines")) mines = 1;
        }
        if (dod && !mines) cand[i]->mines_m = cand[i]->mines_m > 0.3 ? cand[i]->mines_m : 0.3;
        else if (mines && !dod) cand[i]->mines_m = cand[i]->mines_m < -0.3 ? cand[i]->mines_m : -0.3;
    }
    for (int i = 0; i < nc; i++) {
        int other = -1, cnt = 0;
        for (int k = 0; k < nc; k++) if (cand[k]->depth == cand[i]->depth) { cnt++; if (k != i) other = k; }
        if (cnt != 2 || other < i) continue;
        Nd *x = cand[i], *y = cand[other];
        if ((x->mines_m > 0) == (y->mines_m > 0)) {
            Nd *hi = x->mines_m >= y->mines_m ? x : y, *lo = hi == x ? y : x;  /* sorted by -m, stable */
            if (x->mines_m == y->mines_m) { hi = x; lo = y; }
            hi->mines_m = hi->mines_m > 0.001 ? hi->mines_m : 0.001;
            lo->mines_m = lo->mines_m < -0.001 ? lo->mines_m : -0.001;
        }
    }
    for (int i = 0; i < nc; i++) if (cand[i]->mines_m > 0) { cand[i]->branch = "mines"; cand[i]->why = "style"; }
    Nd **byd = aalloc(a, (nm + 1) * sizeof *byd);  /* Minetown: a Mines level with a temple or shops */
    memcpy(byd, main_, nm * sizeof *byd);
    qsort(byd, nm, sizeof *byd, cmp_depth);
    for (int i = 0; i < nm; i++) {
        Nd *d = byd[i];
        if (IS(d->branch, "mines") && !d->special && ((d->msgs & (1 << M_TEMPLE | 1 << M_SHOP)) || (d->has_style && d->st.altar))) {
            int have = 0;
            for (int k = 0; k < nm; k++) if (IS(main_[k]->special, "minetown")) have = 1;
            if (!have) d->special = "minetown";
        }
    }
    for (int i = 0; i < nm; i++) if (!main_[i]->branch) { main_[i]->branch = "dungeons"; main_[i]->why = "default"; }
    #undef IS
    LvClass *out = aalloc(a, (N + 1) * sizeof *out);
    for (int i = 0; i < N; i++) out[i] = (LvClass){nd[i].branch, nd[i].special};
    return out;
}

typedef struct { int64_t s, f0, f1; int id; } Iv;
static int cmp_iv(const void *x, const void *y) {
    const Iv *a = x, *b = y;
    if (a->s != b->s) return a->s < b->s ? -1 : 1;
    if (a->f0 != b->f0) return a->f0 < b->f0 ? -1 : 1;
    if (a->f1 != b->f1) return a->f1 < b->f1 ? -1 : 1;
    return a->id - b->id;
}

void lv_annotate(Arena *a, Jv *ex, const LvClass *cls, Jv *rows) {
    Jv *jn = jv_get(ex, "nodes");
    int N = jn ? jn->n : 0, ni = 0;
    for (int i = 0; i < N; i++) { Jv *vs = jv_get(jn->v[i], "visits"); ni += vs ? vs->n : 0; }
    Iv *iv = aalloc(a, (ni + 1) * sizeof *iv);
    int k = 0;
    for (int i = 0; i < N; i++) {
        Jv *vs = jv_get(jn->v[i], "visits");
        for (int j = 0; vs && j < vs->n; j++) iv[k++] = (Iv){jv_i(vs->v[j]->v[0], 0), jv_i(vs->v[j]->v[1], 0), jv_i(vs->v[j]->v[2], 0), i};
    }
    qsort(iv, ni, sizeof *iv, cmp_iv);
    for (int r = 0; r < rows->n; r++) {
        Jv *row = rows->v[r], *st = jv_get(row, "stats");
        if (!st || st->t == J_NULL) continue;
        int64_t s = jv_i(jv_get(row, "s"), 0), f = jv_i(jv_get(row, "f"), 0);
        int lo = 0, hi = ni;  /* bisect_right on (s, f0) */
        while (lo < hi) {
            int m = (lo + hi) / 2;
            if (iv[m].s < s || (iv[m].s == s && iv[m].f0 <= f)) lo = m + 1; else hi = m;
        }
        int i = lo - 1;
        if (i >= 0 && iv[i].s == s && iv[i].f0 <= f && f <= iv[i].f1) {
            int id = iv[i].id;
            Jv *nid = jv_get(jn->v[id], "id");
            jv_set(a, st, "lv", nid ? nid : jv_int(a, id));
            jv_set(a, st, "branch", cls[id].branch ? jv_strc(a, cls[id].branch) : &JNULL);
            jv_set(a, st, "special", cls[id].special ? jv_strc(a, cls[id].special) : &JNULL);
        }
    }
}
