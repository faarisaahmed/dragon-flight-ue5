"""
Review renders for the people pipeline (bodies x clips), played the way UE 5.8 will play them.

    python3 Tools/People/run_blender.py Tools/People/crit_render.py -- --job <job.json> --out <dir>

UE plays a UAnimSequence on any mesh of the shared USkeleton by writing the clip's parent-space
bone ROTATIONS as they are (rotations are never retargeted) and choosing translations per bone by
the skeleton's retarget mode. This script reproduces that instead of Blender's rest-relative action
playback (which would hide bind-pose differences between bodies):
    rotation       : clip bone local (parent-space) rotation, unchanged
    Root           : "Animation"        clip translation, unscaled (root motion)
    pelvis         : "AnimationScaled"  clip translation x |body pelvis rest| / |ref pelvis rest|
    other bones    : "Skeleton"         the body's own rest translation
Pass "mode": "blender" on a person to get rest-relative playback instead (for comparison).

The job file lists shots; each shot renders frames to PNG and records per-frame foot positions.
Light presets: day, dusk, overcast. Untrusted data is never read here (only our own exports).

Per person (crit round 2): "rate" (play rate) and "rms" (root-motion scale) - what the integration
does per body (anims.json body_scale: natural_play_rate / root_motion_scale); "props": false hides
the clip's props. Props (anims.json clips[*].props tracks, root space) are drawn as simple stand-ins
for the hunt kit (pole, hand-net, throw-net, horn, stick, creel, rope).
"""
import json
import math
import os
import sys

import bpy
import mathutils
from mathutils import Matrix, Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PEOPLE = os.path.join(ROOT, "Data", "People")


def argv():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {}
    for i in range(0, len(a) - 1, 2):
        out[a[i].lstrip("-")] = a[i + 1]
    return out


def local_rest(b):
    return (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy()


def imp_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def imp_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


# ---------------------------------------------------------------- clips
_CLIPS = {}


_REF = {}


def ref_rest():
    """Parent-space rest of the reference skeleton (SK_People_Ref): the USkeleton's ref pose.
    (A clip FBX has no bind pose, so Blender's rest on an imported clip is just its export-frame
    pose and must not be used for retarget ratios.)"""
    if not _REF:
        objs = imp_fbx(os.path.join(PEOPLE, "Anims", "SK_People_Ref.fbx"))
        arm = [o for o in objs if o.type == "ARMATURE"][0]
        _REF.update({b.name: local_rest(b) for b in arm.data.bones})
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    return _REF


def clip_samples(name):
    """Per clip frame: {bone: local 4x4} plus the ref rest locals. Cached."""
    if name in _CLIPS:
        return _CLIPS[name]
    objs = imp_fbx(os.path.join(PEOPLE, "Anims", "A_%s.fbx" % name))
    arm = [o for o in objs if o.type == "ARMATURE"][0]
    act = arm.animation_data.action
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    rest = {b.name: local_rest(b) for b in arm.data.bones}
    scn = bpy.context.scene
    frames = []
    for f in range(f0, f1 + 1):
        scn.frame_set(f)
        bpy.context.view_layer.update()
        frames.append({pb.name: rest[pb.name] @ pb.matrix_basis for pb in arm.pose.bones})
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    meta = json.load(open(os.path.join(PEOPLE, "anims.json")))["clips"][name]
    _CLIPS[name] = dict(frames=frames, rest=rest, loop=meta["loop"], fps=meta.get("fps", 30), meta=meta)
    return _CLIPS[name]


def mlerp(a, b, t):
    la, ra, _ = a.decompose()
    lb, rb, _ = b.decompose()
    return Matrix.LocRotScale(la.lerp(lb, t), ra.slerp(rb, t), None)


def clip_local(clip, t_s):
    """Bone locals at time t (s). Loops repeat with accumulated root travel; one-shots clamp."""
    fr = clip["frames"]
    n = len(fr) - 1  # loops: frame n == frame 0
    x = t_s * clip["fps"]
    cyc = 0
    if clip["loop"] and n > 0:
        cyc = math.floor(x / n)
        x -= cyc * n
    else:
        x = min(max(x, 0.0), n)
    i = int(math.floor(x))
    j = min(i + 1, n)
    a = x - i
    out = {k: mlerp(fr[i][k], fr[j][k], a) for k in fr[i]}
    if cyc:
        d = fr[n]["Root"].translation - fr[0]["Root"].translation
        r = out["Root"].copy()
        r.translation = r.translation + d * cyc
        out["Root"] = r
    return out


# ---------------------------------------------------------------- bodies
def load_body(cid, lod=0):
    glb = imp_glb(os.path.join(PEOPLE, "%s_LOD%d.glb" % (cid, lod)))
    mats = {}
    for o in glb:
        if o.type == "MESH":
            for m in o.data.materials:
                if m:
                    mats[m.name.split(".")[0]] = m
    fbx = imp_fbx(os.path.join(PEOPLE, "%s_LOD0.fbx" % cid)) if lod == 0 else None
    if fbx is None:  # LOD1/2 have no FBX: use the glb armature as is
        arm = [o for o in glb if o.type == "ARMATURE"][0]
        meshes = [o for o in glb if o.type == "MESH" and o.parent == arm]
        for o in glb:
            if o not in meshes and o is not arm:
                bpy.data.objects.remove(o, do_unlink=True)
    else:
        for o in glb:
            bpy.data.objects.remove(o, do_unlink=True)
        arm = [o for o in fbx if o.type == "ARMATURE"][0]
        meshes = [o for o in fbx if o.type == "MESH"]
        for o in meshes:
            for i, m in enumerate(o.data.materials):
                key = m.name.split(".")[0] if m else None
                if key in mats:
                    o.data.materials[i] = mats[key]
    if arm.animation_data:
        arm.animation_data.action = None
    rest = {b.name: local_rest(b) for b in arm.data.bones}
    return dict(id=cid, arm=arm, meshes=meshes, rest=rest)


def pose_body(body, locs, clip_rest, mode="ue", place=Matrix()):
    arm = body["arm"]
    arm.matrix_world = place
    rb = body["rest"]
    pel_k = rb["pelvis"].translation.length / max(1e-6, ref_rest()["pelvis"].translation.length)
    for pb in arm.pose.bones:
        n = pb.name
        if n not in locs:
            continue
        L = locs[n]
        if mode == "blender":
            pb.matrix_basis = ref_rest()[n].inverted() @ L
            continue
        loc, rot, _ = L.decompose()
        if n == "Root":
            t = loc
        elif n == "pelvis":
            t = loc * pel_k
        else:
            t = rb[n].translation
        pb.matrix_basis = rb[n].inverted() @ Matrix.LocRotScale(t, rot, None)


# ---------------------------------------------------------------- scene
def setup_world(preset, res, engine="EEVEE"):
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE_NEXT" if engine == "EEVEE" else "BLENDER_WORKBENCH"
    if engine == "EEVEE":
        try:
            scn.eevee.taa_render_samples = 24
            scn.eevee.use_shadows = True
        except Exception:
            pass
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.resolution_percentage = 100
    scn.render.film_transparent = False
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Medium High Contrast"
    w = bpy.data.worlds.new("w")
    scn.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    elev, azim, sun_e, sky_s, col, dust = {
        "day": (38, 140, 4.5, 0.35, (1.0, 0.97, 0.92), 1.0),
        "dusk": (3.0, 255, 2.2, 0.35, (1.0, 0.55, 0.3), 3.0),
        "overcast": (30, 140, 0.4, 0.9, (0.9, 0.93, 1.0), 6.0),
    }[preset]
    sky.sun_elevation = math.radians(elev)
    sky.sun_rotation = math.radians(azim)
    sky.dust_density = dust
    sky.sun_disc = False
    nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = sky_s
    sun_data = bpy.data.lights.new("sun", "SUN")
    sun_data.energy = sun_e
    sun_data.color = col
    sun_data.angle = math.radians(1.5 if preset != "overcast" else 25)
    sun = bpy.data.objects.new("sun", sun_data)
    scn.collection.objects.link(sun)
    sun.rotation_euler = mathutils.Euler((math.radians(90 - elev), 0, math.radians(azim + 90)), "XYZ")
    # ground: muted turf/earth with noise so scale and sliding read
    me = bpy.data.meshes.new("ground")
    s = 600
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("ground", me)
    scn.collection.objects.link(g)
    m = bpy.data.materials.new("turf")
    m.use_nodes = True
    n = m.node_tree.nodes
    bsdf = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    nz = n.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.35
    nz.inputs["Detail"].default_value = 8
    nz2 = n.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 9.0
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.12, 0.06, 1)
    ramp.color_ramp.elements[1].color = (0.24, 0.23, 0.14, 1)
    mix = n.new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    mix.inputs[1].default_value = 0.25
    l = m.node_tree.links
    l.new(tc.outputs["Object"], nz.inputs["Vector"])
    l.new(tc.outputs["Object"], nz2.inputs["Vector"])
    l.new(nz2.outputs["Fac"], mix.inputs[0])
    l.new(nz.outputs["Fac"], mix.inputs[2])
    l.new(mix.outputs[0], ramp.inputs["Fac"])
    l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    me.materials.append(m)
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    return cam


def aim(cam, pos, target, lens=None, hfov_deg=None):
    cam.location = Vector(pos)
    d = Vector(target) - Vector(pos)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if lens:
        cam.data.lens = lens
    if hfov_deg:
        cam.data.sensor_fit = "HORIZONTAL"
        cam.data.angle = math.radians(hfov_deg)
    cam.data.clip_start = 0.05
    cam.data.clip_end = 2000


def bone_world(body, name, tail=False):
    pb = body["arm"].pose.bones[name]
    return body["arm"].matrix_world @ (pb.tail if tail else pb.head)


def render(path):
    bpy.context.view_layer.update()
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def place_matrix(x, y, yaw_deg):
    return Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")


PROP_RGB = {"wood": (0.20, 0.13, 0.07), "net": (0.55, 0.38, 0.12), "horn": (0.70, 0.64, 0.50),
            "rope": (0.45, 0.37, 0.24), "basket": (0.36, 0.26, 0.13)}


def _pmat(name, rgb):
    m = bpy.data.materials.get("prop_" + name)
    if m is None:
        m = bpy.data.materials.new("prop_" + name)
        m.use_nodes = True
        bs = m.node_tree.nodes.get("Principled BSDF")
        bs.inputs["Base Color"].default_value = (*rgb, 1)
        bs.inputs["Roughness"].default_value = 0.8
    return m


def _cyl(parent, p0, p1, r, col, r2=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=d.length)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=r, radius2=r2, depth=d.length)
    ob = bpy.context.active_object
    ob.data.materials.append(_pmat(col, PROP_RGB[col]))
    ob.parent = parent
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    ob.location = (p0 + p1) / 2
    return ob


def _ell(parent, c, sc, col):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=9, radius=1.0)
    ob = bpy.context.active_object
    ob.scale = sc
    ob.location = c
    ob.data.materials.append(_pmat(col, PROP_RGB[col]))
    ob.parent = parent
    return ob


def make_prop(pid, extra):
    em = bpy.data.objects.new("prop_" + pid, None)
    bpy.context.scene.collection.objects.link(em)
    if pid == "fleyg_pole":
        _cyl(em, (-0.75, 0, 0), (2.42, 0, 0), 0.021, "wood")
        for sg in (1, -1):
            a = math.radians(17)
            _cyl(em, (2.38, 0, 0), (2.38 + 0.42 * math.cos(a), 0, sg * 0.42 * math.sin(a)), 0.014, "wood")
        _ell(em, (2.25, 0, 0), (0.32, 0.075, 0.075), "net")
    elif pid == "hand_net":
        _ell(em, (0, 0, 0), (0.13, 0.11, 0.09), "net")
    elif pid == "throw_net":
        _ell(em, (0, 0, 0), (0.24, 0.17, 0.11), "net")
    elif pid == "horn":
        _cyl(em, (-0.13, 0, 0), (0.30, 0, 0.03), 0.012, "horn", r2=0.05)
    elif pid == "stick":
        _cyl(em, (-0.07, 0, 0), (extra.get("len_m", 1.0) + 0.01, 0, 0), 0.016, "wood")
    elif pid == "creel":
        _cyl(em, (0, 0, 0), (0, 0, -0.17), 0.008, "wood")
        _cyl(em, (0, 0, -0.17), (0, 0, -0.47), 0.16, "basket")
    elif pid == "rope":
        _cyl(em, (-0.9, 0, -0.3), (0, 0, 0), 0.012, "rope")
        _cyl(em, (0, 0, 0), (5.0, 0, 0), 0.012, "rope")
    return em


def pose_props(b, clip, name, t_clip, root_local, place):
    """Place this clip's props: world = place @ root frame (position + yaw of the Root bone) @ the
    prop track at the clip time (the track is in root space; scaled with the body)."""
    props = clip["meta"].get("props") or []
    objs = b.setdefault("_props", {})
    live = set()
    rr = ref_rest()["Root"]
    for pr in props:
        key = pr["id"]
        live.add(key)
        if key not in objs:
            objs[key] = make_prop(key, pr)
        tr = pr["track"]
        n = len(tr["pos"]) - 1
        x = t_clip * clip["fps"]
        if clip["loop"] and n > 0:
            x = x - math.floor(x / n) * n
        i = int(round(min(max(x, 0), n)))
        q = tr["quat_wxyz"][i]
        k = b["rest"]["pelvis"].translation.length / max(1e-6, ref_rest()["pelvis"].translation.length)
        M = Matrix.LocRotScale(Vector(tr["pos"][i]) * k, mathutils.Quaternion(q), None)
        loc, rot, _ = root_local.decompose()
        r0 = rr.decompose()[1]
        yaw = (rot @ r0.inverted()).to_euler().z
        R = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, "Z")
        objs[key].matrix_world = place @ R @ M
        objs[key].hide_render = False
        cf = pr.get("cord_from")
        if cf is not None:      # crit round 3: the whirl cord from the hand to the net bundle
            ck = key + "_cord"
            live.add(ck)
            if ck not in objs:
                bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.006, depth=1.0)
                cob = bpy.context.active_object
                cob.data.materials.append(_pmat("rope", PROP_RGB["rope"]))
                objs[ck] = cob
            att = any(a <= i <= b for a, b in pr.get("attached_frames", [[0, n]]))
            a_ = (place @ R @ Matrix.Translation(Vector(cf[i]) * k)).to_translation()
            b_ = (place @ R @ M).to_translation()
            d_ = b_ - a_
            if att and d_.length > 1e-4:
                rot = Vector((0, 0, 1)).rotation_difference(d_.normalized()).to_matrix().to_4x4()
                objs[ck].matrix_world = Matrix.Translation((a_ + b_) / 2) @ rot @ Matrix.Diagonal((1, 1, d_.length, 1))
                objs[ck].hide_render = False
            else:
                objs[ck].hide_render = True
    for key, ob in objs.items():
        if key not in live:
            ob.hide_render = True
            for c in ob.children:
                c.hide_render = True
        else:
            for c in ob.children:
                c.hide_render = False


def run_job(job, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam = setup_world(job.get("light", "day"), tuple(job.get("res", (480, 640))), job.get("engine", "EEVEE"))
    people = []
    for p in job["people"]:
        b = load_body(p["body"], p.get("lod", 0))
        b.update(p)
        people.append(b)
    track = {"frames": []}
    for fi, t in enumerate(job["times"]):
        rec = {"t": t, "people": []}
        for b in people:
            segs = b.get("seq") or [[b["clip"], 0.0, 1e9]]
            # seq: list of [clip, start_s_global, clip_offset_s]; crossfade xf seconds at each switch
            tt = (t + b.get("phase", 0.0)) * b.get("rate", 1.0)
            cur = 0
            for k, s in enumerate(segs):
                if tt >= s[1]:
                    cur = k
            name, st, off = segs[cur][0], segs[cur][1], (segs[cur][2] if len(segs[cur]) > 2 and segs[cur][2] < 1e8 else 0.0)
            clip = clip_samples(name)
            locs = clip_local(clip, tt - st + off)
            # root motion accumulates across segments (the actor carries it), like UE's capsule
            # (translation AND turn: a one-shot's baked yaw turns everything that follows)
            base = Matrix()
            for k in range(cur):
                ck = clip_samples(segs[k][0])
                dur = segs[k + 1][1] - segs[k][1]
                base = base @ clip_local(ck, dur)["Root"] @ clip_local(ck, 0.0)["Root"].inverted()
            if cur:
                locs["Root"] = base @ locs["Root"]
            xf = b.get("xf", 0.0)
            if cur > 0 and xf > 0 and tt - st < xf:
                pn, pst = segs[cur - 1][0], segs[cur - 1][1]
                poff = segs[cur - 1][2] if len(segs[cur - 1]) > 2 else 0.0
                pc = clip_samples(pn)
                pl = clip_local(pc, tt - pst + poff)
                pb_ = Matrix()
                for k in range(cur - 1):
                    ck = clip_samples(segs[k][0])
                    pb_ = pb_ @ clip_local(ck, segs[k + 1][1] - segs[k][1])["Root"] @ clip_local(ck, 0.0)["Root"].inverted()
                pl["Root"] = pb_ @ pl["Root"]
                a = (tt - st) / xf
                a = a * a * (3 - 2 * a)
                locs = {k: mlerp(pl[k], locs[k], a) for k in locs}
            if b.get("rms", 1.0) != 1.0:
                r_ = locs["Root"].copy()
                r_.translation = r_.translation * b["rms"]
                locs["Root"] = r_
            pose_body(b, locs, clip["rest"], b.get("mode", "ue"), place_matrix(*b.get("place", (0, 0, 0))))
            if b.get("props", True):
                pose_props(b, clip, name, tt - st + off, locs["Root"], place_matrix(*b.get("place", (0, 0, 0))))
        bpy.context.view_layer.update()
        for b in people:
            d = {k: list(bone_world(b, k)) for k in ("pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "head")}
            d["toe_l"], d["toe_r"] = list(bone_world(b, "ball_l", True)), list(bone_world(b, "ball_r", True))
            rec["people"].append(d)
        track["frames"].append(rec)
        views = job.get("cam_at", {})
        views = views if isinstance(views, list) else [views]
        for vi, c in enumerate(views):
            if not c:
                continue
            tgt = Vector(c["target"])
            if c.get("follow"):
                fb = people[int(c["follow"]) - 1]
                pw = bone_world(fb, "pelvis")
                tgt = Vector((pw.x, pw.y, tgt.z))
                pos = tgt + Vector(c["offset"])
            else:
                pos = Vector(c["pos"])
            aim(cam, pos, tgt, c.get("lens"), c.get("hfov"))
            if not job.get("no_render"):
                render(os.path.join(out, "%s_v%d_%03d.png" % (job["name"], vi, fi)))
    with open(os.path.join(out, "%s_track.json" % job["name"]), "w") as f:
        json.dump(track, f)


def main():
    a = argv()
    jobs = json.load(open(a["job"]))
    out = a["out"]
    os.makedirs(out, exist_ok=True)
    for job in (jobs if isinstance(jobs, list) else [jobs]):
        if a.get("only") and job["name"] not in a["only"].split(","):
            continue
        _CLIPS.clear()
        _REF.clear()
        run_job(job, out)
        print("JOB DONE", job["name"])


main()
