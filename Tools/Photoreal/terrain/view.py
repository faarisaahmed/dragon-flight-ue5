"""Render the land from where a player flies.  bl.py view.py -- prep_dir out.png --cam x,z,height,heading(deg, 0 = north, 90 = east),pitch
    [--agl] [--fov 60] [--light sun|low|overcast] [--turn deg] [--res 1600x900] [--samples 64] [--haze 26000] [--ground dir]
A displaced mesh of the game's own grid; the splat material uses the shipped ground layers at the tile sizes and with the same
distance-blended two scales, triplanar rock and macro joints as LandscapeShader.inl.  Blender X = east, Y = north."""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio as S  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rockmat  # noqa: E402

ROOT = S.ROOT
GR = os.path.join(ROOT, "Data", "Photoreal", "Ground")
TILE = dict(Rock=("Basalt", 5.0), Scree=("Scree", 5.0), Grass=("Grass", 4.0), Heath=("Heath", 4.0), Bog=("Mud", 4.0), Forest=("Forest", 4.0), Sand=("Sand", 4.0),
            Shingle=("Shingle", 3.5), Boulder=("Boulder", 8.0), Snow=("Snow", 9.0), Peat=("Peat", 3.0))

_L = json.load(open(os.path.join(GR, "layers.json")))
TILE = {k: (key, float(_L.get(key, {}).get("tile_m", t))) for k, (key, t) in TILE.items()}                # the sizes that ship


HAZE = dict(col=(0.5, 0.55, 0.62, 1), d=24000.0)


def hazed(t, m, b):
    """aerial perspective in the shader itself, so skylines stay clean"""
    out = [q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"][0]
    e = t.new("ShaderNodeEmission"); e.inputs[0].default_value = HAZE["col"]
    mx = t.new("ShaderNodeMixShader")
    cam = t.new("ShaderNodeLightPath").outputs["Is Camera Ray"]
    f = t.math("SUBTRACT", 1.0, t.math("EXPONENT", t.math("MULTIPLY", t.new("ShaderNodeCameraData").outputs["View Distance"], -1.0 / HAZE["d"])))
    t.link(t.math("MULTIPLY", f, cam), mx.inputs[0]); t.link(b.outputs[0], mx.inputs[1]); t.link(e.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])


def grid(name, h, x0, z0, cell, hole=None, drop=0.0):
    n = h.shape[0]
    y, x = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    co = np.stack([x0 + x * cell, -(z0 + y * cell), h - drop], -1).reshape(-1, 3).astype("f4")
    a = (y[:-1, :-1] * n + x[:-1, :-1]).ravel()
    q = np.stack([a, a + n, a + n + 1, a + 1], 1)
    keep = h[:-1, :-1].ravel() > -30
    keep |= h[1:, 1:].ravel() > -30
    if hole:
        cx, cz = (x0 + (x[:-1, :-1] + 0.5) * cell).ravel(), (z0 + (y[:-1, :-1] + 0.5) * cell).ravel()
        keep &= ~((cx > hole[0] + cell) & (cx < hole[1] - cell) & (cz > hole[2] + cell) & (cz < hole[3] - cell))
    q = q[keep]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co)); me.vertices.foreach_set("co", co.ravel())
    me.loops.add(len(q) * 4); me.loops.foreach_set("vertex_index", q.ravel().astype("i4"))
    me.polygons.add(len(q)); me.polygons.foreach_set("loop_start", np.arange(len(q), dtype="i4") * 4)
    me.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def small(path, px):
    im = bpy.data.images.load(path, check_existing=False)
    im.name = os.path.basename(path) + f"@{px}"
    im.scale(px, px)
    im.pack()
    return im


def ndblur(a, k=5):
    for ax in (0, 1):
        a = sum(np.roll(a, i, ax) for i in range(-k, k + 1)) / (2 * k + 1)
    return a


class NT:
    def __init__(s, m):
        s.t = m.node_tree
        s.n = 0

    def new(s, kind, **k):
        o = s.t.nodes.new(kind)
        for a, b in k.items():
            setattr(o, a, b)
        s.n += 1
        return o

    def link(s, a, b):
        s.t.links.new(a, b)

    def math(s, op, a, b=None, c=None, clamp=False):
        o = s.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                o.inputs[i].default_value = v
            else:
                s.link(v, o.inputs[i])
        return o.outputs[0]

    def vec(s, op, a, b=None, scale=None):
        o = s.new("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                o.inputs[i].default_value = v
            else:
                s.link(v, o.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                o.inputs["Scale"].default_value = scale
            else:
                s.link(scale, o.inputs["Scale"])
        return o.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else 0]

    def img(s, path, vec, data=False, box=False, interp="Linear"):
        o = s.new("ShaderNodeTexImage")
        o.image = path if not isinstance(path, str) else bpy.data.images.load(path, check_existing=True)
        if data:
            o.image.colorspace_settings.name = "Non-Color"
        o.interpolation = interp
        if box:
            o.projection, o.projection_blend = "BOX", 0.3
        s.link(vec, o.inputs["Vector"])
        return o.outputs["Color"]

    def scaled(s, v, tile, rot=0.0, off=(0, 0, 0)):
        o = s.new("ShaderNodeMapping")
        o.inputs["Scale"].default_value = (1 / tile,) * 3
        o.inputs["Rotation"].default_value = (0, 0, rot)
        o.inputs["Location"].default_value = off
        s.link(v, o.inputs["Vector"])
        return o.outputs[0]

    def mix(s, f, a, b, kind="RGBA", blend="MIX"):
        o = s.new("ShaderNodeMix", data_type=kind)
        if kind == "RGBA":
            o.blend_type = blend
            I = [i for i in o.inputs if i.type == "RGBA"]
            out = [i for i in o.outputs if i.type == "RGBA"][0]
        else:
            I = [i for i in o.inputs if i.type == "VALUE" and i.name in "AB"]
            out = [i for i in o.outputs if i.type == "VALUE"][0]
        if isinstance(f, (int, float)):
            o.inputs[0].default_value = f
        else:
            s.link(f, o.inputs[0])
        for i, v in zip(I, (a, b)):
            if isinstance(v, (int, float, tuple)):
                i.default_value = v
            else:
                s.link(v, i)
        return out

    def ramp(s, v, lo, hi):
        o = s.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        o.inputs["From Min"].default_value, o.inputs["From Max"].default_value = lo, hi
        s.link(v, o.inputs["Value"])
        return o.outputs[0]


def land_material(name, d, meta, ground, detail=True):
    draft = ground
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = NT(m)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.35
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    span = (meta["n"] - 1) * meta["cell"]
    uv = t.new("ShaderNodeMapping")
    uv.inputs["Location"].default_value = (-meta["x0"] / span, 1 + meta["z0"] / span, 0)
    uv.inputs["Scale"].default_value = (1 / span, 1 / span, 0)
    t.link(pos, uv.inputs["Vector"])
    W = {}
    names = json.load(open(os.path.join(d, "meta.json")))["names"]
    for q in range(0, len(names), 3):
        c = t.img(os.path.join(d, f"{name}_w{q // 3}.png"), uv.outputs[0], data=True, interp="Cubic")
        sp = t.new("ShaderNodeSeparateColor")
        t.link(c, sp.inputs[0])
        for k, nm in enumerate(names[q:q + 3]):
            W[nm] = sp.outputs[k]
    dist = t.new("ShaderNodeCameraData").outputs["View Distance"]
    n1 = t.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1 / 210.0; n1.inputs["Detail"].default_value = 5
    t.link(pos, n1.inputs["Vector"])
    n2 = t.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 1 / 23.0; n2.inputs["Detail"].default_value = 6; n2.inputs["Roughness"].default_value = 0.62
    t.link(pos, n2.inputs["Vector"])
    tus = t.new("ShaderNodeTexNoise"); tus.inputs["Scale"].default_value = 1 / 5.0; tus.inputs["Detail"].default_value = 5; tus.inputs["Roughness"].default_value = 0.68
    t.link(pos, tus.inputs["Vector"])
    fd = t.math("ADD", t.ramp(dist, 90, 700), t.math("MULTIPLY", t.math("SUBTRACT", n1.outputs[0], 0.5), 1.1), clamp=True)
    fd = t.math("MAXIMUM", fd, t.ramp(dist, 450, 1300))
    fine = t.math("SUBTRACT", n2.outputs[0], 0.5)
    col = nor = rough = tot = None
    # the rock is its own recipe (rockmat.py) and decides itself where it shows; what the masks call rock is turf on its ledges, rubble where it lies flat
    MASK, RK = rockmat.rock(t, pos, None, bpy, "mask")["mask"], rockmat.rock(t, pos, W["wet"], bpy)
    W["Grass"] = t.math("ADD", W["Grass"], W["Rock"])                          # the masks' old Rock weight is turf: rock is decided by rockmat alone
    for ln, (key, tile) in TILE.items():
        if ln == "Rock":
            continue
        if os.path.exists(os.path.join(GR, key, f"T_{key}_nor_gl.jpg")):            # the shipped 4K layer; `ground` holds small drafts for the ones still baking
            ground = GR
        else:
            ground = draft
            print("draft layer in this picture:", key)
        P = os.path.join(ground, key, f"T_{key}_")
        rock = False
        a = t.scaled(pos, tile)
        a2 = t.scaled(pos, tile * 4.3, 0.0 if rock else 0.7, (0.31, 0.17, 0.4))
        a3 = t.scaled(pos, tile * 9.7, 0.0 if rock else 2.2, (0.77, 0.41, 0.13))
        c = t.mix(fd, t.img(P + "diff.jpg", a, box=rock), t.mix(0.5, t.img(small(P + "diff.jpg", 256), a2, box=rock), t.img(small(P + "diff.jpg", 256), a3, box=rock)))
        lum = t.vec("DOT_PRODUCT", c, (0.21, 0.72, 0.07))
        meanc = json.load(open(os.path.join(ground, "layers.json")))[key]["mean_linear"]
        c = t.mix(t.math("MULTIPLY", t.ramp(dist, 500, 3000), 0.85), c, (*meanc, 1))
        mean = json.load(open(os.path.join(ground, "layers.json")))[key]["mean_linear"]
        ml = 0.21 * mean[0] + 0.72 * mean[1] + 0.07 * mean[2]
        if ln in ("Grass", "Heath", "Bog"):
            f = t.math("ADD", W["green"], t.math("MULTIPLY", fine, 0.55), clamp=True)
            c = t.mix(1.0, c, t.mix(f, (0.86, 0.70, 0.52, 1), (0.40, 0.55, 0.36, 1)), blend="MULTIPLY")
            mac = t.mix(n1.outputs[0], (0.66, 0.66, 0.66, 1), (1.30, 1.30, 1.24, 1))
            c = t.mix(1.0, c, mac, blend="MULTIPLY")
            # tussock and rush: light and dark at a few metres, still there from the air
            c = t.vec("SCALE", c, scale=t.math("ADD", 1.0, t.math("ADD", t.math("MULTIPLY", fine, 1.9), t.math("MULTIPLY", t.math("SUBTRACT", tus.outputs[0], 0.5), 2.6))))
        if ln == "Scree":                                                               # black and dripping beside the falls
            c = t.vec("SCALE", c, scale=t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.ramp(t.math("ADD", W["wet"], t.math("MULTIPLY", fine, 0.6)), 0.35, 0.8), 0.62)))
        # the layer's own light and dark decide who wins where two meet
        k = t.math("MULTIPLY", W[ln], t.math("POWER", 2.0, t.math("MULTIPLY", t.math("SUBTRACT", t.math("DIVIDE", lum, ml), 1.0), 1.6)))
        k = t.ramp(t.math("ADD", k, t.math("MULTIPLY", t.math("MULTIPLY", t.math("ADD", fine, t.math("SUBTRACT", tus.outputs[0], 0.5)), 1.3), t.math("MULTIPLY", W[ln], t.math("SUBTRACT", 1.0, W[ln])))), 0.10, 0.85)
        sc = t.vec("SCALE", c, scale=k)
        nn = t.vec("SCALE", t.vec("SUBTRACT", t.mix(fd, t.img(P + "nor_gl.jpg", a, True, rock), t.img(small(P + "nor_gl.jpg", 256), a2, True, rock)), (0.5, 0.5, 0.5)), scale=k)
        ra = t.new("ShaderNodeSeparateColor"); t.link(t.img(P + "arm.jpg", a, True, rock), ra.inputs[0])
        rg = t.math("MULTIPLY", ra.outputs[1], k)
        col = sc if col is None else t.vec("ADD", col, sc)
        nor = nn if nor is None else t.vec("ADD", nor, nn)
        rough = rg if rough is None else t.math("ADD", rough, rg)
        tot = k if tot is None else t.math("ADD", tot, k)
    inv = t.math("DIVIDE", 1.0, t.math("MAXIMUM", tot, 0.02))
    col, nor, rough = t.vec("SCALE", col, scale=inv), t.vec("SCALE", nor, scale=inv), t.math("MULTIPLY", rough, inv)
    sep = t.new("ShaderNodeSeparateXYZ"); t.link(pos, sep.inputs[0])
    splash = t.ramp(t.math("ADD", sep.outputs[2], t.math("MULTIPLY", fine, 5.0)), 0.3, 4.5)   # wet, weed-black foot
    col = t.vec("SCALE", col, scale=t.math("ADD", 0.38, t.math("MULTIPLY", splash, 0.62)))
    rough = t.math("SUBTRACT", rough, t.math("MULTIPLY", t.math("SUBTRACT", 1.0, splash), 0.35))
    t.link(col, b.inputs["Base Color"])
    t.link(rough, b.inputs["Roughness"])
    # tangent-space xy laid on the world (as the game does): bend the normal
    g = t.new("ShaderNodeNewGeometry")
    nxy = t.vec("SCALE", t.vec("MULTIPLY", nor, (2.0, 2.0, 0.0)), scale=t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.ramp(dist, 200, 1200), 0.85)))
    turf = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", W["Scree"], 0.4))
    hgt = None
    for wl, amp, det in ((26.0, 4.2, 3), (7.0, 1.9, 4), (1.6, 0.62, 3), (0.5, 0.16, 2)):
        nn_ = t.new("ShaderNodeTexNoise"); nn_.inputs["Scale"].default_value = 1 / wl; nn_.inputs["Detail"].default_value = det; t.link(pos, nn_.inputs["Vector"])
        v = t.math("MULTIPLY", nn_.outputs[0], amp)
        hgt = v if hgt is None else t.math("ADD", hgt, v)
    sepz = t.new("ShaderNodeSeparateXYZ"); t.link(pos, sepz.inputs[0])
    nsep = t.new("ShaderNodeSeparateXYZ"); t.link(g.outputs["True Normal"], nsep.inputs[0])
    tilt = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.ramp(nsep.outputs[2], 0.80, 0.95)), t.ramp(nsep.outputs[2], 0.60, 0.74))                        # sheep walks on the steep braes
    walk = t.math("PINGPONG", t.math("ADD", sepz.outputs[2], t.math("MULTIPLY", n2.outputs[0], 5.0)), 0.55)
    hgt = t.math("ADD", hgt, t.math("MULTIPLY", t.math("MULTIPLY", walk, tilt), t.math("MULTIPLY", t.math("MULTIPLY", 0.36, t.ramp(n2.outputs[0], 0.42, 0.62)), t.math("SUBTRACT", 1.0, t.ramp(dist, 250, 900)))))
    hgt = t.math("MULTIPLY", hgt, turf)
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.9; bp.inputs["Distance"].default_value = 1.0
    t.link(hgt, bp.inputs["Height"])
    t.link(t.vec("NORMALIZE", t.vec("ADD", bp.outputs["Normal"], nxy)), b.inputs["Normal"])
    rb = t.new("ShaderNodeBsdfPrincipled"); rb.inputs["Specular IOR Level"].default_value = 0.35              # two surfaces, one mask (a lerp of the attributes in the game)
    t.link(RK["color"], rb.inputs["Base Color"]); t.link(RK["rough"], rb.inputs["Roughness"])
    t.link(t.vec("NORMALIZE", t.vec("ADD", t.new("ShaderNodeNewGeometry").outputs["Normal"], RK["bend"])), rb.inputs["Normal"])
    both = t.new("ShaderNodeMixShader"); t.link(MASK, both.inputs[0]); t.link(b.outputs[0], both.inputs[1]); t.link(rb.outputs[0], both.inputs[2])
    hazed(t, m, both)
    return m


def sea(H4, foam=True):
    bpy.ops.mesh.primitive_plane_add(size=160000, location=(0, 0, 0))
    o = bpy.context.object
    m = bpy.data.materials.new("sea")
    m.use_nodes = True
    t = NT(m)
    b = m.node_tree.nodes["Principled BSDF"]
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    b.inputs["Base Color"].default_value = (0.010, 0.021, 0.025, 1)
    b.inputs["Roughness"].default_value = 0.12
    b.inputs["IOR"].default_value = 1.33
    h = None
    for wl, amp, det, rot in ((55, 1.0, 3, 0.5), (13, 0.30, 4, 0.9), (2.7, 0.07, 3, 0.2)):
        n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = det
        mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / wl, 0.38 / wl, 1 / wl); mp.inputs["Rotation"].default_value = (0, 0, rot)
        t.link(pos, mp.inputs[0]); t.link(mp.outputs[0], n.inputs["Vector"])
        v = t.math("MULTIPLY", n.outputs[0], amp)
        h = v if h is None else t.math("ADD", h, v)
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.8; bp.inputs["Distance"].default_value = 1.6
    t.link(h, bp.inputs["Height"]); t.link(bp.outputs[0], b.inputs["Normal"])
    # surf along the shore: distance to the land, broken by noise
    from mathutils import kdtree  # noqa: F401
    n = H4.shape[0]
    land = H4 > 0
    d = np.where(land, 0, 1e9).astype("f4")
    for _ in range(5):                                            # a cheap distance in cells (22 m)
        p = np.pad(d, 1, constant_values=1e9)
        d = np.minimum.reduce([d, p[:-2, 1:-1] + 1, p[2:, 1:-1] + 1, p[1:-1, :-2] + 1, p[1:-1, 2:] + 1])
    f = ndblur(ndblur(np.clip(1 - np.minimum(d, 9) / 3.2, 0, 1), 1), 1) * 0.9
    im = bpy.data.images.new("foam", n, n, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    px = np.ones((n, n, 4), "f4"); px[..., :3] = f[::-1, :, None]
    im.pixels.foreach_set(px.ravel())
    uv = t.new("ShaderNodeMapping"); uv.inputs["Scale"].default_value = (1 / 45000,) * 3; uv.inputs["Location"].default_value = (0.5, 0.5, 0)
    t.link(pos, uv.inputs[0])
    ti = t.new("ShaderNodeTexImage"); ti.image = im; ti.interpolation = "Cubic"; ti.extension = "EXTEND"; t.link(uv.outputs[0], ti.inputs[0])
    nz = t.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1 / 16.0; nz.inputs["Detail"].default_value = 9; nz.inputs["Roughness"].default_value = 0.68; t.link(pos, nz.inputs["Vector"])
    fo = t.ramp(t.math("ADD", t.math("MULTIPLY", ti.outputs[0], 0.62), t.math("MULTIPLY", nz.outputs[0], 0.95)), 0.86, 1.12)
    t.link(t.mix(fo, (0.010, 0.021, 0.025, 1), (0.62, 0.66, 0.67, 1)), b.inputs["Base Color"])
    t.link(t.math("ADD", 0.12, t.math("MULTIPLY", fo, 0.6)), b.inputs["Roughness"])
    hazed(t, m, b)
    o.data.materials.append(m)


FAR = {"pieces": 7000.0}                              # metres round the view centre where cliff pieces are drawn (--pieces)


def blocks(path, cam, ground, turf, reach=2600.0, eye=None):
    """the pieces of cliff_placements.json near the camera (kitlite.py's light copies of the exported kit) and the field stones
    FULL=80 in the environment: pieces whose middle is within 80 m of the camera are the exported .glb files themselves"""
    full = float(os.environ.get("FULL", 0))
    from mathutils import Matrix
    lite = os.path.join(S.ROOT, "Data", "Photoreal", "_cache", "terrain", "kitlite")
    near = lambda p, r: math.hypot(p["x"] - cam[0], p["z"] - cam[1]) < r  # noqa: E731
    P = [p for p in json.load(open(path))["placements"] if near(p, reach if p["piece"].startswith("boulder") else FAR["pieces"])]
    st = path.replace("cliff_placements", "stone_placements").replace("place_test", "stone_test").replace("place_v", "stone_v")
    if os.path.exists(st):
        q = json.load(open(st))
        P += [dict(piece=q["pieces"][r[5]], x=r[0], z=r[1], base=r[2], yaw=r[3], scale=r[4], sink=0.3 * r[4]) for r in q["rows"] if math.hypot(r[0] - cam[0], r[1] - cam[1]) < 1700]
    base, missing, one = {}, {}, {}
    for p in P:
        k = p["piece"]; whole = math.hypot(p["x"] - (eye or cam)[0], p["z"] - (eye or cam)[1]) < full; k = k + "|glb" if whole else k
        if k not in base:
            f = os.path.join(S.ROOT, "Data", "Photoreal", "Cliffs", k[:-4] + ".glb") if whole else os.path.join(lite, k + ".blend")
            if not os.path.exists(f):
                missing[k] = missing.get(k, 0) + 1
                continue
            if whole:
                was = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=f); got = [q for q in bpy.data.objects if q not in was]
            else:
                with bpy.data.libraries.load(f) as (src, dst):
                    dst.objects = src.objects
                got = dst.objects
            o = max((q for q in got if q and q.type == "MESH"), key=lambda q: len(q.data.polygons))
            base[k] = (o.data, o.matrix_world.copy())
            if whole:
                print("exported file", k[:-4], len(o.data.polygons), "triangles", flush=True)
                for q in got:
                    for c_ in list(q.users_collection):
                        c_.objects.unlink(q)
            for i, m_ in enumerate(o.data.materials):                               # the turf on the pieces is the land's own ground, by world position
                if m_ and m_.name.startswith("M_CliffTurf"):
                    o.data.materials[i] = turf
            for i, m_ in enumerate(o.data.materials):                               # one set of the kit's materials for all pieces, or their textures fill the memory
                if m_ and m_ != turf:
                    o.data.materials[i] = one.setdefault(m_.name.split(".")[0], m_)
            for m_ in o.data.materials:
                if m_ == turf:
                    continue
                b_ = m_ and next((q for q in m_.node_tree.nodes if q.type == "BSDF_PRINCIPLED"), None)
                if b_ and not m_.get("hz") and b_.inputs["Base Color"].links:                                    # the kit under the same tint as the land's rock
                    s_ = b_.inputs["Base Color"].links[0].from_socket; h_ = m_.node_tree.nodes.new("ShaderNodeVectorMath"); h_.operation = "SCALE"
                    h_.inputs["Scale"].default_value = rockmat.R["tint"]; m_.node_tree.links.new(s_, h_.inputs[0])
                    x_ = m_.node_tree.nodes.new("ShaderNodeVectorMath"); x_.operation = "MAXIMUM"; x_.inputs[1].default_value = (rockmat.R["floor"],) * 3
                    m_.node_tree.links.new(h_.outputs[0], x_.inputs[0]); m_.node_tree.links.new(x_.outputs[0], b_.inputs["Base Color"])
                if b_ and not m_.get("hz"):
                    m_["hz"] = 1; hazed(NT(m_), m_, b_)
        me, mw = base[k]
        o = bpy.data.objects.new("b", me)
        o.matrix_world = (Matrix.Translation((p["x"], -p["z"], p["base"] - p["sink"])) @ Matrix.Rotation(math.radians(-p["yaw"]), 4, "Z") @ Matrix.Scale(p["scale"], 4)
                          @ Matrix.Diagonal((-1 if p.get("mirror") else 1, 1, 1, 1)) @ mw)
        bpy.context.scene.collection.objects.link(o)
    bpy.data.orphans_purge(do_recursive=True)
    print(len(P), "pieces; no light copy of", missing)


def inland(world, cam, hn, meta, reach=5200.0):
    """the lakes and streams of World.json: flat sheets on the lakes, ribbons on the ground for the streams, white where they fall"""
    W = json.load(open(world))
    V, F, white = [], [], []
    for L in W["lakes2"]:
        c = L["cell"]; ox, oz = -22500 + L["i0"] * c, -22500 + L["j0"] * c
        if math.hypot(ox + L["w"] * c / 2 - cam[0], oz + L["h"] * c / 2 - cam[1]) > reach + 1500:
            continue
        m = np.zeros(L["w"] * L["h"], bool); pos, wet = 0, False
        for r in L["rle"]:
            m[pos:pos + r] = wet; pos += r; wet = not wet
        m = np.pad(m.reshape(L["h"], L["w"]), 1)
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0); m = m | np.roll(m, 1, 1) | np.roll(m, -1, 1)      # the ground cuts the true edge
        for j, i in zip(*np.nonzero(m)):
            x, z, n = ox + (i - 1.5) * c, oz + (j - 1.5) * c, len(V)
            V += [(x, -z, L["level"]), (x + c, -z, L["level"]), (x + c, -z - c, L["level"]), (x, -z - c, L["level"])]
            white += [0.0] * 4; F.append((n + 3, n + 2, n + 1, n))
    x0, z0, cl = meta["x0"], meta["z0"], meta["cell"]

    def ground(x, z):
        u, v = np.clip((x - x0) / cl, 0, hn.shape[1] - 1.001), np.clip((z - z0) / cl, 0, hn.shape[0] - 1.001)
        i, j = u.astype(int), v.astype(int); u, v = u - i, v - j
        return (hn[j, i] * (1 - u) + hn[j, i + 1] * u) * (1 - v) + (hn[j + 1, i] * (1 - u) + hn[j + 1, i + 1] * u) * v
    rng = np.random.default_rng(4)
    for r in W["rivers"]:
        p = np.array(r["pts"], float)
        e = (hn.shape[0] - 1) * cl
        if np.hypot(p[:, 0] - cam[0], p[:, 1] - cam[1]).min() > reach or (p[:, 0] < x0).any() or (p[:, 0] > x0 + e).any() or (p[:, 1] < z0).any() or (p[:, 1] > z0 + e).any():
            continue
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))])
        if d[-1] < 8:
            continue
        q = np.arange(0, d[-1], 2.5)
        x, z, w = (np.interp(q, d, p[:, k]) for k in (0, 1, 3))
        wob = np.convolve(rng.normal(0, 1, len(q) + 12), np.ones(13) / 13, "valid") * 2.2
        tx, tz = np.gradient(x), np.gradient(z); t_ = np.maximum(np.hypot(tx, tz), 1e-6); nx, nz = -tz / t_, tx / t_
        x, z = x + nx * wob, z + nz * wob
        # the line of lowest ground within a few metres
        cand = np.array([ground(x + nx * a, z + nz * a) for a in (-5, -2.5, 0, 2.5, 5)]); a = np.array([-5, -2.5, 0, 2.5, 5])[cand.argmin(0)]
        a = np.convolve(np.pad(a, 3, mode="edge"), np.ones(7) / 7, "valid"); x, z = x + nx * a, z + nz * a
        y = ground(x, z)
        w = w * (0.8 + 0.35 * np.convolve(rng.normal(0, 1, len(q) + 4), np.ones(5) / 5, "valid"))
        fall = np.clip((np.abs(np.gradient(y, 2.5)) - 0.20) / 0.75, 0, 1)
        n = len(V)
        for k in range(len(q)):
            for s_ in (-1, -0.33, 0.33, 1):
                ax, az = x[k] + nx[k] * s_ * w[k] / 2, z[k] + nz[k] * s_ * w[k] / 2
                V.append((ax, -az, float(max(ground(np.array([ax]), np.array([az]))[0], y[k])) + (0.22 if abs(s_) < 1 else -0.05) + 0.5 * fall[k]))
                white.append(float(fall[k]))
        for k in range(len(q) - 1):
            if abs(y[k + 1] - y[k]) > 3.5:                                 # sheer: curtains() draws it
                continue
            for i in range(3):
                F.append((n + 4 * k + i, n + 4 * k + i + 1, n + 4 * k + i + 5, n + 4 * k + i + 4))
    curtains(W, cam, reach)
    if not V:
        return
    me = bpy.data.meshes.new("water"); me.from_pydata(V, [], F); me.update()
    at = me.attributes.new("white", "FLOAT", "POINT"); at.data.foreach_set("value", np.array(white, "f4"))
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new("water", me); bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new("water"); m.use_nodes = True
    t = NT(m); b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["IOR"].default_value = 1.33
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    wh = t.new("ShaderNodeAttribute"); wh.attribute_name = "white"
    mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.6, 1.6, 0.16); t.link(pos, mp.inputs[0])
    n = t.new("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = 6; n.inputs["Roughness"].default_value = 0.7; t.link(mp.outputs[0], n.inputs["Vector"])
    f = t.ramp(t.math("ADD", t.math("MULTIPLY", wh.outputs["Fac"], 0.85), t.math("MULTIPLY", n.outputs[0], 0.75)), 0.52, 1.05)
    t.link(t.mix(f, (0.016, 0.022, 0.020, 1), (0.74, 0.78, 0.80, 1)), b.inputs["Base Color"])
    t.link(t.math("ADD", 0.07, t.math("MULTIPLY", f, 0.55)), b.inputs["Roughness"])
    rp = t.new("ShaderNodeTexNoise"); rp.inputs["Scale"].default_value = 0.55; rp.inputs["Detail"].default_value = 4; t.link(pos, rp.inputs["Vector"])
    bp = t.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.35; bp.inputs["Distance"].default_value = 0.12; t.link(rp.outputs[0], bp.inputs["Height"]); t.link(bp.outputs[0], b.inputs["Normal"])
    al = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.ramp(t.math("ADD", n.outputs[0], t.math("MULTIPLY", f, 0.3)), 0.36, 0.52)), t.ramp(wh.outputs["Fac"], 0.35, 0.8)))
    t.link(al, b.inputs["Alpha"])
    hazed(t, m, b)
    me.materials.append(m)
    print("inland water:", len(F), "faces")


def curtains(W, cam, reach):
    """the falls themselves: strands of white water down falls[].path (fallpath.py), and the spray at the foot"""
    rng = np.random.default_rng(9)
    V, F, uv, M, MF, muv = [], [], [], [], [], []
    for f in W["falls"]:
        if not f.get("path") or math.hypot(f["x"] - cam[0], f["z"] - cam[1]) > reach:
            continue
        p = np.array(f["path"], float)
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); q = np.arange(0, s[-1] + 0.8, 0.8)
        x, z, y = (np.interp(q, s, p[:, k]) for k in range(3))
        lx, lz = -f["dz"], f["dx"]; seed = rng.uniform(0, 900)
        for lay in range(3):
            n, C_ = len(V), 11
            sway = np.convolve(rng.normal(0, 1, len(q) + 14), np.ones(15) / 15, "valid") * 0.7
            for k in range(len(q)):
                w = f["w"] * (0.55 + 0.20 * lay + 0.45 * q[k] / max(q[-1], 1)) * min(1, 0.6 + q[k] / 8)
                for c in range(C_):
                    u = c / (C_ - 1) * 2 - 1; out = 0.25 * lay + 0.35 * (1 - u * u)
                    V.append((x[k] + lx * (u * w / 2 + sway[k]) + f["dx"] * out, -(z[k] + lz * (u * w / 2 + sway[k]) + f["dz"] * out), y[k])); uv.append((u * w / 2 + seed + 40 * lay, q[k], abs(u)))
            F += [(n + C_ * k + c, n + C_ * k + c + 1, n + C_ * (k + 1) + c + 1, n + C_ * (k + 1) + c) for k in range(len(q) - 1) for c in range(C_ - 1)]
        for _ in range(9):                                        # spray, facing the camera
            r = f["w"] * rng.uniform(0.7, 1.5); cx, cz = x[-1] + lx * rng.normal(0, 0.45) * f["w"] + f["dx"] * 1.5, z[-1] + lz * rng.normal(0, 0.45) * f["w"] + f["dz"] * 1.5
            a = math.atan2(cz - cam[1], cx - cam[0]); rx, rz = -math.sin(a), math.cos(a); n = len(M)
            for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                M.append((cx + rx * du * r, -(cz + rz * du * r), y[-1] + r * (0.35 + dv))); muv.append((du, dv, rng.uniform(0, 50) if du == -1 == dv else muv[-1][2]))
            MF.append((n, n + 1, n + 2, n + 3))
    for name, vv, ff, at_ in (("falls", V, F, uv), ("spray", M, MF, muv)):
        if not vv:
            continue
        me = bpy.data.meshes.new(name); me.from_pydata(vv, [], ff); me.update()
        me.attributes.new("fuv", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.array(at_, "f4").ravel())
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        m = bpy.data.materials.new(name); m.use_nodes = True; t = NT(m); b = m.node_tree.nodes["Principled BSDF"]
        a_ = t.new("ShaderNodeAttribute"); a_.attribute_name = "fuv"
        sp = t.new("ShaderNodeSeparateXYZ"); t.link(a_.outputs["Vector"], sp.inputs[0])
        nz = t.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6; nz.inputs["Roughness"].default_value = 0.68
        b.inputs["Roughness"].default_value = 0.6; b.inputs["Base Color"].default_value = (0.80, 0.84, 0.86, 1)
        if name == "falls":
            mp = t.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.2, 0.13, 0.0); t.link(a_.outputs["Vector"], mp.inputs[0]); t.link(mp.outputs[0], nz.inputs["Vector"])
            edge = t.math("MULTIPLY", t.math("POWER", sp.outputs[2], 2.0), 0.30)
            al = t.math("MULTIPLY", t.ramp(t.math("SUBTRACT", nz.outputs[0], edge), 0.36, 0.60), 0.80)
        else:
            nz.inputs["Scale"].default_value = 1.6; t.link(a_.outputs["Vector"], nz.inputs["Vector"])
            r2 = t.math("ADD", t.math("MULTIPLY", sp.outputs[0], sp.outputs[0]), t.math("MULTIPLY", sp.outputs[1], sp.outputs[1]))
            al = t.math("MULTIPLY", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, r2, clamp=True), t.ramp(nz.outputs[0], 0.30, 0.75)), 0.30)
        t.link(al, b.inputs["Alpha"]); hazed(t, m, b); me.materials.append(m); o.visible_shadow = name == "falls"
    print("falls drawn:", len(F), "faces")


def meadow(cam, head, hn, meta, prep, reach):
    """plants of the exported kit on the ground in front of the camera"""
    sys.path.insert(0, os.path.join(S.ROOT, "Tools", "Photoreal", "plants"))
    import scene as SC
    names = json.load(open(os.path.join(prep, "meta.json")))["names"]
    A = {}
    for q in range(0, len(names), 3):
        im = bpy.data.images.load(os.path.join(prep, f"near_w{q // 3}.png")); n = im.size[0]
        a = np.empty(n * n * 4, "f4"); im.pixels.foreach_get(a); a = a.reshape(n, n, 4)[::-1]
        for k, nm in enumerate(names[q:q + 3]):
            A[nm] = a[..., k].copy()
        bpy.data.images.remove(im)
    rng = np.random.default_rng(7)
    e = (meta["n"] - 1) * meta["cell"]
    dx = np.gradient(hn, meta["cell"])
    KIT = dict(Grass=["turf_short_1m_a", "turf_short_1m_b", "fescue_mid_1m_a", "fescue_mid_1m_b", "fescue_long_1m_a"], Heath=["heather_green_1m_a", "heather_green_1m_b", "crowberry_1m_a", "fescue_mid_1m_b", "crowberry_1m_b"],
               Bog=["bog_1m_a", "bog_1m_b", "bog_1m_c", "sedge_wet_1m_a", "sedge_wet_1m_b", "bog_1m_d"])
    got, r = 0, 0.0
    hd = math.radians(head)
    st = 0.92
    n = int(reach / st)
    for j in range(-n, n + 1):
        for i in range(-n, n + 1):
            x, z = cam[0] + i * st, cam[1] + j * st
            r = math.hypot(x - cam[0], z - cam[1])
            if r > reach or ((x - cam[0]) * math.sin(hd) - (z - cam[1]) * math.cos(hd) < 0.5 * r and r > 4):
                continue
            u, v = (x - meta["x0"]) / meta["cell"], (z - meta["z0"]) / meta["cell"]
            a, b = int(v), int(u); fu, fv = u - b, v - a
            y = (hn[a, b] * (1 - fu) + hn[a, b + 1] * fu) * (1 - fv) + (hn[a + 1, b] * (1 - fu) + hn[a + 1, b + 1] * fu) * fv
            pj, pi = int((z - meta["z0"]) / e * (A["Grass"].shape[0] - 1)), int((x - meta["x0"]) / e * (A["Grass"].shape[0] - 1))
            p = np.array([A[k][pj, pi] for k in ("Grass", "Heath", "Bog")])
            if rng.random() > p.sum() * 1.25 or y < 0.6:
                continue
            k = ("Grass", "Heath", "Bog")[rng.choice(3, p=p / p.sum())]
            nn = np.array([-dx[1][a, b], dx[0][a, b], 1.0]); nn /= np.linalg.norm(nn)
            SC.put("PL_" + KIT[k][rng.integers(len(KIT[k]))], x, -z, float(y) - 0.02, rng.random() * 6.28, rng.uniform(0.95, 1.15), tuple(nn))
            got += 1
    print("plant patches:", got)
    # the woods of the forest mask (the game's scatter plants them from the same picture), so that no forest floor lies bare in a review
    F, wood = A["Forest"], [k for k in ("pine_wind_a", "pine_wind_b", "spruce_wind_a", "spruce_wind_b", "birch_a", "birch_b", "birch_c") if os.path.exists(os.path.join(S.ROOT, "Data/Photoreal/Plants", f"PL_{k}.glb"))]
    far, st, trees = float(os.environ.get("TREES", 260)), 6.5, 0
    for j in range(-int(far / st), int(far / st) + 1):
        for i in range(-int(far / st), int(far / st) + 1):
            x, z = cam[0] + (i + rng.uniform(-.45, .45)) * st, cam[1] + (j + rng.uniform(-.45, .45)) * st; r = math.hypot(x - cam[0], z - cam[1])
            if not wood or r > far or r < 4 or (x - cam[0]) * math.sin(hd) - (z - cam[1]) * math.cos(hd) < 0.5 * r:
                continue
            u, v = (x - meta["x0"]) / meta["cell"], (z - meta["z0"]) / meta["cell"]; a, b = int(v), int(u)
            m = F.shape[0] - 1; w = F[int((z - meta["z0"]) / e * m), int((x - meta["x0"]) / e * m)]
            if rng.random() < w * 1.1 - .15:
                SC.put("PL_" + wood[rng.integers(len(wood))], x, -z, float(hn[a:a + 2, b:b + 2].min()) - .1, rng.random() * 6.28, rng.uniform(.7, 1.15)); trees += 1
    print("trees:", trees)


def cloud_shadows(cover, z=2600.0):
    bpy.ops.mesh.primitive_plane_add(size=120000, location=(0, 0, z))
    o = bpy.context.object
    o.visible_camera = o.visible_glossy = o.visible_diffuse = False
    m = bpy.data.materials.new("cloudshadow")
    m.use_nodes = True
    t = NT(m)
    m.node_tree.nodes.remove(m.node_tree.nodes["Principled BSDF"])
    pos = t.new("ShaderNodeNewGeometry").outputs["Position"]
    n = t.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1 / 2600.0; n.inputs["Detail"].default_value = 6; t.link(pos, n.inputs["Vector"])
    tr = t.new("ShaderNodeBsdfTransparent")
    t.link(t.mix(t.ramp(n.outputs[0], 0.62 - cover * 0.3, 0.72 - cover * 0.3), (1, 1, 1, 1), (0.22, 0.24, 0.27, 1)), tr.inputs[0])
    t.link(tr.outputs[0], [q for q in m.node_tree.nodes if q.type == "OUTPUT_MATERIAL"][0].inputs[0])
    o.data.materials.append(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prep"); ap.add_argument("out")
    ap.add_argument("--cam", action="append", required=True)
    ap.add_argument("--look", default="AgX - High Contrast"); ap.add_argument("--noblocks", action="store_true"); ap.add_argument("--agl", action="store_true"); ap.add_argument("--fov", type=float, default=62)
    ap.add_argument("--light", default="sun"); ap.add_argument("--sun", type=float, default=7.5); ap.add_argument("--turn", type=float, default=0)
    ap.add_argument("--res", default="1600x900"); ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--haze", type=float, default=52000); ap.add_argument("--clouds", type=float, default=0.4)
    ap.add_argument("--ground", default=GR); ap.add_argument("--exposure", type=float, default=0.5)
    ap.add_argument("--place", default=os.path.join(ROOT, "Data", "Photoreal", "World", "cliff_placements.json")); ap.add_argument("--world", default=os.path.join(ROOT, "Data", "Photoreal", "World", "World.json")); ap.add_argument("--plants", type=float, default=0); ap.add_argument("--pieces", type=float, default=7000)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    FAR["pieces"] = a.pieces
    S.reset()
    sky = bpy.data.images.load(os.path.join(S.CACHE, "hdri", S.LIGHTS[a.light][0] + "_4k.hdr"))
    w_, h_ = sky.size
    px = np.empty(w_ * h_ * 4, "f4"); sky.pixels.foreach_get(px); px = px.reshape(h_, w_, 4)
    band = np.minimum(px[h_ // 2 + 4:h_ // 2 + h_ // 45, :, :3], 3).mean((0, 1))
    HAZE["col"], HAZE["d"] = (*[float(v) * k for v, k in zip(band, (0.74, 0.88, 1.06))], 1), a.haze
    print("horizon", band)
    # the sun: where the sky has it, as a lamp (the file's own disc is clipped)
    lum = ndblur(px[..., :3].sum(2))
    r_, c_ = divmod(int(np.argmax(lum[h_ // 2:])), w_); r_ += h_ // 2
    el, az = (r_ + 0.5) / h_ * math.pi - math.pi / 2, (c_ + 0.5) / w_ * 2 * math.pi
    print("sun elevation", math.degrees(el), "azimuth", math.degrees(az))
    del px
    sc = S.cycles(tuple(map(int, a.res.split("x"))), a.samples, a.exposure)
    meta = json.load(open(os.path.join(a.prep, "meta.json")))
    H4 = np.load(os.path.join(a.prep, "H4.npy"))
    nr, fr = meta["near"], meta["far"]
    e = (nr["n"] - 1) * nr["cell"]
    hn, hf = np.load(os.path.join(a.prep, "near.npy")), np.load(os.path.join(a.prep, "far.npy"))
    o = grid("near", hn, nr["x0"], nr["z0"], nr["cell"])
    o.data.materials.append(land_material("near", a.prep, nr, a.ground))
    o = grid("far", hf, fr["x0"], fr["z0"], fr["cell"], hole=(nr["x0"], nr["x0"] + e, nr["z0"], nr["z0"] + e), drop=1.0)
    o.data.materials.append(land_material("far", a.prep, fr, a.ground))
    sea(H4)
    pl = a.place
    c0 = list(map(float, a.cam[0].split(",")))
    if a.world != "none" and os.path.exists(a.world):
        inland(a.world, c0, hn, nr)
    if a.plants:
        meadow(c0, c0[3], hn, nr, a.prep, a.plants)
    if os.path.exists(pl) and not a.noblocks:
        hd = math.radians(c0[3])
        blocks(pl, (c0[0] + math.sin(hd) * 1300, c0[1] - math.cos(hd) * 1300), a.ground, o.data.materials[0], eye=c0)
    if a.clouds > 0:
        cloud_shadows(a.clouds)
    S.world(a.light, a.turn)
    if a.sun > 0:
        # Blender looks a direction up at u = 0.5 - atan2(y, x) / 2 pi, after turning it by `turn`
        ph = math.pi - az - math.radians(a.turn)
        d = (math.cos(ph) * math.cos(el), math.sin(ph) * math.cos(el), math.sin(el))
        print("sun comes from heading", (90 - math.degrees(ph)) % 360)
        from mathutils import Vector
        lamp = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        lamp.data.energy, lamp.data.angle, lamp.data.color = a.sun, math.radians(0.55), {"low": (1.0, 0.72, 0.46)}.get(a.light, (1.0, 0.93, 0.84))
        lamp.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
        sc.collection.objects.link(lamp)
    sc.view_settings.exposure = a.exposure
    sc.view_settings.look = a.look
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam); sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = 1.0, 200000
    cam.data.angle = math.radians(a.fov)
    n8 = H4.shape[0]
    for k, c in enumerate(a.cam):
        x, z, h, head, pitch = map(float, c.split(","))
        if a.agl:
            q = (n8 - 1) / 45000
            h += max(0.0, float(H4[int((z + 22500) * q), int((x + 22500) * q)]))
        cam.location = (x, -z, h)
        cam.rotation_euler = (math.radians(90 + pitch), 0, math.radians(-head))
        S.render(a.out if len(a.cam) == 1 else a.out.replace(".png", f"_{k}.png"))


if __name__ == "__main__":
    main()
