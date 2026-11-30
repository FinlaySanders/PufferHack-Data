/* Levels and branches (levels.c): the levels the frame layer told apart (lv_export) labelled with their branch and
 * special level, and each row of a game annotated with its level. tracker/notes/levels.md */
#ifndef CTRACK_LEVELS_H
#define CTRACK_LEVELS_H
#include "jv.h"

typedef struct { const char *branch, *special; } LvClass;
LvClass *lv_classify(Arena *a, Jv *ex, const uint8_t *maps, Jv *lvmsgs);  /* one per node of ex */
void lv_annotate(Arena *a, Jv *ex, const LvClass *cls, Jv *rows);          /* stats lv, branch, special */
#endif
