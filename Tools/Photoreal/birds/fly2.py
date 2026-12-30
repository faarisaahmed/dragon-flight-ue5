"""Flying birds, second round: photographed wings (wingmesh.py) on one photographed skin (polar.py). Same bones, names and files as before.

    python3 fly2.py <species> ...       -> _cache/birds/<species>_flying*.npz + textures, for ship.py
"""
import json
import os
import sys

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, median_filter

import avian as A
import birds as G
import flight as W
import polar as P
import wingmesh as M
import wingphoto as WP
import wingspec
from polar import CM, TAU, smooth
from wingspec import lum, tone

np.seterr(all="ignore")
C = A.CACHE


def photo(n, clean=False):
    if clean:
        return WP.clean(n)
    return cv2.imread(os.path.join(WP.C, n + ".jpg")).astype(np.float32) / 255


def u8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def save(base, rgb, nrm, rough, occ=None, alpha=None, trans=None, met=None):
    z = [cv2.IMWRITE_PNG_COMPRESSION, 5]
    n = rgb.shape[0]
    lim = 0.915                                                               # sRGB: albedo stays under about 0.82 linear
    rgb = np.clip(rgb, 0, lim)
    cv2.imwrite(base + "_BaseColor.png", u8(rgb) if alpha is None else np.dstack([u8(rgb), u8(alpha)]), z)
    cv2.imwrite(base + "_Normal.png", u8(nrm[..., ::-1] * 0.5 + 0.5), z)
    one = np.ones((n, n), np.float32)
    cv2.imwrite(base + "_ORM.png", np.dstack([u8(one * 0 if met is None else met), u8(rough), u8(one if occ is None else occ)]), z)
    if trans is not None:
        cv2.imwrite(base + "_Trans.png", u8(trans), z)


class Plumage:
    """The masked atlas: both faces of the wing, then a shelf with tail and contour feathers."""

    def __init__(self, sp=None, n=4096):
        self.n = n
        self.rgb, self.al = np.zeros((n, n, 3), np.float32), np.zeros((n, n), np.float32)
        self.rou, self.trn, self.nrm = np.full((n, n), 0.8, np.float32), np.zeros((n, n), np.float32), np.zeros((n, n, 3), np.float32)
        self.nrm[..., 2] = 1
        self.x, self.y, self.row = 4, 4, 0

    def wing(self, sp, wing, S, spare):
        """Arm and coverts as photographed, both faces; then every flight feather by itself. spare: rows to be left free below."""
        z = np.load(os.path.join(WP.C, sp + "_wing.npz"))
        al = z["al"].astype(np.float32) / 255
        w, Hs = al.shape[1], wing.Hs
        a = wing.pic((S["mesh"]["shell"][0], 0))[0]
        yy, xx = np.arange(al.shape[0])[:, None], np.arange(w)[None]
        solid = (xx > a - 4) & (yy > np.maximum(wing._le(np.arange(w))[None] - 0.004 * self.n, 2))
        pics = []
        for i, k in enumerate(("top", "low")):
            c = z[k].astype(np.float32) / 255
            hole = cv2.dilate(((al < 0.5) & solid & (yy < Hs) & (xx < wing.pic((S["mesh"]["shell"][1], 0))[0])).astype(np.uint8), np.ones((25, 25), np.uint8))
            for sh in (180, 360, 620, 900):                                   # bare root of the photographed wing: the next feathers outwards stand in
                src, sa = np.roll(c, -sh, 1), np.roll(al, -sh, 1)
                m = cv2.GaussianBlur((hole * (cv2.erode(sa, np.ones((15, 15), np.uint8)) > 0.9)).astype(np.float32), (0, 0), 6)[..., None]
                c = c * (1 - m) + src * m
                hole = hole * (sa < 0.9).astype(np.uint8)
            pics.append(c)
        d = (yy - wing._le(np.arange(w))[None]) / self.n * 100                # the two faces grow into one another round the leading edge
        k = smooth(3.0, 0.6, d + 0.9 * P.fbm(al.shape, 60, 21))[..., None]
        pics[1] = pics[1] * (1 - k) + pics[0] * k
        # the largest scale at which everything has room
        F = wing.F
        for q in np.arange(1.0, 0.4, -0.02):
            ss = min(1.0, q * 1.06)
            size = [(max(int(f["px"] * q * u), 40), max(int(f["wpx"] * (1 + 2 * wing.OVER) * q * u ** 0.5), 24), i, j) for i, f in enumerate(F) for j, u in enumerate((1.0, S.get("low_share", 0.72)))]
            size.sort(reverse=True)
            x, y, row = 4, 2 * int(Hs * ss) + 14, 0
            for h, w_, _, _ in size:
                if x + w_ + 6 > self.n:
                    x, y, row = 4, y + row + 6, 0
                row, x = max(row, h), x + w_ + 6
            if y + row + 6 + spare < self.n and w * ss <= self.n:
                break
        Hp = int(Hs * ss)
        wing.ss, wing.S, wing.Ht = Hp / Hs, self.n, Hp + 4
        W = int(w * wing.ss)
        for i, c in enumerate(pics):
            r = np.s_[i * (Hp + 4):i * (Hp + 4) + Hp, :W]
            p = cv2.resize(c[:Hs], (W, Hp), interpolation=cv2.INTER_AREA)
            self.rgb[r], self.al[r] = p, 1.0
            self.finish(r, p, S, 0.8 if i else 1.0, 0.0)
        self.x, self.y, self.row = 4, 2 * Hp + 14, 0
        for f in F:
            f["cell"] = [None, None]
        for h, w_, i, j in size:
            c, a = wing.feather_picture(F[i], pics[j], h, w_)
            x, y = self.room(w_, h)
            r = np.s_[y:y + h, x:x + w_]
            self.rgb[r], self.al[r] = c, a
            self.finish(r, c, S, 0.8 if j else 1.0, S.get("trans", 0.6))
            F[i]["cell"][j] = (x, y, w_, h)
        print("[atlas] scale", round(float(q), 2), "arm rows", Hp, "used", self.y + self.row, flush=True)

    def finish(self, r, c, S, k, trans):
        self.nrm[r] = P.relief(c, strength=S.get("relief", 1.0) * k)
        L = cv2.GaussianBlur(lum(c), (0, 0), 1.0)
        self.rou[r] = np.clip(S.get("rough", 0.80) + 0.25 * (cv2.GaussianBlur(L, (0, 0), 12) - L), 0.45, 0.95)
        self.trn[r] = trans

    def room(self, w, h):
        if self.x + w + 6 > self.n:
            self.x, self.y, self.row = 4, self.y + self.row + 6, 0
        assert self.y + h < self.n, "atlas full"
        x, y = self.x, self.y
        self.x += w + 6
        self.row = max(self.row, h)
        return x, y

    def cell(self, im, rough=0.8, trans=0.3, strength=1.0):
        """im: h, w, 5 (r, g, b, alpha, relief) as the feather bank has them, tip up. -> x, y, w, h"""
        h, w = im.shape[:2]
        x, y = self.room(w, h)
        c = WP.bleed(im[..., 2::-1].astype(np.float32).copy(), im[..., 3].astype(np.float32))
        r = np.s_[y:y + h, x:x + w]
        self.rgb[r], self.al[r], self.rou[r], self.trn[r] = c, im[..., 3], rough, trans
        self.nrm[r] = P.relief(c, strength=strength)
        return x, y, w, h

    def write(self, base):
        save(base, self.rgb, self.nrm, self.rou, None, self.al, self.trn)


def cards(mb, Pq, N, cell, n, w, mat=0, tag=0):
    """One feather: Pq, N (nv, nu, 3), row 0 the tip."""
    x, y, cw, ch = cell
    nv, nu = Pq.shape[:2]
    v, u = np.meshgrid(np.linspace(0, 1, nv), np.linspace(0, 1, nu), indexing="ij")
    uv = np.stack([(x + 0.5 + u * (cw - 1)) / n, 1 - (y + 0.5 + v * (ch - 1)) / n], -1)
    mb.add(Pq, uv, M.quads(nv, nu), mat, w, tag, N)


def whole(im, h, tip=0.55):
    """A scanned tail feather at h px with a clean outline: edges smoothed, end rounded."""
    k = h / im.shape[0]
    w = int(round(im.shape[1] * k))
    q = np.dstack([cv2.resize(im[..., i].astype(np.float32), (w, h), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC) for i in range(im.shape[2])])
    a = q[..., 3] > 0.5
    r = np.nonzero(a.any(1))[0]
    lo, hi = np.argmax(a, 1).astype(float), (w - 1 - np.argmax(a[:, ::-1], 1)).astype(float)
    y0 = r[0] + int(0.10 * h)                                                  # below the tip, where the full width is reached
    y1 = r[-1]
    yy = np.arange(h)
    lo[:y0], hi[:y0] = np.median(lo[y0:y0 + h // 8]), np.median(hi[y0:y0 + h // 8])
    lo, hi = (gaussian_filter1d(median_filter(v[:y1 + 1], h // 12 * 2 + 1, mode="nearest"), h / 40, mode="nearest") for v in (lo, hi))
    lo, hi = np.interp(yy, np.arange(y1 + 1), lo), np.interp(yy, np.arange(y1 + 1), hi)
    x = np.arange(w)[None]
    mid, half = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1)
    s = np.clip(np.abs(x - mid[:, None]) / half[:, None], 0, 1)
    d = np.minimum(np.minimum(x - lo[:, None], hi[:, None] - x), yy[:, None] - 2 - tip * half[:, None] * 2 * (1 - (1 - s ** 2.3) ** (1 / 2.3)))
    root = smooth(0.97, 0.90, yy / h)[:, None] * half[:, None] * 1.1                     # narrows to the quill
    d = np.minimum(d, root - np.abs(x - mid[:, None]) + 0.06 * w)
    c = WP.bleed(q[..., 2::-1].copy(), cv2.erode((q[..., 3] > 0.6).astype(np.float32), np.ones((5, 5), np.uint8)))[..., ::-1]
    return np.dstack([c, np.clip(d / 1.5 + 0.5, 0, 1), q[..., 4:]]).astype(np.float32)


def tail(mb, K, cells, t, sp_X, n, nv=7, nu=3):
    """t: names r1 (middle) .. rn, spread of the outermost (deg), root x, z, half width of the base, scale, shorter (share per feather)."""
    r = np.random.default_rng(4)
    names = t["names"]
    k = len(names)
    for side in (1, -1):
        for i, a in enumerate(names):
            idx = K.idx[a][0]
            L, Wd = (q * t.get("scale", 1.0) for q in K.vane[a])
            b = np.radians(t["spread"] * (i + 0.35) / k + r.normal(0, 0.6))
            dz = t.get("dz", 0.0011 * K.vane[names[0]][0])
            root = np.array([t["x"], side * t["base"] * (i + 0.3) / k, t["z"] - dz * i * 1.3 + (dz * 0.5 if side > 0 else 0)])
            L = L * (1 - t.get("shorter", [0] * k)[i]) * r.normal(1, 0.008)
            tip = root + np.array([-np.cos(b), side * np.sin(b), 0]) * L + [0, 0, -t.get("droop", 0.004) * i / k + t.get("pitch", 0) * L]
            Pq, N = A.blade(root[None], tip[None], (0, 0, 1), Wd, nv=nv, nu=nu, cx=K.cx[idx], arch=0.0004, camber=0.03, roll=0.02, mirror=side > 0)
            cards(mb, Pq[0], N[0], cells[a], n, W.body_weights(Pq, sp_X))


def wedge(prof, t):
    """The end of the body flattened into the root of the tail: no thicker there than the quills, and as wide as they are."""
    p = np.array([list(r) + [0.5] * (5 - len(r)) for r in prof], float)
    p = p[np.argsort(p[:, 0])]
    x0, zt, xe = t["x"] * 100, t["z"] * 100, p[0, 0]
    xs = x0 + t.get("wedge", 1.1) * (x0 - xe)                                  # where the flattening begins
    f = PchipInterpolator(p[:, 0], p[:, 1:])
    xx = np.concatenate([np.linspace(xe, xs, 9), p[p[:, 0] > xs + 0.02, 0]])
    q = f(xx)
    k = smooth(xs, xe, xx) ** 0.9
    th = t.get("quill", 0.05 * t["base"] * 100)
    wide = max(t["base"] * 100 * 1.05 + (x0 - xe) * np.tan(np.radians(t["spread"])) * 0.55, 0)
    q[:, 0], q[:, 1], q[:, 2], q[:, 3] = (q[:, i] * (1 - k) + v * k for i, v in enumerate((zt + th, zt - th, wide, 0.5)))
    return [(x, *r) for x, r in zip(xx, q)]


def tail_coverts(mb, B, t, L, n, weights, lv=0):
    """Upper and under tail coverts: three rows of soft feathers that run from the rump over the root of the tail, coloured by the skin they grow from. L: length of the tail in cm."""
    x0, xe, zt = t["x"] * 100, B.x0 + 0.02, t["z"] * 100
    nv, nu = ((7, 5), (4, 3), (3, 3))[lv]
    sp = np.tan(np.radians(t["spread"])) * 0.75
    f = B.f

    def surf(x, y, sg):
        """Height of the skin over x, y; behind its end the upper or lower face of the tail."""
        xc = np.maximum(x, xe)
        r = f(xc)
        top, bot, hw, mid = (r[..., i] for i in range(4))
        zc = bot + (top - bot) * mid
        c = np.sqrt(np.clip(1 - (np.abs(y) / np.maximum(hw * 1.02, 0.01)) ** 2, 0, 1))
        return np.where(sg > 0, zc + (top - zc) * c, zc - (zc - bot) * c), hw
    rng = np.random.default_rng(12)
    ln = t.get("coverts", 0.36) * L
    rows = ((0.0, 1.0, 7), (0.40, 0.72, 8), (0.80, 0.62, 9), (1.25, 0.60, 9)) if lv < 2 else ((0.0, 1.0, 5), (0.55, 0.8, 5))
    for sg in (1, -1):
        for k, (back, size, m) in enumerate(rows):
            for j in range(m):
                fr = ((j + 0.5) / m * 2 - 1) * (0.92 if k else 0.80) + rng.normal(0, 0.03)
                l_ = ln * size * rng.uniform(0.86, 1.10) * (1 - 0.35 * fr ** 2)
                tip = xe + back * ln - 0.80 * l_ - (0.12 * ln if k == 0 else 0)
                s = 1 - (1 - np.linspace(0, 1, nv)) ** 1.35
                x = (tip + 1.55 * l_) * (1 - s) + tip * s
                hw = f(np.maximum(x, xe))[:, 2]
                half = hw * 0.97 + np.maximum(xe - x, 0) * sp
                w = half / m * 1.75 * np.clip(1 - np.clip((s - 0.42) / 0.58, 0, 1) ** 2.4, 0, 1) ** 0.5
                w[-1] = half[-1] / m * 0.55
                u = np.linspace(-1, 1, nu)[None]
                y = fr * half[:, None] + w[:, None] * u
                X = np.repeat(x[:, None], nu, 1)
                z, _ = surf(X, np.clip(y, -hw[:, None], hw[:, None]), sg)
                z = z + (zt + sg * 0.012 * L / 18 - z) * smooth(xe + 0.02 * ln, xe - 0.18 * ln, X)       # down onto the vanes
                lift = (0.02 + 0.015 * k + 0.03 * smooth(0.0, 0.5, s)) * L / 18
                under = smooth(xe + 0.05 * ln, xe - 0.1 * ln, X) * ((0.02 if lv < 2 else 0.05) * L / 18 + (sg < 0) * t.get("dz", 0.0011 * L * CM) * 100 * len(t["names"]))      # below the whole fan, over the vanes, which arch a little
                P_ = np.stack([X, y, z + sg * (lift[:, None] * (1 - 0.35 * u ** 2) * (1 - 0.9 * smooth(0.5, 1, s))[:, None] + under)], -1) * CM
                N = np.cross(np.gradient(P_, axis=0), np.gradient(P_, axis=1))
                N = P.unit(N)
                N *= np.where(N[..., 2:] * sg < 0, -1, 1)
                # its picture: the skin under its root, drawn out to the tip
                xs = np.maximum(X[0:1] - (X[0:1] - X) * 0.62, xe + 0.12 * ln) + 0.25 * ln * smooth(0, 1, s)[:, None] * (k == 0)
                h2 = f(xs)[..., 2]
                th = np.arcsin(np.clip(np.abs(y) / np.maximum(half[:, None], 0.01), 0, 0.97))
                th = np.sign(y) * (th if sg > 0 else np.pi - th)
                uv = np.stack([B.s_of(xs) * B.W / n, 1 - (th + np.pi) / TAU * B.H / n], -1)
                mb.add(P_, uv, M.quads(nv, nu), 1, weights(P_), 0, N)


def bones(sp):
    """The bones of round one, unchanged (the falcon's are those of Tools/Falcon/falcon_stats.json)."""
    return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rigs.json")))[sp]


def build(sp):
    import flyspec
    S = flyspec.BIRDS[sp]
    ws = wingspec.WINGS[S.get("wing", sp)]
    rig = bones(sp)
    X, J = S["X"], S["J"]
    out = os.path.join(C, sp + "_flying")
    print("[fly2]", sp, flush=True)
    # ---- masked atlas
    pg = Plumage()
    wing = M.Wing(S.get("wing", sp), ws["mesh"], J)
    pg.wing(S.get("wing", sp), wing, ws, int(max(S.get("cells", {"": 0}).values())) + 330)
    K = S["bank"]() if "bank" in S else None
    cells = {}
    for a, h in S.get("cells", {}).items():
        im = K.im[K.idx[S.get("tail_from", {}).get(a, a)][0]].copy()
        if "tail_grade" in S:
            im[..., :3] = S["tail_grade"](im[..., :3])
        cells[a] = pg.cell(whole(im, h, S["tail"].get("tip", 0.55)), trans=S.get("tail_trans", 0.45))
    pg.write(out)
    # ---- the skin and its picture
    n = S.get("size", 2048)
    B = P.Polar(wedge(S["profile"], S["tail"]), S["dens"], n, int(n * 0.86), n, S.get("bumps", ()), S.get("power", (2.0, 2.0)))
    B.table()
    layers, rough, extra = S["paint"](B, photo)
    rgb = P.blend(layers, S.get("bands", 6))
    if extra:
        rgb = extra(B, rgb)
    nrm = P.relief(rgb, strength=S.get("body_relief", 1.0))
    if "contour" in S:                                                        # a white bird's feathers, which no photograph shows: drawn, softly
        q = S["contour"]
        size = np.interp(B.x, *np.array(q["size"], float).T).astype(np.float32)
        along = np.cumsum(-B.px / size) if B.px.mean() < 0 else -np.cumsum(B.px / size)
        hh, ss = P.contour(along[None] + 0 * B.arc, B.arc / size[None], seed=7, soft=q.get("soft", 0.5))
        k = (q.get("where", lambda B, rgb: np.ones(rgb.shape[:2], np.float32)))(B, rgb).astype(np.float32)
        rgb = np.clip(rgb * (1 + q.get("shade", 0.07) * ss * k)[..., None], 0, 0.92)
        nrm = P.add_normal(nrm, P.bump_map(hh * k, q.get("deep", 16)))
    full = lambda a, v=0.0: np.concatenate([a, np.full((n - a.shape[0], n) + a.shape[2:], v, np.float32)]).astype(np.float32)  # noqa: E731
    hrgb, hn, hr = full(rgb), full(nrm), full(rough, 0.5)
    hn[B.H:] = [0, 0, 1]
    y0 = B.H + 4
    e = S["eye"]
    k = n // 9
    pic, er = P.eye_picture(k, e["iris"], e.get("pupil", 0.45), e.get("limbus", 0.86))
    hrgb[y0:y0 + k, 4:4 + k], hr[y0:y0 + k, 4:4 + k] = pic, er
    lw, lh = n // 4, n // 24
    ln = P.fbm((lh, lw), 10, 3)[..., None]
    ramp = np.linspace(0, 1, lh)[:, None, None]
    rim, skin = (np.float32(c)[::-1] for c in (e["rim"], e["skin"]))
    hrgb[y0:y0 + lh, 12 + k:12 + k + lw] = (rim * (1 - smooth(0.35, 0.7, ramp)) + skin * smooth(0.35, 0.7, ramp)) * (1 + 0.10 * ln)
    hr[y0:y0 + lh, 12 + k:12 + k + lw] = 0.42
    fy = y0 + lh + 6                                                          # foot skin
    fh = n - fy - 4
    f0 = np.float32(S.get("foot", (0.5, 0.4, 0.1)))[::-1]
    fr = P.fbm((fh, n // 4), 26, 7)[..., None]
    g = np.indices((fh, n // 4))
    sc = (0.5 + 0.5 * np.cos(g[1] / (n / 170)) * np.cos(g[0] / (n / 210) + 1.4 * np.sin(g[1] / (n / 120)))) ** 0.6
    hrgb[fy:fy + fh, 12 + k:12 + k + n // 4] = f0 * (0.80 + 0.22 * sc[..., None] + 0.10 * fr)
    hn[fy:fy + fh, 12 + k:12 + k + n // 4] = P.relief(np.repeat((0.5 + 0.3 * sc)[..., None], 3, 2).astype(np.float32))
    cx = 12 + k + n // 4 + 8                                                   # claws
    hrgb[fy:fy + fh, cx:cx + 60] = np.float32(S.get("claw", (0.09, 0.08, 0.075)))[::-1]
    hr[fy:fy + fh, cx:cx + 60] = 0.4
    save(out + "_head", hrgb, hn, hr)
    # ---- meshes
    BW = lambda v: dict(W.body_weights(v, X))  # noqa: E731
    lods = ((1.0, (62, 14), (9, 3)), (0.58, (32, 9), (5, 2)), (0.28, (12, 5), (3, 2)), (0.36, (14, 6), (4, 2)))[:4 if sp in ("gannet", "kittiwake") else 3]      # the last one: for the flock
    for lv, (f, sh, fe) in enumerate(lods):
        mb = M.Mesh()
        for side in (1, -1):
            wing.shell(mb, side, *sh)
            if lv < 3:
                wing.coverts(mb, side, *((6, 5), (4, 3), (3, 3))[lv])
            wing.feathers(mb, side, *fe)
        if "tail" in S:
            tail(mb, K, cells, S["tail"], X, pg.n, *((9, 3), (5, 3), (3, 2), (3, 2))[lv])
            tail_coverts(mb, B, S["tail"], K.vane["r2"][0] * S["tail"].get("scale", 1.0) * 100, n, BW, min(lv, 2))
        if "more" in S:
            S["more"](mb, B, K, cells, pg.n, lv, BW)
        ns, nt = int(S.get("rings", 150) * f), int(S.get("around", 64) * (f ** 0.8)) // 2 * 2 + 1
        P.skin_mesh(mb, B, BW, np.linspace(0, 1, ns), nt, 1, (0, 0, n, B.H), n)
        c, no = B.spot(*e["at"], e["r"] * e.get("deep", 0.72))
        c = c * CM
        no = P.unit(no + np.array(e.get("look", (0.15, 0, 0)), float))
        for s in (1, -1):
            hw = {"head": 1.0}
            ax = no * [1, s, 1]
            cc = c * [1, s, 1]
            P.eyeball(mb, cc, ax, e["r"] * CM, (4, y0, k, k), n, hw, 1, nr=(8, 5, 3, 3)[lv], na=(28, 14, 8, 8)[lv])
            if lv < 2:
                P.lid(mb, cc, ax, e["r"] * CM, e.get("half", (0.95, 0.85)), e.get("thick", 0.10) * CM, (12 + k, y0, lw, lh), n, hw, 1, e.get("tilt", 0.0) * s, na=(36, 16)[lv], nb=(8, 5)[lv], corner=e.get("corner", 1.1), out=e.get("out", 1.0))
        if "feet" in S:
            S["feet"](mb, n, (12 + k, fy, n // 4, fh), (cx, fy, 60, fh), min(lv, 2))
        r = mb.save(out + ("", "_lod1", "_lod2", "_flock")[lv] + ".npz", S["mats"], [out, out + "_head"], rig, [b[0] for b in rig["bones"]])
        print("[fly2]", sp, "LOD", lv, r, "tris", flush=True)
    v = np.concatenate(mb.v)
    print("size", np.round(v.min(0), 3), np.round(v.max(0), 3))


if __name__ == "__main__":
    for s in sys.argv[1:]:
        build(s)
