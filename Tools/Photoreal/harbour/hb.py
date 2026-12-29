"""Shared parts of the harbour builder (numpy). Stands on ../stone_turf (geometry bag, stones, turf, .glb writer) and ../timber (logs, planks, iron),
so that a jetty, a house wall and a boat rest on the same materials. Adds: laid rope, twine nets, withies, forged iron, hides, scanned props."""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
sys.path.insert(0, HERE)
import tb as B  # noqa: E402
import st  # noqa: E402
import stones as X  # noqa: E402
import turf as T  # noqa: E402
import props as R  # noqa: E402
import tparts as TP  # noqa: E402
from st import Geo, norm, smooth, rotz, frame  # noqa: E402,F401
from sim import Sim, Net  # noqa: E402,F401

_log = B.log


def _uplog(g, a, b, *k, **kw):
    """tb.log and a plumb post: its 'up' may not lie along the log"""
    d = norm(np.asarray(b, float) - np.asarray(a, float))
    if len(k) < 5 and abs(d @ norm(np.asarray(kw.get("up", (0, 0, 1.0)), float))) > .995:
        kw["up"] = (1.0, 0, 0) if abs(d[0]) < .9 else (0, 1.0, 0)
    w = k[0] if k else kw["w"]
    kw.setdefault("deep", min(.030, w * .26)); kw.setdefault("wide", min(.006, w * .06))              # thin poles: cracks in proportion
    return _log(g, a, b, *k, **kw)


B.log = _uplog


def _rope(g, pts, d, mat="HempRope", sides=7, col=None, rng=None, step=None):
    """st.rope with its ends closed, so nobody looks into a hollow line"""
    p = np.asarray(pts, float)
    st.tube(g, mat, p, d / 2, sides, np.array([.8, .78, .74]) if col is None else col, cap=bool(np.linalg.norm(p[0] - p[-1]) > d * .5))


st.rope = _rope
At = R.At
VIL, HUNT = os.path.join(st.PR, "Village"), os.path.join(st.PR, "Hunt")
NZ, NY = st.Noise(5501), st.Noise(6607)
Z3 = np.array([0, 0, 1.0])


def nz(a, b=0.0, c=0.0, o=2):
    """noise at broadcast coordinates"""
    return NZ(np.stack(np.broadcast_arrays(np.asarray(a, float), b, c), -1), 1.0, o)


SP, LB, DW, TAR, EG, IRON, HEMP, TROPE = "SilverPine", "HB_OldLog", "Driftwood", "TarredPine", "HB_LogEnd", "HammeredIron", "HempRope", "TarredRope"
HT, HW, HG = "HB_PlankTar", "HB_PlankWorn", "HB_PlankGrey"
if "HB_PlankWorn" not in st.MAN:                                               # TEMPORARY until the planks are made
    HT, HW, HG = "HB_HullTar", "HB_HullWorn", "HB_HullWorn"
if "HB_OldLog" not in st.MAN:
    LB = B.LB = TP.LB = T.LB = "TB_OldLog"
EGS = ("HB_LogEnd", "HB_LogEndB", "HB_LogEndC")
SMALL_K = {}
_h = os.path.join(st.MATDIR, "MANIFEST_harbour.json")
if os.path.exists(_h):
    st.MAN.update(json.load(open(_h))["sets"])
OWN = dict(EndGrain="HB_LogEndC", ST_GreyFieldstone="HB_GreyStone", ST_Trodden="HB_Trodden", ST_TurfMossy="HB_TurfMossy", ST_TurfCrumb="HB_TurfCrumb", ST_Water="HB_Water")
for _o, _n in OWN.items():
    if _n in st.MAN:
        st.MAN[_o] = st.MAN[_n]
TWO = {k for k, v in st.MAN.items() if v.get("two_sided")}
SMALL = {}                                                          # material -> "_1K" where a piece only shows a little of it


def _mat(name, _old=st._mat):
    if name.startswith("pl_"):
        return _old(name)
    r = SMALL.get(name, st.RES.get(name, "_2K"))
    if not any(os.path.exists(os.path.join(st.MATDIR, name, f"T_{name}_BaseColor{r}{e}")) for e in (".jpg", ".png")):
        r = ""
    return f"../Materials/{name}/", f"T_{name}_BaseColor{r}" + (".png" if st.MAN.get(name, {}).get("masked") else ".jpg"), f"T_{name}_Normal{r}.jpg", f"T_{name}_ORM{r}.jpg", None, name in TWO or name in ("BirchBark", "HeatherThatch")


st._mat = _mat


def tint(rng, lo=.78, hi=1.0, w=.04):
    return B.tint(rng, lo, hi, w)


# ------------------------------------------------------------------------------------------------ twine and rope
def bars(g, mat, A, C, r, sides=3, sag=None, col=1.0, segs=1, seed=0, fall=.8):
    """n straight or slack bits of twine from A to C (n, 3) at once. sag (n,): how far the middle hangs."""
    A, C = np.asarray(A, float), np.asarray(C, float)
    n = len(A)
    if not n:
        return
    d = C - A
    L = np.linalg.norm(d, axis=1)
    t = norm(d)
    up = np.where(np.abs(t[:, 2:]) > .9, [[1.0, 0, 0]], [[0, 0, 1.0]])
    s = norm(np.cross(t, up)); u = np.cross(s, t)
    k = np.linspace(0, 1, segs + 1)
    P = A[:, None] + d[:, None] * k[None, :, None]
    if sag is not None:
        rng = np.random.default_rng(seed)
        w = norm(-Z3 * fall + s * rng.normal(0, .7, (n, 1)) + u * rng.normal(0, max(.8 - fall, 0) + 1e-6, (n, 1)))
        w = w - t * (w * t).sum(1, keepdims=True)
        P = P + (w * np.asarray(sag)[:, None])[:, None] * (4 * k * (1 - k))[None, :, None]
    th = np.arange(sides + 1) / sides * 2 * np.pi
    rr = np.broadcast_to(np.asarray(r, float), (n,))[:, None, None, None]
    off = s[:, None, None] * np.cos(th)[None, None, :, None] + u[:, None, None] * np.sin(th)[None, None, :, None]
    Q = P[:, :, None] + off * rr
    uv = np.stack(np.broadcast_arrays((th / 6.2832)[None, None], (k[None] * L[:, None] / (np.pi * 2 * rr[:, 0, :, 0]) + np.arange(n)[:, None] * .37)[..., None]), -1)
    f = st.grid_tris(segs + 1, sides + 1)
    q0 = Q[0].reshape(-1, 3)
    if (np.cross(q0[f[:, 1]] - q0[f[:, 0]], q0[f[:, 2]] - q0[f[:, 0]]) * np.broadcast_to(off, Q.shape)[0].reshape(-1, 3)[f[:, 0]]).sum() < 0:
        f = f[:, ::-1]
    ix = (f[None] + np.arange(n)[:, None, None] * (segs + 1) * (sides + 1)).reshape(-1, 3)
    c = np.asarray(col, float)
    if c.ndim == 2:
        c = np.repeat(c, (segs + 1) * (sides + 1), 0)
    N = np.broadcast_to(off, Q.shape)
    g.add(mat, Q.reshape(-1, 3), ix, uv.reshape(-1, 2), c, N.reshape(-1, 3))


OCT = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
OCF = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])


def knots(g, mat, P, r, rng, col=1.0):
    P = np.asarray(P, float)
    n = len(P)
    s = r * rng.uniform(.8, 1.25, (n, 1, 1))
    q = OCT[None] * s * rng.uniform(.8, 1.25, (n, 6, 1))
    a = rng.random(n) * 6.28
    c, sn = np.cos(a)[:, None], np.sin(a)[:, None]
    q = np.stack([q[..., 0] * c - q[..., 1] * sn, q[..., 0] * sn + q[..., 1] * c, q[..., 2]], -1)
    ix = (OCF[None] + np.arange(n)[:, None, None] * 6).reshape(-1, 3)
    cc = np.asarray(col, float)
    if cc.ndim == 2:
        cc = np.repeat(cc, 6, 0)
    g.add(mat, (P[:, None] + q).reshape(-1, 3), ix, (np.tile(OCT[:, :2] * .2, (n, 1)) + np.repeat(rng.random((n, 2)), 6, 0)), cc, norm(q).reshape(-1, 3))


def net_mesh(g, net, P, r=.0016, rng=None, mat=TROPE, col=(.95, .9, .85), segs=None, knot=1.9, keep=None, curl=0.0):
    """Draws a simulated net: every bar a bit of twine, slack ones hang; every crossing a knot."""
    E = net.E if keep is None else net.E[keep]
    A, C = P[E[:, 0]], P[E[:, 1]]
    d = np.linalg.norm(A - C, axis=1)
    sl = np.sqrt(np.clip(net.bar ** 2 - d ** 2, 0, None)) * .42
    cn = np.asarray(col) * np.clip(.86 + .22 * NZ(A, 2.2, 3), .5, 1.0)[:, None]
    if curl:
        bars(g, mat, A, C, r, 3, sag=np.maximum(sl * .7, net.bar * curl * np.random.default_rng(5).random(len(A))), col=cn, segs=segs or 3, seed=3, fall=.3)
    j = sl > net.bar * .16
    if curl:
        A, C, cn, sl, j = A[:0], C[:0], cn[:0], sl[:0], j[:0]
    bars(g, mat, A[~j], C[~j], r, 3, col=cn[~j])
    bars(g, mat, A[j], C[j], r, 3, sag=sl[j], col=cn[j], segs=segs or 2, seed=3)
    u = np.unique(E)
    knots(g, mat, P[u], r * knot, rng or np.random.default_rng(1), np.asarray(col) * .85)


def spline(P, ds):
    P = np.asarray(P, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    if len(P) < 3:
        n = max(2, int(d[-1] / ds) + 1)
        k = np.linspace(0, 1, n)[:, None]
        return P[0] * (1 - k) + P[-1] * k
    from scipy.interpolate import CubicSpline
    keep = np.concatenate([[True], np.diff(d) > 1e-9])
    c = CubicSpline(d[keep], P[keep])
    return c(np.linspace(0, d[-1], max(3, int(d[-1] / ds) + 1)))


def laid(g, pts, d, mat=HEMP, rng=None, col=None, sides=15, relief=.24, fuzz=0, ends=True, per=.26, smooth_=True):
    """Three-strand laid rope with the strands as real shape under the texture's strands. fuzz: broken fibres per metre."""
    P = spline(pts, d * per) if smooth_ else np.asarray(pts, float)
    n = len(P)
    dd = np.diff(P, axis=0)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(dd, axis=1))])
    Tn = norm(np.vstack([dd[:1], dd[1:] + dd[:-1], dd[-1:]]))
    a = norm(np.cross(Tn[0], [0, 0, 1.0] if abs(Tn[0, 2]) < .9 else [1.0, 0, 0]))
    A = np.zeros((n, 3)); A[0] = a
    for i in range(1, n):
        a = a - Tn[i] * (a @ Tn[i]); a = a / np.sqrt(a @ a); A[i] = a
    Bn = np.cross(Tn, A)
    u = np.linspace(0, 1, sides + 1)
    v = L / (np.pi * d)
    f = 3 * (u[None] - v[:, None]); f = f - np.floor(f)
    rr = d / 2 * (1 - relief + relief * np.sqrt(np.clip(1 - (2 * f - 1) ** 2, 0, 1)))
    rr = rr * (1 + .05 * NZ(np.stack([L * 2.5 / max(d, .01) * .1, 0 * L, 0 * L], -1), 1.0, 2))[:, None]
    th = u * 2 * np.pi
    Q = P[:, None] + (A[:, None] * np.cos(th)[None, :, None] + Bn[:, None] * np.sin(th)[None, :, None]) * rr[..., None]
    c = np.array([.80, .77, .72]) if col is None else np.asarray(col, float)
    dk = np.clip(.62 + .5 * np.sqrt(np.clip(1 - (2 * f - 1) ** 2, 0, 1)), 0, 1) * np.clip(.92 + .16 * NZ(Q, 6.0, 2), .5, 1.05)
    N = B._weld_normals(Q[:, :-1], False)
    N = np.concatenate([N, N[:, :1]], 1)
    if (N * (Q - P[:, None])).sum() < 0:
        N = -N
    t = st.grid_tris(n, sides + 1)
    V = Q.reshape(-1, 3)
    fn = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]])
    if (fn * N.reshape(-1, 3)[t[:, 0]]).sum() < 0:
        t = t[:, ::-1]
    g.add(mat, V, t, np.stack(np.broadcast_arrays(u[None], v[:, None]), -1).reshape(-1, 2), np.clip(c * dk[..., None], 0, 1).reshape(-1, 3), N.reshape(-1, 3))
    if ends:
        for e, s in ((0, -1), (-1, 1)):
            q = np.vstack([Q[e, :-1], P[e] + Tn[e] * s * d * .12])
            k = np.arange(sides)
            F = np.stack([k, (k + 1) % sides, np.full(sides, sides)], 1)
            if np.cross(q[F[0, 1]] - q[F[0, 0]], q[F[0, 2]] - q[F[0, 0]]) @ Tn[e] * s < 0:
                F = F[:, ::-1]
            g.add(mat, q, F, np.vstack([np.stack([u[:-1], 0 * u[:-1]], 1), [[.5, .1]]]), c * .7, np.repeat((Tn[e] * s)[None], len(q), 0))
    if fuzz and rng is not None:
        m = int(L[-1] * fuzz)
        if m:
            i = rng.integers(1, n - 1, m); a = rng.random(m) * 6.283
            o = A[i] * np.cos(a)[:, None] + Bn[i] * np.sin(a)[:, None]
            p = P[i] + o * d * .45
            q = p + (o * rng.uniform(.3, 1, (m, 1)) + Tn[i] * rng.uniform(-1.5, 1.5, (m, 1)) - Z3 * .3) * d * rng.uniform(.25, .8, (m, 1))
            w = norm(np.cross(q - p, rng.normal(size=(m, 3)))) * .00022
            V = np.stack([p - w, p + w, q], 1).reshape(-1, 3)
            F = np.arange(3 * m).reshape(-1, 3)
            F = np.concatenate([F, F[:, ::-1]])
            g.add(mat, V, F, np.repeat(rng.random((m, 2)), 3, 0), np.clip(c * 1.15, 0, 1), np.repeat(o, 3, 0))
    return P


def frayed(g, p, dirn, d, rng, mat=HEMP, n=26, L=.05, col=(.85, .8, .7)):
    """the untidy tail of a rope"""
    p, dirn = np.asarray(p, float), norm(np.asarray(dirn, float))
    o = rng.normal(size=(n, 3)); o = norm(o - dirn * (o @ dirn)[:, None])
    a = p + o * d * .3 * rng.random((n, 1))
    q = a + (dirn + o * rng.uniform(.1, .7, (n, 1)) - Z3 * .25) * L * rng.uniform(.5, 1.1, (n, 1))
    bars(g, mat, a, q, .0007, 3, col=np.asarray(col) * rng.uniform(.7, 1, (n, 1)), segs=2, sag=np.full(n, .006))


def seizing(g, c, axis, r, w, d, rng, mat=HEMP, col=(.72, .66, .56), sides=6, el=1.0, other=None):
    """Turns of thin line wound tight round a pole: length w along axis. el squashes the ring to an oval (other: its long direction)."""
    M = frame(x=axis, y=other if other is not None else ((0, 0, 1) if abs(norm(np.asarray(axis, float))[2]) < .9 else (1, 0, 0)))
    n = max(1, w / (d * 1.02))
    a = np.linspace(0, 2 * np.pi * n, int(n * 16) + 2)
    j = 1 + .05 * np.sin(a * .21 + rng.random() * 6)
    q = np.stack([(a / a[-1] - .5) * w + d * .15 * np.sin(a * .33), np.cos(a) * (r * el + d * .45) * j, np.sin(a) * (r + d * .45) * j], 1)
    st.rope(g, q @ M.T + np.asarray(c), d, mat, sides, np.asarray(col) * rng.uniform(.85, 1.05))


def lash(g, c, a, b, r, rng, turns=5, d=.012, mat=HEMP, col=(.72, .64, .52), r2=None):
    """Square lashing of two crossing poles: r on pole a, r2 on b. Rope passes over a, under b, tight to both."""
    a, b = norm(np.asarray(a, float)), norm(np.asarray(b, float))
    nn = norm(np.cross(a, b)); b2 = np.cross(nn, a)
    r2 = r2 or r
    c = np.asarray(c, float)
    t = np.linspace(0, 2 * np.pi * turns, 16 * turns)
    lay = (np.floor(t / (2 * np.pi)) - turns / 2 + .5) * d * .95
    for sg in (1, -1):
        u = norm(a * r2 + sg * b2 * r); w = np.cross(nn, u)
        R1, R2 = np.hypot(r, r2) * 1.02 + d * .5, (r + r2) + d * .4
        q = c + np.outer(np.sign(np.cos(t)) * np.abs(np.cos(t)) ** .75, u) * R1 + np.outer(np.sin(t), nn) * R2 + np.outer(lay + .12 * d * np.sin(t * .7), w)
        st.rope(g, q, d, mat, 6, np.asarray(col) * rng.uniform(.85, 1.05))


# ------------------------------------------------------------------------------------------------ sweeps, iron, hides
def sweep(g, mat, C, S, Bn, prof, col=1.0, close=True, caps=True, uoff=(0, 0), nrm_smooth=True, tl=None, capmat=None):
    """Closed profile (m, 2) or (n, m, 2) carried along C (n, 3) with axes S, Bn (n, 3). UV true to size, V along."""
    C, S, Bn = (np.asarray(x, float) for x in (C, S, Bn))
    n = len(C)
    pr = np.broadcast_to(prof, (n,) + np.shape(prof)[-2:])
    P = C[:, None] + S[:, None] * pr[..., :1] + Bn[:, None] * pr[..., 1:]
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    m = P.shape[1]
    w = np.linalg.norm(np.diff(np.concatenate([P, P[:, :1]], 1), axis=1), axis=2)
    per = np.concatenate([np.zeros((n, 1)), np.cumsum(w, 1)], 1).mean(0)
    tl = tl or st.tile(mat)
    cc = np.asarray(col, float)
    CC = np.broadcast_to(cc if cc.ndim == 3 else cc.reshape((1, 1, -1)) if cc.ndim < 2 else cc[:, None], (n, m, 3))
    B.skin(g, mat, P, np.repeat(per[None], n, 0) / tl + uoff[0], np.repeat(L[:, None], m + 1, 1) / tl + uoff[1], CC)
    if caps:
        for e, s in ((0, -1), (-1, 1)):
            q = np.vstack([P[e], P[e].mean(0)])
            k = np.arange(m)
            F = np.stack([k, (k + 1) % m, np.full(m, m)], 1)
            o = norm(C[e] - C[1 if e == 0 else -2])
            if np.cross(q[F[:, 1]] - q[F[:, 0]], q[F[:, 2]] - q[F[:, 0]]).sum(0) @ o < 0:
                F = F[:, ::-1]
            pp = np.vstack([pr[e], pr[e].mean(0)])
            cm = capmat or mat
            uv = (.5 + (pp - pp.mean(0)) / .45 * .9) if cm in EGS + (EG, "EndGrain", "HB_LogCut") else pp / tl + uoff
            g.add(cm, q, F, uv, np.vstack([CC[e], CC[e].mean(0)]) * .85, np.repeat(o[None], m + 1, 0))
    return P


def rrect(w, h, r=.004, k=2, sub=1):
    """rounded rectangle profile, counter-clockwise"""
    r = min(r, w * .45, h * .45)
    out = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for a in np.radians(np.linspace(a0, a0 + 90, k + 1)):
            out.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    p = np.array(out)
    if sub > 1:
        q = np.vstack([p, p[:1]]); o = []
        for a, b in zip(q[:-1], q[1:]):
            m = sub if np.linalg.norm(b - a) > r * 1.5 else 1
            for i in range(m):
                o.append(a + (b - a) * i / m)
        p = np.array(o)
    return p


def bar(g, pts, w, t, rng, up=Z3, mat=IRON, col=.85, wob=.05, taper=None, r=.0025, ds=.02, caps=True):
    """A forged strap or square rod along pts: w across, t thick (along up), hammered uneven."""
    C = spline(pts, ds)
    n = len(C)
    d = np.gradient(C, axis=0); Tn = norm(d)
    up = np.broadcast_to(np.asarray(up, float), (n, 3))
    S = norm(np.cross(Tn, up)); Bn = np.cross(S, Tn)
    pr = np.repeat(rrect(w, t, r)[None], n, 0)
    s = np.arange(n) * ds
    q = np.stack([s, 0 * s + rng.random() * 60, 0 * s], -1)
    k = 1 + wob * NZ(q, 14.0, 2)
    if taper is not None:
        k = k * np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(taper)), taper)
    pr = pr * np.stack([k, 1 + wob * 1.5 * NZ(q + 7, 18.0, 2)], -1)[:, None]
    c = np.array([1, .93, .88]) * col * np.clip(1 + .2 * NZ(C + 3, 9.0, 2), .5, 1.15)[:, None]
    return sweep(g, mat, C, S, Bn, pr, np.clip(c, 0, 1), caps=caps, uoff=rng.random(2))


def rod(g, pts, r, rng, col=.85, sides=8, ds=.02, wob=.07, taper=None, cap=True, mat=IRON):
    C = spline(pts, ds) if ds else np.asarray(pts, float)
    rr = np.full(len(C), r) * (1 + wob * NZ(C + rng.random(3) * 30, 12.0, 2))
    if taper is not None:
        rr = rr * np.interp(np.linspace(0, 1, len(C)), np.linspace(0, 1, len(taper)), taper)
    st.tube(g, mat, C, rr, sides, np.array([1, .93, .88]) * col, cap=cap, tmat=mat, uoff=rng.random())


def ring(g, c, axis, Rr, r, rng, n=26, sides=8, **k):
    M = frame(x=axis, y=(0, 0, 1) if abs(norm(np.asarray(axis, float))[2]) < .9 else (1, 0, 0))
    a = np.linspace(0, 2 * np.pi, n + 1)
    q = np.stack([0 * a, np.cos(a) * Rr, np.sin(a) * Rr], 1) @ M.T + np.asarray(c)
    rod(g, q, r, rng, sides=sides, ds=None, cap=False, **k)


def rivets(g, P, N, r, h, rng, mat=IRON, sides=7, col=.75, square=False):
    """Domed heads (or square roves with a clenched tip) at P (n, 3) looking along N, all at once."""
    P, N = np.asarray(P, float), norm(np.asarray(N, float))
    n = len(P)
    if not n:
        return
    up = np.where(np.abs(N[:, 2:]) > .9, [[1.0, 0, 0]], [[0, 0, 1.0]])
    s = norm(np.cross(up, N)); u = np.cross(N, s)
    a0 = rng.random(n)[:, None] * 6.283
    if square:
        k = 4
        rad, hh = np.array([1.35, 1.25, .42, .36, 0]), np.array([-.4, .35, .42, 1.15, 1.25]) * h
    else:
        k = sides
        rad, hh = np.array([1.0, .92, .55, 0]), np.array([-.3, .45, .9, 1.05]) * h
    a = np.arange(k + 1) / k * 6.2832 + a0
    m = len(rad)
    sc = rng.uniform(.85, 1.15, (n, 1, 1, 1))
    off = s[:, None, None] * np.cos(a)[:, None, :, None] + u[:, None, None] * np.sin(a)[:, None, :, None]
    Q = P[:, None, None] + off * rad[None, :, None, None] * r * sc + N[:, None, None] * hh[None, :, None, None]
    f = st.grid_tris(m, k + 1)
    v0 = Q[0].reshape(-1, 3)
    if (np.cross(v0[f[:, 1]] - v0[f[:, 0]], v0[f[:, 2]] - v0[f[:, 0]]) @ N[0]).sum() < 0:
        f = f[:, ::-1]
    ix = (f[None] + np.arange(n)[:, None, None] * m * (k + 1)).reshape(-1, 3)
    uv = np.repeat(rng.random((n, 2)), m * (k + 1), 0) + np.tile(np.stack(np.broadcast_arrays(np.arange(k + 1)[None] * .004, np.arange(m)[:, None] * .01), -1).reshape(-1, 2), (n, 1))
    nn = norm(off * np.array([1, .8, .5, 0, 0])[:m][None, :, None, None] + N[:, None, None] * np.array([.1, .5, .9, 1, 1])[:m][None, :, None, None])
    c = np.repeat(np.array([1, .88, .8])[None] * col * rng.uniform(.7, 1.1, (n, 1)), m * (k + 1), 0)
    g.add(mat, Q.reshape(-1, 3), ix, uv, np.clip(c, 0, 1), nn.reshape(-1, 3))


def shell(g, mat, P, t, uv, col=1.0, col2=None, mat2=None, edge=None, flip=False):
    """A sheet with thickness: front, back and rim. P (nu, nv, 3); t scalar or (nu, nv). Front is +du x dv (flip turns it)."""
    P = np.asarray(P, float)
    nu, nv = P.shape[:2]
    N = st.vnormals(P.reshape(-1, 3), st.grid_tris(nu, nv)).reshape(nu, nv, 3) * (-1 if flip else 1)
    t = np.broadcast_to(np.asarray(t, float), (nu, nv))[..., None]
    c = np.broadcast_to(np.asarray(col, float), (nu, nv, 3)) if np.ndim(col) != 2 else np.repeat(np.asarray(col, float)[..., None], 3, 2)
    c2 = c * .7 if col2 is None else (np.broadcast_to(np.asarray(col2, float), (nu, nv, 3)))
    F, K = P + N * t / 2, P - N * t / 2
    st.sheet(g, mat, F, uv, c, out=N)
    st.sheet(g, mat2 or mat, K, uv, c2, out=-N)
    ii = np.concatenate([np.arange(nu), np.full(nv - 1, nu - 1), np.arange(nu - 2, -1, -1), np.zeros(nv - 1, int)])
    jj = np.concatenate([np.zeros(nu, int), np.arange(1, nv), np.full(nu - 1, nv - 1), np.arange(nv - 2, -1, -1)])
    E = np.stack([F[ii, jj], K[ii, jj]], 1)
    ev = np.asarray(uv)[ii, jj]
    st.sheet(g, edge or mat, E, np.stack([ev, ev + .01], 1), np.stack([c[ii, jj], c2[ii, jj]], 1) * .8, out=np.repeat((E.mean(1) - P.mean((0, 1)))[:, None], 2, 1))
    return N


def upgrid(P, n, m):
    """smooth resample of a simulated sheet"""
    from scipy.ndimage import zoom
    return np.stack([zoom(P[..., k], (n / P.shape[0], m / P.shape[1]), order=3, grid_mode=False, mode="nearest") for k in range(3)], -1)


# ------------------------------------------------------------------------------------------------ withies and cooperage
def withy(rng, lo=.45, hi=1.0, green=.0):
    return np.array([.86, .66, .46]) * rng.uniform(lo, hi) * (1 + rng.normal(0, .05, 3))


def basket(g, at, rng, rad, H, n=26, r=.0042, pitch=.0088, col=(.40, .95), mat=LB, rim=True, foot=True, open_=None, stake=.0055, over=0.0, lean=None):
    """Woven withies: upright stakes and pairs of weavers going in and out of them, a rolled border. rad(z01) -> radius. open_: (z0, z1) unwoven bands."""
    a = np.arange(n) / n * 2 * np.pi
    zt = np.linspace(0, 1, 14)
    for k in range(n):
        q = np.array([at(np.cos(a[k]) * rad(z), np.sin(a[k]) * rad(z), z * (H + over * .5)) for z in zt])
        st.tube(g, mat, q, stake * rng.uniform(.85, 1.1), 6, withy(rng, *col), cap=True, uoff=rng.random(), tmat=mat)
    rows = int(H / pitch)
    for i in range(rows):
        z = (i + .5) * pitch
        t = z / H
        if open_ and any(u < t < v for u, v in open_):
            continue
        ph = np.linspace(0, 2 * np.pi, n * 4 + 1)
        w = np.cos(ph * n / 2 + (np.pi if i % 2 else 0)) if n % 2 == 0 else np.cos(ph * n / 2)
        rr = rad(t) + w * (stake + r) * .92
        zz = z + .0016 * np.sin(ph * 3 + i) + pitch * .12 * np.sin(ph * 7 + i * 2)
        s = rng.random() * 6.28
        q = np.array([at(np.cos(p + 0) * x, np.sin(p + 0) * x, y) for p, x, y in zip(ph, rr, zz)])
        st.tube(g, mat, q, r * rng.uniform(.85, 1.12) * (1 + .12 * np.sin(ph + s)), 5, withy(rng, *col), cap=False, uoff=rng.random())
    if rim:
        for j in range(3):
            ph = np.linspace(0, 2 * np.pi, n * 5 + 1)
            tw = ph * n / 3 + j * 2.094
            rr = rad(1.0) + np.cos(tw) * r * 1.5
            q = np.array([at(np.cos(p) * x, np.sin(p) * x, H + r + np.sin(w) * r * 1.5) for p, x, w in zip(ph, rr, tw)])
            st.tube(g, mat, q, r * 1.25, 6, withy(rng, *col), cap=False, uoff=rng.random())
    if foot:
        m = 9
        for k in range(m):                                                 # crossed base sticks and a coil woven round them
            p = np.pi * k / m
            st.tube(g, mat, [at(-np.cos(p) * rad(0), -np.sin(p) * rad(0), .006), at(np.cos(p) * rad(0), np.sin(p) * rad(0), .006)], stake * .9, 5, withy(rng, *col), cap=False)
        nn = int(rad(0) / pitch)
        ph = np.linspace(0, 2 * np.pi * nn, nn * 40)
        q = np.array([at(np.cos(p) * p / 6.283 * pitch, np.sin(p) * p / 6.283 * pitch, .006 + .006 * np.sin(p * m)) for p in ph])
        st.tube(g, mat, q, r, 5, withy(rng, *col), cap=False)


def cask(g, at, rng, r=.27, h=.72, belly=.10, staves=15, mat=HW, hoops=(.05, .13, .30, .70, .87, .95), top="head", col=(.45, .8), hoop="withy", t=.018, wet=0.0, liquid=None, handles=False, dirt=1.0):
    """Coopered cask or tub: each stave its own width, tone and warp; hoops of split withy bound at the overlap; heads set in a groove."""
    w = rng.uniform(.8, 1.25, staves)
    ed = np.concatenate([[0], np.cumsum(w)]) / w.sum() * 2 * np.pi
    zs = np.linspace(0, 1, 13)
    prof = lambda z: r * (1 - belly * .55 + belly * np.sin(np.pi * np.clip(z, 0, 1))) if top != "open" or belly > 0 else r * (1 + .0 * z)  # noqa: E731
    if belly < 0:                                                         # a tub widening upward
        prof = lambda z: r * (1 + belly * (1 - z))  # noqa: E731
    W = lambda q: at.o + q @ at.M.T  # noqa: E731
    tl = st.tile(mat)
    for k in range(staves):
        a = np.linspace(ed[k] + .004, ed[k + 1] - .004, 6)
        e = np.array([.0035, .0006, 0, 0, .0006, .0035])
        hh = h * (1 + rng.normal(0, .004)) + (.075 if handles and k in (0, staves // 2) else 0)
        z = zs * hh
        rr = prof(z / h)[:, None] + rng.normal(0, .0015) - e + .0012 * NZ(np.stack(np.broadcast_arrays(a[None] * 6 + k, z[:, None] * 5, 0 * a[None]), -1), 1.0, 2)
        O = np.stack([np.cos(a) * rr, np.sin(a) * rr, np.repeat(z[:, None], 6, 1)], -1)
        I = np.stack([np.cos(a) * (rr - t), np.sin(a) * (rr - t), np.repeat(z[:, None], 6, 1)], -1)
        c = tint(rng, *col)
        o = rng.random(2)
        uv = np.stack(np.broadcast_arrays((a * r)[None] / tl + o[0], z[:, None] / tl + o[1]), -1)
        low = 1 - .42 * dirt * (1 - smooth(z / h, 0, .28))
        rust = 1 - .16 * np.exp(-((z[:, None] / h - np.array(hoops)[None]) / .022) ** 2).max(1)
        C = c * (low * rust)[:, None, None] * np.ones((1, 6, 1))
        st.sheet(g, mat, W(O), uv, C, out=W(O) - W(O * [0, 0, 1]))
        st.sheet(g, mat, W(I), uv, C * (.55 if wet == 0 else .35), out=-(W(O) - W(O * [0, 0, 1])))
        for zi, s in ((0, -1), (-1, 1)):
            st.sheet(g, mat, W(np.stack([O[zi], I[zi]])), np.stack([uv[zi], uv[zi] + .02]), c * .75, out=at.v(0, 0, s))
        for j in (0, -1):
            tg = np.array([-np.sin(a[j]), np.cos(a[j]), 0]) * (-1 if j == 0 else 1)
            st.sheet(g, mat, W(np.stack([O[:, j], I[:, j]], 1)), np.stack([uv[:, j], uv[:, j] + .02], 1), c * .4, out=at.M @ tg)
    for f in hoops:
        R0 = prof(f) + .001
        zc = f * h
        if hoop == "withy":
            a0 = rng.random() * 6.28
            n = 56
            a = np.linspace(0, 2 * np.pi + .5, n) + a0                          # the ends run past each other
            lay = np.linspace(0, .0085, n) + .006
            hb_ = .011 * np.interp(np.linspace(0, 1, n), [0, .05, .95, 1], [.4, 1, 1, .4])
            C_ = np.stack([np.cos(a) * (R0 + lay), np.sin(a) * (R0 + lay), zc + .002 * np.sin(a * 3) + 0 * a], 1)
            S = np.stack([np.cos(a), np.sin(a), 0 * a], 1); Bn = np.repeat([[0, 0, 1.0]], n, 0)
            th = np.linspace(0, 2 * np.pi, 8, endpoint=False)
            pr = np.stack([np.where(np.cos(th) > 0, np.cos(th) * .0075, np.cos(th) * .004)[None] * np.ones((n, 1)), np.sin(th)[None] * hb_[:, None]], -1)
            sweep(g, LB, W(C_), S @ at.M.T, Bn @ at.M.T, pr, withy(rng, .38, .62), uoff=rng.random(2))
            for da in (.10, .24, .40):
                p = np.array([np.cos(a0 + da) * (R0 + .009), np.sin(a0 + da) * (R0 + .009), zc])
                seizing(g, W(p), at.M @ np.array([-np.sin(a0 + da), np.cos(a0 + da), 0]), .0125, .013, .003, rng, el=.85, sides=5, col=(.5, .4, .3), mat=HEMP)
        else:
            a = np.linspace(0, 2 * np.pi, 49)
            C_ = np.stack([np.cos(a) * (R0 + .001), np.sin(a) * (R0 + .001), zc + 0 * a], 1)
            sweep(g, IRON, W(C_), np.stack([np.cos(a), np.sin(a), 0 * a], 1) @ at.M.T, np.repeat([at.v(0, 0, 1)], 49, 0), rrect(.003, .028, .001), .8, caps=False)

    def head(z, out, c):
        Rr = prof(z / h) - t * .7
        n = 5
        e = np.linspace(-Rr, Rr, n + 1) + np.concatenate([[0], rng.normal(0, .015, n - 1), [0]])
        yaw = rng.random() * 3.14
        for i in range(n):
            u = np.linspace(e[i] + .0012, e[i + 1] - .0012, 4)
            v = np.linspace(-1, 1, 9)
            U, V = np.meshgrid(u, v, indexing="ij")
            Y = V * np.sqrt(np.clip(Rr ** 2 - U ** 2, 0, None))
            q = np.stack([U, Y, z + rng.normal(0, .0012) - .0012 * (np.abs(U - u.mean()) / (np.ptp(u) / 2)) ** 4 * out + 0 * U], -1) @ rotz(yaw).T
            c_ = tint(rng, *col) * c
            st.sheet(g, mat, W(q), np.stack([U / tl + rng.random(), Y / tl + rng.random()], -1), c_, out=at.v(0, 0, out))
    if top == "head":
        head(h * .945, 1, .95)
    else:
        head(h * .07, 1, .5)
        if liquid:
            z = h * liquid[1]
            Rr = prof(z / h) - t
            a = np.linspace(0, 2 * np.pi, 40)
            rr = np.array([0, .5, .97, 1.0])
            q = np.stack([np.cos(a)[None] * rr[:, None] * Rr, np.sin(a)[None] * rr[:, None] * Rr, np.full((4, 40), z) + np.array([0, 0, 0, .002])[:, None]], -1)
            st.sheet(g, liquid[0], W(q), q[..., :2], liquid[2] if len(liquid) > 2 else 1.0, out=at.v(0, 0, 1))
    return prof


# ------------------------------------------------------------------------------------------------ scans and other kits' files
def read_glb(path):
    """[(material dict, positions Z up, normals, uv (V up), colour, triangles)], images as raw bytes or uris"""
    f = open(path, "rb").read()
    if path.endswith(".gltf"):
        d = json.loads(f); base = os.path.dirname(path)
        b = open(os.path.join(base, d["buffers"][0]["uri"]), "rb").read()
    else:
        n = struct.unpack("<I", f[12:16])[0]
        d = json.loads(f[20:20 + n]); b = f[28 + n:]

    def acc(i):
        a = d["accessors"][i]; v = d["bufferViews"][a["bufferView"]]
        ty = {5126: "f4", 5125: "u4", 5121: "u1", 5123: "u2"}[a["componentType"]]; k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)[a["type"]]
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        sz = np.dtype(ty).itemsize * k
        sd = v.get("byteStride", sz)
        if sd != sz:
            raw = np.frombuffer(b, "u1", sd * (a["count"] - 1) + sz, o)
            return np.stack([np.frombuffer(raw[j * sd:j * sd + sz].tobytes(), ty) for j in range(a["count"])])
        return np.frombuffer(b, ty, a["count"] * k, o).reshape(-1, k)
    out = []
    zu = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)  # noqa: E731

    def walk(i, M):
        nd = d["nodes"][i]
        L = np.eye(4)
        if "matrix" in nd:
            L = np.array(nd["matrix"], float).reshape(4, 4).T
        else:
            x, y, z, w = nd.get("rotation", (0, 0, 0, 1))
            Rm = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            L[:3, :3] = Rm * np.array(nd.get("scale", (1, 1, 1))); L[:3, 3] = nd.get("translation", (0, 0, 0))
        M = M @ L
        if "mesh" in nd:
            for q in d["meshes"][nd["mesh"]]["primitives"]:
                at = q["attributes"]
                p = acc(at["POSITION"]) @ M[:3, :3].T + M[:3, 3]
                nn = acc(at["NORMAL"]) @ M[:3, :3].T
                uv = acc(at["TEXCOORD_0"]).astype(float) * [1, -1] + [0, 1]
                out.append((nd.get("name", ""), d["materials"][q["material"]], zu(p), norm(zu(nn)), uv, acc(at["COLOR_0"]) if "COLOR_0" in at else None, acc(q["indices"]).reshape(-1, 3).astype(int)))
        for c in nd.get("children", ()):
            walk(c, M)
    for r in d["scenes"][d.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return d, b, out


_S = {}


def scan(name):
    """A scanned Poly Haven prop as a Geo in its own HB_ set (see mats.py props), origin as the scan has it."""
    if name not in _S:
        p = os.path.join(st.PR, "_cache", "polyhaven", "model", name)
        f = [x for x in os.listdir(p) if x.endswith(".gltf")][0]
        g = Geo()
        for nm, m, P, N, uv, c, t in read_glb(os.path.join(p, f))[2]:
            g.add("HB_Scan_" + name, P, t, uv, 1.0, N)
        _S[name] = g
    return _S[name]


def place(g, o, pos, M=np.eye(3), s=1.0, col=None):
    k = o.moved(np.asarray(M) * s, pos)
    if col is not None:
        for m in k.p:
            k.p[m] = [(q[0], q[1], q[2], (q[3] * np.asarray(col)).astype("f4"), q[4], q[5]) for q in k.p[m]]
    g.join(k)


# ------------------------------------------------------------------------------------------------ out
SOCK = os.path.join(HERE, "..", "..", "..", "Data", "Village", "kit_norse_sockets.json")


def write(name, g, folder=VIL):
    for o, n in OWN.items():                                                    # the shared recipes' ground and stone in this domain's own copies
        if o in g.p:
            g.p.setdefault(n, []).extend(g.p.pop(o))
    n = st.write(os.path.join(folder, name + ".glb"), name, g)
    lo, hi = g.bounds()
    print(f"[hb] {name}: {n} tris  {os.path.getsize(os.path.join(folder, name + '.glb')) / 1e6:.1f} MB  {np.round(lo, 2)} {np.round(hi, 2)}  {dict(sorted(g.tris(True).items(), key=lambda q: -q[1]))}", flush=True)
    return n
