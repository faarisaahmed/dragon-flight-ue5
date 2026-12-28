"""Fast look at an exported .glb without Blender (point splatting: textures, relief, sun with shadow, sky with occlusion). For shape and
colour between real studio renders only.   python3 pv.py out.jpg file.glb eye=x,y,z at=x,y,z [lens=35] [res=960x540] [sun=x,y,z] [sunk=1]"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plants"))
import quick as Q  # noqa: E402
import plib as P  # noqa: E402
Image.MAX_IMAGE_PIXELS = None


def tex(path, n=1024):
    k = (path, n)
    if k not in Q.TX:
        im = Image.open(path); im.draft("RGB", (n, n)); im = im.convert("RGB")
        Q.TX[k] = np.asarray(im.resize((n, max(1, im.height * n // im.width)), Image.BOX) if im.width > n else im)
    return Q.TX[k]


def load(f):
    b = open(f, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    d, B = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]; t, s = Q.CT[a["componentType"]]; k = Q.NC[a["type"]]
        x = np.frombuffer(B, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
        return x / 255 if a.get("normalized") else x
    out = []
    im = lambda e: os.path.normpath(os.path.join(os.path.dirname(f), d["images"][d["textures"][e["index"]]["source"]]["uri"])) if e else None  # noqa: E731
    for m in d["meshes"]:
        for p in m["primitives"]:
            A = p["attributes"]; mt = d["materials"][p["material"]]
            z = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)  # noqa: E731
            df = mt.get("extensions", {}).get("KHR_materials_diffuse_transmission", {})
            out.append(dict(p=z(acc(A["POSITION"])), n=z(acc(A["NORMAL"])), u=acc(A["TEXCOORD_0"]), c=acc(A["COLOR_0"])[:, :3], t=acc(p["indices"]).reshape(-1, 3).astype(np.int64), two=mt.get("doubleSided", False),
                            d=im(mt["pbrMetallicRoughness"]["baseColorTexture"]), nm=im(mt.get("normalTexture")), tr=im(df.get("diffuseTransmissionColorTexture")), k=df.get("diffuseTransmissionFactor", 0), a=False, name=mt["name"]))
    return out


def pick(A, uv):
    return A[np.clip((np.mod(uv[:, 1], 1) * A.shape[0]).astype(int), 0, A.shape[0] - 1), np.clip((np.mod(uv[:, 0], 1) * A.shape[1]).astype(int), 0, A.shape[1] - 1)]


def shoot(prims, eye, at, path, lens=35, res="960x540", sun=(-.55, -.5, .62), sunk=1.0, ss=2, gz=0.0, ev=1.0):
    W, H = [int(v) * ss for v in res.split("x")]
    rng = np.random.default_rng(1)
    I3 = np.eye(3); T0 = np.zeros(3)
    parts = [(q, I3, T0, 0) for q in prims]
    e, proj, ray = Q.persp(eye, at, lens, W, H)
    Z, ID, stt = Q.splat(parts, proj, W, H, 1.8, rng, True)
    yy, xx = np.mgrid[0:H, 0:W]
    D = ray(xx.ravel() + .5, yy.ravel() + .5)
    fw = P.norm(np.array(at, float) - np.array(eye, float))
    ze = Z / 1.0
    with np.errstate(divide="ignore", invalid="ignore"):
        tg = np.where(D[:, 2] < -1e-4, (e[2] - gz) / -D[:, 2], 1e9)
    zg = tg * (D @ fw)
    hit = ID >= 0
    gnd = (zg < ze) & (tg < 400)
    hit &= ~gnd
    z = np.where(gnd, zg, ze).astype("f4")
    X_ = e + D * (z / np.maximum(D @ fw, 1e-6))[:, None]
    # contact shadows of the sky: occlusion on the depth picture, two sizes
    zi = z.reshape(H, W)
    f = lens / 36 * W
    ao = np.zeros((H, W), "f4")
    dirs = [(np.cos(a), np.sin(a)) for a in np.arange(16) * 2.399]
    for R in (.05, .22, .8):
        o = np.zeros((H, W), "f4")
        for k, (cx, cy) in enumerate(dirs):
            r = R * ((k + .5) / 16) ** .5
            px = np.clip(f * r / np.maximum(zi, .05), 1, 220)
            jx, jy = np.clip((np.arange(W)[None] + cx * px), 0, W - 1).astype(int), np.clip((np.arange(H)[:, None] + cy * px), 0, H - 1).astype(int)
            dz = zi - zi[jy, jx]
            o += np.where((dz > R * .12) & (dz < R * 2.5), 1.0, 0)
        ao = np.maximum(ao, 0) + o / 16 * .62
    amb = np.clip(1.12 - ao * 1.05, .06, 1).ravel()
    L = P.norm(np.array(sun, float)); sr = P.norm(np.cross(L, [0, 0, 1.0])); su = np.cross(sr, L)
    allp = np.concatenate([q["p"][:: max(1, len(q["p"]) // 4000)] for q in prims])
    foc = (allp.min(0) + allp.max(0)) / 2
    vis = X_[hit]
    if len(vis):
        foc = np.median(vis, 0)
        ext = np.percentile(np.linalg.norm(vis - foc, axis=1), 97) * 1.2 + .3
    else:
        ext = 5
    SN = 2000
    sp = lambda q: np.stack([((q - foc) @ sr / ext + 1) / 2 * SN, ((q - foc) @ su / ext + 1) / 2 * SN, 1000 - (q - foc) @ L], 1)  # noqa: E731
    SZ, _, _ = Q.splat(parts, sp, SN, SN, 1.6, rng, False)

    def lit(q):
        s = sp(q); o = np.zeros(len(q))
        for a, b in ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1)):
            i, j = np.clip(s[:, 0] + a * 1.3, 0, SN - 1).astype(int), np.clip(s[:, 1] + b * 1.3, 0, SN - 1).astype(int)
            o += s[:, 2] < SZ[j * SN + i] + max(.006, ext / SN * 3)
        return o / 5
    sky, sc = np.array([.70, .74, .80]) * (1.35 - .35 * min(sunk, 1)), np.array([2.1, 1.95, 1.7]) * sunk
    img = np.where(D[:, 2:] > 0, np.array([.60, .67, .78]) * (1 - .35 * D[:, 2:]) + .12, .3)
    if gnd.any():
        q = X_[gnd]
        G = Q.lin(pick(tex(os.path.join(P.ROOT, "Data/Photoreal/_cache/polyhaven/tex/leafy_grass/diff.jpg"), 2048), q[:, :2] / 2.2)) * np.array([.62, .82, .40])
        img[gnd] = G * (sky * amb[gnd][:, None] + sc * L[2] * lit(q)[:, None])
    n = sum(len(s[1]) for s in stt)
    out = np.zeros((n, 3)); px = np.full(n, -1, np.int64); px[ID[hit]] = np.where(hit)[0]
    o = 0
    for q, tt, bc, M, rn in stt:
        m = len(tt); k = np.where(px[o:o + m] >= 0)[0]
        if len(k):
            tk, bk = tt[k], bc[k]
            g = lambda a: np.einsum("nij,ni->nj", a[tk], bk)  # noqa: E731
            uv, c, nn = g(q["u"]), g(q["c"]), P.norm(g(q["n"]))
            pp = px[o + k]
            V = -D[pp]
            back = (nn * V).sum(1) < 0
            if q["two"]:
                nn = np.where(back[:, None], -nn, nn)
            if q["nm"]:
                a = q["p"][tk[:, 1]] - q["p"][tk[:, 0]]; b = q["p"][tk[:, 2]] - q["p"][tk[:, 0]]
                ua = q["u"][tk[:, 1]] - q["u"][tk[:, 0]]; ub = q["u"][tk[:, 2]] - q["u"][tk[:, 0]]
                dt = ua[:, :1] * ub[:, 1:] - ub[:, :1] * ua[:, 1:]
                dt = np.where(np.abs(dt) < 1e-12, 1e-12, dt)
                tx, ty = (a * ub[:, 1:] - b * ua[:, 1:]) / dt, (b * ua[:, :1] - a * ub[:, :1]) / dt
                nt = pick(tex(q["nm"]), uv).astype("f4") / 127.5 - 1
                nn = P.norm(nn * nt[:, 2:] + P.norm(tx) * nt[:, :1] - P.norm(ty) * nt[:, 1:2])
            al = Q.lin(pick(tex(q["d"]), uv)) * c
            s = lit(X_[pp])[:, None]; nl = (nn @ L)[:, None]
            col = al * (1 - q["k"]) * (sky * (.55 + .45 * nn[:, 2:]) * amb[pp][:, None] + sc * np.maximum(nl, 0) * s)
            if q["tr"]:
                col += Q.lin(pick(tex(q["tr"]), uv)) * c * q["k"] * (sky * .55 * amb[pp][:, None] + sc * np.maximum(-nl, 0) * s)
            if not q["two"] and os.environ.get("BACK"):
                col[back] = (1, 0, 1)
            out[o + k] = col
        o += m
    img[hit] = out[ID[hit]]
    I = img.reshape(H // ss, ss, W // ss, ss, 3).mean((1, 3)) * 1.35 * ev
    I = I * (1 + I / 9) / (1 + I)
    I = np.where(I <= .0031308, I * 12.92, 1.055 * np.clip(I, 0, 1) ** (1 / 2.4) - .055)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.fromarray((np.clip(I * 1.1, 0, 1) * 255).astype(np.uint8)).save(path, quality=92)


if __name__ == "__main__":
    a = dict(x.split("=", 1) for x in sys.argv[3:])
    v = lambda s: [float(q) for q in s.split(",")]  # noqa: E731
    pr = load(sys.argv[2])
    es, ts = a["eye"].split("/"), a["at"].split("/")
    for i, (e_, t_) in enumerate(zip(es, ts)):
        o_ = sys.argv[1] if len(es) == 1 else sys.argv[1].replace(".jpg", f"_{i}.jpg")
        shoot(pr, v(e_), v(t_), o_, float(a.get("lens", 35)), a.get("res", "960x540"), v(a.get("sun", "-.55,-.5,.62")), float(a.get("sunk", 1)))
