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


def spline(p, w, n=60):
    """an open strand through the points p (x, y), half widths w (one per point); Catmull-Rom"""
    p, w = np.asarray(p, float), np.asarray(w, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    out = [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(q, q[1:], q[2:], q[3:])] + [p[-1:]]
    out = np.vstack(out)
    # even steps, so that levels change smoothly along the strand
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(out, axis=0).T))]
    m = max(12, int(s[-1] / .0014)); u = np.linspace(0, s[-1], m)
    k = np.interp(u, s, np.linspace(0, len(p) - 1, len(out)))
    return np.interp(u, s, out[:, 0]), np.interp(u, s, out[:, 1]), np.interp(k, np.arange(len(p)), w), "open"


def curl(lead, w, c, r, turns, sg=1, w1=.0050):
    """a strand through the lead points that rolls up round c: it runs into the spiral along the tangent. sg 1: counter-clockwise"""
    d = np.array(lead[-1], float) - c
    a0 = np.arctan2(d[1], d[0]) + sg * np.arccos(min(1.0, r / np.hypot(*d)))
    k = np.linspace(0, turns * 2 * np.pi, int(turns * 8) + 2)
    f = r * (1 - .66 * k / k[-1])
    q = list(zip(c[0] + f * np.cos(a0 + sg * k), c[1] + f * np.sin(a0 + sg * k)))
    return spline(list(lead) + q, list(w) + list(np.linspace(w[-1], w1, len(q))))


def ringchain(n=5, amp=.126, ring=.078, hw=.0180):
    """The Borre ring-chain (Gaut's crosses, the Borre mounts): two broad ribbons plaited, every crossing bound by a ring."""
    p = LEN / n
    y = (np.arange(1300) + .37) * LEN / 1300
    s = np.sin(np.pi * y / p)
    out = [(amp * s * (1.22 - .22 * s * s) * (1 if k else -1), y, hw, False) for k in (0, 1)]
    if n % 2:                                                       # odd number of half turns: the two strands change places over the seam
        a, b = out
        out = [(np.r_[a[0], b[0]], np.r_[y, y + LEN], hw, False)]
    a = np.linspace(0, 2 * np.pi, 300, endpoint=False) + .011
    for k in range(n):
        q = (np.abs(np.cos(a)) ** 2.5 + np.abs(np.sin(a)) ** 2.5) ** (-1 / 2.5)     # rings a little squarish, points towards the edges
        c, d = np.cos(a) * q, np.sin(a) * q
        out.append((ring * (c - d) / 1.30, k * p + .0004 + ring * (c + d) / 1.30, hw * .62, True))
    return out


def jelling():
    """One ribbon beast to 1.60 m: a head with lip lappet, a double-contoured body in S-bends, spiral hips, legs and tendrils that reach for the frame;
    its pigtail runs the whole length and is plaited through the body."""
    return [
        spline([(.078, .106), (.034, .096), (-.022, .104), (-.066, .140), (-.076, .205), (-.040, .275), (.036, .335), (.098, .425), (.080, .540), (-.026, .625), (-.100, .735), (-.080, .865), (.026, .950), (.100, 1.060), (.080, 1.185), (-.026, 1.275), (-.098, 1.385), (-.066, 1.490), (.010, 1.555)],
               [.013, .021, .033, .037, .031, .030, .033, .037, .037, .036, .037, .036, .035, .037, .036, .033, .029, .022, .012]),
        curl([(-.072, .118), (-.118, .150), (-.143, .220), (-.146, .330), (-.128, .440), (-.070, .535), (.030, .625), (.118, .700), (.146, .790), (.106, .885), (.010, .965), (-.100, 1.045), (-.144, 1.140), (-.110, 1.230), (.000, 1.310), (.105, 1.395)],
             [.012, .014, .015, .0155, .0155, .0155, .0155, .0155, .0155, .0155, .0155, .0155, .015, .015, .0145, .013], (.098, 1.500), .046, 1.25, 1, .0060),       # the pigtail
        curl([(.040, .092), (.078, .078), (.118, .062)], [.010, .0115, .0105], (.120, .020), .036, .95, -1),                                            # upper lip
        spline([(-.024, .150), (.030, .158), (.074, .160), (.112, .184), (.126, .226), (.108, .262)], [.012, .0135, .012, .0105, .0085, .005]),             # lower jaw
        curl([(.078, .436), (.020, .432), (-.042, .418), (-.102, .388)], [.020, .0165, .0145, .012], (-.088, .338), .040, .95, -1),                        # fore leg
        curl([(-.080, .770), (-.024, .772), (.040, .792), (.100, .842)], [.018, .015, .0135, .012], (.122, .905), .036, 1.0, -1),                        # tendrils
        curl([(.080, 1.085), (.025, 1.094), (-.030, 1.112), (-.066, 1.146)], [.020, .0165, .0145, .012], (-.060, 1.198), .032, 1.0, 1),                   # hind leg
        curl([(-.078, 1.415), (-.020, 1.412), (.030, 1.420)], [.017, .0145, .012], (.050, 1.470), .038, 1.0, 1),
        curl([(.090, .560), (.110, .590)], [.012, .012], (.120, .628), .030, .95, 1),
        curl([(-.110, .830), (-.122, .870)], [.012, .012], (-.118, .915), .034, 1.0, -1),
        curl([(-.040, 1.545), (-.100, 1.560)], [.012, .0115], (-.112, 1.600), .034, 1.0, -1)]


HIPS = [(.092, .440, .026), (.094, 1.085, .026), (-.050, .128, .0130)]                                    # spiral hips and the eye: scored circles on strip 1


def _cross(st_):
    """crossings between all strands: [(i, s_index, j, t_index)] with closed / periodic curves"""
    segs = []
    for i, (x, y, w, ring) in enumerate(st_):
        q = np.column_stack([x, y])
        if ring == "open":
            nx = np.vstack([q[1:], q[-1:]])
        else:
            L = LEN if ring or y.max() - y.min() < LEN * 1.05 else 2 * LEN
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
            if I[a] == I[b] and st_[I[a]][3] == "open":
                continue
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
                    if len(e) < 2 or (st_[i][3] == "open" and not 0 <= m < len(e)):
                        continue
                    k, d, s2 = e[m % len(e)]
                    if d not in sg:
                        sg[d] = -me * (1 if s2 == 0 else -1); dq.append(d)
    H = []
    for i, (x, y, w, ring) in enumerate(st_):
        n = len(x)
        if not ev[i]:
            H.append(-1.5 * (1 - smooth(np.arange(n) * .0014, .030, .075)) if ring == "open" and i else np.zeros(n)); continue
        k = np.array([v[0] for v in ev[i]], float); v = np.array([sg[c] * (1 if s == 0 else -1) for _, c, s in ev[i]], float)
        kk, vv = (k, v) if ring == "open" else (np.concatenate([k - n, k, k + n]), np.tile(v, 3))
        q = np.interp(np.arange(n), kk, vv)
        z = np.sin(q * np.pi / 2)
        if ring == "open" and i:                                       # limbs grow out from under the body
            m = np.arange(n) * .0014
            z = z + (-1.5 - z) * (1 - smooth(m, .030, .060))
        H.append(z)
    return H


def raster(st_, w_px, h_px, sc=1.0):
    """height 0..1 over a strip, periodic along it"""
    y, x = np.mgrid[0:h_px, 0:w_px]
    X, Y = ((x + .5) / w_px - .5) * W / sc, (y + .5) / h_px * LEN
    P = np.column_stack([X.ravel(), Y.ravel()])
    best, out = np.full(len(P), -2.0), np.zeros(len(P))
    parts = []
    for (cx, cy, hw, ring), h in zip(st_, heights(st_)):                 # a strand that crosses itself is laid in two lengths
        m = len(cx) // 2 if ring is False and cy.max() - cy.min() > LEN * 1.05 else 0
        if m:
            k = np.arange(-12, m + 12)
            for o in (0, m):
                parts.append((cx[(k + o) % (2 * m)], cy[(k + o) % (2 * m)] + 2 * LEN * ((k + o) // (2 * m)), hw, ring, h[(k + o) % (2 * m)]))
        else:
            parts.append((cx, cy, hw, ring, h))
    for cx, cy, hw, ring, h in parts:
        w = np.broadcast_to(np.asarray(hw, float), (len(cx),))
        if ring is True:
            cx, cy, h, w = (np.r_[a, a[:1]] for a in (cx, cy, h, w))
        q = np.concatenate([np.column_stack([cx, cy + o]) for o in (-2 * LEN, -LEN, 0, LEN)])
        # subdivide so that the distance is smooth
        sub = lambda a: np.concatenate([a[:-1] + (a[1:] - a[:-1]) * t for t in (0, .25, .5, .75)])  # noqa: E731
        q4, hh, ww = sub(q), sub(np.tile(h, 4)), sub(np.tile(w, 4))
        ok = np.linalg.norm(np.concatenate([q[1:] - q[:-1]] * 4), axis=1) < .02
        d, i = cKDTree(q4[ok]).query(P, distance_upper_bound=float(w.max()) * 1.6)
        g = np.isfinite(d)
        hw = ww[ok][i[g]]
        r = d[g] / hw; z = hh[ok][i[g]]
        dome = np.sqrt(np.clip(1 - (np.clip(r, 0, 1) ** 2) * .80, 0, 1))
        edge = 1 - smooth(r, 1 - .0012 / hw, 1 + .0010 / hw)
        groove = np.exp(-((r - .62) / (.0019 / hw)) ** 2) * smooth(hw, .013, .017) * .42                 # the double contour of the broad ribbons
        lv = .66 + .30 * np.clip(z, -1, 1)
        v = np.clip(lv * (.42 + .58 * dome) - groove * .32, .02, 1) * edge
        cut = (r < 1.0 + .0026 / hw) & (z > best[g] + 1e-6)               # the upper strand cuts the lower with a clear line on both sides
        gi = np.where(g)[0][cut]
        out[gi] = v[cut]; best[gi] = z[cut]
    out = out.reshape(-1)
    for hx, hy, r in (HIPS if any(len(np.atleast_1d(q[2])) > 1 for q in st_) else ()):
        d = np.hypot(P[:, 0] - hx, P[:, 1] - hy); a = np.arctan2(P[:, 1] - hy, P[:, 0] - hx)
        sp = r * (1 - .55 * np.mod(a, 2 * np.pi) / (2 * np.pi)) if r > .02 else r
        out = np.where(d < r * 1.25, out * (1 - .55 * np.exp(-((d - sp) / .0019) ** 2)) + (.12 * np.exp(-(d / (r * .45)) ** 2) if r < .02 else 0), out)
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
    n = M.normal(h, cell, cell, 1.45) * 2 - 1
    n[..., 0] += nx * .7 * worn; n[..., 1] += ny * .7 * worn
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    deep = 1 - smooth(H, .04, .42)
    cav = np.clip((gaussian_filter(H, 9, mode="wrap") - H) * 2.2, 0, 1)
    tar = np.clip(np.maximum(deep * (.40 + .07 * M.noise(rng, 120, 18)), cav * .62), 0, .92)[..., None]
    col = col / (col @ M.LUM).mean() * .33
    col = col * (.80 + .20 * smooth(H, .45, .95))[..., None]
    col = col * (1 - tar) + np.array([.055, .040, .029]) * (1 + .12 * np.clip(tool / .0005, -2, 2))[..., None] * tar
    occ = np.clip(1 - .95 * cav - .38 * deep, .10, 1)
    rough = np.clip(.80 - .12 * smooth(H, .7, 1) + .06 * deep, .5, .95)
    M.save("TB_Carve", np.clip(col, .025, .7), n * .5 + .5, occ, rough, DEPTH, 1.6, "Carved boards: four strips .40 m wide, 1.60 m long (Borre ring-chain, Jelling ribbon, small ring-chain, plain). Repeats along V.", True, "own work: strands drawn in timber/carve.py on the wood of TB_Board")


if __name__ == "__main__":
    textures()
