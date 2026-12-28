"""The shared material library in Blender 4.5.   import sys; sys.path.insert(0, ".../Tools/Photoreal/materials"); import matlib as M

  M.info("SilverPine")                              the MANIFEST entry (tile_m, albedo, height_m ...)
  m = M.material("SilverPine")                      Principled material, exports to glTF. UVs in TILES (1 UV unit = one tile)
  m = M.material("SilverPine", uv="metres")         the same for UVs in METRES (adds KHR_texture_transform: check your importer reads it)
  M.material(..., res="2K", vcol="Col", tint=(.9,.8,.7), rough=.8, normal=1)      1K/2K/4K files; vertex colour and factor multiplies
  M.material(..., wet=0.7)                          rain-wet: darker and smoother (factors only, so it exports)
  M.box_uv(obj, "BasaltFieldstoneA", seed=3)        box-projects metres into the active UV map in tiles of that set, random offset per loose part
  M.scale_uv(obj, "SilverPine", offset=(u, v))      UVs you made in metres -> tiles
  M.displace(obj, "Peat", strength=1)               pushes the vertices of a dense mesh out along normals with the set's Height (needs tile UVs)
  M.rope("shroud", points, 0.03, "TarredRope")      a laid rope with real strands under the texture
  M.export(path, objs)                              glb with the right options (vertex colour only where the material uses it)
  M.bake(obj, "wall_a", out, layers=[...], size=4096)   several sets blended by masks into one unique texture set; see bake()
"""
import json
import math
import os

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
LIB = os.path.join(ROOT, "Data", "Photoreal", "Materials")
_man = None


def info(name):
    global _man
    if _man is None or name not in _man:
        _man = json.load(open(os.path.join(LIB, "MANIFEST.json")))["sets"]
    if name not in _man:
        raise KeyError(f"no material set {name}; there are: {', '.join(_man)}")
    return _man[name]


def path(name, kind="BaseColor", res="4K"):
    f = info(name)["files"][kind]
    if res != "4K" and kind != "Height":
        f = f.replace(".jpg", f"_{res}.jpg")
    return os.path.join(LIB, name, f)


def image(name, kind="BaseColor", res="4K"):
    im = bpy.data.images.load(path(name, kind, res), check_existing=True)
    im.colorspace_settings.name = "sRGB" if kind == "BaseColor" else "Non-Color"
    return im


def _occlusion():
    g = bpy.data.node_groups.get("glTF Material Output")
    if not g:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        g.nodes.new("NodeGroupInput")
    return g


def _wire(m, base, nor, orm, vcol=None, tint=None, rough=1.0, normal=1.0, scale=None):
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links.new
    b = N["Principled BSDF"]
    vec = None
    if scale:
        uv, mp = N.new("ShaderNodeUVMap"), N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (scale, scale, 1)
        L(uv.outputs["UV"], mp.inputs["Vector"])
        vec = mp.outputs["Vector"]

    def tex(im):
        t = N.new("ShaderNodeTexImage")
        t.image = im
        if vec:
            L(vec, t.inputs["Vector"])
        return t
    t = tex(base)
    c = t.outputs["Color"]

    def times(c, other=None, const=None):
        x = N.new("ShaderNodeMix")
        x.data_type, x.blend_type = "RGBA", "MULTIPLY"
        x.inputs["Factor"].default_value = 1
        L(c, x.inputs["A"])
        if other:
            L(other, x.inputs["B"])
        else:
            x.inputs["B"].default_value = (*const, 1)
        return x.outputs["Result"]
    if vcol:
        a = N.new("ShaderNodeVertexColor")
        a.layer_name = vcol
        c = times(c, a.outputs["Color"])
    if tint and tuple(tint) != (1, 1, 1):
        c = times(c, const=tint)
    L(c, b.inputs["Base Color"])
    o, s = tex(orm), N.new("ShaderNodeSeparateColor")
    L(o.outputs["Color"], s.inputs["Color"])
    r = s.outputs["Green"]
    if rough != 1:
        k = N.new("ShaderNodeMath")
        k.operation = "MULTIPLY"
        k.inputs[1].default_value = rough
        L(r, k.inputs[0])
        r = k.outputs[0]
    L(r, b.inputs["Roughness"])
    L(s.outputs["Blue"], b.inputs["Metallic"])
    g = N.new("ShaderNodeGroup")
    g.node_tree = _occlusion()
    L(s.outputs["Red"], g.inputs["Occlusion"])
    n, nm = tex(nor), N.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal
    L(n.outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def material(name, uv="tiles", tile=None, res="4K", vcol=None, tint=None, rough=1.0, normal=1.0, wet=0.0, two_sided=False, key=None):
    """uv: 'tiles' or 'metres'. tile: metres per repeat, only with uv='metres' (default: the true size). key: a suffix to force a separate material."""
    if uv not in ("tiles", "metres"):
        raise ValueError("uv must be 'tiles' or 'metres'")
    if uv == "tiles" and tile:
        raise ValueError("tile= needs uv='metres'; with uv='tiles' the scale is in the UVs (box_uv / scale_uv take tile=)")
    t = tuple(tint or (1, 1, 1))
    if wet:
        t = tuple(v * (1 - 0.42 * wet) for v in t)
        rough *= 1 - 0.5 * wet
    opt = [res if res != "4K" else "", f"t{tile:g}" if tile else ("m" if uv == "metres" else ""), "vc" if vcol else "",
           "" if t == (1, 1, 1) else "c" + "".join(f"{int(v * 99):02d}" for v in t), "" if rough == 1 else f"r{rough:.2f}", "" if normal == 1 else f"n{normal:.2f}", "2s" if two_sided else "", key or ""]
    nm = "PR_" + "_".join([name] + [o for o in opt if o])
    if nm in bpy.data.materials:
        return bpy.data.materials[nm]
    sc = None if uv == "tiles" else 1 / (tile or info(name)["tile_m"])
    m = _wire(bpy.data.materials.new(nm), image(name, "BaseColor", res), image(name, "Normal", res), image(name, "ORM", res), vcol, t, rough, normal, sc)
    m.use_backface_culling = not two_sided
    return m


# ---------------------------------------------------------------- UVs and relief
def _uv(me, name=None):
    l = me.uv_layers.get(name) if name else me.uv_layers.active
    return l or me.uv_layers.new(name=name or "UVMap")


def scale_uv(obj, name, tile=None, offset=(0, 0), uvmap=None):
    l = _uv(obj.data, uvmap)
    a = np.zeros(len(l.data) * 2, "f4")
    l.data.foreach_get("uv", a)
    a = a.reshape(-1, 2) / (tile or info(name)["tile_m"]) + np.array(offset, "f4")
    l.data.foreach_set("uv", a.astype("f4").ravel())
    obj.data.update()


def _parts(me):
    """a number per vertex: which loose part it belongs to"""
    e = np.zeros(len(me.edges) * 2, "i4")
    me.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    p = np.arange(len(me.vertices))
    while True:
        q = p.copy()
        np.minimum.at(q, e[:, 0], p[e[:, 1]])
        np.minimum.at(q, e[:, 1], p[e[:, 0]])
        q = q[q]
        if (q == p).all():
            return p
        p = q


def box_uv(obj, name, tile=None, seed=0, along="z", per_part=True, uvmap=None):
    """Box projection in true scale. along: the object axis that the material's V (grain, 'up') follows. Every loose part gets its own offset."""
    me = obj.data
    t = tile or info(name)["tile_m"]
    n = len(me.loops)
    vi, no, co = np.zeros(n, "i4"), np.zeros(len(me.polygons) * 3, "f4"), np.zeros(len(me.vertices) * 3, "f4")
    me.loops.foreach_get("vertex_index", vi)
    me.polygons.foreach_get("normal", no)
    me.vertices.foreach_get("co", co)
    tot = np.zeros(len(me.polygons), "i4")
    me.polygons.foreach_get("loop_total", tot)
    ax = np.repeat(np.abs(no.reshape(-1, 3)).argmax(1), tot)
    P = co.reshape(-1, 3)[vi]
    uv = np.zeros((n, 2), "f4")
    for k, (u, v) in enumerate(PLANES[along]):
        s = ax == k
        uv[s] = P[s][:, (u, v)]
    uv /= t
    if per_part and info(name)["tileable"]:
        pt = _parts(me)[vi].astype("u4")
        h = ((pt + 1 + seed * 7919) * np.uint32(2654435761)) & 0xFFFFFFFF
        uv[:, 0] += (h & 0xFFFF) / 65536
        uv[:, 1] += (h >> 16) / 65536
    l = _uv(me, uvmap)
    l.data.foreach_set("uv", uv.astype("f4").ravel())
    me.update()


# for faces that look along x, y, z: which axes give U and V, by the grain direction
PLANES = {"z": ((1, 2), (0, 2), (0, 1)), "x": ((1, 2), (2, 0), (1, 0)), "y": ((2, 1), (0, 2), (0, 1))}


def rope(name, pts, d, mat="HempRope", seg=36, relief=0.2, res="2K", vcol=None):
    """A laid three-strand rope of diameter d along a line of points (metres, any spacing that follows the curve). The strands are real shape and sit
    exactly under the texture's strands: this puts a ring every d/14, about 40 000 triangles a metre at 25 mm. For far or long rigging give
    seg below 20: a plain tube on your own points, the strands then come from the normal map only. relief: groove depth, part of the radius."""
    from mathutils import Vector
    pts = [Vector(p) for p in pts]
    if seg < 20:
        relief = 0
    else:                                                                   # fewer rings than this alias the grooves into scales
        ext = [2 * pts[0] - pts[1]] + pts + [2 * pts[-1] - pts[-2]]
        fine = []
        for a, b, c, e in zip(ext, ext[1:], ext[2:], ext[3:]):
            m = max(1, math.ceil((c - b).length / (d / 14)))
            for q in range(m):
                x = q / m
                fine.append(0.5 * (2 * b + (c - a) * x + (2 * a - 5 * b + 4 * c - e) * x * x + (3 * b - a - 3 * c + e) * x ** 3))
        pts = fine + [pts[-1]]
    t0 = (pts[1] - pts[0]).normalized()
    up = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    P, UV, F, s, n = [], [], [], 0.0, seg + 1
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        up = (up - t * up.dot(t)).normalized()
        b = t.cross(up)
        s += (p - pts[i - 1]).length if i else 0
        v = s / (math.pi * d)
        for k in range(n):
            u = k / seg
            f = 3 * (u - v)
            f -= math.floor(f)
            r = d / 2 * (1 - relief + relief * math.sqrt(max(0.0, 1 - (2 * f - 1) ** 2)))
            a = 2 * math.pi * u
            P.append(p + (up * math.cos(a) + b * math.sin(a)) * r)
            UV.append((u, v))
    for i in range(len(pts) - 1):
        for k in range(seg):
            q = i * n + k
            F.append((q, q + 1, q + n + 1, q + n))
    F += [tuple(range(seg - 1, -1, -1)), tuple((len(pts) - 1) * n + k for k in range(seg))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(P, [], F)
    l = me.uv_layers.new(name="UVMap")
    vi = np.zeros(len(me.loops), "i4")
    me.loops.foreach_get("vertex_index", vi)
    l.data.foreach_set("uv", np.array(UV, "f4")[vi].ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(me.polygons), True))
    me.materials.append(material(mat, res=res, vcol=vcol))
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def height(name, res=1024):
    im = image(name, "Height")
    w, h = im.size
    a = np.zeros(w * h * 4, "f4")
    im.pixels.foreach_get(a)
    k = w // res
    return a.reshape(h, w, 4)[..., 0].reshape(res, k, res, k).mean((1, 3))      # row 0 = v 0


def displace(obj, name, strength=1.0, uvmap=None, mid=0.6):
    me = obj.data
    H = height(name)
    n = H.shape[0]
    l = _uv(me, uvmap)
    uv, vi = np.zeros(len(l.data) * 2, "f4"), np.zeros(len(me.loops), "i4")
    l.data.foreach_get("uv", uv)
    me.loops.foreach_get("vertex_index", vi)
    q = uv.reshape(-1, 2) * n - 0.5
    i, f = np.floor(q).astype(int), q - np.floor(q)
    g = lambda a, b: H[(i[:, 1] + b) % n, (i[:, 0] + a) % n]
    h = (g(0, 0) * (1 - f[:, 0]) + g(1, 0) * f[:, 0]) * (1 - f[:, 1]) + (g(0, 1) * (1 - f[:, 0]) + g(1, 1) * f[:, 0]) * f[:, 1]
    s, c = np.zeros(len(me.vertices)), np.zeros(len(me.vertices))
    np.add.at(s, vi, h)
    np.add.at(c, vi, 1)
    h = (s / np.maximum(c, 1) - mid) * info(name)["height_m"] * strength
    co, no = np.zeros(len(h) * 3, "f4"), np.zeros(len(h) * 3, "f4")
    me.vertices.foreach_get("co", co)
    me.vertices.foreach_get("normal", no)
    me.vertices.foreach_set("co", (co.reshape(-1, 3) + no.reshape(-1, 3) * h[:, None]).astype("f4").ravel())
    me.update()


def export(path, objs, **kw):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    a = dict(filepath=path, export_format="GLB", use_selection=True, export_apply=True, export_yup=True, export_tangents=False,
             export_image_format="AUTO", export_vertex_color="MATERIAL", export_all_vertex_colors=False, export_animations=False)
    a.update(kw)
    bpy.ops.export_scene.gltf(**a)


# ---------------------------------------------------------------- masked bake
def _val(N, op, a, b=None, clamp=False, L=None):
    k = N.new("ShaderNodeMath")
    k.operation, k.use_clamp = op, clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            k.inputs[i].default_value = v
        else:
            L(v, k.inputs[i])
    return k.outputs[0]


def _ramp(N, L, v, lo, hi):
    r = N.new("ShaderNodeMapRange")
    r.interpolation_type = "SMOOTHSTEP"
    a, b, x, y = (lo, hi, 0, 1) if lo < hi else (hi, lo, 1, 0)
    for k, q in (("From Min", a), ("From Max", b), ("To Min", x), ("To Max", y)):
        r.inputs[k].default_value = q
    L(v, r.inputs["Value"])
    return r.outputs["Result"]


def _layer(nt, geo, y):
    """nodes for one set: (colour, orm, world normal, height, mask map)"""
    N, L = nt.nodes, nt.links.new
    name, t, res = y["set"], y.get("tile") or info(y["set"])["tile_m"], y.get("res", "4K")

    def tex(kind, vec):
        x = N.new("ShaderNodeTexImage")
        x.image = image(name, kind, res)
        L(vec, x.inputs["Vector"])
        return x.outputs["Color"]

    def vmath(op, a, b):
        k = N.new("ShaderNodeVectorMath")
        k.operation = op
        L(a, k.inputs[0])
        if op == "SCALE":
            k.inputs["Scale"].default_value = b if isinstance(b, (int, float)) else 1
            if not isinstance(b, (int, float)):
                L(b, k.inputs["Scale"])
        elif isinstance(b, tuple):
            k.inputs[1].default_value = b
        else:
            L(b, k.inputs[1])
        return k.outputs[0]
    kinds = ["BaseColor", "ORM", "Height"] + (["Mask"] if "Mask" in info(name)["files"] else [])
    st = y.get("normal", 1.0)
    if y.get("uv"):                      # a UV map in metres
        u, mp = N.new("ShaderNodeUVMap"), N.new("ShaderNodeMapping")
        u.uv_map = y["uv"]
        mp.inputs["Scale"].default_value = (1 / t, 1 / t, 1)
        mp.inputs["Location"].default_value = (*y.get("offset", (0, 0)), 0)
        L(u.outputs[0], mp.inputs["Vector"])
        o = {k: tex(k, mp.outputs[0]) for k in kinds}
        nm = N.new("ShaderNodeNormalMap")
        nm.uv_map = y["uv"]
        nm.inputs["Strength"].default_value = st
        L(tex("Normal", mp.outputs[0]), nm.inputs["Color"])
        o["N"] = nm.outputs[0]
        return o
    # box projection in world metres, with the relief turned into world space so that it is right on every side
    pos, nor = N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeSeparateXYZ")
    L(geo.outputs["Position"], pos.inputs[0])
    L(geo.outputs["Normal"], nor.inputs[0])
    pw = [_val(N, "POWER", _val(N, "ABSOLUTE", nor.outputs[k], L=L), y.get("sharp", 6), L=L) for k in range(3)]
    tot = _val(N, "ADD", _val(N, "ADD", pw[0], pw[1], L=L), pw[2], L=L)
    o, sl = {}, None
    ox, oy = y.get("offset", (0, 0))
    for k, (ua, va) in enumerate(PLANES[y.get("along", "z")]):
        w = _val(N, "DIVIDE", pw[k], tot, L=L)
        cb = N.new("ShaderNodeCombineXYZ")
        L(_val(N, "ADD", _val(N, "DIVIDE", pos.outputs[ua], t, L=L), ox + 0.37 * k, L=L), cb.inputs[0])
        L(_val(N, "ADD", _val(N, "DIVIDE", pos.outputs[va], t, L=L), oy + 0.61 * k, L=L), cb.inputs[1])
        for q in kinds:
            c = vmath("SCALE", tex(q, cb.outputs[0]), w)
            o[q] = vmath("ADD", o[q], c) if q in o else c
        s = N.new("ShaderNodeSeparateXYZ")
        L(vmath("SUBTRACT", vmath("SCALE", tex("Normal", cb.outputs[0]), 2.0), (1, 1, 1)), s.inputs[0])
        d = N.new("ShaderNodeCombineXYZ")
        z = _val(N, "MAXIMUM", s.outputs[2], 0.2, L=L)
        L(_val(N, "DIVIDE", s.outputs[0], z, L=L), d.inputs[ua])
        L(_val(N, "DIVIDE", s.outputs[1], z, L=L), d.inputs[va])
        c = vmath("SCALE", d.outputs[0], w)
        sl = vmath("ADD", sl, c) if sl else c
    # slopes are the sideways part of the normal: add them to the surface normal
    o["N"] = vmath("NORMALIZE", vmath("ADD", geo.outputs["Normal"], vmath("SCALE", sl, st)), (0, 0, 0))
    return o


def _mask(nt, geo, y, o, under):
    """0..1 how much of this layer shows"""
    N, L = nt.nodes, nt.links.new
    q = y.get("mask") or {}
    terms = []
    if "attr" in q:
        a = N.new("ShaderNodeAttribute")
        a.attribute_name = q["attr"]
        terms.append(a.outputs["Fac"])
    if "up" in q or "facing" in q:
        d = N.new("ShaderNodeVectorMath")
        d.operation = "DOT_PRODUCT"
        L(geo.outputs["Normal"], d.inputs[0])
        v, lo, hi = q["facing"] if "facing" in q else ((0, 0, 1), *q["up"])
        d.inputs[1].default_value = v
        terms.append(_ramp(N, L, d.outputs["Value"], lo, hi))
    if "z" in q:
        s = N.new("ShaderNodeSeparateXYZ")
        L(geo.outputs["Position"], s.inputs[0])
        terms.append(_ramp(N, L, s.outputs[2], *q["z"]))
    if "cavity" in q or "edge" in q:
        ao = N.new("ShaderNodeAmbientOcclusion")
        ao.samples = 16
        ao.inputs["Distance"].default_value = q.get("cavity") or q["edge"]
        ao.inside = "edge" in q
        terms.append(_ramp(N, L, ao.outputs["AO"], 0.95, 0.45))
    if "noise" in q:
        size, lo, hi = q["noise"]
        z = N.new("ShaderNodeTexNoise")
        z.inputs["Scale"].default_value, z.inputs["Detail"].default_value, z.inputs["Roughness"].default_value = 1 / size, 8, 0.6
        L(geo.outputs["Position"], z.inputs["Vector"])
        terms.append(_ramp(N, L, z.outputs["Fac"], lo, hi))
    if q.get("map"):
        terms.append(o["Mask"])
    m = terms[0] if terms else None
    for x in terms[1:]:
        m = _val(N, "MULTIPLY", m, x, L=L)
    if m is None:
        v = N.new("ShaderNodeValue")
        v.outputs[0].default_value = 1
        m = v.outputs[0]
    m = _val(N, "MULTIPLY", m, float(y.get("amount", 1.0)), L=L)
    f = y.get("relief", 0.5)          # follow the relief: the new layer fills hollows (relief < 0) or shows first on its own high parts
    if f:
        hs = N.new("ShaderNodeMath")
        hs.operation = "SUBTRACT"
        L(o["Height"], hs.inputs[0])
        L(under, hs.inputs[1])
        k = _val(N, "ADD", _val(N, "MULTIPLY", hs.outputs[0], abs(f), L=L) if f > 0 else _val(N, "MULTIPLY", _val(N, "SUBTRACT", 0.5, under, L=L), -f * 2, L=L), m, L=L)
        # keep the ends honest: mask 0 stays 0, mask 1 stays 1
        m = _val(N, "MULTIPLY", _ramp(N, L, k, 0.5 - y.get("soft", 0.15), 0.5 + y.get("soft", 0.15)), _ramp(N, L, m, 0.0, 0.12), L=L)
        m2 = _ramp(N, L, _val(N, "MULTIPLY", 1.0, k, L=L), 1.2, 1.5)
        m = _val(N, "MAXIMUM", m, m2, True, L=L)
    return m


def bake(obj, name, out, layers, size=4096, uvmap=None, source=None, extrude=0.02, vcol=None, ao=0.6, samples=16):
    """Blend several sets by masks and bake them into obj's own (unwrapped, non-overlapping) UV map. Returns the new material and puts it on obj.

    layers: first the base, then each layer on top:
      {"set": "BasaltFieldstoneA"},
      {"set": "Moss", "mask": {"up": (0.35, 0.8), "noise": (0.4, 0.4, 0.6)}, "relief": -0.6},
      {"set": "SootOverlay", "mask": {"attr": "soot", "map": True}, "amount": 0.8, "relief": 0}
    per layer: tile (m), res, along ('x'|'y'|'z': the grain), uv ('name of a UV map in metres' instead of box projection), offset, normal,
      amount, soft, relief (>0 the layer's high parts show first, <0 it fills the hollows below, 0 plain mix)
    mask terms are multiplied: attr (point/corner attribute), up (lo, hi of normal.z), facing (vector, lo, hi), z (lo, hi metres), cavity (metres),
      edge (metres), noise (size m, lo, hi), map (the set's own Mask map)
    source: list of high-poly objects to bake from (rays start extrude metres outside). ao: strength of real occlusion baked into ORM red.
    Run it as a render job (bl.py without --cpu)."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
    sc.cycles.use_denoising = False
    os.makedirs(out, exist_ok=True)
    m = bpy.data.materials.new("bake_" + name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links.new
    N.clear()
    geo = N.new("ShaderNodeNewGeometry")

    def mixv(a, b, f):
        x = N.new("ShaderNodeMix")
        x.data_type = "VECTOR"
        x.clamp_factor = True
        x.factor_mode = "UNIFORM"
        L(f, x.inputs[0])
        L(a, x.inputs[4])
        L(b, x.inputs[5])
        return x.outputs[1]
    cur = None
    for y in layers:
        o = _layer(nt, geo, y)
        h = N.new("ShaderNodeSeparateXYZ")
        L(o["Height"], h.inputs[0])
        o["Height"] = h.outputs[0]
        if "Mask" in o:
            h = N.new("ShaderNodeSeparateXYZ")
            L(o["Mask"], h.inputs[0])
            o["Mask"] = h.outputs[0]
        if y.get("tint"):
            v = N.new("ShaderNodeVectorMath")
            v.operation = "MULTIPLY"
            L(o["BaseColor"], v.inputs[0])
            v.inputs[1].default_value = y["tint"]
            o["BaseColor"] = v.outputs[0]
        if cur is None:
            cur = o
            continue
        f = _mask(nt, geo, y, o, cur["Height"])
        for k in ("BaseColor", "ORM", "N"):
            cur[k] = mixv(cur[k], o[k], f)
        hm = N.new("ShaderNodeMix")
        L(f, hm.inputs[0])
        L(cur["Height"], hm.inputs[2])
        L(o["Height"], hm.inputs[3])
        cur["Height"] = hm.outputs[0]
    if ao:
        a = N.new("ShaderNodeAmbientOcclusion")
        a.samples = 16
        a.inputs["Distance"].default_value = 0.6
        s, c = N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeCombineXYZ")
        L(cur["ORM"], s.inputs[0])
        k = _val(N, "ADD", _val(N, "MULTIPLY", a.outputs["AO"], ao, L=L), 1 - ao, L=L)
        L(_val(N, "MULTIPLY", s.outputs[0], k, L=L), c.inputs[0])
        L(s.outputs[1], c.inputs[1])
        L(s.outputs[2], c.inputs[2])
        cur["ORM"] = c.outputs[0]
    em, df, mo = N.new("ShaderNodeEmission"), N.new("ShaderNodeBsdfDiffuse"), N.new("ShaderNodeOutputMaterial")
    L(cur["N"], df.inputs["Normal"])

    def put(o, mat):
        o.data.materials.clear()
        o.data.materials.append(mat)
        o.data.polygons.foreach_set("material_index", np.zeros(len(o.data.polygons), "i4"))
    src = source or [obj]
    for o in src:
        put(o, m)
    if source:
        t = bpy.data.materials.new("bake_target")
        t.use_nodes = True
        put(obj, t)
        tn = t.node_tree.nodes
    else:
        tn = N
    if uvmap:
        obj.data.uv_layers.active = obj.data.uv_layers[uvmap]
    obj.data.uv_layers.active.active_render = True
    bpy.ops.object.select_all(action="DESELECT")
    for o in src + [obj]:
        o.hide_render = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj
    files = {}
    for kind in ("BaseColor", "ORM", "Normal"):
        im = bpy.data.images.new(f"T_{name}_{kind}", size, size, alpha=False, float_buffer=False)
        im.colorspace_settings.name = "sRGB" if kind == "BaseColor" else "Non-Color"
        x = tn.new("ShaderNodeTexImage")
        x.image = im
        for q in tn:
            q.select = False
        x.select = True
        tn.active = x
        if kind == "Normal":
            L(df.outputs[0], mo.inputs["Surface"])
        else:
            L(cur[kind], em.inputs["Color"])
            L(em.outputs[0], mo.inputs["Surface"])
        sc.cycles.samples = {"BaseColor": max(4, samples // 2), "ORM": samples, "Normal": 4}[kind]
        bpy.ops.object.bake(type="NORMAL" if kind == "Normal" else "EMIT", use_selected_to_active=bool(source), cage_extrusion=extrude, margin=max(8, size // 256), use_clear=True)
        f = os.path.join(out, f"T_{name}_{kind}.jpg")
        im.file_format = "JPEG"
        im.filepath_raw = f
        im.save(quality=94 if kind == "Normal" else 91)
        files[kind] = f
        tn.remove(x)
        bpy.data.images.remove(im)
    im = {k: bpy.data.images.load(f, check_existing=True) for k, f in files.items()}
    im["Normal"].colorspace_settings.name = im["ORM"].colorspace_settings.name = "Non-Color"
    r = _wire(bpy.data.materials.new("PR_" + name), im["BaseColor"], im["Normal"], im["ORM"], vcol)
    r.use_backface_culling = True
    put(obj, r)
    bpy.data.materials.remove(m)
    return r
