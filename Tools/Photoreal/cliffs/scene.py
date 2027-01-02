"""The exported pieces as the cameras of the final scenes see them, in half a minute: land, kit and rock skin in the small rasteriser (fast.py), no Blender. For judging shape, skyline and what a fault in a scene belongs to.
    bl.py --cmd python3 cliffs/scene.py OUT_FOLDER view[,view...] [--crust FOLDER] [--ask view:x,y ...] [--crop x0,y0,x1,y1] [--res 1600] [--ids] [--sun x,y,z] [add=piece:x:z:base:yaw:scale ...]
 view     a name of CAMS, or x:z:heading:eye:lens:pitch (eye below 3: metres over the ground)
 --crust  tiles of the skin that lie in this folder are taken from there (trial builds); --ask: which piece is at this place of a picture 1920 x 1080"""
import json
import math
import os
import struct
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "terrain")]
import common as C  # noqa: E402
import fast  # noqa: E402
import make  # noqa: E402
import view  # noqa: E402
from geo import ss  # noqa: E402
from strata import T  # noqa: E402

CAMS = {"lane": (13152.4, 17712.6, 317., 1.62, 28, -3.), "fire": (4252.4, 6957.2, 266., 1.85, 30, -3.5), "nets": (4236.6, 6958.2, 254., 1.45, 27, -3.5), "harbour": (57., -2284., 341., 2.5, 29, 1.), "flight": (-45., -1335., 27., 126., 24, -8.), "farms": (330., -1490., 36., 158., 30, -14.), "birds": (-6150., -16172., 326., 92., 28, -5.)}
KIT = os.path.join(C.ROOT, "Data", "Photoreal", "Cliffs"); SUN = {"lane": (-.45, -.5, .7), "fire": (-.9, .35, .35), "nets": (-.9, .35, .35), "harbour": (-.69, -.71, .35), "flight": (.14, -.99, .9), "farms": (-.87, .5, .7), "birds": (-.85, -.53, .7)}
CT = {5126: ("<f4", 4), 5121: ("u1", 1), 5125: ("<u4", 4), 5123: ("<u2", 2)}; NC = {"VEC2": 2, "VEC3": 3, "VEC4": 4, "SCALAR": 1}


def load(f, bare=False):
    """P, N (glTF axes), UV in metres, tint, slot of each triangle, F; bare: only P and F"""
    b = np.memmap(f, "u1", "r"); n = struct.unpack("<I", b[12:16].tobytes())[0]; G = json.loads(b[20:20 + n].tobytes()); o = 28 + n; out = []

    def arr(k):
        a = G["accessors"][k]; v = G["bufferViews"][a["bufferView"]]; t, z = CT[a["componentType"]]; c = NC[a["type"]]; s = o + v.get("byteOffset", 0) + a.get("byteOffset", 0); return np.frombuffer(b[s:s + a["count"] * z * c].tobytes(), t).reshape(-1, c)
    for m in G["meshes"]:
        for u in m["primitives"]:
            k = u["attributes"]
            if bare:
                out.append((arr(k["POSITION"]), arr(u["indices"]).reshape(-1, 3))); continue
            nm = G["materials"][u["material"]]["name"]; i = next((i for i, q in enumerate(make.NAMES) if make.SLOTS[q][0] == nm), 0); size = make.SLOTS[make.NAMES[i]][2]; P = arr(k["POSITION"]); uv = arr(k["TEXCOORD_0"]) * size if "TEXCOORD_0" in k else P[:, :2] * 0; uv = np.stack([uv[:, 0], size - uv[:, 1]], 1); c = arr(k["COLOR_0"])[:, :3] / 255. * .4 if "COLOR_0" in k else np.full((len(P), 3), .09)
            out.append((P, arr(k["NORMAL"]), uv.astype("f4"), c.astype("f4"), i, arr(u["indices"]).reshape(-1, 3).astype("i8")))
    return out


def scene(cam, H, rows, crust=None, far=2300., wide=1.12):
    x, z, head, eye, lens, pitch = cam; h = eye; c_ = C.S / (C.N - 1)
    if eye < 3:
        u, v = (x + C.S / 2) / c_, (z + C.S / 2) / c_; i, j = int(u), int(v); u, v = u - i, v - j; h = eye + max(0., (H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v)
    a = math.radians(head); e = np.array([x, -z, h]); p_ = math.radians(pitch); f = np.array([math.sin(a) * math.cos(p_), math.cos(a) * math.cos(p_), math.sin(p_)]); half = math.atan(18 / lens) * wide; r = np.array([math.cos(a), -math.sin(a)]); g = np.array([math.sin(a), math.cos(a)]); parts = []; names = []; todo = []

    def seen(P, m=0.):
        d = P[:, :2] - e[:2]; w = d[:, 0] * g[0] + d[:, 1] * g[1]; s = np.abs(d[:, 0] * r[0] + d[:, 1] * r[1]); return (s < np.maximum(w, 0) * math.tan(half) + 12 + m) & (w > -5) & (w < far)
    for p in rows:
        d = np.array([p["x"], -p["z"]]) - e[:2]; R = 130 * p["scale"] if p["set"] != "hero" else 400
        if p["piece"].startswith("boulder") and np.hypot(*d) > 500 or np.hypot(*d) - R > far or not (abs(d @ r) < max(d @ g, 0) * math.tan(half) + R and d @ g > -R):
            continue
        fl = os.path.join(KIT, p["piece"] + ".glb"); fl = os.path.join(crust, p["piece"] + ".glb") if crust and os.path.exists(os.path.join(crust, p["piece"] + ".glb")) else fl
        if not os.path.exists(fl):
            continue
        y = math.radians(p["yaw"]); co, si, s, mi = math.cos(y), math.sin(y), p["scale"], -1 if p.get("mirror") else 1; w = lambda q, co=co, si=si, mi=mi: np.stack([q[:, 0] * mi * co - q[:, 2] * si, -(q[:, 0] * mi * si + q[:, 2] * co), q[:, 1]], 1)  # noqa: E731
        todo.append((p, fl, w, s))
    # only what the camera sees is loaded with colours (and the skin whole, for its shadows): the kit's walls have a million triangles each
    k_ = lens / 36. * 2200; R3 = T(np.stack([np.r_[r, 0.], np.cross(np.r_[r, 0.], f), f]).T.astype("f4")); z_ = torch.full((2200 * 1240,), 0x7FFFFFFF, dtype=torch.int32, device=fast.DEV); wh = torch.tensor([2200, 1240], dtype=torch.int32, device=fast.DEV); ids = torch.zeros(2200 * 1240, dtype=torch.int32, device=fast.DEV); H_ = []

    def screen(Q):
        q = T(Q) @ R3; zc = q[:, 2]; return torch.stack([q[:, 0] / zc.clamp(min=.3) * k_ + 1100, -q[:, 1] / zc.clamp(min=.3) * k_ + 620, torch.where(zc > 4., 1 - 4. / zc.clamp(min=4.), torch.full_like(zc, -1.))], 1).contiguous()
    got = lambda p, w, s, P: (w(P) * s + np.array([p["x"], -p["z"], p["base"] - p["sink"]]) - e).astype("f4")  # noqa: E731
    for go in (0, 1):
        for n, (p, fl, w, s) in enumerate(todo):
            for m, (P, F) in enumerate(load(fl, True)):
                F_ = T(F.astype("i4"), torch.int32).contiguous(); q = screen(got(p, w, s, P))
                if not go:
                    fast._L.depthpass(z_, q, F_, wh, threads=len(F_))
                else:
                    ids.zero_(); fast._L.idpass(ids, z_, q, F_, wh, threads=len(F_)); u = np.unique(ids.cpu().numpy()); H_.append(((n, m), u[u > 0] - 1))
        torch.mps.empty_cache()
    H_ = dict(H_)
    for n, (p, fl, w, s) in enumerate(todo):
        whole = p["piece"].startswith("crust")
        if not whole and not any(len(v) for (a_, _), v in H_.items() if a_ == n):
            continue
        for m, (P, N, uv, c, i, F) in enumerate(load(fl)):
            Q = got(p, w, s, P); k = np.nonzero(seen(Q + e)[F].any(1))[0] if whole else H_[n, m]
            if len(k):
                u, q = np.unique(F[k], return_inverse=True); parts.append((Q[u], w(N)[u].astype("f4"), uv[u], c[u], np.full(len(k), i), q.reshape(-1, 3).astype("i4"), len(names)))
        names.append(p["piece"] + f" ({p['set']})")
    for st, r0, r1 in ((C.S / (C.N - 1), 0, far + 400),):                                       # the land
        n = int(r1 / st); j, i = int((z + C.S / 2) / st), int((x + C.S / 2) / st); J, I = np.meshgrid(np.arange(max(j - n, 0), min(j + n, C.N)), np.arange(max(i - n, 0), min(i + n, C.N)), indexing="ij"); Q = np.stack([I * st - C.S / 2, -(J * st - C.S / 2), np.maximum(H[J, I], 0.)], -1).reshape(-1, 3); m, n_ = J.shape; k = (np.arange(m - 1)[:, None] * n_ + np.arange(n_ - 1)).ravel(); F = np.concatenate([np.stack([k, k + n_ + 1, k + 1], 1), np.stack([k, k + n_, k + n_ + 1], 1)]); F = F[seen(Q, 60)[F].any(1)]; u, q = np.unique(F, return_inverse=True); q = q.reshape(-1, 3).astype("i4"); P = T((Q[u] - e).astype("f4")); N = fast.vnormals(P, T(q, torch.int32).contiguous()); s = N[:, 2:3]; hz = T(Q[u][:, 2:3].astype("f4")); c = T([.060, .070, .024]) + (T([.10, .098, .09]) - T([.060, .070, .024])) * ss(.72, .58, s); c = torch.where(hz < .1, T([.02, .03, .034]), c)
        parts.append((P, N, Q[u][:, :2].astype("f4") - e[:2].astype("f4"), c, np.full(len(q), make.NAMES.index("Turf")), q, len(names))); names.append("land")
    o = np.cumsum([0] + [len(q[0]) for q in parts]); M = {k: torch.cat([T(q[n]) for q in parts]) for n, k in enumerate(("P", "N", "UV", "tint"))}; M["F"] = torch.cat([T(q[5], torch.int32) + int(a) for q, a in zip(parts, o)]).contiguous(); M["mat"] = torch.cat([T(q[4], torch.long) for q in parts]); M["wet"] = M["P"][:, 0] * 0; M["who"] = torch.cat([torch.full((len(q[5]),), q[6], device=M["P"].device) for q in parts]); M["tiles"] = {i: (n, make.SLOTS[n][2], "rock/" + make.SLOTS[n][1]) for i, n in enumerate(make.NAMES) if make.SLOTS[n][1]}; M["names"] = names
    return M, f, lens


def main():
    a = sys.argv[1:]; opt = lambda k, d: a[a.index(k) + 1] if k in a else d; out = os.path.abspath(a[0]); os.makedirs(out, exist_ok=True); W = int(opt("--res", 1600)); crust = opt("--crust", None); ask = [q for q in a if ":" in q and q.split(":")[0] in CAMS and q.count(":") == 1]  # noqa: E731
    H = C.read_r16(os.path.join(C.OUT, "Heightmap_8129.r16")); J = json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"]; J += [dict(piece=q[0], x=float(q[1]), z=float(q[2]), base=float(q[3]), yaw=float(q[4]), scale=float(q[5]), sink=0., set="trial") for q in (k.split("=", 1)[1].split(":") for k in a if k.startswith("add="))]
    for v in a[1].split(","):
        cam = CAMS[v] if v in CAMS else tuple(float(q) for q in v.split(":")); M, f, lens = scene(cam, H, J, crust); sh = view.shade(M, int(os.environ.get("CLIFFS_TEX", "2048"))); far = T([.60, .68, .78]); tag = opt("--tag", "") or ""; name = v if v in CAMS else "at_" + v.replace(":", "_"); crop = opt("--crop", None); print(v, len(M["F"]) / 1e6, "M triangles", flush=True); res = (W, W * 9 // 16)

        def haze(t, B, pos):
            s = sh(t, B, pos); k = (1 - torch.exp(-pos.norm(dim=1) / 450.))[:, None]; s["albedo"] = s["albedo"] * (1 - k) + far * .5 * k; return s
        # which piece: the centre of each triangle that a pixel shows
        r = np.cross(f, [0, 0, 1.]); r /= np.linalg.norm(r); u = np.cross(r, f); q = M["P"] @ T(np.stack([r, u, f])).T; k = lens / 36. * res[0]; zc = q[:, 2]; scr = torch.stack([q[:, 0] / zc.clamp(min=.3) * k + res[0] / 2, -q[:, 1] / zc.clamp(min=.3) * k + res[1] / 2, torch.where(zc > 4., 1 - 4. / zc.clamp(min=4.), torch.full_like(zc, -1.))], 1).contiguous(); _, ids = fast.raster(scr, M["F"], *res); ids = ids.view(res[1], res[0]).cpu().numpy(); who = M["who"].cpu().numpy()
        for s in ask:
            if s.split(":")[0] == v:
                x, y = (float(q) for q in s.split(":")[1].split(",")); i = ids[int(y * res[1] / 1080), int(x * res[0] / 1920)]; print("  ", s, "->", M["names"][who[i - 1]] if i else "sky", *([] if not i else [(M["P"][M["F"][i - 1].long()].mean(0).cpu().numpy() + [cam[0], -cam[1], 0]).round(1).tolist()]), flush=True)
        if "--ids" in a:
            c = np.bincount(who[ids[ids > 0] - 1], minlength=len(M["names"])); print("  ", [(M["names"][i], int(c[i])) for i in np.argsort(-c)[:25] if c[i] > 200])
        if "--none" not in a:
            im = fast.render(M["P"] * .05, M["F"], M["N"], haze, (0., 0., 0.), f, lens=lens, res=res, sun=[float(q) for q in opt("--sun", "").split(",")] if "--sun" in a else SUN.get(v, (-.55, -.6, .62)), ss=2, exposure=float(os.environ.get("CLIFFS_EXP", ".9")), nsky=24, sm=8192)
            if crop:
                im = im.crop([int(float(q) * W / 1920) for q in crop.split(",")])
            im.save(os.path.join(out, f"S_{name}{tag}.jpg"), quality=88)
        del M; torch.mps.empty_cache()


if __name__ == "__main__":
    main()
