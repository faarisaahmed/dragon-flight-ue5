"""Carved boards. Strands are drawn as curves, cross over and under by turns, get a rounded double-contoured section and are cut 14 mm deep into the
board; the height map is baked to its own set (TB_Carve) and is also what the boards' geometry is displaced by.
Sheet: four strips .40 m wide and 1.60 m long, each repeating along its length.
  0 Borre ring-chain (wind boards)   1 Jelling ribbon with tendrils and spirals (door posts)   2 small ring-chain (lintels)   3 plain wood"""
import json
import os

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

W, LEN, DEPTH, NPX = .40, 1.60, .014, 2048
HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
F = os.path.join(PR, "_cache", "timber", "carve_height.npz")


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ringchain(n=5, amp=.128, ring=.092, hw=.0165):
    """metres; period LEN / n. -> [(x, y, half width, closed ring?)]"""
    p = LEN / n
    y = (np.arange(1300) + .37) * LEN / 1300
    s = np.sin(np.pi * y / p)
    out = [(amp * s * (s * s + .035) ** -.14 * (1 if k else -1), y, hw, False) for k in (0, 1)]
    if n % 2:                                                       # odd number of half turns: the two strands change places over the seam
        a, b = out
        out = [(np.r_[a[0], b[0]], np.r_[y, y + LEN], hw, False)]
    a = np.linspace(0, 2 * np.pi, 300, endpoint=False)
    for k in range(n):
        q = (np.abs(np.cos(a)) ** 2.6 + np.abs(np.sin(a)) ** 2.6) ** (-1 / 2.6)     # squarish rings
        c, d = np.cos(a) * q, np.sin(a) * q
        out.append((ring * (c - d) / 1.42, k * p + .42 * p * (c + d) / 1.42, hw * .74, True))
    return out


def jelling():
    n = 2
    p = LEN / n
    y = (np.arange(1400) + .37) * LEN / 1400
    t = 2 * np.pi * y / p
    out = [(.088 * np.sin(t) + .012 * np.sin(3 * t), y + .034 * np.sin(2 * t), .0300, False)]                       # the body
    out.append((-.122 * np.sin(t + .15) + .020 * np.sin(2 * t), y + .020 * np.sin(2 * t + 1), .0095, False))          # tendril against it
    a = np.linspace(0, 2 * np.pi, 300, endpoint=False)
    for k in range(2 * n):                                                                                      # loops thrown round the body at every bend
        s = 1 if k % 2 == 0 else -1
        cy = (k + .5) * p / 2
        out.append((s * (.060 + .066 * np.cos(a)), cy + .125 * np.sin(a) + s * .04 * np.cos(a), .0088, True))
        b = np.linspace(0, 2 * np.pi, 200, endpoint=False)                                                       # a small knot in the hollow of the bend
        out.append((-s * (.100 + .040 * np.cos(b)), cy + .070 * np.sin(b) * (1 - .35 * np.cos(b)), .0070, True))
    return out


def _cross(st_):
    """crossings between all strands: [(i, s_index, j, t_index)] with closed / periodic curves"""
    segs = []
    for i, (x, y, w, ring) in enumerate(st_):
        L = LEN if ring or y.max() - y.min() < LEN * 1.05 else 2 * LEN
        q = np.column_stack([x, y])
        nx = np.vstack([q[1:], q[:1] + ([0, 0] if ring else [0, L])])
        for off in (-2 * LEN, -LEN, 0, LEN, 2 * LEN):
            segs.append((i, np.arange(len(q)), q + [0, off], nx + [0, off]))
    I = np.concatenate([np.full(len(s[1]), s[0]) for s in segs]); K = np.concatenate([s[1] for s in segs])
    A, B = np.vstack([s[2] for s in segs]), np.vstack([s[3] for s in segs])
    base = np.where((A[:, 1] >= 0) & (A[:, 1] < LEN))[0]
    tr = cKDTree((A + B) / 2)
    out = set()
    for a in base:
        for b in tr.query_ball_point((A[a] + B[a]) / 2, .006):
            if (I[a], K[a]) >= (I[b], K[b]) or (I[a] == I[b] and min(abs(K[a] - K[b]), len(st_[I[a]][0]) - abs(K[a] - K[b])) < 8):
                continue
            r, s = B[a] - A[a], B[b] - A[b]
            d = r[0] * s[1] - r[1] * s[0]
            if abs(d) < 1e-14:
                continue
            q = A[b] - A[a]
            t, u = (q[0] * s[1] - q[1] * s[0]) / d, (q[0] * r[1] - q[1] * r[0]) / d
            if 0 <= t < 1 and 0 <= u < 1:
                out.add((int(I[a]), int(K[a]), int(I[b]), int(K[b])))
    return sorted(out)


def heights(st_):
    """+1 over, -1 under at each crossing, by turns along every strand; smooth between"""
    X = _cross(st_)
    ev = {i: [] for i in range(len(st_))}
    for c, (i, k, j, l) in enumerate(X):
        ev[i].append((k, c, 0)); ev[j].append((l, c, 1))
    sg = {}
    for i in ev:
        ev[i].sort()
    todo = [(0, 1)] if X else []
    from collections import deque
    for c0 in range(len(X)):
        if c0 in sg:
            continue
        sg[c0] = 1
        dq = deque([c0])
        while dq:
            c = dq.popleft()
            for side, (i) in ((0, X[c][0]), (1, X[c][2])):
                e = ev[i]
                n = next(q for q, v in enumerate(e) if v[1] == c and v[2] == side)
                me = sg[c] * (1 if side == 0 else -1)
                for m in (n - 1, n + 1):
                    if len(e) < 2:
                        continue
                    k, d, s2 = e[m % len(e)]
                    if d not in sg:
                        sg[d] = -me * (1 if s2 == 0 else -1); dq.append(d)
    H = []
    for i, (x, y, w, ring) in enumerate(st_):
        n = len(x)
        if not ev[i]:
            H.append(np.zeros(n)); continue
        k = np.array([v[0] for v in ev[i]], float); v = np.array([sg[c] * (1 if s == 0 else -1) for _, c, s in ev[i]], float)
        kk = np.concatenate([k - n, k, k + n]); vv = np.tile(v, 3)
        q = np.interp(np.arange(n), kk, vv)
        H.append(np.sin(q * np.pi / 2))
    return H


def raster(st_, w_px, h_px, sc=1.0):
    """height 0..1 over a strip, periodic along it"""
    y, x = np.mgrid[0:h_px, 0:w_px]
    X, Y = ((x + .5) / w_px - .5) * W / sc, (y + .5) / h_px * LEN
    P = np.column_stack([X.ravel(), Y.ravel()])
    best, out = np.full(len(P), -1.0), np.zeros(len(P))
    for (cx, cy, hw, ring), h in zip(st_, heights(st_)):
        q = np.concatenate([np.column_stack([cx, cy + o]) for o in (-2 * LEN, -LEN, 0, LEN)])
        # subdivide so that the distance is smooth
        q4 = np.concatenate([q[:-1] + (q[1:] - q[:-1]) * t for t in (0, .25, .5, .75)]); h3 = np.tile(h, 4)
        hh = np.concatenate([h3[:-1] + (h3[1:] - h3[:-1]) * t for t in (0, .25, .5, .75)])
        ok = np.linalg.norm(np.concatenate([q[1:] - q[:-1]] * 4), axis=1) < .02
        d, i = cKDTree(q4[ok]).query(P, distance_upper_bound=hw * 1.6)
        g = np.isfinite(d)
        r = d[g] / hw; z = hh[ok][i[g]]
        dome = np.sqrt(np.clip(1 - (np.clip(r, 0, 1) ** 2) * .80, 0, 1))
        edge = 1 - smooth(r, .90, 1.06)
        groove = np.exp(-((r - .60) / (.0021 / hw)) ** 2) * (.42 if hw > .012 else .0)
        lv = .66 + .30 * z
        v = np.clip(lv * (.42 + .58 * dome) - groove * .32, .02, 1) * edge
        cut = (r < 1.0 + .0030 / hw) & (z > best[g])                      # the upper strand cuts the lower with a clear line on both sides
        gi = np.where(g)[0][cut]
        out[gi] = v[cut]; best[gi] = z[cut]
    return out.reshape(h_px, w_px)


def height():
    if not os.path.exists(F):
        build()
    return np.load(F)["h"]


def build():
    n = NPX
    s = n // 4
    H = np.zeros((n, n), "f4")
    small = ringchain(10, .066, .047, .0098)
    for k, st_ in enumerate((ringchain(), jelling(), small)):
        h = raster(st_, s, n)
        x = np.abs((np.arange(s) + .5) / s - .5) * W
        lim = .172 if k < 2 else .098
        rim = smooth(x, lim, lim + .003)[None]                              # the uncut border, with a scored line in it
        rim = rim * (1 - .35 * np.exp(-((x - lim - .009) / .0016) ** 2))[None]
        H[:, k * s:(k + 1) * s] = np.maximum(h, rim)
        print("strip", k, "crossings", len(_cross(st_)), flush=True)
    H[:, 3 * s:] = 1
    os.makedirs(os.path.dirname(F), exist_ok=True)
    np.savez_compressed(F, h=H.astype("f2"))


def sample(strip, x, y):
    """height 0..1 at x metres from the middle, y metres along"""
    H = height().astype("f4")
    s = NPX // 4
    c = np.clip((x / W + .5) * s - .5, 0, s - 1) + strip * s
    r = (np.asarray(y) / LEN * NPX - .5) % NPX
    return map_coordinates(H, [r, c], order=1, mode="grid-wrap")


def textures():
    import mats as M
    build()
    H = height().astype("f4")
    rng = np.random.default_rng(5)
    iy, ix = np.mgrid[0:NPX, 0:NPX]
    cell = W * 4 / NPX
    tool = M.noise(rng, 90, 60) * .00035 + np.abs(M.noise(rng, 60, 30)) * .0005      # knife and chisel marks in the ground
    base = M.photo(f"{M.MD}/TB_Board/T_TB_Board_BaseColor_2K.jpg")
    nb = np.asarray(M.Image.open(f"{M.MD}/TB_Board/T_TB_Board_Normal_2K.jpg").convert("RGB"), "f4") / 255 * 2 - 1
    c = [(iy * cell / 2 * NPX), (ix * cell * NPX)]                                # the wood runs along the board, true size
    col = np.stack([map_coordinates(base[..., k], c, order=1, mode="grid-wrap") for k in range(3)], -1)
    nx, ny = (map_coordinates(nb[..., k], c, order=1, mode="grid-wrap") for k in (0, 1))
    worn = H ** .8
    h = gaussian_filter(H, .8, mode="wrap") * DEPTH + tool * (1 - smooth(H, .1, .4))
    n = M.normal(h, cell, cell, 1.0) * 2 - 1
    n[..., 0] += nx * .7 * worn; n[..., 1] += ny * .7 * worn
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    deep = 1 - smooth(H, .04, .42)
    cav = np.clip((gaussian_filter(H, 9, mode="wrap") - H) * 2.2, 0, 1)
    tar = np.clip(np.maximum(deep * (.80 + .14 * M.noise(rng, 26, 14)), cav * .8), 0, .94)[..., None]
    col = col / (col @ M.LUM).mean() * .33
    col = col * (1 + .22 * smooth(H, .75, .98))[..., None]
    col = col * (1 - tar) + np.array([.055, .040, .029]) * (1 + .3 * tool / .0005)[..., None] * tar
    occ = np.clip(1 - .75 * cav - .30 * deep, .15, 1)
    rough = np.clip(.80 - .12 * smooth(H, .7, 1) + .06 * deep, .5, .95)
    M.save("TB_Carve", np.clip(col, .025, .7), n * .5 + .5, occ, rough, DEPTH, 1.6, "Carved boards: four strips .40 m wide, 1.60 m long (Borre ring-chain, Jelling ribbon, small ring-chain, plain). Repeats along V.", True, "own work: strands drawn in timber/carve.py on the wood of TB_Board")


if __name__ == "__main__":
    textures()
