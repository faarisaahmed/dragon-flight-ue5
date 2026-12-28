"""Find, for every island, the piece of real country (ArcticDEM) whose relief agrees best with it.

For each source region, 24 turns and both hands, FFT correlation gives at every shift the squared misfit between the real ground and
(a) the island's pinned spots, (b) weakly its old landform, (c) sea where the island has land, with the vertical scale solved in
closed form, minus a reward for rugged ground.  Ground already lent to another island costs extra.  -> Data/.../fit.json
"""
import json
import os
import sys
import time

import numpy as np
from scipy import fft as sf
from scipy import ndimage

import common as C
import constraints
import isles

G = 40.0       # metres per cell of the search
PAD = 160       # cells of nothing round every region, so an island's box may hang over the edge
KM2 = {"isle_glodfell": 30.0, "isle_hvitserkr": 8.0}
FIT = os.path.join(C.CACHE, "fit.json")


def region(n):
    q = np.load(os.path.join(C.CACHE, f"dem_{n}.npy"), mmap_mode="r")
    k = int(G / 5)
    h, w = (q.shape[0] // k) * k, (q.shape[1] // k) * k
    a = np.asarray(q[:h, :w]).astype(np.float32)
    bad = a < -32000
    a = np.where(bad, 0, a) / 10.0
    a = a.reshape(h // k, k, w // k, k).mean((1, 3))
    bad = bad.reshape(h // k, k, w // k, k).mean((1, 3)) > 0.05
    a[a < 3] = 0
    return a, bad


def parts(M, km2, name):
    """split an island (40 m mask) into pieces of about km2 square km that follow its peninsulas: Lloyd's rounds on walking distance"""
    import heapq
    n = max(1, int(round(M.sum() * (G / 1000) ** 2 / km2)))
    if n == 1:
        return M.astype(np.int32)
    nj, ni = M.shape
    cells = np.argwhere(M)

    def walk(seeds):
        d = np.full(M.shape, 1e9); lab = np.zeros(M.shape, np.int32); h = []
        for k, (a, b) in enumerate(seeds):
            d[a, b] = 0; lab[a, b] = k + 1; h.append((0.0, a, b))
        while h:
            v, a, b = heapq.heappop(h)
            if v > d[a, b]:
                continue
            for dj, di, c in ((0, 1, 1), (1, 0, 1), (0, -1, 1), (-1, 0, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
                y, x = a + dj, b + di
                if 0 <= y < nj and 0 <= x < ni and M[y, x] and v + c < d[y, x]:
                    d[y, x] = v + c; lab[y, x] = lab[a, b]; heapq.heappush(h, (v + c, y, x))
        return d, lab
    seeds = [tuple(cells[len(cells) // 2])]
    while len(seeds) < n:
        d, _ = walk(seeds)
        seeds.append(np.unravel_index(np.argmax(np.where(M & (d < 1e8), d, -1)), M.shape))
    for _ in range(8):
        d, lab = walk(seeds)
        new = []
        for k in range(len(seeds)):
            q = np.argwhere(lab == k + 1)
            c = q.mean(0)
            new.append(tuple(q[np.argmin(((q - c) ** 2).sum(1))]))
        seeds = new
    lab = walk(seeds)[1]
    left = M & (lab == 0)                                     # skerries: the nearest piece
    if left.any():
        j, i = ndimage.distance_transform_edt(lab == 0, return_indices=True)[1]
        lab = np.where(left, lab[j, i], lab)
    return lab


def main():
    only = sys.argv[1:]
    H = C.read_r16(os.path.join(C.OLD, "Heightmap_8129.r16"))
    T, big = isles.tiles(H)
    P = constraints.pins()
    fit = json.load(open(FIT)) if os.path.exists(FIT) else {}
    reg = {}
    for f in sorted(os.listdir(C.CACHE)):
        if f.startswith("dem_"):
            n = f[4:-4]
            a, bad = region(n)
            rug = np.sqrt(np.maximum(ndimage.uniform_filter(a * a, 13) - ndimage.uniform_filter(a, 13) ** 2, 0))
            reg[n] = [np.pad(a, PAD), np.pad(bad, PAD, constant_values=True), np.pad(rug, PAD), np.pad(np.zeros_like(a), PAD)]
    st = G / C.CELL
    for t in T:
        name = t["names"][0] if t["names"] else f"skerry_{t['k']}"
        if t["area"] < 0.05 or (only and name not in only):
            continue
        t0 = time.time()
        j0, j1, i0, i1 = t["box"]
        h = H[j0:j1, i0:i1]
        land = (big[j0:j1, i0:i1] == t["k"]) & (h > 0)
        sm = ndimage.gaussian_filter(np.maximum(h, 0), 25)
        nj, ni = int((j1 - j0) / st), int((i1 - i0) / st)
        jj, ii = (np.arange(nj) + 0.5) * st, (np.arange(ni) + 0.5) * st
        g = np.meshgrid(jj, ii, indexing="ij")
        M = ndimage.map_coordinates(land.astype(np.float32), g, order=1) > 0.5
        Tb = ndimage.map_coordinates(sm, g, order=1)
        W = M * 0.06
        WT = W * Tb
        cnt = np.zeros((nj, ni)); acc = np.zeros((nj, ni))
        for x, z, r, b, kind in P:
            a, c = C.ij(x, z)
            a, c = int((a - j0) / st), int((c - i0) / st)
            if 0 <= a < nj and 0 <= c < ni and M[a, c]:
                jf, i_f = C.ij(x, z)
                v = H[int(round(jf)), int(round(i_f))]
                w = 0.7 if kind in ("perch", "path") else 2.0
                cnt[a, c] += w; acc[a, c] += w * v
        wp = np.minimum(cnt, 2.0)
        W = W + wp
        WT = WT + wp * np.where(cnt > 0, acc / np.maximum(cnt, 1e-6), 0)
        d = ndimage.distance_transform_edt(M) * G
        shore = (~M & (ndimage.distance_transform_edt(~M) * G < 400))
        W0, WT0, M0 = W, WT, M
        lab = parts(M, KM2.get(name, 6.5), name)
        fit[name] = dict(box=t["box"], k=t["k"], parts=[])
        order = sorted(range(1, lab.max() + 1), key=lambda q: -W0[lab == q].sum())
        for part in order:
            M = lab == part
            near = ndimage.distance_transform_edt(~M) * G
            W, WT = W0 * (near < 250), WT0 * (near < 250)
            inner, ring = (M & (d > 120)) * 1.0, (shore & (near < 420)) * 0.015
            ww = W.sum()
            WTT = float((np.where(W > 0, WT ** 2 / np.maximum(W, 1e-9), 0)).sum())
            b = search(reg, name, W, WT, WTT, ww, inner, ring, M)
            fit[name]["parts"].append(dict(src=b[1], flip=b[2], ang=b[3], row=(b[4] - PAD) * G / 5, col=(b[5] - PAD) * G / 5, scale=b[6], cost=b[0], rms=b[7], part=part))
            print(name, part, "km2", round(M.sum() * G * G / 1e6, 1), {k: (round(v, 2) if isinstance(v, float) else v) for k, v in fit[name]["parts"][-1].items()}, f"{time.time() - t0:.0f}s", flush=True)
            a, bad, rug, used = reg[b[1]]
            yy, xx = np.nonzero(M)
            jr, ir = src_index(yy + 0.5, xx + 0.5, nj, ni, b[2], b[3], b[4], b[5])
            jr, ir = np.clip(jr.astype(int), 0, a.shape[0] - 1), np.clip(ir.astype(int), 0, a.shape[1] - 1)
            used[jr, ir] = 1
        np.save(os.path.join(C.CACHE, f"parts_{name}.npy"), lab.astype(np.uint8))
        json.dump(fit, open(FIT, "w"), indent=1)


def search(reg, name, W, WT, WTT, ww, inner, ring, M):
    best = []
    names = isles.SOURCES.get(name, ["horn", "dyra", "faroe"] if name in isles.COLD else ["faroe", "dyra", "horn"])
    for n in names:
        if n not in reg:
            continue
        a, bad, rug, used = reg[n]
        sh = [sf.next_fast_len(s, real=True) for s in a.shape]
        F = lambda q: sf.rfft2(q, sh, workers=4)  # noqa: E731
        f1, f2, fs, fr, fu = F(a), F(a * a), F(np.maximum(40 - a, 0) ** 2), F(rug), F(used * 1.0 + bad * 40.0)
        for flip in (0, 1):
            for ang in range(0, 360, 15):
                def rt(q, order=1):
                    q = q[:, ::-1] if flip else q
                    return ndimage.rotate(q.astype(np.float32), ang, order=order, reshape=True, prefilter=False)
                w_, wt_, in_, ri_, m_ = rt(W), rt(WT), rt(inner), rt(ring), rt(M)
                if w_.shape[0] >= a.shape[0] or w_.shape[1] >= a.shape[1]:
                    continue
                X = lambda fa, q: sf.irfft2(fa * np.conj(sf.rfft2(q, sh, workers=4)), sh, workers=4)[:a.shape[0] - w_.shape[0], :a.shape[1] - w_.shape[1]]  # noqa: E731,B023
                A, B = X(f2, w_ + ri_), X(f1, wt_)
                s = np.clip(B / np.maximum(A, 1e-3), 0.72, 1.25)
                n_in = max(in_.sum(), 1.0)
                cost = (s * s * A - 2 * s * B + WTT) / ww + 1.6 * X(fs, in_) / n_in - 95.0 * X(fr, m_) / m_.sum() + 5000.0 * X(fu, m_) / m_.sum() + 6000.0 * np.maximum(0.9 - s, 0)
                k = int(np.argmin(cost))
                r, c = divmod(k, cost.shape[1])
                best.append((float(cost[r, c]), n, flip, ang, r + w_.shape[0] / 2, c + w_.shape[1] / 2, float(s[r, c]), float((s * s * A - 2 * s * B + WTT)[r, c] / ww) ** 0.5))
    best.sort()
    return best[0]


def src_index(y, x, nj, ni, flip, ang, row, col):
    """island cell (y, x) of an nj x ni box -> source (row, col), the inverse of ndimage.rotate + shift used in the search"""
    if flip:
        x = ni - x
    a = np.radians(ang)
    dy, dx = y - nj / 2, x - ni / 2
    # ndimage.rotate(ang): output o maps to input  R @ (o - c_out) + c_in with R = [[cos, sin], [-sin, cos]]; so o = R^T @ i
    return np.cos(a) * dy - np.sin(a) * dx + row, np.sin(a) * dy + np.cos(a) * dx + col


if __name__ == "__main__":
    main()
