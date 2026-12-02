"""
Tileable material tiles for the people pipeline, synthesised with numpy only (no downloads, no bpy).

Every tile is square, wraps seamlessly on both axes and comes as a dict of float32 arrays:
    alb  (N,N,3)  linear-ish albedo variation (multiplied by the garment tint in the shader)
    h    (N,N)    height 0..1 (normal map + cavity)
    rgh  (N,N)    roughness 0..1
    nrm  (N,N,3)  tangent-space normal, OpenGL (+Y) convention, encoded 0..1
    mask (N,N)    optional opacity (mail rings)

Used by build_people.py, which uploads them as Blender images and bakes each character's
outfit atlas through them. Deterministic for a given seed.
"""
import numpy as np


# ---------------------------------------------------------------------------------------------
# noise primitives (all tileable)
# ---------------------------------------------------------------------------------------------
def _norm(a):
    a = a - a.min()
    m = a.max()
    return a / m if m > 0 else a


def fbm(n, beta=2.0, seed=0, aniso=(1.0, 1.0), lo=1.0, hi=None):
    """Spectral 1/f^beta noise; FFT synthesis is periodic, so the tile wraps. aniso=(ay, ax)
    scales the spectrum: a large ax smooths along x, giving streaks that run along u; a large
    ay gives streaks along v."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, n))
    F = np.fft.fft2(w)
    fy = np.fft.fftfreq(n)[:, None] * n * aniso[0]
    fx = np.fft.fftfreq(n)[None, :] * n * aniso[1]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = f ** (-beta / 2.0)
    amp[f < lo] = 0.0
    if hi is not None:
        amp[f > hi] = 0.0
    amp[0, 0] = 0.0
    return _norm(np.real(np.fft.ifft2(F * amp))).astype(np.float32)


def cells(n, cells_per_side, seed=0, jitter=0.9):
    """Tileable Worley noise: returns (F1, F2, cell_id_random) on a jittered grid."""
    rng = np.random.default_rng(seed)
    c = cells_per_side
    # one jittered point per cell: (py, px) in cell units
    py = (np.arange(c)[:, None] + 0.5 + (rng.random((c, c)) - 0.5) * jitter)
    px = (np.arange(c)[None, :] + 0.5 + (rng.random((c, c)) - 0.5) * jitter)
    rid = rng.random((c, c)).astype(np.float32)
    ys = (np.arange(n) + 0.5) / n * c
    xs = (np.arange(n) + 0.5) / n * c
    Y, X = np.meshgrid(ys, xs, indexing="ij")
    ci = np.floor(Y).astype(int)
    cj = np.floor(X).astype(int)
    d1 = np.full((n, n), 9.0, np.float32)
    d2 = np.full((n, n), 9.0, np.float32)
    idv = np.zeros((n, n), np.float32)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            ii = (ci + di) % c
            jj = (cj + dj) % c
            qy = py[ii, jj] + (ci + di - ii)  # unwrap
            qx = px[ii, jj] + (cj + dj - jj)
            d = np.sqrt((Y - qy) ** 2 + (X - qx) ** 2).astype(np.float32)
            closer = d < d1
            d2 = np.where(closer, d1, np.minimum(d2, d))
            idv = np.where(closer, rid[ii, jj], idv)
            d1 = np.where(closer, d, d1)
    return d1, d2, idv


def uv_grid(n):
    v, u = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n, indexing="ij")
    return u.astype(np.float32), v.astype(np.float32)


def normal_from_height(h, strength):
    """Height (0..1 over the tile) to an OpenGL tangent normal. strength ~ height range in pixels."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    # image row 0 is the bottom of a Blender image (pixels are stored bottom-up), so +row = +V
    nx, ny, nz = -dx, -dy, np.ones_like(h)
    L = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / L, ny / L, nz / L], -1) * 0.5 + 0.5


def blur(a, r=1):
    out = a.copy()
    for _ in range(r):
        out = (out + np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) / 5.0
    return out


def _tile(alb, h, rgh, nstr, mask=None):
    rgh = np.broadcast_to(np.asarray(rgh, np.float32), h.shape)
    t = {"alb": np.clip(alb, 0, 1).astype(np.float32), "h": np.clip(h, 0, 1).astype(np.float32),
         "rgh": np.clip(rgh, 0, 1).astype(np.float32),
         "nrm": normal_from_height(h, nstr).astype(np.float32)}
    if mask is not None:
        t["mask"] = np.clip(mask, 0, 1).astype(np.float32)
    return t


def _gray(x):
    return np.repeat(x[..., None], 3, -1)


# ---------------------------------------------------------------------------------------------
# cloth
# ---------------------------------------------------------------------------------------------
def weave(n=1024, threads=48, kind="twill", seed=1, fulled=0.45, slub=0.25):
    """Wadmal (2/2 twill, fulled) or linen (plain). threads = threads per tile side."""
    u, v = uv_grid(n)
    rng = np.random.default_rng(seed)
    T = threads
    i = np.floor(u * T).astype(int)
    j = np.floor(v * T).astype(int)
    fu = u * T - i
    fv = v * T - j
    if kind == "twill":
        warp_top = ((i + j) % 4) < 2
    else:
        warp_top = ((i + j) % 2) == 0
    prof_u = np.sin(np.pi * np.clip((fu - 0.06) / 0.88, 0, 1)) ** 0.7
    prof_v = np.sin(np.pi * np.clip((fv - 0.06) / 0.88, 0, 1)) ** 0.7
    und_u = 0.75 + 0.25 * np.sin(np.pi * fv)  # warp yarn rising over a weft
    und_v = 0.75 + 0.25 * np.sin(np.pi * fu)
    h = np.where(warp_top, prof_u * und_u, prof_v * und_v)
    # per-yarn tone and slubs (thickness wander along the yarn)
    warp_tone = rng.normal(0, 1, T)[i]
    weft_tone = rng.normal(0, 1, T)[j]
    sl = fbm(n, 1.6, seed + 3, aniso=(8.0, 1.0))  # streaks along v (warp direction)
    sl2 = fbm(n, 1.6, seed + 4, aniso=(1.0, 8.0))
    # per-yarn tone kept low: strong yarn-to-yarn steps alias into a plaid check at a few metres
    tone = np.where(warp_top, warp_tone * 0.018 + (sl - 0.5) * slub, weft_tone * 0.018 + (sl2 - 0.5) * slub)
    fuzz = fbm(n, 1.1, seed + 5)
    mat = fbm(n, 2.4, seed + 6)
    h = h * (1 - fulled) + (fuzz * 0.6 + mat * 0.4) * fulled
    alb = 0.78 + tone * 0.9 + (mat - 0.5) * 0.18 + (h - 0.5) * 0.14
    rgh = 0.86 + (fuzz - 0.5) * 0.08
    return _tile(_gray(alb), h, rgh, 3.5)


def quilted(n=1024, seed=2):
    """Quilted wadmal: the twill with stitched channels (one diamond lozenge per tile)."""
    t = weave(n, 48, "twill", seed, fulled=0.55)
    u, v = uv_grid(n)
    a = np.abs(((u + v) * 2.0) % 1.0 - 0.5)
    b = np.abs(((u - v) * 2.0) % 1.0 - 0.5)
    d = np.minimum(a, b)  # 0 on the stitch lines
    puff = np.clip(d / 0.5, 0, 1) ** 0.5
    # low contrast: the channels read in the light as relief, not as a printed (argyle) pattern
    h = t["h"] * 0.55 + puff * 0.45
    alb = t["alb"] * (0.94 + 0.06 * puff[..., None])
    return _tile(alb, h, t["rgh"], 6.0)


def knit(n=1024, cols=24, rows=32, seed=3):
    """Nalbinding / knitted loops: rows of interlocked V loops."""
    u, v = uv_grid(n)
    fu = (u * cols) % 1.0
    fv = (v * rows) % 1.0
    row = np.floor(v * rows)
    shift = (row % 2) * 0.5
    fu2 = (u * cols + shift) % 1.0
    vshape = np.abs(fu2 - 0.5) * 2  # 0 centre
    loop = np.exp(-((fv - (0.3 + 0.5 * (1 - vshape))) ** 2) / 0.02) * (1 - 0.3 * vshape)
    fuzz = fbm(n, 1.2, seed)
    h = np.clip(loop * 0.8 + fuzz * 0.2, 0, 1)
    tone = fbm(n, 2.0, seed + 1)
    alb = 0.75 + (tone - 0.5) * 0.25 + (h - 0.5) * 0.25
    return _tile(_gray(alb), h, 0.9 + (fuzz - 0.5) * 0.06, 5.0)


def felt(n=1024, seed=4):
    f1 = fbm(n, 1.0, seed)
    f2 = fbm(n, 2.2, seed + 1)
    f3 = fbm(n, 2.8, seed + 2)
    h = f1 * 0.35 + f2 * 0.45 + f3 * 0.2
    alb = 0.8 + (f2 - 0.5) * 0.25 + (f1 - 0.5) * 0.1
    return _tile(_gray(alb), h, 0.93 + (f1 - 0.5) * 0.05, 3.0)


def fleece(n=1024, seed=5):
    """Sheepskin, wool side out: curled locks."""
    d1, d2, idv = cells(n, 22, seed)
    warp = fbm(n, 2.0, seed + 1)
    lock = np.clip(1 - d1 * 1.6, 0, 1)
    curl = np.sin((d1 * 10 + warp * 8)) * 0.5 + 0.5
    h = np.clip(lock * 0.6 + curl * 0.25 + fbm(n, 1.2, seed + 2) * 0.15, 0, 1)
    alb = 0.72 + (idv - 0.5) * 0.15 + (h - 0.5) * 0.4
    return _tile(_gray(alb), h, 0.95 - h * 0.05, 9.0)


# ---------------------------------------------------------------------------------------------
# hide and skins
# ---------------------------------------------------------------------------------------------
def walrus_hide(n=1024, seed=6):
    """Boiled walrus hide: deep irregular wrinkles, pebbled grain, worn high points."""
    w = fbm(n, 2.2, seed)
    wr = 1 - np.abs(fbm(n, 2.0, seed + 1, aniso=(1.0, 2.2)) - 0.5) * 2  # ridges ~ creases
    wr2 = 1 - np.abs(fbm(n, 2.3, seed + 2, aniso=(2.0, 1.0)) - 0.5) * 2
    creases = np.clip(np.maximum(wr, wr2) - 0.72, 0, 1) / 0.28
    d1, d2, _ = cells(n, 90, seed + 3)
    pebble = np.clip((d2 - d1) * 2.5, 0, 1)
    h = np.clip(0.55 + (w - 0.5) * 0.5 - creases * 0.5 + pebble * 0.18, 0, 1)
    tone = fbm(n, 1.8, seed + 4)
    alb = 0.75 + (tone - 0.5) * 0.35 + (h - 0.5) * 0.35
    rgh = 0.62 + (tone - 0.5) * 0.2 + creases * 0.15
    return _tile(_gray(alb), h, rgh, 7.0)


def sealskin(n=1024, seed=7):
    """Harbour-seal hide, hair side out. Short coarse hair lying along v (the fur's nap: every
    clump of hair leans the same way, so the normal map carries a sawtooth along v that catches
    light from one side), and the harbour seal's mottle: pale buff-grey ground with irregular
    dark spots and broken rings at two sizes, plus darker blotches where the hide is worn."""
    u, v = uv_grid(n)
    hair = fbm(n, 1.3, seed, aniso=(14.0, 1.0))
    hair2 = fbm(n, 1.6, seed + 1, aniso=(6.0, 1.0))
    wx = fbm(n, 2.4, seed + 5)
    # irregular blotches (thresholded fBm), broken ring outlines (a contour band of another
    # fBm) and fine speckle: no discs, no polka dots
    def sstep(a, b, x):
        t = np.clip((x - a) / (b - a), 0, 1)
        return t * t * (3 - 2 * t)
    f1 = fbm(n, 2.3, seed + 2, lo=5.0)
    blob = sstep(0.6, 0.7, f1)
    f2 = fbm(n, 2.1, seed + 8, lo=6.0)
    ring = np.exp(-((f2 - 0.64) ** 2) / 0.00035) * sstep(0.35, 0.6, wx)
    f3 = fbm(n, 1.6, seed + 9, lo=20.0)
    small = sstep(0.68, 0.76, f3)
    blot = fbm(n, 2.6, seed + 3)
    mott = np.clip(blob * 0.8 + ring * 0.75 + small * 0.5 + np.clip(blot - 0.55, 0, 1) * 0.9, 0, 1)
    # the nap: clumps of hair, each a short ramp along v, offset per column of clumps
    col_off = fbm(n, 1.2, seed + 11, aniso=(40.0, 1.0))
    nap = ((v * 64 + col_off * 9 + hair2 * 0.6) % 1.0)
    h = np.clip(hair * 0.45 + hair2 * 0.2 + nap * 0.35, 0, 1)
    base = 0.92 - mott * 0.62
    alb = np.stack([base * 1.02, base * 1.0, base * 0.94], -1) * (0.92 + (hair - 0.5) * 0.22)[..., None]
    rgh = 0.55 + (hair - 0.5) * 0.2
    return _tile(alb, h, rgh, 4.0)


def leather(n=1024, seed=8):
    d1, d2, _ = cells(n, 140, seed)
    grain = np.clip((d2 - d1) * 3, 0, 1)
    w = fbm(n, 2.2, seed + 1)
    cr = 1 - np.abs(fbm(n, 2.1, seed + 2, aniso=(1.0, 3.0)) - 0.5) * 2
    creases = np.clip(cr - 0.8, 0, 1) / 0.2
    h = np.clip(0.6 + grain * 0.12 + (w - 0.5) * 0.3 - creases * 0.4, 0, 1)
    tone = fbm(n, 1.7, seed + 3)
    alb = 0.78 + (tone - 0.5) * 0.3 + (h - 0.5) * 0.25
    return _tile(_gray(alb), h, 0.5 + (tone - 0.5) * 0.25 + creases * 0.2, 4.0)


# ---------------------------------------------------------------------------------------------
# metal
# ---------------------------------------------------------------------------------------------
def hammered_iron(n=1024, seed=9):
    d1, d2, idv = cells(n, 34, seed)
    dent = -(1 - np.clip(d1 / 0.7, 0, 1)) ** 2
    pits = fbm(n, 1.4, seed + 1)
    big = fbm(n, 2.6, seed + 2)
    h = np.clip(0.6 + dent * 0.25 + (big - 0.5) * 0.2 - (pits > 0.82) * 0.15, 0, 1)
    rust = np.clip((fbm(n, 2.2, seed + 3) - 0.62) * 4, 0, 1) * np.clip(1 - h, 0, 1) * 1.6
    soot = fbm(n, 1.9, seed + 4)
    a = 0.9 + (soot - 0.5) * 0.3
    alb = np.stack([a + rust * 0.9, a + rust * 0.35, a - rust * 0.15], -1)
    rgh = np.clip(0.52 + (soot - 0.5) * 0.3 + rust * 0.3, 0, 1)
    t = _tile(alb, h, rgh, 6.0)
    t["metal"] = np.clip(0.85 - rust * 0.8 - (soot - 0.5) * 0.3, 0, 1).astype(np.float32)
    return t


def mail(n=1024, cols=8, rows=16, seed=10):
    """Riveted 4-in-1 mail: rows of rings, alternate rows offset half a ring; each ring is a
    torus seen tilted (an ellipse). The tile carries an opacity mask for alpha-clipped curtains."""
    u, v = uv_grid(n)
    h = np.zeros((n, n), np.float32)
    mask = np.zeros((n, n), np.float32)
    R = 0.55  # ring radius in cell units (rings overlap their neighbours)
    r = 0.13  # wire half-width
    for row in range(-1, rows + 1):
        for k in range(-1, cols + 1):
            cx = (k + 0.5 + (row % 2) * 0.5) / cols
            cy = (row + 0.5) / rows
            dx = ((u - cx + 0.5) % 1.0 - 0.5) * cols
            dy = ((v - cy + 0.5) % 1.0 - 0.5) * rows
            tilt = 1.45
            rr = np.sqrt(dx * dx + (dy / tilt) ** 2)
            prof = 1 - ((rr - R) / r) ** 2
            on = prof > 0
            # the ring leans: front half higher than back half so overlaps read
            lean = 0.5 + 0.5 * np.clip(dy / (R * tilt), -1, 1) * (1 if row % 2 else -1)
            hh = np.where(on, np.sqrt(np.clip(prof, 0, 1)) * (0.55 + 0.45 * lean), 0)
            h = np.maximum(h, hh)
            mask = np.maximum(mask, on.astype(np.float32))
    soot = fbm(n, 1.8, seed)
    rust = np.clip((fbm(n, 2.0, seed + 1) - 0.65) * 4, 0, 1)
    a = (0.7 + h * 0.35) * (0.9 + (soot - 0.5) * 0.3)
    alb = np.stack([a + rust * 0.6, a + rust * 0.2, a - rust * 0.1], -1) * mask[..., None] + 0.08 * (1 - mask[..., None])
    rgh = np.clip(0.45 + (1 - h) * 0.25 + rust * 0.3 + (1 - mask) * 0.5, 0, 1)
    t = _tile(alb, h, rgh, 10.0, mask=mask)
    t["metal"] = (mask * np.clip(0.9 - rust, 0, 1)).astype(np.float32)
    return t


# ---------------------------------------------------------------------------------------------
# cord, rope, horn, stone
# ---------------------------------------------------------------------------------------------
def cordwrap(n=1024, seed=11, turns=1, strands=3):
    """A cord wound round a sleeve. Tile maps u = one revolution (0..1), v = one turn per tile,
    so frac(v - u) runs continuously round and round. Strands twist inside the cord."""
    u, v = uv_grid(n)
    s = (v * turns - u) % 1.0  # 0..1 across one cord
    prof = np.sin(np.pi * s) ** 0.6
    tw = ((s * strands + v * 6.0 + u * 6.0) % 1.0)
    twist = np.sin(np.pi * tw) ** 0.8
    fib = fbm(n, 1.1, seed, aniso=(1.0, 1.0))
    h = np.clip(prof * (0.75 + 0.25 * twist) + (fib - 0.5) * 0.08, 0, 1)
    scuff = fbm(n, 1.8, seed + 1)
    alb = 0.7 + (h - 0.5) * 0.45 + (scuff - 0.5) * 0.15
    return _tile(_gray(alb), h, 0.8 + (fib - 0.5) * 0.1, 12.0)


def wrapband(n=1024, seed=16):
    """Wool leg-wraps (winingas): a band wound up the calf, each turn overlapping the one below.
    u = one revolution, v = one turn per tile; the twill rides on top."""
    u, v = uv_grid(n)
    s = (v - u) % 1.0  # 0 at the lower edge of a turn, 1 at its upper edge (under the next)
    ramp = np.clip(s / 0.92, 0, 1) ** 0.8
    lip = np.exp(-((s - 0.02) ** 2) / 0.0008) * 0.25  # the rolled lower edge of the band
    tw = weave(n, 64, "twill", seed, fulled=0.5)
    h = np.clip(ramp * 0.6 + lip + tw["h"] * 0.25, 0, 1)
    shade = 0.82 + 0.18 * ramp
    alb = tw["alb"] * shade[..., None]
    return _tile(alb, h, tw["rgh"], 9.0)


def rope(n=512, seed=12, strands=3, twist=3.0):
    """Twisted rope along v (u = round the rope)."""
    u, v = uv_grid(n)
    s = (u * strands + v * twist) % 1.0
    prof = np.sin(np.pi * s) ** 0.7
    fib = fbm(n, 1.0, seed, aniso=(3.0, 1.0))
    h = np.clip(prof * 0.85 + fib * 0.15, 0, 1)
    alb = 0.72 + (h - 0.5) * 0.4 + (fbm(n, 1.8, seed + 1) - 0.5) * 0.15
    return _tile(_gray(alb), h, 0.85, 8.0)


def horn(n=512, seed=13):
    u, v = uv_grid(n)
    bands = fbm(n, 2.0, seed, aniso=(0.08, 1.0))
    streak = fbm(n, 1.5, seed + 1, aniso=(10.0, 1.0))
    t = np.clip(bands * 0.7 + streak * 0.3, 0, 1)
    alb = np.stack([0.85 - t * 0.45, 0.75 - t * 0.48, 0.55 - t * 0.42], -1)
    h = streak * 0.3 + 0.5
    return _tile(alb, h, 0.38 + (streak - 0.5) * 0.1, 2.0)


def soapstone(n=512, seed=14):
    f = fbm(n, 2.2, seed)
    sp = fbm(n, 0.6, seed + 1)
    d1, _, _ = cells(n, 40, seed + 2)
    h = np.clip(0.6 + (f - 0.5) * 0.3 - (d1 < 0.12) * 0.15, 0, 1)
    a = 0.75 + (f - 0.5) * 0.3 - (sp > 0.8) * 0.2
    alb = np.stack([a * 0.97, a * 0.96, a * 0.93], -1)  # grey soapstone (not teal)
    return _tile(alb, h, 0.7 + (f - 0.5) * 0.2, 3.0)


def wood(n=512, seed=15):
    u, v = uv_grid(n)
    w = fbm(n, 2.0, seed, aniso=(1.0, 0.15))
    rings = np.sin((u * 18 + w * 6) * np.pi * 2) * 0.5 + 0.5
    h = 0.5 + (rings - 0.5) * 0.2
    a = 0.7 + (rings - 0.5) * 0.2 + (w - 0.5) * 0.2
    return _tile(np.stack([a, a * 0.8, a * 0.6], -1), h, 0.7, 2.0)


TILES = {
    "twill": lambda: weave(1024, 48, "twill", 1),
    "twill_fine": lambda: weave(1024, 80, "twill", 21, fulled=0.35),
    "linen": lambda: weave(1024, 96, "plain", 22, fulled=0.15, slub=0.35),
    "quilted": lambda: quilted(1024, 2),
    "knit": lambda: knit(1024),
    "felt": lambda: felt(1024),
    "fleece": lambda: fleece(1024),
    "walrus": lambda: walrus_hide(1024),
    "seal": lambda: sealskin(1024),
    "leather": lambda: leather(1024),
    "iron": lambda: hammered_iron(1024),
    "mail": lambda: mail(1024),
    "cordwrap": lambda: cordwrap(1024),
    "wrapband": lambda: wrapband(1024),
    "rope": lambda: rope(512),
    "horn": lambda: horn(512),
    "soapstone": lambda: soapstone(512),
    "wood": lambda: wood(512),
}


def make(name):
    return TILES[name]()


if __name__ == "__main__":
    import sys
    import time
    from PIL import Image
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    for k in TILES:
        t0 = time.time()
        t = make(k)
        alb = (np.clip(t["alb"], 0, 1) * 255).astype(np.uint8)
        nrm = (t["nrm"] * 255).astype(np.uint8)
        Image.fromarray(np.concatenate([alb, nrm], 1)).save(f"{out}/tile_{k}.png")
        print(k, f"{time.time() - t0:.2f}s")
