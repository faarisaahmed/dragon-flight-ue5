// Hydrology and slope processes for the terrain pass. Build: clang -O3 -ffast-math -shared -o land.dylib land.c  (land.py does it)
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <dispatch/dispatch.h>
typedef float f32; typedef int32_t i32; typedef uint8_t u8;
static const int DJ[8] = {-1,-1,-1,0,0,1,1,1}, DI[8] = {-1,0,1,-1,1,-1,0,1};
static const f32 DD[8] = {1.41421356f,1,1.41421356f,1,1,1.41421356f,1,1.41421356f};

// ---- priority flood: filled surface, receiver of every land cell, cells in flood order (downstream first) ----
typedef struct { f32 z; i32 k; } Node;
static void up(Node *h, i32 i) { Node v = h[i]; while (i > 0) { i32 p = (i - 1) >> 1; if (h[p].z <= v.z) break; h[i] = h[p]; i = p; } h[i] = v; }
static void down(Node *h, i32 n, i32 i) { Node v = h[i]; for (;;) { i32 c = 2 * i + 1; if (c >= n) break; if (c + 1 < n && h[c + 1].z < h[c].z) c++; if (h[c].z >= v.z) break; h[i] = h[c]; i = c; } h[i] = v; }

// sea: u8 mask of outlets. fill: out. rec: out (-1 at outlets). ord: out; returns the number of ordered cells
i32 flood(const f32 *h, const u8 *sea, i32 nj, i32 ni, f32 *fill, i32 *rec, i32 *ord) {
    i32 N = nj * ni, hn = 0, no = 0;
    Node *hp = malloc(sizeof(Node) * (size_t)(N + 1)); u8 *seen = calloc(N, 1);
    for (i32 k = 0; k < N; k++) { fill[k] = h[k]; rec[k] = -1; if (sea[k]) seen[k] = 1; }
    for (i32 k = 0; k < N; k++) if (!sea[k]) {
        i32 j = k / ni, i = k % ni; int edge = (j == 0 || i == 0 || j == nj - 1 || i == ni - 1), out = -1;
        if (!edge) for (int d = 0; d < 8; d++) { i32 q = (j + DJ[d]) * ni + i + DI[d]; if (sea[q]) { out = q; break; } }
        if (edge || out >= 0) { seen[k] = 1; rec[k] = out; hp[hn].z = h[k]; hp[hn].k = k; up(hp, hn++); }
    }
    while (hn) {
        Node c = hp[0]; hp[0] = hp[--hn]; if (hn) down(hp, hn, 0);
        ord[no++] = c.k;
        i32 j = c.k / ni, i = c.k % ni;
        for (int d = 0; d < 8; d++) {
            i32 b = j + DJ[d], a = i + DI[d]; if (b < 0 || a < 0 || b >= nj || a >= ni) continue;
            i32 q = b * ni + a; if (seen[q]) continue;
            seen[q] = 1; rec[q] = c.k; fill[q] = h[q] > c.z ? h[q] : c.z; hp[hn].z = fill[q]; hp[hn].k = q; up(hp, hn++);
        }
    }
    // steepest descent where the ground itself falls (the flood's parent only crosses the hollows)
    for (i32 k = 0; k < N; k++) if (!sea[k] && rec[k] >= 0 && fill[k] <= h[k]) {
        i32 j = k / ni, i = k % ni; f32 best = 0; i32 br = -1;
        for (int d = 0; d < 8; d++) { i32 b = j + DJ[d], a = i + DI[d]; if (b < 0 || a < 0 || b >= nj || a >= ni) continue; i32 q = b * ni + a; f32 hq = sea[q] ? 0.f : fill[q]; f32 s = (fill[k] - hq) / DD[d]; if (s > best) { best = s; br = q; } }
        if (br >= 0) rec[k] = br;
    }
    free(hp); free(seen); return no;
}
// catchment (cells), given receivers; a topological pass by in-degree (steepest receivers may not follow the flood order)
i32 accumulate(const i32 *rec, const u8 *sea, i32 N, const f32 *rain, f32 *acc, i32 *topo) {
    u8 *deg = calloc(N, 1); i32 n = 0, head = 0;
    for (i32 k = 0; k < N; k++) { acc[k] = sea[k] ? 0 : (rain ? rain[k] : 1.f); if (!sea[k] && rec[k] >= 0) deg[rec[k]]++; }
    for (i32 k = 0; k < N; k++) if (!sea[k] && !deg[k]) topo[n++] = k;
    while (head < n) { i32 k = topo[head++], r = rec[k]; if (r >= 0) { acc[r] += acc[k]; if (!--deg[r] && !sea[r]) topo[n++] = r; } }
    free(deg); return n;
}
// Cut every pit shallower than `deep` (keep = lake cells): the bed never rises downstream. topo is upstream first.
void breach(f32 *h, const i32 *rec, const i32 *topo, i32 n, const u8 *sea, const u8 *keep, const f32 *w, f32 eps) {
    for (i32 t = 0; t < n; t++) { i32 k = topo[t], r = rec[k]; if (r < 0 || sea[r] || keep[r]) continue; f32 lim = h[k] - eps; if (h[r] > lim) h[r] = h[r] + (lim - h[r]) * w[r]; }
}
// ---- stream power, implicit (Braun & Willett): topo upstream first, so walk it backwards ----
void spl(f32 *h, const i32 *rec, const i32 *topo, i32 n, const u8 *sea, i32 ni, const f32 *acc, const f32 *K, f32 m, f32 cell, f32 dt) {
    for (i32 t = n - 1; t >= 0; t--) { i32 k = topo[t], r = rec[k]; if (r < 0) continue; f32 hr = sea[r] ? 0.f : h[r]; if (h[k] <= hr) continue;
        f32 dist = (abs(r - k) == 1 || abs(r - k) == ni) ? cell : cell * 1.41421356f; f32 c = K[k] * dt * powf(acc[k] * cell * cell, m) / dist; f32 nh = (h[k] + c * hr) / (1 + c); h[k] = nh; }
}
// ---- talus: material steeper than tan slides to the lowest neighbours; loose gains what falls ----
void talus(f32 *h, f32 *loose, const f32 *tanmax, const f32 *w, i32 nj, i32 ni, f32 cell, i32 iters, f32 rate) {
    size_t N = (size_t)nj * ni; f32 *d = malloc(N * 4);
    for (i32 it = 0; it < iters; it++) {
        memset(d, 0, N * 4);
        for (i32 j = 1; j < nj - 1; j++) for (i32 i = 1; i < ni - 1; i++) {
            i32 k = j * ni + i; if (w[k] <= 0) continue; f32 ex[8], s = 0, mx = 0;
            for (int q = 0; q < 8; q++) { i32 b = k + DJ[q] * ni + DI[q]; f32 e = h[k] - h[b] - tanmax[k] * cell * DD[q]; ex[q] = e > 0 && w[b] > 0 ? e : 0; s += ex[q]; if (ex[q] > mx) mx = ex[q]; }
            if (s <= 0) continue; f32 mv = mx * rate * w[k]; if (mv > 3.f) mv = 3.f; d[k] -= mv; for (int q = 0; q < 8; q++) if (ex[q] > 0) d[k + DJ[q] * ni + DI[q]] += mv * ex[q] / s;
        }
        for (size_t k = 0; k < N; k++) { h[k] += d[k]; if (loose) { loose[k] += d[k]; if (loose[k] < 0) loose[k] = 0; } }
    }
    free(d);
}
// ---- droplets ----
static inline uint32_t rng(uint32_t *s) { uint32_t x = *s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
static inline f32 rf(uint32_t *s) { return (rng(s) & 0xFFFFFF) / 16777216.f; }
typedef struct { f32 inertia, cap, minslope, erode, depo, evap, grav; i32 radius, life; } DP;
void droplets(f32 *h, f32 *sed, const f32 *soft, const u8 *sea, i32 nj, i32 ni, f32 cell, int64_t count, uint32_t seed, const DP *p) {
    int R = p->radius, nb = 0; int bj[256], bi[256]; f32 bw[256], sw = 0;
    for (int b = -R; b <= R; b++) for (int a = -R; a <= R; a++) { f32 q = 1 - sqrtf(a * a + b * b) / (R + 0.5f); if (q > 0) { bj[nb] = b; bi[nb] = a; bw[nb++] = q; sw += q; } }
    for (int q = 0; q < nb; q++) bw[q] /= sw;
    for (int64_t t = 0; t < count; t++) {
        uint32_t s = seed * 2654435761u + (uint32_t)t * 1664525u + 1013904223u; if (!s) s = 1; rng(&s); rng(&s);
        f32 x = R + 1 + rf(&s) * (ni - 2 * R - 4), y = R + 1 + rf(&s) * (nj - 2 * R - 4), dx = 0, dy = 0, v = 1, w = 1, c = 0;
        if (sea[(i32)y * ni + (i32)x]) continue;
        for (int l = 0; l < p->life; l++) {
            i32 i = (i32)x, j = (i32)y; f32 u = x - i, z = y - j; i32 k = j * ni + i;
            f32 a = h[k], b = h[k + 1], e = h[k + ni], g = h[k + ni + 1];
            f32 gx = (b - a) * (1 - z) + (g - e) * z, gy = (e - a) * (1 - u) + (g - b) * u, h0 = a * (1 - u) * (1 - z) + b * u * (1 - z) + e * (1 - u) * z + g * u * z;
            dx = dx * p->inertia - gx * (1 - p->inertia); dy = dy * p->inertia - gy * (1 - p->inertia); f32 q = sqrtf(dx * dx + dy * dy); if (q < 1e-7f) break; dx /= q; dy /= q;
            x += dx; y += dy; if (x < R + 1 || y < R + 1 || x > ni - R - 3 || y > nj - R - 3) break;
            i32 i2 = (i32)x, j2 = (i32)y, k2 = j2 * ni + i2; if (sea[k2]) break; f32 u2 = x - i2, z2 = y - j2;
            f32 h1 = h[k2] * (1 - u2) * (1 - z2) + h[k2 + 1] * u2 * (1 - z2) + h[k2 + ni] * (1 - u2) * z2 + h[k2 + ni + 1] * u2 * z2, dh = h1 - h0;
            f32 sl = -dh / cell; f32 C = fmaxf(sl, p->minslope) * v * w * p->cap;
            if (c > C || dh > 0) { f32 m = dh > 0 ? fminf(dh, c) : (c - C) * p->depo; c -= m; h[k] += m * (1 - u) * (1 - z); h[k + 1] += m * u * (1 - z); h[k + ni] += m * (1 - u) * z; h[k + ni + 1] += m * u * z; if (sed) sed[k] += m; }
            else { f32 m = fminf((C - c) * p->erode * soft[k], -dh); for (int r = 0; r < nb; r++) { i32 kk = (j + bj[r]) * ni + i + bi[r]; f32 mm = m * bw[r]; h[kk] -= mm; } c += m; }
            v = sqrtf(fmaxf(0.f, v * v + fmaxf(-dh, -1.f) * p->grav)); if (v > 6) v = 6; w *= 1 - p->evap;
        }
    }
}
// ---- bicubic sample of an int16 decimetre map ----
void sample(const int16_t *q, i32 nj, i32 ni, const f32 *y, const f32 *x, i32 n, f32 *out) {
    dispatch_apply(16, dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^(size_t t) {
        for (i32 k = (i32)((int64_t)n * t / 16); k < (i32)((int64_t)n * (t + 1) / 16); k++) {
            f32 fy = floorf(y[k]), fx = floorf(x[k]), v = y[k] - fy, u = x[k] - fx; i32 j = (i32)fy, i = (i32)fx; f32 r = 0;
            f32 wy[4] = {-.5f*v+v*v-.5f*v*v*v, 1-2.5f*v*v+1.5f*v*v*v, .5f*v+2*v*v-1.5f*v*v*v, -.5f*v*v+.5f*v*v*v}, wx[4] = {-.5f*u+u*u-.5f*u*u*u, 1-2.5f*u*u+1.5f*u*u*u, .5f*u+2*u*u-1.5f*u*u*u, -.5f*u*u+.5f*u*u*u};
            for (int b = 0; b < 4; b++) for (int a = 0; a < 4; a++) { i32 jj = j + b - 1, ii = i + a - 1; jj = jj < 0 ? 0 : jj >= nj ? nj - 1 : jj; ii = ii < 0 ? 0 : ii >= ni ? ni - 1 : ii; int16_t s = q[(size_t)jj * ni + ii]; r += wy[b] * wx[a] * (s < -32000 ? 0.f : s * 0.1f); }
            out[k] = r; } });
}
// ---- quilting: a periodic hex lattice of turned and shifted copies of one scan (offline hex tiling), the higher ground winning at the seams ----
// src: ch channels f32, sn x sn, wraps. cnx, cny(sn px = canvas px). normal xy live in channels nc, nc+1 (0-centred). hc = height channel
static inline uint32_t hh(int a, int b, uint32_t s) { uint32_t h = (uint32_t)a * 73856093u ^ (uint32_t)b * 19349663u ^ s * 83492791u; h ^= h >> 13; h *= 1274126177u; h ^= h >> 16; h *= 2654435761u; return h ^ (h >> 15); }
void quilt(const f32 *src, i32 sn, i32 ch, i32 nc, i32 hc, f32 *out, i32 n, i32 cells, uint32_t seed, f32 maxrot, f32 sharp, f32 hk) {
    dispatch_apply(64, dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^(size_t t) {
        i32 rows = cells + (cells & 1);                                       // even, so the offset rows wrap
        for (i32 y = n * t / 64; y < (i32)(n * (t + 1) / 64); y++) for (i32 x = 0; x < n; x++) {
            f32 u = (x + .5f) / n * cells, v = (y + .5f) / n * rows, W = 0; f32 acc[16]; f32 w[9], smp[9][16]; int m = 0; f32 hmax = -1e9f;
            i32 j0 = (i32)floorf(v);
            for (int dj = -1; dj <= 1; dj++) { i32 j = j0 + dj; f32 sh = (j & 1) ? .5f : 0.f; i32 i0 = (i32)floorf(u - sh);
                for (int di = 0; di <= 1; di++) { i32 i = i0 + di; if (dj == 0 && 0) continue; f32 cx = i + sh, cy = j + .5f; f32 dx = u - cx, dy = (v - cy); f32 d = sqrtf(dx * dx + dy * dy * .9f); f32 q = 1.f - d / 1.02f; if (q <= 0) continue;
                    i32 wi = ((i % cells) + cells) % cells, wj = ((j % rows) + rows) % rows; uint32_t h = hh(wi, wj, seed);
                    f32 a = ((h & 0xFFFF) / 65535.f * 2 - 1) * maxrot, ca = cosf(a), sa = sinf(a); f32 px = dx / cells * n, py = dy / rows * n; f32 sx = ca * px - sa * py + (h >> 16) % sn, sy = sa * px + ca * py + (hh(wj, wi, seed + 9) >> 8) % sn;
                    i32 ix = (i32)floorf(sx), iy = (i32)floorf(sy); f32 fx = sx - ix, fy = sy - iy; ix = ((ix % sn) + sn) % sn; iy = ((iy % sn) + sn) % sn; i32 ix1 = ix + 1 == sn ? 0 : ix + 1, iy1 = iy + 1 == sn ? 0 : iy + 1;
                    const f32 *A = src + ((size_t)iy * sn + ix) * ch, *B = src + ((size_t)iy * sn + ix1) * ch, *C = src + ((size_t)iy1 * sn + ix) * ch, *D = src + ((size_t)iy1 * sn + ix1) * ch;
                    for (int c = 0; c < ch; c++) smp[m][c] = (A[c] * (1 - fx) + B[c] * fx) * (1 - fy) + (C[c] * (1 - fx) + D[c] * fx) * fy;
                    f32 nx = smp[m][nc], ny = -smp[m][nc + 1]; smp[m][nc] = ca * nx + sa * ny; smp[m][nc + 1] = -(-sa * nx + ca * ny);     // turned back (image y runs down)
                    w[m] = powf(q, sharp); m++; } }
            for (int c = 0; c < ch; c++) acc[c] = 0; (void)hmax;
            for (int k = 0; k < m; k++) { f32 q = w[k] * expf(hk * (smp[k][hc] - .5f)); W += q; for (int c = 0; c < ch; c++) acc[c] += q * smp[k][c]; }
            f32 *o = out + ((size_t)y * n + x) * ch; for (int c = 0; c < ch; c++) o[c] = acc[c] / W;
        } });
}
// ---- landscape evolution: implicit stream power whose hardness follows the lava pile. zt = height + tilt; ktab[] = erodibility per metre of zt (from z0) ----
void spl_strata(f32 *h, const i32 *rec, const i32 *topo, i32 n, const u8 *sea, i32 ni, const f32 *acc, const f32 *K, const f32 *tilt, const f32 *ktab, i32 nt, f32 z0, f32 m, f32 cell, f32 dt) {
    for (i32 t = n - 1; t >= 0; t--) { i32 k = topo[t], r = rec[k]; if (r < 0) continue; f32 hr = sea[r] ? 0.f : h[r]; if (h[k] <= hr) continue;
        f32 dist = (abs(r - k) == 1 || abs(r - k) == ni) ? cell : cell * 1.41421356f; i32 q = (i32)(h[k] + tilt[k] - z0); q = q < 0 ? 0 : q >= nt ? nt - 1 : q;
        f32 c = K[k] * ktab[q] * dt * powf(acc[k] * cell * cell, m) / dist; h[k] = (h[k] + c * hr) / (1 + c); }
}
// ---- |grad G| = m by fast sweeping: G holds its sources on entry (big where unknown); lower envelope, isotropic ----
void eikonal(f32 *G, const f32 *m, const u8 *block, i32 nj, i32 ni, f32 cell, i32 rounds) {
    for (i32 it = 0; it < rounds * 4; it++) {
        int fj = it & 1, fi = (it >> 1) & 1;
        for (i32 a = 0; a < nj; a++) { i32 j = fj ? nj - 1 - a : a; f32 *g = G + (size_t)j * ni; const f32 *mm = m + (size_t)j * ni; const u8 *bl = block + (size_t)j * ni;
            for (i32 b = 0; b < ni; b++) { i32 i = fi ? ni - 1 - b : b; if (bl[i]) continue;
                f32 l = i > 0 ? g[i - 1] : 1e9f, r = i < ni - 1 ? g[i + 1] : 1e9f, u = j > 0 ? g[i - ni] : 1e9f, d = j < nj - 1 ? g[i + ni] : 1e9f;
                f32 x = l < r ? l : r, y = u < d ? u : d; if (x > y) { f32 t = x; x = y; y = t; } f32 f = mm[i] * cell, s;
                if (x > 5e8f) continue; if (y - x >= f) s = x + f; else { f32 q = 2 * f * f - (x - y) * (x - y); s = 0.5f * (x + y + sqrtf(q > 0 ? q : 0)); }
                if (s < g[i]) g[i] = s; } } }
}
