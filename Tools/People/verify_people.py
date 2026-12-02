"""
Build check for the people bodies, on the exported files (what UE will import):

    python3 Tools/People/run_blender.py Tools/People/verify_people.py -- [--only id,id]

For every character in cast.json and every LOD:
  - glb: one skin with 53 joints, every mesh primitive has JOINTS_0 / WEIGHTS_0, every mesh node skinned
  - fbx: an armature with the 53 bones of SK_People_Ref, the mesh deformed by it with every vertex
    weighted, and every bone's parent-space bind rotation within 0.5 deg of SK_People_Ref's
    (UE plays clip rotations unchanged on a shared USkeleton, so a different bind frame bends the body)
Writes Data/People/verify_people.json; exits 1 on any failure. Reads only our own exports.
"""
import json
import math
import os
import struct
import sys

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PEOPLE = os.path.join(ROOT, "Data", "People")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = []
if "--only" in argv:
    ONLY = [s for s in argv[argv.index("--only") + 1].split(",") if s]
TOL = 0.5


def local_rest(b):
    return (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy()


def imp_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def clear(objs):
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)


def glb_report(path):
    with open(path, "rb") as f:
        f.read(12)
        ln, _ = struct.unpack("<II", f.read(8))
        js = json.loads(f.read(ln))
    prims = [p for m in js.get("meshes", []) for p in m["primitives"]]
    return {"joints": [len(s["joints"]) for s in js.get("skins", [])], "primitives": len(prims),
            "skinned_primitives": sum(1 for p in prims if "JOINTS_0" in p["attributes"] and "WEIGHTS_0" in p["attributes"]),
            "mesh_nodes_skinned": all("skin" in n for n in js.get("nodes", []) if "mesh" in n)}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ref_objs = imp_fbx(os.path.join(PEOPLE, "Anims", "SK_People_Ref.fbx"))
    ref_arm = [o for o in ref_objs if o.type == "ARMATURE"][0]
    REF = {b.name: local_rest(b).to_quaternion() for b in ref_arm.data.bones}
    clear(ref_objs)
    cast = json.load(open(os.path.join(ROOT, "Tools", "People", "cast.json")))["cast"]
    report, ok = {}, True
    for c in cast:
        cid = c["id"]
        if ONLY and cid not in ONLY:
            continue
        rec = {}
        for li in range(3):
            r = {}
            glb = os.path.join(PEOPLE, f"{cid}_LOD{li}.glb")
            if os.path.exists(glb):
                g = glb_report(glb)
                r["glb"] = g
                r["glb_ok"] = g["joints"] == [len(REF)] and g["skinned_primitives"] == g["primitives"] and g["mesh_nodes_skinned"]
            fbx = os.path.join(PEOPLE, f"{cid}_LOD{li}.fbx")
            if os.path.exists(fbx):
                objs = imp_fbx(fbx)
                arm = [o for o in objs if o.type == "ARMATURE"][0]
                meshes = [o for o in objs if o.type == "MESH"]
                bones = {b.name for b in arm.data.bones}
                dev = {}
                for b in arm.data.bones:
                    if b.name in REF:
                        a = math.degrees(REF[b.name].rotation_difference(local_rest(b).to_quaternion()).angle)
                        dev[b.name] = min(a, 360 - a)
                worst = max(dev, key=dev.get) if dev else None
                unweighted = 0
                skinned = True
                for m in meshes:
                    mods = [md for md in m.modifiers if md.type == "ARMATURE" and md.object == arm]
                    skinned &= bool(mods)
                    gi = {g.index for g in m.vertex_groups if g.name in bones}
                    unweighted += sum(1 for v in m.data.vertices if not any(g.group in gi and g.weight > 0 for g in v.groups))
                r["fbx"] = {"bones": len(bones), "same_bones": bones == set(REF), "skinned": skinned,
                            "unweighted_verts": unweighted, "bind_max_deg": round(dev[worst], 3) if worst else None,
                            "bind_worst_bone": worst}
                r["fbx_ok"] = bones == set(REF) and skinned and unweighted == 0 and (dev[worst] if worst else 0) < TOL
                clear(objs)
            ok &= r.get("glb_ok", True) and r.get("fbx_ok", True)
            rec[f"LOD{li}"] = r
            print(f"[verify] {cid} LOD{li}: glb {r.get('glb_ok')} {r.get('glb', {}).get('joints')} | fbx {r.get('fbx_ok')} "
                  f"{r.get('fbx', {}).get('bind_max_deg')} deg ({r.get('fbx', {}).get('bind_worst_bone')}), "
                  f"unweighted {r.get('fbx', {}).get('unweighted_verts')}", flush=True)
        report[cid] = rec
    json.dump({"ok": ok, "tolerance_deg": TOL, "people": report}, open(os.path.join(PEOPLE, "verify_people.json"), "w"), indent=1)
    print("[verify] ALL OK" if ok else "[verify] FAILURES", flush=True)
    sys.exit(0 if ok else 1)


main()
