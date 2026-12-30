"""The same ground from far away: bakes a tiling 16 x 16 m picture (colour, normal, roughness) looking straight down on the exported patches,
so the landscape under and beyond the plants has exactly their colour.  bl.py plants/far.py -- [turf moor bog], then python3 far.py"""
import json
import os
import sys
import numpy as np
try:
    import bpy
except ImportError:      # second half, in plain Python: write the texture sets
    import glob
    import texlib as T
    GAIN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'far_gain.json')))     # measured with scene.py match_*
    for f in glob.glob(os.path.join(T.CACHE, "polyhaven", "plants_far_*.npz")):
        d = {q: a.astype(np.float32) for q, a in np.load(f).items()}
        k = f.split("_")[-1][:-4]
        gain = GAIN.get(k, (1, 1, 1))
        T.save("pl_far_" + k, np.clip(d["c"] * np.array(gain, np.float32), .004, .8), d["n"], np.full(d["c"].shape[:2], .88, np.float32), ao=np.ones(d["c"].shape[:2], np.float32))      # the gain already holds the shade between the plants
    sys.exit()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import scene as C  # noqa: E402
import studio as S  # noqa: E402
import view as V  # noqa: E402
V.MACRO = 0          # the pictures carry no large-scale tint: the landscape adds it
N, RES = 16, 2048
KINDS = ("turf", "fescue", "moor", "heath", "bog", "sedge")


def shot(path):
    sc = bpy.context.scene
    sc.render.filepath = path
    sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "16"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path, check_existing=False); im.colorspace_settings.name = "Non-Color"
    a = np.array(im.pixels[:], np.float32).reshape(RES, RES, -1)[::-1, :, :3].copy()
    bpy.data.images.remove(im); os.remove(path)
    return a


def main():
    for k in [a for a in sys.argv[sys.argv.index("--") + 1:]] or KINDS:
        S.reset(); C.LIB.clear(); S.cycles((RES, RES), 48)
        sc = bpy.context.scene
        sc.view_settings.view_transform = "Raw"; sc.view_settings.exposure = 0
        sc.cycles.use_denoising = False
        r = np.random.default_rng(5)

        def wrap(nm, x, y, a, z):
            for dx in (-N, 0, N):
                for dy in (-N, 0, N):
                    if -5 < x + dx < N + 5 and -5 < y + dy < N + 5:
                        C.put(nm, x + dx, y + dy, 0, a, z)
        t, p4 = C.of(k, 1), C.of(k, 4)
        if k == "turf":
            t = [q for q in t for _ in range(3)] + ["PL_turf_flower_1m_a"]
        for i in range(N):
            for j in range(N):
                a = r.integers(4) * np.pi / 2 * C.KIND[k][2]
                c = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ [-.5, -.5]
                wrap(t[r.integers(len(t))], i + .5 + c[0], j + .5 + c[1], a, 1)
        # the uneven 4 m patches over about half of it, repeated across the borders: thick and thin places wider than a tile, and no seam
        for _ in range(16 if C.KIND[k][2] else 44):
            wrap(p4[r.integers(len(p4))], r.uniform(0, N), r.uniform(0, N), r.uniform(-C.KIND[k][1], C.KIND[k][1]), r.uniform(.7, 1.1))
        cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
        cam.data.type = "ORTHO"; cam.data.ortho_scale = N; cam.location = (N / 2, N / 2, 5); cam.data.clip_end = 20
        w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (1, 1, 1, 1)
        em = []
        for m in bpy.data.materials:
            if not m.use_nodes:
                continue
            nt = m.node_tree
            b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            o = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if not b or not b.inputs["Base Color"].links:
                continue
            e = nt.nodes.new("ShaderNodeEmission"); nt.links.new(b.inputs["Base Color"].links[0].from_socket, e.inputs[0]); nt.links.new(e.outputs[0], o.inputs["Surface"])
            em.append((nt, e, o))
        tmp = os.path.join(S.CACHE, "plants_far.exr")
        bg.inputs[1].default_value = 0
        col = shot(tmp)
        for nt, e, o in em:
            q = nt.nodes.new("ShaderNodeNewGeometry"); v = nt.nodes.new("ShaderNodeVectorMath"); v.operation = "MULTIPLY_ADD"; v.inputs[1].default_value = v.inputs[2].default_value = (.5, .5, .5)
            nt.links.new(q.outputs["Normal"], v.inputs[0]); nt.links.new(v.outputs[0], e.inputs[0])
        nor = shot(tmp)
        for nt, e, o in em:
            d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (.12, .12, .12, 1); nt.links.new(d.outputs[0], o.inputs["Surface"])
        bg.inputs[1].default_value = 1
        vis = np.clip(shot(tmp).mean(-1) / .13, 0, 1)
        n = nor * 2 - 1; n[..., 2] = np.maximum(n[..., 2], .15); n[..., :2] *= .8; n /= np.linalg.norm(n, axis=-1, keepdims=True)
        c = np.clip(col, .004, .8)          # plain albedo: the shade between the plants goes into the AO picture alone
        print("[far]", k, "albedo", np.round(col.mean((0, 1)), 3), "with shade", np.round(c.mean((0, 1)), 3), flush=True)
        np.savez_compressed(os.path.join(S.CACHE, f"plants_far_{k}.npz"), c=c.astype(np.float16), n=(n * .5 + .5).astype(np.float16), v=vis.astype(np.float16))


main()
