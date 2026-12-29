"""Birds whose shape and plumage come from CC0 photographs taken square from the side (profile.py): whole ones (kittiwake, gannet, raven, eider duck), and the heads of the scanned
guillemot and eider drake, whose mounts have glass gull's eyes, swollen bills and faded skin. Run through scanmain.py like the rest."""
import avian as A
import plume
from profile import HEADS, detail, join_loft, ring_at
from scanbake import lin, lum, mix, noise, smooth, srgb, unit
from scanbirds import CM, OPT, PAINT, PREP, barbs, eye_pair, hard, loose, ship, start, tiles, vane, webbed_feet
from scanlib import Scan, euler, np


def mesh_grid(rows, share, cols=120, budget=56000, y0=0.0, y1=1.0):
    """Loft rows (n, m, 3) from bill to tail -> game mesh: a clean grid whose lines follow the feathers, unrolled along the bird. share: how dense the rows lie (per row). The seam runs under the belly."""
    n, m = rows.shape[:2]
    e = np.linalg.norm(np.diff(rows, axis=0), axis=2).max(1)
    a = np.concatenate([[0], np.cumsum(e * (share[1:] + share[:-1]) / 2)])
    k = budget // (2 * cols)
    t = np.interp(np.linspace(0, a[-1], k), a, np.arange(n))
    i0 = np.minimum(t.astype(int), n - 2)
    f = (t - i0)[:, None, None]
    R = rows[i0] * (1 - f) + rows[i0 + 1] * f
    R = np.concatenate([R[:, m // 2:], R[:, :m // 2 + 1]], 1)                    # seam at the belly
    j = np.linspace(0, m, cols + 1)
    j0 = np.minimum(j.astype(int), m - 1)
    f = (j - j0)[None, :, None]
    G = R[:, j0] * (1 - f) + R[:, j0 + 1] * f
    G[:, -1] = G[:, 0]
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(G, axis=0), axis=2).mean(1) * 0.7 + 0.3 * np.linalg.norm(np.diff(G, axis=0), axis=2).max(1))])
    s = 0.004 + 0.992 * s / s[-1]
    c = np.linspace(y0 + 0.004, y1 - 0.004, cols + 1)
    uv = np.stack(np.broadcast_arrays(s[:, None], c[None]), -1)
    q = np.arange(k * (cols + 1)).reshape(k, cols + 1)
    w = q.copy()
    w[:, -1] = w[:, 0]
    A, B, C, D = q[:-1, :-1].ravel(), q[:-1, 1:].ravel(), q[1:, 1:].ravel(), q[1:, :-1].ravel()
    F = np.concatenate([np.stack([A, B, C], 1), np.stack([A, C, D], 1)])
    V = G.reshape(-1, 3)
    caps, w = [], w.ravel()                                                     # both ends closed with a fan
    for row, sg in ((0, 1), (k - 1, -1)):
        o = len(V)
        V = np.concatenate([V, G[row].mean(0)[None]])
        uv = np.concatenate([uv.reshape(-1, 2), [[s[row], (y0 + y1) / 2]]])
        w = np.concatenate([w, [o]])
        caps.append(np.stack([np.full(cols, o), q[row, 1:], q[row, :-1]][::sg], 1))
    F = np.concatenate([F] + caps)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    if (fn * V[F].mean(1)).sum() < (fn * V[F].mean(1).mean(0)).sum():             # volume negative: inside out
        F = F[:, ::-1]
    return V, uv, F, w


class Photo:
    """One bird: lofts [(key, dict(at=, pitch=, yaw=, turn=, ...))], first the whole body, then (gannet) the head whose neck runs into it."""

    def __init__(self, name, lofts, lift=0.0, pitch=0.0, thighs=(), squash=None, joint=3, **paint):
        self.name, self.lofts, self.lift, self.pitch, self.thighs, self.squash, self.joint, self.paint = name, lofts, lift, pitch, thighs, squash, joint, paint
        PREP[name], PAINT[name] = self.prep, lambda: paint_photo(self)
        OPT[name] = {}

    def prep(self):
        R = euler(0, self.pitch, 0)
        self.hs = []
        for i, (key, k) in enumerate(self.lofts):
            k = dict(k)
            H = HEADS[key]
            if i == 0:
                H.loft(R, np.zeros(3), None, m=240, **k)
                if len(self.lofts) > 1:                                         # the row where neck and body meet
                    J = self.joint
                    r = H.V[J]
                    fw = unit((H.V[0].mean(0) - H.V[J + 6].mean(0))[None])[0]
                    up = r[0] - r[len(r) // 2]
                    ring = dict(c=(r[0] + r[len(r) // 2]) / 2, fwd=fw, up=unit(up[None])[0], h=np.linalg.norm(up) / 2 / 0.985, w=np.ptp(r[:, 1]) / 2 / 0.985)
            else:
                a = k.pop("at")
                M = R @ euler(0, k.pop("pitch"), k.pop("yaw", 0.0))
                H.loft(M, R @ (np.asarray(a, float) * CM), ring, m=240, end=0.35, **k)
            self.hs.append(H)
        rows, Qs, dens = [], [], []
        for i, H in enumerate(self.hs):
            st = self.joint if len(self.hs) > 1 and i == 0 else 0
            q = np.stack([100 * (i + 1) + H.q[..., 0] / 1000, np.broadcast_to(H.u[:, None], H.q.shape[:2]), H.q[..., 1] / 1000], -1)
            rows.append(H.V[st:]), Qs.append(q[st:])
            d = np.ones(len(H.u)) if i else np.interp(H.u, [0, 6, 14, 18], [2.6, 2.4, 1.3, 1.0]) if len(self.hs) == 1 else np.ones(len(H.u)) * 0.7
            dens.append((d if len(self.hs) == 1 or i == 0 else d * 1.8)[st:])
        rows, Qs, dens = (np.concatenate(x[::-1]) for x in (rows, Qs, dens))          # head first
        if len(self.hs) > 1:                                                    # the two photographs' forms run into each other
            k = len(self.hs[1].V)
            for _ in range(40):
                z = rows.copy()
                z[1:-1] = (rows[:-2] + 2 * rows[1:-1] + rows[2:]) / 4
                e = np.exp(-((np.arange(len(rows)) - k) / 26.0) ** 2)[:, None, None]
                rows = rows * (1 - e) + z * e
        V, uv, F, w = mesh_grid(rows, dens, y1=0.93 if self.thighs else 1.0)
        n, m = rows.shape[:2]
        g = np.arange(n * m).reshape(n, m)
        j = np.roll(g, -1, 1)
        HV, HQ = [rows.reshape(-1, 3)], [Qs.reshape(-1, 3)]
        HF = [np.concatenate([np.stack([g[:-1], j[:-1], j[1:]], -1).reshape(-1, 3), np.stack([g[:-1], j[1:], g[1:]], -1).reshape(-1, 3)])]
        H = self.hs[0]
        o = n * m
        for c, t in enumerate(self.thighs):                                     # feathered shanks: (traced top, traced bottom, y top, y bottom, r top, r bottom cm)
            a, b = H.world(t[0], t[2]), H.world(t[1], t[3])
            N, M = 60, 48
            q = np.linspace(0, 1, N)[:, None]
            r = (t[4] + (t[5] - t[4]) * q ** 0.75) * CM
            ph = np.linspace(0, 2 * np.pi, M, endpoint=False)
            ax = unit((b - a)[None])[0]
            s1 = unit(np.cross(ax, [0, 1.0, 0])[None])[0]
            T = (a + (b - a) * q)[:, None] + (s1 * np.cos(ph)[:, None])[None] * r[..., None] * 1.3 + (np.array([0, 1.0, 0]) * np.sin(ph)[:, None])[None] * r[..., None]
            d = ((T - H.h3[1]) @ H.h3[0]) / CM                                   # its place in the picture: straight behind it
            p = H.full(H.O + np.stack([d[..., 0], -d[..., 2]], -1) * H.pxcm)
            v2, u2, f2, w2 = mesh_grid(T, np.ones(N), cols=20, budget=900, y0=0.935 + 0.0325 * c, y1=0.965 + 0.0325 * c)
            u2[:, 0] *= 0.45
            F, w = np.concatenate([F, f2 + len(V)]), np.concatenate([w, w2 + len(V)])
            V, uv = np.concatenate([V, v2]), np.concatenate([uv, u2])
            g = np.arange(N * M).reshape(N, M)
            j = np.roll(g, -1, 1)
            HF.append(np.concatenate([np.stack([g[:-1], j[:-1], j[1:]], -1).reshape(-1, 3), np.stack([g[:-1], j[1:], g[1:]], -1).reshape(-1, 3)]) + o)
            HV.append(T.reshape(-1, 3)), HQ.append(np.stack([100 + p[..., 0] / 1000, np.full(p.shape[:2], 90.0), p[..., 1] / 1000], -1).reshape(-1, 3))
            o += N * M
        HV, HF, HQ = np.concatenate(HV), np.concatenate(HF), np.concatenate(HQ)
        fn = np.cross(HV[HF[:, 1]] - HV[HF[:, 0]], HV[HF[:, 2]] - HV[HF[:, 0]])
        if (fn * HV[HF].mean(1)).sum() < (fn * HV[HF].mean(1).mean(0)).sum():
            HF = HF[:, ::-1]
        lift = np.array([0, 0, self.lift * CM - HV[:, 2].min()])
        f = lambda X: X + lift  # noqa: E731
        if self.squash:                                                         # the belly spreads on what it lies on
            q = self.squash * CM
            f = lambda X: np.stack([X[..., 0], X[..., 1], np.where(X[..., 2] + lift[2] < q, q - 0.5 * (q - X[..., 2] - lift[2]), X[..., 2] + lift[2]) - q * 0.5], -1)  # noqa: E731
        for H in self.hs:
            H.V, H.h3 = f(H.V), (H.h3[0], H.h3[1] + lift - [0, 0, self.squash * CM * 0.5 if self.squash else 0])
        s = Scan(f(HV), HF, np.zeros((len(HF), 3, 2)), np.zeros(len(HF), int), [np.full((4, 4, 3), 128, np.uint8)])
        s.Q, s.lofts, s.rows = HQ, self.hs, f(rows)
        s.lo = dict(v=f(V), uv=uv, f=F, w=w)
        print("[photo]", self.name, len(F), "tris", s.V.min(0).round(3), s.V.max(0).round(3), flush=True)
        return s


def quills(pt, sh, H, sets):
    """Long feathers that end the wings and the tail. sets: dicts(root, tip: traced points (first and last feather), yr, yt: y at root and tip (first, last), n, width cm, col, up, ...); mirror=True does both wings."""
    for q in sets:
        n = q["n"]
        rect = sh.put(150, 900)
        x, y, w, h = rect
        v = np.linspace(0, 1, 128)
        pt_ = q.get("point", 1.5)
        prof = np.clip(v / 0.10, 0, 1) ** 0.6 * np.clip(1 - np.clip((v - 0.30) / 0.70, 0, 1) ** pt_, 0, 1) ** q.get("blunt", 0.7)
        wd = 0.42 * w / h
        im = plume.feather(h - 4, (w - 4) / (h - 4), prof * wd * q.get("lead", 0.62), prof * wd * 1.15, plume.flat(np.asarray(q["col"]) * 1.0, root=np.asarray(q.get("root_col", q["col"]))), 170, cx=0.40, slope=0.75, tsep=1.0, ragged=0.0, splits=0.0,
                           shaft_w=0.007, shaft_c=q.get("shaft", np.asarray(q["col"]) * 0.7), seed=q.get("seed", 3), tone=0.12)
        if "spot" in q:                                                          # the small white tips of a kittiwake's inner primaries
            m = smooth(0.955, 0.975, 1 - np.arange(h - 4)[:, None] / (h - 4))[..., None] * 1.0
            im[..., :3] = im[..., :3] * (1 - m) + q["spot"] * m
        L = np.linalg.norm(H.world(q["tip"][0]) - H.world(q["root"][0]))
        pt.cv.paste(x + 2, y + 2, im, q.get("rough", 0.52), L / h)
        t = np.linspace(0, 1, n)
        for sg in (1, -1) if q.get("mirror") else (1,):
            f = lambda k, yy: np.stack([H.world(np.asarray(q[k][0]) * (1 - e) + np.asarray(q[k][1]) * e, sg * (q[yy][0] * (1 - e) + q[yy][1] * e)) for e in t])  # noqa: E731
            a, b = f("root", "yr"), f("tip", "yt")
            up = np.broadcast_to(np.asarray(q["up"], float) * [1, sg, 1], (n, 3)) if q.get("mirror") else np.array([[q["up"][0], q["up"][1] + q.get("roll", 0) * (2 * e - 1), q["up"][2]] for e in t])
            k = np.arange(n)[:, None] * np.array(q.get("stack", 0.06)) * CM
            a, b = a + unit(up) * k, b + unit(up) * k
            ln = np.linalg.norm(b - a, axis=1)
            P, N = A.blade(a, b, up, np.full(n, q["width"] * CM * 1.6), nv=12, nu=5, cx=0.40, arch=q.get("arch", 0.0) * CM, camber=q.get("camber", 0.10), mirror=sg > 0, sweep=q.get("sweep", 0.0))
            del ln
            pt.mesh.cards(P, N, np.repeat([[x + 2, y + 2, w - 4, h - 4]], n, 0), pt.mat)


def colours(b, sp):
    """The photographs laid on the bird and brought to an even light. -> linear rgb, bare (horn, skin) mask"""
    c, bare = np.zeros((len(b.P), 3), np.float32), np.zeros(len(b.P), np.float32)
    for i, H in enumerate(b.lofts):
        m = b.K == i + 1
        o = sp["each"][i]
        q = H.sample(b.PQ[m])
        if o.get("match"):
            q = q * np.asarray(o["match"], np.float32)
        if "bill" not in o and H.bill is not None:
            bare[m] = H.inside(b.PQ[m], H.bill, 0.02)
        L = lum(q)
        body = bare[m] < 0.3
        if o.get("wb"):                                                          # the white of the plumage is white, whatever the sky was
            k = body & (L > np.percentile(L[body], o["wb"]))
            w = np.median(q[k], 0)
            q = np.where(body[:, None], q * (lum(w) / w), q)
        q = q * (o["white"] / np.percentile(L[body], o.get("pct", 90)))
        c[m] = q
    for o, i in [(o, i) for i, o in enumerate(sp["each"])]:
        m = (b.K == i + 1).astype(np.float32) * (1 - bare)
        if o.get("even"):
            mm, am, ref = o["even"]
            L = lum(c)
            g = b.blur(L * m, mm) / np.maximum(b.blur(m, mm), 1e-3)
            r = ref or np.median(g[m > 0.5])
            c = c * (1 + m * (np.clip(r / np.maximum(g, 1e-4), 0.5, o.get("lift", 2.5)) ** am - 1))[:, None]
        if "hue" in o:
            y = lum(c)[:, None]
            keep = o["hue"](b, H) if callable(o["hue"]) else o["hue"]
            keep = np.broadcast_to(keep, len(c)) if np.ndim(keep) == 0 else keep
            c = np.where((m > 0)[:, None], y + (c - y) * (keep * (1 - bare) + bare)[:, None], c)
    return c, bare


def paint_photo(self):
    sp = self.paint
    b = start(self.name, [np.array([(0, 0, 0), (1, 0, 0.0)])], sharp=0.35)
    rows = PREP[self.name]().rows
    lines = [rows[::10, j] for j in range(0, rows.shape[1], 20)]
    from scanbake import Flow
    b.flow = Flow(lines, 3.0)
    b.F = b.flow(b.P, b.N)
    b.X = np.cross(b.N, b.F)
    c, bare = colours(b, sp)
    n1, n2, n3 = noise(b.P, 0.004, 21, 3), noise(b.P, 0.0007, 22, 2), noise(b.P, 0.02, 23, 3)
    if "tone" in sp:
        c = sp["tone"](b, c, bare, n1, n3)
    L = lum(c)
    fine = detail(b, np.ones(len(L), bool), L, 1.1)
    broad = detail(b, np.ones(len(L), bool), L, 4.0)
    h = barbs(b, sp.get("barb", 0.00032), 0.007, spread=0.30)
    pl = 1 - bare
    c = c * (1 + sp.get("ink", 0.07) * h * pl)[:, None]
    r0, r1 = sp.get("rough", (0.62, 0.36))
    rough = (r0 + 0.05 * h) * pl + bare * (r1 + 0.16 * n2)
    height = pl * (0.045 * h + sp.get("rel", 0.10) * fine + sp.get("rel2", 0.12) * broad) + bare * (0.035 * n2 + 0.04 * fine)
    height = height + getattr(b, "extra", 0.0)
    rgb = srgb(c)
    fe = None
    if "loose" in sp:
        n, ln, w = sp["loose"]
        fe = loose(b, rgb, w(b, c) * pl, n, lambda q: np.full(len(q), ln), asp=0.32, lift=(0.0, 0.06), gap=ln * 0.4, fluff=0.95)

    def parts(pt, sh):
        H = b.lofts[-1]
        e = sp["eye"]
        out = [H.find(H.eye, sg) for sg in (1, -1)]
        eye_pair(pt, sh, [o[0] + o[1] * e.get("out", 0.05) for o in out], [o[1] for o in out], *e["a"], **e.get("k", {}))
        if "quills" in sp:
            quills(pt, sh, b.lofts[0], sp["quills"])
        if "feet" in sp:
            f = sp["feet"]
            B = b.lofts[0]
            an = [B.world(p, y) / CM for p, y in f["ankle"]]
            webbed_feet(pt, sh, an, *f["a"], leg_to=[(a[0] + d[0], a[1] + d[1], 0) for a, d in zip(an, f["to"])], **f["k"])
    ship(b, self.name, sp["plum"], rgb, rough, height, fe, hard(parts))


# ================================================================================================================ kittiwake
BLACK, WHITE = (0.115, 0.115, 0.12), (0.89, 0.89, 0.885)
KITTI_EYE = dict(a=(0.43, (0.075, 0.05, 0.038), 0.55, (0.34, 0.07, 0.035), (0.42, 0.38, 0.37)), k=dict(opens=(50, 44, 50), reach=1.10, sink=0.30, rim_share=0.22), out=0.17)


def kitti_tone(belly, edges=0.0):
    def f(b, c, bare, n1, n3):
        d, lo, hi, y0 = belly                                                    # the white belly the near wing hid from the camera
        m = smooth(lo, hi, b.N @ unit(np.asarray(d, float)[None])[0] - 0.10 * (n1 - 0.5)) * smooth(y0 + 0.016, y0 - 0.010, np.abs(b.P[:, 1]) + 0.006 * (n1 - 0.5)) * (1 - bare)
        L = lum(c)
        w = np.median(c[(L > 0.6) & (bare < 0.1)], 0) * 0.97
        c = mix(c, w * (0.95 + 0.10 * n1)[:, None], m * smooth(0.66, 0.50, L))
        if edges:                                                                # the scapulars and coverts the small picture has lost
            g = smooth(0.52, 0.42, b.blur(lum(c), 3)) * (1 - bare)
            T = tiles(b, lambda q: np.interp(q[:, 0], [-0.2, 0.0], [0.030, 0.021]), mask=g > 0.3, seed=3, asp=0.72, gap=0.40)
            h, step, shaft, under = vane(b, T)
            k = (T["i"] >= 0) * g
            r_ = np.random.default_rng(5).random(int(T["i"].max()) + 2)[T["i"]]
            fringe = smooth(0.14, 0.02, T["e"]) * k
            c = c * (1 + edges * (0.9 * fringe - 1.6 * under * k - 0.3 * shaft * k + 0.5 * (r_ - 0.5) * k))[:, None]
            b.extra = 0.12 * step * k + 0.03 * shaft * k
        return np.clip(c, 0.02, 0.80)
    return f


Photo("kittiwake_standing", [("kitti_stand", dict(turn=22, dent=0.06, eye_r=0.5))], lift=2.9, plum="kittiwake", eye=KITTI_EYE, tone=kitti_tone(((0.75, 0, -0.65), 0.45, 0.70, 0.036), 0.16), rel=0.04, rel2=0.06,
      each=[dict(white=0.72, pct=88, wb=70, even=(26, 0.30, None))],
      loose=(70, 0.013, lambda b, c: smooth(0.5, 0.7, lum(c)) * (b.P[:, 2] < 0.2) * smooth(0.2, 0.5, -b.N[:, 2])),
      feet=dict(ankle=[((800, 965), 2.3), ((770, 975), -2.3)], a=(0.040, (0.085, 0.08, 0.078)), to=[(0.4, 0.2), (-0.3, -0.1)], k=dict(webcol=(0.075, 0.07, 0.07), r=0.0021, hind=0, clawlen=0.007)),
      quills=[dict(root=[(420, 1000), (400, 1010)], tip=[(170, 1172), (170, 1172)], yr=(-1.4, 1.4), yt=(-2.6, 2.6), n=9, width=2.3, col=WHITE, up=(-0.55, 0, 0.8), point=5.0, blunt=0.5, stack=0.03, rough=0.62),
              dict(root=[(420, 930), (370, 975)], tip=[(35, 1118), (160, 1100)], yr=(2.2, 2.6), yt=(-0.9, 1.1), n=5, width=1.7, col=BLACK, root_col=(0.42, 0.44, 0.47), up=(-0.55, 0.25, 0.8), mirror=True, point=1.8, stack=0.09, spot=0.80)])

Photo("kittiwake_sitting", [("kitti_sit", dict(turn=-28, dent=0.05, eye_r=0.5))], lift=0.0, squash=2.0, pitch=-3, plum="kittiwake", eye=KITTI_EYE, tone=kitti_tone(((0.35, 0, -0.94), 0.45, 0.75, 0.05)), rel=0.07, rel2=0.12,
      each=[dict(white=0.72, pct=85, wb=70, even=(26, 0.25, None))],
      quills=[dict(root=[(520, 640), (520, 640)], tip=[(120, 690), (120, 690)], yr=(-1.8, 1.8), yt=(-3.2, 3.2), n=9, width=2.3, col=WHITE, up=(0.0, 0, 1), point=5.0, blunt=0.5, stack=0.03, rough=0.62),
              dict(root=[(420, 660), (380, 700)], tip=[(-110, 745), (60, 740)], yr=(2.6, 3.0), yt=(-1.2, 1.4), n=5, width=1.7, col=BLACK, root_col=(0.75, 0.75, 0.75), up=(-0.1, 0.25, 1), mirror=True, point=1.8, stack=0.09, spot=0.80)])

# =================================================================================================================== gannet
GAN_EYE = dict(a=(0.66, (0.66, 0.72, 0.74), 0.30, (0.20, 0.40, 0.60), (0.05, 0.065, 0.09)), k=dict(opens=(50, 46, 50), reach=1.10, sink=0.3, rim_share=0.40), out=0.16)
GAN_QUILLS = [dict(root=[(560, 520), (560, 520)], tip=[(150, 560), (150, 560)], yr=(-3.0, 3.0), yt=(-3.4, 3.4), n=11, width=2.6, col=(0.90, 0.90, 0.89), up=(0, 0, 1), roll=0.4, point=1.6, stack=0.03, rough=0.62, shaft=(0.55, 0.5, 0.42)),
              dict(root=[(640, 480), (590, 520)], tip=[(38, 548), (300, 540)], yr=(6.0, 6.8), yt=(-2.0, 2.6), n=7, width=2.7, col=(0.155, 0.135, 0.125), up=(0, 0.35, 1), mirror=True, point=1.6, stack=0.10, arch=0.8, shaft=(0.10, 0.08, 0.07))]


def gannet_tone(b, c, bare, n1, n3):
    return np.clip(c, 0.02, 0.80)


def gannet(name, at, down, yaw, **k):
    Photo(name, [("gannet_body", dict(dent=0, brow=0)), ("gannet", dict(at=at, pitch=down, yaw=yaw, dent=0.10, end=2.0))], plum="gannet", eye=GAN_EYE, tone=gannet_tone,
          each=[dict(white=0.70, pct=80, wb=70, even=(40, 0.70, None), hue=0.30, lift=4.0), dict(white=0.70, pct=93, even=(40, 0.25, None))], barb=0.0004, quills=GAN_QUILLS, rel=0.05, rel2=0.10, **k)


gannet("gannet_standing", (11.5, 0.0, 10.0), 20, 16, lift=7.6,
       feet=dict(ankle=[((880, 770), 4.2), ((845, 780), -4.2)], a=(0.088, (0.11, 0.105, 0.10)), to=[(1.0, 0.3), (-0.6, -0.3)], k=dict(webcol=(0.085, 0.08, 0.08), r=0.0062, hind=0.35, clawlen=0.012, stripe=(0.45, 0.62, 0.42))))
gannet("gannet_sitting", (11.0, 0.0, 6.5), 26, -20, lift=0.0, squash=3.0, pitch=-4)


# ===================================================================================================================== raven
def raven_tone(b, c, bare, n1, n3):
    y = lum(c)[:, None]
    c = y + (c - y) * 0.45
    return np.clip(c * np.array([1.0, 0.99, 1.02]), 0.013, 0.16)


Photo("raven_standing", [("raven_whole", dict(turn=14, dent=0.05, eye_r=0.7))], lift=8.0, plum="raven", tone=raven_tone, thighs=[((960, 560), (872, 745), 3.0, 3.2, 3.3, 0.75), ((900, 560), (800, 745), -3.0, -3.2, 3.3, 0.75)],
      each=[dict(white=0.055, pct=90, even=(45, 0.35, None))], ink=0.14, rough=(0.52, 0.34), rel=0.13, rel2=0.18,
      eye=dict(a=(0.62, (0.13, 0.08, 0.055), 0.52, (0.09, 0.088, 0.092), (0.06, 0.058, 0.063)), k=dict(opens=(56, 50, 52), reach=1.08, sink=0.3), out=0.16),
      loose=(220, 0.022, lambda b, c: smooth(0.1, 0.5, -b.N[:, 2]) * (b.P[:, 0] < 0.05) + 0.5 * (b.P[:, 0] < -0.25)),
      feet=dict(ankle=[((872, 735), 3.2), ((800, 735), -3.2)], a=(0.050, (0.105, 0.103, 0.108)), to=[(1.0, 0.0), (0.6, 0.0)], k=dict(claw=(0.06, 0.058, 0.06), r=0.0040, hind=0.78, clawlen=0.017, web=False, spread=(-34, 0, 30), out=8, rough=0.5)),
      quills=[dict(root=[(300, 390), (300, 390)], tip=[(-40, 368), (-40, 368)], yr=(-1.6, 1.6), yt=(-4.6, 4.6), n=10, width=3.2, col=(0.17, 0.17, 0.185), up=(0, 0, 1), roll=0.25, point=4.0, blunt=0.6, stack=0.05, camber=0.12)])


# =============================================================================================================== eider duck
def duck_tone(b, c, bare, n1, n3):
    return np.clip(c, 0.018, 0.75)


DUCK_EYE = dict(a=(0.50, (0.10, 0.065, 0.045), 0.5, (0.18, 0.14, 0.11), (0.22, 0.17, 0.13)), k=dict(opens=(46, 42, 50), reach=1.08, sink=0.33), out=0.12)
DUCK = dict(plum="eider_female", tone=duck_tone, eye=DUCK_EYE, each=[dict(white=0.20, pct=90, even=(50, 0.30, None))], ink=0.10, rel=0.12, rel2=0.16)
Photo("eider_female_swimming", [("eider_f_whole", dict(turn=-12, dent=0.05, eye_r=0.55))], lift=-3.4, **DUCK)
Photo("eider_female_standing", [("eider_f_whole", dict(turn=18, dent=0.05, eye_r=0.55))], lift=5.0, pitch=-6,
      feet=dict(ankle=[((700, 640), 4.4), ((680, 640), -4.4)], a=(0.066, (0.34, 0.33, 0.24)), to=[(0.8, 0.0), (-0.4, 0.0)], k=dict(webcol=(0.13, 0.13, 0.10), r=0.0046, hind=0.22, clawlen=0.009, flat=1.2)), **DUCK)


# ================================================================================ photographed heads on scanned bodies
def crowned(name, plane, n, r, key, at, pitch, yaw, sp, end=2.0, soft=4.5, turn=0.0, **k):
    """The mount's head comes off at a plane (point cm, normal towards the head, in the final pose); the photographed one grows out of the cut."""
    base = PREP[name]

    def prep():
        s = base()
        nn = unit(np.asarray(n, float)[None])[0]
        p = np.asarray(plane, float) * CM
        ring = ring_at(s.V, p - nn * 0.003, nn, r * CM, (-0.3, 0, 0) if abs(nn[2]) > 0.7 else (0, 0, 1))
        q = s.V - ring["c"]
        m = (np.abs((q + nn * 0.004) @ nn) < 0.006) & (np.linalg.norm(q, axis=1) < r * CM)
        stand = np.median(s.Q[m], 0)
        s.cut(((s.V - p) @ nn > 0) & (np.linalg.norm(s.V - p, axis=1) < 30 * CM)).largest(1)
        H = HEADS[key]
        V, F, Q, _ = H.loft(euler(0, pitch, yaw), np.asarray(at, float) * CM, ring, m=240, end=end, **k)
        c = s.V[s.F].mean(1)
        like = np.nonzero(np.linalg.norm(c - ring["c"], axis=1) < 2.2 * r * CM)[0]
        join_loft(s, V, F, Q, like)
        s.lofts, s.stand = [H], stand.astype(np.float32)
        s.soft = np.array([*ring["c"], soft * CM, 1.0, 1.0, 1.0])
        return s

    old = PAINT[name]

    def paint():
        import scanbirds as SB
        begin = SB.start

        def st(*a, **kw):
            b = begin(*a, **kw)

            def over(rgb, rough, height):
                H = b.lofts[0]
                q, bare = colours(b, dict(each=[sp]))
                u = b.PQ[:, 1]
                ue = len(H.W) - 1.0
                on = b.K > 0
                w = np.where(on, smooth(ue - 0.2, ue - sp.get("fade", 3.0), u), 0).astype(np.float32)
                c = lin(rgb)
                z = on & (w > 0.2) & (w < 0.8)
                g = np.clip(np.median(lum(c)[z]) / np.maximum(np.median(lum(q)[z]), 1e-4), *sp.get("gain", (0.6, 1.6)))
                print("[crown]", name, "gain", round(float(g), 2), flush=True)
                q = q * (1 + (g - 1) * (1 - bare))[:, None]
                if "tone" in sp:
                    q = sp["tone"](q, bare)
                L = lum(q)
                h = barbs(b, 0.00030, 0.006)
                q = q * (1 + 0.07 * h * (1 - bare))[:, None]
                f = detail(b, on, L[on], 1.1)
                n2 = noise(b.P, 0.0007, 22, 2)
                ro = (0.62 + 0.05 * h) * (1 - bare) + bare * (0.33 + 0.16 * n2)
                hg = (1 - bare) * (0.045 * h + 0.10 * f) + bare * (0.03 * n2 + 0.04 * f)
                b.H = np.where((w > 0.5)[:, None], b.N, b.H)
                return srgb(mix(c, np.clip(q, 0.012, 0.8), w)), rough * (1 - w) + ro * w, height * (1 - w) + hg * w
            b.over = over
            return b
        SB.start = st
        try:
            old()
        finally:
            SB.start = begin
    PREP[name], PAINT[name] = prep, paint
    OPT[name].update(voxel=0.0011, smooth=4, tris=60000)


noblue = lambda q, bare: np.stack([q[:, 0], np.minimum(q[:, 1], q[:, 0] * 1.10), np.minimum(q[:, 2], q[:, 0] * 1.00)], 1)  # noqa: E731  the sea's light under the drake's throat
DRAKE = dict(white=0.70, pct=85, even=(30, 0.45, 0.62), lift=2.2, tone=noblue, fade=2.0)
crowned("eider_male_standing", (15.0, -2.0, 23.0), (0.12, 0, 1), 6, "eider_male", (24.6, -1.0, 30.6), 6, 6, DRAKE, eye_r=0.55, dent=0.07)
crowned("eider_male_swimming", (15.6, -2.0, 13.6), (0.12, 0, 1), 6, "eider_male", (25.0, -1.4, 20.8), 8, -8, DRAKE, eye_r=0.55, dent=0.07)
crowned("guillemot_standing", (8.6, 0.6, 30.6), (0.22, 0, 1), 6, "guillemot", (15.0, -0.8, 37.4), 4, -16, dict(white=0.075, pct=85, even=(40, 0.25, None), fade=3.0), eye_r=0.45, dent=0.06)
