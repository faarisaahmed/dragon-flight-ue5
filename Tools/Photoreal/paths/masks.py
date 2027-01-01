"""The rules of track.py as maps for the game, one pair for each settlement and camp.   python3 masks.py [ids ...]   (numpy, PIL; a few seconds each) -> Data/Photoreal/Materials/PT_masks/
  <id>_A.png  R mud (PT_Mud)   G washed (PT_Wash)   B edge: .5 on the line between turf and bare earth, 1 a metre inside, 0 a metre outside   A damp
  <id>_B.png  R depth under the turf / 0.25 m   G pool: 1 water after common rain, .5 only after heavy rain   B how many walk here   A trampled grass (PT_Trample, no clumps of grass above .5)
PT_Earth is what is left of the bare ground. North is up; masks.json has centre, size and metres per pixel of every map. Places wider than 300 m come in tiles of 300 m on one lattice, 0.146 m a pixel, only where there are ways
or trodden yards (<id>_<column>_<row>_A.png); neighbours fit without a seam. Run again after every change of the height map or of Paths.json. No sods, prints or stones: those come from decals and instances, by the same rules."""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tiles  # noqa: E402
import track as T  # noqa: E402
OUT = os.path.join(T.PR, "Materials", "PT_masks")


class Map:
    def __init__(s):
        a = np.memmap(os.path.join(T.WORLD, "Heightmap_8129.r16"), "<u2", "r"); s.n = int(round(len(a) ** .5)); s.a = a.reshape(s.n, s.n); s.c = 45000. / (s.n - 1)

    def __call__(s, x, z):
        u, v = np.clip((np.asarray(x) + 22500) / s.c, 0, s.n - 1.01), np.clip((np.asarray(z) + 22500) / s.c, 0, s.n - 1.01); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j; h = lambda q, p: (s.a[q, p].astype("f4") - 32768) / 32  # noqa: E731
        return (h(j, i) * (1 - u) + h(j, i + 1) * u) * (1 - v) + (h(j + 1, i) * (1 - u) + h(j + 1, i + 1) * u) * v


def yards(x, z, span, c=.5):
    """the worn ground at the doors (kit_stone_turf_wear.json), as scenes/kit.py village() draws it"""
    G = T.Grid(x, z, span, int(span / c)); W = json.load(open(os.path.join(T.PR, "Village", "kit_stone_turf_wear.json"))); var = {}

    def stroke(a, b, r, fade):
        a, b = np.array(a), np.array(b); m = r + fade + .5; i0, i1 = (int(np.clip((q - G.x0) / G.c, 0, G.n)) for q in (min(a[0], b[0]) - m, max(a[0], b[0]) + m)); j0, j1 = (int(np.clip((q - G.z0) / G.c, 0, G.n)) for q in (min(a[1], b[1]) - m, max(a[1], b[1]) + m))
        if i1 > i0 and j1 > j0:
            X, Z = np.meshgrid(G.x0 + (np.arange(i0, i1) + .5) * G.c, G.z0 + (np.arange(j0, j1) + .5) * G.c); d = b - a; t = np.clip(((X - a[0]) * d[0] + (Z - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1); D = np.hypot(X - a[0] - t * d[0], Z - a[1] - t * d[1]); q = (slice(j0, j1), slice(i0, i1)); G.a[q] = np.maximum(G.a[q], np.clip(1 - (D - r) / max(fade, 1e-3), 0, 1))
    for i, p in enumerate(json.load(open(os.path.join(T.WORLD, "World.json")))["village"]):
        if abs(p["x"] - x) > span / 2 or abs(p["z"] - z) > span / 2:
            continue
        k = p["kind"]; v = var.setdefault(k, [q for q in "abcd" if os.path.exists(os.path.join(T.PR, "Village", f"{k}_{q}.glb"))])
        if not (p.get("mesh") or v):
            continue
        m = p.get("mesh") or f"{k}_{v[((i + 1) * 7919) % len(v)]}"; a = p["yaw"] - math.pi / 2; w = lambda q: (p["x"] + q[0] * math.cos(a) - q[1] * math.sin(a), p["z"] - (q[0] * math.sin(a) + q[1] * math.cos(a)))  # noqa: E731
        for g in W.get(m, []):
            for s in g["strokes"]:
                stroke(w(s["a"]), w(s["b"]), s["r"] + .15, g["fade_m"])
        if k == "square":
            stroke(w((-3, 0)), w((3, 0)), 5.0, 4.0)
    return G


def standing(t, B, x, z, span, px, bare, tile=120., c=.15):
    """where water really stands (track.water): the finished ground filled to its rims, in squares that overlap"""
    def ground(a, b):
        a, b = np.ravel(a), np.ravel(b); F = t.at(a, b); return (B(a, b) - F["depth"] + F["und"] + F["lip"] + tiles.relief(F, a, b) * (1 - F["tread"])).astype("f4")
    out = np.zeros((px, px), "u1"); m = span / px; k = int(tile / m); g = (np.arange(px) + .5) * m
    for j in range(0, px, k):
        for i in range(0, px, k):
            if not bare[j:j + k, i:i + k].any():
                continue
            X, Z = np.meshgrid(x - span / 2 + g[i:i + k], z - span / 2 + g[j:j + k]); q = out[j:j + k, i:i + k]
            for rain, v in ((.9, 128), (.5, 255)):
                G = t.water(ground, X.mean(), Z.mean(), tile / 2 + 8, rain, c); G.a = np.isfinite(G.a).astype("f4"); q[G.at(X, Z) > .5] = v
    return out


TILE, ROOM = 300., 32.                                                                       # metres of a tile; and how far round it the land is looked at, so that neighbours agree


def one(name, x, z, span, B, camp=None):
    t0 = time.time(); px = 2048; wide = span + 2 * ROOM; S, tags = T.ways(x, z, wide); drag = T.drag_road(x, z, wide); G = yards(x, z, wide)
    if camp is not None:
        a = np.asarray(Image.open(camp).convert("RGB"), "f4") / 255; q = T.Grid(x, z, 160., a.shape[0]); q.a = np.maximum(a[..., 0] * .75, a[..., 1]); X, Z = G.xz(); G.a = np.maximum(G.a, np.where((np.abs(X - x) < 79) & (np.abs(Z - z) < 79), q.at(X, Z), 0)).astype("f4")
    t = T.Track(x, z, wide, B, S, tags, lambda p, q: np.where((np.abs(p - x) < wide / 2 - 1) & (np.abs(q - z) < wide / 2 - 1), G.at(p, q), 0), drag); A, C = np.zeros((px, px, 4), "u1"), np.zeros((px, px, 4), "u1"); g = (np.arange(px) + .5) * span / px; u = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype("u1")  # noqa: E731
    for k in range(0, px, 128):
        X, Z = np.meshgrid(x - span / 2 + g, z - span / 2 + g[k:k + 128]); F = {a: b.reshape(X.shape) for a, b in t.at(X, Z).items()}; on = T.smooth(-F["d"], -.25, .05); A[k:k + 128] = np.stack([u(F["mud"] * on), u(F["wash"] * on), u(.5 - F["d"] / 2), u(F["damp"] * on)], -1); C[k:k + 128] = np.stack([u(F["depth"] / .25), u(F["pool"]), u(F["use"] * (F["d"] < 1)), u(T.smooth(T.TRAMPLE + .25 - F["d"], 0, .4) * F["tread"])], -1)
    if not (A[..., 2] > 127).any():
        return None
    C[..., 1] = standing(t, B, x, z, span, px, A[..., 2] > 120)
    for k, a in (("A", A), ("B", C)):
        Image.fromarray(a).save(os.path.join(OUT, f"{name}_{k}.png"), optimize=True)
    b = A[..., 2] > 127; r = dict(files=[f"{name}_A.png", f"{name}_B.png"], x=round(float(x), 1), z=round(float(z), 1), span_m=round(span, 1), px=px, m_per_px=round(span / px, 3), bare_m2=int(b.sum() * (span / px) ** 2), mud_share=round(float((A[..., 0][b] > 127).mean()), 2), washed_share=round(float((A[..., 1][b] > 127).mean()), 2), pool_m2=int((C[..., 1] > 200).sum() * (span / px) ** 2)); print(name, r, round(time.time() - t0), "s", flush=True); return r


def place(k, N, B):
    """-> the maps of one place: one, or tiles of 300 m"""
    a = np.array([q[:2] for q in N]); lo, hi = np.floor(a.min(0) - 20), np.ceil(a.max(0) + 20); span = float(max(hi - lo))
    for f in os.listdir(OUT):
        if f.startswith(k + "_") and f.endswith(".png"):
            os.remove(os.path.join(OUT, f))
    if span <= TILE:
        return [one(k, *np.round((lo + hi) / 2), span + 1, B)]
    n = [int(math.ceil(q / TILE)) for q in hi - lo]; at = np.round((lo + hi) / 2 - np.array(n) * TILE / 2); out = []
    for j in range(n[1]):
        for i in range(n[0]):
            out.append(one(f"{k}_{i:02d}_{j:02d}", at[0] + (i + .5) * TILE, at[1] + (j + .5) * TILE, TILE, B))
    return [q for q in out if q]


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); f = os.path.join(OUT, "masks.json"); J = json.load(open(f)) if os.path.exists(f) else dict(note=__doc__, places={}); J["note"] = __doc__; B = Map(); want = sys.argv[1:]; P = json.load(open(os.path.join(T.WORLD, "Paths.json")))["settlements"]
    for k, s in P.items():
        if not want or k in want:
            J["places"][k] = place(k, s["nodes"], B)
    if not want or "camp_lundr" in want:
        J["places"]["camp_lundr"] = [one("camp_lundr", 4230., 6962., 200., B, os.path.join(T.ROOT, "Data", "World", "CampWear_camp_lundr.png"))]
    json.dump(J, open(f, "w"), indent=1); print(sum(len(q) for q in J["places"].values()), "maps of", len(J["places"]), "places", flush=True)
