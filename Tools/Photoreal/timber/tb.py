"""Wood, as it is worked and as it weathers: logs with drying cracks that open at the ends, riven planks, shakes, trenails, iron, and the weather paint.

Builds on the geometry bag, noise and .glb writer in lib/ (st.py), so that both artists' houses share materials and file format.
Metres, Z up. Everything is numpy; nothing here needs Blender.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))          # a frozen copy of the stone-and-turf kit (round 2)
import st  # noqa: E402
from st import norm, smooth  # noqa: E402

NZ = st.Noise(4177)
NY = st.Noise(911)
_own = os.path.join(st.MATDIR, "MANIFEST_timber.json")
if os.path.exists(_own):
    st.MAN.update(json.load(open(_own))["sets"])
for _k, _v in json.load(open(os.path.join(st.MATDIR, "MANIFEST_harbour.json")))["sets"].items():      # the harbour kit's wool, cod and hull tar
    st.MAN.setdefault(_k, _v)
SP, LB, DW, TP, EG = "TB_Board", "TB_OldLog", "Driftwood", "TarredPine", "TB_LogEnd"
HALFV = (SP, LB)                                             # these sheets are 1 m across and 2 m along: timber.finish halves their V


def disc(rng):
    """one of the four log ends in TB_LogEnd: its centre in UV"""
    return np.array([.25, .75])[rng.integers(0, 2, 2)]
Z3 = np.array([0, 0, 1.0])


def tint(rng, lo=.78, hi=1.0, w=.045):
    v, k = rng.uniform(lo, hi), rng.normal(0, w)
    return np.clip([v * (1 + k), v, v * (1 - k)], 0, 1)


def _weld_normals(P, flip):
    """P (n, m, 3), closed over m (no doubled column): area-weighted vertex normals without a seam."""
    n, m = P.shape[:2]
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
    j2 = (j + 1) % m
    a, b, c, d = i * m + j, (i + 1) * m + j, (i + 1) * m + j2, i * m + j2
    t = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
    N = st.vnormals(P.reshape(-1, 3), t).reshape(n, m, 3)
    return -N if flip else N


def skin(g, mat, P, U, V, C):
    """Closed tube (n, m, 3) running along axis 0, ring counter-clockwise seen from the far end. U (n, m+1), V (n, m+1), C (n, m, 3)."""
    n, m = P.shape[:2]
    N = _weld_normals(P, False)
    if ((P - P.mean(1, keepdims=True)) * N).sum(-1).mean() < 0:
        N = -N
    w = lambda a: np.concatenate([a, a[:, :1]], 1)  # noqa: E731
    Q = w(P)
    t = st.grid_tris(n, m + 1)
    f = np.cross(Q.reshape(-1, 3)[t[:, 1]] - Q.reshape(-1, 3)[t[:, 0]], Q.reshape(-1, 3)[t[:, 2]] - Q.reshape(-1, 3)[t[:, 0]])
    if (f * w(N).reshape(-1, 3)[t[:, 0]]).sum() < 0:
        t = t[:, ::-1]
    g.add(mat, Q.reshape(-1, 3), t, np.stack([U, V], -1).reshape(-1, 2), w(C).reshape(-1, 3), w(N).reshape(-1, 3))


# ------------------------------------------------------------------------------------------------ logs
def _checks(rng, n, L, u, open_ends=(True, True), deep=.030, wide=.006, sides=None):
    """n drying cracks: angle(u), half width(u), depth(u) along the log. Some run out of an end."""
    out = []
    for k in range(n):
        th = rng.random() * 6.283 if sides is None else sides[k % len(sides)] + rng.normal(0, .45)
        ln = rng.uniform(.9, 3.6)
        r = rng.random()
        if r < .42 and open_ends[0]:
            a, b, ea, eb = -.5, ln * .7, 0, 1
        elif r < .84 and open_ends[1]:
            a, b, ea, eb = L - ln * .7, L + .5, 1, 0
        else:
            a = rng.uniform(0, max(.1, L - ln)); b, ea, eb = a + ln, 1, 1
        env = smooth(u, a, a + (b - a) * (.45 if ea else .01)) * (1 - smooth(u, b - (b - a) * (.45 if eb else .01), b))
        env = env * (.75 + .5 * NZ(np.column_stack([u * 1.1 + k * 9, 0 * u, 0 * u + th]), 1.0, 2))
        env = np.clip(env, 0, 1.2)
        path = th + .10 * NZ(np.column_stack([u * .5 + 31 * k, 0 * u + th, 0 * u]), 1.0, 3) + .018 * NZ(np.column_stack([u * 9 + 3 * k, 0 * u, 0 * u]), 1.0, 2) + rng.normal(0, .02) * u
        out.append((path, wide * rng.uniform(.5, 1.5) * env, deep * rng.uniform(.6, 1.3) * smooth(env, 0, .5)))
    return out


def log(g, a, b, w, h=None, rng=None, mat=LB, up=Z3, p=2.0, col=None, checks=3, ends=(True, True), taper=.0, bow=.006, wob=.055, facet=.35,
        nc=20, ds=.075, neck=(), deep=.030, wide=.006, bevel=.012, face=None, flat_under=None, endcol=.92, crack_sides=None, clip=None, cut=.10):
    """A log from a to b: w wide (across), h high (along up). p: 2 round, 3 hewn on the sides. neck: [(s, half length, share)] narrowed places (notches).
    ends: capped and showing end grain."""
    a, b, up = np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)
    h = w if h is None else h
    L = float(np.linalg.norm(b - a))
    T = (b - a) / L
    S = norm(np.cross(T, up))
    U = np.cross(S, T)
    ds = ds * COARSE
    nr = max(4, int(L / ds) + 1)
    u = np.linspace(0, L, nr)
    e = min(.02, L * .1)
    u = np.unique(np.concatenate([u, [bevel * .35, bevel, L - bevel, L - bevel * .35]]).clip(0, L))
    nr = len(u)
    sd = rng.random() * 60
    cr = _checks(rng, checks, L, u, ends, deep, wide, crack_sides)
    r0 = (w + h) / 4
    base = (np.arange(nc) + rng.random()) / nc * 2 * np.pi
    TH = np.repeat(base[None], nr, 0)
    D = np.zeros((nr, nc))
    K = np.zeros((nr, nc))
    for path, wd, dp in cr:
        d = wd / r0 + .0015
        c = np.stack([path - d * 1.25, path - d * .55, path + d * .55, path + d * 1.25], 1)
        # make room among the even columns
        TH = np.concatenate([TH, c], 1)
        z = np.zeros(nr)
        D = np.concatenate([D, np.stack([z, dp, dp, z], 1)], 1)
        K = np.concatenate([K, np.stack([z, z + 1, z + 1, z], 1) * smooth(dp, .001, .012)[:, None]], 1)
    ref = TH[0].copy()
    o = np.argsort(np.mod(ref, 2 * np.pi))
    TH = TH - (ref - np.mod(ref, 2 * np.pi))[None]
    TH, D, K = TH[:, o], D[:, o], K[:, o]
    # columns may not cross where cracks wander: push them apart
    for _ in range(3):
        dif = np.diff(np.concatenate([TH, TH[:, :1] + 2 * np.pi], 1), axis=1)
        bad = np.clip(.004 - dif, 0, None)
        TH = TH - bad * .5 + np.roll(bad, 1, 1) * .5
    TH = np.maximum.accumulate(TH, 1)
    ct, sn = np.cos(TH), np.sin(TH)
    se = (np.abs(ct) ** p + np.abs(sn) ** p) ** (-1 / p)
    q = np.stack([np.repeat(u[:, None], TH.shape[1], 1) * .9 + sd, ct * r0 * 2.2 + sd * .3, sn * r0 * 2.2], -1)
    bump = wob * NZ(q, 1.0, 2) + wob * .55 * NZ(q * [1.7, 3.0, 3.0], 1.6, 2)
    # axe work: short shallow facets
    ax = np.abs(NY(q * [6, 3.0, 3.0] + 9, 1.0, 1))
    bump = bump - facet * .035 * smooth(ax, .0, .5)
    rad = se * (1 + bump)
    if taper:
        rad = rad * (1 + taper * (.5 - u / L))[:, None]
    for s0, hl, sh in neck:
        k = 1 - (1 - sh) * (smooth(u, s0 - hl * 1.5, s0 - hl) * (1 - smooth(u, s0 + hl, s0 + hl * 1.5)))
        rad = rad * k[:, None]
    # eased ends
    en = np.minimum(u, L - u)
    en = np.minimum(np.where(ends[0], u, 9), np.where(ends[1], L - u, 9))
    rad = rad * (1 - .045 * (1 - smooth(en, 0, bevel)))[:, None]
    X = ct * rad * w / 2
    Y = sn * rad * h / 2
    ln = np.sqrt(X ** 2 + Y ** 2)
    k = 1 - D / np.maximum(ln, 1e-6)
    X, Y = X * k, Y * k
    if flat_under is not None:
        Y = np.maximum(Y, -flat_under)
    cx = L * bow * rng.normal() * np.sin(np.pi * u / L) + .004 * NZ(np.column_stack([u + sd, 0 * u, 0 * u]), .8, 2)
    cy = L * bow * .5 * rng.normal() * np.sin(np.pi * u / L)
    du = np.zeros_like(X)                                                      # no end is sawn square: an axe or a long saw leaves a slant
    for on, k, sg in ((ends[0], 0, -1), (ends[1], 1, 1)):
        if on and cut and L > .3:
            t1, t2 = rng.normal(0, cut, 2)
            near = 1 - smooth(u if k == 0 else L - u, 0, min(.16, L * .3))
            du = du + sg * near[:, None] * ((X * t1 + Y * t2) - .35 * cut * np.abs(X * np.cos(sd) + Y * np.sin(sd)) * (rng.random() < .5))
    P = a + T * (u[:, None] + du)[..., None] + S * (X + cx[:, None])[..., None] + U * (Y + cy[:, None])[..., None]
    if clip is not None:
        P = clip(P)
    c0 = tint(rng) if col is None else np.asarray(col, float)
    C = c0 * (1 - .82 * K)[..., None] * (1 + .10 * NZ(q * [2, 1, 1], 1.0, 2))[..., None]
    tl = st.tile(mat)
    per = 2 * np.pi * r0
    rep = max(1, round(per / tl))
    o1, o2 = rng.random(2)
    TH1 = np.concatenate([TH, TH[:, :1] + 2 * np.pi], 1)
    uu = TH1 / (2 * np.pi) * rep * (1 if per > .55 * tl else per / tl) + o1
    skin(g, mat, P, uu, np.repeat((u / tl + o2)[:, None], TH1.shape[1], 1), np.clip(C, 0, 1))
    for i, s in ((0, -1), (-1, 1)):
        if ends[0 if i == 0 else 1]:
            end_cap(g, P[i], T * s, TH[i], K[i], rng, c0 * endcol * np.array([.93, .98, 1.03]), dep=.035)
        else:                                                                  # butted against something: a plain dark lid, so that no log is an open pipe
            plug(g, mat, P[i], T * s, c0 * .45)
    return P


def plug(g, mat, ring, out, col):
    c, m = ring.mean(0), len(ring)
    V = np.vstack([ring, c])
    f = np.array([(i, (i + 1) % m, m) for i in range(m)])
    if np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]).sum(0) @ out < 0:
        f = f[:, ::-1]
    a = np.linalg.norm(np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]), axis=1)
    e = norm(np.cross(out, [.3, .2, .9]))
    q = V - c
    g.add(mat, V, f[a > 1e-9], np.stack([q @ e, q @ np.cross(out, e)], 1) / st.tile(mat), np.clip(col, 0, 1), np.repeat(np.asarray(out)[None], m + 1, 0))


def end_cap(g, ring, out, th, crack, rng, col, dep=.03, rough=.004, off=None, size=1.0):
    """The cut end: weathered back between the rays, so that the rim is ragged; cracks run in to the pith. It sits a few mm proud of the log's end."""
    c = ring.mean(0)
    q = ring - c
    R_ = float(np.linalg.norm(q, axis=1).mean())
    m = int(np.clip(R_ * 520, 26, 84))
    o = np.argsort(np.mod(th, 2 * np.pi), kind="stable")
    tw = np.maximum.accumulate(np.mod(th, 2 * np.pi)[o] + np.arange(len(th)) * 1e-6)
    t = (np.arange(m) + .5 * rng.random(m)) / m * 2 * np.pi                      # the log's own rim points (the lid must meet the bark all round) and more between them
    t = t[np.abs((t[:, None] - tw[None] + np.pi) % (2 * np.pi) - np.pi).min(1) > 1.2 / m]
    t = np.sort(np.concatenate([tw, t])); m = len(t)
    ip = lambda v: np.interp(t, tw, v[o], period=2 * np.pi)  # noqa: E731
    E_ = np.stack([ip(q[:, k]) for k in range(3)], 1)
    ck = ip(crack)
    ph = rng.random() * 40
    jag = np.clip(NZ(np.column_stack([np.cos(t) * 9 + ph, np.sin(t) * 9, 0 * t]), 1.6, 3), -1, 1)
    saw = np.where(np.arange(m) % 2 == 0, 1, .1) * rng.uniform(.2, 1, m)
    cut = np.clip((.010 + .020 * R_) * (.45 * saw + .55 * np.clip(jag + .1, 0, 1)), 0, R_ * .16)        # how far the rim is eaten back here
    rho = np.array([1.0, 1.0, .90, .72, .42, 0.0])
    rk = np.array([1, 1, .85, .55, .18, 0])[:, None]
    P = c + E_[None] * rho[:, None, None]
    d = norm(E_)
    P[1] -= d * (cut * .55 + .0015)[:, None]
    P[2] -= d * (cut * .30)[:, None]
    sd = rng.random() * 40
    cr = ck[None] * rk
    h = np.array([-.0005, .003, .006, .008, .008, .008])[:, None] * min(1, R_ / .06) + rough * NZ(P * 14 + sd, 1.0, 2) * (rho[:, None] < .97) - dep * cr
    h[1] -= cut * .55; h[2] -= cut * .30                                     # the rim starts on the log's own edge: no open shell
    P = P + out * h[..., None]
    a0 = rng.random() * 6.283
    ur = .2165 * size * np.array([1.0, .985, .90, .72, .42, 0])[:, None]
    cc = disc(rng) if off is None else off
    uv = np.stack([cc[0] + ur * np.cos(t + a0)[None], cc[1] + ur * np.sin(t + a0)[None]], -1)
    C = np.asarray(col) * (1 - .88 * np.clip(cr * 1.2, 0, 1))[..., None] * (1 - np.array([.30, .30, .10, 0, 0, 0])[:, None] * np.clip(.25 + cut / .008, 0, 1)[None])[..., None]
    w = lambda a: np.concatenate([a, a[:, :1]], 1)  # noqa: E731
    Q = w(P)
    f3 = st.grid_tris(len(rho), m + 1)
    V = Q.reshape(-1, 3)
    f = np.cross(V[f3[:, 1]] - V[f3[:, 0]], V[f3[:, 2]] - V[f3[:, 0]])
    if (f[m * 4:] @ out).sum() < 0:
        f3 = f3[:, ::-1]
    g.add(EG, V, f3, w(uv).reshape(-1, 2), np.clip(w(C), 0, 1).reshape(-1, 3))


# ------------------------------------------------------------------------------------------------ planks
def plank(g, a, b, w, t, up, rng, mat=SP, col=None, splits=1, wane=.006, cup=None, nf=6, ds=.09, ends=(True, True), endmat=EG, taper=None, jag=.012,
          round_=.004, twist=0.0, top=None, bow=.0, wear=.0022, back=2, holes=0, uvrot=False):
    """A riven or split plank: a, b centre line; w along cross(dir, up); t along up (up = its good face). Edges wander, ends are axed uneven,
    splits run in from the ends. top=(zl, zr): a slanting upper end for gables, given as shifts along the plank at -w/2 and +w/2."""
    a, b, up = np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)
    L = float(np.linalg.norm(b - a))
    if L < .02:
        return
    M = st.frame(x=b - a, y=up)                                           # X along, Y good face, Z across
    ds = ds * COARSE
    nr = max(3, int(L / ds) + 1)
    xs = np.linspace(0, L, nr)
    sd = rng.random() * 90
    e = min(round_ * rng.uniform(.8, 1.6), t * .3, w * .2)
    zc = np.linspace(-1, 1, nf) * (w / 2 - e)
    Zf = np.repeat(zc[None], nr, 0)
    Df = np.zeros((nr, nf))
    Kf = np.zeros((nr, nf))
    for k in range(splits):
        z0 = rng.uniform(-.36, .36) * w
        ln = min(rng.uniform(.15, .9), L * .6)
        frm = rng.random() < (.5 if ends[0] else 0) if ends[1] or ends[0] else True
        s = xs if frm else L - xs
        env = np.clip(1 - s / ln, 0, 1)
        pth = z0 + .012 * NZ(np.column_stack([xs * 3 + sd, 0 * xs + k, 0 * xs]), 1.0, 2)
        d = .0006 + .0030 * env * rng.uniform(.5, 1.4)
        dp = t * .8 * smooth(env, 0, .3)
        Zf = np.concatenate([Zf, np.stack([pth - d * 1.5, pth - d * .5, pth + d * .5, pth + d * 1.5], 1)], 1)
        z = 0 * xs
        Df = np.concatenate([Df, np.stack([z, dp, dp, z], 1)], 1)
        Kf = np.concatenate([Kf, np.stack([z, z + 1, z + 1, z], 1) * smooth(env, 0, .15)[:, None]], 1)
    o = np.argsort(Zf[0])
    Zf, Df, Kf = Zf[:, o], Df[:, o], Kf[:, o]
    Zf = np.maximum.accumulate(Zf, 1)
    nf = Zf.shape[1]
    # ring: good face left to right, edge, back right to left, edge
    zb = np.linspace(1, -1, back) * (w / 2 - e)
    o1 = np.ones((nr, 1))
    Z = np.concatenate([Zf, o1 * w / 2, o1 * w / 2, np.repeat(zb[None], nr, 0), o1 * -w / 2, o1 * -w / 2], 1)
    Y = np.concatenate([t / 2 - Df, o1 * (t / 2 - e), o1 * (-t / 2 + e), np.full((nr, back), -t / 2), o1 * (-t / 2 + e), o1 * (t / 2 - e)], 1)
    K = np.concatenate([Kf, np.zeros((nr, back + 4))], 1)
    m = Z.shape[1]
    fr = np.zeros(m); fr[:nf] = 1
    zz = Z / (w / 2)
    if taper is not None:
        Z = Z * np.interp(xs / L, [0, 1], taper)[:, None]
    X = np.repeat(xs[:, None], m, 1)
    ed = np.clip((np.abs(zz) - .55) / .45, 0, 1) * np.sign(zz)
    line = np.stack([np.repeat(xs[:, None], m, 1) + sd, np.sign(zz) * 7.0, 0 * Z], -1)
    Z = Z + ed * wane * (NZ(line, 1.1, 3) + .4 * NZ(line, 5.0, 2)) * 1.6
    cp = rng.normal(0, .0035) if cup is None else cup
    q = np.stack([X * 2.2 + sd, Z * 9, Y * 4], -1)
    Y = Y + cp * zz ** 2 * (w / .18) + wear * NZ(q, 1.6, 2) * np.where(fr > 0, 1, .6) + (bow * np.sin(np.pi * xs / L))[:, None] + .004 * NZ(np.column_stack([xs * .7 + sd, 0 * xs, 0 * xs]), 1.0, 2)[:, None]
    zi = np.round(np.clip(zz, -1, 1) * 5) / 5
    en = jag * (NZ(np.stack([zi * 1.7 + sd, 0 * zi, 0 * zi], -1), 1.0, 2) + .5 * NZ(np.stack([zi * 5 + sd, 0 * zi, 0 * zi + 4], -1), 1.0, 1))
    ea = 1 - smooth(X, 0, min(.10, L * .3))
    eb = smooth(X, L - min(.10, L * .3), L)
    if ends[0]:
        X = X + np.abs(en) * ea
    if ends[1] and top is None:
        X = X - np.abs(en[::-1]) * eb
    if top is not None:
        cut = L + np.interp(Z, [-w / 2, w / 2], top)
        X = np.minimum(X, cut)
        X[-1] = cut[-1]
        k = max(2, int(nr * .3))                                         # spread the rows that were cut off
        for i in range(m):
            lim = X[-1, i]
            r = xs * 1.0
            j = np.searchsorted(r, lim - .002)
            j = min(max(j, 1), nr - 1)
            X[j:, i] = np.linspace(min(r[j - 1] + .001, lim), lim, nr - j + 1)[1:]
    Zu, Yu = Z.copy(), Y.copy()
    if twist:
        th = twist * (xs / L - .5)[:, None]
        Y, Z = Y * np.cos(th) - Z * np.sin(th), Y * np.sin(th) + Z * np.cos(th)
    P = a + np.stack([X, Y, Z], -1) @ M.T
    tl = st.tile(mat)
    u0, v0 = rng.random(2)
    # U is the true position on the face in every row (splits wander, so a width measured in one row would smear the grain in the others);
    # round the arrises and over the back it is the length walked
    U = np.empty((nr, m + 1))
    U[:, :nf] = Zu[:, :nf]
    for j in range(nf, m + 1):
        q_, r_ = j % m, j - 1
        U[:, j] = U[:, j - 1] + np.hypot(Zu[:, q_] - Zu[:, r_], Yu[:, q_] - Yu[:, r_])
    U = U * rng.choice([-1, 1])
    c0 = tint(rng) if col is None else np.asarray(col, float)
    C = c0 * (1 - .85 * K)[..., None] * (1 + .10 * NZ(q * [.6, .5, .5] + 7, 1.0, 2))[..., None]
    skin(g, mat, P, U / tl + u0, np.concatenate([X, X[:, :1]], 1) * rng.choice([-1, 1]) / tl + v0, np.clip(C, 0, 1))
    for i, s in ((0, -1), (-1, 1)):
        if not ends[0 if s < 0 else 1]:
            continue
        # caps: front columns joined to the back edge; end grain is a strip of one big disc
        ang, r_ = rng.random() * 6.283, rng.uniform(.10, .30)
        cz, sz = np.cos(ang), np.sin(ang)
        z, y = Z[i], Y[i]
        px, py = z, y + r_ * .36
        k_ = min(1.0, .186 / max(1e-6, float(np.hypot(px, py).max()))) / .90
        cc = disc(rng)
        uv = np.stack([cc[0] + (px * cz - py * sz) * k_, cc[1] + (px * sz + py * cz) * k_], 1)
        c = P[i].mean(0)
        F = _strip_cap(nf, m)
        Q = P[i]
        fn = np.cross(Q[F[:, 1]] - Q[F[:, 0]], Q[F[:, 2]] - Q[F[:, 0]])
        out = M[:, 0] * s
        if (fn @ out).sum() < 0:
            F = F[:, ::-1]
        g.add(endmat, Q, F, uv, np.clip(c0 * .80 * (1 - .8 * K[i])[:, None], 0, 1), np.repeat(out[None], m, 0))
    return P


def _strip_cap(nf, m):
    """triangles that zip the front columns (0..nf-1) to the back run (nf..m-1, right to left)"""
    top = list(range(nf))
    bot = list(range(m - 1, nf - 1, -1))
    i = j = 0
    F = []
    while i < len(top) - 1 or j < len(bot) - 1:
        if j >= len(bot) - 1 or (i < len(top) - 1 and (i + 1) / (len(top) - 1) <= (j + 1) / (len(bot) - 1)):
            F.append((top[i], top[i + 1], bot[j])); i += 1
        else:
            F.append((top[i], bot[j + 1], bot[j])); j += 1
    return np.array(F)


def beam(g, a, b, w, h, rng, up=Z3, mat=LB, col=None, checks=3, p=5.0, **k):
    """A squared timber: an axed log with crisp, slightly rounded arrises. w across, h along up."""
    k.setdefault("facet", .28)
    k.setdefault("wob", .028)
    k.setdefault("nc", 28)
    return log(g, a, b, w, h, rng, mat, up, p, col, checks, **k)


# ------------------------------------------------------------------------------------------------ shakes, many at once
def shakes(g, at, w, L, t, rng, mat=TP, tip="round", col=None, nu=5, nv=5, curl=.010, u0=None):
    """n shingles. at: (O, X, Y, N) each (n, 3): middle of the upper end, across, down the roof, out. w, L (n,). tip: round, point, square, axe."""
    O, X, Y, N = at
    n = len(O)
    w, L = np.broadcast_to(w, n), np.broadcast_to(L, n)
    u = np.linspace(-1, 1, nu)
    v = np.linspace(0, 1, nv) ** .85
    U, V = np.meshgrid(u, v, indexing="ij")                             # (nu, nv)
    r = rng.random((n, 1, 1)) * 60
    Ln = L[:, None, None]
    Wn = w[:, None, None]
    d = V * Ln
    # lower edge
    a = np.abs(U)
    if tip == "round":
        cut = .52 * Wn * (1 - np.sqrt(np.clip(1 - (a * .97) ** 2, 0, 1)))
    elif tip == "point":
        cut = .62 * Wn * a ** 1.15
    elif tip == "axe":
        cut = (.055 * rng.normal(0, 1, (n, 1, 1)) * (U + 1) + (rng.random((n, 1, 1)) < .3) * rng.uniform(.1, .5, (n, 1, 1)) * np.clip(U * rng.choice([-1, 1], (n, 1, 1)) - .45, 0, 1)) * Wn
        cut = cut - cut.min(1, keepdims=True) + .016 * np.abs(NZ(np.stack(np.broadcast_arrays(U * 2.6 + r, r, 0 * r), -1), 1.0, 3))
    else:
        cut = .01 * a
    cut = cut + .007 * NZ(np.stack(np.broadcast_arrays(U * 1.5 + r, r * 0 + 3, 0 * r), -1), 1.0, 2)
    d = np.minimum(d, Ln - cut * (V > .0)) * 1.0
    d = np.where(V > .62, Ln - cut - (1 - V) / .38 * (Ln * .30), V / .62 * (Ln * .70 - cut * 0))
    d[..., -1] = (Ln - cut)[..., 0] if d[..., -1].shape != (Ln - cut)[..., 0].shape else (Ln - cut)[..., 0]
    ed = 1 + .05 * NZ(np.stack(np.broadcast_arrays(np.sign(U) * 3 + r, V * 2, 0 * r), -1), 1.0, 2)
    x = U * Wn / 2 * ed
    cv = rng.normal(.002, .0045, (n, 1, 1)) * U ** 2 * (Wn / .13) + curl * rng.gamma(1.4, .5, (n, 1, 1)) * V ** 2.2 + rng.normal(0, .003, (n, 1, 1)) * U * V
    th = t * rng.uniform(.75, 1.3, (n, 1, 1)) * (.45 + .55 * V)
    z = cv + th + .0016 * NZ(np.stack(np.broadcast_arrays(U * 1.6 + r, V * 3, 0 * r), -1), 1.0, 2)
    B = lambda x, d, z: O[:, None, None] + X[:, None, None] * x[..., None] + Y[:, None, None] * d[..., None] + N[:, None, None] * z[..., None]  # noqa: E731
    top = B(x, d, z)
    c = np.stack([tint(rng, .62, 1.0) for _ in range(n)]) if col is None else np.asarray(col)
    if c.ndim == 1:
        c = np.repeat(c[None], n, 0)
    tl = st.tile(mat)
    of = rng.random((n, 2))
    gt = st.grid_tris(nu, nv)
    if np.cross(X[0], Y[0]) @ N[0] < 0:
        gt = gt[:, ::-1]
    k = nu * nv
    ix = (gt[None] + np.arange(n)[:, None, None] * k).reshape(-1, 3)
    uv = np.stack([x / tl + of[:, None, None, 0], d / tl + of[:, None, None, 1]], -1)
    cc = c[:, None, None] * (np.linspace(.55, 1.0, nv) ** .8)[None, None, :, None] * np.ones((1, nu, 1, 1))
    g.add(mat, top.reshape(-1, 3), ix, uv.reshape(-1, 2), cc.reshape(-1, 3))
    # the rim: butt end and both edges, one strip
    lp = np.concatenate([top[:, 0, :], top[:, 1:-1, -1], top[:, -1, ::-1]], 1)
    zz = np.concatenate([z[:, 0, :], z[:, 1:-1, -1], z[:, -1, ::-1]], 1)
    th_ = np.concatenate([np.broadcast_to(th, z.shape)[:, 0, :], np.broadcast_to(th, z.shape)[:, 1:-1, -1], np.broadcast_to(th, z.shape)[:, -1, ::-1]], 1)
    low = lp - N[:, None] * (th_ + .001)[..., None]
    m = lp.shape[1]
    R = np.stack([lp, low], 2)                                           # (n, m, 2, 3)
    gt = st.grid_tris(m, 2)
    fn = np.cross(R[0].reshape(-1, 3)[gt[:, 1]] - R[0].reshape(-1, 3)[gt[:, 0]], R[0].reshape(-1, 3)[gt[:, 2]] - R[0].reshape(-1, 3)[gt[:, 0]])
    mid = R[0].reshape(-1, 3)[gt].mean(1) - top[0].reshape(-1, 3).mean(0)
    if (fn * mid).sum() < 0:
        gt = gt[:, ::-1]
    ix = (gt[None] + np.arange(n)[:, None, None] * m * 2).reshape(-1, 3)
    s = np.linspace(0, 1, m)[None, :, None] * L[:, None, None] * 2
    uv = np.stack(np.broadcast_arrays((np.array([0, 1])[None, None] * .012) / tl + of[:, 0, None, None], s / tl + of[:, 1, None, None]), -1)
    g.add(mat, R.reshape(-1, 3), ix, uv.reshape(-1, 2), np.repeat(c[:, None] * .78, m * 2, 1).reshape(-1, 3))
    j = max(0, nv - 1 - max(1, nv // 2))                                   # the underside of the lower half: seen from below the eaves, between the rows
    bo = (top - N[:, None, None] * (np.broadcast_to(th, z.shape) + .001)[..., None])[:, :, [j, nv - 1]]
    gt = st.grid_tris(nu, 2)
    b0 = bo[0].reshape(-1, 3)
    if np.cross(b0[gt[0, 1]] - b0[gt[0, 0]], b0[gt[0, 2]] - b0[gt[0, 0]]) @ N[0] > 0:
        gt = gt[:, ::-1]
    uv = np.stack([x / tl + of[:, None, None, 0], d / tl + of[:, None, None, 1]], -1)[:, :, [j, nv - 1]]
    g.add(mat, bo.reshape(-1, 3), (gt[None] + np.arange(n)[:, None, None] * nu * 2).reshape(-1, 3), uv.reshape(-1, 2), np.repeat(c[:, None] * .62, nu * 2, 1).reshape(-1, 3))
    return top


# ------------------------------------------------------------------------------------------------ small things
def trenail(g, p, out, rng, r=.012, proud=.010, col=None, mat=SP):
    p, out = np.asarray(p, float), norm(np.asarray(out, float))
    c = tint(rng, .45, .75) if col is None else np.asarray(col)
    st.tube(g, mat, [p - out * .01, p + out * proud * rng.uniform(.5, 1.4)], r * rng.uniform(.85, 1.1), 8, c, end=1.0)


def iron(g, pts, r, sides=8, col=.75, **k):
    st.tube(g, "HammeredIron", pts, r, sides, np.array([1, .94, .9]) * col, cap=k.pop("cap", True), tmat="HammeredIron", **k)


def nail(g, p, out, r=.008):
    """Rose-headed clench nail."""
    p, out = np.asarray(p, float), norm(np.asarray(out, float))
    iron(g, [p - out * .003, p + out * .002, p + out * .005], [r, r * .95, r * .3], 6, .8)


def ring_pull(g, at, x, y, z, R=.05, r=.006):
    a = np.linspace(0, 2 * np.pi, 22)
    iron(g, [at(x + np.sin(k) * R, y + .012 + .006 * (1 - np.cos(k)), z - R * .9 + np.cos(k) * R) for k in a], r, 7, .85, cap=False)
    iron(g, [at(x, y - .01, z + .004), at(x, y + .02, z + .004)], .010, 7, .85)


def strap(g, at, x0, x1, y, z, w=.045, t=.006, rng=None, sg=1):
    """Forged strap hinge from the hanging side x0 to x1, tapering to a split tip, with rose nails."""
    n = 18
    s = np.linspace(0, 1, n)
    wd = w * np.interp(s, [0, .08, .8, .92, 1], [1.25, 1.0, .62, 1.05, .25])
    x = x0 + (x1 - x0) * s
    top = np.stack([np.array([at(a, y + t, z + b / 2) for a, b in zip(x, wd)]), np.array([at(a, y + t * 1.25, z) for a in x]), np.array([at(a, y + t, z - b / 2) for a, b in zip(x, wd)])], 1)
    low = np.stack([top[:, 0], top[:, 0] - at.v(0, t, 0)], 1), np.stack([top[:, 2], top[:, 2] - at.v(0, t, 0)], 1)
    tl = st.tile("HammeredIron")
    for q in (top,) + low:
        uv = np.stack([np.repeat(np.linspace(0, w, q.shape[1])[None], n, 0) / tl, np.repeat(x[:, None], q.shape[1], 1) / tl], -1)
        f = np.cross(q[1, 0] - q[0, 0], q[0, 1] - q[0, 0])
        o = at.v(0, 1, 0) if q is top else (at.v(0, 0, 1) if q is low[0] else at.v(0, 0, -1))
        st.sheet(g, "HammeredIron", q, uv, np.array([1, .92, .86]) * .8, flip=f @ o < 0)
    for s_ in (.12, .36, .60, .86):
        nail(g, at(x0 + (x1 - x0) * s_, y + t, z), at.v(0, 1, 0), .009)
    # the eye round the pintle
    iron(g, [at(x0 - np.sign(x1 - x0) * .012, y + .004, z - w * .6), at(x0 - np.sign(x1 - x0) * .012, y + .004, z + w * .6)], .013, 9, .8)


# ------------------------------------------------------------------------------------------------ weather
WOOD = (SP, LB, DW, TP, EG)


COARSE = 1.0                                                        # big halls: fewer cross sections along each timber
INSIDE = None                                                       # set by tparts.Roof.shelter: says what stands indoors


def weather(shelter, north=(0, 1), rain=(.5, -1), base=0.0, tar=(.150, .112, .080), runs=1.0, age=1.0, silver=(.97, .94, .885), green=.6, warm=(.76, .485, .285), low=.55):
    """-> paint function over the light base wood (mean .33 linear). shelter(P): 0 open .. 1 dry under the eaves.
    Rain bleaches wood to silver; where it does not reach, the wood stays sunburnt brown with rests of black tar that has run down.
    The two meet in a ragged line of runs; water off the eaves keeps the lowest boards pale; a green film on the north side, damp at the foot."""
    no, ra = norm(np.array([*north, 0.0])), norm(np.array([*rain, .55]))
    tar, silver, warm = np.array(tar), np.array(silver), np.array(warm)

    def f(P, N):
        P, N = P.astype(float), N.astype(float)
        sh = np.clip(shelter(P), 0, 1)
        fa = np.clip(N @ ra, -1, 1)
        h = np.stack([P[:, 0], P[:, 1], P[:, 2] * .055], -1)
        st1 = NZ(h, 17.0, 2)                                             # narrow runs of water and tar, straight down
        st2 = NZ(h, 4.3, 2)
        big = NZ(P, .55, 3)
        e = .74 - 1.02 * sh + .17 * fa + .24 * np.clip(N[:, 2], -.7, 1) + .17 * big + .10 * st2 + .17 * runs * st1
        e = np.clip(age * smooth(e, .22, .66), 0, 1)[:, None]            # 1 silver, 0 brown
        t1 = (1 + .13 * st2 + .12 * NZ(P + 21, 1.1, 2) + .07 * st1)[:, None]
        yel = np.clip(NZ(P + 63, .8, 2) + .25, 0, 1)[:, None]            # straw-coloured where the grey is thin
        s_ = silver * (1 - .55 * yel * np.array([.02, .16, .36])) * t1
        w_ = warm * (1 + .22 * st2 + .24 * NZ(P + 11, 1.3, 2))[:, None] * (1 - .15 * smooth(sh, .6, 1.0))[:, None]
        k = w_ * (1 - e) + s_ * e
        # tar: rests of it in the shelter, in runs
        tr = smooth(st1 * .8 + .7 * NZ(P + 87, .9, 2) + .35 * sh - .55 * e[:, 0], .30, .78) * np.clip(sh * 1.5, 0, 1) * runs * .72
        k = k * (1 - tr[:, None]) + tar * tr[:, None]
        # green film where the sun does not come
        nn = np.clip(N @ no, 0, 1) * green * smooth(NZ(P + 40, .9, 3) + low * (1 - np.clip((P[:, 2] - base) / 2.2, 0, 1)), -.05, .75) * (1 - .6 * sh)
        k = k * (1 - nn[:, None] * (1 - np.array([.62, .72, .36])))
        # wet foot
        d = 1 - smooth(P[:, 2] - base + .12 * NZ(P, 2.6, 2), .02, .42)
        k = k * (1 - d[:, None] * np.array([.34, .28, .42]))
        if ins is not None:                                               # indoors: dry pale-brown wood, sooted towards the roof
            i, z = ins(P)
            so = smooth(z + .10 * NZ(P, 1.5, 2), .30, .85)[:, None]
            k = np.where(i[:, None], (np.array([1.0, .84, .64]) * (1 - so) + np.array([.46, .36, .27]) * so) * (1 + .12 * st2)[:, None], k)
        return np.clip(k, .09, 1)
    ins = INSIDE
    return f
