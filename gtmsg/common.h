// common.h: key-log parsing and the per-key digest both replayers print
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>

typedef struct {
    unsigned long seed[2], lgen, time_seed;
    int reseed, use_init, use_lgen, fix_moon, time_set, spawn, underfoot;
    char bind[32], trueg[64], options[32768], rc[65536], record[65536];
    int nkeys, *keys;
} keylog_t;

static int keylog_read(const char *path, keylog_t *k)
{
    FILE *f = fopen(path, "r");
    if (!f)
        return -1;
    memset(k, 0, sizeof *k);
    char line[40000];
    int cap = 0, in_keys = 0;
    while (fgets(line, sizeof line, f)) {
        if (in_keys) {
            if (line[0] == 'E')
                break;
            if (k->nkeys == cap)
                cap = cap ? cap * 2 : 4096, k->keys = realloc(k->keys, cap * sizeof(int));
            k->keys[k->nkeys++] = atoi(line);
            continue;
        }
        switch (line[0]) {
        case 'S': sscanf(line, "S %lx %lx %d %d %lx %d", &k->seed[0], &k->seed[1], &k->reseed, &k->use_init, &k->lgen, &k->use_lgen); break;
        case 'T': sscanf(line, "T %d %lx %d", &k->fix_moon, &k->time_seed, &k->time_set); break;
        case 'M': sscanf(line, "M %d %d", &k->spawn, &k->underfoot); break;
        case 'B': sscanf(line, "B %31s", k->bind); break;
        case 'G': sscanf(line, "G %63s", k->trueg); break;
        case 'O': line[strcspn(line, "\n")] = 0; snprintf(k->options, sizeof k->options, "%s", line + 2); break;
        case 'R': strncat(k->rc, line + 2, sizeof k->rc - strlen(k->rc) - 1); break;
        case 'Q': strncat(k->record, line + 2, sizeof k->record - strlen(k->record) - 1); break;
        case 'K': in_keys = 1; break;
        }
    }
    fclose(f);
    return 0;
}

/* a fresh hackdir: every file of src symlinked except the writable ones, record restored from the log */
static void make_hackdir(const char *src, const char *dst, const keylog_t *k)
{
    char cmd[9000];
    snprintf(cmd, sizeof cmd, "rm -rf '%s' && mkdir -p '%s/save' && for f in '%s'/*; do b=$(basename \"$f\"); case $b in record|perm|logfile|xlogfile|save) ;; *) ln -s \"$f\" '%s'/\"$b\";; esac; done && touch '%s/perm' '%s/logfile' '%s/xlogfile'", dst, dst, src, dst, dst, dst, dst);
    if (system(cmd) != 0)
        fprintf(stderr, "hackdir setup failed: %s\n", dst);
    char rp[4200];
    snprintf(rp, sizeof rp, "%s/record", dst);
    FILE *r = fopen(rp, "w");
    if (r)
        fputs(k->record, r), fclose(r);
}

static unsigned long fnv(const void *p, size_t n)
{
    const unsigned char *b = p;
    unsigned long h = 1469598103934665603UL;
    for (size_t i = 0; i < n; i++)
        h = (h ^ b[i]) * 1099511628211UL;
    return h;
}

/* one line per key: index, key, core and display RNG (position + state hash), done, blstats, message */
static void digest(FILE *out, int i, int key, const void *core, const void *disp, int done, const long *bl, const unsigned char *msg)
{
    unsigned cn = core ? *(const unsigned *) core : 0, dn = disp ? *(const unsigned *) disp : 0;
    fprintf(out, "%d %d C %u %016lx D %u %016lx done %d bl", i, key, cn, core ? fnv(core, 4128) : 0, dn, disp ? fnv(disp, 4128) : 0, done);
    for (int j = 0; j < 27; j++)
        fprintf(out, " %ld", bl ? bl[j] : 0);
    char m[257];
    memcpy(m, msg ? (const char *) msg : "", 256);
    m[256] = 0;
    for (char *c = m; *c; c++)
        if (*c == '\n')
            *c = ' ';
    fprintf(out, " | %s\n", m);
}

/* full-state mode (STATE_OUT=file): per key, the snapshot's section hashes (state_dump.c) and a hash of every bound
   observation buffer; STATE_FULL=k also writes the whole snapshot at key k to STATE_FULL_OUT */
struct obsv {
    const char *name;
    const void *p;
    size_t n;
};

typedef unsigned long long (*sd_dump_fn)(FILE *, const void *, unsigned long long *);

static void state_write(FILE *f, int i, sd_dump_fn dump, const void *st, int nsec, const struct obsv *ov, int nov)
{
    unsigned long long sec[64];
    unsigned long long tot = dump(NULL, st, sec);
    fprintf(f, "%d T %08x S", i, (unsigned) (tot ^ (tot >> 32)));
    for (int j = 0; j < nsec; j++)
        fprintf(f, " %08x", (unsigned) (sec[j] ^ (sec[j] >> 32)));
    fprintf(f, " O");
    for (int j = 0; j < nov; j++)
        if (ov[j].p)
            fprintf(f, " %s=%08lx", ov[j].name, fnv(ov[j].p, ov[j].n) & 0xffffffffUL);
    fputc('\n', f);
    const char *fk = getenv("STATE_FULL");
    if (fk && atoi(fk) == i && getenv("STATE_FULL_OUT")) {
        FILE *full = fopen(getenv("STATE_FULL_OUT"), "w");
        if (full) {
            dump(full, st, sec);
            for (int j = 0; j < nov; j++)
                if (ov[j].p) {
                    for (size_t r = 0; r * 79 < ov[j].n; r++) {
                        fprintf(full, "obs %s %zu ", ov[j].name, r);
                        for (size_t q = r * 79; q < ov[j].n && q < r * 79 + 79; q++)
                            fprintf(full, "%02x", ((const unsigned char *) ov[j].p)[q]);
                        fputc('\n', full);
                    }
                }
            fclose(full);
        }
    }
}
