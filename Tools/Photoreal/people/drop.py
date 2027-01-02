"""Round five, step 1 (Blender, cpu): real folds. The main garment of a finished person is put into the standing pose, given more stuff than the body needs (the cloth grows),
and let fall: it bags over the belt, breaks at elbow, armpit and cuff, and hangs in flutes, as wool does that is cut wide and tied in.

  bl.py --cpu Tools/Photoreal/people/drop.py -- <id>[,<id>]        <id>_base.npz (the person before this step, see wool.py) -> <id>_drop.npz (fine sheet: faces, place in the rest pose)
wool.py lays it into the game meshes and maps."""
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402
import wool as W  # noqa: E402
from body import Body, lbs, unlbs  # noqa: E402


def mesh(name, x, F):
    me = bpy.data.meshes.new(name); me.from_pydata(x.tolist(), [], F.tolist()); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o


def drop(cid, p, tag=""):
    bpy.ops.wm.read_factory_settings(use_empty=True); t0 = time.time(); B = Body(cid); P = W.base(cid); G = W.sheet(P, p["main"]); x, F, Wt = G["x"], G["F"], G["W"]
    S = B.skinmats(B.clip_loc(*p["pose"])); y = lbs(S, Wt, x); y = W.bridged(B, y, Wt, p["hang"], F) if p.get("hang") else y; bx = lbs(S, B.W, W.eased(B, B.co + W.girth(B, cid, B.co, B.W), B.tri, B.W, p)); y, k = W.outside(y, F, bx, B.tri, 0.005); print(f"[drop] {cid} {k} points were in the body at the start", flush=True); bd = mesh("body", bx, B.tri)
    m = bd.modifiers.new("c", "COLLISION"); bd.collision.thickness_outer = 0.003; bd.collision.thickness_inner = 0.01; bd.collision.cloth_friction = 12; bd.collision.damping = 0.5
    g = mesh("floor", np.array([[-2, -2, 0], [2, -2, 0], [2, 2, 0], [-2, 2, 0.0]]), np.array([[0, 1, 2], [0, 2, 3]])); g.modifiers.new("c", "COLLISION")
    o = mesh("cloth", y, F); pin, grow, low = W.hold(B, P, G, y, p)
    for n, w in (("pin", pin), ("grow", grow / max(grow.max(), 1e-6))):
        v = o.vertex_groups.new(name=n); q = np.round(w, 2)
        for k in np.unique(q):
            v.add(np.nonzero(q == k)[0].tolist(), float(k), "REPLACE")
    m = o.modifiers.new("cl", "CLOTH"); s = m.settings; c = m.collision_settings; n = p.get("frames", 60)
    s.quality = 10; s.mass = p.get("mass", 0.3); s.air_damping = 2.0; s.tension_stiffness = s.compression_stiffness = 25; s.shear_stiffness = 8; s.bending_model = "ANGULAR"; s.bending_stiffness = p.get("bend", 1.5); s.tension_damping = s.compression_damping = 8; s.bending_damping = 0.6
    s.vertex_group_mass = "pin"; s.pin_stiffness = 1.0; s.vertex_group_shrink = "grow"; s.shrink_min = 0.0; s.shrink_max = -float(grow.max())
    c.use_collision = True; c.collision_quality = 4; c.distance_min = 0.003; c.use_self_collision = True; c.self_distance_min = 0.003; c.self_friction = 8
    m.point_cache.frame_start, m.point_cache.frame_end = 1, n; sc = bpy.context.scene; sc.frame_start, sc.frame_end = 1, n
    for f in range(1, n + 1):
        sc.frame_set(f)
        if f % 15 == 0:
            e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data; z = np.zeros(len(x) * 3, "f4"); e.vertices.foreach_get("co", z); z = z.reshape(-1, 3); print(f"[drop] {cid} frame {f}: moved median {np.median(np.linalg.norm(z - y, axis=1))*1000:.1f} mm, 95% {np.percentile(np.linalg.norm(z - y, axis=1), 95)*1000:.1f} mm, worst {np.linalg.norm(z - y, axis=1).max()*1000:.0f}, {time.time()-t0:.0f} s", flush=True)
    assert np.isfinite(z).all(); np.savez_compressed(os.path.join(C.CACHE, cid + f"_drop{tag}.npz"), low=low.astype("f4"), F=F.astype("i4"), x=unlbs(S, Wt, z.astype(float)).astype("f4"), x0=x.astype("f4"), pin=pin.astype("f4"))


if __name__ == "__main__":
    for c in sys.argv[sys.argv.index("--") + 1].split(","):
        for tag, more in eval(os.environ.get("SWEEP", "{'': {}}")).items():           # SWEEP="{'_a': dict(bend=1), ..}": several tries, each in a file of its own
            drop(C.full(c), dict(W.WHO[C.full(c)], **more), tag)
    print("DROP-DONE", flush=True)
