"""Checks every part file against the contract and the game's skeleton. bl.py --cpu verify.py  -> prints PASS/FAIL, writes _cache/heads/verify.json; also a throw-away FBX per person for check.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, common as K
R = {}; OUT = K.CACHE + "/check"; os.makedirs(OUT, exist_ok=True); ids = sys.argv[sys.argv.index("--") + 1].split(",") if "--" in sys.argv else K.IDS
for cid in ids:
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=K.ROOT + f"/Data/People/{cid}_LOD0.glb"); a = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]; old = {b.name: (a.matrix_world @ b.head_local, b.parent.name if b.parent else None, (a.matrix_world.to_3x3().normalized() @ b.matrix_local.to_3x3()).to_quaternion(), (a.matrix_world @ b.tail_local)) for b in a.data.bones}; op = [(o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == "MESH" for v in o.data.vertices]
    bpy.ops.wm.open_mainfile(filepath=K.PARTS + f"/{cid}_body.blend"); a = bpy.data.objects["Armature"]; bad, r = [], {}; new = {b.name: (b.head_local.copy(), b.parent.name if b.parent else None, b.matrix_local.to_quaternion()) for b in a.data.bones}
    if set(old) != set(new): bad.append(f"bones differ {set(old) ^ set(new)}")
    r["rest_mm"] = max(((old[k][0] - new[k][0]).length * 1000 for k in old if k in new), default=99); bad += [f"rest head off by {r['rest_mm']:.2f} mm"] * (r["rest_mm"] > .5); bad += [f"parent of {k}" for k in old if k in new and old[k][1] != new[k][1]]
    r["turn_deg"] = max((old[k][2].rotation_difference(new[k][2]).angle * 57.29578 for k in old if k in new), default=180); r["turn_deg"] = min(r["turn_deg"], abs(360 - r["turn_deg"])); bad += [f"bone axes turned by {r['turn_deg']:.2f} deg"] * (r["turn_deg"] > .5)
    r["tris"] = {}; r["slots"] = {}
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        me = o.data; n = len(me.vertices); r["tris"][o.name] = sum(len(p.vertices) - 2 for p in me.polygons); r["slots"][o.name] = [m.name for m in me.materials]; co = np.empty(n * 3, "f4"); me.vertices.foreach_get("co", co); names = [g.name for g in o.vertex_groups]
        ix = {g.index for g in o.vertex_groups if g.name in ("hide_torso", "hide_upperarm", "hide_thigh", "hide_foot")}; ic = {g.index for g in o.vertex_groups if g.name == "under_cap"}; hs = np.array([any(g.group in ix and g.weight > .5 for g in v.groups) for v in me.vertices]); hc = np.array([any(g.group in ic and g.weight > .5 for g in v.groups) for v in me.vertices]); r["hidden_skin"] = r.get("hidden_skin", 0) + sum(len(p.vertices) - 2 for p in me.polygons if hs[list(p.vertices)].all()); r["under_cap"] = r.get("under_cap", 0) + sum(len(p.vertices) - 2 for p in me.polygons if hc[list(p.vertices)].all())
        if not np.isfinite(co).all(): bad.append(o.name + " has bad coordinates")
        w = np.zeros(n); c = np.zeros(n, int)
        for v in me.vertices:
            for g in v.groups:
                if names[g.group] in new and g.weight > 0: w[v.index] += g.weight; c[v.index] += 1
        if (np.abs(w - 1) > .02).any(): bad.append(f"{o.name}: {(np.abs(w - 1) > .02).sum()} vertices not normalised")
        if c.max() > 4: bad.append(o.name + " more than 4 influences")
        uv = np.empty(len(me.loops) * 2, "f4"); me.uv_layers[0].data.foreach_get("uv", uv); bad += [o.name + " uv outside 0..1"] * bool(uv.min() < -.001 or uv.max() > 1.001)
    for im in bpy.data.images:
        if im.source == "FILE":
            p = bpy.path.abspath(im.filepath)
            if not os.path.exists(p): bad.append("missing map " + im.name)
            elif bin(im.size[0]).count("1") != 1 or bin(im.size[1]).count("1") != 1: bad.append("size of " + im.name)
    r["total"] = sum(r["tris"].values()); r["bad"] = bad; r["left"] = r["total"] - r["hidden_skin"]; r["left_with_headgear"] = r["left"] - r["under_cap"]; R[cid] = r; bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.fbx(filepath=OUT + f"/{cid}_LOD0.fbx", use_selection=True, add_leaf_bones=False, apply_scale_options="FBX_SCALE_UNITS", mesh_smooth_type="FACE", bake_anim=False, object_types={"ARMATURE", "MESH"}, path_mode="ABSOLUTE"); print("[verify]", cid, "PASS" if not bad else "FAIL", r["total"], 'left', r['left'], 'with headgear', r['left_with_headgear'], f"rest {r['rest_mm']:.3f} mm axes {r['turn_deg']:.3f} deg", bad, flush=True)
json.dump(R, open(K.CACHE + "/verify.json", "w"), indent=1)
