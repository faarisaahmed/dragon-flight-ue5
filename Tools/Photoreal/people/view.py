"""Review pictures of the EXPORTED files: imports <id>_LODn.fbx, gives every slot a material made from People/textures (by slot name, as an importer
must), poses it with frames of the game's clips and photographs it in the shared studio.

  python3 Tools/Photoreal/bl.py Tools/Photoreal/people/view.py -- <list file> [res] [samples] [out dir]

A line: <id> <clip:frame|bind> <light> <name> <where> <dist> <az> <el> [lens] [lod]     where = full|bust|face|head|chest|waist|feet|hand_l|hand_r|x,y,z
DEV=CPU in the environment (and bl.py --cpu) draws without the graphics chip. SHAPES=0 shows the bones alone, without the pose shapes (poses.py).
"""
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits"), os.path.dirname(HERE)]
import common as C  # noqa: E402
import studio as S  # noqa: E402
from body import Body  # noqa: E402


class NT:
    def __init__(s, name):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; s.b = s.t.nodes["Principled BSDF"]; s.out = s.t.nodes["Material Output"]

    def n(s, kind, **k):
        x = s.t.nodes.new("ShaderNode" + kind)
        for a, v in k.items():
            setattr(x, a, v)
        return x

    def l(s, a, b):
        s.t.links.new(a, b)

    def tex(s, f, data=False, uv="UVMap", scale=None, packed=False):
        t = s.n("TexImage"); t.image = bpy.data.images.load(os.path.join(C.TEX, f), check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        if packed:
            t.image.alpha_mode = "CHANNEL_PACKED"
        u = s.n("UVMap", uv_map=uv)
        if scale:
            m = s.n("Mapping"); m.inputs["Scale"].default_value = (scale,) * 3; s.l(u.outputs[0], m.inputs[0]); s.l(m.outputs[0], t.inputs[0])
        else:
            s.l(u.outputs[0], t.inputs[0])
        return t

    def ramp(s, v, a, b, lo, hi):
        r = s.n("MapRange"); s.l(v, r.inputs["Value"])
        for k, q in zip(("From Min", "From Max", "To Min", "To Max"), (a, b, lo, hi)):
            r.inputs[k].default_value = q
        return r.outputs[0]

    def sep(s, c):
        x = s.n("SeparateColor"); s.l(c, x.inputs[0]); return x.outputs


def skin(cid, name):
    """Subsurface by the Scatter map, two specular lobes, less shine in pores and creases."""
    q = NT(name); b, L = q.b, q.l
    L(q.tex(f"{cid}_skin_BaseColor.png").outputs[0], b.inputs["Base Color"])
    nm = q.n("NormalMap", uv_map="UVMap"); L(q.tex(f"{cid}_skin_Normal.png", True).outputs[0], nm.inputs[1]); L(nm.outputs[0], b.inputs["Normal"])
    o = q.sep(q.tex(f"{cid}_skin_ORM.png", True).outputs[0]); L(o[1], b.inputs["Roughness"])
    sc = q.sep(q.tex(f"{cid}_skin_Scatter.png", True).outputs[0])
    b.subsurface_method = "RANDOM_WALK_SKIN"; b.inputs["Subsurface Weight"].default_value = 1; b.inputs["Subsurface Radius"].default_value = (1, .37, .19)
    L(q.ramp(sc[0], 0, 1, .00015, .0013), b.inputs["Subsurface Scale"]); b.inputs["Subsurface Anisotropy"].default_value = .8; b.inputs["IOR"].default_value = 1.4
    sp = q.ramp(o[0], .3, 1, .15, .62); L(sp, b.inputs["Specular IOR Level"])
    cw = q.n("Math", operation="MULTIPLY"); cw.inputs[1].default_value = .16; L(sp, cw.inputs[0]); L(cw.outputs[0], b.inputs["Coat Weight"]); b.inputs["Coat Roughness"].default_value = .30; b.inputs["Coat IOR"].default_value = 1.4; L(nm.outputs[0], b.inputs["Coat Normal"])
    return q.m


def eyes(cid, name):
    q = NT(name); b = q.b
    q.l(q.tex(f"{cid}_eyes.png").outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .55; b.inputs["Specular IOR Level"].default_value = .15; b.inputs["Subsurface Weight"].default_value = .3; b.inputs["Subsurface Radius"].default_value = (1, .5, .3); b.inputs["Subsurface Scale"].default_value = .0008
    return q.m


def cornea(cid, name):
    """The clear wet film: only its mirror image is seen."""
    q = NT(name); q.t.nodes.remove(q.b); L = q.l
    g = q.n("BsdfGlossy"); g.inputs["Roughness"].default_value = .025; t = q.n("BsdfTransparent"); f = q.n("Fresnel"); f.inputs["IOR"].default_value = 1.45; x = q.n("MixShader"); lp = q.n("LightPath")
    mu = q.n("Math", operation="MULTIPLY"); L(f.outputs[0], mu.inputs[0]); L(lp.outputs["Is Camera Ray"], mu.inputs[1]); L(mu.outputs[0], x.inputs[0])
    nm = q.n("NormalMap", uv_map="UVMap"); L(q.tex(f"{cid}_eyes_Normal.png", True).outputs[0], nm.inputs[1])
    u = q.n("UVMap", uv_map="UVMap"); d = q.n("VectorMath", operation="DISTANCE"); d.inputs[1].default_value = (.5, .5, 0); L(u.outputs[0], d.inputs[0])
    L(q.ramp(d.outputs["Value"], .27, .32, 0, .35), nm.inputs[0]); L(nm.outputs[0], g.inputs["Normal"]); L(q.ramp(d.outputs["Value"], .26, .32, .022, .075), g.inputs["Roughness"])
    L(t.outputs[0], x.inputs[1]); L(g.outputs[0], x.inputs[2]); L(x.outputs[0], q.out.inputs[0])
    return q.m


def brow(cid, name):
    """Brow hairs lie on the skin: plain masked shading with the normal of the file, as a game does it."""
    q = NT(name); b, L = q.b, q.l; c = q.tex(f"{cid}_brows.png", packed=True); L(c.outputs[0], b.inputs["Base Color"]); L(c.outputs[1], b.inputs["Alpha"]); b.inputs["Roughness"].default_value = .55; b.inputs["Specular IOR Level"].default_value = .3
    return q.m


def hair(cid, name, k, rough=.13):
    """Fibre shading along the strip (v), alpha as a dithered mask."""
    q = NT(name); q.t.nodes.remove(q.b); L = q.l
    c = q.tex(f"{cid}_{k}.png", packed=True); ids = q.sep(q.tex("hair_atlas_IdRootDepthAlpha.png", True).outputs[0])
    tg = q.n("Tangent", direction_type="UV_MAP", uv_map="UVMap"); ge = q.n("NewGeometry"); cr = q.n("VectorMath", operation="CROSS_PRODUCT"); L(ge.outputs["Normal"], cr.inputs[0]); L(tg.outputs[0], cr.inputs[1])
    sc = q.n("VectorMath", operation="SCALE"); L(ge.outputs["Normal"], sc.inputs[0]); L(q.ramp(ids[0], 0, 1, -.13, .13), sc.inputs["Scale"]); ad = q.n("VectorMath"); L(cr.outputs[0], ad.inputs[0]); L(sc.outputs[0], ad.inputs[1])

    def lobe(comp, off, ru, rv, col=None):
        h = q.n("BsdfHair", component=comp); h.inputs["Offset"].default_value = off; h.inputs["RoughnessU"].default_value = ru; h.inputs["RoughnessV"].default_value = rv; L(ad.outputs[0], h.inputs["Tangent"])
        if col:
            h.inputs["Color"].default_value = col
        else:
            L(c.outputs[0], h.inputs["Color"])
        return h

    def mix(f, a, b):
        x = q.n("MixShader"); x.inputs[0].default_value = f; L(a.outputs[0], x.inputs[1]); L(b.outputs[0], x.inputs[2]); return x
    di = q.n("BsdfDiffuse"); L(c.outputs[0], di.inputs[0]); tr = q.n("BsdfTranslucent"); L(c.outputs[0], tr.inputs[0])
    x = mix(.30, di, tr); x = mix(.22, x, lobe("Reflection", -.10, rough * 1.9, 1.)); x = mix(.12, x, lobe("Transmission", 0, rough, .6)); x = mix(.045 if k != "lashes" else .02, x, lobe("Reflection", .06, rough, 1., (1, 1, 1, 1)))
    m2 = q.n("MixShader"); L(c.outputs[1], m2.inputs[0]); L(q.n("BsdfTransparent").outputs[0], m2.inputs[1]); L(x.outputs[0], m2.inputs[2]); L(m2.outputs[0], q.out.inputs[0])
    return q.m


OD = (("Wadmal", 0.094), ("Linen", 0.1), ("Hide", 0.25))


def outfit(cid, name, masked, tone=""):
    """The atlas, thread-scale tiling maps on the uv set 'metric' picked by the vertex colour 'detail', and a haze of loose fibres on wool and linen."""
    q = NT(name); b, L = q.b, q.l
    c = q.tex(f"{cid}_outfit{tone}_BaseColor.png", packed=masked); o = q.sep(q.tex(f"{cid}_outfit_ORM.png", True).outputs[0])
    nm = q.n("NormalMap", uv_map="UVMap"); L(q.tex(f"{cid}_outfit_Normal.png", True).outputs[0], nm.inputs[1])
    no, col, ro = nm.outputs[0], c.outputs[0], o[1]
    L(o[2], b.inputs["Metallic"]); b.inputs["Specular IOR Level"].default_value = .4
    vc = q.n("VertexColor", layer_name="detail"); sp = q.sep(vc.outputs[0])
    if masked:
        g = q.n("Math", operation="GREATER_THAN"); g.inputs[1].default_value = .5; L(c.outputs[1], g.inputs[0]); L(g.outputs[0], b.inputs["Alpha"])
    else:
        ge = q.n("NewGeometry")
        for ch, (k, tile) in enumerate(OD):
            dn = q.n("NormalMap", uv_map="metric"); L(q.tex(f"OD_{k}_Normal.png", True, "metric", 1 / tile).outputs[0], dn.inputs["Color"]); m = sp[ch]
            sb = q.n("VectorMath", operation="SUBTRACT"); L(dn.outputs[0], sb.inputs[0]); L(ge.outputs["Normal"], sb.inputs[1])
            sc = q.n("VectorMath", operation="SCALE"); L(sb.outputs[0], sc.inputs[0]); L(m, sc.inputs["Scale"])
            ad = q.n("VectorMath"); L(no, ad.inputs[0]); L(sc.outputs[0], ad.inputs[1]); nz = q.n("VectorMath", operation="NORMALIZE"); L(ad.outputs[0], nz.inputs[0]); no = nz.outputs[0]
            t = q.sep(q.tex(f"OD_{k}_Tone.png", True, "metric", 1 / tile).outputs[0])
            x2 = q.n("Math", operation="MULTIPLY"); x2.inputs[1].default_value = 2; L(t[0], x2.inputs[0])
            mx = q.n("Mix", data_type="FLOAT"); mx.inputs[2].default_value = 1; L(m, mx.inputs[0]); L(x2.outputs[0], mx.inputs[3])
            cm = q.n("VectorMath", operation="SCALE"); L(col, cm.inputs[0]); L(mx.outputs[0], cm.inputs["Scale"]); col = cm.outputs[0]
            r1 = q.n("Math", operation="SUBTRACT"); r1.inputs[1].default_value = .5; L(t[1], r1.inputs[0]); r2 = q.n("Math", operation="MULTIPLY_ADD"); L(r1.outputs[0], r2.inputs[0]); L(m, r2.inputs[1]); L(ro, r2.inputs[2]); ro = r2.outputs[0]
        ad = q.n("Math", operation="ADD"); L(sp[0], ad.inputs[0]); L(sp[1], ad.inputs[1]); fz = q.n("Math", operation="MULTIPLY"); fz.inputs[1].default_value = .22; L(ad.outputs[0], fz.inputs[0]); L(fz.outputs[0], b.inputs["Sheen Weight"])
        b.inputs["Sheen Roughness"].default_value = .45; b.inputs["Sheen Tint"].default_value = (.75, .70, .62, 1)
    L(no, b.inputs["Normal"]); L(col, b.inputs["Base Color"]); L(ro, b.inputs["Roughness"])
    return q.m


def dress(cid, ob, tone=""):
    """tone "_b": the second man of his kind (paint.SECOND); his outfit gets a material name of its own"""
    for s in ob.material_slots:
        n = s.material.name.split(".")[0]
        k = n[len(cid) + 1:]
        s.material = (skin(cid, n + "_v") if k == "skin" else eyes(cid, n + "_v") if k == "eyes" else cornea(cid, n + "_v") if k == "cornea"
                      else outfit(cid, n + tone + "_v", k == "outfit_masked", tone) if k.startswith("outfit") else brow(cid, n + "_v") if k == "brows" else hair(cid, n + "_v", k, .30 if k in ("brows", "lashes") else .16))


def pose(rig, B, clip, f):
    """The clip's bone moves (world, metres) put on the imported rig, whatever its bone axes are."""
    D = B.skinmats(B.clip_loc(clip, f)) if clip != "bind" else np.tile(np.eye(4), (len(B.bones), 1, 1))
    W = rig.matrix_world.copy(); Wi = W.inverted(); P = {}
    for b in rig.data.bones:                                              # parents come first
        P[b.name] = Wi @ Matrix(D[B.bi[b.name]].tolist()) @ W @ b.matrix_local
    for b in rig.data.bones:
        pb = rig.pose.bones[b.name]
        if b.parent:
            pb.matrix_basis = (b.parent.matrix_local.inverted() @ b.matrix_local).inverted() @ (P[b.parent.name].inverted() @ P[b.name])
        else:
            pb.matrix_basis = b.matrix_local.inverted() @ P[b.name]
    import poses as PO                                                    # how the cloth lies when he sits, crouches or kneels
    w = PO.share(B.bi, D); w = {"pose_" + k: v for k, v in w.items()}
    for ob in [o for o in bpy.data.objects if o.parent == rig and o.type == "MESH" and o.data.shape_keys]:
        for k in ob.data.shape_keys.key_blocks:
            if k.name.startswith("pose_"):
                k.value = w.get(k.name, 0.0) if os.environ.get("SHAPES") != "0" else 0.0


def put(cid, lod=0, tone=""):
    new = S.load(os.path.join(C.OUT, f"{cid}_LOD{lod}.fbx"))
    rig = next(o for o in new if o.type == "ARMATURE"); ob = next(o for o in new if o.type == "MESH")
    dress(cid, ob, tone)
    return rig, ob


def bake(rig, ob, B, clip, f):
    """A still copy of the posed mesh with its normals turned by the bones, as a game engine does it. (Blender bends imported normals along with the
    faces when it deforms a mesh, which makes black patches in folds that the game never shows.)"""
    old = bpy.data.objects.get("still")
    if old:
        me = old.data; bpy.data.objects.remove(old); bpy.data.meshes.remove(me)
    me = ob.data; nl, nv = len(me.loops), len(me.vertices)
    if "bindN" not in KEEP or KEEP["bindN"][0] != me.name_full:
        n = np.zeros(nl * 3, "f4"); me.corner_normals.foreach_get("vector", n); vi = np.zeros(nl, np.int32); me.loops.foreach_get("vertex_index", vi); w = np.zeros((nv, len(B.bones)), "f4"); g = [B.bi.get(q.name, -1) for q in ob.vertex_groups]
        for v in me.vertices:
            for e in v.groups:
                if g[e.group] >= 0:
                    w[v.index, g[e.group]] = e.weight
        KEEP["bindN"] = (me.name_full, n.reshape(-1, 3) @ np.array(ob.matrix_world.to_3x3().normalized()).T, vi, w / np.maximum(w.sum(1, keepdims=True), 1e-6))
    _, n, vi, w = KEEP["bindN"]; D = np.asarray(B.skinmats(B.clip_loc(clip, f)) if clip != "bind" else np.tile(np.eye(4), (len(B.bones), 1, 1)))[:, :3, :3]
    sk = [k for k in (me.shape_keys.key_blocks if me.shape_keys else ()) if k.value > 0 and k.name.startswith("pose_")]
    turned = None
    if sk:                                                               # with a pose shape the normals are those of the bent surface, as the engine's Recompute Tangents gives them; what the file's own normals differ from the faces' stays
        me.calc_loop_triangles(); F = np.zeros(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get("vertices", F); F = F.reshape(-1, 3); R = np.array(ob.matrix_world); co = np.zeros(nv * 3, "f4"); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3) @ R[:3, :3].T + R[:3, 3]; weld = np.unique(np.round(co, 5), axis=0, return_inverse=True)[1].reshape(-1)
        def vn(x):
            c = np.cross(x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]); g = np.zeros((weld.max() + 1, 3))
            for j in range(3):
                np.add.at(g, weld[F[:, j]], c)
            return (g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-15))[weld]
        moved = np.zeros(nv)
        for k in sk:
            q, q0 = np.zeros(nv * 3, "f4"), np.zeros(nv * 3, "f4"); k.data.foreach_get("co", q); me.shape_keys.key_blocks[0].data.foreach_get("co", q0); moved = np.maximum(moved, np.linalg.norm((q - q0).reshape(-1, 3) @ R[:3, :3].T, axis=1) * k.value)
        turned = vn, np.clip(moved / 0.003, 0, 1), co
    M = np.einsum("vb,bij->vij", w, D); n = np.einsum("lij,lj->li", M[vi], n); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    ob.hide_render = False; dg = bpy.context.evaluated_depsgraph_get(); dg.update(); still = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    still.transform(ob.matrix_world)
    if turned:
        vn, mv, co = turned; x = np.zeros(nv * 3, "f4"); still.vertices.foreach_get("co", x); own = np.einsum("vij,vj->vi", M, vn(co)); own /= np.maximum(np.linalg.norm(own, axis=1, keepdims=True), 1e-9); t = vn(x.reshape(-1, 3).astype(float))[vi] + (n - own[vi]); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9); n = np.where(mv[vi][:, None] > 0.5, t, n)
    still.normals_split_custom_set(n.tolist()); o = bpy.data.objects.new("still", still); bpy.context.scene.collection.objects.link(o)
    for i, q in enumerate(ob.material_slots):
        if o.material_slots[i].material != q.material:
            o.material_slots[i].link = "OBJECT"; o.material_slots[i].material = q.material
    ob.hide_render = True


KEEP = {}


def main(a):
    res = tuple(map(int, (a[1] if len(a) > 1 else "900x1100").split("x"))); smp = int(a[2]) if len(a) > 2 else 48
    out = a[3] if len(a) > 3 else C.REVIEW
    rows = [r.split() for r in open(a[0]) if r.strip() and not r.startswith("#")]
    rows = sorted([[C.full(r[0]), *r[1:]] for r in rows], key=lambda r: (r[0], r[9] if len(r) > 9 else "0", r[1], r[2]))
    last = [None] * 4
    for r in rows:
        cid, clip, light, name, where, dist, az, el = r[:8]; lens = float(r[8]) if len(r) > 8 else 60; lod = r[9] if len(r) > 9 else "0"
        if (cid, lod) != tuple(last[:2]):
            S.reset(); sc = S.cycles(res, smp); S.ground("turf"); sc.cycles.transparent_max_bounces = 64; sc.cycles.device = os.environ.get("DEV", "GPU")
            KEEP.clear(); rig, ob = put(cid, int(lod[0]), "_b" if lod.endswith("b") else ""); B = Body(cid); last = [cid, lod, None, None]
        c, _, f = clip.partition(":")
        if clip != last[2]:
            pose(rig, B, c, int(f or 0)); bpy.context.view_layer.update(); bake(rig, ob, B, c, int(f or 0))
        if light != last[3]:
            S.world(light)
        last = [cid, lod, clip, light]
        M = B.world(B.clip_loc(c, int(f or 0)) if c != "bind" else B.loc)[:, :3, :]
        P = lambda b: M[B.bi[b]][:, 3]
        hd = M[B.bi["head"]][:, :3] @ np.linalg.inv(B.rest[B.bi["head"]][:3, :3])            # head turn
        T = {"face": lambda: P("head") + hd @ np.array([0, -0.06, 0.055]), "head": lambda: P("head") + hd @ np.array([0, -0.03, 0.07]), "bust": lambda: P("neck_01") + [0, -0.03, 0.02], "chest": lambda: 0.5 * (P("spine_03") + P("neck_01")) + [0, -0.06, 0],
             "waist": lambda: P("pelvis") + [0, -0.05, 0.06], "feet": lambda: 0.5 * (P("foot_l") + P("foot_r")) + [0, -0.04, 0.10], "hand_l": lambda: 0.5 * (P("hand_l") + P("middle_02_l")), "hand_r": lambda: 0.5 * (P("hand_r") + P("middle_02_r"))}
        az, el = float(az), float(el)
        if where == "full":
            z1 = max(P("head")[2] + 0.22, 0.7); t = [P("pelvis")[0], P("pelvis")[1], z1 / 2 + 0.02]
        elif where in T:
            t = T[where]()
            if where in ("face", "head"):                                  # az counts from where he looks
                v = hd @ np.array([0, -1.0, 0]); az += np.degrees(np.arctan2(v[0], -v[1]))
        else:
            t = [float(v) for v in where.split(",")]
        S.camera([float(v) for v in t], float(dist), az, el, lens)
        S.render(os.path.join(out, name + ".png"))
    print("VIEW-DONE", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
