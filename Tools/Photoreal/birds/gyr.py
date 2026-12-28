"""White-morph gyrfalcon: the perched bird (gyrfalcon_perched) and the flying skinned one (SK_Gyrfalcon)."""
import sys

import cv2
import numpy as np

import avian as A
import parts as B
import plume as F
import scans
from avian import smooth, unit, fbm, TAU

CM = 0.01
WHITE = np.array([0.91, 0.905, 0.89])
DARK = np.array([0.245, 0.225, 0.215])
YEL = np.array([0.80, 0.62, 0.13])


# ----------------------------------------------------------------------------------------------------------------- the feathers

def feathers(rng, big=720, small=400):
    """Every feather of a white gyrfalcon, several of each kind, from the photographs in _refs (gyr_b, gyrinat_08, gyrinat_09, gyr_e)."""
    K = A.Bank()
    v, x = F.grid()
    con = F.width_profile()
    lan = F.width_profile("lanceolate")
    rnd = F.width_profile("contour", round=3.6, base=0.3)

    def add(name, cmap, asp, prof=con, n=1, H=small, rough=0.78, **k):
        p = dict(barbs=58, slope=1.0, tsep=0.5, ragged=0.16, down=0.3, shaft_w=0.005, wave=0.05, tone=0.06, seed=int(rng.integers(1e6)), shaft_c=WHITE * 0.92, shaft_mix=0.5)
        p.update(k)
        K.add(name, F.feather(H, asp, prof * asp * 0.47, prof * asp * 0.47, cmap, **p), rough)
    def white(g=0.0):
        return F.flat(WHITE * (1 - g) * rng.uniform(0.985, 1.01), root=WHITE * 0.80 + np.array([0, 0.004, 0.015]))
    def dk():
        return DARK * rng.uniform(0.85, 1.25) + rng.uniform(-0.01, 0.02) * np.array([1, 0.4, -0.2])
    for i in range(8):
        add("breast", white(), 0.62, lan if i % 2 else con, ragged=0.55, tsep=0.08, barbs=46, wave=0.12, down=0.45)
    for i in range(6):
        c, w, h = rng.uniform(0.70, 0.80), rng.uniform(0.16, 0.34), rng.uniform(0.10, 0.17)
        m = F.mark(white(), dk(), F.blot(v, x, c, w, h, -0.05, 2.2, 2.2))
        add("spot", m, 0.60, ragged=0.50, tsep=0.12, barbs=46, wave=0.12, down=0.45)
    for i in range(5):                                        # flanks: two short bars and a drop
        m = np.maximum(F.blot(v, x, rng.uniform(0.76, 0.82), rng.uniform(0.5, 0.75), 0.055, 0.12), F.blot(v, x, rng.uniform(0.5, 0.6), 0.8, 0.045, 0.10))
        add("flank", F.mark(white(), dk(), m), 0.62, ragged=0.22, tsep=0.4)
    for i in range(6):                                        # crown: hair-thin shaft streaks
        w = rng.uniform(0.20, 0.42)
        m = F.blot(v, x, rng.uniform(0.74, 0.82), w, rng.uniform(0.20, 0.30), 0, 1.7, 1.6)
        add("crown", F.mark(white(), dk(), m), 0.46, lan, ragged=0.55, tsep=0.08, wave=0.1, barbs=44, shaft_c=(0.55, 0.52, 0.5), H=300)
    for i in range(4):
        add("face", white(0.02), 0.36, lan, ragged=0.38, tsep=0.12, barbs=34, H=260, shaft_w=0.008)
    for i in range(3):                                        # the bristly dark lores
        add("lore", F.flat(DARK * 1.15, root=WHITE * 0.75), 0.20, lan, ragged=0.5, tsep=0.05, barbs=20, H=220, shaft_c=DARK * 0.8, shaft_w=0.02, shaft_mix=0.9)
    for i in range(6):                                        # nape and neck sides: broad drops
        m = F.blot(v, x, rng.uniform(0.70, 0.78), rng.uniform(0.28, 0.50), rng.uniform(0.13, 0.20), 0.0, 2.1, 2.4)
        add("nape", F.mark(white(), dk(), m), 0.52, ragged=0.45, tsep=0.12, wave=0.1)

    def barred(n, w0, top, tip=0.93, bow=0.16, side=1.05):
        m = np.zeros_like(v)
        c = top
        for k in range(n):
            m = np.maximum(m, F.blot(v, x, c, side, w0 * rng.uniform(0.85, 1.15), bow * (1.25 if k == 0 else 0.7), 2.6, 3.0))
            c -= w0 * 2 + rng.uniform(0.055, 0.085)
        # the marks fray towards the shaft of the vane's edge
        m = m * (0.86 + 0.14 * np.clip(fbm(x * 6 + 9, v * 22, int(rng.integers(999))) * 2.2 - 0.4, 0, 1))
        return F.mark(white(), dk(), m)
    for i in range(7):                                        # mantle, scapulars: broad chevrons on white
        add("mantle", barred(3, rng.uniform(0.066, 0.088), rng.uniform(0.80, 0.84)), 0.62, rnd, ragged=0.10, tsep=0.72, H=big * 2 // 3, barbs=84)
    for i in range(6):
        add("lesser", barred(2, rng.uniform(0.085, 0.115), rng.uniform(0.77, 0.81), bow=0.24), 0.70, rnd, ragged=0.14, tsep=0.62, barbs=64)
    for i in range(6):
        add("covert", barred(4, rng.uniform(0.050, 0.064), rng.uniform(0.83, 0.87), bow=0.12), 0.50, rnd, ragged=0.08, tsep=0.8, H=big * 2 // 3, barbs=100)
    for i in range(4):
        add("tcov", barred(3, 0.04, 0.80, bow=0.12), 0.45, con, ragged=0.16, tsep=0.5, H=big * 2 // 3, barbs=80)
        add("ucov", white(), 0.45, con, ragged=0.42, tsep=0.15, wave=0.1, H=big * 2 // 3, barbs=70)

    # flight feathers: outlines and bar positions from the scans of a real gyrfalcon, bleached to the white morph
    def flight(name, s, shaft, dark_tip, contrast, H, trans=0.0, seed=0, barbs=240):
        L = s["vane_cm"]
        w = np.convolve(np.pad(s["width"], 9, mode="edge"), np.ones(19) / 19, "valid") / L
        w[0] = w[1]
        a = w.max() * 1.06
        c = s["colour"].mean(-1)
        c = cv2.GaussianBlur(c.astype(np.float32), (0, 0), 1.2)
        base = cv2.GaussianBlur(c, (0, 0), sigmaX=14, sigmaY=11)
        d = smooth(-0.01, 0.045, base - c)                    # the dark bars of the scan
        n, m = c.shape
        V, X = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, m), indexing="ij")
        d = d * contrast * smooth(0.12, 0.25, V)
        t = smooth(*dark_tip, V + 0.06 * X) if dark_tip else 0
        edge = np.clip(smooth(0.985, 0.955, V) * smooth(1.0, 0.82, np.abs(X)), 0, 1)
        d = np.maximum(d, t * (0.35 + 0.65 * edge))
        col = F.mark(np.broadcast_to(WHITE, (n, m, 3)), DARK * np.array([1.0, 1.0, 1.03]), d)
        col[: n // 4] = cv2.GaussianBlur(col[: n // 4].astype(np.float32), (0, 0), 3)
        im = F.feather(H, a, w * shaft, w * (1 - shaft), col, barbs=barbs, cx=(shaft * w.max() + 0.03 * w.max()) / a, slope=0.72, tsep=0.94, ragged=0.03, down=0.10, shaft_w=0.0055,
                       shaft_c=(0.62, 0.58, 0.52), shaft_mix=0.8, splits=0.10, tone=0.05, jit=0.004, seed=seed + 5)
        K.add(name, im, 0.62, (shaft * w.max() + 0.03 * w.max()) / a)
        K.vane = getattr(K, "vane", {})
        K.vane[name] = (L * CM, a * L * CM)
    P = [s for s in scans.get("GYRF_primary_ad_gray") if s["width"].max() > 1]
    for i, s in enumerate(P):                                 # p10 first
        flight(f"p{10 - i}", s, 0.17 + 0.022 * i, (0.66 + 0.022 * i, 0.86 + 0.012 * i), 0.85, big + 180, seed=i)
    S = [s for s in scans.get("GYRF_secondary_ad_gray") if s["width"].max() > 1]
    for i, s in enumerate(S[:9]):
        flight(f"s{i + 1}", s, 0.34 + 0.01 * i, None, 0.95, big, seed=20 + i, barbs=190)
    T = [s for s in scans.get("GYRF_tail_ad_gray") if s["width"].max() > 1]
    for i, s in enumerate(T):                                 # r6 (outer) first
        flight(f"r{6 - i}", s, 0.22 + 0.055 * i, None, 0.9, big + 140, seed=40 + i)
    return K


# ------------------------------------------------------------------------------------------------------------------ the head

class Head:
    """Everything hard on the head, given in the head's own side view (cm); M places it (4x4) in the bird."""
    EYE = (10.55, 30.35)
    R = 0.84


def eye_dent(eye, y, r):
    """Displacement: a socket with a brow over it, cheeks, a flat crown."""
    def f(P, S, Q, sk):
        p = P.copy()
        p[..., 1] = np.abs(p[..., 1])
        c = np.array([eye[0], y, eye[1]])
        d = -0.0042 * A.bump(p, c, np.array([1.15, 1.6, 0.95]) * r)
        d += 0.0046 * A.bump(p, c + r * np.array([0.25, 0.1, 1.38]), np.array([1.9, 1.7, 0.52]) * r)        # brow
        d += 0.0016 * A.bump(p, c + r * np.array([-1.6, 0.0, -1.7]), np.array([1.7, 2.2, 1.6]) * r)         # ear coverts
        d -= 0.0014 * A.bump(p, c + r * np.array([1.7, -0.6, -0.5]), np.array([0.8, 1.6, 0.8]) * r)         # lore
        return sk.N * d[..., None]
    return f


def head_parts(pt, sh, eye, y, r, side_axis=(0.34, 0.93, -0.03), bone=None):
    er, lr = sh.put(192, 192), sh.put(384, 96)
    for sg in (1, -1):
        ax = np.array([side_axis[0], sg * side_axis[1], side_axis[2]])
        c = np.array([eye[0], sg * y, eye[1]]) - unit(ax) * r * 0.70
        A.eye(pt, c, ax, r, er, (0.105, 0.062, 0.040), pupil=0.62, bone=bone)
        A.lids(pt, c, ax, r, lr, (0.62, 0.56, 0.36), (0.44, 0.43, 0.40), 55, 37, 44, tilt=-0.10 * sg, bone=bone, reach=1.28, sink=0.55, rim_share=0.10, rimw=0.0004)


def falcon_bill(pt, sh, bone=None):
    """From gyr_b_bianca.jpg and measurements of females: culmen 25 mm from the cere, depth 21 mm, a tooth behind the hook."""
    top = np.array([(11.75, 31.05), (12.5, 31.05), (13.25, 30.78), (14.0, 30.20), (14.62, 29.35), (14.98, 28.35), (14.93, 27.25)]) * CM
    edge = np.array([(11.6, 28.92), (12.5, 28.80), (13.25, 28.62), (13.80, 28.44), (14.12, 28.20), (14.40, 28.28), (14.80, 27.20)]) * CM
    wid = np.array([1.22, 1.12, 1.0, 0.82, 0.62, 0.36, 0.05]) * CM
    HORN, TIP = np.array([0.50, 0.555, 0.60]), np.array([0.085, 0.09, 0.105])

    def fn(p, a, b):
        x, z = p[..., 0] / CM, p[..., 2] / CM
        side = np.abs(b - 0.5) * 2                                     # 0 culmen .. 1 cutting edge
        n1, n2 = fbm(a * 7, b * 5, 1), fbm(a * 60, b * 34, 2)
        cere = smooth(0.335, 0.315, a + 0.05 * side - 0.03 * np.cos(side * 5) + 0.006 * (n1 - 0.5))
        t = smooth(0.52, 0.97, a + 0.10 * (0.5 - side) + 0.10 * (n1 - 0.5))
        c = HORN * (1 - t[..., None]) + TIP * t[..., None]
        c = c * (0.88 + 0.24 * n1)[..., None] * (0.95 + 0.10 * n2)[..., None]
        streak = fbm(a * 5, b * 60, 4)
        grow = fbm(a * 46 + 1.5 * side, b * 3, 14)
        blot = smooth(0.42, 0.68, fbm(a * 13, b * 9, 24))
        c = c * (0.80 + 0.22 * streak + 0.16 * grow)[..., None] * (1 - 0.22 * blot)[..., None]
        nick = smooth(0.70, 0.78, fbm(a * 34, b * 16, 34))
        c = c + (np.array([0.62, 0.64, 0.62]) - c) * (0.45 * nick * (1 - 0.7 * t))[..., None]
        c = c + np.array([0.13, 0.12, 0.08]) * (smooth(0.72, 1.0, side) * (1 - t) * 0.7)[..., None]
        yc = YEL * np.array([0.93, 0.95, 1.5]) * (0.86 + 0.22 * n1)[..., None]
        c = c * (1 - cere[..., None]) + yc * cere[..., None]
        # nostril: a round hole with a bony tubercle in it, high in the cere
        d = np.sqrt(((a - 0.175) / 0.050) ** 2 + ((side - 0.56) / 0.155) ** 2)
        hole = smooth(1.05, 0.80, d)
        tub = smooth(0.42, 0.24, d)
        c = c * (1 - 0.94 * hole[..., None] * (1 - 0.6 * tub[..., None])) 
        rim = np.exp(-((d - 1.18) / 0.22) ** 2)
        h = 0.10 * n2 + 0.12 * grow + 0.12 * streak - 0.15 * nick + 0.55 * cere + 0.25 * cere * fbm(a * 30, b * 22, 44) + 0.45 * rim - 1.0 * hole + 0.8 * tub + 0.10 * streak
        dirt = np.exp(-((a - 0.33) / 0.012) ** 2) * fbm(a * 9, b * 30, 9)
        c = c * (1 - 0.35 * dirt[..., None])
        rou = 0.36 + 0.26 * n2 + 0.14 * cere + 0.1 * dirt
        return np.clip(c, 0, 1), h, rou
    k0 = np.array([11.75, 29.6]) * CM
    sf = np.array([-0.0024, 0])
    top, edge, wid = k0 + sf + (top - k0) * 0.84, k0 + sf + (edge - k0) * 0.84, wid * 0.82
    B.bill(pt, sh.put(560, 400), top, edge, wid, fn, n=46, m=29, bone=bone, power=(0.72, 0.85))
    # nostrils are painted; the lower mandible sits inside the upper
    keel = np.array([(11.5, 27.55), (12.4, 27.40), (13.2, 27.48), (13.85, 27.82), (14.25, 28.25)]) * CM
    lip = np.array([(11.5, 28.95), (12.4, 28.88), (13.2, 28.70), (13.8, 28.55), (14.25, 28.35)]) * CM
    w2 = np.array([1.05, 0.95, 0.76, 0.52, 0.12]) * CM * 0.80
    keel = np.array([(11.5, 27.95), (12.4, 27.80), (13.2, 27.86), (13.85, 28.05), (14.25, 28.3)]) * CM
    keel, lip = k0 + sf + (keel - k0) * 0.84, k0 + sf + (lip + [0, 0.0012] - k0) * 0.84

    def fl(p, a, b):
        n1, n2 = fbm(a * 6, b * 5, 5), fbm(a * 50, b * 30, 6)
        t = smooth(0.55, 1.0, a + 0.15 * (n1 - 0.5))
        c = HORN * 1.02 * (1 - t[..., None]) + TIP * 1.7 * t[..., None]
        cere = smooth(0.34, 0.24, a)
        c = c * (1 - cere[..., None]) + YEL * np.array([1, 1, 1.3]) * cere[..., None]
        return np.clip(c * (0.85 + 0.3 * n1)[..., None], 0, 1), 0.1 * n2, 0.42 + 0.2 * n2
    B.bill(pt, sh.put(300, 220), keel, lip, w2, fl, n=26, m=17, bone=bone)


# --------------------------------------------------------------------------------------------------------------- the perched bird

ST = [  # dorsal, ventral, half width, widest, roundness (cm): traced on gyrinat_03, _07, _08, scaled to a 58 cm female
    ((-24.6, -16.6), (-23.2, -17.4), 2.6, .5, 2.2, 2.2),
    ((-21.0, -9.0), (-19.4, -9.8), 2.8, .5, 2.2, 2.2),
    ((-17.6, -1.6), (-13.6, -3.8), 3.4, .55, 2.1, 2.1),
    ((-15.3, 4.0), (-9.0, 0.6), 4.4, .55, 2.1, 2.1),
    ((-12.2, 10.6), (-2.6, 5.0), 5.5, .55, 2.1, 2.1),
    ((-8.9, 16.6), (4.3, 9.4), 6.3, .55, 2.15, 2.1),
    ((-5.4, 21.8), (8.8, 13.4), 6.7, .57, 2.2, 2.1),
    ((-2.2, 25.4), (10.5, 18.8), 6.2, .57, 2.2, 2.1),
    ((0.7, 28.1), (10.6, 22.9), 4.75, .55, 2.1, 2.1),
    ((3.2, 30.5), (10.4, 25.4), 3.75, .53, 2.1, 2.1),
    ((5.3, 32.2), (10.9, 26.8), 3.35, .50, 2.15, 2.1),
    ((7.6, 32.95), (11.6, 27.3), 3.12, .48, 2.25, 2.1),
    ((9.7, 32.75), (12.2, 27.6), 2.72, .46, 2.3, 2.1),
    ((11.35, 31.65), (12.45, 28.0), 1.90, .46, 2.2, 2.1),
    ((12.35, 30.75), (12.75, 28.5), 1.08, .46, 2.1, 2.1)]
WRIST = (7.0, 21.2)
LOW = [(8.0, 20.8), (7.2, 17.2), (4.2, 12.6), (0.0, 8.0), (-4.8, 4.0), (-9.6, 0.8), (-14.6, -2.0), (-18.4, -4.6)]   # lower edge of the folded wing, side view
TIP = (-20.6, -9.2)


def wing_field(sk, low, bulge, edge=0.0035, front=0.016, side=1):
    """Signed distance (metres, + inside) from the lower and leading edge of the folded wing, over the skin's (s, phi) table, and the bulge."""
    x, z = np.array(low, float).T * CM
    pts = A.spline(np.stack([x, z], 1), 60)
    s, q = A.find(sk, pts[:, 0], pts[:, 1], side)
    ns, nq = sk.ns, sk.nphi
    ys = (q + np.pi) / TAU * (nq - 1)
    xs = s * (ns - 1)
    # polygon: along the lower edge from the wrist to the tail, then up over the back
    poly = np.stack([xs, ys], 1)
    mid = (nq - 1) / 2
    top = np.array([[xs[-1], mid - side * 30], [xs[0] + 4, mid - side * 30], [xs[0] + 10, mid + side * 26]])
    m = np.zeros((nq, ns), np.uint8)
    cv2.fillPoly(m, [np.round(np.concatenate([poly, top])).astype(np.int32)], 1)
    # distance to the edge polyline only, in metres
    L = sk.P.reshape(ns, nq, 3)
    E = sk.at(s, q)
    from scipy.spatial import cKDTree
    d, i = cKDTree(E).query(L.reshape(-1, 3))
    d, i = d.reshape(ns, nq), i.reshape(ns, nq) / 59
    inside = m.T.astype(bool)
    sd = np.where(inside, d, -d)
    ln = edge + (front - edge) * smooth(0.30, 0.0, i)
    th = np.interp(i, np.linspace(0, 1, len(bulge)), np.array(bulge) * 0.001)
    return sd, th * smooth(-0.15 * ln, ln, sd), i


def perched(out, quick=False):
    rng = np.random.default_rng(7)
    st = [(np.array(a) * CM, np.array(b) * CM, w * CM, q, t, bb) for a, b, w, q, t, bb in ST]
    ex, ez = Head.EYE[0] * CM, Head.EYE[1] * CM
    r = Head.R * CM
    P0 = A.body_table(st)
    k0 = A.Skin(P0)
    sE, qE = A.find(k0, ex, ez, 1, 0.8)
    yE = k0.at(sE, qE)[0, 1]
    dent = eye_dent((ex, ez), yE, r)
    sd = {}

    def fold(P, S, Q, sk):
        o = 0
        for side in (1, -1):
            f, th, along = wing_field(sk, LOW, (12, 11, 9.5, 8.5, 7.5, 6, 5, 4), side=side)
            sd[side] = f
            o = np.maximum(o, th)
        w0 = np.array([WRIST[0], 0, WRIST[1]]) * CM
        t = ((P - w0) @ unit(np.array([TIP[0], 0, TIP[1]]) * CM - w0)) / CM
        o = o * smooth(17.0, 10.5, t)
        return sk.N * np.asarray(o)[..., None]
    P1 = A.body_table(st, disp=[dent, fold])
    guide = A.Skin(A.body_table(st, disp=[dent]))
    C = A.Canvas(4096)
    body = A.Skin(P1, C.rect(0, 0, 4096, 1664))
    mb = A.Mesh()
    K = feathers(rng, 560 if quick else 720)
    print("bank", len(K.im), flush=True)
    C.rgb[:1664] = WHITE * 0.9
    C.alp[:1664] = 1
    S_, Q_ = np.meshgrid(np.linspace(0, 1, 1024), np.linspace(-np.pi, np.pi, 416))
    pp = body.at(S_, Q_)
    pp[..., 1] = np.abs(pp[..., 1])
    k_ = smooth(1.5, 1.1, np.linalg.norm(pp - np.array([ex, yE, ez]), axis=-1) / r)
    k_ = cv2.resize(k_.astype(np.float32), (4096, 1664))[..., None]
    C.rgb[:1664] = C.rgb[:1664] * (1 - k_) + np.array([0.50, 0.485, 0.45]) * k_

    def field(T, s, q):
        from scipy.ndimage import map_coordinates
        return map_coordinates(T, [np.clip(s, 0, 1) * (body.ns - 1), ((q + np.pi) / TAU % 1) * (body.nphi - 1)], order=1)
    inw = lambda s, q: np.maximum(field(sd[1], s, q), field(sd[-1], s, q))  # noqa: E731
    cards = []

    def tract(s, q, name, length, width, ang=0.0, bend=0.0, rise=0.3, lift=None, opac=1.0, tint=1.0, nv=5, every=1.0):
        """Draw a set of feathers; name: array of kinds. lift: metres, also give them (or a share of them) a card."""
        n = len(s)
        if n == 0:
            return
        ids = np.array([K.pick(k, rng)[0] for k in np.broadcast_to(name, (n,))])
        L = np.broadcast_to(length, (n,)) * rng.normal(1, 0.06, n)
        W = np.broadcast_to(width, (n,)) * rng.normal(1, 0.05, n)
        G = body.walk(s, q, np.broadcast_to(ang, (n,)) + rng.normal(0, 0.07, n), L, W, nv=nv, nu=3, bend=np.broadcast_to(bend, (n,)) + rng.normal(0, 0.10, n))
        t = np.asarray(tint, float)
        t = np.broadcast_to(t[:, None] if t.ndim == 1 else t, (n, 3)) * rng.normal(1, 0.012, (n, 1))
        C.splat(body.rect, body.px(G), K, ids, wrap=True, rise=rise, opac=opac, tint=t)
        if lift is not None:
            li = np.broadcast_to(lift, (n,))
            k = (li > 0) & (rng.random(n) < every)
            cards.append((G[k], ids[k], li[k] * rng.uniform(0.7, 1.3, k.sum()), W[k]))

    # --- contour feathers, tail to head --------------------------------------------------------------------------------------
    HEAD0, NECK = 0.80, 0.70
    space = lambda s: np.interp(s, [0.2, 0.45, 0.66, 0.75, 0.82, 0.90, 0.97, 1.0], np.array([13, 11.5, 9.5, 7.4, 5.8, 4.7, 3.0, 2.0]) * 1e-3)  # noqa: E731
    s, q = A.lattice(body, space, 0.24, 1.013, seed=2)
    p = body.at(s, q)
    ap = np.abs(p[:, 1])
    aq = np.abs(q)
    behind = ((p - np.array([WRIST[0], 0, WRIST[1]]) * CM) @ unit(np.array([TIP[0] - WRIST[0], 0, TIP[1] - WRIST[1]]))) / CM
    keep = (inw(s, q) < 0.004) | (behind > 14.5)
    head = np.array([ex, yE, ez])
    pe = np.stack([p[:, 0], ap, p[:, 2]], 1)
    de = np.linalg.norm(pe - head, axis=1) / r
    keep &= de > 0.90
    s, q, p, aq, pe, de = (z[keep] for z in (s, q, p, aq, pe, de))
    n = len(s)
    sp = space(s)
    u = rng.random(n)
    kind = np.full(n, "breast", dtype=object)
    belly = aq > 1.9
    kind[(s < 0.72) & belly & (u < 0.50 * smooth(0.70, 0.55, s) + 0.10)] = "spot"
    kind[(s < 0.60) & (aq > 1.5) & (aq < 2.25) & (u < 0.75)] = "flank"
    kind[(s < 0.42) & belly] = "ucov"
    kind[(s < 0.42) & (aq < 1.0)] = "tcov"
    top = aq < 1.55 + 0.4 * smooth(0.86, 0.78, s)
    kind[(s > 0.66) & (s <= 0.83) & top] = "nape"
    kind[(s > 0.72) & (s <= 0.83) & ~top & (aq < 2.3) & (u < 0.5)] = "nape"
    kind[(s > 0.83) & top] = "crown"
    kind[(s > 0.83) & ~top & (u < 0.62) & (aq < 2.6)] = "crown"
    kind[(s > 0.83) & (kind == "breast")] = "face"
    lore = A.bump(pe, head + r * np.array([1.75, -0.6, -0.35]), r * np.array([1.0, 2, 0.75]))
    kind[(lore > 0.35) & (u < 0.75)] = "lore"
    lr = np.interp(s, [0.24, 0.42, 0.60, 0.72, 0.82, 0.92, 1.0], [4.6, 3.0, 2.6, 2.6, 2.5, 2.35, 2.6])
    ln = sp * lr
    asp = {"breast": .62, "spot": .60, "flank": .62, "ucov": .45, "tcov": .45, "nape": .52, "crown": .46, "face": .36, "lore": .2}
    wd = ln * np.array([asp[k] for k in kind]) * 1.05
    # feathers part round the eye and fan back over the ear
    ang = 0.55 * np.exp(-((de - 1.2) / 1.1) ** 2) * np.sign(p[:, 2] - ez) * np.sign(-q) * smooth(0.3, -0.4, (p[:, 0] - ex) / r)
    # the smoky eye: grey round the lids, a faint moustache down from the gape, buff wash low on the belly
    stain = 0.62 * np.exp(-((de - 1.0) / 0.55) ** 2) + 0.42 * A.bump(pe, head + r * np.array([0.6, 0, -1.7]), r * np.array([0.8, 3, 1.5])) \
        + 0.35 * A.bump(pe, head + r * np.array([-1.7, 0, 0.35]), r * np.array([1.4, 3, 0.6])) + 0.35 * lore
    tint = 1 - np.clip(stain, 0, 0.8)[:, None] * np.array([0.52, 0.53, 0.52])
    tint = tint * (1 - (0.05 * smooth(0.6, 0.35, s) * belly)[:, None] * np.array([0.2, 0.5, 1.1]))
    lift = np.where(s > 0.83, 0.0011, 0.0016 + 0.0012 * smooth(0.72, 0.4, s))
    lift = np.where((de < 1.5) | (lore > 0.5), 0, lift)
    share = 0.42
    lift = np.where(rng.random(n) < np.where(s > 0.8, 0.36, share), lift, 0)
    soft = np.isin(kind, ['breast', 'spot', 'ucov'])
    ln = ln * np.where(soft, 1.25, 1.0)
    wd = wd * np.where(soft, 1.35, 1.0)
    lift = lift * np.where(soft, (rng.random(n) < 0.6) * 0.7, 1)
    tract(s, q, kind, ln, wd, ang, rise=np.where(soft, 0.10, np.clip(ln * 14, 0.12, 0.5)), lift=lift, tint=tint, nv=5)
    print("contour", n, flush=True)

    # --- the folded wing --------------------------------------------------------------------------------------------------------
    wr = np.array([WRIST[0], 0, WRIST[1]]) * CM
    ax = unit(np.array([TIP[0], 0, TIP[1]]) * CM - wr)

    def along(s, q, extra=0.0):
        e1, e2 = body.frame(s, q)
        a = np.arctan2(e2 @ ax, e1 @ ax)
        return a + extra * np.sign(q)

    def layer(seed, spacing, lo, hi, s0, s1):
        s, q = A.lattice(body, spacing, s0, s1, seed=seed, lateral=0.8, jitter=0.12)
        d = inw(s, q)
        t = ((body.at(s, q) - wr) @ ax) / CM                   # cm behind the wrist
        ok = (d > 0.0) & lo(t, q, d) & hi(t, q, d)
        o = np.argsort(-t[ok])
        return s[ok][o], q[ok][o], t[ok][o], d[ok][o]
    s, q, t, d = layer(3, lambda s: np.interp(s, [0.45, 0.60, 0.72], [0.0160, 0.0110, 0.0072]), lambda t, q, d: t < 17.5, lambda t, q, d: np.abs(q) > 0.55, 0.40, 0.80)
    L = np.interp(t, [-2, 3, 10, 17], [0.015, 0.021, 0.040, 0.060])
    big = t > 8
    tract(s, q, np.where(big, "covert", "lesser"), L, L * np.where(big, 0.50, 0.70), along(s, q), rise=0.45, lift=np.where(rng.random(len(s)) < 0.6, 0.0018, 0), nv=6)
    s, q, t, d = layer(4, lambda s: np.interp(s, [0.40, 0.62, 0.72, 0.78], [0.0190, 0.0140, 0.0098, 0.0074]), lambda t, q, d: t < 19, lambda t, q, d: np.abs(q) < 0.92, 0.36, 0.80)
    L = np.interp(t, [-4, 4, 18], [0.020, 0.042, 0.066])
    tract(s, q, "mantle", L, L * 0.60, along(s, q, 0.05) * np.minimum(1, np.abs(q) / 0.4), rise=0.55, lift=np.where(rng.random(len(s)) < 0.7, 0.0024, 0), nv=6)
    # the hackles of the neck lie over the mantle
    s, q = A.lattice(body, space, 0.665, 0.80, seed=9)
    ok = (inw(s, q) > -0.004)
    s, q = s[ok], q[ok]
    L = space(s) * 2.9
    tract(s, q, np.where(np.abs(q) < 2.0, "nape", "breast"), L, L * 0.55, 0, rise=0.35, lift=np.where(rng.random(len(s)) < 0.5, 0.0016, 0))
    print("wing done", flush=True)
    body.finish(C, strength=0.8, ao=0.55, ao_r=9)

    # --- cells for the cards, hard parts -----------------------------------------------------------------------------------------
    sh = A.Shelf(0, 1670, 4096, 2426)
    pt = A.Paint(mb, C, 0)
    th = thighs(mb, C, K, rng, sh)
    head_parts(pt, sh, (ex, ez), yE, r)
    falcon_bill(pt, sh)
    feet(pt, sh)
    fl = [n for n in K.idx if n[0] in "psr" and n[1:].isdigit()]
    hs = lambda n: (800 if n[0] in "pr" else 540) * (0.8 if quick else 1) if n in fl else dict(mantle=330, covert=330, lesser=200, tcov=300, ucov=260, nape=200, breast=200, spot=200, flank=210, crown=130, face=100, lore=80).get(n, 200)  # noqa: E731
    me = lambda n: K.vane[n][0] if n in fl else dict(mantle=.04, covert=.045, lesser=.018, tcov=.06, ucov=.06, nape=.02, breast=.025, spot=.025, flank=.03, crown=.010, face=.008, lore=.007).get(n, .02)  # noqa: E731
    end = A.atlas(C, K, sh, lambda n: int(hs(n)), me)
    print("atlas used to", end, flush=True)

    # --- meshes ---------------------------------------------------------------------------------------------------------------------
    sg = np.concatenate([np.linspace(0.20, 0.80, 62), np.linspace(0.80, 1.0, 46)[1:]])
    body.mesh(mb, 0, 0, 84, sgrid=sg)
    for G, ids, li, W in cards:
        if len(G):
            g = G[:, ::2] if G.shape[1] == 5 else G[:, [0, 2, 4, 5]]
            P, N = A.card_points(body, g, li, width=W, root=-0.0003)
            mb.cards(P, N, [K.cell[i] for i in ids], 0, fluff=True)
    for tk, G, ids, W in th:
        P, N = A.card_points(tk, G[:, ::2], 0.0022, width=W, root=-0.0003)
        mb.cards(P, N, [K.cell[i] for i in ids], 0, fluff=True)
    for side in (1, -1):
        folded_flight(mb, K, guide, side, rng)
    tail(mb, K, guide, rng)
    names = ["gyrfalcon_plumage"]
    C.save(out)
    mb.save_lods(out, names, [out])
    print("tris", mb.tris(), flush=True)


def folded_flight(mb, K, sk, side, rng):
    """Primaries, secondaries, tertials and the greater coverts of a shut wing, stacked on the guide surface. Side-view points in cm."""
    def lay(names, root, tip, h0, h1, wmul=1.0, nv=10, bow=0.0, jig=0.15, lift=0.0015):
        n = len(names)
        root, tip = np.asarray(root, float) + rng.normal(0, jig, (n, 2)), np.asarray(tip, float) + rng.normal(0, jig, (n, 2))
        a = A.find(sk, *(root.T * CM), side)
        b = A.find(sk, *(tip.T * CM), side)
        ids = [K.pick(k, rng)[0] for k in names]
        w = np.array([np.hypot(*(t - r)) * CM * K.asp[i] for t, r, i in zip(tip, root, ids)]) * wmul
        # the leading edge of the feather lies outwards and down: image left = lower edge on the left wing
        G = A.strip(sk, a, b, w * side, nv=nv, nu=3, cx=np.mean([K.cx[i] for i in ids]), bow=np.asarray(bow) * side)
        v = np.linspace(1, 0, nv)[None, :, None]
        x = np.linspace(-1, 1, 3)[None, None]
        h = (np.asarray(h0)[:, None, None] * (1 - v) + np.asarray(h1)[:, None, None] * v) * 0.001 + lift * v ** 3 - np.abs(w)[:, None, None] * 0.05 * x ** 2
        P = sk.at(G[..., 0], G[..., 1], np.broadcast_to(h, G.shape[:3]))
        N = sk.normal(G[..., 0], G[..., 1])
        mb.cards(P, N, [K.cell[i] for i in ids], 0, fluff=True)
    # primaries, p1 innermost on top .. p10 lowest: free blades from under the secondaries, crossing over the rump and tail
    k = np.arange(10)
    step = np.array([13.6, 12.0, 10.2, 8.2, 6.0, 3.9, 1.9, 0.5, 0.0, 1.6])            # how far each stops short of the wing tip
    d, nn = np.array([0.72, 0.69]), np.array([-0.69, 0.72])
    tip2 = np.array(TIP) + d * step[:, None] * 0.97 + nn * np.linspace(1.1, -0.35, 10)[:, None] + rng.normal(0, 0.08, (10, 2))
    names = [f"p{i + 1}" for i in k]
    L = np.array([K.vane[a][0] for a in names]) / CM
    root = tip2 + unit(np.array([[4.4, 16.0]]) + np.linspace(0, 1, 10)[:, None] * [0.8, -0.8] - tip2) * L[:, None]
    lay(names, root, tip2, np.linspace(5.0, 2.5, 10), np.linspace(8.5, 5.0, 10), bow=np.full(10, 0.003), lift=0.004, jig=0.05)
    # secondaries: a stacked fan whose tips make the wing's rear edge
    k = np.arange(8)
    tip = np.stack([np.interp(k, [0, 7], [-7.4, -13.2]), np.interp(k, [0, 7], [1.2, 6.0])], 1)
    root = tip + np.stack([np.interp(k, [0, 7], [11.4, 8.8]), np.interp(k, [0, 7], [9.6, 11.6])], 1)
    lay([f"s{i + 1}" for i in k], root, tip, np.linspace(6.0, 8.0, 8), np.linspace(9.0, 10.0, 8), bow=np.full(8, 0.002))
    # the greater coverts over them, then the long scapulars and tertials against the back
    k = np.arange(9)
    tip = np.stack([np.interp(k, [0, 8], [-1.8, -8.2]), np.interp(k, [0, 8], [6.0, 10.6])], 1)
    root = tip + np.stack([np.interp(k, [0, 8], [5.4, 4.4]), np.interp(k, [0, 8], [5.0, 6.0])], 1)
    lay(["covert"] * 9, root, tip, np.full(9, 9.0), np.linspace(10.0, 11.0, 9), nv=6, jig=0.25)
    k = np.arange(6)
    tip = np.stack([np.interp(k, [0, 5], [-10.6, -15.2]), np.interp(k, [0, 5], [6.8, 7.0])], 1) + rng.normal(0, 0.4, (6, 2))
    root = tip + np.stack([np.full(6, 5.0), np.full(6, 6.6)], 1)
    lay(["mantle"] * 6, root, tip, np.full(6, 9.0), np.linspace(11, 11.0, 6), nv=7, jig=0.3)
    # primary coverts and alula along the lower edge
    k = np.arange(7)
    tip = np.stack([np.interp(k, [0, 6], [-0.6, -6.0]), np.interp(k, [0, 6], [8.6, 4.8])], 1)
    lay(["covert"] * 7, tip + [4.8, 4.9], tip, np.full(7, 8.0), np.linspace(9.0, 8, 7), nv=6)


def tail(mb, K, sk, rng):
    """Twelve rectrices, shut: the central pair on top."""
    for side in (1, -1):
        for i in range(6):                                     # r1 .. r6
            idx = K.idx[f"r{i + 1}"][0]
            L, W = K.vane[f"r{i + 1}"]
            y0, y1 = side * (0.15 + 0.28 * i) * CM, side * (0.55 + 0.62 * i) * CM
            t1 = np.array([-24.3 + 0.28 * i, y1 / CM, -17.4 + 0.33 * i + rng.normal(0, 0.12)]) * CM
            ax = unit(np.array([-24.3, 0, -17.4]) - np.array([-15.6, 0, 1.2]))
            t0 = np.array([t1[0], y0, t1[2]]) - ax * L
            up = unit(np.array([-0.9, side * (0.10 + 0.07 * i), 0.42]))
            off = up * (0.0045 - 0.0011 * i)
            P, N = A.blade(t0[None] + off, t1[None] + off, up, W, nv=9, nu=3, cx=K.cx[idx], sweep=0.010, camber=0.05, roll=0.10 + 0.05 * i)
            if side > 0:                                        # the scans are right-hand feathers: mirror for the left
                P[..., :] = P
            x, y, w, h = K.cell[idx]
            c = [x, y, w, h]
            if side > 0:
                Q = P.copy()
                f = unit(t1 - t0)
                rr = np.cross(f, up)
                m = t0 + off
                k = ((P - m) @ rr)[..., None]
                Q = P - 2 * k * rr
                mb.cards(Q, N, [c], 0)
            else:
                mb.cards(P, N, [c], 0)


def thighs(mb, C, K, rng, sh):
    """Feathered 'trousers' down to the middle of the shank."""
    for side in (1, -1):
        st = [((-1.35, 3.3), (0.45, 3.0), 0.72, .5, 2, 2), ((-1.75, 4.6), (0.75, 4.2), 1.05, .5, 2, 2), ((-2.6, 7.0), (1.7, 6.2), 1.75, .5, 2, 2),
              ((-3.6, 9.8), (3.4, 9.0), 2.4, .5, 2, 2), ((-4.2, 12.8), (4.6, 12.0), 2.7, .5, 2, 2)]
        st = [(np.array(a) * CM, np.array(b) * CM, w * CM, q, t, bb) for a, b, w, q, t, bb in st]
        P = A.body_table(st, 200, 97)
        k = np.linspace(0, 1, 200)[:, None]
        P[..., 1] += side * (2.35 + 0.75 * k) * CM
        sk = A.Skin(P, sh.put(620, 420))
        x, y, w, h = sk.rect
        C.rgb[y:y + h, x:x + w] = WHITE * 0.9
        C.alp[y:y + h, x:x + w] = 1
        sp = lambda s: np.interp(s, [0, 1], [0.0050, 0.0085])  # noqa: E731
        s, q = A.lattice(sk, sp, 0.05, 1.0, seed=20 + side)
        L = sp(s) * 4.0
        n = len(s)
        ids = np.array([K.pick("spot" if rng.random() < 0.16 else "breast", rng)[0] for _ in range(n)])
        G = sk.walk(s, q, rng.normal(0, 0.1, n), L, L * 0.62, nv=5, bend=rng.normal(0, 0.15, n))
        C.splat(sk.rect, sk.px(G), K, ids, wrap=True, rise=0.12, tint=np.array([1, 0.99, 0.965]))
        sk.finish(C, strength=0.8, ao=0.5)
        sk.mesh(mb, 0, 18, 26)
        K.th = getattr(K, "th", []) + [(sk, G[::3], ids[::3], L[::3] * 0.62)]
    return K.th


def feet(pt, sh):
    leg_r = sh.put(420, 300)
    toe_r = sh.put(420, 260)
    claw_r = sh.put(160, 96)
    jes, bel, anr = sh.put(560, 64), sh.put(200, 200), sh.put(420, 90)

    def skin(u, v, p):
        r = np.minimum(v, 1 - v) * 2
        c = YEL * (1 - 0.10 * smooth(0.5, 1.0, r))[..., None]
        dirt = fbm(u * 6, v * 4, 77)
        return c * (1 - 0.35 * smooth(0.55, 0.85, dirt))[..., None]
    for side in (1, -1):
        y = 2.35 * side
        B.leg(pt, leg_r, np.array([(-0.35, y, 4.6), (-0.25, y, 2.8), (-0.1, y, 1.1), (0.0, y, 0.55)]) * CM, 0.0052, 0.0060, skin, count=13)
        o = np.array([0.0, y, 0.62])
        out = side
        toes = [  # direction seen from above, length, thickness: middle, inner, outer, hind
            ((1.0, 0.04 * out), 4.9, 0.46, 4), ((0.88, -0.46 * out), 3.3, 0.48, 3), ((0.74, 0.66 * out), 3.9, 0.42, 4), ((-0.94, -0.22 * out), 2.2, 0.48, 2)]
        for i, ((dx, dy), L, r, j) in enumerate(toes):
            d = np.array([dx, dy, 0]) / np.hypot(dx, dy)
            z = np.array([0.62, 0.92, 0.55, 0.62, 0.40]) if i < 3 else np.array([0.62, 0.80, 0.52, 0.55, 0.42])
            f = np.array([0.0, 0.22, 0.52, 0.80, 1.0]) * L
            pts = o * [1, 1, 0] + d * f[:, None] + np.stack([0 * z, 0 * z, z - 0.05 * f ** 1.2 * 0.3], 1)
            B.toe(pt, toe_r, pts * CM, r * CM, r * 0.80 * CM, skin, joints=j, count=5 + 3 * j)
            B.claw(pt, claw_r, pts[-1] * CM - d * 0.0012 + np.array([0, 0, 0.0008]), d + np.array([0, 0, 0.42]), np.array([0, 0, -1.0]) - 0.1 * d, (1.75, 1.95, 1.5, 2.0)[i] * CM,
                   0.0029 if i in (1, 3) else 0.0025, (0.055, 0.052, 0.055), curl=1.35)
        # anklet, jess with its slit end, and (left leg) the bell on its bewit
        an = np.linspace(0, TAU, 40)
        a0 = np.array([-0.28, y, 2.45]) * CM
        for zz, rr in ((0.0, 0.0072),):
            ring_ = a0 + np.stack([np.cos(an) * rr, np.sin(an) * rr, 0 * an], 1)
            R = np.zeros((40, 7, 3))
            prof = np.array([[-1, 0.0], [-1, 0.9], [-0.7, 1.35], [0, 1.4], [0.7, 1.35], [1, 0.9], [1, 0.0]])
            for i in range(7):
                R[:, i] = ring_ + np.stack([np.cos(an), np.sin(an), 0 * an], 1) * prof[i, 1] * 0.0012 + np.array([0, 0, prof[i, 0] * 0.0055])
            rad = unit(np.stack([np.cos(an), np.sin(an), 0 * an], 1))
            pt.grid(R, anr, B.leather((0.42, 0.27, 0.16), 4), normals=np.broadcast_to(rad[:, None], R.shape))
        yy = y + 0.2 * side
        pth = np.array([(-0.9, y, 2.5), (-1.6, yy, 2.1), (-2.1, yy + 0.5 * side, 0.9), (-2.0, yy + 0.9 * side, -1.5), (-1.5, yy + 1.0 * side, -5.5), (-1.7, yy + 0.7 * side, -9.5), (-1.3, yy + 0.8 * side, -13.0)]) * CM
        B.strap(pt, jes, pth, 0.0075, (-0.9, 0.35 * side, 0.15), B.leather((0.40, 0.255, 0.15), 5))
        if side < 0:
            bell(pt, bel, np.array([-0.55, y - 1.45, 1.75]) * CM)


def bell(pt, rect, c, r=0.0078, bone=None):
    a, b = np.meshgrid(np.linspace(0.02, np.pi - 0.02, 15), np.linspace(0, TAU, 21), indexing="ij")
    d = np.stack([np.sin(a) * np.cos(b), np.sin(a) * np.sin(b), np.cos(a)], -1)
    P = c + d * r * (1 + 0.03 * np.exp(-((a - np.pi / 2) / 0.08) ** 2))[..., None]

    def fn(p, x, y):
        n = fbm(x * 12, y * 14, 8)
        k = np.array([0.42, 0.33, 0.17]) * (0.6 + 0.7 * n)[..., None]
        green = np.array([0.25, 0.34, 0.27])
        w = smooth(0.62, 0.8, fbm(x * 9, y * 9, 18))[..., None] * 0.6
        k = k * (1 - w) + green * w
        slit = (x > 0.62) & ((np.abs(((y * 2) % 1) - 0.5) < 0.035))
        k = np.where(slit[..., None], 0.01, k)
        return k, 0.15 * n - 0.6 * slit, 0.38 + 0.3 * n
    pt.grid(P, rect, fn, bone, normals=d)


# --------------------------------------------------------------------------------------------------------------- the flying bird
import flight as W  # noqa: E402

SHIFT = np.array([9.2, 0.0, -27.3]) * CM                       # from the perched head's place to the flying one's
V3 = lambda *a: list(a)  # noqa: E731
RIG = W.rig_spec("Gyrfalcon_rig", [
    ("root", (0, 0, 0), (0.06, 0, 0), None), ("pelvis", (-0.085, 0, 0), (0, 0, 0.002), "root"), ("chest", (0, 0, 0.002), (0.105, 0, 0.008), "pelvis"),
    ("neck", (0.105, 0, 0.008), (0.158, 0, 0.022), "chest"), ("head", (0.158, 0, 0.022), (0.236, 0, 0.02), "neck"),
    ("tail_01", (-0.095, 0, 0.004), (-0.205, 0, 0.004), "pelvis"), ("tail_02", (-0.205, 0, 0.004), (-0.335, 0, 0.002), "tail_01")], [
    ("humerus", (0.035, 0.035, 0.016), (0.058, 0.165, 0.02), "chest"), ("forearm", (0.058, 0.165, 0.02), (0.088, 0.29, 0.024), "humerus"),
    ("hand", (0.088, 0.29, 0.024), (0.02, 0.46, 0.03), "forearm"), ("primaries", (0.02, 0.46, 0.03), (-0.085, 0.635, 0.036), "hand"),
    ("thigh", (-0.03, 0.03, -0.028), (-0.062, 0.032, -0.058), "pelvis"), ("foot", (-0.062, 0.032, -0.058), (-0.115, 0.024, -0.062), "thigh")])
FLY = dict(
    stations=[(np.array(a) * CM, np.array(b) * CM, w * CM, q, t, u) for a, b, w, q, t, u in [
        ((-30, 0.9), (-30, 0.0), 3.2, .5, 2.1, 2.1), ((-21, 1.2), (-21, -0.5), 3.0, .5, 2.1, 2.1), ((-14, 1.9), (-14, -1.9), 3.0, .5, 2.1, 2.1),
        ((-9, 3.0), (-9, -3.6), 4.1, .5, 2.1, 2.1), ((-3, 4.3), (-3, -5.3), 5.3, .5, 2.1, 2.1), ((3, 4.9), (3, -6.0), 5.9, .52, 2.1, 2.1), ((8, 5.0), (8, -5.4), 5.4, .54, 2.1, 2.1),
        ((12, 4.9), (11.8, -3.9), 4.3, .54, 2.1, 2.1), ((14.6, 5.1), (14.6, -2.4), 3.55, .52, 2.1, 2.1), ((16.6, 5.5), (17.0, -1.1), 3.2, .49, 2.2, 2.1), ((18.6, 5.45), (19.3, -0.2), 2.85, .47, 2.3, 2.1),
        ((20.4, 4.4), (21.55, 0.70), 1.90, .46, 2.2, 2.1), ((21.45, 3.45), (21.85, 1.2), 1.08, .46, 2.1, 2.1)]],
    X=dict(tail_02=-0.205, tail_01=-0.10, chest=0.0, neck=0.105, head=0.158, w=0.02),
    J=dict(root=(0.03, 0.085), elbow=0.165, wrist=0.29, prim=0.465, w=0.022),
    # y, leading edge x, chord, z, thickness above and below
    arm=[(0.020, 0.074, 0.120, 0.016, 0.017, 0.016), (0.060, 0.080, 0.100, 0.0175, 0.0135, 0.012), (0.110, 0.085, 0.088, 0.019, 0.0105, 0.009), (0.165, 0.092, 0.080, 0.021, 0.0095, 0.007),
         (0.225, 0.102, 0.074, 0.0235, 0.0085, 0.006), (0.275, 0.108, 0.070, 0.0255, 0.0075, 0.005), (0.305, 0.103, 0.062, 0.0265, 0.0065, 0.0045), (0.345, 0.084, 0.050, 0.028, 0.005, 0.0035),
         (0.390, 0.053, 0.034, 0.029, 0.0035, 0.0025), (0.425, 0.026, 0.018, 0.030, 0.0018, 0.0014)],
    fan=[(0.05, 0), (0.165, 4), (0.25, 13), (0.29, 23), (0.31, 31), (0.345, 45), (0.375, 57), (0.40, 65), (0.44, 67)],
    zline=[(0.0, 0.014), (0.165, 0.021), (0.29, 0.026), (0.46, 0.031), (0.64, 0.036)], camber=0.03)


def flying(out):
    rng = np.random.default_rng(11)
    K = feathers(rng, 680)
    v, x = F.grid()
    con = F.width_profile("contour", round=3.2)
    for i in range(6):                                          # under wing: white, a few small arrowheads and bars
        m = F.blot(v, x, 0.80, 0.35, 0.07, 0.15) * (i == 0) * 0.6
        c = F.mark(F.flat(WHITE * 0.985, root=WHITE * 0.85), DARK * 1.1, m)
        K.add("under", F.feather(400, 0.62, con * 0.62 * 0.47, con * 0.62 * 0.47, c, barbs=60, slope=1, tsep=0.35, ragged=0.24, down=0.3, shaft_w=0.004, shaft_c=WHITE * 0.95, seed=600 + i, tone=0.05, wave=0.05))
    for i in range(4):
        m = np.maximum(F.blot(v, x, 0.80, 0.9, 0.035, 0.12), F.blot(v, x, 0.60, 0.9, 0.035, 0.10)) * 0.8
        c = F.mark(F.flat(WHITE * 0.985), DARK * 1.2, m)
        K.add("ugc", F.feather(480, 0.40, con * 0.40 * 0.47, con * 0.40 * 0.47, c, barbs=90, slope=0.9, tsep=0.7, ragged=0.10, down=0.2, shaft_w=0.004, shaft_c=WHITE * 0.95, seed=640 + i, tone=0.05))
    fl = W.Flyer(FLY, K, rng)
    ex, ez = Head.EYE[0] * CM + SHIFT[0], Head.EYE[1] * CM + SHIFT[2]
    r = Head.R * CM
    k0 = A.Skin(A.body_table(FLY["stations"]))
    sE, qE = A.find(k0, ex, ez, 1, 0.8)
    yE = k0.at(sE, qE)[0, 1]
    B = fl.body((0, 0, 4096, 1400), WHITE * 0.9, eye_dent((ex, ez), yE, r))
    x_ = lambda s: B.at(np.atleast_1d(s), np.zeros(np.size(s)))[:, 0]  # noqa: E731
    space = lambda s: np.interp(x_(s)[0] / CM, [-22, -10, 3, 11, 15, 18.5, 21, 22], np.array([14, 11, 10, 7.6, 5.8, 4.7, 3.0, 2.0]) * 1e-3)  # noqa: E731
    s, q = A.lattice(B, space, 0.10, 1.013, seed=2)
    p = B.at(s, q)
    aq, X = np.abs(q), p[:, 0] / CM
    pe = np.stack([p[:, 0], np.abs(p[:, 1]), p[:, 2]], 1)
    head = np.array([ex, yE, ez])
    de = np.linalg.norm(pe - head, axis=1) / r
    ok = de > 0.90
    s, q, p, aq, X, pe, de = (z[ok] for z in (s, q, p, aq, X, pe, de))
    n = len(s)
    u = rng.random(n)
    sp = np.array([space(a) for a in s])
    kind = np.full(n, "breast", dtype=object)
    belly, top = aq > 1.75, aq < 1.5
    kind[(X < 5) & belly & (u < 0.42)] = "spot"
    kind[(X < 2) & (aq > 1.5) & (aq < 2.3) & (u < 0.7)] = "flank"
    kind[(X < -9) & belly] = "ucov"
    kind[(X < -9) & top] = "tcov"
    kind[(X >= -9) & (X < 9.5) & top] = "mantle"
    kind[(X >= 9.5) & (X < 15) & (aq < 1.8)] = "nape"
    kind[(X >= 15) & top] = "crown"
    kind[(X >= 15) & ~top & (u < 0.62) & (aq < 2.6)] = "crown"
    kind[(X >= 15) & (kind == "breast")] = "face"
    lore = A.bump(pe, head + r * np.array([1.75, -0.6, -0.35]), r * np.array([1.0, 2, 0.75]))
    kind[(lore > 0.35) & (u < 0.75)] = "lore"
    soft = np.isin(kind, ["breast", "spot", "ucov"])
    ln = sp * np.interp(X, [-22, -9, 0, 11, 16, 22], [4.6, 3.6, 2.9, 2.6, 2.4, 2.6]) * np.where(soft, 1.25, 1) * np.where(kind == "mantle", 1.35, 1)
    asp = dict(breast=.62, spot=.60, flank=.62, ucov=.45, tcov=.45, nape=.52, crown=.46, face=.36, lore=.2, mantle=.62)
    wd = ln * np.array([asp[k] for k in kind]) * 1.05 * np.where(soft, 1.3, 1)
    stain = 0.62 * np.exp(-((de - 1.0) / 0.55) ** 2) + 0.42 * A.bump(pe, head + r * np.array([0.6, 0, -1.7]), r * np.array([0.8, 3, 1.5])) + 0.35 * A.bump(pe, head + r * np.array([-1.7, 0, 0.35]), r * np.array([1.4, 3, 0.6])) + 0.35 * lore
    tint = 1 - np.clip(stain, 0, 0.8)[:, None] * np.array([0.52, 0.53, 0.52])
    ang = 0.55 * np.exp(-((de - 1.2) / 1.1) ** 2) * np.sign(p[:, 2] - ez) * np.sign(-q) * smooth(0.3, -0.4, (p[:, 0] - ex) / r)
    lift = np.where(X > 15, 0.0009, np.where(kind == "mantle", 0.0022, 0.0013)) * (rng.random(n) < np.where(X > 15, 0.3, np.where(kind == "mantle", 0.7, 0.32)))
    lift = np.where((de < 1.5) | (lore > 0.5) | (aq > 1.5) | (X > 11), 0, lift)
    fl.tract(B, s, q, kind, ln, wd, ang, rise=np.where(soft, 0.10, np.clip(ln * 14, 0.12, 0.45)), lift=lift, tint=tint)
    # --- wings
    fl.arms([(0, 1406, 2045, 700), (2051, 1406, 2045, 700)], WHITE * 0.9)
    fl.arm_coverts(lambda s: np.interp(s, [0, 0.6, 1], [0.0092, 0.0080, 0.0060]),
                   lambda ay, c, up: np.where(up | (c < 0.26), np.where((c > 0.55) & (ay < 0.29), "covert", "lesser"), "under"),
                   lambda ay, c, up: np.interp(c, [0, 0.35, 0.8], [0.014, 0.024, 0.036]) * np.interp(ay, [0, 0.3, 0.42], [1, 0.9, 0.7]), 0.62, rise=0.30, lift=0.0014)
    fl.finish(np.concatenate([np.linspace(0.12, 0.70, 44), np.linspace(0.70, 1.0, 44)[1:]]), ao=0.22)
    import graft
    dn = graft.Donor("gyr_perched")                              # breast, neck and head are the scanned bird's
    graft.skin(fl, B, dn, [(6, -2, 31), (3.8, -1.5, 27), (2.4, -0.5, 22), (0.2, 0, 15), (-2.4, 0, 8), (-4.4, 0, 3), (-6.4, 0, -2), (-8.5, 0, -14)], [18, 14.5, 11, 4, -4, -9, -14, -28],
               share=lambda x, a: np.maximum(smooth(112, 86, a) * smooth(-13, -8, x), smooth(9, 13, x)))
    sh = A.Shelf(0, 2112, 4096, 1984)
    pt = fl.pt
    pt.shift = SHIFT
    head_parts(pt, sh, Head.EYE_XZ if hasattr(Head, "EYE_XZ") else (Head.EYE[0] * CM, Head.EYE[1] * CM), yE, r, bone="head")
    falcon_bill(pt, sh, bone="head")
    pt.shift = None
    tucked_feet(pt, sh)
    fln = [n for n in K.idx if n[0] in "psr" and n[1:].isdigit()]
    size = dict(mantle=250, covert=280, tcov=230, ugc=270, under=170, ucov=200, lesser=170, nape=150, breast=150, spot=150, flank=160, crown=120, face=90, lore=80)
    me = dict(mantle=.04, covert=.05, lesser=.018, tcov=.06, ucov=.06, nape=.02, breast=.025, spot=.025, flank=.03, crown=.010, face=.008, lore=.007, under=.02, ugc=.07)
    tr = lambda n: 0.75 if n in fln else 0.5 if n in ("covert", "ugc", "tcov", "ucov", "under", "lesser") else 0.0  # noqa: E731
    print("atlas used to", A.atlas(fl.C, K, sh, lambda n: (700 if n[0] in "pr" else 500) if n in fln else size[n], lambda n: K.vane[n][0] if n in fln else me[n], tr), flush=True)
    fl.meshes()
    arm = np.array(FLY["arm"])
    le = lambda ay: np.interp(ay, arm[:, 0], arm[:, 1])  # noqa: E731
    te = lambda ay: np.interp(ay, arm[:, 0], arm[:, 1] - arm[:, 2])  # noqa: E731
    for sd in (1, -1):
        prim = [f"p{i}" for i in range(1, 11)]
        py = np.array([0.302, 0.314, 0.325, 0.336, 0.347, 0.358, 0.369, 0.380, 0.390, 0.399])
        fl.row(sd, prim, 0, 1, lambda a: te(a) + 0.020 - 0.10 * (a - 0.30), spread=py, stack=0.0007, roll=0.055, nv=10, bend_prim=True, arch=0.004, sweep=0.03, jit=0.012, dz=0.0005)
        sec = [f"s{min(i, 9)}" for i in range(1, 14)]
        sy = np.linspace(0.288, 0.062, 13)
        fl.row(sd, sec, 1, 0, lambda a: te(a) + 0.034, spread=sy, stack=0.0006, roll=0.055, nv=7, droop=0.010, arch=0.004, jit=0.02, dz=0.0008)
        # upper greater coverts, primary coverts, alula, medians
        fl.row(sd, ["covert"] * 9, 0, 1, lambda a: te(a) + 0.030 - 0.05 * (a - 0.30), spread=np.linspace(0.300, 0.385, 9), length=np.linspace(0.080, 0.088, 9), width=0.62, dz=0.0052, droop=0.0025, stack=0.0003, roll=0.05, nv=4)
        fl.row(sd, ["covert"] * 14, 1, 0, lambda a: te(a) + 0.038, spread=np.linspace(0.290, 0.055, 14), length=0.074, width=0.82, dz=0.0075, droop=0.0060, stack=0.0003, roll=0.05, nv=4)
        fl.row(sd, ["covert"] * 16, 1, 0, lambda a: te(a) + 0.046, spread=np.linspace(0.292, 0.050, 16), length=0.048, width=1.0, dz=0.0098, droop=0.0035, stack=0.0003, roll=0.05, nv=4)
        fl.row(sd, ["p10", "p10", "p10"], 0, 1, lambda a: le(a) - 0.010, spread=[0.292, 0.298, 0.304], length=np.array([0.062, 0.072, 0.082]), width=0.95, dz=0.0058, stack=0.0009, roll=0.05, dbeta=22, nv=4)
        # under wing: greater and median coverts
        fl.row(sd, ["ugc"] * 9, 0, 1, lambda a: te(a) + 0.028 - 0.05 * (a - 0.30), spread=np.linspace(0.300, 0.385, 9), length=0.078, width=0.85, dz=-0.0036, droop=0.0, stack=-0.0002, roll=0.04, nv=4)
        fl.row(sd, ["ugc"] * 14, 1, 0, lambda a: te(a) + 0.034, spread=np.linspace(0.290, 0.055, 14), length=0.066, width=1.05, dz=-0.0050, droop=0.0010, stack=-0.0002, roll=0.04, nv=4)
        fl.row(sd, ["under"] * 16, 1, 0, lambda a: te(a) + 0.040, spread=np.linspace(0.295, 0.050, 16), length=0.040, width=1.1, dz=-0.0068, droop=0.0, stack=-0.0002, roll=0.04, nv=4)
    fl.tail([f"r{i}" for i in range(1, 7)], 15, -0.098, 0.0065, 0.026, nv=8)
    fl.C.save(out, trans=True)
    fl.mb.save_lods(out, ["gyrfalcon_outfit"], [out], dict(rig=RIG))
    graft.head(fl, B, dn, FLY["X"], out, near=(6.1, -1.95, 31.3), at=(ex / CM, ez / CM - 0.6), a=3.3, tilt=50, pitch=2, tris=8000, reach=3.6, plum="gyrfalcon")
    print("tris", fl.mb.tris(), flush=True)


def tucked_feet(pt, sh):
    tr, cr = sh.put(360, 200), sh.put(140, 80)

    def skin(u, v, p):
        return YEL * (0.95 - 0.1 * smooth(0.5, 1.0, np.minimum(v, 1 - v) * 2))[..., None]
    for sd, b in ((1, "l"), (-1, "r")):
        o = np.array([-7.2, 2.0 * sd, -3.6])
        for i, (dy, L, z) in enumerate(((0.10, 4.6, -1.0), (0.5, 3.6, -0.9), (-0.42, 3.2, -0.8), (0.05, 1.8, -1.6))):
            d = unit(np.array([-1.0, dy * sd * 0.6, -0.10]))
            f = np.array([0, 0.3, 0.6, 1.0]) * L
            pts = o + d * f[:, None] + np.stack([0 * f, 0 * f, z * np.array([0, 0.75, 0.85, 0.35]) * 0.55], 1)
            B.toe(pt, tr, pts * CM, 0.0044, 0.0035, skin, bone="foot_" + b, joints=3, count=11, n=13, m=11)
            B.claw(pt, cr, pts[-1] * CM, d + [0, 0, 0.2], np.array([0, 0, -1.0]), 0.015, 0.0024, (0.055, 0.052, 0.055), bone="foot_" + b, n=8, m=7)


if __name__ == "__main__":
    import os
    os.makedirs(A.CACHE, exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else "perched"
    if what == "perched":
        perched(os.path.join(A.CACHE, "gyr_perched"), "--quick" in sys.argv)
    if what == "flying":
        flying(os.path.join(A.CACHE, "gyr_flying"))
