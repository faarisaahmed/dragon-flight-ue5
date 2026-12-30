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
import bind as BD  # noqa: E402
sys.path.append(os.path.join(os.path.dirname(HERE), "stone_turf", "r2"))                      # only for the two modules both kits share
import codfish as CF  # noqa: E402
import peats as PT  # noqa: E402

CF.use(st); PT.use(st)

_log = B.log


def _uplog(g, a, b, *k, **kw):
    """tb.log and a plumb post: its 'up' may not lie along the log"""
    d = norm(np.asarray(b, float) - np.asarray(a, float))
    if len(k) >= 5 and abs(d @ norm(np.asarray(k[4], float))) > .98:              # tb.beam hands 'up' on by place: a plumb post made with the default had no section and vanished
        k = k[:4] + ((1.0, 0, 0) if abs(d[0]) < .9 else (0, 1.0, 0),) + k[5:]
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
EGS = ("HB_LogEnd", "HB_LogEndB", "HB_LogEndC")
SMALL_K = {}
_h = os.path.join(st.MATDIR, "MANIFEST_harbour.json")
if os.path.exists(_h):
    st.MAN.update(json.load(open(_h))["sets"])
OWN = dict(EndGrain="HB_LogEndC", ST_GreyFieldstone="HB_GreyStone", ST_Trodden="HB_Trodden", ST_TurfMossy="HB_TurfMossy", ST_TurfCrumb="HB_TurfCrumb", ST_Water="HB_Water", HempRope="HB_Rope", TarredRope="HB_RopeTar", HB_Tar="HB_TarPool")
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


KV = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]] + [[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float); KV = KV / np.linalg.norm(KV, axis=1)[:, None]
KF = np.array([[a_, *e_] for a_ in range(6) for c_ in [[i for i in range(6, 14) if KV[i] @ KV[a_] > .5]] for e_ in [(p_, q_) for n_, p_ in enumerate(c_) for q_ in c_[n_ + 1:] if (KV[p_] @ KV[q_]) > .2]])
KF = np.where((np.einsum("ij,ij->i", np.cross(KV[KF[:, 1]] - KV[KF[:, 0]], KV[KF[:, 2]] - KV[KF[:, 0]]), KV[KF].mean(1)) < 0)[:, None], KF[:, ::-1], KF)


def soft_knots(g, mat, P, A, B_, r, rng, col):
    """a sheet bend seen from arm's length: a rounded lump of three crossing turns, longer than thick, lying in the net (A: along the mesh, B_: across it)"""
    n = len(P); A = norm(A + 1e-9); N = np.cross(A, B_); bad = np.linalg.norm(N, axis=1) < 1e-6; N[bad] = [.3, .5, .8]; N = norm(N); B_ = np.cross(N, A); s = r * rng.uniform(.85, 1.2, (n, 1, 1))
    KV, KF = (globals()["KV"], globals()["KF"]) if n < 6000 else (OCT, OCF); k = len(KV)
    q = KV[None] * s * [1.25, 1.0, .72] * rng.uniform(.88, 1.14, (n, k, 1)); V = P[:, None] + np.einsum("nki,nij->nkj", q, np.stack([A, B_, N], 1)); nn = np.einsum("ki,nij->nkj", KV, np.stack([A, B_, N], 1))
    uv = (KV[:, :2] * .16)[None] + rng.random((n, 1, 2)); c = np.asarray(col, float); c = np.broadcast_to(c, (n, 3))[:, None] * rng.uniform(.80, 1.08, (n, k, 1))
    g.add(mat, V.reshape(-1, 3), (KF[None] + np.arange(n)[:, None, None] * k).reshape(-1, 3), uv.reshape(-1, 2), np.clip(c, 0, 1).reshape(-1, 3), nn.reshape(-1, 3))


def net_mesh(g, net, P, r=.0016, rng=None, mat=TROPE, col=(.95, .9, .85), segs=None, knot=1.9, keep=None, curl=0.0):
    """Draws a simulated net. Twine has no elbows: every bar leaves its knot in the direction the twine came in by, sags by what it has to spare and is never quite straight."""
    A_, C_ = net.E[:, 0], net.E[:, 1]; own = np.random.default_rng(len(P))
    d = P[C_] - P[A_]; L = np.linalg.norm(d, axis=1); t = d / np.maximum(L, 1e-9)[:, None]
    S = np.zeros((len(P), 3)); k = np.zeros(len(P))
    np.add.at(S, A_, t); np.add.at(S, C_, -t); np.add.at(k, A_, 1); np.add.at(k, C_, 1)
    w = np.where(k >= 3, .42, .16)[:, None]
    ta, tc = norm(t + w[A_] * (t - S[A_])), norm(-t + w[C_] * (-t - S[C_]))
    sl = np.sqrt(np.clip(net.bar ** 2 - L ** 2, 0, None)) * .42 + net.bar * (.012 + curl * .8) * own.random(len(L))
    E = np.ones(len(L), bool) if keep is None else np.asarray(keep, bool)
    bent = np.arccos(np.clip(np.minimum((ta * t).sum(1), -(tc * t).sum(1)), -1, 1)) * L / 4 + sl
    cn = np.asarray(col) * (np.clip(.86 + .22 * NZ(P[A_], 2.2, 3), .5, 1.0) * own.uniform(.84, 1.12, len(L)))[:, None]
    side = norm(-Z3 * .8 + own.normal(0, .55, (len(L), 3))); side = side - t * (side * t).sum(1, keepdims=True)
    for lo, hi, n in ((-1, r * .8, 1), (r * .8, r * 2.5, 2), (r * 2.5, r * 6, 3), (r * 6, 9, 5)) if len(L) < 4000 and segs != 1 else ((-1, r * 2.2, 1), (r * 2.2, r * 9, 2), (r * 9, 9, 3)) if segs != 1 else ((-1, r * 6, 1), (r * 6, 9, 2)):
        j = E & (bent > lo) & (bent <= hi)
        if j.any():
            u = np.linspace(0, 1, n + 1)[None, :, None]; m = (np.maximum(L, net.bar * .5) * 1.0)[j, None, None]
            Q = (2 * u ** 3 - 3 * u ** 2 + 1) * P[A_[j]][:, None] + (u ** 3 - 2 * u ** 2 + u) * m * ta[j][:, None] + (3 * u ** 2 - 2 * u ** 3) * P[C_[j]][:, None] - (u ** 3 - u ** 2) * m * tc[j][:, None] + side[j][:, None] * sl[j, None, None] * 4 * u * (1 - u)
            strands(g, mat, Q, r, 3, np.clip(cn[j], 0, 1))
    u = np.unique(net.E[E]); up = np.zeros((len(P), 3)); np.add.at(up, A_, t * np.sign(t[:, 2:] + 1e-9)); np.add.at(up, C_, t * np.sign(t[:, 2:] + 1e-9)); ac = np.zeros((len(P), 3)); np.add.at(ac, A_, np.cross(t, own.normal(size=3))); ac = np.where(np.linalg.norm(np.cross(up, t[0]), axis=1)[:, None] > 1e-6, np.cross(up, np.cross(up, ac) + 1e-6), ac)
    soft_knots(g, mat, P[u], up[u], ac[u], r * knot, own, np.asarray(col) * .82)
    if rng is not None:                                                         # the stream runs on as it did with the old knots
        n_ = len(u); rng.uniform(.8, 1.25, (n_, 1, 1)); rng.uniform(.8, 1.25, (n_, 6, 1)); rng.random(n_); rng.random((n_, 2))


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


COARSE = 1.0                                                                    # a ship has a kilometre of rope: knarr() sets this to 2


def laid(g, pts, d, mat=HEMP, rng=None, col=None, sides=15, relief=.24, fuzz=0, ends=True, per=.26, smooth_=True):
    """Three-strand laid rope with the strands as real shape under the texture's strands. fuzz: broken fibres per metre."""
    if COARSE > 1:
        per, sides, fuzz = max(per, .26) * COARSE, max(6, int(sides / COARSE ** .8)), fuzz / COARSE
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
        m = int(L[-1] * fuzz * 2.4)
        if m:
            i = rng.integers(1, n - 1, m); a = rng.random(m) * 6.283
            o = A[i] * np.cos(a)[:, None] + Bn[i] * np.sin(a)[:, None]; l = np.clip(d * rng.uniform(.25, .75, (m, 1)), .0025, .009) * rng.uniform(.6, 1.3, (m, 1))
            p = P[i] + o * d * .44; t_ = norm(Tn[i] * rng.choice([-1, 1], (m, 1)) * rng.uniform(.3, 1.6, (m, 1)) + o + np.cross(Tn[i], o) * rng.normal(0, .7, (m, 1)))
            q = p + t_ * l * .55; e = q + norm(t_ + rng.normal(0, .5, (m, 3)) - Z3 * .3) * l * .6
            w = norm(np.cross(t_, rng.normal(size=(m, 3)))) * (.00012 + .010 * d)
            V = np.stack([p - w, p + w, q - w * .8, q + w * .8, e], 1).reshape(-1, 3)
            F = (np.array([[0, 1, 3], [0, 3, 2], [2, 3, 4]])[None] + np.arange(m)[:, None, None] * 5).reshape(-1, 3)
            g.add(mat, V, F, np.repeat(rng.random((m, 2)), 5, 0), np.clip(c * 1.25, 0, 1), np.repeat(o, 5, 0))
    return P


def lay(g, a, b, w, h, rng, mat, dirn, out=.22, on=None, **k):
    """A rail that rests on what is already there: started 'out' away against dirn and pushed along it until it touches (bind.rail). -> its two ends and a function x01 -> point"""
    a, b, d = np.asarray(a, float), np.asarray(b, float), norm(np.asarray(dirn, float)); p, q, xs, gap = BD.rail(on or g, a - d * out, b - d * out, d, min(w, h) / 2, reach=out + .30, full=True); k.setdefault("bow", 0); k["taper"] = min(k.get("taper", .06), .08)
    e = Geo(); B.log(e, p, q, w, h, rng, mat, **k); ax, L = norm(q - p), np.linalg.norm(q - p); f = lambda x: 0 * np.asarray(x)  # noqa: E731
    if len(xs) and np.max(gap) > .003:                                                          # a long pole gives: drawn in to every post it is tied to
        from scipy.interpolate import PchipInterpolator
        c = PchipInterpolator(np.r_[-.3, xs, L + .3], np.r_[gap[0], gap, gap[-1]]); f = lambda x: c(np.clip(x, -.3, L + .3))  # noqa: E731
        for ps in e.p.values():
            for i, v in enumerate(ps):
                P = v[0].astype(float); ps[i] = ((P + d * f((P - p) @ ax)[:, None]).astype("f4"),) + tuple(v[1:])
    g.join(e)

    def at_(y, i=1):
        x = p + (q - p) * ((y - p[i]) / (q[i] - p[i])); return x + d * float(f((x - p) @ ax))
    return p, q, at_


def rest(g, fn, bite=.003, cell=.012, most=.15, low=.06):
    """fn(k) builds something in its place; it is then let down (or lifted) until it lies on what is under it"""
    from scipy.spatial import cKDTree
    k = Geo(); fn(k); P = np.concatenate([np.asarray(v[0], float) for ps in k.p.values() for v in ps]); P = P[P[:, 2] < P[:, 2].min() + low]; lo, hi = P.min(0) - .05, P.max(0) + .05; Q = []
    for ps in g.p.values():
        for v in ps:
            V, T = np.asarray(v[0], float), v[4]; t = V[T]; m = ((t.max(1) > lo) & (t.min(1) < hi + [0, 0, 0]))[:, :2].all(1) & (t.min(1)[:, 2] < hi[2]) & (t.max(1)[:, 2] > lo[2] - most)
            t = t[m]
            if len(t):
                n = int(np.clip(np.ceil(np.sqrt(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).max()) / cell), 1, 14)); w = np.array([(i / n, j / n, 1 - (i + j) / n) for i in range(n + 1) for j in range(n + 1 - i)]); Q.append(np.einsum("wk,tkc->twc", w, t).reshape(-1, 3))
    if not Q:
        g.join(k); return 0.0
    Q = np.concatenate(Q); d, i = cKDTree(Q[:, :2]).query(P[:, :2], k=8, distance_upper_bound=cell); ok = np.isfinite(d); z = np.where(ok, np.append(Q[:, 2], 0)[i], -9); lw = P[:, 2:]; under = np.where(ok & (z < lw + .05), z, -9).max(1); gap = (P[:, 2] - under)[under > -8]
    dz = -float(np.clip(gap.min() + bite, -.05, most)) if len(gap) else 0.0; g.join(k.moved(np.eye(3), (0, 0, dz))); return dz


def touch(g, p, q, ax, lo=.5, hi=.96, r=.04):
    """the point of the pole p-q that lies closest to the wood running along ax: where the two are tied"""
    best = None
    for t in np.linspace(lo, hi, 24):
        c = p + (q - p) * t; f = BD.pole(g, c, norm(np.asarray(ax, float)), .22, r=r)
        if f is not None:
            d = np.linalg.norm(f[2] - c, axis=1); i = d.argmin()
            if best is None or d[i] < best[0]:
                best = (d[i], c + (f[2][i] - c) * .5)
    return (p + q) / 2 if best is None else best[1]


def frayed(g, p, dirn, d, rng, mat=HEMP, n=26, L=.05, col=(.85, .8, .7)):
    """the untidy tail of a rope"""
    p, dirn = np.asarray(p, float), norm(np.asarray(dirn, float))
    o = rng.normal(size=(n, 3)); o = norm(o - dirn * (o @ dirn)[:, None])
    a = p + o * d * .3 * rng.random((n, 1))
    q = a + (dirn + o * rng.uniform(.1, .7, (n, 1)) - Z3 * .25) * L * rng.uniform(.5, 1.1, (n, 1))
    bars(g, mat, a, q, .0007, 3, col=np.asarray(col) * rng.uniform(.7, 1, (n, 1)), segs=2, sag=np.full(n, .006))


def tails(g, p, out, axis, d, rng, mat=HEMP, col=(.72, .64, .52), L=.09, knot=True):
    """the hitch that ends a lashing and its two loose ends, hanging and frayed"""
    p, out, axis = np.asarray(p, float), norm(np.asarray(out, float)), norm(np.asarray(axis, float)); s = norm(np.cross(axis, out))
    if knot:
        a = np.linspace(0, 2 * np.pi * 1.6, 22); laid(g, p + out * d * .55 + np.outer(np.cos(a), s) * d * .95 + np.outer(np.sin(a), axis) * d * .75 + np.outer(np.sin(a * .5) * .55, out) * d, d * .95, mat, rng, col, sides=8, per=.5, smooth_=False)
    for k in (-1, 1):
        l = L * rng.uniform(.6, 1.25); w = s * k * rng.uniform(.35, 1.0) + axis * rng.normal(0, .5); w = norm(w - out * (w @ out)); dn = -Z3 if abs(out[2]) < .8 else w * .6 + out * -.2
        q = [p + out * d * .5, p + out * d * 1.25 + w * d * 1.4, p + out * d * 1.5 + w * l * .35 + dn * l * .20, p + out * d * (1.0 + rng.random()) + w * l * .45 + dn * l * .65, p + out * d * 1.1 + w * l * .42 + dn * l]
        q = spline(q, d * .8); laid(g, q, d * .9, mat, rng, col, sides=7, per=.7, smooth_=False); frayed(g, q[-1], q[-1] - q[-3], d, rng, mat, n=14, L=d * 2.6, col=np.asarray(col) * 1.1 if np.ndim(col) else (col,) * 3)


def seizing(g, c, axis, r, w, d, rng, mat=HEMP, col=(.72, .66, .56), sides=6, el=1.0, other=None, tail=None):
    """Turns of thin line wound tight round whatever wood lies there (bind.py); r, el only stand in where nothing solid is found."""
    c, axis = np.asarray(c, float), norm(np.asarray(axis, float)); col = np.broadcast_to(np.asarray(col, float), (3,)) if np.ndim(col) < 1 else np.asarray(col, float)
    M = frame(x=axis, y=other if other is not None else ((0, 0, 1) if abs(axis[2]) < .9 else (1, 0, 0)))
    n = max(1, w / (d * 1.02)); m = int(np.ceil(n)) + 1; k_ = 26; rm = r * max(el, 1); reach = rm * 2.3 + .02; Ls, nf = [], 0
    ps = [(q, f) for _, q, f in BD.wood(g, c, reach + w) if abs(f[3] @ axis) > .80 and f[4] < .6]
    for x in np.linspace(-.5, .5, m) * w:
        o = c + axis * x; h = [BD.cut(q, o, axis, reach) for q, f in ps]; h = [v for v in h if len(v) > 4 and np.linalg.norm(v.mean(0) - o) < rm * 1.9]; l = None
        if h:
            l = BD.loop((np.concatenate(h) - o) @ M[:, 1:], d * .47, k_); R_ = np.linalg.norm(l - l.mean(0), axis=1).mean()
            if not .45 * r < R_ < 2.0 * rm + d:
                l = None
        nf += l is None; Ls.append(l)
    a = np.linspace(0, 2 * np.pi, k_, endpoint=False); fb = np.stack([np.cos(a) * (r * el + d * .47), np.sin(a) * (r + d * .47)], 1)
    ok = [l for l in Ls if l is not None]
    if nf and not ok and ps:
        BD.LOG.append(f"seizing at {np.round(c, 2)}: no section found, used r {r}")
    for i, l in enumerate(Ls):
        if l is None:                                                             # past the end of the pole: go on as the nearest turn does
            j = [j for j in range(m) if Ls[j] is not None and Ls[j] is not fb]; Ls[i] = Ls[min(j, key=lambda q: abs(q - i))] if j else fb
    L_ = np.stack([c + axis * (x + d * .12 * np.sin(np.arange(k_) * .7 + i * 1.7))[:, None] + l @ M[:, 1:].T for i, (x, l) in enumerate(zip(np.linspace(-.5, .5, m) * w, Ls))])
    q = BD.wind(L_, m)[: int(n * k_) + 1]
    if d >= .0055:
        laid(g, spline(q, d * .75), d, mat, rng, col * rng.uniform(.85, 1.05), sides=8, per=.75, smooth_=False, fuzz=40)
        if tail or (tail is None and d >= .008):
            i = -3; tails(g, q[i], q[i] - L_[-1].mean(0), axis, d, rng, mat, col, L=min(.09, d * 8), knot=False)
    else:
        _rope(g, q, d, mat, sides, col * rng.uniform(.85, 1.05))


def lash(g, c, a, b, r, rng, turns=5, d=.012, mat=HEMP, col=(.72, .64, .52), r2=None, tail=True):
    """Two crossing poles tied together: turns across both diagonals, each drawn tight round the real sections of the two poles, two frapping turns between them, a hitch, two ends.
    a, b: which way the poles run (the parts themselves are looked up in g near c)."""
    a, b, c = norm(np.asarray(a, float)), norm(np.asarray(b, float)), np.asarray(c, float); r2 = r2 or r; reach = (r + r2) * 1.5 + .03; col = np.asarray(col, float)
    A = BD.pole(g, c, a, reach, r=r); B_ = BD.pole(g, c, b, reach, taken=A[0] if A else None, r=r2)
    if A is None or B_ is None:
        BD.LOG.append(f"lash at {np.round(c, 2)}: {'a' if A is None else 'b'} not found"); print("[bind]", BD.LOG[-1], flush=True); return
    (qa, fa, sa), (qb, fb, sb) = A, B_; a, b = fa[3] * np.sign(fa[3] @ a), fb[3] * np.sign(fb[3] @ b); pa, pb = sa.mean(0), sb.mean(0)
    if a @ b < 0:
        b = -b
    nn = norm(np.cross(a, b)); k = a @ b; w0 = pa - pb; den = max(1 - k * k, 1e-3); ta, tb = (k * (w0 @ b) - w0 @ a) / den, (w0 @ b - k * (w0 @ a)) / den; lim = 1.2 * (r + r2); ta, tb = np.clip(ta, -lim, lim), np.clip(tb, -lim, lim)
    ta, tb = (np.clip(t, *sorted(np.array(BD.span(q, f, p)) * np.sign(f[3] @ v))) for t, q, f, p, v in ((ta, qa, fa, pa, a), (tb, qb, fb, pb, b))); ca, cb = pa + a * ta, pb + b * tb
    if (ca - cb) @ nn < 0:
        nn = -nn
    c = (ca + cb) / 2
    ha, hb_ = BD.cut(qa, ca, a, reach) @ nn, BD.cut(qb, cb, b, reach) @ nn
    gap = ha.min() - hb_.max() if len(ha) and len(hb_) else 9; mid = (ha.min() + hb_.max()) / 2 if gap < 9 else c @ nn
    if gap > .004 or gap < -.6 * 2 * min(r, r2):
        BD.LOG.append(f"lash at {np.round(c, 2)}: poles {gap * 1000:.0f} mm apart"); print("[bind]", BD.LOG[-1], flush=True)
    ang = np.arccos(np.clip(abs(a @ b), 0, 1)); dirs = [norm(a - b), norm(a + b)] if ang > np.radians(50) else [norm(a - b)] * 1
    if len(dirs) == 1:
        turns = int(turns * 1.6)
    k_ = 44; ps = [q for _, q, f in BD.wood(g, c, reach) if q is qa or q is qb]; cor = []; last = None
    for si, u in enumerate(dirs):
        w = np.cross(nn, u); Ls = []
        for i in range(turns):
            o = c + w * (i - (turns - 1) / 2) * d * .97; s = [BD.cut(q, o, w, reach * 1.6) for q in ps]; s = np.concatenate([x for x in s if len(x)] or [np.zeros((0, 3))])
            if len(s) < 6:
                continue
            l = BD.loop((s - o) @ np.stack([u, nn], 1), d * .47, k_, th0=.3)
            if si:                                                              # the second set climbs over the first where they cross
                l[:, 1] += np.sign(l[:, 1]) * d * .92 * np.exp(-(l[:, 0] / (turns * d * .62)) ** 4) * (np.abs(l[:, 1]) > .3 * np.abs(l[:, 1]).max())
            Ls.append(o + l[:, :1] * u + l[:, 1:] * nn + w * (d * .10 * np.sin(np.arange(k_) * .35 + i * 2))[:, None])
        if not Ls:
            continue
        q = BD.wind(np.stack(Ls), turns); laid(g, spline(q, d * .8), d, mat, rng, col * rng.uniform(.85, 1.05), sides=8, per=.8, smooth_=False, fuzz=40); last = q
        m = np.stack(Ls); h = m @ nn - mid
        for sg in (-1, 1):                                                       # where the turns pass from one pole to the other
            f = ((m - c) @ u) * sg > 0; e = m[f & (np.abs(h) < max(np.abs(h).min() * 3, .6 * min(r, r2)))]
            if len(e):
                cor.append(e[np.argmax((e - c) @ u * sg)] * 1.0)
    if len(cor) == 4:                                                        # (drawn as before into nothing: the piece's random stream must run on; loose square frames is what they were)
        keep, g = g, Geo()
        cor = np.array(cor); cor = cor - np.outer(cor @ nn - mid, nn); an = np.arctan2((cor - c) @ np.cross(nn, a), (cor - c) @ a); cor = cor[np.argsort(an)]
        for z in (-.5, .5):
            q = np.vstack([cor, cor[:1]]); q = c + (q - c) * (1 + d * .55 / np.linalg.norm(q - c, axis=1)[:, None]) + nn * z * d; e = np.concatenate([np.linspace(q[i], q[i + 1], 9)[:-1] for i in range(4)] + [q[-1:]])
            laid(g, e, d, mat, rng, col * rng.uniform(.85, 1.0), sides=8, per=.8, smooth_=False)
        g = keep
        own = np.random.default_rng(int(abs(c @ [7919, 104729, 1299709]) * 1000) % (1 << 31)); up = a if a[2] > -.2 else -a             # what holds the cross from slipping: two round turns and a half hitch on the first pole, hard against the second
        hw = (np.abs((sb - pb) @ up)).max() / max(np.sin(ang), .4); w_ = 2.3 * d; pos = ca + up * (hw + turns * d * .55 + w_ * .5)
        lo_, hi_ = BD.span(qa, fa, pos)
        if lo_ < -w_ * .5 and hi_ > w_ * .5:
            seizing(g, pos, up, r, w_, d, own, mat, col, tail=False)
    if tail and last is not None:
        i = np.argmax((last - c) @ nn + .02 * ((last - c) @ Z3) + (0 if abs(nn[2]) < .7 else 0)); i = min(max(i + 3, 0), len(last) - 1); tails(g, last[i], nn, a, d, rng, mat, col)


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
def strands(g, mat, P, r, sides=3, col=1.0, uvk=1.0):
    """many smooth lines at once: P (m, n, 3), r scalar or (m, 1)"""
    P = np.asarray(P, float); m, n = P.shape[:2]; T_ = np.gradient(P, axis=1); T_ = norm(T_); ref = np.where(np.abs(T_[..., 2:]) > .92, [[[1.0, 0, 0]]], [[[0, 0, 1.0]]]); s = norm(np.cross(T_, ref)); u = np.cross(s, T_)
    a = np.arange(sides + 1) / sides * 2 * np.pi; off = s[:, :, None] * np.cos(a)[None, None, :, None] + u[:, :, None] * np.sin(a)[None, None, :, None]; rr = np.broadcast_to(np.asarray(r, float), (m, 1))[:, None, :, None] if np.ndim(r) else r
    Q = P[:, :, None] + off * rr; L = np.concatenate([np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1)
    uv = np.stack(np.broadcast_arrays((a / 6.2832)[None, None], (L / (6.283 * float(np.mean(r))) * uvk + np.arange(m)[:, None] * .37)[..., None]), -1); f = st.grid_tris(n, sides + 1); q0 = Q[0].reshape(-1, 3)
    if (np.cross(q0[f[:, 1]] - q0[f[:, 0]], q0[f[:, 2]] - q0[f[:, 0]]) * off[0].reshape(-1, 3)[f[:, 0]]).sum() < 0:
        f = f[:, ::-1]
    c = np.asarray(col, float); c = np.repeat(c, n * (sides + 1), 0) if c.ndim == 2 else np.repeat(c.reshape(-1, 3), sides + 1, 0) if c.ndim == 3 else c
    g.add(mat, Q.reshape(-1, 3), (f[None] + np.arange(m)[:, None, None] * n * (sides + 1)).reshape(-1, 3), uv.reshape(-1, 2), c, off.reshape(-1, 3))


def withy(rng, lo=.45, hi=1.0, green=.0):
    return np.array([.86, .66, .46]) * rng.uniform(lo, hi) * (1 + rng.normal(0, .05, 3))


def basket(g, at, rng, rad, H, n=26, r=.0042, pitch=.0088, col=(.40, .95), mat=LB, rim=True, foot=True, open_=None, stake=.0055, over=0.0, lean=None):
    """Woven withies: upright stakes and pairs of weavers going in and out of them, a rolled border. rad(z01) -> radius. open_: (z0, z1) unwoven bands."""
    a = np.arange(n) / n * 2 * np.pi
    zt = np.linspace(0, 1, 14)
    for k in range(n):
        q = np.array([at(np.cos(a[k]) * rad(z), np.sin(a[k]) * rad(z), z * (H + over * .5)) for z in zt])
        st.tube(g, mat, q, stake * rng.uniform(.85, 1.1), 6, withy(rng, *col), cap=True, uoff=rng.random(), tmat=mat)
    rows = int(H / pitch); sg = 6; ph = np.linspace(0, 2 * np.pi, n * sg + 1)                        # each rod runs on past many stakes: butt behind a stake, tip behind another
    zed = lambda k, z: z * pitch + .0014 * np.sin(ph[k % (n * sg)] * 3 + z) + pitch * .10 * np.sin(ph[k % (n * sg)] * 7 + z * 2)  # noqa: E731
    k0, end = 0, rows * n * sg
    while k0 < end:
        ln = int(rng.integers(14, 24)) * sg if n % 2 == 0 else int(rng.integers(15, 27)) * sg; k = np.arange(k0, min(k0 + ln + sg, end) + 1); row = np.minimum(k / (n * sg), rows - .5); z = (np.floor(k / (n * sg)) + .5); z = np.minimum(z, rows - .5)
        flip = np.floor(k / (n * sg)) % 2 if n % 2 == 0 else 0
        zz = z * pitch; f = k / (n * sg) - np.floor(k / (n * sg)); zz = zz + pitch * (smooth(f, 1 - 1.0 / n, 1.0) if n % 2 == 0 else 0) + zed(k, z) - z * pitch
        a_ = k / sg * 2 * np.pi / n; w = np.cos(np.pi * k / sg + np.pi * flip); w = np.sign(w) * np.abs(w) ** .8; t = np.clip(zz / H, 0, 1)
        thick = np.interp(np.linspace(0, 1, len(k)), [0, .5, 1], [1.16, 1.0, .72]) * rng.uniform(.88, 1.1)
        rr = np.array([rad(x) for x in t]) + w * (stake + r) * .90
        ok = np.ones(len(k), bool)
        if open_:
            ok = ~np.any([(t > u) & (t < v) for u, v in open_], 0)
        q = np.array([at(np.cos(p) * x, np.sin(p) * x, y) for p, x, y in zip(a_, rr, zz)])
        i = np.nonzero(np.diff(ok.astype(int)))[0]; seg = np.split(np.arange(len(k)), i + 1)
        cl = withy(rng, *col)
        for j in seg:
            if ok[j[0]] and len(j) > 4:
                st.tube(g, mat, q[j], r * thick[j] * (1 + .05 * np.sin(k[j] * .9 + rng.random() * 6)), 6, cl * (1 + .10 * NZ(q[j] * 9, 1.0, 2))[:, None].mean(), cap=True, uoff=rng.random(), tmat="HB_LogEndC")
        k0 += ln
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
        if hoop == "withy":                                                       # a split withy, flat side in, driven down the taper until it bites
            a0 = rng.random() * 6.28; n = 72; ov = .52; hw = rng.uniform(.0085, .0115); th_ = rng.uniform(.0085, .0105)
            a = np.linspace(0, 2 * np.pi + ov, n) + a0; e = np.linspace(0, 1, n)
            tk = th_ * np.interp(e, [0, .07, .92, 1], [.30, 1, 1, .35]); hb_ = hw * np.interp(e, [0, .07, .92, 1], [.55, 1, 1, .6])
            lift = th_ * .98 * smooth(a - a0, 2 * np.pi - .22, 2 * np.pi + .06) * np.interp(a - a0, [0, 2 * np.pi, 2 * np.pi + .10, 2 * np.pi + ov], [0, .8, 1, 1])
            slope = (prof(f + .02) - prof(f - .02)) / (.04 * h); up_ = norm(np.array([slope, 1.0])); zz = zc + .0025 * np.sin(a * 2 + rng.random() * 6)
            R1 = prof(zz / h) + .0012 * NZ(np.stack([a * 6, 0 * a + 2, 0 * a], -1), 1.0, 1) - .0016 + lift
            rd = np.stack([np.cos(a), np.sin(a), 0 * a], 1); C_ = rd * R1[:, None]; C_[:, 2] = zz
            S = rd * up_[1] - Z3 * up_[0]; Bn = rd * up_[0] + Z3 * up_[1]
            t8 = np.linspace(0, np.pi, 8); half = np.stack([np.sin(t8) ** .8, np.cos(t8)], 1)                         # flat back, round face
            pr = half[None] * np.stack([tk, hb_], 1)[:, None]
            sweep(g, LB, W(C_), S @ at.M.T, Bn @ at.M.T, pr[:, ::-1], withy(rng, .38, .62), uoff=rng.random(2))
            for da in (.10, .25, .42):
                m_ = np.array([np.cos(a0 + da), np.sin(a0 + da), 0]); j = int(np.argmin(np.abs(a - a0 - da))); T_ = np.array([-m_[1], m_[0], 0]); d_ = .0026
                box = np.array([[-.0002, -hw], [-.0002, hw], [th_ * 1.55, hw * .72], [th_ * 1.9, 0], [th_ * 1.55, -hw * .72]]); l_ = BD.loop(box, d_ * .5, 18)
                q = BD.wind(np.stack([C_[j] + T_ * (i_ - 2) * d_ * 1.02 + l_[:, :1] * S[j] + l_[:, 1:] * Bn[j] for i_ in range(5)]), 5)
                _rope(g, W(q), d_, HEMP, 5, np.array([.5, .4, .3]) * rng.uniform(.8, 1.1))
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
    ro = st.MAN["BasaltFieldstoneB"]["tile_m"] / st.MAN["BasaltFieldstoneA"]["tile_m"]              # every slot is a draw: pieces with many keep one of each kind
    for o, n, k in (("HB_LogEndB", "HB_LogEnd", 1.0), ("HB_LogEndC", "HB_LogEnd", 1.0), ("BasaltFieldstoneB", "BasaltFieldstoneA", ro)):
        if len(g.p) > 11 and o in g.p and n in g.p and sum(len(v[4]) for v in g.p[o]) < 60000:
            g.p[n].extend((v[0], v[1], np.asarray(v[2]) * k, *v[3:]) for v in g.p.pop(o))
    n = st.write(os.path.join(folder, name + ".glb"), name, g)
    lo, hi = g.bounds()
    print(f"[hb] {name}: {n} tris  {os.path.getsize(os.path.join(folder, name + '.glb')) / 1e6:.1f} MB  {np.round(lo, 2)} {np.round(hi, 2)}  {dict(sorted(g.tris(True).items(), key=lambda q: -q[1]))}", flush=True)
    return n
