"""The running water of the land as meshes: World/Water/Water_<i>_<j>.glb, one for each cell of 5625 m (i east, j south; metres, x east, y up, z south, world origin).
bl.py --cmd python3 waters.py

M_Stream: the surface of the streams, 2 m a step, lying in the bed that lowland.py's relief cuts along the same line (river_line): wider than the bed, so the banks cut its edge.
M_Fall: the falls down World.json falls[].path: several torn sheets that part at every ledge, spread and thin out below; to be drawn masked (textures/T_Fall_alpha.png).
COLOR_0 is data: R white water, G how thin the sheet has become (falls), B 0. UV0 in metres (u across, v along), falls: v in fall height."""
import json
import math
import os
import struct
import sys

import numpy as np
from scipy import ndimage
from PIL import Image

import common as C

W = os.path.join(C.OUT, "World.json")
OUT = os.path.join(C.OUT, "Water")
CELLS = 8


def smooth(a, s):
    k = int(4 * s + .5); w = np.exp(-.5 * (np.arange(-k, k + 1) / s) ** 2); w /= w.sum()
    return np.convolve(np.pad(a, k, mode="edge"), w, "valid")


def width(n, k):
    """pools and narrows along a stream"""
    s = np.arange(n) * 2.0
    return np.clip(1 + .34 * np.sin(s / 17.3 + k * 1.7) + .26 * np.sin(s / 41.0 + k * .9) + .22 * np.sin(s / 7.1 + k * 2.3) + .30 * np.sin(s / 11.9 + k * 3.1) * np.sin(s / 67. + k), .30, 2.2)


def river_line(r, k, feet=None):
    """the middle of stream k every 2 m: x, z, half width (the plunge pools under its falls are wide places); lowmaps.py draws the same line into Lines_8192"""
    p = np.array([q[:4] for q in r["pts"]], float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    if len(p) < 3 or d[-1] < 12:
        return None
    q = np.arange(0, d[-1], 2.)
    x, z, w = (np.interp(q, d, p[:, i]) for i in (0, 1, 3)); x, z = smooth(x, 3), smooth(z, 3)
    half = w / 2 * width(len(x), k)
    t = np.clip(np.arange(len(x)) / 40, 0, 1); half *= .12 + .88 * t * t * (3 - 2 * t)                      # it seeps out of wet ground and is a trickle for 80 m
    if feet is not None and len(feet):
        near = feet[(feet[:, 0] > x.min() - 30) & (feet[:, 0] < x.max() + 30) & (feet[:, 1] > z.min() - 30) & (feet[:, 1] < z.max() + 30)]
        for fx, fz, fw, drop in near:
            e2 = (x - fx) ** 2 + (z - fz) ** 2; R = 2.5 + .06 * min(drop, 60)
            half = np.maximum(half, (fw * .5 + 1.3 + .035 * min(drop, 60)) * np.exp(-e2 / (2 * R * R)))
    return x, z, half


def feet(J):
    return np.array([(f["path"][-1][0], f["path"][-1][1], f["w"], f["top"] - f["bottom"]) for f in J["falls"] if f.get("path") and f["path"][-1][2] > 1.5], float)


class Bag:
    def __init__(s): s.p, s.uv, s.c, s.f, s.n = [], [], [], [], 0

    def strip(s, P, UV, K):
        """P: rows x columns x 3"""
        a, b = P.shape[:2]; i = (np.arange(a - 1)[:, None] * b + np.arange(b - 1)[None]).ravel() + s.n
        s.f.append(np.stack([i, i + b, i + b + 1, i, i + b + 1, i + 1], 1).reshape(-1, 3)); s.p.append(P.reshape(-1, 3)); s.uv.append(UV.reshape(-1, 2)); s.c.append(K.reshape(-1, 3)); s.n += a * b


def write(path, bags):
    bufs, views, acc, prims, mats = [], [], [], [], []
    def put(a, target, **k):  # noqa: E301
        b = a.tobytes(); b += b"\0" * (-len(b) % 4)
        views.append(dict(buffer=0, byteOffset=sum(map(len, bufs)), byteLength=len(b), target=target)); bufs.append(b); acc.append(dict(bufferView=len(views) - 1, count=len(a), **k)); return len(acc) - 1
    for name, b in bags.items():
        if not b.n:
            continue
        p, uv, c, f = np.concatenate(b.p).astype("<f4"), np.concatenate(b.uv).astype("<f4"), np.concatenate(b.c), np.concatenate(b.f).astype("<u4")
        if name == "M_Stream":                                                               # faces up
            t = p[f]; up = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 1] < 0; f[up] = f[up][:, ::-1]
        t = p[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); ok = np.linalg.norm(fn, axis=1) > 1e-7; f, fn = f[ok], fn[ok]
        n = np.zeros_like(p)
        for q in range(3):
            np.add.at(n, f[:, q], fn)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); n[np.abs(n).sum(1) < .5] = (0, 1, 0)
        c = np.concatenate([np.clip(c, 0, 1), np.ones((len(c), 1))], 1); c = (c * 65535 + .5).astype("<u2")
        at = dict(POSITION=put(p, 34962, componentType=5126, type="VEC3", min=p.min(0).tolist(), max=p.max(0).tolist()), NORMAL=put(n.astype("<f4"), 34962, componentType=5126, type="VEC3"),
                  TEXCOORD_0=put(uv, 34962, componentType=5126, type="VEC2"), COLOR_0=put(c, 34962, componentType=5123, normalized=True, type="VEC4"))
        prims.append(dict(attributes=at, indices=put(f.ravel(), 34963, componentType=5125, type="SCALAR"), material=len(mats)))
        mats.append(dict(name=name, doubleSided=name == "M_Fall", pbrMetallicRoughness=dict(baseColorFactor=[.014, .017, .013, 1] if name == "M_Stream" else [.72, .76, .78, 1], metallicFactor=0, roughnessFactor=.06 if name == "M_Stream" else .55),
                         **(dict(alphaMode="MASK", alphaCutoff=.5) if name == "M_Fall" else {})))
        if name == "M_Fall":
            mats[-1]["pbrMetallicRoughness"]["baseColorTexture"] = dict(index=0)
    J = dict(asset=dict(version="2.0", generator="waters.py"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name="Water")], meshes=[dict(primitives=prims, name="Water")], materials=mats, bufferViews=views, accessors=acc,
             buffers=[dict(byteLength=sum(map(len, bufs)))])
    if "M_Fall" in bags and bags["M_Fall"].n:
        J.update(textures=[dict(source=0, sampler=0)], images=[dict(uri="textures/T_Fall_alpha.png")], samplers=[dict(wrapS=10497, wrapT=10497, magFilter=9729, minFilter=9987)])
    j = json.dumps(J, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b = b"".join(bufs)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(b)) + struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(b), b"BIN\0") + b)
    return sum(a["count"] for a in acc if a["type"] == "SCALAR") // 3


def fall(bag, f, rng, lower):
    """torn sheets down one fall. lower: water level it falls into"""
    p = np.array(f["path"], float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    st = .8; q = np.arange(0, s[-1] + st, st); x, z, y = (np.interp(q, s, p[:, i]) for i in range(3))
    if len(q) < 6:
        return
    drop = y[0] - y[-1]; w0 = f["w"]
    # where the face steps forward the water strikes a ledge: it breaks there and spreads
    run = np.hypot(np.gradient(x), np.gradient(z)) / st; ledge = np.clip((smooth(run, 2) - .42) / .3, 0, 1)
    hits = np.convolve(ledge, np.ones(9) / 9, "same")
    wide = np.empty(len(q)); wide[0] = w0 * .62
    for i in range(1, len(q)):
        wide[i] = wide[i - 1] + st * (.030 + .20 * ledge[i]) * (1 - wide[i - 1] / (w0 * 4.2 + 1.5))
    lx, lz = -f["dz"], f["dx"]
    n = int(np.clip(3 + w0 * 1.6 + drop / 22, 4, 11))                                             # sheets: one in the middle keeps together, the rest leave it one by one
    for k in range(n):
        mid = k == 0
        a = 0 if mid else int(rng.uniform(0, .55) ** 1.4 * len(q)); b = len(q) if mid or rng.random() < .6 else int(rng.uniform(.55, 1) * len(q))
        if b - a < 6:
            continue
        o = rng.uniform(-.5, .5) * (0 if mid else 1)
        wander = smooth(np.cumsum(rng.normal(0, .035, len(q))), 6); wander -= wander[a]
        cw = np.clip(wide * (.62 if mid else rng.uniform(.16, .42)), .22, None) * (1 + .35 * smooth(rng.normal(0, 1, len(q)), 3))
        cx = o * (wide - cw * .5) + wander * np.linspace(.2, 1, len(q))
        cols = 5; u = np.linspace(-1, 1, cols)
        lift = .10 + .10 * k / n + .5 * hits * rng.uniform(.2, 1) + (.45 if mid else .15) * np.sin(np.minimum(q / 6, 1) * math.pi)              # it stands off the rock under a lip
        A = cx[:, None] + u[None] * cw[:, None] / 2; out = lift[:, None] + .16 * (1 - u[None] ** 2) * cw[:, None] + smooth(rng.normal(0, .25, len(q)), 2)[:, None] * .3
        P = np.stack([x[:, None] + lx * A + f["dx"] * out, np.broadcast_to(y[:, None], A.shape), z[:, None] + lz * A + f["dz"] * out], -1)
        age = (q - q[a]) / max(drop, 14)
        thin = np.clip(.10 + .55 * age + (0 if mid else .16) + .20 * hits + .55 * np.abs(u[None]).repeat(len(q), 0).T ** 3 * .8, 0, 1).T if False else np.clip(.08 + .50 * age[:, None] + (0 if mid else .14) + .42 * np.abs(u[None]) ** 3 - .22 * ledge[:, None], 0, .95)
        thin = np.maximum(thin, np.clip(1 - (q - q[a])[:, None] / 1.2, 0, 1) * (0 if a == 0 else 1)); thin = np.maximum(thin, np.clip(1 - (q[b - 1] - q)[:, None] / 2.5, 0, 1) * (0 if b == len(q) else 1))
        UV = np.stack([A + 7.3 * k + f["x"] % 13, q[:, None].repeat(cols, 1)], -1)
        K = np.stack([np.ones_like(A), np.broadcast_to(thin, A.shape), np.zeros_like(A)], -1)
        bag.strip(P[a:b], UV[a:b], K[a:b])


def alpha_picture():
    """threads of falling water: 4 m across, 16 m down; the value says how thick it is there (masked where the sheet thins past it)"""
    n, m = 1024, 2048
    g = np.random.default_rng(5)
    def field(ky, beta, seed, lo=2):  # noqa: E301
        r = np.random.default_rng(seed); fy, fx = np.fft.fftfreq(m, 1 / m)[:, None], np.fft.rfftfreq(n, 1 / n)[None]; k = np.sqrt((fy * ky) ** 2 + fx ** 2)
        a = np.fft.irfft2((r.normal(size=k.shape) + 1j * r.normal(size=k.shape)) * np.where(k >= lo, np.maximum(k, 1) ** -beta, 0), (m, n)); return a / a.std()
    warp = (field(2., 2.2, 1) * 14).astype(int); J, I = np.mgrid[:m, :n]
    a = field(7., 1.05, 2, 4)[J, (I + warp) % n]; b = field(3.5, 1.2, 3, 3)[J, (I + warp) % n]; gap = field(1.2, 1.5, 4, 2)
    v = .5 + .20 * a + .13 * b + .10 * gap
    os.makedirs(os.path.join(OUT, "textures"), exist_ok=True)
    v = np.clip(v, 0, 1); c = np.clip(.80 + .10 * a, .55, 1)
    Image.fromarray((np.stack([c, c, c, v], 2) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, "textures", "T_Fall_alpha.png"))


def near_falls(T, x, z):
    return np.nonzero((T[:, 0] > x.min() - 20) & (T[:, 0] < x.max() + 20) & (T[:, 1] > z.min() - 20) & (T[:, 1] < z.max() + 20))[0]


def main():
    os.makedirs(OUT, exist_ok=True); alpha_picture()
    J = json.load(open(W)); H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); F = feet(J)
    def at(x, z):  # noqa: E301
        u, v = (x + C.S / 2) / C.CELL, (z + C.S / 2) / C.CELL; i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        i, j = np.clip(i, 0, C.N - 2), np.clip(j, 0, C.N - 2)
        return (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v
    SL = np.hypot(*np.gradient(ndimage.convolve1d(ndimage.convolve1d(H, [.2, .6, .2], axis=0), [.2, .6, .2], axis=1), C.CELL)).astype(np.float32)

    def steep_at(x, z):
        return ndimage.map_coordinates(SL, [(np.asarray(z) + C.S / 2) / C.CELL, (np.asarray(x) + C.S / 2) / C.CELL], order=1, mode="nearest")
    B = {}; km = joins = 0; FL = [f for f in J["falls"] if f.get("path") and len(f["path"]) > 3]; FT = np.array([(f["x"], f["z"]) for f in FL])
    bag = lambda x, z, m: B.setdefault((int((x + C.S / 2) // (C.S / CELLS)), int((z + C.S / 2) // (C.S / CELLS))), dict(M_Stream=Bag(), M_Fall=Bag()))[m]  # noqa: E731
    for k, r in enumerate(J["rivers"]):
        L = river_line(r, k, F)
        if L is None:
            continue
        x, z, half = L; tx, tz = np.gradient(x), np.gradient(z); m = np.maximum(np.hypot(tx, tz), 1e-6); nx, nz = -tz / m, tx / m
        deep = np.minimum(.35 + .30 * half, 1.1)
        g = np.minimum.reduce([at(x + nx * o * (half + .5), z + nz * o * (half + .5)) for o in (-1, 0, 1)])
        y = smooth(g, 1.2) - .50 * deep
        y = .5 * (np.minimum.accumulate(y) + np.maximum.accumulate(y[::-1])[::-1]); y = np.minimum(y, g - .25 * deep)
        s = np.arange(len(x)) * 2.; grad = np.clip(-np.gradient(y, 2.), 0, 3)
        # riffles: short steps, white where the water runs over them
        P_ = 5 + 3 * np.sin(k); saw = (s / P_ + .3 * np.sin(s / 13.)) % 1.; amp = np.minimum(.30, grad * P_ * .5) * np.clip((grad - .03) / .08, 0, 1)
        y = y + amp * (saw - .5) * .8
        white = np.clip((grad - .16) / .45, 0, 1) * (.10 + .65 * np.clip((np.abs(saw - .92) < .12) + (saw < .16), 0, 1)) + .40 * np.clip((grad - .5) / .6, 0, 1)      # dark water that breaks white at its steps; white all over only where it falls
        white = smooth(white, 1.3) if len(white) > 12 else white                                       # and no hard edge where it starts and stops
        steep = np.zeros(len(x), bool); mine = []                                                    # what falls is drawn by the falls, everything else by the stream: no stretch is left out
        for n_ in near_falls(FT, x, z):
            f = FL[n_]; d0, d1 = np.hypot(x - f["x"], z - f["z"]), np.hypot(x - f["x1"], z - f["z1"]); i0 = int(np.argmin(d0)); i1 = i0 + int(np.argmin(d1[i0:]))
            if d0[i0] < 16 and d1[i1] < 18 and i1 - i0 < 90:
                i0, i1 = max(i0 - 4, 0), min(max(i1, i0 + 1) + 4, len(x) - 1); steep[i0 + 1:i1] = True; mine.append((i0, i1, f["path"]))     # 8 m each way to swing from the bed to the lip and back
        u = np.array([-1, -.45, 0, .45, 1.]); w = half + np.minimum(.62, .25 + .45 * half)
        P = np.stack([x[:, None] + nx[:, None] * u * w[:, None], np.broadcast_to(y[:, None], (len(x), 5)), z[:, None] + nz[:, None] * u * w[:, None]], -1)
        gc = at(P[..., 0].ravel(), P[..., 2].ravel()).reshape(len(x), 5); cut = np.clip((1.15 - steep_at(P[..., 0].ravel(), P[..., 2].ravel()).reshape(len(x), 5).max(1, keepdims=True)) / .3, 0, 1); lift = .30 * (1 - cut); P[..., 1] = np.clip(P[..., 1], gc - .62 * deep[:, None] * cut + lift, gc - .42 * deep[:, None] * cut + lift)       # never under its bed, never over its banks; on ground over 45 degrees no bed is cut (view.Land.relief), so it runs on the rock
        UV = np.stack([u[None] * w[:, None] + k * 3.1, np.broadcast_to(s[:, None], (len(x), 5))], -1); K = np.stack([np.broadcast_to(np.clip(white, 0, 1)[:, None], (len(x), 5)), np.zeros((len(x), 5)), np.zeros((len(x), 5))], -1)
        mine.sort(key=lambda q: q[0]); link = []                                                      # from the stream to the lip, from one leap to the next, from the pool back to the stream
        tied = False
        for n_, (i0, i1, q) in enumerate(mine):
            if not tied:
                link.append(((x[i0], z[i0], y[i0]), (q[0][0], q[0][1], q[0][2]), half[i0]))
            t = mine[n_ + 1] if n_ + 1 < len(mine) and mine[n_ + 1][0] <= i1 + 7 else None; tied = t is not None; m_ = min(i1, len(x) - 1)
            if tied:                                                                                  # straight on from the pool to the next lip: no stream between them
                steep[i1 - 1:t[0] + 2] = True
            e = (t[2][0][0], t[2][0][1], t[2][0][2]) if tied else (x[m_], z[m_], y[m_]); link.append(((q[-1][0], q[-1][1], q[-1][2] + .1), e, half[m_] * 1.2))
        for p0, p1, hw in link:
            L_ = float(np.hypot(p1[0] - p0[0], p1[1] - p0[1]))
            if L_ < 1.2 or L_ > 60:
                continue
            n_ = max(3, int(L_ / 1.5)); t = np.linspace(-.6 / L_, 1 + .6 / L_, n_); cx, cz, cy = (p0[v] + (p1[v] - p0[v]) * t for v in range(3)); d_ = np.array([p1[0] - p0[0], p1[1] - p0[1]]) / L_; v = np.array([-1, -.45, 0, .45, 1.]) * (hw + .5)
            g_ = at(cx, cz); cy = np.maximum(g_ + .08 + .22 * np.clip((steep_at(cx, cz) - .85) / .3, 0, 1), cy - 1.5)                                      # on the ground: no bed is cut beside the river's own line
            gr = np.clip((p0[2] - p1[2]) / L_, 0, 2); bag(p0[0], p0[1], "M_Stream").strip(np.stack([cx[:, None] - d_[1] * v, np.broadcast_to(cy[:, None], (n_, 5)), cz[:, None] + d_[0] * v], -1), np.stack([np.broadcast_to(v, (n_, 5)) + k * 3.1, np.broadcast_to((t * L_)[:, None], (n_, 5))], -1), np.stack([np.full((n_, 5), np.clip(.25 + .65 * gr, 0, .9)), np.zeros((n_, 5)), np.zeros((n_, 5))], -1)); joins += 1
        a = 0
        cell = ((x + C.S / 2) // (C.S / CELLS)).astype(int) * 100 + ((z + C.S / 2) // (C.S / CELLS)).astype(int)
        for b in range(1, len(x) + 1):
            if b == len(x) or steep[b] != steep[a] or cell[b] != cell[a]:
                e = min(b + 1, len(x))
                if not steep[a] and e - a > 1:
                    bag(x[a], z[a], "M_Stream").strip(P[a:e], UV[a:e], K[a:e])
                a = b
        km += len(x) * 2 / 1000
    rng = np.random.default_rng(4); nf = 0
    for f in J["falls"]:
        if f.get("path") and len(f["path"]) > 3:
            fall(bag(f["x"], f["z"], "M_Fall"), f, rng, 0); nf += 1
    tot = {}
    for o in os.listdir(OUT):
        if o.endswith(".glb"):
            os.remove(os.path.join(OUT, o))
    for (i, j), b in sorted(B.items()):
        tot[f"Water_{i}_{j}.glb"] = write(os.path.join(OUT, f"Water_{i}_{j}.glb"), b)
    json.dump(tot, open(os.path.join(C.CACHE, "water_tris.json"), "w"))
    print(round(km), "km of streams,", nf, "falls,", joins, "joins of stream and fall,", len(tot), "files,", sum(tot.values()), "triangles", round(sum(os.path.getsize(os.path.join(OUT, q)) for q in tot) / 1e6), "MB")


if __name__ == "__main__":
    sys.exit(main())
