/* identify_corpus DATADIR OPTIONSFILE TYPES OUT [TRIALS]: what the game says when an item identifies its type on use. For every
   potion, scroll, wand, ring, amulet and spellbook type, TRIALS games (default 12): a fresh hero with the item (and in
   some trials a blindfold on, low hit points or power, a pet beside them, the Fast or See invisible intrinsic, a ring of
   levitation worn), who drinks, reads, zaps (at the pet, at themself or at nothing), puts on or studies it. OUT gets one
   JSON line per trial: the type, the trial's conditions, whether the type was known afterwards (ph_hero_dump's disco
   lines) and every message shown. TYPES: one "OTYP<tab>CLASS<tab>NAME" line per type to try (build_identify.py writes it
   from nethack/objdata.json). build_identify.py then turns the corpus into the tracker's rules: a message that only ever
   appears when one type becomes known names that type. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pufferhack.h"

static ph_obs obs;
static long bl[PH_BLSTATS_SIZE];
static unsigned char msg[PH_MESSAGE_SIZE], strs[PH_INVENTORY_SIZE * PH_INVENTORY_STR_LENGTH], lets[PH_INVENTORY_SIZE];
static unsigned char sd[PH_ROWS * PH_COLS * PH_SCREEN_DESCRIPTION_LENGTH];
static int misc[PH_MISC_SIZE];
static short glyphs[PH_ROWS * PH_COLS];
static char dump[1 << 20];
static char msgs[64][PH_MESSAGE_SIZE];
static int nmsg;

static void note_msg(void)
{
    if (msg[0] && nmsg < 64 && (nmsg == 0 || strcmp(msgs[nmsg - 1], (char *) msg)))
        snprintf(msgs[nmsg++], sizeof msgs[0], "%s", (char *) msg);
}

static ph_game *step(ph_game *g, int key)
{
    obs.action = key;
    g = ph_step(g, &obs);
    note_msg();
    return g;
}

/* every --More-- continued, every question declined, until a command prompt (or the game's end) */
static ph_game *settle(ph_game *g)
{
    for (int i = 0; g && i < 40 && !obs.done; i++) {
        if (misc[2]) g = step(g, '\r');
        else if (misc[0] || misc[1]) g = step(g, 27);
        else if (ph_in_getpos(g)) g = step(g, 27);
        else break;
    }
    return g;
}

static int known(ph_game *g, int otyp)
{
    char want[32];
    int n = ph_hero_dump(g, dump, sizeof dump);
    if (n >= (int) sizeof dump) n = sizeof dump - 1;
    dump[n] = 0;
    snprintf(want, sizeof want, "\ndisco %d ", otyp);
    return strstr(dump, want) != NULL || !strncmp(dump, want + 1, strlen(want) - 1);
}

/* the direction key toward the pet when one is in line within 8 squares, else 0 */
static int pet_dir(void)
{
    int hx = (int) bl[PH_BL_X], hy = (int) bl[PH_BL_Y];
    static const char keys[3][3] = { { 'y', 'k', 'u' }, { 'h', 0, 'l' }, { 'b', 'j', 'n' } };
    for (int y = 0; y < PH_ROWS; y++)
        for (int x = 0; x < PH_COLS; x++) {
            const char *d = (const char *) sd + (y * PH_COLS + x) * PH_SCREEN_DESCRIPTION_LENGTH;
            if (strncmp(d, "tame ", 5))
                continue;
            int dx = x + 1 - hx, dy = y - hy; /* screen column x is map x - 1 */
            if (!dx && !dy) continue;
            if (dx && dy && abs(dx) != abs(dy)) continue;
            if (abs(dx) > 8 || abs(dy) > 8) continue;
            return keys[(dy > 0) - (dy < 0) + 1][(dx > 0) - (dx < 0) + 1];
        }
    return 0;
}

static void json_str(FILE *f, const char *s)
{
    fputc('"', f);
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') fputc('\\', f);
        if ((unsigned char) *s < 32) fputc(' ', f);
        else fputc(*s, f);
    }
    fputc('"', f);
}

int main(int argc, char **argv)
{
    if (argc < 5) {
        fprintf(stderr, "usage: identify_corpus DATADIR OPTIONSFILE TYPES OUT [TRIALS]\n");
        return 2;
    }
    int trials = argc > 5 ? atoi(argv[5]) : 12;
    FILE *types = fopen(argv[3], "r"), *out = fopen(argv[4], "w");
    if (!types || !out) return perror(types ? argv[4] : argv[3]), 1;
    obs.blstats = bl, obs.message = msg, obs.inv_strs = strs, obs.inv_letters = lets, obs.misc = misc;
    obs.screen_descriptions = sd, obs.glyphs = glyphs;
    /* the object table: name, class and otyp from a game's own dump of the classes */
    ph_config cfg;
    ph_config_default(&cfg);
    cfg.data_dir = argv[1];
    cfg.options_file = argv[2];
    cfg.seeded = 1;
    int ntypes = 0;
    char tline[512];
    while (fgets(tline, sizeof tline, types)) {
        int otyp = atoi(tline);
        char *cls = strchr(tline, '\t'), *name = cls ? strchr(cls + 1, '\t') : NULL;
        if (!cls || !name) continue;
        cls++; name++;
        name[strcspn(name, "\n")] = 0;
        ntypes++;
        for (int t = 0; t < trials; t++) {
            cfg.seed_core = 1000003UL * otyp + 17UL * t + 1, cfg.seed_disp = cfg.seed_core + 7;
            cfg.seeded_clock = 1, cfg.clock_seed = cfg.seed_core * 2654435761UL;
            ph_game *g = ph_start(&obs, &cfg);
            for (int i = 0; g && i < 20 && misc[2] && !obs.done; i++) g = step(g, '\r');
            if (!g) continue;
            char spec[2048], err[256];
            const char *cond = "";
            int pet = (t % 3) != 2;
            snprintf(spec, sizeof spec, "skipbad\n%s\nxl 8\nitem unid let=x %s%s\n", pet ? "pet keep\nkeep" : "keep", name,
                     cls[0] == '/' ? " (0:8)" : "");
            switch (t % 6) {
            case 1: strcat(spec, "item worn let=b blindfold\n"); cond = "blind"; break;
            case 2: strcat(spec, "hp 3 60\npw 2 40\n"); cond = "hurt"; break;
            case 3: strcat(spec, "intrinsic fast\nintrinsic see_invis\nintrinsic invis\n"); cond = "fast,see_invis,invis"; break;
            case 4: strcat(spec, "item lring let=r ring of levitation\n"); cond = "levitating"; break;
            case 5: strcat(spec, "hp 40 60\nintrinsic telepat\n"); cond = "telepathic"; break;
            default: cond = "plain"; break;
            }
            if (ph_build(g, &obs, spec, err, sizeof err) != 0) { ph_end(g); continue; }
            g = settle(g);
            nmsg = 0;
            int before = known(g, otyp), dir = 0;
            static char dump0[1 << 20];
            memcpy(dump0, dump, sizeof dump0); /* the dump known() made: the types known before */
            const char *how = "";
            switch (cls[0]) {
            case '!': g = step(g, 'q'); g = step(g, 'x'); how = "quaff"; break;
            case '?': case '+': g = step(g, 'r'); g = step(g, 'x'); how = cls[0] == '?' ? "read" : "study"; break;
            case '=': case '"': g = step(g, 'P'); g = step(g, 'x'); if (misc[0]) g = step(g, 'r'); how = "put on"; break;
            case '/':
                dir = (t % 3 == 0) ? pet_dir() : 0;
                g = step(g, 'z'); g = step(g, 'x');
                if (misc[0] || misc[1] || ph_in_getpos(g) || 1) {
                    int k = dir ? dir : (t % 3 == 1 ? '.' : 'l');
                    g = step(g, k);
                    how = dir ? "zap at pet" : k == '.' ? "zap self" : "zap away";
                }
                break;
            }
            for (int i = 0; g && i < 60 && !obs.done; i++) { /* a study takes turns; the questions along the way declined */
                if (misc[2]) g = step(g, '\r');
                else if (misc[0]) g = step(g, cls[0] == '+' ? 'y' : 27);
                else if (misc[1] || ph_in_getpos(g)) g = step(g, 27);
                else if (cls[0] == '+' && i < 40) g = step(g, 's'); /* search while the study runs */
                else break;
            }
            if (g && !obs.done) { /* a text window (enlightenment) waits for a key the flags do not show; ESC at a command prompt is free */
                g = step(g, 27);
                g = settle(g);
            }
            int after = g && !obs.done ? known(g, otyp) : -1;
            fprintf(out, "{\"otyp\":%d,\"name\":", otyp); json_str(out, name);
            char clss[2] = { cls[0], 0 };
            fprintf(out, ",\"cls\":"); json_str(out, clss);
            fprintf(out, ",\"trial\":%d,\"cond\":\"%s\",\"how\":\"%s\",\"pet\":%d,\"known_before\":%d,\"known_after\":%d,\"messages\":[",
                    t, cond, how, pet, before, after);
            for (int i = 0; i < nmsg; i++) { if (i) fputc(',', out); json_str(out, msgs[i]); }
            fprintf(out, "],\"hero\":"); /* the hero line and the types known after, for checking a rule's trials */
            char *hl = strstr(dump, "hero ");
            if (hl && (hl == dump || hl[-1] == '\n')) { char hb[128]; snprintf(hb, sizeof hb, "%.*s", (int) strcspn(hl, "\n"), hl); json_str(out, hb); }
            else fputs("\"\"", out);
            for (int which = 0; which < 2; which++) {
                char *src = which ? dump : dump0;
                int first = 1;
                fprintf(out, which ? ",\"known\":[" : ",\"known0\":[");
                for (char *dl = src; (dl = strstr(dl, "disco ")) != NULL; dl++)
                    if (dl == src || dl[-1] == '\n') { char db[128]; snprintf(db, sizeof db, "%.*s", (int) strcspn(dl, "\n"), dl); if (!first) fputc(',', out); json_str(out, db); first = 0; }
                fputc(']', out);
            }
            fprintf(out, "}\n");
            if (g) ph_end(g);
        }
    }
    fclose(out);
    fprintf(stderr, "%d types x %d trials\n", ntypes, trials);
    return 0;
}
