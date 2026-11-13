/* gt_hook.c: message-window putstr capture for gt_replay_msg. Wraps windowprocs.win_putstr; each WIN_MESSAGE string is
 * logged after the original returns, so a message that first waits on --More-- for the previous one is attributed to the
 * input wait where it is on screen. Compiled against the lean headers like gt_dump.c. */
#include "hack.h"
#include "wintty.h"

static void FDECL((*orig_putstr), (winid, int, const char *));
static FILE *sink;

/* "P attr text" for a message that tty displays, "Q attr text" when the message window is stopped (ESC at --More--,
   win/tty/topl.c update_topl skips redotoplin while WIN_STOP: the text never reaches the screen) */
static void
hook_putstr(winid w, int attr, const char *s)
{
    int msg = (w == WIN_MESSAGE), stop;
    orig_putstr(w, attr, s);
    /* after the call: ESC at the --More-- this message waited on also stops it (update_topl tests WIN_STOP after more()) */
    stop = msg && wins[w] && (wins[w]->wflags & WIN_STOP);
    if (sink && msg)
        fprintf(sink, "%c %d %s\n", stop ? 'Q' : 'P', attr, s);
}

void
gt_hook_install(void)
{
    if (windowprocs.win_putstr != hook_putstr) {
        orig_putstr = windowprocs.win_putstr;
        windowprocs.win_putstr = hook_putstr;
    }
}

void
gt_hook_sink(FILE *f)
{
    sink = f;
}
