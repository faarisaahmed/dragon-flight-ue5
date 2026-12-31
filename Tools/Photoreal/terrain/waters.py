"""The running water of the land as meshes: World/Water/Water_<i>_<j>.glb, one for each cell of 5625 m (i east, j south; metres, x east, y up, z south, world origin).
bl.py --cmd python3 waters.py

M_Stream: the surface of the streams, 2 m a step, lying in the bed that lowland.py's relief cuts along the same line (river_line): wider than the bed, so the banks cut its edge.
M_Fall: the falls, as threads that follow the rock measured by fallpath.py: they fly, strike the ledges, whiten and part there, and hang in front of a thin veil; to be drawn masked (textures/T_Fall_alpha.png).
It also writes bed_placements.json: the stones in the beds, on the banks and round the pools (same rows as field_placements.json).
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
    return np.clip(1 + .34 * np.sin(s / 17.3 + k * 1.7) + .26 * np.sin(s / 41.0 + k * .9) + .22 * np.sin(s / 7.1 + k * 2.3) + .30 * np.sin(s / 11.9 + k * 3.1) * np.sin(s / 67. + k), .30, 1.8)


def river_line(r, k, feet=None):
    """the middle of stream k every 2 m: x, z, half width (the plunge pools under its falls are wide places); lowmaps.py draws the same line into Lines_8192"""
    p = np.array([q[:4] for q in r["pts"]], float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    if len(p) < 3 or d[-1] < 12:
        return None
    q = np.arange(0, d[-1], 2.)
    x, z, w = (np.interp(q, d, p[:, i]) for i in (0, 1, 3)); x, z = smooth(x, 3), smooth(z, 3)
    half = w / 2 * width(len(x), k); half = np.where(half > .8, .8 + (half - .8) * .62, half)
    t = np.clip(np.arange(len(x)) / 40, 0, 1); half *= .12 + .88 * t * t * (3 - 2 * t)                      # it seeps out of wet ground and is a trickle for 80 m
    if len(x) > 20:                                                                    # no ditch: it swings from side to side of its bed and its banks are uneven, stone by stone
        g = np.random.default_rng(5000 + k); n_ = len(x); e = np.clip(np.minimum(np.arange(n_), np.arange(n_)[::-1]) / 8., 0, 1); a, b = np.gradient(x), np.gradient(z); m = np.maximum(np.hypot(a, b), 1e-6); s_ = (2.2 * smooth(g.normal(0, 1, n_), 2.) + 2.6 * (smooth(g.normal(0, 1, n_), 4.) if n_ > 30 else 0)) * np.clip(half, .25, 1.5) * e
        s_ = np.clip(s_, -2.4, 2.4); x, z = x - b / m * s_, z + a / m * s_; half = half * np.clip(1 + .62 * smooth(g.normal(0, 1, n_), 1.1), .5, 1.7)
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


def fall(bag, f, rng, faces):
    """threads of water that come down one fall. Each leaves the lip in the stream's bed, flies clear, strikes what stands out below it (fallpath.py has measured the rock behind), whitens, spreads, parts and
    runs on where the face recedes; between them the wet rock shows. Behind them hangs a thin veil. Without measurements the traced middle line stands for the face."""
    p = np.array(f["path"], float); st = .5 if f["top"] - f["bottom"] < 14 else .75; key = f"{f['x']:.1f}_{f['z']:.1f}"; w0 = f["w"]; top, foot = p[0, 2], p[-1, 2]; drop = top - foot
    if drop < 2.5:
        return
    ys = np.arange(top, foot + st * .5, -st); ys = np.r_[ys[:-1] if len(ys) > 3 else ys, foot]
    if faces is not None and key + "_a" in faces:
        fy, fl, A = faces[key + "_y"], faces[key + "_l"], faces[key + "_a"]; x0, z0, dx, dz, _, sb = faces[key + "_d"]; A = np.stack([np.interp(-ys, -fy, A[:, k]) for k in range(len(fl))], 1); half = float(fl[-1])
    else:
        x0, z0, dx, dz = p[0, 0], p[0, 1], f["dx"], f["dz"]; m = (p[:, 0] - x0) * dx + (p[:, 1] - z0) * dz; fl = np.linspace(-1, 1, 7) * (w0 * 1.5 + 2.4); half = float(fl[-1]); A = np.repeat(np.interp(-ys, -p[:, 2], m)[:, None], 7, 1); sb = 0.
    A = np.maximum(A, A.max() - 60); n = len(ys); dl = float(fl[1] - fl[0]); mid = len(fl) // 2; near_ = lambda i, l: np.interp(l, fl, A[i])  # noqa: E731
    lip = np.array([p[0, 0] - x0, p[0, 1] - z0]) @ np.array([dx, dz])                              # the brow, a step behind the edge
    todo = [(0, rng.uniform(-.28, .28) * w0 if k else 0., (.62 if k == 0 else rng.uniform(.16, .40)) * max(w0 * .62, .7), None, None, 0) for k in range(int(np.clip(2 + w0 * 1.1, 3, 7)))]; made = 0; area = 0.
    side = np.array([-dz, dx]); led = set(np.cumsum(np.clip(rng.lognormal(2.0, .45, 40), 3.5, 16) / st).astype(int).tolist())                    # small ledges that run across the face, too fine for the measurements

    def ribbon(L, O, Y, Wd, Th, Wh, salt):
        """rows of three across, turned to lie flat on the way the thread takes"""
        L, O, Y, Wd, Th, Wh = (np.array(q, float) for q in (L, O, Y, Wd, Th, Wh)); L = smooth(L, 1.1) if len(L) > 8 else L; m = len(L); u = np.array([-1, -.4, .4, 1.]); a = L[:, None] + u * Wd[:, None] / 2; o = O[:, None] + .14 * Wd[:, None] * (1 - u ** 2)
        P = np.stack([x0 + dx * o + side[0] * a, np.broadcast_to(Y[:, None], a.shape), z0 + dz * o + side[1] * a], -1); s = np.r_[0, np.cumsum(np.hypot(np.diff(Y), np.diff(O)))]; UV = np.stack([a + salt, np.broadcast_to(s[:, None] + salt * 3.1, a.shape)], -1)
        t = np.clip(Th[:, None] + .30 * np.abs(u) ** 3, 0, .95); e = np.clip(np.minimum(np.arange(m) + (3 if L_ > 0 else 0), np.arange(m)[::-1] + 1) / 3., 0, 1); t = np.maximum(t, 1 - e[:, None] * (1 - t)) if L_ == 0 else np.maximum(t, 1 - np.clip(np.arange(m)[::-1] / 3. + .4, 0, 1)[:, None] * (1 - t))
        bag.strip(P, UV, np.stack([np.broadcast_to(Wh[:, None], a.shape), np.clip(t, 0, 1), np.zeros_like(a)], -1))
    while todo and made < 34:
        i0, l, wd, o, v, gen = todo.pop(0); made += 1; L_ = 1 if i0 == 0 else 0; Ls, Os, Ys, Ws, Ts, Whs = [], [], [], [], [], []; fly = None; vl = 0.; fresh = 1.; age = 0.; salt = float(rng.uniform(0, 40))
        if i0 == 0:                                                                                 # over the brow out of the bed
            Ls += [l * .8, l * .9]; Os += [lip - 1.2, lip]; Ys += [top + .02, top]; Ws += [wd, wd]; Ts += [.05, .05]; Whs += [.35, .6]; o = max(lip + .25, near_(0, l) + .1)
        for i in range(max(i0, 1), n):
            fc = float(near_(i, l)); hit = False
            if fly is not None:
                h = fly[1] - ys[i]; s_ = fly[0] + fly[2] * math.sqrt(2 * max(h, 0) / 9.8); vl *= .97
                if fc >= s_ - .05:
                    hit = h > .8; o = fc + .07; power = h; fly = None
                else:
                    o = max(s_, fc + .07)
            if fly is None and not hit:
                if o - fc > .35:                                                                  # the rock goes back under it: it leaves with what speed it has
                    fly = (o, ys[i - 1], float(np.clip(.7 + .10 * age ** .5, .7, 1.9)) * rng.uniform(.8, 1.15)); o = max(o, fc + .07)
                else:
                    o = fc + .07; g = float(near_(i, l + .5) - near_(i, l - .5)); vl = .80 * vl + .20 * np.clip(-1.0 * g, -1.2, 1.2)      # it finds the hollows of the face
            if not hit and fly is None and i in led and rng.random() < .75:
                hit = True; power = rng.uniform(1.5, 5.); o = o + .12
            if hit:
                fresh = 1.; vl += rng.normal(0, .30) * min(power / 6, 1.2); wd = min(wd * rng.uniform(1.05, 1.35), .55 * w0 + .8)
                for _ in range(int(rng.random() < min(.25 + power * .08, .8)) + int(rng.random() < min(power * .03, .4))):
                    if gen < 4:
                        todo.append((i, l + rng.normal(0, .35) * wd, wd * rng.uniform(.30, .62), o, rng.normal(0, .45), gen + 1))
            if i == max(i0, 1) and v is not None:
                vl = v
            l = float(np.clip(l + vl * st, -half * .96, half * .96)); fresh *= .95 if fly is None else .90; age += st
            Ls.append(l); Os.append(o); Ys.append(ys[i]); Ws.append(max(wd * (1 + .16 * rng.normal()), .10) * (1 + (.012 * age if fly is not None else 0))); Ts.append(np.clip(.44 - .34 * fresh + .010 * age + .05 * gen, .06, .74)); Whs.append(1.)
            if wd < .13 or (gen > 1 and rng.random() < .012) or (gen == 0 and made > 2 and rng.random() < .004):
                break
        if len(Ls) > 4:
            ribbon(Ls, Os, Ys, Ws, Ts, Whs, salt); area += sum(Ws) * st
    # the veil: drops blown off, wide and mostly holes
    for q in range(2):
        l0 = np.cumsum(rng.normal(0, .05, n)); wide = np.interp(ys, [foot, top], [min(w0 * 1.7 + .6, half * 1.7), w0 * .5]) * (1 + .15 * smooth(rng.normal(0, 1, n), 3) if n > 26 else 1); o_ = np.maximum.accumulate(np.array([max(near_(i, -wide[i] * .3), near_(i, 0), near_(i, wide[i] * .3)) for i in range(n)])) if False else np.array([max(near_(i, -wide[i] * .3), near_(i, 0), near_(i, wide[i] * .3)) for i in range(n)])
        if n > 6:
            L_ = 1; ribbon(l0, np.maximum(smooth(o_, 1.) if n > 8 else o_, o_) + .16 + .1 * q, ys, wide, np.clip(np.interp(ys, [foot, top], [.60, .74]) + .05 * q, 0, .95), np.ones(n), float(rng.uniform(0, 40)))


STONE = ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c", "boulder_angular_a", "boulder_angular_c", "boulder_split_b"]


def stones(out, rng, x, z, nx, nz, half, grad, at):
    """what the water has left in its bed and along it: gravel is the ground's own, these are the stones of 0.2 to 1.6 m, more and larger where it is steep"""
    g = np.clip(smooth(grad, 3) if len(grad) > 26 else grad, 0, 1.2); lam = 2. * (.22 + .22 * np.minimum(half, 3) + 1.1 * np.clip(g, 0, .6)) * (half > .28); i = np.repeat(np.arange(len(x)), rng.poisson(lam * np.clip(1 + .9 * np.sin(np.arange(len(x)) / 9. + x[0]), .15, 2)))
    if len(i):
        s = np.where(rng.random(len(i)) < .7, rng.choice([-1., 1.], len(i)) * (half[i] * rng.uniform(.75, 1.15, len(i)) + rng.exponential(.45, len(i))), rng.uniform(-.8, .8, len(i)) * half[i]); d = np.clip(rng.lognormal(-.62, .52, len(i)) * (.75 + .9 * g[i]), .25, 2.2); a = rng.uniform(-1, 1, len(i)); X, Z = x[i] + nx[i] * s + nz[i] * a, z[i] + nz[i] * s - nx[i] * a; out.append(np.c_[X, Z, at(X, Z) - .26 * d, d])


def pool(out, rng, f, at):
    """blocks that lie round the foot of a fall: large ones, thrown out in front of it, none where it strikes"""
    q = f["path"][-1]; dr = f["top"] - f["bottom"]; n = int(np.clip(10 + dr * .9, 12, 60)); r = f["w"] * .8 + 1.2 + rng.exponential(1.8 + .06 * dr, n); a = rng.normal(0, 1.25, n) * 1.1; dx, dz = f["dx"], f["dz"]; X, Z = q[0] + r * (dx * np.cos(a) - dz * np.sin(a)), q[1] + r * (dz * np.cos(a) + dx * np.sin(a)); d = np.clip(rng.lognormal(-.35, .55, n) * (.6 + min(dr, 40) / 50), .25, 3.0); Y = at(X, Z); ok = np.abs(Y - q[2]) < 5; out.append(np.c_[X, Z, Y - .30 * d, d][ok])


def lay(out, J):
    """-> bed_placements.json, clear of houses and paths"""
    import lowmaps
    import world
    R = np.concatenate(out); yard = world.houses(2.5); j, i = np.clip((R[:, 1] + C.S / 2) / C.CELL, 0, C.N - 1).astype(int), np.clip((R[:, 0] + C.S / 2) / C.CELL, 0, C.N - 1).astype(int); R = R[~yard[j, i] & (R[:, 2] > -.6)]; rng = np.random.default_rng(6); size = []
    for p in STONE:
        with open(os.path.join(C.ROOT, "Data/Photoreal/Cliffs", p + ".glb"), "rb") as fh:
            fh.read(12); n, _ = struct.unpack("<II", fh.read(8)); g = json.loads(fh.read(n)); a = [g["accessors"][q["attributes"]["POSITION"]] for m in g["meshes"] for q in m["primitives"]]; size.append(max(max(q["max"][k] for q in a) - min(q["min"][k] for q in a) for k in range(3)))
    k = rng.integers(0, len(STONE), len(R)); rows = [[round(float(r[0]), 2), round(float(r[1]), 2), round(float(r[2]), 2), int(rng.integers(360)), round(float(r[3] / size[q]), 3), int(q)] for r, q in zip(R, k)]; rows = lowmaps.clear_paths(rows, 1.2)
    json.dump(dict(version=1, note="Tools/Photoreal/terrain/waters.py: stones in the beds of the streams, on their banks and round the pools. Rows as in field_placements.json: x, z, y of the pivot (already sunk), yaw degrees, scale, index into pieces.", pieces=STONE, rows=rows), open(os.path.join(C.OUT, "bed_placements.json"), "w"), separators=(",", ":")); print(len(rows), "stones in the beds")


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
    B = {}; BED = []; km = joins = 0; FL = [f for f in J["falls"] if f.get("path") and len(f["path"]) > 3]; FT = np.array([(f["x"], f["z"]) for f in FL])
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
        white = np.clip((grad - .11) / .33, 0, 1) * (.26 + .60 * np.clip((np.abs(saw - .92) < .12) + (saw < .16), 0, 1)) + .38 * np.clip((grad - .42) / .5, 0, 1)      # dark water that breaks white at its steps; white all over only where it falls
        white = smooth(white, 1.3) if len(white) > 12 else white                                       # and no hard edge where it starts and stops
        steep = np.zeros(len(x), bool); mine = []                                                    # what falls is drawn by the falls, everything else by the stream: no stretch is left out
        for n_ in near_falls(FT, x, z):
            f = FL[n_]; d0, d1 = np.hypot(x - f["x"], z - f["z"]), np.hypot(x - f["x1"], z - f["z1"]); i0 = int(np.argmin(d0)); i1 = i0 + int(np.argmin(d1[i0:]))
            if d0[i0] < 16 and d1[i1] < 18 and i1 - i0 < 90:
                i0, i1 = max(i0 - 4, 0), min(max(i1, i0 + 1) + 4, len(x) - 1); steep[i0 + 1:i1] = True; mine.append((i0, i1, f["path"]))     # 8 m each way to swing from the bed to the lip and back
        u = np.array([-1, -.62, -.28, 0, .28, .62, 1.]); nc = len(u); rg = np.random.default_rng(9000 + k); rag = lambda: 1 + .30 * smooth(rg.normal(0, 1, len(x)), 1.3) if len(x) > 12 else np.ones(len(x))  # noqa: E731
        run = 1 - .42 * np.clip((grad - .22) / .5, 0, 1)                                              # where it is steep it goes between the stones, narrower and broken
        w = half * run + np.minimum(.42, .20 + .30 * half); wl, wr = np.clip(w * rag(), .22, w * 1.3), np.clip(w * rag(), .22, w * 1.3); off_ = np.where(u[None] < 0, -u[None] * -wl[:, None], u[None] * wr[:, None])
        P = np.stack([x[:, None] + nx[:, None] * off_, np.broadcast_to(y[:, None], (len(x), nc)), z[:, None] + nz[:, None] * off_], -1)
        gc = at(P[..., 0].ravel(), P[..., 2].ravel()).reshape(len(x), nc); cut = np.clip((1.15 - steep_at(P[..., 0].ravel(), P[..., 2].ravel()).reshape(len(x), nc).max(1, keepdims=True)) / .3, 0, 1); lift = .30 * (1 - cut); P[..., 1] = np.clip(P[..., 1], gc - .62 * deep[:, None] * cut + lift, gc - .42 * deep[:, None] * cut + lift)       # never under its bed, never over its banks; on ground over 45 degrees no bed is cut (view.Land.relief), so it runs on the rock
        lump = rg.normal(0, 1, (len(x), nc)); lump = (lump + np.roll(lump, 1, 0) + np.roll(lump, 1, 1)) / 1.73; P[..., 1] += lump * np.clip(.012 + .10 * grad, 0, .07)[:, None] * (np.abs(u) < .9)
        pat = np.clip(.55 + .75 * lump, 0, 1.7); foam = np.zeros(len(x))
        for fx, fz, fw, dr in (F[(np.abs(F[:, 0] - x.mean()) < np.ptp(x) / 2 + 20) & (np.abs(F[:, 1] - z.mean()) < np.ptp(z) / 2 + 20)] if len(F) else []):
            foam = np.maximum(foam, np.exp(-((x - fx) ** 2 + (z - fz) ** 2) / (2 * (1.5 + .05 * min(dr, 60)) ** 2)) * min(1., .35 + dr / 30))       # the pool under a fall is white where it strikes, dark at its rim
        UV = np.stack([off_ + k * 3.1, np.broadcast_to(s[:, None], (len(x), nc))], -1); K = np.stack([np.clip(np.clip(white, 0, 1)[:, None] * pat + foam[:, None] * (1 - .55 * u[None] ** 2) * (.6 + .4 * pat), 0, 1), np.zeros((len(x), nc)), np.zeros((len(x), nc))], -1)
        stones(BED, rg, x, z, nx, nz, half, grad, at)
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
            n_ = max(3, int(L_ / 1.5)); t = np.linspace(-.6 / L_, 1 + .6 / L_, n_); cx, cz, cy = (p0[v] + (p1[v] - p0[v]) * t for v in range(3)); d_ = np.array([p1[0] - p0[0], p1[1] - p0[1]]) / L_; v = np.array([-1, -.45, 0, .45, 1.]) * (min(hw, 2.2) * .8 + .3)
            g_ = at(cx, cz); cy = np.maximum(g_ + .08 + .22 * np.clip((steep_at(cx, cz) - .85) / .3, 0, 1), cy - 1.5)                                      # on the ground: no bed is cut beside the river's own line
            gr = np.clip((p0[2] - p1[2]) / L_, 0, 2); wv = np.clip(1 + .28 * smooth(rg.normal(0, 1, n_), 1.) if n_ > 9 else np.ones(n_), .45, 1.5) * (.55 + .45 * np.minimum(1, np.minimum(np.arange(n_), np.arange(n_)[::-1]) / 2.)); sw = .5 * min(hw, 1.6) * np.sin(np.arange(n_) * .55 + k) * np.clip(np.minimum(np.arange(n_), np.arange(n_)[::-1]) / 3., 0, 1); a_ = v[None] * wv[:, None] + sw[:, None]
            bag(p0[0], p0[1], "M_Stream").strip(np.stack([cx[:, None] - d_[1] * a_, np.broadcast_to(cy[:, None], (n_, 5)), cz[:, None] + d_[0] * a_], -1), np.stack([a_ + k * 3.1, np.broadcast_to((t * L_)[:, None], (n_, 5))], -1), np.stack([np.clip((.06 + .42 * gr) * (.6 + .5 * rg.normal(0, 1, (n_, 5))), 0, .8), np.zeros((n_, 5)), np.zeros((n_, 5))], -1)); joins += 1
        a = 0
        cell = ((x + C.S / 2) // (C.S / CELLS)).astype(int) * 100 + ((z + C.S / 2) // (C.S / CELLS)).astype(int)
        for b in range(1, len(x) + 1):
            if b == len(x) or steep[b] != steep[a] or cell[b] != cell[a]:
                e = min(b + 1, len(x))
                if not steep[a] and e - a > 1:
                    bag(x[a], z[a], "M_Stream").strip(P[a:e], UV[a:e], K[a:e])
                a = b
        km += len(x) * 2 / 1000
    rng = np.random.default_rng(4); nf = 0; ff = os.path.join(C.OUT if os.environ.get("WORLD_DIR") else C.CACHE, "fall_faces.npz"); faces = dict(np.load(ff)) if os.path.exists(ff) else None
    for f in J["falls"]:
        if f.get("path") and len(f["path"]) > 3:
            fall(bag(f["x"], f["z"], "M_Fall"), f, rng, faces); nf += 1; q = f["path"][-1]; pool(BED, rng, f, at)
    tot = {}
    for o in os.listdir(OUT):
        if o.endswith(".glb"):
            os.remove(os.path.join(OUT, o))
    for (i, j), b in sorted(B.items()):
        tot[f"Water_{i}_{j}.glb"] = write(os.path.join(OUT, f"Water_{i}_{j}.glb"), b)
    json.dump(tot, open(os.path.join(C.CACHE, "water_tris.json"), "w")); lay(BED, J)
    print(round(km), "km of streams,", nf, "falls,", joins, "joins of stream and fall,", len(tot), "files,", sum(tot.values()), "triangles", round(sum(os.path.getsize(os.path.join(OUT, q)) for q in tot) / 1e6), "MB")


if __name__ == "__main__":
    sys.exit(main())
