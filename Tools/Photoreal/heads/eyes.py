"""Eyes: ball with a recessed iris, separate cornea shell, wet meniscus on the lower lid, caruncle; painted iris/sclera maps."""
import numpy as np, zlib, common as K
try:                                       # meshes() also runs inside Blender, which has neither
    from PIL import Image
    from scipy.ndimage import gaussian_filter as gf, map_coordinates
except ImportError: pass
lin = lambda x: np.where(np.asarray(x) <= .04045, np.asarray(x) / 12.92, ((np.maximum(np.asarray(x), 0) + .055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
RI, UI = 5.9e-3, .25          # iris radius (m), iris radius in the texture


def revolve(prof, seg=40, back=None):
    """prof: (radius, y, uvradius) rings from the centre outwards; axis -Y. Returns V, quads/tris as triangles, uv per corner."""
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False); V, UV = [], []
    for r, y, q in prof: V.append(np.c_[r * np.cos(a), np.full(seg, y), r * np.sin(a)]); UV.append(np.c_[.5 + q * np.cos(a), .5 + q * np.sin(a)])
    T = []
    for i in range(len(prof) - 1):
        for j in range(seg): k = (j + 1) % seg; A, B, C, D = i * seg + j, i * seg + k, (i + 1) * seg + k, (i + 1) * seg + j; T += [[A, B, C], [A, C, D]] if prof[0][0] > 1e-6 or i else [[A, C, D]]
    return np.vstack(V), np.array(T), np.vstack(UV)          # faces turned outwards by meshes()


def side_depth(e, r, nasal):
    """depth (mm) of the white e mm beyond 9.5 mm from the axis: towards the temple it falls back to about 9 mm behind the cornea, towards the nose the corner stays only 6 mm behind it"""
    t = np.where(nasal, 1.1, 5.); return -np.sqrt((r * 1000) ** 2 - 90.25) + 1.24 * t * (1 - np.exp(-e / t))


def widen(V, r, off=0., side=1):
    """the ball is 24 mm wide, the opening 28: beyond 8.5 mm from the middle the white runs on sideways, less curved, into the corners. V about the centre, axis -Y"""
    x, z = np.abs(V[:, 0]) * 1000, V[:, 2] / r; d = np.maximum(x - 8.5, 0); X = x + .27 * d * d; e = np.maximum(X - 9.5, 0); y = np.where(X < 9.5, -np.sqrt(np.maximum((r * 1000) ** 2 - X * X, 0)), side_depth(e, r, V[:, 0] * side < 0)) / 1000 * np.sqrt(np.maximum(1 - z * z, 0)) - off; w = K.smooth(8.5, 9.8, x) * (V[:, 1] < .0005); o = V.copy(); o[:, 0] = np.sign(V[:, 0]) * np.where(V[:, 1] < .0005, X, x) / 1000; o[:, 1] = V[:, 1] * (1 - w) + y * w; return o


def front(u, z, r):          # u is positive towards the temple
    """depth of the outermost wet surface at (u, z) from the centre: cornea in the middle, widened white at the sides"""
    s = np.hypot(u, z); a = shell(np.minimum(s, r * .985), r); x = np.abs(u) * 1000; e = np.maximum(x - 9.5, 0); b = np.where(x < 9.5, -np.sqrt(np.maximum((r * 1000) ** 2 - x * x, 0)), side_depth(e, r, np.asarray(u) < 0)) / 1000 * np.sqrt(np.maximum(1 - (z / r) ** 2, 0)); w = K.smooth(8.5, 9.8, x); return a * (1 - w) + b * w


def out(c, m):
    """make every triangle face away from the centre c"""
    V, T, uv = m; n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); k = (n * (V[T].mean(1) - c)).sum(1) < 0; T = T.copy(); T[k] = T[k][:, ::-1]; return V, T, uv


def shell(x, r):
    """depth of the wet outer surface at distance x from the axis: cornea (8.2 mm radius) running into the white without a kink over 2.4 mm"""
    rc = .0082; yl = -np.sqrt(r * r - RI * RI); yc = yl - (rc - np.sqrt(rc ** 2 - RI ** 2)) + rc - np.sqrt(np.maximum(rc ** 2 - np.minimum(x, .0080) ** 2, 1e-9)); ys = -np.sqrt(np.maximum((r + .00004) ** 2 - x ** 2, 0)); t = np.clip((x - .0046) / .0025, 0, 1); w = t ** 3 * (10 - 15 * t + 6 * t * t); return yc * (1 - w) + ys * w


def meshes(c, r, rim, up, side, yaw):
    """c centre, r radius, rim points (n,3), up = belongs to the upper lid. Returns dict name -> (V, T, uv)."""
    thl = np.arcsin(RI / r); yl = -r * np.cos(thl); pu = 1.75e-3
    ir = [(1e-9, yl + .0008, 0), (pu * .8, yl + .0008, UI * pu / RI * .8), (pu, yl + .0001, UI * pu / RI), (pu * 1.12, yl - .00012, UI * pu / RI * 1.12), (.0031, yl + .00002, UI * .0031 / RI), (.0046, yl + .00014, UI * .0046 / RI), (.0056, yl + .0001, UI * .0056 / RI), (RI, yl + .00002, UI)]
    uvt = lambda t: UI + (.5 - UI) * (t - thl) / (np.radians(100) - thl); sc = [(r * np.sin(t), -r * np.cos(t), uvt(t)) for t in np.r_[np.r_[np.linspace(thl, np.radians(80), 11)[1:], np.radians(92)]]]
    V, T, uv = revolve(ir + sc, 40); V = widen(V, r, 0., side); cy, sy = np.cos(yaw), np.sin(yaw); R = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1.]]); V = V @ R.T + c
    X = np.r_[np.linspace(1e-9, .0044, 6), np.linspace(.0050, .0074, 8), .0084, .0094, .0104, .0113, .0120]; Vc, Tc, uvc = revolve([(x, float(shell(x, r)), UI * x / RI if x < RI else uvt(np.arcsin(x / r))) for x in X], 40); Vc = widen(Vc, r, .00004, side) @ R.T + c
    # meniscus: from the lower lid margin on to the ball
    lo = rim[~up]; o = np.argsort(lo[:, 0]); lo = lo[o]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(lo, axis=0), axis=1))]; n = 26; t = np.linspace(.03, .97, n) * s[-1]; q = np.stack([np.interp(t, s, lo[:, i]) for i in range(3)], 1)
    d = q - c; d /= np.linalg.norm(d, axis=1, keepdims=True); tz = np.array([0, 0, 1.]) - d * d[:, 2:3]; tz /= np.linalg.norm(tz, axis=1, keepdims=True); tap = np.sin(np.linspace(.12, np.pi - .12, n)) ** .4; rows = []
    for a_, h in ((-.0003, .00062), (-.0001, .00050), (.0001, .00034), (.0003, .00019), (.0005, .00009), (.0008, .00002)): v = d + tz * (a_ * tap / r)[:, None]; v /= np.linalg.norm(v, axis=1, keepdims=True); rows.append(c + v * (r + h * tap + .00001)[:, None])
    Vt = np.vstack(rows); Tt = []; W = np.vstack([np.c_[np.linspace(0, 1, n), np.full(n, i / 5)] for i in range(6)])
    for i in range(5):
        for j in range(n - 1): A, B, C_, D = i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j; Tt += [[A, B, C_], [A, C_, D]]
    # caruncle in the inner corner, uv in the unused corner of the eye map
    ci = rim[np.argmin(rim[:, 0] * side)]; m = 10; th, ph = np.meshgrid(np.linspace(0, np.pi, 7), np.linspace(0, 2 * np.pi, m, endpoint=False), indexing="ij"); Vk = np.stack([np.sin(th) * np.cos(ph) * .0022, np.sin(th) * np.sin(ph) * .0015, np.cos(th) * .0016], -1).reshape(-1, 3) + ci + np.array([side * .0019, .0007, 0]); Tk = []
    for i in range(6):
        for j in range(m): k = (j + 1) % m; A, B, C_, D = i * m + j, i * m + k, (i + 1) * m + k, (i + 1) * m + j; Tk += [[A, C_, B], [A, D, C_]]
    uk = np.stack([.03 + .03 * th / np.pi, .03 + .03 * ph / 6.3], -1).reshape(-1, 2)
    return {"ball": out(c, (V, T, uv)), "cornea": out(c, (Vc, Tc, uvc)), "tear": out(c, (Vt, np.array(Tt), W)), "caruncle": out(Vk.mean(0), (Vk, np.array(Tk), uk))}


def paint(cid, S, n=2048):
    """iris drawn fibre by fibre, white with branching vessels, shade of the lids baked in"""
    import tx as X_
    rng = np.random.default_rng(zlib.crc32((cid + "eye").encode())); y, x = np.mgrid[0:n, 0:n]; u, v = (x + .5) / n - .5, .5 - (y + .5) / n; q = np.hypot(u, v); th = np.arctan2(v, u); R = q / UI; e = S.get("eye", {}); age = S.get("age", .3)
    NA, NR = 4096, 512; pol = lambda a: map_coordinates(np.hstack([a, a[:, :1]]), [np.clip(R, 0, 1) * (NR - 1), (th + np.pi) / (2 * np.pi) * NA], order=1)
    def wrapn(sa, sr): a = rng.standard_normal((NR, NA)); a = gf(a, (sr, sa), mode=("nearest", "wrap")); return a / a.std()
    def fibres(m, r0, r1, w, al, wob):                                    # threads from the pupil outwards that wander, meet and part
        a0 = rng.uniform(0, NA, m); k = np.linspace(0, 1, 14); rr = (rng.uniform(*r0, m)[:, None] + (rng.uniform(*r1, m) - 0)[:, None] * 0 + (rng.uniform(*r1, m)[:, None] - r0[0]) * k) * NR; an = a0[:, None] + gf(rng.standard_normal((m, 14)), (0, 2.2)) * wob * NA / 360 * 3; o = np.zeros((NR, NA), "f4")
        for sh in (-NA, 0, NA): P = np.stack([an + sh, rr], -1); s_ = (P[..., 0].max(1) > 0) & (P[..., 0].min(1) < NA); X_.strokes(o, P[s_].astype("f8"), (rng.uniform(*w, m)[:, None] * np.linspace(1, .8, 14))[s_].astype("f8"), (rng.uniform(*al, m)[:, None] * np.sin(np.linspace(.35, np.pi - .2, 14)) ** .6)[s_].astype("f8"))
        return o
    pr = .30; rr = np.linspace(0, 1, NR)[:, None]; coll = .50 + .035 * gf(rng.standard_normal(NA), 60, mode="wrap") * 8 + .018 * gf(rng.standard_normal(NA), 14, mode="wrap") * 5; f = fibres(620, (pr, .5), (.80, .98), (3.5, 9), (.35, .9), 1.1) + .8 * fibres(900, (pr, .75), (.75, .98), (2, 5), (.3, .8), 1.4) ; dk = fibres(260, (.42, .6), (.75, .95), (6, 17), (.3, .85), .9)
    I0 = (.52 + .75 * np.clip(f, 0, 1.6) - .30 * dk + .10 * wrapn(26, 18) + .07 * wrapn(5, 3)); cr = np.zeros((NR, NA)); yy = np.arange(NR)[:, None]; xx = np.arange(NA)[None]
    for _ in range(int(rng.integers(9, 20))): a, b, w, h = rng.uniform(0, NA), rng.uniform(.52, .74) * NR, rng.uniform(26, 80), rng.uniform(14, 34); d = np.hypot(((xx - a + NA / 2) % NA - NA / 2) / w, (yy - b) / h); cr = np.maximum(cr, K.smooth(1.1, .55, d) * rng.uniform(.35, .85) - .4 * np.exp(-((d - 1.15) / .16) ** 2))
    I0 = I0 * (1 - .50 * cr); ring = np.exp(-((rr - coll) / .030) ** 2) * (1 + .4 * wrapn(12, 3)); I0 = np.clip(I0 + .22 * ring, .05, 2.2); km = K.smooth(coll + .11, coll - .05, rr) * e.get("innerw", .55); val, k = pol(I0), pol(np.clip(km + .10 * wrapn(40, 12) * km, 0, 1))
    base, inner = lin(np.array(e.get("iris", [.38, .47, .52]))) * .92, lin(np.array(e.get("inner", [.52, .45, .33]))) * .92; hue = pol(wrapn(120, 40)); I = base * (1 - k[..., None]) + inner * k[..., None]; I = I * val[..., None] * (1 + .06 * hue[..., None] * np.array([1, .2, -.8]))
    if S.get("eye", {}).get("fleck", age > .3): fl = np.clip(pol(wrapn(30, 9)) - 1.9, 0, 1)[..., None] * K.smooth(.95, .8, R)[..., None]; I = I * (1 - .7 * fl) + .7 * fl * lin(np.array([.45, .30, .16]))
    I *= (1 - .72 * K.smooth(.74, 1.0, R))[..., None] ; I *= (1 - .35 * K.smooth(pr + .10, pr, R))[..., None]                    # soft limbal ring, darker ruff at the pupil
    if age > .55: a_ = np.exp(-((R - .93) / .055) ** 2) * np.clip((age - .55) * 1.3, 0, .6) * (.6 + .4 * np.abs(np.sin(th))); I = I * (1 - a_[..., None]) + a_[..., None] * np.array([.36, .39, .40])
    pu = K.smooth(pr + .018, pr - .010, R + .004 * pol(np.tile(wrapn(16, 3)[:1], (NR, 1)))); I = I * (1 - pu[..., None]) + .0015
    # white: warm, unevenly clouded, yellower with age and towards the corners
    c1 = X_.noise(n, n / 24, rng, 2, 1., 0) if False else gf(rng.standard_normal((n // 8,) * 2), 7); c1 = np.asarray(Image.fromarray((c1 / c1.std()).astype("f4")).resize((n, n), Image.BICUBIC)); hz = np.abs(np.cos(th)); out = K.smooth(1.1, 1.9, R) * hz ** 2; yel = .05 + .22 * age + .12 * out; Sc = np.array([.62, .545, .475]) * np.exp(-yel[..., None] * np.array([.10, .30, .85])) * (1 + .035 * c1[..., None])
    inn = K.smooth(1.25, 1.95, R) * hz ** 1.5; red = inn * (.30 + .30 * S.get("redrim", .5) + .1 * c1) + .05 + .05 * c1.clip(-1, 1)
    # vessels: enter from the corners and from under the lids, wind, fork, fade before the iris
    P, W, A_ = [], [], []; NB = int(60 + 70 * S.get("redrim", .5)); st = [(rng.choice([0, np.pi]) + rng.normal(0, .42), rng.uniform(1.75, 2.02), rng.uniform(1.0, 2.8), rng.uniform(.40, .95), 0) for _ in range(NB)] + [(rng.uniform(-np.pi, np.pi), rng.uniform(1.7, 2.), rng.uniform(.8, 1.4), rng.uniform(.2, .45), 0) for _ in range(16)]
    while st and len(P) < 1600:
        t, r_, w, L, lev = st.pop(); d = rng.normal(0, .35); pts = []; m = 40; dd = np.cumsum(rng.normal(0, .20, m)) * .6 + d
        for i in range(m):
            r_ -= L / m * np.cos(dd[i]); t += L / m * np.sin(dd[i]) / r_; pts.append((r_, t))
            if lev < 3 and rng.random() < .075: st.append((t, r_, w * .62, L * rng.uniform(.25, .6), lev + 1))
        p = np.array(pts); P.append(np.c_[(.5 + p[:, 0] * UI * np.cos(p[:, 1])) * n, (.5 - p[:, 0] * UI * np.sin(p[:, 1])) * n]); W.append(w * np.linspace(1, .45, m) * n / 2048 * 1.1); A_.append(np.linspace(1, .20, m) * rng.uniform(.45, 1) * K.smooth(1.05, 1.30, p[:, 0]))
    ve = np.zeros((n, n), "f4"); X_.strokes(ve, np.array(P), np.array(W), np.array(A_)); ve2 = gf(ve, 5); red = red + ve * 1.15 + ve2 * 1.1; Sc = Sc * np.exp(-red[..., None] * np.array([.10, .72, .72]))
    lim = K.smooth(.88, 1.13, R + .003 * pol(np.tile(wrapn(160, 3)[:1], (NR, 1))))[..., None]; bl = (np.exp(-((R - 1.08) / .10) ** 2) * .20)[..., None]; A = I * (1 - lim) + Sc * lim * (1 - bl * np.array([1, .75, .55]))
    # shade under the lids: distance to the lid edge along the ball, mean of both eyes
    D = np.load(K.CACHE + f"/out/{cid}.npz"); thl = np.arcsin(RI / float(D["eyer"][0])); tt = np.where(R < 1, np.arcsin(np.clip(R * RI / float(D["eyer"][0]), 0, 1)), thl + (q - UI) / (.5 - UI) * (np.radians(100) - thl)); s_ = np.sin(tt); d = np.stack([s_ * np.cos(th), -np.cos(tt), s_ * np.sin(th)], -1); sh = np.zeros((n, n))
    for i in (0, 1):
        rm = D["P"][D[f"rim{i}"]] - D["eyec"][i]; up = D[f"up{i}"]; X, Z = d[..., 0] * float(D["eyer"][i]) * 1000, d[..., 2] * float(D["eyer"][i]) * 1000
        for s2, g_, a, w in ((1, up, .62, .95), (-1, ~up, .30, .60)): p = rm[g_][np.argsort(rm[g_][:, 0])] * 1000; h = (np.interp(X, p[:, 0], p[:, 2]) - Z) * s2; sh = np.maximum(sh, 0) + .5 * a * np.exp(-np.clip(h, 0, None) / w)
    A = A * (1 - np.clip(sh, 0, .85))[..., None] * np.exp(-(np.clip(sh, 0, .8) * .30)[..., None] * np.array([.0, .5, .6]))
    cor = (np.abs(u) > .42) & (np.abs(v) > .42); A[cor] = np.array([.50, .225, .175]) * (1 + .08 * c1[cor])[:, None]; A = np.clip(A, .001, .8); p = K.TEX + f"/{cid}_eye_BaseColor.png"; Image.fromarray((srgb(A) * 255 + rng.random((n, n, 1))).clip(0, 255).astype("u1")).resize((n // 2, n // 2), Image.LANCZOS).save(p)
    mb = gf(rng.standard_normal((n, n)), 9); mb /= mb.std(); h = np.where(R < 1, val * 1.6 * K.smooth(1, .9, R) * K.smooth(.3, .36, R), 0) + (gf(ve, 1.6) * 1.2 + mb * .22) * K.smooth(1.05, 1.25, R); gy, gx = np.gradient(gf(h, 1.2)); N = np.dstack([-gx * 1.3, gy * 1.3, np.ones_like(gx)]); N /= np.linalg.norm(N, axis=2, keepdims=True); Image.fromarray(((N * .5 + .5) * 255).astype("u1")).resize((n // 2, n // 2), Image.LANCZOS).save(K.TEX + f"/{cid}_eye_Normal.png")


if __name__ == "__main__":
    import json, sys; R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))
    for i in sys.argv[1].split(",") if len(sys.argv) > 1 else K.IDS: paint(i, R[i]); print("eye", i)
