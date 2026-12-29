"""The scanned bird's own skin and head on the flying mesh.

skin(): the flying body is painted from the standing bird: both are unrolled as (length along the back, angle round it) and the photographed plumage is looked up.
head(): the scanned head is cut off obliquely behind the cheeks, turned to look ahead, its cut edge pulled on to the flying neck, with its own small texture and the painted eyes."""
import json
import os
import pickle
import sys
import types

import cv2
import numpy as np
from scipy.spatial import cKDTree

import avian as A
import flight as W
from scanbake import Bake, mix, noise, smooth, srgb, unit

CM = 0.01
CACHE, ROOT = A.CACHE, A.CACHE.split("/Data/")[0]
rd = lambda p: cv2.imread(p)[..., 2::-1].astype(np.float32) / 255  # noqa: E731


def guard(gb=14):
    """Stop this program, not the whole Mac, if an array goes wrong: a watcher thread that quits when memory passes gb."""
    import resource
    import threading
    import time

    def look():
        while True:
            if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > gb * 1e9:
                print("[guard] over", gb, "GB: stopped", flush=True)
                os._exit(3)
            time.sleep(0.5)
    threading.Thread(target=look, daemon=True).start()


guard()
REUSE = bool(os.environ.get("HEAD_REUSE"))


class Donor:
    """A finished scanned bird as points: place, normal, colour, roughness, relief (the part of the normal that lies in the surface)."""

    def __init__(self, name):
        base = os.path.join(CACHE, name)
        self.name = name
        b = Bake(base + "_lo.npz", 4096)
        c, n, o = (rd(base + s)[b.m] for s in ("_BaseColor.png", "_Normal.png", "_ORM.png"))
        t = n * 2 - 1
        self.P, self.N, self.C, self.R = b.P, b.N, c, o[:, 1]
        self.D = (b.T * t[:, :1] + b.B * t[:, 1:2]) / np.maximum(t[:, 2:], 0.25)
        self.lo = (b.v, b.f, b.w)
        z = np.load(base + ".npz")
        me = json.loads(str(z["meta"]))
        k = [i for i, a in enumerate(me["mats"]) if a.endswith("_parts")][0]
        f = z["f"][z["m"] == k]
        self.parts = dict(v=z["v"], n=z["n"], uv=z["uv"], f=f, tex=me["tex"][k])

    def eyes(self, near):
        """The painted parts of the head (eyes, lids, a painted bill): faces, the piece each belongs to, and the two eyeballs' centres."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        p = self.parts
        f = p["f"]
        c = connected_components(coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (len(p["v"]),) * 2), False)[1][f[:, 0]]
        k = np.zeros(len(f), bool)
        ball = []
        for i in np.unique(c):
            q = np.unique(f[c == i])
            m = p["v"][q].mean(0)
            if np.linalg.norm(m - np.asarray(near) * CM) < 0.10 and m[2] > near[2] * CM - 0.055:
                k |= c == i
                if len(q) == 376:                                        # an eyeball of avian.eye
                    ball.append(m)
        assert len(ball) == 2, ball
        ball.sort(key=lambda a: -a[1])
        return (f[k], c[k]), ball


def smoothline(p, n=400):
    from scipy.interpolate import PchipInterpolator
    p = np.asarray(p, float) * CM
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    s = np.linspace(0, t[-1], n)
    return s, PchipInterpolator(t, p)(s)


def unroll(P, line):
    """line: (n, 3) down the middle from the head to the tail. -> index along it, angle from the belly (0) over the side to the back (+-pi), distance."""
    _, i = cKDTree(line).query(P, workers=-1)
    T = unit(np.gradient(line, axis=0))
    v = np.stack([-T[:, 2], 0 * T[:, 0], T[:, 0]], 1)                 # in the bird's middle plane, square to the line
    v = v * np.where(v[:, 2:] > 0, -1, 1) if (T[:, 0] < -0.7).all() else v * np.sign(-T[:, :1] * 0 + 1)
    r = P - line[i]
    V = v[i]
    return i, np.arctan2(r[:, 1], (r * V).sum(1)), np.linalg.norm(r, axis=1), T, v


def skin(fl, B, d, line, xs, share=None, phimap=None, seed=3, fade=None, chin=None):
    """fl: Flyer after finish(); B: its body skin; d: Donor; line: (x, y, z) cm down the standing bird; xs: flying x (cm) that go with those points.
    share(x cm, angle) -> 0..1 how much of the photographed skin to use."""
    C, (x, y, w, h) = fl.C, B.rect
    n = 400
    s, L = smoothline(line, n)
    T = unit(np.gradient(L, axis=0))
    v = np.stack([-T[:, 2], 0 * T[:, 0], T[:, 0]], 1)                  # walking down the breast the belly side is in front
    P = d.P.astype(float)
    _, i = cKDTree(L).query(P, workers=-1)
    r = P - L[i]
    phi, rho = np.arctan2(r[:, 1], (r * v[i]).sum(1)), np.linalg.norm(r, axis=1)
    bi = (i * 90 // n) * 48 + ((phi + np.pi) / (2 * np.pi) * 47.99).astype(int)     # only the outermost layer
    top = np.zeros(90 * 48)
    np.maximum.at(top, bi, rho)
    ok = rho > 0.72 * top[bi]
    R = 0.045
    tr = cKDTree(np.stack([s[i[ok]], phi[ok] * R], 1))
    idx = np.nonzero(ok)[0]
    # the flying bird, texel by texel
    S_, Q_ = (np.arange(w) + 0.5) / w, -np.pi + (np.arange(h) + 0.5) / h * 2 * np.pi
    cen = B.at(np.linspace(0, 1, 512), np.zeros(512))[:, 0]
    X = np.interp(S_, np.linspace(0, 1, 512), cen) / CM
    lp = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.asarray(line, float), axis=0), axis=1))]) * CM
    o = np.argsort(xs)
    tt = np.interp(X, np.asarray(xs, float)[o], lp[o])
    side = np.sign(B.at(np.full(3, 0.5), np.array([1.0, 1.5, 2.0]))[1, 1])
    ang = (np.pi - np.abs(Q_)) * side * np.sign(Q_)
    if phimap:
        ang = np.sign(ang) * np.interp(np.abs(ang), *np.radians(np.array(phimap, float).T))
    TT, AA = np.meshgrid(tt, ang)
    out = np.zeros((h, w, 7), np.float32)
    Tb = T.astype(np.float32)
    for a in range(0, h, 100):
        q = np.stack([TT[a:a + 100].ravel(), AA[a:a + 100].ravel() * R], 1)
        _, j = tr.query(q, k=3, workers=-1)
        j = idx[j]
        e1 = unit(Tb[i[j]] - d.N[j] * (Tb[i[j]] * d.N[j]).sum(-1, keepdims=True))      # tailward over the donor's surface
        e2 = np.cross(d.N[j], e1)
        rel = np.stack([(d.D[j] * e1).sum(-1), (d.D[j] * e2).sum(-1)], -1).mean(1)
        out[a:a + 100] = np.concatenate([d.C[j].mean(1), d.R[j].mean(1)[:, None], rel, np.zeros((len(q), 1))], 1).reshape(-1, w, 7)
    if fade:                                                             # (x0, x1, cm): a border that is drawn together on the flying bird is spread out again
        dx = abs(X[-1] - X[0]) / w
        lo = cv2.GaussianBlur(out[..., :3], (0, 0), 0.25 / dx, borderType=cv2.BORDER_REPLICATE)
        wide = cv2.resize(lo, (w // 8, h // 8), interpolation=cv2.INTER_AREA)
        wide = cv2.resize(cv2.GaussianBlur(wide, (0, 0), sigmaX=fade[2] / dx / 8, sigmaY=1.0, borderType=cv2.BORDER_REPLICATE), (w, h), interpolation=cv2.INTER_CUBIC)
        kf = smooth(fade[0] - fade[2], fade[0] + fade[2], X) * smooth(fade[1] + fade[2], fade[1] - fade[2], X)
        out[..., :3] *= 1 + (wide / np.maximum(lo, 1e-3) - 1) * np.asarray(kf, np.float32)[None, :, None]
        if len(fade) > 3:                                                # (.., x2, shift): from x2 on the donor has a seam or too few points: the feathers from shift cm further back, in the tone of the place
            x2, sh = fade[3:]
            col = np.clip(np.interp(X - sh, *((X, np.arange(w)) if X[-1] > X[0] else (X[::-1], np.arange(w)[::-1]))), 0, w - 1).astype(np.float32)
            mx, my = np.meshgrid(col, np.arange(h, dtype=np.float32))
            src = cv2.remap(out[..., :6].copy().reshape(h, w, 6)[..., :3], mx, my, cv2.INTER_LINEAR)
            sr2 = cv2.remap(out[..., 3:6].copy(), mx, my, cv2.INTER_LINEAR)
            sg = 1.1 / dx / 8
            low = lambda a: cv2.resize(cv2.GaussianBlur(cv2.resize(a, (w // 8, h // 8), interpolation=cv2.INTER_AREA), (0, 0), sigmaX=sg, sigmaY=sg, borderType=cv2.BORDER_REPLICATE), (w, h), interpolation=cv2.INTER_CUBIC)  # noqa: E731
            det = np.clip(src / np.maximum(low(src), 1e-3), 0.45, 1.8)
            rag = cv2.resize(cv2.GaussianBlur(np.random.default_rng(4).random((h // 16, w // 16)).astype(np.float32), (0, 0), 2.0), (w, h), interpolation=cv2.INTER_CUBIC)
            rag = (rag - rag.mean()) / rag.std()
            kk = smooth(x2 - 1.6, x2 + 1.6, X[None] + 0.7 * rag).astype(np.float32)[..., None]
            out[..., :3] = np.clip(out[..., :3] * (1 - kk) + low(out[..., :3].copy()) * det * kk, 0.02, 0.9)
            out[..., 3:6] = out[..., 3:6] * (1 - kk) + sr2 * kk
            print("[neck] cm per texel", round(dx, 4), "from", x2, "cm", flush=True)
    if chin is not None:                                                 # in front of the last point of the line the donor gives one stretched column: plain face plumage of this colour from the belly side up
        x1 = max(xs)
        dx = abs(X[-1] - X[0]) / w
        g = np.random.default_rng(6)
        fine = cv2.GaussianBlur(g.standard_normal((h, w)).astype(np.float32), (0, 0), sigmaX=0.05 / dx, sigmaY=0.012 / dx)
        broad = cv2.resize(cv2.GaussianBlur(g.standard_normal((h // 8, w // 8)).astype(np.float32), (0, 0), 0.28 / dx / 8), (w, h), interpolation=cv2.INTER_CUBIC)
        fine, broad = fine / fine.std(), broad / broad.std()
        kk = (smooth(x1 - 0.9, x1 - 0.1, X[None] + 0.12 * broad) * smooth(118, 96, np.degrees(np.abs(ang)))[:, None]).astype(np.float32)[..., None]
        flat = np.asarray(chin, np.float32) * (1 + 0.035 * fine + 0.035 * broad)[..., None]
        out[..., :3] = out[..., :3] * (1 - kk) + flat * kk
        out[..., 3] = out[..., 3] * (1 - kk[..., 0]) + 0.72 * kk[..., 0]
        out[..., 4:6] *= 1 - kk
    k = np.ones((h, w), np.float32)
    if share:
        k = share(X[None], np.degrees(np.abs((np.pi - np.abs(Q_))))[:, None]).astype(np.float32)
        k = np.broadcast_to(k, (h, w))
    reg = np.s_[y:y + h, x:x + w]
    K = k[..., None]
    C.rgb[reg] = C.rgb[reg] * (1 - K) + out[..., :3] * K
    C.rou[reg] = C.rou[reg] * (1 - k) + out[..., 3] * k
    # canvas x runs from the tail to the head (-e1); y runs with phi. Handedness of the skin decides the sign of e2
    ps, pp = B._s(B.Ps, np.array([0.5]), np.array([0.6]))[0], B._s(B.Pp, np.array([0.5]), np.array([0.6]))[0]
    nn = B.normal(np.array([0.5]), np.array([0.6]))[0]
    hand = np.sign(np.cross(nn, -ps) @ pp)                                             # +phi against e2 = N x e1
    nrm = unit(np.stack([-out[..., 4], -hand * out[..., 5], np.ones((h, w), np.float32)], -1))   # picture y runs down, green points up
    C.nrm[reg] = unit(C.nrm[reg] * (1 - K) + nrm * K)
    C.occ[reg] = C.occ[reg] * (1 - k) + k
    # the coverts over and under the tail end in a round of feather tips, not in a cut
    s0 = fl._grids[0][0]
    p0 = B.at(np.array([s0]), np.zeros(1))[0, 0]
    k = S_ < s0 + 0.25
    S2, Q2 = np.meshgrid(S_[k], Q_)
    p = B.at(S2, Q2)
    hw = np.abs(p[..., 1]).max(0)[None] + 1e-6
    l_ = p[..., 1] / hw * np.where(np.cos(Q2) > 0, 3.0, 2.5) + 0.5
    lob = (l_ - np.floor(l_) - 0.5) * 2
    rn = np.random.default_rng(8).random(9)[np.clip(np.floor(l_) + 4, 0, 8).astype(int)]
    cut = p0 + hw * (0.10 + 1.15 * np.abs(p[..., 1] / hw) ** 2.0 + 0.22 * np.abs(lob) ** 2.2 + 0.20 * rn)
    a_ = C.alp[y:y + h, x:x + w]
    a_[:, k] = np.where(p[..., 0] > cut, a_[:, k], 0)
    return out


def head_frame(d, near, tip=None):
    f, (l, r) = d.eyes(near)
    mid = (l + r) / 2
    v, F, w = d.lo
    c = v[(np.linalg.norm(v - mid, axis=1) < 0.16) & (v[:, 2] > mid[2] - 0.045) & (v[:, 0] > mid[0] - 0.01)]
    ahead = np.cross(l - r, [0, 0, 1.0])                                    # square to the line through the eyes: where the bill is, even when she looks back over her shoulder
    ahead /= np.linalg.norm(ahead)
    t = c[np.argmax((c - mid) @ ahead)] if tip is None else np.asarray(tip) * CM
    yaw = np.arctan2(t[1] - mid[1], t[0] - mid[0])
    X = np.array([np.cos(yaw), np.sin(yaw), 0])
    return f, mid, np.stack([X, [-X[1], X[0], 0], [0, 0, 1.0]]), t


def later(donor, B, C, sp_X, out, kw):
    """The flying body is done: leave what the head needs on disk. The head follows as its own short jobs (graft.py head <name>), so that no job holds a slot while Blender waits for one."""
    x, y, w, h = B.rect
    with open(out + "_head_ctx.pkl", "wb") as f:
        pickle.dump(dict(donor=donor, P=B.P, rect=B.rect, rgb=C.rgb[y:y + h, x:x + w].astype(np.float16), X=sp_X, out=out, kw=kw), f)
    for s in ("_t0.npz",) + (() if REUSE else ("_t36.npz", "_t11.npz", "_lo.npz")):
        if os.path.exists(out + "_head" + s):
            os.remove(out + "_head" + s)
    print("body done; now: graft.py head", os.path.basename(out), flush=True)


def need(path, *cmd):
    """A file that Blender makes: if it is not there, say which job makes it and stop with code 10."""
    if not os.path.exists(path):
        with open(os.path.join(CACHE, "blender_next.txt" if len(sys.argv) < 3 else sys.argv[2] + "_next.txt"), "w") as f:
            f.write("\n".join(map(str, cmd)))
        raise SystemExit(10)


def head_job(name):
    with open(os.path.join(CACHE, name + "_head_ctx.pkl"), "rb") as f:
        c = pickle.load(f)
    x, y, w, h = c["rect"]
    B = A.Skin(c["P"], c["rect"])
    C = types.SimpleNamespace(rgb=np.zeros((y + h, x + w, 3), np.float32))
    C.rgb[y:, x:] = c["rgb"]
    head(types.SimpleNamespace(C=C), B, Donor(c["donor"]), c["X"], c["out"], **c["kw"])
    os.remove(c["out"] + "_head_ctx.pkl")


def head(fl, B, d, sp_X, out, near, at, a, tilt, pitch=0.0, scale=1.0, tris=8000, size=2048, plum="bird", reach=3.2, tip=None, blend=1.6, roll=0.0):
    """near: where the donor's eyes are (cm). at: (x, z) cm of the eyes' middle on the flying bird. a: the cut, cm behind the eyes; tilt: degrees it leans (0 = square to the body)."""
    f_eye, mid, M, t = head_frame(d, near, tip)
    p = np.radians(pitch)
    Rp = np.array([[np.cos(p), 0, -np.sin(p)], [0, 1, 0], [np.sin(p), 0, np.cos(p)]])            # + looks up
    R = Rp @ M
    to = lambda P: (P - mid) @ R.T * scale + np.array([at[0], 0, at[1]]) * CM  # noqa: E731
    back = lambda P: (P - np.array([at[0], 0, at[1]]) * CM) / scale @ R + mid  # noqa: E731
    th = np.radians(tilt)
    nrm = np.array([np.cos(th), 0, np.sin(th)])
    c0 = np.array([at[0], 0, at[1]]) * CM - np.array([a, 0, 0]) * CM
    dist = lambda P: ((P - c0) @ nrm) / CM  # noqa: E731
    v, F, wd = d.lo
    V = np.zeros((wd.max() + 1, 3))
    V[wd] = v
    G = wd[F]
    V = to(V)
    k = (dist(V)[G] > -0.25).all(1) & (np.linalg.norm(V - to(mid[None]), axis=1)[G] < 0.20).all(1)
    G = G[k]
    ix = np.unique(G)
    m = np.full(len(V), -1)
    m[ix] = np.arange(len(ix))
    tag = os.path.basename(out) + "_head"
    hi, lo = (os.path.join(CACHE, tag + s) for s in ("_hi.npz", "_lo.npz"))
    np.savez(hi, V=V[ix].astype(np.float32), F=m[G].astype(np.int32))
    here = os.path.join(ROOT, "Tools", "Photoreal", "birds")
    need(lo, os.path.join(here, "retopo.py"), "--", hi, lo, tris, "--dirs", "7", "--blur", "30")
    z = dict(np.load(lo))
    z["uv"] = z["uv"] * [1, 0.86]                                         # room above for the eyes
    b = Bake(z, size)
    tr = cKDTree(d.P)
    _, i = tr.query(back(b.P.astype(float)), k=4, workers=-1)
    col, rou = d.C[i].mean(1), d.R[i].mean(1)
    D = d.D[i].mean(1) @ R.T
    # the body under the cut edge
    q, s = np.meshgrid(np.linspace(-np.pi, np.pi, 300), np.linspace(0.3, 1, 700))
    BP = B.at(s.ravel(), q.ravel())
    BN = B.normal(s.ravel(), q.ravel())
    x, y, w, h = B.rect
    BC = fl.C.rgb[np.clip(y + (q.ravel() + np.pi) / (2 * np.pi) * h, y, y + h - 1).astype(int), np.clip(x + s.ravel() * w, x, x + w - 1).astype(int)]
    bt = cKDTree(BP)
    e = dist(b.P.astype(float))
    m_ = e < blend + 0.4
    _, j = bt.query(b.P[m_].astype(float), k=3, eps=0.6, workers=-1)          # far from the surface an exact search never ends
    n1 = noise(b.P[m_], 0.0035, 5, 3)
    kk = smooth(blend, 0.35, e[m_] + 0.9 * (n1 - 0.5))
    col[m_] = mix(col[m_], BC[j].mean(1), kk)
    orm = cv2.imread(out + "_ORM.png")
    BR = orm[np.clip(y + (q.ravel() + np.pi) / (2 * np.pi) * h, y, y + h - 1).astype(int) * orm.shape[0] // fl.C.rgb.shape[1], np.clip(x + s.ravel() * w, x, x + w - 1).astype(int) * orm.shape[1] // fl.C.rgb.shape[1], 1] / 255.0
    rou[m_] = rou[m_] * (1 - kk) + BR[j].mean(1) * kk                      # a shine that stops at a line gives the join away as much as a colour
    n = unit(b.N + D - b.N * (D * b.N).sum(1, keepdims=True))
    base = os.path.join(CACHE, tag)
    b.write(base, col, rou, None, normal=n)
    # eyes and bill: their cells go to the strip at the top of the texture
    im = [cv2.imread(base + s) for s in ("_BaseColor.png", "_Normal.png", "_ORM.png")]
    pt = d.parts
    f_eye, piece = f_eye
    src = [cv2.imread(pt["tex"] + s) for s in ("_BaseColor.png", "_Normal.png", "_ORM.png")]
    H = src[0].shape[0]
    iu, inv = np.unique(f_eye, return_inverse=True)
    inv = inv.reshape(-1, 3)
    of = np.zeros(len(iu), int)
    of[inv] = piece[:, None]
    px = np.stack([pt["uv"][iu, 0] * H, (1 - pt["uv"][iu, 1]) * H], 1)
    eu, cells, cx = np.zeros((len(iu), 2)), {}, 2
    for i in sorted(np.unique(of), key=lambda i: -np.ptp(px[of == i], 0).prod()):
        q = px[of == i]
        lo_, hi_ = np.maximum(q.min(0) - 3, 0).astype(int), np.minimum(q.max(0) + 4, H).astype(int)
        inside = [k for k in cells if (lo_ >= np.array(k[:2]) - 3).all() and (hi_ <= np.array(k[2:]) + 3).all()]
        if not inside:
            w_, h_ = hi_ - lo_
            g = min(1.0, (0.135 * size) / h_)
            W_, H_ = int(w_ * g), int(h_ * g)
            for o_, t_ in zip(im, src):
                o_[2:2 + H_, cx:cx + W_] = cv2.resize(t_[lo_[1]:hi_[1], lo_[0]:hi_[0]], (W_, H_), interpolation=cv2.INTER_AREA)
            inside = [(*lo_, *hi_)]
            cells[inside[0]] = (cx, W_ / w_, H_ / h_)
            cx += W_ + 6
            assert cx < size, "head parts do not fit"
        k = inside[0]
        at_, gx, gy = cells[k]
        eu[of == i] = np.stack([(q[:, 0] - k[0]) * gx + at_, (q[:, 1] - k[1]) * gy + 2], 1) / size
    for g, s in zip(im, ("_BaseColor.png", "_Normal.png", "_ORM.png")):
        cv2.imwrite(base + s, g, [cv2.IMWRITE_PNG_COMPRESSION, 4])
    eu[:, 1] = 1 - eu[:, 1]
    vv, ff = b.v.copy(), b.f
    ev = dist(vv)
    _, j = bt.query(vv, k=1, eps=0.02)
    off = np.interp(ev, [0, 0.5, 0.9], [-0.0006, 0.0003, 0.0007])[:, None]
    k = smooth(reach, 0.25, ev)[:, None]
    vv = vv * (1 - k) + (BP[j] + BN[j] * off) * k
    nn = np.zeros((b.w.max() + 1, 3))
    fn = np.cross(vv[ff[:, 1]] - vv[ff[:, 0]], vv[ff[:, 2]] - vv[ff[:, 0]])
    for c in range(3):
        np.add.at(nn, b.w[ff[:, c]], fn)
    nn = unit(nn)[b.w]
    kn = smooth(1.2, 0.2, ev)[:, None]
    nn = unit(nn * (1 - kn) + BN[j] * kn)
    he = dict(v=np.concatenate([vv, to(pt["v"][iu].astype(float))]), n=np.concatenate([nn, unit(pt["n"][iu] @ R.T)]), uv=np.concatenate([b.uv, eu]), f=np.concatenate([ff, inv.reshape(-1, 3) + len(vv)]))
    hw = smooth(0.0, 2.6, dist(he["v"]))
    hw[len(vv):] = 1
    bw = dict(W.body_weights(he["v"], sp_X))
    ws = {k: v * (1 - hw) for k, v in bw.items()}
    ws["head"] = ws["head"] + hw
    he["w"] = ws
    t0, t1, t2 = (base + s for s in ("_t0.npz", "_t36.npz", "_t11.npz"))
    if not os.path.exists(t2):
        np.savez(t0, v=he["v"], uv=he["uv"], f=he["f"])
    need(t2, os.path.join(here, "thin.py"), "--", t0, t1, 0.36, t2, 0.11)
    lods = [he] + [thinned(he, t) for t in (t1, t2)]
    if os.path.exists(t0):
        os.remove(t0)                                                    # t1 and t2 stay for HEAD_REUSE=1
    seam(out, B, dist, dict(v=vv, n=nn, uv=b.uv, f=ff, w=b.w), col, rou, size)
    gone = dist
    sink = float(np.clip(np.ptp(he['v'][:, 1]) * 0.10, 0.003, 0.009))                    # m, how deep the ends of the body's cut faces go
    for suf, h_ in ((".npz", lods[0]), ("_lod1.npz", lods[1]), ("_lod2.npz", lods[2]), ("_flock.npz", lods[2])):
        if os.path.exists(out + suf):
            join_head(out + suf, h_, gone, plum + "_head", base, sink if suf == ".npz" else sink * 0.3, 0.72 * a * np.cos(th))


def seam(out, B, dist, hm, col, rou, size):
    """The body's skin in front of the cut lies against the new head: it takes that head's colour, shine and a calm relief, so that whichever of the two is on top looks the same."""
    q = Bake(dict(hm), size)                                              # the same texels as col, but where the edge was pulled to
    t = cKDTree(q.P.astype(float))
    im = {k: cv2.imread(out + k, -1) for k in ("_BaseColor.png", "_Normal.png", "_ORM.png")}
    x, y, w, h = B.rect
    S_, Q_ = np.meshgrid((np.arange(w // 2) + 0.5) / (w // 2), -np.pi + (np.arange(h // 2) + 0.5) / (h // 2) * 2 * np.pi)
    e = np.full(S_.shape, -9.0)
    c0 = int(0.55 * e.shape[1])
    P = B.at(S_[:, c0:].ravel(), Q_[:, c0:].ravel()).astype(float)
    e[:, c0:] = dist(P).reshape(e.shape[0], -1)
    m = e > -0.2
    dd, j = t.query(P[m[:, c0:].ravel()], k=3, eps=0.3, workers=-1)
    rr = P[m[:, c0:].ravel()] - q.P[j[:, 0]]
    rise = (rr * q.N[j[:, 0]]).sum(1)
    side = np.linalg.norm(rr - q.N[j[:, 0]] * rise[:, None], axis=1) - 0.8 * np.maximum(rise, 0)
    near = np.zeros(e.shape, np.float32)
    near[m] = np.where(e[m] < 3.0, smooth(0.011, 0.004, side), 1)      # beyond the edge of the head the body keeps its own plumage
    C, R = np.zeros((*e.shape, 3), np.float32), np.zeros(e.shape, np.float32)
    C[m], R[m] = col[j].mean(1), rou[j].mean(1)
    up = lambda a: cv2.resize(np.asarray(a, np.float32), (w, h), interpolation=cv2.INTER_LINEAR)  # noqa: E731
    k, kn = up(smooth(-0.1, 0.35, e) * near), up(smooth(-1.6, -0.3, e))
    C, R = up(C), up(R)
    reg = np.s_[y:y + h, x:x + w]
    a = im["_BaseColor.png"]
    a[reg][..., :3] = np.clip(a[reg][..., :3] * (1 - k[..., None]) + C[..., ::-1] * 255 * k[..., None] + 0.5, 0, 255)
    a = im["_ORM.png"]
    a[reg][..., 1] = np.clip(a[reg][..., 1] * (1 - k) + R * 255 * k + 0.5, 0, 255)
    a = im["_Normal.png"]
    n = a[reg][..., ::-1][..., :3] / 127.5 - 1
    n = unit(n * [1, 1, 1] * (1 - 0.8 * kn[..., None]) + np.array([0, 0, 0.8]) * kn[..., None])
    a[reg][..., :3] = np.clip((n[..., ::-1] * 0.5 + 0.5) * 255 + 0.5, 0, 255)
    for s, a in im.items():
        cv2.imwrite(out + s, a, [cv2.IMWRITE_PNG_COMPRESSION, 4])


def thinned(he, path):
    """The head with fewer faces (thin.py), seams kept; weights from the full one."""
    z = np.load(path)
    _, i = cKDTree(he["v"]).query(z["v"])
    return dict(v=z["v"], n=z["n"], uv=z["uv"], f=z["f"], w={k: x[i] for k, x in he["w"].items()})


def dense(h, step=0.0012):
    """Points all over the head's faces."""
    v, f = h["v"].astype(float), h["f"]
    a, b, c = (v[f[:, i]] for i in range(3))
    ar = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    k = np.repeat(np.arange(len(f)), np.maximum(1, (ar / step ** 2 * 2).astype(int)))
    g = np.random.default_rng(1)
    u, w = g.random(len(k)), g.random(len(k))
    o = u + w > 1
    u[o], w[o] = 1 - u[o], 1 - w[o]
    p = a[k] + (b[k] - a[k]) * u[:, None] + (c[k] - a[k]) * w[:, None]
    return np.concatenate([p, v]), np.concatenate([unit(h["n"][f].astype(float).sum(1))[k], h["n"].astype(float)])


def join_head(path, h, gone, mat, tex, sink=0.004, lim=3.4):
    """lim: cm in front of the cut to which the old skin may still lie on the new head (well short of the eye)."""
    z = np.load(path)
    d = {k: z[k] for k in z.files}
    me = json.loads(str(d["meta"]))
    if mat in me["mats"]:
        raise SystemExit("head already on " + path)
    e = gone(d["v"].astype(float))
    body = d["tag"] == 0
    P = d["v"].astype(float)
    w = np.nonzero(body & (e > 0.1))[0]
    _, j = cKDTree(h["v"]).query(P[w], k=4)
    hp, hn = h["v"][j].mean(1), unit(h["n"][j].sum(1))
    out_ = ((P[w] - hp) * hn).sum(1)                                              # how far this place of the body stands out of the new head
    q, qn = dense(h)
    _, i = cKDTree(q).query(P[w])
    r = P[w] - q[i]
    up = (r * qn[i]).sum(1)
    cov = smooth(0.005, 0.002, np.linalg.norm(r - qn[i] * up[:, None], axis=1) - 0.8 * np.maximum(up, 0))     # 1: the head is really over or under this place, 0: beyond its edge
    far = smooth(0.3, 0.9 * lim, e[w])
    sinks = sink * smooth(0.15, 0.9, e[w]) * cov
    # inside the head: deeper still. Outside, where the donor's neck is slimmer than this one: the skin comes down on to it instead of leaving a hole
    goal = np.where((out_ < 0)[:, None], P[w] - d["n"][w] * sinks[:, None], P[w] + (hp - hn * 0.0015 - P[w]) * (far * np.maximum(cov, smooth(0.4, 1.0, e[w] / lim)))[:, None])
    g = np.zeros(len(P), bool)
    g[w] = (e[w] > 0.75) & (out_ < -0.0005) & (cov > 0.7) | (e[w] > lim) & (cov > 0.3) | (e[w] > lim + 2.0)
    P[w] = goal
    d["v"] = P.astype(np.float32)
    f, m = d["f"], d["m"]
    k = ~g[f].all(1)
    c = d["v"][f].astype(float)
    k &= np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1) > 2e-9      # what the draping folded flat
    f, m = f[k], m[k]
    ix = np.unique(f)
    mp = np.full(len(d["v"]), -1)
    mp[ix] = np.arange(len(ix))
    f = mp[f]
    names = list(me["bones"])
    for b in h["w"]:
        if b not in names:
            names.append(b)
    Wt = np.zeros((len(ix) + len(h["v"]), len(names)), np.float32)
    Wt[:len(ix), :d["W"].shape[1]] = d["W"][ix]
    for b, x in h["w"].items():
        Wt[len(ix):, names.index(b)] = x
    me["bones"] = names
    me["mats"], me["tex"] = me["mats"] + [mat], me["tex"] + [tex]
    np.savez(path, v=np.concatenate([d["v"][ix], h["v"]]).astype(np.float32), n=np.concatenate([d["n"][ix], h["n"]]).astype(np.float32), uv=np.concatenate([d["uv"][ix], h["uv"]]).astype(np.float32),
             f=np.concatenate([f, h["f"] + len(ix)]).astype(np.int32), m=np.concatenate([m, np.full(len(h["f"]), len(me["mats"]) - 1)]), W=Wt, tag=np.concatenate([d["tag"][ix], np.zeros(len(h["v"]), np.int8)]), meta=json.dumps(me))
    z = dict(np.load(path))
    c = z["v"][z["f"]].astype(float)
    k = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1) > 2e-9          # no faces without area anywhere
    if not k.all():
        z["f"], z["m"] = z["f"][k], z["m"][k]
        np.savez(path, **z)
    print("[head]", os.path.basename(path), len(f) + len(h["f"]), "tris", flush=True)


if __name__ == "__main__":
    head_job(sys.argv[2])                                      # graft.py head raven_flying
