"""The studio (same light, ground, camera), plus: light passes through grass blades (Blender 4.5 does not read that glTF extension; the
_trans picture is named in the file), and --person x,y puts the 1.7 m figure where it is useful.
  bl.py stone_turf/look.py -- <studio.py options> [--person x,y] [--eye x,y,z,tx,ty,tz[,lens]] ..."""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import studio as S  # noqa: E402

TEX = os.path.join(S.ROOT, "Data", "Photoreal", "Plants", "textures")
_load, _ground, _render = S.load, S.ground, S.render
argv = sys.argv
person, eyes, first = None, [], [True]


def take(flag, multi=False):
    r = []
    while flag in argv:
        i = argv.index(flag)
        r.append([float(v) for v in argv[i + 1].split(",")])
        del argv[i:i + 2]
    return r


person = (take("--person") or [None])[0]
eyes = take("--eye")


def through(m):
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    f = [x for x in os.listdir(TEX) if x.startswith(m.name.split(".")[0] + "_trans")]
    if not b or not f or m.get("tr"):
        return
    m["tr"] = 1
    nt = m.node_tree
    L = nt.links.new
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(os.path.join(TEX, f[0]), check_existing=True)
    va = nt.nodes.new("ShaderNodeVertexColor")
    mu = nt.nodes.new("ShaderNodeMix"); mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"; mu.inputs["Factor"].default_value = 1
    L(t.outputs["Color"], mu.inputs["A"]); L(va.outputs["Color"], mu.inputs["B"])
    tr, ms = nt.nodes.new("ShaderNodeBsdfTranslucent"), nt.nodes.new("ShaderNodeMixShader")
    ms.inputs[0].default_value = .45
    L(mu.outputs["Result"], tr.inputs["Color"])
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    L(b.outputs[0], ms.inputs[1]); L(tr.outputs[0], ms.inputs[2]); L(ms.outputs[0], out.inputs["Surface"])
    b.inputs["Specular IOR Level"].default_value = .4


def load(path):
    r = _load(path)
    for o in r:
        if o.type == "MESH":
            for m in o.data.materials:
                if m and m.name.startswith("pl_"):
                    through(m)
    return r


def ground(kind="turf", **k):
    if person:
        for o in _load(os.path.join(S.ROOT, "Data", "People", "islander_oldman_LOD1.glb")):
            if not o.parent:
                o.location = (person[0], person[1], person[2] if len(person) > 2 else .35)
                if len(person) > 3:
                    o.rotation_euler = (o.rotation_euler[0], 0, person[3])
    k["z"] = .35                                              # the timber files stand on z = .35 (see timber.py)
    return _ground(kind, **k)


def render(path):
    _render(path)
    if eyes:
        e = eyes.pop(0)
        cam = bpy.context.scene.camera
        cam.location = e[:3]
        cam.rotation_euler = (Vector(e[3:6]) - Vector(e[:3])).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = e[6] if len(e) > 6 else 35
        render(path.rsplit("_", 1)[0] + f"_eye{9 - len(eyes)}.png" if False else os.path.splitext(path)[0].rsplit("_eye", 1)[0] + f"_eye{len(eyes)}.png")


def main():
    if eyes and "--shots" in argv and argv[argv.index("--shots") + 1] == "none":   # only the given eyes
        argv[argv.index("--shots") + 1] = "3q"
        keep = [True]
        global _render
        rr = _render

        def skip(path):
            if keep[0]:
                keep[0] = False
                return
            rr(path)
        _render = skip
    S.main()


S.load, S.ground, S.render = load, ground, render
main()
