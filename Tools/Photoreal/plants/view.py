"""The studio, for plants: same arguments and light as studio.py, plus --scene. It only corrects two things the plain glTF
importer gets wrong for foliage: COLOR_0 is wind data, not paint (Blender multiplies it into the colour), and light passes through leaves
(the .glb names a _trans texture; Blender 4.5 does not read that extension). The tint formula is the one the manifest asks of Unreal.

  bl.py plants/view.py -- --in a.glb --out _review/plants/a ...            (all of studio.py's options)
"""
import json
import os
import struct
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import studio as S  # noqa: E402

_load = S.load
PLANTS = os.path.join(S.ROOT, "Data", "Photoreal", "Plants")
TRANS = {}
SPEC = {}
MACRO = .9       # strength of the slow world-space tint drift (6 m wide), as in Unreal's landscape macro noise


def trans_of(path):
    with open(path, "rb") as f:
        f.read(12)
        n, _ = struct.unpack("<I4s", f.read(8))
        d = json.loads(f.read(n))
    for m in d.get("materials", []):
        SPEC[m["name"]] = m.get("extensions", {}).get("KHR_materials_specular", {}).get("specularFactor", 1)
        e = m.get("extensions", {}).get("KHR_materials_diffuse_transmission")
        if e:
            t = e.get("diffuseTransmissionColorTexture")
            TRANS[m["name"]] = (e["diffuseTransmissionFactor"], os.path.join(os.path.dirname(path), d["images"][d["textures"][t["index"]]["source"]]["uri"]) if t else None)


def fix(m, inst=False):
    """Rebuild the material: no wind paint, tint variation, light through."""
    if m.get("pl"):
        return
    m["pl"] = 1
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b:
        return
    tx = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and "_diff" in n.image.name), None)
    if not tx:
        return
    L = nt.links.new
    for l in list(b.inputs["Base Color"].links):
        nt.links.remove(l)
    name = m.name.split(".")[0]
    fac, tf = TRANS.get(name, (0, None))
    va = nt.nodes.new("ShaderNodeVertexColor")
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    L(va.outputs["Color"], sp.inputs["Color"])
    # colour * lerp((0.72, 0.80, 0.70), (1.28, 1.20, 1.30), B)  ... B 0.5 = unchanged; a per-instance random value shifts B by +-0.2
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ma = nt.nodes.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    L(oi.outputs["Random"], ma.inputs[0]); ma.inputs[1].default_value = 0.36; ma.inputs[2].default_value = -0.18
    of = nt.nodes.new("ShaderNodeMath"); of.operation = "MULTIPLY"       # tiles (pass index 1) take none of it
    ix = nt.nodes.new("ShaderNodeMath"); ix.operation = "SUBTRACT"; ix.inputs[0].default_value = 1; ix.use_clamp = True
    L(oi.outputs["Object Index"], ix.inputs[1]); L(ma.outputs[0], of.inputs[0]); L(ix.outputs[0], of.inputs[1])
    ge = nt.nodes.new("ShaderNodeNewGeometry"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .16; nz.inputs["Detail"].default_value = 5
    mn = nt.nodes.new("ShaderNodeMath"); mn.operation = "MULTIPLY_ADD"; mn.inputs[1].default_value = MACRO; mn.inputs[2].default_value = -MACRO / 2
    L(ge.outputs["Position"], nz.inputs["Vector"]); L(nz.outputs[0], mn.inputs[0])
    a0 = nt.nodes.new("ShaderNodeMath"); L(of.outputs[0], a0.inputs[0]); L(mn.outputs[0], a0.inputs[1])
    ad = nt.nodes.new("ShaderNodeMath")
    ad.use_clamp = True
    L(sp.outputs["Blue"], ad.inputs[0]); L(a0.outputs[0], ad.inputs[1])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs["A"].default_value, mx.inputs["B"].default_value = (0.76, 0.80, 0.74, 1), (1.24, 1.20, 1.26, 1)
    L(ad.outputs[0], mx.inputs["Factor"])

    def tinted(src):
        mu = nt.nodes.new("ShaderNodeMix")
        mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"
        mu.inputs["Factor"].default_value = 1
        L(src, mu.inputs["A"]); L(mx.outputs["Result"], mu.inputs["B"])
        return mu.outputs["Result"]
    L(tinted(tx.outputs["Color"]), b.inputs["Base Color"])
    b.inputs["Specular IOR Level"].default_value = 0.4 * SPEC.get(name, 1)
    if fac <= 0:
        return
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    if tf:
        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.image = bpy.data.images.load(tf, check_existing=True)
        L(tinted(t2.outputs["Color"]), tr.inputs["Color"])
    ms = nt.nodes.new("ShaderNodeMixShader")
    ms.inputs[0].default_value = fac
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    al = b.inputs["Alpha"].links[0].from_socket if b.inputs["Alpha"].links else None
    L(b.outputs[0], ms.inputs[1]); L(tr.outputs[0], ms.inputs[2])
    last = ms.outputs[0]
    if al:
        nt.links.remove(b.inputs["Alpha"].links[0])
        b.inputs["Alpha"].default_value = 1
        tp = nt.nodes.new("ShaderNodeBsdfTransparent")
        m2 = nt.nodes.new("ShaderNodeMixShader")
        L(al, m2.inputs[0]); L(tp.outputs[0], m2.inputs[1]); L(last, m2.inputs[2])
        last = m2.outputs[0]
    L(last, out.inputs["Surface"])


def load(path):
    path = os.path.abspath(path)
    if path.endswith(".glb") and PLANTS in path:
        trans_of(path)
    r = _load(path)
    if path.endswith(".glb") and PLANTS in path:
        for o in r:
            if o.type == "MESH":
                for m in o.data.materials:
                    if m:
                        fix(m)
    return r


S.load = load
if __name__ == "__main__" and "--" in sys.argv:
    S.main()
