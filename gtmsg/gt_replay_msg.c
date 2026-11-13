#define _GNU_SOURCE
// gt_replay_msg: a copy of gt/gt_replay.c (22:44 version) plus "P attr text" lines after each K line: every WIN_MESSAGE
// putstr made during that key's step (gt_hook.c), logged after the call returns.
// gt_replay KEYLOG HACKSRC WORKDIR: replays a stock-diff key log (common.h format) on the lean engine and writes ground truth.
// Based on stock-diff-20261102/src/fork_replay.c (no probes, no checkpoints).
//   TTYREC_OUT=f  NLE ttyrec v3 (bz2) written by the engine
//   GT_OUT=f      name tables, then per key: K line, C line naming the changed sections, their full text (gt_dump.c), changed V lines
//   GT_TTY=f      raw tty_chars (24x80) after every key, frame -1 first (validation)
//   GT_TTYC=f     raw tty_colors (24x80) after every key, same frames
//   GT_RC_APPEND  extra rc lines after the logged options (3.6 rejects a boolean given twice: edit with py/kl_options.py instead)
//   GT_DIGEST=1   per-key digest lines on stdout (common.h format) to compare runs
//   always: one REACH summary line on stderr
#include "nletypes.h"
#include "common.h"
#include <dlfcn.h>

extern nle_ctx_t *nle_start(nle_obs *, FILE *, nle_settings *);
extern nle_ctx_t *nle_step(nle_ctx_t *, nle_obs *);
extern void nle_end(nle_ctx_t *);
extern void *nle_rng_state(int);
extern unsigned long long sd_dump(FILE *, const void *, unsigned long long *);
extern void sd_bind(void *);
extern int sd_nsections(void);
extern const char *sd_section_name(int);
extern void gt_tables(FILE *);
extern unsigned sd_mask;
extern void gt_hook_install(void);
extern void gt_hook_sink(FILE *);

static unsigned off_u = 12120, off_moves = 72;
static void ctx_offsets(void)
{
    const struct { unsigned off, size; const char *name; } *t = dlsym(RTLD_DEFAULT, "nh_ckpt_field");
    const unsigned *n = dlsym(RTLD_DEFAULT, "nh_ckpt_nfield");
    for (unsigned i = 0; t && n && i < *n; i++) {
        if (!strcmp(t[i].name, "g_u"))
            off_u = t[i].off;
        else if (!strcmp(t[i].name, "g_moves"))
            off_moves = t[i].off;
    }
}

static int menu_shown(const unsigned char *tty) /* a tty menu or text window is up: "(end)" or "(n of m)" (scen9.c) */
{
    for (int r = 0; r < NLE_TERM_LI; r++) {
        const char *l = (const char *) tty + r * NLE_TERM_CO;
        for (int c = 0; c + 5 <= NLE_TERM_CO; c++) {
            if (!memcmp(l + c, "(end)", 5))
                return 1;
            if (l[c] == '(' && c + 7 < NLE_TERM_CO && l[c + 1] >= '1' && l[c + 1] <= '9' && !memcmp(l + c + 2, " of ", 4))
                return 1;
        }
    }
    return 0;
}

static unsigned sec_mask(void)
{
    const char *e = getenv("GT_SECTIONS");
    if (!e)
        e = "u,attr,prop,skill,spell,inv,oc,disco";
    unsigned m = 0;
    for (int i = 0; i < sd_nsections(); i++) {
        const char *nm = sd_section_name(i), *p = e;
        size_t l = strlen(nm);
        while ((p = strstr(p, nm))) {
            if ((p == e || p[-1] == ',') && (p[l] == ',' || !p[l]))
                m |= 1u << i;
            p += l;
        }
    }
    return m;
}

int main(int argc, char **argv)
{
    if (argc < 4) {
        fprintf(stderr, "usage: gt_replay KEYLOG HACKSRC WORKDIR\n");
        return 2;
    }
    static keylog_t k;
    if (keylog_read(argv[1], &k) != 0)
        return 1;
    char hd[4096], rcp[4200];
    snprintf(hd, sizeof hd, "%s/hack", argv[3]);
    make_hackdir(argv[2], hd, &k);
    static nle_settings s;
    memset(&s, 0, sizeof s);
    snprintf(s.hackdir, sizeof s.hackdir, "%s", hd);
    const char *app = getenv("GT_RC_APPEND");
    if (k.options[0] == '@' || app) {
        snprintf(rcp, sizeof rcp, "%s/nhrc", argv[3]);
        FILE *r = fopen(rcp, "w");
        if (k.options[0] == '@')
            fputs(k.rc, r);
        else
            fprintf(r, "OPTIONS=%s\n", k.options);
        if (app)
            fprintf(r, "%s\n", app);
        fclose(r);
        snprintf(s.options, sizeof s.options, "@%s", rcp);
    } else
        snprintf(s.options, sizeof s.options, "%s", k.options);
    s.spawn_monsters = k.spawn;
    s.underfoot_glyphs = k.underfoot;
    s.initial_seeds.seeds[0] = k.seed[0];
    s.initial_seeds.seeds[1] = k.seed[1];
    s.initial_seeds.reseed = (char) k.reseed;
    s.initial_seeds.use_init_seeds = k.use_init;
    s.initial_seeds.lgen_seed = k.lgen;
    s.initial_seeds.use_lgen_seed = k.use_lgen;
    s.fix_moon_phase = k.fix_moon;
    s.time_seed = k.time_seed;
    s.time_seed_is_set = k.time_set;
    if (strcmp(k.trueg, "-"))
        setenv("NLE_TRUE_GLYPHS", k.trueg, 1);
    else
        unsetenv("NLE_TRUE_GLYPHS");

    const char *b = k.bind;
#define ON(i) (b[i] == '1')
#define BUF(on, n) ((on) ? calloc(1, (n)) : NULL)
    FILE *gt = getenv("GT_OUT") ? fopen(getenv("GT_OUT"), "w") : NULL;
    FILE *tt = getenv("GT_TTY") ? fopen(getenv("GT_TTY"), "w") : NULL;
    FILE *ttc = getenv("GT_TTYC") ? fopen(getenv("GT_TTYC"), "w") : NULL;
    FILE *rec = getenv("TTYREC_OUT") ? fopen(getenv("TTYREC_OUT"), "w") : NULL;
    int vis = gt != NULL; /* the visible-state buffers the ground truth reports */
    nle_obs o;
    memset(&o, 0, sizeof o);
    o.glyphs = BUF(ON(0), 21 * 79 * sizeof(short));
    o.chars = BUF(ON(1), 21 * 79);
    o.colors = BUF(ON(2), 21 * 79);
    o.specials = BUF(ON(3), 21 * 79);
    o.blstats = BUF(1, NLE_BLSTATS_SIZE * sizeof(long));
    o.message = BUF(1, NLE_MESSAGE_SIZE);
    o.prog_state = BUF(ON(6), NLE_PROGRAM_STATE_SIZE * sizeof(int));
    o.internal = BUF(ON(7), 32 * sizeof(int));
    o.inv_glyphs = BUF(ON(8) || vis, NLE_INVENTORY_SIZE * sizeof(short));
    o.inv_strs = BUF(ON(9) || vis, NLE_INVENTORY_SIZE * NLE_INVENTORY_STR_LENGTH);
    o.inv_letters = BUF(ON(10) || vis, NLE_INVENTORY_SIZE);
    o.inv_oclasses = BUF(ON(11) || vis, NLE_INVENTORY_SIZE);
    o.tty_chars = BUF(ON(13) || tt || gt, NLE_TERM_LI * NLE_TERM_CO);
    o.tty_colors = BUF(ON(14) || ttc, NLE_TERM_LI * NLE_TERM_CO);
    o.tty_cursor = BUF(ON(15) || vis, 2);
    o.misc = BUF(1, NLE_MISC_SIZE * sizeof(int));
    o.inv_state = BUF(ON(17), NLE_INVENTORY_SIZE * NLE_INV_STATE_FIELDS);
    o.inv_true_glyphs = BUF(ON(18), NLE_INVENTORY_SIZE * sizeof(short));
    ctx_offsets();

    int nsec = sd_nsections();
    unsigned mask = sec_mask();
    static unsigned long long prev[64], cur[64];
    static char pinv[NLE_INVENTORY_SIZE * NLE_INVENTORY_STR_LENGTH + 2 * NLE_INVENTORY_SIZE];
    static long pbl[NLE_BLSTATS_SIZE];
    long maxdepth = 0, maxxl = 0, maxdnum = 0, turn = 0, score = 0;
    char *mem = NULL;
    size_t memn = 0;

    char *pm = NULL;
    size_t pmn = 0;
    FILE *pmf = open_memstream(&pm, &pmn);
    gt_hook_sink(pmf);
    nle_ctx_t *c = nle_start(&o, rec, &s);
    gt_hook_install();
    if (gt)
        gt_tables(gt);
    int dig = getenv("GT_DIGEST") != NULL;
    for (int i = -1; i < k.nkeys && !o.done; i++) {
        if (i >= 0) {
            o.action = k.keys[i];
            c = nle_step(c, &o);
        }
        fflush(pmf);
        if (dig)
            digest(stdout, i, i >= 0 ? k.keys[i] : -1, nle_rng_state(0), nle_rng_state(1), o.done, o.blstats, o.message);
        if (tt)
            fwrite(o.tty_chars, 1, NLE_TERM_LI * NLE_TERM_CO, tt);
        if (ttc)
            fwrite(o.tty_colors, 1, NLE_TERM_LI * NLE_TERM_CO, ttc);
        if (o.done)
            break;
        long *bl = o.blstats;
        if (bl[12] > maxdepth) maxdepth = bl[12];
        if (bl[18] > maxxl) maxxl = bl[18];
        if (bl[23] > maxdnum) maxdnum = bl[23];
        turn = *(long *) ((char *) c->nh + off_moves);
        score = bl[9];
        if (!gt)
            continue;
        fprintf(gt, "K %d %d moves=%ld misc=%d,%d,%d cur=%d,%d menu=%d\n", i, i >= 0 ? k.keys[i] : -1, turn, o.misc[0], o.misc[1],
                o.misc[2], o.tty_cursor[0], o.tty_cursor[1], menu_shown(o.tty_chars));
        if (pmn) {
            fwrite(pm, 1, pmn, gt);
            fseeko(pmf, 0, SEEK_SET);
            fflush(pmf);
        }
        sd_bind(c->nh);
        sd_dump(NULL, NULL, cur);
        unsigned ch = 0;
        for (int j = 0; j < nsec; j++)
            if ((mask >> j & 1) && (cur[j] != prev[j] || i < 0))
                ch |= 1u << j;
        memcpy(prev, cur, sizeof prev);
        if (ch) {
            fprintf(gt, "C");
            for (int j = 0; j < nsec; j++)
                if (ch >> j & 1)
                    fprintf(gt, " %s", sd_section_name(j));
            fputc('\n', gt);
            FILE *m = open_memstream(&mem, &memn);
            sd_mask = ch;
            sd_dump(m, NULL, NULL);
            fclose(m);
            fwrite(mem, 1, memn, gt);
            free(mem);
            mem = NULL;
        }
        if (memcmp(pbl, bl, sizeof pbl) || i < 0) {
            fprintf(gt, "V bl");
            for (int j = 0; j < NLE_BLSTATS_SIZE; j++)
                fprintf(gt, " %ld", bl[j]);
            fputc('\n', gt);
            memcpy(pbl, bl, sizeof pbl);
        }
        if (o.message[0])
            fprintf(gt, "V msg %.*s\n", NLE_MESSAGE_SIZE, (const char *) o.message);
        char ci[sizeof pinv];
        memcpy(ci, o.inv_strs, NLE_INVENTORY_SIZE * NLE_INVENTORY_STR_LENGTH);
        memcpy(ci + NLE_INVENTORY_SIZE * NLE_INVENTORY_STR_LENGTH, o.inv_letters, NLE_INVENTORY_SIZE);
        memcpy(ci + NLE_INVENTORY_SIZE * (NLE_INVENTORY_STR_LENGTH + 1), o.inv_oclasses, NLE_INVENTORY_SIZE);
        if (memcmp(ci, pinv, sizeof pinv) || i < 0) {
            fprintf(gt, "V inv\n");
            for (int j = 0; j < NLE_INVENTORY_SIZE && o.inv_letters[j]; j++)
                fprintf(gt, "V i %c %d %d %.*s\n", o.inv_letters[j], o.inv_oclasses[j], o.inv_glyphs[j], NLE_INVENTORY_STR_LENGTH,
                        (const char *) o.inv_strs + j * NLE_INVENTORY_STR_LENGTH);
            memcpy(pinv, ci, sizeof pinv);
        }
    }
    fprintf(stderr, "REACH %s keys=%d turn=%ld maxdepth=%ld maxxl=%ld maxdnum=%ld score=%ld done=%d\n", argv[1], k.nkeys, turn,
            maxdepth, maxxl, maxdnum, score, o.done);
    if (gt)
        fclose(gt);
    if (tt)
        fclose(tt);
    if (ttc)
        fclose(ttc);
    nle_end(c);
    if (rec)
        fclose(rec);
    return 0;
}
