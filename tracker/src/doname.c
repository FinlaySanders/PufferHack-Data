/* Item-name grammar (objnam.c): parsing what NetHack prints for an object, rendering it back, singular and plural,
 * and the object table. tests/test_cdoname.py checks it on every item text of the test games. */
#include "doname.h"

typedef struct { const char *k; int16_t i; } NameIx;
typedef struct { const char *k; int16_t off, n; } DescIx;
#include "objects.inc"
#define LEN(x) ((int)(sizeof(x) / sizeof(*(x))))

const char *const WORN_NAME[W_N] = {"weapon", "swapweapon", "quiver", "worn", "left_ring", "right_ring", "ball"};

static int in(S w, const char *const *set, int n) {
    for (int i = 0; i < n; i++) if (seqc(w, set[i])) return i;
    return -1;
}
static int lower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static S slower(Arena *a, S s) {
    uint8_t *p = aalloc(a, s.n + 1);
    for (int i = 0; i < s.n; i++) p[i] = lower(s.p[i]);
    return (S){p, s.n};
}
static S cat3(Arena *a, S x, const char *y, S z) { return scat(a, scat(a, x, sc(y)), z); }
static int cmpk(S s, const char *k) {
    int n = (int)strlen(k), c = memcmp(s.p, k, s.n < n ? s.n : n);
    return c ? c : s.n - n;
}
static int find_name(const NameIx *t, int n, S s) {
    int lo = 0, hi = n - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2, c = cmpk(s, t[m].k);
        if (!c) return t[m].i;
        if (c < 0) hi = m - 1; else lo = m + 1;
    }
    return -1;
}
static const DescIx *find_desc(S s) {
    int lo = 0, hi = LEN(BY_DESC) - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2, c = cmpk(s, BY_DESC[m].k);
        if (!c) return &BY_DESC[m];
        if (c < 0) hi = m - 1; else lo = m + 1;
    }
    return NULL;
}
int dn_is_desc(S s) { return find_desc(s) != NULL; }
int dn_desc_types(S s) { const DescIx *d = find_desc(s); return d ? d->n : 0; }
const Obj *dn_by_index(int i) { return i >= 0 && i < LEN(OBJ) ? &OBJ[i] : NULL; }
const Obj *dn_by_name(S name) { int i = find_name(BY_NAME, LEN(BY_NAME), name); return i < 0 ? NULL : &OBJ[i]; }
const Art *dn_artifact(S name) { int i = find_name(ARTI, LEN(ARTI), name); return i < 0 ? NULL : &ART[i]; }

/* ---------------------------------------------------------------- parse */

static const char *const BUC[] = {"cursed", "blessed", "uncursed"};
static const char *const LOCK[] = {"broken", "locked", "unlocked"};
static const char *const EROS1[] = {"rusty", "burnt"};
static const char *const EROS2[] = {"corroded", "rotted"};
static const char *const PROOF[] = {"rustproof", "fireproof", "corrodeproof", "fixed", "rotproof"};
static const char *const HANDS[] = {"hand", "paw", "claw", "pincer", "tentacle", "forehoof", "foreclaw", "front leg", "fin",
                                    "appendage", "arm", "limb"};

/* ^(tethered )?weapon in HAND s?(?:, [a-z ]+)?$ */
static int rx_wep(S x) {
    int i = startsc(x, "tethered ") ? 9 : 0;
    if (!at(x, i, "weapon in ")) return 0;
    i += 10;
    for (int h = 0; h < LEN(HANDS); h++) {
        if (!at(x, i, HANDS[h])) continue;
        int j = i + (int)strlen(HANDS[h]);
        for (int s = (j < x.n && x.p[j] == 's'); s >= 0; s--) {
            int k = j + s;
            if (k == x.n) return 1;
            if (!at(x, k, ", ") || k + 2 >= x.n) continue;
            int ok = 1;
            for (int q = k + 2; q < x.n; q++) ok &= (x.p[q] >= 'a' && x.p[q] <= 'z') || x.p[q] == ' ';
            if (ok) return 1;
        }
    }
    return 0;
}
/* ^on (left|right) HAND$ : 1 left, 2 right, 0 no match */
static int rx_ring(S x) {
    int side = startsc(x, "on left ") ? 1 : startsc(x, "on right ") ? 2 : 0;
    if (!side) return 0;
    S r = sub(x, side == 1 ? 8 : 9, x.n);
    return in(r, HANDS, LEN(HANDS)) >= 0 ? side : 0;
}
/* ^(\d+):(-?\d+)$ */
static int rx_charges(S x, int64_t *a, int64_t *b) {
    int e = digits(x, 0);
    if (!e || e >= x.n || x.p[e] != ':') return 0;
    if (num(x, e + 1, 1) != x.n) return 0;
    *a = toint(sub(x, 0, e)); *b = toint(sub(x, e + 1, x.n));
    return 1;
}
/* ^(unpaid|contents|for sale), (\d+) zorkmids?$ */
static int rx_price(S x, S *kind, int64_t *v) {
    static const char *const K[] = {"unpaid", "contents", "for sale"};
    for (int i = 0; i < 3; i++) {
        int n = (int)strlen(K[i]);
        if (!startsc(x, K[i]) || !at(x, n, ", ")) continue;
        int e = digits(x, n + 2);
        if (e == n + 2) continue;
        S r = sub(x, e, x.n);
        if (!seqc(r, " zorkmid") && !seqc(r, " zorkmids")) continue;
        *kind = sub(x, 0, n); *v = toint(sub(x, n + 2, e));
        return 1;
    }
    return 0;
}
/* ^(no|\d+) candles?(?: attached|, lit)$ */
static int rx_candles(S x, int64_t *v) {
    int e = startsc(x, "no") ? 2 : digits(x, 0);
    for (int pass = 0; pass < 2; pass++) {
        if (pass) { if (e == digits(x, 0)) break; e = digits(x, 0); }
        if (!e || !at(x, e, " candle")) continue;
        int j = e + 7;
        for (int s = (j < x.n && x.p[j] == 's'); s >= 0; s--) {
            S r = sub(x, j + s, x.n);
            if (seqc(r, " attached") || seqc(r, ", lit")) { *v = pass || !startsc(x, "no") ? toint(sub(x, 0, e)) : 0; return 1; }
        }
    }
    return 0;
}

static void suffix(Name *d, S x) {
    int64_t p, q;
    S kind;
    int side;
    d->has_worn = 1;
    if (rx_charges(x, &p, &q)) { d->recharged = p; d->charges = q; return; }
    if (rx_wep(x) || seqc(x, "wielded")) d->worn[d->nworn++] = W_WEAPON;
    else if (seqc(x, "alternate weapon; not wielded") || startsc(x, "wielded in other ")) d->worn[d->nworn++] = W_SWAPWEAPON;
    else if (seqc(x, "at the ready") || seqc(x, "in quiver") || seqc(x, "in quiver pouch")) d->worn[d->nworn++] = W_QUIVER;
    else if (startsc(x, "being worn") || startsc(x, "being donned") || startsc(x, "being doffed")) {
        d->worn[d->nworn++] = W_WORN;
        if (endsc(x, "slippery")) d->slippery = 1;
        if (startsc(x, "being d")) { int k = 0; while (k < x.n && x.p[k] != ';') k++; d->transit = sub(x, 0, k); }
    } else if (seqc(x, "embedded in your skin")) { d->worn[d->nworn++] = W_WORN; d->skin = 1; }
    else if ((side = rx_ring(x))) d->worn[d->nworn++] = side == 1 ? W_LEFT_RING : W_RIGHT_RING;
    else if (seqc(x, "lit")) d->lit = 1;
    else if (seqc(x, "chained to you")) d->worn[d->nworn++] = W_BALL;
    else if (seqc(x, "laid by you")) d->laid = 1;
    else if (startsc(x, "attached to ")) d->leashed = sub(x, 12, x.n);
    else if (rx_price(x, &kind, &p)) { d->price_kind = kind; d->price = p; }
    else if (rx_candles(x, &p)) { d->candles = p; if (endsc(x, "lit")) d->lit = 1; }
    else if (seqc(x, "no charge")) d->no_charge = 1;
    else d->other_sfx[d->nother++] = x;
    if (!d->nworn) d->has_worn = 0;
}

int dn_suffix_worn(S x, uint8_t *out) {
    Name d = {0};
    S other[1];
    d.worn = out; d.other_sfx = other;
    suffix(&d, x);
    return d.nworn;
}

Name *dn_copy(Arena *a, const Name *d) {
    Name *c = aalloc(a, sizeof *c);
    *c = *d;
    int n = d->nsfx > d->nother ? d->nsfx : d->nother;
    if (d->nworn > n) n = d->nworn;
    n += 4;
    c->sfx = aalloc(a, n * sizeof(S)); c->other_sfx = aalloc(a, n * sizeof(S)); c->worn = aalloc(a, n);
    if (d->nsfx) memcpy(c->sfx, d->sfx, d->nsfx * sizeof(S));
    if (d->nother) memcpy(c->other_sfx, d->other_sfx, d->nother * sizeof(S));
    if (d->nworn) memcpy(c->worn, d->worn, d->nworn);
    return c;
}

/* ' \(([^()]*)\)$' : the start of the match, or -1 */
static int rx_paren(S s) {
    if (!s.n || s.p[s.n - 1] != ')') return -1;
    int k = s.n - 2;
    while (k >= 0 && s.p[k] != '(' && s.p[k] != ')') k--;
    return k >= 1 && s.p[k] == '(' && s.p[k - 1] == ' ' ? k - 1 : -1;
}
/* ' containing (\d+) items?$' : the start of the match, or -1 */
static int rx_contain(S s, int64_t *v) {
    int e = endsc(s, " items") ? s.n - 6 : endsc(s, " item") ? s.n - 5 : -1, b = e;
    if (e < 0) return -1;
    while (b > 0 && isdg(s.p[b - 1])) b--;
    if (b == e || b < 12 || !at(s, b - 12, " containing ")) return -1;
    *v = toint(sub(s, b, e));
    return b - 12;
}

void dn_parse(Arena *a, S text, Name *d) {
    memset(d, 0, sizeof *d);
    d->quan = 1;
    d->eros1 = d->eros2 = d->spe = d->contains = d->recharged = d->charges = d->price = d->candles = NONE;
    S s = strip(text);
    int e = digits(s, 0);
    if (e && e < s.n && s.p[e] == ' ') { d->quan = toint(sub(s, 0, e)); s = sub(s, e + 1, s.n); }
    else {
        static const char *const ARTS[] = {"an ", "a ", "the ", "some "};
        for (int i = 0; i < 4; i++)
            if (startsc(s, ARTS[i])) {
                int n = (int)strlen(ARTS[i]);
                d->article = sub(s, 0, n - 1);
                if (i == 3) d->quan_vague = 1;
                s = sub(s, n, s.n);
                break;
            }
    }
    int ns = 0;
    S t = s;
    /* a group right after " named" is the name the player gave (objnam.c xname), not a suffix */
    for (int k; (k = rx_paren(t)) >= 0 && !endsc(sub(t, 0, k), " named"); t = sub(t, 0, k)) ns++;
    if (ns) {
        d->sfx = aalloc(a, ns * sizeof(S)); d->other_sfx = aalloc(a, ns * sizeof(S)); d->worn = aalloc(a, ns);
        d->nsfx = ns;
        for (int k, i = ns - 1; i >= 0 && (k = rx_paren(s)) >= 0; s = sub(s, 0, k), i--) d->sfx[i] = sub(s, k + 2, s.n - 1);
        for (int i = 0; i < ns; i++) suffix(d, d->sfx[i]);
    }
    int64_t v;
    int k = rx_contain(s, &v);
    if (k >= 0) { d->contains = v; s = sub(s, 0, k); }
    int n = 1;
    for (int i = 0; i < s.n; i++) n += s.p[i] == ' ';
    S *w = aalloc(a, n * sizeof(S));
    for (int i = 0, b = 0, j = 0; i <= s.n; i++)
        if (i == s.n || s.p[i] == ' ') { w[j++] = sub(s, b, i); b = i + 1; }
    int i = 0;
#define WORD_IN(set) (i < n ? in(w[i], set, LEN(set)) : -1)
#define WORD_IS(c) (i < n && seqc(w[i], c))
    if (WORD_IS("empty") && n > 1) { d->empty = 1; i++; }
    if (WORD_IN(BUC) >= 0 && i + 1 < n) d->buc = w[i++];
    if (WORD_IN(LOCK) >= 0 && i + 1 < n) d->lock = w[i++];
    if (WORD_IS("greased") && i + 1 < n) { d->greased = 1; i++; }
    if (WORD_IS("poisoned") && i + 1 < n) { d->poisoned = 1; i++; }
    for (int pass = 0; pass < 2; pass++) {
        int deg = 1, j = i;
        if (i + 1 < n && (seqc(w[i], "very") || seqc(w[i], "thoroughly"))) { deg = seqc(w[i], "very") ? 2 : 3; j = i + 1; }
        if (j >= n) continue;
        if (in(w[j], EROS1, LEN(EROS1)) >= 0 && j + 1 < n && d->eros1 == NONE) { d->eros1 = deg; d->eros1_word = w[j]; i = j + 1; }
        else if (in(w[j], EROS2, LEN(EROS2)) >= 0 && j + 1 < n && d->eros2 == NONE) { d->eros2 = deg; d->eros2_word = w[j]; i = j + 1; }
    }
    if (WORD_IN(PROOF) >= 0 && i + 1 < n) d->proof = w[i++];
    if (i + 1 < n && w[i].n >= 2 && (w[i].p[0] == '+' || w[i].p[0] == '-') && digits(w[i], 1) == w[i].n) {
        d->spe = toint(sub(w[i], 1, w[i].n));
        if (w[i].p[0] == '-') d->spe = -d->spe;
        i++;
    }
    if (i + 1 < n && seqc(w[i], "partly") && seqc(w[i + 1], "used")) { d->partly_used = 1; i += 2; }
    if (i + 1 < n && seqc(w[i], "partly") && seqc(w[i + 1], "eaten")) { d->partly_eaten = 1; i += 2; }
    if (WORD_IS("diluted") && i + 1 < n) { d->diluted = 1; i++; }
#undef WORD_IN
#undef WORD_IS
    S base = i < n ? (S){w[i].p, (int)(s.p + s.n - w[i].p)} : S0;
    k = sfind(base, sc(" with text \""), 0);  /* a T-shirt's slogan (objnam.c tshirt_text) */
    if (k > 0) base = sub(base, 0, k);
    k = sfind(base, sc(" named "), 0);
    if (k > 0) { d->named = sub(base, k + 7, base.n); base = sub(base, 0, k); }
    k = sfind(base, sc(" called "), 0);
    if (k > 0) { d->called = sub(base, k + 8, base.n); base = sub(base, 0, k); }
    if (d->called.p && (k = sfind(d->called, sc(" named "), 0)) >= 0) {
        d->named = sub(d->called, k + 7, d->called.n); d->called = sub(d->called, 0, k);
    }
    d->base = base;
}

/* ---------------------------------------------------------------- render */

S dn_render(Arena *a, const Name *d, int with_count) {
    Buf b = {0};
#define SEP() do { if (b.n) bs(&b, " "); } while (0)
#define ADD(s) do { SEP(); bput(&b, (const char *)(s).p, (s).n); } while (0)
#define LIT(c) do { SEP(); bs(&b, c); } while (0)
    if (with_count && d->quan != 1) { bi(&b, d->quan); }
    if (d->empty) LIT("empty");
    if (d->buc.n) ADD(d->buc);
    if (d->lock.n) ADD(d->lock);
    if (d->greased) LIT("greased");
    if (d->poisoned) LIT("poisoned");
    for (int k = 0; k < 2; k++) {
        int64_t v = k ? d->eros2 : d->eros1;
        if (v == NONE || !v) continue;
        if (v > 1) LIT(v == 2 ? "very" : "thoroughly");
        ADD(k ? d->eros2_word : d->eros1_word);
    }
    if (d->proof.n) ADD(d->proof);
    if (d->spe != NONE) { char t[32]; SEP(); bput(&b, t, snprintf(t, sizeof t, "%+lld", (long long)d->spe)); }
    if (d->partly_used) LIT("partly used");
    if (d->partly_eaten) LIT("partly eaten");
    if (d->diluted) LIT("diluted");
    if (b.n) bs(&b, " ");
    bput(&b, (const char *)d->base.p, d->base.n);
    if (d->called.n) { bs(&b, " called "); bput(&b, (const char *)d->called.p, d->called.n); }
    if (d->named.n) { bs(&b, " named "); bput(&b, (const char *)d->named.p, d->named.n); }
    if (d->contains != NONE) { bs(&b, " containing "); bi(&b, d->contains); bs(&b, d->contains == 1 ? " item" : " items"); }
    for (int i = 0; i < d->nsfx; i++) { bs(&b, " ("); bput(&b, (const char *)d->sfx[i].p, d->sfx[i].n); bs(&b, ")"); }
#undef SEP
#undef ADD
#undef LIT
    S out = sdup(a, (S){(const uint8_t *)(b.p ? b.p : ""), (int)b.n});
    free(b.p);
    return out;
}

S dn_strip_article(S text) {
    static const char *const ARTS[] = {"an ", "a ", "the ", "some "};
    int e = digits(text, 0);
    if (e && e < text.n && text.p[e] == ' ') return text;
    for (int i = 0; i < 4; i++) if (startsc(text, ARTS[i])) return sub(text, (int)strlen(ARTS[i]), text.n);
    return text;
}

/* ---------------------------------------------------------------- plural and singular (objnam.c makeplural, makesingular) */

static const char *const COMPOUNDS[] = {" of ", " labeled ", " called ", " named ", " above", " versus ", " from ", " in ", " on ",
                                        " a la ", " with", " de ", " d'", " du ", "-in-", "-at-"};
static const char *const AS_IS[] = {"boots", "shoes", "gloves", "lenses", "scales", "eyes", "gauntlets", "iron bars", "bison",
                                    "deer", "elk", "fish", "fowl", "tuna", "yaki", "-hai", "krill", "manes", "moose", "ninja",
                                    "sheep", "ronin", "roshi", "shito", "tengu", "ki-rin", "nazgul", "gunyoki", "piranha",
                                    "samurai", "shuriken"};
static const char *const ONE_OFF[][2] = {
    {"child", "children"}, {"cubus", "cubi"}, {"culus", "culi"}, {"djinni", "djinn"}, {"erinys", "erinyes"}, {"foot", "feet"},
    {"fungus", "fungi"}, {"goose", "geese"}, {"knife", "knives"}, {"labrum", "labra"}, {"louse", "lice"}, {"mouse", "mice"},
    {"mumak", "mumakil"}, {"nemesis", "nemeses"}, {"ovum", "ova"}, {"ox", "oxen"}, {"passerby", "passersby"},
    {"rtex", "rtices"}, {"serum", "sera"}, {"staff", "staves"}, {"tooth", "teeth"}};

static int split_at(S s) {
    for (int i = 0; i < s.n; i++) {
        if (s.p[i] != ' ' && s.p[i] != '-') continue;  /* every compound starts with one of the two */
        for (int c = 0; c < LEN(COMPOUNDS); c++) if (at(s, i, COMPOUNDS[c])) return i;
    }
    return s.n;
}
static int isin(int c, const char *set) { return c && strchr(set, c) != NULL; }
#define E(suf) endsc(lw, suf)
#define CUT(k, add) cat3(a, sub(head, 0, head.n - (k)), add, rest)
#define LWC(k) (lw.n >= (k) ? lw.p[lw.n - (k)] : 0)

/* the word itself when it has its own rule (p == NULL without one) */
static S lookup(Arena *a, S w, S lw, int to_plural) {
    static int8_t n_as[LEN(AS_IS)], n_one[LEN(ONE_OFF)][2];
    if (!n_as[0]) {
        for (int i = 0; i < LEN(AS_IS); i++) n_as[i] = strlen(AS_IS[i]);
        for (int i = 0; i < LEN(ONE_OFF); i++) for (int k = 0; k < 2; k++) n_one[i][k] = strlen(ONE_OFF[i][k]);
    }
    #define EN(str, len_) (lw.n >= (len_) && lw.p[lw.n - 1] == (uint8_t)(str)[(len_) - 1] && !memcmp(lw.p + lw.n - (len_), str, len_))
    for (int i = 0; i < LEN(AS_IS); i++) if (EN(AS_IS[i], n_as[i])) return w;
    if (seqc(lw, "slice") || seqc(lw, "mongoose")) return to_plural ? scat(a, w, sc("s")) : w;
    if (to_plural && E("ox") && !E("muskox")) return scat(a, w, sc("es"));
    for (int i = 0; i < LEN(ONE_OFF); i++) {
        const char *same = ONE_OFF[i][to_plural], *other = ONE_OFF[i][!to_plural];
        if (EN(same, n_one[i][to_plural])) return w;
        if (EN(other, n_one[i][!to_plural])) return scat(a, sub(w, 0, w.n - n_one[i][!to_plural]), sc(same));
    }
    #undef EN
    return (S){NULL, 0};
}

S dn_plural(Arena *a, S s) {
    if (s.n >= 8 && seqc(slower(a, sub(s, 0, 8)), "pair of ")) return s;
    int k = split_at(s);
    S head = rstrip(sub(s, 0, k)), rest = sub(s, k, s.n);
    if (head.n == 1 || !head.n || !IS_ALPHA[head.p[head.n - 1]]) return cat3(a, head, "'s", rest);
    S lw = slower(a, head), r = lookup(a, head, lw, 1);
    if (r.p) return scat(a, r, rest);
    if (seqc(lw, "ya") || E(" ya") || E("ae") || E("matzot")) return scat(a, head, rest);
    if (LWC(1) == 'f' && lw.n >= 2 && !E("erf") && isin(LWC(2), "lraeiou")) return CUT(1, "ves");
    if (E("ium")) return CUT(2, "a");
    if (E("alga") || E("hypha") || E("larva") || E("amoeba") || E("vertebra")) return cat3(a, head, "e", rest);
    if (lw.n > 3 && E("us") && !E("lotus") && !E("wumpus")) return CUT(2, "i");
    if (E("sis")) return CUT(2, "es");
    if ((E("dex") || E("dix") || E("tex")) && lw.n >= 5 && !E("index")) return CUT(2, "ices");
    if (isin(LWC(1), "zxs")
        || (lw.n >= 2 && LWC(1) == 'h' && isin(LWC(2), "cs")
            && !(lw.n >= 4 && ((LWC(3) == 'e' && isin(LWC(4), "mt")) || (LWC(3) == 'o' && isin(LWC(4), "lp")))))
        || E("ato") || E("dingo"))
        return cat3(a, head, "es", rest);
    if (LWC(1) == 'y' && lw.n >= 2 && !isin(LWC(2), "aeiou")) return CUT(1, "ies");
    return cat3(a, head, "s", rest);
}

S dn_singular(Arena *a, S s) {
    int k = split_at(s);
    S head = sub(s, 0, k), rest = sub(s, k, s.n), lw = slower(a, head), r = lookup(a, head, lw, 0);
    if (r.p) return rest.n ? scat(a, r, rest) : r;
    if (E("s")) {
        if (E("es")) {
            if (E("ies")) {
                if (E("cookies") || (E("pies") && (lw.n == 4 || LWC(5) == ' ')) || (E("genies") && (lw.n == 6 || LWC(7) == ' '))
                    || E("mbies") || E("yries"))
                    return CUT(1, "");
                return CUT(3, "y");
            }
            if (lw.n >= 4 && isin(LWC(4), "lraeiou") && E("ves")) {
                if (E("cloves") || E("nerves")) return CUT(1, "");
                return CUT(3, "f");
            }
            if (E("eses") || E("oxes") || E("nxes") || E("ches") || E("uses") || E("sses") || E("atoes") || E("dingoes")
                || E("aleaxes"))
                return CUT(2, "");
            return CUT(1, "");
        }
        if (E("us")) return E("tengus") || E("hezrous") ? CUT(1, "") : s;
        if (E("ss") || E(" lens") || seqc(lw, "lens")) return s;
        return CUT(1, "");
    }
    if (E("matzot") || E("ae")) return CUT(1, "");
    return s;
}
#undef E
#undef CUT
#undef LWC

/* ---------------------------------------------------------------- identity */

Key dn_key(Arena *a, const Name *d) {
    return (Key){dn_singular(a, d->base), d->called, d->named, d->buc, d->proof, d->lock, d->eros1, d->eros2, d->spe,
                 d->charges, d->recharged, d->greased, d->poisoned, d->partly_eaten, d->diluted};
}
/* ' containing(?: \d*(?: \w*)?)?$' removed */
static S cont_cut(S s) {
    for (int i = sfind(s, sc(" containing"), 0); i >= 0; i = sfind(s, sc(" containing"), i + 1)) {
        int j = i + 11;
        if (j == s.n) return sub(s, 0, i);
        if (s.p[j] != ' ') continue;
        j = digits(s, j + 1);
        if (j == s.n) return sub(s, 0, i);
        if (s.p[j] != ' ') continue;
        for (j++; j < s.n && IS_WORD[s.p[j]]; j++) ;
        if (j == s.n) return sub(s, 0, i);
    }
    return s;
}
BaseKey dn_base_key(Arena *a, const Name *d) { return (BaseKey){dn_singular(a, cont_cut(d->base)), d->called, d->named}; }
static int opt_eq(S x, S y) { return !x.p == !y.p && seq(x, y); }
int dn_base_key_eq(const BaseKey *x, const BaseKey *y) {
    return seq(x->base, y->base) && opt_eq(x->called, y->called) && opt_eq(x->named, y->named);
}
int dn_key_eq(const Key *x, const Key *y) {
    return seq(x->base, y->base) && opt_eq(x->called, y->called) && opt_eq(x->named, y->named) && opt_eq(x->buc, y->buc)
           && opt_eq(x->proof, y->proof) && opt_eq(x->lock, y->lock) && x->eros1 == y->eros1 && x->eros2 == y->eros2
           && x->spe == y->spe && x->charges == y->charges && x->recharged == y->recharged && x->greased == y->greased
           && x->poisoned == y->poisoned && x->partly_eaten == y->partly_eaten && x->diluted == y->diluted;
}

/* ---------------------------------------------------------------- object table lookups */

static const char *const JAPANESE[][2] = {
    {"wakizashi", "short sword"}, {"ninja-to", "broadsword"}, {"nunchaku", "flail"}, {"naginata", "glaive"},
    {"osaku", "lock pick"}, {"koto", "wooden harp"}, {"shito", "knife"}, {"tanko", "plate mail"}, {"kabuto", "helmet"},
    {"yugake", "leather gloves"}, {"gunyoki", "food ration"}, {"sake", "potion of booze"}};
static S japanese(S b) {
    for (int i = 0; i < LEN(JAPANESE); i++) if (seqc(b, JAPANESE[i][0])) return sc(JAPANESE[i][1]);
    return b;
}
static S after_of(S b) { int k = sfind(b, sc(" of "), 0); return sub(b, k + 4, b.n); }
static int pair_or_set(S b) { return startsc(b, "pair of ") || startsc(b, "set of "); }

const Obj *dn_obj_lookup(Arena *a, S base) {
    S b = japanese(dn_singular(a, base));
    if ((startsc(b, "moist ") || startsc(b, "wet ")) && endsc(b, "towel")) b = sc("towel");
    if (seqc(b, "potion of holy water") || seqc(b, "potion of unholy water")) b = sc("potion of water");
    const Obj *x = dn_by_name(b);
    if (!x) x = dn_by_name(base);
    if (x) return x;
    const Art *art = dn_artifact(b);
    if (!art) art = dn_artifact(base);
    if (art) return dn_by_name(sc(art->base));
    if (pair_or_set(b) && (x = dn_by_name(japanese(after_of(b))))) return x;
    const DescIx *c = find_desc(b);
    return c && c->n == 1 ? &OBJ[DESC_POOL[c->off]] : NULL;
}

int dn_types_for(Arena *a, S base, const Obj **out, int cap) {
    const Obj *x = dn_obj_lookup(a, base);
    if (x) { if (cap) out[0] = x; return 1; }
    S b = dn_singular(a, base);
    if (pair_or_set(b)) b = after_of(b);
    const DescIx *c = find_desc(b);
    if (!c) return 0;
    for (int i = 0; i < c->n && i < cap; i++) out[i] = &OBJ[DESC_POOL[c->off + i]];
    return c->n;
}

/* \bw\b somewhere in b (w starts and ends with a word character) */
static int word_in(S b, const char *w) {
    S nd = sc(w);
    for (int i = sfind(b, nd, 0); i >= 0; i = sfind(b, nd, i + 1))
        if ((!i || !IS_WORD[b.p[i - 1]]) && (i + nd.n == b.n || !IS_WORD[b.p[i + nd.n]])) return 1;
    return 0;
}

int dn_classify(Arena *a, S base) {
    S b = dn_singular(a, base);
    const Obj *x = dn_obj_lookup(a, b);
    if (x) return x->cls;
    const DescIx *c = find_desc(b);
    if (!c && pair_or_set(b)) c = find_desc(after_of(b));
    if (c) {
        int cl = OBJ[DESC_POOL[c->off]].cls, one = 1;
        for (int i = 1; i < c->n; i++) one &= OBJ[DESC_POOL[c->off + i]].cls == cl;
        if (one) return cl;
    }
    if (startsc(b, "T-shirt")) return '[';
    if (startsc(b, "figurine of ")) return '(';
    if (startsc(b, "statue of ")) return '`';
    if (has(b, "glob of ")) return '%';
    static const struct { char cl; const char *w[8]; } CW[] = {
        {'=', {"ring"}}, {'"', {"amulet", "Amulet of Yendor"}}, {'/', {"wand"}}, {'!', {"potion"}}, {'?', {"scroll"}},
        {'+', {"spellbook", "book of the dead", "Book of the Dead"}}, {'%', {"corpse", "egg", "tin"}},
        {'$', {"gold pieces", "gold piece"}}, {'*', {"gem", "stone", "rock", "flint", "luckstone", "loadstone", "touchstone"}}};
    for (int i = 0; i < LEN(CW); i++)
        for (int k = 0; k < 8 && CW[i].w[k]; k++) if (word_in(b, CW[i].w[k])) return CW[i].cl;
    return 0;
}

int dn_nle_otyp(Arena *a, S base) {
    const Obj *x = dn_obj_lookup(a, base);
    return x ? x->nle_otyp : NONE;
}

/* ---------------------------------------------------------------- test dump */

static void kv(Buf *b, const char *k) { if (b->p[b->n - 1] != '{') bs(b, ","); bs(b, "\""); bs(b, k); bs(b, "\":"); }
static void kstr(Buf *b, const char *k, S s) { if (s.p) { kv(b, k); bstr(b, s); } }
static void kint(Buf *b, const char *k, int64_t v) { if (v != NONE) { kv(b, k); bi(b, v); } }
static void kflag(Buf *b, const char *k, int v) { if (v) { kv(b, k); bs(b, "true"); } }
static void opt(Buf *b, S s) { if (s.p) bstr(b, s); else bs(b, "null"); }
static void onum(Buf *b, int64_t v) { bs(b, ","); bin(b, v); }
static void oflag(Buf *b, int v) { bs(b, v ? ",true" : ",null"); }

void dn_dump(Arena *a, S text, Buf *b) {
    Name d;
    dn_parse(a, text, &d);
    bs(b, "{\"parse\":{");
    kint(b, "quan", d.quan); kstr(b, "article", d.article); kflag(b, "quan_vague", d.quan_vague);
    if (d.nsfx) { kv(b, "sfx"); bs(b, "["); for (int i = 0; i < d.nsfx; i++) { if (i) bs(b, ","); bstr(b, d.sfx[i]); } bs(b, "]"); }
    if (d.has_worn) {
        kv(b, "worn"); bs(b, "[");
        for (int i = 0; i < d.nworn; i++) { if (i) bs(b, ","); bstr(b, sc(WORN_NAME[d.worn[i]])); }
        bs(b, "]");
    }
    if (d.nother) {
        kv(b, "other_sfx"); bs(b, "[");
        for (int i = 0; i < d.nother; i++) { if (i) bs(b, ","); bstr(b, d.other_sfx[i]); }
        bs(b, "]");
    }
    kint(b, "recharged", d.recharged); kint(b, "charges", d.charges); kflag(b, "slippery", d.slippery);
    kstr(b, "transit", d.transit); kflag(b, "skin", d.skin); kflag(b, "lit", d.lit); kflag(b, "laid", d.laid);
    kstr(b, "leashed", d.leashed); kstr(b, "price_kind", d.price_kind); kint(b, "price", d.price);
    kint(b, "candles", d.candles); kflag(b, "no_charge", d.no_charge); kint(b, "contains", d.contains);
    kflag(b, "empty", d.empty); kstr(b, "buc", d.buc); kstr(b, "lock", d.lock); kflag(b, "greased", d.greased);
    kflag(b, "poisoned", d.poisoned); kint(b, "eros1", d.eros1); kstr(b, "eros1_word", d.eros1_word);
    kint(b, "eros2", d.eros2); kstr(b, "eros2_word", d.eros2_word); kstr(b, "proof", d.proof); kint(b, "spe", d.spe);
    kflag(b, "partly_used", d.partly_used); kflag(b, "partly_eaten", d.partly_eaten); kflag(b, "diluted", d.diluted);
    kstr(b, "named", d.named); kstr(b, "called", d.called); kstr(b, "base", d.base);
    bs(b, "},\"render\":"); bstr(b, dn_render(a, &d, 1));
    bs(b, ",\"render0\":"); bstr(b, dn_render(a, &d, 0));
    bs(b, ",\"strip\":"); bstr(b, dn_strip_article(text));
    bs(b, ",\"singular\":"); bstr(b, dn_singular(a, d.base));
    bs(b, ",\"plural\":"); bstr(b, dn_plural(a, d.base));
    bs(b, ",\"singular_text\":"); bstr(b, dn_singular(a, text));
    bs(b, ",\"plural_text\":"); bstr(b, dn_plural(a, text));
    Key k = dn_key(a, &d);
    bs(b, ",\"key\":["); bstr(b, k.base); bs(b, ","); opt(b, k.called); bs(b, ","); opt(b, k.named); bs(b, ","); opt(b, k.buc);
    onum(b, k.eros1); onum(b, k.eros2); bs(b, ","); opt(b, k.proof); onum(b, k.spe); oflag(b, k.greased);
    oflag(b, k.poisoned); oflag(b, k.partly_eaten); bs(b, ","); opt(b, k.lock); onum(b, k.charges); onum(b, k.recharged);
    oflag(b, k.diluted);
    BaseKey bk = dn_base_key(a, &d);
    bs(b, "],\"base_key\":["); bstr(b, bk.base); bs(b, ","); opt(b, bk.called); bs(b, ","); opt(b, bk.named);
    const Obj *x = dn_obj_lookup(a, d.base), *ts[64];
    bs(b, "],\"obj\":"); bin(b, x ? x->otyp : NONE);
    int nt = dn_types_for(a, d.base, ts, 64);
    bs(b, ",\"types\":[");
    for (int i = 0; i < nt && i < 64; i++) { if (i) bs(b, ","); bi(b, ts[i]->otyp); }
    int cl = dn_classify(a, d.base);
    char c[2] = {(char)cl, 0};
    bs(b, "],\"cls\":"); if (cl) bstr(b, sc(c)); else bs(b, "null");
    bs(b, ",\"nle\":"); bin(b, dn_nle_otyp(a, d.base));
    bs(b, "}");
}

/* for the test: texts separated by newlines -> one JSON line each; the caller frees the result */
char *dn_dump_lines(const uint8_t *buf, int64_t n, int64_t *len) {
    Buf b = {0};
    Arena a = {0};
    for (int64_t i = 0, s = 0; i <= n; i++)
        if (i == n || buf[i] == '\n') {
            if (i > s || i < n) { dn_dump(&a, (S){buf + s, (int)(i - s)}, &b); bs(&b, "\n"); }
            s = i + 1;
            if (a.head && a.head->next) afree(&a);
        }
    afree(&a);
    *len = b.n;
    return b.p;
}
void dn_free(char *p) { free(p); }

/* complete a row cut at the curses panel width (cursinvt.c:136): a partial '(suffix' and a partial object name are
 * completed when exactly one candidate fits; *sfx_ok = the suffix is known */
S dn_complete_cut(Arena *a, S text, const Name *old, int *sfx_ok) {
    static const char *const SUFFIXES[] = {
        "being worn", "being donned", "being doffed", "embedded in your skin", "on left hand", "on right hand", "weapon in hand",
        "weapon in hands", "wielded", "alternate weapon; not wielded", "wielded in other hand", "in quiver", "in quiver pouch",
        "at the ready", "lit", "chained to you", "tethered weapon in hand", "laid by you", "being worn; slippery"};
    S t = rstrip(text), c[32];
    int n = 0, open = -1;
    *sfx_ok = 1;
    for (int i = t.n - 1; i >= 1 && t.p[i] != ')'; i--)  /* ' \(([^()]*)$' */
        if (t.p[i] == '(') { if (t.p[i - 1] == ' ') open = i; break; }
    if (open > 0) {
        S part = sub(t, open + 1, t.n);
        for (int i = 0; i < LEN(SUFFIXES); i++) if (startsc(sc(SUFFIXES[i]), "") && starts(sc(SUFFIXES[i]), part)) c[n++] = sc(SUFFIXES[i]);
        if (old)
            for (int i = 0; i < old->nsfx; i++) if (starts(old->sfx[i], part)) { c[0] = old->sfx[i]; n = 1; break; }
        t = sub(t, 0, open - 1);
        int all;
        all = n > 1; for (int i = 0; i < n; i++) all &= startsc(c[i], "being ");
        if (all) { c[0] = sc("being worn"); n = 1; }
        all = n > 0; for (int i = 0; i < n; i++) all &= startsc(c[i], "weapon in hand");
        if (all) n = 1;
        all = n > 0; for (int i = 0; i < n; i++) all &= startsc(c[i], "in quiver");
        if (all) n = 1;
        if (n == 1) t = scat3(a, scat(a, t, sc(" (")), c[0], sc(")"));
        else *sfx_ok = 0;
        return t;
    }
    *sfx_ok = 0;
    S cut = cont_cut(t);
    if (cut.n != t.n) return cut;
    Name d;
    dn_parse(a, t, &d);
    if (d.called.n || d.named.n || d.nsfx) return t;
    S b = d.base, sing = dn_singular(a, b), one = {0};
    int lo = 0, hi = LEN(ALL_NAMES);
    while (lo < hi) { int m = (lo + hi) / 2; if (cmpk(b, ALL_NAMES[m]) > 0) lo = m + 1; else hi = m; }
    for (int i = lo; i < LEN(ALL_NAMES) && starts(sc(ALL_NAMES[i]), b); i++) {
        if (seq(sc(ALL_NAMES[i]), b)) return t;
        one = sc(ALL_NAMES[i]); n++;
    }
    lo = 0; hi = LEN(ALL_NAMES);
    while (lo < hi) { int m = (lo + hi) / 2; if (cmpk(sing, ALL_NAMES[m]) > 0) lo = m + 1; else hi = m; }
    if (lo < LEN(ALL_NAMES) && seq(sc(ALL_NAMES[lo]), sing)) return t;
    if (n != 1) return t;
    d.base = d.quan != 1 ? dn_plural(a, one) : one;
    return dn_render(a, &d, 1);
}

/* for the tests (tracker/binding.py): a cut panel row completed, as JSON [text, suffix known] */
const char *ct_complete_cut(const uint8_t *text, int n, int64_t *len) {
    static Arena A;
    static Buf b;
    areset(&A);
    b.n = 0;
    int ok = 0;
    S r = dn_complete_cut(&A, (S){text, n}, NULL, &ok);
    bs(&b, "["); bstr(&b, r); bs(&b, ok ? ",true]" : ",false]");
    *len = b.n;
    return b.p;
}
