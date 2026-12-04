/* The hero's pets: the starting pet (dog.c makedog: the role's own, else a kitten or a little dog), the ones a message names
 * as the hero's own ("You swap places with your kitten", "You stop.  Hachi is in the way!", a djinni's thanks), their deaths,
 * and the level each was last seen on. A pet is with the hero for PET_WINDOW turns after a sighting while the hero stays on
 * that level: one abandoned on the level drifts off and goes wild unseen, and one that followed down the stairs is seen
 * again at once. Learned on the held-out engine replays (fp 22, fn 72 of 21,749 checkpoints at 300; 100 and 500 are worse). */
#include "track.h"

#define PET_WINDOW 300

/* grow_up (makemon.c): the next form of each young pet; a tame one of a wild species starts at tameness 5 (dog.c initedog) */
static const char *const GROW[][2] = {{"dog", "little dog"}, {"large dog", "dog"}, {"housecat", "kitten"}, {"large cat", "housecat"}, {"horse", "pony"}, {"warhorse", "horse"}};
static const char *const DOMESTIC[] = {"kitten", "little dog", "pony", "dog", "large dog", "housecat", "large cat", "horse", "warhorse", NULL};
static int domestic(S sp) { for (int i = 0; DOMESTIC[i]; i++) if (seqc(sp, DOMESTIC[i])) return 1; return 0; }

static const struct { const char *role, *name; } DOGNAME[] = {{"Cav", "Slasher"}, {"Sam", "Hachi"}, {"Bar", "Idefix"}, {"Ran", "Sirius"}};
static const struct { const char *role, *pet; } ROLEPET[] = {{"Kni", "pony"}, {"Sam", "little dog"}, {"Cav", "little dog"}, {"Wiz", "kitten"}};

static int role_is(Tracker *tr, const char *r) { return tr->hero.role.n >= 3 && !strncasecmp((const char *)tr->hero.role.p, r, 3); }
static int on_level(Tracker *tr, const Pet *p) {
    if (!p->has_lvl) return 1;
    const char *d = tr->stats.dungeon;
    return HAS(&tr->stats, K_DEPTH) && tr->stats.v[K_DEPTH] == p->depth && ((!d && !p->dungeon) || (d && p->dungeon && !strcmp(d, p->dungeon)));
}
static void place(Tracker *tr, Pet *p) {
    if (!HAS(&tr->stats, K_DEPTH)) { p->has_lvl = 0; return; }
    p->has_lvl = 1; p->depth = tr->stats.v[K_DEPTH]; p->dungeon = tr->stats.dungeon;
}

/* a new game: the starting pet, its species when the role fixes it */
void pt_start(Tracker *tr) {
    tr->pets.n = 0;
    Pet p = {.seen = 1, .tame = 10};
    PUSH(tr->pets, p);
    tr->pets_changed = 1;
}
static S role_pet(Tracker *tr) {
    for (int i = 0; i < (int)(sizeof ROLEPET / sizeof *ROLEPET); i++) if (role_is(tr, ROLEPET[i].role)) return sc(ROLEPET[i].pet);
    return (S){0};
}

static Pet *by_name(Tracker *tr, S name) { for (int i = 0; i < tr->pets.n; i++) if (name.n && seq(tr->pets.v[i].name, name)) return &tr->pets.v[i]; return NULL; }
static Pet *by_species(Tracker *tr, S sp) {
    for (int i = 0; i < tr->pets.n; i++) if (sp.n && !tr->pets.v[i].name.n && seq(tr->pets.v[i].species, sp)) return &tr->pets.v[i];
    for (int i = 0; i < tr->pets.n; i++) if (sp.n && seq(tr->pets.v[i].species, sp)) return &tr->pets.v[i];
    for (int g = 0; g < (int)(sizeof GROW / sizeof *GROW); g++)  /* the young form of a grown pet, or the one before that */
        if (seqc(sp, GROW[g][0])) {
            Pet *p = by_species(tr, sc(GROW[g][1]));
            if (p) return p;
        }
    return NULL;
}
static Pet *by_who(Tracker *tr, S species, S name) {
    Pet *p = name.n ? by_name(tr, name) : NULL;
    if (!p && species.n) p = by_species(tr, species);
    if (!p && species.n && name.n) for (int i = 0; i < tr->pets.n; i++) if (seq(tr->pets.v[i].species, species)) return &tr->pets.v[i];
    return p;
}
static Pet *start_pet(Tracker *tr) { for (int i = 0; i < tr->pets.n; i++) if (!tr->pets.v[i].sure) return &tr->pets.v[i]; return NULL; }
static void drop(Tracker *tr, Pet *p) { int i = (int)(p - tr->pets.v); memmove(p, p + 1, (tr->pets.n - i - 1) * sizeof *p); tr->pets.n--; tr->pets_changed = 1; }

/* a message named a pet of the hero's: SPECIES and NAME as it had them (either may be empty) */
static void sight(Tracker *tr, S species, S name) {
    Pet *p = by_who(tr, species, name), *s = start_pet(tr);
    S rs = s && !s->species.n ? role_pet(tr) : (S){0};
    if (!p && s && (!s->species.n || !species.n || seq(s->species, species)) && (!rs.n || !species.n || seq(rs, species)) && (!s->name.n || !name.n || seq(s->name, name))) p = s;
    if (!p) { Pet q = {.tame = 10}; PUSH(tr->pets, q); p = &tr->pets.v[tr->pets.n - 1]; }
    if (species.n) p->species = sdup(&tr->A, species);
    if (name.n) p->name = sdup(&tr->A, name);
    if (p->species.n && !domestic(p->species) && p->tame > 5) p->tame = 5;
    p->seen = tr->turn; p->sure = 1;
    place(tr, p);
    tr->pets_changed = 1;
}

/* who a message means: "your (saddled) kitten" is a species, "Hachi" a name (the default dog names say their species) */
static void whom(Tracker *tr, S who, S *species, S *name) {
    *species = *name = (S){0};
    if (startsc(who, "your ") || startsc(who, "Your ")) who = sub(who, 5, who.n);
    if (startsc(who, "saddled ")) who = sub(who, 8, who.n);
    if (!who.n) return;
    if (who.p[0] >= 'a' && who.p[0] <= 'z') { *species = who; return; }
    *name = who;
    for (int i = 0; i < (int)(sizeof DOGNAME / sizeof *DOGNAME); i++)
        if (seqc(who, DOGNAME[i].name) && role_is(tr, DOGNAME[i].role)) *species = sc("little dog");
}

/* the pet a message is about, or NULL: a wild one of the starting pet's species reads the same, and is taken as the pet */
static Pet *victim(Tracker *tr, S who) {
    S species, name;
    whom(tr, who, &species, &name);
    Pet *p = by_who(tr, species, name);
    if (!p && species.n && (seqc(species, "kitten") || seqc(species, "little dog") || seqc(species, "pony"))) {
        Pet *s = start_pet(tr);
        if (s && (!s->species.n || seq(s->species, species))) p = s;
    }
    return p;
}

/* the hero hurt a pet (uhitm.c hmon_hitmon, dokick.c: abuse_dog takes one tameness point per hit); at none it is wild */
static void hurt(Tracker *tr, S who) {
    Pet *p = victim(tr, who);
    if (!p) return;
    if (--p->tame <= 0) drop(tr, p);
}

/* NAME as a word of the message: "Hachi yelps!", "The ya misses Hachi." */
static int mentions(S t, S nm) {
    if (!nm.n || has(t, " named ") || has(t, "corpse")) return 0;  /* "a little dog corpse named Hachi" */
    for (int j = sfind(t, nm, 0); j >= 0; j = sfind(t, nm, j + 1)) {
        int e = j + nm.n;
        if ((j == 0 || t.p[j - 1] == ' ') && (e == t.n || t.p[e] == ' ' || t.p[e] == '.' || t.p[e] == '!' || t.p[e] == ',' || t.p[e] == '\'')) return 1;
    }
    return 0;
}

void pt_observe(Tracker *tr, S t) {
    S species, name;
    if (startsc(t, "You swap places with ") && endsc(t, ".")) {
        whom(tr, sub(t, 21, t.n - 1), &species, &name);
        if (species.n || name.n) sight(tr, species, name);
    } else if (startsc(t, "You stop.  ") && (endsc(t, " is in the way!") || endsc(t, " is in the way.") || endsc(t, " won't fit through."))) {
        int e = endsc(t, " won't fit through.") ? t.n - 19 : t.n - 15;
        whom(tr, sub(t, 11, e), &species, &name);
        if (species.n || name.n) sight(tr, species, name);
    } else if (startsc(t, "Thank you for freeing me!")) sight(tr, sc("djinni"), (S){0});  /* potion.c djinni_from_bottle: tamed */
    else if (startsc(t, "You hear the rumble of distant thunder") || startsc(t, "You have a sad feeling") || startsc(t, "You feel sad for a moment")) {
        Pet *last = NULL;  /* the hero killed a pet, or one died out of sight: the one seen last */
        for (int i = 0; i < tr->pets.n; i++) if (!last || tr->pets.v[i].seen >= last->seen) last = &tr->pets.v[i];
        if (last) drop(tr, last);
    } else if (startsc(t, "You kill ") && endsc(t, "!")) {
        S who = sub(t, 9, t.n - 1);
        if (startsc(who, "the ")) who = sub(who, 4, who.n);
        if (startsc(who, "poor ")) { Pet *p = victim(tr, sub(who, 5, who.n)); if (p) drop(tr, p); }
    } else if (endsc(t, " is killed!") || endsc(t, " starves.")) {
        S who = sub(t, 0, t.n - (endsc(t, " starves.") ? 9 : 11));
        if (startsc(who, "The ")) who = sub(who, 4, who.n);
        Pet *p = victim(tr, who);
        if (p) drop(tr, p);
    } else if ((startsc(t, "You hit ") || startsc(t, "You smite ") || startsc(t, "You kick ")) && t.n > 9 && (endsc(t, "!") || endsc(t, "."))) {
        S who = sub(t, startsc(t, "You hit ") ? 8 : startsc(t, "You kick ") ? 9 : 10, t.n - 1);
        if (startsc(who, "the ")) who = sub(who, 4, who.n);
        hurt(tr, who);
    } else if (startsc(t, "What do you want to throw") || startsc(t, "What do you want to fire") || startsc(t, "In what direction")) tr->pets_ranged = tr->turn;
    else if (startsc(t, "The ") && endsc(t, ".") && tr->pets_ranged == tr->turn && sfind(t, sc(" hits the "), 0) > 0) {
        hurt(tr, sub(t, sfind(t, sc(" hits the "), 0) + 10, t.n - 1));  /* the hero's missile landed on a pet */
    } else if (startsc(t, "The ") && endsc(t, ".") && tr->pets_ranged == tr->turn && sfind(t, sc(" hits "), 0) > 0) {
        hurt(tr, sub(t, sfind(t, sc(" hits "), 0) + 6, t.n - 1));  /* ... a named one */
    } else {
        Pet *s = start_pet(tr);
        if (s && !s->species.n && !role_pet(tr).n && (startsc(t, "The kitten ") || startsc(t, "The little dog "))) {
            s->species = sc(startsc(t, "The kitten ") ? "kitten" : "little dog");  /* the only one of its kind about this early */
            tr->pets_changed = 1;
        }
        for (int i = 0; i < tr->pets.n; i++)  /* a named pet acting */
            if (mentions(t, tr->pets.v[i].name)) { sight(tr, (S){0}, tr->pets.v[i].name); return; }
        if (!start_pet(tr)) return;
        for (int i = 0; i < (int)(sizeof DOGNAME / sizeof *DOGNAME); i++)  /* the starting dog's default name, before any swap */
            if (role_is(tr, DOGNAME[i].role) && mentions(t, sc(DOGNAME[i].name))) sight(tr, sc("little dog"), sc(DOGNAME[i].name));
    }
}

/* the status line's level changed: a pet not seen on the new level stayed behind */
void pt_level(Tracker *tr) {
    for (int i = 0; i < tr->pets.n; i++) {
        Pet *p = &tr->pets.v[i];
        if (!p->has_lvl) { place(tr, p); tr->pets_changed = 1; }
        else if (!on_level(tr, p)) {  /* the alignment ledger: one left behind may go wild with its tame worth (dog.c mon_catchup_elapsed_time) */
            S sp = p->species.n ? p->species : role_pet(tr);
            if (sp.n) lk_obs_what(tr, "pet_left", sp);
            else { lk_obs_what(tr, "pet_left", sc("kitten")); lk_obs_what(tr, "pet_left", sc("little dog")); }
            drop(tr, p); i--;
        }
    }
}

/* the pets with the hero now, as JSON */
void pt_json(Tracker *tr, Buf *b) {
    int n = 0;
    bs(b, "[");
    for (int i = 0; i < tr->pets.n; i++) {
        Pet *p = &tr->pets.v[i];
        if (tr->turn - p->seen > PET_WINDOW) continue;
        S sp = p->species.n ? p->species : p->sure ? (S){0} : role_pet(tr);
        bs(b, n++ ? ",{\"species\":" : "{\"species\":");
        if (sp.n) bstr(b, sp); else bs(b, "null");
        bs(b, ",\"name\":"); if (p->name.n) bstr(b, p->name); else bs(b, "null");
        bs(b, ",\"seen\":"); bi(b, p->seen);
        bs(b, ",\"sure\":"); bs(b, p->sure ? "true}" : "false}");
    }
    bs(b, "]");
}

/* the species of the pet a message names ("Sirius", "little dog"), else what the words themselves say (a default dog name,
   a species), empty when neither */
S pt_species(Tracker *tr, S who) {
    S species, name;
    whom(tr, who, &species, &name);
    Pet *p = victim(tr, who);
    return p && p->species.n ? p->species : species;
}

/* a pet of this species is with the hero: one seen as such, or the starting pet while its species is not known yet (the
   role's, else a kitten or a little dog) */
int pt_with(Tracker *tr, S sp) {
    if (startsc(sp, "saddled ")) sp = sub(sp, 8, sp.n);
    for (int i = 0; i < tr->pets.n; i++) {
        Pet *p = &tr->pets.v[i];
        if (tr->turn - p->seen > PET_WINDOW) continue;
        S rp = role_pet(tr);
        if (p->species.n ? seq(p->species, sp) : !p->sure && (rp.n ? seq(rp, sp) : seqc(sp, "kitten") || seqc(sp, "little dog"))) return 1;
    }
    Pet *p = by_species(tr, sp);
    return p && tr->turn - p->seen <= PET_WINDOW;
}

/* the species of the pet seen last, empty when none or unknown */
S pt_last_species(Tracker *tr) {
    Pet *last = NULL;
    for (int i = 0; i < tr->pets.n; i++) if (!last || tr->pets.v[i].seen >= last->seen) last = &tr->pets.v[i];
    return last ? last->species : (S){0};
}
