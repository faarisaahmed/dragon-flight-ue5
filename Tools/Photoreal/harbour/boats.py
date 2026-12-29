"""Clinker boats as they are built: a keel and stems with the plank ends let into them, overlapping strakes fastened by iron rivets over square roves,
ribs joggled over the laps, thwarts, tholes with their withies. Lines after the Gokstad faering, Oselvar and Faroese boats, and Skuldelev 1 (knarr).
Boat frame: X forward, Y to port (either side alike), Z up from the underside of the keel at midships."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

import hb as H
from hb import B, Geo, HEMP, HT, HW, IRON, NZ, NY, TROPE, X, frame, norm, smooth, st, tint, Z3


class Hull:
    """prof: control points (x, z) of the bow's rabbet line from the keel to the stem head; stern=None mirrors it.
    Y, Z: plank lines at midships from the keel (index 0) to the sheer; hood: heights where they meet the stem."""

    def __init__(s, prof, Y, Z, hood, t=.017, lap=.028, stern=None, p=None, q=None, m=None, hs=.012, rocker=0.0, mid=0.0, flat=0.0):
        s.Y, s.Z, s.hood, s.t, s.lap, s.hs, s.K, s.mid = np.array(Y), np.array(Z), np.array(hood), t, lap, hs, len(Y) - 1, mid
        f = np.linspace(0, 1, s.K + 1)
        s.p = 2.0 + .55 * f if p is None else np.interp(f, np.linspace(0, 1, len(p)), p)
        s.q = 1.25 - .32 * f if q is None else np.interp(f, np.linspace(0, 1, len(q)), q)
        s.m = 3.0 - .55 * f if m is None else np.interp(f, np.linspace(0, 1, len(m)), m)
        s.flat = flat
        s.path = []
        for k, pr in enumerate((prof, stern or prof)):
            pr = np.asarray(pr, float)
            d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))])
            c = PchipInterpolator(d, pr)
            q_ = c(np.linspace(0, d[-1], 900))
            c = CubicSpline(np.linspace(0, d[-1], 900)[::60], q_[::60])
            s.path.append(c(np.linspace(0, d[-1] * .999, 900)))
        s.xe = np.array([[np.interp(h, pa[:, 1] + np.arange(900) * 1e-7, pa[:, 0]) for h in s.hood] for pa in s.path])      # [bow, stern][k]

    def end(s, k, sg):
        return s.xe[0 if sg > 0 else 1][k]

    def line(s, k, u):
        """Plank line k at u -1..1 -> (n, 3), port side"""
        u = np.asarray(u, float)
        k0 = int(np.clip(np.floor(k), 0, s.K - 1)); f = k - k0
        g = lambda a: a[k0] * (1 - f) + a[k0 + 1] * f  # noqa: E731
        a = np.abs(u)
        xb, xs = g(s.xe[0]), g(s.xe[1])
        x = np.where(u > 0, u * xb, u * xs)
        if k == 0:
            z = np.where(u > 0, np.interp(np.abs(x), s.path[0][:, 0], s.path[0][:, 1]), np.interp(np.abs(x), s.path[1][:, 0], s.path[1][:, 1]))
            y = np.full_like(x, s.hs) + (g(s.Y) - s.hs) * np.clip(1 - a ** 4, 0, 1)
        else:
            aa = np.clip((a - s.flat) / (1 - s.flat), 0, 1)
            z = g(s.Z) + (g(s.hood) - g(s.Z)) * aa ** g(s.m)
            y = s.hs + (g(s.Y) - s.hs) * np.clip(1 - aa ** g(s.p), 0, 1) ** g(s.q)
        return np.stack([x, y, z], -1)

    def skin(s, k, u, v):
        """Base surface of strake k at (u, v) grids, v 0 at its lower line .. 1 at its upper; v < 0 runs down over the strake below."""
        lo, hi = s.line(k, u), s.line(k + 1, u)
        w = np.linalg.norm(hi - lo, axis=-1, keepdims=True)
        dv = (hi - lo) / np.maximum(w, 1e-6)
        if k > 0:
            dn = norm(lo - s.line(k - 1, u))
            dl = norm(dv * .45 + dn * .55)
        else:
            dl = dv
        V = np.asarray(v)[None, :, None]
        P = np.where(V >= 0, lo[:, None] + (hi - lo)[:, None] * V, lo[:, None] + dl[:, None] * V * w[:, None])
        # the hood ends follow the curve of the stem, not a chord between plank lines
        u = np.asarray(u, float)
        for e, sg in ((0, 1), (1, -1)):
            f = np.clip(np.asarray(v, float), -.3, 1)
            ze = s.hood[k] * (1 - f) + s.hood[k + 1] * f
            dx = np.interp(ze, s.path[e][:, 1] + np.arange(900) * 1e-7, s.path[e][:, 0]) - (s.xe[e][k] * (1 - f) + s.xe[e][k + 1] * f)
            P = P + (np.where(u * sg > 0, np.abs(u) ** 5, 0)[:, None] * dx[None] * sg)[..., None] * [1.0, 0, 0]
        du = np.gradient(lo + hi, axis=0)
        N = np.cross(du, dv)
        N = norm(N)
        N[N[:, 1] < 0] *= -1
        # a plank is a little hollowed and rounded
        return P, np.repeat(N[:, None], len(v), 1), w[:, 0]

    def offs(s, k, u, v):
        """how far out the inner face lies"""
        o = np.zeros((len(u), len(v))) if k == 0 else s.t * (1 - np.clip(v, 0, 1))[None] * np.ones((len(u), 1))
        return o * (1 - .92 * smooth(np.abs(u), .86, .985))[:, None]

    def inside(s, x, n=7):
        """Cross section of the inner face at x: polyline (y, z) from keel to sheer with the steps at the laps, port side."""
        out = []
        for k in range(s.K):
            v = np.linspace(0.0 if k else .12, 1, n)
            row = []
            for vv in v:
                e = s.end(k, x) * (1 - vv) + s.end(k + 1, x) * vv
                u = np.clip(np.array([x / e - .004, x / e, x / e + .004]), -.998, .998)
                P, N, _ = s.skin(k, u, np.array([vv]))
                q = P[1, 0] + N[1, 0] * s.offs(k, u, np.array([vv]))[1, 0]
                row.append(q[1:])
            out.append(np.array(row))
        return out

    def half(s, x, z):
        r = np.vstack(s.inside(x))
        return np.interp(z, r[:, 1], r[:, 0])

    def sheer(s, x, dv=0.0):
        u = x / s.end(s.K, x)
        P, N, _ = s.skin(s.K - 1, np.clip([u - .004, u, u + .004], -.999, .999), np.array([1.0 + dv]))
        return P[1, 0], N[1, 0]


def flip(p):
    return np.asarray(p) * [1, -1, 1]


def strakes(g, hu, rng, riv=.165, wood=(HT, HW), du=.022, col=(.78, 1.0), incol=(.60, .92), scarfs=1, wavy=.0022, water=(.10, .30), repair=0, rr=.0085):
    """Planking, both sides, with its fastenings."""
    for sd in (1, -1):
        for k in range(hu.K):
            Lk = hu.end(k + 1, 1) + hu.end(k + 1, -1)
            un = np.linspace(-1, 1, 1601)
            ln = hu.line(k + .02 if k == 0 else k, un)
            arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ln, axis=0), axis=1))])
            A = arc[-1]
            sr = np.arange(riv * .45, A - riv * .3, riv) + rng.normal(0, .006, len(np.arange(riv * .45, A - riv * .3, riv)))
            sc = np.sort(rng.uniform(.25, .75, scarfs) if scarfs == 1 else (np.arange(scarfs) + 1 + rng.uniform(-.32, .32, scarfs)) / (scarfs + 1)) * A if scarfs else np.zeros(0)
            ends = np.concatenate([[0], sc, [A]])
            wm = np.linalg.norm(hu.line(k + 1, [0.])[0] - hu.line(k, [0.])[0])
            lp = hu.lap / wm
            for i, (a0, a1) in enumerate(zip(ends[:-1], ends[1:])):
                a0_, a1_ = a0 + (.0008 if i else .0), a1 - (.0008 if i < len(ends) - 2 else 0)
                s_ = np.linspace(a0_, a1_, max(4, int((a1 - a0) / du)))
                mine = sr[(sr > a0_ + .02) & (sr < a1_ - .02)]
                s_ = np.unique(np.concatenate([s_] + [mine + e for e in (-.015, -.006, .006, .015)]))
                s_ = s_[np.concatenate([[True], np.diff(s_) > .0025])]
                u = np.clip(np.interp(s_, arc, un), -.9995, .9995)
                nv = max(8, int(wm / .028))
                v = np.unique(np.concatenate([[-lp if k else 0.0], np.linspace(.0, 1, nv), [-lp * .45] if k else [.04]]))
                P, N, w = hu.skin(k, u, v)
                o = hu.offs(k, u, v)
                t = hu.t * (1 - .35 * smooth(np.abs(u), .93, 1.0))[:, None]
                sdv = rng.random() * 80
                q = np.stack(np.broadcast_arrays(s_[:, None] + sdv, v[None] * wm * 2, 0 * s_[:, None]), -1)
                wav = wavy * NZ(q * [1.6, 3, 1], 1.0, 2) * (1 - smooth(np.abs(u), .8, .95))[:, None] + .0006 * NZ(q * [6, 12, 1], 1.0, 2)
                round_ = .0016 * (1 - (2 * np.clip(v, 0, 1) - 1) ** 2)[None]
                e_ = .0022 * (np.exp(-((v - v[0]) * wm / .004) ** 2) + np.exp(-((1 - v) * wm / .004) ** 2))[None]
                Po = P + N * (o + t + wav + round_ - e_)[..., None]
                Pi = P + N * (o + wav * .6)[..., None]
                tl = 1.0
                off = rng.random(2)
                uv = np.stack(np.broadcast_arrays(v[None] * wm / tl + off[0], s_[:, None] / tl + off[1]), -1)
                # ---- paint
                c = tint(rng, *col) * np.array([1, rng.uniform(.93, 1), rng.uniform(.86, 1)])
                age = rng.random(); wo = wood[0]
                if wood[0] == HT and (k == hu.K - 1 or (k >= hu.K - 3 and age < .22)):          # the top strakes stand out of the wet: the tar is long gone from them
                    wo = H.HG if age < .7 else HW; c = c * np.array([.80, .74, .66])
                elif age > .90:                                                                 # a plank let in since the last tarring
                    wo = HW; c = c * np.array([.66, .54, .42])
                ci = tint(rng, *incol, .05)
                fro = np.exp(-((v - v[0]) * wm / .010) ** 2)[None]                         # dirt under the edge that stands proud
                und = np.exp(-((1 - v) * wm - hu.lap) ** 2 / .012 ** 2)[None] * (k < hu.K - 1)
                zz = Po[..., 2]
                nz = NZ(Po * [1.0, 1, 2.2] + 3, 1.5, 3)
                und2 = np.exp(-np.maximum((1 - v) * wm - hu.lap, 0) / .030)[None] * (k < hu.K - 1); shade = 1 - .16 * fro - .62 * und - .26 * und2 + .14 * NZ(q * [2.4, 5, 1], 1.0, 3)
                Co = c * shade[..., None] * np.ones(3)
                Co = Co + (.20 * np.exp(-((v - v[0]) * wm / .006) ** 2)[None] * (k > 0) * np.clip(.5 + 1.1 * NZ(q * [4, 1, 1] + 20, 1.0, 2), 0, 1))[..., None]      # the proud edge rubbed bare
                wet = np.clip(smooth(nz * .10 + zz, water[1] + .05, water[0]), 0, 1)
                Co = Co * (1 - wet[..., None] * np.array([.30, .17, .42]) * np.clip(.65 + .6 * nz, 0, 1)[..., None])
                sl = (np.exp(-((zz - water[1] - .02 + .10 * nz * water[1]) / (.16 * water[1])) ** 2) * np.clip(.35 + NZ(q * [1.2, 5, 1] + 55, 1.0, 3), 0, 1))[..., None]; Co = Co * (1 - sl * np.array([.42, .18, .62]))                    # slime at the waterline
                Ci = ci * (1 - .30 * np.exp(-(v * wm / .012) ** 2)[None] + .10 * NZ(q * [2, 4, 1] + 9, 1.0, 3))[..., None] * np.ones(3)
                bil = smooth(Pi[..., 2] + .05 * nz, water[1] * 1.0, water[0] * .7)
                Ci = Ci * (1 - bil[..., None] * np.array([.50, .52, .58]))
                hd = np.zeros((len(s_), len(v)))
                if len(mine):
                    ds = np.abs(s_[:, None] - mine[None]).min(1)
                    vr = -lp * .5
                    for vv, on in ((vr, k > 0), (1 - lp * .5 if k < hu.K - 1 else 5, True), (.06, k == 0)):
                        if on:
                            dz = (v[None] - vv) * wm
                            run = np.exp(-(ds[:, None] / .0065) ** 2) * np.where(dz < 0, np.exp(dz / .085), np.exp(-(dz / .008) ** 2))
                            hd = np.maximum(hd, run * rng.uniform(.4, 1))
                Co = Co * (1 - hd[..., None] * np.array([.10, .42, .55]))
                Ci = Ci * (1 - hd[..., None] * np.array([.10, .48, .66]))
                M = np.array([1, sd, 1.0])
                Nw = N * M
                st.sheet(g, wo, Po * M, uv, np.clip(Co, 0, 1), out=Nw)
                st.sheet(g, wood[1], Pi * M, uv + .13, np.clip(Ci, 0, 1), out=-Nw)
                for j, sgn in ((0, -1), (-1, 1)):                                     # plank edges
                    st.sheet(g, wood[1] if j else wo, np.stack([Pi[:, j], Po[:, j]], 1) * M, np.stack([uv[:, j], uv[:, j] + [.017, 0]], 1), np.stack([Ci[:, j], Co[:, j]], 1) * (.85 if j == 0 else 1), out=(0, 0, sgn) if k > 1 else (0, sgn * sd, sgn * .5))
                for j, sgn in ((0, -1), (-1, 1)):                                     # and ends
                    st.sheet(g, wo, np.stack([Pi[j], Po[j]], 1) * M, np.stack([uv[j], uv[j] + [0, .017]], 1), np.stack([Ci[j], Co[j]], 1) * .6, out=(sgn, 0, 0))
                if i:                                                                 # the scarf's own row of rivets
                    for vv in np.linspace(.12, .88, 4 if wm > .15 else 3):
                        for e in (.022,):
                            u1 = np.interp(a0 + e, arc, un); g1 = np.array([u1 - .001, u1, u1 + .001])
                            Pq, Nq, _ = hu.skin(k, g1, np.array([vv])); oq = hu.offs(k, g1, np.array([vv]))
                            H.rivets(g, (Pq[1] + Nq[1] * (oq[1, 0] + hu.t + .001)) * M, Nq[1] * M, rr * .9, .003, rng, col=.42)
                            H.rivets(g, (Pq[1] + Nq[1] * (oq[1, 0])) * M, -Nq[1] * M, rr * .9, .003, rng, col=.62, square=True)
            # rivets of the lap, once per strake: heads outside, roves inside
            u = np.interp(sr, arc, un)
            u = u[np.abs(u) < .992]
            for vv, on in ((-lp * .5, k > 0), (.045, k == 0)):
                if on and len(u) > 2:
                    P, N, _ = hu.skin(k, u, np.array([vv]))
                    o = hu.offs(k, u, np.array([vv]))
                    P, N, o = P[:, 0], N[:, 0], o[:, :1]
                    M = np.array([1, sd, 1.0])
                    H.rivets(g, (P + N * (o + hu.t)) * M, N * M, rr, .0036, rng, col=.42)
                    if k:
                        H.rivets(g, (P + N * (o - hu.t)) * M, -N * M, rr * 1.0, .0032, rng, col=.62, square=True)


def backbone(g, hu, rng, kw=.070, kd=.085, head=None, inner=.05, tipw=.024, col=.9, mat=HT, lean=0.0):
    """Keel and both stems. head: extra height of the stem above the path's end is already in prof."""
    xs = 200
    for e, sg in ((0, 1), (1, -1)):
        pa = hu.path[e]
        d = np.gradient(pa, axis=0); T_ = norm(d)
        n = len(pa)
        ds = np.linalg.norm(np.diff(pa, axis=0), axis=1).mean()
        i = np.arange(0, n, max(1, int(.018 / ds)))
        if i[-1] != n - 1:
            i = np.append(i, n - 1)
        pa, T_ = pa[i], T_[i]
        k = smooth(pa[:, 0], pa[0, 0] + .05, pa[0, 0] + (pa[-1, 0] - pa[0, 0]) * .9) * smooth(T_[:, 1], .05, .75)   # 0 keel .. 1 stem
        top = smooth(np.arange(len(pa)) / len(pa), .74, 1.0) if head is None else head(np.arange(len(pa)) / len(pa))
        m = len(pa)
        C = np.stack([pa[:, 0] * sg, 0 * pa[:, 0], pa[:, 1]], 1)
        out = np.stack([T_[:, 1] * sg, 0 * k, -T_[:, 0]], 1)
        hr = hu.hs + .004
        o_ = kd * (1 - k) + .062 * k
        o_ = o_ * (1 - .25 * top)
        in_ = .012 * (1 - k) + inner * k
        in_ = in_ * (1 - .55 * top)
        ho = kw * .40 * (1 - k) + tipw / 2 * k
        hm = kw * .5 * (1 - k) + (hu.hs + hu.t * .9) * k
        hi = (hu.hs + .012) * (1 - k) + hu.hs * .8 * k + .004
        w = 1 + .05 * NZ(C * 3 + 5, 1.0, 2)
        rows = []
        for (y, b) in ((hi, -in_), (hi * 1.02 + .002 * k, -in_ * .6), (hu.hs * .92 + .0005, -.004 * (1 - 0 * k)), (hm, .002 + 0 * k), (hm * .99, o_ * .30), (hm * .55 + ho * .45, o_ * .72), (ho, o_ * .95), (ho * .7, o_)):
            rows.append(np.stack([np.broadcast_to(y, (m,)) * w, np.broadcast_to(b, (m,))], -1))
        R = np.stack(rows, 1)
        L_ = R[:, ::-1] * [-1, 1]
        pr = np.concatenate([R, L_], 1)
        pr[..., 1] += .0015 * NZ(np.stack([np.arange(m)[:, None] * .05 + e * 9 + 0 * pr[..., 0], pr[..., 0] * 30, pr[..., 1] * 20], -1), 1.0, 2)
        bnd = pr[..., 1] / o_[:, None]
        cc = np.array([1, 1, 1]) * col * (1 + .10 * NZ(C * 2.5, 1.0, 3))[:, None, None] * (1 - .25 * smooth(np.abs(pr[..., 1]), .012, 0))[..., None] * np.ones((m, pr.shape[1], 1))
        H.sweep(g, mat, C, np.repeat([[0, 1.0, 0]], m, 0), out, pr, np.clip(cc, 0, 1), uoff=rng.random(2))
    # the straight of the keel
    a, b = hu.path[0][0], hu.path[1][0]
    xs = np.linspace(-b[0] - .02, a[0] + .02, int((a[0] + b[0]) / .05) + 2)
    z = np.interp(xs, [-b[0], a[0]], [b[1], a[1]])
    n = len(xs)
    y = [(hu.hs + .016, -.012), (hu.hs + .001, -.004), (kw * .5, .002), (kw * .50, kd * .3), (kw * .47, kd * .72), (kw * .40, kd * .95), (kw * .28, kd)]
    pr = np.array(y + [(-p, q) for p, q in y[::-1]])
    q = np.repeat(pr[None], n, 0) * (1 + .03 * H.nz(xs[:, None] * 2, np.arange(len(pr))[None] * .7))[..., None]
    H.sweep(g, mat, np.stack([xs, 0 * xs, z], 1), np.repeat([[0, 1.0, 0]], n, 0), np.repeat([[0, 0, -1.0]], n, 0), q, (.95 * col,) * 3, uoff=rng.random(2))


def hoodnails(g, hu, rng, n=3, r=.0085):
    for sg in (1, -1):
        for sd in (1, -1):
            for k in range(hu.K):
                for vv in np.linspace(.18, .82, n):
                    u = sg * (1 - .035 / max(1.0, hu.end(k, sg)) * 1.3)
                    g1 = np.sort(np.array([u - .002, u, u + .002]))
                    P, N, _ = hu.skin(k, g1, np.array([vv]))
                    o = hu.offs(k, g1, np.array([vv]))
                    H.rivets(g, (P[1] + N[1] * (o[1, 0] + hu.t * .72)) * [1, sd, 1], N[1] * [1, sd, 1], r, .0035, rng, col=.4)


def rib(g, hu, x, rng, sided=.05, deep=(.055, .038), top=.96, mat=HW, col=(.62, .9), foot=.075, ds=.02, limber=True, head=0.0):
    """One grown rib from sheer to sheer, joggled over the laps. deep: moulded depth at the bilge and at the head; foot: above the keel."""
    def half(xx):
        r = hu.inside(xx, 5)
        q = np.vstack(r)
        z1 = hu.sheer(xx)[0][2]
        return q[q[:, 1] < z1 * top + (1 - top) * q[0, 1]] if top < 1 else q
    rows = []
    for dx in (-sided / 2, sided / 2):
        q = half(x + dx)
        full = np.vstack([q[::-1] * [1, 1], q * [-1, 1]])                                  # port head .. keel .. starboard head
        d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(full, axis=0), axis=1))])
        rows.append((full, d))
    n = max(24, int(rows[0][1][-1] / ds))
    t = np.linspace(0, 1, n)
    t = np.unique(np.concatenate([t] + [np.array([rows[0][1][i] / rows[0][1][-1]]) for i in range(len(rows[0][1]))]))
    O = [np.stack([np.interp(t * d[-1], d, f[:, k]) for k in (0, 1)], 1) for f, d in rows]
    if head:                                                                               # timber heads standing over the sheer
        for o in O:
            h_ = smooth(np.abs(t - .5), .46, .5)
            o[:, 1] += head * h_
    from scipy.ndimage import gaussian_filter1d
    sm = [np.stack([gaussian_filter1d(o[:, k], 5, mode="nearest") for k in (0, 1)], 1) for o in O]
    c = sm[0].mean(0) + [0, .6]
    a = np.abs(t - .5) * 2
    dp = np.interp(a, [0, .10, .30, .62, .92, 1], [foot, foot * .95, deep[0], (deep[0] + deep[1]) / 2, deep[1], deep[1] * .75]) * (1 + .12 * NZ(np.column_stack([t * 5 + x * 3, 0 * t, 0 * t]), 1.0, 2))
    I = []
    for s_ in sm:
        T_ = norm(np.gradient(s_, axis=0)); nn = np.stack([T_[:, 1], -T_[:, 0]], 1)
        nn = np.where(((c - s_) * nn).sum(1, keepdims=True) < 0, -nn, nn)
        I.append(s_ + nn * dp[:, None])
    e = .005
    xw = .003 * NZ(np.column_stack([t * 6, 0 * t + x * 7, 0 * t]), 1.0, 2)
    wd = np.interp(a, [0, .7, 1], [1, .92, .72]) * sided / 2

    def P(o, dx):
        return np.stack([x + dx + xw, o[:, 0], o[:, 1]], 1)
    mid = [(I[0] * .86 + O[0] * .14), (I[1] * .86 + O[1] * .14)]
    ring = np.stack([P(O[0], -wd), P(mid[0], -wd), P(I[0] * .97 + O[0] * .03, -wd + e), P((I[0] + I[1]) / 2, 0 * wd), P(I[1] * .97 + O[1] * .03, wd - e), P(mid[1], wd), P(O[1], wd)], 1)
    pk = hu.path[0 if x > 0 else 1]                                                        # never through the keel or the stem
    kz = np.interp(np.abs(ring[..., 0]), pk[:, 0], pk[:, 1]) + .012
    ring[..., 2] = np.maximum(ring[..., 2], kz)
    L_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(sm[0], axis=0), axis=1))])
    w_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring[len(t) // 2], axis=0), axis=1))])
    o = rng.random(2)
    uv = np.stack(np.broadcast_arrays(w_[None] + o[0], L_[:, None] + o[1]), -1)
    c0 = tint(rng, *col)
    C = c0 * (1 + .12 * NZ(ring * 4, 1.0, 3))[..., None] * (1 - .35 * smooth(ring[..., 2], hu.Z[0] + .16, hu.Z[0]))[..., None]
    C[:, (0, -1)] *= .55
    ctr = np.stack([np.full(len(t), x), sm[0][:, 0], sm[0][:, 1]], 1)
    with tuck(g, hu, .001):
        st.sheet(g, mat, ring, uv, np.clip(C, 0, 1), out=ring - ctr[:, None] + np.array([0, 0, .0]))
        for i in (0, -1):
            q = ring[i]
            F = np.array([(0, j, j + 1) for j in range(1, len(q) - 1)])
            if np.cross(q[F[:, 1]] - q[0], q[F[:, 2]] - q[0]).sum(0)[2] < 0:
                F = F[:, ::-1]
            g.add(mat, q, F, uv[i], C[i] * .8, np.repeat([[0, 0, 1.0]], len(q), 0))
    # trenails through the lands, seen inside and out
    for sd in (1, -1):
        for k in range(1, hu.K):
            for vv in (.30,):
                e_ = hu.end(k, x) * (1 - vv) + hu.end(k + 1, x) * vv
                u = x / e_
                P_, N_, _ = hu.skin(k, np.array([u - .003, u, u + .003]), np.array([vv]))
                oo = hu.offs(k, np.array([u - .003, u, u + .003]), np.array([vv]))[1, 0]
                p = (P_[1, 0] + N_[1, 0] * (oo + hu.t + .001)) * [1, sd, 1]
                B.trenail(g, p, N_[1, 0] * [1, sd, 1], rng, .0085, .0035, col=tint(rng, .10, .17), mat=HW)
    return ring


def rail(g, hu, rng, w=.040, h=.045, inside=True, outer=0.0, mat=HW, col=(.8, 1.0), rise=.006, x0=.985, wear=()):
    """The gunwale: a rail along the inside of the top strake (and a rubbing strip outside), its top rubbed bare."""
    for sd in (1, -1):
        u = np.linspace(-x0, x0, 220)
        P, N, _ = hu.skin(hu.K - 1, u, np.array([1.0]))
        P, N = P[:, 0], N[:, 0]
        o = hu.offs(hu.K - 1, u, np.array([1.0]))
        flat = norm(N * [1, 1, .25])
        k = np.clip(P[:, 1] / .10, .15, 1)
        for ins in ([1] if inside else []) + ([0] if outer else []):
            ww = (w if ins else outer) * (k if ins else np.clip(k + .2, 0, 1))
            hh = h if ins else h * .75
            C = P + (N * o) + (-flat * (ww[:, None] / 2 + .0005) if ins else flat * (hu.t + ww[:, None] / 2 + .0005)) + Z3 * (rise - hh / 2 - (0 if ins else .012))
            pr = H.rrect(1.0, hh, .012, 2, 2)[None] * np.ones((len(u), 1, 1))
            pr = np.concatenate([(np.sign(pr[..., :1]) * np.minimum(np.abs(pr[..., :1]), .5)) * ww[:, None, None], pr[..., 1:]], -1)
            pr[..., 1] += .0014 * H.nz(P[:, :1] * 6, pr[..., 0] * 40, pr[..., 1] * 30)
            for wx, wd in wear:
                pr[..., 1] -= (pr[..., 1] > 0) * .006 * np.exp(-((P[:, :1] - wx) / wd) ** 2)
            M = np.array([1, sd, 1.0])
            c = tint(rng, *col) * (.90 + .12 * NZ(P * 5, 1.0, 3))[:, None]
            H.sweep(g, mat, C * M, flat * M, np.repeat([Z3], len(u), 0), pr, np.clip(c, 0, 1), uoff=rng.random(2))


def thwart(g, hu, x, z, rng, w=.21, t=.028, mat=HW, col=(.75, 1.0), knees=True, gap=.006, kn=(.16, .17)):
    y = hu.half(x, z) - gap
    B.plank(g, (x, -y, z), (x, y, z), w, t, (0, 0, 1), rng, mat, tint(rng, *col), splits=0, wane=.004, nf=8, ds=.05, endmat=mat, round_=.006, cup=-.003)
    if knees:
        for sd in (1, -1):
            zt = hu.sheer(x)[0][2] - .035
            n = 12
            a = np.linspace(0, 1, n)
            yw = np.array([hu.half(x, q) for q in np.linspace(z + t / 2, zt, n)])
            zz = np.linspace(z + t / 2, zt, n)
            # a grown knee: hugs the planking and runs out along the thwart
            arm = np.stack([np.linspace(kn[0], .0, n), np.linspace(0, 0, n)], 1)
            C = np.concatenate([np.stack([y - kn[0] + a * kn[0] * .72, np.full(n, z + t / 2 + .012) + .02 * a ** 3], 1), np.stack([yw - .018 - .03 * (1 - a) ** 2, zz + .03 * (1 - a)], 1)[2:]])
            C = H.spline(np.column_stack([0 * C[:, 0] + x, C]), .015)
            m = len(C)
            T_ = norm(np.gradient(C, axis=0))
            S = np.repeat([[1.0, 0, 0]], m, 0); Bn = np.cross(S, T_)
            th = np.interp(np.linspace(0, 1, m), [0, .3, .5, .7, 1], [.016, .030, .048, .034, .020])
            pr = H.rrect(1, 1, .16, 2)[None] * np.stack([np.full(m, .032), th], 1)[:, None]
            H.sweep(g, mat, C * [1, sd, 1], S, Bn * [1, sd, 1], pr, tint(rng, .6, .85), uoff=rng.random(2))
            for q in (3, m - 4):
                H.rivets(g, [(C[q] - Bn[q] * [1, 1, 1] * 0 + np.array([0, -.016, .012])) * [1, sd, 1]], [[0, -sd * .6, .8]], .007, .003, rng)


def thole(g, hu, x, sd, rng, aft=-1, mat=HW, withy=True, L=.40):
    """Keip: a grown block pinned on the gunwale with a horn the oar pulls against, and the loop that holds the oar to it."""
    P, N = hu.sheer(x)
    P1, _ = hu.sheer(x + .1)
    T_ = norm((P1 - P)) * [1, 1, 1]
    s = np.linspace(-L / 2, L / 2, 30)
    base = .034
    h = base * smooth(np.abs(s), L / 2, L / 2 - .10) + .008
    hx = .02 * -aft
    horn = .125 * np.exp(-(np.abs((s - hx) / .030)) ** 3.0)
    top = h + horn
    lean = aft * -.40 * horn
    w = np.interp(np.abs(s), [0, .06, L / 2], [.034, .036, .020])
    c0 = np.array([P[0], P[1] - .014, P[2] + .004])
    n = len(s)
    lo = np.stack([s * 0, w / 2, 0 * s], 1)
    rows = []
    for a, b in ((-.5, 0), (-.5, .82), (-.34, .97), (0, 1), (.34, .97), (.5, .82), (.5, 0)):
        nar = np.where(horn > .03, .74, 1.0) if b > .5 else 1.0
        rows.append(np.stack([s + lean * b, a * w * nar, top * b], 1))
    Q = np.stack(rows, 1)
    Yd = norm(np.cross(Z3, T_))
    W = c0 + T_ * Q[..., :1] + Yd * Q[..., 1:2] + Z3 * Q[..., 2:]
    W = W * [1, sd, 1]
    o = rng.random(2)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q[n // 2], axis=0), axis=1))])
    st.sheet(g, mat, W, np.stack([Q[..., 2] + Q[..., 1] * .9 + o[0], Q[..., 0] + o[1]], -1), tint(rng, .62, .85), away=(c0 + Z3 * .01) * [1, sd, 1])
    for q in (-L * .36, L * .36):
        B.trenail(g, (c0 + T_ * q + Z3 * .030) * [1, sd, 1], (0, 0, 1), rng, .008, .003, mat=mat)
    if withy:
        a = np.linspace(0, 2 * np.pi, 40)
        ctr = c0 + T_ * (hx + aft * .055) + Z3 * .052
        q = ctr + T_ * (np.cos(a) * .075)[:, None] + Z3 * (np.sin(a) * .045 + .02 * np.cos(a) * -aft)[:, None] + Yd * (.012 * np.sin(2 * a) + .008)[:, None]
        H.laid(g, q * [1, sd, 1], .015, HEMP, rng, (.42, .35, .27), sides=12, fuzz=120, smooth_=True)
    return c0 * [1, sd, 1]


def oar(g, rng, M, T0, L=3.3, blade=.95, bw=.105, r=.027, mat=HW, col=.95, grip=.18):
    """Along local +Y from the handle's end. Loom squared where it lies in the thole, a long narrow blade with a spine."""
    y = np.concatenate([np.linspace(0, grip, 7), np.linspace(grip + .012, L - blade, 40), np.linspace(L - blade + .04, L, 26)])
    n = len(y)
    f = np.clip((y - (L - blade)) / blade, 0, 1)
    rr = np.where(y <= grip, .0165 + .002 * np.sin(y / grip * np.pi), np.interp(y, [grip, grip + .05, 1.1, L - blade, L], [.019, r * 1.08, r * 1.05, r * .72, .007]))
    wx = np.maximum(rr, bw / 2 * smooth(f, 0, .45) * (1 - .12 * smooth(f, .75, 1))) + 0
    wz = rr * (1 - .1 * f)
    th = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    ct, sn = np.cos(th), np.sin(th)
    sq = np.exp(-((y - .95) / .30) ** 2)[:, None] * 2.2 + 2
    k = (np.abs(ct)[None] ** sq + np.abs(sn)[None] ** sq) ** (-1 / sq)
    # the blade: thin edges, a ridge down the middle
    px = ct[None] * k * wx[:, None]
    pz = sn[None] * k * wz[:, None]
    ed = np.clip(np.abs(px) / np.maximum(wx, 1e-6)[:, None], 0, 1)
    pz = pz * (1 - smooth(f, 0, .3)[:, None] * (1 - np.clip(1 - ed ** 1.1 * 1.02, .22, 1)))
    end = smooth(y, L - .06, L)
    px = px * (1 - .30 * end ** 2)[:, None]
    sag = .012 * np.sin(np.pi * y / L)
    C = np.stack([0 * y, y, -sag], 1)
    q = np.stack([np.repeat(y[:, None], 16, 1) * 2, px * 9, pz * 9], -1)
    pr = np.stack([px, pz], -1) * (1 + .03 * NZ(q + rng.random() * 40, 1.0, 2))[..., None]
    c = np.array([1, .97, .93]) * col * rng.uniform(.88, 1) * (1 - .25 * smooth(y, grip + .1, 0) - .30 * np.exp(-((y - .98) / .10) ** 2) - .22 * smooth(y, L - blade * .7, L))[:, None] * (1 + .10 * NZ(np.column_stack([y * 3, 0 * y, 0 * y + rng.random() * 9]), 1.0, 2))[:, None]
    k_ = Geo()
    H.sweep(k_, mat, C, np.repeat([[1.0, 0, 0]], n, 0), np.repeat([Z3], n, 0), pr, np.clip(c, 0, 1), uoff=rng.random(2))
    # leather where it works in the thole
    a = np.linspace(0, 2 * np.pi, 15)
    g.join(k_.moved(M, T0))


def bailer(g, rng, M, T0, col=.95):
    """A scoop cut from one piece: deep bowl, flat mouth, handle lying inside it."""
    k = Geo()
    u = np.linspace(-1, 1, 15); v = np.linspace(0, 1, 16)
    U, V = np.meshgrid(u, v, indexing="ij")
    w = .075 * (.55 + .45 * np.sin(np.clip(V * 1.25, 0, 1) * np.pi / 2)) * (1 - .10 * V)
    dpt = .072 * np.sin(np.clip(V * 1.7, 0, 1) * np.pi / 2) ** .7 * (1 - .55 * smooth(V, .55, 1))
    P = np.stack([V * .26, U * w, .075 - dpt * np.clip(1 - np.abs(U) ** 3.2, 0, 1) - .012 * V], -1)
    H.shell(k, HW, P, .008, np.stack([U * .1, V * .26], -1) + rng.random(2), np.full((15, 16, 3), col), flip=False)
    st.tube(k, HW, H.spline([(.02, 0, .062), (.0, 0, .078), (.05, 0, .092), (.15, 0, .094)], .01), [.012] * 0 or .0125, 9, col * .95, cap=True, tmat=HW)
    g.join(k.moved(M, T0))


def coil(g, c, rng, R0=.20, d=.018, turns=5, layers=2, mat=TROPE, col=(.95, .9, .85), tail=None, flat=.0, fuzz=60, tight=False, yaw=None):
    """Rope laid down in a coil by hand: turns that cross and slump, a tail running off."""
    c = np.asarray(c, float)
    s = H.Sim(thick=d * .96, pad=d * .5, mu_ground=.8)
    s.flat(c[2])
    n = int(2 * np.pi * R0 * turns * layers / (d * .75))
    a = np.linspace(0, 2 * np.pi * turns * layers, n)
    lay = a / (2 * np.pi * turns); saw = np.abs((lay % 2) - 1)                    # each layer a flat spiral, in and out again
    r = R0 - min(R0 * .62, turns * d * 1.12) * (1 - saw) + (.015 if tight else .05) * R0 * NY(np.column_stack([a * .35, 0 * a, 0 * a + rng.random() * 60]), 1.0, 2) + R0 * .05 * np.sin(a / turns)
    ph = rng.random() * 6 if yaw is None else yaw
    ox = .035 * R0 * NY(np.column_stack([a * .16 + 30, 0 * a, 0 * a + rng.random() * 60]), 1.0, 2) if not tight else 0 * a
    P = np.stack([c[0] + np.cos(a + ph) * r + ox, c[1] + np.sin(a + ph) * r + ox[::-1], c[2] + d * .6 + np.floor(lay) * d * 1.02 + smooth(lay % 1, .9, 1.0) * d * 1.02], 1)
    if tail is not None:
        e = P[-1]
        tl = H.spline(np.vstack([P[-3:], [np.asarray(q, float) for q in tail]]), d * .75)[2:]
        P = np.vstack([P, tl])
    L_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); q_ = np.linspace(0, L_[-1], int(L_[-1] / (d * 1.0)))
    P = np.stack([np.interp(q_, L_, P[:, k]) for k in range(3)], 1)
    s.rope(P, bend=8e-7)
    s.run(130, 14, damp=3.0)
    x = s.x
    H.laid(g, x[::2] if len(x) > 40 else x, d, mat, rng, col, sides=14, fuzz=fuzz)
    return x


def floorboards(g, hu, rng, xs, ys, z, col=(.6, .85), w=(.12, .17), t=.018):
    """Loose bottom boards lying on the ribs"""
    for (x0, x1), y, zz in zip(xs, ys, z if np.ndim(z) else [z] * len(xs)):
        tl = rng.normal(0, .012)
        B.plank(g, (x0, y - tl, zz + rng.normal(0, .003)), (x1, y + tl, zz + rng.normal(0, .003)), rng.uniform(*w), t, norm(np.array([0, -y * .7, 1.0])), rng, HW, tint(rng, *col), splits=1, wane=.007, ds=.06, endmat=HW, twist=rng.normal(0, .04))


def bilge(g, hu, x0, x1, z, rng):
    xs = np.linspace(x0, x1, 24)
    y = np.array([hu.half(x, z) for x in xs]) * np.sqrt(np.clip(1 - ((xs - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 6, 0, 1)) + .001
    v = np.linspace(-1, 1, 7)
    P = np.stack([np.repeat(xs[:, None], 7, 1), y[:, None] * v[None], np.full((24, 7), z)], -1)
    st.sheet(g, "ST_Water", P, P[..., :2], .9, out=(0, 0, 1))


def lines_faering(L=6.2, B_=1.55):
    k = L / 6.2
    prof = [(1.55 * k, .062), (2.10 * k, .078), (2.55 * k, .160), (2.82 * k, .32), (2.97 * k, .55), (3.05 * k, .78), (3.10 * k, .96)]
    b = B_ / 1.55
    return Hull(prof, np.array([.034, .240, .450, .640, .762]) * b, [.062, .135, .222, .352, .545], [.085, .30, .47, .635, .815], t=.0185, lap=.026)


def faering(rng, gear=True, ribs=(-1.95, -1.0, -.12, .82, 1.78)):
    g = Geo()
    hu = lines_faering()
    strakes(g, hu, rng, scarfs=1, col=(.80, 1.0))
    backbone(g, hu, rng)
    hoodnails(g, hu, rng)
    for x in ribs:
        rib(g, hu, x, rng, top=.93)
    rail(g, hu, rng, outer=.018, wear=[(.62, .10), (-.66, .10)])
    with tuck(g, hu):
        for x, z in ((-1.42, .40), (-.55, .365), (.42, .365), (1.36, .40)):
            thwart(g, hu, x, z, rng, w=.20)
    for x in (.62, -.36):
        for sd in (1, -1):
            thole(g, hu, x + .02 * sd, sd, rng, aft=-1)
    # breast hooks across the ends
    for sg in (1, -1):
        for x in (2.52, 2.40):
            q, _ = hu.sheer(sg * x)
            B.plank(g, (sg * x, -q[1] + .014, q[2] - .028), (sg * x, q[1] - .014, q[2] - .028), .115, .026, (0, 0, 1), rng, HW, tint(rng, .7, .95), splits=0, endmat=HW)
    if gear:
        with tuck(g, hu):
            floorboards(g, hu, rng, [(-.95, .78), (-.98, .75), (-.10, 1.70), (-1.88, -.16)], [.13, -.16, .01, -.02], [.185, .19, .182, .184])
        bilge(g, hu, -.92, .75, .098, rng)
    return g, hu


def lines_sexaering():
    prof = [(2.35, .062), (3.05, .085), (3.55, .185), (3.88, .37), (4.08, .64), (4.20, .95), (4.28, 1.25), (4.33, 1.50)]
    return Hull(prof, [.036, .29, .55, .78, .95, 1.03], [.062, .150, .255, .400, .610, .885], [.09, .32, .55, .79, 1.02, 1.24], t=.020, lap=.030)


def lines_knarr():
    prof = [(4.6, .10), (5.7, .13), (6.55, .30), (7.15, .72), (7.58, 1.32), (7.88, 2.02), (8.08, 2.75), (8.22, 3.4), (8.32, 3.95)]
    Y = [.07, .40, .76, 1.11, 1.43, 1.70, 1.91, 2.06, 2.17, 2.24, 2.28, 2.30]
    Z = [.10, .23, .34, .45, .59, .77, .98, 1.21, 1.45, 1.70, 1.95, 2.20]
    return Hull(prof, Y, Z, [.13, .38, .66, .95, 1.24, 1.53, 1.82, 2.10, 2.37, 2.63, 2.88, 3.12], t=.030, lap=.040, hs=.020,
                p=[2.0, 2.6, 3.0], q=[1.35, 1.0, .86], m=[3.2, 2.7, 2.3], flat=.06)


def steering(g, rng, piv, sd, L=1.9, bw=.17, top=.62, tiller=.55, mat=HT):
    """Side rudder: a broad board on its own spindle, held by a withy to a boss on the hull, a tiller across the boat."""
    z = np.concatenate([np.linspace(top, .05, 12), np.linspace(0, -L, 34)])
    f = np.clip(-z / L, 0, 1)
    wd = np.interp(z, [-L, -L * .9, -L * .5, -.1, .15, top], [bw * .80, bw, bw * .85, .075, .055, .042])
    th = np.interp(z, [-L, -L * .5, 0, top], [.016, .030, .046, .040])
    ed = np.linspace(0, 2 * np.pi, 18, endpoint=False)
    n = len(z)
    c, s = np.cos(ed), np.sin(ed)
    pr = np.stack([np.sign(c)[None] * np.abs(c)[None] ** .8 * wd[:, None] - (bw * .28 * smooth(f, 0, .5))[:, None], np.sign(s)[None] * np.abs(s)[None] ** 1.1 * th[:, None]], -1)
    C = np.asarray(piv, float) + np.stack([-.16 * f * L - .02, 0 * z + sd * .02 * f, z], 1)
    T_ = norm(np.gradient(C, axis=0))
    S = np.repeat([[1.0, 0, 0]], n, 0); S = norm(S - T_ * (S * T_).sum(1, keepdims=True))
    k = np.array([.9, .85, .8]) * (1 - .3 * smooth(f, .3, .8))[:, None]
    H.sweep(g, mat, C, S, np.cross(S, T_), pr, np.clip(k, 0, 1), uoff=rng.random(2))
    p = C[1] + [0, 0, -.03]
    B.log(g, p + [0, sd * .06, 0], p + [.10, -sd * tiller, .05], .045, .045, rng, HW, checks=0, col=tint(rng, .7, .95), taper=.25)
    for dz in (.02, -.05):
        H.seizing(g, np.asarray(piv, float) + [0, -sd * .02, dz], Z3, .055, .05, .013, rng, mat=HEMP, col=(.45, .38, .30))
    return C


def sexaering(rng):
    g = Geo()
    hu = lines_sexaering()
    strakes(g, hu, rng, scarfs=1, col=(.74, 1.0), rr=.009)
    backbone(g, hu, rng, kw=.080, kd=.095)
    hoodnails(g, hu, rng, r=.009)
    for x in (-3.05, -2.2, -1.38, -.55, .28, 1.12, 1.95, 2.85):
        rib(g, hu, x, rng, sided=.055, deep=(.06, .042), top=.93)
    rail(g, hu, rng, w=.045, h=.05, outer=.022, wear=[(-1.45, .12), (.05, .12), (1.55, .12)])
    with tuck(g, hu):
        for x, z in ((-2.55, .56), (-.95, .47), (.55, .47), (2.05, .49), (2.95, .60)):
            thwart(g, hu, x, z, rng, w=.24, t=.032)
    for x in (-1.45, .05, 1.55):
        for sd in (1, -1):
            thole(g, hu, x, sd, rng, aft=-1)
    # a broad harpooner's board in the bow, a steersman's in the stern
    with tuck(g, hu):
        for x0, x1, z in ((3.05, 3.55, .66), (-3.62, -3.15, .66)):
            for i in range(3):
                x = x0 + (x1 - x0) * (i + .5) / 3
                y = min(hu.half(x - .07, z), hu.half(x + .07, z)) - .01
                B.plank(g, (x, -y, z), (x, y, z), .155, .026, (0, 0, 1), rng, HW, tint(rng, .65, .95), splits=1, endmat=HW)
        floorboards(g, hu, rng, [(-1.35, .30), (-1.35, .32), (.25, 1.95), (.30, 1.9), (-2.9, -1.3)], [.15, -.16, .15, -.15, .0], [.215, .22, .218, .213, .225])
    bilge(g, hu, -1.4, 1.2, .118, rng)
    return g, hu


def spade_harpoon(g, a, b, rng, hood=False):
    """The Tiund harpoon: an ash shaft, an iron socket and a head like a small blunt spade with a rolled edge, a becket for the line. No point, no barb."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    M = frame(x=b - a, z=Z3); L = np.linalg.norm(b - a)
    B.log(g, a, b - M[:, 0] * .10, .036, .036, rng, HW, checks=0, col=tint(rng, .8, 1.0), taper=.05, bow=.003)
    p = lambda x, y=0., z=0.: b + M @ np.array([x, y, z])  # noqa: E731
    spade(g, p, rng)
    return M


def spade(g, p, rng):
    H.rod(g, [p(-.24), p(-.10), p(0), p(.05)], .024, rng, sides=12, taper=[1, 1, .8, .62], col=.8)
    H.ring(g, p(-.235), p(1) - p(0), .024, .005, rng)
    u, v = np.linspace(-1, 1, 15), np.linspace(0, 1, 13)
    U, V = np.meshgrid(u, v, indexing="ij")
    w = .068 * np.interp(V, [0, .12, .55, .85, 1], [.16, .34, .92, 1.0, .80])
    X_ = .03 + V * .15 - .018 * (1 - np.abs(U) ** 2.2 - 1) * (V > .5) * -1 * smooth(V, .5, 1)
    Pp = np.stack([X_, U * w, .010 * np.cos(U * 1.5) * (1 - V) + .002 * NZ(np.stack([U * 4, V * 4, 0 * U], -1), 1.0, 2)], -1)
    W = np.stack([p(*q) for q in Pp.reshape(-1, 3)]).reshape(Pp.shape)
    H.shell(g, IRON, W, .006, np.stack([U * .07, V * .15], -1) / st.tile(IRON), np.full((15, 13, 3), .85))
    e = np.concatenate([W[0, 2:], W[1:-1, -1], W[-1, 2:][::-1]])
    H.rod(g, e, .0065, rng, sides=8, col=1.0, ds=.01)


def sealfloat(g, c, d, rng, L=.62, r=.17, neck=1, tie=True):
    """A whole sealskin blown up tight: the neck bound over a plug, flippers tied off."""
    c = np.asarray(c, float); M = frame(x=d, z=Z3)
    t = np.linspace(0, 1, 110); a = np.linspace(0, 2 * np.pi, 121); ph = rng.random() * 40
    rr = r * np.interp(t, [0, .035, .10, .25, .5, .75, .92, .97, 1], [.16, .22, .62, .92, 1.0, .88, .50, .20, .15])
    from scipy.ndimage import gaussian_filter1d
    rr = gaussian_filter1d(rr, 4.0, mode="nearest")
    T_, A_ = np.meshgrid(t, a, indexing="ij"); C3 = np.stack([T_ * 5, np.cos(A_) * 1.6, np.sin(A_) * 1.6 + ph], -1)
    pk = np.exp(-(T_ / .13) ** 2) + np.exp(-((1 - T_) / .13) ** 2); w_ = A_ * 9 + 1.6 * NZ(C3, 1.0, 1); fold = 1 - 2 * np.abs(np.sin(w_)) ** .7                       # gathered into the ties, slack creases along the body
    cr = NZ(np.stack([T_ * 3, np.cos(A_) * 5, np.sin(A_) * 5 + ph], -1), 1.0, 2); cr = -np.exp(-(cr / .09) ** 2) * np.clip(NZ(C3 * .7 + 7, 1.0, 1) + .25, 0, 1)
    da = (A_ - 1.5 * np.pi - .10 * np.sin(T_ * 7)) * 1.0; seam = np.exp(-(da * rr[:, None] / .006) ** 2)                                    # the belly seam, sewn and sunk
    R_ = rr[:, None] * (1 + .15 * pk * fold + .05 * np.cos(2 * A_ + 1) * (1 - pk) + .05 * NZ(C3 * .8, 1.0, 2) + .035 * cr) - .005 * seam
    P = np.stack([(T_ - .5) * L, np.cos(A_) * R_, np.sin(A_) * R_ - .02 * np.sin(np.pi * T_)], -1); P[:, -1] = P[:, 0]
    W = c + P @ M.T
    cc = (.95 - .30 * pk[..., None] - .30 * (pk * np.clip(-fold, 0, 1))[..., None] - .5 * seam[..., None]) * np.array([1, .96, .92]) * (1 + .18 * NZ(P * 6 + ph, 1.0, 2))[..., None]
    st.sheet(g, "Sealskin", W, np.stack([A_ * r / .5, T_ * L / .5], -1), np.clip(cc, 0, 1), away=c)
    for q_ in np.arange(.07, .94, .022):                                      # its stitches
        i_ = int(q_ * 109); j_ = int(np.argmin(np.abs(da[i_]))); n_ = norm(W[i_, j_] - c - M[:, 0] * ((W[i_, j_] - c) @ M[:, 0])); e_ = np.cross(M[:, 0], n_)
        st.rope(g, [W[i_, j_] - e_ * .007 - n_ * .001 - M[:, 0] * .003, W[i_, j_] + n_ * .0040, W[i_, j_] + e_ * .007 - n_ * .001 + M[:, 0] * .003], .0022, TROPE, 4, .9)
    for s in (-1, 1):
        H.seizing(g, c + M[:, 0] * s * L * .465, M[:, 0], r * .20, .03, .006, rng, mat=TROPE, col=(1, .9, .8))
        B.trenail(g, c + M[:, 0] * s * L * .50, M[:, 0] * s, rng, r * .13, .03, mat=HW)
    for y in (-1, 1):                                                     # stumps of the flippers
        o = c + M @ np.array([L * .20, y * r * .86, -r * .35]); dd = M @ np.array([.25, y, -.5])
        st.tube(g, "Sealskin", [o - dd * .02, o + dd * .03, o + dd * .055], [r * .20, r * .10, r * .12], 9, .7, cap=True)
        H.seizing(g, o + dd * .034, dd, r * .10, .012, .005, rng, mat=TROPE, col=(1, .9, .8), sides=4)
    return M


class tuck:
    """with tuck(g, hu): everything laid inside the hull meanwhile keeps its ends behind the planking (corners of beams and boards that would show outside are drawn in)."""

    def __init__(s, g, hu, gap=.002):
        s.g, s.hu, s.gap = g, hu, gap

    def __enter__(s):
        s.n = {m: len(v) for m, v in s.g.p.items()}

    def __exit__(s, *e):
        if e[0]:
            return False
        hu = s.hu
        if not hasattr(hu, "_tree"):
            from scipy.spatial import cKDTree
            Q, M = [], []
            for k in range(hu.K):
                u = np.linspace(-.985, .985, 1200); v = np.linspace(0, 1, 14)
                P, N, _ = hu.skin(k, u, v)
                Q.append((P + N * hu.offs(k, u, v)[..., None]).reshape(-1, 3)); M.append(N.reshape(-1, 3))
            hu._Q, hu._N = np.vstack(Q), np.vstack(M); hu._tree = cKDTree(hu._Q)
        for m, parts in s.g.p.items():
            for i in range(s.n.get(m, 0), len(parts)):
                q = list(parts[i]); A = np.array(q[0], float)
                sg = np.where(A[:, 1] < 0, -1.0, 1.0); B_ = A * np.stack([0 * sg + 1, sg, 0 * sg + 1], 1)
                d, j = hu._tree.query(B_, distance_upper_bound=.35)
                ok = np.isfinite(d); j = np.where(ok, j, 0)
                o = ((B_ - hu._Q[j]) * hu._N[j]).sum(1); lat = np.linalg.norm(B_ - hu._Q[j] - hu._N[j] * o[:, None], axis=1)
                w = ok & (lat < .05) & (o > -s.gap)
                if w.any():
                    B_[w] -= hu._N[j[w]] * (o[w] + s.gap)[:, None]
                    A = B_ * np.stack([0 * sg + 1, sg, 0 * sg + 1], 1); q[0] = A.astype(np.asarray(parts[i][0]).dtype); parts[i] = tuple(q)
        return False
