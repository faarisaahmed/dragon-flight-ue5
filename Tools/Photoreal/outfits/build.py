"""Step 4-6: dress the kit over the draped cloth, lay the charts into one atlas, paint it, and hand meshes + maps to finish.py.

  bl.py --cmd .../venv/bin/python Tools/Photoreal/outfits/build.py geo <id>...      -> _cache/outfits/geo/<id>.npz (high meshes, atlas UVs)
  bl.py --cpu Tools/Photoreal/outfits/low.py -- <id>...                             -> _cache/outfits/geo/<id>_low.npz (decimated + tangents)
  bl.py --cmd .../venv/bin/python Tools/Photoreal/outfits/build.py paint <id>...    -> People/parts/textures/<id>_outfit_{BaseColor,ORM,Normal}.png
"""
import json
import os
import sys
import time

import numpy as np

np.seterr(all="ignore")
from PIL import Image
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cloths as M  # noqa: E402
from body import CACHE, ROOT, lbs, unlbs, vnormals  # noqa: E402
import fitw  # noqa: E402
from drape import Dresser, cap_rim, clip, edge_lines  # noqa: E402
from gear import Kit, unit  # noqa: E402
from rast import interp, look, raster  # noqa: E402

GEO = os.path.join(CACHE, "geo")
OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "parts")
SPEC = json.load(open(os.path.join(ROOT, "Tools", "People", "cast.json")))
PAL = SPEC["palette"]
CAST = {s["id"]: s for s in SPEC["cast"]}

# colours seen on real undyed and plant-dyed wool; a little quieter than the first cast's
LOOK = {
    "islander_oldman": dict(tunic=(0.40, 0.335, 0.265), weave="herring", breeks=(0.30, 0.275, 0.245), wrap=(0.47, 0.45, 0.41), belt=(0.27, 0.18, 0.12), cap=(0.50, 0.20, 0.14)),
    "islander_woman": dict(tunic=(0.235, 0.300, 0.375), weave="twill", kerchief=(0.50, 0.345, 0.215), apron=(0.56, 0.52, 0.45), belt=(0.30, 0.20, 0.13)),
    "islander_gaelwoman": dict(tunic=(0.43, 0.185, 0.135), weave="herring", cloak=(0.42, 0.285, 0.18), kerchief=(0.68, 0.635, 0.55), belt=(0.20, 0.145, 0.11)),
    "tiund_lagleader": dict(tunic=(0.355, 0.290, 0.225), weave="herring", breeks=(0.235, 0.215, 0.195), wrap=(0.43, 0.41, 0.375), belt=(0.25, 0.165, 0.11), sash=(0.43, 0.125, 0.095)),
    "tiund_netthrower": dict(tunic=(0.63, 0.585, 0.50), weave="herring", breeks=(0.24, 0.22, 0.20), wrap=(0.33, 0.255, 0.195), belt=(0.26, 0.17, 0.11), sash=(0.66, 0.47, 0.17)),
    "tiund_thrownetter": dict(tunic=(0.335, 0.255, 0.195), weave="twill", breeks=(0.42, 0.40, 0.365), wrap=(0.45, 0.43, 0.39), belt=(0.25, 0.17, 0.11), sash=(0.76, 0.71, 0.60)),
    "tiund_hornman": dict(tunic=(0.60, 0.555, 0.475), weave="twill", breeks=(0.25, 0.23, 0.21), wrap=(0.44, 0.42, 0.385), belt=(0.24, 0.16, 0.105), sash=(0.255, 0.37, 0.52)),
    "tiund_smokeman": dict(tunic=(0.265, 0.245, 0.225), weave="herring", breeks=(0.22, 0.20, 0.185), wrap=(0.31, 0.24, 0.185), belt=(0.20, 0.14, 0.10)),
    "tiund_watch": dict(tunic=(0.62, 0.575, 0.49), weave="twill", breeks=(0.43, 0.41, 0.375), wrap=(0.25, 0.225, 0.20), belt=(0.26, 0.17, 0.11)),
}
HIDE = (0.225, 0.180, 0.145)
THONG = (0.30, 0.225, 0.155)
CORD = (0.50, 0.44, 0.345)
RED = (0.50, 0.105, 0.075)


# ---------------------------------------------------------------- geometry
def load_drape(cid):
    z = np.load(os.path.join(CACHE, "drape", cid + ".npz"), allow_pickle=False)
    g = {}
    for n in z["names"]:
        n = str(n)
        q = {k: z[f"{n}.{k}"] for k in ("x", "bind", "F", "uv", "pid", "W", "panels")}
        q["edges"] = json.loads(str(z[f"{n}.edges"]))
        q["thick"] = float(z[f"{n}.thick"])
        q["bind"] = q["bind"].copy(); q["W"] = q["W"].astype(float); q["F"] = q["F"].astype(np.int64)
        uvv = np.zeros((len(q["x"]), 2)); uvv[q["F"].ravel()] = q["uv"].reshape(-1, 2)
        q["uvv"] = uvv
        g[n] = q
    return g


def round_hem(j, up=0.055):
    """Cut the hanging corners of the jerkin round, as a hide edge is cut."""
    names = [str(p) for p in j["panels"]]
    f = np.ones(len(j["x"]))
    pan = np.zeros(len(j["x"]), int); pan[j["F"].ravel()] = np.repeat(j["pid"], 3)
    for n in ("front", "back"):
        k = names.index(n)
        u = j["uv"][j["pid"] == k].reshape(-1, 2)
        lo, w = np.percentile(u[:, 1], 0.5), np.abs(u[u[:, 1] < np.percentile(u[:, 1], 10)][:, 0]).max()
        m = pan == k
        f[m] = j["uvv"][m, 1] - lo - 0.006 - up * np.clip(np.abs(j["uvv"][m, 0]) / w, 0, 1) ** 3.5
    trim(j, f, pan, 0.0095)


def trim(j, f, pan, h):
    """Cut a draped garment along f = 0 (keeps f > 0) and note the new open edge."""
    names = [str(p) for p in j["panels"]]
    nw = j["W"].shape[1]
    q = np.hstack([j["x"], j["bind"], j["W"], j["uvv"]])
    X, F, R2, _, _, src = clip(q, j["F"], j["uv"], j["uvv"], pan, f, h)
    j.update(x=X[:, :3], bind=X[:, 3:6], W=X[:, 6:6 + nw], uvv=X[:, 6 + nw:], F=F, uv=R2, pid=j["pid"][src])
    pts, edge, _ = edge_lines(names, F, R2, j["pid"])
    j["edges"] = {k: v for k, v in j["edges"].items() if v[1] != "open"} | {f"{p}/{e}": (pts[i].tolist(), "open") for (p, e), i in edge.items() if e.startswith("cut")}


def rim_edges(F):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    return e[c[inv.ravel()] == 1]


def near_w(src, W, x, k=6, e=0.004):
    d, i = cKDTree(src).query(x, k=k)
    w = 1 / (d + e); w /= w.sum(1, keepdims=True)
    return np.einsum("nk,nkb->nb", w, W[i]), d[:, 0]


def keep_look(B, q, W):
    """New weights must not change the drape: standing still it looks as it was draped."""
    S = B.skinmats(B.clip_loc("idle", 0))
    q["bind"] = unlbs(S, W, lbs(S, q["W"], q["bind"]))
    q["W"] = W


def slim_breeks(D, g, hem):
    """Inside the skirt the breeches are drawn close to the leg: there they are never seen, but they would push through it."""
    q = g["breeks"]; x = q["bind"]; B = D.B
    leg = np.isin(np.array([b.split("_")[0] for b in B.bones])[np.argmax(D.W, 1)], ["thigh", "calf", "pelvis"])
    P, N = D.co[leg], D.no[leg]
    d, i = cKDTree(P).query(x, k=4)
    w = 1 / (d + 0.002); w /= w.sum(1, keepdims=True)
    t = np.einsum("nk,nki->ni", w, P[i] + N[i] * 0.0045)
    a = np.clip((x[:, 2] - (hem - 0.015)) / 0.07, 0, 1); a = (a * a * (3 - 2 * a))[:, None]
    q["bind"] = x * (1 - a) + t * a
    A = fitw.adj(q["F"], len(x))
    for _ in range(6):
        q["bind"] += 0.5 * a * (A(q["bind"]) - q["bind"])


def refit(cid, D, g):
    """One field of motion for all layers: the main garment's weights are solved over the clips, everything that lies on it takes the
    weights of the very point under it, so the layers keep their order in every pose."""
    B, L = D.B, D.B.L
    top = L["waist_z"] - 0.045
    main = next(n for n in ("coat", "tunic", "kirtle") if n in g)
    if "breeks" in g:
        slim_breeks(D, g, np.percentile(g[main]["bind"][:, 2], 0.5))
    m = g[main]
    under = [(g["breeks"]["bind"][::2], g["breeks"]["W"][::2])] if "breeks" in g else []
    m["W"] = fitw.fit(B, m["bind"], m["F"], m["W"], under, top=top, name=f"{cid}/{main}")
    mx, mw = m["bind"], m["W"]
    for n in ("jerkin", "mail", "apron"):
        if n not in g:
            continue
        q = g[n]
        W, _ = near_w(mx, mw, q["bind"])
        A = fitw.adj(q["F"], len(W))
        for _ in range(3):
            W = 0.5 * W + 0.5 * A(W)
        keep_look(B, q, W / W.sum(1, keepdims=True))
    for n, below in (("sash", ("jerkin", "mail", "coat")), ("bandolier", ("jerkin", "coat")), ("cape", ("jerkin", "mail", "coat"))):
        b = [g[k] for k in below if k in g]
        if n not in g or not b:
            continue
        q = g[n]                                      # where it lies on the cloth below it moves with that cloth; where it hangs free it keeps its own
        Wn, d = near_w(np.vstack([k["bind"] for k in b]), np.vstack([k["W"] for k in b]), q["bind"], 8, 0.006)
        a = np.clip((0.075 - d) / 0.045, 0, 1)[:, None]
        W = q["W"] * (1 - a) + Wn * a
        A = fitw.adj(q["F"], len(W))
        for _ in range(8 if n != "cape" else 14):
            W = 0.5 * W + 0.5 * A(W)
        keep_look(B, q, W / W.sum(1, keepdims=True))
    if "cloak" in g:                                  # a cloak rests on collar bones and back; the arm only nudges it
        q = g["cloak"]; x = q["bind"]
        low = [B.bi[b] for b in B.bones if b.startswith(("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb"))]
        up = [B.bi[b] for b in ("upperarm_l", "upperarm_r")]
        src = mw[:, low].sum(1) < 0.05
        W, d = near_w(mx[src], mw[src], x, 16, 0.02)
        W[:, low] = 0
        k = 0.30 if cid == "islander_oldman" else 0.34
        cut = W[:, up] * (1 - k); W[:, up] -= cut
        for c_, s_ in zip(cut.T, "lr"):
            W[:, B.bi[f"clavicle_{s_}"]] += 0.55 * c_; W[:, B.bi["spine_03"]] += 0.45 * c_
        W[:, [B.bi["head"], B.bi["neck_01"]]] *= 0.3
        for s_ in "lr":                               # nor does the calf pull at it
            W[:, B.bi[f"thigh_{s_}"]] += 0.5 * W[:, B.bi[f"calf_{s_}"]]; W[:, B.bi["pelvis"]] += 0.5 * W[:, B.bi[f"calf_{s_}"]]; W[:, B.bi[f"calf_{s_}"]] = 0
        W /= W.sum(1, keepdims=True)
        A = fitw.adj(q["F"], len(W))
        for _ in range(110):
            W = 0.4 * W + 0.6 * A(W)
        W /= W.sum(1, keepdims=True)
        keep_look(B, q, W)
        fr = [f for f in fitw.FRAMES if f[0] not in ("sit", "cower", "kneel_tend")] + [("carry", 10), ("walk_f", 10), ("walk_f", 40)]
        h = np.clip((L["shoulder_z"] - 0.02 - q["bind"][:, 2]) / 0.16, 0, 1)
        ob = [(mx[::3], mw[::3]), (B.co, B.W)]
        q["W"] = fitw.fit(B, q["bind"], q["F"], q["W"], ob, name=f"{cid}/cloak", bset=fitw.CLOAK, body=False, frames=fr, hold=h, rad=0.022, reach=0.16, off=0.010, lam=0.004)
    if "kertail" in g:                                # hangs from the knot on the head, lies on the back
        q = g["kertail"]; z = q["bind"][:, 2]
        a = np.clip((z.max() - 0.03 - z) / 0.14, 0, 1)[:, None] * 0.75
        W = np.zeros_like(q["W"]); W[:, B.bi["head"]] = 1
        t = np.zeros(W.shape[1]); t[B.bi["neck_01"]] = 0.45; t[B.bi["spine_03"]] = 0.55
        keep_look(B, q, W * (1 - a) + t * a)


def press(K, g):
    """The belt is tight: cloth that stands out past it is pressed in behind it, easing out above and below."""
    b = next(p for p in K.parts if p["name"] == "belt")
    c, R, u, zz = K.ring
    n = len(R)
    Ri = R - K.belt_t - 0.0006
    order = [q for q in ("tunic", "coat", "kirtle", "jerkin", "mail", "apron", "sash") if q in g]
    if "sash" in order:
        order.remove("sash")
    for k, nm in enumerate(order[::-1]):
        x = g[nm]["bind"]
        d = x[:, :2] - c
        r = np.linalg.norm(d, axis=1)
        a = np.arctan2(d @ [u[0][1], -u[0][0]] * -1, d @ u[0]) if False else None
        i = cKDTree(np.column_stack([u, np.zeros(n)])).query(np.column_stack([d / r[:, None], np.zeros(len(d))]))[1]
        lim = Ri[i] - 0.0022 - 0.0022 * k
        near = np.abs(x[:, 0]) < 0.30
        dz = np.maximum(np.abs(x[:, 2] - zz[i]) - K.belt_w / 2 - 0.002, 0)
        w = np.exp(-(dz / 0.016) ** 2) * near
        over = np.clip(r - lim, 0, 0.045)
        over[r - lim > 0.06] = 0                        # a sleeve, not the body of the garment
        x[:, :2] -= d / r[:, None] * (over * w)[:, None]


def cinch(K, g, D):
    """The garters are tied over the breeches: gather the cloth in behind them."""
    if "breeks" not in g:
        return
    x = g["breeks"]["bind"]
    for p in K.parts:
        if not (p["name"].startswith("garter_") and p["name"][7] in "lr" and p["name"][8:].isdigit()):
            continue
        y = p["x"]
        c = y.mean(0)
        n = np.linalg.svd(y - c, full_matrices=False)[2][2]
        ry = np.linalg.norm(y[:, :2] - c[:2], axis=1); ay = np.arctan2(y[:, 0] - c[0], y[:, 1] - c[1])
        R = np.array([ry[np.abs((ay - a + np.pi) % (2 * np.pi) - np.pi) < 0.12].min() for a in np.linspace(-np.pi, np.pi, 73)])
        same = np.sign(x[:, 0]) == np.sign(c[0])
        d = x[:, :2] - c[:2]; r = np.linalg.norm(d, axis=1)
        lim = np.interp(np.arctan2(d[:, 0], d[:, 1]), np.linspace(-np.pi, np.pi, 73), R) - 0.0012
        w = np.exp(-(np.maximum(np.abs((x - c) @ n) - 0.007, 0) / 0.010) ** 2) * same * (r < 0.16)
        x[:, :2] -= d / r[:, None] * (np.maximum(r - lim, 0) * w)[:, None]


def off_skull(K, D):
    """Iron stands clear of the head inside it."""
    caps = [p for p in K.parts if p["name"].startswith("cap")]
    if not caps:
        return
    dome = next(p for p in caps if p["name"] == "cap")
    H = D.co[D.co[:, 2] > dome["x"][:, 2].min() + 0.01]
    c = np.array([*H[:, :2].mean(0), dome["x"][:, 2].min() + 0.02])
    a = unit(dome["x"] - c); ra = np.linalg.norm(dome["x"] - c, axis=1)
    h = unit(H - c); rh = np.linalg.norm(H - c, axis=1)
    _, i = cKDTree(h).query(a, k=4)
    need = np.maximum(rh[i].max(1) + 0.0075 - ra, 0)
    A = fitw.adj(dome["F"], len(a))
    s = need[:, None]
    for _ in range(40):
        s = np.maximum(A(s), need[:, None]) if _ < 30 else A(s)
    t = cKDTree(dome["x"].copy())
    x0 = dome["x"].copy()
    for p in caps:
        d, i = t.query(p["x"] if p is not dome else x0, k=3)
        p["x"] = (p["x"] if p is not dome else x0) + unit((p["x"] if p is not dome else x0) - c) * s[i].mean(1)
    print(f"   cap eased by at most {1000 * need.max():.1f} mm", flush=True)


def snug(h, D, gap=0.026):
    """The cheeks of the hood lie to the face instead of standing off like wings."""
    B, L = D.B, D.B.L
    H = B.co[B.co[:, 2] > L["neck_z"] - 0.06]
    H = H[np.hypot(H[:, 0], H[:, 1] - B.H("neck_01")[1]) < 0.14]
    x = h["bind"]
    d, i = cKDTree(H).query(x)
    w = np.clip((L["nose_z"] + 0.09 - x[:, 2]) / 0.05, 0, 1) * np.clip((H[:, 1].mean() + 0.05 - x[:, 1]) / 0.05, 0, 1)
    mv = (H[i] - x) / d[:, None] * (np.maximum(d - gap, 0) * w)[:, None]
    A = fitw.adj(h["F"], len(x))
    for _ in range(12):
        mv = 0.5 * mv + 0.5 * A(mv)
    x += mv
    for _ in range(6):
        x += 0.5 * w[:, None] * (A(x) - x)


def lace_seams(g):
    """The open (laced) seams of the jerkin as pairs of 3D polylines."""
    j = g["jerkin"]
    x, F, uv = j["bind"], j["F"], j["uv"]
    N = vnormals(x, F)
    names = [str(p) for p in j["panels"]]
    out = []

    def line(panel, edge):
        pts = np.array(j["edges"][f"{panel}/{edge}"][0])
        k = names.index(panel)
        m = j["pid"] == k
        c, v = uv[m].reshape(-1, 2), F[m].ravel()
        d, i = cKDTree(c).query(pts)
        return v[i]
    for sd in "lr":                    # front and back meet at the side; lace holes 9 mm in from either edge
        o = "r" if sd == "l" else "l"
        ends = []
        for p, e in (("front", f"side_{sd}"), ("back", f"side_{o}")):
            pts = np.array(j["edges"][f"{p}/{e}"][0])
            m = j["pid"] == names.index(p)
            c, v = uv[m].reshape(-1, 2), F[m].ravel()
            pts = pts + [-0.009 * np.sign(pts[:, 0].mean() - c[:, 0].mean()), 0]
            d, i = cKDTree(c).query(pts)
            q = v[i][d < 0.012]
            ends.append(q if x[q[0]][2] < x[q[-1]][2] else q[::-1])
        n = min(map(len, ends))
        a, b = (q[np.linspace(0, len(q) - 1, n).astype(int)] for q in ends)
        out.append((x[a], x[b], unit(N[a] + N[b]), 0.5 * (j["W"][a] + j["W"][b])))
    return out


def dress_kit(cid, D, g):
    spec, L, B = CAST[cid], D.B.L, D.B
    look_ = LOOK[cid]
    K = Kit(D, g)
    items = {i["r"]: i for i in spec["outfit"]}
    tiund = spec["faction"] == "tiund"
    wz = L["waist_z"] - 0.012
    belt_items = items.get("belt", {}).get("items", [])
    if tiund and "rope_sleeves" in items:
        K.rope_sleeves()
    K.belt(wz, w=0.040 if tiund else 0.030, t=0.0042 if tiund else 0.0032, buckle="iron" if tiund else "bronze", tail=0.18 if tiund else 0.14, buckle_at=0.03,
           names=[n for n in g if n in ("coat", "tunic", "kirtle", "jerkin", "mail", "apron")])
    if "knife" in belt_items:
        K.knife(-38 if cid == "tiund_thrownetter" else -58 if tiund else -28 if "cloak" in g else -64)
    if "horn_spoon" in belt_items:
        K.spoon(48)
    if "spindle_whorl" in belt_items:
        K.whorl(34)
    if "measuring_cord" in belt_items:
        K.cord_coil(52, r=0.036, n=5, cord=0.0027, tail=0.20, knots=True, name="mcord", depth=0.012, col=(0.62, 0.55, 0.43))
    if "line_coil" in belt_items:
        K.cord_coil(68, r=0.066, n=8, cord=0.0044, tail=0.0, name="line", depth=0.030, col=(0.33, 0.26, 0.19), mat="line")
    if "horn" in belt_items:
        K.horn(70)
    if cid in ("tiund_smokeman", "tiund_watch", "islander_oldman", "tiund_thrownetter"):
        K.pouch(118 if tiund else 112)
    shoes = items["shoes"]
    if "legwraps" in items:
        boot = shoes["kind"] == "boot"
        K.legwraps(L["knee_z"] - 0.075, L["ankle_z"] + (0.13 if boot else -0.012))
    K.shoe(shoes["kind"], col=None)
    top = L["ankle_z"] + (0.045 if shoes["kind"] == "turnshoe" else 0.19)
    for sd in "lr":                                   # the wraps go down inside the boot
        w = next((p for p in K.parts if p["name"] == f"wrap_{sd}"), None)
        if w is not None:
            x, f0, k0 = w["x"], B.H(f"foot_{sd}"), B.H(f"calf_{sd}")
            ax = f0[:2] + (k0 - f0)[:2] * np.clip((x[:, 2] - f0[2]) / (k0[2] - f0[2]), 0, 1)[:, None]
            d = x[:, :2] - ax
            x[:, :2] -= d / np.linalg.norm(d, axis=1)[:, None] * (0.0095 * np.clip((top + 0.004 - x[:, 2]) / 0.014, 0, 1))[:, None]
    if "jerkin" in items:
        K.laces(lace_seams(g))
    if "bandolier" in items:
        K.sinkers(7)
    if "sash" in g:      # knotted on the hip, two ends hanging
        i = np.array(g["sash"]["edges"]["sash/end"][0]).mean(0)
        k = cKDTree(g["sash"]["uvv"]).query(i, k=30)[1]
        p, n = g["sash"]["bind"][k].mean(0), unit(vnormals(g["sash"]["bind"], g["sash"]["F"])[k].mean(0))
        n = unit(n * [1, 1, 0])
        K.knot("sash", p + n * 0.012, n, "sash", 0.062, g["sash"]["W"][k].mean(0), tail=0.30, thick=0.0022, size=0.62)
    if "drogues" in items:
        K.drogues()
    if "hood_patch" in items:
        K.hood_patch(RED)
    if "iron_cap" in items:
        rim, c2, tilt = cap_rim(D, 0.010)
        K.iron_cap(rim, c2, tilt)
    if "smoke_mask" in items:
        K.mask_spout()
        K.band_round_head("mask_tie", L["nose_z"] + 0.016, 0.011, 0.0018, "thong", slope=0.0, off=0.0012)
    if "nal_cap" in items:
        K.nal_cap()
    if "cloak" in g:
        (K.ring_pin if items["cape"]["kind"] == "brat" else K.cloak_toggle)()
    if "kerchief" in g:
        x = g["kerchief"]["bind"]
        nz = L["neck_z"] + 0.055
        m = np.abs(x[:, 2] - nz) < 0.03
        p = np.array([0.0, np.percentile(x[m & (np.abs(x[:, 0]) < 0.03)][:, 1], 98) + 0.003, nz])
        W = np.zeros(len(B.bones)); W[B.bi["head"]] = 0.55; W[B.bi["neck_01"]] = 0.45
        K.knot("kerchief", p, np.array([0, 1.0, 0.0]), "kerchief", 0.030, W, tail=0.13, thick=0.0016, size=0.9)
    # what shows of the under-layer at neck and shins
    neck = B.H("neck_01")
    near = np.linalg.norm(D.B.co[:, :2] - neck[:2], axis=1) < (0.20 if "kirtle" in g else 0.16)
    if "hood" not in g:
        K.under(L["neck_z"] - (0.17 if "coat" not in g else 0.15), L["neck_z"] - 0.006, 0.0034, "shift", "linen", sel=np.linalg.norm(D.B.co[:, :2] - neck[:2], axis=1) < 0.235 if "kirtle" in g else near & ~K.arm[:len(near)])
        tuck(K.parts[-1], g, L)
    if spec["phenotype"]["gender"] < 0.5:
        K.under(L["ankle_z"] - 0.01, L["knee_z"] + 0.03, 0.004, "hose", "hose")
        h = next(p for p in K.parts if p["name"] == "hose")          # the calf is slimmed inside the long skirt, where it swings through the cloth
        for sd in "lr":
            f0, k0 = B.H(f"foot_{sd}"), B.H(f"calf_{sd}")
            m = np.sign(h["x"][:, 0]) == np.sign(k0[0])
            t = np.clip((h["x"][m, 2] - f0[2]) / (k0[2] - f0[2]), 0, 1)
            ax = f0 + (k0 - f0) * t[:, None]
            sh = 0.30 * np.clip((t - 0.22) / 0.25, 0, 1)[:, None]
            h["x"][m, :2] += (ax[:, :2] - h["x"][m, :2]) * sh
    return K


COVER = {"coat": ("jerkin", "mail", "cape", "sash"), "tunic": ("cloak",), "kirtle": ("cloak", "apron"), "jerkin": ("cape", "sash"), "mail": ("sash", "aventail"), "breeks": (), "sash": ("cape",), "bandolier": ("cape",), "cape": ("hood",)}


def tuck(s, g, L):
    """The shift goes inside the garment over it: there it lies deeper and moves with that cloth; what is never seen is cut away."""
    o = next((g[n] for n in ("coat", "tunic", "kirtle") if n in g), None)
    if o is None:
        return
    r = o["rimx"]
    r = r[(r[:, 2] > L["neck_z"] - 0.20) & (np.abs(r[:, 0]) < 0.17)]
    x = s["x"]
    d, i = cKDTree(o["bind"]).query(x, k=5)
    dr = cKDTree(r).query(x)[0]
    N = vnormals(x, s["F"])
    over = ((o["bind"][i[:, 0]] - x) * N).sum(1) > -0.004
    inn = np.clip((dr - 0.006) / 0.016, 0, 1) * (d[:, 0] < 0.018) * over
    A = fitw.adj(s["F"], len(x))
    for _ in range(3):
        inn = 0.5 * inn + 0.5 * A(inn[:, None])[:, 0]
    s["x"] = x - N * (0.008 * inn * np.clip((0.095 - np.abs(x[:, 0])) / 0.03, 0, 1))[:, None]      # over the shoulders the skin is still there
    w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True)
    k = np.clip(1.4 * inn, 0, 1)[:, None]
    s["W"] = s["W"] * (1 - k) + np.einsum("nk,nkb->nb", w, o["W"][i]) * k
    keep = ~((inn > 0.6) & (dr > np.where(np.abs(x[:, 0]) > 0.085, 0.024, 0.045)))[s["F"]].all(1)
    n = len(s["F"])
    for q in ("F", "uv"):
        if len(s[q]) == n:
            s[q] = s[q][keep]
    print(f"   shift: {n} -> {keep.sum()} tris, tucked in", flush=True)


def over_all(K, g, D):
    """The outermost cloth lies over what hangs on the belt and over the cloth below, standing still."""
    for p in K.parts:                                  # loose ends hang in front of the skirt, not in it
        if not (p["name"].startswith("sash_end") or p["name"] == "belt_tail"):
            continue
        S = D.B.skinmats(D.B.clip_loc("idle", 0))
        X = lbs(S, p["W"], p["x"])
        arm = [i for b, i in D.B.bi.items() if any(k in b.lower() for k in ("arm", "hand", "clav", "finger", "thumb", "index", "middle", "ring", "pinky"))]
        P = []
        for u in ("coat", "tunic", "kirtle", "jerkin", "mail", "apron"):
            if u in g:
                body_ = g[u]["W"][:, arm].sum(1) < 0.15          # the skirt, not the sleeves
                P.append(lbs(S, g[u]["W"][body_], g[u]["bind"][body_]))
        if p["name"].startswith("sash_end"):
            P += [lbs(S, k["W"], k["x"]) for k in K.parts if k["name"].startswith(("sheath", "chape", "knife"))]
        P = np.vstack(P)
        c = P[P[:, 2] < P[:, 2].min() + 0.4][:, :2].mean(0)
        N = np.column_stack([unit(X[:, :2] - c), np.zeros(len(X))])
        need = fitw.poke(X, N, P, 0.004, 0.014, 0.05)[:, None] * np.clip((X[:, 2].max() - 0.01 - X[:, 2]) / 0.05, 0, 1)[:, None]
        A = fitw.adj(p["F"], len(X))
        s = need
        for k in range(60):
            s = np.maximum(A(s), need) if k < 40 else A(s)
        p["x"] = unlbs(S, p["W"], X + N * s)
        print(f"   {p['name']} hung clear: at most {100 * need.max():.1f} cm", flush=True)
    for n, unders in (("cloak", ("kirtle",)), ("cape", ("jerkin", "coat"))):
        if n not in g:
            continue
        B, q = D.B, g[n]
        S = B.skinmats(B.clip_loc("idle", 0))
        X = lbs(S, q["W"], q["bind"])
        A = fitw.adj(q["F"], len(X))
        P = [lbs(S, g[u]["W"], g[u]["bind"]) for u in unders if u in g]
        if n == "cloak":
            P += [lbs(S, p["W"], p["x"]) for p in K.parts if p["name"].startswith(("belt", "buckle", "tongue", "pouch", "toggle", "sheath", "chape", "knife"))]
        P = np.vstack(P)
        c = P.mean(0)
        N = vnormals(X, q["F"])
        if ((X - c) * N).sum(1).mean() < 0:
            N = -N
        for _ in range(10):
            N = A(N)
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        tot = 0.0
        for r in range(4):
            need = fitw.poke(X, N, P, 0.004, 0.013, 0.024)[:, None]
            tot = max(tot, need.max())
            s = need
            for k in range(70):
                s = np.maximum(A(s), need) if k < 50 else 0.5 * s + 0.5 * A(s)
            X = X + N * s
        q["bind"] = unlbs(S, q["W"], X)
        q["rimx"] = q["bind"][q["rim"]].copy()
        print(f"   {n} laid over belt and cloth: at most {100 * tot:.1f} cm out", flush=True)


MARGIN = {"cloak": 0.11, "cape": 0.055, "hood": 0.03, "apron": 0.035, "sash": 0.030, "bandolier": 9, "jerkin": 0.035, "mail": 0.035}


def cull(g, D):
    """Drop cloth that lies under an outer layer: it is never seen, and what is not there cannot push through."""
    for n, outs in COVER.items():
        if n not in g:
            continue
        x, F = g[n]["bind"], g[n]["F"]
        hid = np.zeros(len(x), bool)
        N = vnormals(x, F)
        for o in outs:
            if o not in g:
                continue
            y, Fy = g[o]["bind"], g[o]["F"]
            db = cKDTree(g[o]["rimx"]).query(x)[0]
            d, i = cKDTree(y).query(x)
            q = y[i] - x
            h = (q * N).sum(1)
            Ny = vnormals(y, Fy)[i]
            h2 = (q * Ny).sum(1)
            tang = np.sqrt(np.maximum((q ** 2).sum(1) - h ** 2, 0))
            ok = (np.maximum(h, h2) > -0.004) & (d < (0.09 if o in ("cloak", "cape") else 0.05)) & (tang < (0.05 if o in ("cloak", "cape") else 0.016)) & ((N * Ny).sum(1) > 0.1)
            hid |= ok & (db > MARGIN.get(o, 0.05))
        k = ~hid[F].all(1)
        if k.sum() < len(F):
            print(f"   {n}: {len(F) - k.sum()} of {len(F)} hidden tris dropped")
        for a in ("F", "uv", "pid"):
            g[n][a] = g[n][a][k]


def curvature(x, F):
    N = vnormals(x, F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    n = len(x)
    c = np.maximum(np.bincount(e[:, 0], minlength=n), 1)[:, None]
    avg = lambda q: np.stack([np.bincount(e[:, 0], q[e[:, 1], k], n) for k in range(q.shape[1])], 1) / c
    d = x - avg(x)
    l2 = np.bincount(e[:, 0], ((x[e[:, 0]] - x[e[:, 1]]) ** 2).sum(1), n) / c[:, 0]
    H = (d * N).sum(1) / np.maximum(l2, 1e-9) * 4
    for _ in range(2):
        H = 0.5 * H + 0.5 * avg(H[:, None])[:, 0]
    return H


def ambient(xs, Fs, dirs=110, res=760, bias=0.007):
    """Sky visibility per vertex, from many depth pictures."""
    x = np.vstack(xs); F = np.vstack([f + o for f, o in zip(Fs, np.r_[0, np.cumsum([len(q) for q in xs])[:-1]])])
    N = np.vstack([vnormals(a, b) for a, b in zip(xs, Fs)])
    c = 0.5 * (x.min(0) + x.max(0)); R = np.linalg.norm(x - c, axis=1).max() * 1.02
    k = np.arange(dirs) + 0.5
    ph, th = np.arccos(1 - 2 * k / dirs), np.pi * (1 + 5 ** 0.5) * k
    d = np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)
    w = 0.35 + 0.65 * np.clip(d[:, 2] * 0.5 + 0.5, 0, 1)
    acc, tot = np.zeros(len(x)), np.zeros(len(x))
    for a, ww in zip(d, w):
        if a[2] < -0.75:
            continue
        r = unit(np.cross(a, [0.1, 0.2, 1.0])); u = np.cross(r, a)
        q = x - c
        P = np.stack([(q @ r / R * 0.5 + 0.5) * res, (q @ u / R * 0.5 + 0.5) * res, -(q @ a)], 1)
        _, _, zb = raster(P, F, res, res)
        i, j = np.clip(P[:, 0].astype(int), 0, res - 1), np.clip(P[:, 1].astype(int), 0, res - 1)
        vis = P[:, 2] < zb[j, i] + bias + 0.006 * (1 - np.abs(N @ a))
        cs = np.clip(N @ a, 0, 1)
        acc += cs * vis * ww; tot += cs * ww
    ao = acc / np.maximum(tot, 1e-6)
    out, o = [], 0
    for q in xs:
        out.append(ao[o:o + len(q)]); o += len(q)
    return out


# ---------------------------------------------------------------- cards that share one little picture
def ref_quads(w, h, n=1):
    """Flat reference quads (n strips stacked in v); the picture is painted on these, every card copies their UVs."""
    x, F, uv = [], [], []
    for k in range(n):
        q = np.array([[0, k * h], [w, k * h], [w, (k + 1) * h], [0, (k + 1) * h]])
        o = len(x) * 4
        x.append(np.column_stack([q[:, 0], np.zeros(4), q[:, 1]]))
        F += [[o, o + 1, o + 2], [o, o + 2, o + 3]]; uv += [q[[0, 1, 2]], q[[0, 2, 3]]]
    return np.concatenate(x), np.array(F), np.array(uv)


def tufts(g, n, seed=4, L=0.036, W=0.022):
    """Curled locks over a sheepskin, thickest along its edges."""
    rng = np.random.default_rng(seed)
    x, F = g["bind"], g["F"]
    N = vnormals(x, F)
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
    u, c = np.unique(e, axis=0, return_counts=True)
    bd = np.unique(u[c == 1])
    ar = np.linalg.norm(np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]), axis=1)
    db = cKDTree(x[bd]).query(x[F].mean(1))[0]
    pr = ar * (1 + 5 * np.exp(-(db / 0.018) ** 2)); pr /= pr.sum()
    f = rng.choice(len(F), n, p=pr)
    b = rng.dirichlet([1, 1, 1], n)
    mix = lambda q: np.einsum("nk,nkd->nd", b, q[F[f]])
    P, Nn, Wt = mix(x), unit(mix(N)), mix(g["W"])
    # locks lie down the pattern (away from the neck), outwards near the edge
    cen = x[bd][cKDTree(x[bd]).query(P)[1]] - P
    dv = np.einsum("nk,nkd->nd", np.tile([1 / 3] * 3, (n, 1)), x[F[f]])
    down = np.array([0, 0, -1.0]) + 0.0 * dv
    near = np.exp(-(np.linalg.norm(cen, axis=1) / 0.02) ** 2)[:, None]
    d = down * (1 - near) + unit(cen) * near * 1.3 + rng.normal(0, 0.38, (n, 3))
    d = unit(d - Nn * (d * Nn).sum(1, keepdims=True))
    s = np.cross(Nn, d)
    sc = rng.uniform(0.7, 1.25, n)[:, None]
    X, V = [], []
    for t, h in ((0.0, 0.0002), (0.5, 0.0062), (1.0, 0.0040)):
        c = P + d * (t - 0.18) * L * sc + Nn * (h * sc + rng.uniform(0, 0.0025, (n, 1)))
        for sg in (-0.5, 0.5):
            X.append(c + s * sg * W * sc); V.append(unit(Nn + d * (t - 0.4) * 0.30 + s * sg * 0.35))
    X, V = np.stack(X, 1), np.stack(V, 1)                # n, 6, 3
    k = rng.integers(0, 4, n)
    q = np.array([[0, 2, 3], [0, 3, 1], [2, 4, 5], [2, 5, 3]])
    uc = np.array([[t * L, (sg + 0.5) * W] for t in (0, 0.5, 1) for sg in (-0.5, 0.5)])
    xr, Fr, ur = ref_quads(L, W, 4)
    F2 = np.concatenate([Fr, (q[None] + 6 * np.arange(n)[:, None, None]).reshape(-1, 3) + len(xr)])
    uv = np.concatenate([ur, (uc[q][None] + np.stack([0 * k, k * W], 1)[:, None, None]).reshape(-1, 3, 2)])
    Wr = np.zeros((len(xr), Wt.shape[1])); Wr[:, 0] = 1
    return agree(dict(x=np.vstack([xr, X.reshape(-1, 3)]), F=F2, uv=uv, W=np.vstack([Wr, np.repeat(Wt, 6, 0)]), vn=np.vstack([np.tile([0, -1.0, 0], (len(xr), 1)), V.reshape(-1, 3)]), ref=8))


def fringe(g, length, step=2, strip=0.08, out=1.0, only=None, sag=0.0):
    """A strip of hair or loose threads along the open edges."""
    x, F, WW = g["bind"], g["F"], g["W"]
    N = vnormals(x, F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, inv, c = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    e = e[c[inv.ravel()] == 1]
    if "rim" in g:
        ok = np.zeros(len(x), bool); ok[g["rim"]] = True
        e = e[ok[e].all(1)]
    nxt = dict(zip(e[:, 0].tolist(), e[:, 1].tolist()))
    X, Fo, U, V, Wt = [], [], [], [], []
    xr, Fr, ur = ref_quads(strip, length)
    left = set(nxt)
    o = len(xr)
    while left:
        a = left.pop(); loop = [a]
        while nxt.get(loop[-1]) in left:
            loop.append(nxt[loop[-1]]); left.discard(loop[-1])
        loop = loop[::step] + ([loop[0]] if nxt.get(loop[-1]) == loop[0] else [])
        if len(loop) < 4:
            continue
        L = np.array(loop)
        P = x[L]
        if only is not None and not only(P.mean(0)):
            continue
        T = unit(np.gradient(P, axis=0))
        O = -unit(np.cross(N[L], T))                      # away from the cloth
        tip = P + O * length * out + N[L] * 0.0004 + np.array([0, 0, -1.0]) * length * sag
        rt = P - O * 0.0012 + N[L] * 0.0006
        n = len(L)
        ds = np.linalg.norm(np.diff(P, axis=0), axis=1)
        s0 = np.r_[0, np.cumsum(ds)][:-1]
        u0 = np.mod(s0, strip); u0 = np.minimum(u0, np.maximum(strip - ds, 0)); u1 = np.minimum(u0 + ds, strip)
        X += [rt, tip]; V += [N[L], N[L]]; Wt += [WW[L], WW[L]]
        i = np.arange(n - 1)
        Fo.append(np.stack([o + i, o + i + 1, o + n + i + 1], 1)); U.append(np.stack([np.column_stack([u0, 0 * u0]), np.column_stack([u1, 0 * u0]), np.column_stack([u1, 0 * u0 + length])], 1))
        Fo.append(np.stack([o + i, o + n + i + 1, o + n + i], 1)); U.append(np.stack([np.column_stack([u0, 0 * u0]), np.column_stack([u1, 0 * u0 + length]), np.column_stack([u0, 0 * u0 + length])], 1))
        o += 2 * n
    if not X:
        return None
    Wr = np.zeros((4, WW.shape[1])); Wr[:, 0] = 1
    return agree(dict(x=np.vstack([xr] + X), F=np.vstack([Fr] + Fo), uv=np.concatenate([ur] + U), W=np.vstack([Wr] + Wt), vn=np.vstack([np.tile([0, -1.0, 0], (4, 1))] + V), ref=2))


def agree(q):
    """Turn round every card triangle whose winding disagrees with its shading normal (it would shade black)."""
    x, F = q["x"], q["F"]
    s = (np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]) * q["vn"][F].mean(1)).sum(1) < 0
    s[:q["ref"]] = False
    q["F"] = np.where(s[:, None], F[:, ::-1], F); q["uv"] = np.where(s[:, None, None], q["uv"][:, ::-1], q["uv"])
    return q


# ---------------------------------------------------------------- charts
def make_charts(parts):
    """parts: dict(name, x, F, uv(m,3,2 metres), isl(m,), dens). Splits long strips; returns the chart list and per part chart ids."""
    ch = []
    for pi, p in enumerate(parts):
        if p.get("ref"):            # cards: only the reference quads get a place
            p["chart"] = np.full(len(p["F"]), len(ch), np.int64)
            u = p["uv"][:p["ref"]]
            ch.append(dict(part=pi, lo=u.reshape(-1, 2).min(0), hi=u.reshape(-1, 2).max(0), dens=p["dens"], m=np.arange(p["ref"])))
            continue
        isl = p["isl"].astype(np.int64).copy()
        c = p["uv"].mean(1)
        for i in np.unique(isl):
            m = isl == i
            for ax in (0, 1):
                lo, hi = p["uv"][m][..., ax].min(), p["uv"][m][..., ax].max()
                if hi - lo > 0.62 and p.get("gear"):
                    n = int(np.ceil((hi - lo) / 0.5))
                    isl[m] = isl[m] * 100 + np.minimum(((c[m][:, ax] - lo) / (hi - lo) * n).astype(int), n - 1) + 1
        _, isl = np.unique(isl, return_inverse=True)
        p["chart"] = np.zeros(len(isl), np.int64)
        for i in range(isl.max() + 1):
            m = isl == i
            p["chart"][m] = len(ch)
            u = p["uv"][m]
            ch.append(dict(part=pi, lo=u.reshape(-1, 2).min(0), hi=u.reshape(-1, 2).max(0), dens=p["dens"], m=np.nonzero(m)[0]))
    return ch


def pack(parts, ch, size=4096, G=1024, pad=1):
    """Tightest scale at which every chart fits, placing real shapes (not boxes) from big to small."""
    area = 0
    for c in ch:
        p = parts[c["part"]]
        u = p["uv"][c["m"]] * c["dens"]
        c["area"] = 0.5 * np.abs(np.cross(u[:, 1] - u[:, 0], u[:, 2] - u[:, 0])).sum()
        area += c["area"]
    order = sorted(range(len(ch)), key=lambda i: -ch[i]["area"] - 0.02 * np.ptp([ch[i]["lo"], ch[i]["hi"]], axis=0).max() ** 2)
    s = np.sqrt(0.84 / area)            # atlas widths per metre
    while True:
        occ = np.zeros((G, G), np.float32)
        ok = True
        for i in order:
            c = ch[i]
            p = parts[c["part"]]
            u0 = (p["uv"][c["m"]] - c["lo"]) * c["dens"] * s * G
            best = None
            wh = (c["hi"] - c["lo"]) * c["dens"] * s * G
            small = wh.min() < 26 or c["area"] * s * s * G * G < 2200
            for r in ((0, 1) if small else (0, 1, 2, 3)):
                q = u0.copy()
                for _ in range(r):
                    q = np.stack([-q[..., 1], q[..., 0]], -1)
                q = q - q.reshape(-1, 2).min(0)
                w, h = np.ceil(q.reshape(-1, 2).max(0)).astype(int) + 1 + 2 * pad
                if w >= G or h >= G:
                    continue
                if small:
                    I = np.zeros((G + 1, G + 1)); I[1:, 1:] = occ.cumsum(0).cumsum(1)
                    free = (I[h:, w:] - I[:-h, w:] - I[h:, :-w] + I[:-h, :-w]) < 0.5
                    mask = np.ones((h, w), bool)
                else:
                    V = np.column_stack([q.reshape(-1, 2) + pad, np.zeros(q.shape[0] * 3)])
                    t, _, _ = raster(V, np.arange(len(V)).reshape(-1, 3), h, w)
                    mask = binary_dilation(t >= 0, np.ones((3, 3)), iterations=pad)
                    free = fftconvolve(occ, mask[::-1, ::-1].astype(np.float32), mode="valid") < 0.5
                if not free.any():
                    continue
                yy, xx = np.nonzero(free)
                k = np.argmin(yy * 1.0 + h * 0.5 + xx * 0.002 + (0.35 * max(0, w - h) * 0))
                cost = yy[k] + h
                if best is None or cost < best[0]:
                    best = (cost, xx[k], yy[k], r, mask, q)
            if best is None:
                ok = False
                break
            _, x, y, r, mask, q = best
            occ[y:y + mask.shape[0], x:x + mask.shape[1]] += mask
            c["place"] = ((q + pad + [x, y]) / G)
        if ok:
            break
        s *= 0.965
    for p in parts:
        p["at"] = np.zeros((len(p["F"]), 3, 2))
    for c in ch:
        p = parts[c["part"]]
        p["at"][c["m"]] = c["place"]
        if p.get("ref"):
            A, *_ = np.linalg.lstsq(np.column_stack([p["uv"][c["m"]].reshape(-1, 2), np.ones(3 * len(c["m"]))]), c["place"].reshape(-1, 2), rcond=None)
            p["at"] = (np.column_stack([p["uv"].reshape(-1, 2), np.ones(3 * len(p["F"]))]) @ A).reshape(-1, 3, 2)
    fill = area * s * s
    print(f"   atlas: {len(ch)} charts, {area:.2f} m2, {s * size / 100:.1f} px/cm, fill {fill:.2f}", flush=True)
    return s


GEARCOL = dict(leather=(0.24, 0.155, 0.10), thong=THONG, cord=CORD, horn=(0.70, 0.60, 0.44), wood=(0.36, 0.25, 0.16), sealfloat=(0.27, 0.215, 0.165), belt=None, tab=RED)


def geo(cid):
    t0 = time.time()
    D = Dresser(cid)
    D.use_real_head()
    g = load_drape(cid)
    if "jerkin" in g:
        round_hem(g["jerkin"])
    if "apron" in g:                                  # its top is folded in behind the belt
        m = g["apron"]
        pan = np.zeros(len(m["x"]), int); pan[m["F"].ravel()] = np.repeat(m["pid"], 3)
        trim(m, D.B.L["waist_z"] - 0.012 + 0.004 - m["bind"][:, 2], pan, 0.0095)
    if "mask" in g:                                   # nose and mouth only: the eyes stay free
        m = g["mask"]
        pan = np.zeros(len(m["x"]), int); pan[m["F"].ravel()] = np.repeat(m["pid"], 3)
        trim(m, D.B.L["nose_z"] + 0.0225 - m["bind"][:, 2], pan, 0.008)
    if "hood" in g:
        snug(g["hood"], D)
    refit(cid, D, g)
    for q in g.values():                              # the real edges, before hidden cloth is cut away
        q["rim"] = np.unique(rim_edges(q["F"]))
        q["rimx"] = q["bind"][q["rim"]].copy()
    if "cape" in g:                                   # straps that run up inside the hood's cape end there
        c = g["cape"]
        n0 = D.B.H("neck_01")
        az = lambda p: np.arctan2(p[:, 0] - n0[0], n0[1] - p[:, 1])
        h = c["rimx"][c["rimx"][:, 2] < np.median(c["bind"][:, 2])]
        t = cKDTree(np.column_stack([np.cos(az(h)), np.sin(az(h))]))
        for n in ("sash", "bandolier"):
            if n in g:
                p = g[n]["bind"][g[n]["F"]].mean(1)
                k = p[:, 2] < h[t.query(np.column_stack([np.cos(az(p)), np.sin(az(p))]))[1], 2] + 0.085
                for q in ("F", "uv", "pid"):
                    g[n][q] = g[n][q][k]
    K = dress_kit(cid, D, g)
    press(K, g)
    cinch(K, g, D)
    off_skull(K, D)
    over_all(K, g, D)
    cull(g, D)
    lk = LOOK[cid]
    spec = CAST[cid]
    parts = []
    for n, q in g.items():
        mat, col, opt, dens = "wadmal", lk["tunic"], dict(weave=lk["weave"]), 1.0
        if n == "coat":
            mat = "quilt"
        elif n == "breeks":
            col, dens = lk["breeks"], 0.8
            opt = dict(weave="twill")
        elif n == "jerkin":
            mat, col = "hide", HIDE
        elif n == "mail":
            mat, col, dens = "mail", (0.4,) * 3, 1.25
            opt = dict(under=(np.asarray(M.lin(lk["tunic"])) * 0.22).tolist())
        elif n == "aventail":
            mat, col, dens = "mail", (0.4,) * 3, 1.35
            opt = dict(alpha=1)
        elif n == "sash":
            col = lk["sash"]; opt = dict(weave="linen" if cid == "tiund_thrownetter" else "twill", mud=0, grime=0.55)
        elif n == "bandolier":
            mat, col = "leather", (0.21, 0.14, 0.095)
            opt = dict(mud=0)
        elif n in ("hood", "cape"):
            mat, col = "sealfur", (0.70, 0.635, 0.53)
            dens = 1.1
        elif n == "cloak":
            if spec["faction"] == "islander" and cid == "islander_oldman":
                mat, col, opt = "fleece", (0.73, 0.66, 0.54), {}
            else:
                col, opt = lk["cloak"], dict(weave="herring", scale=1.15, mud=0)
        elif n == "kerchief":
            mat, col, opt, dens = "linen", lk["kerchief"], dict(mud=0), 1.1
        elif n == "apron":
            mat, col, opt = "apron", lk["apron"], dict(weave="hessian")
        elif n == "mask":
            mat, col, dens = "felt", (0.36, 0.35, 0.325), 1.4
        parts.append(dict(name=n, x=q["bind"], F=q["F"], uv=q["uv"], isl=q["pid"], W=q["W"], mat=mat, col=col, opt=opt, dens=dens, edges=q["edges"], panels=[str(p) for p in q["panels"]], thick=q["thick"], gear=False, cloth=True, rimx=q["rimx"]))
    for q in K.parts:
        m = q["mat"]
        col = q["col"] or GEARCOL.get(m) or (0.5, 0.5, 0.5)
        opt, dens, mat = {}, 1.0, m
        if m == "belt":
            mat, col, opt = "leather", lk["belt"], dict(belt=1, mud=0.2)
        elif m == "wrap":
            mat, col, opt = "wadmal", lk["wrap"], dict(weave="twill", scale=0.9, wrap=1, hem=0.12)
        elif m == "garter":
            mat, col, opt = "band", (0.45, 0.19, 0.12) if spec["faction"] == "islander" else (0.50, 0.45, 0.36), dict(col2=(0.62, 0.55, 0.42))
        elif m == "cord_wrap":
            mat, col, opt = "cord", (0.40, 0.335, 0.25), dict(circ=0.0105, lay=0.0085, scuff=1)
        elif m == "line":
            mat, col, opt = "cord", q["col"], dict(circ=0.0276, lay=0.016)
        elif m == "cord":
            mat, opt = "cord", dict(circ=0.018, lay=0.010)
        elif m == "shoe":
            mat = "shoe"
            c = next(i for i in spec["outfit"] if i["r"] == "shoes")
            fur = c["kind"] == "boot" and c["c"] == "seal"
            col = (0.42, 0.37, 0.30) if fur else (0.215, 0.145, 0.10) if c["c"] == "leather_dark" else (0.31, 0.205, 0.135)
            opt = dict(fur=fur, shoe=1, spots=0.7)
        elif m == "nal":
            col = lk.get("cap", (0.5, 0.2, 0.14))
        elif m == "yarn":
            col = (0.62, 0.57, 0.48)
        elif m == "sash":
            mat, col, opt = "wadmal", lk["sash"], dict(weave="linen" if cid == "tiund_thrownetter" else "twill", mud=0)
        elif m == "kerchief":
            mat, col, opt = "linen", lk["kerchief"], dict(mud=0)
        elif m == "linen":
            col = (0.64, 0.585, 0.485); opt = dict(mud=0, plain=1)
        elif m == "hose":
            mat, col, opt = "wadmal", (0.30, 0.27, 0.235), dict(weave="twill", scale=0.7)
        elif m == "hide":
            mat, col = "hide", HIDE
        elif m == "tab":
            mat, opt = "wadmal", dict(weave="twill", mud=0, salt=0)
        elif m == "sealfloat":
            mat = "float"
        if q["name"].startswith("cap"):
            dens = 1.15
        e = q["x"][q["F"]]
        parts.append(dict(name=q["name"], x=q["x"], F=q["F"], uv=q["uv"], isl=np.zeros(len(q["F"]), int), W=q["W"], mat=mat, col=col, opt=opt, dens=dens, edges=None, gear=True, cloth=False, thick=0))
    def cards(q, name, mat, col, opt, dens):
        if q is not None:
            parts.append(dict(name=name, x=q["x"], F=q["F"], uv=q["uv"], isl=np.zeros(len(q["F"]), int), W=q["W"], mat=mat, col=col, opt=opt, dens=dens, edges=None, gear=True, cloth=False, thick=0, ref=q["ref"], vn=q["vn"]))
    for n, q in g.items():
        if n == "cloak" and cid == "islander_oldman":
            cards(tufts(q, 2600), "tuft_cloak", "tuft", (0.75, 0.68, 0.56), {}, 2.2)
        elif n in ("hood", "cape"):
            cards(fringe(q, 0.011, 1), "fringe_" + n, "hairs", (0.60, 0.54, 0.45), dict(len=0.011), 4.0)
        elif n in ("coat", "tunic", "kirtle", "cloak", "sash", "apron", "kerchief"):
            c = next(p["col"] for p in parts if p["name"] == n)
            ln = 0.007 if n in ("sash", "cloak") else 0.0045
            cards(fringe(q, ln, 2), "fringe_" + n, "fray", c, dict(len=ln), 3.0)
    parts = [p for p in parts if len(p["F"])]
    ao = ambient([p["x"] for p in parts] + [D.B.co], [p["F"] for p in parts] + [D.B.tri])
    for p, a in zip(parts, ao):
        p["ao"] = a if not p.get("ref") else np.ones(len(a))
        p["cv"] = curvature(p["x"], p["F"])
    ch = make_charts(parts)
    s = pack(parts, ch)
    L = D.B.L
    info = dict(waist=L["waist_z"], shoulder=L["shoulder_z"], neck=(D.B.H("neck_01") + [0, 0.01, 0.0]).tolist(), mouth=[0, L["nose_y"] + 0.0, L["nose_z"] - 0.045], ankle_x=abs(D.B.H("foot_l")[0]), ankle_y=float(D.B.H("foot_l")[1]), scale=s)
    os.makedirs(GEO, exist_ok=True)
    d = dict(n=len(parts), info=json.dumps(info), meta=json.dumps([{k: p[k] for k in ("name", "mat", "col", "opt", "dens", "gear", "cloth", "thick")} | dict(ref=p.get("ref", 0)) | dict(edges=p["edges"], panels=p.get("panels")) for p in parts], default=lambda o: np.asarray(o).tolist()))
    for i, p in enumerate(parts):
        for k in ("x", "F", "uv", "at", "W", "ao", "cv", "chart", "isl"):
            d[f"{i}.{k}"] = p[k]
        if p.get("ref"):
            d[f"{i}.vn"] = p["vn"]
        if p.get("rimx") is not None:
            d[f"{i}.rim"] = p["rimx"]
    np.savez_compressed(os.path.join(GEO, cid + ".npz"), **d)
    tot = {}
    for p in parts:
        k = p["name"].rstrip("0123456789").split("_")[0]
        tot[k] = tot.get(k, 0) + len(p["F"])
    print(f"[geo] {cid} {sum(len(p['F']) for p in parts)} tris, gear {sum(len(p['F']) for p in parts if p['gear'])}: {tot}  {time.time() - t0:.0f} s", flush=True)
    look([(D.B.co, D.B.tri)] + [(p["x"], p["F"], np.tile(np.clip(M.srgb(M.lin(p["col"])), 0, 1), (len(p["x"]), 1)) * (0.35 + 0.65 * p["ao"][:, None])) for p in parts], os.path.join(GEO, cid + ".png"), views=(-25, 30, 180), size=(640, 1000))


# ---------------------------------------------------------------- painting
def paint(cid, size=int(os.environ.get("OUTFIT_RES", 4096))):
    t0 = time.time()
    clock = {}
    z = np.load(os.path.join(GEO, cid + ".npz"))
    meta, info = json.loads(str(z["meta"])), json.loads(str(z["info"]))
    info["neck"], info["mouth"] = np.array(info["neck"]), np.array(info["mouth"])
    s = info["scale"]
    ALB = np.zeros((size, size, 3), np.float32); ORM = np.zeros((size, size, 3), np.float32); NO = np.zeros((size, size, 3), np.float32)
    AL = np.ones((size, size), np.float32); COV = np.zeros((size, size), bool)
    masked = []
    for i, m in enumerate(meta):
        x, F, uv, at, ao, cv, chart = (z[f"{i}.{k}"] for k in ("x", "F", "uv", "at", "ao", "cv", "chart"))
        isl = z[f"{i}.isl"]
        x = x.astype(np.float64)
        N = vnormals(x, F)
        # surface directions of the cloth's own u and v
        e1, e2 = x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]
        d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
        Tu = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det; Tv = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det
        ar = np.abs(det)
        for c in np.unique(chart):
            k = np.nonzero(chart == c)[0]
            if m["ref"]:
                k = k[:m["ref"]]
            f = F[k]
            vs, inv = np.unique(f, return_inverse=True)
            f2 = inv.reshape(-1, 3)
            tu, tv = np.zeros((len(vs), 3)), np.zeros((len(vs), 3))
            for q in range(3):
                np.add.at(tu, f2[:, q], Tu[k] * ar[k]); np.add.at(tv, f2[:, q], Tv[k] * ar[k])
            # corners as own vertices (a gear chart may wrap onto itself)
            A = at[k].reshape(-1, 2) * size
            lo = np.maximum(np.floor(A.min(0)).astype(int) - 6, 0); hi = np.minimum(np.ceil(A.max(0)).astype(int) + 6, size)
            w, h = hi - lo
            V = np.column_stack([A - lo, np.zeros(len(A))])
            FF = np.arange(len(A)).reshape(-1, 3)
            tid, ba, _ = raster(V, FF, h, w)
            if not (tid >= 0).any():
                continue
            fl = f2.ravel()
            at_ = np.concatenate([uv[k].reshape(-1, 2), x[vs][fl], unit(N[vs])[fl], unit(tu)[fl], unit(tv)[fl], ao[vs][fl][:, None], cv[vs][fl][:, None]], 1)
            I, mk = interp(tid, ba, FF, at_)
            # extend the fields a few texels past the edge so gradients and borders are clean
            ii = distance_transform_edt(~mk, return_distances=False, return_indices=True)
            I = I[ii[0], ii[1]]
            px = 1.0 / (s * m["dens"] * size)
            ds = dict(d_open=None, s_open=None, d_seam=None, s_seam=None, d_lace=None, s_lace=None)
            U = I[..., :2].astype(np.float64)
            if m["edges"]:
                pn = m["panels"][int(isl[k[0]])]
                for kind, key in (("open", "open"), ("seam", "seam"), ("lace", "lace")):
                    pts, ss, off = [], [], 0.0
                    for e, (poly, kd) in m["edges"].items():
                        if e.split("/")[0] != pn or (kd != kind and not (kind == "open" and kd == "lace")):
                            continue
                        poly = np.array(poly)
                        l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]
                        n = max(2, int(l[-1] / 0.0012))
                        t = np.linspace(0, l[-1], n)
                        pts.append(np.stack([np.interp(t, l, poly[:, 0]), np.interp(t, l, poly[:, 1])], 1)); ss.append(t + off); off += l[-1] + 0.1
                    if pts:
                        d, j = cKDTree(np.vstack(pts)).query(U.reshape(-1, 2), workers=6, distance_upper_bound=0.06)
                        S = np.r_[np.concatenate(ss), 0.0]
                        ds["d_" + key] = np.minimum(d, 0.06).reshape(h, w).astype(np.float32); ds["s_" + key] = S[j].reshape(h, w).astype(np.float32)
            elif m["mat"] in ("leather", "hide", "wadmal", "linen") and m["gear"]:
                # straps, wraps and patches: the long sides are cut edges
                Um = uv[np.isin(np.arange(len(uv)), np.nonzero(isl == isl[k[0]])[0])].reshape(-1, 2)
                v0, v1 = Um[:, 1].min(), Um[:, 1].max()
                if v1 - v0 < 0.30:
                    ds["d_open"] = np.minimum(U[..., 1] - v0, v1 - U[..., 1]).clip(0).astype(np.float32); ds["s_open"] = U[..., 0].astype(np.float32)
            seed = (sum(map(ord, cid)) + i * 7) % 97
            p = M.Px(uv=U, P=I[..., 2:5].astype(np.float64), N=unit(I[..., 5:8]), ao=np.clip(I[..., 14], 0, 1), curv=I[..., 15], px=px, col=m["col"], opt=m["opt"], seed=seed, info=info, **ds)
            tc = time.time()
            a, r, me, hh, al = M.MATS[m["mat"]](p)
            clock[m["mat"]] = clock.get(m["mat"], 0) + time.time() - tc
            r, me, hh = (np.broadcast_to(np.asarray(q, np.float32), (h, w)) for q in (r, me, hh))
            if m["opt"].get("wrap"):         # shade where the next turn laps over
                pass
            # normal: the drape's own, bent by the height field. Heights are over the chart's (u, v) in metres
            gy, gx = np.gradient(hh.astype(np.float64), px)
            # chart texel axes in pattern (u, v): solve from the placement
            Ac = at[k].reshape(-1, 2); Uc = uv[k].reshape(-1, 2)
            J, *_ = np.linalg.lstsq(np.column_stack([Uc, np.ones(len(Uc))]), Ac, rcond=None)      # atlas = uv @ J
            R = unit(J[:2])                                                                         # d(atlas xy) per du, dv
            gu = gx * R[0, 0] + gy * R[0, 1]; gv = gx * R[1, 0] + gy * R[1, 1]
            gu, gv = np.clip(gu, -2.2, 2.2), np.clip(gv, -2.2, 2.2)
            n = p.N - I[..., 8:11] * gu[..., None]
            tv3 = np.cross(p.N, I[..., 8:11])
            sgn = np.sign((np.cross(tu, tv) * N[vs]).sum()) or 1.0
            n = unit(n - tv3 * sgn * gv[..., None])
            # small-scale occlusion from the height field
            cav = np.clip((gaussian_filter(hh.astype(np.float32), 0.0035 / px) - hh) / 0.0022, 0, 1)
            occ = p.ao * (1 - 0.45 * cav)
            sl = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
            ALB[sl][mk] = np.clip(a, 0.012, 0.80)[mk]
            ORM[sl][mk] = np.stack([0.25 + 0.75 * occ, np.clip(r, 0.05, 1), np.clip(me, 0, 1)], -1)[mk]
            NO[sl][mk] = n[mk]
            if al is not None:
                AL[sl][mk] = al[mk]
                if i not in masked:
                    masked.append(i)
            COV[sl] |= mk
        if time.time() - t0 > 60 and i % 20 == 0:
            print(f"   painted {i}/{len(meta)}", flush=True)
    dist, ii = distance_transform_edt(~COV, return_indices=True)
    near = dist < 14
    ii = (np.where(near, ii[0], 0), np.where(near, ii[1], 0))
    fill = lambda q, v: np.where(near[..., None] if q.ndim == 3 else near, q[ii], v)
    mean = ALB[COV].mean(0)
    ALB, ORM, NO, AL = fill(ALB, mean), fill(ORM, [1, 0.8, 0]), fill(NO, [0, 0, 1.0]), fill(AL, 1.0)
    # into the tangent space of the low mesh
    q = np.load(os.path.join(GEO, cid + "_low.npz"))
    A = q["uv"].reshape(-1, 2) * size
    nl, tl, sg = q["n"].reshape(-1, 3), q["t"].reshape(-1, 3), q["s"].reshape(-1, 1)
    use = q["bake"]                                     # hem linings share the outside's texels
    FF = np.arange(len(A)).reshape(-1, 3)[use]
    tid, ba, _ = raster(np.column_stack([A, np.zeros(len(A))]), FF, size, size)
    I, mk = interp(tid, ba, FF, np.concatenate([nl, tl, sg], 1))
    d2, i2 = distance_transform_edt(~mk, return_indices=True)
    k = d2 < 14
    I = I[np.where(k, i2[0], 0), np.where(k, i2[1], 0)]
    n, t = unit(I[..., :3]), I[..., 3:6]
    t = unit(t - n * (t * n).sum(-1, keepdims=True))
    b = np.cross(n, t) * np.sign(I[..., 6:7])
    T = np.stack([(NO * t).sum(-1), (NO * b).sum(-1), (NO * n).sum(-1)], -1)
    T[..., 2] = np.maximum(T[..., 2], 0.05)
    T = np.where(k[..., None], unit(T), [0, 0, 1.0])
    os.makedirs(os.path.join(OUT, "textures"), exist_ok=True)
    f = lambda k_: os.path.join(OUT, "textures", f"{cid}_outfit_{k_}.png")
    u8 = lambda a_: (np.clip(a_, 0, 1) * 255 + 0.5).astype(np.uint8)
    flip = lambda a_: a_[::-1]                          # v runs up
    base = u8(M.srgb(ALB))
    if masked:
        base = np.dstack([base, u8(AL)])
    Image.fromarray(flip(base)).save(f("BaseColor"), compress_level=4)
    Image.fromarray(flip(u8(ORM))).save(f("ORM"), compress_level=4)
    Image.fromarray(flip(u8(T * 0.5 + 0.5))).save(f("Normal"), compress_level=4)
    json.dump(dict(masked=[meta[i]["name"] for i in masked], px_cm=round(s * size / 100, 1), albedo_mean=ALB[COV].mean(0).round(3).tolist()), open(os.path.join(GEO, cid + "_paint.json"), "w"))
    print(f"[paint] {cid} {time.time() - t0:.0f} s, covered {COV.mean():.2f}, mean albedo {ALB[COV].mean(0).round(3)}, { {k: round(v) for k, v in clock.items()} }", flush=True)


if __name__ == "__main__":
    for c in sys.argv[2:]:
        try:
            dict(geo=geo, paint=paint)[sys.argv[1]](c)
        except Exception:
            import traceback
            traceback.print_exc()
