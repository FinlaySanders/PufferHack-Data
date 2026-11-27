/* track.c on decompressed ttyrecs (the sessions of one game in order): its JSON on stdout. For sanitizers and profilers. */
#include "track.h"
Levels *lv_new(void);
void lv_free(Levels *lv);
void lv_new_session(Levels *lv, int s);

int main(int argc, char **argv) {
    void *h = tk_new(NULL, 0, 1, NULL, NULL, NULL, NULL);
    Levels *lv = lv_new();
    for (int i = 1; i < argc; i++) {
        FILE *f = fopen(argv[i], "rb");
        if (!f) return 1;
        fseek(f, 0, SEEK_END);
        long n = ftell(f);
        rewind(f);
        uint8_t *buf = malloc(n + 1);
        if (fread(buf, 1, n, f) != (size_t)n) return 1;
        fclose(f);
        lv_new_session(lv, i - 1);
        tk_session(h, buf, n, lv, i - 1, argc > 2);
        free(buf);
    }
    int64_t n;
    const char *p = tk_json(h, &n);
    fwrite(p, 1, n, stdout);
    tk_free(h);
    lv_free(lv);
    return 0;
}
