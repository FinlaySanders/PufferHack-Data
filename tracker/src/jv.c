/* jv.h: JSON values */
#include "jv.h"

Jv JNULL = {J_NULL};
static Jv JFALSE_ = {J_FALSE}, JTRUE_ = {J_TRUE};

static Jv *mk(Arena *a, int t) { Jv *v = aalloc(a, sizeof *v); memset(v, 0, sizeof *v); v->t = t; return v; }
Jv *jv_int(Arena *a, int64_t i) { Jv *v = mk(a, J_INT); v->i = i; return v; }
Jv *jv_bool(int b) { return b ? &JTRUE_ : &JFALSE_; }
Jv *jv_str(Arena *a, S s) { Jv *v = mk(a, J_STR); v->s = s.p ? sdup(a, s) : sdup(a, S0); return v; }
Jv *jv_strc(Arena *a, const char *c) { return jv_str(a, sc(c)); }
Jv *jv_arr(Arena *a) { return mk(a, J_ARR); }
Jv *jv_obj(Arena *a) { return mk(a, J_OBJ); }

static void grow(Arena *a, Jv *o) {
    if (o->n < o->cap) return;
    int cap = o->cap ? o->cap * 2 : 4;
    Jv **v = aalloc(a, cap * sizeof *v);
    if (o->n) memcpy(v, o->v, o->n * sizeof *v);
    if (o->t == J_OBJ) {
        S *k = aalloc(a, cap * sizeof *k);
        if (o->n) memcpy(k, o->k, o->n * sizeof *k);
        o->k = k;
    }
    o->v = v; o->cap = cap;
}

Jv *jv_getS(const Jv *o, S k) {
    if (!o || o->t != J_OBJ) return NULL;
    for (int i = 0; i < o->n; i++)
        if (seq(o->k[i], k)) return o->v[i];
    return NULL;
}
Jv *jv_get(const Jv *o, const char *k) { return jv_getS(o, sc(k)); }

void jv_setS(Arena *a, Jv *o, S k, Jv *v) {
    for (int i = 0; i < o->n; i++)
        if (seq(o->k[i], k)) { o->v[i] = v; return; }
    grow(a, o);
    o->k[o->n] = sdup(a, k); o->v[o->n++] = v;
}
void jv_set(Arena *a, Jv *o, const char *k, Jv *v) { jv_setS(a, o, sc(k), v); }

void jv_push(Arena *a, Jv *arr, Jv *v) { grow(a, arr); arr->v[arr->n++] = v; }

Jv *jv_copy(Arena *a, const Jv *v) {
    Jv *c = mk(a, v->t);
    *c = *v;
    c->v = NULL; c->k = NULL; c->n = c->cap = 0;
    for (int i = 0; i < v->n; i++) {
        grow(a, c);
        if (v->t == J_OBJ) c->k[i] = v->k[i];
        c->v[c->n++] = v->v[i];
    }
    return c;
}

int jv_eq(const Jv *x, const Jv *y) {
    if (x == y) return 1;
    if (!x || !y || x->t != y->t) return 0;
    switch (x->t) {
    case J_INT: return x->i == y->i;
    case J_STR: return seq(x->s, y->s);
    case J_ARR:
        if (x->n != y->n) return 0;
        for (int i = 0; i < x->n; i++) if (!jv_eq(x->v[i], y->v[i])) return 0;
        return 1;
    case J_OBJ:
        if (x->n != y->n) return 0;
        for (int i = 0; i < x->n; i++) if (!jv_eq(x->v[i], jv_getS(y, x->k[i]))) return 0;
        return 1;
    }
    return 1;
}

int jv_truth(const Jv *v) {
    if (!v) return 0;
    switch (v->t) {
    case J_NULL: case J_FALSE: return 0;
    case J_TRUE: return 1;
    case J_INT: return v->i != 0;
    case J_STR: return v->s.n != 0;
    default: return v->n != 0;
    }
}
int jv_isint(const Jv *v) { return v && v->t == J_INT; }
int64_t jv_i(const Jv *v, int64_t d) { return v && v->t == J_INT ? v->i : d; }
S jv_s(const Jv *v) { return v && v->t == J_STR ? v->s : (S){NULL, 0}; }

/* ---------------------------------------------------------------- parse */

static int cp437[0x10000];  /* code point -> screen byte + 1, 0 none */

static void cp_init(void) {
    static int done;
    if (done) return;
    done = 1;
    for (int c = 128; c < 256; c++) {
        const uint8_t *u = (const uint8_t *)U8[c];
        if (!u) continue;
        int cp = u[0] < 0xe0 ? ((u[0] & 31) << 6) | (u[1] & 63) : ((u[0] & 15) << 12) | ((u[1] & 63) << 6) | (u[2] & 63);
        if (cp < 0x10000) cp437[cp] = c + 1;
    }
}

/* one parse: the text, a scratch string, the children of the containers being read (each container takes its own
 * exact-size arrays when it closes), and the strings and integers read so far: a value is never changed in place, so
 * each distinct one is stored once */
typedef struct { uint64_t h; S s; Jv *str; } SEnt;
typedef struct { int64_t i; Jv *v; } IEnt;
typedef struct {
    Arena *a;
    const uint8_t *p, *e;
    int bad;
    Buf sb;
    Jv **sv; S *sk; size_t sn, scap;
    SEnt *st; size_t stn, stcap;
    IEnt *it; size_t itn, itcap;
} P;

static uint64_t hbytes(const uint8_t *p, int n) {
    uint64_t h = 1469598103934665603ull;
    for (int i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ull;
    return h | 1;  /* 0 marks an empty slot */
}

static SEnt *sintern(P *q, const uint8_t *p, int n) {
    if (2 * (q->stn + 1) > q->stcap) {
        size_t cap = q->stcap ? q->stcap * 2 : 1024;
        SEnt *t = calloc(cap, sizeof *t);
        for (size_t i = 0; i < q->stcap; i++)
            if (q->st[i].h) { size_t j = q->st[i].h & (cap - 1); while (t[j].h) j = (j + 1) & (cap - 1); t[j] = q->st[i]; }
        free(q->st); q->st = t; q->stcap = cap;
    }
    uint64_t h = hbytes(p, n);
    size_t j = h & (q->stcap - 1);
    while (q->st[j].h) {
        if (q->st[j].h == h && q->st[j].s.n == n && (!n || !memcmp(q->st[j].s.p, p, n))) return &q->st[j];
        j = (j + 1) & (q->stcap - 1);
    }
    q->st[j] = (SEnt){h, sdup(q->a, (S){p, n}), NULL};
    q->stn++;
    return &q->st[j];
}

static Jv *iintern(P *q, int64_t v) {
    if (2 * (q->itn + 1) > q->itcap) {
        size_t cap = q->itcap ? q->itcap * 2 : 1024;
        IEnt *t = calloc(cap, sizeof *t);
        for (size_t i = 0; i < q->itcap; i++)
            if (q->it[i].v) { size_t j = (uint64_t)q->it[i].i * 11400714819323198485ull >> 20 & (cap - 1); while (t[j].v) j = (j + 1) & (cap - 1); t[j] = q->it[i]; }
        free(q->it); q->it = t; q->itcap = cap;
    }
    size_t j = (uint64_t)v * 11400714819323198485ull >> 20 & (q->itcap - 1);
    while (q->it[j].v) {
        if (q->it[j].i == v) return q->it[j].v;
        j = (j + 1) & (q->itcap - 1);
    }
    q->it[j] = (IEnt){v, jv_int(q->a, v)};
    q->itn++;
    return q->it[j].v;
}

static void spush(P *q, S k, Jv *v) {
    if (q->sn == q->scap) {
        q->scap = q->scap ? q->scap * 2 : 1024;
        q->sv = realloc(q->sv, q->scap * sizeof *q->sv);
        q->sk = realloc(q->sk, q->scap * sizeof *q->sk);
    }
    q->sk[q->sn] = k; q->sv[q->sn++] = v;
}

static void close_container(P *q, Jv *o, size_t base) {  /* the children read since base, into o's own arrays */
    int n = (int)(q->sn - base);
    if (n) {
        o->v = aalloc(q->a, n * sizeof *o->v);
        memcpy(o->v, q->sv + base, n * sizeof *o->v);
        if (o->t == J_OBJ) { o->k = aalloc(q->a, n * sizeof *o->k); memcpy(o->k, q->sk + base, n * sizeof *o->k); }
    }
    o->n = o->cap = n;
    q->sn = base;
}

static void ws(P *q) { while (q->p < q->e && (*q->p == ' ' || *q->p == '\n' || *q->p == '\r' || *q->p == '\t')) q->p++; }

static int hex4(P *q) {
    if (q->e - q->p < 4) { q->bad = 1; return 0; }
    int v = 0;
    for (int i = 0; i < 4; i++) {
        int c = *q->p++;
        v = v * 16 + (c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : (q->bad = 1, 0));
    }
    return v;
}

static void put_cp(Buf *b, int cp) {
    if (cp < 128) { char c = (char)cp; bput(b, &c, 1); return; }
    if (cp < 0x10000 && cp437[cp]) { char c = (char)(cp437[cp] - 1); bput(b, &c, 1); return; }
    bput(b, "?", 1);  /* outside CP437: not a screen character */
}

static SEnt *pstr(P *q) {
    Buf b = q->sb;
    b.n = 0;
    q->p++;
    while (q->p < q->e && *q->p != '"') {
        int c = *q->p++;
        if (c == '\\') {
            if (q->p >= q->e) { q->bad = 1; break; }
            int e = *q->p++;
            switch (e) {
            case 'n': put_cp(&b, '\n'); break;
            case 't': put_cp(&b, '\t'); break;
            case 'r': put_cp(&b, '\r'); break;
            case 'b': put_cp(&b, '\b'); break;
            case 'f': put_cp(&b, '\f'); break;
            case 'u': {
                int cp = hex4(q);
                if (cp >= 0xd800 && cp < 0xdc00 && q->e - q->p >= 6 && q->p[0] == '\\' && q->p[1] == 'u') {
                    q->p += 2;
                    int lo = hex4(q);
                    cp = 0x10000 + ((cp - 0xd800) << 10) + (lo - 0xdc00);
                }
                put_cp(&b, cp);
                break;
            }
            default: put_cp(&b, e);
            }
        } else if (c < 0x80) {
            put_cp(&b, c);
        } else {  /* UTF-8 */
            int cp, k = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : 1;
            cp = c & (0x3f >> k);
            for (int i = 0; i < k && q->p < q->e; i++) cp = (cp << 6) | (*q->p++ & 63);
            put_cp(&b, cp);
        }
    }
    if (q->p < q->e) q->p++; else q->bad = 1;
    q->sb = b;
    return sintern(q, (const uint8_t *)b.p, (int)b.n);
}

static Jv *pval(P *q) {
    ws(q);
    if (q->p >= q->e) { q->bad = 1; return &JNULL; }
    int c = *q->p;
    if (c == '{') {
        Jv *o = jv_obj(q->a);
        size_t base = q->sn;
        q->p++; ws(q);
        if (q->p < q->e && *q->p == '}') { q->p++; return o; }
        while (!q->bad) {
            ws(q);
            if (q->p >= q->e || *q->p != '"') { q->bad = 1; break; }
            S k = pstr(q)->s;
            ws(q);
            if (q->p >= q->e || *q->p != ':') { q->bad = 1; break; }
            q->p++;
            Jv *v = pval(q);
            spush(q, k, v);
            ws(q);
            if (q->p < q->e && *q->p == ',') { q->p++; continue; }
            if (q->p < q->e && *q->p == '}') { q->p++; break; }
            q->bad = 1;
        }
        close_container(q, o, base);
        return o;
    }
    if (c == '[') {
        Jv *a = jv_arr(q->a);
        size_t base = q->sn;
        q->p++; ws(q);
        if (q->p < q->e && *q->p == ']') { q->p++; return a; }
        while (!q->bad) {
            Jv *v = pval(q);
            spush(q, S0, v);
            ws(q);
            if (q->p < q->e && *q->p == ',') { q->p++; continue; }
            if (q->p < q->e && *q->p == ']') { q->p++; break; }
            q->bad = 1;
        }
        close_container(q, a, base);
        return a;
    }
    if (c == '"') {
        SEnt *e = pstr(q);
        if (!e->str) { e->str = mk(q->a, J_STR); e->str->s = e->s; }
        return e->str;
    }
    if (c == 't' && q->e - q->p >= 4 && !memcmp(q->p, "true", 4)) { q->p += 4; return jv_bool(1); }
    if (c == 'f' && q->e - q->p >= 5 && !memcmp(q->p, "false", 5)) { q->p += 5; return jv_bool(0); }
    if (c == 'n' && q->e - q->p >= 4 && !memcmp(q->p, "null", 4)) { q->p += 4; return &JNULL; }
    if (c == '-' || (c >= '0' && c <= '9')) {
        int neg = c == '-';
        if (neg) q->p++;
        int64_t v = 0;
        while (q->p < q->e && *q->p >= '0' && *q->p <= '9') v = v * 10 + (*q->p++ - '0');
        if (q->p < q->e && (*q->p == '.' || *q->p == 'e' || *q->p == 'E')) {  /* a float: kept as its integer part */
            while (q->p < q->e && strchr("0123456789.eE+-", *q->p)) q->p++;
        }
        return iintern(q, neg ? -v : v);
    }
    q->bad = 1;
    return &JNULL;
}

Jv *jv_parse(Arena *a, const char *p, int64_t n) {
    cp_init();
    P q = {a, (const uint8_t *)p, (const uint8_t *)p + n, 0};
    Jv *v = pval(&q);
    ws(&q);
    free(q.sb.p); free(q.sv); free(q.sk); free(q.st); free(q.it);
    return q.bad || q.p != q.e ? NULL : v;
}

/* ---------------------------------------------------------------- dump */

static int cp_of(uint8_t c) {
    const uint8_t *u = (const uint8_t *)U8[c];
    return u[0] < 0xe0 ? ((u[0] & 31) << 6) | (u[1] & 63) : ((u[0] & 15) << 12) | ((u[1] & 63) << 6) | (u[2] & 63);
}

static void dstr(Buf *b, S s) {
    bput(b, "\"", 1);
    for (int i = 0; i < s.n; i++) {
        uint8_t c = s.p[i];
        char t[8];
        if (c >= 128) bput(b, t, snprintf(t, sizeof t, "\\u%04x", cp_of(c)));
        else if (c == '"' || c == '\\') { t[0] = '\\'; t[1] = c; bput(b, t, 2); }
        else if (c == '\n') bs(b, "\\n");
        else if (c == '\r') bs(b, "\\r");
        else if (c == '\t') bs(b, "\\t");
        else if (c == '\b') bs(b, "\\b");
        else if (c == '\f') bs(b, "\\f");
        else if (c < 32) bput(b, t, snprintf(t, sizeof t, "\\u%04x", c));
        else bput(b, (char *)&c, 1);
    }
    bput(b, "\"", 1);
}

void jv_dump(Buf *b, const Jv *v) {
    if (!v) { bs(b, "null"); return; }
    switch (v->t) {
    case J_NULL: bs(b, "null"); break;
    case J_FALSE: bs(b, "false"); break;
    case J_TRUE: bs(b, "true"); break;
    case J_INT: bi(b, v->i); break;
    case J_STR: dstr(b, v->s); break;
    case J_ARR:
        bput(b, "[", 1);
        for (int i = 0; i < v->n; i++) { if (i) bput(b, ",", 1); jv_dump(b, v->v[i]); }
        bput(b, "]", 1);
        break;
    case J_OBJ:
        bput(b, "{", 1);
        for (int i = 0; i < v->n; i++) {
            if (i) bput(b, ",", 1);
            dstr(b, v->k[i]); bput(b, ":", 1); jv_dump(b, v->v[i]);
        }
        bput(b, "}", 1);
        break;
    }
}
