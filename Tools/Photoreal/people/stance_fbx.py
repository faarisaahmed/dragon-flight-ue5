"""The clips of stance.py as FBX, written and read back with the code that made the game's own (Tools/People/retarget.py, only read).

  bl.py --cpu Tools/Photoreal/people/stance_fbx.py      People/Anims/stance.npz -> Data/Photoreal/People/Anims/A_<clip>.fbx"""
import os
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); OUT = os.environ.get("PR_ANIMS") or os.path.join(ROOT, "Data", "Photoreal", "People", "Anims")
os.environ["RT_NOMAIN"] = "1"; sys.argv = sys.argv[:1]; sys.path[:0] = [os.path.join(ROOT, "Tools", "People")]; sys.dont_write_bytecode = True
import retarget as R  # noqa: E402
sys.path[:0] = [os.path.join(ROOT, "Tools", "Photoreal", "outfits")]
import body as BD  # noqa: E402

z = np.load(os.path.join(OUT, "stance.npz")); names = [str(b) for b in z["bones"]]; arm = R.get_ref(); ok = True
if arm.animation_data and arm.animation_data.action:
    arm.animation_data.action = None
R_ = BD.raw()
SRC = {"warm_hands": "idle_b"}          # a new clip has no file of the game beside it: length and bones are compared with those of the clip it was made from


def back(f):
    """local matrices per frame and bone, as crit_render.clip_samples reads them"""
    before = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=f); new = [o for o in bpy.data.objects if o not in before]; a = next(o for o in new if o.type == "ARMATURE"); r = a.animation_data.action.frame_range; i0, i1 = int(round(r[0])), int(round(r[1])); M = np.tile(np.eye(4), (i1 - i0 + 1, len(names), 1, 1)); nb = len(a.data.bones)
    rest = {b.name: (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy() for b in a.data.bones}
    for i in range(i0, i1 + 1):
        bpy.context.scene.frame_set(i); bpy.context.view_layer.update()
        for pb in a.pose.bones:
            m = np.array(rest[pb.name] @ pb.matrix_basis); m[:3, :3] /= np.linalg.norm(m[:3, :3], axis=0); M[i - i0, names.index(pb.name)] = m
    for o in new:
        bpy.data.objects.remove(o)
    return M, nb


for k in [q for q in z.files if q not in ("bones", "ref_pelvis")]:
    A = z[k].astype(float); L = np.zeros((len(A), R.NB, 4, 4))
    for b, n in enumerate(R.BN):
        q = arm.data.bones[n]; rel = np.array(q.parent.matrix_local.inverted() @ q.matrix_local) if q.parent else np.array(q.matrix_local); L[:, b] = np.linalg.inv(rel) @ A[:, names.index(n)]          # the rest pose of the rig itself: its pelvis stands 11 cm lower than in rig_spec.json
    act = R.build_action(arm, "A_" + k, L); f = os.path.join(OUT, f"A_{k}.fbx"); R.export_fbx(arm, f)
    Q, nb = back(f); d = Q[:, :, :3, 3] - A[:, :, :3, 3] if len(Q) == len(A) else np.ones((1, 1, 3)); e = np.abs(Q[:, :, :3, :3] - A[:, :, :3, :3]).max() if len(Q) == len(A) else 9.0; pv = names.index("pelvis"); g = os.path.join(ROOT, "Data", "People", "Anims", f"A_{SRC.get(k, k)}.fbx"); G, ng = back(g); dg = G[:, pv, :3, 3] - R_[SRC.get(k, k)][:, pv, :3, 3] if SRC.get(k, k) in R_ else np.zeros((len(G), 3))          # walk_f_m is not among the cached clips
    off = d[:, pv] - dg[0]; good = nb == ng == R.NB and len(Q) == len(G) == len(A) and e < 2e-3 and np.abs(off).max() < 1e-3; ok &= good
    print(f"[stance] A_{k}.fbx {nb} bones (the game's {ng}), {len(Q)} frames (the game's {len(G)}), read back: turn off by {e:.5f}; pelvis against stance.npz {np.round(d[0, pv] * 1000, 2)} to {np.round(d[-1, pv] * 1000, 2)} mm, the game's file against its own numbers {np.round(dg[0] * 1000, 2)} to {np.round(dg[-1] * 1000, 2)} mm {'ok' if good else 'WRONG'}", flush=True)
    b = open(f, "rb").read()
    for q in {(d_ + "/").encode() for d_ in (ROOT, os.path.realpath(ROOT))}:          # the exporter writes the name of the open file into the header: same length, no folder of this machine
        b = b.replace(q, b"./" * (len(q) // 2) + b"/" * (len(q) % 2))
    assert b"/Users/" not in b; open(f, "wb").write(b)
print("STANCE-DONE", ok, flush=True)
