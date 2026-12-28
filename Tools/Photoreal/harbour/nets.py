"""Nets as real meshes of twine: hung over poles, heaped, furled along a spar, with head line, floats and sinkers. Shapes come from sim.py."""
import numpy as np

import hb as H
from hb import B, DW, Geo, HEMP, HW, LB, NY, NZ, Net, SP, Sim, TROPE, X, Z3, frame, norm, smooth, st, tint

BARK = (.98, .80, .66)                                    # twine steeped in bark liquor over the tarred texture
PALE = (.80, .72, .58)


def twine(kind):
    return dict(bark=(HEMP, (.36, .235, .150)), old=(HEMP, (.46, .40, .33)), pale=(HEMP, (.80, .74, .62)), tar=(TROPE, (.75, .72, .70)))[kind]


def hung(g, a, b, rng, W=None, drop=1.6, bar=.06, r=.0014, open_=.11, kind="bark", rail=.045, ground=None, tie=.30, foot=True, side=1, over=0.0, floats=0, wind=0.0, steps=260, caps=(), lift=(), hang=.05, bunch=.8):
    """A net hung by its head line under (or thrown over: over = how much of it falls on the far side) the rail a-b.
    open_ small = bunched into folds the way nets are gathered to dry."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ax = norm(b - a); L = np.linalg.norm(b - a); q = norm(np.cross(ax, Z3)) * side
    vb = bar * np.sqrt(1 - .45 ** 2)
    nw, nh = int(L / (2 * bar * open_)), int((drop + over) / vb) + 1
    net = Net(nw, nh, bar)
    P = net.lay(lambda U, V: np.stack([U, 0 * U, V], -1), open_)
    U = P[:, 0] * (L / max(P[:, 0].max(), 1e-6)); lam = rng.uniform(.42, .60); ph0 = rng.random() * 6.28
    U = np.clip(U + bunch * lam / 6.283 * np.sin(6.283 * U / lam + ph0 + 1.4 * NY(np.column_stack([U * .9, 0 * U, 0 * U + 3]), 1.0, 1)), 0, L)      # gathered in bunches along the pole
    V = P[:, 2] * (vb / (bar * np.sqrt(1 - open_ ** 2)))
    s = Sim(thick=.012, pad=r * 2.5, mu_ground=.8)
    s.flat(-50 if ground is None else ground)
    s.cap(a - ax * .3, b + ax * .3, rail, .9)
    for c in caps:
        s.cap(*c)
    ph = U * 17 + 3.2 * NY(np.column_stack([U * 1.3, 0 * U, 0 * U + rng.random() * 40]), 1.0, 2)
    fold = .10 * np.sin(ph) * np.clip(.35 + V / .5, 0, 1) + .03 * NY(np.column_stack([U * 5, V * 2, 0 * U + rng.random() * 40]), 1.0, 2)
    if over:
        s_ = V - over * (1 + .22 * np.sin(U * 5.1 + ph0) + .15 * np.sin(U * 11.3))                                                          # arc over the top of the rail
        R0 = rail + r * 3
        th = np.clip(s_ / R0, -np.pi / 2, np.pi / 2)
        y = np.sin(th) * R0
        z = np.cos(th) * R0 - np.maximum(np.abs(s_) - R0 * np.pi / 2, 0)
        off = np.maximum(np.abs(s_) - R0 * np.pi / 2, 0)
        y = y + np.sign(s_) * np.abs(fold) * np.clip(off / .25, 0, 1)
        P = a + ax * U[:, None] + q * y[:, None] + Z3 * z[:, None]
        fixed = None
    else:
        P = a + ax * U[:, None] + q * (fold * .8 * np.clip(V / .3, 0, 1) + rail * .0)[:, None] - Z3 * (V + rail + hang)[:, None]
        row = net.k[:, 0]
        fixed = np.zeros(len(P), bool); fixed[row] = True
        # head line sags between its ties
        Lt = max(1, int(L / tie))
        sg = .035 * np.abs(np.sin(np.pi * U[row] / L * Lt)) * (1 + .4 * np.sin(U[row] * 3.1))
        P[row] = a + ax * U[row][:, None] + q * (.012 * np.sin(U[row] * 9))[:, None] - Z3 * (rail + hang * .3 + sg)[:, None]
    if ground is not None:
        P[:, 2] = np.maximum(P[:, 2], ground + .004 + .02 * rng.random(len(P)))
    net.put(s, P, fixed)
    bot = net.k[:, -1]
    if foot:                                                                # the foot line keeps the lower edge together
        s.link(bot[1:], bot[:-1], L / nw * 1.02, 1e-6)
    top0 = net.k[:, 0]
    if over:
        s.link(top0[1:], top0[:-1], L / nw * 1.02, 1e-6)
    for i, p in lift:
        s.w[0][net.k[int(i * (nw - 1)), -1]] = 0; s.x[0][net.k[int(i * (nw - 1)), -1]] = p
    if wind:
        s.f[0][:] = q * wind
    s.run(steps, 14, damp=1.8)
    x = s.x[:len(P)]
    mat, col = twine(kind)
    H.net_mesh(g, net, x, r, rng, mat, col)
    head, ft = x[net.k[:, 0]], x[net.k[:, -1]]
    lm, lc = (TROPE, (1, .92, .85)) if kind != "pale" else (HEMP, (.8, .74, .62))
    H.laid(g, H.spline(head[::max(1, nw // 60)], .02), r * 5.5, lm, rng, lc, sides=7, fuzz=30, per=.42)
    if foot:
        H.laid(g, H.spline(ft[::max(1, nw // 60)], .02), r * 5.0, lm, rng, lc, sides=7, fuzz=30, per=.42)
    if not over:
        for k in range(Lt + 1):                                              # ties round the rail
            i = min(nw - 1, int(k / Lt * (nw - 1)))
            c = a + ax * (head[i] - a) @ ax if False else a + ax * ((head[i] - a) @ ax)
            t = np.linspace(-1.75 * np.pi, 1.75 * np.pi, 34)
            p = c + q * (np.sin(t) * (rail + .004))[:, None] + Z3 * (np.cos(t) * (rail + .004))[:, None] + ax * (t * .0022)[:, None]
            p = np.vstack([[head[i]], p, [head[i] + ax * .004]])
            st.rope(g, p, .0045, lm, 5, np.array(lc) * .9)
            e = p[-1]
            st.rope(g, H.spline([e, e + q * .015 - Z3 * .02, e + q * .01 - Z3 * .07], .012), .0035, lm, 4, np.array(lc) * .8)
    return net, x


def heap(g, c, R0, h, rng, n=(84, 58), bar=.046, r=.0012, kind="bark", floats=8, stones=5, line=True, squash=(1, 1), steps=170, floor=None, core=True, tail=None):
    """A net thrown down in a pile, its head line with wooden floats and foot line with stone sinkers wandering through it."""
    c = np.asarray(c, float)
    net = Net(*n, bar)
    P = net.lay(lambda U, V: np.stack([U, V, 0 * U], -1), .5)
    U, V = P[:, 0] / P[:, 0].max(), P[:, 1] / P[:, 1].max()
    sd = rng.random() * 90
    q = np.column_stack([U * 3.4, V * 2.6, 0 * U + sd])
    fx = NY(q, 1.0, 2) + .22 * NY(q * 2.6 + 9, 1.0, 1); fy = NY(q + 31, 1.0, 2) + .22 * NY(q * 2.6 + 57, 1.0, 1)
    # zig-zag layers: pulled in arm over arm
    ang = U * 6.283 * 2.3 + 1.3 * fx
    rad = R0 * .85 * np.clip(np.abs(.95 * np.sin(V * np.pi * 5 + ang * .3 + fy)), .05, 1) ** .6
    lay = (V + .12 * fx) * 1.0
    dome = np.sqrt(np.clip(1 - (rad / (R0 * 1.08)) ** 2, .03, 1))
    P = np.stack([c[0] + np.cos(ang) * rad * squash[0] + .30 * R0 * fx, c[1] + np.sin(ang) * rad * squash[1] + .30 * R0 * fy, c[2] + .02 + h * 1.5 * dome * np.clip(.25 + .75 * lay, .05, 1.2) + .02 * rng.random(len(U))], 1)
    s = Sim(thick=.022, pad=.004, mu_ground=1.2)
    if floor:
        s.field(*floor)
    else:
        s.flat(c[2])
    if core:                                                                # what it lies on: more of the same net
        s.caps.append([c[0] - R0 * .28 * squash[0], c[1], c[2] + h * .06, c[0] + R0 * .28 * squash[0], c[1], c[2] + h * .06, h * .52, .95])
    net.put(s, P)
    s.run(steps, 10, damp=3.2)
    x = s.x
    mat, col = twine(kind)
    H.net_mesh(g, net, x, r, rng, mat, col, segs=3, curl=.20)
    if core:
        a = np.linspace(0, 2 * np.pi, 27); t = np.linspace(0, 1, 9)
        rr = (R0 * .30 * np.array(squash)[None] + h * .47 * np.sin(t * np.pi / 2)[::-1][:, None])
        Q = np.stack([c[0] + np.cos(a)[None] * (np.sin((1 - t) * np.pi / 2) * (R0 * .28 * squash[0] + h * .46))[:, None], c[1] + np.sin(a)[None] * (np.sin((1 - t) * np.pi / 2) * h * .46)[:, None], c[2] + h * .06 + (np.sin(t * np.pi / 2) * h * .46)[:, None] * np.ones(27)], -1)
        Q += .012 * NZ(Q, 14.0, 2)[..., None]
        st.sheet(g, mat, Q, Q[..., :2] * 14, np.array(col) * .45, away=c)
    lm, lc = (TROPE, (1, .92, .85)) if kind != "pale" else (HEMP, (.8, .74, .62))
    out = dict(net=net, x=x)
    if line:
        for row, d in ((0, .010), (n[1] - 1, .008)):
            q = x[net.k[:, row]] + Z3 * .008
            H.laid(g, H.spline(q[::2], .012), d, lm, rng, lc, sides=7, fuzz=20, per=.42)
        k = net.k[:, 0]
        for i in np.linspace(3, n[0] - 4, floats).astype(int) if floats else ():
            p = x[k[i]]; t = norm(x[k[i + 1]] - x[k[i - 1]])
            float_(g, p + Z3 * .012, t, rng)
        k = net.k[:, -1]
        for i in np.linspace(4, n[0] - 5, stones).astype(int) if stones else ():
            sinker(g, x[k[i]] + Z3 * .012, rng, .034)
    return out


def float_(g, p, t, rng, L=None, w=None, mat=None):
    """wooden net float: a flat oval of pine, bored or notched at the ends"""
    L, w = L or rng.uniform(.10, .15), w or rng.uniform(.045, .062)
    M = frame(x=t, z=Z3 + rng.normal(0, .35, 3))
    s = np.linspace(0, 1, 15)
    k = np.sin(np.pi * np.clip(s, .02, .98)) ** .42
    k = k * (1 - .28 * np.exp(-((np.abs(s - .5) - .36) / .035) ** 2))        # notches for the seizing
    pr = H.rrect(1, 1, .32, 3)[None] * np.stack([w * k, .032 * k ** .7], 1)[:, None]
    C = np.asarray(p, float) + ((s - .5) * L)[:, None] * M[:, 0]
    H.sweep(g, mat or DW, C, np.repeat(M[:, 1][None], 15, 0), np.repeat(M[:, 2][None], 15, 0), pr, tint(rng, .55, .95), uoff=rng.random(2))
    for e in (-.36, .36):
        H.seizing(g, np.asarray(p) + M[:, 0] * e * L, M[:, 0], w * .36, .010, .003, rng, el=.42, sides=4, mat=TROPE, col=(1, .9, .8), other=M[:, 2])


def sinker(g, p, rng, r=.035, mat=None):
    """beach pebble with a groove pecked round it and a turn of line"""
    k = Geo()
    X.loose(k, (0, 0), r * 2, rng, z=0, sink=.0, mat=mat, lod=1)
    lo, hi = k.bounds()
    k = k.moved(np.eye(3), np.asarray(p, float) - (np.array(lo) + hi) / 2)
    g.join(k)
    e = (np.array(hi) - lo) / 2
    a = np.linspace(0, 2 * np.pi, 17)
    for o in (0, 1):
        q = np.stack([0 * a, np.cos(a) * e[1] * 1.03, np.sin(a) * e[2] * 1.05], 1) if not o else np.stack([np.cos(a) * e[0] * 1.03, 0 * a, np.sin(a) * e[2] * 1.05], 1)
        st.rope(g, q + p, .0035, TROPE, 5, (1, .92, .85))


def furl(g, a, b, r, rng, bar=.06, tw=.0014, kind="bark", ties=.55, nw=None, sag=.0, turns=1.6, under=None, strands=10):
    """A net rolled and bunched along a-b: its bars run nearly lengthwise, squeezed at each tie."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); M = frame(x=b - a, z=Z3)
    nh = int(L / (bar * .985)); nw = nw or strands * 7
    net = Net(nw, nh, bar)
    i, j = np.meshgrid(np.arange(nw), np.arange(nh), indexing="ij")
    s = (j + .5) / nh * L + .012 * rng.normal(size=i.shape)
    n = max(1, round(L / ties))
    sq = 1 - .48 * np.exp(-((((s / L * n) + .5) % 1 - .5) * L / n / .045) ** 2)
    f = (i + (j % 2) * .5) / nw
    sd = rng.random() * 50
    th = f * 2 * np.pi * turns * 2.7 + 1.1 * NY(np.stack([s * 1.4, f * 5, 0 * s + sd], -1), 1.0, 2) + s * .5
    rr = r * np.sqrt(np.clip((f * 7.3) % 1, .45, 1)) * sq * (1 + .22 * NY(np.stack([s * 2.2, np.cos(th) * 1.2, np.sin(th) * 1.2 + sd], -1), 1.0, 2))
    y, z = np.cos(th) * rr, np.sin(th) * rr - .15 * r - sag * np.sin(np.pi * s / L)
    P = a + s.reshape(-1, 1) * M[:, 0] + y.reshape(-1, 1) * M[:, 1] + z.reshape(-1, 1) * M[:, 2]
    mat, col = twine(kind)
    H.net_mesh(g, net, P, tw, rng, mat, col, segs=1)
    st.tube(g, mat, [a + (b - a) * t - Z3 * (sag * np.sin(np.pi * t) + .1 * r) for t in np.linspace(0, 1, 14)], r * .40, 9, np.array(col) * .7, vrep=None, cap=True, tmat=mat)
    for k in range(n):
        t = (k + .0) / n if False else (k + .5) / n
        p = a + (b - a) * (np.round(t * n) / n if False else t) - Z3 * (.15 * r + sag * np.sin(np.pi * t))
    for k in range(0, n + 1):
        t = np.clip(k / n, .01, .99)
        p = a + (b - a) * t - Z3 * (.15 * r * 1 + sag * np.sin(np.pi * t))
        H.seizing(g, p, M[:, 0], r * .60, .035, .007, rng, mat=HEMP, col=(.62, .54, .44))
    return net, P
