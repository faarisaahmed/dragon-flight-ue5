"""Blender side of the groom: card meshes, soft normals, materials. Called by assemble.py."""
import bpy, numpy as np, common as K


def hairmat(cid, name, mat, tex, rough=.42):
    m, nt, b = mat(f"{cid}_{name}"); L = nt.links.new; c = tex(nt, K.TEX + f"/{cid}_{name}_BaseColor.png"); n = tex(nt, K.TEX + "/hair_atlas_Normal.png", True); c.image.alpha_mode = "CHANNEL_PACKED"; nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs[0].default_value = .8; L(n.outputs[0], nm.inputs[1]); L(nm.outputs[0], b.inputs["Normal"]); L(c.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough; b.inputs["Specular IOR Level"].default_value = .30; b.inputs["Anisotropic"].default_value = .7; b.inputs["Anisotropic Rotation"].default_value = .25; b.inputs["Transmission Weight"].default_value = 0
    out = nt.nodes["Material Output"]; tr = nt.nodes.new("ShaderNodeBsdfTranslucent"); L(c.outputs[0], tr.inputs[0]); mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .32; L(b.outputs[0], mx.inputs[1]); L(tr.outputs[0], mx.inputs[2]); tp = nt.nodes.new("ShaderNodeBsdfTransparent"); m2 = nt.nodes.new("ShaderNodeMixShader"); gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = .33; L(c.outputs[1], gt.inputs[0]); L(gt.outputs[0], m2.inputs[0]); L(tp.outputs[0], m2.inputs[1]); L(mx.outputs[0], m2.inputs[2]); L(m2.outputs[0], out.inputs[0]); return m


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
