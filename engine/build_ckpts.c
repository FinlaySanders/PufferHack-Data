/* build_ckpts DATADIR MANIFEST OUTDIR: one PufferHack start state per manifest line (NAME TAB OPTIONS TAB SPECFILE TAB
   HUMAN_AC): a fresh game with those options, ph_build with the spec; when the built AC is above the human's, built again
   with the difference as divine protection; the checkpoint to OUTDIR/NAME.ckpt; one result line per state on stdout.
   BUILD_DUMP=DIR: also the built hero's truth (ph_hero_dump) to DIR/NAME.truth, for scoreboard.py's diff with the real hero. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pufferhack.h"

unsigned long nle_level_digest(void *);
static ph_obs obs;
static long bl[PH_BLSTATS_SIZE];
static unsigned char msg[PH_MESSAGE_SIZE], strs[PH_INVENTORY_SIZE * PH_INVENTORY_STR_LENGTH], lets[PH_INVENTORY_SIZE];

static char *
slurp(const char *path)
{
    FILE *f = fopen(path, "rb");
    long n;
    char *b;

    if (!f)
        return NULL;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    b = malloc(n + 64);
    if (fread(b, 1, n, f) != (size_t) n)
        n = 0;
    b[n] = 0;
    fclose(f);
    return b;
}

static ph_game *
build(ph_config *cfg, const char *spec, char *err, int *rc)
{
    ph_game *g = ph_start(&obs, cfg);
    if (!g) {
        snprintf(err, 256, "ph_start failed");
        *rc = -2;
        return NULL;
    }
    *rc = ph_build(g, &obs, spec, err, 256);
    return g;
}

int
main(int argc, char **argv)
{
    char line[4096], err[256];
    FILE *mf;

    if (argc < 4)
        return fprintf(stderr, "usage: build_ckpts DATADIR MANIFEST OUTDIR\n"), 2;
    obs.blstats = bl;
    obs.message = msg;
    obs.inv_strs = strs;
    obs.inv_letters = lets;
    if (!(mf = fopen(argv[2], "r")))
        return perror(argv[2]), 1;
    while (fgets(line, sizeof line, mf)) {
        char *name = strtok(line, "\t\n"), *opts = strtok(NULL, "\t\n"), *specf = strtok(NULL, "\t\n"), *acs = strtok(NULL, "\t\n");
        ph_config cfg;
        int rc, prot = 0;
        char *spec;

        if (!name || !opts || !specf || !(spec = slurp(specf)))
            continue;
        ph_config_default(&cfg);
        cfg.data_dir = argv[1];
        cfg.options = opts;
        cfg.seeded = 1;
        cfg.seed_core = strtoul(name + strcspn(name, "0123456789"), NULL, 10) + 1;
        cfg.seed_disp = cfg.seed_core + 7;
        cfg.seeded_clock = 1; /* the real clock (birthday, moon phase, night) would make every rebuild a different state */
        cfg.clock_seed = cfg.seed_core * 2654435761UL;
        ph_game *g = build(&cfg, spec, err, &rc);
        if (g && rc == 0 && acs && bl[PH_BL_AC] > atol(acs)) {
            /* the human's AC is lower: divine protection (the tracker sees it exists, not how much) */
            prot = (int) (bl[PH_BL_AC] - atol(acs));
            if (prot > 20)
                prot = 20;
            char *spec2 = malloc(strlen(spec) + 64);
            sprintf(spec2, "%sprotection %d\n", spec, prot);
            ph_end(g);
            g = build(&cfg, spec2, err, &rc);
            free(spec2);
        }
        if (getenv("BUILD_DIGEST")) /* the level as made, for checking that kits on one map share it (stderr: results unchanged) */
            fprintf(stderr, "DIGEST\t%s\t%016lx\n", name, nle_level_digest(g));
        int ninv = 0;
        while (ninv < PH_INVENTORY_SIZE && lets[ninv])
            ninv++;
        printf("%s\trc=%d\txl=%ld\thp=%ld/%ld\tpw=%ld/%ld\tac=%ld\tdepth=%ld\tdnum=%ld\tdlevel=%ld\tinv=%d\tprot=%d\terr=%s\n", name, rc,
               bl[PH_BL_XP], bl[PH_BL_HP], bl[PH_BL_HPMAX], bl[PH_BL_ENE], bl[PH_BL_ENEMAX], bl[PH_BL_AC], bl[PH_BL_DEPTH],
               bl[PH_BL_DNUM], bl[PH_BL_DLEVEL], ninv, prot, err);
        fflush(stdout);
        if (g && rc == 0 && getenv("BUILD_DUMP")) {
            static char *dump;
            static int cap = 1 << 22;
            char path[1024];

            if (!dump)
                dump = malloc(cap);
            int n = ph_hero_dump(g, dump, cap);
            snprintf(path, sizeof path, "%s/%s.truth", getenv("BUILD_DUMP"), name);
            FILE *o = fopen(path, "w");
            if (o) {
                fwrite(dump, 1, n < cap ? n : cap - 1, o);
                fclose(o);
            }
        }
        if (g && rc == 0) {
            size_t len = 0;
            void *ck = ph_ckpt_save(g, &len);
            char path[1024];
            snprintf(path, sizeof path, "%s/%s.ckpt", argv[3], name);
            FILE *o = fopen(path, "wb");
            if (o && ck) {
                fwrite(ck, 1, len, o);
            }
            if (o)
                fclose(o);
            ph_ckpt_free(ck);
        }
        if (g)
            ph_end(g);
        free(spec);
    }
    fclose(mf);
    return 0;
}
