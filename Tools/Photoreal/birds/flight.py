"""A bird with its wings spread, skinned: body skin, two arm skins, every flight feather and covert row in its tract. Spec-driven.

Bones: root pelvis chest neck head tail_01 tail_02 and, per side, humerus forearm hand primaries thigh foot (the gyrfalcon's rig,
used for every flying bird here so that one piece of game code can fly them all)."""
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

import avian as A
from avian import smooth, unit, TAU

SPINE = ["root", "pelvis", "chest", "neck", "head", "tail_01", "tail_02"]


def rig_spec(name, spine, side):
    """spine: [(bone, head, tail, parent)], side: left wing and leg, mirrored for the right."""
    out = [[n, list(h), list(t), p] for n, h, t, p in spine]
    for s, g in (("l", 1), ("r", -1)):
        for n, h, t, p in side:
            out.append([f"{n}_{s}", [h[0], g * h[1], h[2]], [t[0], g * t[1], t[2]], p if p in ("chest", "pelvis") else f"{p}_{s}"])
    return dict(name=name, bones=out)


def body_weights(P, B):
    """Bands along the spine. B: x of the joints: tail2, tail1, chest, neck, head, and half widths."""
    x = P.reshape(-1, 3)[:, 0]
    f = lambda j, w: smooth(j - w, j + w, x)  # noqa: E731
    t2, t1, c, n, h = (B[k] for k in ("tail_02", "tail_01", "chest", "neck", "head"))
    w = B.get("w", 0.02)
    a = [1 - f(t2, w * 1.4), f(t2, w * 1.4), f(t1, w), f(c, w * 1.6), f(n, w), f(h, w * 0.8)]
    return [("tail_02", a[0]), ("tail_01", a[1] * (1 - a[2])), ("pelvis", a[2] * (1 - a[3])), ("chest", a[3] * (1 - a[4])), ("neck", a[4] * (1 - a[5])), ("head", a[5])]


def wing_weights(ay, side, J, tip=None):
    """ay: distance from the midline used for the joints (root of the feather for cards, the vertex for the arm). tip: per-vertex ay for the primaries' own bend."""
    s = "l" if side > 0 else "r"
    f0, f1, f2 = smooth(J["root"][0], J["root"][1], ay), smooth(J["elbow"] - J["w"], J["elbow"] + J["w"], ay), smooth(J["wrist"] - J["w"], J["wrist"] + J["w"], ay)
    f3 = smooth(J["prim"] - 1.6 * J["w"], J["prim"] + 1.6 * J["w"], ay if tip is None else tip) * (f2 if tip is not None else 1)
    return [("chest", 1 - f0), ("humerus_" + s, f0 * (1 - f1)), ("forearm_" + s, f0 * f1 * (1 - f2)), ("hand_" + s, f0 * f2 * (1 - f3)), ("primaries_" + s, f0 * f2 * f3)]


def arm_table(st, side, ns=300, nphi=193, camber=0.0):
    """st: rows (y, x of the leading edge, chord, z, thickness above, thickness below) root to tip."""
    st = np.array(st, float)
    d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(st[:, 0]), np.diff(st[:, 1])))])
    k = PchipInterpolator(d / d[-1], st)(np.linspace(0, 1, ns))
    y, xl, ch, z, tu, tb = (a[:, None] for a in k.T)
    phi = np.linspace(-np.pi, np.pi, nphi)[None]
    c = 0.5 - 0.5 * np.sin(phi)
    co = np.cos(phi)
    pr = np.abs(co) * (1 + 0.6 * np.sin(phi))
    P = np.zeros((ns, nphi, 3))
    P[..., 0] = xl - ch * c
    P[..., 1] = side * y
    P[..., 2] = z + np.where(co >= 0, tu, -tb) * pr + camber * ch * 4 * c * (1 - c)
    return P


def aim(sk, s, q, vec):
    """Angle for Skin.walk that sends a feather along the world direction vec."""
    e1, e2 = sk.frame(s, q)
    v = np.broadcast_to(vec, e1.shape)
    return np.arctan2((e2 * v).sum(-1), (e1 * v).sum(-1))


class Flyer:
    def __init__(self, spec, bank, rng):
        self.sp, self.K, self.rng = spec, bank, rng
        self.C, self.mb = A.Canvas(4096), A.Mesh()
        self.pt = A.Paint(self.mb, self.C, 0)
        self.cards = []

    # ----------------------------------------------------------------------------------------------------------------- body
    def body(self, rect, base, disp=None):
        P = A.body_table(self.sp["stations"], disp=disp)
        self.B = A.Skin(P, self.C.rect(*rect))
        x, y, w, h = rect
        self.C.rgb[y:y + h, x:x + w] = base
        self.C.alp[y:y + h, x:x + w] = 1
        return self.B

    def tract(self, sk, s, q, kind, length, width, ang=0.0, bend=0.0, rise=0.2, lift=0.0, tint=1.0, nv=5, weight=None, wob=0.07, opac=1.0):
        n = len(s)
        if n == 0:
            return
        r, K = self.rng, self.K
        ids = np.array([K.pick(k, r)[0] for k in np.broadcast_to(kind, (n,))])
        L, W = np.broadcast_to(length, (n,)) * r.normal(1, 0.06, n), np.broadcast_to(width, (n,)) * r.normal(1, 0.05, n)
        G = sk.walk(s, q, np.broadcast_to(ang, (n,)) + r.normal(0, wob, n), L, W, nv=nv, nu=3, bend=np.broadcast_to(bend, (n,)) + r.normal(0, 0.10, n))
        t = np.asarray(tint, float)
        t = np.broadcast_to(t[:, None] if t.ndim == 1 and len(t) == n and n != 3 else t, (n, 3)) * r.normal(1, 0.012, (n, 1))
        self.C.splat(sk.rect, sk.px(G), K, ids, wrap=True, rise=rise, tint=t, opac=opac)
        li = np.broadcast_to(lift, (n,))
        k = li > 0
        if k.any():
            self.cards.append((sk, G[k], ids[k], li[k] * r.uniform(0.7, 1.3, k.sum()), W[k], weight))

    # ---------------------------------------------------------------------------------------------------------------- wings
    def arms(self, rects, base):
        self.arm = {}
        for side, rect in zip((1, -1), rects):
            sk = A.Skin(arm_table(self.sp["arm"], side, camber=self.sp.get("camber", 0.0)), self.C.rect(*rect))
            x, y, w, h = rect
            self.C.rgb[y:y + h, x:x + w] = base
            self.C.alp[y:y + h, x:x + w] = 1
            self.arm[side] = sk
            q = np.linspace(np.pi / 2 + 0.02, 3 * np.pi / 2 - 0.02, 40)                  # the arm's lower face, for the rows that hang under it
            S_, Q_ = np.meshgrid(np.linspace(0, 1, 60), q, indexing="ij")
            p = sk.at(S_, (Q_ + np.pi) % (2 * np.pi) - np.pi).reshape(-1, 3)
            from scipy.interpolate import LinearNDInterpolator
            self.below = getattr(self, "below", {})
            self.below[side] = LinearNDInterpolator(p[:, :2], p[:, 2])

    def beta(self, ay):
        """How far the feathers at this place on the wing point outwards from straight back (radians)."""
        a = np.array(self.sp["fan"], float)
        return np.radians(np.interp(ay, a[:, 0], a[:, 1]))

    def dirs(self, ay, side):
        b = self.beta(ay)
        return np.stack([-np.cos(b), side * np.sin(b), 0 * b], -1)

    def arm_coverts(self, spacing, kind, length, asp, rise=0.25, lift=0.0, tint=None, ratio=1.0):
        """Small coverts over both faces of the arm, trailing rows first. kind, length, lift, tint: functions of (ay, chord 0..1, upper)."""
        for side, sk in self.arm.items():
            s, q = A.lattice(sk, spacing, 0.02, 0.985, seed=31 + side, lateral=0.9, jitter=0.14)
            c, up = 0.5 - 0.5 * np.sin(q), np.cos(q) > 0
            o = np.argsort(-c + self.rng.normal(0, 0.02, len(c)))
            s, q, c, up = s[o], q[o], c[o], up[o]
            ay = np.abs(sk.at(s, q)[:, 1])
            L = length(ay, c, up)
            k = kind(ay, c, up)
            li = lift(ay, c, up) if callable(lift) else np.full(len(s), lift)
            li = np.where(self.rng.random(len(s)) < 0.55, li, 0)
            t = tint(ay, c, up) if tint else np.ones((len(s), 3))
            self.tract(sk, s, q, k, L, L * asp, aim(sk, s, q, self.dirs(ay, side)), rise=rise, lift=li, tint=t, weight=("wing", side))

    def row(self, side, names, y0, y1, back, length=None, width=None, dz=0.0, droop=0.0, dbeta=0.0, stack=0.0006, roll=0.06, nv=6, nu=3, arch=0.0, jit=0.03, bend_prim=False, spread=None, share=2.4,
            sweep=0.0, camber=0.06, dangle=0.0, z=None, soft=0.0):
        """A row of cards along the wing. y0, y1: places of the first and last; back(ay): x where the vanes start; names one per feather."""
        K, r, n = self.K, self.rng, len(names)
        ay = np.linspace(y0, y1, n) if spread is None else np.asarray(spread, float)
        ids = [K.pick(a, r)[0] if a in K.idx else None for a in names]
        L = np.array([K.vane[a][0] if a in getattr(K, "vane", {}) else 0 for a in names]) if length is None else np.broadcast_to(length, (n,)).copy()
        L = L * r.normal(1, jit * 0.4, n)
        W = np.array([L[i] * K.asp[ids[i]] for i in range(n)]) * (1 if width is None else width)
        b = self.beta(ay) + np.radians(np.broadcast_to(dbeta, (n,))) + r.normal(0, jit, n)
        d = np.stack([-np.cos(b), side * np.sin(b), 0 * b], 1)
        zz = np.interp(ay, *np.array(self.sp["zline"]).T) if z is None else np.broadcast_to(z, (n,))
        k = np.arange(n)
        root = np.stack([back(ay), side * ay, zz + dz + stack * (k if y0 > y1 else -k)], 1)
        tip = root + d * L[:, None]
        # the tips' height: the wing's own line where the tip ends, plus droop
        zt = np.interp(np.abs(tip[:, 1]), *np.array(self.sp["zline"]).T)
        tip[:, 2] = zt + dz + stack * (k if y0 > y1 else -k) - droop * (1 + r.normal(0, 0.15, n)) + r.normal(0, soft, n)
        cx = np.array([K.cx[i] for i in ids])
        self.mb.tag = 'l' if side > 0 else 'r'
        for j in range(n):
            P, N = A.blade(root[j:j + 1], tip[j:j + 1], (0, 0, 1), W[j], nv=nv, nu=nu, cx=cx[j], arch=arch, sweep=sweep, camber=camber, roll=roll + r.normal(0, 0.015), mirror=side > 0)
            if dz > 0:                                         # the roots of the upper rows never show under the arm
                z_ = self.below[side](P[..., 0], P[..., 1])
                P[..., 2] = np.where(np.isfinite(z_), np.maximum(P[..., 2], z_ + 0.0012), P[..., 2])
            if dz < 0:                                         # never through the arm
                z_ = self.below[side](P[..., 0], P[..., 1])
                v = np.linspace(1, 0, nv)[None, :, None]         # and the root grows out of it
                g = np.clip(v / 0.45, 0, 1)
                P[..., 2] = np.where(np.isfinite(z_), np.minimum(P[..., 2], z_ + 0.35 * dz) * g + (z_ - 0.0004) * (1 - g), P[..., 2])
            m = P.shape[1] * P.shape[2]
            tipy = np.abs(P[..., 1]).ravel()
            J = self.sp["J"] if bend_prim else dict(self.sp["J"], w=self.sp["J"]["w"] * share)   # neighbours share the joints, so a bent wing stays shut
            w = wing_weights(np.full(m, ay[j]), side, J, tipy if bend_prim else None)
            if not bend_prim:                                  # by the elbow the tips go with the forearm: the folded wing's trailing edge stays shut instead of opening like a hand
                e = np.repeat(np.linspace(1, 0, nv), nu) * 0.72
                d_ = {k: a * 1.0 for k, a in w}
                s_ = "l" if side > 0 else "r"
                d_["forearm_" + s_] = d_["forearm_" + s_] + e * d_["humerus_" + s_]
                d_["humerus_" + s_] = (1 - e) * d_["humerus_" + s_]
                w = list(d_.items())
            self.mb.cards(P, N, [K.cell[ids[j]]], 0, w)
        self.mb.tag = None

    # ---------------------------------------------------------------------------------------------------------------- finish
    def finish(self, sgrid, nphi=72, arm_grid=(34, 28), body_strength=0.8, ao=0.45):
        self.B.finish(self.C, strength=body_strength, ao=ao, ao_r=9)
        for sk in self.arm.values():
            sk.finish(self.C, strength=body_strength, ao=ao, ao_r=9)
        self._grids = (sgrid, nphi, arm_grid)

    def meshes(self):
        sgrid, nphi, ag = self._grids
        n0 = len(self.mb.v)
        self.B.mesh(self.mb, 0, 0, nphi, sgrid=sgrid)
        self.mb.w[n0] = body_weights(self.mb.v[n0], self.sp["X"])
        for side, sk in self.arm.items():
            n0 = len(self.mb.v)
            self.mb.tag = 'l' if side > 0 else 'r'
            sk.mesh(self.mb, 0, *ag)
            self.mb.w[n0] = wing_weights(np.abs(self.mb.v[n0][:, 1]), side, self.sp["J"])
        for sk, G, ids, li, W, weight in self.cards:
            self.mb.tag = ('l' if weight[1] > 0 else 'r') if weight else None
            g = G[:, ::2]
            P, N = A.card_points(sk, g, li, width=W, root=-0.0003)
            if weight:
                w = wing_weights(np.repeat(np.abs(P[:, -1, 1, 1]), 9), weight[1], self.sp["J"])
            else:
                w = body_weights(P, self.sp["X"])
            self.mb.cards(P, N, [self.K.cell[i] for i in ids], 0, w, fluff=True)

        self.mb.tag = None

    def tail(self, names, spread, x0, z0, base_w, dz=0.0006, roll=0.05, droop=0.004, arch=-0.002, nv=7, shorter=None):
        """names r1 (central) .. rn (outer) for each side; spread: degrees of the outermost."""
        K, r, n = self.K, self.rng, len(names)
        for side in (1, -1):
            for i, a in enumerate(names):
                idx = K.pick(a, r)[0]
                L, W = K.vane[a]
                b = np.radians(spread * (i + 0.35) / n)
                root = np.array([x0, side * base_w * (i + 0.3) / n, z0 - dz * i + (dz * 0.4 if side > 0 else 0)])
                tip = root + np.array([-np.cos(b), side * np.sin(b), 0]) * L * (1 - (shorter[i] if shorter else 0)) + [0, 0, -droop * i / n]
                P, N = A.blade(root[None], tip[None], (0, 0, 1), W, nv=nv, nu=3, cx=K.cx[idx], arch=arch, camber=0.04, roll=roll, mirror=side > 0)
                self.mb.cards(P, N, [K.cell[idx]], 0, body_weights(P, self.sp["X"]))
