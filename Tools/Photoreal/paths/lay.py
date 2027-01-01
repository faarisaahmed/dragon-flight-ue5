"""Puts the paths into a Blender scene by the rules of track.py (hooks in scenes/kit.py): the trodden ground as a mesh and material of its own, cut out of the land, level pools, the turf's broken edge, and what people
and beasts leave behind. OLDPATH=1 in the environment: the paths as they were.
The path has its own faces with its own material (crisp at the edge, whatever the land's material does, and both stay small enough for Cycles). In the game the same weights blend landscape layers by height."""
import math
import os

import bpy
import numpy as np

import tiles
import track as TR

PT = ("PT_Mud", "PT_Earth", "PT_Wash", "PT_Trample")


def ready(L):
    """the track of this land, made when it is first asked for; None while the village is still being set out, or where nobody walks"""
    if L is None or getattr(L, "wear", None) is None or os.environ.get("OLDPATH") or not hasattr(L, "track"):
        return None
    if L.track is None:
        if L.wall is not None and getattr(L, "path", None) is None:
            return None
        R = L.wear; x, z = R.x0 + R.span / 2, R.z0 + R.span / 2; S, tags = TR.ways(x, z, R.span); drag = TR.drag_road(x, z, R.span); P = getattr(L, "path", None)
        house = R.a if P is None else np.where(R.a > P.a + .01, R.a, 0).astype("f4"); G = TR.Grid(x, z, R.span, R.n); G.a = house; yard = lambda X, Z: np.where((np.abs(X - x) < R.span / 2 - 1) & (np.abs(Z - z) < R.span / 2 - 1), G.at(X, Z), 0)  # noqa: E731
        L.track = TR.Track(x, z, R.span, L.base, S, tags, yard, drag); f = L.firm = TR.Grid(x, z, R.span, 512); f.a = turf(L, *f.xz())[1].reshape(f.n, f.n); print("track:", len(S), "ways,", int(L.track.side.sum()), "of the way round,", len(drag), "of the drag-road, places", len(tags), flush=True)
    return L.track


def worn(L, x, z):
    """1 on bare earth and where a clump of grass (0.6 m) would cover it"""
    s = np.shape(x); F = L.track.at(x, z); return (1 - TR.smooth(F["d"], .03, .10)).reshape(s).astype("f4")


def soft(L, x, z):
    """grass trodden flat beside it"""
    s = np.shape(x); F = L.track.at(x, z); return (1 - TR.smooth(F["d"], .25, TR.TRAMPLE + .25)).reshape(s).astype("f4")


def relief(L, x, z, dist, r):
    """r: the land's own small relief, already calmed beside ways -> with the path worn into it"""
    s = np.shape(x); F = L.track.at(x, z); near = np.broadcast_to(np.asarray(dist), s).ravel() < 45; r = np.asarray(r).ravel() * (1 - .9 * (1 - TR.smooth(F["d"], .1, 1.1))); in_ = 1 - np.clip(L.floor.at(np.asarray(x).ravel(), np.asarray(z).ravel()), 0, 1); g = L.firm.at(np.asarray(x, "f8").ravel(), np.asarray(z, "f8").ravel()); add = -F["depth"] * (.35 + .65 * g) + F["und"] + F["lip"] * g; q = np.nonzero(near & (F["d"] < 1.))[0]          # shingle has no edge to break
    if len(q):
        X, Z = np.asarray(x, "f8").ravel()[q], np.asarray(z, "f8").ravel()[q]; add[q] += tiles.relief({k: v[q] for k, v in F.items()}, X, Z) * TR.smooth(1. - F["d"][q], 0, .4)
        if L.track.fine is not None:
            add[q] += L.track.fine.at(X, Z)
    return (r + add * in_).reshape(s).astype("f4")


def turf(L, x, z):
    """-> the colour of what grows there (terrain/lowland.py), and how much of it is turf that can break and hang over an edge: none on shingle, scree and snow, little in heather"""
    import fx
    import lowland
    N = fx.Arrays(); x, z = np.asarray(x, "f8").ravel(), np.asarray(z, "f8").ravel(); tint, g, h = np.empty((len(x), 3), "f4"), np.empty(len(x), "f4"), np.empty(len(x), "f4")
    for k in range(0, len(x), 200000):
        e = slice(k, k + 200000); xx, zz = x[e], z[e]; G = lowland.low(N, fx.X(N, xx), fx.X(N, -zz), fx.X(N, L.base(xx, zz)), fx.X(N, np.hypot(L.at(L.gx, xx, zz), L.at(L.gz, xx, zz))), fx.X(N, np.zeros(len(xx), "f4")), surface="tint"); v = lambda q: np.clip(G[q].v, 0, 1); q_ = G["base"].v.copy(); q_[:, 0], q_[:, 2] = np.minimum(q_[:, 0], q_[:, 1] * 1.25), np.minimum(q_[:, 2], q_[:, 1] * .6); tint[e] = q_; g[e] = (1 - v("stony")) * (1 - v("beach")) * (1 - v("cover")); h[e] = v("heath")  # noqa: B023, E731
    return tint, g, h


# ------------------------------------------------------------------------------------------------ the ground
def quads(name, co, q, mats, slot=None, attrs=()):
    me = bpy.data.meshes.new(name); me.vertices.add(len(co)); me.vertices.foreach_set("co", co.astype("f4").ravel()); me.loops.add(len(q) * 4); me.loops.foreach_set("vertex_index", q.ravel().astype("i4")); me.polygons.add(len(q)); me.polygons.foreach_set("loop_start", np.arange(len(q), dtype="i4") * 4); me.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    for m in mats:
        me.materials.append(m)
    if slot is not None:
        me.polygons.foreach_set("material_index", slot.astype("i4"))
    for k, v in attrs:
        me.attributes.new(k, "FLOAT_VECTOR" if v.ndim == 2 else "FLOAT", "POINT").data.foreach_set("vector" if v.ndim == 2 else "value", v.astype("f4").ravel())
    me.update(calc_edges=True); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o


def mesh(L, K, cam, eye, fov, mat, fine=.0026):
    """terrain/view.py's fan of rings; the quads that a path touches are taken out of it, divided and worked out again"""
    t = L.track; x, z, head = cam[0], cam[1], math.radians(cam[3]); up = max(eye - float(L.at(L.h, [x], [z])[0]), 1.2); rng = np.random.default_rng(5); low = up < 12
    if low:                                                                                    # single prints only where one can see them
        px, pz = x + math.sin(head) * 7.5, z - math.cos(head) * 7.5; f_ = lambda a, b: (lambda F: (1 - F["tread"]) * np.clip(.45 + 1.1 * F["mud"] - .45 * F["wash"], 0, 1.3))(t.at(a, b)); t.fine = tiles.Prints(px, pz, 10., t.prints(px, pz, 10., rng), f_)  # noqa: E731
    objs = K.TV.Land.mesh(L, cam, eye, fov, mat, fine); o = objs[0]; R, r = [], .5
    while r < L.e * .49:
        R.append(r); d = math.hypot(r, up); r += fine * d * min(d / up, 2.6)
    R = np.array(R); half = math.radians(min(fov / 2 + 9, 80)); A = np.arange(-half, half + fine, fine) + head; nj, ni = len(R), len(A); me = o.data; assert len(me.vertices) == nj * ni, "terrain/view.py's fan has changed: bring lay.mesh() in line with it"
    co = np.empty(nj * ni * 3, "f4"); me.vertices.foreach_get("co", co); H = co.reshape(nj, ni, 3)[..., 2]; bn = np.empty(nj * ni * 3, "f4"); me.attributes["bn"].data.foreach_get("vector", bn); rr, aa = np.meshgrid(R, A, indexing="ij"); X, Z = x + rr * np.sin(aa), z - rr * np.cos(aa); dr = np.gradient(R)[:, None] * np.ones(ni)
    F = t.at(X, Z); zone = (F["d"].reshape(nj, ni) < TR.TRAMPLE + .30 + .7 * np.minimum(dr, 6.)) & (H > -.5); q = zone[:-1, :-1] | zone[1:, :-1] | zone[:-1, 1:] | zone[1:, 1:]; J, I = np.nonzero(q); ku, kv = (2, 1) if up < 1.3 else (4, 2) if low else (7, 4); a = (np.arange(nj - 1)[:, None] * ni + np.arange(ni - 1)[None]); Q = np.stack([a, a + 1, a + ni + 1, a + ni], -1)
    if not len(J):
        t.fine = None; return objs
    c = co.reshape(-1, 3); w = np.cross(c[Q[0, 0, 1]] - c[Q[0, 0, 0]], c[Q[0, 0, 3]] - c[Q[0, 0, 0]])[2]; turn = w < 0; rest = Q[~q]; rest = rest[:, ::-1] if turn else rest; old = o; new = quads("fan", c, rest, [mat], attrs=[("bn", bn.reshape(-1, 3))]); bpy.data.objects.remove(old); bpy.data.meshes.remove(me); new.data.name = new.name = "fan"
    # ---- the divided quads on one lattice, so that neighbours share their points
    W = (ni - 1) * kv + 1; b, a = np.meshgrid(np.arange(kv + 1), np.arange(ku + 1)); ids = (J[:, None] * ku + a.ravel()[None]) * W + I[:, None] * kv + b.ravel()[None]; uq, inv = np.unique(ids, return_inverse=True); inv = inv.reshape(ids.shape); jj, ii = uq // W, uq % W
    pad = np.pad(q, 1); out = lambda dj, di: ~pad[J + 1 + dj, I + 1 + di]; e = np.zeros(ids.shape, bool)  # noqa: E731
    for m, n in ((a.ravel() == 0, out(-1, 0)), (a.ravel() == ku, out(1, 0)), (b.ravel() == 0, out(0, -1)), (b.ravel() == kv, out(0, 1))):
        e |= n[:, None] & m[None]
    rim = np.zeros(len(uq), bool); rim[inv[e]] = True; fj, fi = jj / ku, ii / kv; j0, i0 = np.minimum(fj.astype(int), nj - 2), np.minimum(fi.astype(int), ni - 2); u, v = fj - j0, fi - i0; lerp = lambda G: (G[j0, i0].T * (1 - u) * (1 - v) + G[j0 + 1, i0].T * u * (1 - v) + G[j0, i0 + 1].T * (1 - u) * v + G[j0 + 1, i0 + 1].T * u * v).T  # noqa: E731
    ra = R[j0] * (1 - u) + R[j0 + 1] * u; an = A[i0] * (1 - v) + A[i0 + 1] * v; X2, Z2 = (np.float32(q).astype('f8') for q in (x + ra * np.sin(an), z - ra * np.cos(an))); rel, base = zip(*(L.relief(X2[k:k + 400000], Z2[k:k + 400000], np.hypot(ra[k:k + 400000], up)) for k in range(0, len(uq), 400000))); h = np.concatenate(rel) + np.concatenate(base); h = np.where(rim, lerp(H), h); F = t.at(X2, Z2)
    k = a.ravel().reshape(ku + 1, kv + 1) * 0 + np.arange((ku + 1) * (kv + 1)).reshape(ku + 1, kv + 1); sub = np.stack([k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]], -1).reshape(-1, 4); Q2 = inv[:, sub].reshape(-1, 4); Q2 = Q2[:, ::-1] if turn else Q2; d = F["d"][Q2].mean(1); m = Q2[:, 0]; edge = TR.TRAMPLE * (.35 + .9 * TR.noise(X2[m], Z2[m], .42, 71) + .35 * TR.noise(X2[m], Z2[m], .12, 72))
    # ---- what the material needs, point by point
    near = None; t.pool = None
    if low:
        rn = float(getattr(L, "rain", .5)); px, pz = x + math.sin(head) * 30, z - math.cos(head) * 30; t.pool = t.water(lambda p, s: L.height(p, s), px, pz, 36., rn, .09) if rn > .05 else None; near = (np.abs(X2 - px) < 35.5) & (np.abs(Z2 - pz) < 35.5)
    pool = F["pool"] * np.clip(getattr(L, "rain", .5) * 1.6, .25, 1); pool = np.where(near, 0, pool) if near is not None else pool; mark = t.fine.at(X2, Z2, "a") if t.fine is not None else 0 * h; gp = np.nonzero(zone.ravel())[0]; tint, gr = np.full((nj * ni, 3), (.05, .056, .02), "f4"), np.ones(nj * ni, "f4"); he = np.zeros(nj * ni, "f4")
    tint[gp], gr[gp], he[gp] = turf(L, X.ravel()[gp], Z.ravel()[gp]); gr = lerp(gr.reshape(nj, ni)); F["wash"], F["mud"] = np.maximum(F["wash"], .75 * (1 - gr)), F["mud"] * gr; he = lerp(he.reshape(nj, ni)); edge = np.where(gr[m] < .5, .02, np.where(he[m] + 9 * (np.abs(F["lat"][m]) < 1.25) * (F["half"][m] > .85) * (F["use"][m] > .9) * (F["d"][m] > .1) > .06, .80, edge) * gr[m])          # on shingle there is no turf to tread flat: the way is grit and earth, and ends in stones
    at = [("bn", lerp(bn.reshape(nj, ni, 3))), ("pt_a", np.stack([F["mud"], F["wash"], F["tread"]], 1)), ("pt_b", np.stack([F["damp"], pool, TR.smooth(F["d"], .10, .50)], 1)), ("pt_c", np.stack([mark, F["use"], F["rut"]], 1)), ("pt_tint", lerp(tint.reshape(nj, ni, 3)))]
    p = quads("fan_trail", np.stack([X2, -Z2, h], 1), Q2, [mat, material(L, K)], (d < edge).astype(int), at); objs[0] = new; print("trail:", len(J), "quads of the fan ->", len(Q2), "faces, path", int((d < edge).sum()), flush=True)
    if t.pool is not None:
        pools(t.pool, K)
    props(L, K, cam, head, up, rng); return [new, p, *objs[1:]]


def material(L, K):
    """M_Path: PT_Mud, PT_Earth and PT_Wash by weights that the height of each sharpens; PT_Trample beside them in the colour of the grass that stands there; dark and smooth where it is wet"""
    m = bpy.data.materials.new("PT_path"); m.use_nodes = True; t = K.TV.NT(m); b = m.node_tree.nodes["Principled BSDF"]; geo = t.new("ShaderNodeNewGeometry"); pos = geo.outputs["Position"]; rain = float(getattr(L, "rain", .5)); M = tiles.M

    def attr(n):
        a = t.new("ShaderNodeAttribute"); a.attribute_name = n; return a.outputs["Vector"]

    def three(v):
        s = t.new("ShaderNodeSeparateXYZ"); t.link(v, s.inputs[0]); return s.outputs
    mud, wash, tread = three(attr("pt_a")); damp, pool, away = three(attr("pt_b")); mark = three(attr("pt_c"))[0]; n1 = K.noise_node(t, pos, .11, 4); n2 = K.noise_node(t, pos, 1.9, 3); wob = t.math("MULTIPLY", t.math("SUBTRACT", n1, .5), .8); mud = t.ramp(t.math("ADD", mud, wob), .38, .62); wash = t.ramp(t.math("ADD", wash, wob), .38, .62); col = nor = orm = None
    for name, w in (("PT_Earth", None), ("PT_Mud", mud), ("PT_Wash", wash), ("PT_Trample", tread)):
        uv = t.scaled(pos, tiles.MATS[name]["tile_m"]); f = lambda k: os.path.join(M, name, f"T_{name}_{k}_2K.jpg"); c, n, o = t.img(f("BaseColor"), uv), t.img(f("Normal"), uv, True), t.img(f("ORM"), uv, True)  # noqa: E731
        if name == "PT_Trample":
            g = tiles.MATS[name]["mean_linear_rgb"]; c = t.vec("MULTIPLY", c, tuple(1 / q for q in g)); c = t.mix(.35, c, (1., 1., 1., 1.)); c = t.vec("MULTIPLY", c, t.mix(t.math("MULTIPLY", t.math("SUBTRACT", 1., away), .55), attr("pt_tint"), (.078, .066, .030, 1.)))
        col, nor, orm = (c, n, o) if w is None else (t.mix(w, col, c), t.mix(w, nor, n), t.mix(w, orm, o))
    col = t.vec("MULTIPLY", col, t.mix(tread, tuple(q * (1.45 - .9 * min(rain, .5)) for q in (.95, .86, .68)) + (1.,), (1., 1., 1., 1.))); n3 = t.ramp(K.noise_node(t, pos, 17., 3), .34, .66); col = t.vec("SCALE", col, scale=t.math("ADD", .78, t.math("MULTIPLY", n2, .44))); col = t.vec("MULTIPLY", col, t.mix(tread, t.mix(n3, (.70, .66, .62, 1.), (1.28, 1.24, 1.16, 1.)), (1., 1., 1., 1.)));          # every stretch has its own earth, dark and peaty or pale and dry: from the air a way is not one line of one brown
    bare = t.math("SUBTRACT", 1., tread); wet = t.math("MULTIPLY", t.math("ADD", t.math("MULTIPLY", damp, .60 + .40 * rain), .30 * rain), t.math("ADD", .30, t.math("MULTIPLY", bare, .70))); wet = t.math("MINIMUM", wet, 1.)
    col = t.vec("SCALE", col, scale=t.math("SUBTRACT", 1., t.math("ADD", t.math("MULTIPLY", wet, .40), t.math("MULTIPLY", mark, .30)))); ro = three(orm); dry = ro[1]; ro_ = t.math("MULTIPLY", dry, t.math("SUBTRACT", 1., t.math("MULTIPLY", t.math("MULTIPLY", wet, t.ramp(t.math("ADD", n2, t.math("MULTIPLY", mark, .25)), .42, .66)), .50)))
    col = t.mix(pool, col, (.020, .016, .011, 1.)); ro_ = t.mix(pool, ro_, .05, "FLOAT"); v = t.vec("SCALE", t.vec("SUBTRACT", nor, (.5, .5, 1.)), scale=t.math("MULTIPLY", t.math("SUBTRACT", 1., pool), 1.25)); t.link(t.vec("NORMALIZE", t.vec("ADD", geo.outputs["Normal"], v)), b.inputs["Normal"])
    t.link(col, b.inputs["Base Color"]); t.link(ro_, b.inputs["Roughness"]); t.link(t.math("MULTIPLY", t.math("ADD", .06, t.math("MULTIPLY", bare, .24)), ro[0]), b.inputs["Specular IOR Level"]); K.TV.hazed(t, m, b); return m


def pools(G, K):
    """each pool is a level sheet; the ground itself cuts its shore"""
    lev = np.where(np.isfinite(G.a), G.a, -1e3); big = lev.copy()
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            big = np.maximum(big, np.roll(np.roll(lev, a, 0), b, 1))
    j, i = np.nonzero(big > -900)
    if not len(j):
        print("no pools", flush=True); return
    z0, x0, z = G.z0 + j * G.c, G.x0 + i * G.c, big[j, i]; co = np.stack([np.stack([x0 + a * G.c, -(z0 + b * G.c), z], 1) for a, b in ((0, 1), (1, 1), (1, 0), (0, 0))], 1).reshape(-1, 3); m = bpy.data.materials.new("PT_pool"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (.020, .0155, .0105, 1); b.inputs["Roughness"].default_value = .025; b.inputs["IOR"].default_value = 1.33; t = K.TV.NT(m); K.TV.hazed(t, m, b)
    quads("water_pool", co, np.arange(len(co)).reshape(-1, 4), [m]); print("pools:", round(float(np.isfinite(G.a).sum()) * G.c ** 2, 1), "m2 of water", flush=True)


# ------------------------------------------------------------------------------------------------ the edge and what lies about
LOD = ((6., ""), (14., "_lod1"), (30., "_lod2"), (1e9, "_lod3"))


def wedge(x, z, head, r, step, rng, wide=.72):
    m = int(r / step) + 1; g = np.arange(-m, m + 1) * step; X, Z = (q.ravel() for q in np.meshgrid(x + g, z + g)); X, Z = X + rng.uniform(-.5, .5, len(X)) * step, Z + rng.uniform(-.5, .5, len(Z)) * step; q = np.hypot(X - x, Z - z); o = (q < r) & (((X - x) * math.sin(head) - (Z - z) * math.cos(head)) > math.cos(wide) * q - .6); return X[o], Z[o], q[o]


def slope_of(t, x, z, e=.05):
    """the way down into the path: the unit vector against which d grows"""
    gx, gz = t.at(x + e, z)["d"] - t.at(x - e, z)["d"], t.at(x, z + e)["d"] - t.at(x, z - e)["d"]; n = np.maximum(np.hypot(gx, gz), 1e-6); return -gx / n, -gz / n


def thin(x, z, r, rng):
    """leaves points no closer to each other than r"""
    grid, out = {}, []
    for i in rng.permutation(len(x)):
        c = (int(x[i] // r), int(z[i] // r))
        if all(math.hypot(x[j] - x[i], z[j] - z[i]) >= r for a in (-1, 0, 1) for b in (-1, 0, 1) for j in grid.get((c[0] + a, c[1] + b), ())):
            grid.setdefault(c, []).append(i); out.append(i)
    return np.array(out, int)


def props(L, K, cam, head, up, rng):
    t = L.track; x, z = cam[0], cam[1]; got = {}; reach = math.sqrt(max(48. ** 2 - up * up, 0)); tags = t.tags

    def put(kind, px, pz, turn=None, s=1., sink=.004, lean=1., up_=0.):
        d = math.hypot(px - x, pz - z, up); v = dict(lip="abcd", sod="abc", stone="abc", straw="abc", pat="a", wool="a", scales="a", ropeend="a").get(kind, "ab"); n = f"dress_path_{kind}_{v[rng.integers(len(v))]}" + next(k for r, k in LOD if d < r); e = .12; h = L.height(np.array([px, px + e, px - e, px, px]), np.array([pz, pz, pz, pz - e, pz + e])); nrm = (-(h[1] - h[2]) / (2 * e) * lean, -(h[3] - h[4]) / (2 * e) * lean, 1.)
        K.put(n, K.T(px, pz, float(h[0]) - sink + up_, rng.uniform(0, 360) if turn is None else turn, s, nrm), "path_" + kind); got[kind] = got.get(kind, 0) + 1
    if reach < 2:
        return
    X, Z, r = wedge(x, z, head, min(reach, 34.), .16, rng); F = t.at(X, Z); d = F["d"]
    # ---- the lip, where the step is deep enough to break
    i = np.nonzero((np.abs(d - .02) < .035) & (r > .9))[0]; i = i[thin(X[i], Z[i], .34, rng)]
    if len(i):
        i = i[turf(L, X[i], Z[i])[1] > .6]
    if len(i):
        ex, ez = slope_of(t, X[i], Z[i]); D = t.at(X[i] + ex * .14, Z[i] + ez * .14)["depth"]
        for k, a, b, q in zip(i, ex, ez, D):
            if q > .028 and rng.random() < .62:
                put("lip", X[k] - a * .01, Z[k] - b * .01, math.degrees(math.atan2(-b, a)), rng.uniform(.75, 1.2), sink=.016, lean=.8)
    near = lambda what, R, px=X, pz=Z: np.max([np.exp(-((px - q[1]) ** 2 + (pz - q[2]) ** 2) / (R * R)) for q in tags if q[0] in what] + [0 * px], 0)  # noqa: E731
    things = [(o.name.split(".")[0], o.matrix_world.translation.x, -o.matrix_world.translation.y) for o in bpy.context.scene.objects if o.name.startswith(("dress_firewood", "dress_peatstack", "chop_block", "dress_netheap", "dress_hayrack"))]; by = lambda w, R: np.max([np.exp(-((X - q[1]) ** 2 + (Z - q[2]) ** 2) / (R * R)) for q in things if q[0].startswith(w)] + [0 * X], 0); cell = .16 ** 2; clear = L.floor.at(X, Z) < .05  # noqa: E731
    on = d < -.04; beside = np.abs(d) < 1.3; E = np.clip(1 - F["mud"] - F["wash"], 0, 1); rule = dict(
        sod=((d < -.02) & (d > -.26)) * (.30 + .3 * F["mud"]), stone=on * (.25 + 1.3 * F["wash"] + .35 * E), straw=(d < .5) * (1.0 * near(("byre",), 7.) + .5 * near(("door",), 4.) + 2. * by("dress_hayrack", 3.)), peat=(d < .3) * (.22 * near(("door",), 6.)) + 2.2 * by("dress_peatstack", 2.0),
        droppings=beside * (.045 + .35 * near(("byre", "gate"), 8.)), pat=beside * (.006 + .05 * near(("byre", "gate"), 9.)), shells=(d < 1.5) * 1.1 * near(("boat",), 5.) + .35 * (d < .6) * near(("rack",), 5.), scales=(d < .6) * (.7 * near(("boat",), 5.) + .5 * near(("rack",), 4.)), chips=3.0 * by(("dress_firewood", "chop_block"), 1.25) + .03 * on * near(("door",), 4.), wool=beside * (.008 + .05 * near(("gate",), 4.)), ropeend=(d < .8) * (.05 * near(("boat",), 6.) + .25 * by("dress_netheap", 2.5)))
    for kind, p in rule.items():
        far = dict(lip=34., sod=24., stone=30., brushwood=48.).get(kind, 16.); i = np.nonzero((rng.random(len(X)) < p * cell) & (r < far) & (r > .8) & clear)[0]
        for k in i:
            put(kind, X[k], Z[k], s=rng.uniform(.75, 1.2) * (1.3 if kind == "stone" and F["wash"][k] > .5 else 1), sink=.012 if kind == "stone" else .006 if kind in ("sod", "ropeend") else .002)
    # ---- over the worst: brushwood, or flat stones to step on
    S = t.S[~t.side & ~t.cart]; m = (S[:, :2] + S[:, 2:4]) / 2; m = m - np.stack(t.warp(m[:, 0], m[:, 1]), 1); u = np.clip((S[:, 4] + S[:, 5] - .55) / 1.55, 0, 1); W = t.W.at(m[:, 0], m[:, 1]); q = np.nonzero((W > .66) & (u > .30) & (t.W.at(m[:, 0], m[:, 1], t.slope) < .13) & (np.hypot(m[:, 0] - x, m[:, 1] - z) < reach) & (np.hypot(m[:, 0] - x, m[:, 1] - z) > 3.))[0]
    for n, k in enumerate(q[thin(m[q, 0], m[q, 1], 11., rng)] if len(q) else []):
        dx, dz = S[k, 2] - S[k, 0], S[k, 3] - S[k, 1]; l = max(math.hypot(dx, dz), 1e-6); dx, dz = dx / l, dz / l
        if n % 2 == 0:
            put("brushwood", m[k, 0], m[k, 1], math.degrees(math.atan2(-dz, dx)), 1., sink=-.012)
        else:
            for c in range(4):
                g = (c - 1.5) * .58; K.stand(L, "dress_steppingstone_" + "abcde"[rng.integers(5)], m[k, 0] + dx * g - dz * rng.normal(0, .09), m[k, 1] + dz * g + dx * rng.normal(0, .09), rng.uniform(0, 360), rng.uniform(.8, 1.05), sink=.045, tilt=.5); got["steppingstone"] = got.get("steppingstone", 0) + 1
    print("on the paths:", got, flush=True)


def edge(L, K, SW, cam, head, tint, reach=40.):
    """the grass at the very edge: small tufts that lean and hang over the lip, trodden ones on the strip in the middle; the clumps of grass/cover.py stop a hand's breadth outside"""
    t = L.track; rng = np.random.default_rng(23); hd = math.radians(head); x, z, h0 = cam; up = max(h0 - L.z(x, z), 0); reach = math.sqrt(max(reach ** 2 - up * up, 0)); from mathutils import Matrix, Vector; F_ = SW.field(); sc = bpy.context.scene.collection; n = 0  # noqa: E702
    for lod, (r0, r1, st, dens) in enumerate(((0, 7., .085, .95), (7., 16., .11, .9), (16., 40., .19, .9))):
        if r0 >= reach:
            break
        X, Z, r = wedge(x, z, hd, min(r1, reach), st, rng, .85); o = r >= r0; X, Z, r = X[o], Z[o], r[o]; d = t.at(X, Z)["d"]; o = (d > -.035) & (d < .15) & (rng.random(len(X)) < dens) & (L.floor.at(X, Z) < .05); X, Z, d = X[o], Z[o], d[o]
        if not len(X):
            continue
        _, g, hh = turf(L, X, Z); o = rng.random(len(X)) < (g - .35) * 1.6 * (1 - .75 * hh); X, Z, d = X[o], Z[o], d[o]
        if not len(X):
            continue
        ex, ez = slope_of(t, X, Z, .07); H = L.height(X - ex * .05, Z - ez * .05); col = SW.hue(X, Z, rng); col[:, 0] = np.minimum(col[:, 0], col[:, 1] * 1.12); col[:, 2] = np.minimum(col[:, 2], col[:, 1] * .55); long = TR.noise(X, Z, .9, 77)
        for i in range(len(X)):
            k = "tuft" if long[i] > .62 and rng.random() < .5 else "pasture" if long[i] > .45 else "lawn"; ab = SW.KINDS[k]; me = SW.lib(f"{k}_{ab[rng.integers(len(ab))]}" + (f"_lod{lod}" if lod else ""), K.TV.NT, tint); q = bpy.data.objects.new(f"PL_sward_edge.{n:05d}", me); sc.objects.link(q); s = rng.uniform(.26, .44) * (1.25 if lod == 2 else 1.); f = np.clip(1 - d[i] / .13, 0, 1) * rng.uniform(.25, 1.0); nrm = Vector((ex[i] * f * .75, -ez[i] * f * .75, 1)).normalized(); c = np.array(F_.get(k, (.05, .055, .015)))
            q.matrix_world = Matrix.Translation((X[i], -Z[i], float(H[i]) - .006)) @ Vector((0, 0, 1)).rotation_difference(nrm).to_matrix().to_4x4() @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Diagonal((s, s, s * rng.uniform(.8, 1.5), 1)); q.color = (*(col[i] * np.array([.58, .66, .62]) * rng.uniform(.8, 1.15) / c), 1); n += 1
    print("grass at the edge:", n, flush=True)
