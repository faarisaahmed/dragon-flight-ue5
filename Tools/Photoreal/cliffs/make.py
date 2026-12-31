"""Build pieces: bl.py --cmd python3 make.py [--h metres] [--tris n] [--look] [--dry] name ...
Shape (rock.py / strata.py) -> mesh -> lighter mesh -> charts, colour (skin.py) -> turf (sod.py) -> loose stones -> glb + plants list.
--look saves quick pictures to the scratch folder given in CLIFFS_LOOK; --dry writes no glb."""
import json
import math
import os
import sys
import time
import zlib

import numpy as np
import torch

import fast
import glb
import lib
import rock as R
import skin
import sod
import strata as X
from geo import DEV, V, Noise, ss
from strata import T

sys.path.insert(0, os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_py"))
import fast_simplification as fs  # noqa: E402  (pip install --no-deps --target Data/Photoreal/_cache/cliffs_py fast-simplification)

KIT = os.path.join(lib.ROOT, "Data/Photoreal/Cliffs")
LOOKDIR = os.environ.get("CLIFFS_LOOK", "/tmp")
SLOTS = {n: (f"M_Basalt{n}", f"T_Basalt{n}", R.SETS[n][1]) for n in R.ORDER}
SLOTS.update(Turf=("M_CliffTurf", "T_CliffTurf", 4.), Peat=("M_CliffPeat", "T_CliffPeat", 3.), Scree=("M_CliffScree", "T_CliffScree", 5.),
             **{f"Stone{c}": (f"M_Stone{c}", f"T_Stone{c}", 1.) for c in "ABCDEFG"})
SLOTS["Pool"] = ("M_TidePool", None, 1.)
NAMES = list(SLOTS)
STONES = {  # scan, parts, slot
    "A": [("namaqualand_boulder_03", 0)], "B": [("namaqualand_boulder_04", 0)], "C": [("boulder_01", 0)], "D": [("rock_moss_set_01", k) for k in range(6)],
    "E": [("rock_moss_set_02", k) for k in range(7)], "F": [("namaqualand_boulder_02", 0)], "G": [("namaqualand_boulder_05", 0)]}
_st = {}


def stone(kind, part, t):
    s, k = STONES[kind][part % len(STONES[kind])]
    if (s, k) not in _st:
        _st[s, k] = dict(np.load(os.path.join(lib.ROOT, "Data/Photoreal/_cache/cliffs_lib", f"stone_{s}_{k}.npz")))
    d = _st[s, k]
    P = d[f"P{t}"]
    c = (d["P60000"].min(0) + d["P60000"].max(0)) / 2
    return P - c, d[f"UV{t}"], d[f"F{t}"], (d["P60000"].max(0) - d["P60000"].min(0))


def rotm(rng, tilt=.35):
    a, b, c = rng.uniform(0, 2 * np.pi), rng.normal() * tilt, rng.normal() * tilt
    A = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    B = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    C = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]])
    return C @ B @ A


class Build:
    """Collects parts (dict P N UV F tint wet mat); UV in metres for tiled sets, 0..1 for the stones' own maps."""
    def __init__(self, name, seed):
        self.name, self.parts, self.plants, self.N, self.rng = name, [], [], Noise(seed), np.random.default_rng(seed)

    def rock(self, K, lo, hi, h, tris, look, box=None, keep=1, buried=None):
        t = time.time()
        g = max(3.2 * h, .1)
        S, lost = X.supported(K.S, lo, hi, g, min((1.5 if K.prism else 2.1) * g, .38 if K.prism else .5)) if K.zmin > -2.1 or K.foot or K.prism or K.fall else (K.S, 0)
        P, Q = X.contour(S, lo, hi, h, log=lambda *a: None)
        F = X.tris(P, Q)
        P, F, nc = X.biggest(P, F, keep)
        n0 = len(F)
        if buried:
            P, F = self.trim(P, F, buried, h)
        if len(F) > tris:
            P, F = fs.simplify(P, F, target_reduction=1 - tris / len(F), agg=3)
            P, F = np.asarray(P, "f4"), np.asarray(F, "i4")
            ar = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
            F = F[ar > 1e-9]
            P, F, _ = X.biggest(P, F, keep)
        P, F = T(P), T(F, torch.int32).contiguous()
        isl, il, tf, info = skin.charts(K, P, F, *((.12, 50) if K.prism else (.5, 200)))
        M = skin.split(K, P, F, isl, il, info)
        c, w, ex = skin.paint(K, P, F, info, look)
        M["tint"], M["wet"], M["mat"] = c[M["src"]], w[M["src"]], skin.majority(K.kset[tf], isl)
        self.parts.append(M)
        self.K, self.solid, self.mesh = K, S, (P, F)
        print(f"  {self.name}: rock {n0 / 1e6:.2f} M -> {len(F) / 1e6:.2f} M tris in {len(il)} islands, {lost:.0f} m3 without support and {nc - keep} loose bits dropped, {time.time() - t:.0f} s", flush=True)

    @staticmethod
    def trim(P, F, buried, h):
        """The part that stands in the hill: its back and its ends behind y = buried go, and the top there is calmed so that it takes few triangles."""
        f = P[F]
        c = f.mean(1)
        n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        # highest rock per half metre of plan
        lo = P.min(0)
        k = lambda q: ((q[:, 0] - lo[0]) / .5).astype(int) * 4096 + ((q[:, 1] - lo[1]) / .5).astype(int)
        u, i = np.unique(k(P), return_inverse=True)
        top = np.full(len(u), -99.)
        np.maximum.at(top, i.reshape(-1), P[:, 2])
        d = top[i.reshape(-1)] - P[:, 2]
        d = d[F].min(1)
        F = F[~((c[:, 1] > buried) & (d > 1.6))]
        P, F, _ = X.biggest(P, F, 1)
        w = np.clip((P[:, 1] - buried + 2.5) / 2.5, 0, 1)[:, None]
        if (w > 0).any():
            Q, Ft = T(P), T(F, torch.int32)
            Q = skin.smooth(Ft, Q, 14).cpu().numpy()
            P = (P * (1 - w) + Q * w).astype("f4")
        return P, F

    def turf(self, K, kind="ledge", dens=1., green=.5, **q):
        """Turf wherever the finished rock lets it lie."""
        S = sod.blanket(K, *self.mesh, seed=self.rng.uniform(0, 50), **q)
        if S is None:
            return
        M = sod.dress(K, S, green)
        M["mat"] = torch.where(M["mat"] == 1, NAMES.index("Peat"), NAMES.index("Turf"))
        self.parts.append(M)
        self.plants += sod.plants(K, S, self.rng, kind, dens)

    def sod(self, K, k, green=.5, kind=None, dens=1., **q):
        S = sod.ledge(K, k, seed=self.rng.uniform(0, 50), solid=self.solid if K is getattr(self, "K", None) else None, **q)
        if S is not None and getattr(self, "solid", None):
            S = sod.settle(S, *[q.cpu().numpy() for q in self.mesh])
        if S is None:
            return
        M = sod.dress(K, S, green)
        M["mat"] = torch.where(M["mat"] == 1, NAMES.index("Peat"), NAMES.index("Turf"))
        self.parts.append(M)
        self.plants += sod.plants(K, S, self.rng, kind or ("cap" if S["cap"] else "ledge"), dens)

    def stones(self, items, look):
        """items: (kind, part, tris, pos, size m, rotation matrix, stretch xyz, sink fraction)."""
        by = {}
        for kind, part, t, pos, size, Rm, st, sink in items:
            if kind == "K":         # our own broken blocks, textured with the tiled rock sets at true size
                import kit
                P, UV, F, tex = kit.broken(part, max(t, 260))
                c0, ext = (P.min(0) + P.max(0)) / 2, P.max(0) - P.min(0)
                P, UV, key = P - c0, UV * (size / ext.max()), "K" + tex
            else:
                P, UV, F, ext = stone(kind, part, t)
                key = kind
            P = P * st * (size / ext.max())
            P = P @ Rm.T
            P[:, 2] -= P[:, 2].min() * 1 + (P[:, 2].max() - P[:, 2].min()) * sink
            P = P + np.array(pos)
            by.setdefault(key, []).append((P, UV, F, self.rng.random(3)))
        for kind, L in by.items():
            o = np.cumsum([0] + [len(q[0]) for q in L])
            P, UV = T(np.concatenate([q[0] for q in L])), T(np.concatenate([q[1] for q in L]))
            F = T(np.concatenate([q[2] + a for q, a in zip(L, o)]), torch.int32).contiguous()
            hue = T(np.concatenate([np.tile(q[3], (len(q[0]), 1)) for q in L]))
            # normals across the scans' own UV cuts
            N = weld_normals(P, F)
            c, w = skin.paint_stone(P, F, N, self.N, hue, look)
            self.parts.append(dict(P=P, N=N, UV=UV, F=F, tint=c, wet=w, mat=torch.full((len(F),), NAMES.index(kind[1:] if kind[0] == "K" else "Stone" + kind), device=DEV)))

    def merged(self):
        o = np.cumsum([0] + [len(p["P"]) for p in self.parts])
        cat = lambda k: torch.cat([p[k] for p in self.parts])
        return dict(P=cat("P"), N=cat("N"), UV=cat("UV"), tint=cat("tint"), wet=cat("wet"), mat=cat("mat"), F=torch.cat([p["F"] + int(a) for p, a in zip(self.parts, o)]).contiguous(),
                    tiles={i: (n, SLOTS[n][2], "rock/" + SLOTS[n][1]) for i, n in enumerate(NAMES) if SLOTS[n][1]})

    def stretch(self):
        """Share of the area whose texture is drawn out more than 2:1 (tiled slots only)."""
        M = self.merged()
        f = M["F"].long()
        t = M["mat"] < NAMES.index("StoneA")
        f = f[t]
        P, U = M["P"][f], M["UV"][f]
        e1, e2, d1, d2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
        l1 = e1.norm(dim=1).clamp(min=1e-6)
        x2 = (e2 * e1).sum(1) / l1
        y2 = (e2 - e1 * (x2 / l1)[:, None]).norm(dim=1).clamp(min=1e-6)
        a, b = d1 / l1[:, None], None
        b = (d2 - a * x2[:, None]) / y2[:, None]
        s, dt = (a ** 2).sum(1) + (b ** 2).sum(1), (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).abs()
        r = (s ** 2 - 4 * dt ** 2).clamp(min=0).sqrt()
        q = ((s + r) / (s - r).clamp(min=1e-9)).sqrt()
        ar = l1 * y2 / 2
        return float((ar * (q > 2.)).sum() / ar.sum())

    def write(self):
        for M in self.parts:
            if not all(torch.isfinite(M[k_]).all() for k_ in ("P", "N", "UV", "tint")):
                raise SystemExit(f"{self.name}: a number that is not finite; nothing written")
        M = {k: (v.cpu().numpy() if torch.is_tensor(v) else v) for k, v in self.merged().items()}
        prims, mats, ims = [], [], []
        for m in np.unique(M["mat"]):
            n, tx, size = SLOTS[NAMES[m]]
            F = M["F"][M["mat"] == m]
            u, inv = np.unique(F, return_inverse=True)
            uv = M["UV"][u] / size
            uv = uv - np.floor(uv.min(0))
            uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
            C = np.concatenate([np.clip(M["tint"][u] / .40, 0, 1), 1 - M["wet"][u][:, None]], 1)
            if tx is None:
                prims.append(dict(P=M["P"][u], N=M["N"][u], F=inv.reshape(-1, 3), UV0=uv, mat=len(mats)))
                mats.append({"name": n, "pbrMetallicRoughness": {"baseColorFactor": [.012, .016, .014, 1.], "metallicFactor": 0., "roughnessFactor": .04}})
                continue
            prims.append(dict(P=M["P"][u], N=M["N"][u], F=inv.reshape(-1, 3), UV0=uv, C=C, mat=len(mats)))
            i = len(ims)
            ims += [(f"{tx}_{k}", f"rock/{tx}_{k}.jpg") for k in ("D", "N", "ORM")]
            mats.append({"name": n, "pbrMetallicRoughness": {"baseColorTexture": {"index": i}, "metallicFactor": 1., "roughnessFactor": 1., "metallicRoughnessTexture": {"index": i + 2}},
                         "normalTexture": {"index": i + 1}, "occlusionTexture": {"index": i + 2}})
        f = os.path.join(KIT, self.name + ".glb")
        glb.write(f, prims, mats, ims, name=self.name)
        if self.plants or os.path.exists(f[:-4] + ".plants.json"):                       # an old list must not outlive its piece
            d = {}
            for p in self.plants:
                d.setdefault(p[0], []).append(p[1:])
            json.dump({"piece": self.name, "columns": ["x", "y", "z", "yaw_deg", "scale", "nx", "ny", "nz"], "axes": "metres, z up, y into the land (Blender axes)", "plants": d}, open(f[:-4] + ".plants.json", "w"), separators=(",", ":"))
        print(f"  {sum(sod.sod_holes)} hollows bridged by sod"); sod.sod_holes.clear()
        print(f"  {self.name}: {len(M['F']) / 1e6:.2f} M tris, {len(prims)} slots, {os.path.getsize(f) / 1e6:.0f} MB, {len(self.plants)} plants, {self.stretch() * 100:.2f} % of the area stretched over 2:1; rock {sum(int((p['mat'] < 7).sum()) for p in self.parts) / 1e6:.2f} M", flush=True)

    def look(self, cams=None):
        M = self.merged()
        import view
        sea = float(M["P"][:, 2].min()) < -2.
        lo, hi = M["P"].min(0)[0].cpu().numpy(), M["P"].max(0)[0].cpu().numpy()
        H, W = hi[2] - max(lo[2], 0), hi[0] - lo[0]
        c = (lo + hi) / 2
        D = max(W * 1.35, H * 1.75)
        cams = cams or [((c[0] - D * .45, lo[1] - D * .85, max(H * .35, 1.7)), (c[0], c[1], H * .47), 32), ((c[0] + W * .25, lo[1] - D * .32, max(H * .18, 1.7)), (c[0] - W * .05, c[1], H * .42), 26)]
        if H < .32 * W:
            cams = [((c[0] - W * .35, lo[1] - W * .55, W * .36), (c[0], c[1], H * .3), 32), ((c[0] + W * .12, lo[1] - 3., H * .4 + 1.7), (c[0] - W * .05, c[1], H * .4), 24)]
        # the sea or the ground it stands on
        g = np.arange(-20, 21) * 15.
        q = T(np.stack([*np.meshgrid(g + c[0], g + c[1], indexing="ij"), np.zeros((41, 41))], -1).reshape(-1, 3))
        ij = np.arange(41 * 41).reshape(41, 41)
        a_, b_, c_, d_ = [w.ravel() for w in (ij[:-1, :-1], ij[1:, :-1], ij[1:, 1:], ij[:-1, 1:])]
        n, col = len(M["P"]), [.02, .03, .034] if sea else [.045, .06, .02]
        up = torch.zeros_like(q); up[:, 2] = 1
        M.update(P=torch.cat([M["P"], q]), N=torch.cat([M["N"], up]), UV=torch.cat([M["UV"], q[:, :2]]), tint=torch.cat([M["tint"], T([col] * len(q))]), wet=torch.cat([M["wet"], torch.zeros(len(q), device=DEV)]),
                 F=torch.cat([M["F"], T(np.concatenate([np.stack([a_, b_, c_], 1), np.stack([a_, c_, d_], 1)]) + n, torch.int32)]).contiguous(), mat=torch.cat([M["mat"], torch.full((3200,), NAMES.index("Pool"), device=DEV)]))
        for i, (e, t, l) in enumerate(cams):
            fast.render(M["P"], M["F"], M["N"], view.shade(M, int(os.environ.get("CLIFFS_TEX", "2048"))), e, t, lens=l, res=(1400, 1050), ss=2, exposure=1.35).save(os.path.join(LOOKDIR, f"L_{self.name}_{i}.jpg"), quality=90)


def weld_normals(P, F):
    k = np.round(P.cpu().numpy().astype("f8") * 2000).astype("i8")
    _, inv = np.unique(k, axis=0, return_inverse=True)
    inv = T(inv.reshape(-1), torch.long)
    Fw = inv[F.long()]
    Q = torch.zeros(int(inv.max()) + 1, 3, device=DEV)
    Q[inv] = P
    return fast.vnormals(Q, Fw.to(torch.int32).contiguous())[inv]


if __name__ == "__main__":
    import kit
    a = sys.argv[1:]

    def opt(k, d):
        if k in a:
            i = a.index(k)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return d
    h, tris = opt("--h", None), opt("--tris", None)
    look, dry = "--look" in a, "--dry" in a
    for n in [q for q in a if not q.startswith("--")] or list(kit.PIECES):
        t = time.time()
        b = Build(n, zlib.crc32(n.encode()) % 100000)
        kit.PIECES[n](b, float(h) if h else None, int(float(tris)) if tris else None)
        if not dry:
            b.write()
        if look:
            try:
                b.look(getattr(b, "cams", None))
            except Exception as e:      # a picture must not stop the build (the GPU can run out of memory when others use it)
                print("  no picture:", str(e)[:120], flush=True)
        print(f"{n} done in {time.time() - t:.0f} s", flush=True)
        torch.mps.empty_cache()
