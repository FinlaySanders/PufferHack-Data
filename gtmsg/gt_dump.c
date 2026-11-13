/* gt_dump.c: copy of stock-diff-20261102/src/state_dump.c; text output limited to the sections in sd_mask, plus the
   per-game name tables (gt_tables) */
/* state_dump.c: canonical, pointer-free snapshot of a NetHack 3.6 game, compiled once against the fork's headers and once
   against stock's. Game globals are spelled the stock way (fork: macros onto the per-game context). File statics come from
   the context (fork) or from addresses the host found in stock's symbol table. Each section gets its own hash. */
#include <stdarg.h>
#include "hack.h"
#include "timeout.h"
#include "lev.h"
#include "region.h"

#undef killer
#ifdef NH_THREAD_LOCAL /* the fork's per-game context: lean and vendored engines */
#define SD_FORK 1
#define SD_LFL level.lflags
#define SD_KILLC u.uconduct.killcount
#define SD_LINFO_FL linfo_flags
#define SD_OBJ_AT(x, y) level.objs[(x)][(y)]
#define SD_LS_FLAGS(l) (l)->ls_flags
#ifdef NH_TILE
#define SD_CELL(x, y) NH_TILE((x), (y))
#else
#define SD_CELL(x, y) levl[(x)][(y)]
#endif
#else
#define SD_LFL level.flags
#define SD_KILLC u.uconduct.killer
#define SD_LINFO_FL flags
#define SD_CELL(x, y) levl[(x)][(y)]
#define SD_OBJ_AT(x, y) level.objects[(x)][(y)]
#define SD_LS_FLAGS(l) (l)->flags
#endif

struct sd_statics {
    struct engr **head_engr;
    timer_element **timer_base;
    short *disco;
    light_source **light_base;
    NhRegion ***regions;
    int *n_regions;
    boolean *artiexist;
};

enum { SDS_U, SDS_ATTR, SDS_PROP, SDS_SKILL, SDS_SPELL, SDS_INV, SDS_MON, SDS_FLOOR, SDS_BURIED, SDS_MIGR, SDS_TRAP, SDS_ENGR, SDS_TIMER, SDS_LIGHT,
       SDS_REGION, SDS_CELL, SDS_VIS, SDS_ROOM, SDS_OC, SDS_DISCO, SDS_CTX, SDS_LFLAGS, SDS_MV, SDS_LINFO, SDS_NSEC };
static const char *const sd_names[SDS_NSEC] = { "u", "attr", "prop", "skill", "spell", "inv", "mon", "floor", "buried",
                                              "migr", "trap", "engr", "timer", "light", "region", "cell", "vis", "room",
                                              "oc", "disco", "ctx", "lflags", "mv", "linfo" };

static FILE *sd_out;
static int sd_sec;
unsigned sd_mask = ~0u;
static unsigned long long sd_h[SDS_NSEC];
static char b[2048];

static void sd_line(void)
{
    unsigned long long h = sd_h[sd_sec];
    for (const unsigned char *p = (const unsigned char *) b; *p; p++)
        h = (h ^ *p) * 1099511628211ULL;
    sd_h[sd_sec] = (h ^ '\n') * 1099511628211ULL;
    if (sd_out && (sd_mask >> sd_sec & 1))
        fprintf(sd_out, "%s %s\n", sd_names[sd_sec], b);
}

/* hash-only mode (no text wanted): values are folded in raw, eight bytes at a time, skipping snprintf */
static void sd_mix(const void *p, size_t n)
{
    unsigned long long h = sd_h[sd_sec], w;
    const unsigned char *q = (const unsigned char *) p;
    for (; n >= 8; n -= 8, q += 8) {
        memcpy(&w, q, 8);
        h = (h ^ w) * 0x9E3779B97F4A7C15ULL;
        h ^= h >> 29;
    }
    for (; n; n--, q++)
        h = (h ^ *q) * 1099511628211ULL;
    sd_h[sd_sec] = h;
}

/* a line's values by its format (%d %u %ld %lu %s %02x), without formatting; the literal text is the same on both sides */
static void sd_hashf(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void sd_hashf(const char *fmt, ...)
{
    va_list ap;
    long long v[64];
    int n = 0;
    va_start(ap, fmt);
    for (const char *f = fmt; *f; f++) {
        int lng = 0;
        if (*f != '%')
            continue;
        f++;
        while (*f >= '0' && *f <= '9')
            f++;
        while (*f == 'l')
            lng++, f++;
        if (*f == 's') {
            const char *str = va_arg(ap, const char *);
            if (n)
                sd_mix(v, n * sizeof *v), n = 0;
            sd_mix(str, strlen(str) + 1);
        } else if (*f == 'u' || *f == 'x')
            v[n++] = lng ? (long long) va_arg(ap, unsigned long) : (long long) va_arg(ap, unsigned);
        else if (*f == 'd')
            v[n++] = lng ? (long long) va_arg(ap, long) : (long long) va_arg(ap, int);
        if (n == 64)
            sd_mix(v, sizeof v), n = 0;
    }
    va_end(ap);
    v[n++] = 0x5d; /* line end */
    sd_mix(v, n * sizeof *v);
}

#define L(...) do { if (sd_out) { if (sd_mask >> sd_sec & 1) { snprintf(b, sizeof b, __VA_ARGS__); sd_line(); } } else sd_hashf(__VA_ARGS__); } while (0)

static void sd_objs(const char *tag, struct obj *o, int depth)
{
    for (; o; o = o->nobj) {
        L("%s%d id=%u typ=%d cls=%d q=%ld spe=%d bc=%d%d kn=%d dk=%d bk=%d rk=%d ck=%d lk=%d er=%d,%d,%d gr=%d lit=%d "
          "worn=%ld let=%d art=%d age=%ld eat=%u cnm=%d wt=%u rech=%d trap=%d nom=%d uncl=%d inuse=%d ubill=%d nx=%d "
          "where=%d x=%d y=%d tm=%d named=%s",
          tag, depth, o->o_id, (int) o->otyp, (int) o->oclass, (long) o->quan, (int) o->spe, (int) o->blessed,
          (int) o->cursed, (int) o->known, (int) o->dknown, (int) o->bknown, (int) o->rknown, (int) o->cknown,
          (int) o->lknown, (int) o->oeroded, (int) o->oeroded2, (int) o->oerodeproof, (int) o->greased,
          (int) o->lamplit, (long) o->owornmask, (int) o->invlet, (int) o->oartifact, (long) o->age, (unsigned) o->oeaten,
          (int) o->corpsenm, (unsigned) o->owt, (int) o->recharged, (int) o->otrapped, (int) o->nomerge,
          (int) o->was_thrown, (int) o->in_use, (int) o->unpaid, (int) o->no_charge, (int) o->where, (int) o->ox,
          (int) o->oy, (int) o->timed, has_oname(o) ? ONAME(o) : "-");
        if (Has_contents(o))
            sd_objs(tag, o->cobj, depth + 1);
    }
}

static void sd_mons(const char *tag, struct monst *m)
{
    for (; m; m = m->nmon) {
        L("%s id=%u pm=%d mnum=%d x=%d y=%d hp=%d/%d lev=%d pf=%d tm=%d sl=%d cm=%d fz=%d fl=%d flt=%d bl=%d cs=%d inv=%d,%d,%d "
          "spd=%d,%d mv=%d trp=%d ux=%d uy=%d str=%lu wc=%lu trs=%lu und=%d can=%d rev=%d clo=%d av=%d wiz=%d wrm=%d app=%d,%d "
          "msu=%d conf=%d stun=%d lsh=%d shk=%d min=%d gd=%d pri=%d fem=%d cham=%d eat=%d wchk=%d mal=%d mext=%u "
          "named=%s",
          tag, m->m_id, monsndx(m->data), (int) m->mnum, (int) m->mx, (int) m->my, m->mhp, m->mhpmax, (int) m->m_lev,
          (int) m->mpeaceful, (int) m->mtame, (int) m->msleeping, (int) m->mcanmove, (int) m->mfrozen, (int) m->mflee,
          (int) m->mfleetim, (int) m->mblinded, (int) m->mcansee, (int) m->minvis, (int) m->invis_blkd,
          (int) m->perminvis, (int) m->mspeed, (int) m->permspeed, (int) m->movement, (int) m->mtrapped, (int) m->mux,
          (int) m->muy, (unsigned long) m->mstrategy, (unsigned long) m->misc_worn_check, (unsigned long) m->mtrapseen & 0xffffffffUL, /* fork: 32-bit field; TRAPNUM < 32 */
          (int) m->mundetected, (int) m->mcan, (int) m->mrevived, (int) m->mcloned, (int) m->mavenge, (int) m->iswiz,
          (int) m->wormno, (int) m->m_ap_type, (int) m->mappearance, m->mspec_used, (int) m->mconf, (int) m->mstun,
          (int) m->mleashed, (int) m->isshk, (int) m->isminion, (int) m->isgd, (int) m->ispriest, (int) m->female,
          (int) m->cham, m->meating, (int) m->weapon_check, (int) m->malign, (unsigned) m->mextrinsics,
          has_mname(m) ? MNAME(m) : "-");
        if (has_edog(m)) {
            struct edog *e = EDOG(m);
            L("EDOG %u drop=%ld,%d app=%d wh=%ld hu=%ld goal=%d,%d ab=%d rev=%d pen=%d ku=%d", m->m_id, (long) e->droptime,
              e->dropdist, e->apport, (long) e->whistletime, (long) e->hungrytime, (int) e->ogoal.x, (int) e->ogoal.y,
              e->abuse, e->revivals, e->mhpmax_penalty, (int) e->killed_by_u);
        }
        if (has_eshk(m)) {
            struct eshk *e = ESHK(m);
            L("ESHK %u bill=%d deb=%ld cred=%ld rob=%ld loan=%ld pos=%d,%d door=%d,%d room=%d fol=%d sur=%d kops=%d vis=%d "
              "cust=%s",
              m->m_id, e->billct, e->debit, e->credit, e->robbed, e->loan, (int) e->shk.x, (int) e->shk.y, (int) e->shd.x,
              (int) e->shd.y, (int) e->shoproom, (int) e->following, (int) e->surcharge, (int) e->dismiss_kops,
              e->visitct, e->customer);
            for (int i = 0; i < e->billct; i++)
                L("BILL %u %u %ld %ld %ld", m->m_id, e->bill_p[i].bo_id, (long) e->bill_p[i].useup,
                  (long) e->bill_p[i].price, (long) e->bill_p[i].bquan);
        }
        if (has_epri(m))
            L("EPRI %u room=%d al=%d pos=%d,%d", m->m_id, (int) EPRI(m)->shroom, (int) EPRI(m)->shralign,
              (int) EPRI(m)->shrpos.x, (int) EPRI(m)->shrpos.y);
        if (has_emin(m))
            L("EMIN %u al=%d ren=%d", m->m_id, (int) EMIN(m)->min_align, (int) EMIN(m)->renegade);
        if (has_egd(m)) {
            struct egd *e = EGD(m);
            L("EGD %u fc=%d,%d room=%d gd=%d,%d og=%d,%d warn=%d done=%d wit=%d", m->m_id, e->fcbeg, e->fcend,
              (int) e->vroom, (int) e->gdx, (int) e->gdy, (int) e->ogx, (int) e->ogy, (int) e->warncnt, (int) e->gddone,
              (int) e->witness);
        }
        if (m->minvent) {
            L("MINV %u", m->m_id);
            sd_objs("MO", m->minvent, 0);
        }
    }
}

#ifdef SD_FORK
static struct sd_statics sd_fork;
static const struct sd_statics *sd_fork_statics(void)
{
    sd_fork.head_engr = &nh_cur->g_engrave_c_head_engr;
    sd_fork.timer_base = (timer_element **) &nh_cur->g_timeout_c_timer_base;
    sd_fork.disco = nh_cur->g_o_init_c_disco;
    sd_fork.light_base = (light_source **) &nh_cur->g_light_c_light_base;
    sd_fork.regions = (NhRegion ***) &nh_cur->g_region_c_regions_p;
    sd_fork.n_regions = &nh_cur->g_region_c_n_regions;
    sd_fork.artiexist = nh_cur->g_artifact_c_artiexist;
    return &sd_fork;
}

void sd_bind(void *ctx)
{
    nh_cur = (struct nh_ctx *) ctx;
}
#endif

static const char *sd_hex(const void *p, size_t n)
{
    static char h[1024];
    for (size_t i = 0; i < n && i < 500; i++)
        sprintf(h + 2 * i, "%02x", ((const unsigned char *) p)[i]);
    return h;
}

/* hashes[SDS_NSEC] (may be NULL); out != NULL prints the snapshot */
unsigned long long sd_dump(FILE *out, const struct sd_statics *st, unsigned long long *hashes)
{
    int x, y, i;
#ifdef SD_FORK
    if (!st)
        st = sd_fork_statics();
#endif
    sd_out = out;
    for (i = 0; i < SDS_NSEC; i++)
        sd_h[i] = 1469598103934665603ULL;

    sd_sec = SDS_U;
    L("moves=%ld mmoves=%ld multi=%d", moves, monstermoves, multi);
    L("pos=%d,%d prev=%d,%d dz=%d,%d prevz=%d,%d hp=%d/%d en=%d/%d lev=%d/%d exp=%ld rexp=%ld hunger=%d hs=%d luck=%d,%d "
      "align=%d,%d abase=%d,%d gang=%d gifts=%d bless=%d,%d inv=%d mon=%d,%d mh=%d/%d mtd=%d lycn=%d sprot=%d,%d,%d "
      "steed=%u stuck=%u swallow=%d,%d cream=%d inw=%d und=%d mort=%d grave=%d trap=%d,%d trs=%lu "
      "conduct=%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld have=%d,%d,%d,%d,%d",
      (int) u.ux, (int) u.uy, (int) u.ux0, (int) u.uy0, (int) u.uz.dnum, (int) u.uz.dlevel, (int) u.uz0.dnum,
      (int) u.uz0.dlevel, u.uhp, u.uhpmax, u.uen, u.uenmax, (int) u.ulevel, (int) u.ulevelmax, (long) u.uexp,
      (long) u.urexp, (int) u.uhunger, (int) u.uhs, (int) u.uluck, (int) u.moreluck, (int) u.ualign.type,
      (int) u.ualign.record, (int) u.ualignbase[0], (int) u.ualignbase[1], u.ugangr, u.ugifts, u.ublessed, u.ublesscnt,
      (int) u.uinvulnerable, u.umonnum, u.umonster, u.mh, u.mhmax, u.mtimedone, u.ulycn, u.uspellprot, u.usptime,
      u.uspmtime, u.usteed ? u.usteed->m_id : 0U, u.ustuck ? u.ustuck->m_id : 0U, (int) u.uswallow, (int) u.uswldtim,
      (int) u.ucreamed, (int) u.uinwater, (int) u.uundetected, u.umortality, u.ugrave_arise, (int) u.utrap,
      (int) u.utraptype, (unsigned long) u.utrap, u.uconduct.unvegetarian, u.uconduct.unvegan, u.uconduct.food,
      u.uconduct.gnostic, u.uconduct.weaphit, SD_KILLC, u.uconduct.literate, u.uconduct.polypiles,
      u.uconduct.polyselfs, u.uconduct.wishes, u.uconduct.wisharti, (int) u.uhave.amulet,
      (int) u.uhave.bell, (int) u.uhave.book, (int) u.uhave.menorah, (int) u.uhave.questart);
    L("event=%d%d%d%d%d%d%d%d%d%d%d%d%d%d achieve=%d%d%d%d%d%d%d%d%d rp=%d%d", (int) u.uevent.minor_oracle,
      (int) u.uevent.major_oracle, (int) u.uevent.read_tribute, (int) u.uevent.qcalled, (int) u.uevent.qexpelled,
      (int) u.uevent.qcompleted, (int) u.uevent.uheard_tune, (int) u.uevent.uopened_dbridge, (int) u.uevent.invoked,
      (int) u.uevent.gehennom_entered, (int) u.uevent.udemigod, (int) u.uevent.uvibrated, (int) u.uevent.ascended,
      (int) u.uevent.uhand_of_elbereth, (int) u.uachieve.amulet, (int) u.uachieve.bell,
      (int) u.uachieve.book, (int) u.uachieve.menorah, (int) u.uachieve.enter_gehennom, (int) u.uachieve.ascended,
      (int) u.uachieve.mines_luckstone, (int) u.uachieve.finish_sokoban, (int) u.uachieve.killed_medusa,
      (int) u.uroleplay.blind, (int) u.uroleplay.nudist);
    L("worn %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u", uwep ? uwep->o_id : 0U, uswapwep ? uswapwep->o_id : 0U,
      uquiver ? uquiver->o_id : 0U, uarm ? uarm->o_id : 0U, uarmc ? uarmc->o_id : 0U, uarmh ? uarmh->o_id : 0U,
      uarms ? uarms->o_id : 0U, uarmg ? uarmg->o_id : 0U, uarmf ? uarmf->o_id : 0U, uarmu ? uarmu->o_id : 0U,
      uamul ? uamul->o_id : 0U, uleft ? uleft->o_id : 0U, uright ? uright->o_id : 0U, ublindf ? ublindf->o_id : 0U,
      uball ? uball->o_id : 0U);
    L("twoweap=%d unweapon=%d", (int) u.twoweap, (int) unweapon);
    L("hero role=%s race=%s female=%d align0=%d uac=%d", urole.name.m, urace.noun, (int) flags.female,
      (int) u.ualignbase[A_ORIGINAL], (int) u.uac); /* gt only: not in state_dump.c */

    sd_sec = SDS_ATTR;
    for (i = 0; i < A_MAX; i++)
        L("%d %d/%d/%d/%d/%d/%d", i, (int) ACURR(i), (int) u.acurr.a[i], (int) u.abon.a[i], (int) u.amax.a[i],
          (int) u.atemp.a[i], (int) u.atime.a[i]);
    L("aexe %s", sd_hex(&u.aexe, sizeof u.aexe));

    sd_sec = SDS_PROP;
    for (i = 1; i <= LAST_PROP; i++)
        if (u.uprops[i].intrinsic || u.uprops[i].extrinsic || u.uprops[i].blocked)
            L("%d %ld %ld %ld", i, (long) u.uprops[i].intrinsic, (long) u.uprops[i].extrinsic, (long) u.uprops[i].blocked);

    sd_sec = SDS_SKILL;
    for (i = 0; i < P_NUM_SKILLS; i++)
        L("%d %d %d %d", i, (int) u.weapon_skills[i].skill, (int) u.weapon_skills[i].max_skill,
          (int) u.weapon_skills[i].advance);
    L("adv=%d", (int) u.skills_advanced);

    sd_sec = SDS_SPELL;
    for (i = 0; i < MAXSPELL && spl_book[i].sp_id != NO_SPELL; i++)
        L("%d id=%d lev=%d know=%d", i, (int) spl_book[i].sp_id, (int) spl_book[i].sp_lev, spl_book[i].sp_know);

    sd_sec = SDS_INV;
    sd_objs("I", invent, 0);
    sd_sec = SDS_MON;
    sd_mons("M", fmon);
    sd_sec = SDS_FLOOR;
    sd_objs("F", fobj, 0);
    sd_sec = SDS_BURIED;
    sd_objs("B", level.buriedobjlist, 0);
    sd_sec = SDS_MIGR;
    sd_objs("MO", migrating_objs, 0);
    sd_objs("BILL", billobjs, 0);
    sd_mons("MM", migrating_mons);

    sd_sec = SDS_TRAP;
    for (struct trap *t = ftrap; t; t = t->ntrap)
        L("%d,%d typ=%d seen=%d once=%d byu=%d dst=%d,%d", (int) t->tx, (int) t->ty, (int) t->ttyp, (int) t->tseen,
          (int) t->once, (int) t->madeby_u, (int) t->dst.dnum, (int) t->dst.dlevel);

    if (st && st->head_engr) {
        sd_sec = SDS_ENGR;
        for (struct engr *e = *st->head_engr; e; e = e->nxt_engr)
            L("%d,%d typ=%d time=%ld %s", (int) e->engr_x, (int) e->engr_y, (int) e->engr_type, (long) e->engr_time,
              e->engr_txt);
    }
    if (st && st->timer_base) {
        sd_sec = SDS_TIMER;
        for (timer_element *t = *st->timer_base; t; t = t->next) {
            long arg = t->kind == TIMER_OBJECT ? (long) t->arg.a_obj->o_id
                       : t->kind == TIMER_MONSTER ? (long) t->arg.a_monst->m_id : t->arg.a_long;
            L("t=%ld id=%lu kind=%d fn=%d arg=%ld", (long) t->timeout, (unsigned long) t->tid, (int) t->kind,
              (int) t->func_index, arg);
        }
    }
    if (st && st->light_base) {
        sd_sec = SDS_LIGHT;
        for (light_source *l = *st->light_base; l; l = l->next) {
            long id = l->type == LS_OBJECT ? (long) l->id.a_obj->o_id
                      : l->type == LS_MONSTER ? (long) l->id.a_monst->m_id : l->id.a_long;
            L("%d,%d r=%d f=%d typ=%d id=%ld", (int) l->x, (int) l->y, (int) l->range, (int) SD_LS_FLAGS(l), (int) l->type,
              id);
        }
    }
    if (st && st->regions && st->n_regions) {
        sd_sec = SDS_REGION;
        for (i = 0; i < *st->n_regions; i++) {
            NhRegion *r = (*st->regions)[i];
            L("%d box=%d,%d,%d,%d nr=%d ttl=%ld u=%d m=%u in=%d leave=%d exp=%d vis=%d gl=%d arg=%ld pl=%d", i,
              (int) r->bounding_box.lx, (int) r->bounding_box.ly, (int) r->bounding_box.hx, (int) r->bounding_box.hy,
              (int) r->nrects, (long) r->ttl, (int) r->attach_2_u, (unsigned) r->attach_2_m, (int) r->inside_f,
              (int) r->leave_f, (int) r->expire_f, (int) r->visible, r->glyph, (long) r->arg.a_int, (int) r->player_flags);
            for (int j = 0; j < r->nrects; j++)
                L("%d rect %d,%d,%d,%d", i, (int) r->rects[j].lx, (int) r->rects[j].ly, (int) r->rects[j].hx,
                  (int) r->rects[j].hy);
            for (int j = 0; j < r->n_monst; j++)
                L("%d mon %u", i, r->monsters[j]);
        }
    }

    sd_sec = SDS_CELL;
    for (x = 0; x < COLNO; x++)
        for (y = 0; y < ROWNO; y++) {
            struct rm *c = &SD_CELL(x, y);
            struct obj *top = SD_OBJ_AT(x, y);
            struct monst *mm = m_at(x, y);
            if (!sd_out) {
                long v[13] = { c->typ, c->glyph, c->seenv, c->doormask, c->horizontal, c->lit, c->waslit, c->roomno, c->edge,
                               c->candig, lastseentyp[x][y], top ? (long) top->o_id : 0L, mm ? (long) mm->m_id : 0L };
                sd_mix(v, sizeof v);
                continue;
            }
            L("%d,%d typ=%d gl=%d sv=%d fl=%d hz=%d lit=%d wl=%d rn=%d ed=%d cd=%d lst=%d o=%u m=%u", x, y, (int) c->typ,
              (int) c->glyph, (int) c->seenv, (int) c->doormask, (int) c->horizontal, (int) c->lit, (int) c->waslit,
              (int) c->roomno, (int) c->edge, (int) c->candig, (int) lastseentyp[x][y], top ? top->o_id : 0U,
              mm ? mm->m_id : 0U);
        }
    sd_sec = SDS_VIS;
    if (viz_array && !sd_out)
        for (y = 0; y < ROWNO; y++)
            sd_mix(viz_array[y], COLNO);
    else if (viz_array)
        for (y = 0; y < ROWNO; y++) {
            int p = 0;
            for (x = 0; x < COLNO; x++)
                p += snprintf(b + p, sizeof b - p, "%02x", (unsigned char) viz_array[y][x]);
            sd_line();
        }

    sd_sec = SDS_ROOM;
    for (i = 0; i < nroom; i++)
        L("r%d %d,%d,%d,%d typ=%d lit=%d doors=%d,%d sub=%d irr=%d", i, (int) rooms[i].lx, (int) rooms[i].ly,
          (int) rooms[i].hx, (int) rooms[i].hy, (int) rooms[i].rtype, (int) rooms[i].rlit, (int) rooms[i].fdoor,
          (int) rooms[i].doorct, (int) rooms[i].nsubrooms, (int) rooms[i].irregular);
    for (i = 0; i < nsubroom; i++)
        L("s%d %d,%d,%d,%d typ=%d lit=%d doors=%d,%d", i, (int) subrooms[i].lx, (int) subrooms[i].ly, (int) subrooms[i].hx,
          (int) subrooms[i].hy, (int) subrooms[i].rtype, (int) subrooms[i].rlit, (int) subrooms[i].fdoor,
          (int) subrooms[i].doorct);
    for (i = 0; i < doorindex; i++)
        L("d%d %d,%d", i, (int) doors[i].x, (int) doors[i].y);

    sd_sec = SDS_OC;
    for (i = 0; i < NUM_OBJECTS && !sd_out; i++) {
        long v[3] = { objects[i].oc_name_known, objects[i].oc_descr_idx, objects[i].oc_pre_discovered };
        sd_mix(v, sizeof v);
        if (objects[i].oc_uname)
            sd_mix(objects[i].oc_uname, strlen(objects[i].oc_uname) + 1);
    }
    for (i = 0; i < NUM_OBJECTS && sd_out; i++)
        L("%d nk=%d d=%d pd=%d %s", i, (int) objects[i].oc_name_known, (int) objects[i].oc_descr_idx,
          (int) objects[i].oc_pre_discovered, objects[i].oc_uname ? objects[i].oc_uname : "-");
    if (st && st->disco) {
        sd_sec = SDS_DISCO;
        int p = 0;
        for (i = 0; i < NUM_OBJECTS && st->disco[i]; i++)
            p += snprintf(b + p, sizeof b - p, " %d", st->disco[i]);
        sd_line();
        if (st->artiexist) {
            p = 0;
            for (i = 0; i <= NROFARTIFACTS; i++)
                p += snprintf(b + p, sizeof b - p, "%d", (int) st->artiexist[i]);
            sd_line();
        }
    }

    sd_sec = SDS_CTX;
    L("ident=%u wiz=%d run=%d trav=%d,%d nopick=%d ff=%d move=%d mv=%d byp=%d warn=%d rnd=%d steth=%ld "
      "trib=%d,%d,%d warntype=%lu,%lu",
      context.ident, (int) context.no_of_wizards, (int) context.run, (int) context.travel, (int) context.travel1,
      (int) context.nopick, (int) context.forcefight, (int) context.move, (int) context.mv,
      (int) context.bypasses, (int) context.warnlevel, (int) context.rndencode,
      (long) context.stethoscope_move, (int) context.tribute.enabled, (int) context.tribute.bookstock,
      (int) context.tribute.Deathnotice,
      (unsigned long) context.warntype.obj, (unsigned long) context.warntype.polyd);

    sd_sec = SDS_LFLAGS;
    L("ft=%d sk=%d shop=%d vault=%d zoo=%d court=%d morgue=%d bee=%d bar=%d temple=%d swamp=%d nt=%d hf=%d nm=%d hm=%d "
      "ss=%d gy=%d sok=%d maze=%d cav=%d arb=%d cm=%d",
      (int) SD_LFL.nfountains, (int) SD_LFL.nsinks, (int) SD_LFL.has_shop, (int) SD_LFL.has_vault,
      (int) SD_LFL.has_zoo, (int) SD_LFL.has_court, (int) SD_LFL.has_morgue, (int) SD_LFL.has_beehive,
      (int) SD_LFL.has_barracks, (int) SD_LFL.has_temple, (int) SD_LFL.has_swamp,
      (int) SD_LFL.noteleport, (int) SD_LFL.hardfloor, (int) SD_LFL.nommap, (int) SD_LFL.hero_memory,
      (int) SD_LFL.shortsighted, (int) SD_LFL.graveyard, (int) SD_LFL.sokoban_rules,
      (int) SD_LFL.is_maze_lev, (int) SD_LFL.is_cavernous_lev, (int) SD_LFL.arboreal,
      (int) SD_LFL.corrmaze);

    sd_sec = SDS_MV;
    for (i = LOW_PM; i < NUMMONS; i++)
        if (mvitals[i].born || mvitals[i].died || mvitals[i].mvflags)
            L("%d %d %d %d", i, (int) mvitals[i].born, (int) mvitals[i].died, (int) mvitals[i].mvflags);

    sd_sec = SDS_LINFO;
    for (i = 0; i < MAXLINFO; i++)
        if (level_info[i].SD_LINFO_FL)
            L("%d %d", i, (int) level_info[i].SD_LINFO_FL);

    unsigned long long tot = 1469598103934665603ULL;
    for (i = 0; i < SDS_NSEC; i++) {
        if (hashes)
            hashes[i] = sd_h[i];
        tot = (tot ^ sd_h[i]) * 1099511628211ULL;
    }
    return tot;
}

const char *sd_section_name(int i)
{
    return i >= 0 && i < SDS_NSEC ? sd_names[i] : NULL;
}

int sd_nsections(void)
{
    return SDS_NSEC;
}

#ifndef SD_FORK
#include "appearance_canon.h"
/* the fork's deliberate glyph observation, recomputed from stock's state: object glyphs show the appearance (the canonical
   twin of the description slot while unidentified; the true type once identified when true glyphs are on), and with
   underfoot glyphs the hero's square shows the top object or terrain unless engulfed, blind or hallucinating */
static int sd_shuffled(int glyph, int true_glyphs)
{
    if (glyph_is_normal_object(glyph)) {
        int o = glyph_to_obj(glyph), nk = objects[o].oc_name_known, d = objects[o].oc_descr_idx;
        if (true_glyphs && nk)
            return glyph;
        return GLYPH_OBJ_OFF + (nk ? d : nle_appearance_canon[d]);
    }
    return glyph;
}

void sd_obs_emulate(short *glyphs, short *inv_glyphs, int ninv, int true_glyphs, int underfoot)
{
    /* stock's port stores GLYPH_OBJ_OFF + oc_descr_idx (its shuffled_glyph, map and inventory alike); the description slots
       are a permutation of the object indices, so invert to the true glyph and map it the fork's way (inventory: the
       appearance mapping alone, no true-glyph exception) */
    static short slot_obj[NUM_OBJECTS];
    int i;
    for (i = 0; i < NUM_OBJECTS; i++)
        slot_obj[objects[i].oc_descr_idx] = (short) i;
#define SD_TRUE(g) (glyph_is_normal_object(g) ? GLYPH_OBJ_OFF + slot_obj[(g) - GLYPH_OBJ_OFF] : (g))
    if (inv_glyphs)
        for (i = 0; i < ninv; i++)
            inv_glyphs[i] = (short) sd_shuffled(SD_TRUE(inv_glyphs[i]), 0);
    if (!glyphs)
        return;
    for (i = 0; i < ROWNO * (COLNO - 1); i++)
        glyphs[i] = (short) sd_shuffled(SD_TRUE(glyphs[i]), true_glyphs);
    if ((!program_state.something_worth_saving && !program_state.in_moveloop) || !iflags.window_inited)
        return; /* out of the game both ports blank the map; the fork's patch is skipped too */
    if (underfoot && u.ux >= 1 && u.ux < COLNO && u.uy >= 0 && u.uy < ROWNO) {
        if (!(u.uswallow || Blind || Hallucination)) { /* else the port's own value stays, as in the fork */
            struct obj *under = vobj_at(u.ux, u.uy);
            int g = under ? obj_to_glyph(under, rn2_on_display_rng) : back_to_glyph(u.ux, u.uy);
            glyphs[u.uy * (COLNO - 1) + (u.ux - 1)] = (short) sd_shuffled(g, true_glyphs);
        }
    }
}
#endif


/* once per game: object names with this game's descriptions, artifact, monster and dungeon names */
void gt_tables(FILE *f)
{
    for (int i = 0; i < NUM_OBJECTS; i++)
        fprintf(f, "OBJ %d %d %s|%s\n", i, (int) objects[i].oc_class, OBJ_NAME(objects[i]) ? OBJ_NAME(objects[i]) : "-",
                OBJ_DESCR(objects[i]) ? OBJ_DESCR(objects[i]) : "-");
    for (int i = 1; i <= NROFARTIFACTS; i++)
        fprintf(f, "ART %d %s\n", i, artiname(i));
    for (int i = 0; i < NUMMONS; i++)
        fprintf(f, "PM %d %s\n", i, mons[i].mname);
    for (int i = 0; i < MAXDUNGEON && dungeons[i].dname[0]; i++)
        fprintf(f, "DGN %d %d %s\n", i, (int) dungeons[i].depth_start, dungeons[i].dname);
}
