"""Blender side of the groom: card meshes, soft normals, materials. Called by assemble.py."""
import bpy, numpy as np, common as K


def hairmat(cid, name, mat, tex, rough=.13):
    """strips shaded as fibres: soft volume light on the custom normals, a pale highlight and a coloured second one along the hair (tangent = v direction of the strip, tilted a little per strand),
    light through from behind. Unreal: Hair shading model, tangent along v"""
    m, nt, b = mat(f"{cid}_{name}"); L = nt.links.new; N = nt.nodes.new; nt.nodes.remove(b); c = tex(nt, K.TEX + f"/{cid}_{name}_BaseColor.png"); c.image.alpha_mode = "CHANNEL_PACKED"; ids = tex(nt, K.TEX + "/hair_atlas_IdRootDepthAlpha.png", True); sp = N("ShaderNodeSeparateColor"); L(ids.outputs[0], sp.inputs[0])
    tg = N("ShaderNodeTangent"); tg.direction_type = "UV_MAP"; tg.uv_map = "UVMap"; ge = N("ShaderNodeNewGeometry"); cr = N("ShaderNodeVectorMath"); cr.operation = "CROSS_PRODUCT"; L(ge.outputs["Normal"], cr.inputs[0]); L(tg.outputs[0], cr.inputs[1]); mr = N("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = -.13; mr.inputs["To Max"].default_value = .13; L(sp.outputs[0], mr.inputs["Value"]); sc = N("ShaderNodeVectorMath"); sc.operation = "SCALE"; L(ge.outputs["Normal"], sc.inputs[0]); L(mr.outputs[0], sc.inputs["Scale"]); ad = N("ShaderNodeVectorMath"); L(cr.outputs[0], ad.inputs[0]); L(sc.outputs[0], ad.inputs[1])
    def lobe(comp, off, ru, rv, col=None):
        h = N("ShaderNodeBsdfHair"); h.component = comp; h.inputs["Offset"].default_value = off; h.inputs["RoughnessU"].default_value = ru; h.inputs["RoughnessV"].default_value = rv; L(ad.outputs[0], h.inputs["Tangent"])
        if col: h.inputs["Color"].default_value = col
        else: L(c.outputs[0], h.inputs["Color"])
        return h
    def mix(f, a, b_): x = N("ShaderNodeMixShader"); x.inputs[0].default_value = f; L(a.outputs[0], x.inputs[1]); L(b_.outputs[0], x.inputs[2]); return x
    di = N("ShaderNodeBsdfDiffuse"); L(c.outputs[0], di.inputs[0]); tr = N("ShaderNodeBsdfTranslucent"); L(c.outputs[0], tr.inputs[0]); x = mix(.30, di, tr); x = mix(.22, x, lobe("Reflection", -.10, rough * 1.9, 1.)); x = mix(.12, x, lobe("Transmission", 0, rough, .6)); x = mix(.045 if name != "lashes" else .02, x, lobe("Reflection", .06, rough, 1., (1, 1, 1, 1)))
    out = nt.nodes["Material Output"]; tp = N("ShaderNodeBsdfTransparent"); m2 = N("ShaderNodeMixShader"); al = N("ShaderNodeMapRange"); al.inputs["From Min"].default_value = .12 if name in ("lashes", "brows") else .28; al.inputs["From Max"].default_value = .55 if name in ("lashes", "brows") else .85; L(c.outputs[1], al.inputs["Value"]); L(al.outputs[0], m2.inputs[0]); L(tp.outputs[0], m2.inputs[1]); L(x.outputs[0], m2.inputs[2]); L(m2.outputs[0], out.inputs[0]); return m


def attach(cid, S, D, arm, mesh, bind, mat, tex):
    H = np.load(K.CACHE + f"/out/{cid}_hair.npz"); bones = [str(b) for b in D["bones"]]; body = bpy.data.objects[cid + "_body"]; from mathutils.kdtree import KDTree; kd = KDTree(len(D["V"])); [kd.insert(v, i) for i, v in enumerate(D["V"])]; kd.balance(); top = float(D["V"][:, 2].max())
    for k in ("hair", "beard", "brows", "lashes"):
        if k + "_V" not in H: continue
        V, T, U, N, R = (H[f"{k}_{q}"] for q in "VTUNR"); mt = hairmat(cid, k, mat, tex); ob = mesh(f"{cid}_{k}", V, T, U, [mt]); ob.data.normals_split_custom_set_from_vertices(N.tolist()); W = None
        far = V[:, 2] < D["heads"][bones.index("neck_01")][2] + .02
        st = S.get("groom", {}).get("hair", {}).get("style"); A = H[f"{k}_A"]
        if k == "hair" and st in ("plait", "bun", "tied"):                # gathered hair moves with the skull; a plait hands over to neck and back along its length
            h, n1, s3 = (bones.index(b) for b in ("head", "neck_01", "spine_03")); W = np.zeros((len(V), len(bones)), "f4"); a, b = K.smooth(.045, .115, A), K.smooth(.10, .21, A); W[:, h] = 1 - a; W[:, n1] = a * (1 - b); W[:, s3] = a * b
        elif k in ("hair", "beard") and far.any():                          # a plait on the shoulder or a long beard follows neck and spine
            W = np.zeros((len(V), len(bones)), "f4"); h, n1 = bones.index("head"), bones.index("neck_01"); z = V[:, 2]; nz = D["heads"][n1][2]
            if k == "beard": t = K.smooth(nz + .02, nz - .10, z) * .25; W[:, h] = 1 - t; W[:, n1] = t
            else:
                for i, v in enumerate(V):
                    t = K.smooth(nz + .03, nz - .05, v[2])
                    if t > 0:
                        for _, j, d in kd.find_n(v, 4): W[i] += D["W"][j] * t / 4
                    W[i, h] += 1 - t
        bind(ob, arm, W, bones)
        if k == "hair": g = ob.vertex_groups.new(name="under_cap"); line = 1.7905 - 1.7905 + S.get("cap_line", 1.708); g.add([int(i) for i in np.nonzero(R > line)[0]], 1., "REPLACE")
