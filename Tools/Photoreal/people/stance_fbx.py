"""The clips of stance.py as FBX, written and read back with the code that made the game's own (Tools/People/retarget.py, only read).

  bl.py --cpu Tools/Photoreal/people/stance_fbx.py      People/Anims/stance.npz -> Data/Photoreal/People/Anims/A_<clip>.fbx"""
import os
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "Anims")
os.environ["RT_NOMAIN"] = "1"; sys.argv = sys.argv[:1]; sys.path[:0] = [os.path.join(ROOT, "Tools", "People")]; sys.dont_write_bytecode = True
import retarget as R  # noqa: E402

z = np.load(os.path.join(OUT, "stance.npz")); names = [str(b) for b in z["bones"]]; arm = R.get_ref(); Bi = np.linalg.inv(R.BREST); ok = True
if arm.animation_data and arm.animation_data.action:
    arm.animation_data.action = None
for k in [q for q in z.files if q not in ("bones", "ref_pelvis")]:
    A = z[k].astype(float); L = np.zeros((len(A), R.NB, 4, 4))
    for b, n in enumerate(R.BN):
        p = R.PAR[b]; rel = Bi[p] @ R.BREST[b] if p >= 0 else R.BREST[b]; L[:, b] = np.linalg.inv(rel) @ A[:, names.index(n)]
    act = R.build_action(arm, "A_" + k, L); f = os.path.join(OUT, f"A_{k}.fbx"); R.export_fbx(arm, f)
    before = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=f); new = [o for o in bpy.data.objects if o not in before]; a = next(o for o in new if o.type == "ARMATURE"); r = a.animation_data.action.frame_range; e = d = 0.0
    for i in range(0, len(A), 7):
        bpy.context.scene.frame_set(int(round(r[0])) + i); bpy.context.view_layer.update()
        for pb in a.pose.bones:
            m = np.array((pb.parent.matrix.inverted() @ pb.matrix) if pb.parent else pb.matrix); t = A[i, names.index(pb.name)]; m[:3, :3] /= np.linalg.norm(m[:3, :3], axis=0); e = max(e, np.abs(m[:3, :3] - t[:3, :3]).max()); d = max(d, np.linalg.norm(m[:3, 3] - t[:3, 3]) if pb.name == "pelvis" else 0)
    good = len(a.data.bones) == R.NB and int(round(r[1] - r[0])) + 1 == len(A) and e < 2e-3 and d < 1e-3; ok &= good
    print(f"[stance] A_{k}.fbx {len(a.data.bones)} bones, {int(round(r[1]-r[0]))+1} frames (wanted {len(A)}), read back: turn off by {e:.5f}, pelvis {d*1000:.2f} mm {'ok' if good else 'WRONG'}", flush=True)
    for o in new:
        bpy.data.objects.remove(o)
    b = open(f, "rb").read(); q = (os.path.realpath(ROOT) + "/").encode(); assert q not in b, "a path of this machine in the file"
print("STANCE-DONE", ok, flush=True)
