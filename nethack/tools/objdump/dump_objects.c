/* prints objects[] (name, desc, class, oprop, armcat, known, magic, charged, uses_known, material, skill, ..., prob, delay, nutrition) as TSV */
#include <stdio.h>
#include "config.h"
#include "obj.h"
#include "objclass.h"
#include "prop.h"
#include "skills.h"
extern struct objclass objects[];
extern struct objdescr obj_descr[];
int main(void)
{
    int i;
    for (i = 0; obj_descr[i].oc_name || obj_descr[i].oc_descr; i++) {
        struct objclass *o = &objects[i];
        printf("%d\t%s\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n", i,
               obj_descr[i].oc_name ? obj_descr[i].oc_name : "",
               obj_descr[i].oc_descr ? obj_descr[i].oc_descr : "",
               o->oc_class, o->oc_oprop, o->oc_armcat, o->oc_name_known, o->oc_magic,
               o->oc_charged, o->oc_uses_known, o->oc_material, o->oc_skill, o->oc_merge, o->oc_unique, o->oc_oc1, o->oc_cost, o->oc_weight, o->oc_prob, o->oc_delay, o->oc_nutrition);
    }
    return 0;
}
