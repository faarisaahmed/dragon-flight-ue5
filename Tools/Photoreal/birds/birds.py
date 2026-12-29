"""The sea birds, the raven and the eagle: one builder for flying birds and one for birds that stand, sit or swim, fed by species.py.

All species are described once, flying flat (cm, +X to the bill, origin in the body); a standing bird is the same body bent along its spine.

    python3 birds.py fly kittiwake | stand kittiwake standing | ...      -> Data/Photoreal/_cache/birds/<name>*.npz + textures
"""
import os
import sys

import cv2
import numpy as np

import avian as A
import flight as W
import parts as B
import plume as F
import scans
from avian import smooth, unit, fbm, TAU

CM = 0.01
np.seterr(all="ignore")
ark = np.array


# ------------------------------------------------------------------------------------------------------------------- feather bank

class Maker:
    """Feather images for one species."""

    def __init__(self, rng, big=620, small=360):
        self.K, self.rng, self.big, self.small = A.Bank(), rng, big, small
        self.K.vane = {}
        self.vx = F.grid()

    def plain(self, name, col, asp=0.6, n=5, soft=0.5, H=None, root=None, fringe=None, mark=None, rough=0.78, prof="contour", vary=0.03, shaft=None, sheen=0.0):
        """soft 0: a firm covert with zipped vanes; 1: loose fluff. fringe: (colour, width). mark(rng, v, x) -> (mask, colour) list."""
        v, x = self.vx
        r = self.rng
        col = ark(col, float)
        for i in range(n):
            c = np.clip(col * r.uniform(1 - vary, 1 + vary) + r.normal(0, vary * 0.08, 3), 0.01, 0.985)
            m = F.flat(c, root=(c * 0.86 if root is None else ark(root, float)))
            if mark:
                for k, mc in mark(r, v, x):
                    m = F.mark(m, ark(mc, float) * r.uniform(0.92, 1.08), k)
            if fringe:
                e = smooth(1 - fringe[1] * 1.6, 1 - fringe[1] * 0.4, v + 0.16 * x ** 2 * smooth(0.35, 0.8, v))
                m = F.mark(m, ark(fringe[0], float), e)
            p = F.width_profile("lanceolate") if prof == "lan" or (prof == "mix" and i % 2) else F.width_profile("contour", round=2.6 + 1.0 * (1 - soft))
            im = F.feather(H or self.small, asp, p * asp * 0.47, p * asp * 0.47, m, barbs=100 - 55 * soft, slope=1.0, tsep=0.82 - 0.75 * soft, ragged=0.06 + 0.5 * soft, down=0.15 + 0.3 * soft,
                           shaft_w=0.005, shaft_c=(c * 0.9 if shaft is None else ark(shaft, float)), shaft_mix=0.6, splits=0.05 * (1 - soft), tone=0.05, wave=0.03 + 0.09 * soft,
                           seed=int(r.integers(1e6)))
            self.K.add(name, im, rough)

    def flight(self, name, s, shaft, H, recolour=None, barbs=220, rough=0.62, scale=1.0, wide=1.0, shaft_c=None, ragged=0.03, splits=0.10, sharpen=0.0):
        """A real wing or tail feather: outline, length and colour from the scan s; recolour(rgb, v, x) -> rgb."""
        L = s["vane_cm"] * scale
        w = np.convolve(np.pad(s["width"], 9, mode="edge"), np.ones(19) / 19, "valid") / s["vane_cm"] * wide
        w[0] = w[1]
        a = w.max() * 1.06
        c = s["colour"].astype(np.float32)
        n, m = c.shape[:2]
        V, X = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, m), indexing="ij")
        c = np.clip(recolour(c, V, X) if recolour else c, 0.01, 0.985).astype(np.float32)
        cx = (shaft * w.max() + 0.03 * w.max()) / a
        sc = ark(shaft_c, float) if shaft_c is not None else np.median(c[n // 3: 2 * n // 3].reshape(-1, 3), 0) * 0.75
        im = F.feather(H, a, w * shaft, w * (1 - shaft), c, barbs=barbs, cx=cx, slope=0.72, tsep=0.94, ragged=ragged, down=0.08, shaft_w=0.0060, shaft_c=sc, shaft_mix=0.85, splits=splits,
                       tone=0.05, jit=0.004, seed=int(self.rng.integers(1e6)))
        self.K.add(name, im, rough, cx)
        self.K.vane[name] = (L * CM, a * L * CM)

    def wing(self, prim, sec, tail, nt=6, rp=None, rs=None, rt=None, kp=1.0, ks=1.0, kt=1.0, tail_from=0, **k):
        g = lambda n: [s for s in scans.get(n) if s["width"].max() > 1]  # noqa: E731
        P, S, T = g(prim), g(sec), g(tail)[tail_from:]
        for i, s in enumerate(P[:10]):
            self.flight(f"p{10 - i}", s, 0.17 + 0.022 * i, self.big, (lambda c, v, x, i=i: rp(c, v, x, 10 - i)) if rp else None, scale=kp, **k)
        for i, s in enumerate(S[:9]):
            self.flight(f"s{i + 1}", s, 0.34 + 0.01 * i, self.big * 3 // 4, (lambda c, v, x, i=i: rs(c, v, x, i + 1)) if rs else None, scale=ks, barbs=170, **k)
        for i in range(nt):                                    # r_nt (outer) first in the scans
            s = T[min(int(i * len(T) / nt), len(T) - 1)]
            self.flight(f"r{nt - i}", s, 0.22 + 0.26 * i / max(1, nt - 1), self.big * 5 // 6, (lambda c, v, x, i=i: rt(c, v, x, nt - i)) if rt else None, scale=kt, **k)
        self.nt = nt


# ----------------------------------------------------------------------------------------------------------------------- the flying bird

def cmst(st):
    return [(ark(a, float) * CM, ark(b, float) * CM, w * CM, *(r if r else (0.5, 2.1, 2.1))) for a, b, w, *r in st]


def nose(st):
    """Two more stations that close the face inside the bill, so that no cut edge shows."""
    a, b, w, *r = st[-1]
    a, b = ark(a, float), ark(b, float)
    m, h = (a + b) / 2, (a - b) / 2
    H = np.hypot(*h)
    f = ark([h[1], -h[0]]) / H                                 # forward
    out = list(st)
    for d, k in ((0.35, 0.72), (0.62, 0.30)):
        out.append((tuple(m + f * d * H + h * k), tuple(m + f * d * H - h * k), w * k, *r))
    return out


def undercoat(C, rect, K, kind, dark=0.86):
    """The colour under the feathers: the mean of the feathers that grow there. kind: (n, m) names, s along x."""
    mean = {}
    for k in np.unique(kind.astype(str)):
        im = K.im[K.idx[k][0]]
        w = im[im.shape[0] // 6: im.shape[0] // 2, :, 3:4]
        mean[k] = (im[im.shape[0] // 6: im.shape[0] // 2, :, :3] * w).sum((0, 1)) / w.sum()
    x, y, w, h = rect
    m = ark([[mean[k] for k in row] for row in kind.astype(str)], np.float32).transpose(1, 0, 2)
    C.rgb[y:y + h, x:x + w] = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR) * dark


def undercoat_body(C, rect, sk, sp, K, flat, c, r, R, rng):
    S_, Q_ = np.meshgrid(np.linspace(0, 1, 420), np.linspace(-np.pi, np.pi, 150), indexing="ij")
    p = sk.at(S_, Q_).reshape(-1, 3)
    p[:, 1] = np.abs(p[:, 1])
    rel = (p - c) / r
    X = np.interp(S_.ravel(), *flat) / CM
    k = sp["kinds"](X, np.abs(Q_).ravel(), rng.random(len(p)), np.linalg.norm(rel, axis=1), rel @ R)
    undercoat(C, rect, K, ark(k).reshape(S_.shape))


def eye_socket(eye, y, r, d=(0.30, 0.16, 0.05, 0.10)):
    """Displacement in eye radii: socket, brow, ear coverts, lore."""
    def f(P, S, Q, sk):
        p = P.copy()
        p[..., 1] = np.abs(p[..., 1])
        c = ark([eye[0], y, eye[1]])
        e = -d[0] * r * A.bump(p, c, ark([1.2, 1.6, 1.0]) * r) + d[1] * r * A.bump(p, c + r * ark([0.2, 0.1, 1.45]), ark([2.0, 1.7, 0.6]) * r) \
            + d[2] * r * A.bump(p, c + r * ark([-1.8, 0, -1.6]), ark([1.8, 2.2, 1.7]) * r) - d[3] * r * A.bump(p, c + r * ark([1.8, -0.6, -0.4]), ark([1.0, 1.6, 0.9]) * r)
        return sk.N * e[..., None]
    return f


def eyes(pt, sh, sp, eye, y, r, bone=None, k=1.0):
    e = sp["eye"]
    er, lr = sh.put(int(176 * k), int(176 * k)), sh.put(int(360 * k), int(96 * k))
    ax0 = e.get("axis", (0.30, 0.945, 0.0))
    for sg in (1, -1):
        ax = ark([ax0[0], sg * ax0[1], ax0[2]])
        c = ark([eye[0], sg * y, eye[1]]) - unit(ax) * r * e.get("deep", 0.70)
        A.eye(pt, c, ax, r, er, e["iris"], pupil=e.get("pupil", 0.5), bone=bone)
        A.lids(pt, c, ax, r, lr, e["rim"], e["skin"], *e.get("open", (56, 44, 48)), tilt=-0.08 * sg, bone=bone, reach=e.get("reach", 1.28), sink=e.get("sink", 0.5), rim_share=e.get("share", 0.12),
               rimw=e.get("rimw", 0.0004) * r / 0.0084)


def body_tract(sp, B_, rng, tract, eye, yE, r, s0=0.08):
    """The contour feathers of body, neck and head, tail end first."""
    x_ = lambda s: B_.at(np.atleast_1d(s), np.zeros(np.size(s)))[:, 0]  # noqa: E731
    sx = ark(sp["space"], float)
    if sp.get("flatx") is not None:                            # a bent bird: the body coordinate, not the world's x
        fx = sp["flatx"]
        x_ = lambda s: np.interp(np.atleast_1d(s), fx[0], fx[1])  # noqa: E731
    space = lambda s: np.interp(x_(s)[0] / CM, sx[:, 0], sx[:, 1]) * 1e-3  # noqa: E731
    s, q = A.lattice(B_, space, s0, 1.012, seed=2)
    p = (sp.get("ref") or B_).at(s, q)
    X = np.concatenate([x_(a) for a in s]) / CM
    pe = np.stack([p[:, 0], np.abs(p[:, 1]), p[:, 2]], 1)
    head = ark([eye[0], yE, eye[1]])
    de = np.linalg.norm(pe - head, axis=1) / r
    ok = de > sp.get("lidgap", 0.92)
    for f, _ in sp.get("bare", []):
        ok &= ~((f((pe - head) / r, pe) > 0.5) & (X > sp["headx"]))
    s, q, p, X, pe, de = (z[ok] for z in (s, q, p, X, pe, de))
    n = len(s)
    u = rng.random(n)
    kind = sp["kinds"](X, np.abs(q), u, de, (pe - head) / r)
    sz = ark([space(a) for a in s])
    ln = sz * np.interp(X, sx[:, 0], sx[:, 2])
    asp = ark([sp["K"].asp[sp["K"].idx[k][0]] for k in kind])
    soft = np.isin(kind, sp.get("soft", ()))
    ln = ln * np.where(soft, 1.2, 1.0)
    wd = ln * asp * np.where(soft, 1.3, 1.08)
    hx = sp["headx"]
    rr = (pe - head) / r @ sp.get("headR", np.eye(3))
    ang = 0.5 * np.exp(-((de - 1.2) / 1.1) ** 2) * np.sign(rr[:, 2]) * np.sign(-q) * smooth(0.3, -0.4, rr[:, 0])
    base = sp.get("lift", 1.0) * sz * 0.13
    lift = np.where(X > hx, base * 1.2, base) * (rng.random(n) < np.where(X > hx, 0.30, 0.36))
    lift = np.where(de < 1.7, 0, lift) * np.where(soft, 0.55, 1.0)
    tint = sp["tint"](X, np.abs(q), de, (pe - head) / r, u) if sp.get("tint") else np.ones((n, 3))
    tract(B_, s, q, kind, ln, wd, ang, rise=np.where(soft, 0.10, np.clip(ln * 11, 0.08, 0.38)) * sp.get("relief", 1.0), lift=lift, tint=tint)
    return n


def fly(sp, out, size=None):
    sp = dict(sp, lift=sp.get("lift", 1.0) * (0.0 if sp.get("graft") else 0.40))             # in the air the plumage lies sleek
    rng = np.random.default_rng(sp.get("seed", 5))
    mk = Maker(rng)
    sp["bank"](mk)
    K = sp["K"] = mk.K
    f = dict(sp["fly"])
    f["stations"] = cmst(nose(f["stations"]))
    a_ = [list(q) for q in f["arm"]]
    a_[0][2] *= 0.72
    a_[1][2] *= 0.88
    f["arm"] = a_
    fl = W.Flyer(f, K, rng)
    ex, ez, r = sp["eye"]["at"][0] * CM, sp["eye"]["at"][1] * CM, sp["eye"]["r"] * CM
    k0 = A.Skin(A.body_table(f["stations"]))
    sE, qE = A.find(k0, ex, ez, 1, 0.75)
    yE = k0.at(sE, qE)[0, 1]
    disp = [eye_socket((ex, ez), yE, r, sp["eye"].get("dent", (0.30, 0.16, 0.05, 0.10)))] + sp.get("disp", [])
    base = ark(sp["skin"])
    BO = fl.body((0, 0, 4096, 1400), base * 0.9, disp)
    ss = np.linspace(0, 1, BO.ns)
    undercoat_body(fl.C, (0, 0, 4096, 1400), BO, sp, K, (ss, BO.at(ss, 0 * ss)[:, 0]), ark([ex, yE, ez]), r, np.eye(3), rng)
    socket(fl.C, BO, (0, 0, 4096, 1400), ark([ex, yE, ez]), r, ark(sp["eye"]["skin"], float), sp.get("bare"))
    n = body_tract(sp, BO, rng, fl.tract, (ex, ez), yE, r)
    fl.arms([(0, 1406, 2045, 700), (2051, 1406, 2045, 700)], base * 0.9)
    g = f["arm_cov"]                                           # spacing root..tip (mm), lengths at chord 0, .35, .8 (cm)
    ak = lambda ay, c, up: sp["arm_kind"](ay / f["zline"][-1][0], c, up, rng.random(len(ay)))  # noqa: E731
    for sd, sk in fl.arm.items():
        S_, Q_ = np.meshgrid(np.linspace(0, 1, 160), np.linspace(-np.pi, np.pi, 90), indexing="ij")
        ay = np.abs(sk.at(S_, Q_)[..., 1]).ravel()
        undercoat(fl.C, sk.rect, K, ark(ak(ay, (0.5 - 0.5 * np.sin(Q_)).ravel(), (np.cos(Q_) > 0).ravel())).reshape(S_.shape))
    fl.arm_coverts(lambda s: np.interp(s, [0, 0.6, 1], ark(g[0]) * 1e-3), ak, lambda ay, c, up: np.interp(c, [0, 0.35, 0.8], ark(g[1]) * CM), g[2], rise=0.22, lift=lambda ay, c, up: np.where(up, 0.045, 0.0) * g[1][0] * CM)
    b = f["stations"]
    x0, x1, xh = b[0][0][0], b[-1][0][0], sp["headx"] * CM
    sh_ = (xh - x0) / (x1 - x0)
    fl.finish(np.concatenate([np.linspace(0.10, sh_, 42), np.linspace(sh_, 1.0, 42)[1:]]), body_strength=0.75)
    g = sp.get("graft")
    if g:
        import graft
        dn = graft.Donor(g["donor"])
        graft.skin(fl, BO, dn, g["line"], g["xs"], g.get("share"), g.get("phimap"), fade=g.get("fade"), chin=g.get("chin"))
    sh = A.Shelf(0, 2112, 4096, 1984)
    pt = fl.pt
    if not g:                                                   # (a grafted head brings its own)
        eyes(pt, sh, sp, (ex, ez), yE, r, bone="head")
        sp["bill"](pt, sh, "head")
    if sp.get("fly_feet"):
        sp["fly_feet"](pt, sh)
    fln = [n for n in K.idx if n[0] in "psr" and n[1:].isdigit()]
    size_ = lambda n: (660 if n[0] == "p" else 480) if n in fln else sp["cell"](n)  # noqa: E731
    tr = lambda n: sp.get("trans", 0.7) if n in fln else 0.45 if n in sp["thin"] else 0.0  # noqa: E731
    me = lambda n: K.vane[n][0] if n in fln else sp.get("metres", {}).get(n, sp["scale"] * 0.03)  # noqa: E731
    print("atlas used to", A.atlas(fl.C, K, sh, size_, me, tr), flush=True)
    fl.meshes()
    arm = ark(f["arm"], float)
    te = lambda ay: np.interp(ay, arm[:, 0], arm[:, 1] - arm[:, 2])  # noqa: E731
    le = lambda ay: np.interp(ay, arm[:, 0], arm[:, 1])  # noqa: E731
    wr, k = f["wrist_y"], f["k"]                               # k: size of the coverts against the falcon's
    c = sp["wing_cards"]                                       # kinds of the covert rows
    y0, y1 = f["prim_y"]
    root_y = f["zline"][1][0] * f.get("root_share", 0.35)
    for sd in (1, -1):
        prim = [f"p{i}" for i in range(1, 11)]
        py = np.linspace(y0, y1, 10) + 0.004 * k * np.sin(np.linspace(0, np.pi, 10))
        fl.row(sd, prim, 0, 1, lambda a: te(a) + 0.020 * k - 0.10 * (a - y0), spread=py, stack=0.0007 * k, roll=0.055, nv=10, bend_prim=True, arch=0.004, sweep=f.get("sweep", 0.03), jit=0.012, dz=0.0005)
        ns, nS = f["nsec"], sum(q[0] == "s" and q[1:].isdigit() for q in K.idx)
        fl.row(sd, [f"s{min(1 + int(i * nS / ns), nS)}" for i in range(ns)], 1, 0, lambda a: te(a) + 0.030 * k, spread=np.linspace(wr - 0.002, root_y, ns), stack=0.0005 * k, roll=0.055, nv=6, width=f.get("sec_w", 1.25),
               droop=0.010 * k, arch=0.004 * k, jit=0.018, dz=0.0008)
        npc, ngc = 9, max(12, int(ns * 0.9))
        pspan = np.linspace(y0 - 0.002, y1 - 0.012 * k, npc)
        gspan = np.linspace(wr, root_y * 0.9, ngc)
        s_ = (wr - root_y) / 0.23 / k * 14 / ngc                # wider feathers where the rows are thin
        fl.row(sd, [c["pc"]] * npc, 0, 1, lambda a: te(a) + 0.030 * k - 0.05 * (a - y0), spread=pspan, length=np.linspace(0.080, 0.090, npc) * k, width=0.70, dz=0.0052 * k, droop=0.0025 * k, stack=0.0003 * k, roll=0.05, nv=4)
        fl.row(sd, [c["gc"]] * ngc, 1, 0, lambda a: te(a) + 0.038 * k, spread=gspan, length=0.074 * k, width=0.95 * max(1, s_), dz=0.0075 * k, droop=0.006 * k, stack=0.0003 * k, roll=0.05, nv=4)
        fl.row(sd, [c["mc"]] * (ngc + 2), 1, 0, lambda a: te(a) + 0.046 * k, spread=np.linspace(wr, root_y * 0.9, ngc + 2), length=0.048 * k, width=1.15 * max(1, s_), dz=0.0098 * k, droop=0.0035 * k, stack=0.0003 * k, roll=0.05, nv=4)
        fl.row(sd, [c["al"]] * 3, 0, 1, lambda a: le(a) - 0.010 * k, spread=ark([0.002, 0.008, 0.014]) * k + wr, length=ark([0.062, 0.072, 0.082]) * k, width=0.55 if c["al"][0] != "p" else 0.95, dz=0.0058 * k, stack=0.0009 * k,
               roll=0.05, dbeta=22, nv=4)
        fl.row(sd, [c["upc"]] * npc, 0, 1, lambda a: te(a) + 0.028 * k - 0.05 * (a - y0), spread=pspan, length=0.078 * k, width=0.85, dz=-0.0036 * k, stack=-0.0002 * k, roll=0.04, nv=4)
        fl.row(sd, [c["ugc"]] * ngc, 1, 0, lambda a: te(a) + 0.034 * k, spread=gspan, length=0.066 * k, width=1.05 * max(1, s_), dz=-0.0050 * k, droop=0.001 * k, stack=-0.0002 * k, roll=0.04, nv=4)
        fl.row(sd, [c["umc"]] * (ngc + 2), 1, 0, lambda a: te(a) + 0.040 * k, spread=np.linspace(wr, root_y * 0.9, ngc + 2), length=0.040 * k, width=1.25 * max(1, s_), dz=-0.0068 * k, stack=-0.0002 * k, roll=0.04, nv=4)
    t = f["tail"]
    fl.tail([f"r{i}" for i in range(1, mk.nt + 1)], t[3], t[0], t[1] * CM, t[2] * CM, nv=7, shorter=t[4] if len(t) > 4 else None)
    fl.C.save(out, trans=True, size=size)
    fl.mb.save_lods(out, [sp["id"] + "_plumage"], [out], dict(rig=sp["rig"]))
    fl.mb.lod(3, 4, 2, 0.0, 0.004).save(out + "_flock.npz", [sp["id"] + "_plumage"], [out])
    if g:
        graft.later(g["donor"], BO, fl.C, f["X"], out, dict(g["head"], plum=sp["id"]))
    print("contour", n, "tris", fl.mb.tris(), flush=True)
    return fl


def socket(C, sk, rect, c, r, col, bare=None):
    """Bare skin painted round the eye, under the feathers' edge."""
    x, y, w, h = rect
    S_, Q_ = np.meshgrid(np.linspace(0, 1, 2048), np.linspace(-np.pi, np.pi, 832))
    p = sk.at(S_, Q_)
    p[..., 1] = np.abs(p[..., 1])
    k = cv2.resize(smooth(1.5, 1.1, np.linalg.norm(p - c, axis=-1) / r).astype(np.float32), (w, h))[..., None]
    C.rgb[y:y + h, x:x + w] = C.rgb[y:y + h, x:x + w] * (1 - k) + col * k
    for f, cb in bare or []:
        m = np.where(S_ > 0.6, f((p - c) / r, p), 0).astype(np.float32)
        k = cv2.resize(m, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)[..., None]
        C.rgb[y:y + h, x:x + w] = C.rgb[y:y + h, x:x + w] * (1 - k) + ark(cb, float) * k
        C.rou[y:y + h, x:x + w] = C.rou[y:y + h, x:x + w] * (1 - k[..., 0]) + 0.5 * k[..., 0]


def rig(name, shoulder, elbow, wrist, prim, tip, x):
    """x: pelvis, chest, neck, head, bill end, tail_01, tail_02, tail end (cm); wing joints (x, y, z) in metres."""
    m = lambda a, z=0.0: (a * CM, 0, z)  # noqa: E731
    pe, ch, ne, he, bi, t1, t2, te = x
    k = abs(pe) / 8.5
    return W.rig_spec(name + "_rig", [
        ("root", (0, 0, 0), (0.06 * k, 0, 0), None), ("pelvis", m(pe), m(ch, 0.002), "root"), ("chest", m(ch, 0.002), m(ne, 0.008), "pelvis"), ("neck", m(ne, 0.008), m(he, 0.015), "chest"),
        ("head", m(he, 0.015), m(bi, 0.012), "neck"), ("tail_01", m(t1, 0.004), m(t2, 0.004), "pelvis"), ("tail_02", m(t2, 0.004), m(te, 0.002), "tail_01")], [
        ("humerus", shoulder, elbow, "chest"), ("forearm", elbow, wrist, "humerus"), ("hand", wrist, prim, "forearm"), ("primaries", prim, tip, "hand"),
        ("thigh", (-0.03 * k, 0.03 * k, -0.028 * k), (-0.062 * k, 0.032 * k, -0.045 * k), "pelvis"), ("foot", (-0.062 * k, 0.032 * k, -0.045 * k), (-0.115 * k, 0.024 * k, -0.045 * k), "thigh")])


# ------------------------------------------------------------------------------------------------------- the same bird on its feet, on the nest, on the sea

class Pose:
    """The flat bird bent along its spine: pitch (deg) against x, optional stretch of the neck; M maps the flat side view to the world's."""

    def __init__(self, stations, pitch, stretch=None, fat=None):
        d, v = ark([a[0] for a in stations], float), ark([a[1] for a in stations], float)
        self.x = np.linspace(-80, 60, 2801)
        mx = (d[:, 0] + v[:, 0]) / 2
        self.zm = np.interp(self.x, mx, (d[:, 1] + v[:, 1]) / 2)
        p = ark(pitch, float)
        self.th = np.radians(np.interp(self.x, p[:, 0], p[:, 1]))
        self.th = np.convolve(np.pad(self.th, 30, mode="edge"), np.hanning(63)[1:-1] / np.hanning(63).sum(), "valid")
        st = np.interp(self.x, *ark(stretch, float).T) if stretch else 1.0
        dx = np.gradient(self.x) * st
        self.C = np.stack([np.cumsum(np.cos(self.th) * dx), np.cumsum(np.sin(self.th) * dx)], 1)
        self.C -= self.C[np.abs(self.x).argmin()] - [0, self.zm[np.abs(self.x).argmin()]]
        self.T = np.zeros(2)

    def M(self, p):
        p = np.atleast_2d(ark(p, float))
        th, zm = np.interp(p[:, 0], self.x, self.th), np.interp(p[:, 0], self.x, self.zm)
        c = np.stack([np.interp(p[:, 0], self.x, self.C[:, k]) for k in (0, 1)], 1)
        h = p[:, 1] - zm
        return c + np.stack([-np.sin(th) * h, np.cos(th) * h], 1) + self.T

    def pitch(self, x):
        return np.interp(x, self.x, self.th)

    def flat_of(self, c):
        """Flat x of world centre points (k, 2) in cm."""
        from scipy.spatial import cKDTree
        g = (self.x > -60) & (self.x < 55)
        return self.x[g][cKDTree(self.C[g] + self.T).query(c)[1]]


def turn(P, w, piv, yaw, tilt=0.0):
    """Rotate points about the vertical (and nod) through piv, by a share w."""
    a, t = np.radians(yaw) * w, np.radians(tilt) * w
    q = P - piv
    c, s = np.cos(a), np.sin(a)
    x, y, z = q[..., 0], q[..., 1], q[..., 2]
    x, z = x * np.cos(t) - z * np.sin(t), x * np.sin(t) + z * np.cos(t)
    return np.stack([x * c - y * s, x * s + y * c, z], -1) + piv


def stand(sp, mode, out, size=None):
    rng = np.random.default_rng(sp.get("seed", 5) + 1)
    mk = Maker(rng)
    sp["bank"](mk)
    K = sp["K"] = mk.K
    st = dict(sp["stand"], **sp["modes"][mode])
    raw = sp["fly"]["stations"]
    if st.get("fat"):
        f = ark(st["fat"], float)                              # x, belly scale, width scale
        raw = [((a[0], a[1]), (b[0], b[1] * np.interp(b[0], f[:, 0], f[:, 1])), w * np.interp(b[0], f[:, 0], f[:, 2]), *r) for a, b, w, *r in raw]
    raw = nose(raw)
    ps = Pose(raw, st["pitch"], st.get("stretch"))
    lg = st.get("leg")
    raw_w = [(ps.M(a)[0], ps.M(b)[0], w, *r) for a, b, w, *r in raw]
    if lg:
        hip = ps.M([(lg["x"], np.interp(lg["x"], [b[0] for _, b, *_ in raw], [b[1] for _, b, *_ in raw]))])[0]
        ps.T = ark([-lg.get("lean", 0.0) - hip[0], lg["h"] - hip[1]])
    else:
        z = min(b[1] for _, b, *_ in raw_w)
        ps.T = ark([0, -z - st.get("sink", 0.0)])
    M = ps.M
    stw = cmst([(M(a)[0], M(b)[0], w, *r) for a, b, w, *r in raw])
    e = sp["eye"]
    ec = M([e["at"]])[0] * CM
    r = e["r"] * CM
    th = ps.pitch(e["at"][0])
    Ry = ark([[np.cos(th), 0, -np.sin(th)], [0, 1, 0], [np.sin(th), 0, np.cos(th)]])
    k0 = A.Skin(A.body_table(stw))
    sE, qE = A.find(k0, ec[0], ec[1], 1, 0.7)
    yE = k0.at(sE, qE)[0, 1]
    eye3 = ark([ec[0], yE, ec[1]])
    dent0 = eye_socket((e["at"][0] * CM, e["at"][1] * CM), yE, r, e.get("dent", (0.30, 0.16, 0.05, 0.10)))
    flat_eye = ark([e["at"][0] * CM, 0, e["at"][1] * CM])
    unpose = lambda P: (P - ark([ec[0], 0, ec[1]])) @ Ry + flat_eye  # noqa: E731

    def dent(P, S, Q, sk):
        sf = type("o", (), dict(N=np.ones_like(P)))
        return sk.N * dent0(unpose(P), S, Q, sf)[..., :1]
    # --- the folded wing's outline
    w = st["wing"]
    low = M(w["low"])
    from gyr import wing_field
    sd = {}

    def fold(P, S, Q, sk):
        o = 0
        for side in (1, -1):
            f, t, _ = wing_field(sk, low, w["bulge"], edge=0.0022 * w.get("k", 1), front=0.030 * w.get("k", 1), side=side)
            sd[side] = f
            o = np.maximum(o, t)
        fx = ps.flat_of(ark([P[..., 0].ravel(), P[..., 2].ravel()]).T / CM).reshape(P.shape[:2])
        o = o * smooth(w["end"], w["end"] + 0.25 * (w["wrist"][0] - w["end"]), fx)
        lw = np.hypot(*(ark(w["tip"], float) - w["wrist"]))      # over the back the shoulders grow out of the neck without a step
        xf = max(a[0] for a in w["low"])
        o = o * (1 - smooth(1.45, 0.55, np.abs(Q)) * (1 - smooth(xf, xf - 0.30 * lw, fx)))
        return sk.N * np.asarray(o)[..., None]
    P1 = A.body_table(stw, disp=[dent, fold])
    C = A.Canvas(4096)
    rect = C.rect(0, 0, 4096, 1664)
    ref = A.Skin(P1)                                           # head still straight: for all the geography
    mid = (P1[:, P1.shape[1] // 2] + P1[:, 0]) / 2
    flat = ps.flat_of(mid[:, [0, 2]] / CM)
    flat = np.maximum.accumulate(flat)
    ss = np.linspace(0, 1, len(P1))
    yaw, nod = st.get("yaw", 0.0), st.get("nod", 0.0)
    nx = st.get("neck", (sp["headx"] - 4, sp["headx"] + 1))
    ws = smooth(nx[0], nx[1], flat)[:, None]
    piv = ark([*(M([(np.mean(nx), 0.5)])[0] * CM)])
    piv = ark([piv[0], 0, piv[1]])
    P2 = turn(P1, ws, piv, yaw, nod)
    body = A.Skin(P2, rect)
    base = ark(sp["skin"], float)
    C.rgb[:1664], C.alp[:1664] = base * 0.9, 1
    x, y, ww, hh = rect
    undercoat_body(C, rect, ref, sp, K, (ss, flat * CM), eye3, r, Ry, rng)
    socket_ref = [(lambda rel, p, f=f: f(rel @ Ry, p), c) for f, c in sp.get("bare", [])]
    socket(C, ref, rect, eye3, r, ark(e["skin"], float), socket_ref)
    mb = A.Mesh()
    cards = []

    def field(T, s, q):
        from scipy.ndimage import map_coordinates
        return map_coordinates(T, [np.clip(s, 0, 1) * (body.ns - 1), ((q + np.pi) / TAU % 1) * (body.nphi - 1)], order=1)
    inw = lambda s, q: np.maximum(field(sd[1], s, q), field(sd[-1], s, q))  # noqa: E731

    def tract(sk, s, q, kind, L, Wd, ang=0.0, bend=0.0, rise=0.2, lift=0.0, tint=1.0, nv=5, wob=0.07, wrap=True):
        n = len(s)
        if n == 0:
            return
        ids = ark([K.pick(k, rng)[0] for k in np.broadcast_to(kind, (n,))])
        L, Wd = np.broadcast_to(L, (n,)) * rng.normal(1, 0.06, n), np.broadcast_to(Wd, (n,)) * rng.normal(1, 0.05, n)
        G = sk.walk(s, q, np.broadcast_to(ang, (n,)) + rng.normal(0, wob, n), L, Wd, nv=nv, nu=3, bend=np.broadcast_to(bend, (n,)) + rng.normal(0, 0.09, n))
        t = np.broadcast_to(ark(tint, float), (n, 3)) * rng.normal(1, 0.012, (n, 1))
        C.splat(sk.rect, sk.px(G), K, ids, wrap=True, rise=rise, tint=t)
        li = np.broadcast_to(lift, (n,))
        k = li > 0
        if k.any():
            cards.append((sk, G[k][:, ::2], ids[k], li[k] * rng.uniform(0.7, 1.3, k.sum()), Wd[k]))

    def contour(sk, s, q, *a, **k):
        ok = (inw(s, q) < 0.0030 * w.get("k", 1)) | (np.interp(s, ss, flat) < w["end"])
        g = lambda z: z[ok] if isinstance(z, np.ndarray) and len(z) == len(s) and z.ndim else z  # noqa: E731
        tract(sk, s[ok], q[ok], *[g(ark(z) if not np.isscalar(z) else z) for z in a], **{n: g(ark(z) if not np.isscalar(z) else z) for n, z in k.items()})
    sp2 = dict(sp, flatx=(ss, flat * CM), kinds=lambda X, aq, u, de, rel: sp["kinds"](X, aq, u, de, rel @ Ry), ref=ref)
    if sp.get("tint"):
        sp2["tint"] = lambda X, aq, de, rel, u: sp["tint"](X, aq, de, rel @ Ry, u)
    sp2["bare"] = socket_ref
    sp2["headR"] = Ry
    n0 = body_tract(sp2, body, rng, contour, (ec[0], ec[1]), yE, r, s0=0.06)
    # --- coverts of the shut wing, then scapulars and mantle over them
    S_, Q_ = np.meshgrid(np.linspace(0, 1, 840), np.linspace(-np.pi, np.pi, 420), indexing="ij")
    un = A.Canvas(256)                                         # under the wing lies the wing's own colour, not the flank's
    tt = (w["wrist"][0] - np.interp(S_.ravel(), ss, flat)) / np.hypot(*(ark(w["tip"], float) - w["wrist"]))
    undercoat(un, (0, 0, 256, 256), K, ark(w["cov_kind"](tt, np.abs(Q_).ravel(), np.ones(tt.size), rng.random(tt.size))).reshape(S_.shape))
    m_ = ((inw(S_.ravel(), Q_.ravel()) > 0.0030 * w.get("k", 1)) & (np.interp(S_.ravel(), ss, flat) > w["end"])).reshape(S_.shape).astype(np.float32).T
    m_ = cv2.resize(m_, (ww, hh))[..., None]
    C.rgb[:hh, :ww] = C.rgb[:hh, :ww] * (1 - m_) + cv2.resize(un.rgb[:256, :256], (ww, hh)) * m_
    ax = unit(M([w["tip"]])[0] - M([w["wrist"]])[0])
    ax3 = ark([ax[0], 0, ax[1]])
    Lw = np.hypot(*(ark(w["tip"], float) - w["wrist"]))

    def along(s, q):
        e1, e2 = body.frame(s, q)
        return np.arctan2(e2 @ ax3, e1 @ ax3)
    for seed, tab, sel in ((3, w["cov"], lambda aq, t: aq > 0.42), (4, w["scap"], lambda aq, t: aq < w.get("scap_edge", 0.95) + 0.12 * np.sin(t * 9))):
        tb = ark([a[:3] for a in tab], float)                  # t (share of the wing), spacing mm, length ratio
        s, q = A.lattice(body, lambda s: np.interp((w["wrist"][0] - np.interp(s, ss, flat)) / Lw, tb[:, 0], tb[:, 1]) * 1e-3, 0.05, 0.93, seed=seed, lateral=0.82, jitter=0.12)
        t = (w["wrist"][0] - np.interp(s, ss, flat)) / Lw
        d = inw(s, q)
        ok = (d > 0.0002) & sel(np.abs(q), t) & (np.interp(s, ss, flat) > w["end"]) & (t > tb[0, 0] - 0.20)
        s, q, t, d = s[ok], q[ok], t[ok], d[ok]
        o = np.argsort(-t)
        s, q, t, d = s[o], q[o], t[o], d[o]
        L = np.interp(t, tb[:, 0], tb[:, 1] * tb[:, 2]) * 1e-3
        kd = (w["cov_kind"] if seed == 3 else w["scap_kind"])(t, np.abs(q), d / (0.01 * w.get("k", 1)), rng.random(len(s)))
        asp = ark([K.asp[K.idx[k][0]] for k in kd])
        lift = np.where((rng.random(len(s)) < 0.55) & ((t > 0.10) | (np.abs(q) > 0.7)), 0.045 * L, 0)
        tract(body, s, q, kd, L, L * asp * 1.08, along(s, q) * np.minimum(1, np.abs(q) / 0.35), rise=np.clip(L * 9, 0.10, 0.45) * sp.get("relief", 1.0), lift=lift)
    # --- neck feathers over the front of the mantle
    if w.get("hackle"):
        a0, a1, kd = w["hackle"]
        s_ = lambda X: np.interp(X, flat, ss)  # noqa: E731
        sx = ark(sp["space"], float)
        spc = lambda s: np.interp(np.interp(s, ss, flat), sx[:, 0], sx[:, 1]) * 1e-3  # noqa: E731
        s, q = A.lattice(body, spc, float(s_(a0)), float(s_(a1)), seed=9)
        ok = np.abs(q) < 2.2
        s, q = s[ok], q[ok]
        L = ark([spc(a) for a in s]) * 3.0
        tract(body, s, q, kd, L, L * 0.6, rise=0.15 * sp.get("relief", 1.0), lift=np.where((rng.random(len(s)) < 0.4) & (np.abs(q) > 0.9), 0.05 * L, 0))
    body.finish(C, strength=0.75, ao=0.5, ao_r=9)
    # --- hard parts
    sh = A.Shelf(0, 1670, 4096, 2426)
    pt = A.Paint(mb, C, 0)
    R2 = lambda a, b: ark([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]) @ ark([[np.cos(b), 0, -np.sin(b)], [0, 1, 0], [np.sin(b), 0, np.cos(b)]])  # noqa: E731
    R = R2(np.radians(yaw), np.radians(nod))
    c0 = turn(ark([ec[0], 0, ec[1]]), 1.0, piv, yaw, nod)
    pt.xf = (R @ Ry, c0 - R @ Ry @ flat_eye)
    eyes(pt, sh, sp, (e["at"][0] * CM, e["at"][1] * CM), yE, r)
    sp["bill"](pt, sh, None)
    pt.xf = None
    if lg:
        legs(pt, sh, C, K, rng, lg, sp, mb, cards, ps, tract)
    if sp.get("extra"):
        sp["extra"](pt, sh, mode)
    fln = [n for n in K.idx if n[0] in "psr" and n[1:].isdigit()]
    size_ = lambda n: (660 if n[0] == "p" else 460) if n in fln else sp["cell"](n) * 1.1  # noqa: E731
    me = lambda n: K.vane[n][0] if n in fln else sp.get("metres", {}).get(n, sp["scale"] * 0.03)  # noqa: E731
    print("atlas used to", A.atlas(C, K, sh, lambda n: int(size_(n)), me), flush=True)
    # --- meshes
    sh_ = float(np.interp(sp["headx"], flat, ss))
    body.mesh(mb, 0, 0, 84, sgrid=np.concatenate([np.linspace(0.05, sh_, 60), np.linspace(sh_, 1.0, 44)[1:]]))
    for sk, G, ids, li, Wd in cards:
        P, N = A.card_points(sk, G, li, width=Wd, root=-0.0003)
        mb.cards(P, N, [K.cell[i] for i in ids], 0, fluff=True)
    guide = body
    for side in (1, -1):
        shut_wing(mb, K, guide, side, rng, sp, w, M, ps, Lw, mk)
    shut_tail(mb, K, sp, st, M, ps, rng, mk)
    C.save(out, size=size)
    mb.save_lods(out, [sp["id"] + "_plumage"], [out])
    print("contour", n0, "tris", mb.tris(), flush=True)
    return mb


def shut_wing(mb, K, sk, side, rng, sp, w, M, ps, Lw, mk):
    """Flight feathers of a folded wing. Places are given along (a) and across (n, up) the wing in shares of its length."""
    wr, tp = ark(w["wrist"], float), ark(w["tip"], float)
    u = unit(tp - wr)
    up = ark([-u[1], u[0]]) * (1 if u[0] < 0 else -1)
    up = up if up[1] > 0 else -up
    k_ = w.get("k", 1.0)
    pl = lambda a, n: wr + u * (np.asarray(a) * Lw)[..., None] + up * (np.asarray(n) * Lw)[..., None]  # noqa: E731

    def lay(names, tip, ln, h0, h1, wmul=1.0, nv=8, bow=0.0, lift=0.0010, rise=0.0, emerge=None):
        """tip: flat points; ln: lengths in metres (None: the scan's own); the root lies back along the wing."""
        n = len(names)
        ids = [K.pick(k, rng)[0] for k in names]
        ln = ark([K.vane[a][0] for a in names]) if ln is None else np.broadcast_to(ln, (n,)) * rng.normal(1, 0.03, n)
        tip = tip + rng.normal(0, 0.10 * k_, (n, 2))
        root = tip - u * (ln / CM)[:, None] + up * (rise * ln / CM)[:, None]
        a, b = A.find(sk, *(M(root).T * CM), side), A.find(sk, *(M(tip).T * CM), side)
        W_ = ln * ark([K.asp[i] for i in ids]) * wmul
        G = A.strip(sk, a, b, W_ * side, nv=nv, nu=3, cx=np.mean([K.cx[i] for i in ids]), bow=np.full(n, bow) * side)
        v = np.linspace(1, 0, nv)[None, :, None]
        xx = np.linspace(-1, 1, 3)[None, None]
        h = (np.broadcast_to(h0, (n,))[:, None, None] * (1 - v) + np.broadcast_to(h1, (n,))[:, None, None] * v) * 0.001 * k_ + lift * v ** 3 - np.abs(W_)[:, None, None] * 0.05 * xx ** 2
        h = np.broadcast_to(h, G.shape[:3])
        if emerge is not None:                                 # their bases lie inside the wing, under the greater coverts
            at_ = (((tip - wr) @ u)[:, None] - (1 - v[..., 0]) * (ln / CM)[:, None]) / Lw
            h = np.where(at_[..., None] < emerge, -0.004 * k_, h)
        P = sk.at(G[..., 0], G[..., 1], h)
        mb.cards(P, sk.normal(G[..., 0], G[..., 1]), [K.cell[i] for i in ids], 0)
    # primaries: free blades out over the tail
    L = ark([K.vane[f"p{i}"][0] for i in range(1, 11)]) / CM
    step = (L.max() - L) + (9 - np.arange(10)) * 0.55 * k_ * w.get("prim_gap", 1.0)
    step[9] = max(step[9], 0)
    tips = pl(1 - step / Lw, np.linspace(0.030, -0.012, 10))
    yt = np.interp(step / Lw, [0, 0.35, 0.6], ark(w["tip_y"]) * side)
    for i in range(10):
        nm = f"p{i + 1}"
        idx = K.idx[nm][0]
        rt = tips[i] - u * L[i] + up * np.interp(i, [0, 9], [0.02, 0.0]) * Lw
        a = A.find(sk, *(M([rt]).T * CM), side)
        root = sk.at(*a)[0] + sk.normal(*a)[0] * (-0.0055 - 0.0002 * i) * k_
        tw = M([tips[i]])[0] * CM
        tip = ark([tw[0], yt[i] * CM + rng.normal(0, 0.0006), tw[1]])
        phi = ps.pitch(tips[i][0])
        upv = ark([-np.sin(phi) * 0.62, side * w.get("face", 0.72), np.cos(phi) * 0.62])
        mid = root * 0.5 + tip * 0.5
        am = A.find(sk, mid[0], mid[2], side)
        out_ = max(0.0, (sk.at(*am)[0, 1] - mid[1]) * side)     # stand clear of the flank half way
        P, N = A.blade(root[None], tip[None], upv, K.vane[nm][1], nv=11, nu=3, cx=K.cx[idx], sweep=0.03, camber=0.05, roll=0.05, arch=(out_ + 0.001 * k_) * 1.25 if out_ > 0 else 0.002 * k_, mirror=side > 0)
        mb.cards(P, N, [K.cell[idx]], 0)
    # secondaries, greater coverts, tertials
    n = 8
    lay([f"s{i + 1}" for i in range(n)], pl(np.full(n, w["sec"]), np.linspace(-0.055, 0.10, n)), None, np.linspace(1.5, 2.5, n), np.linspace(5.4, 6.4, n), emerge=w["sec"] - 0.31, rise=0.05, bow=0.001)
    if w.get("pc_kind"):
        lay([w["pc_kind"]] * 6, pl(np.linspace(0.36, 0.50, 6), np.linspace(-0.055, -0.035, 6)), 0.17 * Lw * CM, 5.0, 6.0, nv=5)
    n = 10
    lay([w["gc_kind"]] * n, pl(w["sec"] - 0.15 + 0.022 * (np.arange(n) % 2) - 0.012 * (np.arange(n) % 3), np.linspace(-0.060, 0.09, n)), 0.19 * Lw * CM, 3.8, np.linspace(6.8, 7.6, n), nv=5, wmul=1.05)
    for a_, n_, ln in w.get("tert", ((0.60, 0.13, 0.26), (0.56, 0.155, 0.24), (0.51, 0.175, 0.22), (0.46, 0.19, 0.20))):
        lay([w["t_kind"]], pl(ark([a_]), ark([n_])), ln * Lw * CM, 1.5, 8.2, nv=6, wmul=w.get("t_wide", 1.1))


def shut_tail(mb, K, sp, st, M, ps, rng, mk):
    t = sp["fly"]["tail"]
    x0, z0, bw = t[0] / CM, t[1], t[2]
    spread = np.radians(st.get("tail_spread", 5))
    for side in (1, -1):
        for i in range(mk.nt):
            nm = f"r{i + 1}"
            idx = K.idx[nm][0]
            L = K.vane[nm][0] / CM * (1 - (t[4][i] if len(t) > 4 else 0))
            b = spread * (i + 0.3) / mk.nt
            xr, xt = x0, x0 - L * np.cos(b)
            zz = z0 - (0.05 * i - (0.02 if side > 0 else 0)) * sp["scale"] * 1.5
            r2, t2 = M([(xr, zz)])[0] * CM, M([(xt, zz + rng.normal(0, 0.05) * sp["scale"])])[0] * CM
            root = ark([r2[0], side * bw * 0.6 * (i + 0.3) / mk.nt * CM, r2[1]])
            tip = ark([t2[0], root[1] + side * L * np.sin(b) * CM, t2[1]])
            phi = ps.pitch(x0 - L / 2)
            upv = ark([-np.sin(phi), side * (0.08 + 0.07 * i), np.cos(phi)])
            P, N = A.blade(root[None], tip[None], upv, K.vane[nm][1], nv=8, nu=3, cx=K.cx[idx], camber=0.05, roll=0.06, arch=-0.002, mirror=side > 0)
            mb.cards(P, N, [K.cell[idx]], 0)


def legs(pt, sh, C, K, rng, lg, sp, mb, cards, ps, tract):
    """Shank and toes on the ground at the origin, and the feathered thigh that hides the join."""
    k = lg["k"]                                                # toe length in cm of the middle toe
    lr, tr, cr, wr = sh.put(360, 260), sh.put(340, 220), sh.put(120, 72), sh.put(360, 220)
    col = ark(lg["col"], float)

    def skin(u, v, p):
        r = np.minimum(v, 1 - v) * 2
        c = np.broadcast_to(col, u.shape + (3,)) * (1 - 0.12 * smooth(0.5, 1.0, r))[..., None]
        if lg.get("line") is not None:                         # the gannet's green lines down the front
            m = np.exp(-(r / 0.045) ** 2)[..., None] * 0.85
            c = c * (1 - m) + ark(lg["line"], float) * m
        return c * (1 - 0.30 * smooth(0.55, 0.85, fbm(u * 6, v * 4, 77)))[..., None]
    web = lambda u, v, p: np.broadcast_to(ark(lg.get("web", col), float), u.shape + (3,))  # noqa: E731
    hh = lg["h"]
    for side in (1, -1):
        y, fx = lg["y"] * side, lg.get("step", 0.0) * side
        top = ark([lg.get("lean", 0.0) * -0.2 + fx * 0.4, y * 0.92, hh * 1.02 + lg.get("up", 0.8)])
        an = ark([fx - 0.06 * k, y, 0.085 * k])
        pts = np.stack([top, top * 0.45 + an * 0.55 + ark([-0.03 * k, 0, 0]), an + ark([-0.01 * k, 0, 0.16 * k]), an])
        B.leg(pt, lr, pts * CM, lg["r"] * CM, lg["r"] * 1.12 * CM, skin, count=lg.get("count", 14), n=16, m=13, rough=lg.get("rough", 0.5))
        out, tl = side, []
        for i, (dg, L, r_) in enumerate(lg.get("toes", ((4, 1.0, 0.075), (-27, 0.80, 0.075), (33, 0.93, 0.070)))):
            a = np.radians(dg * out + lg.get("splay", 8) * out)
            d = ark([np.cos(a), np.sin(a), 0])
            f = ark([0, 0.25, 0.55, 0.82, 1.0]) * L * k
            z = ark([0.085, 0.105, 0.070, 0.060, 0.048]) * k
            P = an * [1, 1, 0] + d * f[:, None] + np.stack([0 * z, 0 * z, z], 1)
            tl.append(P * CM)
            B.toe(pt, tr, P * CM, r_ * k * CM, r_ * 0.72 * k * CM, skin, joints=3, count=12, n=17, m=11, rough=lg.get("rough", 0.5))
            B.claw(pt, cr, P[-1] * CM - d * 0.001, d + [0, 0, 0.35], ark([0, 0, -1.0]), lg.get("claw", 0.16) * k * CM, 0.045 * k * CM, lg.get("clawcol", (0.05, 0.05, 0.05)), n=9, m=7, curl=lg.get("curl", 0.9))
        if lg.get("hind", 0.28):
            d = ark([-0.94, -0.30 * out, 0])
            f = ark([0, 0.5, 1.0]) * lg.get("hind", 0.28) * k
            P = an * [1, 1, 0] + d * f[:, None] + np.stack([0 * f, 0 * f, ark([0.11, 0.08, 0.05]) * k], 1)
            B.toe(pt, tr, P * CM, lg.get("hind_r", 0.05) * k * CM, lg.get("hind_r", 0.05) * 0.75 * k * CM, skin, joints=1, count=5, n=9, m=9)
            B.claw(pt, cr, P[-1] * CM - d * 0.001, d + [0, 0, 0.4], ark([0, 0, -1.0]), lg.get("hind_claw", 0.10) * k * CM, 0.045 * k * CM, lg.get("clawcol", (0.05, 0.05, 0.05)), n=9, m=7, curl=lg.get("curl", 0.9))
        if lg.get("webbed", True):
            B.web(pt, wr, tl[1], tl[0], web, sag=0.30, n=9, m=7, thick=0.006 * k * CM, rough=0.42)
            B.web(pt, wr, tl[0], tl[2], web, sag=0.30, n=9, m=7, thick=0.006 * k * CM, rough=0.42)
        # the thigh
        tw = lg.get("thigh", 1.0)
        a0, a1 = top + [0, 0, -0.55 * tw], top + [0.2 * tw, 0, 3.4 * tw]
        S = [((a0[0] - 0.42 * tw, a0[2]), (a0[0] + 0.42 * tw, a0[2] - 0.05), 0.40 * tw), ((a0[0] - 0.75 * tw, a0[2] + 0.9 * tw), (a0[0] + 0.85 * tw, a0[2] + 0.8 * tw), 0.78 * tw), ((a0[0] - 1.05 * tw, a0[2] + 2.2 * tw), (a0[0] + 1.15 * tw, a0[2] + 2.1 * tw), 1.0 * tw), ((a1[0] - 0.7 * tw, a1[2]), (a1[0] + 0.6 * tw, a1[2] - 0.2), 0.45 * tw)]
        T = A.body_table(cmst(S), 120, 73)
        T[..., 1] += y * 0.92 * CM
        rc = sh.put(420, 260)
        sk = A.Skin(T, C.rect(*rc))
        C.rgb[rc[1]:rc[1] + rc[3], rc[0]:rc[0] + rc[2]] = ark(lg.get("thigh_col", sp["skin"]), float) * 0.9
        C.alp[rc[1]:rc[1] + rc[3], rc[0]:rc[0] + rc[2]] = 1
        g = lg.get("thigh_space", 4.0) * tw * 1e-3
        s, q = A.lattice(sk, lambda s: g, 0.03, 1.0, seed=20 + side)
        kd = lg.get("thigh_kind", "w")
        L = np.full(len(s), g * 3.8)
        tract(sk, s, q, kd, L, L * K.asp[K.idx[kd][0]] * 1.2, rise=0.10, lift=np.where(rng.random(len(s)) < 0.4, 0.10 * L, 0))
        sk.finish(C, strength=0.7, ao=0.45)
        sk.mesh(mb, 0, 10, 18)


if __name__ == "__main__":
    import species
    what, name = sys.argv[1:3]
    t = sys.argv[3] if len(sys.argv) > 3 else ""
    if what == "fly":
        fly(species.ALL[name], os.path.join(A.CACHE, name + "_flying"))
    else:
        stand(species.ALL[name], t, os.path.join(A.CACHE, f"{name}_{t}"))
