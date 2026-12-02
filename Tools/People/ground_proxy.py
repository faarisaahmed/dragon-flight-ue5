"""
Ground-contact proxy for the knock-down clips: the skinned surface of the bodies that can be knocked
down (the Tíund), so Tools/People/retarget.py can keep the lying, rolling and getting-up body ON the
ground (no float, no sink) the way UE 5.8 will deform it, without Blender in the solve.

    python3 Tools/People/run_blender.py Tools/People/ground_proxy.py -- [--bodies a,b] [--every 1]

Writes Data/People/ground_proxy.npz. Per body: every LOD0 vertex in armature space at rest, its four
strongest bone weights (bone indices in rig_spec bone_order), the body's rest bone matrices
(armature space, Blender bone.matrix_local) and its pelvis ratio against the reference skeleton (UE
plays the pelvis translation AnimationScaled; crit_render.py pose_body does the same).
Only our own exports are read (Data/People/*_LOD0.fbx / .glb).
"""
import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PEOPLE = os.path.join(ROOT, "Data", "People")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
opts = {argv[i].lstrip("-"): argv[i + 1] for i in range(0, len(argv) - 1, 2)}
TIUND = ["tiund_lagleader", "tiund_netthrower", "tiund_thrownetter", "tiund_hornman", "tiund_smokeman", "tiund_watch"]
BODIES = opts["bodies"].split(",") if "bodies" in opts else TIUND
EVERY = int(opts.get("every", "1"))

# crit_render's loaders (the same UE-faithful body setup the review renders use)
_src = open(os.path.join(HERE, "crit_render.py")).read()
_src = _src[:_src.rstrip().rfind("\nmain()")]
CR = {"__file__": os.path.join(HERE, "crit_render.py"), "__name__": "crlib"}
exec(compile(_src, "crit_render.py", "exec"), CR)

SPEC = json.load(open(os.path.join(PEOPLE, "rig_spec.json")))
BN = SPEC["bone_order"]
BI = {n: i for i, n in enumerate(BN)}


def extract(cid):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    CR["_REF"].clear()
    b = CR["load_body"](cid, 0)
    arm = b["arm"]
    ref = CR["ref_rest"]()
    pel_k = b["rest"]["pelvis"].translation.length / max(1e-6, ref["pelvis"].translation.length)
    rest = np.zeros((len(BN), 4, 4))
    for n in BN:
        rest[BI[n]] = np.array(arm.data.bones[n].matrix_local)
    Aw_inv = np.linalg.inv(np.array(arm.matrix_world))
    V, W, J = [], [], []
    for o in b["meshes"]:
        me = o.data
        M = Aw_inv @ np.array(o.matrix_world)
        names = {g.index: g.name for g in o.vertex_groups}
        for k, v in enumerate(me.vertices):
            if k % EVERY:
                continue
            ws = sorted(((g.weight, BI[names[g.group]]) for g in v.groups if names.get(g.group) in BI and g.weight > 1e-4),
                        reverse=True)[:4]
            if not ws:
                continue
            s = sum(w for w, _ in ws)
            ww = [w / s for w, _ in ws] + [0.0] * (4 - len(ws))
            jj = [j for _, j in ws] + [0] * (4 - len(ws))
            p = M @ np.array([*v.co, 1.0])
            V.append(p[:3])
            W.append(ww)
            J.append(jj)
    print(f"[ground_proxy] {cid}: {len(V)} vertices, pelvis ratio {pel_k:.4f}", flush=True)
    return (np.array(V, np.float32), np.array(W, np.float32), np.array(J, np.int16), rest.astype(np.float64), pel_k)


def main():
    out = {}
    for cid in BODIES:
        V, W, J, R, k = extract(cid)
        out[cid + "__v"], out[cid + "__w"], out[cid + "__j"], out[cid + "__rest"] = V, W, J, R
        out[cid + "__pelk"] = np.array([k])
    out["bodies"] = np.array(BODIES)
    path = os.path.join(PEOPLE, "ground_proxy.npz")
    np.savez_compressed(path, **out)
    print("[ground_proxy] wrote", path, os.path.getsize(path) // 1024, "KB", flush=True)


main()
