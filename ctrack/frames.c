/* Frame layer of the tracker in C: a port of tracker/frames.py, status.py, items.py and the per-frame half of levels.py.
 * One recording -> per-frame arrays, status changes, messages, windows, panels and events, the same values the Python
 * produces (tests/test_cframes.py compares them). Strings are screen bytes (DEC cells folded to ASCII); a high byte is
 * the CP437 character Python sees, which matters only for whitespace, word characters and the text written out. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "tables.inc"

#define ATTR_BOLD 1
#define ATTR_DEC 64
#define EV_ALT_OFF 16
#define UNTOUCHED 0xffff
#define NONE (-99999)

typedef struct VT VT;
VT *vt_new(int rows, int cols, int utf8);
void vt_free(VT *v);
void vt_extent(VT *v, int64_t *out);
int64_t vt_decode2(VT *v, const uint8_t *buf, int64_t len, int64_t *off_io, int64_t *rec_io, int mode, int64_t gap_us,
                   int64_t cap, uint8_t *ch, uint8_t *at, uint8_t *fg, uint8_t *bg, int64_t *ts, int32_t *cur,
                   int64_t *recidx, uint64_t *evs, uint16_t *tmin, uint16_t *tmax, uint8_t *tscr, uint16_t *smin,
                   uint16_t *smax);
void vt_watch(VT *v, const int32_t *rows, int n, int c0, int c1, int mode);
void vt_cap_set(VT *v, uint8_t *ch, uint8_t *at, uint16_t *tmin, uint16_t *tmax, int64_t *frame, int64_t *rec, int64_t cap);
int64_t vt_cap_count(VT *v);

/* ---------------------------------------------------------------- memory and strings */

typedef struct Blk { struct Blk *next; size_t used, cap; } Blk;
typedef struct { Blk *head; } Arena;

static void *aalloc(Arena *a, size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!a->head || a->head->used + n > a->head->cap) {
        size_t cap = n > (1 << 20) ? n : (1 << 20);
        Blk *b = malloc(sizeof(Blk) + cap);
        b->next = a->head; b->used = 0; b->cap = cap; a->head = b;
    }
    void *p = (char *)(a->head + 1) + a->head->used;
    a->head->used += n;
    return p;
}

static void afree(Arena *a) {
    for (Blk *b = a->head, *n; b; b = n) { n = b->next; free(b); }
    a->head = NULL;
}

typedef struct { const uint8_t *p; int n; } S;
static const S S0 = {(const uint8_t *)"", 0};

static S sdup(Arena *a, S s) { uint8_t *p = aalloc(a, s.n + 1); memcpy(p, s.p, s.n); return (S){p, s.n}; }
static S sc(const char *c) { return (S){(const uint8_t *)c, (int)strlen(c)}; }
static S scat(Arena *a, S x, S y) {
    uint8_t *p = aalloc(a, x.n + y.n + 1);
    memcpy(p, x.p, x.n); memcpy(p + x.n, y.p, y.n);
    return (S){p, x.n + y.n};
}
static S scat3(Arena *a, S x, S y, S z) { return scat(a, scat(a, x, y), z); }
static S sub(S s, int i, int j) {  /* s[i:j] */
    if (i < 0) i = 0;
    if (j > s.n) j = s.n;
    if (j < i) j = i;
    return (S){s.p + i, j - i};
}
static S rstrip(S s) { while (s.n && IS_SPACE[s.p[s.n - 1]]) s.n--; return s; }
static S lstrip(S s) { while (s.n && IS_SPACE[s.p[0]]) { s.p++; s.n--; } return s; }
static S strip(S s) { return lstrip(rstrip(s)); }
static int seq(S a, S b) { return a.n == b.n && !memcmp(a.p, b.p, a.n); }
static int seqc(S a, const char *c) { return seq(a, sc(c)); }
static int starts(S a, S b) { return a.n >= b.n && !memcmp(a.p, b.p, b.n); }
static int startsc(S a, const char *c) { return starts(a, sc(c)); }
static int ends(S a, S b) { return a.n >= b.n && !memcmp(a.p + a.n - b.n, b.p, b.n); }
static int endsc(S a, const char *c) { return ends(a, sc(c)); }
static int sfind(S s, S nd, int from) {
    int i = from < 0 ? 0 : from;
    if (!nd.n) return i <= s.n ? i : -1;
    for (; i + nd.n <= s.n; i++)
        if (s.p[i] == nd.p[0] && !memcmp(s.p + i, nd.p, nd.n)) return i;
    return -1;
}
static int has(S s, const char *c) { return sfind(s, sc(c), 0) >= 0; }
static int rfindch(S s, int c) { for (int i = s.n - 1; i >= 0; i--) if (s.p[i] == c) return i; return -1; }
static int isal(int c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
static int isdg(int c) { return c >= '0' && c <= '9'; }
/* the token up to the first space of a string that does not start with whitespace: s.split(' ')[0] */
static S first_word(S s) { int i = 0; while (i < s.n && s.p[i] != ' ') i++; return sub(s, 0, i); }
static int count_sub(S s, const char *c) {  /* non-overlapping occurrences */
    S nd = sc(c); int k = 0;
    for (int i = sfind(s, nd, 0); i >= 0; i = sfind(s, nd, i + nd.n)) k++;
    return k;
}
static S replace(Arena *a, S s, const char *from, const char *to) {
    S f = sc(from), t = sc(to);
    int k = count_sub(s, from);
    if (!k) return s;
    uint8_t *p = aalloc(a, s.n + k * (t.n > f.n ? t.n - f.n : 0) + 1), *q = p;
    for (int i = 0; i < s.n;) {
        if (i + f.n <= s.n && !memcmp(s.p + i, f.p, f.n)) { memcpy(q, t.p, t.n); q += t.n; i += f.n; }
        else *q++ = s.p[i++];
    }
    return (S){p, (int)(q - p)};
}
static int two_letters(S s) { for (int i = 0; i + 1 < s.n; i++) if (isal(s.p[i]) && isal(s.p[i + 1])) return 1; return 0; }
static int three_letters(S s) {
    for (int i = 0; i + 2 < s.n; i++) if (isal(s.p[i]) && isal(s.p[i + 1]) && isal(s.p[i + 2])) return 1;
    return 0;
}

#define VEC(T) struct { T *v; int n, cap; }
#define PUSH(vec, x) do { if ((vec).n == (vec).cap) { (vec).cap = (vec).cap ? (vec).cap * 2 : 16; \
    (vec).v = realloc((vec).v, (vec).cap * sizeof(*(vec).v)); } (vec).v[(vec).n++] = (x); } while (0)

/* growing text buffer for the JSON output */
typedef struct { char *p; int64_t n, cap; } Buf;
static void bput(Buf *b, const char *s, int64_t n) {
    if (b->n + n + 1 > b->cap) { b->cap = (b->cap + n) * 2 + 4096; b->p = realloc(b->p, b->cap); }
    memcpy(b->p + b->n, s, n); b->n += n; b->p[b->n] = 0;
}
static void bs(Buf *b, const char *s) { bput(b, s, strlen(s)); }
static void bi(Buf *b, int64_t v) { char t[32]; bput(b, t, snprintf(t, sizeof t, "%lld", (long long)v)); }
static void bin(Buf *b, int64_t v) { if (v == NONE) bs(b, "null"); else bi(b, v); }
static void bstr(Buf *b, S s) {
    bs(b, "\"");
    for (int i = 0; i < s.n; i++) {
        uint8_t c = s.p[i];
        char t[8];
        if (c >= 128) bs(b, U8[c]);
        else if (c == '"' || c == '\\') { t[0] = '\\'; t[1] = c; bput(b, t, 2); }
        else if (c < 32 || c == 127) bput(b, t, snprintf(t, sizeof t, "\\u%04x", c));
        else bput(b, (char *)&c, 1);
    }
    bs(b, "\"");
}
static void braw(Buf *b, const uint8_t *p, int n) {  /* bytes as code points */
    bs(b, "\"");
    for (int i = 0; i < n; i++) {
        uint8_t c = p[i];
        char t[8];
        if (c == '"' || c == '\\') { t[0] = '\\'; t[1] = c; bput(b, t, 2); }
        else if (c < 32 || c >= 127) bput(b, t, snprintf(t, sizeof t, "\\u%04x", c));
        else bput(b, (char *)&c, 1);
    }
    bs(b, "\"");
}

/* ---------------------------------------------------------------- screen */

static uint8_t DEC_LUT[256], IBM_LUT[256];
static int luts_done;
static void luts(void) {
    if (luts_done) return;
    for (int i = 0; i < 256; i++) { DEC_LUT[i] = i; IBM_LUT[i] = i < 128 ? i : '?'; }
    const char *d = "`}a#f{g#j-k-l-m-n-o-p-q-r-s-t|u|v-w-x|y<z>{_|#}#~._ ";
    for (int i = 0; d[i]; i += 2) DEC_LUT[(uint8_t)d[i]] = d[i + 1];
    static const uint8_t ibm[][2] = {
        {0xb3, '|'}, {0xc4, '-'}, {0xda, '-'}, {0xbf, '-'}, {0xc0, '-'}, {0xd9, '-'}, {0xc5, '-'}, {0xc1, '-'}, {0xc2, '-'},
        {0xb4, '|'}, {0xc3, '|'}, {0xfa, '.'}, {0xfe, '|'}, {0xf0, '#'}, {0xf1, '#'}, {0xb0, '#'}, {0xb1, '#'}, {0xb2, '#'},
        {0xf4, '{'}, {0xf7, '}'}, {0xba, '|'}, {0xcd, '-'}, {0xc9, '-'}, {0xbb, '-'}, {0xc8, '-'}, {0xbc, '-'}, {0xce, '-'},
        {0xca, '-'}, {0xcb, '-'}, {0xb9, '|'}, {0xcc, '|'}, {0xef, '_'}, {0xf9, '.'}, {0xdb, '#'}, {0x9c, '#'}};
    for (unsigned i = 0; i < sizeof ibm / 2; i++) IBM_LUT[ibm[i][0]] = ibm[i][1];
    luts_done = 1;
}

typedef struct {
    const uint8_t *ch, *at;
    const int32_t *cur;
    const uint16_t *tmin, *tmax, *smin, *smax;
    const uint8_t *tscr;
    uint64_t ev;
    int rows, cols;
    uint8_t *b;  /* folded text, filled on first use */
    int folded;
    int16_t *rn; /* per row: length without trailing blanks */
    int inc;     /* b and rn hold the frame before: only the rows touched since are folded */
} Scr;

static void fold(Scr *s) {
    int C = s->cols;
    for (int r = 0; r < s->rows; r++) {
        if (s->inc && !s->tmax[r] && !s->tscr[r]) continue;
        const uint8_t *ch = s->ch + r * C, *at = s->at + r * C;
        uint8_t *b = s->b + r * C;
        for (int i = 0; i < C; i++) b[i] = (at[i] & ATTR_DEC) ? DEC_LUT[ch[i]] : ch[i];
        int n = C;
        while (n && IS_SPACE[b[n - 1]]) n--;
        s->rn[r] = n;
    }
    s->folded = 1;
}
static S row(Scr *s, int r) {
    if (!s->folded) fold(s);
    return (S){s->b + r * s->cols, s->cols};
}
static S rrow(Scr *s, int r) {
    if (!s->folded) fold(s);
    return (S){s->b + r * s->cols, s->rn[r]};
}
static S span(Scr *s, int r, int c0, int c1) { return sub(row(s, r), c0, c1); }
static int dec(Scr *s, int r, int c) { return s->at[r * s->cols + c] & ATTR_DEC; }
static int cell(Scr *s, int r, int c) { return s->ch[r * s->cols + c]; }
static int decis(Scr *s, int r, int c, int want) { return dec(s, r, c) && cell(s, r, c) == want; }
static int touched(Scr *s, int r0, int r1, int c0, int c1, int msg) {
    const uint16_t *lo = msg && s->smin ? s->smin : s->tmin, *hi = msg && s->smin ? s->smax : s->tmax;
    if (r1 > s->rows) r1 = s->rows;
    for (int r = r0 < 0 ? 0 : r0; r < r1; r++) if (lo[r] < c1 && hi[r] > c0) return 1;
    return 0;
}

typedef struct { int t, l, b, r; } Box;
static const Box NOBOX = {-1, -1, -1, -1};
static int isbox(Box b) { return b.t >= 0; }
static int beq(Box a, Box b) { return a.t == b.t && a.l == b.l && a.b == b.b && a.r == b.r; }
static int overlap(Box a, Box b) { return !(a.b < b.t || a.t > b.b || a.r < b.l || a.l > b.r); }
static int contains(Box a, Box b) { return a.t <= b.t && a.l <= b.l && a.b >= b.b && a.r >= b.r; }
static int box_ok(Scr *s, Box b, int corners) {
    return decis(s, b.t, b.l, 'l') + decis(s, b.t, b.r, 'k') + decis(s, b.b, b.l, 'm') + decis(s, b.b, b.r, 'j') >= corners;
}
typedef VEC(Box) Boxes;
static int inboxes(Boxes *v, Box b) { for (int i = 0; i < v->n; i++) if (beq(v->v[i], b)) return 1; return 0; }

/* bordered boxes whose top-left corner lies in a row of rowmask (NULL: any row), skipping the corners in known */
static void find_boxes(Scr *s, const uint8_t *rowmask, Boxes *known, Boxes *out) {
    int R = s->rows, C = s->cols;
    out->n = 0;
    for (int r = 0; r < R; r++) {
        if (rowmask && !rowmask[r]) continue;
        for (int c = 0; c < C; c++) {
            if (!decis(s, r, c, 'l')) continue;
            int skip = 0;
            for (int i = 0; known && i < known->n; i++) if (known->v[i].t == r && known->v[i].l == c) skip = 1;
            if (skip || c + 1 >= C || r + 1 >= R) continue;
            int right = c + 1;
            while (right < C && decis(s, r, right, 'q')) right++;
            if (right >= C || !decis(s, r, right, 'k')) continue;
            int bot = r + 1;
            while (bot < R && decis(s, bot, c, 'x')) bot++;
            if (bot >= R || !decis(s, bot, c, 'm') || !decis(s, bot, right, 'j')) continue;
            PUSH(*out, ((Box){r, c, bot, right}));
        }
    }
}

/* ---------------------------------------------------------------- small pattern helpers (the regexes of the Python) */

static int skipws(S s, int j) { while (j < s.n && IS_SPACE[s.p[j]]) j++; return j; }
static int digits(S s, int j) { while (j < s.n && isdg(s.p[j])) j++; return j; }
static int num(S s, int j, int neg) {  /* -?\d+ at j: its end, or -1 */
    int k = j;
    if (neg && k < s.n && s.p[k] == '-') k++;
    int e = digits(s, k);
    return e > k ? e : -1;
}
static int64_t toint(S s) {
    int neg = s.n && s.p[0] == '-';
    int64_t v = 0;
    for (int i = neg; i < s.n; i++) { if (v > (int64_t)9e16) break; v = v * 10 + (s.p[i] - '0'); }
    return neg ? -v : v;
}
static int at(S s, int i, const char *c) { S l = sc(c); return i >= 0 && i + l.n <= s.n && !memcmp(s.p + i, l.p, l.n); }

/* \[[^\]]*\](?: \(.\))?\s*$ */
static int choices(S s) {
    s = rstrip(s);
    for (int pass = 0; pass < 2; pass++) {
        S t = s;
        if (pass == 0) {
            if (!(t.n >= 4 && t.p[t.n - 4] == ' ' && t.p[t.n - 3] == '(' && t.p[t.n - 1] == ')')) continue;
            t.n -= 4;
        }
        if (!t.n || t.p[t.n - 1] != ']') continue;
        for (int i = t.n - 2; i >= 0; i--) {
            if (t.p[i] == '[') return 1;
            if (t.p[i] == ']') break;
        }
    }
    return 0;
}

/* (Hit Points|Hitpoints)\s*: -> start or -1 */
static int sidebar_hp(S s) {
    for (int i = 0; i < s.n; i++) {
        int j = at(s, i, "Hit Points") ? i + 10 : at(s, i, "Hitpoints") ? i + 9 : -1;
        if (j < 0) continue;
        j = skipws(s, j);
        if (j < s.n && s.p[j] == ':') return i;
    }
    return -1;
}

/* the welcome line: 0 none, 1 new game, 2 restore */
static int welcome(S s) {
    static const char *const G[] = {"Hello", "Salutations", "Welcome", "Aloha", "Greetings", "Velkommen", "Konnichi wa", "Ahoy"};
    for (int i = 0; i < s.n; i++)
        for (int g = 0; g < 8; g++) {
            if (!at(s, i, G[g])) continue;
            int j = i + (int)strlen(G[g]);
            if (j >= s.n || !IS_SPACE[s.p[j]]) continue;
            for (int k = j + 1; k < s.n; k++) {
                if (at(s, k, "welcome back to NetHack!")) return 2;
                if (at(s, k, "welcome to NetHack!")) return 1;
            }
        }
    return 0;
}

/* ---------------------------------------------------------------- items and windows (items.py) */

typedef struct { int kind; uint8_t letter; S text; int sel, cls, cut; } Item;  /* kind 0 item, 1 header, 2 line */
typedef struct {
    const char *kind, *term;
    S title;
    Item *items;
    int nitems, page, npages, box[4];
    int64_t f, f_last, t, turn;
} Win;
typedef struct { int top, col, bottom, right, page, npages, nlines, width; const char *term; S *lines; } RawWin;

static const struct { const char *name; char cls; } HEADERS[] = {  /* longest first */
    {"Boulders/Statues", '`'}, {"Illegal objects", ']'}, {"Strange coins", '$'}, {"Miscellaneous", '-'}, {"Comestibles", '%'},
    {"Gems/Stones", '*'}, {"Spellbooks", '+'}, {"Iron Balls", '0'}, {"Weapons", ')'}, {"Amulets", '"'}, {"Potions", '!'},
    {"Scrolls", '?'}, {"Chains", '_'}, {"Venoms", '.'}, {"Coins", '$'}, {"Armor", '['}, {"Rings", '='}, {"Tools", '('},
    {"Wands", '/'}, {"Gems", '*'}};

static int header_class(S line) {
    S s = strip(line);
    for (unsigned i = 0; i < sizeof HEADERS / sizeof *HEADERS; i++) {
        S k = sc(HEADERS[i].name);
        if (!starts(s, k)) continue;
        S rest = sub(s, k.n, s.n), r2 = lstrip(rest);
        if (!rest.n || (r2.n == 5 && r2.n < rest.n && r2.p[0] == '(' && r2.p[1] == '\'' && r2.p[3] == '\'' && r2.p[4] == ')'))
            return HEADERS[i].cls;
    }
    return 0;
}
static int printable(int c) { return c >= '!' && c <= '~'; }
static int tty_item(S ln, Item *it) {
    if (ln.n < 4 || !printable(ln.p[0]) || ln.p[1] != ' ' || !(ln.p[2] == '-' || ln.p[2] == '+' || ln.p[2] == '#') || ln.p[3] != ' ')
        return 0;
    if (it) { it->kind = 0; it->letter = ln.p[0]; it->text = rstrip(sub(ln, 4, ln.n)); it->sel = ln.p[2] != '-'; it->cut = 0; }
    return 1;
}
static int curses_item(S ln, Item *it) {
    int k = ln.n && IS_SPACE[ln.p[0]];
    if (ln.n >= k + 3 && printable(ln.p[k]) && ln.p[k + 1] == ')' && ln.p[k + 2] == ' ') {
        if (it) { it->kind = 0; it->letter = ln.p[k]; it->text = rstrip(sub(ln, k + 3, ln.n)); it->sel = 0; it->cut = 0; }
        return 1;
    }
    S l = lstrip(ln);
    if (l.n >= 4 && l.p[0] == '<' && printable(l.p[1]) && l.p[2] == '>' && l.p[3] == ' ') {
        if (it) { it->kind = 0; it->letter = l.p[1]; it->text = rstrip(sub(l, 4, l.n)); it->sel = 1; it->cut = 0; }
        return 1;
    }
    return 0;
}

static Item *items_from_lines(Arena *a, S *lines, int n, int curses, int width, int *nout) {
    Item *out = aalloc(a, (n + 1) * sizeof(Item));
    int k = 0, cls = 0;
    for (int i = 0; i < n; i++) {
        S ln = lines[i];
        int cut = ln.n >= width - 1;
        if (!strip(ln).n) continue;
        int h = header_class(ln);
        if (h) {
            cls = h;
            out[k++] = (Item){1, 0, strip(ln), 0, h, 0};
            continue;
        }
        Item it;
        if (curses ? curses_item(ln, &it) : tty_item(ln, &it)) {
            it.cls = cls; it.cut = cut;
            out[k++] = it;
        } else if (curses && k && out[k - 1].kind == 0 && startsc(ln, "    "))
            out[k - 1].text = scat3(a, out[k - 1].text, sc(" "), strip(ln));
        else
            out[k++] = (Item){2, 0, rstrip(ln), 0, 0, 0};
    }
    *nout = k;
    return out;
}

static const char *const KINDS[][2] = {
    {"Pick up what?", "pickup"}, {"Pick an object", "pickup"}, {"What would you like to pick up?", "pickup"},
    {"Things that are here:", "here"}, {"Things that you feel here:", "here"}, {"There is ", "here"},
    {"There are ", "here"}, {"Things that are buried here:", "here"}, {"Contents of ", "contents"},
    {"Take out what?", "take_out"}, {"Take out what type of objects?", "take_out"},
    {"Put in what?", "put_in"}, {"Put in what type of objects?", "put_in"},
    {"Do what with ", "container"}, {"What would you like to drop?", "drop"}, {"Drop what type of items?", "drop"},
    {"What would you like to identify", "identify"}, {"What would you like to ", "select"},
    {"What do you want to ", "select"}, {"Which ", "select"}, {"Choose which spell to cast", "spells"},
    {"Currently known spells", "spells"}, {"Discoveries", "discoveries"}, {"Pick a skill to advance:", "enhance"},
    {"Current skills:", "enhance"}, {"Background:", "attributes"}, {"Basics:", "attributes"},
    {"Current Characteristics:", "attributes"}, {"Current Status:", "attributes"},
    {"Current Attributes:", "attributes"}, {"Final Attributes:", "attributes"}, {"Final Characteristics:", "attributes"},
    {"Final Status:", "attributes"}, {"Voluntary challenges:", "conduct"}, {"Vanquished creatures:", "vanquished"},
    {"Genocided species:", "genocided"}, {"Extinct species:", "genocided"}, {"Genocided or extinct species:", "genocided"},
    {"The Dungeons of Doom", "overview"}, {"Dungeon overview", "overview"}, {"Pick a role", "pregame"},
    {"Pick a race", "pregame"}, {"Pick a gender", "pregame"}, {"Pick an alignment", "pregame"},
    {"Is this ok?", "pregame"}, {"Select an inventory slot letter", "select"}, {"Weapon Skills:", "enhance"},
    {"Inventory:", "inventory"}, {"Your inventory", "inventory"}, {"What do you want to adjust", "select"},
    {"Extended Commands", "other"}, {"Message History", "prevmsg"}, {"Other things that are here:", "here"}};

/* ^\s*(\* )?[a-zA-Z][^()]* \([^()]+\)$ */
static int disco(S x) {
    int i = skipws(x, 0);
    if (at(x, i, "* ")) i += 2;
    if (i >= x.n || !isal(x.p[i])) return 0;
    if (x.p[x.n - 1] != ')') return 0;
    int open = -1;
    for (int j = i + 1; j < x.n - 1; j++) {
        if (x.p[j] == ')') return 0;
        if (x.p[j] == '(') { if (open >= 0) return 0; open = j; }
    }
    return open >= i + 2 && x.p[open - 1] == ' ' && open + 1 < x.n - 1;
}

static const char *window_kind(S title, Item *its, int n) {
    S t = strip(title);
    if (endsc(t, "'s attributes:") || endsc(t, "'s attributes")) return "attributes";
    if (endsc(t, " possessions:") || endsc(t, " armament:")) return "minvent";
    int dashes = 0, lines = 0, dis = 0, letters = 0, classes = 0;
    for (int i = 0; i < n; i++) {
        if (its[i].kind == 2 && seqc(strip(its[i].text), "---")) dashes++;
        if (its[i].kind == 2 && strip(its[i].text).n) { lines++; dis += disco(its[i].text); }
        if (its[i].kind == 0) letters++;
        if (its[i].cls) classes++;
    }
    if (dashes >= 2) return "prevmsg";
    for (unsigned i = 0; i < sizeof KINDS / sizeof *KINDS; i++) if (startsc(t, KINDS[i][0])) return KINDS[i][1];
    if (lines && dis >= 0.6 * lines) return "discoveries";
    if (letters && classes) return (!t.n || header_class(t)) ? "inventory" : "other";
    if (letters) return "menu";
    return "text";
}

static S join_stripped(Arena *a, S *lines, int n, int skip_blank) {
    S out = S0;
    int first = 1;
    for (int i = 0; i < n; i++) {
        S x = strip(lines[i]);
        if (skip_blank && !x.n) continue;
        out = first ? x : scat3(a, out, sc(" "), x);
        first = 0;
    }
    return out;
}

static Win *window_record(Arena *a, RawWin *w, int curses) {
    S *lines = w->lines;
    int n = w->nlines, nt = 0;
    if (curses) {
        if (n && strip(lines[0]).n && !curses_item(lines[0], NULL) && !header_class(lines[0])) {
            int k = 0;
            while (k < n && strip(lines[k]).n && !curses_item(lines[k], NULL) && !header_class(lines[k])) k++;
            int any = 0;
            for (int i = k; i < n; i++) if (strip(lines[i]).n) any = 1;
            nt = (k < n && k <= 3 && !strip(lines[k]).n && any) ? k : 1;
        }
    } else if (n && strip(lines[0]).n && !tty_item(lines[0], NULL) && !header_class(lines[0]))
        nt = 1;
    Win *o = aalloc(a, sizeof(Win));
    memset(o, 0, sizeof *o);
    o->term = w->term;
    o->box[0] = w->top; o->box[1] = w->col; o->box[2] = w->bottom; o->box[3] = w->right;
    int nonblank = 0;
    for (int i = 0; i < n; i++) if (strip(lines[i]).n) nonblank++;
    if (curses && nonblank <= 3 && choices(join_stripped(a, lines, n, 0))) {
        o->kind = "dialog"; o->title = join_stripped(a, lines, n, 1); o->page = o->npages = NONE;
        return o;
    }
    o->title = join_stripped(a, lines, nt, 0);
    o->items = items_from_lines(a, lines + nt, n - nt, curses, w->width, &o->nitems);
    o->kind = window_kind(o->title, o->items, o->nitems);
    if (!strcmp(o->kind, "text") && startsc(o->title, "Things")) o->kind = "here";
    o->page = w->page; o->npages = w->npages;
    return o;
}

/* a tty menu or text window on screen (not the message line's --More--) */
static int tty_window(Arena *a, Scr *s, RawWin *w) {
    for (int r = 0; r < s->rows; r++) {
        S st = rrow(s, r);
        int c = -1, page = NONE, npages = NONE;
        const char *term = NULL;
        if (endsc(st, "--More--")) { c = st.n - 8; term = "--More--"; }
        else if (endsc(st, "(end)")) { c = st.n - 5; term = "(end)"; }
        else if (st.n && st.p[st.n - 1] == ')') {
            int e2 = st.n - 1, b2 = e2;
            while (b2 > 0 && isdg(st.p[b2 - 1])) b2--;
            if (b2 < e2 && b2 >= 4 && at(st, b2 - 4, " of ")) {
                int e1 = b2 - 4, b1 = e1;
                while (b1 > 0 && isdg(st.p[b1 - 1])) b1--;
                if (b1 < e1 && b1 >= 1 && st.p[b1 - 1] == '(') {
                    c = b1 - 1; term = "page";
                    page = (int)toint(sub(st, b1, e1)); npages = (int)toint(sub(st, b2, e2));
                }
            }
        }
        if (c < 0) continue;
        if (c > 0 && st.p[c - 1] != ' ') continue;
        if (c == 0 && r >= 1 && r <= 3 && rrow(s, r - 1).n >= s->cols - 9) continue;
        if (c > 0) {
            int blanks = 0;
            for (int rr = 0; rr < r; rr++) blanks += row(s, rr).p[c - 1] == ' ';
            double need = r * 0.8;
            if (blanks < (need > 1 ? need : 1)) continue;
        }
        w->lines = aalloc(a, (r + 1) * sizeof(S));
        for (int rr = 0; rr < r; rr++) w->lines[rr] = c > 0 ? rstrip(sub(row(s, rr), c, s->cols)) : rrow(s, rr);
        w->nlines = r; w->top = 0; w->col = c; w->bottom = r; w->right = NONE; w->term = term;
        w->page = page; w->npages = npages; w->width = s->cols - c - 1;
        return 1;
    }
    return 0;
}

static void curses_window(Arena *a, Scr *s, Box b, RawWin *w) {
    int n = b.b - b.t - 1;
    if (n < 0) n = 0;
    w->lines = aalloc(a, (n + 1) * sizeof(S));
    for (int i = 0; i < n; i++) w->lines[i] = rstrip(span(s, b.t + 1 + i, b.l + 1, b.r));
    w->page = w->npages = NONE;
    if (n) {  /* (?:<=)?\s*\(Page (\d+) of (\d+)\)\s*(?:=>)?\s*$ */
        S l = rstrip(w->lines[n - 1]);
        if (endsc(l, "=>")) l = rstrip(sub(l, 0, l.n - 2));
        if (l.n && l.p[l.n - 1] == ')') {
            int e2 = l.n - 1, b2 = e2;
            while (b2 > 0 && isdg(l.p[b2 - 1])) b2--;
            if (b2 < e2 && b2 >= 4 && at(l, b2 - 4, " of ")) {
                int e1 = b2 - 4, b1 = e1;
                while (b1 > 0 && isdg(l.p[b1 - 1])) b1--;
                if (b1 < e1 && at(l, b1 - 6, "(Page ")) {
                    w->page = (int)toint(sub(l, b1, e1)); w->npages = (int)toint(sub(l, b2, e2));
                    n--;
                }
            }
        }
    }
    w->nlines = n; w->top = b.t; w->col = b.l; w->bottom = b.b; w->right = b.r; w->term = "box"; w->width = b.r - b.l - 1;
}

/* ---------------------------------------------------------------- two-space message parts */

static int jmatch(const JSeg *g, int n, const uint8_t *p, int len) {
    if (!n) return !len;
    if (g->k == 'L') return len >= g->n && !memcmp(p, g->s, g->n) && jmatch(g + 1, n - 1, p + g->n, len - g->n);
    if (g->k == 'A') {
        if (n == 1) return 1;
        for (int k = 0; k <= len; k++) if (jmatch(g + 1, n - 1, p + k, len - k)) return 1;
        return 0;
    }
    int k = len && p[0] == '-';
    if (k >= len || !isdg(p[k])) return 0;
    for (k++;; k++) {
        if (jmatch(g + 1, n - 1, p + k, len - k)) return 1;
        if (k >= len || !isdg(p[k])) return 0;
    }
}

typedef VEC(S) Strs;

/* the parts of a page or line, appended to out (each a stripped piece of text or a fresh string) */
static void split_parts(Arena *a, S text, Strs *out) {
    text = strip(text);
    int cap = text.n / 2 + 2, n = 0;
    S *parts = aalloc(a, cap * sizeof(S));
    int b = 0;
    for (int i = 1; i + 1 < text.n; i++)
        if (text.p[i] == ' ' && text.p[i + 1] == ' ' && !IS_SPACE[text.p[i - 1]]) {
            parts[n++] = sub(text, b, i);
            b = i + 2; i++;
        }
    parts[n++] = sub(text, b, text.n);
    if (n < 2) {
        if (strip(parts[0]).n) PUSH(*out, strip(parts[0]));
        return;
    }
    /* merged neighbours are contiguous in text: a merge extends the earlier part over the two spaces */
    int m = 0;
    for (int i = 0; i < n; i++) {
        int q = 0;
        if (m) for (int j = 0; j < parts[m - 1].n; j++) q += parts[m - 1].p[j] == '"';
        if (m && q % 2 == 1) parts[m - 1].n = (int)(parts[i].p + parts[i].n - parts[m - 1].p);
        else parts[m++] = parts[i];
    }
    n = m;
    for (int k = 1; k < n;) {
        S nx = lstrip(parts[k]);
        if (endsc(rstrip(parts[k - 1]), ":") && nx.n >= 5 && (isal(nx.p[0]) || nx.p[0] == '$' || nx.p[0] == '#')
            && nx.p[1] == ' ' && nx.p[2] == '-' && nx.p[3] == ' ' && !IS_SPACE[nx.p[4]]) {
            parts[k - 1].n = (int)(parts[k].p + parts[k].n - parts[k - 1].p);
            memmove(parts + k, parts + k + 1, (n - k - 1) * sizeof(S)); n--;
        } else k++;
    }
    for (int k = 1; k < n;) {
        S nx = lstrip(parts[k]), pv = rstrip(parts[k - 1]);
        int hit = 0;
        for (int c = 0; c < NCONT; c++) if (startsc(nx, CONT[c][1]) && endsc(pv, CONT[c][0])) hit = 1;
        if (hit) {
            parts[k - 1].n = (int)(parts[k].p + parts[k].n - parts[k - 1].p);
            memmove(parts + k, parts + k + 1, (n - k - 1) * sizeof(S)); n--;
        } else k++;
    }
    if (n < 2) {
        for (int i = 0; i < n; i++) PUSH(*out, strip(parts[i]));
        return;
    }
    for (int i = 0; i < n;) {
        int best = 1;
        S si = strip(parts[i]);
        if (i + 1 < n)
            for (int e = 0; e < NJENT; e++) {
                const JEnt *je = &JENT[e];
                if (je->n <= best || i + je->n > n || !jmatch(JSEG + je->f, je->fn, si.p, si.n)) continue;
                S j = si;
                for (int q = 1; q < je->n; q++) j = scat3(a, j, sc("  "), strip(parts[i + q]));
                if (jmatch(JSEG + je->r, je->rn, j.p, j.n)) best = je->n;
            }
        S whole = {parts[i].p, (int)(parts[i + best - 1].p + parts[i + best - 1].n - parts[i].p)};
        PUSH(*out, strip(whole));
        i += best;
    }
}

/* ---------------------------------------------------------------- messages */

typedef struct { int64_t f, t, turn; S text; int more, src, page, typed, dead; } Msg;  /* src 0 tty, 1 curses, 2 curses-dialog */
typedef VEC(Msg) Msgs;
typedef struct { S text; int64_t f, t, turn; } Part;
typedef struct {
    int id, more, edits, snap;
    int64_t f, t, turn;
    S text, first;
    VEC(Part) parts;
} Page;

typedef struct {
    Msgs *out;
    Arena *A, *T;
    Page page, closed[8];
    int has_page, nclosed, npage, in_snapshot;
} TtyMsgs;

static void page_new(TtyMsgs *m, int64_t fi, int64_t t, int64_t turn, S text) {
    Page *p = &m->page;
    memset(p, 0, sizeof *p);
    p->id = ++m->npage; p->f = fi; p->t = t; p->turn = turn;
    p->text = p->first = sdup(m->A, text);
    if (choices(text)) PUSH(p->parts, ((Part){p->text, fi, t, turn}));
    else {
        Strs ps = {0};
        split_parts(m->T, p->text, &ps);
        for (int i = 0; i < ps.n; i++) PUSH(p->parts, ((Part){ps.v[i], fi, t, turn}));
        free(ps.v);
    }
    m->has_page = 1;
}

static void tty_close(TtyMsgs *m) {
    if (!m->has_page) return;
    Page *p = &m->page;
    m->has_page = 0;
    int typed = p->edits > 0 && !seq(p->text, p->first);
    for (int k = 0; k < p->parts.n; k++) {
        Part *q = &p->parts.v[k];
        int last = k == p->parts.n - 1;
        PUSH(*m->out, ((Msg){q->f, q->t, q->turn, sdup(m->A, strip(q->text)), p->more && last, 0, p->id, typed && last, 0}));
    }
    free(p->parts.v);
    p->parts.v = NULL; p->parts.n = p->parts.cap = 0;
    if (m->nclosed == 8) { memmove(m->closed, m->closed + 1, 7 * sizeof(Page)); m->nclosed--; }
    m->closed[m->nclosed++] = *p;
}

static int same_title(S text, S t) {
    text = strip(text);
    return seq(text, t) || (starts(text, t) && !two_letters(sub(text, t.n, text.n)));
}

static void drop_window_title(TtyMsgs *m, S title) {
    S t = strip(title);
    if (!t.n) return;
    if (m->has_page && m->page.snap && same_title(m->page.text, t)) {
        free(m->page.parts.v);
        m->has_page = 0;
        return;
    }
    for (int i = m->nclosed - 1; i >= 0; i--) {
        Page *p = &m->closed[i];
        if (!(p->snap && same_title(p->text, t))) continue;
        for (int k = 0; k < m->out->n; k++) if (m->out->v[k].page == p->id && m->out->v[k].src == 0) m->out->v[k].dead = 1;
        memmove(m->closed + i, m->closed + i + 1, (m->nclosed - i - 1) * sizeof(Page));
        m->nclosed--;
        return;
    }
}

static S remove_more(Arena *a, S s) { return replace(a, s, "--More--", ""); }

static void tty_update(TtyMsgs *m, int64_t fi, int64_t t, int64_t turn, Scr *s, int hidden) {
    if (hidden) { tty_close(m); return; }
    if (!touched(s, 0, 4, 0, s->cols, 1) && m->has_page) return;
    if (row(s, 0).p[0] == ' ') { tty_close(m); return; }
    int rows[4], nr = 1, cols = s->cols;
    rows[0] = 0;
    for (int r = 1; r < 4 && r < s->rows; r++) {
        S prev = rrow(s, r - 1), cur = row(s, r), cs = strip(cur);
        if (!cs.n || (cur.p[0] == ' ' && prev.n != cols - 1)) break;
        if (startsc(cs, "--More--")) { rows[nr++] = r; break; }
        S first = first_word(cs);
        int wordy = two_letters(first) || (first.n && (isal(first.p[0]) || isdg(first.p[0]) || strchr("\"'([", first.p[0])));
        if (prev.n != cols - 1 && !wordy && !(endsc(first, "]") && rfindch(prev, '[') > rfindch(prev, ']'))) break;
        if (prev.n + 1 + remove_more(m->T, first).n >= cols - 1 || prev.n == cols - 1) rows[nr++] = r;
        else break;
    }
    S segs[4], all = S0;
    for (int k = 0; k < nr; k++) {
        segs[k] = rrow(s, rows[k]);
        if (rows[k] > 0 && startsc(segs[k], "--More--")) segs[k] = sc("--More--");
        all = scat(m->T, all, segs[k]);
    }
    int ch = -1;
    S text = segs[0];
    for (int k = 1; k < nr; k++) {
        int hard = 0;
        if (segs[k - 1].n == cols - 1) {
            if (ch < 0) ch = choices(remove_more(m->T, all));
            hard = ch;
        }
        text = hard ? scat(m->T, text, segs[k]) : scat3(m->T, text, sc(" "), segs[k]);
    }
    text = strip(text);
    if (endsc(text, " --More--") && nr > 1) text = replace(m->T, text, " --More--", "--More--");
    int more = endsc(text, "--More--");
    if (more) text = rstrip(sub(text, 0, text.n - 8));
    if (!text.n) { tty_close(m); return; }
    int fresh = (s->smin ? s->smin[0] : s->tmin[0]) == 0;
    if (!m->has_page || fresh) {
        tty_close(m);
        page_new(m, fi, t, turn, text);
        m->page.more = more; m->page.snap = m->in_snapshot;
        return;
    }
    Page *p = &m->page;
    if (seq(text, p->text)) { p->more |= more; return; }
    if (starts(text, p->text)) {
        S suf = sdup(m->A, sub(text, p->text.n, text.n));
        if (startsc(suf, "  ") && !endsc(p->text, " ")) {
            Strs ps = {0};
            split_parts(m->T, suf, &ps);
            for (int i = 0; i < ps.n; i++) PUSH(p->parts, ((Part){ps.v[i], fi, t, turn}));
            free(ps.v);
        } else {
            p->edits++;
            if (p->parts.n) p->parts.v[p->parts.n - 1].text = scat(m->A, p->parts.v[p->parts.n - 1].text, suf);
            else PUSH(p->parts, ((Part){suf, fi, t, turn}));
        }
        p->text = sdup(m->A, text);
    } else if (starts(p->text, text)) {
        p->edits++;
        int cut = p->text.n - text.n;
        Part *l = &p->parts.v[p->parts.n - 1];
        l->text.n = l->text.n - cut > 0 ? l->text.n - cut : 0;
        p->text = sdup(m->A, text);
    } else {
        tty_close(m);
        page_new(m, fi, t, turn, text);
    }
    m->page.more |= more;
}

typedef struct { S text; int bold, cw; } MRow;
typedef struct {
    Msgs *out;
    Arena *A, *T;
    MRow *prev;
    uint8_t *prevbuf;
    int nprev, has_prev, has_box, last;
    Box box;
} CurMsgs;

static void cur_emit(CurMsgs *m, int64_t fi, int64_t t, int64_t turn, S text, int more) {
    text = strip(text);
    if (!text.n) return;
    PUSH(*m->out, ((Msg){fi, t, turn, sdup(m->A, text), more, 1, -1, 0, 0}));
    m->last = m->out->n - 1;
}

static int wrapped(S prev, S cur, int width) {
    S p = rstrip(prev);
    if (!p.n || strchr(".!?)]\"'", p.p[p.n - 1])) return 0;
    return p.n + 1 + first_word(strip(cur)).n > width - 2;
}

static int getpos(S s) {
    return has(s, "Where do you want to") || has(s, "Pick an object") || has(s, "Pick a monster") || has(s, "Pick a location")
        || has(s, "What do you want to look at") || has(s, "Select a location") || has(s, "(For instructions type a ?)");
}

static void cur_unseen(CurMsgs *m, int64_t fi, int64_t t, int64_t turn, MRow *cur, int h, int width, int more) {
    Strs parts = {0};
    S acc = S0;
    int open = 0, lastk = -2;
    for (int k = 0; k < h; k++) {
        if (!cur[k].text.n || cur[k].cw) continue;
        if (open && lastk == k - 1 && wrapped(acc, cur[k].text, width)) acc = scat3(m->T, acc, sc(" "), strip(cur[k].text));
        else {
            if (open) split_parts(m->T, acc, &parts);
            acc = cur[k].text; open = 1;
        }
        lastk = k;
    }
    if (open) split_parts(m->T, acc, &parts);
    Strs recent = {0};
    for (int i = m->out->n > 60 ? m->out->n - 60 : 0; i < m->out->n; i++)
        if (m->out->v[i].src == 1) PUSH(recent, m->out->v[i].text);
    int best = 0;
    for (int start = 0; start < parts.n; start++) {
        int n = 0, pos = -1;
        for (int q = start; q < parts.n; q++) {
            int j = pos + 1;
            while (j < recent.n && !seq(recent.v[j], parts.v[q])) j++;
            if (j >= recent.n) break;
            pos = j; n++;
        }
        if (n && start + n > best) best = start + n;
    }
    for (int q = best; q < parts.n; q++) cur_emit(m, fi, t, turn, parts.v[q], more && q == parts.n - 1);
    free(parts.v); free(recent.v);
}

static void cur_update(CurMsgs *m, int64_t fi, int64_t t, int64_t turn, Scr *s, Box box, int occluded) {
    if (!isbox(box)) return;
    if (!m->has_box || !beq(box, m->box)) { m->box = box; m->has_box = 1; m->has_prev = 0; }
    if (occluded) return;
    int t0 = box.t, l = box.l, bt = box.b, r = box.r, h = bt - t0 - 1, width = r - l - 1;
    if (m->has_prev && !touched(s, t0 + 1, bt, l + 1, r, 1)) return;
    MRow *cur = aalloc(m->T, (h + 1) * sizeof(MRow));
    for (int k = 0; k < h; k++) {
        S st = rstrip(span(s, t0 + 1 + k, l + 1, r));
        int fb = 1 << 20;
        for (int c = l + 1; c < r; c++) if (s->at[(t0 + 1 + k) * s->cols + c] & ATTR_BOLD) { fb = c - l - 1; break; }
        cur[k] = (MRow){st, fb < st.n, 0};
    }
    int more = 0;
    for (int k = h - 1; k >= 0; k--)
        if (cur[k].text.n) {
            if (endsc(cur[k].text, ">>")) { cur[k].text = rstrip(sub(cur[k].text, 0, cur[k].text.n - 2)); more = 1; }
            break;
        }
    MRow *lr = &cur[h - 1];
    if (lr->text.n && !lr->bold && (startsc(lr->text, "Count:") || (m->last >= 0 && getpos(m->out->v[m->last].text)))) lr->cw = 1;
    /* the previous rows stay valid in T until this function returns; the new ones are stored at the end */
    MRow *prev = m->has_prev ? m->prev : NULL;
    int sc_ = -1, lastk = -1;
    S ext = S0;
    int has_ext = 0;
    if (prev) {
        int hint = 0;
        if (s->tscr) for (int rr = t0 + 1; rr < bt; rr++) if (s->tscr[rr] > hint) hint = s->tscr[rr];
        for (int k = 0; k < h; k++) if (prev[k].text.n && !prev[k].cw) lastk = k;
        if (lastk < 0) sc_ = 0;
        else
            for (int n = -1; n <= lastk && sc_ < 0; n++) {
                int cand = n < 0 ? hint : n;
                if ((n < 0 && hint > lastk) || (n >= 0 && n == hint)) continue;
                int ok = 1;
                for (int k = 0; k <= lastk && ok; k++) {
                    if (!prev[k].text.n || prev[k].cw || k - cand < 0) continue;
                    MRow *c = &cur[k - cand];
                    if (!seq(c->text, prev[k].text) && !(k == lastk && starts(c->text, prev[k].text))) ok = 0;
                    else if (c->bold && !prev[k].bold) ok = 0;
                }
                if (!ok) continue;
                sc_ = cand;
                int i = lastk - cand;
                if (i >= 0 && cur[i].text.n > prev[lastk].text.n) { ext = sub(cur[i].text, prev[lastk].text.n, cur[i].text.n); has_ext = 1; }
            }
    }
    if (sc_ < 0) cur_unseen(m, fi, t, turn, cur, h, width, more);
    else {
        int last = lastk >= 0 ? lastk - sc_ : -1;
        int *nw = aalloc(m->T, (h + 1) * sizeof(int)), nn = 0;
        for (int k = last + 1 > 0 ? last + 1 : 0; k < h; k++) if (cur[k].text.n && !cur[k].cw) nw[nn++] = k;
        while (nn && !cur[nw[nn - 1]].bold && !startsc(cur[nw[nn - 1]].text, "#")) { cur[nw[nn - 1]].cw = 1; nn--; }
        if (has_ext && ext.n) {
            if (startsc(ext, "  ") || m->last < 0) {
                Strs ps = {0};
                split_parts(m->T, ext, &ps);
                for (int i = 0; i < ps.n; i++) cur_emit(m, fi, t, turn, ps.v[i], 0);
                free(ps.v);
            } else {
                Msg *q = &m->out->v[m->last];
                q->text = sdup(m->A, strip(scat(m->T, q->text, ext)));
                q->typed = 1;
            }
        }
        /* rows joined where a message wrapped, then split into parts */
        for (int a = 0; a < nn;) {
            S acc = cur[nw[a]].text;
            int b = a + 1;
            while (b < nn && nw[b] == nw[b - 1] + 1 && wrapped(acc, cur[nw[b]].text, width)) {
                acc = scat3(m->T, acc, sc(" "), strip(cur[nw[b]].text));
                b++;
            }
            Strs ps = {0};
            split_parts(m->T, acc, &ps);
            for (int q = 0; q < ps.n; q++) cur_emit(m, fi, t, turn, ps.v[q], more && b == nn && q == ps.n - 1);
            free(ps.v);
            a = b;
        }
    }
    /* keep the rows for the next frame */
    int need = 0;
    for (int k = 0; k < h; k++) need += cur[k].text.n;
    uint8_t *nb = malloc(need + 1);
    MRow *np_ = malloc((h + 1) * sizeof(MRow));
    for (int k = 0, o = 0; k < h; k++) {
        memcpy(nb + o, cur[k].text.p, cur[k].text.n);
        np_[k] = (MRow){{nb + o, cur[k].text.n}, cur[k].bold, cur[k].cw};
        o += cur[k].text.n;
    }
    free(m->prev); free(m->prevbuf);
    m->prev = np_; m->prevbuf = nb; m->nprev = h; m->has_prev = 1;
}

/* ---------------------------------------------------------------- status lines (status.py) */

enum { K_ST_RAW, K_DX, K_CO, K_IN, K_WI, K_CH, K_HP, K_HPMAX, K_PW, K_PWMAX, K_AC, K_XL, K_EXP, K_HD, K_GOLD, K_DEPTH,
       K_SCORE, K_TURN, K_HOME, NK };
#define NSK 17  /* the first NSK are the per-frame columns */

typedef struct {
    uint32_t has;
    int64_t v[NK], score_edge;
    S title, st, loc;
    const char *align, *dungeon, *hunger, *enc;
    int has_title, has_st, has_loc, has_score_edge, gold_sym, edge_cut, cond_more, truncated, tail[4], ntail, conds[13], nconds;
} Status;
#define SET(o, k, val) ((o)->has |= 1u << (k), (o)->v[k] = (val))
#define HAS(o, k) (((o)->has >> (k)) & 1)

static const char *const COND_NAMES[13] = {"Stone", "Slime", "Strngl", "FoodPois", "TermIll", "Blind", "Deaf", "Stun", "Conf",
                                           "Hallu", "Lev", "Fly", "Ride"};
static const struct { const char *w; int c; } COND_W[] = {
    {"Stone", 0}, {"Ston", 0}, {"Sto", 0}, {"Slime", 1}, {"Slim", 1}, {"Slm", 1}, {"Strngl", 2}, {"Stngl", 2}, {"Str", 2},
    {"FoodPois", 3}, {"Fpois", 3}, {"Poi", 3}, {"TermIll", 4}, {"Ill", 4}, {"Blind", 5}, {"Blnd", 5}, {"Bl", 5},
    {"Deaf", 6}, {"Def", 6}, {"Df", 6}, {"Stun", 7}, {"St", 7}, {"Conf", 8}, {"Cnf", 8}, {"Cf", 8}, {"Hallu", 9}, {"Hal", 9},
    {"Hl", 9}, {"Lev", 10}, {"Lv", 10}, {"Fly", 11}, {"Fl", 11}, {"Ride", 12}, {"Rid", 12}, {"Rd", 12}};
#define NCW (int)(sizeof COND_W / sizeof *COND_W)
static const char *const HUNGER[] = {"Satiated", "Hungry", "Weak", "Fainting", "Fainted", "Starved"};
static const char *const ENC_W[][2] = {
    {"Burdened", "Burdened"}, {"Burden", "Burdened"}, {"Brd", "Burdened"}, {"Stressed", "Stressed"}, {"Stress", "Stressed"},
    {"Strs", "Stressed"}, {"Strained", "Strained"}, {"Strain", "Strained"}, {"Strn", "Strained"}, {"Overtaxed", "Overtaxed"},
    {"Overtax", "Overtaxed"}, {"Ovtx", "Overtaxed"}, {"Overloaded", "Overloaded"}, {"Overload", "Overloaded"},
    {"Ovld", "Overloaded"}};
static const char *const ALIGNS[] = {"Lawful", "Neutral", "Chaotic", "Unaligned"};

static int cond_word(S w) { for (int i = 0; i < NCW; i++) if (seqc(w, COND_W[i].w)) return COND_W[i].c; return -1; }
static const char *hunger_word(S w) { for (int i = 0; i < 6; i++) if (seqc(w, HUNGER[i])) return HUNGER[i]; return NULL; }
static const char *enc_word(S w) { for (int i = 0; i < 15; i++) if (seqc(w, ENC_W[i][0])) return ENC_W[i][1]; return NULL; }

/* (?<![A-Za-z])(l1|l2)\s*(-?\d+): start of the leftmost match at or after from; the number is s[*a:*b] */
static int field(S s, int from, const char *l1, const char *l2, int neg, int *a, int *b) {
    for (int i = from; i < s.n; i++) {
        if (i && isal(s.p[i - 1])) continue;
        if (s.p[i] != (uint8_t)l1[0] && (!l2 || s.p[i] != (uint8_t)l2[0])) continue;
        const char *l = at(s, i, l1) ? l1 : (l2 && at(s, i, l2)) ? l2 : NULL;
        if (!l) continue;
        int j = skipws(s, i + (int)strlen(l)), e = num(s, j, neg);
        if (e < 0) continue;
        *a = j; *b = e;
        return i;
    }
    return -1;
}
/* label, number, open, number, close (close 0: none) */
static int pairf(S s, const char *l, int neg, int open, int close, int *a, int *b, int *c, int *d) {
    for (int from = 0;;) {
        int i = field(s, from, l, NULL, neg, a, b);
        if (i < 0) return -1;
        if (*b < s.n && s.p[*b] == open) {
            int e = num(s, *b + 1, neg);
            if (e >= 0 && (!close || (e < s.n && s.p[e] == close))) { *c = *b + 1; *d = e; return i; }
        }
        from = i + 1;
    }
}
static int64_t fint(S s, int a, int b) { return toint(sub(s, a, b)); }

/* ^\s*\[?(.*?)\]?\s*<lab> : end of the match or -1, the group is s[*g0:*g1] */
static int title_rx(S s, const char *lab, int *g0, int *g1) {
    int p = skipws(s, 0), ln = (int)strlen(lab);
    if (p < s.n && s.p[p] == '[') p++;
    for (int e = p; e <= s.n; e++) {
        if (e < s.n && s.p[e] == ']') {
            int q = skipws(s, e + 1);
            if (at(s, q, lab)) { *g0 = p; *g1 = e; return q + ln; }
        }
        int q = skipws(s, e);
        if (at(s, q, lab)) { *g0 = p; *g1 = e; return q + ln; }
    }
    return -1;
}

static S endgame(S s) {
    static const char *const E[] = {"Earth", "Air", "Fire", "Water"};
    for (int i = 0; i < s.n; i++) {
        if (i && isal(s.p[i - 1])) continue;
        if (at(s, i, "Astral Plane")) return sub(s, i, i + 12);
        if (at(s, i, "End Game")) return sub(s, i, i + 8);
        for (int pre = 1; pre >= 0; pre--) {
            int j = i;
            if (pre) { if (!at(s, i, "Plane of ")) continue; j += 9; }
            for (int e = 0; e < 4; e++)
                if (at(s, j, E[e])) {
                    int k = j + (int)strlen(E[e]);
                    if (k == s.n || s.p[k] == ' ') return sub(s, i, k);
                }
        }
    }
    return (S){NULL, 0};
}

/* (-?\d+)\s*(?:/|\()\s*(-?\d+) */
static int pair_rx(S s, S *g1, S *g2) {
    for (int i = 0; i < s.n; i++) {
        int e = num(s, i, 1);
        if (e < 0) continue;
        int q = skipws(s, e);
        if (q >= s.n || (s.p[q] != '/' && s.p[q] != '(')) continue;
        q = skipws(s, q + 1);
        int e2 = num(s, q, 1);
        if (e2 < 0) continue;
        *g1 = sub(s, i, e); *g2 = sub(s, q, e2);
        return 1;
    }
    return 0;
}

static S sfmt(Arena *a, const char *pre, S x, const char *post) { return scat3(a, sc(pre), x, sc(post)); }

/* the two standard lines of a vertical sidebar; 0 when the lines are not one */
static int sidebar_lines(Arena *a, S *lines, int n, S *out) {
    static const char *const KEYS[][2] = {
        {"strength", "st"}, {"dexterity", "dx"}, {"constitution", "co"}, {"intelligence", "in"}, {"wisdom", "wi"},
        {"charisma", "ch"}, {"alignment", "align"}, {"dungeon level", "dlvl"}, {"location", "loc"}, {"gold", "gold"},
        {"hit points", "hp"}, {"hitpoints", "hp"}, {"magic power", "pw"}, {"power", "pw"}, {"armor class", "ac"},
        {"armor-class", "ac"}, {"experience", "xp"}, {"time", "turn"}};
    enum { F_ST, F_DX, F_CO, F_IN, F_WI, F_CH, F_ALIGN, F_DLVL, F_LOC, F_GOLD, F_HP, F_PW, F_AC, F_XP, F_TURN, NF };
    static const char *const FN[NF] = {"st", "dx", "co", "in", "wi", "ch", "align", "dlvl", "loc", "gold", "hp", "pw", "ac", "xp", "turn"};
    int any = 0, patch = 0;
    for (int i = 0; i < n; i++) {
        int p = skipws(lines[i], 0), j = at(lines[i], p, "Hit Points") ? p + 10 : at(lines[i], p, "Hitpoints") ? p + 9 : -1;
        if (j < 0) continue;
        j = skipws(lines[i], j);
        if (j < lines[i].n && lines[i].p[j] == ':') { any = 1; patch |= at(lines[i], p, "Hit Points"); }
    }
    if (!any) return 0;
    S f[NF], title = S0, words = S0;
    int hasf[NF] = {0}, nf = 0, has_title = 0;
    for (int i = 0; i < n; i++) {
        S x = lines[i];
        int p = skipws(x, 0), key = -1;
        if (p < x.n && x.p[p] >= 'A' && x.p[p] <= 'Z') {
            for (int j = p + 1; j <= x.n; j++) {
                int q = skipws(x, j);
                if (q < x.n && x.p[q] == ':') {
                    S name = strip(sub(x, p, j));
                    for (unsigned k = 0; k < sizeof KEYS / sizeof *KEYS && key < 0; k++) {
                        S kk = sc(KEYS[k][0]);
                        if (kk.n != name.n) continue;
                        int eq = 1;
                        for (int c = 0; c < kk.n; c++) {
                            int ch = name.p[c];
                            if (ch >= 'A' && ch <= 'Z') ch += 32;
                            if (ch != kk.p[c]) eq = 0;
                        }
                        if (eq) for (int z = 0; z < NF; z++) if (!strcmp(FN[z], KEYS[k][1])) key = z;
                    }
                    if (key >= 0) { f[key] = strip(sub(x, q + 1, x.n)); if (!hasf[key]) nf++; hasf[key] = 1; }
                    break;
                }
                if (j >= x.n || !(isal(x.p[j]) || x.p[j] == ' ' || x.p[j] == '-')) break;
            }
        }
        if (key >= 0) continue;
        int letters = 0;
        for (int c = 0; c < x.n; c++) letters |= isal(x.p[c]);
        if (!letters) continue;
        S t = strip(x);
        while (t.n && (t.p[0] == '[' || t.p[0] == ']')) { t.p++; t.n--; }
        while (t.n && (t.p[t.n - 1] == '[' || t.p[t.n - 1] == ']')) t.n--;
        t = strip(t);
        if (!has_title && !nf && rfindch(t, ':') < 0) { title = t; has_title = 1; }
        else if (nf)
            for (int c = 0; c < t.n;) {
                c = skipws(t, c);
                int e = c;
                while (e < t.n && !IS_SPACE[t.p[e]]) e++;
                if (e > c) words = words.n ? scat3(a, words, sc(" "), sub(t, c, e)) : sub(t, c, e);
                c = e;
            }
    }
    if (!hasf[F_HP]) return 0;
#define FG(k) (hasf[k] ? f[k] : S0)
    S l1 = title;
    l1 = scat(a, l1, sfmt(a, " St:", FG(F_ST), " Dx:"));
    l1 = scat(a, l1, sfmt(a, "", FG(F_DX), " Co:"));
    l1 = scat(a, l1, sfmt(a, "", FG(F_CO), " In:"));
    l1 = scat(a, l1, sfmt(a, "", FG(F_IN), " Wi:"));
    l1 = scat(a, l1, sfmt(a, "", FG(F_WI), " Ch:"));
    l1 = scat(a, l1, sfmt(a, "", FG(F_CH), " "));
    l1 = scat(a, l1, FG(F_ALIGN));
    S l2 = FG(F_LOC).n ? f[F_LOC] : FG(F_DLVL).n ? scat(a, sc("Dlvl:"), f[F_DLVL]) : S0;
    if (FG(F_GOLD).n) l2 = scat3(a, l2, sc(" $:"), f[F_GOLD]);
    S g1, g2;
    if (pair_rx(f[F_HP], &g1, &g2)) l2 = scat(a, l2, scat(a, sfmt(a, " HP:", g1, "("), sfmt(a, "", g2, ")")));
    if (pair_rx(FG(F_PW), &g1, &g2)) l2 = scat(a, l2, scat(a, sfmt(a, " Pw:", g1, "("), sfmt(a, "", g2, ")")));
    if (FG(F_AC).n) l2 = scat3(a, l2, sc(" AC:"), f[F_AC]);
    if (pair_rx(FG(F_XP), &g1, &g2)) {
        S lv = patch ? g2 : g1, ex = patch ? g1 : g2;
        if (toint(lv) >= 1 && toint(lv) <= 30) l2 = scat(a, l2, scat(a, sfmt(a, " Xp:", lv, "/"), ex));
    } else if (FG(F_XP).n && !patch && digits(f[F_XP], 0) == f[F_XP].n && toint(f[F_XP]) >= 1 && toint(f[F_XP]) <= 30)
        l2 = scat3(a, l2, sc(" Xp:"), f[F_XP]);
    if (FG(F_TURN).n) l2 = scat3(a, l2, sc(" T:"), f[F_TURN]);
#undef FG
    out[0] = strip(l1);
    out[1] = strip(scat3(a, l2, sc(" "), words));
    return 1;
}

static void tail_flag(Status *o, int code) {
    for (int i = 0; i < o->ntail; i++) if (o->tail[i] == code) return;
    o->tail[o->ntail++] = code;
}

static void status_parse(Arena *a, S *lines, int n, const uint8_t *edge, Status *o) {
    memset(o, 0, sizeof *o);
    if (!n) return;
    S side[2];
    if (n > 3 && sidebar_lines(a, lines, n, side)) { lines = side; n = 2; edge = NULL; }
    int anyedge = 0;
    for (int i = 0; edge && i < n; i++) anyedge |= edge[i];
    if (anyedge) {
        S *fixed = aalloc(a, n * sizeof(S));
        for (int i = 0; i < n; i++) {
            S st = rstrip(lines[i]), ss = strip(st);
            if (edge[i] && rfindch(ss, ' ') >= 0) {
                int k = st.n;
                while (k > 0 && !IS_SPACE[st.p[k - 1]]) k--;
                S last = sub(st, k, st.n), head = rstrip(sub(st, 0, k));
                int al = 0;
                for (int q = 0; q < 4; q++) al |= seqc(last, ALIGNS[q]);
                if ((i == 0 && !al) || rfindch(last, ':') >= 0) {
                    st = head;
                    o->edge_cut = 1;
                    if (i == 0 && startsc(last, "S:") && last.n > 2 && digits(last, 2) == last.n) {
                        o->has_score_edge = 1; o->score_edge = fint(last, 2, last.n);
                    }
                } else if (i > 0 && cond_word(last) < 0 && !hunger_word(last) && !enc_word(last)) {
                    int hit = -1, nhit = 0;
                    for (int c = 0; c < 13; c++) {
                        int h = 0;
                        for (int w = 0; w < NCW; w++) h |= COND_W[w].c == c && starts(sc(COND_W[w].w), last);
                        if (h) { hit = c; nhit++; }
                    }
                    if (nhit == 1) {
                        const char *best = NULL;
                        for (int w = 0; w < NCW; w++)
                            if (COND_W[w].c == hit && starts(sc(COND_W[w].w), last) && (!best || strcmp(COND_W[w].w, best) < 0))
                                best = COND_W[w].w;
                        st = scat3(a, head, sc(" "), sc(best));
                        o->edge_cut = 1;
                    }
                }
            }
            fixed[i] = st;
        }
        lines = fixed;
    }
    S l1 = lines[0], rest = S0;
    for (int i = 1; i < n; i++) rest = i == 1 ? lines[1] : scat3(a, rest, sc(" "), lines[i]);
    S full = scat3(a, l1, sc(" "), rest);
    int g0, g1, x, y, z, w, ta = title_rx(l1, "St:", &g0, &g1);
    if (ta < 0) ta = title_rx(l1, "Str:", &g0, &g1);
    if (ta >= 0) {
        S t = strip(sub(l1, g0, g1));
        while (t.n && t.p[t.n - 1] == ']') t.n--;
        o->title = strip(t); o->has_title = 1;
    }
    static const struct { int k; const char *l, *ll; } F1[] = {
        {K_DX, "Dx:", "Dex:"}, {K_CO, "Co:", "Con:"}, {K_IN, "In:", "Int:"}, {K_WI, "Wi:", "Wis:"}, {K_CH, "Ch:", "Cha:"},
        {K_AC, "AC:", NULL}, {K_HD, "HD:", NULL}, {K_TURN, "T:", NULL}};
    for (int i = 0; i < 8; i++) {
        int neg = F1[i].k == K_AC;
        if (field(full, 0, F1[i].l, NULL, neg, &x, &y) >= 0 || (F1[i].ll && field(full, 0, F1[i].ll, NULL, 0, &x, &y) >= 0))
            SET(o, F1[i].k, fint(full, x, y));
    }
    int si = field(full, 0, "St:", NULL, 0, &x, &y), sl = 3;
    if (si < 0) { si = field(full, 0, "Str:", NULL, 0, &x, &y); sl = 4; }
    if (si >= 0) {
        int64_t base = fint(full, x, y);
        int end = y, ext = 0;
        int64_t ev = 0;
        if (y < full.n && full.p[y] == '/') {
            int e = digits(full, y + 1);
            if (e > y + 1) { ext = 1; ev = fint(full, y + 1, e); end = e; }
            else if (at(full, y + 1, "**")) { ext = 1; ev = 100; end = y + 3; }
        }
        o->st = strip(sub(full, si + sl, end)); o->has_st = 1;
        SET(o, K_ST_RAW, !ext ? (base <= 18 ? base : base + 100) : 18 + ev);
    }
    if (pairf(full, "HP:", 1, '(', ')', &x, &y, &z, &w) >= 0 || pairf(full, "HP:", 1, '/', 0, &x, &y, &z, &w) >= 0) {
        SET(o, K_HP, fint(full, x, y)); SET(o, K_HPMAX, fint(full, z, w));
    }
    if (pairf(full, "Pw:", 1, '(', ')', &x, &y, &z, &w) >= 0 || pairf(full, "Pw:", 1, '/', 0, &x, &y, &z, &w) >= 0) {
        SET(o, K_PW, fint(full, x, y)); SET(o, K_PWMAX, fint(full, z, w));
    }
    if (field(full, 0, "Xp:", "Exp:", 0, &x, &y) >= 0) {
        SET(o, K_XL, fint(full, x, y));
        if (y < full.n && full.p[y] == '/') {
            int e = num(full, y + 1, 1);
            if (e >= 0) SET(o, K_EXP, fint(full, y + 1, e));
        }
    } else if (pairf(full, "XP:", 0, '/', 0, &x, &y, &z, &w) >= 0 && fint(full, z, w) >= 1 && fint(full, z, w) <= 30) {
        SET(o, K_XL, fint(full, z, w)); SET(o, K_EXP, fint(full, x, y));
    }
    if (field(full, 0, "S:", NULL, 0, &x, &y) >= 0) SET(o, K_SCORE, fint(full, x, y));
    else
        for (int i = 0, done = 0; i < l1.n && !done; i++)
            for (int q = 0; q < 4 && !done; q++) {
                if (!at(l1, i, ALIGNS[q])) continue;
                int j = i + (int)strlen(ALIGNS[q]), k = skipws(l1, j), e = digits(l1, k);
                if (k == j || e == k) continue;
                int r = skipws(l1, e);
                if (r < l1.n && l1.p[r] == '+') r++;
                if (skipws(l1, r) == l1.n) { SET(o, K_SCORE, fint(l1, k, e)); done = 1; }
            }
    for (int i = ta > 0 ? ta : 0; i < full.n && !o->align; i++) {
        if (i && isal(full.p[i - 1])) continue;
        for (int q = 0; q < 4; q++) {
            int e = i + (int)strlen(ALIGNS[q]);
            if (at(full, i, ALIGNS[q]) && (e == full.n || !IS_WORD[full.p[e]])) { o->align = ALIGNS[q]; break; }
        }
    }
    if (field(full, 0, "Dlvl:", "Dl:", 1, &x, &y) >= 0) {
        o->loc = scat(a, sc("Dlvl:"), sub(full, x, y)); o->has_loc = 1; o->dungeon = "main";
        SET(o, K_DEPTH, fint(full, x, y));
    } else {
        int found = 0;
        for (int i = 0; i < full.n && !found; i++) {
            if ((i && isal(full.p[i - 1])) || !at(full, i, "Home")) continue;
            int j = skipws(full, i + 4), e = digits(full, j);
            if (j == i + 4 || e == j) continue;
            o->loc = scat(a, sc("Home "), sub(full, j, e)); o->has_loc = 1; o->dungeon = "quest";
            SET(o, K_HOME, fint(full, j, e));
            found = 1;
        }
        if (!found) {
            int lud = 0;
            for (int i = sfind(full, sc("Fort Ludios"), 0); i >= 0 && !lud; i = sfind(full, sc("Fort Ludios"), i + 1))
                lud = !(i && isal(full.p[i - 1]));
            if (lud) { o->loc = sc("Fort Ludios"); o->has_loc = 1; o->dungeon = "ludios"; }
            else {
                S m = endgame(rest);
                if (!m.p) m = endgame(l1);
                if (m.p) { o->loc = m; o->has_loc = 1; o->dungeon = "endgame"; }
            }
        }
    }
    int hp = sfind(full, sc("HP:"), 0);
    if (hp > 0) {
        S pre = rstrip(sub(full, 0, hp));
        int ds = pre.n;
        while (ds > 0 && isdg(pre.p[ds - 1])) ds--;
        int k = ds;
        while (k > 0 && IS_SPACE[pre.p[k - 1]]) k--;
        if (ds < pre.n && k >= 2 && pre.p[k - 1] == ':' && !IS_SPACE[pre.p[k - 2]]) {
            o->gold_sym = pre.p[k - 2];
            SET(o, K_GOLD, fint(pre, ds, pre.n));
        }
    }
    S tail = rest;
    if (field(rest, 0, "T:", NULL, 0, &x, &y) >= 0) tail = sub(rest, y, rest.n);
    else if (field(rest, 0, "Xp:", "Exp:", 0, &x, &y) >= 0) {
        if (y < rest.n && rest.p[y] == '/' && num(rest, y + 1, 1) >= 0) y = num(rest, y + 1, 1);
        tail = sub(rest, y, rest.n);
    } else if (pairf(rest, "XP:", 0, '/', 0, &x, &y, &z, &w) >= 0) tail = sub(rest, w, rest.n);
    else if (field(rest, 0, "HD:", NULL, 0, &x, &y) >= 0) tail = sub(rest, y, rest.n);
    else if (field(rest, 0, "AC:", NULL, 1, &x, &y) >= 0) tail = sub(rest, y, rest.n);
    if (n >= 3) tail = scat3(a, tail, sc(" "), lines[1]);
    for (int c = 0; c < tail.n;) {
        c = skipws(tail, c);
        int e = c;
        while (e < tail.n && !IS_SPACE[tail.p[e]]) e++;
        if (e == c) break;
        S wd = sub(tail, c, e);
        c = e;
        if (endsc(wd, "/")) wd.n--;
        int cw = cond_word(wd);
        const char *hw = hunger_word(wd), *ew = enc_word(wd);
        if (cw >= 0) {
            int dup = 0;
            for (int i = 0; i < o->nconds; i++) dup |= o->conds[i] == cw;
            if (!dup) o->conds[o->nconds++] = cw;
        } else if (hw) { o->hunger = hw; tail_flag(o, 0); }
        else if (ew) { o->enc = ew; tail_flag(o, 1); }
        else if (endsc(wd, "+")) {
            o->cond_more = 1; tail_flag(o, 2);
            S stem = sub(wd, 0, wd.n - 1);
            int hit = -1, nhit = 0;
            for (int q = 0; q < 13; q++) if (stem.n && starts(sc(COND_NAMES[q]), stem)) { hit = q; nhit++; }
            int dup = 0;
            for (int i = 0; i < o->nconds; i++) dup |= o->conds[i] == hit;
            if (nhit == 1 && !dup) { o->conds[o->nconds++] = hit; o->truncated = 1; tail_flag(o, 3); }
        }
    }
}

static void status_json(Buf *b, const Status *o) {
    static const struct { int k; const char *name; } ORD1[] = {
        {K_DX, "dx"}, {K_CO, "co"}, {K_IN, "in"}, {K_WI, "wi"}, {K_CH, "ch"}, {K_AC, "ac"}, {K_HD, "hd"}, {K_TURN, "turn"}};
    static const struct { int k; const char *name; } ORD2[] = {
        {K_HP, "hp"}, {K_HPMAX, "hpmax"}, {K_PW, "pw"}, {K_PWMAX, "pwmax"}, {K_XL, "xl"}, {K_EXP, "exp"}, {K_SCORE, "score"}};
    int first = 1;
#define KEY(name) (bs(b, first ? "{\"" : ",\""), bs(b, name), bs(b, "\":"), first = 0)
    if (o->edge_cut) { KEY("edge_cut"); bs(b, "true"); }
    if (o->has_score_edge) { KEY("score_edge"); bi(b, o->score_edge); }
    if (o->has_title) { KEY("title"); bstr(b, o->title); }
    for (int i = 0; i < 8; i++) if (HAS(o, ORD1[i].k)) { KEY(ORD1[i].name); bi(b, o->v[ORD1[i].k]); }
    if (o->has_st) { KEY("st"); bstr(b, o->st); KEY("st_raw"); bi(b, o->v[K_ST_RAW]); }
    for (int i = 0; i < 7; i++) if (HAS(o, ORD2[i].k)) { KEY(ORD2[i].name); bi(b, o->v[ORD2[i].k]); }
    if (o->align) { KEY("align"); bstr(b, sc(o->align)); }
    if (o->has_loc) { KEY("loc"); bstr(b, o->loc); }
    if (HAS(o, K_DEPTH)) { KEY("depth"); bi(b, o->v[K_DEPTH]); }
    if (HAS(o, K_HOME)) { KEY("home"); bi(b, o->v[K_HOME]); }
    if (o->dungeon) { KEY("dungeon"); bstr(b, sc(o->dungeon)); }
    if (HAS(o, K_GOLD)) {
        uint8_t g = o->gold_sym;
        KEY("gold_sym"); bstr(b, (S){&g, 1}); KEY("gold"); bi(b, o->v[K_GOLD]);
    }
    for (int i = 0; i < o->ntail; i++) {
        if (o->tail[i] == 0) { KEY("hunger"); bstr(b, sc(o->hunger)); }
        else if (o->tail[i] == 1) { KEY("enc"); bstr(b, sc(o->enc)); }
        else if (o->tail[i] == 2) { KEY("cond_more"); bs(b, "true"); }
        else { KEY("truncated"); bs(b, "true"); }
    }
    KEY("conds"); bs(b, "[");
    for (int i = 0; i < o->nconds; i++) { if (i) bs(b, ","); bstr(b, sc(COND_NAMES[o->conds[i]])); }
    bs(b, "]}");
#undef KEY
}

/* ---------------------------------------------------------------- curses layout */

typedef struct { Box msg, map, status, inv; } Layout;
static int lay_valid(Layout *l) { return isbox(l->map) && isbox(l->status); }
static int lay_eq(Layout *a, Layout *b) { return beq(a->msg, b->msg) && beq(a->map, b->map) && beq(a->status, b->status) && beq(a->inv, b->inv); }
static int lay_has(Layout *l, Box b) { return beq(l->msg, b) || beq(l->map, b) || beq(l->status, b) || beq(l->inv, b); }
#define BH(x_) ((x_).b - (x_).t - 1)
#define BW(x_) ((x_).r - (x_).l - 1)

static void layout_new(Arena *a, Scr *s, Boxes *bx, Layout *o) {
    o->msg = o->map = o->status = o->inv = NOBOX;
    Box *rest = aalloc(a, (bx->n + 1) * sizeof(Box)), *sp = aalloc(a, (bx->n + 1) * sizeof(Box));
    int nr = 0, nsp = 0;
    for (int i = 0; i < bx->n; i++) {
        Box b = bx->v[i];
        int hp = 0, side = 0;
        for (int rr = b.t + 1; rr < b.b; rr++) {
            S x = span(s, rr, b.l + 1, b.r);
            hp |= has(x, "HP:"); side |= sidebar_hp(x) >= 0;
        }
        if (!isbox(o->status) && ((BH(b) <= 4 && hp) || side)) o->status = b;
        else rest[nr++] = b;
    }
    int mi = -1, anywide = 0, maxh = -1;
    for (int i = 0; i < nr; i++) {
        Box b = rest[i];
        if (BW(b) < 79) continue;
        anywide = 1;
        if (BH(b) > maxh) maxh = BH(b);
        if (BH(b) >= 21 && (mi < 0 || (b.b - b.t) * (b.r - b.l) < (rest[mi].b - rest[mi].t) * (rest[mi].r - rest[mi].l))) mi = i;
    }
    if (mi < 0 && anywide && maxh >= 10)
        for (int i = 0; i < nr; i++) if (BW(rest[i]) >= 79 && (mi < 0 || rest[i].b - rest[i].t > rest[mi].b - rest[mi].t)) mi = i;
    if (mi >= 0) {
        o->map = rest[mi];
        memmove(rest + mi, rest + mi + 1, (nr - mi - 1) * sizeof(Box)); nr--;
    }
    Box m = o->map;
    if (isbox(m)) {
        int above = -1, below = -1;
        for (int i = 0; i < nr; i++) {
            Box b = rest[i];
            if (BW(b) >= 40 && BH(b) >= 1 && b.l <= m.l + 1 && b.r >= m.r - 1 && (b.b <= m.t || b.t >= m.b)) sp[nsp++] = b;
        }
        for (int i = 0; i < nsp; i++) {
            if (sp[i].b <= m.t) above = i;
            if (sp[i].t >= m.b && below < 0) below = i;
        }
        if (nsp) {
            o->msg = sp[above >= 0 ? above : below];
            if (!isbox(o->status))
                for (int i = 0; i < nsp; i++)
                    if (sp[i].t >= m.b && !beq(sp[i], o->msg) && BH(sp[i]) <= 4) { o->status = sp[i]; break; }
        }
        if (!isbox(o->msg))
            for (int i = 0; i < nr; i++) {
                Box b = rest[i];
                if (beq(b, o->status) || BH(b) < 8 || !(b.l > m.r || b.r < m.l)) continue;
                int any = 0, inv = 0;
                for (int rr = b.t + 1; rr < b.b; rr++) {
                    S x = strip(span(s, rr, b.l + 1, b.r));
                    if (!x.n) continue;
                    any = 1;
                    inv |= header_class(x) || curses_item(x, NULL);
                }
                if (any && !inv) { o->msg = b; break; }
            }
        for (int i = 0; i < nr; i++) {
            Box b = rest[i];
            if (beq(b, o->msg) || beq(b, o->status)) continue;
            if (!isbox(o->inv) && BH(b) >= 8 && (b.l > m.r || b.r < m.l)) o->inv = b;
        }
    }
}

static int popup_like(Scr *s, Box b) {
    if (b.b - b.t < 2 || b.r - b.l < 3) return 0;
    int nd = 0, tot = 0;
    for (int r = b.t + 1; r < b.b; r++) for (int c = b.l + 1; c < b.r; c++) { nd += dec(s, r, c) != 0; tot++; }
    if (nd * 10 > tot) return 0;
    for (int r = b.t + 1; r < b.b; r++) if (three_letters(span(s, r, b.l + 1, b.r))) return 1;
    return 0;
}

static int box_clean(Scr *s, Box b) {
    for (int c = b.l + 1; c < b.r; c++) if (!decis(s, b.t, c, 'q') || !decis(s, b.b, c, 'q')) return 0;
    for (int r = b.t + 1; r < b.b; r++) if (!decis(s, r, b.l, 'x') || !decis(s, r, b.r, 'x')) return 0;
    return 1;
}

/* ---------------------------------------------------------------- levels (levels.py LevelTracker.frame) */

static uint8_t STRUCT[256];
typedef struct { int h, w, ref, ns; uint8_t p[]; } Map;
typedef struct { int64_t s, f0, f1; } Visit;
typedef struct { int id; S loc; const char *kind; int64_t depth; Map *map; VEC(Visit) visits; int first_s; int64_t first_f; } Node;
typedef struct { int frm, has_pos, py, px, dir; } TKey;
typedef struct { TKey k; int to, how, s; int64_t f0; } Trans;
typedef struct { TKey k; int id; } TEnt;
typedef struct { TKey k; S loc; Visit v; } Unres;
typedef struct {
    Arena A;
    VEC(Node) nodes;
    VEC(Trans) trans;
    VEC(TEnt) tmap;
    VEC(Unres) unres;
    int cur, has_loc, s, has_pos, py, px, pending;
    S loc;
    int64_t depth;
    struct { S loc; const char *kind; int64_t depth, f0; TKey k; int tries, how; } p;  /* how 0 stairs, 1 other, 2 restore */
} Levels;

static int tkeq(TKey a, TKey b) {
    return a.frm == b.frm && a.has_pos == b.has_pos && (!a.has_pos || (a.py == b.py && a.px == b.px)) && a.dir == b.dir;
}
static Map *map_new(int h, int w) {
    Map *m = malloc(sizeof(Map) + (size_t)h * w);
    m->h = h; m->w = w; m->ref = 0; m->ns = 0;
    return m;
}
static void map_count(Map *m) { int n = 0; for (int i = 0; i < m->h * m->w; i++) n += STRUCT[m->p[i]]; m->ns = n; }
static void map_unref(Map *m) { if (m && --m->ref <= 0) free(m); }

static double similarity(Map *a, Map *n, int *d_out) {
    int h = a->h < n->h ? a->h : n->h, w = a->w < n->w ? a->w : n->w, agree = 0, d = 0;
    for (int r = 0; r < h; r++) {
        const uint8_t *x = a->p + r * a->w, *y = n->p + r * n->w;
        for (int c = 0; c < w; c++)
            if (STRUCT[y[c]] && (STRUCT[x[c]] || x[c] == 32)) { d++; agree += x[c] == y[c]; }
    }
    *d_out = d;
    return d ? (double)agree / d : 0.0;
}
static double consistent(Map *a, Map *n) {
    int h = a->h < n->h ? a->h : n->h, w = a->w < n->w ? a->w : n->w, agree = 0, k = 0;
    for (int r = 0; r < h; r++) {
        const uint8_t *x = a->p + r * a->w, *y = n->p + r * n->w;
        for (int c = 0; c < w; c++) if (STRUCT[x[c]] && STRUCT[y[c]]) { k++; agree += x[c] == y[c]; }
    }
    return k ? (double)agree / k : 1.0;
}

Levels *lv_new(void) {
    Levels *l = calloc(1, sizeof(Levels));
    l->cur = -1; l->depth = NONE; l->p.k.frm = -1;
    for (const char *c = "-|#+.<>{}_\\"; *c; c++) STRUCT[(uint8_t)*c] = 1;
    return l;
}
void lv_free(Levels *l) {
    for (int i = 0; i < l->nodes.n; i++) { map_unref(l->nodes.v[i].map); free(l->nodes.v[i].visits.v); }
    free(l->nodes.v); free(l->trans.v); free(l->tmap.v); free(l->unres.v);
    afree(&l->A);
    free(l);
}
void lv_new_session(Levels *l, int s) {
    if (l->cur >= 0) {
        l->pending = 1;
        l->p.loc = l->loc; l->p.kind = l->nodes.v[l->cur].kind; l->p.depth = l->depth; l->p.f0 = 0; l->p.tries = 0; l->p.how = 2;
        l->p.k = (TKey){l->cur, l->has_pos, l->py, l->px, 0};
    }
    l->cur = -1;
    l->s = s;
}

static void lv_decide(Levels *l, int64_t fi, Map *mp) {
    int best = -1, d, known = -1, kn = -1, blank = -1, node;
    double bs = 0.0;
    for (int i = 0; i < l->nodes.n; i++) {
        Node *nd = &l->nodes.v[i];
        if (!seq(nd->loc, l->p.loc)) continue;
        if (nd->map) {
            double s = similarity(mp, nd->map, &d);
            if (d >= 8 && s > bs) { best = i; bs = s; }
        }
        if (!nd->map || nd->map->ns < 8) blank = i;
    }
    for (int i = 0; i < l->tmap.n; i++) if (tkeq(l->tmap.v[i].k, l->p.k)) known = l->tmap.v[i].id;
    if (known >= 0 && seq(l->nodes.v[known].loc, l->p.loc)) kn = known;
    if (best >= 0 && (bs >= 0.7 || (known == best && bs >= 0.4) || (l->p.how == 2 && best == l->p.k.frm && bs >= 0.4))) node = best;
    else if (mp->ns < 12 && l->p.tries < 30) { l->p.tries++; return; }
    else if (kn >= 0 && (!l->nodes.v[kn].map || consistent(mp, l->nodes.v[kn].map) >= 0.8)) node = kn;
    else if (blank >= 0) node = blank;
    else {
        node = l->nodes.n;
        Node nd = {node, l->p.loc, l->p.kind, l->p.depth, NULL, {0}, l->s, l->p.f0};
        PUSH(l->nodes, nd);
    }
    Node *nd = &l->nodes.v[node];
    PUSH(nd->visits, ((Visit){l->s, l->p.f0, fi}));
    if (l->p.how != 2) {
        PUSH(l->trans, ((Trans){l->p.k, node, l->p.how, l->s, l->p.f0}));
        if (l->p.k.frm >= 0 && l->p.k.has_pos) {
            int hit = 0;
            for (int i = 0; i < l->tmap.n; i++) if (tkeq(l->tmap.v[i].k, l->p.k)) { l->tmap.v[i].id = node; hit = 1; }
            if (!hit) PUSH(l->tmap, ((TEnt){l->p.k, node}));
        }
    }
    l->cur = node;
    int k = 0;
    for (int i = 0; i < l->unres.n; i++) {
        Unres *u = &l->unres.v[i];
        if (tkeq(u->k, l->p.k) && seq(u->loc, nd->loc)) PUSH(nd->visits, u->v);
        else l->unres.v[k++] = *u;
    }
    l->unres.n = k;
    l->pending = 0;
}

static void lv_frame(Levels *l, int64_t fi, const Status *st, Map *mp, int has_cur, int cy, int cx) {
    if (st && st->has_loc && !(l->has_loc && seq(st->loc, l->loc))) {
        if (l->cur >= 0) { Node *nd = &l->nodes.v[l->cur]; nd->visits.v[nd->visits.n - 1].f1 = fi - 1; }
        else if (l->pending && l->p.how != 2) PUSH(l->unres, ((Unres){l->p.k, l->p.loc, {l->s, l->p.f0, fi - 1}}));
        int64_t depth = HAS(st, K_DEPTH) ? st->v[K_DEPTH] : HAS(st, K_HOME) ? st->v[K_HOME] : NONE;
        int d = depth == NONE || l->depth == NONE ? 0 : depth > l->depth ? 1 : depth < l->depth ? -1 : 0;
        int64_t diff = (depth == NONE ? 0 : depth) - (l->depth == NONE ? 0 : l->depth);
        l->pending = 1;
        l->p.loc = sdup(&l->A, st->loc); l->p.kind = st->dungeon; l->p.depth = depth; l->p.f0 = fi; l->p.tries = 0;
        l->p.how = diff == 1 || diff == -1 ? 0 : 1;
        l->p.k = (TKey){l->cur, l->has_pos, l->py, l->px, d};
        l->loc = l->p.loc; l->has_loc = 1; l->depth = depth; l->cur = -1;
    }
    if (!mp) return;
    if (l->pending) lv_decide(l, fi, mp);
    if (l->cur >= 0) {
        Node *nd = &l->nodes.v[l->cur];
        int ok = !nd->map || nd->map == mp || nd->map->ns < 8, d;
        if (!ok && mp->h == nd->map->h && mp->w == nd->map->w) {
            int diff = 0;
            for (int i = 0; i < mp->h * mp->w; i++) diff += mp->p[i] != nd->map->p[i];
            ok = diff < 40;
        }
        if (!ok) ok = similarity(mp, nd->map, &d) >= 0.5;
        if (ok && nd->map != mp) { map_unref(nd->map); nd->map = mp; mp->ref++; }
        nd->visits.v[nd->visits.n - 1].f1 = fi;
        if (has_cur) { l->has_pos = 1; l->py = cy; l->px = cx; }
    }
}

/* nodes and transitions as JSON; the maps go to *maps in node order (h*w bytes each, sizes in the JSON) */
static Buf lv_buf, lv_maps;
const char *lv_export(Levels *l, const uint8_t **maps, int64_t *nmaps) {
    Buf *b = &lv_buf;
    b->n = 0; lv_maps.n = 0;
    bs(b, "{\"nodes\":[");
    for (int i = 0; i < l->nodes.n; i++) {
        Node *nd = &l->nodes.v[i];
        bs(b, i ? ",{\"id\":" : "{\"id\":"); bi(b, nd->id);
        bs(b, ",\"loc\":"); bstr(b, nd->loc);
        bs(b, ",\"kind\":"); if (nd->kind) bstr(b, sc(nd->kind)); else bs(b, "null");
        bs(b, ",\"depth\":"); bin(b, nd->depth);
        bs(b, ",\"map\":");
        if (nd->map) {
            bs(b, "["); bi(b, nd->map->h); bs(b, ","); bi(b, nd->map->w); bs(b, ","); bi(b, lv_maps.n); bs(b, "]");
            bput(&lv_maps, (const char *)nd->map->p, (int64_t)nd->map->h * nd->map->w);
        } else bs(b, "null");
        bs(b, ",\"visits\":[");
        for (int k = 0; k < nd->visits.n; k++) {
            Visit v = nd->visits.v[k];
            bs(b, k ? ",[" : "["); bi(b, v.s); bs(b, ","); bi(b, v.f0); bs(b, ","); bi(b, v.f1); bs(b, "]");
        }
        bs(b, "],\"first\":["); bi(b, nd->first_s); bs(b, ","); bi(b, nd->first_f); bs(b, "]}");
    }
    bs(b, "],\"trans\":[");
    for (int i = 0; i < l->trans.n; i++) {
        Trans *t = &l->trans.v[i];
        bs(b, i ? ",[" : "["); if (t->k.frm < 0) bs(b, "null"); else bi(b, t->k.frm);
        bs(b, ","); bi(b, t->to); bs(b, ","); bi(b, t->k.dir); bs(b, t->how ? ",\"other\"," : ",\"stairs\",");
        bi(b, t->s); bs(b, ","); bi(b, t->f0); bs(b, "]");
    }
    bs(b, "]}");
    *maps = (const uint8_t *)lv_maps.p; *nmaps = lv_maps.n;
    return b->p;
}

/* ---------------------------------------------------------------- frame parser (frames.py FrameParser) */

int64_t vt_decode(VT *v, const uint8_t *buf, int64_t len, int64_t *off_io, int64_t *rec_io, int mode, int64_t gap_us,
                  int64_t cap, uint8_t *ch, uint8_t *at, uint8_t *fg, uint8_t *bg, int64_t *ts, int32_t *cur, int64_t *recidx,
                  uint64_t *evs);

typedef struct { int64_t f, turn; int type; Layout lay; } Event;  /* 0 end, 1 layout, 2 restore, 3 new_game */
typedef struct { int64_t f, turn; Item *items; int n, full, width; } Panel;
typedef struct { int64_t f; Status *st; int partial; } StEnt;
enum { C_T, C_REC, C_TURN, C_TURN_SEEN, C_STATUS_OK, C_WIN, C_MORE, C_KIND, NCOL = 8 + NSK };

typedef struct {
    int rows, cols, curses, has_lay, has_srows, sr0, sr1, sc0, sc1, has_key, nkey, st_cut, more_now, started, ended;
    int snapshots, cap_overflow, meta_first, has_panel, npanel, has_pc;
    Levels *lv;
    Layout lay;
    Boxes popups;
    S *key, *panel_key;
    Status *st_cache, *last_status;
    TtyMsgs tty;
    CurMsgs cur;
    Msgs msgs;
    Win *win_key, *pc_win;
    Box pc_box;
    int64_t turn;
    VEC(int64_t) col[NCOL];
    VEC(Win *) windows;
    VEC(Panel) panels;
    VEC(Event) events;
    VEC(StEnt) status;
    Arena A, T;
} FP;

static void areset(Arena *a) {
    if (!a->head) return;
    for (Blk *b = a->head->next, *n; b; b = n) { n = b->next; free(b); }
    a->head->next = NULL; a->head->used = 0;
}

static int hp_std(S s) {  /* HP:-?\d+\( */
    for (int i = sfind(s, sc("HP:"), 0); i >= 0; i = sfind(s, sc("HP:"), i + 1)) {
        int e = num(s, i + 3, 1);
        if (e >= 0 && e < s.n && s.p[e] == '(') return i;
    }
    return -1;
}
static int hp_long(S s) {  /* HP:-?\d+/-?\d+ */
    for (int i = sfind(s, sc("HP:"), 0); i >= 0; i = sfind(s, sc("HP:"), i + 1)) {
        int e = num(s, i + 3, 1);
        if (e >= 0 && e < s.n && s.p[e] == '/' && num(s, e + 1, 1) >= 0) return i;
    }
    return -1;
}
static void bars(Scr *s, int r, int start, int *c0, int *c1) {
    S x = row(s, r);
    *c0 = 0; *c1 = s->cols;
    for (int i = 0; i < start; i++) if (x.p[i] == '|' && dec(s, r, i)) *c0 = i + 1;
    for (int i = start + 1; i < s->cols; i++) if (x.p[i] == '|' && dec(s, r, i)) { *c1 = i; break; }
}

static int status_scan(FP *p, Scr *s, int lng) {
    const char *a0 = lng ? "Str:" : "St:", *a1 = lng ? "Dex:" : "Dx:";
    for (int r = s->rows - 1; r > 0; r--) {
        S x = row(s, r);
        if (!has(x, "HP:")) continue;
        int st = lng ? hp_long(x) : hp_std(x);
        if (st < 0) continue;
        int c0 = 0, c1 = s->cols, r0 = r, r1 = r;
        if (p->curses == 1) bars(s, r, st, &c0, &c1);
        for (int up = 1; up <= 2; up++)
            if (r - up >= 0 && (has(span(s, r - up, c0, c1), a0) || has(span(s, r - up, c0, c1), a1))) { r0 = r - up; break; }
        if (r + 1 < s->rows && r1 - r0 + 1 == 2) {
            S nx = span(s, r + 1, c0, c1);
            if (has(nx, "T:") || has(nx, "Dl:") || has(nx, "Dlvl:")) r1 = r + 1;
        }
        if (r1 - r0 + 1 >= 2) { p->sr0 = r0; p->sr1 = r1; p->sc0 = c0; p->sc1 = c1; return 1; }
    }
    return 0;
}

static int sidebar_scan(FP *p, Scr *s) {
    for (int r = 0; r < s->rows; r++) {
        int st = sidebar_hp(row(s, r));
        if (st < 0) continue;
        int c0, c1, top = r, bot = r;
        bars(s, r, st, &c0, &c1);
#define SIDE(rr) (c0 > 0 && row(s, rr).p[c0 - 1] == '|' && dec(s, rr, c0 - 1))
        while (top > 0 && SIDE(top - 1)) top--;
        while (bot + 1 < s->rows && SIDE(bot + 1)) bot++;
#undef SIDE
        p->sr0 = top; p->sr1 = bot; p->sc0 = c0; p->sc1 = c1;
        return 1;
    }
    return 0;
}

static int status_lines(FP *p, Scr *s) {
    if (p->has_srows) {
        S j = S0, first = span(s, p->sr0, p->sc0, p->sc1);
        for (int r = p->sr0; r <= p->sr1; r++) j = scat(&p->T, j, span(s, r, p->sc0, p->sc1));
        if (has(j, "HP:") || has(first, "St:") || has(first, "Str:") || has(j, "Hit Points") || has(j, "Hitpoints")) return 1;
    }
    if (p->curses == 1 && p->has_lay && isbox(p->lay.status)) {
        Box b = p->lay.status;
        for (int r = b.t + 1; r < b.b; r++)
            if (has(span(s, r, b.l + 1, b.r), "HP:")) {
                p->sr0 = b.t + 1; p->sr1 = b.b - 1; p->sc0 = b.l + 1; p->sc1 = b.r;
                return p->has_srows = 1;
            }
    }
    return p->has_srows = status_scan(p, s, 0) || status_scan(p, s, 1) || sidebar_scan(p, s);
}

static Status *fp_status(FP *p, Scr *s, int cut, int *partial) {
    if (p->has_srows && p->has_key && cut == p->st_cut && !touched(s, p->sr0, p->sr1 + 1, p->sc0, p->sc1, 0)) {
        *partial = cut >= 0 && cut < p->sc1;
        return p->st_cache;
    }
    p->st_cut = cut;
    *partial = 0;
    if (!status_lines(p, s)) return NULL;
    int c0 = p->sc0, c1 = p->sc1, n = p->sr1 - p->sr0 + 1, same = p->has_key && n == p->nkey;
    if (cut >= 0 && cut < c1) c1 = cut;
    S *lines = aalloc(&p->T, n * sizeof(S));
    for (int i = 0; i < n; i++) {
        lines[i] = rstrip(span(s, p->sr0 + i, c0, c1));
        same = same && seq(lines[i], p->key[i]);
    }
    *partial = cut >= 0 && cut < p->sc1;
    if (same) return p->st_cache;
    uint8_t *edge = NULL;
    if (cut < 0 || cut >= p->sc1) {
        edge = aalloc(&p->T, n);
        for (int i = 0; i < n; i++) edge[i] = lines[i].n >= c1 - c0 - 1;
    }
    Status tmp, *d = NULL;
    status_parse(&p->T, lines, n, edge, &tmp);
    if (HAS(&tmp, K_HP) || HAS(&tmp, K_DX)) {
        d = aalloc(&p->A, sizeof(Status));
        *d = tmp;
        d->title = sdup(&p->A, tmp.title); d->st = sdup(&p->A, tmp.st); d->loc = sdup(&p->A, tmp.loc);
    }
    p->key = aalloc(&p->A, n * sizeof(S));
    for (int i = 0; i < n; i++) p->key[i] = sdup(&p->A, lines[i]);
    p->nkey = n; p->has_key = 1; p->st_cache = d;
    return d;
}

static void fp_snapshot(FP *p, int64_t fi, int64_t t, Scr *s) {
    p->snapshots++;
    if (!p->meta_first) p->meta_first = 1;
    if (!p->started || p->ended) return;
    if (p->curses == 1) {
        if (!p->has_lay || !isbox(p->lay.msg) || !box_clean(s, p->lay.msg)) return;
        cur_update(&p->cur, fi, t, p->turn, s, p->lay.msg, 0);
    } else if (p->curses == 0) {
        RawWin w;
        int hw = tty_window(&p->T, s, &w);
        p->tty.in_snapshot = 1;
        tty_update(&p->tty, fi, t, p->turn, s, hw && w.top == 0);
        p->tty.in_snapshot = 0;
    }
}

static int detect_curses(Scr *s) {
    if (decis(s, 0, 0, 'l')) return 1;
    for (int r = s->rows - 1; r > 0; r--) {
        int c = sfind(row(s, r), sc("HP:"), 0);
        if (c <= 0) continue;
        for (int i = 0; i < c; i++) if (decis(s, r, i, 'x')) return 1;
        return 0;
    }
    return -1;
}

static void fp_append(FP *p, int64_t t, int64_t rec, Status *st, int partial, int wid) {
    PUSH(p->col[C_T], t);
    PUSH(p->col[C_REC], rec);
    PUSH(p->col[C_TURN], p->turn);
    PUSH(p->col[C_TURN_SEEN], st && !partial && HAS(st, K_TURN) ? st->v[K_TURN] : -1);
    PUSH(p->col[C_STATUS_OK], !st ? 0 : partial ? 1 : 2);
    PUSH(p->col[C_WIN], wid);
    PUSH(p->col[C_MORE], p->more_now);
    PUSH(p->col[C_KIND], p->ended ? 2 : p->started ? 1 : 0);
    for (int k = 0; k < NSK; k++) PUSH(p->col[8 + k], st && HAS(st, k) ? st->v[k] : NONE);
}

static Win *win_dup(Arena *a, Win *w) {
    Win *o = aalloc(a, sizeof(Win));
    *o = *w;
    o->title = sdup(a, w->title);
    o->items = aalloc(a, (w->nitems + 1) * sizeof(Item));
    for (int i = 0; i < w->nitems; i++) { o->items[i] = w->items[i]; o->items[i].text = sdup(a, w->items[i].text); }
    return o;
}
static int win_same(Win *a, Win *b) {
    if (strcmp(a->kind, b->kind) || !seq(a->title, b->title) || a->nitems != b->nitems || a->page != b->page) return 0;
    for (int i = 0; i < a->nitems; i++) {
        Item *x = &a->items[i], *y = &b->items[i];
        if (x->kind != y->kind) return 0;
        if (x->kind == 1) continue;
        if (!seq(x->text, y->text) || (x->kind == 0 && (x->letter != y->letter || x->sel != y->sel))) return 0;
    }
    return 1;
}

static void lay_event(FP *p, Layout *nl) { PUSH(p->events, ((Event){p->col[0].n, 0, 1, *nl})); }
static int box_cmp(const void *x, const void *y) {
    const Box *a = x, *b = y;
    return a->t != b->t ? a->t - b->t : a->l != b->l ? a->l - b->l : a->b != b->b ? a->b - b->b : a->r - b->r;
}

static Win *curses_frame(FP *p, Scr *s) {
    Layout *lay = &p->lay, nl;
    Boxes all = {0}, keep = {0}, known = {0}, found = {0};
    int broken = !p->has_lay;
    if (!broken) {
        Box lb[4] = {lay->msg, lay->map, lay->status, lay->inv};
        for (int i = 0; i < 4 && !broken; i++) {
            if (!isbox(lb[i]) || box_ok(s, lb[i], 3)) continue;
            int cov = 0;
            for (int k = 0; k < p->popups.n; k++) cov |= overlap(p->popups.v[k], lb[i]) && !contains(p->popups.v[k], lb[i]);
            broken = !cov;
        }
    }
    if (broken) {
        find_boxes(s, NULL, NULL, &all);
        layout_new(&p->T, s, &all, &nl);
        if (lay_valid(&nl) && isbox(nl.msg) && (!p->has_lay || !lay_eq(&nl, lay))) {
            if (p->has_lay) lay_event(p, &nl);
            *lay = nl; p->has_lay = 1; p->has_srows = 0;
        }
    }
    Win *win = NULL;
    if (!p->has_lay) goto done;
    uint8_t *tr = aalloc(&p->T, s->rows);
    int anyt = 0;
    for (int r = 0; r < s->rows; r++) anyt |= tr[r] = s->tmin[r] != UNTOUCHED || s->tscr[r] > 0;
    for (int i = 0; i < p->popups.n; i++)
        if (!lay_has(lay, p->popups.v[i]) && box_ok(s, p->popups.v[i], 4)) PUSH(keep, p->popups.v[i]);
    if (anyt) {
        Box lb[4] = {lay->msg, lay->map, lay->status, lay->inv};
        for (int i = 0; i < 4; i++) if (isbox(lb[i]) && box_ok(s, lb[i], 4)) PUSH(known, lb[i]);
        for (int i = 0; i < keep.n; i++) PUSH(known, keep.v[i]);
        find_boxes(s, tr, &known, &found);
        int nk = keep.n, relay = 0;
        Box m = lay->map;
        for (int i = 0; i < found.n; i++) {
            Box b = found.v[i];
            int dup = lay_has(lay, b);
            for (int k = 0; k < nk; k++) dup |= beq(keep.v[k], b);
            if (dup || !popup_like(s, b)) continue;
            PUSH(keep, b);
            relay |= BH(b) >= 8 && isbox(m) && (b.l > m.r || b.r < m.l);
        }
        if (!isbox(lay->inv) && relay) {
            find_boxes(s, NULL, NULL, &all);
            layout_new(&p->T, s, &all, &nl);
            if (lay_valid(&nl) && isbox(nl.msg) && isbox(nl.inv)) {
                lay_event(p, &nl);
                *lay = nl; p->has_srows = 0;
                int k = 0;
                for (int i = 0; i < keep.n; i++) if (!lay_has(lay, keep.v[i])) keep.v[k++] = keep.v[i];
                keep.n = k;
            }
        }
    }
    if (keep.n) qsort(keep.v, keep.n, sizeof(Box), box_cmp);
    p->popups.n = 0;
    for (int i = 0; i < keep.n; i++) if (!i || !beq(keep.v[i], keep.v[i - 1])) PUSH(p->popups, keep.v[i]);
    if (p->popups.n) {
        Box b = p->popups.v[0];
        for (int i = 1; i < p->popups.n; i++) {
            Box q = p->popups.v[i];
            if ((q.b - q.t) * (q.r - q.l) > (b.b - b.t) * (b.r - b.l)) b = q;
        }
        if (p->has_pc && beq(p->pc_box, b) && !touched(s, b.t, b.b + 1, b.l, b.r + 1, 0)) win = p->pc_win;
        else {
            RawWin w;
            curses_window(&p->T, s, b, &w);
            win = p->pc_win = win_dup(&p->A, window_record(&p->T, &w, 1));
            p->pc_box = b; p->has_pc = 1;
        }
    } else p->has_pc = 0;
    if (isbox(lay->inv) && box_ok(s, lay->inv, 2)) {
        Box b = lay->inv;
        if (touched(s, b.t + 1, b.b, b.l + 1, b.r, 0) || !p->has_panel) {
            int occl = 0, n = BH(b), same = p->has_panel && n == p->npanel, used = 0;
            for (int i = 0; i < p->popups.n; i++) occl |= overlap(p->popups.v[i], b);
            if (!occl) {
                S *lines = aalloc(&p->T, (n + 1) * sizeof(S));
                for (int i = 0; i < n; i++) {
                    lines[i] = rstrip(span(s, b.t + 1 + i, b.l + 1, b.r));
                    same = same && seq(lines[i], p->panel_key[i]);
                    used += strip(lines[i]).n > 0;
                }
                if (!same) {
                    p->panel_key = aalloc(&p->A, (n + 1) * sizeof(S));
                    for (int i = 0; i < n; i++) p->panel_key[i] = sdup(&p->A, lines[i]);
                    p->npanel = n; p->has_panel = 1;
                    Panel pn = {p->col[0].n, p->turn, NULL, 0, used >= n, BW(b)};
                    pn.items = items_from_lines(&p->A, p->panel_key, n, 1, BW(b), &pn.n);
                    for (int i = 0; i < pn.n; i++) pn.items[i].text = sdup(&p->A, pn.items[i].text);
                    PUSH(p->panels, pn);
                }
            }
        }
    }
done:
    free(all.v); free(keep.v); free(known.v); free(found.v);
    return win;
}

static void level_frame(FP *p, int64_t fi, Scr *s, int is_curses, Win *win, Status *st) {
    int r0, r1, c0, c1;
    Levels *l = p->lv;
    if (is_curses) {
        int cov = !p->has_lay || !isbox(p->lay.map);
        for (int i = 0; !cov && i < p->popups.n; i++) cov = overlap(p->popups.v[i], p->lay.map);
        if (cov) { lv_frame(l, fi, st, NULL, 0, 0, 0); return; }
        r0 = p->lay.map.t + 1; r1 = p->lay.map.b; c0 = p->lay.map.l + 1; c1 = p->lay.map.r;
    } else {
        if (win || p->rows < 23) { lv_frame(l, fi, st, NULL, 0, 0, 0); return; }
        r0 = 1; r1 = 22; c0 = 0; c1 = p->cols < 80 ? p->cols : 80;
    }
    if (!l->pending && !touched(s, r0, r1, c0, c1, 0) && l->cur >= 0) {
        lv_frame(l, fi, st, l->nodes.v[l->cur].map, 0, 0, 0);
        return;
    }
    int h = r1 - r0, w = c1 - c0;
    if (h < 0) h = 0;
    if (w < 0) w = 0;
    Map *mp = map_new(h, w);
    for (int r = 0; r < h; r++)
        for (int c = 0; c < w; c++) {
            int i = (r0 + r) * s->cols + c0 + c;
            mp->p[r * w + c] = (s->at[i] & ATTR_DEC) ? DEC_LUT[s->ch[i]] : IBM_LUT[s->ch[i]];
        }
    map_count(mp);
    int cy = s->cur[0] - r0, cx = s->cur[1] - c0;
    mp->ref++;
    lv_frame(l, fi, st, mp, cy >= 0 && cy < h && cx >= 0 && cx < w, cy, cx);
    map_unref(mp);
}

static void fp_frame(FP *p, int64_t fi, int64_t t, int64_t rec, Scr *s) {
    if (p->ended) { fp_append(p, t, rec, NULL, 0, -1); return; }
    if ((s->ev & EV_ALT_OFF) && p->started) {
        p->ended = 1;
        PUSH(p->events, ((Event){fi, 0, 0, {NOBOX, NOBOX, NOBOX, NOBOX}}));
        fp_append(p, t, rec, NULL, 0, -1);
        return;
    }
    if (p->curses < 0) p->curses = detect_curses(s);
    int is_curses = p->curses == 1, hide_msg = 0, occluded = 0, cut = -1, partial;
    Win *win = NULL;
    if (is_curses) {
        win = curses_frame(p, s);
        if (p->has_lay && isbox(p->lay.msg))
            for (int i = 0; i < p->popups.n; i++) occluded |= overlap(p->popups.v[i], p->lay.msg);
    } else {
        RawWin w;
        if (tty_window(&p->T, s, &w)) {
            win = window_record(&p->T, &w, 0);
            if (w.top == 0) {
                hide_msg = 1;
                if (w.nlines) drop_window_title(&p->tty, w.lines[0]);
            }
            cut = w.col > 0 ? w.col - 1 : w.bottom >= 21 ? 0 : -1;
        }
    }
    Status *st = fp_status(p, s, cut, &partial);
    if (st) {
        p->started = 1;
        if (HAS(st, K_TURN) && (!partial || p->turn < 0)) p->turn = st->v[K_TURN];
    }
    int64_t turn = p->turn;
    if (p->lv && p->started && (p->lv->pending || p->lv->cur >= 0 || (st && !partial)))
        level_frame(p, fi, s, is_curses, win, partial ? NULL : st);
    p->more_now = 0;
    if (p->started && !is_curses && !hide_msg)
        p->more_now = has(row(s, 0), "--More--") || has(sub(row(s, 1), 0, 9), "--More--");
    else if (p->started && is_curses && p->has_lay && isbox(p->lay.msg) && !occluded)
        for (int r = p->lay.msg.t + 1; r < p->lay.msg.b; r++)
            p->more_now |= endsc(rstrip(span(s, r, p->lay.msg.l + 1, p->lay.msg.r)), ">>");
    if (!p->started) ;
    else if (is_curses) cur_update(&p->cur, fi, t, turn, s, p->has_lay ? p->lay.msg : NOBOX, occluded);
    else tty_update(&p->tty, fi, t, turn, s, hide_msg);
    int wid = -1;
    if (win) {
        if (!p->win_key || !win_same(win, p->win_key)) {
            Win *nw = win_dup(&p->A, win);
            nw->f = nw->f_last = fi; nw->t = t; nw->turn = turn;
            PUSH(p->windows, nw);
            p->win_key = nw;
            if (!strcmp(nw->kind, "dialog") && p->started) PUSH(p->msgs, ((Msg){fi, t, turn, nw->title, 0, 2, 0, 0, 0}));
        } else p->windows.v[p->windows.n - 1]->f_last = fi;
        wid = p->windows.n - 1;
    } else p->win_key = NULL;
    if (st && st != p->last_status) {
        PUSH(p->status, ((StEnt){fi, st, partial}));
        p->last_status = st;
    }
    fp_append(p, t, rec, st, partial, wid);
}

/* ---------------------------------------------------------------- output */

static void items_json(Buf *b, Item *it, int n) {
    bs(b, "[");
    for (int i = 0; i < n; i++, it++) {
        if (i) bs(b, ",");
        uint8_t c = it->cls, l = it->letter;
        if (it->kind == 1) { bs(b, "{\"header\":"); bstr(b, it->text); bs(b, ",\"cls\":"); bstr(b, (S){&c, 1}); bs(b, "}"); }
        else if (it->kind == 2) { bs(b, "{\"line\":"); bstr(b, it->text); bs(b, "}"); }
        else {
            bs(b, "{\"letter\":"); bstr(b, (S){&l, 1}); bs(b, ",\"text\":"); bstr(b, it->text);
            bs(b, it->sel ? ",\"sel\":true,\"cls\":" : ",\"sel\":false,\"cls\":");
            if (c) bstr(b, (S){&c, 1}); else bs(b, "null");
            bs(b, it->cut ? ",\"cut\":true}" : "}");
        }
    }
    bs(b, "]");
}
static void box_json(Buf *b, Box x) {
    if (!isbox(x)) { bs(b, "null"); return; }
    bs(b, "["); bi(b, x.t); bs(b, ","); bi(b, x.l); bs(b, ","); bi(b, x.b); bs(b, ","); bi(b, x.r); bs(b, "]");
}

typedef struct { int64_t f; int i; } Ord;
static int ord_cmp(const void *x, const void *y) {
    const Ord *a = x, *b = y;
    return a->f != b->f ? (a->f < b->f ? -1 : 1) : a->i - b->i;
}

static void fp_json(FP *p, Buf *b, int utf8) {
    int n = p->col[0].n;
    tty_close(&p->tty);
    Ord *mo = malloc((p->msgs.n + 1) * sizeof(Ord));
    int nm = 0;
    for (int i = 0; i < p->msgs.n; i++) if (!p->msgs.v[i].dead) mo[nm++] = (Ord){p->msgs.v[i].f, i};
    qsort(mo, nm, sizeof(Ord), ord_cmp);
    bs(b, "{\"meta\":{");
    for (int k = 1; k <= 2; k++) {
        int which = p->meta_first == 1 ? k : 3 - k;
        if (which == 1 && p->snapshots) { bs(b, "\"snapshots\":"); bi(b, p->snapshots); bs(b, ","); }
        if (which == 2 && p->cap_overflow) { bs(b, "\"capture_overflow\":"); bi(b, p->cap_overflow); bs(b, ","); }
    }
    bs(b, "\"rows\":"); bi(b, p->rows); bs(b, ",\"cols\":"); bi(b, p->cols);
    bs(b, utf8 ? ",\"utf8\":true" : ",\"utf8\":false");
    bs(b, ",\"palette\":\"8\",\"interface\":"); bs(b, p->curses == 1 ? "\"curses\"}" : "\"tty\"}");
    bs(b, ",\"status\":[");
    for (int i = 0; i < p->status.n; i++) {
        bs(b, i ? ",[" : "["); bi(b, p->status.v[i].f); bs(b, ","); status_json(b, p->status.v[i].st);
        bs(b, p->status.v[i].partial ? ",true]" : ",false]");
    }
    bs(b, "],\"messages\":[");
    for (int k = 0; k < nm; k++) {
        Msg *m = &p->msgs.v[mo[k].i];
        bs(b, k ? ",{\"f\":" : "{\"f\":"); bi(b, m->f); bs(b, ",\"t\":"); bi(b, m->t); bs(b, ",\"turn\":"); bi(b, m->turn);
        bs(b, ",\"text\":"); bstr(b, m->text);
        if (m->src == 0) { bs(b, ",\"page\":"); bi(b, m->page); }
        bs(b, m->more ? ",\"more\":true" : ",\"more\":false");
        bs(b, m->src == 0 ? ",\"src\":\"tty\"" : m->src == 1 ? ",\"src\":\"curses\"" : ",\"src\":\"curses-dialog\"");
        if (m->typed) bs(b, ",\"typed\":true");
        if (choices(m->text)) bs(b, ",\"prompt\":true");
        bs(b, "}");
        int w = welcome(m->text);
        if (w) PUSH(p->events, ((Event){m->f, m->turn, w == 2 ? 2 : 3, {NOBOX, NOBOX, NOBOX, NOBOX}}));
    }
    free(mo);
    bs(b, "],\"windows\":[");
    for (int i = 0; i < p->windows.n; i++) {
        Win *w = p->windows.v[i];
        bs(b, i ? ",{\"kind\":" : "{\"kind\":"); bstr(b, sc(w->kind)); bs(b, ",\"title\":"); bstr(b, w->title);
        bs(b, ",\"items\":"); items_json(b, w->items, w->nitems);
        bs(b, ",\"page\":"); bin(b, w->page); bs(b, ",\"npages\":"); bin(b, w->npages);
        bs(b, ",\"term\":"); if (w->term) bstr(b, sc(w->term)); else bs(b, "null");
        bs(b, ",\"box\":["); bi(b, w->box[0]); bs(b, ","); bi(b, w->box[1]); bs(b, ","); bi(b, w->box[2]); bs(b, ","); bin(b, w->box[3]);
        bs(b, "],\"f\":"); bi(b, w->f); bs(b, ",\"t\":"); bi(b, w->t); bs(b, ",\"turn\":"); bi(b, w->turn);
        bs(b, ",\"f_last\":"); bi(b, w->f_last); bs(b, "}");
    }
    bs(b, "],\"panels\":[");
    for (int i = 0; i < p->panels.n; i++) {
        Panel *q = &p->panels.v[i];
        bs(b, i ? ",{\"f\":" : "{\"f\":"); bi(b, q->f); bs(b, ",\"t\":"); bin(b, q->f < n ? p->col[C_T].v[q->f] : NONE);
        bs(b, ",\"turn\":"); bi(b, q->turn); bs(b, ",\"items\":"); items_json(b, q->items, q->n);
        bs(b, q->full ? ",\"full\":true,\"width\":" : ",\"full\":false,\"width\":"); bi(b, q->width); bs(b, "}");
    }
    Ord *eo = malloc((p->events.n + 1) * sizeof(Ord));
    for (int i = 0; i < p->events.n; i++) eo[i] = (Ord){p->events.v[i].f, i};
    qsort(eo, p->events.n, sizeof(Ord), ord_cmp);
    bs(b, "],\"events\":[");
    for (int k = 0; k < p->events.n; k++) {
        Event *e = &p->events.v[eo[k].i];
        bs(b, k ? ",{\"f\":" : "{\"f\":"); bi(b, e->f);
        if (e->type == 0) bs(b, ",\"event\":\"end\"}");
        else if (e->type == 1) {
            bs(b, ",\"event\":\"layout\",\"layout\":["); box_json(b, e->lay.msg); bs(b, ","); box_json(b, e->lay.map); bs(b, ",");
            box_json(b, e->lay.status); bs(b, ","); box_json(b, e->lay.inv); bs(b, "]}");
        } else { bs(b, e->type == 2 ? ",\"event\":\"restore\",\"turn\":" : ",\"event\":\"new_game\",\"turn\":"); bi(b, e->turn); bs(b, "}"); }
    }
    free(eo);
    bs(b, "]}");
}

static void fp_free(FP *p) {
    for (int i = 0; i < NCOL; i++) free(p->col[i].v);
    free(p->popups.v); free(p->msgs.v); free(p->windows.v); free(p->panels.v); free(p->events.v); free(p->status.v);
    free(p->tty.page.parts.v); free(p->cur.prevbuf); free(p->cur.prev);
    afree(&p->A); afree(&p->T);
}

/* ---------------------------------------------------------------- driver (frames.py process, ttyrec.py iter_frames) */

typedef struct { int64_t nframes; int64_t *cols; char *json; int64_t json_len; } CtOut;

static int detect_utf8(const uint8_t *buf, int64_t n) {
    if (n > (8 << 20)) n = 8 << 20;
    int64_t hi = 0, u = 0;
    for (int64_t i = 0; i < n; i++) hi += buf[i] >= 0x80;
    if (hi < 16) return 0;
    for (int64_t i = 0; i < n;) {
        if (buf[i] >= 0xc2 && buf[i] <= 0xf4 && i + 1 < n && buf[i + 1] >= 0x80 && buf[i + 1] <= 0xbf) {
            int64_t j = i + 1;
            while (j < n && buf[j] >= 0x80 && buf[j] <= 0xbf) j++;
            u += j - i; i = j;
        } else i++;
    }
    return (double)u >= 0.9 * (double)hi;
}

void ct_free(CtOut *o) { if (o) { free(o->cols); free(o->json); free(o); } }

CtOut *ct_process(const uint8_t *buf, int64_t n, int64_t max_frames, int capture, Levels *lv) {
    enum { CHUNK = 256 };
    luts();
    CtOut *o = calloc(1, sizeof(CtOut));
    int utf8 = detect_utf8(buf, n);
    int64_t off = 0, rec = 0, e[11];
    static __thread uint64_t ekey;  /* the size pass of the buffer seen last (first_turn, then the full pass) */
    static __thread int64_t ecache[11];
    uint64_t h = 1469598103934665603ull ^ (uint64_t)n;
    for (int64_t i = 0; i < n && i < 4096; i++) h = (h ^ buf[i]) * 1099511628211ull;
    for (int64_t i = n > 4096 ? n - 4096 : 0; i < n; i++) h = (h ^ buf[i]) * 1099511628211ull;
    VT *v;
    if (h == ekey && n) memcpy(e, ecache, sizeof e);
    else {
        v = vt_new(120, 400, utf8);
        vt_decode(v, buf, n, &off, &rec, 2, 0, 0, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
        vt_extent(v, e);
        vt_free(v);
        ekey = h; memcpy(ecache, e, sizeof e);
    }
    int64_t wr = e[10] ? e[8] : -1, wc = e[10] ? e[9] : e[1], rows = 24, cols = 80;
    if (e[2] + 1 > rows) rows = e[2] + 1;
    if (e[4] + 1 > rows) rows = e[4] + 1;
    if (wr + 1 > rows) rows = wr + 1;
    if (e[3] + 1 > cols) cols = e[3] + 1;
    if (wc + 1 > cols) cols = wc + 1;
    if (cols > 400) cols = 400;
    int R = rows, C = cols;
    v = vt_new(R, C, utf8);
    size_t cell = (size_t)R * C;
    uint8_t *ch = malloc(CHUNK * cell), *at = malloc(CHUNK * cell), *tscr = malloc(CHUNK * R), *fb = malloc(cell + 1), *fb2 = malloc(cell + 1);
    int16_t *rn = malloc(R * 2), *rn2 = malloc(R * 2);
    int inc = 0;
    uint8_t *cch = NULL, *cat = NULL, *zscr = calloc(R, 1);
    uint16_t *tmin = malloc(CHUNK * R * 2), *tmax = malloc(CHUNK * R * 2), *smin = malloc(CHUNK * R * 2), *smax = malloc(CHUNK * R * 2);
    uint16_t *ctn = NULL, *ctx = NULL;
    int64_t ts[CHUNK], ri[CHUNK], cfr[CHUNK], crc[CHUNK], fi = 0;
    uint64_t ev[CHUNK];
    int32_t cur[CHUNK * 3], wrow[512];
    if (capture) {
        cch = malloc(CHUNK * cell); cat = malloc(CHUNK * cell); ctn = malloc(CHUNK * R * 2); ctx = malloc(CHUNK * R * 2);
    }
    FP *p = NULL;
    int lastw[5] = {-9, 0, 0, 0, 0}, stop = 0;
    off = 0; rec = 0;
    while (off + 12 <= n && !stop) {
        if (capture) {
            int w[5] = {0, 1, 3, 0, 4096};  /* kind (0 rows, 1 none), first row, row count, c0, c1 */
            int mode = 2;
            if (p && p->curses == 1 && p->has_lay && isbox(p->lay.msg)) {
                w[1] = p->lay.msg.t + 1; w[2] = p->lay.msg.b - p->lay.msg.t - 1; w[3] = p->lay.msg.l + 1; w[4] = p->lay.msg.r;
                w[0] = 2; mode = 1; w[1]++;
            } else if (p && p->curses == 1) { w[0] = 1; w[1] = w[2] = w[3] = w[4] = 0; }
            else if (p) w[4] = p->cols;
            if (memcmp(w, lastw, sizeof w)) {
                int nw = w[0] == 1 ? 0 : w[2] < 0 ? 0 : w[2] > 512 ? 512 : w[2];
                for (int i = 0; i < nw; i++) wrow[i] = w[1] - 1 + i;
                vt_watch(v, wrow, nw, w[3], w[4], mode);
                memcpy(lastw, w, sizeof w);
            }
            vt_cap_set(v, cch, cat, ctn, ctx, cfr, crc, CHUNK);
        }
        int64_t k = vt_decode2(v, buf, n, &off, &rec, 1, 5000, CHUNK, ch, at, NULL, NULL, ts, cur, ri, ev, tmin, tmax, tscr,
                               smin, smax);
        if (k == 0) break;
        if (!p) {
            p = calloc(1, sizeof(FP));
            p->rows = R; p->cols = C; p->lv = lv; p->curses = -1; p->st_cut = -1; p->turn = -1;
            p->tty.out = p->cur.out = &p->msgs;
            p->tty.A = p->cur.A = &p->A; p->tty.T = p->cur.T = &p->T;
            p->cur.last = -1;
        }
        int64_t nc = capture ? vt_cap_count(v) : 0, ci = 0;
        if (capture && nc >= CHUNK) { p->cap_overflow++; if (!p->meta_first) p->meta_first = 2; }
        for (int64_t i = 0; i < k; i++) {
            while (ci < nc && cfr[ci] <= fi) {
                Scr s = {cch + ci * cell, cat + ci * cell, NULL, ctn + ci * R, ctx + ci * R, NULL, NULL, zscr, 0, R, C, fb2, 0, rn2, 0};
                areset(&p->T);
                fp_snapshot(p, fi, ts[i], &s);
                ci++;
            }
            Scr s = {ch + i * cell, at + i * cell, cur + 3 * i, tmin + i * R, tmax + i * R, capture ? smin + i * R : NULL,
                     capture ? smax + i * R : NULL, tscr + i * R, ev[i], R, C, fb, 0, rn, inc};
            fold(&s); inc = 1;
            areset(&p->T);
            fp_frame(p, fi, ts[i], ri[i], &s);
            fi++;
            if (max_frames && fi >= max_frames) { stop = 1; break; }
        }
    }
    if (p) {
        Buf b = {0};
        fp_json(p, &b, utf8);
        o->nframes = p->col[0].n;
        o->cols = malloc((o->nframes + 1) * NCOL * sizeof(int64_t));
        for (int c = 0; c < NCOL; c++) memcpy(o->cols + c * o->nframes, p->col[c].v, o->nframes * sizeof(int64_t));
        o->json = b.p; o->json_len = b.n;
        fp_free(p);
        free(p);
    }
    vt_free(v);
    free(ch); free(at); free(tscr); free(fb); free(fb2); free(rn); free(rn2); free(cch); free(cat); free(zscr); free(tmin); free(tmax); free(smin); free(smax);
    free(ctn); free(ctx);
    return o;
}
