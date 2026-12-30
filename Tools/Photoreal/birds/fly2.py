"""Flying birds, second round: photographed wings (wingmesh.py) on one photographed skin (polar.py). Same bones, names and files as before.

    python3 fly2.py <species> ...       -> _cache/birds/<species>_flying*.npz + textures, for ship.py
"""
import json
import os
import sys

import cv2
import numpy as np

import avian as A
import birds as G
import flight as W
import polar as P
import wingmesh as M
import wingphoto as WP
import wingspec
from polar import CM, smooth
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

    def __init__(self, sp, n=4096):
        z = np.load(os.path.join(WP.C, sp + "_wing.npz"))
        self.n, H = n, z["top"].shape[0]
        self.H = H
        self.rgb, self.al = np.zeros((n, n, 3), np.float32), np.zeros((n, n), np.float32)
        self.rou, self.trn, self.nrm = np.full((n, n), 0.8, np.float32), np.zeros((n, n), np.float32), np.zeros((n, n, 3), np.float32)
        self.nrm[..., 2] = 1
        self.x, self.y, self.row = 4, 2 * H + 6, 0

    def wing(self, sp, wing, S):
        z = np.load(os.path.join(WP.C, sp + "_wing.npz"))
        al = z["al"].astype(np.float32) / 255
        H = self.H
        q = wing.pic(np.array([[a, b] for a, b in S["mesh"]["cover"]], float))
        yy, w = np.arange(H)[:, None], z["al"].shape[1]
        a, b = (wing.pic((v, 0))[0] for v in S["mesh"]["shell"])
        xx = np.arange(w)[None]
        solid = (xx > a - 4) & (xx < b) & (yy > np.maximum(wing._le(np.arange(w))[None] - 0.004 * self.n, 2)) & (yy < np.interp(np.arange(w), q[:, 0], q[:, 1])[None])
        behind = smooth(0, 0.03 * self.n, yy - np.interp(np.arange(w), q[:, 0], q[:, 1])[None])     # past the coverts: one layer of vane
        for i, k in enumerate(("top", "low")):
            c = z[k].astype(np.float32) / 255
            r = np.s_[i * H:(i + 1) * H, :w]
            for sh in (180, 360, 620, 900):                                   # bare root of the photographed wing: the next feathers outwards stand in
                hole = cv2.dilate(((al < 0.5) & solid).astype(np.uint8), np.ones((25, 25), np.uint8)) if sh == 180 else hole
                src, sa = np.roll(c, -sh, 1), np.roll(al, -sh, 1)
                k = cv2.GaussianBlur((hole * (cv2.erode(sa, np.ones((15, 15), np.uint8)) > 0.9)).astype(np.float32), (0, 0), 6)[..., None]
                c = c * (1 - k) + src * k
                hole = hole * (sa < 0.9).astype(np.uint8)
            self.rgb[r], self.al[r] = c, np.maximum(al, solid)
            self.nrm[r] = P.relief(c, strength=S.get("relief", 1.0) * (0.8 if i else 1.0))
            L = cv2.GaussianBlur(lum(c), (0, 0), 1.0)
            self.rou[r] = np.clip(S.get("rough", 0.80) + 0.25 * (cv2.GaussianBlur(L, (0, 0), 12) - L), 0.45, 0.95)
            self.trn[r] = behind * S.get("trans", 0.6)

    def cell(self, im, rough=0.8, trans=0.3, strength=1.0):
        """im: h, w, 5 (r, g, b, alpha, relief) as the feather bank has them, tip up. -> x, y, w, h"""
        h, w = im.shape[:2]
        if self.x + w + 6 > self.n:
            self.x, self.y, self.row = 4, self.y + self.row + 6, 0
        assert self.y + h < self.n, "atlas full"
        x, y = self.x, self.y
        self.x += w + 6
        self.row = max(self.row, h)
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
            dz = t.get("dz", 0.0008)
            root = np.array([t["x"], side * t["base"] * (i + 0.3) / k, t["z"] - dz * i * 1.3 + (dz * 0.5 if side > 0 else 0)])
            L = L * (1 - t.get("shorter", [0] * k)[i]) * r.normal(1, 0.008)
            tip = root + np.array([-np.cos(b), side * np.sin(b), 0]) * L + [0, 0, -t.get("droop", 0.004) * i / k + t.get("pitch", 0) * L]
            Pq, N = A.blade(root[None], tip[None], (0, 0, 1), Wd, nv=nv, nu=nu, cx=K.cx[idx], arch=t.get("arch", -0.003), camber=0.05, roll=0.06, mirror=side > 0)
            cards(mb, Pq[0], N[0], cells[a], n, W.body_weights(Pq, sp_X))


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
    pg = Plumage(S.get("wing", sp))
    wing = M.Wing(S.get("wing", sp), ws["mesh"], J)
    pg.wing(S.get("wing", sp), wing, ws)
    K = S["bank"]() if "bank" in S else None
    cells = {}
    for a, h in S.get("cells", {}).items():
        im = K.im[K.idx[a][0]].copy()
        if "tail_grade" in S:
            im[..., :3] = S["tail_grade"](im[..., :3])
        w = int(round(im.shape[1] * h / im.shape[0]))
        cells[a] = pg.cell(np.dstack([cv2.resize(im[..., i].astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) for i in range(im.shape[2])]), trans=S.get("tail_trans", 0.45))
    pg.write(out)
    # ---- the skin and its picture
    n = S.get("size", 2048)
    B = P.Polar(S["profile"], S["dens"], n, int(n * 0.86), n, S.get("bumps", ()), S.get("power", (2.0, 2.0)))
    B.table()
    layers, rough, extra = S["paint"](B, photo)
    rgb = P.blend(layers, S.get("bands", 6))
    if extra:
        rgb = extra(B, rgb)
    nrm = P.relief(rgb, strength=S.get("body_relief", 1.0))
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
            wing.feathers(mb, side, *fe)
        if "tail" in S:
            tail(mb, K, cells, S["tail"], X, pg.n, *((7, 3), (4, 3), (3, 2), (3, 2))[lv])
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
