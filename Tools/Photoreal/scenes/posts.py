"""The six mooring posts of Village/jetty_a.glb: weathered grey driftwood with open checks, a broken head and a waist worn by ropes, in place of smooth brown cylinders.
Everything else in the file stays byte for byte; each post keeps its place, height, thickness and its rope.   python3 Tools/Photoreal/scenes/posts.py [out.glb]
Run again after harbour/build.py jetty_a, then bl.py --cpu scenes/lite.py -- jetty_a (also --far). A file that has it already is left alone."""
import json
import os
import struct
import sys

import numpy as np

V = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal", "Village")
F = os.path.join(V, "jetty_a.glb"); SETS = dict(PR_HB_PlankTar=("PR_Driftwood", "Driftwood", "HB_PlankTar"))
TYPE, WIDE = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}, dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def waves(rng, n, lo, hi):
    """a smooth random function of (angle, height) as a sum of waves; whole numbers round the post, so that it closes"""
    k = [(int(rng.integers(lo[0], hi[0] + 1)) * rng.choice([-1, 1]), rng.uniform(lo[1], hi[1]), rng.uniform(0, 6.283)) for _ in range(n)]
    return lambda a, z: sum(np.sin(i * a + w * z + p) for i, w, p in k) / np.sqrt(n / 2)


def post(P, rng, roped):
    """P: the old post's points, height along y. -> side and head as (points, uv, colour, faces)"""
    y0, y1 = P[:, 1].min(), P[:, 1].max(); H = y1 - y0; c = [np.array([(np.ptp(q[:, k]) / 2 + q[:, k].min()) for k in (0, 2)]) for q in (P[P[:, 1] < y0 + .25], P[P[:, 1] > y1 - .25])]; R = [np.ptp(q[:, 0]) / 4 + np.ptp(q[:, 2]) / 4 - .003 for q in (P[P[:, 1] < y0 + .25], P[P[:, 1] > y1 - .25])]
    n = int(rng.integers(6, 9)); at = np.sort((np.arange(n) + rng.uniform(.1, .9, n)) * 6.283 / n); big = rng.integers(n); wd = rng.uniform(.005, .012, n); dp = rng.uniform(.010, .024, n); wd[big], dp[big] = .021, .055
    lo, hi = y1 - rng.uniform(.35, 1.5, n), np.full(n, y1 + .2); lo[big] = y0 + .5
    for i in range(n):                                                                         # some checks do not reach the head
        if i != big and rng.random() < .4:
            m = rng.uniform(y0 + .9, y1 - .35); lo[i], hi[i] = m - rng.uniform(.25, .5), m + rng.uniform(.12, .3)
    r = .125; fine = np.concatenate([at[i] + np.array([-1.3, -.55, -.2, .2, .55, 1.3]) * wd[i] / r for i in range(n)]); even = np.arange(64) / 64 * 6.283; even = even[[np.abs((e - fine + 3.1416) % 6.2832 - 3.1416).min() > .035 for e in even]]
    A = np.sort(np.concatenate([fine % 6.2832, even])); A = A - A[0]; off = np.sort(np.concatenate([fine % 6.2832, even]))[0]; A = np.append(A, 6.28318) + off
    Y = np.concatenate([np.linspace(y0, 1.0, 12)[:-1], np.linspace(1.0, y1 - .05, 46)[:-1], y1 - np.array([.05, .032, .018, .008, .0])]); a, y = np.meshgrid(A, Y, indexing="ij")
    grain, lump, wand, rag = waves(rng, 14, (9, .6), (30, 5.)), waves(rng, 5, (1, .8), (4, 3.5)), waves(rng, 3, (0, 2.), (1, 5.)), waves(rng, 7, (1, 0), (7, 0))
    t = (y - y0) / H; rad = (R[0] + (R[1] - R[0]) * t) * (1 + .030 * lump(a, y)) + .0017 * grain(a, y)
    groove = np.exp(-((y - 1.665 - .008 * np.sin(a + 1.)) / .060) ** 2); rad -= (.006 if roped else .009) * groove * (1 + .25 * lump(a * 1., y * 2))        # the waist the lines have worn
    dark = np.zeros_like(a)
    for i in range(n):
        d = np.abs((a - at[i] + 3.14159) % 6.28318 - 3.14159) * r / wd[i]; on = smooth(y, lo[i], lo[i] + .22) * (1 - smooth(y, hi[i] - .15, hi[i])) if hi[i] < y1 else smooth(y, lo[i], lo[i] + .3); v = (1 - smooth(d, .15, 1.0)) * on; rad -= dp[i] * v; dark = np.maximum(dark, v)
    worn = smooth(y, y1 - .06, y1); rad -= worn * (.012 + .008 * np.abs(rag(a, 0)))                                                       # rounded and frayed head
    top = y - worn * np.clip(.012 + .012 * rag(a, 0) + .020 * np.maximum(0, np.cos(a - at[big] - .5)), 0, .05) - worn * dark * .02
    u = a + .035 * wand(0 * a, y); cx, cz = c[0][0] + (c[1][0] - c[0][0]) * t, c[0][1] + (c[1][1] - c[0][1]) * t; Q = np.stack([cx + rad * np.cos(u), top, cz + rad * np.sin(u)], -1)
    tone = rng.uniform(.23, .34); col = np.array([1., .92, .83]) * tone; C = np.broadcast_to(col, Q.shape).copy(); C *= (1 + .13 * grain(a, y * .6) * .6 + .10 * lump(a + 2, y))[..., None]
    wet = 1 - smooth(y + .06 * lump(a, 0), 1.12, 1.42); C *= 1 - wet[..., None] * np.array([.42, .36, .46]); green = (1 - smooth(y, .55, 1.05))[..., None]; C *= 1 - green * np.array([.45, .40, .48])
    rub = np.exp(-((y - 1.69) / .085) ** 2)[..., None]; C *= 1 - rub * np.array([.40, .46, .54]) * (.75 + .25 * lump(a, 3 * y))[..., None]; C *= 1 - .80 * dark[..., None]; C *= 1 - .25 * (worn * (rag(a, 1) > .3))[..., None]
    uv = np.stack([a * r + rng.random(), y + rng.random()], -1); na, ny = a.shape; i = np.arange(na * ny).reshape(na, ny); q0, q1, q2, q3 = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    side = [Q.reshape(-1, 3), uv.reshape(-1, 2), C.reshape(-1, 3), np.concatenate([np.stack([q0, q2, q1], 1), np.stack([q0, q3, q2], 1)])]
    K = np.array([1., .86, .68, .48, .28, .10]); rim = Q[:, -1]; mid = np.array([cx[0, -1], rim[:, 1].mean() - .004, cz[0, -1]]); B = mid + (rim - mid) * K[:, None, None]; dk = dark[:, -1] * K[:, None] ** .5; B[1:, :, 1] += (.0022 * np.sin(K[1:, None] * 40 + a[None, :, 0] * 3)) - .030 * dk[1:] * (K[1:, None] > .15)           # the head: rings, and the checks run in towards the heart
    B = np.concatenate([B.transpose(1, 0, 2), np.broadcast_to(mid - [0, .004, 0], (na, 1, 3))], 1); dk = np.concatenate([dk.T, np.zeros((na, 1))], 1); m = B.shape[1]; e = (B - mid)[..., [0, 2]] / .25 * .82 + .5
    D = (np.array([1., .93, .84]) * tone * 1.5) * (1 - .8 * dk)[..., None]; i = np.arange(na * m).reshape(na, m); q0, q1, q2, q3 = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel(); cap = [B.reshape(-1, 3), e.reshape(-1, 2), D.reshape(-1, 3), np.concatenate([np.stack([q0, q2, q1], 1), np.stack([q0, q3, q2], 1)])]
    k0 = len(cap[0]); foot = Q[:, 0]; low = np.concatenate([foot, [foot.mean(0)]]); cap[3] = np.concatenate([cap[3], k0 + np.stack([np.arange(na - 1), np.arange(1, na), np.full(na - 1, na)], 1)]); cap[0] = np.concatenate([cap[0], low]); cap[1] = np.concatenate([cap[1], (low - low[-1])[:, [0, 2]] / .25 * .82 + .5]); cap[2] = np.concatenate([cap[2], np.full((na + 1, 3), .25)])
    return side, cap


def normals(P, F_, closed):
    n = np.zeros_like(P); f = np.cross(P[F_[:, 1]] - P[F_[:, 0]], P[F_[:, 2]] - P[F_[:, 0]])
    for k in range(3):
        np.add.at(n, F_[:, k], f)
    key = np.unique(np.round(P, 5), axis=0, return_inverse=True)[1].ravel(); s = np.zeros((key.max() + 1, 3)); np.add.at(s, key, n); n = s[key]; return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else F; b = open(F, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); B = b[28 + n:]
    if j["asset"].get("extras", {}).get("posts"):
        print("the posts are done already"); return
    def view(i):
        v = j["bufferViews"][i]; o = v.get("byteOffset", 0); return B[o:o + v["byteLength"]]
    def read(i):
        a = j["accessors"][i]; return np.frombuffer(view(a["bufferView"]), TYPE[a["componentType"]], a["count"] * WIDE[a["type"]], a.get("byteOffset", 0)).reshape(a["count"], -1)
    name = [m["name"] for m in j["materials"]]; prims = {name[p["material"]]: p for p in j["meshes"][0]["primitives"]}; wood, end = prims["PR_HB_PlankTar"], prims["PR_HB_LogEnd"]; P = read(wood["attributes"]["POSITION"]); rng = np.random.default_rng(1027); sides, caps = [], []; rope = np.concatenate([read(prims[k]["attributes"]["POSITION"]) for k in ("PR_HB_Rope", "PR_HB_RopeTar")])
    for x in (5., 13., 21.5):
        for z in (-1.36, 1.36):
            k = (np.abs(P[:, 0] - x) < .5) & (np.abs(P[:, 2] - z) < .4); q = (np.abs(rope[:, 0] - x) < .16) & (np.abs(rope[:, 2] - z) < .16) & (np.abs(rope[:, 1] - 1.66) < .06); s, c = post(P[k], rng, q.sum() > 200); sides.append(s); caps.append(c); print("post", x, z, "old points", int(k.sum()), "rope points", int(q.sum()), "triangles", len(s[3]) + len(c[3]))
    new = {}
    for p, parts in ((wood, sides), (end, caps)):
        o = np.cumsum([0] + [len(q[0]) for q in parts]); X = np.concatenate([q[0] for q in parts]); I = np.concatenate([q[3] + k for q, k in zip(parts, o)]); N = normals(X, I, True)
        for key, v in (("POSITION", X.astype("<f4")), ("NORMAL", N.astype("<f4")), ("TEXCOORD_0", np.concatenate([q[1] for q in parts]).astype("<f4")), ("COLOR_0", np.concatenate([np.round(np.clip(np.concatenate([q[2] for q in parts]), .03, 1) * 255), np.full((len(X), 1), 255)], 1).astype("u1"))):
            a = j["accessors"][p["attributes"][key]]; a["count"] = len(v); new[a["bufferView"]] = v.tobytes()
            if key == "POSITION":
                a["min"], a["max"] = [float(q) for q in v.min(0)], [float(q) for q in v.max(0)]
        a = j["accessors"][p["indices"]]; a["count"] = I.size; a["componentType"] = 5125; new[a["bufferView"]] = I.astype("<u4").tobytes()
    m = j["materials"][wood["material"]]; m["name"], to, frm = SETS[m["name"]]
    for im in j["images"]:
        im["uri"], im["name"] = im["uri"].replace(f"{frm}/T_{frm}_", f"{to}/T_{to}_"), im["name"].replace(f"T_{frm}_", f"T_{to}_")
        assert os.path.exists(os.path.join(V, im["uri"])), im["uri"]
    bag = []; pos = 0
    for i, v in enumerate(j["bufferViews"]):
        d = new.get(i) or view(i); v["byteOffset"], v["byteLength"] = pos, len(d); d += b"\0" * (-len(d) % 4); bag.append(d); pos += len(d)
    j["buffers"] = [dict(byteLength=pos)]; j["asset"].setdefault("extras", {})["posts"] = 1; t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4)
    with open(out, "wb") as f:
        f.write(struct.pack("<4sIIII", b"glTF", 2, 28 + len(t) + pos, len(t), 0x4E4F534A) + t + struct.pack("<II", pos, 0x004E4942)); [f.write(d) for d in bag]
    print("written", os.path.basename(out), round((28 + len(t) + pos) / 1e6, 1), "MB")


main()
