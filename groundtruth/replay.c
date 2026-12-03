/* replay KEYLOG DATDIR WORKDIR OUT [INV]: a recorded game (a PufferHack verify/ key log) played again on PufferHack, with its
   ground truth: OUT/nle.ttyrec, the engine's own recording (NLE ttyrec v3, uncompressed), and OUT/truth.txt.gz, the hero's truth
   (nle_hero_dump) the last time in each turn that the game waited for a command: a line 'K KEY TURN POS' (POS: the
   recording's length then) and the dump's lines; 'E DONE VIEWS KEYS' last. Only then is the truth what the screen has told:
   at a --More-- the game is already past the message it has yet to print (a kill is counted before "You kill it!"), and
   at a prompt it is inside a command. A turn that never waited for a command has no truth.
   The recording shows what a player would have seen: the agents answer --More-- with ESC, which stops the turn's remaining
   messages, and the engine's show_stopped setting adds those to the recording without touching the game (each top line with
   its --More-- and a channel 3 record for the dismissal; the turn's last line with neither, standing until the next key).
   INV > 0: an inventory view ('i', every page, then ESC), or every other time the spell menu ('+'), before every INV-th
   key that falls between two commands, as human players look at their pack and spells; a view takes no game time, but should the game part from the logged one the truth is still this
   replay's. groundtruth/corpus.py makes the bundle. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
#include "nletypes.h"
#include "keylog.h"

extern nle_ctx_t *nle_start(nle_obs *, FILE *, nle_settings *);
extern nle_ctx_t *nle_step(nle_ctx_t *, nle_obs *);
extern void nle_end(nle_ctx_t *);
extern int nle_hero_dump(nle_ctx_t *, char *, int);
extern int nle_in_getpos(nle_ctx_t *);

static keylog_t K;
static struct hackdir H;
static nle_settings S;
static nle_obs O;
static long bl[NLE_BLSTATS_SIZE];
static int misc[NLE_MISC_SIZE], prog[NLE_PROGRAM_STATE_SIZE], internal[32];
static unsigned char msg[NLE_MESSAGE_SIZE], ttyc[NLE_TERM_LI * NLE_TERM_CO], cur[2];
static signed char ttycol[NLE_TERM_LI * NLE_TERM_CO];

static char *dump;
static int dcap = 1 << 22, dlen;
static long dkey = -1, dturn = -1, dpos;

static void flush(gzFile t)
{
    if (dkey >= 0) {
        gzprintf(t, "K %ld %ld %ld\n", dkey, dturn, dpos);
        gzwrite(t, dump, dlen);
    }
    dkey = -1;
}

/* between two commands: the last key finished one (a move, a rest or search, closing a prompt) and the next is no count */
static int at_command(int prev, int next)
{
    return strchr("hjklyubnHJKLYUBN.s,<>", prev) && prev && !(next >= '0' && next <= '9') ? 1 : prev == 27 || prev == '\r';
}

static nle_ctx_t *step(nle_ctx_t *c, int key)
{
    O.action = key;
    return nle_step(c, &O);
}

/* the screen holds TEXT */
static int on_screen(const char *text)
{
    char row[NLE_TERM_CO + 1];

    for (int y = 0; y < NLE_TERM_LI; y++) {
        memcpy(row, ttyc + y * NLE_TERM_CO, NLE_TERM_CO);
        row[NLE_TERM_CO] = 0;
        if (strstr(row, text))
            return 1;
    }
    return 0;
}

/* a menu view (the pack, the spells): every page, as a player reads it ("(1 of 3)" ... "(end)"), then dismissed */
static nle_ctx_t *view(nle_ctx_t *c, int key)
{
    c = step(c, key);
    for (int k = 0; k < 12 && !O.done && !on_screen("(end)") && on_screen(" of "); k++)
        c = step(c, ' ');
    if (!O.done)
        c = step(c, 27);
    return c;
}

int main(int argc, char **argv)
{
    if (argc < 5) {
        fprintf(stderr, "usage: replay KEYLOG DATDIR WORKDIR OUT [INV]\n");
        return 2;
    }
    int inv = argc > 5 ? atoi(argv[5]) : 0;
    char p[8192];
    if (keylog_read(argv[1], &K) != 0)
        return fprintf(stderr, "replay: cannot read %s\n", argv[1]), 3;
    snprintf(p, sizeof p, "%s/hack", argv[3]);
    if (hd_init(&H, argv[2], p) != 0 || hd_reset(&H, &K) != 0)
        return fprintf(stderr, "replay: hack directory %s\n", p), 4;
    snprintf(S.hackdir, sizeof S.hackdir, "%s", H.dir);
    if (K.options[0] == '@') {
        snprintf(p, sizeof p, "%s/nhrc", argv[3]);
        FILE *r = fopen(p, "w");
        if (!r)
            return 4;
        for (char *q; (q = strstr(K.rc, "!status_updates"));) /* the status lines drawn, as a player sees them */
            memmove(q, q + 1, strlen(q));
        fputs(K.rc, r);
        fclose(r);
        snprintf(S.options, sizeof S.options, "@%s", p);
    } else {
        for (char *q; (q = strstr(K.options, "!status_updates"));)
            memmove(q, q + 1, strlen(q));
        snprintf(S.options, sizeof S.options, "%s", K.options);
    }
    S.spawn_monsters = K.spawn;
    S.underfoot_glyphs = K.underfoot;
    S.initial_seeds.seeds[0] = K.seed[0];
    S.initial_seeds.seeds[1] = K.seed[1];
    S.initial_seeds.reseed = (char) K.reseed;
    S.initial_seeds.use_init_seeds = K.use_init;
    S.initial_seeds.lgen_seed = K.lgen;
    S.initial_seeds.use_lgen_seed = K.use_lgen;
    S.fix_moon_phase = K.fix_moon;
    S.time_seed = K.time_seed;
    S.time_seed_is_set = K.time_set;
    S.true_glyphs = strcmp(K.trueg, "-") != 0;
    S.version = K.version == 367 ? 367 : 0;
    S.show_stopped = 1;
    O.blstats = bl, O.misc = misc, O.prog_state = prog, O.internal = internal, O.message = msg;
    O.tty_chars = ttyc, O.tty_colors = ttycol, O.tty_cursor = cur;

    snprintf(p, sizeof p, "%s/nle.ttyrec", argv[4]);
    FILE *rec = fopen(p, "wb");
    snprintf(p, sizeof p, "%s/truth.txt.gz", argv[4]);
    gzFile t = gzopen(p, "wb1");
    if (!rec || !t)
        return fprintf(stderr, "replay: cannot write in %s\n", argv[4]), 5;
    dump = malloc(dcap);
    nle_ctx_t *c = nle_start(&O, rec, &S);
    long views = 0;
    for (int i = 0; i < K.nkeys && !O.done; i++) {
        if (inv > 0 && i % inv == inv - 1 && i > 0 && at_command(K.keys[i - 1], K.keys[i]) && !misc[0] && !misc[1] && !misc[2]
            && !nle_in_getpos(c)) {
            c = view(c, views & 1 ? '+' : 'i'); /* the pack, then the spells known, in turn */
            views++;
            if (dkey >= 0 && !O.done) { /* the turn's last screen is now the one after the view */
                dpos = ftell(rec);
                dlen = nle_hero_dump(c, dump, dcap);
                if (dlen >= dcap)
                    dlen = dcap - 1;
            }
        }
        c = step(c, K.keys[i]); /* as logged (a space at --More-- instead of the agent's ESC would page text windows and
                                   desync the log) */
        if (O.done || prog[0]) /* over, or in its end-of-game disclosure */
            break;
        if (misc[0] || misc[1] || misc[2] || nle_in_getpos(c)) /* a prompt, a --More-- or a menu, a position */
            continue;
        if (bl[NLE_BL_TIME] != dturn)
            flush(t);
        dkey = i, dturn = bl[NLE_BL_TIME], dpos = ftell(rec);
        dlen = nle_hero_dump(c, dump, dcap);
        if (dlen >= dcap)
            dlen = dcap - 1;
    }
    flush(t);
    gzprintf(t, "E %d %ld %d\n", O.done, views, K.nkeys);
    nle_end(c);
    fclose(rec);
    gzclose(t);
    return 0;
}
