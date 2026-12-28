"""Seconds-fast preview of exported .glb pieces without Blender (numpy point splatting: texture, sun with shadow map, sky, light through leaves).
For shape and colour work between real renders only. python3 quick.py job.json   (same job format as look.py; ground: null | [r,g,b] | "PL_*_1m_*")"""
import json, math, os, struct, sys
import numpy as np
from PIL import Image
import plib as P

CT = {5126: ("<f4", 4), 5125: ("<u4", 4), 5123: ("<u2", 2), 5121: ("u1", 1)}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
TX, GL = {}, {}


def tex(path, alpha=False):
    k = (path, alpha)
    if k not in TX:
        im = Image.open(path)
        im = im.convert("RGBA" if alpha else "RGB")
        if im.width > 2048:
            im = im.resize((2048, im.height * 2048 // im.width), Image.BOX)
        TX[k] = np.asarray(im)
    return TX[k]


def lin(a):
    a = a.astype(np.float32) / 255
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def load(nm):
    if nm in GL:
        return GL[nm]
    f = f"{P.OUT}/{nm}.glb" if nm.startswith("PL_") else nm
    b = open(f, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    d, B = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]; t, s = CT[a["componentType"]]; k = NC[a["type"]]
        x = np.frombuffer(B, t, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
        return x / 255 if a.get("normalized") else x
    out = []
    for m in d["meshes"]:
        for p in m["primitives"]:
            A = p["attributes"]; x, q, u = acc(A["POSITION"]), acc(A["NORMAL"]), acc(A["TEXCOORD_0"])
            z = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)  # noqa: E731
            mt = d["materials"][p["material"]]
            im = lambda e: os.path.join(P.OUT, d["images"][d["textures"][e["index"]]["source"]]["uri"]) if e else None  # noqa: E731
            df = mt.get("extensions", {}).get("KHR_materials_diffuse_transmission", {})
            out.append(dict(p=z(x), n=z(q), u=u, c=acc(A["COLOR_0"]) if "COLOR_0" in A else np.tile([0, .5, .5, 1.], (len(x), 1)), t=acc(p["indices"]).reshape(-1, 3).astype(np.int64),
                            d=im(mt["pbrMetallicRoughness"].get("baseColorTexture")), tr=im(df.get("diffuseTransmissionColorTexture")), k=df.get("diffuseTransmissionFactor", 0), a=mt.get("alphaMode") == "MASK", nm=mt["name"]))
    GL[nm] = out
    return out


def splat(parts, proj, W, H, dens, rng, attrs):
    """parts: (prim, M, T, rnd). -> z buffer and attribute buffers"""
    Z = np.full(W * H, 1e9, np.float32); ID = np.full(W * H, -1, np.int64)
    store, base = [], 0
    for q, M, T, rn in parts:
        X = q["p"] @ M.T + T
        s = proj(X)                       # x, y, depth
        t = q["t"]
        a, b, c = s[t[:, 0]], s[t[:, 1]], s[t[:, 2]]
        ok = (np.minimum(np.minimum(a[:, 2], b[:, 2]), c[:, 2]) > .01)
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        ok &= (hi[:, 0] > 0) & (lo[:, 0] < W) & (hi[:, 1] > 0) & (lo[:, 1] < H)
        t, a, b, c = t[ok], a[ok], b[ok], c[ok]
        if not len(t):
            continue
        ar = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2
        ln = np.maximum(np.maximum(np.hypot(*(b - a)[:, :2].T), np.hypot(*(c - b)[:, :2].T)), np.hypot(*(a - c)[:, :2].T))
        w = np.minimum(ar * dens + ln * .5, 4000)
        k = np.floor(w + rng.random(len(w))).astype(np.int64)
        i = np.repeat(np.arange(len(t)), k)
        r1, r2 = np.sqrt(rng.random(len(i))), rng.random(len(i))
        bc = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1).astype(np.float32)
        pt = a[i] * bc[:, :1] + b[i] * bc[:, 1:2] + c[i] * bc[:, 2:]
        tt = t[i]
        if q["a"]:
            uv = np.einsum("nij,ni->nj", q["u"][tt], bc)
            A = tex(q["d"], True)
            al = A[np.clip((np.mod(uv[:, 1], 1) * A.shape[0]).astype(int), 0, A.shape[0] - 1), np.clip((np.mod(uv[:, 0], 1) * A.shape[1]).astype(int), 0, A.shape[1] - 1), 3]
            m = al > 100
            pt, tt, bc = pt[m], tt[m], bc[m]
        x, y = pt[:, 0].astype(np.int64), pt[:, 1].astype(np.int64)
        m = (pt[:, 0] >= 0) & (x < W) & (pt[:, 1] >= 0) & (y < H)
        px, dz = (y * W + x)[m], pt[m, 2].astype(np.float32)
        near = dz < Z[px]
        px, dz = px[near], dz[near]
        o = np.argsort(-dz, kind="stable")
        Z[px[o]] = dz[o]
        if attrs:
            win = Z[px] == dz
            ids = np.where(m)[0][near][win]
            ID[px[win]] = base + np.arange(len(ids))
            store.append((q, tt[ids], bc[ids], M, rn)); base += len(ids)
    return Z, ID, store


def persp(eye, at, lens, W, H):
    e, a = np.array(eye, float), np.array(at, float)
    f = P.norm(a - e); r = P.norm(np.cross(f, [0, 0, 1.0])); u = np.cross(r, f)
    k = lens / 36 * W

    def proj(X):
        d = X - e
        z = d @ f
        zz = np.where(np.abs(z) < 1e-6, 1e-6, z)
        return np.stack([W / 2 + k * (d @ r) / zz, H / 2 - k * (d @ u) / zz, z], 1)

    def ray(px, py):
        return P.norm(f[None] + ((px - W / 2) / k)[:, None] * r - ((py - H / 2) / k)[:, None] * u)
    return e, proj, ray


def shoot(J, parts, cam, path):
    W, H = map(int, J.get("res", "960x540").split("x"))
    ss = J.get("ss", 2); W *= ss; H *= ss
    rng = np.random.default_rng(1)
    e, proj, ray = persp(cam[0], cam[1], cam[2] if len(cam) > 2 else 50, W, H)
    Z, ID, st = splat(parts, proj, W, H, 1.6, rng, True)
    yy, xx = np.mgrid[0:H, 0:W]
    R = ray(xx.ravel() + .5, yy.ravel() + .5)
    # sun map
    L = P.norm(np.array(J.get("sun", [-.5, -.55, .75]), float)); sr = P.norm(np.cross(L, [0, 0, 1.0])); su = np.cross(sr, L)
    hit = ID >= 0
    fw = P.norm(np.array(cam[1], float) - np.array(cam[0], float))
    X = e + R * (Z / np.maximum(R @ fw, 1e-6))[:, None] * 1.0
    foc = np.median(X[hit], 0) if hit.any() else np.zeros(3)
    ext = np.percentile(np.linalg.norm(X[hit] - foc, axis=1), 96) * 1.15 + .05 if hit.any() else 1
    SN = 1400
    sp = lambda q: np.stack([((q - foc) @ sr / ext + 1) / 2 * SN, ((q - foc) @ su / ext + 1) / 2 * SN, 1000 - (q - foc) @ L], 1)  # noqa: E731
    SZ, _, _ = splat(parts, sp, SN, SN, 1.6, rng, False)

    def lit(q):
        s = sp(q); o = np.zeros(len(q)); 
        for a, b in ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1)):
            i, j = np.clip(s[:, 0] + a * 1.2, 0, SN - 1).astype(int), np.clip(s[:, 1] + b * 1.2, 0, SN - 1).astype(int)
            o += s[:, 2] < SZ[j * SN + i] + max(.0025, ext / SN * 2.5)
        return o / 5
    sky = np.array([.62, .70, .82]); sun = np.array([2.3, 2.1, 1.8]) * J.get("sunk", 1)
    img = np.where(R[:, 2:] > 0, np.array([.55, .66, .82]) * (1 - .4 * R[:, 2:]) + .15, .18)
    g = J.get("gcol", [.055, .075, .028])
    if g and e[2] > 0:
        m = (~hit | (Z / np.maximum(R @ fw, 1e-6) > e[2] / np.maximum(-R[:, 2], 1e-6))) & (R[:, 2] < -1e-4)
        q = e + R[m] * (e[2] / -R[m, 2])[:, None]
        img[m] = np.array(g) * (sky * .75 + sun * L[2] * lit(q)[:, None]); ID[m] = -1; hit = ID >= 0
    out = np.zeros((sum(len(s[1]) for s in st), 3))
    o = 0
    need = np.zeros(len(out), bool); need[ID[hit]] = True
    px = np.zeros(len(out), np.int64); px[ID[hit]] = np.where(hit)[0]
    for q, tt, bc, M, rn in st:
        n = len(tt); k = np.where(need[o:o + n])[0]
        if len(k):
            f = lambda a: np.einsum("nij,ni->nj", a[tt[k]], bc[k])  # noqa: E731
            uv, c = f(q["u"]), f(q["c"]); nn = P.norm(f(q["n"]) @ np.linalg.inv(M))
            A = tex(q["d"], q["a"])
            i, j = np.clip((np.mod(uv[:, 1], 1) * A.shape[0]).astype(int), 0, A.shape[0] - 1), np.clip((np.mod(uv[:, 0], 1) * A.shape[1]).astype(int), 0, A.shape[1] - 1)
            al = lin(A[i, j, :3])
            ti = np.clip(c[:, 2] + rn, 0, 1)[:, None]
            tn = np.array([.76, .80, .74]) + ti * np.array([.48, .40, .52])
            p = px[o + k]
            V = -R[p]
            sd = np.sign((nn * V).sum(1))[:, None]; sd[sd == 0] = 1
            nn = nn * sd
            s = lit(X[p])[:, None]; nl = (nn @ L)[:, None]
            amb = sky * (.55 + .45 * nn[:, 2:]) * (.35 + .65 * c[:, 3:4])
            col = al * tn * (1 - q["k"]) * (amb + sun * np.maximum(nl, 0) * s)
            if q["tr"]:
                B = tex(q["tr"]); i, j = np.clip((np.mod(uv[:, 1], 1) * B.shape[0]).astype(int), 0, B.shape[0] - 1), np.clip((np.mod(uv[:, 0], 1) * B.shape[1]).astype(int), 0, B.shape[1] - 1)
                col += lin(B[i, j, :3]) * tn * q["k"] * (sky * .5 + sun * np.maximum(-nl, 0) * s)
            out[o + k] = col
        o += n
    img[hit] = out[ID[hit]]
    I = img.reshape(H, W, 3)
    I = I.reshape(H // ss, ss, W // ss, ss, 3).mean((1, 3)) * J.get("ev", 1.0) * 1.1
    I = I * (1 + I / 9) / (1 + I)
    I = np.where(I <= .0031308, I * 12.92, 1.055 * np.clip(I, 0, 1) ** (1 / 2.4) - .055)
    Image.fromarray((np.clip(I * 1.12, 0, 1) * 255).astype(np.uint8)).save(path, quality=92)


def run(J):
    rng = np.random.default_rng(3)
    parts = []

    def put(nm, x, y, yaw=0, s=1.0, z=0.0):
        c, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        rn = 0 if "_1m_" in nm or "_2m_" in nm else rng.uniform(-.18, .18)
        for q in load(nm):
            parts.append((q, np.array([[c, -sn, 0], [sn, c, 0], [0, 0, 1.0]]) * s, np.array([x, y, z], float), rn))
    for it in J["items"]:
        nm, x, y, yaw, s, z = (it + [0, 0, 0, 1, 0][len(it) - 1:])[:6]
        put(nm, x, y, yaw, s, z)
    g = J.get("ground")
    if isinstance(g, str) and g.startswith("PL_"):
        x0, x1, y0, y1 = J.get("area", [-2, 2, -2, 2]); st = 2 if "_2m_" in g else 1
        for i in range(x0, x1, st):
            for j in range(y0, y1, st):
                put(g, i, j, z=-.004)
    fs = []
    for k, c in J["cams"].items():
        fs.append(f"{J['out']}_{k}.jpg"); shoot(J, parts, c, fs[-1])
    return fs


if __name__ == "__main__":
    for f in sys.argv[1:]:
        jj = json.load(open(f))
        for J in jj if isinstance(jj, list) else [jj]:
            print(*run(J), flush=True)
