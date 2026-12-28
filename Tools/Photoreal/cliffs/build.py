"""Build one piece: python3 build.py <name> [--h 0.1] [--res 8192] [--quick]   (through bl.py --cmd)"""
import argparse
import io
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import torch
from PIL import Image
from scipy import ndimage as ndi

import glb
import lib
import mesh as M
import paint as PT
import pieces
import turf as TF
from detail import OUT as DET
from detail import srgb
from geo import DEV, Grid, Rock, largest, nz, surface_nets

T0 = time.time()
OUTDIR = os.path.join(lib.ROOT, "Data/Photoreal/Cliffs")


def log(*a):
    print(f"{time.time() - T0:6.1f}", *a, flush=True)


def reduce(v, f, target):
    """Quadric simplification (the fast-simplification package, MIT): the voxels' triangles go where the shape needs them."""
    if len(f) <= target:
        return v, f
    import fast_simplification as fs
    P, F = fs.simplify(v.astype("f4"), f.astype("i4"), target_count=int(target), agg=4)[:2]
    P, F = M.compact(P.astype("f4"), F.astype("i4"))
    F = M.outside(P, F, 1e-4)
    n, a = M.face_n(P, F)
    return M.compact(P, F[a > 1e-9])


def debris(S, lo, h, blocks, rng):
    """Fallen blocks: joint-bounded lumps with knocked-off corners, laid into the volume."""
    n = np.array(S.shape)
    for c, size, rot in blocks:
        r = np.linalg.norm(size) * .62 + .3
        a = np.maximum(np.floor((np.array(c) - r - lo) / h).astype(int), 0)
        b = np.minimum(np.ceil((np.array(c) + r - lo) / h).astype(int), n)
        if (b <= a).any():
            continue
        g = np.stack(np.meshgrid(*[np.arange(p, q) * h + o for p, q, o in zip(a, b, lo)], indexing="ij"), -1).astype("f4") - np.array(c, "f4")
        g = g @ rot
        g = g + .05 * np.sin(g[..., [1, 2, 0]] * 2.3 + c[0])
        d = (np.abs(g) - np.array(size) / 2).max(-1)
        for _ in range(7):
            u = rng.normal(size=3)
            u /= np.linalg.norm(u)
            sup = (np.abs(u) * np.array(size) / 2).sum()
            d = np.maximum(d, g @ u.astype("f4") - sup * rng.uniform(.55, .85))
        w = S[a[0]:b[0], a[1]:b[1], a[2]:b[2]]
        np.minimum(w, np.clip(d, -.6, .6), out=w)
    return S


def rotm(rng, tilt=.35):
    from scipy.spatial.transform import Rotation as Ro
    return Ro.from_euler("zxy", [rng.uniform(0, 6.28), rng.normal() * tilt, rng.normal() * tilt]).as_matrix().astype("f4")


def interp(at, f, w):
    return (at[f] * (w if at.ndim == 1 else w[..., None])).sum(1)


def jpg(a, q, sub=0):
    b = io.BytesIO()
    Image.fromarray(a).save(b, "JPEG", quality=q, subsampling=sub)
    return b.getvalue()


def bake(P, N, F, uvm, ch, lab_v, kind_f, attrs, rock, clim, look, res, scale, lo_c, pos):
    """All maps of the piece. kind_f: 0 rock, 1 turf per face."""
    uvp = (uvm - lo_c[ch]) * scale + pos[ch]
    fid = M.raster(uvp, F, res).view(-1)
    idx = nz(fid >= 0)
    log(f"texels {len(idx) / 1e6:.1f} M ({len(idx) / res / res:.2f})")
    t = lambda a, d=torch.float32: torch.tensor(np.asarray(a), dtype=d, device=DEV)
    tuv, tF, tP, tN, tU = t(uvp), t(F, torch.long), t(P), t(N), t(UV1 := attrs.pop("uv1"))
    tA = {k: t(v) for k, v in attrs.items()}
    tk = t(kind_f, torch.long)
    col = torch.zeros((res * res, 3), device=DEV)
    orm = torch.zeros((res * res, 3), device=DEV)
    for part in idx.split(1_500_000):
        f, w = M.bary(tuv, tF, fid, part, res)
        p, n, u = interp(tP, f, w), interp(tN, f, w), interp(tU, f, w)
        at = {k: interp(v, f, w) for k, v in tA.items()}
        k = tk[fid[part].long()]
        c, ro, cv = torch.zeros((len(part), 3), device=DEV), torch.zeros(len(part), device=DEV), torch.zeros(len(part), device=DEV)
        for kk, fn in ((0, lambda m: PT.paint(p[m], n[m], u[m], {a: b[m] for a, b in at.items()}, rock, clim, look, rock.N)),
                       (1, lambda m: PT.paint_turf(p[m], n[m], u[m], {a: b[m] for a, b in at.items()}, clim, look, rock.N))):
            m = nz(k == kk)
            if len(m):
                c[m], ro[m], cv[m] = fn(m)
        col[part] = c
        orm[part] = torch.stack([cv, ro, torch.zeros_like(ro)], -1)
    mask = (fid >= 0).view(res, res)
    out = []
    for a, q, s in ((col, res, True), (orm, res // 2, False)):
        v = M.dilate(a.view(res, res, 3), mask, 10)
        if q != res:
            v = v.view(q, 2, q, 2, 3).mean((1, 3))
        v = torch.flip(v, [0])
        if s:
            v = v.clamp(0, 1)
            v = torch.where(v <= .0031308, v * 12.92, 1.055 * v.clamp(min=1e-9) ** (1 / 2.4) - .055)
        out.append((v.clamp(0, 1) * 255 + .5).to(torch.uint8).cpu().numpy())
        del v
    del col, orm, fid
    st = out[0][mask.flip(0).cpu().numpy()].reshape(-1, 3)
    log("albedo sRGB mean", st.mean(0).round(0), "p2/p98", np.percentile(st.mean(1), [2, 98]).round(0))
    return uvp, out[0], out[1]


def shape(sp, h):
    """The finished surface of one body: vertices, triangles, normals, kind per triangle, facts per vertex, the turf's own mesh."""
    lo, hi, seed = sp["lo"], sp["hi"], sp.get("seed", 1)
    rng = np.random.default_rng(seed + 99)
    ms = sp["look"].mscale
    L = [(lib.get("marble_cliff_04")["h"], 16. * ms, 1.2 * ms, 1), (lib.get("marble_cliff_02")["h"], 8.5 * ms, 1.2 * ms, 2)]
    rk = Rock(lo, hi, sp["macro"], sp["flows"], sp.get("panels", pieces.BIG), seed=seed, dip=sp.get("dip", (.03, -.02)), wob=sp.get("wob", .45), tuff_back=sp.get("tuff_back", .8),
              loss=sp.get("loss", .42), facet=sp.get("facet", .5), layers=L, log=log, relief_gain=sp.get("relief", .3), chips=sp.get("chips", .22), chip=sp.get("chip", .72), grid=sp.get("grid", .4), hidden=sp.get("hidden"), crown=sp.get("crown"), firm=sp.get("firm"), calm=(1.5, 7.) if sp["look"].sea == 0 else None)
    log("recipe")
    bl = sp.get("debris")
    after = (lambda S: debris(S, lo, h, bl(rng, rotm), rng)) if bl else None
    S = rk.voxels(h, soft=sp.get("soft"), after=after)
    if bl:
        pass
    v, q = surface_nets(S, lo, h)
    f = M.tris(q)
    k = len(f)
    v, f = M.compact(v, M.outside(v, f, (3 * h) ** 3))
    log("rock", len(v), "verts", len(f), "tris;", k - len(f), "inside or loose")
    tv = tf = None
    Tvol = None
    if sp.get("turf") is not None:
        Tvol = TF.grow(S, lo, h, rk.N, log=log, **sp["turf"])
        if Tvol is not None:
            tv, tq = surface_nets(Tvol, lo, h)
            tf = M.tris(tq)
            # what lies inside the rock is never seen
            g = Grid(lo, h, torch.tensor(S, device=DEV))
            d = torch.cat([g(k) for k in torch.tensor(tv, device=DEV).split(2_000_000)]).cpu().numpy()
            tf = tf[(d[tf] > -.10).any(1)]
            tv, tf = M.compact(tv, tf)
            # tussocks and hoof-worn hollows
            tn = M.vert_n(tv, tf)
            w = torch.tensor(tv, device=DEV)
            am = min(1., 14 * h) * (rk.N.fbm(w * 1.5, 3, 910) * .085 + rk.N.fbm(w * 4.2, 3, 911) * .05).cpu().numpy()
            tv = (tv + tn * am[:, None]).astype("f4")
            tv, tf = reduce(tv, tf, min(int(len(tf) * .45), sp.get("turf_tris", 260_000)))
            del g
    clim = PT.Climate(S, lo, h, turf=None if Tvol is None else (Tvol < 0).astype("f4"), birds=sp.get("birds", .5), seed=seed + 3, sc=ms)
    soil = None if Tvol is None else Grid(lo, h, torch.tensor(ndi.gaussian_filter((Tvol < 0).astype("f4"), 1.8), device=DEV))
    del S, Tvol
    if sp.get("hidden"):
        v, f = M.thin(v, f, sp["hidden"](v), sp.get("thin", .7))
    v, f = reduce(v, f, sp.get("tris", 1_150_000))
    back = sp["hidden"](v)[f].all(1) if sp.get("hidden") else np.zeros(len(f), bool)
    log("kept", len(f), "rock tris;", 0 if tf is None else len(tf), "turf tris")
    n = M.vert_n(v, f)
    # per-vertex facts
    A = dict(tuff=[], blk=[], fl=[], soil=[], jn=[])
    fr = torch.tensor(np.random.default_rng(seed).random(len(rk.pile.f)).astype("f4"), device=DEV)
    for p in torch.tensor(v, device=DEV).split(400_000):
        _, jn, blk, fi, _ = rk.field(p, full=True)
        A["tuff"].append(rk.pile.tuff[fi].float()); A["blk"].append(blk); A["fl"].append(fr[fi]); A["jn"].append(jn.clamp(max=1.))
        A["soil"].append(soil(p) if soil is not None else torch.zeros(len(p), device=DEV))
    A = {k: torch.cat(q).cpu().numpy().astype("f4") for k, q in A.items()}
    kind = np.zeros(len(f), "i8")
    if tv is not None:
        # a gentle roll and tussocks
        tn = M.vert_n(tv, tf)
        f = np.concatenate([f, tf + len(v)])
        kind = np.concatenate([kind, np.ones(len(tf), "i8")])
        back = np.concatenate([back, np.zeros(len(tf), bool)])
        A = {k: np.concatenate([a, np.zeros(len(tv), "f4")]) for k, a in A.items()}
        v, n = np.concatenate([v, tv]), np.concatenate([n, tn])
    for p in torch.tensor(v, device=DEV).split(250_000):
        for k, q in PT.facts(p, clim, sp["look"], rk.N).items():
            A.setdefault(k, []).append(q.cpu().numpy())
    A = {k: np.concatenate(q).astype("f4") if isinstance(q, list) else q for k, q in A.items()}
    return dict(v=v, f=f, n=n, kind=kind, back=back, A=A, tv=tv, tf=tf, rk=rk)


def tone(rk, c):
    """Where the grass is rank (low) and where it is bleached (high), metres across."""
    return np.concatenate([(rk.N.fbm(q * .17, 4, 210) * 1.2 + rk.N.fbm(q * .8, 3, 220)).cpu().numpy() for q in torch.tensor(np.asarray(c, "f4"), device=DEV).split(1_000_000)])


def small(s, n):
    return jpg(np.asarray(Image.open(os.path.join(DET, s)).resize((n, n), Image.BOX)), 90)


def pbr(a, b):
    return {"baseColorTexture": {"index": a}, "metallicRoughnessTexture": {"index": b}, "metallicFactor": 1.0, "roughnessFactor": 1.0}


SOD = 1.4       # metres per repeat


def sod(tv, tf, rk):
    """The turf's mesh as two parts: grass sod where it faces up, torn peat where it is steep. Tiled UVs, tinted by vertex colour."""
    fn, _ = M.face_n(tv, tf)
    ce = tv[tf].mean(1)
    j = rk.N.fbm(torch.tensor(ce.astype("f4"), device=DEV) * 3.1, 3, 930).cpu().numpy()
    peat = fn[:, 2] + .7 * j < -.02
    out = []
    n = M.vert_n(tv, tf)
    for k, m in ((1, ~peat), (2, peat)):
        if m.sum() < 8:
            continue
        P, F, N = M.compact(tv, tf[m], n)
        lab, comp = M.charts(P, F, lambda *a: None)
        P, F, ch, d, uv, N = M.split_verts(P, F, comp, lab, N)
        r = np.random.default_rng(6).random((comp.max() + 1, 2))
        uv = uv / SOD + (r[ch] if k == 2 else 0)
        t = np.clip(.5 + .75 * tone(rk, P), 0, 1)[:, None]
        g, o, s = np.array([.44, .60, .34]), np.array([.62, .62, .46]), np.array([1., .80, .66])
        C = np.where(t < .5, g + (o - g) * t * 2, o + (s - o) * (t * 2 - 1)) if k == 1 else np.array([[.80, .76, .74]]) * (.75 + .4 * t)
        sh = np.clip(.72 + 1.6 * (rk.N.fbm(torch.tensor(P, device=DEV) * 1.5, 3, 910).cpu().numpy()), .45, 1.)[:, None]      # hollows are darker
        C = np.concatenate([C * sh, np.ones((len(P), 1))], 1)
        out.append(dict(P=P, N=N, F=F, UV0=np.stack([uv[:, 0], 1 - uv[:, 1]], 1).astype("f4"), C=C.astype("f4"), mat=k))
    return out


def add_sod(prims, mats, imgs):
    """Materials 1 turf, 2 peat, 3 grass for the parts that use them; slot numbers are closed up."""
    J, at = "image/jpeg", {0: 0}
    for k, nm in ((1, "Turf"), (2, "Peat")):
        if any(p["mat"] == k for p in prims):
            i, z = len(imgs), 2048 if k == 1 else 1024
            imgs += [(f"T_Cliff{nm}_{q}", J, small(f"T_Cliff{nm}_{q}.jpg", min(z, 1024 if q != "D" else z))) for q in ("D", "N", "ORM")]
            at[k] = len(mats)
            mats.append({"name": "M_Cliff" + nm, "pbrMetallicRoughness": pbr(i, i + 2), "occlusionTexture": {"index": i + 2}, "normalTexture": {"index": i + 1, "scale": 1.8}})
    if any(p["mat"] == 3 for p in prims):
        at[3] = len(mats)
        imgs.append(("T_GrassBlade_D", J, open(os.path.join(DET, "T_GrassBlade_D.jpg"), "rb").read()))
        mats.append({"name": "M_CliffGrass", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": len(imgs) - 1}, "metallicFactor": 0., "roughnessFactor": .85}})
    for p in prims:
        p["mat"] = at[p["mat"]]


def water(v, f, zmin=.45, area=.7, g=.08):
    """Still water wherever the finished rock holds it: the sinks of its height map, filled to the brim (a priority flood)."""
    import heapq
    lo = v.min(0)
    m = np.ceil((v.max(0) - lo)[:2] / g).astype(int) + 1
    H = np.full(m, -9., "f4")
    r = np.random.default_rng(2)
    up = f[M.face_n(v, f)[0][:, 2] > .1]
    for _ in range(24):
        w = r.dirichlet((1, 1, 1), len(up)).astype("f4")
        q = (v[up] * w[..., None]).sum(1)
        np.maximum.at(H, (((q[:, 0] - lo[0]) / g).astype(int), ((q[:, 1] - lo[1]) / g).astype(int)), q[:, 2])
    H = np.where(H < -8, ndi.maximum_filter(H, 3), H)
    L = np.full(m, np.inf)
    heap = [(H[i, j], i, j) for i in range(m[0]) for j in range(m[1]) if i in (0, m[0] - 1) or j in (0, m[1] - 1)]
    for z, i, j in heap:
        L[i, j] = z
    heapq.heapify(heap)
    while heap:
        z, i, j = heapq.heappop(heap)
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < m[0] and 0 <= b < m[1] and L[a, b] == np.inf:
                L[a, b] = max(z, H[a, b])
                heapq.heappush(heap, (L[a, b], a, b))
    lab, k = ndi.label((L - H > .05) & (L > zmin))
    P, F, n = [], [], 0
    for t in range(1, k + 1):
        w = lab == t
        if w.sum() * g * g < area:
            continue
        z = float(np.median(L[w])) - .025
        w = ndi.binary_dilation(w, iterations=2)
        I = np.argwhere(w)
        cs = np.unique(np.concatenate([I, I + [1, 0], I + [1, 1], I + [0, 1]]), axis=0)
        ix = np.full(m + 2, -1)
        ix[cs[:, 0], cs[:, 1]] = np.arange(len(cs))
        P.append(np.column_stack([cs * g + lo[:2], np.full(len(cs), z)]))
        F.append(M.tris(np.stack([ix[I[:, 0], I[:, 1]], ix[I[:, 0] + 1, I[:, 1]], ix[I[:, 0] + 1, I[:, 1] + 1], ix[I[:, 0], I[:, 1] + 1]], 1)) + n)
        n += len(cs)
        log(f"pool: level {z:.2f}, {w.sum() * g * g:.1f} m2")
    if not P:
        return None
    P = np.concatenate(P).astype("f4")
    return dict(P=P, N=np.tile(np.array([[0, 0, 1.]], "f4"), (n, 1)), F=np.concatenate(F).astype("i4"), UV0=P[:, :2] / 2)


def finish(name, sp, sh, res, out=None, grass=1., keep_parts=False):
    """Charts, atlas, bake, grass, file. sh: one shape, or several merged ones (then sh["part"] numbers the vertices)."""
    v, f, n, kind, A, tv, tf, rk = (sh[k] for k in ("v", "f", "n", "kind", "A", "tv", "tf", "rk"))
    rng = np.random.default_rng(sp.get("seed", 1) + 98)
    if tv is not None:      # the sod has its own tiled materials; the atlas is the rock's alone
        r = kind == 0
        ks = list(A)
        v, f, n, *q = M.compact(v, f[r], n, *A.values())
        A, kind = dict(zip(ks, q)), kind[r]
        sh = dict(sh, back=sh["back"][r])
    lab, comp = M.charts(v, f, log, sp.get("facing", .34))
    # charts never mix rock and turf (they are separate shells already)
    for turn in range(3):
        P, F, ch, d, uv, N, *vals = M.split_verts(v, f, comp, lab, n, *A.values())
        uvm = uv
        # what is hidden in the hill needs few pixels
        frac = np.bincount(comp, sh["back"]) / np.bincount(comp)
        uv = uv * np.where(frac > .5, .22, 1.)[ch][:, None]
        lo_c, pos, scale = M.pack(uv, F, comp, res, log=log)
        uvp = (uv - lo_c[ch]) * scale + pos[ch]
        fid = M.raster(uvp, F, res).cpu().numpy()
        c = uvp[F].mean(1).astype(int).clip(0, res - 1)
        w = fid[c[:, 1], c[:, 0]]
        cen = P[F].mean(1)
        hid = (w >= 0) & (w != np.arange(len(F)))
        dep = np.where(hid, np.linalg.norm(cen - cen[np.maximum(w, 0)], axis=1), 0)
        bad = dep > .45
        log("folded-over triangles", int(bad.sum()))
        if bad.sum() < 40 or turn == 2:
            break
        a_, b_ = M.adjacency(f)
        grow = bad.copy()
        for _ in range(2):
            grow[a_] |= bad[b_] & (comp[a_] == comp[b_])
            grow[b_] |= bad[a_] & (comp[a_] == comp[b_])
        key = comp.astype("i8") * 2 + grow
        same = key[a_] == key[b_]
        import scipy.sparse as sps
        _, comp = M.connected_components(sps.coo_matrix((np.ones(same.sum()), (a_[same], b_[same])), (len(f), len(f))), directed=False)
    A = dict(zip(A.keys(), vals))
    r2 = np.random.default_rng(5).random((comp.max() + 1, 2)).astype("f4")
    uv1 = (uvm / sp.get("tile", PT.TILE) + r2[ch]).astype("f4")
    look = sp["look"]
    uvp, col, orm = bake(P, N, F, uv, ch, d, kind, dict(A, uv1=uv1), rk, None, look, res, scale, lo_c, pos)
    log("baked")
    uv0 = np.stack([uvp[:, 0] / res, 1 - uvp[:, 1] / res], 1)
    uv1g = np.stack([uv1[:, 0], 1 - uv1[:, 1]], 1)
    if keep_parts:
        return dict(P=P, F=F, N=N, uv0=uv0, uv1=uv1g, kind=kind, part=sh["part"][_vi(v, f, comp)], col=col, orm=orm, scale=scale)
    prims = []
    for k in (0,):
        m = kind == k
        if m.any():
            p_, f_, n_, a_, b_ = M.compact(P, F[m], N, uv0, uv1g)
            prims.append(dict(P=p_, N=n_, F=f_, UV0=a_, UV1=b_, mat=k))
    nt = dict(rock=len(F))
    if tv is not None:
        prims += sod(tv, tf, rk)
        nt["turf"] = len(tf)
    if tv is not None and grass:
        fn, ar = M.face_n(tv, tf)
        c = tv[tf].mean(1)
        up = np.clip((fn[:, 2] + .30) / .5, 0, 1)
        keep = up * sp.get("grass_where", lambda c: 1.)(c)
        dens = sp.get("dens", 32.) * grass
        G = TF.tufts(c, fn, ar, rng, dens=dens, keep=keep, most=sp.get("grass_tris", 340_000), fat=sp.get("fat", 1.), length=sp.get("grass_len", (.16, .55)), colour=np.clip(.40 + 1.0 * tone(rk, c), 0, 1.3))
        if G:
            prims.append(dict(P=G[0], N=G[1], F=G[2], UV0=G[3], mat=3))
            nt["grass"] = len(G[2])
    J = "image/jpeg"
    imgs = [(f"T_{name}_D", J, jpg(col, 90)), (f"T_{name}_ORM", J, jpg(orm, 88)), ("T_BasaltDetail_N", J, small("T_BasaltDetail_N.jpg", 2048))]
    mats = [{"name": "M_CliffRock_" + name, "pbrMetallicRoughness": pbr(0, 1), "occlusionTexture": {"index": 1, "strength": .7}, "normalTexture": {"index": 2, "texCoord": 1, "scale": sp.get("nscale", 1.)}}]
    add_sod(prims, mats, imgs)
    q = water(v, f) if sp.get("pools") else None
    if q:
        mats.append({"name": "M_TidePool", "pbrMetallicRoughness": {"baseColorFactor": [.010, .017, .015, 1], "metallicFactor": 0., "roughnessFactor": .04}})
        prims.append(dict(q, mat=len(mats) - 1))
    out = out or os.path.join(OUTDIR, name + ".glb")
    glb.write(out, prims, mats, imgs, name=name)
    log(name, {k: v for k, v in nt.items()}, f"{os.path.getsize(out) / 1e6:.0f} MB  {scale / 100:.2f} px/cm")
    meta = dict(tris=int(sum(len(p["F"]) for p in prims)), size=[round(float(a), 2) for a in (P.max(0) - P.min(0))], lo=[round(float(a), 2) for a in P.min(0)], hi=[round(float(a), 2) for a in P.max(0)],
                px_per_cm=round(scale / 100, 2), res=res, voxel=sp.get("h"), detail_tile_m=sp.get("tile", PT.TILE), MB=round(os.path.getsize(out) / 1e6, 1), materials=[m["name"] for m in mats])
    json.dump(meta, open(out[:-4] + ".meta.json", "w"))
    return out


def _vi(v, f, comp):
    """Which old vertex each split vertex came from (as mesh.split_verts orders them)."""
    return (np.unique(f.reshape(-1).astype("i8") << 24 | np.repeat(comp, 3)) >> 24).astype("i4")


def build(name, h=None, res=None, out=None, grass=1.):
    sp = pieces.PIECES[name]()
    if "wall" in name or name == "rock_shelter":       # the grass that is seen from below and in front; behind the brow the game's own meadow takes over
        sp.setdefault("grass_where", lambda c: 1 - .9 * np.clip((c[:, 1] - 3.5) / 4, 0, 1))
    sh = shape(sp, h or sp.get("h", .1))
    sp["h"] = h or sp.get("h", .1)
    return finish(name, sp, sh, res or sp.get("res", 8192), out, grass)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("names", nargs="+")
    a.add_argument("--h", type=float)
    a.add_argument("--res", type=int)
    a.add_argument("--out")
    a.add_argument("--grass", type=float, default=1.)
    o = a.parse_args()
    for n in o.names:
        T0 = time.time()
        build(n, o.h, o.res, o.out, o.grass)
        torch.mps.empty_cache()
