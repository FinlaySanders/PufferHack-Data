/* Minimal xterm/VT220 screen emulator for NAO ttyrecs (tty and curses NetHack).
 * Planes per cell: ch (byte), attr (bits below), fg/bg (palette index, 255 = default).
 * DEC special graphics cells keep the ASCII letter (0x5f..0x7e) with VA_DEC set.
 * Bytes >= 0x80 are stored raw (CP437/IBMgraphics); in UTF-8 mode code points are
 * folded to DEC letters or CP437 bytes where possible, else '?' with VA_WIDE. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define VA_BOLD 1
#define VA_DIM 2
#define VA_UL 4
#define VA_BLINK 8
#define VA_REV 16
#define VA_INVIS 32
#define VA_DEC 64
#define VA_WIDE 128
#define COL_DEF 255

#define EV_SHOW 1      /* ?25h */
#define EV_HIDE 2      /* ?25l */
#define EV_CLEAR 4     /* ED 2 / RIS */
#define EV_ALT_ON 8    /* ?1049h / ?47h */
#define EV_ALT_OFF 16
#define EV_MARGIN 32   /* DECSTBM */
#define EV_BELL 64

enum { S_GND, S_ESC, S_CSI, S_OSC, S_OSC_ESC, S_CHARSET, S_SKIP1, S_STR, S_STR_ESC };

typedef struct {
    int rows, cols, utf8;
    uint8_t *ch, *at, *fg, *bg;
    uint8_t *sch, *sat, *sfg, *sbg; /* saved main screen for alt-screen */
    int alt;
    int r, c, wrapnext, vis;
    int top, bot;
    int autowrap;
    uint8_t cat, cfg, cbg;
    int g[2], gl;            /* charsets: 0 ascii, 1 dec */
    int sr, sc, sg0, sg1, sgl; uint8_t sat_, sfg_, sbg_; int swrap;
    int state;
    int par[32], npar, priv, inter, has_digit;
    int csel;                /* charset slot for ESC ( / ) */
    uint32_t u8cp; int u8need;
    uint8_t tabs[1024];
    /* diagnostics */
    int max_r, max_c, last_full_bot, full_bot_changes;
    uint64_t n_unknown, n_bytes, events;
    int max_cup_r, max_cup_c, max_r_alt, max_c_alt, alt_seen;
    /* per-row touch tracking since the last emitted frame: lowest column written or erased (0xffff = untouched),
     * and lines scrolled up through the row by SU/LF/DL (saturating) */
    uint16_t *tmin, *tmax;  /* tmax: highest column touched + 1 (0 = untouched) */
    uint8_t *tscr;
    /* eviction capture: watched rows (message window) are snapshotted just before text written since the last capture
     * (frame or snapshot) is overwritten, erased or scrolled, so text shown and replaced between two frames survives */
    uint8_t *wrow;           /* per row: 1 = watched */
    int wc0, wc1;            /* watched columns [wc0, wc1) */
    int wmode;               /* 1: evict before scrolls only (curses: consistent states); 2: also before overwrites (tty) */
    uint16_t *fw0, *fw1;     /* per row: fresh (uncaptured) written span */
    uint8_t *fresh;          /* per cell: written since the last capture (watched rows) */
    uint16_t *stmin, *stmax; /* per row: touch span since the last capture */
    int any_fresh;
    int64_t cap_max, cap_n, nframes, currec;
    uint8_t *cap_ch, *cap_at;      /* cap_max x rows x cols (only watched rows meaningful) */
    uint16_t *cap_tmin, *cap_tmax; /* cap_max x rows */
    int64_t *cap_frame, *cap_rec;  /* index of the frame the snapshot precedes, record index */
} VT;

#define TOUCH2(v, r, c0, c1) do { if ((r) >= 0 && (r) < (v)->rows) { \
    if ((uint16_t)(c0) < (v)->tmin[r]) (v)->tmin[r] = (uint16_t)(c0); \
    if ((uint16_t)(c1) > (v)->tmax[r]) (v)->tmax[r] = (uint16_t)(c1); \
    if ((uint16_t)(c0) < (v)->stmin[r]) (v)->stmin[r] = (uint16_t)(c0); \
    if ((uint16_t)(c1) > (v)->stmax[r]) (v)->stmax[r] = (uint16_t)(c1); } } while (0)

static void cap_reset_spans(VT *v) {
    for (int r = 0; r < v->rows; r++)
        if (v->fw1[r] > v->fw0[r]) memset(v->fresh + (size_t)r * v->cols + v->fw0[r], 0, v->fw1[r] - v->fw0[r]);
    memset(v->fw0, 0xff, v->rows * sizeof(uint16_t)); memset(v->fw1, 0, v->rows * sizeof(uint16_t));
    memset(v->stmin, 0xff, v->rows * sizeof(uint16_t)); memset(v->stmax, 0, v->rows * sizeof(uint16_t));
    v->any_fresh = 0;
}

/* snapshot the screen (watched rows are what the caller reads) before fresh text is destroyed */
static void evict(VT *v) {
    if (!v->any_fresh) return;
    if (v->cap_n < v->cap_max && v->cap_ch) {
        size_t cells = (size_t)v->rows * v->cols;
        memcpy(v->cap_ch + v->cap_n * cells, v->ch, cells);
        memcpy(v->cap_at + v->cap_n * cells, v->at, cells);
        memcpy(v->cap_tmin + v->cap_n * v->rows, v->stmin, v->rows * sizeof(uint16_t));
        memcpy(v->cap_tmax + v->cap_n * v->rows, v->stmax, v->rows * sizeof(uint16_t));
        v->cap_frame[v->cap_n] = v->nframes;
        v->cap_rec[v->cap_n] = v->currec;
        v->cap_n++;
    }
    cap_reset_spans(v);
}

/* about to change cells [c0, c1) of row r: evict if that destroys fresh text, or if the row is restarted at its first
 * watched column while it holds fresh text (a new tty page begins at the home position, topl.c redotoplin) */
static inline void cap_check(VT *v, int r, int c0, int c1) {
    if (v->wmode < 2 || r < 0 || r >= v->rows || !v->wrow[r] || v->fw1[r] <= v->fw0[r]) return;
    if (c0 <= v->wc0) { evict(v); return; }
    if (c1 > v->wc1) c1 = v->wc1;
    if (c0 >= v->fw1[r] || c1 <= v->fw0[r]) return;
    const uint8_t *f = v->fresh + (size_t)r * v->cols;
    for (int c = c0 < v->fw0[r] ? v->fw0[r] : c0; c < c1 && c < v->fw1[r]; c++)
        if (f[c]) { evict(v); return; }
}

static inline void cap_fresh(VT *v, int r, int c) {
    if (r < 0 || r >= v->rows || !v->wrow[r] || c < v->wc0 || c >= v->wc1) return;
    v->fresh[(size_t)r * v->cols + c] = 1;
    if (c < v->fw0[r]) v->fw0[r] = (uint16_t)c;
    if (c + 1 > v->fw1[r]) v->fw1[r] = (uint16_t)(c + 1);
    v->any_fresh = 1;
}

static void cap_scroll(VT *v, int t, int b) {
    int fresh = 0;
    for (int r = t; r <= b; r++) if (v->wrow[r] && v->fw1[r] > v->fw0[r]) fresh = 1;
    if (fresh) evict(v);
}
#define TOUCH(v, r, c) TOUCH2(v, r, c, (c) + 1)

static void clear_cells(VT *v, int r, int c0, int c1) {
    if (r < 0 || r >= v->rows) return;
    if (c0 < 0) c0 = 0;
    if (c1 > v->cols) c1 = v->cols;
    if (c1 <= c0) return;
    cap_check(v, r, c0, c1);
    TOUCH2(v, r, c0, c1);
    size_t o = (size_t)r * v->cols;
    memset(v->ch + o + c0, ' ', c1 - c0);
    memset(v->at + o + c0, 0, c1 - c0);
    memset(v->fg + o + c0, COL_DEF, c1 - c0);
    memset(v->bg + o + c0, v->cbg, c1 - c0);
}

static void clear_rows(VT *v, int r0, int r1) {
    for (int r = r0; r < r1; r++) clear_cells(v, r, 0, v->cols);
}

static void move_rows(VT *v, int dst, int src, int n) {
    if (n <= 0) return;
    size_t w = v->cols;
    memmove(v->ch + dst * w, v->ch + src * w, n * w);
    memmove(v->at + dst * w, v->at + src * w, n * w);
    memmove(v->fg + dst * w, v->fg + src * w, n * w);
    memmove(v->bg + dst * w, v->bg + src * w, n * w);
}

/* scroll rows [t, b] up by n */
static void scroll_up(VT *v, int t, int b, int n) {
    int h = b - t + 1;
    if (n > h) n = h;
    if (n <= 0) return;
    cap_scroll(v, t, b);
    move_rows(v, t, t + n, h - n);
    clear_rows(v, b - n + 1, b + 1);
    for (int r = t; r <= b; r++) { v->tscr[r] = v->tscr[r] + n > 255 ? 255 : v->tscr[r] + n; TOUCH2(v, r, 0, v->cols); }
}

static void cap_alloc(VT *v) {
    v->wrow = calloc(v->rows, 1);
    v->fw0 = malloc(v->rows * sizeof(uint16_t)); v->fw1 = malloc(v->rows * sizeof(uint16_t));
    v->stmin = malloc(v->rows * sizeof(uint16_t)); v->stmax = malloc(v->rows * sizeof(uint16_t));
    v->fresh = calloc((size_t)v->rows * v->cols, 1);
    memset(v->fw0, 0xff, v->rows * sizeof(uint16_t)); memset(v->fw1, 0, v->rows * sizeof(uint16_t));
    v->wc0 = 0; v->wc1 = v->cols;
    cap_reset_spans(v);
}

static void scroll_down(VT *v, int t, int b, int n) {
    int h = b - t + 1;
    if (n > h) n = h;
    if (n <= 0) return;
    cap_scroll(v, t, b);
    move_rows(v, t + n, t, h - n);
    clear_rows(v, t, t + n);
    for (int r = t; r <= b; r++) TOUCH2(v, r, 0, v->cols);
}

static void vt_alloc(VT *v) {
    size_t n = (size_t)v->rows * v->cols;
    v->ch = malloc(n); v->at = malloc(n); v->fg = malloc(n); v->bg = malloc(n);
    v->sch = malloc(n); v->sat = malloc(n); v->sfg = malloc(n); v->sbg = malloc(n);
    cap_alloc(v);
    v->tmin = malloc(v->rows * sizeof(uint16_t)); v->tmax = malloc(v->rows * sizeof(uint16_t)); v->tscr = malloc(v->rows);
    memset(v->tmin, 0xff, v->rows * sizeof(uint16_t)); memset(v->tmax, 0, v->rows * sizeof(uint16_t)); memset(v->tscr, 0, v->rows);
}

static void vt_freebufs(VT *v) {
    free(v->ch); free(v->at); free(v->fg); free(v->bg);
    free(v->sch); free(v->sat); free(v->sfg); free(v->sbg);
    free(v->tmin); free(v->tmax); free(v->tscr);
    free(v->wrow); free(v->fw0); free(v->fw1); free(v->stmin); free(v->stmax); free(v->fresh);
}

void vt_reset(VT *v) {
    v->cat = 0; v->cfg = COL_DEF; v->cbg = COL_DEF;
    clear_rows(v, 0, v->rows);
    v->r = v->c = v->wrapnext = 0; v->vis = 1;
    v->top = 0; v->bot = v->rows - 1;
    v->autowrap = 1;
    v->g[0] = v->g[1] = 0; v->gl = 0;
    v->sr = v->sc = 0; v->sg0 = v->sg1 = v->sgl = 0; v->sat_ = 0; v->sfg_ = v->sbg_ = COL_DEF; v->swrap = 0;
    v->state = S_GND; v->npar = 0; v->u8need = 0; v->alt = 0;
    memset(v->tabs, 0, sizeof v->tabs);
    for (int i = 8; i < 1024; i += 8) v->tabs[i] = 1;
}

VT *vt_new(int rows, int cols, int utf8) {
    VT *v = calloc(1, sizeof(VT));
    v->rows = rows; v->cols = cols; v->utf8 = utf8;
    vt_alloc(v);
    vt_reset(v);
    v->max_r = v->max_c = v->max_r_alt = v->max_c_alt = -1; v->last_full_bot = -1;
    return v;
}

void vt_free(VT *v) { if (!v) return; vt_freebufs(v); free(v); }

void vt_set_utf8(VT *v, int on) { v->utf8 = on; v->u8need = 0; }

static void linefeed(VT *v) {
    if (v->r == v->bot) scroll_up(v, v->top, v->bot, 1);
    else if (v->r < v->rows - 1) v->r++;
}

static void put(VT *v, uint8_t ch, uint8_t extra) {
    if (v->wrapnext) {
        if (v->autowrap) { v->c = 0; linefeed(v); }
        v->wrapnext = 0;
    }
    size_t o = (size_t)v->r * v->cols + v->c;
    uint8_t a = v->cat | extra;
    cap_check(v, v->r, v->c, v->c + 1);
    cap_fresh(v, v->r, v->c);
    TOUCH(v, v->r, v->c);
    if (v->g[v->gl] == 1 && ch >= 0x5f && ch <= 0x7e) a |= VA_DEC;
    v->ch[o] = ch; v->at[o] = a; v->fg[o] = v->cfg; v->bg[o] = v->cbg;
    if (v->r > v->max_r) v->max_r = v->r;
    if (v->c > v->max_c) v->max_c = v->c;
    if (v->alt) {
        if (v->r > v->max_r_alt) v->max_r_alt = v->r;
        if (v->c > v->max_c_alt) v->max_c_alt = v->c;
    }
    if (v->c == v->cols - 1) { if (v->autowrap) v->wrapnext = 1; }
    else v->c++;
}

static int P(VT *v, int i, int d) { return (i < v->npar && v->par[i] > 0) ? v->par[i] : d; }
static int P0(VT *v, int i) { return i < v->npar ? v->par[i] : 0; }

static void clampcur(VT *v) {
    if (v->r < 0) v->r = 0;
    if (v->r >= v->rows) v->r = v->rows - 1;
    if (v->c < 0) v->c = 0;
    if (v->c >= v->cols) v->c = v->cols - 1;
    v->wrapnext = 0;
}

static uint8_t color256(int n) { return n == 255 ? 15 : (uint8_t)n; }

static uint8_t rgb256(int r, int g, int b) {
    int ri = (r * 5 + 127) / 255, gi = (g * 5 + 127) / 255, bi = (b * 5 + 127) / 255;
    return 16 + 36 * ri + 6 * gi + bi;
}

static void sgr(VT *v) {
    if (v->npar == 0) { v->cat = 0; v->cfg = v->cbg = COL_DEF; return; }
    for (int i = 0; i < v->npar; i++) {
        int p = v->par[i];
        switch (p) {
        case 0: v->cat = 0; v->cfg = v->cbg = COL_DEF; break;
        case 1: v->cat |= VA_BOLD; break;
        case 2: v->cat |= VA_DIM; break;
        case 4: v->cat |= VA_UL; break;
        case 5: case 6: v->cat |= VA_BLINK; break;
        case 7: v->cat |= VA_REV; break;
        case 8: v->cat |= VA_INVIS; break;
        case 21: case 22: v->cat &= ~(VA_BOLD | VA_DIM); break;
        case 24: v->cat &= ~VA_UL; break;
        case 25: v->cat &= ~VA_BLINK; break;
        case 27: v->cat &= ~VA_REV; break;
        case 28: v->cat &= ~VA_INVIS; break;
        case 39: v->cfg = COL_DEF; break;
        case 49: v->cbg = COL_DEF; break;
        case 38: case 48: {
            uint8_t col = COL_DEF; int used = 0;
            if (i + 1 < v->npar && v->par[i + 1] == 5 && i + 2 < v->npar) { col = color256(v->par[i + 2]); used = 2; }
            else if (i + 1 < v->npar && v->par[i + 1] == 2 && i + 4 < v->npar) { col = rgb256(v->par[i + 2], v->par[i + 3], v->par[i + 4]); used = 4; }
            if (p == 38) v->cfg = col; else v->cbg = col;
            i += used;
            break;
        }
        default:
            if (p >= 30 && p <= 37) v->cfg = p - 30;
            else if (p >= 40 && p <= 47) v->cbg = p - 40;
            else if (p >= 90 && p <= 97) v->cfg = p - 90 + 8;
            else if (p >= 100 && p <= 107) v->cbg = p - 100 + 8;
            break;
        }
    }
}

static void save_cursor(VT *v) {
    v->sr = v->r; v->sc = v->c; v->sat_ = v->cat; v->sfg_ = v->cfg; v->sbg_ = v->cbg;
    v->sg0 = v->g[0]; v->sg1 = v->g[1]; v->sgl = v->gl; v->swrap = v->wrapnext;
}

static void restore_cursor(VT *v) {
    v->r = v->sr; v->c = v->sc; v->cat = v->sat_; v->cfg = v->sfg_; v->cbg = v->sbg_;
    v->g[0] = v->sg0; v->g[1] = v->sg1; v->gl = v->sgl;
    clampcur(v);
    v->wrapnext = v->swrap;
}

static void swap_screen(VT *v) {
    uint8_t *t;
    evict(v);
    t = v->ch; v->ch = v->sch; v->sch = t;
    t = v->at; v->at = v->sat; v->sat = t;
    t = v->fg; v->fg = v->sfg; v->sfg = t;
    t = v->bg; v->bg = v->sbg; v->sbg = t;
    for (int r = 0; r < v->rows; r++) TOUCH2(v, r, 0, v->cols);
}

static void privmode(VT *v, int on) {
    for (int i = 0; i < v->npar; i++) {
        switch (v->par[i]) {
        case 7: v->autowrap = on; if (!on) v->wrapnext = 0; break;
        case 25: v->vis = on; v->events |= on ? EV_SHOW : EV_HIDE; break;
        case 47: case 1047: case 1049:
            if (on && !v->alt) {
                if (v->par[i] == 1049) save_cursor(v);
                swap_screen(v); v->alt = 1; v->alt_seen = 1; clear_rows(v, 0, v->rows);
                v->events |= EV_ALT_ON;
            } else if (!on && v->alt) {
                swap_screen(v); v->alt = 0;
                if (v->par[i] == 1049) restore_cursor(v);
                v->events |= EV_ALT_OFF;
            }
            break;
        default: break;
        }
    }
}

static void csi(VT *v, uint8_t f) {
    int n, rr = v->r;
    if (v->priv == '?') {
        if (f == 'h') privmode(v, 1);
        else if (f == 'l') privmode(v, 0);
        return;
    }
    if (v->priv || v->inter) { v->n_unknown++; return; }
    switch (f) {
    case 'A': v->r -= P(v, 0, 1); if (rr >= v->top && v->r < v->top) v->r = v->top; clampcur(v); break;
    case 'B': case 'e': v->r += P(v, 0, 1); if (rr <= v->bot && v->r > v->bot) v->r = v->bot; clampcur(v); break;
    case 'C': case 'a': v->c += P(v, 0, 1); clampcur(v); break;
    case 'D': v->c -= P(v, 0, 1); clampcur(v); break;
    case 'E': v->r += P(v, 0, 1); v->c = 0; if (rr <= v->bot && v->r > v->bot) v->r = v->bot; clampcur(v); break;
    case 'F': v->r -= P(v, 0, 1); v->c = 0; if (rr >= v->top && v->r < v->top) v->r = v->top; clampcur(v); break;
    case 'G': case '`': v->c = P(v, 0, 1) - 1; clampcur(v); break;
    case 'd': v->r = P(v, 0, 1) - 1; clampcur(v); if (v->r > v->max_cup_r) v->max_cup_r = v->r; break;
    case 'H': case 'f':
        v->r = P(v, 0, 1) - 1; v->c = P(v, 1, 1) - 1;
        if (v->r > v->max_cup_r) v->max_cup_r = v->r;
        if (v->c > v->max_cup_c) v->max_cup_c = v->c;
        clampcur(v); break;
    case 'J':
        n = P0(v, 0);
        if (n == 0) { clear_cells(v, v->r, v->c, v->cols); clear_rows(v, v->r + 1, v->rows); }
        else if (n == 1) { clear_rows(v, 0, v->r); clear_cells(v, v->r, 0, v->c + 1); }
        else if (n == 2) { clear_rows(v, 0, v->rows); v->events |= EV_CLEAR; }
        v->wrapnext = 0;
        break;
    case 'K':
        n = P0(v, 0);
        if (n == 0) clear_cells(v, v->r, v->c, v->cols);
        else if (n == 1) clear_cells(v, v->r, 0, v->c + 1);
        else if (n == 2) clear_cells(v, v->r, 0, v->cols);
        v->wrapnext = 0;
        break;
    case 'X': clear_cells(v, v->r, v->c, v->c + P(v, 0, 1)); v->wrapnext = 0; break;
    case 'P': {
        n = P(v, 0, 1);
        if (n > v->cols - v->c) n = v->cols - v->c;
        cap_check(v, v->r, v->c, v->cols);
        TOUCH2(v, v->r, v->c, v->cols);
        size_t o = (size_t)v->r * v->cols;
        int m = v->cols - v->c - n;
        memmove(v->ch + o + v->c, v->ch + o + v->c + n, m);
        memmove(v->at + o + v->c, v->at + o + v->c + n, m);
        memmove(v->fg + o + v->c, v->fg + o + v->c + n, m);
        memmove(v->bg + o + v->c, v->bg + o + v->c + n, m);
        clear_cells(v, v->r, v->cols - n, v->cols);
        v->wrapnext = 0;
        break;
    }
    case '@': {
        n = P(v, 0, 1);
        if (n > v->cols - v->c) n = v->cols - v->c;
        cap_check(v, v->r, v->c, v->cols);
        TOUCH2(v, v->r, v->c, v->cols);
        size_t o = (size_t)v->r * v->cols;
        int m = v->cols - v->c - n;
        memmove(v->ch + o + v->c + n, v->ch + o + v->c, m);
        memmove(v->at + o + v->c + n, v->at + o + v->c, m);
        memmove(v->fg + o + v->c + n, v->fg + o + v->c, m);
        memmove(v->bg + o + v->c + n, v->bg + o + v->c, m);
        clear_cells(v, v->r, v->c, v->c + n);
        v->wrapnext = 0;
        break;
    }
    case 'L': if (v->r >= v->top && v->r <= v->bot) { scroll_down(v, v->r, v->bot, P(v, 0, 1)); v->c = 0; } v->wrapnext = 0; break;
    case 'M': if (v->r >= v->top && v->r <= v->bot) { scroll_up(v, v->r, v->bot, P(v, 0, 1)); v->c = 0; } v->wrapnext = 0; break;
    case 'S': scroll_up(v, v->top, v->bot, P(v, 0, 1)); break;
    case 'T': scroll_down(v, v->top, v->bot, P(v, 0, 1)); break;
    case 'b': {
        n = P(v, 0, 1);
        if (v->c > 0 || v->wrapnext) {
            size_t o = (size_t)v->r * v->cols + (v->wrapnext ? v->c : v->c - 1);
            uint8_t ch = v->ch[o];
            for (int i = 0; i < n && i < 4096; i++) put(v, ch, 0);
        }
        break;
    }
    case 'm': sgr(v); break;
    case 'r': {
        int t = P(v, 0, 1) - 1, b = P(v, 1, v->rows) - 1;
        if (b >= v->rows) b = v->rows - 1;
        if (t < b) {
            v->top = t; v->bot = b;
            if (t == 0) {
                if (v->last_full_bot >= 0 && v->last_full_bot != b) v->full_bot_changes++;
                v->last_full_bot = b;
            }
            v->r = 0; v->c = 0; v->wrapnext = 0;
            v->events |= EV_MARGIN;
        }
        break;
    }
    case 's': save_cursor(v); break;
    case 'u': restore_cursor(v); break;
    case 'g': if (P0(v, 0) == 0 && v->c < 1024) v->tabs[v->c] = 0; else if (P0(v, 0) == 3) memset(v->tabs, 0, sizeof v->tabs); break;
    case 'I': for (int i = 0; i < P(v, 0, 1); i++) { do v->c++; while (v->c < v->cols - 1 && !(v->c < 1024 && v->tabs[v->c])); } clampcur(v); break;
    case 'Z': for (int i = 0; i < P(v, 0, 1); i++) { do v->c--; while (v->c > 0 && !(v->c < 1024 && v->tabs[v->c])); } clampcur(v); break;
    case 'h': case 'l': case 'n': case 'c': case 'q': case 't': case 'x': case 'i': break;
    default: v->n_unknown++; break;
    }
}

static void esc(VT *v, uint8_t b) {
    switch (b) {
    case '7': save_cursor(v); break;
    case '8': restore_cursor(v); break;
    case 'D': linefeed(v); v->wrapnext = 0; break;
    case 'E': v->c = 0; linefeed(v); v->wrapnext = 0; break;
    case 'M':
        if (v->r == v->top) scroll_down(v, v->top, v->bot, 1);
        else if (v->r > 0) v->r--;
        v->wrapnext = 0;
        break;
    case 'H': if (v->c < 1024) v->tabs[v->c] = 1; break;
    case 'c': vt_reset(v); v->events |= EV_CLEAR; break;
    case '=': case '>': case '<': break;
    default: v->n_unknown++; break;
    }
}

/* Unicode -> DEC letter / CP437 byte folding for UTF-8 streams. */
static const uint16_t cp437_hi[128] = {
    0x00C7,0x00FC,0x00E9,0x00E2,0x00E4,0x00E0,0x00E5,0x00E7,0x00EA,0x00EB,0x00E8,0x00EF,0x00EE,0x00EC,0x00C4,0x00C5,
    0x00C9,0x00E6,0x00C6,0x00F4,0x00F6,0x00F2,0x00FB,0x00F9,0x00FF,0x00D6,0x00DC,0x00A2,0x00A3,0x00A5,0x20A7,0x0192,
    0x00E1,0x00ED,0x00F3,0x00FA,0x00F1,0x00D1,0x00AA,0x00BA,0x00BF,0x2310,0x00AC,0x00BD,0x00BC,0x00A1,0x00AB,0x00BB,
    0x2591,0x2592,0x2593,0x2502,0x2524,0x2561,0x2562,0x2556,0x2555,0x2563,0x2551,0x2557,0x255D,0x255C,0x255B,0x2510,
    0x2514,0x2534,0x252C,0x251C,0x2500,0x253C,0x255E,0x255F,0x255A,0x2554,0x2569,0x2566,0x2560,0x2550,0x256C,0x2567,
    0x2568,0x2564,0x2565,0x2559,0x2558,0x2552,0x2553,0x256B,0x256A,0x2518,0x250C,0x2588,0x2584,0x258C,0x2590,0x2580,
    0x03B1,0x00DF,0x0393,0x03C0,0x03A3,0x03C3,0x00B5,0x03C4,0x03A6,0x0398,0x03A9,0x03B4,0x221E,0x03C6,0x03B5,0x2229,
    0x2261,0x00B1,0x2265,0x2264,0x2320,0x2321,0x00F7,0x2248,0x00B0,0x2219,0x00B7,0x221A,0x207F,0x00B2,0x25A0,0x00A0};

static int fold_dec(uint32_t cp) {
    switch (cp) {
    case 0x25C6: case 0x2666: return '`';
    case 0x2592: return 'a';
    case 0x00B0: return 'f';
    case 0x00B1: return 'g';
    case 0x2518: case 0x255D: return 'j';
    case 0x2510: case 0x2557: return 'k';
    case 0x250C: case 0x2554: return 'l';
    case 0x2514: case 0x255A: return 'm';
    case 0x253C: case 0x256C: return 'n';
    case 0x23BA: return 'o';
    case 0x23BB: return 'p';
    case 0x2500: case 0x2550: return 'q';
    case 0x23BC: return 'r';
    case 0x23BD: return 's';
    case 0x251C: case 0x2560: return 't';
    case 0x2524: case 0x2563: return 'u';
    case 0x2534: case 0x2569: return 'v';
    case 0x252C: case 0x2566: return 'w';
    case 0x2502: case 0x2551: return 'x';
    case 0x2264: return 'y';
    case 0x2265: return 'z';
    case 0x03C0: return '{';
    case 0x2260: return '|';
    case 0x00A3: return '}';
    case 0x00B7: case 0x2022: return '~';
    default: return 0;
    }
}

static void put_cp(VT *v, uint32_t cp) {
    if (cp < 0x80) { put(v, (uint8_t)cp, 0); return; }
    int d = fold_dec(cp);
    if (d) {
        int g = v->g[v->gl]; v->g[v->gl] = 1;
        put(v, (uint8_t)d, 0);
        v->g[v->gl] = g;
        return;
    }
    for (int i = 0; i < 128; i++) if (cp437_hi[i] == cp) { put(v, (uint8_t)(0x80 + i), 0); return; }
    put(v, '?', VA_WIDE);
}

static void ctrl(VT *v, uint8_t b) {
    switch (b) {
    case 0x07: v->events |= EV_BELL; break;
    case 0x08: v->wrapnext = 0; if (v->c > 0) v->c--; break;
    case 0x09: { int c = v->c; do c++; while (c < v->cols - 1 && !(c < 1024 && v->tabs[c])); v->c = c < v->cols ? c : v->cols - 1; v->wrapnext = 0; break; }
    case 0x0a: case 0x0b: case 0x0c: linefeed(v); v->wrapnext = 0; break;
    case 0x0d: v->c = 0; v->wrapnext = 0; break;
    case 0x0e: v->gl = 1; break;
    case 0x0f: v->gl = 0; break;
    default: break;
    }
}

uint64_t vt_write(VT *v, const uint8_t *buf, size_t n) {
    v->events = 0;
    v->n_bytes += n;
    for (size_t i = 0; i < n; i++) {
        uint8_t b = buf[i];
        switch (v->state) {
        case S_GND:
            if (b == 0x1b) { v->state = S_ESC; break; }
            if (b < 0x20 || b == 0x7f) { if (b != 0x7f) ctrl(v, b); break; }
            if (b < 0x80 || !v->utf8) {
                if (v->u8need) { v->u8need = 0; put(v, '?', VA_WIDE); }
                put(v, b, 0);
                break;
            }
            if (v->u8need && (b & 0xc0) == 0x80) {
                v->u8cp = (v->u8cp << 6) | (b & 0x3f);
                if (--v->u8need == 0) put_cp(v, v->u8cp);
            } else if ((b & 0xe0) == 0xc0) { v->u8cp = b & 0x1f; v->u8need = 1; }
            else if ((b & 0xf0) == 0xe0) { v->u8cp = b & 0x0f; v->u8need = 2; }
            else if ((b & 0xf8) == 0xf0) { v->u8cp = b & 0x07; v->u8need = 3; }
            else { v->u8need = 0; put(v, b, 0); }
            break;
        case S_ESC:
            if (b == '[') { v->state = S_CSI; v->npar = 0; v->priv = 0; v->inter = 0; v->has_digit = 0; v->par[0] = 0; }
            else if (b == ']') v->state = S_OSC;
            else if (b == 'P' || b == '^' || b == '_' || b == 'X') v->state = S_STR;
            else if (b == '(' || b == ')' || b == '*' || b == '+') { v->csel = (b == '(') ? 0 : (b == ')') ? 1 : 2; v->state = S_CHARSET; }
            else if (b == '#' || b == ' ' || b == '%') v->state = S_SKIP1;
            else if (b == 0x1b) v->state = S_ESC;
            else if (b < 0x20) ctrl(v, b);
            else { esc(v, b); v->state = S_GND; }
            break;
        case S_CHARSET:
            if (v->csel < 2) v->g[v->csel] = (b == '0') ? 1 : 0;
            v->state = S_GND;
            break;
        case S_SKIP1: v->state = S_GND; break;
        case S_CSI:
            if (b >= '0' && b <= '9') {
                if (v->npar == 0) { v->npar = 1; v->par[0] = 0; }
                if (v->par[v->npar - 1] < 100000) v->par[v->npar - 1] = v->par[v->npar - 1] * 10 + (b - '0');
            } else if (b == ';' || b == ':') {
                if (v->npar == 0) { v->npar = 1; v->par[0] = 0; }
                if (v->npar < 32) v->par[v->npar++] = 0;
            } else if (b >= 0x3c && b <= 0x3f) v->priv = b;
            else if (b >= 0x20 && b <= 0x2f) v->inter = b;
            else if (b >= 0x40 && b <= 0x7e) { csi(v, b); v->state = S_GND; }
            else if (b == 0x1b) v->state = S_ESC;
            else if (b < 0x20) ctrl(v, b);
            else v->state = S_GND;
            break;
        case S_OSC:
            if (b == 0x07) v->state = S_GND;
            else if (b == 0x1b) v->state = S_OSC_ESC;
            break;
        case S_OSC_ESC:
            v->state = (b == '\\') ? S_GND : S_OSC;
            break;
        case S_STR:
            if (b == 0x1b) v->state = S_STR_ESC;
            break;
        case S_STR_ESC:
            v->state = (b == '\\') ? S_GND : S_STR;
            break;
        }
    }
    return v->events;
}

void vt_snapshot(VT *v, uint8_t *ch, uint8_t *at, uint8_t *fg, uint8_t *bg) {
    size_t n = (size_t)v->rows * v->cols;
    if (ch) memcpy(ch, v->ch, n);
    if (at) memcpy(at, v->at, n);
    if (fg) memcpy(fg, v->fg, n);
    if (bg) memcpy(bg, v->bg, n);
}

/* out: r, c, visible, wrapnext, alt, top, bot */
void vt_cursor(VT *v, int *out) {
    out[0] = v->r; out[1] = v->c; out[2] = v->vis; out[3] = v->wrapnext;
    out[4] = v->alt; out[5] = v->top; out[6] = v->bot;
}

/* out: max_r, max_c (written cells), max_cup_r, max_cup_c, last_full_bot, full_bot_changes,
 * unknown, bytes, max_r_alt, max_c_alt (written while on the alternate screen), alt_seen */
void vt_extent(VT *v, int64_t *out) {
    out[0] = v->max_r; out[1] = v->max_c; out[2] = v->max_cup_r; out[3] = v->max_cup_c;
    out[4] = v->last_full_bot; out[5] = v->full_bot_changes; out[6] = (int64_t)v->n_unknown; out[7] = (int64_t)v->n_bytes;
    out[8] = v->max_r_alt; out[9] = v->max_c_alt; out[10] = v->alt_seen;
}

/* Decode ttyrec v1 records from buf[*off..len) (already decompressed), resumable.
 * mode 0: snapshot every record; mode 1: only the last record of each burst
 * (gap to the next record >= gap_us, or end of buffer); mode 2: no snapshots.
 * Stops after cap snapshots. *off / *rec are updated. Returns snapshots written. */
int64_t vt_decode2(VT *v, const uint8_t *buf, int64_t len, int64_t *off_io, int64_t *rec_io,
                   int mode, int64_t gap_us, int64_t cap,
                   uint8_t *ch, uint8_t *at, uint8_t *fg, uint8_t *bg, int64_t *ts, int32_t *cur,
                   int64_t *recidx, uint64_t *evs, uint16_t *tmin, uint16_t *tmax, uint8_t *tscr,
                   uint16_t *smin, uint16_t *smax) {
    int64_t off = *off_io, k = *rec_io, nf = 0;
    size_t cells = (size_t)v->rows * v->cols;
    uint64_t acc = 0;
    while (off + 12 <= len && (mode == 2 || nf < cap)) {
        int32_t hdr[3];
        memcpy(hdr, buf + off, 12);
        int64_t l = (uint32_t)hdr[2];
        off += 12;
        if (off + l > len) l = len - off;
        v->currec = k;
        acc |= vt_write(v, buf + off, (size_t)l);
        off += l;
        int64_t t = (int64_t)hdr[0] * 1000000 + hdr[1];
        int take = (mode == 0);
        if (mode == 1) {
            if (off + 12 <= len) {
                int32_t nh[3];
                memcpy(nh, buf + off, 12);
                int64_t tn = (int64_t)nh[0] * 1000000 + nh[1];
                take = (tn - t) >= gap_us;
            } else take = 1;
        }
        if (take) {
            if (ch) memcpy(ch + nf * cells, v->ch, cells);
            if (at) memcpy(at + nf * cells, v->at, cells);
            if (fg) memcpy(fg + nf * cells, v->fg, cells);
            if (bg) memcpy(bg + nf * cells, v->bg, cells);
            if (ts) ts[nf] = t;
            if (cur) { cur[nf * 3] = v->r; cur[nf * 3 + 1] = v->c; cur[nf * 3 + 2] = v->vis; }
            if (recidx) recidx[nf] = k;
            if (evs) evs[nf] = acc;
            if (tmin) memcpy(tmin + nf * v->rows, v->tmin, v->rows * sizeof(uint16_t));
            if (tmax) memcpy(tmax + nf * v->rows, v->tmax, v->rows * sizeof(uint16_t));
            if (tscr) memcpy(tscr + nf * v->rows, v->tscr, v->rows);
            if (smin) memcpy(smin + nf * v->rows, v->stmin, v->rows * sizeof(uint16_t));
            if (smax) memcpy(smax + nf * v->rows, v->stmax, v->rows * sizeof(uint16_t));
            memset(v->tmin, 0xff, v->rows * sizeof(uint16_t)); memset(v->tmax, 0, v->rows * sizeof(uint16_t));
            memset(v->tscr, 0, v->rows);
            cap_reset_spans(v);
            v->nframes++;
            acc = 0;
            nf++;
        }
        k++;
    }
    *off_io = off; *rec_io = k;
    return nf;
}

/* vt_decode2 without the touch planes (frame tracking is still reset per emitted frame) */
int64_t vt_decode(VT *v, const uint8_t *buf, int64_t len, int64_t *off_io, int64_t *rec_io,
                  int mode, int64_t gap_us, int64_t cap,
                  uint8_t *ch, uint8_t *at, uint8_t *fg, uint8_t *bg, int64_t *ts, int32_t *cur,
                  int64_t *recidx, uint64_t *evs) {
    return vt_decode2(v, buf, len, off_io, rec_io, mode, gap_us, cap, ch, at, fg, bg, ts, cur, recidx, evs, NULL, NULL, NULL,
                      NULL, NULL);
}

/* touch planes since the last emitted frame (for the Terminal API) */
void vt_touch(VT *v, uint16_t *tmin, uint16_t *tmax, uint8_t *tscr, int reset) {
    if (tmin) memcpy(tmin, v->tmin, v->rows * sizeof(uint16_t));
    if (tmax) memcpy(tmax, v->tmax, v->rows * sizeof(uint16_t));
    if (tscr) memcpy(tscr, v->tscr, v->rows);
    if (reset) { memset(v->tmin, 0xff, v->rows * sizeof(uint16_t)); memset(v->tmax, 0, v->rows * sizeof(uint16_t)); memset(v->tscr, 0, v->rows); }
}

/* watched rows for eviction capture (the message window), columns [c0, c1), mode (see VT.wmode) */
void vt_watch(VT *v, const int32_t *rows, int n, int c0, int c1, int mode) {
    cap_reset_spans(v);
    v->wmode = mode;
    memset(v->wrow, 0, v->rows);
    for (int i = 0; i < n; i++) if (rows[i] >= 0 && rows[i] < v->rows) v->wrow[rows[i]] = 1;
    v->wc0 = c0 < 0 ? 0 : c0;
    v->wc1 = c1 > v->cols ? v->cols : c1;
    cap_reset_spans(v);
}

/* capture output buffers (cap frames of rows x cols); vt_cap_count returns snapshots taken since the last set */
void vt_cap_set(VT *v, uint8_t *ch, uint8_t *at, uint16_t *tmin, uint16_t *tmax, int64_t *frame, int64_t *rec, int64_t cap) {
    v->cap_ch = ch; v->cap_at = at; v->cap_tmin = tmin; v->cap_tmax = tmax; v->cap_frame = frame; v->cap_rec = rec;
    v->cap_max = cap; v->cap_n = 0;
}

int64_t vt_cap_count(VT *v) { return v->cap_n; }
