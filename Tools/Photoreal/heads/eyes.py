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
    return np.vstack(V), np.array(T), np.vstack(UV)


def fold(c, r, nx=15, nz=5):
    """conjunctiva: a sheet behind the ball, wider than it, so that the corners of the eye are closed by wet pink tissue"""
    x, z = np.meshgrid(np.linspace(-.0152, .0152, nx), np.linspace(-.0062, .0062, nz)); y = .0040 - r * np.sqrt(np.clip(1 - (x / (r * 1.33)) ** 2 - (z / (r * 1.05)) ** 2, .02, 1)); V = np.stack([x, y, z], -1).reshape(-1, 3) + c; uv = np.stack([.5 + x / .0152 * .485, .5 + z / .0062 * .12], -1).reshape(-1, 2); T = []
    for i in range(nz - 1):
        for j in range(nx - 1): a = i * nx + j; T += [[a, a + 1, a + nx + 1], [a, a + nx + 1, a + nx]]
    return V, np.array(T), uv


def meshes(c, r, rim, up, side, yaw):
    """c centre, r radius, rim points (n,3), up = belongs to the upper lid. Returns dict name -> (V, T, uv)."""
    thl = np.arcsin(RI / r); yl = -r * np.cos(thl); pu = 1.75e-3
    ir = [(1e-9, yl + .0008, 0), (pu * .8, yl + .0008, UI * pu / RI * .8), (pu, yl + .0001, UI * pu / RI), (pu * 1.12, yl - .00012, UI * pu / RI * 1.12), (.0031, yl + .00002, UI * .0031 / RI), (.0046, yl + .00014, UI * .0046 / RI), (.0056, yl + .0002, UI * .0056 / RI), (RI, yl + .0001, UI)]
    sc = [(r * np.sin(t), -r * np.cos(t), UI + (.5 - UI) * (t - thl) / (np.radians(100) - thl)) for t in np.r_[np.linspace(thl, np.radians(100), 13)[1:]]]
    V, T, uv = revolve(ir + sc); cy, sy = np.cos(yaw), np.sin(yaw); R = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1.]]); V = V @ R.T + c
    rc = .0078; y0 = yl; ap = rc - np.sqrt(rc ** 2 - RI ** 2); co = []
    for q in np.linspace(1e-9, 1, 9):
        x = q * RI * 1.10; yb = -np.sqrt(np.maximum((r + .00005) ** 2 - x ** 2, 0)); yc = y0 - ap + rc - np.sqrt(rc ** 2 - min(x, RI * .999) ** 2) - .00004; w = K.smooth(.84, 1.0, q); co.append((x, yc * (1 - w) + (yb - .00002) * w, q * .5))
    Vc, Tc, uvc = revolve(co, 32); Vc = Vc @ R.T + c
    # meniscus: from the lower lid margin on to the ball
    lo = rim[~up]; o = np.argsort(lo[:, 0]); lo = lo[o]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(lo, axis=0), axis=1))]; n = 26; t = np.linspace(.03, .97, n) * s[-1]; q = np.stack([np.interp(t, s, lo[:, i]) for i in range(3)], 1)
    d = q - c; d /= np.linalg.norm(d, axis=1, keepdims=True); tz = np.array([0, 0, 1.]) - d * d[:, 2:3]; tz /= np.linalg.norm(tz, axis=1, keepdims=True); tap = np.sin(np.linspace(.12, np.pi - .12, n)) ** .4; rows = []
    for a_, h in ((-.0004, .00055), (0, .00062), (.00025, .00038), (.0005, .00016), (.00075, .00003)): v = d + tz * (a_ * tap / r)[:, None]; v /= np.linalg.norm(v, axis=1, keepdims=True); rows.append(c + v * (r + h * tap + .00001)[:, None])
    Vt = np.vstack(rows); Tt = []; W = np.vstack([np.c_[np.linspace(0, 1, n), np.full(n, i / 4)] for i in range(5)])
    for i in range(4):
        for j in range(n - 1): A, B, C_, D = i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j; Tt += [[A, B, C_], [A, C_, D]]
    # caruncle in the inner corner, uv in the unused corner of the eye map
    ci = rim[np.argmin(rim[:, 0] * side)]; m = 10; th, ph = np.meshgrid(np.linspace(0, np.pi, 7), np.linspace(0, 2 * np.pi, m, endpoint=False), indexing="ij"); Vk = np.stack([np.sin(th) * np.cos(ph) * .0034, np.sin(th) * np.sin(ph) * .0025, np.cos(th) * .0021], -1).reshape(-1, 3) + ci + np.array([side * .0014, .0017, 0]); Tk = []
    for i in range(6):
        for j in range(m): k = (j + 1) % m; A, B, C_, D = i * m + j, i * m + k, (i + 1) * m + k, (i + 1) * m + j; Tk += [[A, C_, B], [A, D, C_]]
    uk = np.stack([.03 + .03 * th / np.pi, .03 + .03 * ph / 6.3], -1).reshape(-1, 2)
    return {"ball": (V, T, uv), "cornea": (Vc, Tc, uvc), "tear": (Vt, np.array(Tt), W), "caruncle": (Vk, np.array(Tk), uk), "fold": fold(c, r)}


def paint(cid, S, n=2048):
    rng = np.random.default_rng(zlib.crc32((cid + "eye").encode())); y, x = np.mgrid[0:n, 0:n]; u, v = (x + .5) / n - .5, .5 - (y + .5) / n; q = np.hypot(u, v); th = np.arctan2(v, u); R = q / UI; e = S.get("eye", {}); age = S.get("age", .3)
    def polar(na, nr, sa, sr):                                            # noise on (angle, radius), periodic in the angle
        a = rng.standard_normal((nr, na)); a = gf(np.hstack([a, a, a]), (sr, sa), mode="nearest")[:, na:2 * na]; a /= a.std(); a = np.hstack([a, a[:, :1]]); return map_coordinates(a, [np.clip(R, 0, 1) * (nr - 1), (th + np.pi) / (2 * np.pi) * na], order=1)
    base, inner = lin(e.get("iris", [.38, .47, .52])) * .78, lin(e.get("inner", [.52, .45, .33])) * .78; f1 = polar(900, 60, 1.3, 9); f2 = polar(360, 40, 1.6, 4); f3 = polar(90, 24, 2.2, 2.5); f4 = polar(1600, 90, 1.2, 12)
    val = np.exp(.34 * f1 + .22 * f2 + .16 * f3 + .16 * f4); coll = .46 + .035 * f3 * .6; k = K.smooth(coll + .10, coll - .07, R) * e.get("innerw", .55); I = base * (1 - k[..., None]) + inner * k[..., None]; I = I * val[..., None]
    I *= (1 + .45 * np.exp(-((R - coll - .03) / .035) ** 2))[..., None]; cr = np.clip(polar(120, 10, 1.4, 1.0) - 1.1, 0, 1) * K.smooth(.45, .55, R) * K.smooth(.92, .8, R); I *= (1 - .55 * cr)[..., None]
    I *= (1 - .80 * K.smooth(.80, .985, R))[..., None]; I = I * (.86 + .35 * np.clip(.2 - v / UI * .5, 0, 1))[..., None]
    if age > .8: a_ = np.exp(-((R - .90) / .055) ** 2) * (.35 + .25 * np.abs(np.sin(th))); I = I * (1 - a_[..., None]) + a_[..., None] * np.array([.42, .45, .46])
    pr = .297; pu = K.smooth(pr + .02, pr - .012, R + .0018 * f3); I = I * (1 - pu[..., None]) + .002
    sc = np.array([.66, .57, .49]) * (1 - .05 * age) * np.array([1, 1 - .05 * age, 1 - .14 * age]); m = gf(rng.standard_normal((n, n)), 40); m /= m.std(); Sc = sc * (1 + .035 * m[..., None]); red = K.smooth(1.15, 1.9, R) * np.abs(np.cos(th)) ** 1.5 * (.30 + .3 * age) + .05
    ve = np.zeros((n, n))                                                 # veins: random walks from the corners towards the iris, branching
    for _ in range(int(34 + 46 * S.get("redrim", .5))):
        t = rng.choice([0, np.pi]) + rng.normal(0, .75); r_ = rng.uniform(1.75, 2.0); st = [(t, r_, rng.uniform(.5, 1.1), rng.uniform(200, 520))]
        while st:
            t, r_, w, L = st.pop(); d = rng.normal(0, .25)
            for i in range(int(L)):
                r_ -= .0021 * np.cos(d); t += .0021 * np.sin(d) / r_; d = d * .97 + rng.normal(0, .16)
                if r_ < 1.06 or r_ > 2.02: break
                px, py = (.5 + r_ * UI * np.cos(t)) * n, (.5 - r_ * UI * np.sin(t)) * n; a, b = int(px), int(py)
                if 1 < a < n - 2 and 1 < b < n - 2: ve[b - 1:b + 2, a - 1:a + 2] += w * np.array([[.1, .3, .1], [.3, .8, .3], [.1, .3, .1]]) * min(1, (L - i) / 90)
                if rng.random() < .006 and w > .35: st.append((t, r_, w * .6, L * .5))
    ve = np.clip(gf(ve, .7), 0, 1.1) * K.smooth(1.04, 1.35, R); red = red + ve * .9; Sc = Sc * np.exp(-red[..., None] * np.array([.10, .75, .80]))
    lim = K.smooth(.93, 1.10, R + .012 * f3)[..., None]; A = I * (1 - lim) + Sc * lim; cor = (np.abs(u) > .42) & (np.abs(v) > .42); A[cor] = np.array([.52, .22, .17]); A[cor & (v > .42)] = np.array([.60, .36, .30]); A = np.clip(A, .001, .8)
    p = K.TEX + f"/{cid}_eye_BaseColor.png"; Image.fromarray((srgb(A) * 255 + rng.random((n, n, 1))).clip(0, 255).astype("u1")).resize((n // 2, n // 2), Image.LANCZOS).save(p)
    h = np.where(R < 1, (f1 * .5 + f2 + f3 * .6) * K.smooth(1, .9, R) * K.smooth(.3, .36, R) * .9, 0) + gf(ve, 1.5) * .25; gy, gx = np.gradient(gf(h, 1.2)); N = np.dstack([-gx * 1.3, gy * 1.3, np.ones_like(gx)]); N /= np.linalg.norm(N, axis=2, keepdims=True); Image.fromarray(((N * .5 + .5) * 255).astype("u1")).resize((n // 2, n // 2), Image.LANCZOS).save(K.TEX + f"/{cid}_eye_Normal.png")


if __name__ == "__main__":
    import json, sys; R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))
    for i in sys.argv[1].split(",") if len(sys.argv) > 1 else K.IDS: paint(i, R[i]); print("eye", i)
