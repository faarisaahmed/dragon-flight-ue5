"""Nets as real meshes of twine: hung over poles, heaped, furled along a spar, with head line, floats and sinkers. Shapes come from sim.py."""
import numpy as np

import hb as H
from hb import B, DW, Geo, HEMP, HW, LB, NY, NZ, Net, SP, Sim, TROPE, X, Z3, frame, norm, smooth, st, tint

BARK = (.98, .80, .66)                                    # twine steeped in bark liquor over the tarred texture
PALE = (.80, .72, .58)


def twine(kind):
    return dict(bark=(HEMP, (.36, .235, .150)), old=(HEMP, (.46, .40, .33)), pale=(HEMP, (.80, .74, .62)), tar=(TROPE, (.75, .72, .70)))[kind]


def hung(g, a, b, rng, W=None, drop=1.6, bar=.06, r=.0014, open_=.11, kind="bark", rail=.045, ground=None, tie=.30, foot=True, side=1, over=0.0, floats=0, wind=0.0, steps=260, caps=(), lift=(), hang=.05, bunch=.8, swag=0.0):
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
    if swag and not over:                                                       # caught up on the rail at a few places only: the head line hangs in loops between them
        pin = np.unique([int(np.argmin(np.abs(U[row] - L * (i + rng.uniform(-.16, .16) * (0 < i < Lt)) / Lt))) for i in range(Lt + 1)]); pin = np.unique(np.concatenate([pin, np.clip(pin + 1, 0, nw - 1)])); fixed[:] = False; fixed[row[pin]] = True
        d_ = np.abs(U[row][:, None] - U[row][pin][None]).min(1); P[row, 2] -= np.sqrt(np.clip(d_, 0, None)) * swag * .5
    net.put(s, P, fixed)
    bot = net.k[:, -1]
    if swag and not over:
        s.link(row[1:], row[:-1], L * (1 + swag) / nw, 1e-6)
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


def mass(g, c, rx, ry, h, rng, col, layers=5, res=.018, base=0.0, open_top=False):
    """the body of a piled net: folds over folds of net cloth on a dark core, slumped at the foot"""
    c = np.asarray(c, float); n = max(26, int(2.6 * max(rx, ry) / res)); a = np.linspace(-1.30, 1.30, n); u, v = np.meshgrid(a, a, indexing="ij"); col = np.asarray(col, float); t = st.tile("HB_NetCloth"); sd = rng.random() * 70
    q = np.stack([u * rx * 9 + sd, v * ry * 9, 0 * u], -1); big = .20 * NZ(q * .45, 1.0, 2)
    for k in range(-1, layers):
        o = np.array([0, 0, 11.3 * k]); wx, wy = NZ(q * .7 + o, 1.0, 2), NZ(q * .7 + o + 40, 1.0, 2)
        f = np.abs(NZ(q * [1, 1, 1] + np.stack([wx, wy, 0 * wx], -1) * 1.1 + o, 1.0, 1)); f = 1 - np.clip(f * 3.2, 0, 1)                                    # sharp-backed folds
        d = np.hypot(u, v) * (1.06 - .035 * k) * (1 + big + .10 * NZ(q * 1.6 + o, 1.0, 1)); z = h * np.sqrt(np.clip(1 - d ** 2.4, 0, 1)) * (.80 + .035 * k) + (.012 + .055 * h) * f * smooth(d, 1.15, .75) + .006 * k + .010 * NZ(q * 3 + o, 1.0, 1)
        z = np.maximum(z, .004 + .002 * k) - .03 * smooth(d, 1.02, 1.16); P = np.stack([c[0] + u * rx + .02 * wx, c[1] + v * ry + .02 * wy, c[2] + z + base], -1); cc = np.clip(col * (.62 + .30 * f + .10 * NZ(q * 2 + o + 5, 1.0, 2) - .25 * smooth(z, h * .5, 0))[..., None] * 2.1, 0, 1)
        m = "HB_NetCloth" if k >= 0 else "Wadmal"
        st.sheet(g, m, P, np.stack([u * rx * (1 + .3 * wx * .2) + z * .8 + .11 * k + wx * .03, v * ry + z * .8 + .07 * k + wy * .03], -1) / st.tile(m), cc if k >= 0 else np.clip(col * .28, 0, 1), out=(0, 0, 1))
        e = g.p[m][-1]; kp = (d.ravel() < 1.08) & (z.ravel() > -.004); tt = e[4][kp[e[4]].all(1)]; j = np.unique(tt); r = np.zeros(len(e[0]), int); r[j] = np.arange(len(j)); g.p[m][-1] = tuple(x[j] for x in e[:4]) + (r[tt], None)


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
    r = r * .85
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
        q_ = x[x[:, 2] > c[2] + h * .1]; q_ = q_ if len(q_) > 20 else x; m_ = q_.mean(0); hh = np.quantile(x[:, 2], .90) - c[2]; ex = np.quantile(np.abs(x[:, 0] - m_[0]), .82), np.quantile(np.abs(x[:, 1] - m_[1]), .82)
        mass(g, (m_[0], m_[1], c[2]), ex[0] * 1.02, ex[1] * 1.02, hh * .90, rng, np.asarray(col) * .72)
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


def plait(g, pts, up, w, rng, n=5, d=.007, mat=None, col=(.62, .54, .42)):
    """a flat band plaited of n cords"""
    q = H.spline(pts, .008); T_ = norm(np.gradient(q, axis=0)); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]); up = np.asarray(up, float); up = np.broadcast_to(up, q.shape) if up.ndim == 1 else np.stack([np.interp(np.linspace(0, 1, len(q)), np.linspace(0, 1, len(up)), up[:, k]) for k in range(3)], 1); S_ = norm(np.cross(up, T_)); N_ = np.cross(T_, S_); p = w * 2.2
    for i in range(n):
        f = (s / p + i / n) % 1; tri = 1 - 4 * np.abs(f - .5); y = np.sin(np.pi / 2 * tri) * (w - d) / 2; z = np.sin(2 * np.pi * (f * (n - 1) / 1 + .25)) * d * .38
        st.rope(g, q + S_ * y[:, None] + N_ * z[:, None], d, mat or HEMP, 6, np.asarray(col) * rng.uniform(.82, 1.05))


def withyband(g, pts, r, rng, col, tail=.12, closed=True):
    """two withies twisted round one another and tucked in: a hoop, a hinge, a tie"""
    q = H.spline(pts, .012); T_ = norm(np.gradient(q, axis=0)); a = np.cross(T_, [.3, .2, .93]); a = norm(a); b = np.cross(T_, a); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]); w = s / (r * 13) * 6.283
    for i in range(2):
        c = q + (a * np.cos(w + i * np.pi)[:, None] + b * np.sin(w + i * np.pi)[:, None]) * r * .92; e = c[-1] + (T_[-1] * .7 + norm(rng.normal(size=3)) * .5) * tail * rng.uniform(.5, 1); c = np.vstack([c, (c[-1] + e) / 2 + rng.normal(0, .005, 3), e])
        st.tube(g, LB_(), c, r * np.linspace(1.12, .75, len(c)) * (1 + .06 * np.sin(np.arange(len(c)) * .8 + i)), 8, H.withy(rng, *col), cap=True, uoff=rng.random(), tmat="HB_LogEndC", wob=.05)


def LB_():
    return H.B.LB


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
    e = (np.array(hi) - lo) / 2; V = np.vstack([v[0] for q_ in k.p.values() for v in q_]) - p
    a = np.linspace(0, 2 * np.pi, 41)
    for o in (0, 1):                                                          # the line lies on the stone
        ax = rng.normal(0, .12); h = [np.cos(ax + o * 1.57), np.sin(ax + o * 1.57), 0]; n = np.array([-h[1], h[0], 0]); w = V[np.abs(V @ n) < .30 * e.max()]
        D = np.cos(a)[:, None] * h + np.sin(a)[:, None] * Z3; w = w if len(w) > 9 else V; ca = (w @ D.T) / np.maximum(np.linalg.norm(w, axis=1)[:, None], 1e-6); rr = np.where(ca > .90, w @ D.T, 0).max(0); rr = np.where(rr > 0, rr, e.min()); rr = (np.roll(rr[:-1], 1) + rr[:-1] * 2 + np.roll(rr[:-1], -1)) / 4; rr = np.append(rr, rr[0])
        st.rope(g, D * (rr + .0012)[:, None] + p, .0036, TROPE, 5, (1, .92, .85))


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
