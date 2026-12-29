"""Fast software preview (a few seconds, no queue slot): textures, normal maps, alpha-tested hair, one soft key + sky + shadow map. For iterating only; look.py judges.
venv python quick.py id[,id] out.png [az] [dist] [at z offset] [size]"""
import sys, numpy as np, common as K, geo as G, os
from numba import njit
from PIL import Image
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055); lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


@njit(cache=True)
def rast(S, Z, UV, tex, alpha, zb, ti, bb, base):
    H, W = zb.shape; th, tw = alpha.shape
    for t in range(S.shape[0]):
        a, b, c = S[t, 0], S[t, 1], S[t, 2]; d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-9 or min(Z[t, 0], Z[t, 1], Z[t, 2]) <= .02: continue
        x0, x1 = max(int(min(a[0], b[0], c[0])), 0), min(int(max(a[0], b[0], c[0])) + 1, W - 1); y0, y1 = max(int(min(a[1], b[1], c[1])), 0), min(int(max(a[1], b[1], c[1])) + 1, H - 1)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px, py = x + .5, y + .5; w1 = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / d; w2 = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / d; w0 = 1 - w1 - w2
                if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6: continue
                q0, q1, q2 = w0 / Z[t, 0], w1 / Z[t, 1], w2 / Z[t, 2]; iz = q0 + q1 + q2; z = 1 / iz
                if z >= zb[y, x]: continue
                q0 /= iz; q1 /= iz; q2 /= iz
                if tex:
                    u = q0 * UV[t, 0, 0] + q1 * UV[t, 1, 0] + q2 * UV[t, 2, 0]; v = q0 * UV[t, 0, 1] + q1 * UV[t, 1, 1] + q2 * UV[t, 2, 1]
                    h = (x * 73856093) ^ (y * 19349663) ^ ((t // 2) * 83492791); h = (h ^ (h >> 13)) * 1274126177 & 0xffffff
                    if alpha[int((1 - v) * th) % th, int(u * tw) % tw] <= (h / 16777216.) * .92 + .04: continue
                zb[y, x] = z; ti[y, x] = t + base; bb[y, x, 0] = q0; bb[y, x, 1] = q1; bb[y, x, 2] = q2


def cam(tg, az, el, dist, lens, W, H):
    a, e = np.radians(az), np.radians(el); d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]); o = tg + d * dist; f = -d; r = np.cross(f, [0, 0, 1.]); r /= np.linalg.norm(r); u = np.cross(r, f); k = lens / 36 * max(W, H); return o, r, u, f, k


def proj(V, c, W, H): o, r, u, f, k = c; q = V - o; z = q @ f; return np.stack([W / 2 + (q @ r) / z * k, H / 2 - (q @ u) / z * k], -1), z


def person(cid, az=-30, dist=.5, dz=-.03, size=(720, 900), el=0, hide=(), clay=False, lens=85, tgt=None, ss=int(os.environ.get("QSS", 2))):
    ss = ss; W, H = size[0] * ss, size[1] * ss; D = np.load(K.CACHE + f"/out/{cid}.npz"); T = K.TEX + f"/{cid}_"; im = lambda p: np.asarray(Image.open(p)).astype("f4") / 255; parts = []; V = D["V"]; N = G.vnormals(V, D["T"])
    for m, n in ((0, "skin_head"), (1, "skin_body")):
        s = D["mat"] == m; t = D["T"][s]
        if not os.path.exists(T + n + "_BaseColor.jpg"): parts.append((V[t], N[t], D["uv"][s], np.full((2, 2, 3), .35), None, None, .45)); continue
        parts.append((V[t], N[t], D["uv"][s], lin(im(T + n + "_BaseColor.jpg")), im(T + n + "_Normal.png")[..., :3], None, .45))
    s = D["mat"] == 2; parts.append((V[D["T"][s]], N[D["T"][s]], D["uv"][s] * 0, np.full((2, 2, 3), .06), None, None, .4))
    import eyes as EY, json; S = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))[cid]; ds = np.radians(S.get("squint", .6))
    for i, sd in enumerate((1, -1)):
        q = EY.meshes(D["eyec"][i], float(D["eyer"][i]), D["P"][D[f"rim{i}"]], D[f"up{i}"], sd, -sd * ds); et = lin(im(T + "eye_BaseColor.png"))
        for k in ("ball", "caruncle"): v, t, u = q[k]; n = G.vnormals(v, t); parts.append((v[t], n[t], u[t], et, None, None, .15 if k == "ball" else .3))
    hp = K.CACHE + f"/out/{cid}_hair.npz"
    if os.path.exists(hp):
        Q = np.load(hp)
        for k in ("hair", "beard", "brows", "lashes"):
            if k + "_V" in Q and k not in hide: a = im(T + k + "_BaseColor.png"); t = Q[k + "_T"]; parts.append((Q[k + "_V"][t], Q[k + "_N"][t], Q[k + "_U"][t], lin(a[..., :3]), None, a[..., 3], .35))
    P = np.concatenate([p[0] for p in parts]); Nn = np.concatenate([p[1] for p in parts]); U = np.concatenate([p[2] for p in parts]); pid = np.concatenate([np.full(len(p[0]), i) for i, p in enumerate(parts)]); e = D["eyec"].mean(0); tg = np.array(tgt) if tgt is not None else np.array([0, e[1] + .02, e[2] + dz]); C = cam(tg, az, el, dist, lens, W, H)
    def draw(C, W, H):
        zb = np.full((H, W), 1e9); ti = np.full((H, W), -1, "i4"); bb = np.zeros((H, W, 3)); s, z = proj(P, C, W, H); b = 0
        for p in parts: n = len(p[0]); rast(s[b:b + n], z[b:b + n], p[2].astype("f8"), p[5] is not None, p[5].astype("f4") if p[5] is not None else np.zeros((1, 1), "f4"), zb, ti, bb, b); b += n
        return zb, ti, bb
    zb, ti, bb = draw(C, W, H); M = ti >= 0; t = ti[M]; b = bb[M][..., None]; p = (P[t] * b).sum(1); n = (Nn[t] * b).sum(1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9; uv = (U[t] * b).sum(1); A = np.zeros((len(t), 3)); R = np.zeros(len(t)); hair = np.zeros(len(t), bool); nm = n.copy(); vd = C[0] - p; vd /= np.linalg.norm(vd, axis=1, keepdims=True)
    for i, q in enumerate(parts):
        s = pid[t] == i
        if not s.any(): continue
        A[s] = G.sample(q[3], uv[s]); R[s] = q[6]; hair[s] = q[5] is not None
        if q[4] is not None:
            tr = t[s]; e1, e2 = P[tr, 1] - P[tr, 0], P[tr, 2] - P[tr, 0]; d1, d2 = U[tr, 1] - U[tr, 0], U[tr, 2] - U[tr, 0]; de = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; de = np.where(np.abs(de) < 1e-12, 1e-12, de); tn = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / de[:, None]; tn -= (tn * n[s]).sum(1, keepdims=True) * n[s]; tn /= np.linalg.norm(tn, axis=1, keepdims=True) + 1e-9; m = G.sample(q[4], uv[s]) * 2 - 1; v = tn * m[:, :1] + np.cross(n[s], tn) * m[:, 1:2] + n[s] * m[:, 2:]; nm[s] = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    if clay: A[:] = .35
    fl = ((nm * vd).sum(1) < 0) & hair; nm[fl] *= -1; key = np.array([-.62, -.55, .56]); key /= np.linalg.norm(key); LC = cam(tg, np.degrees(np.arctan2(key[0], -key[1])), np.degrees(np.arcsin(key[2])), 3., 400, 1400, 1400); zl, _, _ = draw(LC, 1400, 1400); sp, z = proj(p + n * .0012, LC, 1400, 1400); sh = np.zeros(len(p)); rg = np.random.default_rng(1)
    for _ in range(16): j = (sp + rg.normal(0, 9, (len(p), 2))).astype(int).clip(0, 1399); sh += z < zl[j[:, 1], j[:, 0]] + .0015
    sh = sh / 16; nl = nm @ key; col = np.zeros_like(A)
    for i, wr in enumerate((.30, .12, .06)): col[:, i] = np.clip((nl + wr) / (1 + wr), 0, 1) ** 1.1 * (sh * .9 + .1 * (i == 0))      # red bleeds round the terminator, as in skin
    sky = .5 + .5 * nm[:, 2]; amb = (np.array([.55, .68, .85]) * sky[:, None] + np.array([.20, .18, .14]) * (1 - sky[:, None])) * .55; hf = key + vd; hf /= np.linalg.norm(hf, axis=1, keepdims=True); ex = 2 / np.maximum(R, .05) ** 4 * .5; spc = np.clip((nm * hf).sum(1), 0, 1) ** ex * (ex + 8) / 25 * .04 * np.clip(nl, 0, 1) * sh; fr = .04 + .3 * (1 - np.clip((nm * vd).sum(1), 0, 1)) ** 5
    c = A * (amb + col * np.array([2.4, 2.2, 1.95])) + (spc * 2.2 + fr * sky * .5)[:, None]
    if hair.any():                                                        # strands: light along the hair (Kajiya / Marschner lobes), soft shade from the volume normal
        tr = t[hair]; e1, e2 = P[tr, 1] - P[tr, 0], P[tr, 2] - P[tr, 0]; d1, d2 = U[tr, 1] - U[tr, 0], U[tr, 2] - U[tr, 0]; de = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]; de = np.where(np.abs(de) < 1e-12, 1e-12, de); tn = (e2 * d1[:, :1] - e1 * d2[:, :1]) / de[:, None]; tn /= np.linalg.norm(tn, axis=1, keepdims=True) + 1e-9; vn = n[hair]; v_ = vd[hair]; Ah = A[hair]; shh = sh[hair][:, None]; L_ = np.array([2.4, 2.2, 1.95])
        sl, sv = tn @ key, (tn * v_).sum(1); th_ = (np.arcsin(np.clip(sl, -1, 1)) + np.arcsin(np.clip(sv, -1, 1))) / 2; g_ = lambda a, b: np.exp(-((th_ - np.radians(a)) / np.radians(b)) ** 2 / 2)[:, None]; cp = (key @ v_.T)[:, None]; dif = np.sqrt(np.clip(1 - sl ** 2, 0, 1))[:, None] * np.clip((vn @ key)[:, None] * .55 + .45, 0, 1)
        c[hair] = Ah * (np.array([.55, .68, .85]) * (.5 + .5 * vn[:, 2:]) + np.array([.2, .18, .14]) * (.5 - .5 * vn[:, 2:])) * .55 + shh * L_ * (Ah * dif * .75 + .055 * g_(-4, 8) * (.4 + .6 * np.clip((1 + cp) / 2, 0, 1)) + .5 * Ah * g_(6, 14) + .5 * Ah * np.clip(-cp, 0, 1) ** 2 * g_(0, 12))
    o = np.full((H, W, 3), .30) * np.array([.9, 1, 1.1]); o[M] = c; o = o.reshape(H // ss, ss, W // ss, ss, 3).mean((1, 3)); o = o * (1 + o / 6) / (1 + o) * 1.35; return Image.fromarray((srgb(np.clip(o, 0, 1)) * 255).clip(0, 255).astype("u1"))


if __name__ == "__main__":
    ids = sys.argv[1].split(","); az = [float(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "-30").split(",")]; dist = float(sys.argv[4]) if len(sys.argv) > 4 else .5; dz = float(sys.argv[5]) if len(sys.argv) > 5 else -.03; sz = tuple(int(x) for x in sys.argv[6].split("x")) if len(sys.argv) > 6 else (720, 900); I = [person(i, a, dist, dz, sz) for i in ids for a in az]; n = min(len(I), 4 if len(I) != 9 else 5); r = -(-len(I) // n); o = Image.new("RGB", (sz[0] * n, sz[1] * r)); [o.paste(x, (k % n * sz[0], k // n * sz[1])) for k, x in enumerate(I)]; o.save(sys.argv[2])
