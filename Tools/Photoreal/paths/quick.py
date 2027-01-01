"""Fast look at a path without Blender: the bare ground (no plants, no cast shadows) seen over its own height field. For shape and colour between real renders only.
    python3 quick.py out.jpg x,z,heading,height,pitch [--wet .5] [--res 960x540] [--sun az,el] [--span 90]"""
import argparse
import math
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles  # noqa: E402
import track as T  # noqa: E402


class Map:
    def __init__(s):
        a = np.memmap(os.path.join(T.WORLD, "Heightmap_8129.r16"), "<u2", "r"); s.n = int(round(len(a) ** .5)); s.a = a.reshape(s.n, s.n); s.c = 45000. / (s.n - 1)

    def __call__(s, x, z):
        u, v = np.clip((x + 22500) / s.c, 0, s.n - 1.01), np.clip((z + 22500) / s.c, 0, s.n - 1.01); i, j = u.astype(int), v.astype(int); u, v = u - i, v - j; h = lambda q, p: (s.a[q, p].astype("f4") - 32768) / 32  # noqa: E731
        return (h(j, i) * (1 - u) + h(j, i + 1) * u) * (1 - v) + (h(j + 1, i) * (1 - u) + h(j + 1, i + 1) * u) * v


def lin(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def pick(name, kind, x, z, far):
    t = tiles.MATS[name]["tile_m"]; a = tiles.read(os.path.join(tiles.M, name, f"T_{name}_{kind}_1K.jpg")); n = a.shape[0]; out = a[((1 - np.mod(-z / t, 1)) * n).astype(int) % n, (np.mod(x / t, 1) * n).astype(int) % n]; k = np.clip(far, 0, 1)[:, None]; return out * (1 - k) + a[::16, ::16].reshape(-1, 3).mean(0) * k


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("cam"); ap.add_argument("--wet", type=float, default=.5); ap.add_argument("--res", default="960x540"); ap.add_argument("--sun"); ap.add_argument("--span", type=float, default=90.); ap.add_argument("--lens", type=float, default=28.); a = ap.parse_args(); t0 = time.time()
    cx, cz, head, up, pit = map(float, a.cam.split(",")); W, H = map(int, a.res.split("x")); d = math.radians(head); mx, mz = cx + math.sin(d) * a.span * .4, cz - math.cos(d) * a.span * .4; B = Map(); S, tags = T.ways(mx, mz, a.span); tr = T.Track(mx, mz, a.span, B, S, tags, drag=T.drag_road(mx, mz, a.span)); rng = np.random.default_rng(3)
    soft = lambda x, z: (lambda F: (1 - F["tread"]) * np.clip(.25 + F["mud"] - .3 * F["wash"], 0, 1))(tr.at(x, z))  # noqa: E731
    px, pz = cx + math.sin(d) * 7, cz - math.cos(d) * 7; P = tiles.Prints(px, pz, 9., tr.prints(px, pz, 9., rng), soft)

    def ground(x, z, F=None):
        F = F or tr.at(x, z); return B(x, z) - F["depth"] + F["und"] + F["lip"] + tiles.relief(F, x, z) + P.at(x, z)
    w = tr.water(ground, px + math.sin(d) * 8, pz - math.cos(d) * 8, 20., a.wet); f = a.lens / 36 * W; eye = float(ground(np.array([cx]), np.array([cz]))[0]) + up; az = np.arctan((np.arange(W) - W / 2 + .5) / f); R = np.geomspace(max(.25, up * .3), 260, 2600); r, q = np.meshgrid(R, az, indexing="ij"); x, z = (cx + r * np.sin(q + d)).ravel(), (cz - r * np.cos(q + d)).ravel(); F = tr.at(x, z); h = ground(x, z, F); lv = np.nan_to_num(w.at(x, z, np.where(np.isnan(w.a), -1e3, w.a)), nan=-1e3); near = (np.abs(x - w.x0 - 20) < 19.5) & (np.abs(z - w.z0 - 20) < 19.5); pool = near & (lv > h); h = np.where(pool, lv, h)
    k = r.ravel() / 2600 * math.log(260 / (up * .3)); e = np.maximum(.012, r.ravel() * .002); gx, gz = [], []
    hh = h.reshape(r.shape); dr = np.gradient(hh, axis=0) / np.gradient(R)[:, None]; da = np.gradient(hh, axis=1) / (r * np.gradient(az)[None]); s, c = np.sin(q + d), np.cos(q + d); gx = (dr * s + da * c).ravel(); gy = (dr * c - da * s).ravel(); del k, e                       # slopes to the east and to the north
    far = np.clip((r.ravel() - 6) / 30, 0, 1); col = np.zeros((len(x), 3)); ro = np.zeros(len(x)); g = 1 - F["tread"]; n = np.zeros((len(x), 3))
    for name, m in (("PT_Mud", g * F["mud"]), ("PT_Wash", g * F["wash"]), ("PT_Earth", g * (1 - F["mud"] - F["wash"]).clip(0)), ("PT_Trample", F["tread"])):
        col += lin(pick(name, "BaseColor", x, z, far)) * m[:, None]; ro += pick(name, "ORM", x, z, far)[:, 1] * m; n += (pick(name, "Normal", x, z, far) * 2 - 1) * m[:, None]
    away = T.smooth(F["d"], .1, T.TRAMPLE)[:, None] * F["tread"][:, None]; col = col * (1 - away) + np.array([.042, .056, .018]) * (.7 + .6 * T.noise(x, z, .11, 3) * (r.ravel() < 25) + .3 * (r.ravel() >= 25))[:, None] * away; damp = np.clip(F["damp"] * g * (.35 + a.wet) + .25 * a.wet, 0, 1); col *= (1 - .50 * damp)[:, None]; ro *= 1 - .55 * damp; N = np.stack([-gx * .9 + n[:, 0] * .5, -gy * .9 + n[:, 1] * .5, np.ones(len(x))], 1); N[pool] = (0, 0, 1); N /= np.linalg.norm(N, axis=1, keepdims=True); ro[pool] = .03; col[pool] = (.03, .024, .016); V = np.stack([cx - x, -(cz - z), eye - h], 1); V /= np.linalg.norm(V, axis=1, keepdims=True)
    fr = .03 + .97 * (1 - np.clip((N * V).sum(1), 0, 1)) ** 5; rf = 2 * (N * V).sum(1)[:, None] * N - V; sky = np.array([.55, .6, .66]) * (1 + .5 * np.clip(rf[:, 2:], 0, 1)); I = col * np.array([.95, 1., 1.06]) * (.45 + .55 * N[:, 2:]) + sky * (fr * (1 - ro) ** 1.5)[:, None]
    if a.sun:
        sa, se = (math.radians(float(v)) for v in a.sun.split(",")); L = np.array([math.sin(sa) * math.cos(se), math.cos(sa) * math.cos(se), math.sin(se)]); hv = V + L; hv /= np.linalg.norm(hv, axis=1, keepdims=True); nl = np.clip(N @ L, 0, 1); al = np.maximum(ro, .06) ** 2; I = I * .45 + (col * 3.2 + (.03 * al ** 2 / (3.14 * (np.clip((N * hv).sum(1), 0, 1) ** 2 * (al ** 2 - 1) + 1) ** 2 + 1e-6))[:, None]) * np.array([1.15, .9, .62]) * nl[:, None]
    th = np.arctan2(h - eye, r.ravel()) ; row = H / 2 - np.tan(th - math.radians(pit)) * f / np.cos(q.ravel()) * np.cos(q.ravel()); row = row.reshape(r.shape); img = np.ones((H, W, 3)) * np.array([.62, .68, .74]); I = I.reshape(*r.shape, 3); top = np.minimum.accumulate(row, 0); Y = np.arange(H) + .5
    for i in range(W):
        t = top[:, i]; j = np.searchsorted(-t, -Y); ok = (j < len(t)) & (Y < 1e9); img[ok, i] = I[np.clip(j[ok], 0, len(t) - 1), i]
    img = img * 1.9; img = np.clip(img / (1 + .45 * img), 0, 1) ** (1 / 2.2); Image.fromarray((img * 255).astype("u1")).save(a.out, quality=90); print(a.out, "pools", int(np.isfinite(w.a).sum()), "cells", round(time.time() - t0), "s")


main()
