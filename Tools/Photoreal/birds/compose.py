"""Puts finished meshes together: flock birds cut at the shoulders, rows of birds, a bird on its nest. -> npz for glb.py

    python3 compose.py flock gannet | row | nest
"""
import json
import os
import sys

import numpy as np

import avian as A
from avian import smooth, unit, fbm, TAU

CM = 0.01
ark = np.array


def load(name):
    z = np.load(os.path.join(A.CACHE, name + ".npz"))
    return {k: z[k] for k in z.files if k != "meta"}, json.loads(str(z["meta"]))


def merge(parts, out):
    """parts: (name, yaw deg, (x, y, z), scale)."""
    V, N, U, F, M, mats, tex, n = [], [], [], [], [], [], [], 0
    for name, yaw, at, k in parts:
        d, m = load(name)
        c, s = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
        R = ark([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        ids = []
        for a, t in zip(m["mats"], m["tex"]):
            if t not in tex:
                mats.append(a)
                tex.append(t)
            ids.append(tex.index(t))
        V.append(d["v"] @ R.T * k + at)
        N.append(d["n"] @ R.T)
        U.append(d["uv"])
        F.append(d["f"] + n)
        M.append(ark(ids)[d["m"]])
        n += len(d["v"])
    save(out, np.concatenate(V), np.concatenate(N), np.concatenate(U), np.concatenate(F), np.concatenate(M), mats, tex)


def save(out, v, n, uv, f, m, mats, tex):
    np.savez(os.path.join(A.CACHE, out + ".npz"), v=v.astype(np.float32), n=n.astype(np.float32), uv=uv.astype(np.float32), f=f.astype(np.int32), m=m.astype(np.int32), W=np.zeros((len(v), 0)),
             meta=json.dumps(dict(mats=mats, tex=tex, bones=[])))
    print(out, len(f), "tris", np.round(np.ptp(v, 0), 3), flush=True)


def flock(name, shoulder):
    d, m = load(name + "_flying_flock")
    for t, part in enumerate(("body", "wing_l", "wing_r")):
        o = ark([0, 0, 0] if t == 0 else [shoulder[0], shoulder[1] * (1 if t == 1 else -1), shoulder[2]], float)
        keep = d["tag"] == t
        ix = np.cumsum(keep) - 1
        f = d["f"][keep[d["f"]].all(1)]
        save(f"{name}_{part}", d["v"][keep] - o, d["n"][keep], d["uv"][keep], ix[f], np.zeros(len(f), int), m["mats"], m["tex"])


def row():
    """Seven guillemots shoulder to shoulder, as they stand on a ledge; +X is away from the wall."""
    rng = np.random.default_rng(3)
    y, parts = -0.42, []
    for i, (k, yaw) in enumerate((("standing", 168), ("hunched", 150), ("standing", 12), ("hunched", 196), ("standing", -28), ("hunched", 172), ("standing", 160))):
        parts.append((f"guillemot_{k}_lod1", yaw + rng.normal(0, 6), (rng.normal(0, 0.012), y, 0), rng.uniform(0.95, 1.05)))
        y += rng.uniform(0.125, 0.165)
    merge(parts, "guillemot_row")


def nest():
    """A kittiwake's nest: mud, dung and trodden grass, whitewashed down the outside; origin at the bottom middle of the cup."""
    rng = np.random.default_rng(12)
    C, mb = A.Canvas(2048), A.Mesh(2048)
    pt = A.Paint(mb, C, 0)
    t = np.linspace(0, 1, 40)
    prof = ark([(0.030, 0.0), (0.075, 0.006), (0.105, 0.030), (0.128, 0.046), (0.150, 0.040), (0.162, 0.010), (0.160, -0.035), (0.148, -0.080), (0.120, -0.125), (0.075, -0.150), (0.0, -0.158)])
    r, z = np.interp(t, np.linspace(0, 1, 11), prof[:, 0]), np.interp(t, np.linspace(0, 1, 11), prof[:, 1])
    k = np.hanning(9)[1:-1] / np.hanning(9).sum()
    z = z * 0.72
    r, z = np.convolve(np.pad(r, 3, "edge"), k, "valid"), np.convolve(np.pad(z, 3, "edge"), k, "valid")
    r[0], r[-1] = 0, 0
    a = np.linspace(0, TAU, 73)
    lump = lambda aa, tt: 1 + 0.16 * (fbm(np.cos(aa) * 2 + 5, np.sin(aa) * 2 + tt * 4, 4) - 0.5) + 0.08 * (fbm(np.cos(aa) * 7 + 9, np.sin(aa) * 7 + tt * 9, 5) - 0.5)  # noqa: E731
    T, AA = np.meshgrid(t, a, indexing="ij")
    rr = r[:, None] * lump(AA, T)
    P = np.stack([rr * np.cos(AA), rr * np.sin(AA), np.broadcast_to(z[:, None], AA.shape) + 0.010 * (fbm(np.cos(AA) * 5, np.sin(AA) * 5 + T * 3, 6) - 0.5)], -1)

    def white(p):
        an = np.arctan2(p[..., 1], p[..., 0])
        run = smooth(0.50, 0.62, fbm(an * 9, p[..., 2] * 9, 8) * 0.75 + 0.25 * fbm(an * 40, p[..., 2] * 70, 9))
        return run * smooth(0.05, 0.02, p[..., 2]) * smooth(0.10, 0.13, np.hypot(p[..., 0], p[..., 1]))

    def fn(p, u, v):
        n, m = fbm(u * 26, v * 60, 1), fbm(u * 90, v * 220, 2)
        c = ark((0.27, 0.205, 0.145)) * (0.5 + 0.9 * n)[..., None] * (0.8 + 0.4 * m)[..., None]
        w = white(p)[..., None] * 0.85
        c = c * (1 - w) + ark((0.80, 0.79, 0.74)) * w * (0.8 + 0.25 * m)[..., None]
        return c, 1.4 * n + 0.9 * m, 0.92 + 0 * u
    pt.grid(P, (0, 0, 2048, 1000), fn, None, up=-1, wrap=True, strength=1.0)
    c0 = mb.v[-1]
    if (mb.n[-1] * (c0 - [0, 0, -0.05])).sum() < 0:
        mb.n[-1] *= -1
        mb.f[-1] = mb.f[-1][:, ::-1]
    # stems: 16 kinds of dry grass and weed, drawn as narrow strips
    cells = []
    for i in range(16):
        x, w, h = 4 + i * 127, 118, 1000
        U, Vv = np.meshgrid(np.linspace(-1, 1, w), np.linspace(0, 1, h))
        rgb, al, hg = np.zeros((h, w, 3)), np.zeros((h, w)), np.zeros((h, w))
        for j in range(3 if i < 12 else 2):                     # a few stems to a strip
            cx = rng.uniform(-0.6, 0.6) + 0.35 * np.sin(Vv * rng.uniform(1, 5) + rng.uniform(0, 6))
            wd = rng.uniform(0.09, 0.17) * (1.2 - 0.6 * Vv) * (1 if i < 12 else 2.2)
            d = np.abs(U - cx) / wd
            on = (d < 1) & (Vv > rng.uniform(0, 0.10)) & (Vv < rng.uniform(0.86, 1.0))
            base = ark(((0.42, 0.345, 0.235), (0.52, 0.45, 0.33), (0.31, 0.245, 0.165), (0.38, 0.33, 0.23), (0.22, 0.17, 0.12))[rng.integers(5)]) if i < 12 else ark(((0.15, 0.105, 0.07), (0.27, 0.27, 0.17))[i % 2])
            q = base * (0.75 + 0.3 * fbm(Vv * 30, U * 30, i * 7 + j) + 0.2 * np.sqrt(np.clip(1 - d ** 2, 0, 1)))[..., None]
            rgb = np.where(on[..., None], q, rgb)
            hg = np.where(on, np.sqrt(np.clip(1 - d ** 2, 0, 1)) * 0.6, hg)
            al = np.maximum(al, on)
        C.paste(x, 1024, np.dstack([rgb, al, hg]).astype(np.float32), 0.9, 0.0001)
        cells.append((x, 1024, w, h))
    n = 3300
    an, tt = rng.uniform(0, TAU, n), np.clip(rng.beta(2.0, 1.6, n) * 0.85 + 0.12, 0.1, 0.97)
    L = rng.uniform(0.04, 0.10, n)
    sw = rng.normal(0, 0.55, n) + np.where(rng.random(n) < 0.5, 0, np.pi)      # mostly wound round the cup
    nv = 5
    PP, NN = np.zeros((n, nv, 2, 3)), np.zeros((n, nv, 2, 3))
    hang = (tt > 0.5) & (rng.random(n) < 0.45)
    sw = np.where(hang, rng.normal(-np.pi / 2, 0.5, n), sw)
    lift0 = rng.uniform(0.0, 0.008, n)
    for j, v in enumerate(np.linspace(1, 0, nv)):
        da = np.cos(sw) * L * v / np.maximum(np.interp(tt, t, r), 0.06)
        dt = -np.sin(sw) * L * v / 0.40
        t1 = np.clip(tt + dt + rng.normal(0, 0.016, n), 0.02, 1.0)
        A1 = an + da + rng.normal(0, 0.045, n)
        r1 = np.interp(t1, t, r) * lump(A1, t1)
        nr, nz = np.interp(t1, t, np.gradient(z)), -np.interp(t1, t, np.gradient(r))
        q = np.hypot(nr, nz) + 1e-9
        nrm = -np.stack([nr / q * np.cos(A1), nr / q * np.sin(A1), nz / q], 1)
        c = np.stack([r1 * np.cos(A1), r1 * np.sin(A1), np.interp(t1, t, z)], 1)
        s_ = np.sign((nrm * (c - [0, 0, -0.06])).sum(1))[:, None]
        nrm = nrm * s_
        off = lift0 + 0.030 * v ** 2 * (rng.random(n) < 0.35) * rng.uniform(0.2, 1, n)
        c = c + nrm * off[:, None] + ark([0, 0, -1.0]) * (hang * 0.030 * v ** 2)[:, None]
        tan = unit(np.stack([-np.sin(A1) * np.cos(sw), np.cos(A1) * np.cos(sw), -np.sin(sw)], 1))
        wv = unit(np.cross(nrm, tan)) * 0.0034
        PP[:, j, 0], PP[:, j, 1] = c - wv, c + wv
        NN[:, j] = nrm[:, None]
    mb.cards(PP, NN, [cells[i] for i in rng.integers(0, 16, n)], 0)
    o = os.path.join(A.CACHE, "kittiwake_nest")
    C.save(o)
    mb.save(o + ".npz", ["kittiwake_nest"], [o])
    print("nest", mb.tris(), flush=True)
    merge([("kittiwake_nest", 0, (0, 0, 0.114), 1.0), ("kittiwake_sitting", 0, (0.0, 0, 0.128), 1.0)], "kittiwake_on_nest")


if __name__ == "__main__":
    w = sys.argv[1]
    if w == "flock":
        flock(sys.argv[2], dict(gannet=(0.06, 0.08, 0.035), kittiwake=(0.03, 0.045, 0.03))[sys.argv[2]])
    else:
        dict(row=row, nest=nest)[w]()
