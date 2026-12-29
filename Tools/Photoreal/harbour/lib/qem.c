/* Edge collapse after Garland and Heckbert in 8 dimensions (metres of position, of texture and of colour). A vertex is only ever moved onto a neighbour,
   so every remaining vertex keeps its own normal, UV and colour. Vertices on open borders and on UV seams (doubled there) never move: no cracks. */
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define N 8
#define NQ 45
typedef struct { double c; int u, v, su, sv; } H;
static H *hp; static long hn, hc;
static void push(H h) {
    if (hn == hc) { hc = hc ? hc * 2 : 1 << 16; hp = realloc(hp, hc * sizeof(H)); }
    long i = hn++;
    while (i && hp[(i - 1) / 2].c > h.c) { hp[i] = hp[(i - 1) / 2]; i = (i - 1) / 2; }
    hp[i] = h;
}
static H pop(void) {
    H r = hp[0], l = hp[--hn]; long i = 0, k;
    while ((k = 2 * i + 1) < hn) { if (k + 1 < hn && hp[k + 1].c < hp[k].c) k++; if (hp[k].c >= l.c) break; hp[i] = hp[k]; i = k; }
    hp[i] = l; return r;
}
static void addq(double *Q, const double *p, const double *q, const double *r) {
    double e1[N], e2[N], l = 0, d = 0; int i, j, k = 0;
    for (i = 0; i < N; i++) { e1[i] = q[i] - p[i]; l += e1[i] * e1[i]; }
    if (l < 1e-18) return;
    double a1 = sqrt(l); for (i = 0; i < N; i++) e1[i] /= a1;
    for (i = 0; i < N; i++) { e2[i] = r[i] - p[i]; d += e1[i] * e2[i]; }
    for (l = 0, i = 0; i < N; i++) { e2[i] -= d * e1[i]; l += e2[i] * e2[i]; }
    if (l < 1e-18) return;
    double a2 = sqrt(l), w = a1 * a2 / 2, p1 = 0, p2 = 0, pp = 0;
    for (i = 0; i < N; i++) { e2[i] /= a2; }
    for (i = 0; i < N; i++) { p1 += p[i] * e1[i]; p2 += p[i] * e2[i]; pp += p[i] * p[i]; }
    for (i = 0; i < N; i++) for (j = i; j < N; j++) Q[k++] += w * ((i == j) - e1[i] * e1[j] - e2[i] * e2[j]);
    for (i = 0; i < N; i++) Q[k++] += w * (p1 * e1[i] + p2 * e2[i] - p[i]);
    Q[k] += w * (pp - p1 * p1 - p2 * p2);
}
static double ev(const double *A, const double *B, const double *x) {
    double s = 0; int k = 0;
    for (int i = 0; i < N; i++) for (int j = i; j < N; j++, k++) s += (i == j ? 1 : 2) * (A[k] + B[k]) * x[i] * x[j];
    for (int i = 0; i < N; i++, k++) s += 2 * (A[k] + B[k]) * x[i];
    return s + A[k] + B[k];
}
static int *hd, *nx;                       /* corner lists: corner c = 3 t + i */
static int *T; static const double *X; static double *Q; static int *st, *mk; static int mm;
static void nrm(const double *a, const double *b, const double *c, double *n) {
    double u[3], v[3]; for (int i = 0; i < 3; i++) { u[i] = b[i] - a[i]; v[i] = c[i] - a[i]; }
    n[0] = u[1] * v[2] - u[2] * v[1]; n[1] = u[2] * v[0] - u[0] * v[2]; n[2] = u[0] * v[1] - u[1] * v[0];
}
static int ok(int u, int v) {
    int m1 = ++mm, m2, com = 0, sh = 0, c;
    for (c = hd[u]; c >= 0; c = nx[c]) { int t = c / 3; for (int i = 0; i < 3; i++) mk[T[3 * t + i]] = m1; }
    m2 = ++mm;
    for (c = hd[v]; c >= 0; c = nx[c]) { int t = c / 3; for (int i = 0; i < 3; i++) { int w = T[3 * t + i]; if (w != u && w != v && mk[w] == m1) { com++; mk[w] = m2; } } }
    for (c = hd[u]; c >= 0; c = nx[c]) {
        int t = c / 3, i = c % 3, b = T[3 * t + (i + 1) % 3], d = T[3 * t + (i + 2) % 3];
        if (b == v || d == v) { sh++; continue; }
        double n0[3], n1[3]; nrm(X + N * u, X + N * b, X + N * d, n0); nrm(X + N * v, X + N * b, X + N * d, n1);
        double a = 0, l0 = 0, l1 = 0; for (int k = 0; k < 3; k++) { a += n0[k] * n1[k]; l0 += n0[k] * n0[k]; l1 += n1[k] * n1[k]; }
        if (l1 < 1e-16 || a < .35 * sqrt(l0 * l1)) return 0;
        double e = 0; for (int k = 0; k < 3; k++) { double x = X[N * b + k] - X[N * d + k], y = X[N * v + k] - X[N * b + k], z = X[N * v + k] - X[N * d + k]; e = fmax(e, 0); e += x * x + y * y + z * z; }
        if (sqrt(l1) < .012 * e) return 0;                                       /* no slivers */
    }
    return sh == 2 && com == 2;
}
/* tri is rewritten in place; -> new number of triangles */
long qem(double *x, long nv, int *tri, long nt, long target, double maxerr) {
    X = x; T = tri; hn = 0;
    Q = calloc(nv * NQ, sizeof(double)); hd = malloc(nv * 4); nx = malloc(nt * 12); st = calloc(nv, 4); mk = calloc(nv, 4); mm = 0;
    char *lock = calloc(nv, 1), *dead = calloc(nt, 1); int *cnt = calloc(nv, 4);
    memset(hd, 255, nv * 4);
    for (long t = 0; t < nt; t++) for (int i = 0; i < 3; i++) { int v = tri[3 * t + i]; nx[3 * t + i] = hd[v]; hd[v] = 3 * t + i; }
    for (long t = 0; t < nt; t++) for (int i = 0; i < 3; i++) addq(Q + NQ * (long)tri[3 * t + i], x + N * (long)tri[3 * t], x + N * (long)tri[3 * t + 1], x + N * (long)tri[3 * t + 2]);
    for (long v = 0; v < nv; v++) {                                              /* closed fan: every neighbour seen twice */
        int c; for (c = hd[v]; c >= 0; c = nx[c]) for (int i = 0; i < 3; i++) cnt[tri[c / 3 * 3 + i]] = 0;
        for (c = hd[v]; c >= 0; c = nx[c]) for (int i = 0; i < 3; i++) cnt[tri[c / 3 * 3 + i]]++;
        for (c = hd[v]; c >= 0; c = nx[c]) for (int i = 0; i < 3; i++) { int w = tri[c / 3 * 3 + i]; if (w != v && cnt[w] != 2) lock[v] = 1; }
    }
    for (long t = 0; t < nt; t++) for (int i = 0; i < 3; i++) {
        int u = tri[3 * t + i], v = tri[3 * t + (i + 1) % 3];
        if (!lock[u]) push((H){ev(Q + NQ * (long)u, Q + NQ * (long)v, x + N * (long)v), u, v, 0, 0});
    }
    long left = nt; double me2 = maxerr;
    while (left > target && hn) {
        H h = pop(); int u = h.u, v = h.v;
        if (st[u] != h.su || st[v] != h.sv || st[u] < 0 || st[v] < 0) continue;
        if (h.c > me2) break;
        if (!ok(u, v)) continue;
        for (int c = hd[u], n; c >= 0; c = n) {
            n = nx[c]; int t = c / 3;
            if (tri[3 * t] == v || tri[3 * t + 1] == v || tri[3 * t + 2] == v) {
                dead[t] = 1; left--;
                for (int i = 0; i < 3; i++) { int w = tri[3 * t + i]; if (w == u) continue; int *p = &hd[w]; while (*p != 3 * t + i) p = &nx[*p]; *p = nx[*p]; }
            } else { tri[c] = v; nx[c] = hd[v]; hd[v] = c; }
        }
        for (int k = 0; k < NQ; k++) Q[NQ * (long)v + k] += Q[NQ * (long)u + k];
        hd[u] = -1; st[u] = -1; st[v]++;
        for (int c = hd[v]; c >= 0; c = nx[c]) for (int i = 0; i < 3; i++) {
            int w = tri[c / 3 * 3 + i]; if (w == v) continue;
            if (!lock[w]) push((H){ev(Q + NQ * (long)w, Q + NQ * (long)v, x + N * (long)v), w, v, st[w], st[v]});
            if (!lock[v]) push((H){ev(Q + NQ * (long)w, Q + NQ * (long)v, x + N * (long)w), v, w, st[v], st[w]});
        }
    }
    long m = 0;
    for (long t = 0; t < nt; t++) if (!dead[t]) { memmove(tri + 3 * m, tri + 3 * t, 12); m++; }
    free(Q); free(hd); free(nx); free(st); free(mk); free(lock); free(dead); free(cnt); free(hp); hp = 0; hc = 0;
    return m;
}
