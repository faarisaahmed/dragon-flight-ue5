// first-fit placing of cell masks in a square of G x G cells, largest first. returns the number placed (n if all fit)
#include <stdlib.h>
#include <string.h>
int place(int G, int n, const int *order, const int *st, const int *a, const int *b, unsigned char *occ, int *pos) {
    int *hint = calloc(64, sizeof(int));        // small charts of one size go on from where the last one went
    for (int q = 0; q < n; q++) {
        int t = order[q], s = st[t], c = st[t + 1] - s, wi = 0, wj = 0;
        if (!c) continue;
        for (int k = 0; k < c; k++) { if (a[s + k] > wi) wi = a[s + k]; if (b[s + k] > wj) wj = b[s + k]; }
        int hc = c < 64 ? c : 0, f = -1;
        for (int p = hc ? hint[hc] : 0; p < (G - wi) * G; p++) {
            int y = p % G;
            if (y + wj >= G) continue;
            const unsigned char *o = occ + p;
            int k = 0;
            for (; k < c; k++) if (o[a[s + k] * G + b[s + k]]) break;
            if (k == c) { f = p; break; }
        }
        if (f < 0) { free(hint); return q; }
        if (hc) hint[hc] = f;
        for (int k = 0; k < c; k++) occ[f + a[s + k] * G + b[s + k]] = 1;
        pos[2 * t] = f / G; pos[2 * t + 1] = f % G;
    }
    free(hint);
    return n;
}
