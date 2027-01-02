"""The exported pieces as the cameras of the final scenes see them, in half a minute: land, kit and rock skin in the small rasteriser (fast.py), no Blender. For judging shape, skyline and what a fault in a scene belongs to.
    bl.py --cmd python3 cliffs/scene.py OUT_FOLDER view[,view...] [--crust FOLDER] [--ask view:x,y ...] [--crop x0,y0,x1,y1] [--res 1600] [--ids] [--sun x,y,z]
 view     a name of CAMS, or x:z:heading:eye:lens:pitch (eye below 3: metres over the ground)
 --crust  tiles of the skin that lie in this folder are taken from there (trial builds); --ask: which piece is at this place of a picture 1920 x 1080"""
import json
import math
import os
import struct
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(os.path.dirname(HERE), "terrain"), HERE]
import common as C  # noqa: E402
import fast  # noqa: E402
import make  # noqa: E402
import view  # noqa: E402
from geo import ss  # noqa: E402
from strata import T  # noqa: E402

CAMS = {"lane": (13152.4, 17712.6, 317., 1.62, 28, -3.), "fire": (4252.4, 6957.2, 266., 1.85, 30, -3.5), "nets": (4236.6, 6958.2, 254., 1.45, 27, -3.5), "harbour": (57., -2284., 341., 2.5, 29, 1.), "flight": (-45., -1335., 27., 126., 24, -8.), "farms": (330., -1490., 36., 158., 30, -14.), "birds": (-6150., -16172., 326., 92., 28, -5.)}
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs"); SUN = {"lane": (.3, .5, .8), "fire": (-.9, .35, .35), "nets": (-.9, .35, .35), "harbour": (-.69, -.71, .35), "flight": (.14, -.99, .9), "farms": (-.87, .5, .7), "birds": (-.85, -.53, .7)}
CT = {5126: ("<f4", 4), 5121: ("u1", 1), 5125: ("<u4", 4), 5123: ("<u2", 2)}; NC = {"VEC2": 2, "VEC3": 3, "VEC4": 4, "SCALAR": 1}


def load(f):
    """P, N (glTF axes), UV in metres, tint, slot of each triangle, F"""
    b = np.memmap(f, "u1", "r"); n = struct.unpack("<I", b[12:16].tobytes())[0]; G = json.loads(b[20:20 + n].tobytes()); o = 28 + n; out = []

    def arr(k):
        a = G["accessors"][k]; v = G["bufferViews"][a["bufferView"]]; t, z = CT[a["componentType"]]; c = NC[a["type"]]; s = o + v.get("byteOffset", 0) + a.get("byteOffset", 0); return np.frombuffer(b[s:s + a["count"] * z * c].tobytes(), t).reshape(-1, c)
    for m in G["meshes"]:
        for u in m["primitives"]:
            k = u["attributes"]; nm = G["materials"][u["material"]]["name"]; i = next((i for i, q in enumerate(make.NAMES) if make.SLOTS[q][0] == nm), 0); size = make.SLOTS[make.NAMES[i]][2]; P = arr(k["POSITION"]); uv = arr(k["TEXCOORD_0"]) * size if "TEXCOORD_0" in k else P[:, :2] * 0; uv = np.stack([uv[:, 0], size - uv[:, 1]], 1); c = arr(k["COLOR_0"])[:, :3] / 255. * .4 if "COLOR_0" in k else np.full((len(P), 3), .09)
            out.append((P, arr(k["NORMAL"]), uv.astype("f4"), c.astype("f4"), i, arr(u["indices"]).reshape(-1, 3).astype("i8")))
    return out


def scene(cam, H, rows, crust=None, far=2300., wide=1.12):
    x, z, head, eye, lens, pitch = cam; h = eye; c_ = C.S / (C.N - 1)
    if eye < 3:
        u, v = (x + C.S / 2) / c_, (z + C.S / 2) / c_; i, j = int(u), int(v); u, v = u - i, v - j; h = eye + (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v
    a = math.radians(head); e = np.array([x, -z, h]); p_ = math.radians(pitch); f = np.array([math.sin(a) * math.cos(p_), math.cos(a) * math.cos(p_), math.sin(p_)]); half = math.atan(18 / lens) * wide; r = np.array([math.cos(a), -math.sin(a)]); g = np.array([math.sin(a), math.cos(a)]); parts = []; names = []

    def seen(P, m=0.):
        d = P[:, :2] - e[:2]; w = d @ g; s = np.abs(d @ r); return (s < np.maximum(w, 0) * math.tan(half) + 12 + m) & (w > -5) & (w < far)
    for p in rows:
        d = np.array([p["x"], -p["z"]]) - e[:2]; R = 130 * p["scale"] if p["set"] != "hero" else 400
        if p["piece"].startswith("boulder") and np.hypot(*d) > 500 or np.hypot(*d) - R > far or not (abs(d @ r) < max(d @ g, 0) * math.tan(half) + R and d @ g > -R):
            continue
        fl = os.path.join(KIT, p["piece"] + ".glb"); fl = os.path.join(crust, p["piece"] + ".glb") if crust and os.path.exists(os.path.join(crust, p["piece"] + ".glb")) else fl
        if not os.path.exists(fl):
            continue
        y = math.radians(p["yaw"]); co, si, s, mi = math.cos(y), math.sin(y), p["scale"], -1 if p.get("mirror") else 1
        for P, N, uv, c, i, F in load(fl):
            w = lambda q: np.stack([q[:, 0] * mi * co - q[:, 2] * si, -(q[:, 0] * mi * si + q[:, 2] * co), q[:, 1]], 1)  # noqa: E731
            Q = w(P) * s + np.array([p["x"], -p["z"], p["base"] - p["sink"]]); k = seen(Q)[F].any(1)
            if k.any():
                u, q = np.unique(F[k], return_inverse=True); parts.append(((Q[u] - e).astype("f4"), w(N)[u].astype("f4"), uv[u], c[u], np.full(k.sum(), i), q.reshape(-1, 3).astype("i4"), len(names)))
        names.append(p["piece"] + f" ({p['set']})")
    for st, r0, r1 in ((C.S / (C.N - 1), 0, far + 400),):                                       # the land
        n = int(r1 / st); j, i = int((z + C.S / 2) / st), int((x + C.S / 2) / st); J, I = np.meshgrid(np.arange(max(j - n, 0), min(j + n, C.N)), np.arange(max(i - n, 0), min(i + n, C.N)), indexing="ij"); Q = np.stack([I * st - C.S / 2, -(J * st - C.S / 2), np.maximum(H[J, I], 0.)], -1).reshape(-1, 3); m, n_ = J.shape; k = (np.arange(m - 1)[:, None] * n_ + np.arange(n_ - 1)).ravel(); F = np.concatenate([np.stack([k, k + n_ + 1, k + 1], 1), np.stack([k, k + n_, k + n_ + 1], 1)]); F = F[seen(Q, 60)[F].any(1)]; u, q = np.unique(F, return_inverse=True); q = q.reshape(-1, 3).astype("i4"); P = T((Q[u] - e).astype("f4")); N = fast.vnormals(P, T(q, torch.int32).contiguous()); s = N[:, 2:3]; hz = T(Q[u][:, 2:3].astype("f4")); c = T([.085, .088, .030]) + (T([.10, .098, .09]) - T([.085, .088, .030])) * ss(.72, .58, s); c = torch.where(hz < .1, T([.02, .03, .034]), c)
        parts.append((P, N, Q[u][:, :2].astype("f4") - e[:2].astype("f4"), c, np.full(len(q), make.NAMES.index("Turf")), q, len(names))); names.append("land")
    o = np.cumsum([0] + [len(q[0]) for q in parts]); M = {k: torch.cat([T(q[n]) for q in parts]) for n, k in enumerate(("P", "N", "UV", "tint"))}; M["F"] = torch.cat([T(q[5], torch.int32) + int(a) for q, a in zip(parts, o)]).contiguous(); M["mat"] = torch.cat([T(q[4], torch.long) for q in parts]); M["wet"] = M["P"][:, 0] * 0; M["who"] = torch.cat([torch.full((len(q[5]),), q[6], device=M["P"].device) for q in parts]); M["tiles"] = {i: (n, make.SLOTS[n][2], "rock/" + make.SLOTS[n][1]) for i, n in enumerate(make.NAMES) if make.SLOTS[n][1]}; M["names"] = names
    return M, f, lens


def main():
    a = sys.argv[1:]; opt = lambda k, d: a[a.index(k) + 1] if k in a else d; out = os.path.abspath(a[0]); os.makedirs(out, exist_ok=True); W = int(opt("--res", 1600)); crust = opt("--crust", None); ask = [q for q in a if ":" in q and q.split(":")[0] in CAMS and q.count(":") == 1]  # noqa: E731
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); J = json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"]
    for v in a[1].split(","):
        cam = CAMS[v] if v in CAMS else tuple(float(q) for q in v.split(":")); M, f, lens = scene(cam, H, J, crust); sh = view.shade(M, int(os.environ.get("CLIFFS_TEX", "2048"))); far = T([.60, .68, .78]); tag = opt("--tag", "") or ""; name = v if v in CAMS else "at_" + v.replace(":", "_"); crop = opt("--crop", None); print(v, len(M["F"]) / 1e6, "M triangles", flush=True); res = (W, W * 9 // 16)

        def haze(t, B, pos):
            s = sh(t, B, pos); k = (1 - torch.exp(-pos.norm(dim=1) / 9000.))[:, None]; s["albedo"] = s["albedo"] * (1 - k) + far * .5 * k; return s
        # which piece: the centre of each triangle that a pixel shows
        r = np.cross(f, [0, 0, 1.]); r /= np.linalg.norm(r); u = np.cross(r, f); q = M["P"] @ T(np.stack([r, u, f])).T; k = lens / 36. * res[0]; zc = q[:, 2]; scr = torch.stack([q[:, 0] / zc.clamp(min=.3) * k + res[0] / 2, -q[:, 1] / zc.clamp(min=.3) * k + res[1] / 2, torch.where(zc > .3, 1 - .3 / zc.clamp(min=.3), torch.full_like(zc, -1.))], 1).contiguous(); _, ids = fast.raster(scr, M["F"], *res); ids = ids.view(res[1], res[0]).cpu().numpy(); who = M["who"].cpu().numpy()
        for s in ask:
            if s.split(":")[0] == v:
                x, y = (float(q) for q in s.split(":")[1].split(",")); i = ids[int(y * res[1] / 1080), int(x * res[0] / 1920)]; print("  ", s, "->", M["names"][who[i - 1]] if i else "sky", *([] if not i else [(M["P"][M["F"][i - 1].long()].mean(0).cpu().numpy() + [cam[0], -cam[1], 0]).round(1).tolist()]), flush=True)
        if "--ids" in a:
            c = np.bincount(who[ids[ids > 0] - 1], minlength=len(M["names"])); print("  ", [(M["names"][i], int(c[i])) for i in np.argsort(-c)[:25] if c[i] > 200])
        if "--none" not in a:
            im = fast.render(M["P"], M["F"], M["N"], haze, (0., 0., 0.), f, lens=lens, res=res, sun=[float(q) for q in opt("--sun", "").split(",")] if "--sun" in a else SUN.get(v, (-.55, -.6, .62)), ss=2, exposure=float(os.environ.get("CLIFFS_EXP", "1.35")), nsky=24)
            if crop:
                im = im.crop([int(float(q) * W / 1920) for q in crop.split(",")])
            im.save(os.path.join(out, f"S_{name}{tag}.jpg"), quality=88)
        del M; torch.mps.empty_cache()


if __name__ == "__main__":
    main()
