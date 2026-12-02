"""
Per-step ground speed of every locomotion loop, measured on the reference skeleton the way UE plays it
(root motion stripped): for each plant in the clip's step cycle, the planted foot's mean backward speed
relative to the root over the middle half of its stance. That is the speed the body really travels on
that step. The clips' root motion is linear (one speed for the whole loop), but a capture's strides are
not all equal (the 2-cycle jog: about 2.3 and 3.4 m/s), so matching the play rate to the loop's average
speed leaves the stance foot sliding by the difference; matching it per step does not
(IMPL_People2 §5.2, DragonPeopleLogic::StepSpeed).

    python3 Tools/People/run_blender.py Tools/People/measure_steps.py

Writes Data/People/people_steps.json {clip: {"step_speed_mps": [...per cycle plant...], "stance_s": [...],
"loop_speed_mps": x}}; make_people_runtime.py merges it into people_runtime.json.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_src = open(os.path.join(HERE, "crit_render.py")).read()
_src = _src[: _src.rstrip().rfind("\nmain()")]
CR = {"__file__": os.path.join(HERE, "crit_render.py"), "__name__": "crit_render_lib"}
exec(compile(_src, "crit_render.py", "exec"), CR)

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PEOPLE = os.path.join(ROOT, "Data", "People")


def fk_ref(arm, locs):
    """Pose the reference armature with clip locals (rotation as is, Root translation zeroed in XY)."""
    rb = {b.name: CR["local_rest"](b) for b in arm.data.bones}
    for pb in arm.pose.bones:
        L = locs.get(pb.name)
        if L is None:
            continue
        loc, rot, _ = L.decompose()
        if pb.name == "Root":
            t = Vector((0.0, 0.0, loc.z))
        elif pb.name == "pelvis":
            t = loc
        else:
            t = rb[pb.name].translation
        pb.matrix_basis = rb[pb.name].inverted() @ Matrix.LocRotScale(t, rot, None)
    bpy.context.view_layer.update()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lib = json.load(open(os.path.join(PEOPLE, "people_runtime.json")))
    objs = CR["imp_fbx"](os.path.join(PEOPLE, "Anims", "SK_People_Ref.fbx"))
    arm = [o for o in objs if o.type == "ARMATURE"][0]
    if arm.animation_data:
        arm.animation_data.action = None
    out = {}
    for name, c in lib["clips"].items():
        if not c.get("cycle"):
            continue
        clip = CR["clip_samples"](name)
        fps = c["fps"]
        n = c["frames"] - 1
        T = c["seconds"]
        # foot positions (heel = foot bone head, ball, toe tip) per frame, root-relative
        P = {"l": [], "r": []}
        for f in range(n + 1):
            locs = CR["clip_local"](clip, f / fps)
            fk_ref(arm, locs)
            for s in ("l", "r"):
                pb = arm.pose.bones["foot_" + s]
                bb = arm.pose.bones["ball_" + s]
                P[s].append((pb.head.copy(), bb.head.copy(), bb.tail.copy()))
        speeds, stances = [], []
        for t_plant, side in c["cycle"]:
            sd = side.lower()
            f0 = int(round(t_plant * fps)) % n
            # the stance that starts at this plant (contacts, wrap-joined)
            span = None
            for a, b in c["contacts"][sd]:
                fa, fb = int(round(a * fps)), int(round(b * fps))
                if fa == f0 or (f0 == 0 and fb >= n):
                    span = (fa, fb)
                    break
            if span is None:
                speeds.append(None)
                stances.append(None)
                continue
            fa, fb = span
            if fb < fa or (fa == 0 and fb >= n):
                fb = fa + 1
            # the stance length, wrap-joined (a span ending at n continues from 0)
            length = fb - fa
            if fb >= n:
                nxt = next(((int(round(x * fps)), int(round(y * fps))) for x, y in c["contacts"][sd] if int(round(x * fps)) == 0), None)
                if nxt:
                    length += nxt[1]
            q0 = fa + max(1, length // 4)
            q1 = fa + max(2, length - length // 4)
            vs = []
            for f in range(q0, q1):
                i0, i1 = f % n, (f + 1) % n
                # the part actually on the ground (the lowest of heel, ball and toe tip: in root space every
                # part moves, so "the stillest" would pick a heel lifting in the roll) moves back at the
                # body's speed
                k = min(range(3), key=lambda j: P[sd][i0][j].z + P[sd][i1][j].z)
                vs.append((P[sd][i1][k] - P[sd][i0][k]).y * fps)
            v = sum(vs) / max(1, len(vs))        # +Y = backward relative to the root (the figure faces -Y)
            speeds.append(round(v, 4))
            stances.append(round(length / fps, 4))
        out[name] = {"step_speed_mps": speeds, "stance_s": stances, "loop_speed_mps": c["speed_mps"]}
        print("STEPS", name, c["speed_mps"], speeds)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    # Per body: each locomotion clip's real ground speed when UE plays it on that body (Root "Animation",
    # pelvis "AnimationScaled", the rest "Skeleton": crit_render.pose_body), root motion stripped. The
    # leg_ratio scale is close but not exact (the women's stride is ~5 % shorter than it predicts).
    cast = json.load(open(os.path.join(PEOPLE, "cast_built.json")))
    bodies = {}
    for bid in cast:
        b = CR["load_body"](bid, 0)
        arm_b = b["arm"]
        sp = {}
        for name, c in lib["clips"].items():
            if not c.get("cycle"):
                continue
            clip = CR["clip_samples"](name)
            fps = c["fps"]
            n = c["frames"] - 1
            P = {"l": [], "r": []}
            for f in range(n + 1):
                locs = CR["clip_local"](clip, f / fps)
                loc, rot, _ = locs["Root"].decompose()
                locs["Root"] = Matrix.LocRotScale(Vector((0.0, 0.0, loc.z)), rot, None)
                CR["pose_body"](b, locs, None, "ue", Matrix())
                bpy.context.view_layer.update()
                for sd in ("l", "r"):
                    P[sd].append((arm_b.pose.bones["foot_" + sd].head.copy(), arm_b.pose.bones["ball_" + sd].head.copy(),
                                  arm_b.pose.bones["ball_" + sd].tail.copy()))
            vs = []
            for sd in ("l", "r"):
                for a, bb in c["contacts"][sd]:
                    fa, fb = int(round(a * fps)), int(round(bb * fps))
                    L_ = fb - fa
                    if L_ < 4:
                        continue
                    for f in range(fa + L_ // 4, fb - L_ // 4):
                        i0, i1 = f % n, (f + 1) % n
                        k = min(range(3), key=lambda j: P[sd][i0][j].z + P[sd][i1][j].z)
                        vs.append((P[sd][i1][k] - P[sd][i0][k]).y * fps)
            vs.sort()
            sp[name] = round(vs[len(vs) // 2], 4) if vs else None
        bodies[bid] = sp
        print("BODY", bid, {k: v for k, v in sp.items() if k in ("walk", "walk_f", "run", "jog", "run_f")})
        for o in [arm_b] + list(b["meshes"]):
            bpy.data.objects.remove(o, do_unlink=True)
    with open(os.path.join(PEOPLE, "people_steps.json"), "w") as f:
        json.dump({"clips": out, "body_clip_speed_mps": bodies}, f, indent=1)
    print("wrote people_steps.json", len(out))


main()
