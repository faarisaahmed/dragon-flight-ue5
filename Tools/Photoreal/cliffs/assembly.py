"""The kit put together: a 300 m sea cliff with stacks and an arch, from the exported files (instanced), on a real sea.
bl.py Tools/Photoreal/cliffs/assembly.py -- --out Data/Photoreal/_review/cliffs/assembly --cams far,near,... [--light sun] [--res 1920x1080]"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import studio as S  # noqa: E402

KIT = os.path.join(S.ROOT, "Data/Photoreal/Cliffs")
# name, x, y, z, turn (deg), scale. The coast runs along x, the sea is at -y.
WALLS = [("cliff_wall_d", -150, 10, 0, 14, 1.), ("cliff_wall_c", -104, 2, 0, 6, 1.), ("cliff_wall_a", -60, -4, 0, -6, 1.), ("cliff_wall_b", -17, -10, 0, 4, 1.), ("cliff_wall_e", 26, -9, 0, -5, 1.),
         ("columnar_wall_b", 66, 0, 0, -10, 1.), ("cliff_wall_a", 106, 10, 0, -14, .92), ("cliff_wall_c", 152, 22, 0, -12, 1.)]
STACKS = [("sea_stack_d", 78, -58, 0, 20, 1.), ("sea_stack_b", 18, -72, 0, 70, 1.), ("sea_arch", -112, -70, 0, 18, 1.), ("sea_stack_a", -152, -66, 0, 40, 1.),
          ("talus_fan_a", -38, -5, -1, 0, 1.), ("talus_fan_b", 47, -7, -1, 0, 1.), ("shore_platform_a", -84, -14, 0, 4, 1.), ("shore_platform_b", 4, -24, 0, -4, 1.),
          ("boulder_angular_d", -47, -27, 0, 30, 1.), ("boulder_sea_c", -62, -22, 0, 80, 1.), ("boulder_split_c", -31, -30, 0, 200, 1.)]
CAMS = {  # eye, target, lens
    "far": ((-70, -262, 20), (-6, -5, 33), 30), "air": ((-165, -215, 92), (0, -10, 22), 32), "near": ((-64, -33, 5.2), (-52, -4, 9.5), 28), "boat": ((-10, -98, 3.4), (-34, 0, 30), 26),
    "ledge": ((-22, -24, 24), (-14, -8, 24.5), 40), "foot": ((-52, -34, 2.6), (-38, -14, 4.0), 30)}


def put(name, x, y, z, turn, sc, lib={}):
    p = os.path.join(KIT, name + ".glb")
    if not os.path.exists(p):
        print("[asm] missing", name)
        return
    if name not in lib:
        o = [q for q in S.load(p) if q.type == "MESH"]
        lib[name] = o
        for q in o:
            q.parent = None
        first = True
    else:
        first = False
    for q in lib[name]:
        d = q if first else q.copy()
        if not first:
            bpy.context.scene.collection.objects.link(d)
        d.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(sc, 4)


def sea():
    bpy.ops.mesh.primitive_plane_add(size=1)
    o = bpy.context.object
    m = o.modifiers.new("ocean", "OCEAN")
    m.geometry_mode, m.repeat_x, m.repeat_y = "GENERATE", 9, 7
    m.resolution, m.spatial_size, m.size = 15, 130, 1.
    m.wave_scale, m.choppiness, m.wind_velocity, m.time, m.wave_alignment = 1.0, 1.05, 9., 3.7, .3
    o.location = (-500, -640, 0)
    mt = bpy.data.materials.new("sea")
    mt.use_nodes = True
    nt = mt.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.008, .026, .030, 1)
    b.inputs["Roughness"].default_value = .07
    b.inputs["IOR"].default_value = 1.333
    L = nt.links.new
    co = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 1.6, 8
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .35, .12
    L(co.outputs["Object"], n.inputs["Vector"]); L(n.outputs["Fac"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    # white water where the sea meets the rock
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 8, 5.
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value, n2.inputs["Distortion"].default_value = .55, 12, 1.2
    ma = nt.nodes.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    ma.inputs[1].default_value = -2.1
    L(ao.outputs["AO"], ma.inputs[0]); L(n2.outputs["Fac"], ma.inputs[2])
    ma2 = nt.nodes.new("ShaderNodeMapRange")
    ma2.inputs["From Min"].default_value, ma2.inputs["From Max"].default_value = -1.28, -.98
    L(ma.outputs[0], ma2.inputs["Value"])
    fo = nt.nodes.new("ShaderNodeBsdfDiffuse")
    fo.inputs["Color"].default_value = (.62, .66, .67, 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes["Material Output"]
    L(ma2.outputs["Result"], mx.inputs["Fac"]); L(b.outputs["BSDF"], mx.inputs[1]); L(fo.outputs["BSDF"], mx.inputs[2]); L(mx.outputs["Shader"], out.inputs["Surface"])
    o.data.materials.clear()
    o.data.materials.append(mt)
    return o


def hill():
    """The land behind: turf running back from the walls' crests."""
    # the walls' real tops: height of the highest rock per 2 m, read a few metres in front of each wall's back
    T = {}
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or "wall" not in o.name:
            continue
        c = np.empty(len(o.data.vertices) * 3, "f4")
        o.data.vertices.foreach_get("co", c)
        mw = np.array(o.matrix_world)
        c = c.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        ix = np.floor(c[:, 0] / 2).astype(int)
        for i in np.unique(ix):
            q = c[ix == i]
            q = q[q[:, 2] > q[:, 2].max() - 9]
            y1 = np.percentile(q[:, 1], 97)
            q = q[(q[:, 1] > y1 - 9) & (q[:, 1] < y1 - 4)]
            if len(q) > 20:
                T.setdefault(i, []).append((y1 - 7, np.percentile(q[:, 2], 80)))
    pts = [(i * 2 + 1., min(t[0] for t in v), min(t[1] for t in v) - .5) for i, v in sorted(T.items())]
    if len(pts) > 10:
        a = np.array(pts)
        k = np.exp(-.5 * (np.arange(-6, 7) / 2.5) ** 2)
        a[:, 1:] = np.stack([np.convolve(np.pad(a[:, c], 6, "edge"), k / k.sum(), "valid") for c in (1, 2)], 1)
        pts = [tuple(r) for r in a]
    pts = pts if len(pts) > 10 else [(-185, 27, 26), (-150, 25, 29), (-104, 17, 40), (-60, 12, 57), (-17, 8, 70), (26, 6, 76), (66, 13, 37), (106, 22, 53), (152, 34, 40), (190, 40, 36)]
    xs = np.arange(-330, 330, 2.)
    ys = np.arange(0, 420, 2.)
    px = np.array(pts, float)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    y0 = np.interp(xs, px[:, 0], px[:, 1])[:, None]
    z0 = np.interp(xs, px[:, 0], px[:, 2])[:, None]
    from math import tau
    rng = np.random.default_rng(4)
    nz = sum(a * np.sin(X * f * np.cos(t) + Y * f * np.sin(t) + p) for a, f, t, p in [(rng.uniform(.6, 1.4) * 3.0 * (.03 / f) ** .9, f, rng.uniform(0, tau), rng.uniform(0, tau)) for f in np.geomspace(.012, .5, 26)])
    d = np.clip(Y - y0, 0, None)
    smooth = np.mean(z0) + 14
    w = np.clip(d / 90, 0, 1)
    Z = z0 * (1 - w) + smooth * w + d * .13 + nz * np.clip(d / 14, 0, 1) * .8 - 1.2 * np.exp(-d / 4) - np.where(Y < y0, 30, 0)
    # past the last walls the land runs down to the sea as a steep grass slope
    t = np.clip((np.abs(X) - 176 - .12 * (Y - y0) - 9 * np.sin(Y * .045)) / 105, 0, 1)
    Z = Z * (1 - t * t * (3 - 2 * t)) - 7 * t + nz * .5 * t * (1 - t)
    P = np.stack([X, np.maximum(Y, y0), Z], -1).reshape(-1, 3)
    I = np.arange(X.size).reshape(X.shape)
    q = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new("hill")
    me.from_pydata(P.tolist(), [], q.tolist())
    me.shade_smooth()
    o = bpy.data.objects.new("hill", me)
    bpy.context.scene.collection.objects.link(o)
    # the kit's own sod, tinted as its tops are
    mt = bpy.data.materials.new("hill")
    mt.use_nodes = True
    nt = mt.node_tree
    L, N, b = nt.links.new, nt.nodes.new, nt.nodes["Principled BSDF"]
    co, mp = N("ShaderNodeTexCoord"), N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 1.4,) * 3
    L(co.outputs["Object"], mp.inputs["Vector"])
    im = N("ShaderNodeTexImage")
    im.image = bpy.data.images.load(os.path.join(KIT, "detail/T_CliffTurf_D.jpg"))
    L(mp.outputs["Vector"], im.inputs["Vector"])
    ns = N("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value, ns.inputs["Detail"].default_value, ns.inputs["Roughness"].default_value = .06, 14, .68
    L(co.outputs["Object"], ns.inputs["Vector"])
    rp = N("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[0].color = .36, (.36, .50, .27, 1)
    rp.color_ramp.elements[1].position, rp.color_ramp.elements[1].color = .68, (.86, .70, .54, 1)
    e = rp.color_ramp.elements.new(.52)
    e.color = (.54, .56, .38, 1)
    L(ns.outputs["Fac"], rp.inputs["Fac"])
    mx = N("ShaderNodeMix")
    mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
    mx.inputs["Factor"].default_value = 1.
    L(im.outputs["Color"], mx.inputs[6]); L(rp.outputs["Color"], mx.inputs[7]); L(mx.outputs[2], b.inputs["Base Color"])
    bp = N("ShaderNodeBump")
    n2 = N("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 1.4, 10
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .8, .35
    L(co.outputs["Object"], n2.inputs["Vector"]); L(n2.outputs["Fac"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = .95
    me.materials.append(mt)
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(S.ROOT, "Data/Photoreal/_review/cliffs/assembly"))
    ap.add_argument("--cams", default="far")
    ap.add_argument("--light", default="sun")
    ap.add_argument("--res", default="1600x900")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--turn", help="degrees the sky is turned, a list by commas")
    ap.add_argument("--exp", type=float, default=0.)
    ap.add_argument("--tex", default="4096")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    S.reset()
    S.cycles(tuple(map(int, a.res.split("x"))), a.samples)
    sc = bpy.context.scene
    sc.render.use_simplify = True
    sc.cycles.texture_limit_render = a.tex
    for w in WALLS + STACKS:
        put(*w)
    hill()
    sea()
    for l in a.light.split(","):
      for turn in (a.turn.split(",") if a.turn else [None]):
        S.world(l, None if turn is None else float(turn))
        sc.view_settings.exposure += a.exp
        for c in a.cams.split(","):
            eye, tgt, lens = CAMS[c]
            v = Vector(eye) - Vector(tgt)
            S.camera(tgt, v.length, math.degrees(math.atan2(v.x, -v.y)), math.degrees(math.asin(v.z / v.length)), lens)
            S.render(f"{a.out}_{l}_{c}{'_t' + turn if a.turn and ',' in a.turn else ''}.png")


if __name__ == "__main__":
    main()
