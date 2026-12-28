"""What the weather, the sea and the birds do to the rock: colour, roughness and cavity for every texel, from where it is.

Everything is worked out from the real position on the finished surface, so nothing stretches. The fine pattern is always a
photograph (Poly Haven scans); noise only says where."""
import numpy as np
import torch
import torch.nn.functional as F
from scipy import ndimage as ndi

import lib
from geo import DEV, Grid, V, ss

T3 = lambda *a: torch.tensor(a, dtype=torch.float32, device=DEV)
TILE = 2.7          # metres per repeat of the detail set (UV1)


def _gvol(occ, h, lo, sig):
    return Grid(lo, h, torch.tensor(ndi.gaussian_filter(occ, sig / h, truncate=2.5).astype("f4"), device=DEV))


class Climate:
    """Slow volumes: shelter, damp, streaks. Built once per piece from the rock's volume, on a coarse grid."""
    def __init__(self, S, lo, h, turf=None, k=2, birds=.5, seed=0, sea=0., sc=1.):
        occ = (S < 0).astype("f4")
        n = [q // k * k for q in occ.shape]
        o = occ[:n[0], :n[1], :n[2]].reshape(n[0] // k, k, n[1] // k, k, n[2] // k, k).mean((1, 3, 5))
        self.h, self.lo = h * k, [q + h * (k - 1) / 2 for q in lo]
        H = self.h
        self.o1, self.o2, self.o3 = (_gvol(o, H, self.lo, s) for s in (.32 * sc, 1. * sc, 3. * sc))
        self.fine = Grid(lo, h, torch.tensor(ndi.gaussian_filter(occ, 1.3).astype("f4"), device=DEV))
        # roof: rock within 5 m overhead (sheltered from rain, where birds sit and streaks dry)
        m = min(max(1, int(round(5 * sc / H))), o.shape[2] - 3)
        cs = np.cumsum(o[:, :, ::-1], 2)[:, :, ::-1]
        up = np.zeros_like(o)
        up[:, :, :-m - 1] = cs[:, :, 1:-m] - cs[:, :, m + 1:]
        up[:, :, -m - 1:-1] = cs[:, :, -m:]
        self.roof = Grid(self.lo, H, torch.tensor(np.clip(ndi.gaussian_filter(up * H, .6) / 1.2, 0, 1).astype("f4"), device=DEV))
        # what runs down the face: water from turf and ledges, guano from the ledges under roofs
        rng = np.random.default_rng(seed)
        b = o > .5
        ledge = b.copy()
        ledge[:, :, :-1] &= ~b[:, :, 1:]
        ledge[:, :, -1] = False
        z = self.lo[2] + np.arange(o.shape[2]) * H
        spot = ndi.gaussian_filter(rng.normal(size=o.shape[:2] + (o.shape[2] // 4 + 1,)), (3 / H * .5, 3 / H * .5, 1.)) 
        spot = np.repeat((spot - spot.mean()) / spot.std(), 4, 2)[:, :, :o.shape[2]]
        zz = np.clip((z - sea - 5) / 6, 0, 1)
        fine = rng.random(o.shape) ** 2
        gu = ledge * np.clip((spot - .95 + birds) * 1.1, 0, 1) * zz * fine * 1.8
        wa = ledge * np.clip(-spot * .7 + .1, 0, 1) * fine * 1.6
        if turf is not None:
            t = turf[:n[0], :n[1], :n[2]].reshape(n[0] // k, k, n[1] // k, k, n[2] // k, k).mean((1, 3, 5))
            wa = np.maximum(wa, (t > .3) * fine * 1.5)
        near = ndi.maximum_filter(o, 3) > .3
        self.gu, self.wa = (Grid(self.lo, H, torch.tensor(self._run(q, near, H, d).astype("f4"), device=DEV)) for q, d in ((gu, 7.), (wa, 11.)))

    @staticmethod
    def _run(src, near, H, length):
        out = np.zeros_like(src)
        a = np.zeros(src.shape[:2], "f4")
        keep = np.exp(-H / length)
        for z in range(src.shape[2] - 1, -1, -1):
            # cling to the surface: move with it sideways, fade away from it
            a = np.maximum(a, .93 * ndi.maximum_filter(a, (1, 3)) * (~near[:, :, z]) if False else a)
            s = ndi.gaussian_filter(a, .55, truncate=2)
            m = np.maximum(ndi.maximum_filter1d(a, 3, 1) * .9, s * 1.02)
            a = np.maximum(m * keep * np.where(near[:, :, z], 1, .985), src[:, :, z])
            out[:, :, z] = a
        return np.clip(out, 0, 1.3)


def lum(c):
    return c @ T3(.2126, .7152, .0722)


_tl = {}


def tile_ratio(i, n=1024):
    """The scan's luminance over its own slow average: only the fine pattern, no baked-in shade."""
    if i not in _tl:
        c = lib.get(i, n)["c"]
        l = lum(c).cpu().numpy()
        b = ndi.gaussian_filter(l, n / 9, mode="wrap")
        r = np.clip(l / b, .15, 3.5)
        _tl[i] = torch.tensor(r.astype("f4"), device=DEV)
    return _tl[i]


def box3(a, P, n, tile, salt=0, warp=None):
    """Box projection of a scan (one sample per axis), sharp blend."""
    w = n.abs() ** 6
    w = w / w.sum(-1, keepdim=True)
    wb = 0 if warp is None else warp
    u = [torch.stack([P[:, 1], P[:, 2]], -1), torch.stack([P[:, 0], P[:, 2]], -1), torch.stack([P[:, 0], P[:, 1]], -1)]
    r = 0
    for k in range(3):
        s = lib.sample(a, (u[k] + wb) / tile + .37 * k + .211 * salt)
        r = r + (w[:, k, None] if s.ndim == 2 else w[:, k]) * s
    return r


class Look:
    """Palette and amounts for one piece."""
    def __init__(self, **k):
        d = dict(sea=0., splash=4.5, pale=.5, ochre=.35, green=.35, mauve=.5, dark=.35, guano=1., wet=1., red=1., tide=1., sheltered=0., mscale=1.)
        d.update(k)
        self.__dict__.update(d)


def facts(P, clim, look, N):
    """The slowly changing fields, worked out at the vertices (10 cm apart) and interpolated."""
    k_ = look.mscale ** -.6                 # small pieces carry small patterns
    f = lambda p, *a, **k: N.fbm(p * k_, *a, **k)
    return dict(c0=clim.fine(P), c1=clim.o1(P), c2=clim.o2(P), c3=clim.o3(P), roof=clim.roof(P), wa=clim.wa(P), gu=clim.gu(P),
                n1=f(P * T3(.16, .16, .11), 5, 210), n2=f(P * T3(.62, .62, .40), 4, 220), vert=f(P * T3(1.3, 1.3, .10), 3, 240),
                fh=f(P * T3(.21, .21, .3), 4, 250), fb=f(P * T3(.3, .3, .14), 5, 260), fo=f(P * T3(.35, .35, .24), 5, 270),
                w0=N(P * (3 / 8.5 / look.mscale), 502), w1=N(P * (3 / 8.5 / look.mscale), 503))


def paint(P, Nn, uv1, at, rock, clim, look, N):
    """P, Nn: position and smooth normal per texel; uv1: detail coordinates; at: per-vertex things interpolated
    (tuff 0..1, blk block random, turf 0..1, fl flow random). -> linear albedo, roughness, cavity."""
    n = Nn / Nn.norm(dim=-1, keepdim=True).clamp(min=1e-6)
    z = P[:, 2] - look.sea
    # shelter and shape
    c0, c1, c2, c3, roof, n1, n2, vert = (at[k] for k in ("c0", "c1", "c2", "c3", "roof", "n1", "n2", "vert"))
    conc = ((c0 - .5) * 1.4 + (c1 - .5) * 2.0 + .5 * (1 - at['jn'] / .11).clamp(0, 1)).clamp(-1, 1)           # >0 in cracks and corners, <0 on arrises
    hollow = ((c2 - .5) * 2.2 + (c3 - .5) * 1.2).clamp(-1, 1)
    n3 = N.fbm(P * 2.6, 4, 230)
    vert = vert + .3 * N(P * T3(9., 9., .5), 241)                     # runs down the face
    # the photographs
    wb = .035 * 8.5 * torch.stack([at['w0'], at['w1']], -1)
    ma = box3(tile_ratio("marble_cliff_02"), P, n, 8.5 * look.mscale, 2, wb * look.mscale)        # the same place the relief was taken from
    mb = box3(tile_ratio("marble_cliff_05"), P, n, 17. * look.mscale, 1)
    d1 = lib.sample(tile_ratio("rock_face_03"), uv1)
    d2 = lib.sample(tile_ratio("tiger_rock"), uv1 * 1.0)
    d3 = lib.sample(tile_ratio("tiger_rock"), uv1 * .31 + .3)
    det = (d1 ** .75) * (d2 ** .55)
    mac = (ma ** .65) * (mb ** .55) * (d3 ** .3)
    lich = lum(lib.sample(lib.get("lichen_rock")["c"], uv1 * 1.35 + .17))           # pale crusts, real outlines
    patch = lum(box3(lib.get("coast_land_rocks_01")["c"], P, n, 13. * max(look.mscale, .4), 3))
    # fresh to weathered basalt
    fresh = T3(.108, .098, .092)
    grey = T3(.315, .287, .265)
    mauve = T3(.290, .238, .218)
    brown = T3(.225, .163, .115)
    w = (.95 + 1.5 * n1 + .8 * n2 + .55 * (at["blk"] - .5) + .35 * (at["fl"] - .5) - look.dark * .5 - .45 * hollow.clamp(min=0) - .3 * roof + .25 * n[:, 2]).clamp(0, 1)[:, None]
    hue = (.5 + 1.9 * at['fh'] + .6 * (at["blk"] - .5) + (look.mauve - .5)).clamp(0, 1)[:, None]
    br = ss(.05, .5, at['fb'] + .3 * vert)[:, None] * .6
    old = grey * (1 - hue) + mauve * hue
    old = old * (1 - br) + brown * br
    col = fresh * (1 - w) + old * w
    col = col * (mac * det)[:, None]
    # arrises are worn pale, cracks hold dirt and shade
    col = col * (1 - .62 * conc.clamp(min=0))[:, None] * (1 + .42 * (-conc).clamp(0, .8))[:, None]
    rough = .88 - .05 * w[:, 0]
    # red tuff between the flows
    tf = at["tuff"].clamp(0, 1)
    edge = ss(.35, .65, tf + .35 * n3)
    ts = tile_ratio("cliff_side")
    tl = box3(ts, P, n, 3.4, 5) ** .8
    tuff = (T3(.225, .092, .058) * (1 - hue) + T3(.165, .082, .060) * hue) * (tl * d1 ** .5 * (1 + .8 * n2))[:, None].clamp(.2, 2.2)
    k = (edge * look.red)[:, None]
    col = col * (1 - k) + tuff * k
    # rust weeps out of the tuff and stains the flow below
    # pale lichen crusts on open rock, most on the arrises and up-facing blocks, none in the splash
    dry = ss(look.splash * .8, look.splash * 2.2, z + 3 * n1)
    lm = (n2 * 1.5 + n1 * 1.1 + .35 * n[:, 2] - .5 * roof - .8 * hollow.clamp(min=0) - .3 * conc + look.pale - .38)
    a = ss(.0, .5, lm) * ss(.085, .17, lich + .05 * n3 + .05 * (patch - .06) * 8) * dry * (1 - .8 * edge)
    pal = T3(.44, .43, .375) * (.72 + .28 * (lich / .16).clamp(0, 1.6))[:, None]
    col = col * (1 - .80 * a)[:, None] + pal * (.80 * a)[:, None]
    # ochre and orange lichen
    om = at['fo'] * 1.8 + .3 * n[:, 2] - .4 * conc - .3 * roof + look.ochre - .55
    o = ss(.0, .45, om) * ss(.95, 1.45, d2 * .6 + d3 * .3 + d1 * .3 + .35 * n3) * ss(look.splash * .6, look.splash * 1.4, z + 2 * n2)
    och = T3(.42, .235, .055) * (1 - hue) + T3(.36, .265, .10) * hue
    col = col * (1 - .72 * o)[:, None] + och * det.clamp(.5, 1.5)[:, None] * (.72 * o)[:, None]
    # green: algae and moss in the damp, under turf and in seeps
    water = at['wa'] * look.wet
    ws = (water * (.55 + 1.9 * vert.clamp(-.25, .5) + .5 * n3)).clamp(0, 1)
    gm = (hollow.clamp(min=0) * .7 + ws * .9 + .5 * conc.clamp(min=0) + 1.3 * n2 + look.green - .72)
    g = ss(0, .5, gm) * ss(.6, 1.25, d1 * .5 + d2 * .5 + .2 * n3) * ss(1., 5., z + 2 * n1) * (1 - .6 * roof)
    alg = (T3(.115, .130, .045) * (1 - hue) + T3(.150, .135, .050) * hue) * det.clamp(.5, 1.6)[:, None]
    col = col * (1 - .75 * g)[:, None] + alg * (.75 * g)[:, None]
    # dark wet streaks
    wk = ss(.18, .75, ws)
    col = col * (1 - .60 * wk)[:, None]
    rough = rough * (1 - wk) + .38 * wk
    # guano: down from the ledges, chalky, broken by the relief
    gs = at['gu'] * look.guano
    gk = ss(.36, .95, gs * (.62 + 1.7 * vert.clamp(-.3, .5)) * (.45 + .55 * det.clamp(.3, 1.5))) * (1 - .55 * conc.clamp(min=0))
    spl = ss(.35, .9, gs) * ss(1.25, 1.7, d2 + .5 * n3)
    gk = torch.maximum(gk * .85, spl * .8) * ss(3, 9, z)
    col = col * (1 - gk)[:, None] + (T3(.60, .575, .50) * det.clamp(.6, 1.15)[:, None]) * gk[:, None]
    # the sea: black lichen and wet rock, then barnacles, then weed
    zj = z + 1.6 * n1 + .8 * n2
    bl = (1 - ss(look.splash * .62, look.splash * 1.25, zj)) * look.tide
    blk = T3(.034, .033, .032) * det[:, None].clamp(.4, 2.) * (1 + .5 * (-conc).clamp(min=0))[:, None]
    bk = bl * (.93 - .5 * ss(1.2, 1.6, det) * ss(look.splash * .5, look.splash, zj))
    col = col * (1 - bk)[:, None] + blk * bk[:, None]
    rough = rough * (1 - bl) + (.50 + .12 * n3) * bl
    bz = ss(.25, .8, zj) * (1 - ss(1.5, 2.3, zj)) * look.tide
    ba = bz * ss(.0, .5, n2 * 1.6 + .30 - .5 * roof) * ss(.10, .16, lich + .06 * n3)
    col = col * (1 - .8 * ba)[:, None] + T3(.36, .335, .28) * (.7 + .3 * det)[:, None] * (.8 * ba)[:, None]
    rough = rough * (1 - ba) + .8 * ba
    gz = (1 - ss(.7, 1.5, zj)) * look.tide
    wd = gz * ss(-.25, .25, n2 + .12 + .3 * n[:, 2])
    weed = (T3(.060, .048, .016) * (1 - hue) + T3(.052, .068, .018) * hue) * det[:, None].clamp(.4, 1.8)
    col = col * (1 - .9 * wd)[:, None] + weed * (.9 * wd)[:, None]
    rough = rough * (1 - wd) + .33 * wd
    # soil just under turf
    if "soil" in at:
        s = ss(.3, .8, at["soil"] + .3 * n3) * .8
        col = col * (1 - s)[:, None] + T3(.062, .043, .028) * det.clamp(.5, 1.6)[:, None] * s[:, None]
    cav = (1 - 1.15 * (c0 - .5).clamp(min=0) - .8 * (c1 - .5).clamp(min=0) - .5 * (c2 - .5).clamp(min=0)).clamp(.15, 1)
    cav = cav * (.55 + .45 * (d1 * 1.1).clamp(max=1))
    return col.clamp(.012, .72), rough.clamp(.2, .97), cav


def paint_turf(P, Nn, uv1, at, clim, look, N):
    """Sea-cliff turf: fescue and thrift over dark peat; wind-burnt on the tops, rank green where birds manure it."""
    n = Nn / Nn.norm(dim=-1, keepdim=True).clamp(min=1e-6)
    n1, n2, n3 = at['n1'], at['n2'], N.fbm(P * 4., 3, 330)
    g = lib.sample(lib.get("leafy_grass")["c"], uv1 * 1.35)
    gl = lum(g) / .235
    ag = lum(box3(lib.get("aerial_grass_rock")["c"], P, n, 15., 7)) / .125
    green, straw, olive = T3(.082, .118, .026), T3(.235, .185, .075), T3(.105, .108, .030)
    a = ss(-.25, .35, n1 * 1.4 + .5 * n2)[:, None]
    b = ss(.0, .5, n2 * 1.3 + .4 * n1 + .35 * n3)[:, None] * .65
    col = green * a + olive * (1 - a)
    col = col * (1 - b) + straw * b
    col = col * (gl ** .9 * ag.clamp(.4, 1.6) ** .4 * (1 + .5 * n3))[:, None].clamp(.25, 2.2)
    # steep broken edges show peat and roots
    s = ss(.62, .25, n[:, 2] + .25 * n3 + .15 * n2)
    peat = T3(.050, .035, .023) * (lib.sample(tile_ratio("rock_face_03"), uv1 * 1.2) ** 1.2)[:, None]
    col = col * (1 - .9 * s)[:, None] + peat * (.9 * s)[:, None]
    cav = (1 - .7 * s) * (.6 + .4 * gl.clamp(max=1))
    return col.clamp(.012, .5), torch.full_like(n1, .93), cav.clamp(.2, 1)
