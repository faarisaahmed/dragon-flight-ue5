"""Fish from Amy Scott-Murray's scans of real dead cod and herring (CC BY) and ffish.asia's Pacific herring (CC0): swimming, lying on a deck, hung up to dry."""
from scanbirds import *  # noqa: F403
from scanbirds import CM, OPT, PAINT, PREP, hue, reg, start
from scanbake import join, lic, mix, noise, smooth, srgb, unit
from scanlib import W, Scan, np, os

ALONG = [[(30, 0, 0), (-30, 0, 0)], [(30, 0, 5), (-30, 0, 5)], [(30, 5, 0), (-30, 5, 0)]]


def centred(s, length):
    """Head to +X, belly down, middle at the origin, the given length."""
    lo, hi = s.V.min(0), s.V.max(0)
    s.V = (s.V - (lo + hi) / 2) * (length / (hi[0] - lo[0]))
    s.V = s.V * [-1, -1, 1]                                              # the scans look to -X
    return s


def slab(x, z, n=90, fn=np.min):
    """Per slab along x, the lowest z (lightly smoothed), read back per vertex."""
    e = np.linspace(x.min(), x.max(), n + 1)
    i = np.clip(np.searchsorted(e, x) - 1, 0, n - 1)
    o = np.full(n, np.nan)
    for k in range(n):
        if (i == k).any():
            o[k] = fn(z[i == k])
    c = (e[1:] + e[:-1]) / 2
    ok = ~np.isnan(o)
    o = np.interp(c, c[ok], o[ok])
    o = np.convolve(np.pad(o, 5, "edge"), np.hanning(11) / np.hanning(11).sum(), "valid")
    return np.interp(x, c, o)


def lie(P, side, curve, head=0.0, fin=0.012, flat=0.25):
    """Laid on one side on a deck (z = 0): it bends sideways by gravity and by hand, sags on to the boards, the lower side flattens.
    side: +1 the right flank up. curve: total turn along the body in degrees."""
    q = np.stack([P[:, 0], -side * P[:, 2], side * P[:, 1]], 1)            # flank up
    L = np.ptp(q[:, 0])
    t = q[:, 0] / L                                                        # -0.5 tail .. 0.5 head
    a = np.radians(curve) * (t + 0.5 * t ** 2)
    xs = np.linspace(-0.62, 0.62, 400)
    ang = np.radians(curve) * (xs + 0.5 * xs ** 2)
    cx = np.concatenate([[0], np.cumsum(np.cos((ang[1:] + ang[:-1]) / 2) * np.diff(xs))]) * L
    cy = np.concatenate([[0], np.cumsum(np.sin((ang[1:] + ang[:-1]) / 2) * np.diff(xs))]) * L
    q = np.stack([np.interp(t, xs, cx) - np.sin(a) * q[:, 1], np.interp(t, xs, cy) + np.cos(a) * q[:, 1], q[:, 2]], 1)
    low = slab(t, q[:, 2])
    up = q[:, 2] - low                                                     # every slab rests on the ground
    top = slab(t, up, fn=np.max)
    up = up - flat * np.minimum(top, 0.05) * np.exp(-up / (0.16 * np.maximum(top, 1e-4))) * 0.5
    up = up - slab(t, up)
    q[:, 2] = np.maximum(up, 0) - 0.001
    q[:, :2] -= (q[:, :2].min(0) + q[:, :2].max(0)) / 2
    return q


# name -> (scan, length m, pose, tris)
FISH = {
    "cod_dead": ("cod", 0.72, lambda P: lie(P, 1, 20), 24000), "cod_dead_b": ("cod", 0.60, lambda P: lie(P, -1, -34), 24000),
    "herring_dead": ("herring", 0.29, lambda P: lie(P, 1, 14, flat=0.2), 16000), "herring_dead_b": ("herring", 0.265, lambda P: lie(P, -1, -30, flat=0.2), 16000),
    "herring": ("herring_live", 0.325, None, 11000), "herring_lod1": ("herring_live", 0.325, None, 1800)}


def fish_prep(name):
    src, length, pose, _ = FISH[name]
    s = Scan.load(src)
    s.largest(1)
    centred(s, length)
    s.Q = s.V.copy()
    if pose:
        s.V = pose(s.V)
    return s


for _n, (_s, _l, _p, _t) in FISH.items():
    PREP[_n] = lambda _n=_n: fish_prep(_n)
    OPT[_n] = dict(tris=_t, dirs=6)


def scales(x, y, z, rows=30, along=54):
    """Herring scales: rows round the body, free edges towards the tail. x, y, z in body lengths. -> place to its edge (0 edge .. 1 root), a number per scale"""
    o = np.argsort(x)
    q = np.linspace(-0.47, 0.42, 60)
    sel = [np.abs(x[o[::20]] - a) < 0.010 for a in q]
    Y, Z = y[o[::20]], z[o[::20]]
    mz, hz, hy = (np.array([f(k) if k.any() else 0.02 for k in sel]) for f in (lambda k: (Z[k].max() + Z[k].min()) / 2, lambda k: np.ptp(Z[k]) / 2, lambda k: np.ptp(Y[k]) / 2))
    a = np.arctan2((z - np.interp(x, q, mz)) / np.interp(x, q, hz), y / np.interp(x, q, hy))
    u, v = (x + 0.5) * along, a * rows / (2 * np.pi)
    best, e, idn = np.full(len(x), -1e9), np.zeros(len(x), np.float32), np.zeros(len(x), np.int64)
    j0 = np.floor(v)
    for dj in (-1, 0, 1, 2):
        j = j0 + dj
        w = (v - j) / 1.05
        off = 0.5 * np.mod(j, 2)
        for di in (-1, 0, 1, 2):
            c = np.floor(u - off) + di + off
            r = np.sqrt(np.clip((c - u) / 1.25, 0, 9) ** 2 + w ** 2) + np.where(c < u - 0.4, 9, 0)
            k = (r < 1) & (c + 0.01 * w * 0 > best)
            best = np.where(k, c, best)
            e = np.where(k, 1 - r, e)
            idn = np.where(k, (np.mod(j, rows) * 1009 + np.floor(c)).astype(np.int64), idn)
    return e, np.random.default_rng(3).random(1 << 16)[idn % (1 << 16)]


def fish_paint(name):
    src, length, pose, _ = FISH[name]
    size = 2048 if name != "herring" else 4096
    b = start(name, [np.asarray(l) for l in ALONG], size=size, sharp=1.0)
    P = b.Q / length                                                       # in body lengths: x -0.5 .. 0.5
    x, y, z = P.T
    L = b.L @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    n1, n2, n3 = noise(b.Q, 0.006, 5, 3), noise(b.Q, 0.0012, 6, 2), noise(b.Q, 0.022, 7, 3)
    ref = np.percentile(L, 92)
    if src == "cod":
        c = hue(b.L / ref * 0.52, 1.10)
        c = c * np.array([1.0, 0.985, 0.95])
        rough = 0.34 + 0.20 * (n3 - 0.3) + 0.10 * n2                          # slime: wet, with drier patches
        height = 0.05 * n2
    elif src == "herring":
        c = hue(b.L / ref * 0.58, 1.05)
        rough = 0.30 + 0.22 * (n3 - 0.3) + 0.10 * n2
        height = 0.03 * n2
    else:
        v = np.clip(L / ref, 0, 1.4)
        body = smooth(0.335, 0.30, x) * smooth(-0.43, -0.40, x) * smooth(0.075, 0.066, np.abs(z - 0.004))
        back = smooth(0.012, 0.034, z + 0.006 * (n1 - 0.5))
        e, one = scales(x, y, z)
        edge = smooth(0.16, 0.02, e) * body
        flank = np.array([0.600, 0.612, 0.615]) * (0.68 + 0.42 * v)[:, None]                 # bright silver: the scan's fish had lain too long and yellowed
        flank = flank * (1 + (0.34 * (one - 0.5) + 0.22 * (n3 - 0.5)) * body)[:, None]        # every scale mirrors another piece of the sea
        flank = flank * mix(np.ones(3), np.array([1.05, 0.98, 0.98]), smooth(0.55, 0.75, n3) * smooth(-0.02, 0.01, z))
        dark = np.array([0.060, 0.118, 0.150]) * (0.55 + 0.75 * v)[:, None] * (1 + 0.45 * (one - 0.5) * body)[:, None]
        sheen = np.exp(-((z - 0.020) / 0.010) ** 2)[:, None] * body[:, None]
        c = mix(flank, dark, back) * (1 + sheen * np.array([-0.05, 0.10, 0.14]))
        c = mix(c, c * mix(np.array([0.80, 0.82, 0.85]), np.array([0.50, 0.52, 0.55]), back), edge * 0.8)
        head = smooth(0.315, 0.345, x)[:, None]
        own = hue(b.L / ref * 0.60, 0.45) * mix(np.array([[1.0, 1.02, 1.04]]), np.array([0.55, 0.72, 0.85]), back)
        c = mix(c, own, np.maximum(head[:, 0], (1 - body) * 0.7))
        rough = 0.25 + 0.10 * n2 + 0.10 * (n1 - 0.5) + 0.12 * edge + 0.10 * (one - 0.5) * body
        height = 0.02 * n2 + body * (0.085 * smooth(0.0, 0.10, e) - 0.05 * e)
    fins = np.zeros(len(x), np.float32)
    silver = smooth(0.10, 0.45, L / ref) * (src != "cod") * smooth(0.36, 0.33, np.abs(x))
    metal = 0.45 * silver * (1 - 0.6 * smooth(0.012, 0.034, z)) if src == "herring_live" else 0.22 * silver            # guanine: the flank mirrors a little
    rgb = srgb(np.clip(c, 0.022, 0.80))
    base = os.path.join(W, name)
    b.write(base, rgb, np.clip(rough, 0.14, 0.75), height, metal=metal)
    join(base + ".npz", [(b.v, b.n, b.uv, b.f, "cod_skin" if src == "cod" else "herring_skin", base)])


for _n in FISH:
    PAINT[_n] = lambda _n=_n: fish_paint(_n)


# ------------------------------------------------------------------------------------------------------------------ dried
def noise3(P, cell, seed, o=3):
    return noise(np.asarray(P, np.float64), cell, seed, o)


def cod_dry_shape(P, length):
    """Stockfish: head off, gutted, hung by the tail for three months. The flesh shrinks on to the backbone, the belly flaps curl in, the skin wrinkles lengthways."""
    x, y, z = P.T
    t = (x / length + 0.5)                                                 # 0 tail .. 1 snout
    k = np.interp(t, [0, 0.10, 0.2, 0.35, 0.55, 0.75], [1.0, 0.62, 0.42, 0.36, 0.40, 0.46])
    mid = slab(x, z, fn=np.mean)
    y2 = y * k
    z2 = mid * 0.5 + (z - mid) * np.interp(t, [0, 0.1, 0.25, 0.5, 0.75], [0.92, 0.72, 0.62, 0.60, 0.66])
    hollow = np.exp(-((z - mid * 1.0) / (0.032 * length)) ** 2)           # the flank falls in between backbone and belly wall
    y2 = y2 * (1 - 0.42 * hollow * smooth(0.12, 0.3, t))
    a = np.arctan2(z2, y2 * 2)
    w = noise3(np.stack([x * 0.10, np.cos(a) * 0.03, np.sin(a) * 0.03], 1), 0.0042, 11) - 0.5
    w2 = noise3(P * [0.5, 1, 1], 0.010, 12) - 0.5
    r = np.sqrt(y2 ** 2 + (z2 - mid * 0.5) ** 2) + 1e-6
    d = (0.0062 * w + 0.0050 * w2) * smooth(0.06, 0.2, t)
    y2, z2 = y2 * (1 + d / r), mid * 0.5 + (z2 - mid * 0.5) * (1 + d / r)
    tw = np.radians(24) * (t - 0.3) + np.radians(9) * np.sin(t * 7)
    y3, z3 = y2 * np.cos(tw) - z2 * np.sin(tw), y2 * np.sin(tw) + z2 * np.cos(tw)
    return np.stack([x, y3 + 0.010 * np.sin(t * 5.2), z3 + 0.008 * np.sin(t * 4 + 1)], 1)


def hang(P, tie):
    """Tail up: the knot (x = tie before) goes to the origin, the body hangs down -Z."""
    return np.stack([P[:, 2], P[:, 1], -(P[:, 0] - tie)], 1)


@reg(PREP, "cod_dried", tris=20000, dirs=6, voxel=0.0016)
def cod_dried_prep():
    s = centred(Scan.load("cod").largest(1), 0.74)
    cutx = 0.74 * (0.5 - 0.245) + 0.10 * s.V[:, 2]
    s.cut(s.V[:, 0] > cutx).largest(1)
    s.Q = s.V.copy()
    s.V = hang(cod_dry_shape(s.V, 0.74), -0.74 * 0.5 + 0.115)
    return s


@reg(PREP, "herring_dried", tris=14000, dirs=6)
def herring_dried_prep():
    s = centred(Scan.load("herring").largest(1), 0.30)
    s.Q = s.V.copy()
    x, y, z = s.V.T
    t = x / 0.30 + 0.5
    k = np.interp(t, [0, 0.15, 0.4, 0.75, 1], [1, 0.62, 0.50, 0.66, 0.85])
    mid = slab(x, z, fn=np.mean)
    d = (noise3(s.V * [0.12, 1, 1], 0.0028, 13) - 0.5) * 0.0016 + (noise3(s.V, 0.007, 14) - 0.5) * 0.0022
    q = np.stack([x, y * k + np.sign(y) * d * smooth(0.02, 0.2, t), mid + (z - mid) * np.interp(t, [0, 0.2, 0.6, 1], [0.95, 0.78, 0.76, 0.92])], 1)
    tw = np.radians(16) * (t - 0.2)
    q[:, 1], q[:, 2] = q[:, 1] * np.cos(tw) - q[:, 2] * np.sin(tw) + 0.006 * np.sin(t * 4), q[:, 1] * np.sin(tw) + q[:, 2] * np.cos(tw)
    s.V = hang(q, -0.15 + 0.045)
    return s


def dried_paint(name, cod):
    b = start(name, [[(0, 0, 10), (0, 0, -60)], [(4, 0, 10), (4, 0, -60)]], size=2048, sharp=0.9)
    P = b.Q
    L = b.L @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    v = np.clip(L / np.percentile(L, 85), 0, 1.3)
    n1, n2, n3 = noise(P, 0.004, 5, 3), noise(P, 0.0009, 6, 2), noise(P, 0.020, 7, 3)
    st = lic(b.P, b.F, 0.0011, 0.020, 9)
    if cod:
        pale, deep = np.array([0.47, 0.345, 0.190]), np.array([0.115, 0.068, 0.034])                      # parchment, and amber where the fat came out
        c = mix(np.broadcast_to(deep, (len(v), 3)).copy(), pale, np.clip(0.15 + 0.75 * v + 0.5 * (n3 - 0.5) + 0.25 * (st - 0.5), 0, 1))
        salt = smooth(0.62, 0.78, n1 + 0.2 * (n2 - 0.5)) * 0.35
        c = mix(c, np.array([0.60, 0.56, 0.47]), salt)
        rough = 0.62 - 0.16 * n3 + 0.12 * n2
    else:
        c = hue(b.L / np.percentile(L, 90) * 0.42, 0.8) * np.array([1.25, 0.82, 0.42])
        c = c * (0.75 + 0.5 * n3)[:, None]
        rough = 0.42 + 0.2 * n1
    c = c * (0.86 + 0.28 * n2)[:, None]
    height = 0.10 * (st - 0.5) + 0.05 * n2
    base = os.path.join(W, name)
    b.write(base, srgb(np.clip(c, 0.022, 0.7)), np.clip(rough, 0.25, 0.9), height)
    join(base + ".npz", [(b.v, b.n, b.uv, b.f, "stockfish" if cod else "herring_skin", base)])


PAINT["cod_dried"] = lambda: dried_paint("cod_dried", True)
PAINT["herring_dried"] = lambda: dried_paint("herring_dried", False)
