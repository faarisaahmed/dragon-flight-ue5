"""Doors, frames, peat, tubs, ropes: the small things of a farmyard. Local frames: X right, Y out of the wall, Z up."""
import numpy as np

import st
import stones as X
import turf as T
from st import norm, smooth

SP, TP, LB, DW = "SilverPine", "TarredPine", "LogBarkless", "Driftwood"


class At:
    """A local frame as a function: at(x, y, z) -> world"""

    def __init__(self, o, out, up=(0, 0, 1)):
        self.o = np.asarray(o, float)
        self.M = st.frame(y=np.asarray(out, float), z=up)

    def __call__(self, x, y=0.0, z=0.0):
        return self.o + self.M @ np.array([x, y, z], float)

    def v(self, x, y, z):
        return self.M @ np.array([x, y, z], float)

    def moved(self, x, y, z):
        a = At(self(x, y, z), self.M[:, 1])
        a.M = self.M
        return a


def low_dirt(z0=0.0, h=.5, k=.45, col=(.95, 1, .9)):
    """Splash and green rot at the foot of upright wood."""
    c = np.array(col)
    return lambda P: 1 - k * (1 - smooth(P[..., 2] - z0 + .06 * st.NZ(P, 7, 2), 0, h))


def planks(g, mat, at, x0, x1, z0, z1, rng, t=.028, w=(.13, .21), y=0.0, gap=.006, top=None, dirt=True, col=None, over=False, jag=.012, side=False):
    """Upright boards from x0 to x1. top(x): height of the upper end. over: every other board laps over its neighbours."""
    x, i = x0, 0
    while x < x1 - .02:
        ww = min(rng.uniform(*w), x1 - x)
        if x1 - x - ww < .06:
            ww = x1 - x
        c = x + ww / 2
        zt = (z1 if top is None else top(c)) + rng.normal(0, jag * .4)
        zb = z0 + rng.normal(0, jag)
        yy = y + rng.normal(0, .003) + (t * .85 if over and i % 2 else 0)
        wd = ww - gap + (.035 if over and i % 2 else 0)
        if zt - zb > .08:
            tl = rng.normal(0, .004)
            if top is None:
                st.board(g, mat, at(c - tl, yy, zb), at(c + tl, yy, zt), wd, t, at.v(0, 1, 0), rng, col=st.wood_tint(rng, *(col or (.70, 1.0))), dirt=low_dirt(at.o[2] + z0) if dirt else None)
            else:
                bevel_board(g, mat, at, c, yy, zb, top(c - wd / 2), top(c + wd / 2), wd, t, rng, col or (.70, 1.0), low_dirt(at.o[2] + z0) if dirt else None)
        x += ww
        i += 1


def bevel_board(g, mat, at, c, y, z0, zl, zr, w, t, rng, col, dirt):
    """An upright board with a slanting top, for gables."""
    k = st.Geo()
    zt = max(zl, zr)
    st.board(k, mat, at(c, y, z0), at(c, y, zt), w, t, at.v(0, 1, 0), rng, col=st.wood_tint(rng, *col), dirt=dirt, endwear=.004)
    for m in k.p:
        q = []
        for (p, n, uv, cc, tr, u1) in k.p[m]:
            l = (p - at.o) @ at.M
            lim = np.interp(l[:, 0], [c - w / 2, c + w / 2], [zl, zr])
            f = np.where(l[:, 2] > lim, lim, l[:, 2])
            l = np.column_stack([l[:, :2], f])
            q.append(((l @ at.M.T + at.o).astype("f4"), n, uv, cc, tr, u1))
        k.p[m] = q
    g.join(k)


def door(g, at, w, h, rng, mat=SP, frame_mat=LB, jamb=.13, col=(.58, .85), ajar=0.0, ledge=True):
    """A low plank door in a heavy frame. at: threshold middle. The leaf sits 6 cm back between the posts."""
    # the dark behind the cracks
    for (x0, x1, z0, z1) in ((-w / 2 - .02, w / 2 + .02, -.02, h + .02),):
        q = np.array([at(x0, -.13, z0), at(x1, -.13, z0), at(x1, -.13, z1), at(x0, -.13, z1)])
        g.add("Peat", q, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) * .5, .25, np.repeat(at.v(0, 1, 0)[None], 4, 0))
    # posts: split trunks, not quite straight
    for s in (-1, 1):
        x = s * (w / 2 + jamb / 2)
        st.beam(g, frame_mat, at(x + rng.normal(0, .008), 0, -.05), at(x + rng.normal(0, .012), rng.normal(0, .01), h + .02), jamb * rng.uniform(.95, 1.15), .15, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .62, .85), dirt=low_dirt(at.o[2]), wear=.012, nw=5)
    st.beam(g, frame_mat, at(-w / 2 - jamb * 1.7, .012, h + .08), at(w / 2 + jamb * 1.7, .012, h + .08 + rng.normal(0, .015)), .16, .17, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .62, .85), wear=.014, nw=5)
    st.beam(g, frame_mat, at(-w / 2 - .02, .0, .03), at(w / 2 + .02, .0, .03), .09, .15, at.v(0, 1, 0), rng, col=(.42, .40, .37), wear=.014, nw=5)       # worn sill
    planks(g, mat, at.moved(0, -.05, 0), -w / 2 + .008, w / 2 - .008, .085, h - .012, rng, t=.032, w=(.14, .22), col=col)
    if ledge:
        for z in (.30 * h, .78 * h):
            st.board(g, mat, at(-w / 2 + .03, -.018, z), at(w / 2 - .03, -.018, z + rng.normal(0, .01)), .10, .03, at.v(0, 1, 0), rng, col=st.wood_tint(rng, .6, .8))
            for x in np.linspace(-w / 2 + .10, w / 2 - .10, 4):                                                    # wooden trenails
                st.tube(g, SP, [at(x, -.01, z), at(x + .001, .008, z)], .009, 7, .55)
        # strap hinges of hide at one side, a wooden latch and a toggle on a thong at the other
        for z in (.30 * h, .78 * h):
            st.board(g, "TarredLeather", at(-w / 2 - .06, .002, z), at(-w / 2 + .13, .002, z), .07, .006, at.v(0, 1, 0), rng, col=(.9, .9, .9), endwear=.004)
        st.board(g, LB, at(w / 2 - .20, .012, h * .54), at(w / 2 + .05, .012, h * .54 + .006), .045, .028, at.v(0, 1, 0), rng, col=(.55, .5, .44))
        st.rope(g, [at(w / 2 - .12, .02, h * .54 + .10), at(w / 2 - .125, .035, h * .54 + .02), at(w / 2 - .12, .032, h * .54 - .07)], .009, "HempRope", 6)
    # polished dark by hands, wet at the foot: paint
    return g


def slab(g, xy, sx, sy, t, rng, z=0.0, yaw=0.0, mix=None, tilt=.03, mat=None):
    """One flat stone lying in the ground."""
    L = X.lib()
    i = rng.choice(np.where(L["K"] == 1)[0])
    M = st.rotz(yaw) @ st.frame(x=(1, 0, rng.normal(0, tilt)), z=(rng.normal(0, tilt), rng.normal(0, tilt), 1))
    ys = sy / np.ptp(L[f"p{i}_0"][:, 1])

    def fl(p):
        p = p.copy()
        k = p[:, 2].max() * .55
        p[:, 2] = np.where(p[:, 2] > k, k + (p[:, 2] - k) * .22, p[:, 2])           # trodden flat
        return p
    X.put(g, i, 0 if sx > .5 else 1, np.array([sx, ys, t / L["H"][i]]), M, np.array([xy[0], xy[1], z]), rng, mix or X.ROCK, mat, mirror=rng.choice([-1, 1]), deform=fl)


def flags(g, pts, rng, size=(.4, .75), t=.12, z=.0, mix=None, jitter=.05):
    for p in pts:
        s = rng.uniform(*size)
        slab(g, np.asarray(p)[:2] + rng.normal(0, jitter, 2), s, s * rng.uniform(.6, .9), t, rng, z + rng.normal(0, .008), rng.random() * 6.28, mix)


# ------------------------------------------------------------------------------------------------ peat
def peat_brick(rng, nz, l=.32, w=.13, h=.10, n=(6, 4, 4)):
    """A dried peat: shrunken, bent, fibrous."""
    P, F = [], []
    m = 0
    for ax in range(3):
        for s in (-1, 1):
            i, j = [k for k in range(3) if k != ax]
            a, b = np.meshgrid(np.linspace(-1, 1, n[i]), np.linspace(-1, 1, n[j]), indexing="ij")
            q = np.zeros(a.shape + (3,)); q[..., i], q[..., j], q[..., ax] = a, b, s
            t = st.grid_tris(n[i], n[j])
            fl = (s < 0) ^ (ax == 1)
            F.append((t[:, ::-1] if fl else t) + m)
            P.append(q.reshape(-1, 3)); m += a.size
    P, F = np.vstack(P), np.vstack(F)
    r = P / np.linalg.norm(P, axis=1, keepdims=True)
    q = P * .80 + r * .30
    sz = np.array([l, w, h]) / 2 * rng.uniform(.85, 1.15, 3)
    p = q * sz
    p = p * (1 + .16 * nz(P * .9 + rng.random(3) * 50, 1.0, 3)[:, None])
    p[:, 2] += .012 * np.sin(P[:, 0] * 1.6) * rng.choice([-1, 1])
    p[:, 1] += .010 * P[:, 0] ** 2 * rng.choice([-1, 1])
    return p, F


def peat_stack(g, at, rng, L=1.9, D=.95, H=1.05, tufts=1.0):
    """Peats stacked on edge in leaning courses, the ends turned, loose ones on top. at: middle of the front foot, X along."""
    nz = st.Noise(int(rng.integers(9e5)))
    temp = [peat_brick(rng, nz) for _ in range(14)]
    fib = []

    def lay(c, yaw, pitch, roll, k=1.0):
        p, f = temp[int(rng.integers(len(temp)))]
        R = st.rotz(yaw) @ np.array([[np.cos(pitch), 0, np.sin(pitch)], [0, 1, 0], [-np.sin(pitch), 0, np.cos(pitch)]]) @ np.array([[1, 0, 0], [0, np.cos(roll), -np.sin(roll)], [0, np.sin(roll), np.cos(roll)]])
        w = p * k @ R.T + c
        w = np.array(at.o) + w @ at.M.T
        q, n, t, sd = st.split_box(w, st.vnormals(p @ R.T @ at.M.T, f), f)
        o = rng.random(2)
        v = rng.uniform(.55, 1.0) if rng.random() < .8 else 1.0
        g.add("Peat", q, t, st.tri_uv(q, n, "Peat", o), v * np.array([1, .95, .88]), n)
        if rng.random() < .5 * tufts:
            fib.append(np.array(at.o) + at.M @ (np.asarray(c) + R @ np.array([.15 * rng.choice([-1, 1]), 0, .03])))
    z, k = .05, 0
    while z < H:
        f = z / H
        l, d = L * (1 - .20 * f), D * (1 - .32 * f)
        ln = .45 * (1 if k % 2 else -1)
        for row, y0 in enumerate((d / 2 - .15, 0, -d / 2 + .15)):
            if row == 1 and z < H * .72:
                continue
            x = -l / 2 + .06
            while x < l / 2:
                # headers: the ends of the peats look out of the stack
                lay([x, y0 - D * .5 + rng.normal(0, .02), z + rng.normal(0, .012)], np.pi / 2 + rng.normal(0, .12), rng.normal(0, .10), ln + rng.normal(0, .10), rng.uniform(.9, 1.12))
                x += rng.uniform(.10, .125)
        for s in (-1, 1):
            y = -d / 2 + .1
            while y < d / 2:
                lay([s * (l / 2 - .10) + rng.normal(0, .02), y - D * .5, z], rng.normal(0, .15), rng.normal(0, .1), ln + rng.normal(0, .1))
                y += .12
        z += .118
        k += 1
    for _ in range(int(26 * L)):
        x, y = rng.uniform(-.40, .40) * L * .8, rng.uniform(-.34, .34) * D * .7
        lay([x, y - D * .5, H - .02 + rng.uniform(0, .10) * (1 - abs(x) / L)], rng.random() * 6.28, rng.normal(0, .3), rng.random() * 6, 1.0)
    for _ in range(int(10 * L)):                                             # crumbled round the foot
        a = rng.random() * 6.28
        lay([np.cos(a) * (L * .5 + rng.uniform(.0, .25)), -D * .5 + np.sin(a) * (D * .5 + rng.uniform(.05, .3)), .035], rng.random() * 6.28, rng.normal(0, .15), rng.normal(0, .3), rng.uniform(.5, 1.0))
    if fib:
        f = np.array(fib)
        i = np.repeat(np.arange(len(f)), 9)
        T.blades(g, rng, f[i] + rng.normal(0, .02, (len(i), 3)), rng.random(len(i)) * 6.28, rng.uniform(.03, .09, len(i)), rng.uniform(.0014, .0028, len(i)), rng.uniform(.3, 1.6, len(i)), rng.uniform(.2, 1.4, len(i)), rng.choice(T.DEAD, len(i)), 3, paint=.75)


# ------------------------------------------------------------------------------------------------ coopered and woven things
def tub(g, at, rng, r=.27, h=.62, belly=.07, staves=15, open_top=True, mat=SP, hoops=(.12, .30, .72, .90), water=None, col=(.55, .85)):
    """A stave-built tub or cask with withy hoops."""
    def rad(t):
        return r * (1 + belly * np.sin(np.pi * np.clip(t * .9 + .05, 0, 1)) - belly * .5)
    zs = np.linspace(0, h, 9)
    for k in range(staves):
        a0, a1 = 2 * np.pi * (k + .025) / staves, 2 * np.pi * (k + .975) / staves
        a = np.linspace(a0, a1, 4)
        hh = h + rng.normal(0, .006)
        z = zs * hh / h
        R = rad(z / hh)[:, None] + .006 * rng.random()
        e = np.array([.006, 0, 0, .006])
        out = np.stack([np.cos(a)[None] * (R - e), np.sin(a)[None] * (R - e), np.repeat(z[:, None], 4, 1)], -1)
        Ri = R - .022
        inn = np.stack([np.cos(a)[None] * Ri, np.sin(a)[None] * Ri, np.repeat(z[:, None], 4, 1)], -1)
        t = st.tile(mat)
        o = rng.random(2)
        c = st.wood_tint(rng, *col)
        u = (a - a0) * r / t + o[0]
        uv = np.stack(np.broadcast_arrays(u[None], z[:, None] / t + o[1]), -1)
        d = (1 - .4 * (1 - smooth(z, 0, .25)))[:, None, None] * np.ones((1, 4, 1))
        w = lambda q: at.o + q @ at.M.T  # noqa: E731
        st.sheet(g, mat, w(out), uv, c * d, flip=True)
        st.sheet(g, mat, w(inn), uv, c * .45 * np.ones((9, 4, 1)), flip=False)
        for zi, fl in ((-1, False), (0, True)):
            q = np.stack([out[zi], inn[zi]], 0)
            st.sheet(g, mat, w(q), np.stack([uv[zi], uv[zi] + .02], 0), c * .8, flip=not fl)
        sd = np.stack([out[:, 0], inn[:, 0]], 1); st.sheet(g, mat, w(sd), np.stack([uv[:, 0], uv[:, 0] + .02], 1), c * .35, flip=True)
    for f in hoops:
        a = np.linspace(0, 2 * np.pi, 30)
        for dz in (-.011, .011):
            R = rad(f) + .014
            st.tube(g, LB, at.o + np.stack([np.cos(a) * R, np.sin(a) * R, np.full(30, f * h + dz) + .003 * np.sin(a * 2)], 1) @ at.M.T, .0095, 6, (.50, .43, .34), cap=False, uoff=rng.random())
    a = np.linspace(0, 2 * np.pi, 25)[:-1]
    zt = h * .08 if water is None and open_top else h * (water or .97)
    R = rad(.5) * .96
    q = np.vstack([np.stack([np.cos(a) * R, np.sin(a) * R, np.full(24, zt)], 1), [[0, 0, zt]]])
    f = np.array([(i, (i + 1) % 24, 24) for i in range(24)])
    g.add(mat if water is None else "ST_Water", at.o + q @ at.M.T, f, q[:, :2] / st.tile(SP), .5 if water is None else 1.0)


def heap(g, c, R, h, rng, mat="ST_Trodden", col=.8, res=.06, seed=0, stretch=(1, 1), yaw=0, sharp=1.5, amp=.05, foot=False):
    """A mound (midden, ash) whose foot dips into the ground. foot: dips fast, no lifted rim"""
    n = int(2 * R * 1.2 / res)
    x = np.linspace(-1.2, 1.2, n)
    A, B = np.meshgrid(x, x, indexing="ij")
    q = np.stack([A * R * stretch[0], B * R * stretch[1]], -1)
    nz = st.Noise(40 + seed)
    d = np.hypot(A, B) + .14 * nz(q, 1.2, 3)
    H = h * np.clip(1 - d, -.25, 1) ** 1 * (1 + 0 * d)
    H = np.where(d < 1, h * (1 - np.maximum(d, 0) ** sharp), -h * (d - 1) * 1.5) + amp * nz(q, 2.2, 3) + .4 * amp * nz(q, 7, 2)
    if foot:
        H = np.maximum(H - .9 * np.maximum(d - .93, 0) - amp * .5 * smooth(d, .6, 1.0), -.25)
    W = q @ np.array([[np.cos(yaw), np.sin(yaw)], [-np.sin(yaw), np.cos(yaw)]]) + np.asarray(c)[:2]
    P_ = np.concatenate([W, H[..., None]], -1)
    t = st.tile(mat)
    st.sheet(g, mat, P_, W / t, col * (.8 + .2 * smooth(H, 0, h))[..., None] * np.ones(3), out=(0, 0, 1))
    return P_


def ladder(g, a, b, w, rng, rungs=7, mat=DW):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = norm(b - a)
    s = norm(np.cross(d, [0, 0, 1.0]))
    for k in (-1, 1):
        st.pole(g, mat, a + s * k * w / 2, b + s * k * w * .42, .036, rng, sides=9, col=st.wood_tint(rng, .55, .75))
    for i in range(rungs):
        t = (i + .6) / rungs
        c = a + (b - a) * t
        st.pole(g, mat, c - s * (w / 2 + .05), c + s * (w / 2 + .05), .020, rng, r1=.020, sides=8, n=4, col=st.wood_tint(rng, .5, .75))
