// scen9 OUTDIR SEEDBASE GAMES MAXKEYS RCFILE [FIRST]: late-game ground-truth scenarios for the frame-to-state tracker.
// Wizard mode is used for setup only (experience level, a wished late-game kit, level teleports, placed monsters and
// terrain); the events after it are ordinary play: putting the kit on, eating intrinsic corpses, quaffing and reading
// unknown potions and scrolls, engrave-testing unknown wands, theft, holy/unholy water, altars, polymorph, charging,
// item destruction and erosion, prayer, thrones, fountains, spellbooks, bags. SCEN_KIT=file (py/dumplog_kit.py) replaces
// the random kit with a human one: the dumplog's inventory wished in order, its experience level, and its worn and wielded
// items put on in the file's order. Key logs in the stock-diff format
// (stock-diff-20261102/src/common.h); OUTDIR/<name>.plan lists "key plan wiz" per key (wiz=1: a wizard-mode command
// or its prompt answers, never seen in human games). Prompts are answered from the prompt text (misc flags) and menus
// from the tty screen. The first SCEN_REVIVE deaths (default 2) are wizard-mode revivals ("Die?" answered n, marked wiz=1
// in the plan); the next one ends the game.
// A survival layer at the command prompt: pray at low HP (at most once per 1000 turns), else engrave Elbereth in the dust,
// and attack an adjacent non-pet monster (glyphs) before walking or waiting; peacefuls are not attacked.
// Derived from stock-diff-20261102/src/scen3.c.
#include "nletypes.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern nle_ctx_t *nle_start(nle_obs *, FILE *, nle_settings *);
extern nle_ctx_t *nle_step(nle_ctx_t *, nle_obs *);
extern void nle_end(nle_ctx_t *);

static unsigned long long rs;
static unsigned rnd32(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (unsigned) (rs >> 11); }
static int pick(int n) { return (int) (rnd32() % (unsigned) n); }
#define CTRL(c) ((c) & 0x1f)
#define ESC 27
#define ONE(a) (a)[pick((int) (sizeof(a) / sizeof *(a)))]
#define N(a) ((int) (sizeof(a) / sizeof *(a)))

/* the kit: item classes the driver needs to know to put things on */
enum { K_ARM, K_RING, K_AMUL, K_WEP, K_WAND, K_TOOL, K_FOOD, K_MISC };
typedef struct { const char *name; int cls; } kitem_t;
static const kitem_t kit_items[] = {
    { "gray dragon scale mail", K_ARM }, { "silver dragon scale mail", K_ARM }, { "elven mithril-coat", K_ARM },
    { "dwarvish mithril-coat", K_ARM }, { "crystal plate mail", K_ARM }, { "banded mail", K_ARM },
    { "speed boots", K_ARM }, { "jumping boots", K_ARM }, { "water walking boots", K_ARM }, { "levitation boots", K_ARM },
    { "cloak of magic resistance", K_ARM }, { "cloak of protection", K_ARM }, { "oilskin cloak", K_ARM },
    { "cloak of displacement", K_ARM }, { "elven cloak", K_ARM }, { "helm of brilliance", K_ARM },
    { "helm of telepathy", K_ARM }, { "dwarvish iron helm", K_ARM }, { "gauntlets of power", K_ARM },
    { "gauntlets of dexterity", K_ARM }, { "shield of reflection", K_ARM }, { "small shield", K_ARM },
    { "ring of free action", K_RING }, { "ring of conflict", K_RING }, { "ring of levitation", K_RING },
    { "ring of regeneration", K_RING }, { "ring of slow digestion", K_RING }, { "ring of see invisible", K_RING },
    { "ring of poison resistance", K_RING }, { "ring of fire resistance", K_RING }, { "ring of teleport control", K_RING },
    { "ring of polymorph control", K_RING }, { "ring of protection", K_RING }, { "ring of increase damage", K_RING },
    { "ring of teleportation", K_RING }, { "ring of hunger", K_RING }, { "ring of aggravate monster", K_RING },
    { "amulet of life saving", K_AMUL }, { "amulet of reflection", K_AMUL }, { "amulet of ESP", K_AMUL },
    { "amulet of unchanging", K_AMUL }, { "amulet versus poison", K_AMUL }, { "amulet of magical breathing", K_AMUL },
    { "amulet of restful sleep", K_AMUL },
    { "Excalibur", K_WEP }, { "Grayswandir", K_WEP }, { "Magicbane", K_WEP }, { "Mjollnir", K_WEP },
    { "Stormbringer", K_WEP }, { "Frost Brand", K_WEP }, { "Fire Brand", K_WEP }, { "Snickersnee", K_WEP },
    { "silver saber", K_WEP }, { "long sword", K_WEP }, { "katana", K_WEP }, { "dwarvish mattock", K_WEP },
    { "elven dagger", K_WEP }, { "war hammer", K_WEP },
    { "wand of digging", K_WAND }, { "wand of teleportation", K_WAND }, { "wand of sleep", K_WAND },
    { "wand of death", K_WAND }, { "wand of cold", K_WAND }, { "wand of fire", K_WAND }, { "wand of lightning", K_WAND },
    { "wand of striking", K_WAND }, { "wand of create monster", K_WAND }, { "wand of polymorph", K_WAND },
    { "wand of cancellation", K_WAND }, { "wand of make invisible", K_WAND }, { "wand of magic missile", K_WAND },
    { "wand of wishing", K_WAND },
    { "bag of holding", K_TOOL }, { "unicorn horn", K_TOOL }, { "magic marker", K_TOOL }, { "magic lamp", K_TOOL },
    { "skeleton key", K_TOOL }, { "blindfold", K_TOOL }, { "towel", K_TOOL }, { "stethoscope", K_TOOL },
    { "pick-axe", K_TOOL }, { "tinning kit", K_TOOL }, { "luckstone", K_MISC },
    { "food ration", K_FOOD }, { "lembas wafer", K_FOOD }, { "lizard corpse", K_FOOD }, { "sprig of wolfsbane", K_FOOD },
    { "potion", K_MISC }, { "scroll", K_MISC }, { "ring", K_RING }, { "wand", K_WAND }, { "amulet", K_AMUL },
    { "spellbook", K_MISC }, { "gem", K_MISC }, { "potion of full healing", K_MISC }, { "scroll of enchant armor", K_MISC },
    { "scroll of remove curse", K_MISC }, { "scroll of genocide", K_MISC }, { "scroll of identify", K_MISC },
};
static const char *corpses[] = { "floating eye corpse", "fire ant corpse", "red mold corpse", "winter wolf cub corpse",
                                 "killer bee corpse", "scorpion corpse", "electric eel corpse", "blue jelly corpse",
                                 "tengu corpse", "wood nymph corpse", "wraith corpse", "newt corpse", "giant corpse",
                                 "quantum mechanic corpse", "lizard corpse", "lichen corpse", "yellow light corpse",
                                 "black light corpse", "violet fungus corpse", "homunculus corpse", "leprechaun corpse",
                                 "werewolf corpse", "green slime corpse", "acid blob corpse", "dingo corpse" };
static const char *potions[] = { "potion", "potion", "potion", "potion of gain level", "blessed potion of gain ability",
                                 "potion of see invisible", "potion of speed", "potion of sleeping", "potion of confusion",
                                 "potion of hallucination", "potion of blindness", "potion of sickness", "potion of booze",
                                 "cursed potion of gain level", "potion of enlightenment", "potion of extra healing",
                                 "potion of restore ability", "potion of levitation", "potion of invisibility",
                                 "potion of monster detection", "potion of object detection", "potion of polymorph" };
static const char *scrolls[] = { "scroll", "scroll", "scroll", "scroll of identify", "blessed scroll of identify",
                                 "scroll of enchant armor", "scroll of enchant weapon", "scroll of remove curse",
                                 "cursed scroll of remove curse", "scroll of destroy armor", "scroll of fire",
                                 "scroll of teleportation", "scroll of gold detection", "scroll of light",
                                 "scroll of magic mapping", "scroll of amnesia", "scroll of create monster",
                                 "scroll of punishment", "scroll of confuse monster", "scroll of scare monster",
                                 "cursed scroll of teleportation", "scroll of taming", "scroll of food detection" };
static const char *thieves[] = { "water nymph", "wood nymph", "mountain nymph", "leprechaun" };
static const char *elementals[] = { "fire ant", "winter wolf cub", "energy vortex", "shocking sphere", "freezing sphere",
                                    "flaming sphere", "hell hound pup", "fire elemental", "ice vortex", "steam vortex" };
static const char *eroders[] = { "rust monster", "gray ooze", "acid blob", "brown pudding", "disenchanter" };
static const char *walkers[] = { "soldier ant", "troll", "owlbear", "dwarf lord", "gnome king", "Uruk-hai", "wolf",
                                 "vampire bat", "ettin zombie", "giant beetle", "cockatrice", "chickatrice", "wraith",
                                 "lich", "vampire", "werewolf", "black unicorn", "gray unicorn", "white unicorn",
                                 "gnome lord", "hill orc", "imp", "quasit", "succubus", "incubus" };
static const char *polyforms[] = { "master mind flayer", "vampire lord", "xorn", "black dragon", "silver dragon",
                                   "gray dragon", "golden naga", "arch-lich", "minotaur", "purple worm", "titan",
                                   "energy vortex", "soldier ant", "hill giant", "wood nymph", "newt" };

/* plan actions */
enum { A_KEYS, A_WISH, A_MAKE, A_USE, A_USEKIT, A_WALK, A_WAIT, A_LEVEL, A_XL, A_FIGHT, A_PUTON, A_DIP, A_STRIP };
typedef struct { int kind, n, cls; const char *text, *name; } act_t;
static act_t plan[128];
static int nplan, at;
static const char *plan_name = "setup";
static const char *label; /* the survival layer's own label for its keys and their prompts */
static long last_pray, last_elb, fight_turn;
static int revived, max_revive = 2;
static int fight_n;
static int prayed;
static void add(int kind, int n, const char *text) { if (nplan < 128) plan[nplan++] = (act_t) { kind, n, 0, text, 0 }; }
static void addk(int kind, int n, int cls, const char *text) { if (nplan < 128) plan[nplan++] = (act_t) { kind, n, cls, text, 0 }; }

typedef struct { char let; int cls; const char *name; int seq; char act, hand; } held_t;
static held_t kit[96];
static int nkit;

/* SCEN_KIT: a human kit (py/dumplog_kit.py) */
typedef struct { int seq; char act, hand; char text[120]; } kline_t;
static kline_t hk[80];
static int nhk, hk_xl, hk_level, hk_on;
static void load_kit(const char *path)
{
    FILE *f = fopen(path, "r");
    char line[256];
    if (!f)
        return;
    while (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\n")] = 0;
        if (!strncmp(line, "XL ", 3))
            hk_xl = atoi(line + 3);
        else if (!strncmp(line, "LEVEL ", 6))
            hk_level = atoi(line + 6);
        else if (line[0] == 'I' && nhk < 80) {
            kline_t *k = &hk[nhk];
            char a, h;
            int n = 0;
            if (sscanf(line, "I %d %c %c %n", &k->seq, &a, &h, &n) == 3 && n) {
                k->act = a, k->hand = h == '-' ? 0 : h;
                snprintf(k->text, sizeof k->text, "%s", line + n);
                nhk++;
            }
        }
    }
    fclose(f);
    hk_on = nhk > 0;
}

/* answers for the prompts the current command will raise */
static struct {
    char lets[4]; /* getobj answers, in order */
    int nlet;
    char dir, hand;
    int firstlet; /* answer getobj with the prompt's first candidate letter */
    const char *text; /* the next text prompt */
    int yes;          /* answer y to a yes/no prompt */
    const char *menu; /* menu row to pick (else the first selectable row) */
    int wiz;
} ctx;
static char lastlet;

static void ctx_clear(void) { memset(&ctx, 0, sizeof ctx); }
static char kit_pick(int cls)
{
    int c[96], n = 0;
    for (int i = 0; i < nkit; i++)
        if (kit[i].let && (cls < 0 || kit[i].cls == cls))
            c[n++] = i;
    return n ? kit[c[pick(n)]].let : 0;
}

static char mbuf[8][96];
static int mb;
static const char *mod(const char *name, int cls) /* BUC, enchantment, erosion: the way a human types a wish */
{
    char *b = mbuf[mb++ & 7];
    const char *buc = ONE(((const char *[]) { "blessed ", "blessed ", "uncursed ", "uncursed ", "cursed ", "" }));
    const char *ero = pick(5) ? "" : ONE(((const char *[]) { "rusty ", "very corroded ", "burnt ", "rustproof ", "fixed ", "greased " }));
    char sp[8] = "";
    if (cls == K_ARM || cls == K_WEP)
        snprintf(sp, sizeof sp, "%+d ", pick(6) - 1);
    snprintf(b, 96, "%s%s%s%s", buc, ero, sp, name);
    return b;
}

static int lvl_cap = 50; /* level teleports stay within reach of the hero's experience level */
static void new_plan(int first)
{
    nplan = at = 0;
    if (first && hk_on) { /* a human kit: its experience level, its items in order, put on as it was worn, deep level */
        plan_name = "setup_kit";
        addk(A_XL, hk_xl > 0 ? hk_xl : 14, 0, 0);
        lvl_cap = 2 * plan[0].n + 10 < 50 ? 2 * plan[0].n + 10 : 50;
        for (int i = 0; i < nhk; i++)
            plan[nplan++] = (act_t) { A_WISH, 1 + i, K_MISC, hk[i].text, 0 };
        add(A_STRIP, 6, 0); /* the starting armor off first, so the kit's suit and cloak can go on */
        addk(A_PUTON, 0, 0, 0);
        addk(A_LEVEL, hk_level > 0 && hk_level <= lvl_cap ? hk_level : 3 + pick(lvl_cap - 2), 0, 0);
        return;
    }
    if (first) { /* a late-game hero: experience level, kit, put on, deep level */
        plan_name = "setup";
        addk(A_XL, 8 + pick(8), 0, 0);
        int nw = 8 + pick(10);
        for (int i = 0; i < nw && nplan < 26; i++) {
            const kitem_t *k = &ONE(kit_items);
            addk(A_WISH, 0, k->cls, k->name);
        }
        addk(A_PUTON, 0, 0, 0);
        lvl_cap = plan[0].n + 8;
        addk(A_LEVEL, 3 + pick(lvl_cap - 2), 0, 0); /* deeper for stronger heroes: XL 8 to DL 3-16, XL 15 to DL 3-23 */
        return;
    }
    switch (pick(22)) {
    case 0: case 1: plan_name = "eat_corpse"; addk(A_WISH, 0, K_FOOD, ONE(corpses)); add(A_USE, 'e', 0); add(A_WAIT, 2 + pick(4), 0); break;
    case 2: case 3: plan_name = "quaff"; addk(A_WISH, 0, K_MISC, ONE(potions)); add(A_USE, 'q', 0); add(A_WALK, 2 + pick(5), 0); break;
    case 4: case 5: plan_name = "read"; addk(A_WISH, 0, K_MISC, ONE(scrolls)); add(A_USE, 'r', 0); add(A_WAIT, 2, 0); break;
    case 6: plan_name = "engrave_id"; addk(A_WISH, 0, K_WAND, "wand"); add(A_USE, 'E', "Elbereth"); add(A_WAIT, 2, 0); break;
    case 7: plan_name = "zap"; add(A_MAKE, 0, ONE(walkers)); add(A_USEKIT, 'z', 0); plan[nplan - 1].cls = K_WAND; add(A_WAIT, 3, 0); break;
    case 8: plan_name = "theft"; add(A_MAKE, 0, ONE(thieves)); add(A_WAIT, 6 + pick(10), 0); add(A_FIGHT, 3, 0); break;
    case 9: plan_name = "dip"; addk(A_WISH, 0, K_MISC, ONE(((const char *[]) { "blessed potion of water", "cursed potion of water", "potion of water" }))); add(A_DIP, 0, 0); break;
    case 10: plan_name = "altar"; addk(A_WISH, 0, K_MISC, "altar"); add(A_USEKIT, 'd', 0); plan[nplan - 1].cls = -1; add(A_KEYS, 0, ","); break;
    case 11: plan_name = "polymorph"; addk(A_WISH, 0, K_MISC, pick(2) ? "potion of polymorph" : "ring of polymorph control"); add(A_USE, pick(2) ? 'q' : 'P', 0); add(A_WALK, 5, 0); break;
    case 12: plan_name = "swap_accessory"; add(A_USEKIT, 'R', 0); plan[nplan - 1].cls = K_RING; add(A_USEKIT, 'P', 0); plan[nplan - 1].cls = pick(2) ? K_RING : K_AMUL; break;
    case 13: plan_name = "armor_cycle"; add(A_USEKIT, 'T', 0); plan[nplan - 1].cls = K_ARM; add(A_USEKIT, 'W', 0); plan[nplan - 1].cls = K_ARM; break;
    case 14: plan_name = "elemental"; add(A_MAKE, 0, ONE(elementals)); add(A_FIGHT, 4, 0); add(A_WAIT, 4, 0); break;
    case 15: plan_name = "erosion"; add(A_MAKE, 0, ONE(eroders)); add(A_FIGHT, 4, 0); add(A_WAIT, 3, 0); break;
    case 16: plan_name = "charge"; addk(A_WISH, 0, K_MISC, pick(2) ? "scroll of charging" : "blessed scroll of charging"); add(A_USE, 'r', 0); break;
    case 17: plan_name = "levelport"; addk(A_LEVEL, 1 + pick(lvl_cap), 0, 0); add(A_WALK, 10 + pick(20), 0); break;
    case 18: plan_name = "pray"; add(A_KEYS, 0, "#pray\r"); add(A_WAIT, 3, 0); break;
    case 19: plan_name = "furniture"; addk(A_WISH, 0, K_MISC, pick(2) ? "throne" : "fountain"); add(A_KEYS, 0, pick(2) ? "#sit\r" : "q"); add(A_WAIT, 2, 0); break;
    case 20: plan_name = "spellbook"; addk(A_WISH, 0, K_MISC, "spellbook"); add(A_USE, 'r', 0); add(A_WAIT, 3, 0); add(A_KEYS, 0, "Za"); break;
    default: plan_name = "explore"; add(A_MAKE, 0, ONE(walkers)); add(A_FIGHT, 5, 0); add(A_WALK, 10 + pick(20), 0); add(A_KEYS, 0, "#enhance\r"); break;
    }
}

/* an adjacent non-pet monster on the map (glyphs obs: 21 rows x 79, x from 1; monster glyphs 0..NUMMONS-1, pets after) */
static char adjacent_monster(const short *gl, const long *bl)
{
    static const char dirs[] = "ykuhlbjn";
    static const int dx[] = { -1, 0, 1, -1, 1, -1, 0, 1 }, dy[] = { -1, -1, -1, 0, 0, 1, 1, 1 };
    int x = (int) bl[0] + 1, y = (int) bl[1]; /* NLE blstats x is u.ux - 1 */
    for (int d = 0; d < 8; d++) {
        int nx = x + dx[d], ny = y + dy[d];
        if (nx < 1 || nx > 79 || ny < 0 || ny > 20)
            continue;
        int g = gl[ny * 79 + nx - 1];
        if (g >= 0 && g < 381) /* NUMMONS in 3.6.6: GLYPH_PET_OFF follows (include/display.h:298-299) */
            return dirs[d];
    }
    return 0;
}

static int menu_shown(const unsigned char *tty) /* the tty menu's "(end)" or "(n of m)" */
{
    for (int r = 0; r < 24; r++) {
        const char *l = (const char *) tty + r * 80;
        for (int c = 0; c + 5 <= 80; c++) {
            if (!memcmp(l + c, "(end)", 5))
                return 1;
            if (l[c] == '(' && c + 7 < 80 && l[c + 1] >= '1' && l[c + 1] <= '9' && !memcmp(l + c + 2, " of ", 4))
                return 1;
        }
    }
    return 0;
}

static int menu_letter(const unsigned char *tty, const char *want) /* the row's selection letter: "x - text" */
{
    for (int r = 0; r < 24; r++) {
        char l[81];
        memcpy(l, tty + r * 80, 80);
        l[80] = 0;
        for (int c = 0; c + 4 < 80; c++)
            if (((l[c] >= 'a' && l[c] <= 'z') || (l[c] >= 'A' && l[c] <= 'Z')) && l[c + 1] == ' ' && l[c + 2] == '-' &&
                l[c + 3] == ' ' && (c == 0 || l[c - 1] == ' ') && (!want || strstr(l + c, want)))
                return l[c];
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc < 6) {
        fprintf(stderr, "usage: scen9 OUTDIR SEEDBASE GAMES MAXKEYS RCFILE [FIRST]\n");
        return 2;
    }
    const char *out = argv[1];
    unsigned long base = strtoul(argv[2], 0, 0);
    int games = atoi(argv[3]), maxkeys = atoi(argv[4]);
    static char rc[65536], rccopy[65536];
    FILE *rf = fopen(argv[5], "r");
    size_t rn = rf ? fread(rc, 1, sizeof rc - 1, rf) : 0;
    rc[rn] = 0;
    if (rf)
        fclose(rf);
    const char *hack = getenv("NETHACKDIR");
    if (getenv("SCEN_KIT"))
        load_kit(getenv("SCEN_KIT"));
    int first = argc > 6 ? atoi(argv[6]) : 0;
    for (int g = first; g < first + games; g++) {
        unsigned long seed = base * 1000003UL + (unsigned long) g * 2654435761UL + 999UL;
        rs = seed * 0x9E3779B97F4A7C15ULL + 1;
        static nle_settings s;
        memset(&s, 0, sizeof s);
        char hd[4096], path[4400], cmd[9000];
        snprintf(hd, sizeof hd, "/dev/shm/nhtracker_scen9/%lu_%d", base, g);
        snprintf(cmd, sizeof cmd, "mkdir -p '%s' && cp -r '%s'/. '%s'/ && : > '%s/record'", hd, hack, hd, hd);
        if (system(cmd) != 0)
            return 1;
        snprintf(s.hackdir, sizeof s.hackdir, "%s", hd);
        snprintf(s.options, sizeof s.options, "@%s", argv[5]);
        s.spawn_monsters = 1;
        s.underfoot_glyphs = 1;
        s.initial_seeds.seeds[0] = seed;
        s.initial_seeds.seeds[1] = seed ^ 0x9E3779B97F4A7C15UL;
        s.initial_seeds.use_init_seeds = 1;
        s.fix_moon_phase = 1;
        s.time_seed = seed;
        s.time_seed_is_set = 1;
        nle_obs o;
        memset(&o, 0, sizeof o);
        static short glyphs[21 * 79], invg[NLE_INVENTORY_SIZE], invtrue[NLE_INVENTORY_SIZE];
        static long bl[NLE_BLSTATS_SIZE];
        static unsigned char msg[NLE_MESSAGE_SIZE], letters[NLE_INVENTORY_SIZE], oclasses[NLE_INVENTORY_SIZE];
        static unsigned char tty[NLE_TERM_LI * NLE_TERM_CO];
        static int internal[32], misc[NLE_MISC_SIZE];
        static signed char invst[NLE_INVENTORY_SIZE * NLE_INV_STATE_FIELDS];
        o.glyphs = glyphs, o.blstats = bl, o.message = msg, o.internal = internal, o.inv_glyphs = invg, o.inv_letters = letters;
        o.inv_oclasses = oclasses, o.misc = misc, o.inv_state = invst, o.inv_true_glyphs = invtrue, o.tty_chars = tty;
        setenv("NLE_TRUE_GLYPHS", "1", 1);
        snprintf(path, sizeof path, "%s/s%lu_%04d.keys", out, base, g);
        FILE *f = fopen(path, "w");
        setvbuf(f, NULL, _IOLBF, 0); /* complete up to the last key if the engine aborts */
        snprintf(path, sizeof path, "%s/s%lu_%04d.plan", out, base, g);
        FILE *pf = fopen(path, "w");
        fprintf(f, "S %lx %lx 0 1 0 0\nT 1 %lx 1\nM 1 1\nB 1000110110110100111\nG 1\nO @rc\n", s.initial_seeds.seeds[0],
                s.initial_seeds.seeds[1], seed);
        if (!rccopy[0]) {
            for (char *line = strtok(rc, "\n"); line; line = strtok(NULL, "\n"))
                strcat(rccopy, line), strcat(rccopy, "\n");
        }
        for (const char *p = rccopy; *p;) {
            const char *e = strchr(p, '\n');
            fprintf(f, "R %.*s\n", (int) (e - p), p);
            p = e + 1;
        }
        fprintf(f, "H %s\nK\n", hd);
        nle_ctx_t *c = nle_start(&o, NULL, &s);
        int queue[96], qn = 0, qa = 0, same = 0, step = 0, did_setup = 0;
        char lastprompt[96] = "";
        nkit = 0;
        nplan = at = 0;
        last_pray = last_elb = -100000, prayed = 0, label = 0, revived = 0;
        if (getenv("SCEN_REVIVE"))
            max_revive = atoi(getenv("SCEN_REVIVE"));
        ctx_clear();
        lastlet = 0;
        for (int i = 0; i < maxkeys && !o.done; i++) {
            int key, cmdkey = 0;
            const char *m = (const char *) msg;
            for (const char *p = m; *p; p++) /* "x - a blessed +2 gray dragon scale mail." */
                if ((p == m || p[-1] == ' ') && ((*p >= 'a' && *p <= 'z') || (*p >= 'A' && *p <= 'Z') || *p == '$') &&
                    !strncmp(p + 1, " - ", 3)) {
                    lastlet = *p;
                    break;
                }
            int menu = !misc[0] && !misc[1] && !misc[2] && menu_shown(tty);
            int prompt = misc[0] || misc[1] || misc[2] || menu;
            if (!prompt && nkit && !kit[nkit - 1].let && lastlet) /* the wished item's letter, once the wish is through */
                kit[nkit - 1].let = lastlet;
            if (prompt) { /* a prompt that will not go away: give up on it */
                same = strncmp(lastprompt, m, sizeof lastprompt - 1) ? 0 : same + 1;
                snprintf(lastprompt, sizeof lastprompt, "%s", m);
            } else
                same = 0, lastprompt[0] = 0;
            if (qa < qn && (prompt || step))
                key = queue[qa++];
            else if (same > 8)
                key = ESC, qn = qa = 0;
            else if (menu) {
                char l = menu_letter(tty, ctx.menu); /* the wanted row, else the first; then confirm */
                key = l ? l : '\r';
                if (l)
                    queue[0] = '\r', qn = 1, qa = 0;
                ctx.menu = 0;
            } else if (misc[2])
                key = '\r';
            else if (misc[1]) { /* a text prompt */
                const char *t = ctx.text;
                if (!t && strstr(m, "For what do you wish?") && !hk_on)
                    t = mod(ONE(kit_items).name, K_MISC); /* a human kit: a refused wish is not retried (ESC) */
                else if (!t && strstr(m, "Become what kind of monster?"))
                    t = ONE(polyforms);
                else if (!t && (strstr(m, "write") || strstr(m, "engrave") || strstr(m, "burn")))
                    t = "Elbereth";
                ctx.text = 0;
                if (t) {
                    key = (unsigned char) t[0];
                    qn = qa = 0;
                    for (const char *p = t + 1; *p && qn < 90; p++)
                        queue[qn++] = (unsigned char) *p;
                    queue[qn++] = '\r';
                } else
                    key = ESC;
            } else if (misc[0]) { /* a one-key prompt */
                const char *br = strchr(m, '[');
                if (ctx.firstlet && strstr(m, "What do you want to") && br && ((br[1] >= 'a' && br[1] <= 'z') || (br[1] >= 'A' && br[1] <= 'Z')))
                    key = br[1];
                else if (strstr(m, "What do you want to") || strstr(m, "What would you like to")) {
                    key = ctx.nlet ? ctx.lets[0] : ESC;
                    if (ctx.nlet)
                        memmove(ctx.lets, ctx.lets + 1, 3), ctx.nlet--;
                } else if (strstr(m, "In what direction?"))
                    key = ctx.dir ? ctx.dir : "hjklyubn<>."[pick(11)];
                else if (strstr(m, "Which ring-finger"))
                    key = ctx.hand ? ctx.hand : pick(2) ? 'r' : 'l';
                else if (strstr(m, "Die?")) { /* wizard mode only; y: the ordinary death (n: "OK, so you don't die.") */
                    key = revived < max_revive ? 'n' : 'y', ctx.wiz = 1;
                    revived += key == 'n';
                }
                else if (strstr(m, "Really attack") || strstr(m, "Force the gods") || strstr(m, "without practice?") ||
                         strstr(m, "Override?") || strstr(m, "Force the mount") || strstr(m, "Heal your legs?"))
                    key = 'n'; /* all but the first: wizard-mode-only questions, answered the way normal play goes
                                  (pray.c:1857, weapon.c:1167, teleport.c:507, steed.c:178, 223); "Dry up fountain?" (y)
                                  follows the ordinary 1-in-3 roll already made (fountain.c:204) */
                else if (strstr(m, "here; eat it?") || strstr(m, "add to the current engraving?") || strstr(m, "Dip it into") ||
                         strstr(m, "Still climb?") || strstr(m, "Drink from the") || strstr(m, "Rub it?"))
                    key = ctx.yes ? 'y' : 'n';
                else if (strstr(m, "[yn") || strstr(m, "[ynq"))
                    key = 'y';
                else {
                    const char *b = strchr(m, '[');
                    key = b && b[1] && b[1] != ']' ? b[1] : ESC;
                }
            } else {
                qn = qa = 0;
                step = 0;
                ctx_clear();
                label = 0;
                if (at >= nplan)
                    new_plan(!did_setup), did_setup = 1;
                act_t *a = &plan[at];
                cmdkey = 1;
                long hp = bl[10], hpmax = bl[11], turn = bl[20];
                int setup = !strncmp(plan_name, "setup", 5);
                char adj = !setup ? adjacent_monster(glyphs, bl) : 0;
                if (turn != fight_turn)
                    fight_turn = turn, fight_n = 0;
                if (fight_n >= 3) /* no progress (a peaceful, a displaced image): leave it this turn */
                    adj = 0;
                int can_pray = bl[23] != 1 && (prayed ? turn - last_pray >= 1000 : turn >= 300); /* not in Gehennom, timeout */
                if (!setup && a->kind == A_KEYS && !strcmp(a->text, "#pray\r") && !can_pray)
                    a->kind = A_WAIT, a->n = 1; /* the pray event waits for a safe prayer instead */
                if (!setup && a->kind == A_KEYS && !strcmp(a->text, "#pray\r"))
                    last_pray = turn, prayed = 1;
                if (!setup && hpmax > 0 && hp * 3 < hpmax && can_pray) {
                    key = '#'; /* the survival layer: pray */
                    for (const char *p = "pray\r"; *p; p++)
                        queue[qn++] = (unsigned char) *p;
                    step = 1;
                    ctx.yes = 1;
                    last_pray = turn, prayed = 1;
                    label = "survive_pray";
                } else if (!setup && hpmax > 0 && hp * 3 < hpmax && turn - last_elb >= 15) {
                    key = 'E'; /* Elbereth in the dust */
                    ctx.lets[ctx.nlet++] = '-';
                    ctx.text = "Elbereth";
                    last_elb = turn;
                    label = "survive_elbereth";
                } else if (adj) { /* an adjacent monster first, whatever the plan is about */
                    key = 'F';
                    fight_n++;
                    queue[qn++] = adj;
                    step = 1;
                    label = "survive_fight";
                } else
                switch (a->kind) {
                case A_KEYS:
                    key = (unsigned char) a->text[0];
                    for (const char *p = a->text + 1; *p && qn < 90; p++)
                        queue[qn++] = (unsigned char) *p;
                    ctx.yes = 1;
                    step = 1;
                    at++;
                    break;
                case A_WISH: /* ^W, the text; the letter is read from the "x - ..." message on the way back */
                    key = CTRL('w');
                    ctx.text = a->n == 0 && (a->cls == K_ARM || a->cls == K_WEP || a->cls == K_RING || a->cls == K_AMUL || a->cls == K_WAND || a->cls == K_TOOL) ? mod(a->text, a->cls) : a->text;
                    ctx.wiz = 1;
                    lastlet = 0;
                    if (nkit < 96) {
                        kit[nkit] = (held_t) { 0, a->cls, a->text, 0, 0, 0 };
                        if (a->n > 0 && a->n <= nhk) /* a human-kit line: its put-on order and action */
                            kit[nkit].seq = hk[a->n - 1].seq, kit[nkit].act = hk[a->n - 1].act, kit[nkit].hand = hk[a->n - 1].hand;
                        nkit++;
                    }
                    at++;
                    break;
                case A_MAKE:
                    key = CTRL('g');
                    ctx.text = a->text;
                    ctx.wiz = 1;
                    at++;
                    break;
                case A_XL:
                    key = '#';
                    {
                        static char b[16];
                        snprintf(b, sizeof b, "%d", a->n);
                        ctx.text = b;
                    }
                    for (const char *p = "levelchange\r"; *p; p++)
                        queue[qn++] = (unsigned char) *p;
                    step = 1;
                    ctx.wiz = 1;
                    at++;
                    break;
                case A_LEVEL:
                    key = CTRL('v');
                    {
                        static char b[16];
                        snprintf(b, sizeof b, "%d", a->n);
                        ctx.text = b;
                    }
                    ctx.wiz = 1;
                    at++;
                    break;
                case A_USE: /* the command on the last wished item */
                    key = a->n;
                    ctx.lets[ctx.nlet++] = lastlet ? lastlet : kit_pick(-1);
                    ctx.text = a->text;
                    ctx.yes = a->n == 'e'; /* a wished corpse too heavy to hold lies underfoot */
                    if (a->n == 'r') /* charging asks for a wand; identify and enchant menus take their first row */
                        ctx.lets[ctx.nlet++] = kit_pick(K_WAND);
                    at++;
                    break;
                case A_USEKIT:
                    key = a->n;
                    ctx.lets[ctx.nlet++] = kit_pick(a->cls);
                    ctx.dir = "hjklyubn"[pick(8)];
                    at++;
                    break;
                case A_PUTON: /* wear, put on and wield the kit, one item per visit to the command prompt */
                    if (hk_on) { /* the human kit, in its seq order: W wear, P put on, w wield, x/X wield then swap to the
                                    off hand (X: two-weapon once the primary is wielded), Q quiver */
                        static int next, pend_x, twoweap;
                        if (a->n == 0)
                            next = 1, pend_x = twoweap = 0, a->n = 1;
                        if (pend_x) {
                            key = 'x';
                            pend_x = 0;
                            break;
                        }
                        int found = -1;
                        while (found < 0 && next <= nkit) {
                            for (int j = 0; j < nkit; j++)
                                if (kit[j].seq == next && kit[j].let)
                                    found = j;
                            next++;
                        }
                        if (found < 0) {
                            if (twoweap == 1) {
                                key = '#';
                                for (const char *p = "twoweapon\r"; *p; p++)
                                    queue[qn++] = (unsigned char) *p;
                                step = 1;
                                twoweap = 2;
                                break;
                            }
                            key = 's';
                            at++;
                            break;
                        }
                        held_t *h = &kit[found];
                        key = h->act == 'W' ? 'W' : h->act == 'P' ? 'P' : h->act == 'Q' ? 'Q' : 'w';
                        if (h->act == 'x' || h->act == 'X')
                            pend_x = 1;
                        if (h->act == 'X')
                            twoweap = 1;
                        ctx.lets[ctx.nlet++] = h->let;
                        ctx.hand = h->hand;
                        break;
                    }
                    {
                        static int k;
                        if (a->n == 0)
                            k = 0, a->n = 1;
                        while (k < nkit && !(kit[k].let && (kit[k].cls == K_ARM || kit[k].cls == K_RING || kit[k].cls == K_AMUL || kit[k].cls == K_WEP)))
                            k++;
                        if (k >= nkit) {
                            key = 's';
                            at++;
                            break;
                        }
                        key = kit[k].cls == K_ARM ? 'W' : kit[k].cls == K_WEP ? 'w' : 'P';
                        ctx.lets[ctx.nlet++] = kit[k].let;
                        k++;
                    }
                    break;
                case A_DIP: /* #dip a kit item into the last wished potion */
                    key = '#';
                    for (const char *p = "dip\r"; *p; p++)
                        queue[qn++] = (unsigned char) *p;
                    step = 1;
                    ctx.lets[ctx.nlet++] = kit_pick(-1);
                    ctx.lets[ctx.nlet++] = lastlet;
                    at++;
                    break;
                case A_STRIP:
                    key = 'T';
                    ctx.firstlet = 1;
                    if (--a->n <= 0)
                        at++;
                    break;
                case A_FIGHT: /* nothing adjacent (else the survival layer attacked it): wait for it */
                    key = 's';
                    if (--a->n <= 0)
                        at++;
                    break;
                case A_WALK:
                    key = "hjklyubn"[pick(8)];
                    if (--a->n <= 0)
                        at++;
                    break;
                default:
                    key = 's';
                    if (--a->n <= 0)
                        at++;
                    break;
                }
            }

            if (cmdkey && (key == 'v' || key == 'V'))
                key = ESC; /* the version banner differs by build (a command key only: v is also typed in answers) */
            fprintf(f, "%d\n", key);
            fprintf(pf, "%d %s %d\n", i, label ? label : plan_name, ctx.wiz);
            o.action = key;
            c = nle_step(c, &o);
        }
        fprintf(f, "E end\n");
        fclose(f);
        fclose(pf);
        nle_end(c);
        snprintf(cmd, sizeof cmd, "rm -rf '%s'", hd);
        if (system(cmd) != 0)
            return 1;
    }
    return 0;
}
