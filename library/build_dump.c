/* build_dump DATADIR MANIFEST OUTDIR: build_ckpts.c with the read-back (ph_hero_dump): one start state per manifest line
   (NAME TAB OPTIONS TAB SPECFILE TAB HUMAN_AC), the result line on stdout and OUTDIR/NAME.dump (result line, the items the
   build skipped, then ph_hero_dump). No checkpoint is written. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pufferhack.h"

static ph_obs obs;
static long bl[PH_BLSTATS_SIZE];
static unsigned char msg[PH_MESSAGE_SIZE], strs[PH_INVENTORY_SIZE * PH_INVENTORY_STR_LENGTH], lets[PH_INVENTORY_SIZE];
static char dump[1 << 18], err[1 << 14];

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
build(ph_config *cfg, const char *spec, int *rc)
{
    ph_game *g = ph_start(&obs, cfg);
    err[0] = 0;
    if (!g) {
        snprintf(err, sizeof err, "ph_start failed");
        *rc = -2;
        return NULL;
    }
    *rc = ph_build(g, &obs, spec, err, sizeof err);
    return g;
}

int
main(int argc, char **argv)
{
    char line[4096];
    FILE *mf;

    if (argc < 4)
        return fprintf(stderr, "usage: build_dump DATADIR MANIFEST OUTDIR\n"), 2;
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
        char *spec, path[1024], res[1024];

        if (!name || !opts || !specf || !(spec = slurp(specf)))
            continue;
        ph_config_default(&cfg);
        cfg.data_dir = argv[1];
        cfg.options = opts;
        cfg.seeded = 1;
        cfg.seed_core = strtoul(name + strcspn(name, "0123456789"), NULL, 10) + 1;
        cfg.seed_disp = cfg.seed_core + 7;
        cfg.seeded_clock = 1;
        cfg.clock_seed = cfg.seed_core * 2654435761UL;
        ph_game *g = build(&cfg, spec, &rc);
        if (g && rc == 0 && acs && bl[PH_BL_AC] > atol(acs)) {
            prot = (int) (bl[PH_BL_AC] - atol(acs));
            if (prot > 20)
                prot = 20;
            char *spec2 = malloc(strlen(spec) + 64);
            sprintf(spec2, "%sprotection %d\n", spec, prot);
            ph_end(g);
            g = build(&cfg, spec2, &rc);
            free(spec2);
        }
        int ninv = 0;
        while (ninv < PH_INVENTORY_SIZE && lets[ninv])
            ninv++;
        snprintf(res, sizeof res, "%s\trc=%d\txl=%ld\thp=%ld/%ld\tpw=%ld/%ld\tac=%ld\tdepth=%ld\tinv=%d\tprot=%d", name, rc, bl[PH_BL_XP],
                 bl[PH_BL_HP], bl[PH_BL_HPMAX], bl[PH_BL_ENE], bl[PH_BL_ENEMAX], bl[PH_BL_AC], bl[PH_BL_DEPTH], ninv, prot);
        puts(res);
        fflush(stdout);
        snprintf(path, sizeof path, "%s/%s.dump", argv[3], name);
        FILE *o = fopen(path, "w");
        if (o) {
            fprintf(o, "%s\nerr %s\n", res, err);
            if (g && rc == 0) {
                dump[0] = 0;
                ph_hero_dump(g, dump, sizeof dump);
                fputs(dump, o);
            }
            fclose(o);
        }
        if (g)
            ph_end(g);
        free(spec);
    }
    fclose(mf);
    return 0;
}
