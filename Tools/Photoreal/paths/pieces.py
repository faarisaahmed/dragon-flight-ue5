"""The small things on a path, as shared game pieces with LODs (Data/Photoreal/Village/dress_path_<name>[_lod1.._lod3].glb).   python3 pieces.py [names ...]   (numpy, no Blender; about a minute)

Built with the harbour kit's own parts (../harbour/hb.py: ropes, wood, .glb writer), on material sets that are there already; only the turf lip uses a new one for its trampled top (PT_Trample).
Origin on the ground, Z up, +X across the edge towards the bare earth for the lips and along the way for the brushwood. LOD0 to 6 m, LOD1 to 14, LOD2 to 30, LOD3 to 60, then nothing."""
import json
import os
import sys
import time
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harbour"))
import hb as H  # noqa: E402

st, T, X = H.st, H.T, H.X
st.MAN.update({k: v for k, v in json.load(open(os.path.join(HERE, "mats.json"))).items() if k in ("PT_Trample", "PT_Mud", "PT_Earth")})
Q = (1., .42, .16, .05)                                                                     # how much of it each LOD keeps
NZ = st.Noise(9021)


def n_(k, q, least=3):
    return max(least, int(k * q))


def lump(g, mat, c, r, rng, q, col, flat=.6, rough=.35, seed=0):
    """a clod: a crumbled ball, flat below"""
    m = max(5, int(15 * q ** .5)); u, v = np.meshgrid(np.linspace(0, 2 * np.pi, m * 2 + 1), np.linspace(0, np.pi, m), indexing="ij"); d = np.stack([np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v)], -1); k = 1 + rough * NZ(d * 1.3 + seed * 3.1, 1., 3) + .10 * NZ(d * 5 + seed, 1., 2); k[-1] = k[0]; P = d * (k * np.asarray(r))[..., None] if np.ndim(r) == 0 else d * k[..., None] * np.asarray(r); P[..., 2] = np.maximum(P[..., 2] * flat, -.25 * np.max(r)); t = st.tile(mat); uv = np.stack([u * np.max(r) / t + seed * .37, v * np.max(r) / t], -1)
    st.sheet(g, mat, P + np.asarray(c, float), uv, np.clip(col * (.72 + .28 * smooth01(P[..., 2], -.1 * np.max(r), .3 * np.max(r))), 0, 1)[..., None] * np.array([1, .97, .92]), away=np.asarray(c, float))


def cobble(g, mat, c, r, rng, q, col, seed=0):
    """a field stone: a ball cut by a few planes, its edges worn round; five faces of a cube, so that no pole shows"""
    m = max(3, int(13 * q ** .5)); w = np.tan(np.linspace(-1, 1, m) * np.pi / 4); A, B = np.meshgrid(w, w, indexing="ij"); O = np.ones_like(A); n = rng.normal(0, 1, (9, 3)); n[:, 2] = np.abs(n[:, 2]) * .7; n = H.norm(n); h = rng.uniform(.62, .95, 9); n = np.vstack([n, [0, 0, 1]]); h = np.append(h, rng.uniform(.6, .85)); R = st.rotz(rng.uniform(0, 6.28)); t = st.tile(mat); r = np.asarray(r, float)
    for F in ((A, B, O), (O, A, B), (-O, -A, B), (-A, O, B), (A, -O, B)):
        d = H.norm(np.stack(F, -1).reshape(-1, 3)); k = (np.maximum(d @ n.T, 0) / h) ** 9; k = (k.sum(1) + .9 ** 9) ** (-1 / 9) * (1 + .07 * NZ(d * 2.2 + seed * 3.1, 1., 3) + .025 * NZ(d * 8 + seed, 1., 2)); P = (d * k[:, None] * r).reshape(m, m, 3); top = abs(F[2][0, 0] - 1) < 1e-9 and F[2] is O; uv = np.stack([P[..., 0], P[..., 1]] if top else [P[..., 0] + P[..., 1], P[..., 2]], -1) / t + seed * .37; lit = np.clip(col * (.62 + .38 * smooth01(P[..., 2], -.1 * r[2], .55 * r[2])), 0, 1)
        st.sheet(g, mat, P @ R.T + np.asarray(c, float), uv, lit[..., None] * np.array([1, .96, .90]), away=np.asarray(c, float))


def smooth01(x, a, b):
    return st.smooth(x, a, b)


def own(seed, k):
    """each element has its own dice: a coarser LOD leaves things out but moves none"""
    return np.random.default_rng([seed, k])


def grassy(g, rng, p, out, n, L, dead=.55, W=.0034, paint=.9):
    if n > 0:
        i = rng.integers(0, len(p), n); T.fringe(g, rng, p[i], out[i], 1, L, W, dead, paint)


# ------------------------------------------------------------------------------------------------ the turf's edge
def lip(rng, q):
    """half a metre of broken turf edge: an undercut step, black earth full of roots, the sward hanging over it. Its back and its ends dive under the turf, so that no straight end shows. y along the edge, +X to the bare earth"""
    g = H.Geo(); L = .56; nu, nv = n_(40, q ** .5, 7), n_(20, q ** .5, 6); y = np.linspace(-L / 2, L / 2, nu); s = rng.uniform(0, 50); e = .050 * NZ(np.stack([y * 2.4 + s, 0 * y, 0 * y], -1), 1., 3); end = st.smooth(np.abs(y), L / 2, L / 2 - .20); h = (.055 + .022 * NZ(np.stack([y * 1.6 + s, 0 * y + 3, 0 * y], -1), 1., 2)) * end
    v = np.linspace(0, 1, nv); Y, V = np.meshgrid(y, v, indexing="ij"); E, Hh = e[:, None], h[:, None]                            # from 16 cm inside the turf over the rim, back under it, out on to the floor
    top = st.smooth(V, 0, .42); x = np.where(V < .42, (-.075 + .075 * (V / .42)) * (.25 + .75 * end[:, None]), 0) + np.where(V >= .42, -.030 * np.sin(np.pi * np.clip((V - .42) / .36, 0, 1)) + .075 * st.smooth(V, .74, 1.), 0); z = np.where(V < .42, .010 - .050 * (1 - V / .42) ** 1.5 - .006, .004 - Hh * st.smooth(V, .42, .84) * 1.25 - .010 * st.smooth(V, .84, 1.)); r = .010 * NZ(np.stack([Y * 9 + s, V * 5, 0 * Y], -1), 1., 3); P = np.stack([E * (.3 + .7 * top) + x + r, Y, z + r * .5], -1); P[..., 2] -= (1 - end[:, None]) * .045; P[..., 0] -= (1 - end[:, None]) * .05
    k = int(nv * .42) + 1; t = st.tile("PT_Trample"); st.sheet(g, "PT_Trample", P[:, :k], np.stack([P[:, :k, 0] / t + s, Y[:, :k] / t], -1), .95, out=(0, 0, 1)); t = st.tile("ST_TurfCrumb"); c = .62 - .30 * st.smooth(V[:, k - 1:], .45, .70) + .12 * st.smooth(V[:, k - 1:], .8, 1.); st.sheet(g, "ST_TurfCrumb", P[:, k - 1:], np.stack([Y[:, k - 1:] / t + s, V[:, k - 1:] * .16 / t], -1), np.clip(c * (1 + .3 * r[:, k - 1:] / .01 * .5), .1, 1)[..., None] * np.array([1, .95, .88]), out=(1, 0, .2))
    rim = P[:, k - 1]; a = np.stack([np.ones(nu), np.full(nu, 0.)], 1); w = end > .25; rim, a = rim[w], a[w]
    if q > .1:                                                                                  # roots: fine, pale, hanging out of the dark
        m = n_(42, q); i = rng.integers(0, len(rim), m); A = rim[i] + np.stack([-.012 + 0 * i, rng.normal(0, .01, m), -rng.uniform(.006, .045, m)], 1); l = rng.gamma(4, .009, m); B_ = A + np.stack([l * rng.uniform(.2, .9, m), rng.normal(0, .016, m), -l * rng.uniform(.3, 1.1, m)], 1); H.bars(g, "HempRope", A, B_, .00065 / max(q, .3) ** .5, 3, sag=l * .25, col=np.array([.34, .25, .16]) * rng.uniform(.6, 1.3, (m, 1)), segs=2, seed=int(s * 9))
    grassy(g, rng, rim + [0, 0, .004], a, n_(230, q, 16), .085, .50, .0031 / q ** .42, .92); back = P[:, max(k - 5, 1)][w]; grassy(g, rng, back, a * [1, 1] + rng.normal(0, .9, a.shape), n_(60, q, 6), .060, .35, .0032 / q ** .42, .95); return g


def sod(rng, q):
    """broken-off clods of turf that somebody's foot has pushed into the path: earth below, trodden grass above"""
    seed = int(rng.integers(1 << 30)); g = H.Geo()
    for k in range(3):
        rng = own(seed, k)
        a = rng.uniform(0, 6.28); d = 0 if k == 0 else rng.uniform(.10, .20); r = rng.uniform(.060, .095) * (1 if k == 0 else .55); c = np.array([d * np.cos(a), d * np.sin(a), r * .16]); lump(g, "ST_TurfCrumb", c, r * np.array([1.25, .95, .62]), rng, q, .34, .8, .30, int(rng.integers(99)))
        if k < 2:
            m = n_(70 if k == 0 else 26, q, 7); b = rng.uniform(0, 6.28, m); e = r * np.sqrt(rng.random(m)) * .95; p = c + np.stack([e * 1.2 * np.cos(b), e * np.sin(b), r * .45 * (1 - (e / r) ** 2) + .002], 1); grassy(g, rng, p, np.stack([np.cos(b), np.sin(b)], 1), m, .055, .6, .0032 / q ** .42, .85)
    for _ in range(n_(16, q, 2)):
        b, e = rng.uniform(0, 6.28), rng.gamma(3, .055); lump(g, "ST_TurfCrumb", (e * np.cos(b), e * np.sin(b), .002), rng.uniform(.006, .016), rng, .18 * q ** .3, .5, .8, .3, int(rng.integers(99)))
    return g


def stone(rng, q):
    """a few stones of different size, trodden in to their shoulders"""
    seed = int(rng.integers(1 << 30)); g = H.Geo()
    for k in range(n_(7, q ** .4, 3)):
        rng = own(seed, k)
        r = (.055, .038, .030, .022, .018, .014, .012)[k] * rng.uniform(.8, 1.25); a, d = rng.uniform(0, 6.28), 0 if k == 0 else rng.uniform(.08, .26); cobble(g, "HB_GreyStone", (d * np.cos(a), d * np.sin(a), -r * .22), r * np.array([rng.uniform(1.05, 1.6), 1., rng.uniform(.5, .7)]), rng, max(q, .12) * (1.3 if k < 2 else .6), rng.uniform(.42, .74), int(rng.integers(99)))
    return g


# ------------------------------------------------------------------------------------------------ over the worst
def brushwood(rng, q):
    """birch and juniper twigs laid across black mud and trodden in: 1.5 m along the way, 1.1 m wide"""
    seed = int(rng.integers(1 << 30)); g = H.Geo(); m = n_(64, q ** .55, 14)
    for k in range(m):
        rng = own(seed, k)
        x = rng.uniform(-.72, .72); l = rng.uniform(.55, 1.15); y = rng.normal(0, .10); a = rng.normal(0, .20); z = .004 + .030 * rng.random() * (1 - abs(x) * .6); r = rng.uniform(.0035, .0105); t = np.linspace(-.5, .5, 7 if q > .3 else 4)[:, None]; d = np.array([np.sin(a), np.cos(a), 0]); P = np.array([x, y, z]) + d * l * t + np.stack([.030 * np.sin(t[:, 0] * 5 + k), 0 * t[:, 0], -.022 * (2 * np.abs(t[:, 0])) ** 2 + .008 * np.sin(t[:, 0] * 9 + k)], 1); c = np.array([.55, .47, .40]) * rng.uniform(.5, 1.05); st.tube(g, "HB_OldLog", P, r * (1.15 - .7 * (t[:, 0] + .5)), 7 if q > .3 else 4, c, cap=q > .3, seed=k)
        for _ in range(int(rng.integers(1, 4) * (q > .1))):                                       # side twigs
            i = rng.integers(1, len(P) - 1); e = np.array([np.sin(a + rng.choice([-1, 1]) * rng.uniform(.4, .9)), np.cos(a), 0]) * rng.uniform(.08, .24); st.tube(g, "HB_OldLog", np.stack([P[i], P[i] + e * .5 + [0, 0, .006], P[i] + e + [0, 0, -.004]]), np.array([r * .5, r * .35, r * .15]), 4, c, cap=False)
    return g


# ------------------------------------------------------------------------------------------------ what people and beasts leave
def straw(rng, q):
    """wisps of hay and straw dropped on the way from the rack to the byre, half trodden in"""
    g = H.Geo(); m_ = n_(150, q, 14); m = 150; d = rng.normal(0, 1, (m, 2)) * [.17, .10] + np.where(rng.random((m, 1)) < .25, rng.normal(0, .18, (m, 2)), 0); a = rng.normal(.4, .7, m); l = rng.gamma(6, .019, m); p = np.column_stack([d, .0015 + .011 * rng.random(m) ** 2 * np.exp(-(d ** 2).sum(1) / .03)]); e = np.stack([np.cos(a), np.sin(a), rng.normal(0, .05, m)], 1) * l[:, None]
    r, sg, c = rng.uniform(.0011, .0022, m), l * rng.uniform(-.06, .05, m), np.array([.95, .79, .46]) * rng.uniform(.5, 1.05, (m, 1)); H.bars(g, "HB_BoneGrain", (p - e / 2)[:m_], (p + e / 2)[:m_], r[:m_] / q ** .45, 3, sag=sg[:m_], col=c[:m_], segs=2 if q > .3 else 1, seed=3); return g


def peat(rng, q):
    """crumbs and a broken corner of dry peat under the track of the carrier"""
    seed = int(rng.integers(1 << 30)); g = H.Geo()
    for k in range(n_(34, q, 5)):
        rng = own(seed, k)
        b, e = rng.uniform(0, 6.28), rng.gamma(2.2, .07); r = .030 if k == 0 else float(np.clip(rng.gamma(2., .0055), .004, .022)); lump(g, "ST_Peat", (e * np.cos(b), e * np.sin(b) * .7, r * .2), r * np.array([1.3, 1, .8]), rng, (.5 if k < 3 else .16) * q ** .3, rng.uniform(.5, .9), .8, .35, int(rng.integers(99)))
    return g


def droppings(rng, q):
    """sheep: a scatter of black, shining beans"""
    seed = int(rng.integers(1 << 30)); g = H.Geo()
    for k in range(n_(42, q, 7)):
        rng = own(seed, k)
        b, e = rng.uniform(0, 6.28), abs(rng.normal(0, .075)); r = rng.uniform(.0044, .0062) * (1 + .5 * (q < .3)); lump(g, "HB_Muck", (e * np.cos(b) * 1.6, e * np.sin(b), r * .7), r * np.array([1.25, 1, 1]), rng, .16, rng.uniform(.35, .7), 1., .08, k)
    return g


def pat(rng, q):
    """a cow's, some days old: a flat ringed cake"""
    g = H.Geo(); m, n = n_(44, q ** .5, 12), n_(18, q ** .5, 5); u, v = np.meshgrid(np.linspace(0, 2 * np.pi, m + 1), np.linspace(0, 1, n), indexing="ij"); s = rng.uniform(0, 9); k = 1 + .14 * NZ(np.stack([np.cos(u) * 1.4 + s, np.sin(u) * 1.4, 0 * u], -1), 1., 2); k[-1] = k[0]; r = .135 * v * k; z = .030 * np.sqrt(np.clip(1 - v ** 4, 0, 1)) * (1 + .22 * np.cos(v * 19 + 2 * k)) + .004 * NZ(np.stack([r * np.cos(u) * 30, r * np.sin(u) * 30, 0 * u + s], -1), 1., 2) * (1 - v) - .006 * (v > .98); P = np.stack([r * np.cos(u), r * np.sin(u), z], -1); P[-1] = P[0]; t = st.tile("HB_Muck"); st.sheet(g, "HB_Muck", P, P[..., :2] / t, np.clip(.62 + 9 * (z - .02), .3, .95)[..., None] * np.array([1, .93, .78]), out=(0, 0, 1)); return g


def wool(rng, q):
    """a tuft pulled off on a stone: a soft lock, combed one way, its ends curling"""
    g = H.Geo(); m = 520; m_ = n_(m, q, 26); a0 = rng.uniform(0, 6.28); ax, sd = np.array([np.cos(a0), np.sin(a0), 0]), np.array([-np.sin(a0), np.cos(a0), 0]); u, v, w = np.clip(rng.normal(0, .55, m), -1.3, 1.3), rng.normal(0, .6, m), rng.random(m); body = np.sqrt(np.clip(1 - u * u, .02, 1)); p = (.034 * u)[:, None] * ax + (.015 * v * body)[:, None] * sd + np.array([0, 0, 1.]) * (.002 + .011 * w * body * np.exp(-(v * 1.3) ** 2))[:, None]; l = rng.gamma(7, .0040, m) * (1 + 1.1 * (rng.random(m) < .10)); th = rng.normal(0, 1.0, m); ph, tw = rng.uniform(0, 6.28, m), rng.uniform(5., 10., m); c = np.array([1., .97, .90]) * rng.uniform(.86, 1.08, (m, 1)); k = 6 if q > .3 else 4 if q > .1 else 3; t = np.linspace(0, 1, k)
    for i in range(m_):
        d = np.cos(th[i]) * ax + np.sin(th[i]) * sd; e = np.cos(th[i]) * sd - np.sin(th[i]) * ax; P = p[i] + np.outer(t - .5, d) * l[i] + np.outer(.0052 * np.sin(t * tw[i] + ph[i]), e) + np.outer(.0025 * np.cos(t * tw[i] + ph[i]) + .0025, [0, 0, 1.]); P[:, 2] = np.maximum(P[:, 2], .0008); st.tube(g, "HB_WoolMat", P, np.full(k, .00027 / q ** .5), 3, np.clip(c[i], 0, 1), cap=False)
    return g


def shells(rng, q):
    """by the boat sheds: limpets and mussels from the bait bucket, a fish's backbone"""
    seed = int(rng.integers(1 << 30)); g = H.Geo()
    for k in range(n_(15, q ** .6, 4)):
        rng = own(seed, k)
        b, e = rng.uniform(0, 6.28), rng.gamma(2.4, .075); c = np.array([e * np.cos(b), e * np.sin(b), .001]); up = rng.random() < .55; m, n = n_(20, q ** .5, 7), n_(7, q ** .5, 3); u, v = np.meshgrid(np.linspace(0, 2 * np.pi, m + 1), np.linspace(0, 1, n), indexing="ij")
        if k % 5 < 3:                                                                        # limpet: a ribbed cone
            R = rng.uniform(.013, .022); r = R * v * (1 + .05 * np.cos(u * 17)); z = R * .75 * (1 - v ** 1.25); P = np.stack([r * np.cos(u) * 1.15, r * np.sin(u), z if up else R * .75 - z], -1); col = np.array([.80, .74, .62]) * rng.uniform(.62, 1.1); mat = "HB_BoneGrain"
        else:                                                                                # half a mussel
            R = rng.uniform(.020, .030); th = np.clip(v, 0, 1); r = R * th * (1 - .35 * np.cos(u)); z = R * .34 * (1 - th ** 2); P = np.stack([r * np.cos(u) * 1.1, r * np.sin(u) * .62, z if up else R * .34 - z], -1); col = np.array([.17, .18, .25]) if up else np.array([.62, .64, .74]); mat = "HB_RealShell"
        M = st.rotz(rng.uniform(0, 6.28)); P = P @ M.T + c; P[-1] = P[0]; st.sheet(g, mat, P, np.stack([u / 6.28 * .3, v * .2], -1), col, out=(0, 0, 1)); st.sheet(g, mat, P - [0, 0, .0006], np.stack([u / 6.28 * .3, v * .2], -1), np.clip(col * 1.25, 0, 1), out=(0, 0, -1))
    x = np.linspace(0, .19, n_(15, q ** .5, 5)); a = rng.uniform(0, 6.28); d, e = np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0]); C = np.array([.05, -.06, .004]) + x[:, None] * d + (.012 * np.sin(x * 14))[:, None] * e; st.tube(g, "HB_BoneGrain", C, .0034 - .008 * x, 6, np.array([.86, .80, .66]), cap=False)
    for s in (-1, 1):
        l = (.034 * (1 - x / .24))[:, None]; H.bars(g, "HB_BoneGrain", C, C + (s * e + .75 * d) * l, .0009 / q ** .4, 3, sag=l[:, 0] * .15, col=np.array([.88, .83, .70]), segs=2 if q > .3 else 1)
    return g


def scales(rng, q):
    """where fish was scraped: a dusting of scales that glint"""
    g = H.Geo(); m_ = n_(240, q, 18); m = 240; d = rng.normal(0, 1, (m, 2)) * [.15, .11]; r = rng.uniform(.0016, .0034, m) / q ** .4; k = 6; a = np.linspace(0, 2 * np.pi, k, endpoint=False); n = H.norm(np.column_stack([rng.normal(0, .28, (m, 2)), np.ones(m)])); u = H.norm(np.cross(n, [0, 1., 0])); w = np.cross(n, u); P = np.column_stack([d, .0012 + 0 * r])[:, None] + r[:, None, None] * (u[:, None] * np.cos(a)[None, :, None] + w[:, None] * np.sin(a)[None, :, None]); F_ = np.array([(0, i, i + 1) for i in range(1, k - 1)]); g.add("HB_BoneGrain", P.reshape(-1, 3), (F_[None] + np.arange(m_)[:, None, None] * k).reshape(-1, 3), np.tile(np.stack([np.cos(a), np.sin(a)], 1) * .02 + .3, (m, 1)), np.repeat(np.array([.90, .92, .95]) * rng.uniform(.7, 1.05, (m, 1)), k, 0), np.repeat(n, k, 0)); return g


def chips(rng, q):
    """at the chopping block: fresh and grey chips, slivers of bark"""
    seed = int(rng.integers(1 << 30)); g = H.Geo(); m = n_(95, q, 9)
    for k in range(m):
        rng = own(seed, k)
        b, e = rng.uniform(0, 6.28), abs(rng.normal(0, .26)); l, w, t = rng.gamma(5, .0085), rng.uniform(.007, .020), rng.uniform(.0015, .0045); new = rng.random() < .6; a = rng.uniform(0, 6.28); M = st.frame(x=(np.cos(a), np.sin(a), rng.normal(0, .18)), z=(rng.normal(0, .25), rng.normal(0, .25), 1.)); s = np.array([[-1, -1], [1, -.55], [.8, .9], [-.75, .7]]) * [l / 2, w / 2]; top, bot = np.column_stack([s, np.full(4, t) * [1, .3, .4, 1]]), np.column_stack([s, np.zeros(4)]); P = np.concatenate([top, bot]) @ M.T + [e * np.cos(b), e * np.sin(b), .002 + .012 * rng.random() * np.exp(-e * 5)]; f = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)] + [q_ for i in range(4) for q_ in ((i, i + 4, (i + 1) % 4 + 4), (i, (i + 1) % 4 + 4, (i + 1) % 4))]; i = np.array(f).ravel(); V = P[i]; c = (np.array([.95, .82, .62]) if new else np.array([.60, .56, .50])) * rng.uniform(.7, 1.05); mat = "FreshSplitWood" if new else "HB_OldLog"; tl = st.tile(mat); g.add(mat, V, np.arange(len(V)).reshape(-1, 3), np.stack([(V @ M[:, 1]) / tl + k * .13, (V @ M[:, 0]) / tl + k * .31], 1), c)
    return g


def ropeend(rng, q):
    """a lost end of walrus-hide line and hemp, half in the mud"""
    g = H.Geo(); t = np.linspace(0, 1, 9); a = rng.uniform(.6, 1.1); P = np.stack([.42 * t - .2, .07 * np.sin(t * 7 * a) + .03 * np.sin(t * 15), .006 - .012 * np.sin(t * 5 + 1) ** 2], 1); H.laid(g, P, .011, rng=rng, col=np.array([.62, .53, .41]), sides=12 if q > .5 else 7 if q > .2 else 4, fuzz=60 * q, per=.3 / max(q, .12) ** .5); H.frayed(g, P[-1], P[-1] - P[-2], .011, rng, n=n_(24, q, 4), L=.045, col=(.66, .57, .44)); return g


REG = dict(lip="abcd", sod="abc", stone="abc", brushwood="ab", straw="abc", peat="ab", droppings="ab", pat="a", wool="a", shells="ab", scales="a", chips="ab", ropeend="a")
WHAT = {k: globals()[k].__doc__.split("\n")[0] for k in REG}

if __name__ == "__main__":
    rec = os.path.join(HERE, "pieces.json"); J = json.load(open(rec)) if os.path.exists(rec) else {}; H.SMALL.update({m: "_1K" for m in ("HB_OldLog", "HB_Straw", "HB_Muck", "HB_GreyStone", "HB_RealShell", "HB_BoneGrain", "HB_WoolMat", "HempRope", "HB_Rope", "FreshSplitWood", "ST_TurfCrumb", "HB_TurfCrumb", "PT_Trample")})
    for k in [a for a in sys.argv[1:] if a in REG] or REG:
        for v in REG[k]:
            for l, q in enumerate(Q):
                n = f"dress_path_{k}_{v}" + (f"_lod{l}" if l else ""); g = globals()[k](np.random.default_rng(zlib.crc32(f"{k}{v}".encode())), q); tr = H.write(n, g); lo, hi = g.bounds(); J[n + ".glb"] = dict(what=WHAT[k], lod=l, tris=int(tr), bounds_min=[round(float(x), 3) for x in lo], bounds_max=[round(float(x), 3) for x in hi], slots=sorted(st.slot(m) for m in g.p))
    json.dump(J, open(rec, "w"), indent=1)
