/* prints mons[] (name, mlet, mresists, mflags1-3, attack damage types, geno, difficulty, cnutrit, maligntyp, cwt, msound, msize) as TSV */
#include <stdio.h>
#include "config.h"
#include "permonst.h"
#include "monsym.h"
extern struct permonst mons[];
int main(void)
{
    int i, j;
    for (i = 0; mons[i].mlet; i++) {
        struct permonst *m = &mons[i];
        printf("%d\t%s\t%d\t%u\t%lu\t%lu\t%u\t", i, m->mname, m->mlet, m->mresists, m->mflags1, m->mflags2, m->mflags3);
        for (j = 0; j < NATTK; j++)
            printf("%d%s", m->mattk[j].adtyp, j + 1 < NATTK ? "," : "\t");
        printf("%u\t%d\t%d\t%d\t%d\t%d\t%d\n", m->geno, m->difficulty, m->cnutrit, m->maligntyp, m->cwt, m->msound, m->msize);
    }
    return 0;
}
