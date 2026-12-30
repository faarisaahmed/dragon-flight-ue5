"""pl_lichen: 4 x 4 masked cells of crust lichens, grown areole by areole. Row 0-1 grey-white, 2 yellow map lichen with its black lines, 3 orange (Xanthoria / Caloplaca).
A crust ends in whole areoles that thin out over the rock, not in a cut edge; every cell holds several thalli that have met."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
import texlib as T
S_, Q = 2048, 512
col, al, hh = np.zeros((S_, S_, 3), np.float32), np.zeros((S_, S_), np.float32), np.zeros((S_, S_), np.float32)
g = np.stack(np.meshgrid(np.linspace(-1, 1, Q), np.linspace(-1, 1, Q), indexing="ij"), -1)
for i in range(16):
    r = np.random.default_rng(140 + i)
    row = i // 4
    N = lambda s, k, o=4: T.noise((Q, Q), s, 600 + 20 * i + k, o, wrap=False)  # noqa: E731
    n0, n1 = N(200, 0), N(60, 1)
    w = g + .035 * np.stack([N(90, 2), N(90, 3)], -1) + .010 * np.stack([N(22, 4), N(22, 5)], -1)
    # thalli that met: centre, radius
    m = [5, 3, 7, 4][i % 4]
    c0 = np.vstack([[0, 0], r.normal(0, .40, (m - 1, 2))]); rad = np.append(.50, r.uniform(.14, .40, m - 1)) * [.95, 1, .8, 1.1][i % 4]
    c0 = np.clip(c0, -.50, .50); rad = np.minimum(rad * .92, .74 - np.abs(c0).max(1))      # a clear margin: nothing reaches the edge of the cell
    f = lambda p, q: np.min(np.linalg.norm(p[:, None] - c0[None], axis=-1) / rad[None], 1) + .20 * q  # noqa: E731
    who = lambda p: np.argmin(np.linalg.norm(p[:, None] - c0[None], axis=-1) / rad[None], 1)  # noqa: E731
    # areoles: evenly spread points (two rounds of relaxation)
    K = [9500, 7500, 7000, 6500][row]
    pts = r.uniform(-1.05, 1.05, (K, 2)); smp = r.uniform(-1.05, 1.05, (160000, 2))
    for _ in range(2):
        j = cKDTree(pts).query(smp)[1]
        cn = np.maximum(np.bincount(j, minlength=K), 1)[:, None]
        pts = np.stack([np.bincount(j, smp[:, k], K) for k in (0, 1)], 1) / cn * .75 + pts * .25
    flat = w.reshape(-1, 2)
    d, j = cKDTree(pts).query(flat, k=2)
    gap = ((d[:, 1] - d[:, 0]) / 2).reshape(Q, Q)
    j = j[:, 0]
    nn = ndi.map_coordinates(n0, np.clip((pts.T + 1) / 2 * (Q - 1), 0, Q - 1), order=1)
    F = f(pts, nn)
    keep = F + r.normal(0, .045, K) + .55 * np.clip(F - .55, 0, 1) * r.random(K) * 2 < 1          # thins out into single grains over the rock
    fx = F[j].reshape(Q, Q)
    if row == 3:         # lobed rim: long radial lobes instead of areoles towards the edge
        kk = who(flat); v = flat - c0[kk]; rr, a = np.linalg.norm(v, axis=1) / rad[kk], np.arctan2(v[:, 1], v[:, 0])
        nl = 74
        ln = a / (2 * np.pi) * nl + kk * .37 + .35 * N(120, 7).ravel()
        ph = ln % 1
        tip = 1 + .16 * np.sqrt(np.clip(1 - (2 * ph - 1) ** 2, 0, 1)) - .10 + .06 * r.normal(size=nl * m)[(np.floor(ln) % nl).astype(int) + nl * kk]
        F2 = (rr + .16 * n0.ravel()).reshape(Q, Q)
        inside = F2 < tip.reshape(Q, Q)
        lobe = (np.minimum(ph, 1 - ph) * 2).reshape(Q, Q)
        rim = T.smooth_(F2, .62, .80)
        crack = (.5 + .5 * T.smooth_(gap, .0, .0035)) * (1 - rim) + (.35 + .65 * T.smooth_(lobe, .04, .35)) * rim
        alpha = inside.astype(np.float32)
        height = (T.smooth_(gap, 0, .007) * (1 - rim) + np.sqrt(np.clip(lobe, 0, 1)) * 1.4 * rim) * alpha
        fx = F2
    else:
        op = .0004 + .0026 * T.smooth_(fx, .72, 1.02)        # the cracks open towards the rim until the areoles stand alone
        crack = (.45 + .55 * T.smooth_(gap, op * .4, op + .0034))
        alpha = keep[j].reshape(Q, Q) * np.where(fx > .80, T.smooth_(gap, op, op + .002), 1)
        height = T.smooth_(gap, 0, .0065) * (1 + .35 * n1)
    cell = r.normal(0, 1, K)[j].reshape(Q, Q)
    base = [np.array([.30, .305, .27]), np.array([.21, .22, .19]), np.array([.33, .34, .085]), np.array([.46, .225, .035])][row] * r.uniform(.85, 1.12)
    c = base * np.clip(1 + .09 * cell + .16 * n0 + .10 * n1, .45, 1.6)[..., None]
    grit, dirt = N(5, 10, 2), T.smooth_(N(150, 11) + .5 * N(30, 12), .5, 1.6)
    c = c * np.clip(1 + .13 * grit, .6, 1.4)[..., None]
    c = c * (1 - .45 * dirt)[..., None] + np.array([.075, .062, .045]) * (.45 * dirt)[..., None]
    age = 1 - T.smooth_(fx, .15, .85)
    c = c * (1 + .22 * T.smooth_(fx, .80, .98))[..., None]                                                    # the growing rim is paler
    c = c * (1 - .28 * age * (row != 2))[..., None]
    if row == 3:
        c = c * (1 - .45 * age[..., None]) + np.array([.19, .165, .11]) * .45 * age[..., None]           # the middle goes grey-buff
    cr = [np.array([.10, .10, .09]), np.array([.07, .07, .06]), np.array([.025, .025, .022]), np.array([.16, .075, .015])][row]
    c = c * crack[..., None] + cr * (1 - crack)[..., None]
    pf = [.16, .10, .20, .16][row]
    fruit = (r.random(K) < pf * (F < .85))[j].reshape(Q, Q) * (1 - T.smooth_(d[:, 0].reshape(Q, Q), .0045, .0075))
    ac = [np.array([.045, .042, .04]), np.array([.075, .048, .032]), np.array([.022, .022, .020]), np.array([.48, .16, .015])][row]
    c = c * (1 - fruit)[..., None] + ac * fruit[..., None]
    if row == 2:        # black prothallus: a thin uneven line round each thallus and where two meet
        line = np.abs(fx - 1.0) < .07 + .03 * n1
        q = np.sort(np.linalg.norm(flat[:, None] - c0[None], axis=-1) / rad[None], 1)
        meet = ((q[:, 1] - q[:, 0]).reshape(Q, Q) < .035) & (q[:, 0].reshape(Q, Q) < .95)
        k = ndi.gaussian_filter((line | meet).astype(np.float32), 1.0)
        alpha = np.maximum(alpha, line * (N(12, 9, 2) > -.5))
        c = c * (1 - k)[..., None] + np.array([.022, .022, .020]) * k[..., None]
    hole = np.maximum(T.smooth_(N(110, 8) * .5 + (1 - fx) * .9, 1.0, 1.1) if i % 4 == 3 else 0, T.smooth_(N(34, 13) + .5 * N(9, 14), 1.25, 1.6))       # an old crust dies out in the middle
    alpha = alpha * (1 - hole) * T.smooth_(1 - np.abs(g).max(-1), .0, .03)
    s = np.s_[row * Q:(row + 1) * Q, (i % 4) * Q:(i % 4 + 1) * Q]
    # colour runs on outside the mask, so that small mips do not pick up black
    ii = ndi.distance_transform_edt(alpha < .5, return_distances=False, return_indices=True) if (alpha >= .5).any() else None
    c = c[ii[0], ii[1]] if ii is not None else c
    col[s], al[s], hh[s] = c, ndi.gaussian_filter(alpha.astype(np.float32), .6), height * 1.1 + fruit * .5 + .15 * cell * height
T.save("pl_lichen", np.clip(col, .015, .8), T.normal(ndi.gaussian_filter(hh, .8) * 3, 1.0), np.full((S_, S_), .90, np.float32), ao=np.clip(.55 + .5 * hh, .3, 1), alpha=al)
