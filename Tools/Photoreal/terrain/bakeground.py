"""Ground layers as straight-down pictures of real things: the exported plants growing side by side, the scanned stones lying in a heap.
Tiling, true height, normal, albedo and open sky per texel.   bl.py terrain/bakeground.py -- Grass Heath Mud Shingle Boulder [--res 4096]
-> _cache/terrain/bake_<Key>.npz (c albedo, n normal, h metres, v sky); ground.py turns them into the shipped layers."""
import glob
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
PH = os.path.dirname(HERE)
for p in (PH, os.path.join(PH, "plants")):
    sys.path.insert(0, p)
import studio as S  # noqa: E402
import scene as SC  # noqa: E402
import view as V  # noqa: E402

V.MACRO = 0
CACHE = os.path.join(S.ROOT, "Data/Photoreal/_cache/terrain")
KIT = os.path.join(S.ROOT, "Data/Photoreal/Cliffs")
# key: tile in m, [(patch, share)], [(loose piece, number, scale from, to)]
PL = {   # one family lies underneath from edge to edge, the others stand in it as drifts, so no square metre shows
    "Grass": (6, [("turf_short_1m_a", 1), ("turf_short_1m_b", 1)],
              [("fescue_mid_drift_a", 40, .7, 1.3), ("fescue_mid_drift_b", 40, .7, 1.3), ("fescue_drift_a", 9, .6, .9), ("fescue_drift_b", 9, .6, .9)]),
    "Heath": (6, [("heather_green_1m_a", 1), ("heather_green_1m_b", 1)],
              [("crowberry_drift_a", 26, .7, 1.3), ("fescue_drift_a", 16, .6, 1.0), ("fescue_drift_b", 16, .6, 1.0), ("fescue_mid_drift_a", 22, .7, 1.1), ("heather_green_drift_a", 14, .6, 1.1), ("heather_green_drift_b", 14, .6, 1.1), ("heather_flower_drift_a", 3, .5, .8)]),
    "Mud": (6, [("bog_1m_a", 1), ("bog_1m_b", 1), ("bog_1m_c", 1), ("bog_1m_d", 1)],
            [("sedge_drift_a", 34, .5, 1.1), ("fescue_mid_drift_b", 10, .6, 1.0), ("heather_green_drift_b", 7, .4, .8), ("crowberry_drift_a", 6, .4, .8)]),
}
ST = {   # tile, stones: (piece, size of the piece as made), sizes in m (from, to, power), how many
    "Shingle": (3.0, ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c"], (0.020, 0.19, 2.2), 17000),
    "Boulder": (8.0, ["boulder_sea_a", "boulder_sea_b", "boulder_sea_c", "boulder_sea_b", "boulder_sea_a", "boulder_sea_c", "boulder_angular_a", "boulder_angular_d"], (0.13, 0.95, 1.9), 9000),
}


def shot(path, res):
    sc = bpy.context.scene
    sc.render.filepath = path
    sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "32"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path, check_existing=False); im.colorspace_settings.name = "Non-Color"
    a = np.empty(res * res * im.channels, np.float32); im.pixels.foreach_get(a)
    a = a.reshape(res, res, -1)[::-1, :, :3].copy()
    bpy.data.images.remove(im); os.remove(path)
    return a


def heap(key, rng):
    T, names, (lo, hi, pw), count = ST[key]
    lib = {}
    for n in names:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(KIT, n + ".glb"))
        new = [o for o in bpy.data.objects if o not in before]
        o = max((q for q in new if q.type == "MESH"), key=lambda q: len(q.data.polygons))
        bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
        m = o.modifiers.new("d", "DECIMATE"); m.ratio = min(1, (7000 if key == "Shingle" else 26000) / len(o.data.polygons)); bpy.ops.object.modifier_apply(modifier="d")
        me = o.data
        v = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
        mw = np.array(o.matrix_world)[:3, :3]; v = v @ mw.T; c = (v.max(0) + v.min(0)) / 2; e = (v.max(0) - v.min(0)) / 2
        lib[n] = (me, Matrix.Translation([-q for q in c]) @ o.matrix_world.copy(), e)
        for q in new:
            bpy.data.objects.remove(q)
        for mt in me.materials:                                                 # each stone its own grey
            nt = mt.node_tree; b = next(q for q in nt.nodes if q.type == "BSDF_PRINCIPLED"); src = b.inputs["Base Color"].links[0].from_socket
            oi = nt.nodes.new("ShaderNodeObjectInfo"); r = nt.nodes.new("ShaderNodeValToRGB"); L = nt.links.new
            r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (.50, .50, .52, 1), (1.0, .97, .92, 1)
            q = r.color_ramp.elements.new(.80); q.color = (1.0, .96, .90, 1); q = r.color_ramp.elements.new(.86); q.color = (1.0, .74, .58, 1); q = r.color_ramp.elements.new(.93); q.color = (1.45, 1.42, 1.36, 1)
            dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = 999; L(oi.outputs["Object Index"], dv.inputs[0]); L(dv.outputs[0], r.inputs[0]); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1; mx.clamp_result = False
            # a stone rolled by the sea is one even grey with a fine grain: the scan's broad pale clouds go, its cracks and grain stay
            hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = .22; hs.inputs["Value"].default_value = 1; L(src, hs.inputs["Color"])
            g_ = nt.nodes.new("ShaderNodeGamma"); g_.inputs[1].default_value = .30 if "sea" in n else .55; L(hs.outputs[0], g_.inputs[0])
            tc = nt.nodes.new("ShaderNodeTexCoord"); ns = nt.nodes.new("ShaderNodeTexNoise"); ns.inputs["Detail"].default_value = 9; ns.inputs["Roughness"].default_value = .78; ns.inputs["Scale"].default_value = 9.0; L(tc.outputs["Object"], ns.inputs["Vector"])
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = .30; mr.inputs["From Max"].default_value = .70; mr.inputs["To Min"].default_value = .11 if "sea" in n else .10; mr.inputs["To Max"].default_value = .26 if "sea" in n else .22; L(ns.outputs[0], mr.inputs[0])
            vs = nt.nodes.new("ShaderNodeVectorMath"); vs.operation = "SCALE"; L(g_.outputs[0], vs.inputs[0]); L(mr.outputs[0], vs.inputs["Scale"])
            L(vs.outputs[0], mx.inputs["A"]); L(r.outputs[0], mx.inputs["B"]); L(mx.outputs["Result"], b.inputs["Base Color"])
    n = 768
    H = np.zeros((n, n), np.float32); cell = T / n
    u = rng.random(count)
    size = (lo ** (1 - pw) + u * (hi ** (1 - pw) - lo ** (1 - pw))) ** (1 / (1 - pw))       # length of the longest side, power law
    # random order: a beach is laid down by every storm
    made = 0
    full = False
    for t, s in enumerate(np.concatenate([size, lo * rng.uniform(.55, 1.5, 0 if key == "Shingle" else 2600)])):
        full = full or (H.mean() > 0.75 * hi and made > 400)
        if full and t < count:                                                 # deep enough: only the small stuff between them is still missing
            continue
        k = names[rng.integers(len(names))]; me, m0, e = lib[k]
        sc = s / (2 * e.max()); q = np.array([1.0, rng.uniform(.72, 1.15), rng.uniform(.55, .95)]); a = e * sc * q
        f_ = q
        yaw, tx, ty = rng.uniform(0, 6.283), rng.normal(0, .22), rng.normal(0, .22)
        up = Matrix.Rotation(ty, 4, "Y") @ Matrix.Rotation(tx, 4, "X")
        if rng.random() < .3:
            up = up @ Matrix.Rotation(math.pi, 4, "X")
        R = Matrix.Rotation(yaw, 4, "Z") @ up
        r = max(1, int(np.ceil(a[:2].max() / cell)))
        yy, xx = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1), indexing="ij")
        cx, cy = xx * cell, yy * cell
        px, py = (cx * math.cos(yaw) + cy * math.sin(yaw)) / a[0], (-cx * math.sin(yaw) + cy * math.cos(yaw)) / a[1]
        q = px * px + py * py
        ins = q < .96
        if not ins.any():
            ins[r, r] = True; q[r, r] = 0
        cap = np.sqrt(np.maximum(1 - q, .02)) * a[2]
        best = None
        for _ in range(14):
            j, i = rng.integers(n), rng.integers(n)
            J, I = (yy + j) % n, (xx + i) % n
            z = float((H[J, I] + cap)[ins].max()) if s > lo * 3 else float(np.percentile((H[J, I] + cap)[ins], 88))
            if best is None or z < best[0]:
                best = (z, j, i, J, I)
        z, j, i, J, I = best
        z -= .10 * a[2]
        sub = H[J, I]; H[J, I] = np.where(ins, np.maximum(sub, z + cap * .9), sub)
        made += 1
        x, y = (i + .5) * cell, (j + .5) * cell
        mg = a.max() + 6 * hi                                                 # and as many beyond the border as can take light from it
        tint = int(rng.integers(1000))                                         # the copies over the border are the same stone: the same grey
        for dx in (-T, 0, T):
            for dy in (-T, 0, T):
                if -mg < x + dx < T + mg and -mg < y + dy < T + mg:
                    o = bpy.data.objects.new("s", me); o.pass_index = tint; o.matrix_world = Matrix.Translation((x + dx, y + dy, z)) @ R @ Matrix.Diagonal((sc, sc * f_[1], sc * f_[2], 1)) @ m0
                    bpy.context.scene.collection.objects.link(o)
    bpy.ops.mesh.primitive_plane_add(size=T * 3, location=(T / 2, T / 2, 0))
    m = bpy.data.materials.new("floor"); m.use_nodes = True
    r = m.node_tree.nodes.new("ShaderNodeRGB"); r.outputs[0].default_value = (.045, .043, .040, 1); m.node_tree.links.new(r.outputs[0], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    bpy.context.object.data.materials.append(m)
    print(key, made, "stones, heap", round(float(H.mean()), 3), "m deep, bare", round(float((H < .002).mean()), 3))
    return T


def meadow(key, rng):
    T, patches, loose = PL[key]
    names = np.concatenate([[k] * n for k, n in patches])
    g = rng.permutation(np.resize(names, T * T)).reshape(T, T)
    for i in range(-1, T + 1):
        for j in range(-1, T + 1):
            SC.put("PL_" + g[i % T, j % T], i, j)
    for nm, n, s0, s1 in loose:
        for _ in range(n):
            x, y, a, z = rng.uniform(0, T), rng.uniform(0, T), rng.random() * 6.28, rng.uniform(s0, s1)
            for dx in (-T, 0, T):
                for dy in (-T, 0, T):
                    if -1.6 < x + dx < T + 1.6 and -1.6 < y + dy < T + 1.6:
                        SC.put("PL_" + nm, x + dx, y + dy, 0, a, z)
    return T


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    res = int(av[av.index("--res") + 1]) if "--res" in av else 4096
    for key in [a for a in av if a in PL or a in ST]:
        S.reset(); SC.LIB.clear(); S.cycles((res, res), 32)
        sc = bpy.context.scene
        sc.view_settings.view_transform = "Raw"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0; sc.cycles.use_denoising = False
        rng = np.random.default_rng(sum(map(ord, key)))
        T = (meadow if key in PL else heap)(key, rng)
        cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
        cam.data.type = "ORTHO"; cam.data.ortho_scale = T; cam.location = (T / 2, T / 2, 14); cam.data.clip_end = 40
        w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = 0
        em = []
        for m in bpy.data.materials:
            if not m.use_nodes:
                continue
            nt = m.node_tree
            b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None); o = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if not b or not o:
                continue
            e = nt.nodes.new("ShaderNodeEmission")
            if b.inputs["Base Color"].links:
                nt.links.new(b.inputs["Base Color"].links[0].from_socket, e.inputs[0])
            else:
                e.inputs[0].default_value = b.inputs["Base Color"].default_value
            nt.links.new(e.outputs[0], o.inputs["Surface"]); em.append((nt, e, o))
        tmp = os.path.join(CACHE, f"bake_{key}.exr")
        col = shot(tmp, res)
        for nt, e, o in em:
            q = nt.nodes.new("ShaderNodeNewGeometry"); v = nt.nodes.new("ShaderNodeVectorMath"); v.operation = "MULTIPLY_ADD"; v.inputs[1].default_value = v.inputs[2].default_value = (.5, .5, .5)
            nt.links.new(q.outputs["Normal"], v.inputs[0]); nt.links.new(v.outputs[0], e.inputs[0])
        nor = shot(tmp, res)
        for nt, e, o in em:
            q = nt.nodes.new("ShaderNodeNewGeometry"); s = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(q.outputs["Position"], s.inputs[0])
            a = nt.nodes.new("ShaderNodeMath"); a.inputs[1].default_value = 1.0; nt.links.new(s.outputs[2], a.inputs[0]); nt.links.new(a.outputs[0], e.inputs[0])
        hgt = shot(tmp, res)[..., 0] - 1
        for nt, e, o in em:
            d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (.12, .12, .12, 1); nt.links.new(d.outputs[0], o.inputs["Surface"])
        bg.inputs[1].default_value = 1; sc.cycles.samples = 64
        vis = np.clip(shot(tmp, res).mean(-1) / .13, 0, 1)
        n = nor * 2 - 1; n[..., 2] = np.maximum(n[..., 2], .12); n /= np.linalg.norm(n, axis=-1, keepdims=True)
        print("[bake]", key, "albedo", np.round(col.mean((0, 1)), 4), "height", np.percentile(hgt, (1, 50, 99)).round(3), "sky", round(float(vis.mean()), 2), flush=True)
        np.savez(os.path.join(CACHE, f"bake_{key}.npz"), c=np.clip(col, 0, 1).astype(np.float16), n=n.astype(np.float16), h=hgt.astype(np.float32), v=vis.astype(np.float16), tile=T)


main()
