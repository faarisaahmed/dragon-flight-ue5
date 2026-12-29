"""Step 7 (Blender, cpu): the outfit as one skinned mesh on the cast's rig, saved as People/parts/<id>_outfit.blend, and a dressed
preview on the current body (glb, posed with a clip frame) for the studio.

  python3 Tools/Photoreal/bl.py --cpu Tools/Photoreal/outfits/finish.py -- <id>... [--pose idle:0] [--tag x] [--no-blend]
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits")
OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "parts")
a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(n, d=None):
    global a
    if n in a:
        i = a.index(n); v = a[i + 1]; a = a[:i] + a[i + 2:]
        return v
    return d


poses = opt("--pose", "idle:0").split(",")
tag = opt("--tag", "")
nob = "--no-blend" in a
a = [q for q in a if not q.startswith("--")]


CLOTH = ("wadmal", "quilt", "linen", "apron", "felt", "nal", "yarn", "band")


def detail_nodes(nt, b, nm, col, rough):
    """Thread-scale tiling maps (details.py) over the atlas, as the game's material must do it: second UV in metres, picked by the vertex colour "detail"."""
    f = os.path.join(CACHE, "geo", "details.json")
    if not os.path.exists(f):
        return
    L, new = nt.links.new, nt.nodes.new
    uv = new("ShaderNodeUVMap"); uv.uv_map = "metric"
    vc = new("ShaderNodeVertexColor"); vc.layer_name = "detail"
    sp = new("ShaderNodeSeparateColor"); L(vc.outputs[0], sp.inputs[0])
    geo = new("ShaderNodeNewGeometry")
    no, color, ro = nm.outputs[0], col, rough
    for ch, (k, d) in enumerate(json.load(open(f)).items()):
        mp = new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / d["tile_metres"],) * 3; L(uv.outputs[0], mp.inputs[0])
        tn, tt = new("ShaderNodeTexImage"), new("ShaderNodeTexImage")
        for t, q in ((tn, "normal"), (tt, "tone")):
            t.image = bpy.data.images.load(os.path.join(OUT, "textures", d[q]), check_existing=True); t.image.colorspace_settings.name = "Non-Color"; L(mp.outputs[0], t.inputs[0])
        dn = new("ShaderNodeNormalMap"); dn.uv_map = "metric"; L(tn.outputs[0], dn.inputs["Color"])
        m = sp.outputs[ch]
        sb = new("ShaderNodeVectorMath"); sb.operation = "SUBTRACT"; L(dn.outputs[0], sb.inputs[0]); L(geo.outputs["Normal"], sb.inputs[1])
        sc = new("ShaderNodeVectorMath"); sc.operation = "SCALE"; L(sb.outputs[0], sc.inputs[0]); L(m, sc.inputs["Scale"])
        ad = new("ShaderNodeVectorMath"); ad.operation = "ADD"; L(no, ad.inputs[0]); L(sc.outputs[0], ad.inputs[1])
        nz = new("ShaderNodeVectorMath"); nz.operation = "NORMALIZE"; L(ad.outputs[0], nz.inputs[0]); no = nz.outputs[0]
        ts = new("ShaderNodeSeparateColor"); L(tt.outputs[0], ts.inputs[0])
        x2 = new("ShaderNodeMath"); x2.operation = "MULTIPLY"; x2.inputs[1].default_value = 2.0; L(ts.outputs[0], x2.inputs[0])
        mx = new("ShaderNodeMix"); mx.data_type = "FLOAT"; mx.inputs[2].default_value = 1.0; L(m, mx.inputs[0]); L(x2.outputs[0], mx.inputs[3])
        cm = new("ShaderNodeVectorMath"); cm.operation = "SCALE"; L(color, cm.inputs[0]); L(mx.outputs[0], cm.inputs["Scale"]); color = cm.outputs[0]
        r1 = new("ShaderNodeMath"); r1.operation = "SUBTRACT"; r1.inputs[1].default_value = 0.5; L(ts.outputs[1], r1.inputs[0])
        r2 = new("ShaderNodeMath"); r2.operation = "MULTIPLY_ADD"; L(r1.outputs[0], r2.inputs[0]); L(m, r2.inputs[1]); L(ro, r2.inputs[2]); ro = r2.outputs[0]
    L(no, b.inputs["Normal"]); L(color, b.inputs["Base Color"]); L(ro, b.inputs["Roughness"])


def material(name, tex, masked, fuzz=0.0, detail=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "atlas"

    def im(k, data):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(f"{tex}_{k}.png", check_existing=True)
        t.image.colorspace_settings.name = "Non-Color" if data else "sRGB"
        nt.links.new(uv.outputs[0], t.inputs[0])
        return t
    c, o, n = im("BaseColor", False), im("ORM", True), im("Normal", True)
    nt.links.new(c.outputs["Color"], b.inputs["Base Color"])
    if masked:
        g = nt.nodes.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; g.inputs[1].default_value = 0.5
        nt.links.new(c.outputs["Alpha"], g.inputs[0]); nt.links.new(g.outputs[0], b.inputs["Alpha"])
    s = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(o.outputs["Color"], s.inputs[0]); nt.links.new(s.outputs[1], b.inputs["Roughness"]); nt.links.new(s.outputs[2], b.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "atlas"
    nt.links.new(n.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs[0], b.inputs["Normal"])
    grp = bpy.data.node_groups.get("glTF Material Output")
    if not grp:
        grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = grp
    nt.links.new(s.outputs[0], gn.inputs[0])
    b.inputs["Specular IOR Level"].default_value = 0.4
    if fuzz:                                                            # the haze of loose fibres on wool
        b.inputs["Sheen Weight"].default_value = fuzz; b.inputs["Sheen Roughness"].default_value = 0.45; b.inputs["Sheen Tint"].default_value = (0.75, 0.70, 0.62, 1)
    if detail:
        detail_nodes(nt, b, nm, c.outputs["Color"], s.outputs[1])
    m.use_backface_culling = False
    return m


def outfit(cid, rig, lod=0, mats=None, tex=None, keys=True, clip=None, detail=False):
    """tex: folder of the maps (default the shipped 4096 ones); keys: add the pose shapes; clip: bake that pose's shape in."""
    pre, nm = ('', cid + '_outfit') if lod == 0 else (f'l{lod}_', f'{cid}_outfit_LOD{lod}')
    q = np.load(os.path.join(CACHE, "geo", cid + "_low.npz"))
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    meta = json.loads(str(z["meta"]))
    pj = json.load(open(os.path.join(CACHE, "geo", cid + "_paint.json")))
    x, F, uv, W, part, uv2 = (q[pre + k] for k in ("x", "F", "uv", "W", "part", "uv2"))
    sh = {k: q[f"{pre}sh_{k}"] for k in ("sit", "cower", "kneel_tend")}
    if clip in sh:
        x = x + sh[clip]
    nl, live = q[pre + "n"], ~q[pre + "drop"]                    # the cards' reference quads were only for painting
    F, uv, part, nl, uv2 = F[live], uv[live], part[live], nl[live], uv2[live]
    used, inv = np.unique(F, return_inverse=True)
    x, W, F = x[used], W[used], inv.reshape(-1, 3)
    sh = {k: v[used] for k, v in sh.items()}
    me = bpy.data.meshes.new(nm)
    me.vertices.add(len(x)); me.vertices.foreach_set("co", x.astype("f4").ravel())
    me.loops.add(len(F) * 3); me.loops.foreach_set("vertex_index", F.astype("i4").ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, len(F) * 3, 3, dtype="i4"))
    me.uv_layers.new(name="atlas").data.foreach_set("uv", uv.astype("f4").ravel())
    me.uv_layers.new(name="metric").data.foreach_set("uv", uv2.astype("f4").ravel())       # metres on the cloth: for tiling detail maps
    tex = os.path.join(tex or os.path.join(OUT, "textures"), cid + "_outfit")
    mats = mats or [material(cid + "_outfit", tex, False, detail=detail), material(cid + "_outfit_cloth", tex, False, 0.22, detail)] + ([material(cid + "_outfit_masked", tex, True)] if pj["masked"] else [])
    me.materials.append(mats[0]); me.materials.append(mats[1])
    slot = np.isin(part, [i for i, m in enumerate(meta) if m["mat"] in CLOTH]).astype("i4")
    mk = [i for i, m in enumerate(meta) if m["name"] in pj["masked"]]
    if mk:
        me.materials.append(mats[2])
        slot[np.isin(part, mk)] = 2
    me.polygons.foreach_set("material_index", slot)
    me.update(calc_edges=True)
    me.shade_smooth()
    me.normals_split_custom_set((nl.reshape(-1, 3) / np.linalg.norm(nl.reshape(-1, 3), axis=1, keepdims=True)).tolist())
    o = bpy.data.objects.new(nm, me)
    bpy.context.scene.collection.objects.link(o)
    bones = [b.name for b in rig.data.bones]
    # four influences at most, normalised
    i4 = np.argsort(-W, 1)[:, :4]
    w4 = np.take_along_axis(W, i4, 1); w4[w4 < 0.004] = 0; w4 /= w4.sum(1, keepdims=True)
    for b, n in enumerate(bones):
        r, c = np.nonzero((i4 == b) & (w4 > 0))
        if len(r):
            g = o.vertex_groups.new(name=n)
            for v, w in zip(r.tolist(), w4[r, c].tolist()):
                g.add([v], w, "REPLACE")
    o.parent = rig
    o.modifiers.new("Armature", "ARMATURE").object = rig
    # face attribute naming the garment, for whoever joins the parts
    at = me.attributes.new("part", "INT", "FACE"); at.data.foreach_set("value", part.astype("i4"))
    o["parts"] = json.dumps([m["name"] for m in meta])
    # which tiling detail belongs on a face: R wool twill, G linen, B hide and leather, A mail
    kind = np.zeros((len(meta), 4), "f4")
    for i, m in enumerate(meta):
        kind[i] = [m["mat"] in ("wadmal", "quilt", "felt"), m["mat"] in ("linen", "apron"), m["mat"] in ("hide", "leather", "shoe"), m["mat"] == "mail"]
    ca = me.color_attributes.new("detail", "BYTE_COLOR", "CORNER"); ca.data.foreach_set("color_srgb", np.repeat(kind[part], 3, 0).ravel())
    if keys:
        o.shape_key_add(name="Basis")
        for k, v in sh.items():
            if np.abs(v).max() > 1e-4:
                s_ = o.shape_key_add(name="pose_" + k, from_mix=False); s_.data.foreach_set("co", (x + v).astype("f4").ravel()); s_.value = 0
    return o, x, F, mats


def hidden_skin(body, x, F, rig):
    """Vertices of the body well under the clothes (never seen): the joiner may delete these faces."""
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromPolygons(x.tolist(), F.tolist())
    me = body.data
    hid = np.zeros(len(me.vertices), bool)
    keep = {g.index for g in body.vertex_groups if g.name.split("_")[0] in ("hand", "index", "middle", "ring", "pinky", "thumb", "head", "neck")}
    for v in me.vertices:
        if any(g.group in keep and g.weight > 0.25 for g in v.groups):
            continue
        n = v.normal
        hits = 0
        for k in ((0, 0, 0), (0.45, 0, 0.1), (-0.45, 0.1, 0), (0, 0.45, 0.1), (0, -0.45, -0.1), (0, 0, 0.5), (0, 0, -0.5)):
            d = (n + type(n)(k)).normalized()
            if bvh.ray_cast(v.co - n * 0.012, d, 0.35)[0] is not None:
                hits += 1
        hid[v.index] = hits == 7
    # stay a ring away from anything visible
    for _ in range(2):
        vis = ~hid
        e = np.array([ed.vertices[:] for ed in me.edges])
        g = vis.copy(); g[e[:, 0]] |= vis[e[:, 1]]; g[e[:, 1]] |= vis[e[:, 0]]
        hid = ~g
    return hid


def HIDE_GROUPS(names):
    """Skin groups of the contract that this outfit covers for good."""
    g = ["hide_torso", "hide_upperarm", "hide_forearm", "hide_thigh", "hide_foot"]
    if any(n.startswith("wrap_") or n == "hose" for n in names):
        g.append("hide_shin")
    return g


def torso_limit(cid, B):
    """Below this height the torso skin may go; above it a neckline can show it."""
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    meta = json.loads(str(z["meta"]))
    n0, lo = B.H("neck_01"), 9.0
    for i, m in enumerate(meta):
        if m["name"] == "shift":                                        # its slit and the throat above it are open
            lo = min(lo, float(z[f"{i}.x"][:, 2].max()) - 0.09)
    for i, m in enumerate(meta):
        if m["name"] in ("coat", "tunic", "kirtle") and f"{i}.rim" in z.files:
            r = z[f"{i}.rim"]
            r = r[(np.hypot(r[:, 0], r[:, 1] - n0[1]) < 0.20) & (r[:, 2] > B.L["shoulder_z"] - 0.20)]
            lo = min(lo, r[:, 2].min())
    return round(float(lo) - 0.03, 3)


def back_hair(cid, names):
    """Under a kerchief or hood all hair behind this y (bind pose) must go; a hood leaves the front hair, a kerchief does not."""
    y = float(Body(cid).H("head")[1])
    return round(y + 0.02, 3) if "kerchief" in names else round(y - 0.045, 3) if "hood" in names else None


def brim(cid):
    """Hair faces wholly above this z (bind pose) are inside the cap or pierce it."""
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    lo = [float(z[f"{i}.x"][:, 2].min()) for i, m in enumerate(json.loads(str(z["meta"]))) if m["name"] == "cap" or m["name"].startswith("nal")]
    return round(min(lo) + 0.004, 3) if lo else None


def beard_low(cid):
    """A beard goes down inside the cape or mask: faces of it wholly below this z (bind pose) must go."""
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    hy = float(Body(cid).H("head")[1])
    for i, m in enumerate(json.loads(str(z["meta"]))):
        if m["name"] in ("cape", "mask") and f"{i}.rim" in z.files:
            r = z[f"{i}.rim"]
            r = r[(np.abs(r[:, 0]) < 0.03) & (r[:, 1] < hy)]
            if len(r):
                return round(float(r[:, 2].max()) - 0.012, 3)
    return None


def through(cid, o):
    """Hair or beard cards that come out through the cloth lying over them (bind pose): within 4.5 cm of an opening
    (a fringe, temple hair) they are tucked under the edge, deeper in they are removed. Returns how many faces went."""
    import bmesh
    from mathutils.kdtree import KDTree
    from body import vnormals

    def near(P, Q):
        t = KDTree(len(P))
        for k, p in enumerate(P):
            t.insert(p, k)
        t.balance()
        r = [t.find(q) for q in Q]
        return np.array([k[2] for k in r]), np.array([k[1] for k in r])
    z = np.load(os.path.join(CACHE, "geo", cid + ".npz"))
    B = Body(cid)
    hc = np.array([0.0, B.H("head")[1] - 0.01, B.H("head")[2] + 0.06])
    X, N, R, T_ = [], [], [], []
    for i, m in enumerate(json.loads(str(z["meta"]))):
        if m["name"] == "cloak" and o.name.endswith("_beard"):               # a long beard lies over an open cloak
            continue
        if m["name"] in ("hood", "kerchief", "cape", "cap", "nal", "nal_brim", "cloak", "mask", "aventail"):
            x, F = z[f"{i}.x"].astype(float), z[f"{i}.F"]
            n = vnormals(x, F)
            c = hc if m["name"] not in ("cape", "cloak") else B.H("neck_01") - np.array([0, 0, 0.12])
            if ((x - c) * n).sum(1).mean() < 0:
                n = -n
            X.append(x); N.append(n); T_.append(np.full(len(x), m["name"] not in ("hood", "aventail", "cape")))
            e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
            u, k = np.unique(e, axis=0, return_counts=True)
            r = np.zeros(len(x), bool); r[np.unique(u[k == 1])] = True
            R.append(near(x[r], x)[0] if r.any() else np.full(len(x), 1.0))
    if not X:
        return 0
    X, N, R = np.vstack(X), np.vstack(N), np.concatenate(R)
    v = np.array([p.co for p in o.data.vertices])
    d, i = near(X, v)
    tuck = np.concatenate(T_)[i]
    s = ((v - X[i]) * N[i]).sum(1)
    out = (d < 0.035) & (s > -0.0015) & (R[i] > 0.007)
    edge = out & (R[i] < 0.045) & tuck
    t = v - N[i] * (np.maximum(s, -0.0015) + 0.0025)[:, None]
    for k in np.nonzero(edge)[0]:
        o.data.vertices[int(k)].co = t[k]
    out &= ~edge
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    seen_, f_ = set(), []
    hood_ = set(np.nonzero(out & ~tuck)[0].tolist())
    for v_ in bm.verts:                                                  # a card that crosses a hood or the mail goes whole
        if v_.index in seen_ or v_.index not in hood_:
            continue
        st_ = [v_]; seen_.add(v_.index)
        while st_:
            w_ = st_.pop()
            for e_ in w_.link_edges:
                u_ = e_.other_vert(w_)
                if u_.index not in seen_:
                    seen_.add(u_.index); st_.append(u_)
    f_ = [f for f in bm.faces if any(out[p.index] or p.index in seen_ for p in f.verts)]
    n = len(f_)
    bmesh.ops.delete(bm, geom=f_, context="FACES")
    bm.to_mesh(o.data); bm.free()
    return n


def plain_materials(cid):
    """The heads artist's shaders do not travel through glTF; the preview gets the same maps in a plain material (alpha test 0.33)."""
    tex = os.path.join(OUT, "textures")
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith(cid) or "outfit" in o.name:
            continue
        clear = [i for i, s in enumerate(o.material_slots) if s.material and s.material.name.split(".")[0].endswith(("_cornea", "_tearline"))]
        if clear:
            import bmesh
            bm = bmesh.new(); bm.from_mesh(o.data)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in clear], context="FACES")
            bm.to_mesh(o.data); bm.free()
        for s in o.material_slots:
            if not s.material:
                continue
            k = s.material.name.split(".")[0]
            for kind in ("hair", "beard", "brows", "lashes"):
                f = os.path.join(tex, f"{cid}_{kind}_BaseColor.png")
                if k.endswith("_" + kind) and os.path.exists(f):
                    m = bpy.data.materials.new(k + "_p"); m.use_nodes = True
                    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
                    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f, check_existing=True)
                    g = nt.nodes.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; g.inputs[1].default_value = 0.33
                    nt.links.new(t.outputs["Color"], b.inputs["Base Color"]); nt.links.new(t.outputs["Alpha"], g.inputs[0]); nt.links.new(g.outputs[0], b.inputs["Alpha"])
                    b.inputs["Roughness"].default_value = 0.55
                    s.material = m


def cut_groups(o, groups, zmax=None, xmax=9.0):
    import bmesh
    ids = {o.vertex_groups[g].index for g in groups if g in o.vertex_groups}
    tor = {o.vertex_groups[g].index for g in ("hide_torso", "hide_collar") if g in o.vertex_groups}
    if not ids:
        return
    bm = bmesh.new(); bm.from_mesh(o.data)
    dl = bm.verts.layers.deform.verify()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(any(v[dl].get(i, 0) > 0.5 and (i not in tor or zmax is None or v.co.z < zmax) for i in ids) or (abs(v.co.x) > xmax and any(v[dl].get(i, 0) > 0.5 for i in tor)) for v in f.verts)], context="FACES")
    bm.to_mesh(o.data); bm.free()


def pose(rig, B, clip, f):
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    if clip == "bind":
        return
    loc = B.drape_loc(0.8) if clip == "drape" else B.clip_loc(clip, f)
    for pb in rig.pose.bones:
        i = B.bi[pb.name]
        pb.matrix_basis = Matrix((np.linalg.inv(B.loc[i]) @ loc[i]).tolist())


from body import Body  # noqa: E402

for cid in (a if __name__ == "__main__" else []):          # importable: the join step uses through()
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CACHE, "bodies", cid + ".blend"))
    rig = bpy.data.objects[cid]
    body = bpy.data.objects[cid + "_body"]
    o, x, F, mats = outfit(cid, rig)
    lods = [outfit(cid, rig, k, mats)[0] for k in (1, 2)]
    hid = hidden_skin(body, x, F, rig)
    os.makedirs(OUT, exist_ok=True)
    if not nob:
        # the deliverable: rig + outfit only, textures by relative path
        keep = {o, rig}
        import tempfile
        bl = os.path.join(OUT, cid + "_outfit.blend")
        for l_ in lods:
            l_.hide_render = True; l_.hide_viewport = True
        bpy.data.libraries.write(bl, {o, rig, *lods}, path_remap="RELATIVE_ALL", compress=True, fake_user=False)
    # the preview: on the finished body of the heads artist when there is one, else on the cast's stand-in
    fin = os.path.join(OUT, cid + "_body.blend")
    names = [m["name"] for m in json.loads(str(np.load(os.path.join(CACHE, "geo", cid + ".npz"))["meta"]))]
    hats = any(n in ("cap", "hood") or n.startswith(("nal", "kerchief")) for n in names)
    ok = False
    if os.path.exists(fin):
        try:
            bpy.ops.wm.open_mainfile(filepath=fin)
            ok = bpy.data.objects["Armature"].get("stage", 0) >= 1
        except Exception as e:
            print("   no finished body yet:", e)
    zcut = torso_limit(cid, Body(cid)); xcut = round(min(0.135, abs(float(Body(cid).H("upperarm_l")[0])) - 0.035), 3)     # no neckline is wider; the shoulders are covered
    json.dump(dict(hide_torso_below_z=zcut, hide_torso_beyond_x=xcut, hair_behind_y=back_hair(cid, names), hair_above_z=brim(cid), beard_below_z=beard_low(cid)), open(os.path.join(CACHE, "geo", cid + "_join.json"), "w"))
    if ok:
        rig = bpy.data.objects["Armature"]
        for o_ in list(bpy.data.objects):
            if o_ is rig or o_.type != "MESH" or not o_.name.startswith(cid):
                if o_ is not rig:
                    bpy.data.objects.remove(o_)
                continue
            drop = HIDE_GROUPS(names) if o_.name == cid + "_body" else ["under_cap"] if hats else []
            cut_groups(o_, drop, *((zcut, xcut) if o_.name == cid + "_body" else ()))
        yb = back_hair(cid, names)
        if yb is not None and cid + "_hair" in bpy.data.objects:            # a bun or tail has no room under a scarf or hood
            import bmesh
            me = bpy.data.objects[cid + "_hair"].data
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(v.co.y for v in f.verts) > yb], context="FACES")
            bm.to_mesh(me); bm.free()
        zc = brim(cid)
        if zc is not None and cid + "_hair" in bpy.data.objects:
            import bmesh
            me = bpy.data.objects[cid + "_hair"].data
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if min(v.co.z for v in f.verts) > zc], context="FACES")
            bm.to_mesh(me); bm.free()
        zb = beard_low(cid)
        if zb is not None and cid + "_beard" in bpy.data.objects:
            import bmesh
            me = bpy.data.objects[cid + "_beard"].data
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(v.co.z for v in f.verts) < zb], context="FACES")
            bm.to_mesh(me); bm.free()
        for k_ in ("_hair", "_beard"):
            if cid + k_ in bpy.data.objects:
                print("   ", k_[1:], "cards through the cloth:", through(cid, bpy.data.objects[cid + k_]), "faces removed", flush=True)
        o = outfit(cid, rig, detail=True)[0]                            # for shoot.py: the real body with its own shaders, the shipped maps, all shapes
        for i_ in bpy.data.images:
            if i_.filepath.startswith("//"):
                i_.filepath = os.path.normpath(bpy.path.abspath(i_.filepath))
        os.makedirs(os.path.join(CACHE, "dressed"), exist_ok=True)
        bpy.data.libraries.write(os.path.join(CACHE, "dressed", cid + ".blend"), set(bpy.data.objects), path_remap="ABSOLUTE", compress=False)
        bpy.data.objects.remove(o)
        plain_materials(cid)
        print("[finish]", cid, "dressed on the finished body; skin groups removed:", HIDE_GROUPS(names), "under_cap" if hats else "", flush=True)
        o, x, F, mats = outfit(cid, rig, keys=False)
    else:                                                              # looking into the stage-0 file closed ours: open it again
        bpy.ops.wm.open_mainfile(filepath=os.path.join(CACHE, "bodies", cid + ".blend"))
        rig = bpy.data.objects[cid]; body = bpy.data.objects[cid + "_body"]
        o, x, F, mats = outfit(cid, rig, keys=False)
        print("[finish]", cid, "dressed on the STAND-IN body (no stage-1 body yet)", flush=True)
        import bmesh
        bm = bmesh.new(); bm.from_mesh(body.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(hid[v.index] for v in f.verts)], context="FACES")
        bm.to_mesh(body.data); bm.free()
    B = Body(cid)
    dp = os.path.join(OUT, "preview", cid + "_dressed.glb")            # bind pose, on the game's rig: the proof that body, hair, outfit and bones fit
    os.makedirs(os.path.dirname(dp), exist_ok=True)
    pose(rig, B, "bind", 0); bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=dp, export_format="GLB", export_animations=False, export_rest_position_armature=True, export_image_format="WEBP", export_image_quality=92)
    if "--glb" not in sys.argv:
        continue
    t8 = os.path.join(CACHE, "tex8")
    t8 = t8 if os.path.exists(os.path.join(t8, cid + "_outfit_Normal.png")) else None
    m8 = None
    for ps in poses:
        clip, _, f = ps.partition(":")
        bpy.data.objects.remove(o)
        o, x, F, m8 = outfit(cid, rig, mats=m8, tex=t8, keys=False, clip=clip)
        pose(rig, B, clip, int(f or 0))
        bpy.context.view_layer.update()
        p = os.path.join(CACHE, "preview", f"{cid}{tag}_{clip}{f}.glb")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=p, export_format="GLB", export_animations=False, export_current_frame=False, export_rest_position_armature=False, export_image_format="WEBP", export_image_quality=96, export_tangents=False)
        print("[finish]", p, os.path.getsize(p) >> 20, "MB", len(F), "tris", flush=True)
