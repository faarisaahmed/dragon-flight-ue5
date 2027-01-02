"""Repairs on single exported rocks, made on the .glb itself: everything that is not named stays as it is, point by point (numpy only, no Blender, a few seconds).

    python3 cliffs/mend.py caps cliff_wall_l cliff_wall_i --from FOLDER [--out FOLDER]      the turf on top: uneven tussocks, a torn edge with earth, roots and hanging grass, burrows, bare trodden places with droppings; no gap under it
    python3 cliffs/mend.py thin buttress_a --from FOLDER                                    the same for thin sheets that stood off crumpled rock: they come down onto it and tear where it is too rough
    python3 cliffs/mend.py face cliff_wall_j crust_125_111 --from FOLDER                    the faces with the ridged scan (Jointed: fine upright ridges like a thumbprint) get the plain weathered one (Sheet), with damp streaks and lichen
    python3 cliffs/mend.py under cliff_wall_j --from FOLDER                                 rock that lies under whole turf goes, so that the files do not grow
    python3 cliffs/mend.py camp --from F --old F2                                            crust_147_163: the outcrop by the fire as it is, everything else of the tile from the older build; CUT takes the thin fingers off its top
 --from   the folder with the files as they were before (a file that was mended once is refused: the work would be done twice). Several steps for one piece: the next one reads what the last one wrote
Plants that stood on the old turf are set on the new one. Axes here: x, z as in the file (plan), y up."""
import json
import os
import struct
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "terrain")]
import trim  # noqa: E402

KIT = trim.KIT; G_ = ndi.gaussian_filter
SIZE = dict(Sheet=16., Jointed=14., Block=9., Ledge=7.5, Dark=3., Tuff=3., Crag=8.1)          # metres a tile, as in rock.SETS


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def fb(x, z, wl, seed, o=3):
    """soft noise, about -1 to 1, its largest waves `wl` metres long"""
    out, a, s = np.zeros(np.shape(x)), 1., 0.
    for k in range(o):
        R = np.random.default_rng(seed * 31 + k).uniform(-1, 1, (64, 64)); w = wl / 2 ** k; out += a * ndi.map_coordinates(R, [np.ravel(x) / w % 64, np.ravel(z) / w % 64], order=3, mode="grid-wrap").reshape(np.shape(x)); s += a * a; a *= .5
    return np.clip(out / s ** .5 * 1.55, -1.6, 1.6)


def save(f, G, U):
    """U: (attributes, triangles, material) as trim.read gives them; materials and pictures of the file are kept"""
    acc, views, blob, prims = [], [], [], []; at = 0

    def put(a, kind, ct, target, box=False, norm=False):
        nonlocal at
        b = a.tobytes(); b += b"\0" * (-len(b) % 4); views.append(dict(buffer=0, byteOffset=at, byteLength=a.nbytes, target=target)); blob.append(b); at += len(b); acc.append(dict(bufferView=len(views) - 1, componentType=ct, count=len(a), type=kind, **(dict(min=[float(v) for v in a.min(0)], max=[float(v) for v in a.max(0)]) if box else {}), **(dict(normalized=True) if norm else {}))); return len(acc) - 1
    for A, F, m in U:
        if not len(F):
            continue
        u, i = np.unique(F, return_inverse=True); t = {}
        for k, a in A.items():
            a = a[u]; a = a if a.dtype == np.uint8 else a.astype("<f4"); assert np.isfinite(a).all(); t[k] = put(a, {2: "VEC2", 3: "VEC3", 4: "VEC4"}[a.shape[1]], 5121 if a.dtype == np.uint8 else 5126, 34962, k == "POSITION", a.dtype == np.uint8)
        prims.append(dict(attributes=t, indices=put(i.reshape(-1).astype("<u2" if len(u) < 65535 else "<u4"), "SCALAR", 5123 if len(u) < 65535 else 5125, 34963), material=m))
    G["meshes"][0]["primitives"] = prims; G["accessors"], G["bufferViews"], G["buffers"] = acc, views, [dict(byteLength=at)]; j = json.dumps(G, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    with open(f + ".tmp", "wb") as q:
        q.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + at) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", at, 0x004E4942)); [q.write(b) for b in blob]
    os.replace(f + ".tmp", f); return sum(len(F) for _, F, _ in U)


def slot(G, name):
    """number of a material of the kit; one the file does not have yet comes with its three shared pictures"""
    for i, m in enumerate(G["materials"]):
        if m["name"] == "M_" + name:
            return i
    i = len(G["images"]); G["images"] += [dict(name=f"T_{name}_{k}", uri=f"rock/T_{name}_{k}.jpg") for k in ("D", "N", "ORM")]; G["textures"] += [dict(source=i + k, sampler=0) for k in range(3)]
    G["materials"].append(dict(name="M_" + name, pbrMetallicRoughness=dict(baseColorTexture=dict(index=i), metallicFactor=1., roughnessFactor=1., metallicRoughnessTexture=dict(index=i + 2)), normalTexture=dict(index=i + 1), occlusionTexture=dict(index=i + 2))); return len(G["materials"]) - 1


def normals(P, F):
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); N = np.stack([np.bincount(F.ravel(), np.repeat(n[:, k], 3), len(P)) for k in range(3)], 1); return N / np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]


def top(T_, lo, n, g, rng):
    """highest place of triangles (k, 3, 3) over every cell of a plan"""
    H = np.full(n, -99.)
    for t in np.array_split(T_, max(1, len(T_) // 200000)):
        a = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 2] - t[:, 0, 2]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 2] - t[:, 0, 2])) / 2; k = np.minimum(np.ceil(a * 7 / g ** 2).astype(int) + 1, 4000); i = np.repeat(np.arange(len(t)), k); u, v = rng.random((2, len(i))); o = u + v > 1; u[o], v[o] = 1 - u[o], 1 - v[o]
        p = np.concatenate([t[i, 0] + u[:, None] * (t[i, 1] - t[i, 0]) + v[:, None] * (t[i, 2] - t[i, 0]), t.reshape(-1, 3)]); c = np.floor((p[:, [0, 2]] - lo) / g + .5).astype(int); ok = ((c >= 0) & (c < n)).all(1); np.maximum.at(H, (c[ok, 0], c[ok, 1]), p[ok, 1])
    return H


def domes(x, z, s, r, h, seed):
    """tussocks: one dome for every cell of `s` metres, off its middle, radius and height drawn from the two ranges"""
    i0, j0 = np.floor(x / s).astype(int), np.floor(z / s).astype(int); out = np.zeros(x.shape); R = np.random.default_rng(seed).random((128, 128, 5))
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            i, j = i0 + a, j0 + b; q = R[i % 128, j % 128]; d = np.hypot((x - (i + q[..., 0]) * s), (z - (j + q[..., 1]) * s) * (1 + .5 * q[..., 4])) / (r[0] + (r[1] - r[0]) * q[..., 2]); out = np.maximum(out, (h[0] + (h[1] - h[0]) * q[..., 3] ** 1.5) * np.sqrt(np.clip(1 - d * d, 0, 1)))
    return out


def locks(P, O, L, W, rng, sag, up=0.):
    """grass or roots as narrow pointed strips of three triangles, both sides: from P along O (plan direction), L long, bent down by `sag`"""
    k = len(P); d = np.stack([O[:, 0], up * np.ones(k), O[:, 1]], 1); s = np.stack([-O[:, 1], np.zeros(k), O[:, 0]], 1); m = P + d * (L * .45)[:, None] - np.array([0, 1., 0]) * (L * sag * .18)[:, None]; e = P + d * (L * .75)[:, None] - np.array([0, 1., 0]) * (L * sag * .75)[:, None] + s * (rng.normal(0, .12, k) * L)[:, None]
    V = np.concatenate([P - s * W[:, None] / 2, P + s * W[:, None] / 2, m - s * W[:, None] * .38, m + s * W[:, None] * .38, e]); i = np.arange(k); F = np.concatenate([np.stack([i, i + k, i + 3 * k], 1), np.stack([i, i + 3 * k, i + 2 * k], 1), np.stack([i + 2 * k, i + 3 * k, i + 4 * k], 1)]); v = np.r_[0 * L, 0 * L, L * .5, L * .5, L]; uv = np.stack([np.r_[0 * W, W, .1 * W, .9 * W, .5 * W] + np.tile(P[:, 0], 5), v], 1)
    N = normals(V, F); N[N[:, 1] < 0] *= -1; return V, N, uv, np.concatenate([F, F[:, ::-1] + 5 * k]), v / np.tile(L, 5)


def turf(name, src, out, thin=False, g=.17, seed=7):
    G, U = trim.read(os.path.join(src, name + ".glb"))
    if "mend" in G["asset"].get("extras", {}) and "turf" in G["asset"]["extras"]["mend"]:
        raise SystemExit(name + " has its new turf already: give the old file with --from")
    rng = np.random.default_rng(seed); nm = lambda m: G["materials"][m]["name"]; is_t = lambda m: nm(m) in ("M_CliffTurf", "M_CliffPeat"); g = .31 if thin else g  # noqa: E731
    old = [(A, F) for A, F, m in U if is_t(m)]; rock = [[A, F, m] for A, F, m in U if not is_t(m)]; T = np.concatenate([A["POSITION"][F] for A, F in old]).astype("f8"); n0 = sum(len(F) for _, F, _ in U)
    lo = T.reshape(-1, 3).min(0)[[0, 2]] - 2.5; hi = T.reshape(-1, 3).max(0)[[0, 2]] + 2.5; n = np.ceil((hi - lo) / g).astype(int) + 1; x, z = np.meshgrid(lo[0] + np.arange(n[0]) * g, lo[1] + np.arange(n[1]) * g, indexing="ij")
    R = np.concatenate([A["POSITION"][F] for A, F, _ in rock]).astype("f8"); c = R.mean(1); R = R[(c[:, 0] > lo[0]) & (c[:, 0] < hi[0]) & (c[:, 2] > lo[1]) & (c[:, 2] < hi[1])]; H = top(R, lo, n, g, rng); q = ndi.maximum_filter(H, 3); H = np.where(H < -50, q, H); F0 = top(T, lo, n, g, rng); on0 = ndi.binary_closing(F0 > -50, iterations=1) & (F0 > H - (.5 if thin else .35))
    F0 = np.where(F0 < -50, ndi.maximum_filter(F0, 3), F0); have = H > -50; f = lambda wl, k, o=3: fb(x, z, wl, seed * 100 + k, o)  # noqa: E731
    near = lambda a, m, s: G_(np.where(m, a, 0.), s / g) / np.maximum(G_(m.astype(float), s / g), 1e-4)  # noqa: E731
    sheet = near(F0, on0, .35); base = np.where(have, H, sheet - 9.)
    # a hollow deeper than soil fills is a gap under a sheet: there the turf has come down, unless it is the sheet of the land behind, which nobody sees from below
    Hs = near(np.where(have, np.maximum(H, sheet - 1.2), sheet), on0 & have, .55 if thin else .30); Hs = np.where(on0, Hs, H); rock_ = have.copy(); Hs = np.where(on0 & ~have, sheet - .30, Hs); have = have | on0; H = np.where(rock_, H, np.where(on0, sheet - .45, H)); firm = G_(rock_.astype(float), 1. / g)          # behind the piece its turf runs on over the land, with no rock of its own under it: that part keeps its shape and its edge
    if thin:
        rough = near(np.abs(H - near(H, have, .8)), have, .5); s = np.hypot(*np.gradient(near(H, have, .6), g)); lean = np.hypot(*np.gradient(sheet, g)); on0 &= (rough + .16 * f(2.2, 1) < .50) & (s + .25 * f(3.5, 2) < 1.55) & (sheet - Hs < 1.9) & (lean < 1.6)
    sd = (ndi.distance_transform_edt(on0) - ndi.distance_transform_edt(~on0)) * g; rag = .95 * f(3.4, 3, 2) + .50 * f(1.2, 4, 2) + .28 * f(.45, 5, 2); torn = sm(.5, .95, firm); on = (sd - torn * (.30 if thin else .55) + (.75 if thin else 1.) * torn * rag * sm(-.2, .5, sd + .5) > 0) & (sd > -.25) & have
    on = ndi.binary_opening(on, iterations=1); lb, k = ndi.label(on); ar = np.bincount(lb.ravel()) * g * g; on &= ar[lb] > (1.2 if thin else .5); d = ndi.distance_transform_edt(on) * g
    # thickness: thin and uneven at the rim, soil only where the old sheet had it
    t = np.clip(sheet - Hs, .02, .9 if thin else 1.1); t = t * (.35 + .65 * sm(.1, 2.4, d + .5 * f(1.8, 6))) * (.45 if thin else 1.); graz = sm(-.35, .5, f(5.5, 7, 2)); tus = domes(x, z, .58, (.20, .46), (.05, .44), seed) * (.35 + .65 * graz) + domes(x + 7.3, z + 2.1, .31, (.10, .22), (.02, .12), seed + 1)
    F = Hs + t + (.10 * f(2.3, 8) + tus * sm(.0, .45, d) * (.75 if thin else 1.) + .05) * (.25 + .75 * torn); F = np.maximum(F, np.where(d < .5, Hs + .06, -99)); earth = np.zeros(on.shape, bool); dung = np.zeros(on.shape)
    gx, gz = np.gradient(near(F, on, .5), g); sl = np.hypot(gx, gz)
    # puffins' burrows: a dark hole under a tussock, its spoil trodden down the slope below
    k = np.argwhere((d > .7) & (d < 4.5) & (sl > .18) & (sl < 1.3)); rng.shuffle(k); got = []
    for i, j in k:
        if len(got) >= (3 if thin else 16):
            break
        if all(np.hypot(i - a, j - b) * g > 1.1 for a, b in got) and fb(x[i, j:j + 1], z[i, j:j + 1], 6., seed + 77)[0] > -.1:
            got.append((i, j)); ux, uz = gx[i, j] / sl[i, j], gz[i, j] / sl[i, j]; u, v = (x - x[i, j]) * ux + (z - z[i, j]) * uz, (z - z[i, j]) * ux - (x - x[i, j]) * uz; w = rng.uniform(.8, 1.25); fan = ((u + .55 * w) / (.52 * w)) ** 2 + (v / (.30 * w)) ** 2 + .35 * f(.5, 9, 2) < 1; hole = (u / .17) ** 2 + (v / .17) ** 2 < 1
            F = np.where(fan & on, near(F, on, .25) - .05, F); F = np.where(hole & on, F - .38, F); earth |= (fan | hole) & on; dung = np.maximum(dung, .7 * fan * (f(.35, 10, 2) > .55))
    # trodden bare places behind the rim, where birds sit
    bare = on & (f(1.9, 11) + .5 * f(.6, 12) > (1.25 if thin else .98)) & (d < 3.5); F = np.where(bare, np.minimum(F, near(F, on, .3) - .07), F); earth |= bare; dung = np.maximum(dung, bare * sm(.5, 1.2, f(.5, 13, 2)))
    # beyond the grass a band of earth and crumbs that runs out on the rock; over a drop nothing
    dn, ix = ndi.distance_transform_edt(~on, return_indices=True); dn = dn * g; wide = np.clip(.55 + .75 * f(1.9, 14), .0, 1.7); rim = Hs[tuple(ix)]; steep = np.hypot(*np.gradient(np.where(have, H, rim), g)); band = ~on & have & (dn < wide + g) & (np.abs(H - rim) < .55 + .5 * dn) & (ndi.uniform_filter(steep, 3) < 1.7); band &= ndi.uniform_filter((on | band).astype(float), 3) > .4
    E = H + .10 * np.clip(1 - dn / np.maximum(wide, .05), -1, 1) + .035 * f(.3, 15, 2); dung = np.where(band, sm(.6, 1.3, f(.5, 16, 2)), dung); Y = np.where(on, F, np.where(band, E, 0)); live = on | band
    # the net of both
    id_ = np.full(live.shape, -1); id_[live] = np.arange(live.sum()); a, b, c_, e = id_[:-1, :-1], id_[1:, :-1], id_[1:, 1:], id_[:-1, 1:]; k = np.minimum.reduce([a, b, c_, e]) >= 0; Q = np.stack([a[k], b[k], c_[k], e[k]], 1); u, v = np.unique(Q, return_inverse=True); Q = v.reshape(-1, 4); ii, jj = (w[u] for w in np.nonzero(live)); gr = (on & ~earth)[ii, jj]
    V = np.stack([x[ii, jj], Y[ii, jj], z[ii, jj]], 1); ed = np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]]); key = np.sort(ed, 1); key = key[:, 0] * len(V) + key[:, 1]; _, i, ct = np.unique(key, return_index=True, return_counts=True); be = ed[i[ct == 1]]; V[:, [0, 2]] += rng.uniform(-.22, .22, (len(V), 2)) * g
    for _ in range(3):                                                           # the rim without the steps of the grid
        s_, m = np.zeros((len(V), 2)), np.zeros(len(V))
        for p, q in ((0, 1), (1, 0)):
            m += np.bincount(be[:, p], minlength=len(V)); s_ += np.stack([np.bincount(be[:, p], V[be[:, q], w], len(V)) for w in (0, 2)], 1)
        o = m > 0; V[np.ix_(o, [0, 2])] = .5 * V[np.ix_(o, [0, 2])] + .5 * s_[o] / m[o, None]
    Fq = np.concatenate([Q[:, [0, 2, 1]], Q[:, [0, 3, 2]]]); N = normals(V, Fq)
    if N[:, 1].mean() < 0:
        Fq = Fq[:, ::-1]; N = -N; be = be[:, ::-1]
    green = gr[Fq].sum(1) >= 2; uvp = V[:, [0, 2]]
    # below the rim the soil's own broken face, down to the rock and a little under the grass: no gap
    col = lambda c, n_: np.tile(np.array(c) / .4, (n_, 1)); Hmin = ndi.minimum_filter(np.where(have, H, 1e3), 5); Hmin = np.where(Hmin > 500, Y - .8, Hmin); gd = np.stack(np.gradient(G_(np.where(on, d, -dn), 1.5)), -1); gd /= np.maximum(np.linalg.norm(gd, axis=2), 1e-6)[..., None]; rv = np.unique(be); pos = np.full(len(V), -1); pos[rv] = np.arange(len(rv)); w = V[rv]; dn_ = np.minimum(w[:, 1] - Hmin[ii[rv], jj[rv]] + .12, rng.uniform(.55, 1.15, len(rv)) if not thin else rng.uniform(.3, .6, len(rv))); dn_ = np.maximum(dn_, .15); inw = gd[ii[rv], jj[rv]]
    mid, low = w.copy(), w.copy(); mid[:, 1] -= .45 * dn_; low[:, 1] -= dn_; mid[:, [0, 2]] += inw * rng.uniform(.02, .12, (len(rv), 1)); low[:, [0, 2]] += inw * rng.uniform(.06, .26, (len(rv), 1)); k = len(rv); SV = np.concatenate([w, mid, low]); p, q = pos[be[:, 0]], pos[be[:, 1]]; SF = np.concatenate([np.stack(v, 1) for v in ((p, p + k, q), (q, p + k, q + k), (p + k, p + 2 * k, q + k), (q + k, p + 2 * k, q + 2 * k))]); SN = normals(SV, SF)
    if (SN[:k, 0] * inw[:, 0] + SN[:k, 2] * inw[:, 1]).mean() > 0:
        SF = SF[:, ::-1]; SN = -SN
    ang = np.arctan2(-inw[:, 1], -inw[:, 0]); along = np.where(np.abs(-inw[:, 0]) > np.abs(inw[:, 1]), w[:, 2], w[:, 0]); SU = np.stack([np.tile(along, 3), SV[:, 1]], 1); del ang
    # grass that hangs over the edge, tufts on the tussocks, roots out of the earth
    gn = np.nonzero(on[ii, jj] & (d[ii, jj] < 1.6 * g))[0]; drop = Y[ii, jj] - Hmin[ii, jj]; L_ = []; out_ = -gd[ii, jj]

    def tuft(at, per, lenr, wid, sag, up, spread):
        i = np.repeat(at, per); a = np.arctan2(out_[i, 1], out_[i, 0]) + rng.normal(0, spread, len(i)); O = np.stack([np.cos(a), np.sin(a)], 1); P = V[i] + np.stack([rng.normal(0, .05, len(i)), rng.uniform(-.05, .01, len(i)), rng.normal(0, .05, len(i))], 1); ln = rng.uniform(*lenr, len(i)) * np.repeat(rng.uniform(.6, 1.25, len(at)), per); L_.append((*locks(P, O, ln, rng.uniform(*wid, len(i)), rng, sag * rng.uniform(.6, 1.3), up), i))
    hang = sm(-.5, .9, fb(V[:, 0], V[:, 2], 1.1, seed + 55, 2)); pick = gn[rng.random(len(gn)) < (.5 if thin else .8) * hang[gn]]; hi_ = drop[pick] > .35
    for q, per, ln, w_, sag, up in ((pick[hi_ & (hang[pick] > .7)], 5, (.25, .70), (.04, .09), 1.6, .15), (pick[hi_ & (hang[pick] <= .7)], 3, (.10, .34), (.03, .07), 1.1, .35), (pick[~hi_], 3, (.10, .28), (.03, .06), .7, .6)):
        tuft(q, per, ln, w_, sag, up, .75)
    tuft(np.zeros(0, int), 1, (.1, .2), (.03, .06), 1., 1., 1.); up_ = np.nonzero(gr & (tus[ii, jj] > .17) & (d[ii, jj] > .2))[0]; up_ = up_[rng.random(len(up_)) < (.10 if thin else .22)]; tuft(up_, 4, (.14, .36), (.03, .06), .5, .9, 2.)
    nb = len(L_); r_ = rv[rng.random(len(rv)) < (.06 if thin else .16)]; RT = locks(V[r_] - np.array([0, .12, 0]) - np.c_[out_[r_, 0], 0 * r_, out_[r_, 1]] * .03, out_[r_] * .25, rng.uniform(.25, .75, len(r_)), rng.uniform(.018, .04, len(r_)), rng, 1.25) if len(r_) else None; del nb
    # colours. The land's own ground lies on the turf's slot in the pictures; in the game these are its shades
    f1 = lambda wl, k: fb(V[:, 0], V[:, 2], wl, seed * 100 + k); u_ = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype("u1"); rgba = lambda c: np.c_[u_(c), np.full(len(c), 255, "u1")]  # noqa: E731
    m_ = np.concatenate([A["COLOR_0"][:, :3] for (A, F_), (_, _, m) in zip(old, [q for q in U if is_t(q[2])]) if nm(m) == "M_CliffTurf"]).mean(0) / 255; hol = sm(.02, .22, tus[ii, jj])[:, None]; C = m_ * (1 + .28 * f1(2.5, 20) + .18 * f1(.5, 21))[:, None] * (.62 + .5 * hol); dry = (sm(.0, .9, f1(4., 22)) * .55)[:, None]; C = C + (np.array([.085, .070, .026]) / .4 * (.7 + .5 * hol) - C) * dry; rimb = sm(.45, .0, d[ii, jj])[:, None] * .45; C = C + (np.array([.060, .046, .022]) / .4 - C) * rimb
    ec = lambda p, k: np.array([.074, .053, .036]) / .4 * (1 + .30 * fb(p[:, 0] + .7 * p[:, 1], p[:, 2], .8, k) + .25 * fb(p[:, 0], p[:, 2] + p[:, 1], .25, k + 1, 2))[:, None]; EC = ec(V, 30); EC = EC + (np.array([.20, .193, .165]) / .4 - EC) * (np.clip(dung[ii, jj], 0, 1) * .8)[:, None]; gone = (dn[ii, jj] / np.maximum(wide[ii, jj], .2))[:, None] * band[ii, jj][:, None]; EC = EC + (np.array([.105, .094, .076]) / .4 - EC) * np.clip(gone, 0, 1) * .55; hole = (on & earth)[ii, jj] & (Y[ii, jj] < near(Y, live, .3)[ii, jj] - .12); EC[hole] *= .3; SC = ec(SV, 33) * np.r_[np.full(k, .95), np.full(k, .75), np.full(k, .55)][:, None]
    ti, pi = slot(G, "CliffTurf"), slot(G, "CliffPeat"); mk = lambda P, N_, uv, c, s: dict(POSITION=P.astype("f4"), NORMAL=N_.astype("f4"), TEXCOORD_0=(uv / s).astype("f4"), COLOR_0=rgba(c)); join = lambda Q: (dict((k, np.concatenate([q[0][k] for q in Q])) for k in Q[0][0]), np.concatenate([q[1] + o for q, o in zip(Q, np.cumsum([0] + [len(q[0]["POSITION"]) for q in Q]))]))  # noqa: E731
    Tq, Eq = [(mk(V, N, uvp, C, 4.), Fq[green])], [(mk(V, N, uvp, EC, 3.), Fq[~green]), (mk(SV, SN, SU, SC, 3.), SF)]
    for BV, BN, BU, BF, tip, i in L_:
        c = np.tile(C[i], (5, 1)) * (.75 + .55 * tip)[:, None]; c = c + (np.array([.090, .080, .034]) / .4 - c) * (.30 * tip)[:, None]; BN = BN + [0, .6, 0]; BN /= np.linalg.norm(BN, axis=1)[:, None]; A = mk(BV, BN, BU, c, 4.); A2 = {k: np.concatenate([v, v]) for k, v in A.items()}; Tq.append((A2, BF))
    if RT:
        c = np.tile([.050, .036, .024], (len(RT[0]), 1)) / .4; A = mk(RT[0], RT[1], RT[2], c, 3.); Eq.append(({k: np.concatenate([v, v]) for k, v in A.items()}, RT[3]))
    new = [(*join(Tq), ti), (*join(Eq), pi)]
    # the rock: what lies well under the new turf goes, what lies beside it takes some of its earth and moss
    low_ = ndi.minimum_filter(np.where(on, F, -99), 5); inn = ndi.binary_erosion(on, iterations=int(.45 / g)); cell = lambda p: tuple(np.clip(np.floor((p[:, [0, 2]] - lo) / g + .5).astype(int), 0, n - 1).T); bt = np.where(live, Y, Y[tuple(ndi.distance_transform_edt(~live, return_indices=True)[1])]); dl = ndi.distance_transform_edt(~live) * g; cut = 0  # noqa: E731
    for r in rock:
        A, F_, m = r; P = A["POSITION"]; c = cell(P); inside = ((P[:, [0, 2]] > lo) & (P[:, [0, 2]] < hi)).all(1); hid = inside & inn[c] & (P[:, 1] < low_[c] - .04) & (P[:, 1] > low_[c] - 6.); k = hid[F_].all(1); cut += int(k.sum()); r[1] = F_[~k]; w = inside * sm(1.1, .0, dl[c] + .5 * fb(P[:, 0] + P[:, 1], P[:, 2], .9, 41) * 1.) * sm(1.3, .2, np.abs(P[:, 1] - bt[c])) * .62
        C_ = A["COLOR_0"].astype("f4"); tone = np.array([.066, .058, .034]) / .4 * 255 * (1 + .4 * fb(P[:, 0], P[:, 2] + P[:, 1], .5, 42))[:, None] * (.392 / .696 if nm(m) == "M_BasaltCrag" else 1.); C_[:, :3] += (tone - C_[:, :3]) * w[:, None]; r[0] = dict(A, COLOR_0=np.clip(C_ + .5, 0, 255).astype("u1"))
    G["asset"].setdefault("extras", {}).setdefault("mend", []).append("turf"); f_ = os.path.join(out, name + ".glb"); nt = save(f_, G, [tuple(r) for r in rock] + new)
    # plants: on the new grass, or not at all
    f_ = os.path.join(src, name + ".plants.json"); J = json.load(open(f_)); a = b = 0
    for k, L in J["plants"].items():
        q = []
        for v in L:
            i, j = int(round((v[0] - lo[0]) / g)), int(round((-v[1] - lo[1]) / g)); a += 1
            if 0 <= i < n[0] and 0 <= j < n[1] and on[i, j] and not earth[i, j] and abs(F[i, j] - v[2]) < 1.5:
                q.append([*v[:2], round(float(F[i, j]) - .02, 3), *v[3:]]); b += 1
        J["plants"][k] = q
    J["plants"] = {k: v for k, v in J["plants"].items() if v}; json.dump(J, open(os.path.join(out, name + ".plants.json"), "w"), separators=(",", ":"))
    print(f"{name}: turf {sum(len(F_) for _, F_ in old)} -> {len(new[0][1])} triangles, earth {len(new[1][1])}, {cut} of the rock under it taken out, {n0} -> {nt} in all; {len(got)} burrows; grass on {on.sum() * g * g:.0f} m2 (was {(F0 > -50).sum() * g * g:.0f}); plants {a} -> {b}; {os.path.getsize(os.path.join(src, name + '.glb')) / 1e6:.1f} -> {os.path.getsize(os.path.join(out, name + '.glb')) / 1e6:.1f} MB")


def face(name, src, out, seed=3):
    """the Jointed slot goes over to the Sheet scan (fine cracks and chips; the Crag scan was tried and looked soft from 80 m): same triangles, same charts, the texture at its own size. Damp runs and lichen are in the colours of the points"""
    G, U = trim.read(os.path.join(src, name + ".glb"))
    if "face" in G["asset"].get("extras", {}).get("mend", []):
        raise SystemExit(name + ": the faces were changed already")
    U = [list(u) for u in U]; to = slot(G, "BasaltSheet"); n = 0
    for u in U:
        if G["materials"][u[2]]["name"] != "M_BasaltJointed":
            continue
        A, F, _ = u; P, N = A["POSITION"].astype("f8"), A["NORMAL"]; n += len(F); a = P[:, 0] * .8 + P[:, 2] * .6; b = P[:, 2] * .8 - P[:, 0] * .6; y = P[:, 1]; side = sm(.75, .45, N[:, 1]); q = lambda wl, k, v, o=3: fb(a + .7 * b + 31. * k, y * v + .6 * b, wl, seed * 50 + k, o)  # noqa: E731
        C = A["COLOR_0"].astype("f8") / 255; c = C[:, :3]
        run = sm(.15, .95, q(1.5, 1, .07) + .55 * q(6., 2, .25)) * side; c = c * (1 - .46 * run)[:, None]; C[:, 3] = np.minimum(C[:, 3], 1 - .55 * run)          # damp, in lines down the face
        c = c * (1 + .13 * q(3.2, 3, 1.) + .10 * q(.7, 4, 1.))[:, None]; lich = sm(.55, 1.15, q(1.1, 5, 1.1) + .45 * q(.34, 6, 1., 2) + .3 * q(7., 7, 1.)) * (1 - run); c = c + (np.array([.205, .205, .165]) / .4 - c) * (.50 * lich)[:, None]; gold = sm(.95, 1.35, q(.8, 8, 1.) + .4 * q(5., 9, 1.)) * (1 - run); c = c + (np.array([.175, .125, .045]) / .4 - c) * (.45 * gold)[:, None]
        u[0] = dict(A, TEXCOORD_0=(A["TEXCOORD_0"].astype("f8") * SIZE["Jointed"] / SIZE["Sheet"]).astype("f4"), COLOR_0=(np.clip(np.c_[c, C[:, 3]], 0, 1) * 255 + .5).astype("u1")); u[2] = to
    G["asset"].setdefault("extras", {}).setdefault("mend", []).append("face"); k = [u for u in U if u[2] == to]
    if len(k) > 1:                                                               # one part for one material
        A = {q: np.concatenate([u[0][q] for u in k]) for q in k[0][0]}; F = np.concatenate([u[1] + o for u, o in zip(k, np.cumsum([0] + [len(u[0]["POSITION"]) for u in k]))]); U = [u for u in U if u[2] != to] + [[A, F, to]]
    nt = save(os.path.join(out, name + ".glb"), G, [tuple(u) for u in U]); print(f"{name}: {n} triangles of {nt} from Jointed to Sheet; {os.path.getsize(os.path.join(src, name + '.glb')) / 1e6:.1f} -> {os.path.getsize(os.path.join(out, name + '.glb')) / 1e6:.1f} MB")


def under(name, src, out, g=.15):
    """takes out the rock that lies under a whole sheet of turf: nobody sees it, and it pays for what the other steps add. The sheet itself stays as it is"""
    G, U = trim.read(os.path.join(src, name + ".glb")); rng = np.random.default_rng(1); is_t = lambda m: G["materials"][m]["name"] in ("M_CliffTurf", "M_CliffPeat"); T = np.concatenate([A["POSITION"][F] for A, F, m in U if is_t(m)]).astype("f8"); lo = T.reshape(-1, 3).min(0)[[0, 2]] - 1; n = np.ceil((T.reshape(-1, 3).max(0)[[0, 2]] + 1 - lo) / g).astype(int) + 1; Y = top(T, lo, n, g, rng); on = ndi.binary_closing(Y > -50, iterations=1) & (ndi.maximum_filter(Y, 3) > -50); low = ndi.minimum_filter(np.where(Y > -50, Y, 1e3), 5); inn = ndi.binary_erosion(on, iterations=int(.75 / g)); cut = 0; V = []  # noqa: E731
    for A, F, m in U:
        if not is_t(m):
            P = A["POSITION"]; c = np.floor((P[:, [0, 2]] - lo) / g + .5).astype(int); ok = ((c >= 0) & (c < n)).all(1); c = np.clip(c, 0, n - 1); h = low[c[:, 0], c[:, 1]]; k = (ok & inn[c[:, 0], c[:, 1]] & (P[:, 1] < h - .05) & (P[:, 1] > h - 6))[F].all(1); cut += int(k.sum()); F = F[~k]
        V.append((A, F, m))
    save(os.path.join(out, name + ".glb"), G, V); print(f"{name}: {cut} triangles under its turf taken out; {os.path.getsize(os.path.join(out, name + '.glb')) / 1e6:.1f} MB")


# crust_147_163: the outcrop by the fire (pictures 6a, 6b) stands north of this line (z of the world), the headland south of it. CUT: fingers on the outcrop's top, broken off: x, z, radius, height left, and how the break leans (metres up for each metre east, south)
CAMP = dict(tile="crust_147_163", at=(4050., 6930.), line=6966.)
CUT = [(4096.9, 7012.7, 2.0, 83.7, .30, -.18), (4063.4, 7017.0, 2.3, 77.7, -.16, .22)]


def parts(P, F):
    """number of the body each point belongs to (points at one place are one)"""
    from scipy.sparse import coo_matrix, csgraph
    _, i = np.unique(np.round(P * 500).astype("i8"), axis=0, return_inverse=True); i = i.ravel(); f = i[F]; return csgraph.connected_components(coo_matrix((np.ones(len(f) * 2, "i1"), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (i.max() + 1,) * 2), directed=False)[1][i]


def camp(src, old, out):
    """whole bodies only, so nothing is cut through: those of the outcrop from `src`, all others from `old` (the tile as crust.py builds it without the entry in local.TILES: CRUST_TRY='{"tall": null, "step": 2.0, "loss": 0.24, "fallen": 1}' crust.py build --only crust_147_163)"""
    name, (cx, cz), line = CAMP["tile"], CAMP["at"], CAMP["line"] - CAMP["at"][1]; G = None; by = {}
    for f, mine in ((src, True), (old, False)):
        g, U = trim.read(os.path.join(f, name + ".glb")); G = G or g; o = np.cumsum([0] + [len(A["POSITION"]) for A, _, _ in U]); P = np.concatenate([A["POSITION"] for A, _, _ in U]).astype("f8"); lb = parts(P, np.concatenate([F + a for (_, F, _), a in zip(U, o)])); n = np.bincount(lb); mid = np.bincount(lb, P[:, 2]) / n; take = (mid[lb] > line) == mine
        for (A, F, m), a in zip(U, o):
            k = take[a + F[:, 0]]; by.setdefault(g["materials"][m]["name"][2:], []).append((A, F[k]))
        print("  from", "the outcrop's file" if mine else "the older file", sum(len(v[-1][1]) for v in by.values() if len(v) == (1 if mine else 2) or not mine), "triangles")
    U = []
    for k, L in by.items():
        o = np.cumsum([0] + [len(A["POSITION"]) for A, _ in L]); A = {q: np.concatenate([v[0][q] for v in L]) for q in L[0][0]}; P = A["POSITION"].copy()
        for x, z, r, h, ax, az in CUT:
            dx, dz = P[:, 0] + cx - x, P[:, 2] + cz - z; lid = h + ax * dx + az * dz + .22 * fb(dx, dz, 1.3, 5, 2); q = (np.hypot(dx, dz) < r) & (P[:, 1] > lid); P[q, 1] = lid[q] + .04 * (P[q, 1] - lid[q])
        U.append((dict(A, POSITION=P), np.concatenate([F + a for (_, F), a in zip(L, o)]), slot(G, k)))
    for A, F, _ in U:                                                            # flat shading of what was broken off
        if CUT:
            q = np.zeros(len(A["POSITION"]), bool)
            for x, z, r, h, ax, az in CUT:
                dx, dz = A["POSITION"][:, 0] + cx - x, A["POSITION"][:, 2] + cz - z; q |= (np.hypot(dx, dz) < r + .3) & (A["POSITION"][:, 1] > h - 1.2)
            N = normals(A["POSITION"].astype("f8"), F); q &= np.linalg.norm(N, axis=1) > .5; A["NORMAL"] = np.where(q[:, None], N, A["NORMAL"]).astype("f4")
    G["asset"].setdefault("extras", {}).setdefault("mend", []).append("camp"); nt = save(os.path.join(out, name + ".glb"), G, U); J = [json.load(open(os.path.join(f, name + ".plants.json"))) for f in (src, old)]; T = {}
    for j, mine in zip(J, (True, False)):
        for k, L in j["plants"].items():
            for v in L:
                if (-v[1] > line) == mine and not any(np.hypot(v[0] + cx - c[0], -v[1] + cz - c[1]) < c[2] and v[2] > c[3] - .5 for c in CUT):
                    T.setdefault(k, []).append(v)
    json.dump(dict(J[0], plants=T), open(os.path.join(out, name + ".plants.json"), "w"), separators=(",", ":")); print(name, nt, "triangles,", round(os.path.getsize(os.path.join(out, name + ".glb")) / 1e6, 1), "MB")


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda k, d: a[a.index(k) + 1] if k in a else d; src, out = opt("--from", KIT), opt("--out", KIT); os.makedirs(out, exist_ok=True); names = [q for q in a[1:] if q.startswith(("cliff", "crust", "buttress"))]  # noqa: E731
    if a[0] == "camp":
        camp(src, opt("--old", src), out)
    for q in names:
        if a[0] in ("caps", "thin"):
            turf(q, src, out, a[0] == "thin")
        elif a[0] == "under":
            under(q, src, out)
        elif a[0] == "face":
            face(q, src, out)
