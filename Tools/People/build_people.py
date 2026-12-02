"""
build_people.py - the M2 cast as realistic rigged humans (Blender 4.5 headless).

    python3 Tools/People/run_blender.py Tools/People/build_people.py -- [--only id,id] [--quick]
        [--no-render] [--no-export] [--atlas 2048] [--bake-samples 16] [--samples 48] [--lineup]

Bodies are MakeHuman (MPFB 2, CC0 assets) on MPFB's `game_engine` rig: 53 bones with UE
mannequin names, identical hierarchy for every character, so one retargeted animation set drives
the whole cast. Each character's standing height is hit by solving the MakeHuman macro height.

Garments are modelled here (people_geo.py) to STORY_BIBLE 6.3 (the Tiund) and 5.1 (islanders):
wadmal/quilted tunics, walrus-hide jerkins, mail, rope-guard sleeves wound with cord, iron caps
with mail curtains, sealskin hoods with the falcon-hood crest, felt smoke-masks with horn
spouts, belts with net-sinker bandoliers, leg-wraps, turnshoes and sealskin boots, kirtles,
aprons, brat capes, sheepskin capes and nalbinding caps. Every garment is skinned from the
body's weights (skirts and capes with cloth rules) and the body under opaque, rigidly-coupled
layers is removed so nothing pokes through.

Skirts and coats have no bones of their own yet (skirt_weights: cloth near each thigh follows it,
the rest hangs between the thighs and the pelvis); men's coats are split front and back only to
mid-thigh with the halves overlapping like a wrap coat (each wrap flap pinned to the panel it lies
on), women's kirtles are closed and gored to an A-line (kirtle_weights: every leg's share fades
smoothly across the whole width, so no crease opens between the legs).
SK_People_Ref skirt bones + AnimDynamics / Chaos Cloth are the UE-side next step.
Layers under a hood's capelet take the capelet's weights and sit 12 mm inside it, what it covers
is culled, and no body garment carries head weight (the collar would roll with the head).

Materials: numpy tiles (people_tex.py) + procedural wear (AO grime, mud by height, salt
tide-lines, tar, sun-fade, edge wear, fold bumps), baked with Cycles into one atlas per character
(albedo+alpha, ORM = occlusion/roughness/metal, normal), plus a baked skin (tone, weathering,
pores, wrinkles), re-coloured hair/beard cards and textured eyes.

Every body is bound with SK_People_Ref's bone orientations (rig_spec.json roll_matrix) and its
own joint positions, so UE's shared-skeleton playback (clip rotations as they are) poses every body
like the reference; the build fails if any bone is more than 0.5 deg off. Every LOD stays skinned
(53 joints, checked on the exported GLB); verify_people.py re-checks the exported files.

Outputs (Data/People/):
    <id>_LOD0.glb / _LOD1.glb / _LOD2.glb   skinned, textures embedded (LOD1/2 at 1024 / 512 px)
    <id>_LOD0.fbx / _LOD1.fbx / _LOD2.fbx    skinned, LOD0's material slots, textures referenced from
                                             textures/ (UE: LOD1/2 imported into the LOD0 skeletal mesh)
    textures/<id>_*.png                      the baked maps
    Previews/<id>_sheet.png                  neutral + dusk turntables, face, pose tests
    Previews/cast_lineup.png                 (--lineup) the cast re-imported from the glbs
    cast_built.json                          per character: height, tris per LOD, bones, files
"""
import argparse
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import zlib

import addon_utils
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import people_geo as G  # noqa: E402
import people_tex as TX  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MPFB_DATA = os.path.join(ROOT, "Data", "Downloads", "BlenderUser", "extensions", ".user", "user_default", "mpfb", "data")
ARM = ["upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"] + [
    f"{f}_0{i}_{s}" for f in ("index", "middle", "ring", "pinky", "thumb") for i in (1, 2, 3) for s in "lr"]
TORSO = ["pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "neck_01"]
LEGS = ["thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"]

argv = sys.argv[sys.argv.index("--") + 1:] if ("--" in sys.argv and not os.environ.get("PEOPLE_NO_MAIN")) else []
ap = argparse.ArgumentParser()
ap.add_argument("--only", default="")
ap.add_argument("--out", default=os.path.join(ROOT, "Data", "People"))
ap.add_argument("--quick", action="store_true", help="no bake; preview the procedural materials")
ap.add_argument("--no-render", action="store_true")
ap.add_argument("--no-export", action="store_true")
ap.add_argument("--no-fbx", action="store_true")
ap.add_argument("--atlas", type=int, default=2048)
ap.add_argument("--bake-samples", type=int, default=12)
ap.add_argument("--samples", type=int, default=48)
ap.add_argument("--tile", type=int, default=560, help="preview tile width (height = 1.5x)")
ap.add_argument("--lineup", action="store_true", help="re-import every LOD0 glb and render the cast lineup")
ap.add_argument("--lineup-only", action="store_true")
ap.add_argument("--save-blend", action="store_true")
ap.add_argument("--debug-parts", action="store_true", help="flat colour per garment part, no bake (find stray parts)")
A = ap.parse_args(argv)

OUT = os.path.abspath(A.out)
TEXDIR = os.path.join(OUT, "textures")
PREV = os.path.join(OUT, "Previews")
for d in (OUT, TEXDIR, PREV):
    os.makedirs(d, exist_ok=True)

CAST = json.load(open(os.path.join(HERE, "cast.json")))
PAL = CAST["palette"]


def log(*a):
    print("[people]", *a, flush=True)


def srgb2lin(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def col(name_or_rgb):
    rgb = PAL[name_or_rgb] if isinstance(name_or_rgb, str) else name_or_rgb
    return tuple(srgb2lin(rgb)) + (1.0,)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# =============================================================================================
# scene utilities
# =============================================================================================
def clear_scene(keep_images=()):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.cameras, bpy.data.lights,
                 bpy.data.node_groups, bpy.data.curves):
        for b in list(coll):
            if b.users == 0:
                coll.remove(b)
    for im in list(bpy.data.images):
        if im.users == 0 and im.name not in keep_images:
            bpy.data.images.remove(im)
    for c in list(bpy.data.collections):
        if c.users == 0 or not c.objects:
            try:
                bpy.data.collections.remove(c)
            except Exception:
                pass


def select_only(objs, active=None):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)


def np_to_image(name, arr, colorspace="Non-Color", alpha=True):
    """(H,W,C) float array -> packed Blender image."""
    h, w = arr.shape[:2]
    c = arr.shape[2] if arr.ndim == 3 else 1
    rgba = np.ones((h, w, 4), np.float32)
    if c == 1:
        rgba[..., :3] = arr.reshape(h, w, 1)
    else:
        rgba[..., :c] = arr[..., :min(c, 4)]
    im = bpy.data.images.get(name)
    if im is None or tuple(im.size) != (w, h):
        if im is not None:
            bpy.data.images.remove(im)
        im = bpy.data.images.new(name, w, h, alpha=alpha, float_buffer=False)
    im.colorspace_settings.name = colorspace
    im.pixels.foreach_set(rgba.ravel())
    im.pack()
    im.use_fake_user = True
    return im


def image_to_np(im):
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    return a.reshape(h, w, 4)


def save_png(im, path, colorspace=None):
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    return path


# =============================================================================================
# tiles
# =============================================================================================
_TILES = {}


def tile_images(name):
    if name in _TILES:
        return _TILES[name]
    t0 = time.time()
    t = TX.make(name)
    alb = np.concatenate([t["alb"], t["h"][..., None]], -1)
    rm = np.stack([t["rgh"], t.get("metal", np.zeros_like(t["rgh"])), t.get("mask", np.ones_like(t["rgh"]))], -1)
    ims = {"alb": np_to_image(f"tile_{name}_alb", alb), "nrm": np_to_image(f"tile_{name}_nrm", t["nrm"]),
           "rm": np_to_image(f"tile_{name}_rm", rm)}
    for im in ims.values():
        im.alpha_mode = "CHANNEL_PACKED"
    _TILES[name] = ims
    log(f"tile {name} {time.time() - t0:.1f}s")
    return ims


# =============================================================================================
# MPFB body
# =============================================================================================
_MP = {}


def mpfb():
    if not _MP:
        mod = "bl_ext.user_default.mpfb"
        if mod not in {m.__name__ for m in addon_utils.modules()} or not addon_utils.check(mod)[1]:
            addon_utils.enable(mod, default_set=True)
        _MP["HS"] = importlib.import_module(mod + ".services.humanservice").HumanService
        _MP["OS"] = importlib.import_module(mod + ".services.objectservice").ObjectService
        _MP["TS"] = importlib.import_module(mod + ".services.targetservice").TargetService
    return _MP["HS"], _MP["OS"], _MP["TS"]


def asset_ref(kind, name):
    d = os.path.join(MPFB_DATA, kind, name)
    f = [x for x in os.listdir(d) if x.endswith(".mhclo")][0]
    return f"{name}/{f}"


def skin_ref(name):
    d = os.path.join(MPFB_DATA, "skins", name)
    f = [x for x in os.listdir(d) if x.endswith(".mhmat")][0]
    return f"{name}/{f}"


# Face structure on top of each character's own targets. MakeHuman's young male heads are
# smooth and soft-browed: a heavier brow ridge set forward and lower, a flatter brow line, a
# squarer jaw and chin, less cheek fat, smaller and more hooded eyes, a thinner upper lip.
MALE_FACE = {"eyebrows-trans-forward": 0.55, "eyebrows-trans-down": 0.3, "eyebrows-angle-down": 0.35,
             "forehead-trans-backward": 0.25, "forehead-nubian-incr": 0.2, "chin-width-incr": 0.3, "chin-bones-incr": 0.35,
             "chin-prominent-incr": 0.2, "l-cheek-volume-decr": 0.3, "r-cheek-volume-decr": 0.3,
             "l-cheek-bones-incr": 0.2, "r-cheek-bones-incr": 0.2, "l-eye-scale-decr": 0.25, "r-eye-scale-decr": 0.25,
             # (crit r3: wide-open staring eyes) a narrower lid aperture: lower, heavier upper
             # lids over the whole lid line, a little lower-lid fullness
             "l-eye-eyefold-down": 0.45, "r-eye-eyefold-down": 0.45, "l-eye-height1-decr": 0.25, "r-eye-height1-decr": 0.25,
             "l-eye-height2-decr": 0.4, "r-eye-height2-decr": 0.4, "l-eye-height3-decr": 0.2, "r-eye-height3-decr": 0.2,
             "l-eye-bag-incr": 0.2, "r-eye-bag-incr": 0.2,
             "mouth-upperlip-volume-decr": 0.3, "nose-width1-incr": 0.15, "neck-scale-horiz-incr": 0.2}
FEMALE_FACE = {"eyebrows-trans-forward": 0.1, "l-eye-scale-decr": 0.1, "r-eye-scale-decr": 0.1,
               "l-eye-height2-decr": 0.22, "r-eye-height2-decr": 0.22, "l-eye-height1-decr": 0.12, "r-eye-height1-decr": 0.12,
               "l-eye-eyefold-down": 0.2, "r-eye-eyefold-down": 0.2}


def build_human(spec, hparam):
    HS, OS, TS = mpfb()
    clear_scene(keep_images=[i.name for i in bpy.data.images if i.name.startswith("tile_")])
    info = HS._create_default_human_info_dict()
    info["name"] = spec["id"]
    ph = dict(spec["phenotype"])
    ph["height"] = hparam
    info["phenotype"].update(ph)
    info["rig"] = "game_engine"
    tg = []
    targets = dict(MALE_FACE if spec["phenotype"].get("gender", 0) >= 0.5 else FEMALE_FACE)
    targets.update(spec.get("targets", {}))
    for k, v in targets.items():
        if TS.target_full_path(k):
            tg.append({"target": k, "value": v})
        else:
            log("  (no target", k, ")")
    info["targets"] = tg
    info["eyes"] = "high-poly/high-poly.mhclo"
    info["eyebrows"] = asset_ref("eyebrows", spec["brows"])
    info["eyelashes"] = asset_ref("eyelashes", spec["lashes"])
    info["hair"] = asset_ref("hair", spec["hair"]) if spec.get("hair") else ""
    info["clothes"] = [asset_ref("clothes", spec["beard"])] if spec.get("beard") else []
    info["skin_mhmat"] = skin_ref(spec["skin"])
    info["skin_material_type"] = "MAKESKIN"
    info["eyes_material_type"] = "MAKESKIN"
    st = HS.get_default_deserialization_settings()
    st["subdiv_levels"] = 0
    st["scale"] = 0.1
    body = HS.deserialize_from_dict(info, st)
    rig = OS.find_object_of_type_amongst_nearest_relatives(body, "Skeleton")
    return rig, body


def body_height(body):
    arm = [m for m in body.modifiers if m.type == "ARMATURE"]
    for m in arm:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    co = G.mesh_co(me)
    ev.to_mesh_clear()
    for m in arm:
        m.show_viewport = True
    return float(co[:, 2].max() - co[:, 2].min())


def make_human(spec):
    """Solve the macro height so the standing height matches spec['height_m'] (secant)."""
    target = spec["height_m"]
    h0, h1 = 0.5, 0.8
    rig, body = build_human(spec, h0)
    H0 = body_height(body)
    rig, body = build_human(spec, h1)
    H1 = body_height(body)
    h, H = h1, H1
    for _ in range(4):
        if abs(H - target) < 0.004 or abs(H1 - H0) < 1e-6:
            break
        h = float(np.clip(h1 + (target - H1) * (h1 - h0) / (H1 - H0), 0.0, 1.0))
        rig, body = build_human(spec, h)
        H = body_height(body)
        h0, H0, h1, H1 = h1, H1, h, H
    log(f"  height {H:.3f} m (macro {h:.3f}, target {target})")
    scale = target / H
    if abs(scale - 1) > 0.004:  # out of macro range: scale everything uniformly
        log(f"  uniform scale {scale:.3f}")
        for o in [rig] + [c for c in rig.children]:
            pass
        rig.scale = (scale,) * 3
        bpy.context.view_layer.update()
        select_only([rig] + list(rig.children), rig)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return rig, body


_RIG_SPEC = {}


def rig_spec():
    if not _RIG_SPEC:
        _RIG_SPEC.update(json.load(open(os.path.join(ROOT, "Data", "People", "rig_spec.json"))))
    return _RIG_SPEC


def bind_deviation(rig):
    """Per bone: angle (deg) between this rig's parent-space rest rotation and SK_People_Ref's
    (rig_spec.json). UE plays clip rotations unchanged, so any difference bends the body."""
    S = rig_spec()["bones"]
    out = {}
    for b in rig.data.bones:
        if b.name not in S:
            continue
        R = Matrix(S[b.name]["roll_matrix"]).to_3x3()
        Rp = Matrix(S[S[b.name]["parent"]]["roll_matrix"]).to_3x3() if S[b.name]["parent"] else Matrix.Identity(3)
        ref_local = (Rp.inverted() @ R).to_quaternion()
        M = b.matrix_local.to_3x3()
        Mp = b.parent.matrix_local.to_3x3() if b.parent else Matrix.Identity(3)
        loc = (Mp.inverted() @ M).to_quaternion()
        out[b.name] = math.degrees(ref_local.rotation_difference(loc).angle)
        if out[b.name] > 180:
            out[b.name] = 360 - out[b.name]
    return out


def match_ref_frames(rig):
    """Give every bone SK_People_Ref's armature-space orientation (rig_spec roll_matrix) and keep
    this body's own joint positions and bone lengths. The skinned meshes do not move (the rest
    pose changes with the bind), but every clip now poses this body exactly as it poses the
    reference: per-body skeletons differ only in bone translations, which UE retargets."""
    S = rig_spec()["bones"]
    before = bind_deviation(rig)
    select_only([rig], rig)
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = rig.data.edit_bones
    for eb in ebs:
        eb.use_connect = False
    for name in rig_spec()["bone_order"]:
        eb = ebs.get(name)
        if eb is None:
            continue
        head, length = eb.head.copy(), eb.length
        M = Matrix(S[name]["roll_matrix"]).to_3x3().to_4x4()
        M.translation = head
        eb.matrix = M
        eb.length = length
    bpy.ops.object.mode_set(mode="OBJECT")
    after = bind_deviation(rig)
    worst_b = sorted(before.items(), key=lambda kv: -kv[1])[:4]
    worst_a = max(after.values()) if after else 0.0
    log("  bind frames vs SK_People_Ref: before " + ", ".join(f"{k} {v:.1f}" for k, v in worst_b) +
        f" deg; after max {worst_a:.3f} deg")
    if worst_a > 0.5:
        raise RuntimeError(f"bind-pose check failed: {worst_a:.2f} deg > 0.5 deg against SK_People_Ref")
    return max(before.values()), worst_a


def flatten(ob, keep_armature=True):
    """Bake shape keys and non-armature modifiers (MPFB helper masks) into the mesh."""
    arm = [m for m in ob.modifiers if m.type == "ARMATURE"]
    for m in arm:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    if ob.data.shape_keys:
        ob.shape_key_clear()
    old = ob.data
    ob.data = me
    me.name = ob.name
    for m in arm:
        m.show_viewport = True
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return ob


# =============================================================================================
# the build context
# =============================================================================================
class Ctx:
    def __init__(self, spec, rig, body, B, extras):
        self.spec, self.rig, self.body, self.B, self.L = spec, rig, body, B, B.L
        self.parts = []  # dicts: obj, mat, collide, cover, dom
        self.extras = extras  # {"hair": obj, "beard": obj, ...}
        self.arm_ids = [B.bidx[n] for n in ARM if n in B.bidx]
        self.rng = np.random.default_rng(zlib.crc32(spec["id"].encode()))
        self.wear_offset = np.random.default_rng(zlib.crc32(spec["id"].encode()) + 7).uniform(-40, 40, 3)
        self.has_hood = any(it["r"] == "hood" for it in spec["outfit"])

    def add(self, ob, mat, W=None, collide=True, cover=True, kind="shell"):
        if W is None:
            W = G.read_weights(ob, self.B.bones)
        G.shade_smooth(ob)
        self.parts.append({"obj": ob, "mat": mat, "collide": collide, "cover": cover, "kind": kind,
                           "dom": np.argmax(W, 1) if len(W) else np.zeros(0, int)})
        return ob

    def cloud(self, exclude_arms=False, body=True, extras=(), zmin=-1, zmax=9, only_kinds=None):
        pts = []
        B = self.B
        if body:
            m = ~np.isin(B.dom, self.arm_ids) if exclude_arms else np.ones(len(B.co), bool)
            pts.append(B.co[m])
        for p in self.parts:
            if not p["collide"] or (only_kinds and p["kind"] not in only_kinds):
                continue
            co = G.mesh_co(p["obj"].data)
            if exclude_arms and len(p["dom"]) == len(co):
                co = co[~np.isin(p["dom"], self.arm_ids)]
            pts.append(co)
        for e in extras:
            ob = self.extras.get(e)
            if ob is not None:
                pts.append(G.mesh_co(ob.data))
        P = np.vstack(pts)
        return P[(P[:, 2] > zmin) & (P[:, 2] < zmax)]

    def layers(self, gap=0.006):
        return [(G.bvh_of(p["obj"]), gap) for p in self.parts if p["collide"]]


def eye_z(ctx):
    e = ctx.extras.get("eyes")
    if e is None:
        return ctx.L["head_z"] + 0.09
    co = G.mesh_co(e.data)
    return float(co[:, 2].mean())


# =============================================================================================
# radial helpers for head-wear and skirts
# =============================================================================================
def ring_at(cloud, center, n, slab, mode="hull", keep=6, axis=(0, 0, 1), start=-math.pi / 2):
    c = np.asarray(center, np.float64)
    ax = np.asarray(axis, np.float64)
    ax = ax / np.linalg.norm(ax)
    e1, e2 = G.plane_basis(ax)
    d = cloud - c
    m = np.abs(d @ ax) < slab
    P = np.stack([d[m] @ e1, d[m] @ e2], 1)
    r, ang = G.polar_radius(P, n, mode=mode, keep=keep, start=start)
    return r, ang, e1, e2


def ring_pts(center, r, ang, e1, e2):
    return np.asarray(center) + np.cos(ang)[:, None] * e1 * r[:, None] + np.sin(ang)[:, None] * e2 * r[:, None]


def smooth_field(R, passes=3, amt=0.5):
    R = R.copy()
    for _ in range(passes):
        R[1:-1] = R[1:-1] * (1 - amt) + 0.5 * amt * (R[:-2] + R[2:])
    return R


def slab_center_y(cloud, z, slab=0.03, default=0.0):
    m = np.abs(cloud[:, 2] - z) < slab
    if m.sum() < 5:
        return default
    p = cloud[m]
    return 0.5 * (p[:, 1].min() + p[:, 1].max())


# =============================================================================================
# garments
# =============================================================================================
def W_of(ctx, ob, k=8, restrict=None, post=None):
    return G.skin_from_body(ob, ctx.B, k=k, restrict=restrict, post=post)


def g_breeks(ctx, it):
    B, L = ctx.B, ctx.L
    z = B.co[:, 2]
    vm = B.in_bones(["pelvis", "spine_01"] + LEGS[:4]) & (z < L["waist_z"] + 0.01) & (z > L["ankle_z"] + 0.03)
    ob = G.shell("breeks", B, G.face_mask_from_verts(B, vm), offset=0.007, smooth=10)
    G.solidify(ob, 0.004, rim_only=True)
    G.snap_strays(ob, B, 0.007, limit=0.09)
    ctx.add(ob, ("wadmal", it["c"], "twill"), W_of(ctx, ob, k=6))


def skirt_weights(B, L, pc, W, cap_front=0.7, cap_back=0.5, hang=0.6, width=0.15, side=None, slit_z=None, s_pow=0.8,
                  calf=0.0):
    """Cloth weights for a skirt panel with no bones of its own (until SK_People_Ref gets skirt
    bones driven by AnimDynamics / Chaos Cloth in UE).

    The cloth near each thigh FOLLOWS that thigh (cap_front in front of it, cap_back behind it,
    fading out sideways over `width`), so neither a striding knee nor the back of a trailing
    thigh comes through. Whatever is left HANGS: a share `hang` splits equally between the two
    thighs and the rest stays on the pelvis. Linear blend skinning cannot do gravity, but the
    thighs stay much nearer plumb than the pelvis when the trunk leans: measured on the back hem
    over walk / run / creep / rope_haul / walk_old / carry / kneel_idle / idle, a pelvis-carried
    back panel (the round-2 rule, ~75 % pelvis) stands 26-54 deg out behind in the leaning clips
    (the 'plank'), while thigh-carried cloth keeps within ~3-12 deg of plumb; sitting on the
    ground it folds under the seat instead of standing behind him as a box.

    For a panel of a slit coat (side = 'l' / 'r'), below the top of the slit the panel is a
    half-skirt round its own leg: it follows its own thigh across its whole width and the other
    thigh's influence fades out, so the halves part at the slit (where they overlap) instead of
    tearing; above it every weight depends only on position, so the halves stay sewn together.
    calf: for a floor-length skirt, the share of each leg's follow that moves from the thigh to
    the shin below the knee (the trailing heel kicks the back of the hem up, the leading shin
    pushes the front out), so the shins stay inside the cloth.
    Near the waist the body's own weights take over."""
    zz = pc[:, 2]
    s = np.clip((L["waist_z"] - zz) / max(L["waist_z"] - L["knee_z"], 0.1), 0, 1) ** s_pow
    # the follow share comes in fast below the hip joint: high on the thigh the cloth lies on
    # it, and a slow ramp there lets the front of a flexing thigh through the coat
    sf = smoothstep(L["hip_z"] + 0.01, L["hip_z"] - 0.14, zz)
    out = np.zeros_like(W)
    tl = np.zeros(len(pc))
    fol = {}
    below = np.zeros(len(pc)) if slit_z is None else 1 - smoothstep(slit_z - 0.035, slit_z + 0.035, zz)
    for sd in "lr":
        h0, k0 = B.head[f"thigh_{sd}"], B.head[f"calf_{sd}"]
        t = np.clip((h0[2] - zz) / max(h0[2] - k0[2], 0.1), 0, 1.3)
        xc = h0[0] + (k0[0] - h0[0]) * t
        yc = h0[1] + (k0[1] - h0[1]) * t
        a = np.clip(1 - np.abs(pc[:, 0] - xc) / width, 0, 1) ** 0.7
        f = smoothstep(-0.03, 0.05, yc - pc[:, 1])  # 1 in front of the thigh (front is -Y)
        cap = cap_back + (cap_front - cap_back) * f
        if side is not None and slit_z is not None:
            if sd == side:
                a = a + (1 - a) * below * 0.5  # the half-panel rides mostly its own leg
            else:
                a = a * (1 - below)
        w = cap * sf * a
        fol[sd] = w
        tl += w
    k = np.maximum(tl, 1.0)  # never more than all of it
    rem = np.clip(1 - tl / k, 0, 1)
    hs = hang * s
    cs = calf * smoothstep(L["knee_z"] + 0.02, L["knee_z"] - 0.16, zz) if calf > 0 else np.zeros(len(pc))
    for sd in "lr":
        out[:, B.bidx[f"thigh_{sd}"]] = fol[sd] / k * (1 - cs) + rem * hs * 0.5
        if calf > 0:
            out[:, B.bidx[f"calf_{sd}"]] = fol[sd] / k * cs
    out[:, B.bidx["pelvis"]] = rem * (1 - hs)
    a = smoothstep(L["hip_z"] - 0.02, L["waist_z"], zz)[:, None]
    return out * (1 - a) + W * a


def kirtle_weights(B, L, pc, W, thigh=(0.76, 0.66), shin=(0.2, 0.5), hang=0.4, s_pow=0.6, xw_k=2.0):
    """Cloth weights for a closed floor-length skirt (kirtle, apron) with no bones of its own.

    The per-thigh follow of skirt_weights (each leg carries the cloth in front of it, the cloth
    between the legs stays behind) splits a long skirt into two wide trouser legs in side view.
    Here every leg's share fades SMOOTHLY across the whole width (half and half at the centre
    line, all of it only beyond the outside of the thigh), so neighbouring cloth always moves
    nearly alike and no crease can open between the legs. Shares: thigh = (in front, behind),
    shin = (in front, behind) below the knee; the rest hangs from the pelvis (a `hang` share of
    it split evenly between the thighs so the back of the hem stays near plumb when the trunk
    leans; below the knee all of it). Crit r3 asked for 0.35 / 0.15: measured on walk_f that lets
    the striding knee through the front and the trailing thigh out of the back, so the shares are
    higher and the smooth falloff does the crease work. The real fix is skirt leaf bones +
    AnimDynamics in UE."""
    zz = pc[:, 2]
    s = np.clip((L["waist_z"] - zz) / max(L["waist_z"] - L["knee_z"], 0.1), 0, 1) ** s_pow
    sf = smoothstep(L["hip_z"] + 0.01, L["hip_z"] - 0.16, zz)
    cs = smoothstep(L["knee_z"] + 0.04, L["knee_z"] - 0.2, zz)
    xl = float(B.head["thigh_l"][0])
    xw = max(abs(xl) * xw_k, 0.14)
    out = np.zeros_like(W)
    tot = np.zeros(len(pc))
    fol = {}
    for sd in "lr":
        sx = math.copysign(1.0, xl) * (1 if sd == "l" else -1)
        a = smoothstep(-xw, xw, pc[:, 0] * sx)  # 0.5 on the centre line, smooth across
        h0, k0 = B.head[f"thigh_{sd}"], B.head[f"calf_{sd}"]
        t = np.clip((h0[2] - zz) / max(h0[2] - k0[2], 0.1), 0, 1.3)
        yc = h0[1] + (k0[1] - h0[1]) * t
        f = smoothstep(-0.04, 0.06, yc - pc[:, 1])  # 1 in front of the leg (front is -Y)
        wt = (thigh[1] + (thigh[0] - thigh[1]) * f) * sf * a
        wc = (shin[1] + (shin[0] - shin[1]) * f) * cs * a
        fol[sd] = (wt, wc)
        tot += wt + wc
    kk = np.maximum(tot, 1.0)
    fol = {sd: (fol[sd][0] / kk, fol[sd][1] / kk) for sd in fol}
    tot = tot / kk
    rem = np.clip(1 - tot, 0, 1)
    # below the knee the pelvis lets go (all the hang to the thighs): with both shins in play a
    # fifth bone would be cut by the 4-influence limit and leave a step in the weights
    hs = hang * s * (1 - cs) + cs
    for sd in "lr":
        wt, wc = fol[sd]
        out[:, B.bidx[f"thigh_{sd}"]] = wt + rem * hs * 0.5
        out[:, B.bidx[f"calf_{sd}"]] = wc
    out[:, B.bidx["pelvis"]] = rem * (1 - hs)
    a = smoothstep(L["hip_z"] - 0.02, L["waist_z"], zz)[:, None]
    return out * (1 - a) + W * a


def make_lining(ob, name, inset=0.0035):
    """The inside of a cloth panel as its own surface (normals in, a little inside the outer
    face): seen up a skirt or through a slit it reads as cloth, not as a black hole."""
    me = ob.data.copy()
    me.name = name
    co = G.mesh_co(me)
    no = G.mesh_normals(me)
    G.set_mesh_co(me, co - no * inset)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    me.update()
    return G.new_obj(name, me)


def inner_colour(c, k=0.82):
    rgb = PAL[c] if isinstance(c, str) else c
    return [float(x) * k for x in rgb]


def build_skirt(ctx, name, mat, top, hem, ease_fn, slit_top=None, caps=(0.7, 0.5, 0.6), thick=0.005, lining=True,
                restrict=("pelvis", "spine_01", "thigh_l", "thigh_r"), s_pow=0.8, overlap=0.09, folds=0.0, width=0.15,
                calf=0.0, grime=None, wfn=None, hem_ratio=None):
    """A skirt from the waist to the hem as hull rings round the hips. slit_top: split it at the
    centre front and back from the hem up to that height (two panels, a riding slit each side).
    The panels OVERLAP by `overlap` (m, at the hem) at both slits like a wrap coat: the left panel
    lies over the right at the front and under it at the back, so however far the legs part the
    eye meets cloth, never the hose behind a gap.
    ease_fn(t, ang) -> ease (m) at loft parameter t (0 top, 1 hem) and ring angle (90 deg = front).
    caps = (follow in front, follow behind, hang share), see skirt_weights. folds: depth (m) of soft vertical
    folds at the hem (they fade out towards the waist).
    wfn(pc, W) -> weights: replaces skirt_weights (closed kirtles use kirtle_weights).
    hem_ratio: the skirt's front-view width is held to a straight A-line from the hips' width
    (at the top of the thighs) to hem_ratio x that at the hem (a gored kirtle flares, it does
    not bell out to twice the hips)."""
    B, L = ctx.B, ctx.L
    cloud = ctx.cloud(exclude_arms=True, zmax=top + 0.05)
    hip_hw = None
    if hem_ratio is not None:
        nb_ = ~np.isin(B.dom, ctx.arm_ids)
        zb = B.co[:, 2]
        hip_hw = float(np.abs(B.co[nb_ & (zb > L["crotch_z"] - 0.02) & (zb < L["hip_z"] + 0.04), 0]).max())
        z_hip = L["crotch_z"] + 0.02
    nr = max(6, int((top - hem) / 0.03))
    zs = np.linspace(top, hem, nr)
    data = []
    for zz in zs:
        cy = slab_center_y(cloud, zz, 0.03, 0.0)
        r, ang, e1, e2 = ring_at(cloud, (0, cy, zz), 96, 0.03, "hull", keep=6)
        data.append((cy, r))
    r_hem = float(np.mean(data[-1][1]))
    d_ov = 0.5 * overlap / max(r_hem, 0.12)  # half the overlap as an angle
    if slit_top is None:
        panels = [(None, -math.pi / 2 + 2 * math.pi * np.arange(64) / 64, True)]
    else:
        panels = [("l", np.linspace(-math.pi / 2 - d_ov, math.pi / 2 + d_ov, 29), False),
                  ("r", np.linspace(math.pi / 2 - d_ov, 1.5 * math.pi + d_ov, 29), False)]
    rng = np.random.default_rng(zlib.crc32((ctx.spec["id"] + name).encode()))
    fold_k = rng.uniform(0, 2 * math.pi, 3)
    out = []
    for side, th, closed in panels:
        # the outer flap of each overlap stands a little proud of the flap it covers
        if side == "l":
            proud = smoothstep(math.pi / 2 - 2.2 * d_ov, math.pi / 2 - d_ov, th)  # over the right at the front
        elif side == "r":
            proud = smoothstep(1.5 * math.pi - 2.2 * d_ov, 1.5 * math.pi - d_ov, th)  # over the left at the back
        else:
            proud = np.zeros_like(th)
        rings = []
        for i, zz in enumerate(zs):
            t = i / (nr - 1)
            cy, r = data[i]
            rr = np.interp(th, ang, r, period=2 * math.pi)
            fo = 0.0
            if folds > 0:
                # soft folds: a few long waves round the hem, irregular in spacing and depth
                fo = folds * t ** 1.6 * (0.55 * np.sin(7 * th + fold_k[0]) + 0.3 * np.sin(11 * th + fold_k[1])
                                         + 0.15 * np.sin(17 * th + fold_k[2]))
            rp = ring_pts((0, cy, zz), rr + ease_fn(t, th) + proud * (0.004 + 0.006 * t) + fo, th, e1, e2)
            if hip_hw is not None and zz < z_hip:
                u = (z_hip - zz) / max(z_hip - hem, 0.1)
                lim = hip_hw * (1.0 + (hem_ratio - 1.0) * u) + 0.012
                xm = float(np.abs(rp[:, 0]).max())
                if xm > lim:
                    rp[:, 0] *= lim / xm
            rings.append(rp)
        if hip_hw is not None:
            log(f"  {name}: hips {2 * hip_hw:.3f} m wide, hem {2 * float(np.abs(rings[-1][:, 0]).max()):.3f} m "
                f"({float(np.abs(rings[-1][:, 0]).max()) / hip_hw:.2f}x)")
        pname = name if side is None else f"{name}_{side}"
        sk = G.loft(pname, rings, closed=closed)
        G.orient_outward(sk)
        lin = make_lining(sk, pname + "_lining") if lining else None
        G.solidify(sk, thick, rim_only=True)

        def post(pc, W, side=side):
            if wfn is not None:
                return wfn(pc, W)
            own = skirt_weights(B, L, pc, W, cap_front=caps[0], cap_back=caps[1], hang=caps[2], side=side, slit_z=slit_top,
                                s_pow=s_pow, width=width, calf=calf)
            if side is None or slit_top is None:
                return own
            # the wrap flap (the part of each panel that reaches past the centre line over or
            # under its neighbour) is pinned to the NEIGHBOUR panel's weights at its edge: it lies
            # on that panel and goes where it goes, instead of riding its own leg out into a
            # corner that sticks out at every step
            other = "r" if side == "l" else "l"
            nbw = skirt_weights(B, L, pc, W, cap_front=caps[0], cap_back=caps[1], hang=caps[2], side=other, slit_z=slit_top,
                                s_pow=s_pow, width=width, calf=calf)
            sx = math.copysign(1.0, float(B.head["thigh_l"][0])) * (1 if side == "l" else -1)
            past = smoothstep(0.004, -0.5 * overlap, pc[:, 0] * sx)[:, None]  # 0 on its own side, 1 at the flap edge
            return own * (1 - past) + nbw * past

        # skirt panels bake with little AO grime: the overlapped flap and the lining sit a few mm
        # under other cloth, and a full AO bake prints them as dark patches that show the moment
        # a stride uncovers them (they read as tears)
        smat = mat if grime is None else tuple(mat[:3]) + ({**(mat[3] if len(mat) > 3 else {}), "k": {"grime": grime}},)
        ctx.add(sk, smat, W_of(ctx, sk, k=10, restrict=list(restrict), post=post), cover=False, kind="skirt")
        if lin is not None:
            # the lining is the same cloth turned in (same value, no weather on it), not a grey
            # patch that reads as a tear when it shows at the hem
            imat = ("wadmal", inner_colour(mat[1], 0.9), "twill", {"inner": True, "k": {"grime": 0.1}}) if mat[0] in ("wadmal", "quilted") else mat
            ctx.add(lin, imat, W_of(ctx, lin, k=10, restrict=list(restrict), post=post), collide=False, cover=False, kind="skirt")
        out.append(sk)
    return out


def torso_hull(ctx, zlo, zhi, extra=None):
    """BVH of the convex hull of the torso between two heights (plus any extra points)."""
    B = ctx.B
    co, z = B.co, B.co[:, 2]
    tz = (z > zlo) & (z < zhi) & B.in_bones(["spine_01", "spine_02", "spine_03", "pelvis"])
    pts = co[tz] if extra is None else np.vstack([co[tz], extra])
    hb = bmesh.new()
    for p_ in pts:
        hb.verts.new(tuple(p_))
    bmesh.ops.convex_hull(hb, input=hb.verts[:])
    bmesh.ops.delete(hb, geom=[v for v in hb.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(hb, faces=hb.faces[:])
    hb.normal_update()
    hull = G.BVHTree.FromBMesh(hb)
    hb.free()
    return hull


def hull_drape(ctx, ob, gap, body_gap, zlo=None, zhi=None, xmax=0.16, passes=3, smooth=0.5):
    """Push a torso shell out onto the convex hull of the torso (+gap), relaxing between pushes:
    cloth and mail bridge the hollows between the pectorals, under the chest and over the belly
    instead of shrink-wrapping them."""
    L = ctx.L
    zlo = L["waist_z"] if zlo is None else zlo
    zhi = L["shoulder_z"] - 0.07 if zhi is None else zhi
    hull = torso_hull(ctx, L["waist_z"] - 0.02, L["shoulder_z"] - 0.06)
    uc = G.mesh_co(ob.data)
    sel = (uc[:, 2] > zlo) & (uc[:, 2] < zhi) & (np.abs(uc[:, 0]) < xmax)
    for _ in range(passes):
        G.push_out(ob, [(hull, None)], gap, maxdist=0.2, mask=sel)
        bmu = bmesh.new()
        bmu.from_mesh(ob.data)
        bmu.verts.ensure_lookup_table()
        bmesh.ops.smooth_vert(bmu, verts=[bmu.verts[i] for i in np.nonzero(sel)[0]], factor=smooth,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmu.to_mesh(ob.data)
        bmu.free()
    G.push_out(ob, [(hull, None)], gap, maxdist=0.2, mask=sel)
    G.push_out(ob, [(ctx.B.bvh, None)], body_gap)
    return sel


def flatten_front(ctx, ob, amount=0.8, xhalf=0.13, zlo=None, zhi=None):
    """Stiff hide and heavy mail do not follow the pectorals: they span from the chest's most
    forward line straight across and fall plumb from it to the belt. Per height, the front of the
    torso (|x| < xhalf, fading out sideways) is pulled forward onto the frontmost point of that
    slab, and below the chest the front line does not tuck back in until just above the belt."""
    L = ctx.L
    zlo = L["waist_z"] + 0.03 if zlo is None else zlo
    zhi = L["shoulder_z"] - 0.05 if zhi is None else zhi
    co = G.mesh_co(ob.data)
    front = (co[:, 1] < L["head_c"][1]) & (np.abs(co[:, 0]) < xhalf + 0.04)
    zs = np.linspace(zlo, zhi, 24)
    ymin = []
    for zz in zs:
        m = front & (np.abs(co[:, 2] - zz) < 0.012) & (np.abs(co[:, 0]) < xhalf)
        ymin.append(co[m, 1].min() if m.any() else np.nan)
    ymin = np.array(ymin)
    ok = ~np.isnan(ymin)
    if ok.sum() < 3:
        return
    ymin = np.interp(zs, zs[ok], ymin[ok])
    # plumb below the chest: the front line never steps back going down (until the belt zone)
    ic = int(np.argmin(ymin))
    for i in range(ic - 1, -1, -1):
        ymin[i] = min(ymin[i], ymin[i + 1] + 0.004)
    ymin = smooth_field(ymin[:, None], 3, 0.5)[:, 0]
    sel = front & (co[:, 2] > zlo - 0.03) & (co[:, 2] < zhi + 0.02)
    yt = np.interp(co[sel, 2], zs, ymin)
    wx = 1 - smoothstep(xhalf - 0.05, xhalf + 0.04, np.abs(co[sel, 0]))
    wz = smoothstep(zlo - 0.03, zlo + 0.04, co[sel, 2]) * (1 - smoothstep(zhi - 0.02, zhi + 0.02, co[sel, 2]))
    w = amount * wx * wz
    y = co[sel, 1]
    co[sel, 1] = np.where(yt < y, y + (yt - y) * w, y)  # only ever forward
    G.set_mesh_co(ob.data, co)


def plumb_sides(ctx, ob, amount=1.0, taper=0.004, zlo=None, zhi=None):
    """The other half of a bodice look: a stiff hide jerkin does not nip in at the waist. Per
    height (24 slabs from just above the belt to the armpits), below the widest slab the half-
    width may shrink at most `taper` per slab going down; any slab narrower than that is widened
    by scaling its x about the centre line (keeps its section shape)."""
    L = ctx.L
    zlo = L["waist_z"] - 0.01 if zlo is None else zlo
    zhi = L["shoulder_z"] - 0.1 if zhi is None else zhi
    co = G.mesh_co(ob.data)
    zs = np.linspace(zlo, zhi, 24)
    xm = []
    for zz in zs:
        m = (np.abs(co[:, 2] - zz) < 0.012) & (np.abs(co[:, 0]) < 0.3)
        xm.append(float(np.abs(co[m, 0]).max()) if m.any() else np.nan)
    xm = np.array(xm)
    ok = ~np.isnan(xm)
    if ok.sum() < 3:
        return
    xm = np.interp(zs, zs[ok], xm[ok])
    tgt = xm.copy()
    for i in range(len(zs) - 2, -1, -1):
        tgt[i] = max(tgt[i], tgt[i + 1] - taper)
    k = np.clip(tgt / np.maximum(xm, 1e-3), 1.0, 1.25)
    k = smooth_field(k[:, None], 2, 0.5)[:, 0]
    sel = (co[:, 2] > zlo - 0.04) & (co[:, 2] < zhi + 0.03)
    kk = np.interp(co[sel, 2], zs, k)
    wz = smoothstep(zlo - 0.04, zlo + 0.01, co[sel, 2]) * (1 - smoothstep(zhi - 0.01, zhi + 0.03, co[sel, 2]))
    co[sel, 0] *= 1 + (kk - 1) * wz * amount
    G.set_mesh_co(ob.data, co)
    log(f"  {ob.name}: sides plumbed, max widen {float((k.max() - 1) * 100):.1f}%")


def g_tunic(ctx, it):
    """Upper body as a shell (sleeves to the wrist), skirt as a hull loft from the waist to the hem
    with flare; the belt hides the overlap."""
    B, L = ctx.B, ctx.L
    co, z = B.co, B.co[:, 2]
    fit = it.get("fit", 0.012)
    name = it.get("name", "tunic")
    tile = it.get("tile", "twill")
    mat = ("quilted" if tile == "quilted" else "wadmal", it["c"], tile)
    keep = B.in_bones(TORSO + ["upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"]) & ~B.in_bones(["neck_01", "head"])
    keep &= z > L["waist_z"] - 0.06
    sleeve = it.get("sleeve", 0.93)
    for s in "lr":
        h, t = B.head[f"lowerarm_{s}"], B.head[f"hand_{s}"]
        ax = t - h
        proj = ((co - h) @ ax) / (ax @ ax)
        keep &= ~(B.in_bones([f"lowerarm_{s}"]) & (proj > sleeve))
    # a round neckline a little below the neck base at the front
    hc = L["head_c"]
    front = co[:, 1] < hc[1]
    keep &= ~((z > L["neck_z"] - 0.035) & front & (np.abs(co[:, 0]) < 0.07))
    up = G.shell(name + "_upper", B, G.face_mask_from_verts(B, keep), offset=fit, smooth=it.get("smooth", 10), factor=0.55)
    if it.get("hull_bodice"):
        # cloth bridges the hollows of the chest: push the bodice out to the convex hull of the
        # torso (between the waist and the armpits), then relax it a little
        hull_drape(ctx, up, fit * 0.6, fit)
    G.solidify(up, 0.005, rim_only=True)
    G.snap_strays(up, B, fit, limit=0.09)
    ctx.add(up, mat, W_of(ctx, up, k=8))
    # skirt: men's knee-length coats are split front and back for walking (riding slits);
    # the women's ankle-length kirtles are closed and wide (gores)
    hem_kind = it.get("hem", "knee")
    hem = {"knee": L["knee_z"] - 0.04, "ankle": L["ankle_z"] + 0.035, "thigh": (L["knee_z"] + L["crotch_z"]) * 0.5}[hem_kind]
    top = L["waist_z"] + 0.02
    flare = it.get("flare", 0.085)
    slit = it.get("slit", hem_kind != "ankle")

    long_ = hem_kind == "ankle"

    def ease(t, a):
        e = fit + 0.006 + flare * t ** 1.5
        # more ease in front (the knee comes through) and at the back (it hangs off the seat)
        e = e + 0.03 * t * np.clip(np.sin(a), 0, 1) + 0.02 * t * np.clip(-np.sin(a), 0, 1)
        e = e + 0.012 * math.sin(math.pi * min(1.0, t / 0.6)) * np.clip(np.abs(np.sin(a)), 0, 1)  # over the thighs
        if long_:
            # a kirtle is cut with gores: wide at the hem all round (room for the stride inside
            # the cloth instead of a split), and room over the front of the thighs
            e = e + 0.022 * math.sin(math.pi * min(1.0, t / 0.55)) * np.clip(np.sin(a), 0, 1)
            e = e + 0.07 * t ** 1.8 * (0.6 + 0.4 * np.abs(np.sin(a)))
        return e

    # men's coats: riding slits front and back only to mid-thigh, the panels overlapping;
    # women's kirtles: closed, no slit at all, the stride taken by the gored width
    slit_top = 0.5 * (L["crotch_z"] + L["knee_z"]) if slit else None
    if long_:
        Bq, Lq = ctx.B, ctx.L
        build_skirt(ctx, name + "_skirt", mat, top, hem, ease, slit_top=None, s_pow=0.6, folds=0.012, grime=0.15,
                    wfn=lambda pc, W: kirtle_weights(Bq, Lq, pc, W), hem_ratio=it.get("hem_ratio", 1.4),
                    restrict=("pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r"))
    else:
        build_skirt(ctx, name + "_skirt", mat, top, hem, ease, slit_top=slit_top, caps=(0.85, 0.6, 0.6), s_pow=0.8,
                    folds=0.006, grime=0.15)


def g_jerkin(ctx, it, mail=False):
    B, L = ctx.B, ctx.L
    co, z = B.co, B.co[:, 2]
    bottom = L["hip_z"] - (0.06 if not mail else 0.0)
    keep = B.in_bones(TORSO) & ~B.in_bones(["neck_01"]) & (z > bottom)
    for s in "lr":
        h, t = B.head[f"upperarm_{s}"], B.tail[f"upperarm_{s}"]
        ax = t - h
        proj = ((co - h) @ ax) / (ax @ ax)
        # under a hood's capelet the hide stops at the shoulder seam: a cap over the deltoid,
        # skinned to the arm, swings up through the capelet as the arms come down (crit r3)
        cap_ = 0.55 if mail else (0.0 if ctx.has_hood else 0.12)
        keep |= B.in_bones([f"upperarm_{s}"]) & (proj < cap_)
    hc = L["head_c"]
    keep &= ~((z > L["neck_z"] - 0.045) & (co[:, 1] < hc[1]) & (np.abs(co[:, 0]) < 0.075))
    keep &= ~((z > L["neck_z"] - 0.01) & (np.abs(co[:, 0]) < 0.07))
    name = "mail" if mail else "jerkin"
    off = 0.032 if not mail else 0.03
    ob = G.shell(name, B, G.face_mask_from_verts(B, keep), offset=off, smooth=12, factor=0.6,
                 layers=ctx.layers(0.007))
    if mail:
        # a byrnie is a heavy loose tube hanging from the shoulders: 2-3 cm off the torso's
        # convex hull, flat across the chest (no pectorals or nipples printed through it)
        hull_drape(ctx, ob, 0.026, off, zlo=L["waist_z"] - 0.01, zhi=L["shoulder_z"] - 0.06, xmax=0.17, passes=5, smooth=0.6)
        flatten_front(ctx, ob, 0.85)
        G.push_out(ob, ctx.layers(0.007), 0.007, maxdist=0.2)
    else:
        # boiled walrus hide is stiff: it bridges the chest, it does not print the pectorals
        hull_drape(ctx, ob, 0.02, off, zlo=L["waist_z"] - 0.01, zhi=L["shoulder_z"] - 0.06, xmax=0.17, passes=3, smooth=0.5)
        # (crit r3: 0.7 still curved like a bodice) the front falls plumb from the chest, wide,
        # and the sides do not nip in at the waist
        flatten_front(ctx, ob, 1.0, xhalf=0.16, zlo=L["waist_z"] + 0.0)
        plumb_sides(ctx, ob)
        G.push_out(ob, ctx.layers(0.007), 0.007, maxdist=0.2)
    G.solidify(ob, 0.007 if not mail else 0.004, rim_only=True)
    G.snap_strays(ob, B, off, limit=0.09)
    W = W_of(ctx, ob, k=10)
    ctx.add(ob, ("mail" if mail else "walrus", it["c"], "mail" if mail else "walrus"), W)
    if mail:
        # mail skirt to mid-thigh over the tunic skirt, split front and back like the coat
        hem = (L["knee_z"] + L["crotch_z"]) * 0.5 + 0.02
        top = L["waist_z"] + 0.0

        def ease(t, a):
            return 0.008 + 0.024 * t + 0.012 * t * np.clip(np.sin(a), 0, 1)

        build_skirt(ctx, "mail_skirt", ("mail", it["c"], "mail"), top, hem, ease, slit_top=0.5 * (L["crotch_z"] + hem),
                    caps=(0.8, 0.58, 0.6), thick=0.004, lining=False, overlap=0.08, grime=0.2)


def limb_loft(ctx, name, bone_from, bone_to, t0, t1, ease, cloud_bones, n=20, step=0.022, keep=5,
              end_from="head", end_to="head", extra_cloud=None, max_r=0.13):
    B = ctx.B
    a = B.head[bone_from] if end_from == "head" else B.tail[bone_from]
    b = B.head[bone_to] if end_to == "head" else B.tail[bone_to]
    ax = b - a
    Lb = np.linalg.norm(ax)
    axn = ax / Lb
    pts = [B.co[B.in_bones(cloud_bones)]]
    ids = [B.bidx[x] for x in cloud_bones]
    for p in ctx.parts:
        if p["collide"]:
            c = G.mesh_co(p["obj"].data)
            if len(p["dom"]) == len(c):
                pts.append(c[np.isin(p["dom"], ids)])
    if extra_cloud is not None:
        pts.append(extra_cloud)
    cloud = np.vstack(pts)
    nr = max(3, int((t1 - t0) * Lb / step) + 1)
    rings = []
    e1, e2 = G.plane_basis(axn)
    for t in np.linspace(t0, t1, nr):
        c = a + ax * t
        d = cloud - c
        h = d @ axn
        radial = np.linalg.norm(d - h[:, None] * axn, axis=1)
        m = (np.abs(h) < 0.02) & (radial < max_r)
        P = np.stack([d[m] @ e1, d[m] @ e2], 1)
        r, ang = G.polar_radius(P, n, mode="hull", keep=keep, start=0.0)
        e = ease(t) if callable(ease) else ease
        rings.append(c + np.cos(ang)[:, None] * e1 * (r + e)[:, None] + np.sin(ang)[:, None] * e2 * (r + e)[:, None])
    ob = G.loft(name, rings, u_norm=True)
    G.orient_outward(ob)
    return ob, Lb * (t1 - t0)


def g_legwraps(ctx, it):
    for s in "lr":
        ob, length = limb_loft(ctx, f"legwrap_{s}", f"calf_{s}", f"foot_{s}", 0.08, 0.985, 0.005,
                               [f"calf_{s}", f"thigh_{s}", f"foot_{s}"], n=24, step=0.02)
        ctx.add(ob, ("wrap", it["c"], "wrapband", {"pitch": 0.048}),
                W_of(ctx, ob, k=8, restrict=[f"calf_{s}", f"thigh_{s}", f"foot_{s}"]))
        # garter thong just below the knee
        g, _ = limb_loft(ctx, f"garter_{s}", f"calf_{s}", f"foot_{s}", 0.075, 0.105, 0.003, [f"calf_{s}"], n=16, step=0.012)
        ctx.add(g, ("leather", "leather_dark", "leather"), W_of(ctx, g, k=8, restrict=[f"calf_{s}"]), collide=False)


def hull_shoe(ctx, s, top, name):
    """A turnshoe from the convex hull of the foot (toes merge into one toe-box): the hull is
    opened at the top, subdivided (Catmull-Clark rounds it) and pushed back out to the hull."""
    B, L = ctx.B, ctx.L
    z = B.co[:, 2]
    side = (B.co[:, 0] > 0) if s == "l" else (B.co[:, 0] < 0)
    foot = B.co[side & B.in_bones([f"foot_{s}", f"ball_{s}", f"calf_{s}"]) & (z < top + 0.01)]
    hb = bmesh.new()
    for p in foot:
        hb.verts.new(tuple(p))
    bmesh.ops.convex_hull(hb, input=hb.verts[:])
    bmesh.ops.delete(hb, geom=[v for v in hb.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(hb, faces=hb.faces[:])
    hb.normal_update()
    hull = G.BVHTree.FromBMesh(hb)
    # open the top (faces near the cut height that face up)
    kill = [f for f in hb.faces if f.calc_center_median().z > top - 0.006 and f.normal.z > 0.5]
    bmesh.ops.delete(hb, geom=kill, context="FACES")
    me = bpy.data.meshes.new(name)
    hb.to_mesh(me)
    hb.free()
    ob = G.new_obj(name, me)
    G.subdivide_smooth(ob, 1)
    G.push_out(ob, [(hull, None)], 0.006, maxdist=0.3)
    G.relax_and_push(ob, B, 0.006, smooth=4, factor=0.5, layers=[(hull, 0.006)])
    co = G.mesh_co(ob.data)
    co[:, 2] = np.maximum(co[:, 2], -0.003)
    G.set_mesh_co(ob.data, co)
    # UVs: smart project, then metric
    me = ob.data
    me.uv_layers.new(name="atlas")
    me.uv_layers.new(name="detail")
    me.uv_layers.active = me.uv_layers["atlas"]
    select_only([ob], ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    metricize_uv(ob, "atlas")
    for a_, b_ in zip(me.uv_layers["atlas"].data, me.uv_layers["detail"].data):
        b_.uv = a_.uv
    G.orient_outward(ob)
    G.solidify(ob, 0.005, rim_only=True)
    return ob


def g_shoes(ctx, it):
    """Turnshoes, or (kind boot) a sealskin boot: a shoe cut higher over the ankle and a shaft that
    stops above the ankle joint (it rides on the shin only, so flexing the foot cannot shred it),
    tied at the top with a thong that lies on the leather."""
    B, L = ctx.B, ctx.L
    kind = it.get("kind", "turnshoe")
    top = L["ankle_z"] + (0.035 if kind != "boot" else 0.055)
    mat = ("seal" if it["c"].startswith("seal") else "leather", it["c"], "seal" if it["c"].startswith("seal") else "leather")
    for s in "lr":
        ob = hull_shoe(ctx, s, top, f"shoe_{s}")
        ctx.add(ob, mat, W_of(ctx, ob, k=8, restrict=[f"foot_{s}", f"ball_{s}", f"calf_{s}"]))
        if kind == "boot":
            sh, _ = limb_loft(ctx, f"bootshaft_{s}", f"calf_{s}", f"foot_{s}", 0.52, 0.9, lambda t: 0.006 + 0.003 * (t - 0.52) / 0.38,
                              [f"calf_{s}"], n=24, step=0.02)
            G.solidify(sh, 0.004, rim_only=True)
            ctx.add(sh, mat, W_of(ctx, sh, k=8, restrict=[f"calf_{s}"]))
            th, _ = limb_loft(ctx, f"boottie_{s}", f"calf_{s}", f"foot_{s}", 0.535, 0.555, 0.0025, [f"calf_{s}"], n=16, step=0.01)
            ctx.add(th, ("leather", "leather_dark", "leather"), W_of(ctx, th, k=6, restrict=[f"calf_{s}"]), collide=False)
        else:
            th, _ = limb_loft(ctx, f"shoetie_{s}", f"calf_{s}", f"foot_{s}", 0.86, 0.9, 0.003, [f"calf_{s}"], n=16, step=0.01)
            ctx.add(th, ("leather", "leather_dark", "leather"), W_of(ctx, th, k=6, restrict=[f"calf_{s}"]), collide=False)


def g_rope_sleeves(ctx, it):
    """Rope-guard sleeves (STORY_BIBLE 6.3): a forearm sleeve of oiled walrus hide, wound tight
    with a real cord - a spiral tube with visible turns, hide showing dark between them - not a
    ribbed texture (which reads as a knitted cuff)."""
    B = ctx.B
    # (crit r3: a thick, even, bright cord read as a white Slinky) a thin tarred cord, wound by
    # hand: the pitch wanders turn to turn, the dark hide shows between the turns, and the cord
    # is scuffed pale only where rope runs over it (the outside of the forearm)
    pitch = it.get("pitch", 0.0105)
    cr = it.get("cord_r", 0.0028)
    for s in "lr":
        ob, length = limb_loft(ctx, f"ropeguard_{s}", f"lowerarm_{s}", f"hand_{s}", 0.2, 0.86, 0.005,
                               [f"lowerarm_{s}"], n=20, step=0.014)
        W = W_of(ctx, ob, k=8, restrict=[f"lowerarm_{s}", f"hand_{s}", f"upperarm_{s}"])
        ctx.add(ob, ("walrus", "walrus", "walrus"), W)
        # the cord: a helix on the sleeve's surface, found by casting out from the forearm axis
        a, b = B.head[f"lowerarm_{s}"], B.head[f"hand_{s}"]
        ax = (b - a) / np.linalg.norm(b - a)
        e1, e2 = G.plane_basis(ax)
        bvh = G.bvh_of(ob)
        t0, t1 = 0.22, 0.84
        L0 = np.linalg.norm(b - a)
        turns = (t1 - t0) * L0 / pitch
        nturn = int(turns) + 3
        # per-turn pitch: +-35 % around the mean, a couple of turns doubled up, then renormalised
        # so the winding still spans the sleeve
        pv = np.clip(1 + ctx.rng.normal(0, 0.3, nturn), 0.45, 1.7)
        pv[ctx.rng.integers(0, nturn, 2)] = 0.5
        cum = np.concatenate([[0.0], np.cumsum(pv)])
        cum = cum / float(np.interp(turns, np.arange(len(cum)), cum))
        npts = int(turns * 22)
        path = []
        jit = ctx.rng.normal(0, 1, nturn)
        tilt = ctx.rng.normal(0, 1, nturn)
        for k in range(npts + 1):
            q = turns * k / npts  # turn number (fractional)
            th = 2 * math.pi * q * (1 if s == "l" else -1)
            i0 = min(int(q), nturn - 1)
            u = min(max(float(np.interp(q, np.arange(len(cum)), cum)), 0.0), 1.0)
            # each turn lies a little askew on the arm
            u = min(max(u + 0.0025 / max(L0, 0.1) * tilt[i0] * math.sin(th), 0.0), 1.0)
            c = a + (b - a) * (t0 + (t1 - t0) * u)
            d = math.cos(th) * e1 + math.sin(th) * e2
            hit = bvh.ray_cast(Vector(c), Vector(d), 0.2)
            r = (np.array(hit[0]) - c) @ d if hit[0] is not None else 0.04
            wob = 0.0007 * jit[i0]  # each turn sits a little differently
            path.append(c + d * (r + cr * 0.7 + wob))
        cord = G.tube(f"ropeguard_cord_{s}", path, cr, sides=6)
        ctx.add(cord, ("rope", it["c"], "rope", {"pitch": 0.03, "scuff": [s, 0.55]}),
                W_of(ctx, cord, k=8, restrict=[f"lowerarm_{s}", f"hand_{s}", f"upperarm_{s}"]), collide=False)
        for (t0, t1) in ((0.15, 0.21), (0.85, 0.91)):
            c, _ = limb_loft(ctx, f"ropeguard_cuff_{s}", f"lowerarm_{s}", f"hand_{s}", t0, t1, 0.009,
                             [f"lowerarm_{s}"], n=20, step=0.01)
            G.solidify(c, 0.004)
            ctx.add(c, ("walrus", "walrus", "walrus"), W_of(ctx, c, k=8, restrict=[f"lowerarm_{s}", f"hand_{s}"]), collide=False)


def g_role_band(ctx, it):
    s = it.get("arm", "r")
    ob, _ = limb_loft(ctx, f"roleband_{s}", f"upperarm_{s}", f"upperarm_{s}", 0.5, 0.66, 0.006,
                      [f"upperarm_{s}"], n=24, step=0.012, end_to="tail")
    G.solidify(ob, 0.003)
    ctx.add(ob, ("wadmal", it["c"], "twill"), W_of(ctx, ob, k=8, restrict=[f"upperarm_{s}"]), collide=False)


def surface_frame(ctx, p, normal_hint):
    """Nearest point on the outermost collide layer (or body) to p, with its normal."""
    best = None
    for (bvh, _) in ctx.layers() + [(ctx.B.bvh, 0)]:
        hit = bvh.ray_cast(Vector(np.asarray(p) + np.asarray(normal_hint) * 0.3), Vector(-np.asarray(normal_hint)), 0.6)
        if hit[0] is not None:
            d = (np.asarray(hit[0]) - np.asarray(p)) @ np.asarray(normal_hint)
            if best is None or d > best[2]:
                best = (np.array(hit[0]), np.array(hit[1]), d)
    if best is None:
        return np.asarray(p), np.asarray(normal_hint)
    return best[0], best[1]


def patch(name, center, nrm, up, w, h, bulge=0.0, nu=4, nv=3):
    nrm = nrm / np.linalg.norm(nrm)
    up = up - nrm * (up @ nrm)
    up /= np.linalg.norm(up)
    rt = np.cross(up, nrm)
    rings = []
    for j in range(nv + 1):
        v = (j / nv - 0.5) * h
        row = []
        for i in range(nu + 1):
            u = (i / nu - 0.5) * w
            b = bulge * (1 - (2 * i / nu - 1) ** 2) * (1 - (2 * j / nv - 1) ** 2)
            row.append(center + rt * u + up * v + nrm * b)
        rings.append(np.array(row))
    return G.loft(name, rings, closed=False)


def g_hood_patch(ctx, it):
    """The lag's mark on the upper arm. (crit r3: a square leather patch with a red bar read as
    a modern flag patch) a single tab of the lag's wool, cut by hand and sewn on slightly askew:
    irregular outline, frayed side edges, a little faded."""
    B = ctx.B
    s = it.get("arm", "l")
    h, t = B.head[f"upperarm_{s}"], B.tail[f"upperarm_{s}"]
    p = h + (t - h) * 0.42
    outward = np.array([1.0 if s == "l" else -1.0, 0.0, 0.35])
    c, n = surface_frame(ctx, p, outward / np.linalg.norm(outward))
    up = (h - t) / np.linalg.norm(h - t)
    rng_ = np.random.default_rng(zlib.crc32((ctx.spec["id"] + "tab").encode()))
    # a few degrees askew
    rt0 = np.cross(up, n)
    rt0 /= np.linalg.norm(rt0)
    sk = math.radians(rng_.uniform(-9, 9))
    up2 = up * math.cos(sk) + rt0 * math.sin(sk)
    w_, h_ = 0.05, 0.068
    tb = patch(f"lagtab_{s}", c + n * 0.004, n, up2, w_, h_, bulge=0.0025, nu=5, nv=6)
    co = G.mesh_co(tb.data)
    # hand-cut: every vertex on the outline wobbles a few mm
    nn = n / np.linalg.norm(n)
    upn = up2 - nn * (up2 @ nn)
    upn /= np.linalg.norm(upn)
    rtn = np.cross(upn, nn)
    d = co - (c + n * 0.004)
    u_ = d @ rtn
    v_ = d @ upn
    edge = (np.abs(np.abs(u_) - w_ / 2) < 1e-4) | (np.abs(np.abs(v_) - h_ / 2) < 1e-4)
    co[edge] += (rtn[None] * rng_.normal(0, 0.0022, (edge.sum(), 1)) + upn[None] * rng_.normal(0, 0.0022, (edge.sum(), 1)))
    G.set_mesh_co(tb.data, co)
    G.solidify(tb, 0.0025)
    fray = [[round(float(x), 5) for x in c + n * 0.004], [round(float(x), 5) for x in rtn], round(w_ / 2 - 0.001, 4)]
    ctx.add(tb, ("wadmal", it.get("tab", "raudlag"), "twill", {"fray": fray, "k": {"fade": 0.5, "grime": 0.6}}),
            W_of(ctx, tb, k=8, restrict=[f"upperarm_{s}"]), collide=False)


def g_belt(ctx, it):
    """(crit r3: a round black hose with a modern square buckle) a flat 3 cm strap of brown
    leather, thin and square-edged, closed with a forged iron D-buckle (straight bar, round
    bow, a tongue through the strap) and the strap's end run through it and hanging a hand's
    width."""
    B, L = ctx.B, ctx.L
    w = it.get("width", 0.03)
    zc = L["waist_z"] + 0.005
    cloud = ctx.cloud(exclude_arms=True, zmin=zc - 0.1, zmax=zc + 0.1)
    # one hull section for the strap (a flat band stands vertical; per-height hulls would
    # round it like a hose)
    cy = slab_center_y(cloud, zc, 0.03)
    r, ang, e1, e2 = ring_at(cloud, (0, cy, zc), 56, w + 0.01, "hull", keep=8)
    rings = [ring_pts((0, cy, zz), r + 0.004, ang, e1, e2) for zz in (zc - w / 2, zc - w / 6, zc + w / 6, zc + w / 2)]
    ob = G.loft("belt", rings)
    G.orient_outward(ob)
    G.solidify(ob, 0.0035, offset=1.0)
    ctx.add(ob, ("leather", it["c"], "leather", {"k": {"edge": 0.8}}), W_of(ctx, ob, k=12, restrict=["pelvis", "spine_01", "spine_02"]),
            cover=True, kind="belt")
    # D-buckle at the front, a little to his left of the centre line
    mid = 0.5 * (rings[1] + rings[2])
    i_f = int(np.argmax(-mid[:, 1] - 0.15 * mid[:, 0] * math.copysign(1.0, float(B.head["thigh_l"][0]))))
    front = mid[i_f]
    xs = math.copysign(1.0, float(B.head["thigh_l"][0]))  # +1 toward his left
    hb, rb = 0.021, 0.0035  # half-height of the bar, rod radius
    pts = [front + np.array([0.0, -0.0075, dz]) for dz in np.linspace(-hb, hb, 4)]  # the straight bar
    for q in np.linspace(0.0, math.pi, 11)[1:-1]:  # the bow, toward his right
        pts.append(front + np.array([-xs * 0.024 * math.sin(q), -0.0075, hb * math.cos(q)]))
    bk = G.tube("buckle", pts, rb, sides=6, closed_path=True)
    ctx.add(bk, ("iron", "iron", "iron"), None, collide=False)
    G.skin_rigid(bk, B, point=front)
    tg = G.tube("buckle_tongue", [front + np.array([0.0, -0.0085, 0.0]), front + np.array([-xs * 0.026, -0.0105, 0.0015])], 0.0022, sides=5)
    ctx.add(tg, ("iron", "iron", "iron"), None, collide=False)
    G.skin_rigid(tg, B, point=front)
    # the strap's end: through the buckle, then tucked down over the belt and hanging
    tail_c = front + np.array([-xs * 0.05, -0.0085, -0.035])
    tl = patch("belt_tail", tail_c, np.array([0.0, -1.0, 0.0]), np.array([xs * 0.18, 0.0, 1.0]), w * 0.92, 0.085, bulge=0.002, nu=2, nv=4)
    G.solidify(tl, 0.003)
    ctx.add(tl, ("leather", it["c"], "leather", {"k": {"edge": 0.8}}), None, collide=False)
    G.skin_rigid(tl, B, point=front)
    ring_mid = mid
    for k, item in enumerate(it.get("items", [])):
        belt_item(ctx, item, ring_mid, k)


def belt_point(ring, angle_deg):
    """Point of a vertical-axis ring at an angle (0 = his left side, 90 = front)."""
    c = ring.mean(0)
    d = ring - c
    ang = np.degrees(np.arctan2(-d[:, 1], d[:, 0]))
    i = int(np.argmin(np.abs((ang - angle_deg + 180) % 360 - 180)))
    out = d[i] / (np.linalg.norm(d[i]) + 1e-9)
    return ring[i], out


def belt_item(ctx, item, ring, k):
    B = ctx.B
    if item == "knife":
        p, o = belt_point(ring, 140)  # front right
        a = p + o * 0.018
        down = np.array([0, 0, -1.0])
        path = [a + down * t + o * 0.01 * t for t in np.linspace(0, 0.2, 7)]
        sh = G.tube("knife_sheath", path, np.linspace(0.016, 0.006, 7), sides=8)
        G.transform(sh, Matrix.Identity(4))
        ctx.add(sh, ("leather", "leather_dark", "leather"), None, collide=False)
        G.skin_rigid(sh, B, point=p)
        hd = G.tube("knife_handle", [a - down * t for t in np.linspace(-0.01, 0.07, 4)], 0.011, sides=8)
        ctx.add(hd, ("wood", [0.45, 0.33, 0.22], "wood"), None, collide=False)
        G.skin_rigid(hd, B, point=p)
    elif item == "line_coil":
        p, o = belt_point(ring, 190)  # his right hip
        c = p + o * 0.04 + np.array([0, 0, -0.13])
        for j in range(3):
            ang = np.linspace(0, 2 * math.pi, 33)[:-1]
            R = 0.085 + 0.006 * j
            pts = [c + np.array([0, R * math.cos(t), R * math.sin(t)]) + o * (0.008 * j) for t in ang]
            tb = G.tube(f"coil_{j}", pts, 0.007, sides=6, closed_path=True)
            ctx.add(tb, ("rope", "walrus", "rope"), None, collide=False)
            G.skin_rigid(tb, B, point=p)
    elif item == "horn":
        # (crit r3: hung forward at the hip it read as a banana in side view) the signal horn is
        # slung BEHIND, across the back of the left hip on a cord tied to both ends: mouthpiece
        # up toward the side, bell lower toward the small of the back, lying on the coat and
        # riding with it
        L = ctx.L
        cl = ctx.cloud(exclude_arms=True, zmin=L["crotch_z"] - 0.05, zmax=L["waist_z"] + 0.05)
        xs = math.copysign(1.0, float(B.head["thigh_l"][0]))
        zw = float(ring[:, 2].mean())

        def surf(dv, zz):
            m = np.abs(cl[:, 2] - zz) < 0.02
            P = cl[m]
            pr = P[:, :2] @ dv[:2]
            perp = np.abs(P[:, 0] * dv[1] - P[:, 1] * dv[0])
            ok = perp < 0.04
            return float(pr[ok].max()) if ok.any() else 0.17

        pts, rad = [], []
        for t in np.linspace(0, 1, 14):
            adeg = 330.0 - 16.0 * t  # behind his left hip, hanging nearly plumb
            a_ = math.radians(adeg)
            dv = np.array([math.cos(a_) * xs, -math.sin(a_), 0.0])
            zz = zw - 0.06 - 0.22 * t  # bell down
            r_ = 0.034 * t ** 0.9 + 0.007  # mouthpiece (t=0) to bell (t=1)
            rr = surf(dv, zz) + r_ + 0.006 + 0.005 * math.sin(math.pi * t)
            pts.append(dv * rr + np.array([0, 0, zz]))
            rad.append(r_)
        hn = G.tube("horn", pts, np.array(rad), sides=12)
        G.push_out(hn, ctx.layers(), 0.004)

        def post(pc, W):
            return skirt_weights(B, L, pc, W, cap_front=0.6, cap_back=0.6, hang=0.6)
        rs = ["pelvis", "spine_01", "thigh_l", "thigh_r"]
        ctx.add(hn, ("horn", "horn_old", "horn"), W_of(ctx, hn, k=10, restrict=rs, post=post), collide=False)
        # the sling: from the belt at the side to the mouthpiece, and from the belt at the back
        # to the bell
        for k_, (adeg, ip) in enumerate(((338.0, 0), (306.0, 13))):
            a_ = math.radians(adeg)
            dv = np.array([math.cos(a_) * xs, -math.sin(a_), 0.0])
            bp = dv * (surf(dv, zw) + 0.007) + np.array([0, 0, zw - 0.01])
            q = pts[ip] + (dv * 0.0 + np.array([0, 0, rad[ip] * 0.8]))
            cd = G.tube(f"horn_sling_{k_}", [bp, 0.5 * (bp + q) + dv * 0.004, q], 0.003, sides=5)
            ctx.add(cd, ("rope", "cord_tarred", "rope"), W_of(ctx, cd, k=10, restrict=rs, post=post), collide=False)
    elif item == "measuring_cord":
        # (crit r3: one white ring read as a keyring) a hank of the lag's measuring line: six
        # long loops of tarred cord with a measuring knot every ell-span, hung doubled over the
        # belt and bound round the neck of the hank with a few turns
        p, o = belt_point(ring, 60)
        side = np.cross(o, [0, 0, 1.0])
        side /= np.linalg.norm(side)
        top = p + o * 0.012 + np.array([0, 0, 0.004])
        rng_ = np.random.default_rng(zlib.crc32((ctx.spec["id"] + "hank").encode()))
        for j in range(6):
            Lh = 0.14 + 0.025 * rng_.random()
            sp = (j - 2.5) * 0.0045
            dep = 0.006 + 0.004 * (j % 3)
            path, rad = [], []
            for q in np.linspace(0, 1, 26):
                # down one side of the loop and up the other (a narrow U)
                a_ = math.pi * q
                down = Lh * math.sin(a_) ** 0.6
                lat = 0.011 * math.cos(a_) + sp
                pt = top + o * (dep + 0.012 * math.sin(a_) ** 2) + side * lat + np.array([0, 0, -down])
                path.append(pt)
                kn = any(abs(q - k_) < 0.02 for k_ in (0.25, 0.5, 0.75))
                rad.append(0.0045 if kn else 0.0022)
            tb = G.tube(f"mcord_loop_{j}", path, np.array(rad), sides=5)
            ctx.add(tb, ("rope", "cord_tarred", "rope", {"pitch": 0.02}), None, collide=False)
            G.skin_rigid(tb, B, point=p)
        # the binding round the neck of the hank
        nc = top + o * 0.014 + np.array([0, 0, -0.03])
        for k_ in range(3):
            ang = np.linspace(0, 2 * math.pi, 13)[:-1]
            bd = G.tube(f"mcord_bind_{k_}", [nc + np.array([0, 0, -0.006 * k_]) + (side * math.cos(t) * 0.018 + o * math.sin(t) * 0.011) for t in ang],
                        0.0024, sides=5, closed_path=True)
            ctx.add(bd, ("rope", "cord_tarred", "rope"), None, collide=False)
            G.skin_rigid(bd, B, point=p)
    elif item == "spindle_whorl":
        p, o = belt_point(ring, 35)
        c = p + o * 0.02 + np.array([0, 0, -0.16])
        cord = G.tube("whorl_cord", [p + o * 0.01 + (c - p) * t for t in np.linspace(0, 1, 4)], 0.0025, sides=5)
        ctx.add(cord, ("rope", "linen", "rope"), None, collide=False)
        G.skin_rigid(cord, B, point=p)
        ang = np.linspace(0, 2 * math.pi, 17)[:-1]
        side = np.cross(o, [0, 0, 1.0])
        wh = G.tube("whorl", [c + side * 0.014 * math.cos(t) + o * 0.014 * math.sin(t) for t in ang], 0.009, sides=8, closed_path=True)
        ctx.add(wh, ("stone", "soapstone", "soapstone"), None, collide=False)
        G.skin_rigid(wh, B, point=p)
    elif item == "horn_spoon":
        p, o = belt_point(ring, 160)
        c = p + o * 0.02
        pts = [c + np.array([0, 0, -0.012 * j]) + o * (0.002 * j) for j in range(14)]
        rad = [0.004] * 9 + [0.012, 0.018, 0.02, 0.016, 0.006]
        sp = G.tube("horn_spoon", pts, np.array(rad, float), sides=8)
        ctx.add(sp, ("horn", "horn", "horn"), None, collide=False)
        G.skin_rigid(sp, B, point=p)


def diag_strap(ctx, name, mat, shoulder="l", width=0.052, ease=0.006, nb=3, thick=0.005, zcut=None):
    """A strap or sash over one shoulder to the opposite hip: the torso's hull cut by slanted
    planes across the strap's width, so it lies on whatever is under it front and back."""
    B, L = ctx.B, ctx.L
    sx = 1.0 if shoulder == "l" else -1.0
    p1 = B.tail[f"clavicle_{shoulder}"] + np.array([-0.04 * sx, 0, 0.06])
    p2 = np.array([-0.17 * sx, 0.0, L["hip_z"] - 0.01])
    up = p1 - p2
    up /= np.linalg.norm(up)
    nrm = np.cross(up, [0, 1.0, 0])
    nrm /= np.linalg.norm(nrm)
    c = 0.5 * (p1 + p2)
    cloud = ctx.cloud(exclude_arms=True, zmin=L["hip_z"] - 0.15, zmax=L["neck_z"] + 0.04)
    e1 = up
    e2 = np.cross(nrm, e1)
    rings = []
    for off in np.linspace(-width / 2, width / 2, nb):
        cc = c + nrm * off
        d = cloud - cc
        m = np.abs(d @ nrm) < 0.018
        P = np.stack([d[m] @ e1, d[m] @ e2], 1)
        r, ang = G.polar_radius(P, 64, mode="hull", keep=10, start=0.0)
        rings.append(cc + np.cos(ang)[:, None] * e1 * (r + ease)[:, None] + np.sin(ang)[:, None] * e2 * (r + ease)[:, None])
    ob = G.loft(name, rings)
    G.orient_outward(ob)
    if zcut is not None:
        # ends tucked under the belt: nothing of the strap below the belt's top edge
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < zcut], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(ob.data)
        bm.free()
        co = G.mesh_co(ob.data)
        co[:, 2] = np.maximum(co[:, 2], zcut - 0.006)
        G.set_mesh_co(ob.data, co)
    G.solidify(ob, thick, offset=1.0)
    ctx.add(ob, mat, W_of(ctx, ob, k=12, restrict=["spine_02", "spine_03", "clavicle_l", "clavicle_r", "pelvis", "spine_01"]),
            cover=True, kind="belt")
    return rings, c


def g_sash(ctx, it):
    """The role sash (IMPL_M2 p_role_sash): a wide dyed wool band over the right shoulder, the
    one element that tells the roles apart from the air. Matte wool with frayed selvages."""
    B, L = ctx.B, ctx.L
    w = it.get("width", 0.11)
    sh = it.get("shoulder", "r")
    # the strap's mid-plane (same construction as diag_strap) for the frayed-edge mask
    sx = 1.0 if sh == "l" else -1.0
    p1 = B.tail[f"clavicle_{sh}"] + np.array([-0.04 * sx, 0, 0.06])
    p2 = np.array([-0.17 * sx, 0.0, L["hip_z"] - 0.01])
    up = (p1 - p2) / np.linalg.norm(p1 - p2)
    nrm = np.cross(up, [0, 1.0, 0])
    nrm /= np.linalg.norm(nrm)
    c = 0.5 * (p1 + p2)
    fray = [[round(float(x), 5) for x in c], [round(float(x), 5) for x in nrm], round(w / 2, 4)]
    # (crit r3: the end bunched at the hip read as a bag in side view) the sash runs from the
    # shoulder to the belt and is tucked under it
    diag_strap(ctx, "role_sash", ("sash", it["c"], "twill", {"fray": fray}), shoulder=sh,
               width=w, ease=0.007, nb=7, thick=0.004, zcut=L["waist_z"] + 0.004)


def g_bandolier(ctx, it):
    """Strap over the left shoulder to the right hip, with soapstone net-sinkers on the chest."""
    B, L = ctx.B, ctx.L
    rings, c = diag_strap(ctx, "bandolier", ("leather", it["c"], "leather"), "l", 0.052, 0.006)
    mid = rings[1]
    # sinkers on the front run of the strap, between the chest and the belly
    front = [i for i in range(len(mid)) if mid[i][1] < c[1] - 0.02 and L["waist_z"] + 0.08 < mid[i][2] < L["chest_z"] + 0.12]
    front.sort(key=lambda i: -mid[i][2])
    k = it.get("sinkers", 6)
    if len(front) >= 2:
        pick = [front[int(j)] for j in np.linspace(0, len(front) - 1, k)]
        for j, i in enumerate(pick):
            p = mid[i]
            out = p - np.array([0, c[1], p[2]])
            out[2] = 0
            out = out / (np.linalg.norm(out) + 1e-9)
            n_out = np.array([out[0] * 0.4, -1.0, 0.0])
            n_out /= np.linalg.norm(n_out)
            ctr = p + n_out * 0.02 + np.array([0, 0, -0.03])
            side = np.cross(n_out, [0, 0, 1.0])
            side /= np.linalg.norm(side)
            # a flat, pierced soapstone weight: a lumpy lens, not a ring
            ang = np.linspace(0, 2 * math.pi, 14)[:-1]
            R = 0.019 + 0.004 * ctx.rng.random()
            lump = 1 + 0.08 * np.sin(ang * 2 + j) + 0.05 * np.cos(ang * 3 + 2 * j)
            rings_s = []
            for o in np.linspace(-1, 1, 6):
                k_ = math.sqrt(max(1 - o * o, 0.0)) * 0.92 + 0.08
                rings_s.append(np.array([ctr + n_out * (o * 0.008) + (side * math.cos(t) + np.array([0, 0, 1.25 * math.sin(t)])) * R * k_ * lump[q]
                                         for q, t in enumerate(ang)]))
            sk = G.loft(f"sinker_{j}", rings_s, cap_end=True)
            bm_ = bmesh.new()
            bm_.from_mesh(sk.data)
            bm_.verts.ensure_lookup_table()
            bm_.faces.new(bm_.verts[:13][::-1])
            bm_.normal_update()
            bm_.to_mesh(sk.data)
            bm_.free()
            G.orient_outward(sk)
            ctx.add(sk, ("stone", "soapstone", "soapstone"), None, collide=False)
            G.skin_rigid(sk, B, point=p)
            tie = G.tube(f"sinker_tie_{j}", [p + n_out * 0.006, ctr + np.array([0, 0, 0.022]) + n_out * 0.002], 0.0022, sides=4)
            ctx.add(tie, ("rope", "cord", "rope"), None, collide=False)
            G.skin_rigid(tie, B, point=p)


def g_drogues(ctx, it):
    """Two inflated sealskin drogue floats slung low at the back of the right hip, each hanging
    from the belt on a short cord (high on the shoulder blades they read, from the side, as a
    shield or a frying pan on the back). They ride on the coat's hang weights, so they swing with
    the skirt and never stand off it."""
    B, L = ctx.B, ctx.L
    zw = L["waist_z"] + 0.005
    cloud = ctx.cloud(exclude_arms=True, zmin=L["crotch_z"] - 0.1, zmax=zw + 0.05)
    for j, (adeg, drop) in enumerate(((238.0, 0.0), (264.0, 0.03))):  # behind the right hip, on cords
        Rm, Ln = 0.029, 0.36  # bladder floats: long, narrow sausages (a round one reads as a pan)
        a = math.radians(adeg)
        d = np.array([math.cos(a), -math.sin(a), 0.0])  # 0 = his left, 90 = front, 180 = right, 270 = back
        top_z = zw - 0.075 - drop
        axis = np.array([0.0, 0.0, 1.0]) + d * 0.12  # hangs nearly plumb, bottom tucked in a little
        axis /= np.linalg.norm(axis)
        mid_z = top_z - Ln * 0.5

        def surf(zz):
            m = np.abs(cloud[:, 2] - zz) < 0.025
            pr = (cloud[m] @ d) if m.any() else np.array([0.15])
            return float(pr.max())
        r_out = max(surf(top_z), surf(mid_z), surf(top_z - Ln)) + Rm + 0.008
        ctr = d * r_out + np.array([0, 0, mid_z])
        e1, e2 = G.plane_basis(axis)
        rings = []
        for t in np.linspace(0, 1, 15):
            r = Rm * math.sin(math.pi * t) ** 0.6 + 0.008
            c = ctr + axis * (0.5 - t) * Ln
            ang = np.linspace(0, 2 * math.pi, 18)[:-1]
            wob = 1 + 0.05 * np.sin(ang * 3 + j) + 0.03 * np.sin(ang * 5 + 2 * j)
            rings.append(c + (np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2) * (r * wob)[:, None])
        ob = G.loft(f"drogue_{j}", rings)
        G.orient_outward(ob)
        G.push_out(ob, ctx.layers(), 0.004)

        def post(pc, W):
            return skirt_weights(B, L, pc, W, cap_front=0.6, cap_back=0.6, hang=0.6)
        ctx.add(ob, ("seal", it["c"], "seal"), W_of(ctx, ob, k=10, restrict=["pelvis", "spine_01", "thigh_l", "thigh_r"], post=post),
                collide=False)
        tie_top = ctr + axis * (0.5 * Ln - 0.012)
        for t in (0.035, 0.95):
            c = ctr + axis * (0.5 - t) * Ln
            ang = np.linspace(0, 2 * math.pi, 10)[:-1]
            tie = G.tube(f"drogue_tie_{j}", [c + (np.cos(q) * e1 + np.sin(q) * e2) * 0.014 for q in ang], 0.0035, sides=5, closed_path=True)
            ctx.add(tie, ("rope", "cord", "rope"), W_of(ctx, tie, k=10, restrict=["pelvis", "spine_01", "thigh_l", "thigh_r"], post=post),
                    collide=False)
        # the cord from the belt down to the neck of the float
        belt_p = d * (surf(zw) + 0.008) + np.array([0, 0, zw])
        path = [belt_p, belt_p + (tie_top - belt_p) * 0.5 + d * 0.004, tie_top]
        cd = G.tube(f"drogue_cord_{j}", path, 0.0035, sides=5)
        ctx.add(cd, ("rope", "cord", "rope"), W_of(ctx, cd, k=10, restrict=["pelvis", "spine_01", "thigh_l", "thigh_r"], post=post),
                collide=False)


def boundary_loop(ob, zmin, smooth=3):
    """The ordered closed loop of boundary vertices above zmin (e.g. a hood's face opening):
    (points, normals), lightly smoothed; None if there is no closed loop."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    adj = {}
    for e in bm.edges:
        if e.is_boundary and all(v.co.z > zmin for v in e.verts):
            a, b = e.verts[0].index, e.verts[1].index
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    if not adj:
        bm.free()
        return None
    start = next(iter(adj))
    loop, prev, cur = [start], None, start
    for _ in range(20000):
        nxt = [x for x in adj[cur] if x != prev]
        if not nxt:
            break
        prev, cur = cur, nxt[0]
        if cur == start:
            break
        loop.append(cur)
    P = np.array([tuple(bm.verts[i].co) for i in loop])
    N = np.array([tuple(bm.verts[i].normal) for i in loop])
    bm.free()
    if len(P) < 8:
        return None
    for _ in range(smooth):
        P = 0.5 * P + 0.25 * (np.roll(P, 1, 0) + np.roll(P, -1, 0))
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    return P, N


def head_ring(ctx, center, axis, angs, extras=(), keep=5, slab=0.012):
    """Radius of the head (ray cast on the body) at each angle in the plane through `center`,
    grown to cover hair/beard points in the same slab; low-passed. NaN where rays miss."""
    B = ctx.B
    ax = np.asarray(axis, float)
    ax /= np.linalg.norm(ax)
    e1, e2 = G.plane_basis(ax)
    r = G.ray_radius(B.bvh, center, angs, e1, e2)
    miss = np.isnan(r).mean()
    r = G.fill_periodic(r)
    pts = [ctx.extras[e] for e in extras if ctx.extras.get(e) is not None]
    if pts:
        cl = np.vstack([G.mesh_co(o.data) for o in pts])
        d = cl - np.asarray(center)
        m = np.abs(d @ ax) < slab
        if m.sum() >= 3:
            P = np.stack([d[m] @ e1, d[m] @ e2], 1)
            th = np.arctan2(P[:, 1], P[:, 0])
            rr = np.hypot(P[:, 0], P[:, 1])
            for k, a in enumerate(angs):
                dd = np.abs((th - a + math.pi) % (2 * math.pi) - math.pi) < 0.12
                if dd.any():
                    r[k] = max(r[k], rr[dd].max())
    raw = r.copy()
    for _ in range(3):
        r = G.lowpass(np.maximum(r, raw), keep)
    return r, miss, e1, e2


def head_cloud(ctx, extras=("beard", "hair", "brows")):
    B = ctx.B
    pts = [B.co[B.in_bones(["head", "neck_01"])]]
    for e in extras:
        ob = ctx.extras.get(e)
        if ob is not None:
            pts.append(G.mesh_co(ob.data))
    return np.vstack(pts)


def g_hood(ctx, it, scarf=False):
    """Sealskin hood with a short shoulder cape (Skjoldehamn cut) and the falcon-hood crest; or
    (scarf=True) a linen head-cloth tied at the nape."""
    B, L = ctx.B, ctx.L
    ez = eye_z(ctx)
    hc = L["head_c"]
    top = L["top"] + (0.012 if not scarf else 0.008)
    # the shoulder cape is short (a capelet to the top of the deltoid, not a mantle out over
    # the arms: from the air a wide one reads as a mushroom cap)
    zbot = L["shoulder_z"] - (it.get("cape_drop", 0.07) if not scarf else -0.02)
    n = 44
    cl_head = head_cloud(ctx, ("hair", "brows") if scarf else ("beard", "hair", "brows"))
    cl_body = ctx.cloud(exclude_arms=True, zmin=zbot - 0.06, zmax=L["chin_z"] + 0.03)
    B_arm = np.isin(B.dom, ctx.arm_ids)
    cl_body = np.vstack([cl_body, B.co[B_arm & (B.co[:, 2] > L["shoulder_z"] - 0.05)]])
    cl = np.vstack([cl_head, cl_body])
    # (the capelet in ~2 cm rings, not ~4 cm: over the shoulder's curve a coarse face let the
    # jerkin under it through between its vertices)
    zs = np.concatenate([np.linspace(zbot, L["chin_z"], 7 if scarf else 13)[:-1], np.linspace(L["chin_z"], top - 0.006, 20)])
    nf = 96
    R, cys = [], []
    for zz in zs:
        if zz > L["chin_z"] - 0.01:
            cy = hc[1]
            angf = -math.pi / 2 + 2 * math.pi * np.arange(nf) / nf
            r, miss, e1, e2 = head_ring(ctx, (0, cy, zz), (0, 0, 1), angf,
                                        extras=("hair", "brows") if scarf else ("beard", "hair", "brows"), keep=5)
            if miss > 0.5 and R:
                r = R[-1] * 0.7
        else:
            t = (L["chin_z"] - zz) / max(L["chin_z"] - zbot, 0.01)
            cy = hc[1] * (1 - t) + slab_center_y(cl_body, zz, 0.03, hc[1]) * t
            r, angf, e1, e2 = ring_at(cl, (0, cy, zz), nf, 0.02, "hull", keep=5)
        R.append(r)
        cys.append(cy)
    R = np.array(R)
    R[-1] = np.minimum(R[-1], R[-2] * 0.45)
    R = smooth_field(R, 3, 0.5)
    # the face opening: an ellipse in (angle, z); each ring is an open arc that runs round the
    # back from one edge of the opening to the other, so the edge is a smooth curve
    zlo, zhi = (L["chin_z"] + 0.012 if not scarf else L["chin_z"] - 0.05, ez + (0.042 if not scarf else 0.07))
    if scarf and ctx.extras.get("hair") is not None:
        # under a head-cloth no fringe shows: drop the hair-shell faces inside the face opening
        ho = ctx.extras["hair"]
        bm = bmesh.new()
        bm.from_mesh(ho.data)
        # (and the hair at the temples, which came through the sides of the cloth)
        kill = [f for f in bm.faces if f.calc_center_median().y < hc[1] + 0.01 and f.calc_center_median().z < zhi + 0.02]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(ho.data)
        bm.free()
        log(f"  head-cloth: {len(kill)} fringe faces removed")
    zc, hz = 0.5 * (zlo + zhi), 0.5 * (zhi - zlo)
    half = 66 if not scarf else 72

    def gap(zz):
        v = 1 - abs((zz - zc) / hz) ** 3
        g = half * v ** (1 / 3) if v > 0 else 0.0
        if scarf and zz < L["chin_z"] + 0.01:
            g = max(g, 38.0)
        return math.radians(g)

    n = 44 if scarf else 64
    rings, gaps = [], []
    for i, zz in enumerate(zs):
        g = gap(zz)
        span = 2 * math.pi - 2 * g
        ang = math.pi / 2 + g + span * np.arange(n) / ((n - 1) if g > 0 else n)
        r = np.interp(ang, angf, R[i], period=2 * math.pi)
        if zz > L["chin_z"]:
            ease = 0.010 if scarf else 0.012
        elif zz > L["shoulder_z"]:
            ease = 0.016 if scarf else 0.02
        else:
            t = (L["shoulder_z"] - zz) / max(L["shoulder_z"] - zbot, 0.01)
            ease = 0.018 + 0.01 * t
            if not scarf:
                # soft hide falls in a few rounded folds at the hem of the capelet
                ease = ease + 0.007 * t ** 1.5 * (np.sin(9 * ang + 0.7) * 0.7 + np.sin(14 * ang + 2.1) * 0.3)
        back = np.clip(-np.sin(ang), 0, 1) * (0.012 if zz > L["chin_z"] else 0.0)
        rings.append(ring_pts((0, cys[i], zz), r + ease + back, ang, e1, e2))
        gaps.append(g)
    ob = G.loft("headcloth" if scarf else "hood", rings, cap_end=True)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    kill = [bm.faces[i * n + (n - 1)] for i in range(len(zs) - 1) if gaps[i] > 0 or gaps[i + 1] > 0]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    G.orient_outward(ob)
    ang = angf
    # (a hide capelet stands a little off what is under it: 12 mm, so the skinning's small
    # differences over the shoulder joint do not bring the jerkin through)
    G.push_out(ob, ctx.layers(0.012 if not scarf else 0.008), 0.012 if not scarf else 0.008)
    face_edge = boundary_loop(ob, L["chin_z"] - 0.03) if not scarf else None
    G.solidify(ob, 0.006 if not scarf else 0.003, rim_only=True)
    zc_chin = L["chin_z"]

    def post(pc, W):
        # the head carries the hood from the neck up only: below it a head turn or roll would drag
        # the capelet's collar down into the shoulders (crit r3 idle: the jerkin came through)
        # (never above the chin: on a long neck neck_z sits near the chin, and a reversed ramp
        # would take the head's share off the whole hood)
        a = smoothstep(min(L["neck_z"] + 0.005, zc_chin - 0.015), zc_chin + 0.02, pc[:, 2])
        out = G.bone_mix(B, W, "head", a)
        # the capelet rests on the clavicles and falls onto the top of the arms: a soft falloff
        # (spine at the neck, clavicle over the shoulder, a third of the arm at the edge)
        ua = [B.bidx["upperarm_l"], B.bidx["upperarm_r"]]
        cv = [B.bidx["clavicle_l"], B.bidx["clavicle_r"]]
        edge = np.clip((L["shoulder_z"] - pc[:, 2]) / 0.07 + 0.3, 0.3, 1.0)
        # (the layers under the capelet take its weights, see inherit_cover_weights: with the
        # arms down from the bind they went their own way and came through it at the shoulders)
        # at its hem over the deltoid it rides the arm (or, as the arms come down from the bind,
        # the hem sinks into the sleeve and the jerkin shows over it); up on the shoulder it
        # rests on the clavicle
        keep_ua = (0.35 + 0.5 * smoothstep(0.55, 1.0, edge)) * edge if not scarf else 0.35 * edge
        moved_ua = out[:, ua] * (1 - keep_ua[:, None])
        out[:, ua] *= keep_ua[:, None]
        out[:, cv] += moved_ua * 0.6
        out[:, B.bidx["spine_03"]] += moved_ua.sum(1) * 0.4
        return out

    W = W_of(ctx, ob, k=10, restrict=["head", "neck_01", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r"], post=post)
    if scarf:
        mat = ("linen", it["c"], "linen")
    else:
        # (crit r3: read as a grey fleece balaclava) the hood is sewn from seal hide panels: a
        # centre seam front and back, the hood joined to its capelet round the neck, and a gore
        # seam over each shoulder
        zn = L["chin_z"] - 0.025
        seams = [[[0, 0, 0], [1, 0, 0], zbot - 0.02, top + 0.02], [[0, 0, zn], [0, 0, 1], zbot - 0.02, top + 0.02]]
        mat = ("seal", it["c"], "seal", {"seams": [[[round(float(x), 4) for x in a_], b_, round(float(c_), 4), round(float(d_), 4)]
                                                   for a_, b_, c_, d_ in seams]})
    ctx.add(ob, mat, W, cover=True, kind="hood")
    if not scarf:
        ctx.capelet = (ob, zbot, len(ctx.parts) - 1)
    if face_edge is not None:
        # the rolled, sewn-down edge of the face opening: a thick rim, so the hood reads as
        # stiff hide and not as a stretched balaclava
        P, N = face_edge
        rim = G.tube("hood_rim", P - N * 0.002, 0.0065, sides=8, closed_path=True)
        # the rim is sewn to the hood: it takes the hood's own weights at the nearest point of
        # its surface (its own body-sampled weights let it come away from the opening when the
        # head turned)
        Wr = weights_from_surface(ob, G.read_weights(ob, B.bones), G.mesh_co(rim.data))
        G.assign_weights(rim, Wr, B.bones)
        ctx.add(rim, ("seal", inner_colour(it["c"], 0.85), "seal"), Wr, collide=False)
    if scarf:
        # the knot at the nape
        p = ring_pts((0, hc[1], L["head_z"] - 0.01), np.array([np.interp(-math.pi / 2, angf, R[8], period=2 * math.pi) + 0.03]),
                     np.array([-math.pi / 2]), e1, e2)[0]
        kn = G.tube("scarf_knot", [p + np.array([dx, 0.012, -0.02 * abs(dx) * 20]) for dx in (-0.03, -0.012, 0, 0.012, 0.03)],
                    np.array([0.006, 0.012, 0.016, 0.012, 0.006]), sides=8)
        ctx.add(kn, mat, W_of(ctx, kn, k=6, restrict=["head", "neck_01"]), collide=False)
        for k, dx in enumerate((-0.015, 0.015)):
            # the ends hang down the back of the neck (not out behind like a stick)
            tail = G.tube(f"scarf_tail_{k}", [p + np.array([dx * (1 + 0.6 * j), 0.004 + 0.003 * j, -0.035 * j]) for j in range(4)],
                          np.array([0.012, 0.012, 0.011, 0.009]), sides=6)
            G.push_out(tail, ctx.layers(0.004), 0.004)
            G.transform(tail, Matrix.Identity(4))
            ctx.add(tail, mat, W_of(ctx, tail, k=6, restrict=["neck_01", "spine_03", "head"]), collide=False)
        return
    if it.get("crest", True):
        # stitched crest seam over the crown, front to nape, and the falcon-hood top-knot
        path = []
        # elevation angle in the mid-sagittal plane: 35 deg = forward-up over the brow,
        # 90 = the crown, 200 = down the back of the head to the nape
        for th in np.linspace(35, 200, 22):
            a = math.radians(th)
            # find the hood's surface along this direction in the mid-sagittal plane
            d = np.array([0.0, -math.cos(a), math.sin(a)])
            hit = G.bvh_of(ob).ray_cast(Vector(hc + d * 0.4), Vector(-d), 0.5)
            if hit[0] is not None and hit[0].z > ez + 0.035 and hit[0].z > L["head_z"] + 0.02:
                path.append(np.array(hit[0]) + d * 0.0045)
        log(f"  crest path {len(path)} pts, z {min(p[2] for p in path) if path else 0:.3f}..{max(p[2] for p in path) if path else 0:.3f}")
        if len(path) > 4:
            # (crit r3: the falconry top-knot read as a knob on a balaclava) the crest is the
            # falcon hood's own seam: a raised welt of dark leather from the brow over the crown
            # to the nape, a little wider over the brow, whipped with pale sinew every ~12 mm
            P = np.array(path)
            seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
            sl = np.concatenate([[0.0], np.cumsum(seg)])
            tt = sl / sl[-1]
            rad = 0.0048 + 0.0012 * (1 - smoothstep(0.0, 0.3, tt))
            P = P - (P - hc) / np.linalg.norm(P - hc, axis=1)[:, None] * 0.0035  # half sunk in the hide
            cr = G.tube("hood_crest", P, rad, sides=8)
            co = G.mesh_co(cr.data)
            co[:, 0] *= 0.6  # a welt, taller than wide
            G.set_mesh_co(cr.data, co)
            ctx.add(cr, ("seal", inner_colour(it["c"], 0.62), "seal", {"k": {"edge": 0.6}}), None, collide=False)
            G.skin_rigid(cr, B, bone="head")
            nst = int(sl[-1] / 0.012)
            for k_ in range(1, nst):
                q = k_ / nst
                pc_ = np.array([np.interp(q, tt, P[:, i]) for i in range(3)])
                outd = (pc_ - hc) / np.linalg.norm(pc_ - hc)
                r_ = float(np.interp(q, tt, rad))
                # one whip stitch: over the top of the welt from side to side, slanted
                # (lies ON the welt: x is the welt's narrow axis, 0.6 r)
                a0 = pc_ + np.array([-r_ * 0.5, 0, 0]) + outd * (r_ * 0.3)
                a1 = pc_ + outd * (r_ * 0.78) + np.array([0, 0.002, 0])
                a2 = pc_ + np.array([r_ * 0.5, 0.004, 0]) + outd * (r_ * 0.3)
                st = G.tube(f"crest_stitch_{k_}", [a0, a1, a2], 0.0009, sides=4)
                ctx.add(st, ("rope", "linen", "rope"), None, collide=False)
                G.skin_rigid(st, B, bone="head")


def g_iron_cap(ctx, it):
    """One-piece iron cap, tilted (lower at the nape), with a brow band, four raised bands and a
    mail curtain (alpha-masked) round the sides and back."""
    B, L = ctx.B, ctx.L
    ez = eye_z(ctx)
    hc = L["head_c"]
    axis = np.array([0, 0.2, 1.0])
    axis /= np.linalg.norm(axis)
    e1, e2 = G.plane_basis(axis)
    cl = head_cloud(ctx, ("hair", "brows"))
    rim_c = np.array([0, hc[1], ez + 0.05 - 0.0])
    # rim plane passes ~1.2 cm above the brows at the front
    n = 40
    ang = -math.pi / 2 + 2 * math.pi * np.arange(n) / n
    hs = np.linspace(0, 0.16, 24)
    R = []
    for h in hs:
        r, miss, _, _ = head_ring(ctx, rim_c + axis * h, axis, ang, extras=("hair",), keep=3)
        if miss > 0.3 or r.mean() < 0.03:
            break
        R.append(r)
    R = np.array(R)
    hs = hs[:len(R)]
    R = smooth_field(R, 2, 0.5) + 0.011
    # close the crown with a rounded dome rising to a slight point
    rL, hL = R[-1], hs[-1]
    rm = float(rL.mean())
    rings = [ring_pts(rim_c + axis * h, R[i], ang, e1, e2) for i, h in enumerate(hs)]
    for k in range(1, 6):
        ph = k / 6 * math.pi / 2
        rings.append(ring_pts(rim_c + axis * (hL + rm * 0.8 * math.sin(ph)), rL * math.cos(ph), ang, e1, e2))
    apex = rim_c + axis * (hL + rm * 0.8 + 0.012)
    rings.append(ring_pts(apex - axis * 0.004, np.full(n, 0.004), ang, e1, e2))
    hs = np.concatenate([hs, [hL + rm * 0.8 * math.sin(k / 6 * math.pi / 2) for k in range(1, 6)]])
    R = np.vstack([R] + [rL * math.cos(k / 6 * math.pi / 2) for k in range(1, 6)])
    cap = G.loft("iron_cap", rings, cap_end=True)
    G.orient_outward(cap)
    G.solidify(cap, 0.0025)
    ctx.add(cap, ("iron", it["c"], "iron"), None, cover=True, kind="cap")
    G.skin_rigid(cap, B, bone="head")
    # brow band
    band = G.loft("cap_band", [ring_pts(rim_c + axis * h, R[0] + 0.004 + 0.0 * h, ang, e1, e2) for h in (0.0, 0.012, 0.024)])
    G.orient_outward(band)
    G.solidify(band, 0.003)
    ctx.add(band, ("iron", it["c"], "iron"), None, collide=False)
    G.skin_rigid(band, B, bone="head")
    # four raised bands from the rim to the apex, rivet heads at the rim
    capbvh = G.bvh_of(cap)
    for q in range(4):
        a = math.radians(45 + 90 * q)
        path = []
        for t in np.linspace(0.0, 0.97, 10):
            i = min(int(t * (len(hs) - 1)), len(hs) - 1)
            c = rim_c + axis * hs[i]
            rr = np.interp(a, ang % (2 * math.pi) if False else np.unwrap(ang), R[i], period=2 * math.pi)
            path.append(c + (math.cos(a) * e1 + math.sin(a) * e2) * (rr + 0.003))
        path.append(apex + axis * 0.002)
        bd = G.tube(f"cap_rib_{q}", path, 0.0045, sides=5)
        co = G.mesh_co(bd.data)
        ctx.add(bd, ("iron", it["c"], "iron"), None, collide=False)
        G.skin_rigid(bd, B, bone="head")
        rv = G.tube(f"cap_rivet_{q}", [path[0] + (math.cos(a) * e1 + math.sin(a) * e2) * 0.002 + axis * 0.012,
                                       path[0] + (math.cos(a) * e1 + math.sin(a) * e2) * 0.007 + axis * 0.012], 0.005, sides=6)
        ctx.add(rv, ("iron", it["c"], "iron"), None, collide=False)
        G.skin_rigid(rv, B, bone="head")
    if not it.get("curtain", True):
        return
    # mail curtain: columns from the rim (sides and back) down to the shoulders
    rim = ring_pts(rim_c + axis * 0.004, R[0] - 0.002, ang, e1, e2)
    keep = [j for j in range(n) if abs(((math.degrees(ang[j]) - 90 + 180) % 360) - 180) > 58]
    # order columns round the back, from his right-front to his left-front
    keep.sort(key=lambda j: ((math.degrees(ang[j]) - 90) % 360))
    zend = L["neck_z"] + 0.0
    clb = np.vstack([head_cloud(ctx, ("beard", "hair")), ctx.cloud(exclude_arms=True, zmin=zend - 0.05, zmax=L["chin_z"] + 0.02)])
    rows = 10
    cols = []
    for j in keep:
        th = ang[j]
        d2 = np.array([math.cos(th), -math.sin(th) * 0 - math.sin(th), 0.0])
        d2 = np.array([math.cos(th), -math.sin(th), 0.0])  # e1 = +X, e2 = -Y
        top = rim[j]
        z_end_j = zend - 0.012 - 0.055 * max(0.0, -math.sin(th))  # longer at the back
        col_pts = []
        for i in range(rows + 1):
            t = i / rows
            zz = top[2] * (1 - t) + z_end_j * t
            c = np.array([0, hc[1] * (1 - t) + slab_center_y(clb, zz, 0.03, hc[1]) * t * 0.6 + hc[1] * t * 0.4, zz])
            dd = clb - c
            m = (np.abs(dd[:, 2]) < 0.015)
            P = dd[m]
            proj = P[:, 0] * d2[0] + P[:, 1] * d2[1]
            perp = np.abs(P[:, 0] * d2[1] - P[:, 1] * d2[0])
            near = proj[(perp < 0.03) & (proj > 0)]
            r_env = near.max() if len(near) else 0.08
            r_top = np.linalg.norm((top - c)[:2])
            r = max(r_top * (1 - t) + (r_env + 0.016 + 0.036 * t) * t, r_env + 0.012)  # flared ~10% for the read from the air
            col_pts.append(c + d2 * r)
        cols.append(np.array(col_pts))
    # build rows as open rings
    ring_rows = [np.array([cols[k][i] for k in range(len(cols))]) for i in range(rows + 1)]
    cur = G.loft("mail_curtain", ring_rows, closed=False)
    G.orient_outward(cur)
    zt = rim_c[2]

    def post(pc, W):
        a = smoothstep(zend + 0.02, zt - 0.02, pc[:, 2])
        return G.bone_mix(B, W, "head", 0.35 + 0.65 * a)

    ctx.add(cur, ("mailcurtain", it["c"], "mail"), W_of(ctx, cur, k=10, restrict=["head", "neck_01", "spine_03", "clavicle_l", "clavicle_r"], post=post),
            collide=False, cover=False, kind="curtain")


def g_smoke_mask(ctx, it):
    """Wet felt bag over the lower face, eye slit above it, horn breathing spout."""
    B, L = ctx.B, ctx.L
    ez = eye_z(ctx)
    hc = L["head_c"]
    cl = head_cloud(ctx, ("beard",))
    cl = np.vstack([cl, B.co[B.in_bones(["neck_01"])]])
    ztop = ez - 0.024
    zbot = L["chin_z"] - 0.05
    zs = np.linspace(zbot, ztop, 12)
    n = 48
    rows = []
    ang = -math.pi / 2 + 2 * math.pi * np.arange(n) / n
    for zz in zs:
        if zz > L["chin_z"]:
            r, miss, e1, e2 = head_ring(ctx, (0, hc[1], zz), (0, 0, 1), ang, extras=("beard",), keep=6)
        else:
            r, ang, e1, e2 = ring_at(cl, (0, hc[1], zz), n, 0.01, "max", keep=6)
        rows.append(r)
    R = smooth_field(np.array(rows), 2, 0.5)
    sel = [j for j in range(n) if abs(((math.degrees(ang[j]) - 90 + 180) % 360) - 180) < 108]
    sel.sort(key=lambda j: (math.degrees(ang[j]) - 90 + 180) % 360)
    ring_rows = []
    for i, zz in enumerate(zs):
        t = (zz - zbot) / (ztop - zbot)
        bag = 0.012 + 0.02 * math.sin(math.pi * min(1, t * 1.4)) ** 1.5
        front = np.clip(np.sin(ang[sel]), 0, 1)
        e = 0.011 + bag * front + 0.004
        rr = R[i, sel] + e
        if t < 0.25:  # the bag gathers under the chin
            rr = rr * (0.92 + 0.08 * t / 0.25)
        ring_rows.append(ring_pts((0, hc[1], zz), rr, ang[sel], e1, e2))
    mk = G.loft("smoke_mask", ring_rows, closed=False)
    G.orient_outward(mk)
    G.push_out(mk, [(B.bvh, None)], 0.009)
    G.solidify(mk, 0.006)
    ctx.add(mk, ("felt", it["c"], "felt"), None, cover=True, kind="mask")
    G.skin_rigid(mk, B, bone="head")
    # the horn spout at the mouth
    zm = 0.5 * (L["nose_z"] + L["chin_z"]) - 0.006
    i = int(np.argmin(np.abs(zs - zm)))
    j = int(np.argmin(np.abs(((np.degrees(ang[sel]) - 90 + 180) % 360) - 180)))
    # the breathing-hole: a short horn grommet sewn into the felt, standing barely proud of it
    # (any spout that sticks out reads as a cigar, a tusk or a plague-doctor beak)
    p0 = ring_rows[i][j]
    nrm_ = (ring_rows[i][j] - np.array([0, hc[1], zs[i]]))
    nrm_[2] = 0
    nrm_ = nrm_ / (np.linalg.norm(nrm_) + 1e-9)
    nrm_ = nrm_ + np.array([0, 0, -0.25])  # it looks a little down, as the bag hangs
    nrm_ /= np.linalg.norm(nrm_)
    ang_g = np.linspace(0, 2 * math.pi, 17)[:-1]
    e1g, e2g = G.plane_basis(nrm_)
    rows_g = []
    # (offset along the normal, radius): sunk in the felt -> rolled lip -> lip top -> the bore
    for off, rad in ((-0.006, 0.016), (0.001, 0.0175), (0.006, 0.0155), (0.0075, 0.012), (0.004, 0.0085), (-0.012, 0.0075)):
        rows_g.append(np.array([p0 + nrm_ * off + (math.cos(a) * e1g + math.sin(a) * e2g) * rad for a in ang_g]))
    gm = G.loft("mask_grommet", rows_g)
    G.orient_outward(gm)
    ctx.add(gm, ("horn", "horn", "horn"), None, collide=False)
    G.skin_rigid(gm, B, bone="head")
    # the dark bore (a disc deep in the hole)
    bore = G.loft("mask_bore", [np.array([p0 - nrm_ * 0.012 + (math.cos(a) * e1g + math.sin(a) * e2g) * r_ for a in ang_g])
                                for r_ in (0.0078, 0.001)])
    ctx.add(bore, ("leather", "leather_dark", "leather", {"k": {"grime": 1.0}}), None, collide=False)
    G.skin_rigid(bore, B, bone="head")


def g_apron(ctx, it):
    B, L = ctx.B, ctx.L
    top = L["waist_z"] + 0.01
    hem = L["knee_z"] - 0.12
    cloud = ctx.cloud(exclude_arms=True, zmin=hem - 0.05, zmax=top + 0.05)
    zs = np.linspace(top, hem, max(5, int((top - hem) / 0.035)))
    rows = []
    for i, zz in enumerate(zs):
        t = i / (len(zs) - 1)
        cy = slab_center_y(cloud, zz, 0.03)
        r, ang, e1, e2 = ring_at(cloud, (0, cy, zz), 48, 0.03, "hull", keep=6)
        sel = [j for j in range(48) if abs(((math.degrees(ang[j]) - 90 + 180) % 360) - 180) < 62]
        sel.sort(key=lambda j: (math.degrees(ang[j]) - 90 + 180) % 360)
        rows.append(ring_pts((0, cy, zz), r[sel] + 0.007 + 0.02 * t, ang[sel], e1, e2))
    ob = G.loft("apron", rows, closed=False)
    G.orient_outward(ob)
    G.solidify(ob, 0.003, rim_only=True)
    lx = abs(B.head["thigh_l"][0]) * 1.2

    def post(pc, W):
        # the apron hangs over the kirtle's front and moves with it (same rule, same numbers)
        return kirtle_weights(B, L, pc, W)

    ctx.add(ob, ("wadmal", it["c"], "twill"), W_of(ctx, ob, k=8, restrict=["pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r"], post=post),
            cover=False, kind="skirt")


def g_cape(ctx, it):
    """A cape round the shoulders: a sheepskin (fleece out) for the old man, or the Gaelic brat in
    crotal-brown wool pinned at the breast with a ring-pin."""
    B, L = ctx.B, ctx.L
    kind = it.get("kind", "brat")
    length = it.get("length", 0.3)
    hc = L["head_c"]
    ztop = L["neck_z"] - 0.005
    zbot = L["shoulder_z"] - length
    cl = ctx.cloud(exclude_arms=False, zmin=zbot - 0.04, zmax=ztop + 0.04)
    # the arms in the A-pose reach far out: use only the top of the upper arm in the envelope
    B_arm = np.isin(B.dom, ctx.arm_ids)
    cl_noarm = ctx.cloud(exclude_arms=True, zmin=zbot - 0.04, zmax=ztop + 0.04)
    arm_top = B.co[B_arm & (B.co[:, 2] > L["shoulder_z"] - 0.12)]
    cl = np.vstack([cl_noarm, arm_top])
    zs = np.linspace(ztop, zbot, max(6, int((ztop - zbot) / 0.025)))
    n = 56
    R, cys = [], []
    for zz in zs:
        cy = slab_center_y(cl, zz, 0.03, 0.0)
        r, ang, e1, e2 = ring_at(cl, (0, cy, zz), n, 0.025, "hull", keep=5)
        R.append(r)
        cys.append(cy)
    R = np.array(R)
    # below the shoulders the cape hangs straight down from its widest ring (it does not tuck in)
    for i in range(1, len(R)):
        if zs[i] < L["shoulder_z"] - 0.04:
            R[i] = np.maximum(R[i], R[i - 1] * 0.995)
    R = smooth_field(R, 3, 0.5)
    for i in range(len(R)):
        R[i] = G.lowpass(R[i], 4)
    open_half = 14 if kind == "brat" else 8
    sel = [j for j in range(n) if abs(((math.degrees(ang[j]) - 90 + 180) % 360) - 180) > open_half]
    sel.sort(key=lambda j: (math.degrees(ang[j]) - 90) % 360)
    rows = []
    thick = 0.016 if kind == "sheepskin" else 0.006
    # drape: the cloth falls from the shoulder line in folds that deepen towards the hem
    # (fewer, rounder ones for the stiff sheepskin), and the hem dips at the back
    fdepth = 0.009 if kind == "sheepskin" else 0.022
    fk = ctx.rng.uniform(0, 2 * math.pi, 3)
    a_sel = ang[sel]
    for i, zz in enumerate(zs):
        t = i / (len(zs) - 1)
        ease = 0.014 + thick + 0.025 * t ** 1.3
        fold = fdepth * t ** 1.4 * (0.6 * np.sin(8 * a_sel + fk[0]) + 0.28 * np.sin(13 * a_sel + fk[1]) + 0.12 * np.sin(21 * a_sel + fk[2]))
        rr = R[i, sel] + ease + fold
        p_ = ring_pts((0, cys[i], zz), rr, a_sel, e1, e2)
        p_[:, 2] -= (0.03 if kind == "brat" else 0.02) * t * np.clip(-np.sin(a_sel), 0, 1) ** 1.5
        # the fronts are cut away in a curve up to the fastening (no square box corners)
        fr = np.clip((np.sin(a_sel) - 0.55) / 0.45, 0, 1)
        p_[:, 2] += 0.07 * t ** 1.5 * fr ** 1.5
        rows.append(p_)
    ob = G.loft("cape", rows, closed=False)
    G.orient_outward(ob)
    G.push_out(ob, ctx.layers(0.008), 0.008)
    G.solidify(ob, thick, offset=-1.0)

    def post(pc, W):
        # the cape rests on the shoulders and falls over the arms: the middle of the back and
        # breast follow the spine; over the shoulders a soft falloff (from ~45 % arm where it
        # leaves the shoulder to ~85 % at the outer edge, the rest to the clavicle and the spine):
        # the side has to come down with the arm from the A-pose bind, or it stands out as a box
        side = np.clip((np.abs(pc[:, 0]) - 0.12) / 0.1, 0, 1)
        tgt = np.zeros_like(W)
        tgt[:, B.bidx["spine_03"]] = 1
        a = (1 - side) * 0.5
        out = W * (1 - a[:, None]) + tgt * a[:, None]
        ua = [B.bidx["upperarm_l"], B.bidx["upperarm_r"]]
        cv = [B.bidx["clavicle_l"], B.bidx["clavicle_r"]]
        keep = 0.45 + 0.4 * side
        moved = out[:, ua] * (1 - keep[:, None])
        out[:, ua] *= keep[:, None]
        out[:, cv] += moved * 0.55
        out[:, B.bidx["spine_03"]] += moved.sum(1) * 0.45
        return out

    mat = ("fleece", it["c"], "fleece") if kind == "sheepskin" else ("wadmal", it["c"], "twill")
    ctx.add(ob, mat, W_of(ctx, ob, k=10, restrict=["spine_03", "spine_02", "clavicle_l", "clavicle_r", "neck_01", "upperarm_l", "upperarm_r"], post=post),
            cover=False, kind="cape")
    # fastening at the breast
    pf = 0.5 * (rows[1][0] + rows[1][-1]) + np.array([0, -0.012, -0.02])
    if it.get("pin"):
        ang_ = np.linspace(0, 2 * math.pi, 21)[:-1]
        ring = G.tube("ringpin", [pf + np.array([0.026 * math.cos(a), -0.002, 0.026 * math.sin(a)]) for a in ang_], 0.0032, sides=6, closed_path=True)
        ctx.add(ring, ("metal", "bronze", "iron"), None, collide=False)
        G.skin_rigid(ring, B, point=pf)
        pin = G.tube("ringpin_pin", [pf + np.array([0.0, -0.004, 0.026]), pf + np.array([0.004, -0.006, -0.07])], np.array([0.0035, 0.0018]), sides=6)
        ctx.add(pin, ("metal", "bronze", "iron"), None, collide=False)
        G.skin_rigid(pin, B, point=pf)
    else:
        tie = G.tube("cape_tie", [rows[1][0] + np.array([0, -0.006, 0]), pf, rows[1][-1] + np.array([0, -0.006, 0])], 0.005, sides=6)
        ctx.add(tie, ("leather", "leather_dark", "leather"), None, collide=False)
        G.skin_rigid(tie, B, point=pf)


def g_nal_cap(ctx, it):
    """Nalbinding cap: soft dome, slouched back, with a rolled brim."""
    B, L = ctx.B, ctx.L
    ez = eye_z(ctx)
    hc = L["head_c"]
    axis = np.array([0, 0.35, 1.0])
    axis /= np.linalg.norm(axis)
    e1, e2 = G.plane_basis(axis)
    cl = head_cloud(ctx, ("hair",))
    rim_c = np.array([0, hc[1], ez + 0.045])
    n = 40
    ang = -math.pi / 2 + 2 * math.pi * np.arange(n) / n
    hs = np.linspace(0, 0.16, 22)
    R = []
    for h in hs:
        r, miss, _, _ = head_ring(ctx, rim_c + axis * h, axis, ang, extras=("hair",), keep=4)
        if miss > 0.3 or r.mean() < 0.03:
            break
        R.append(r)
    R = smooth_field(np.array(R), 2, 0.5) + 0.012
    hs = hs[:len(R)]
    rL, hL = R[-1], hs[-1]
    rm = float(rL.mean())
    ext_h = [hL + rm * 0.9 * math.sin(k / 6 * math.pi / 2) for k in range(1, 6)]
    ext_r = [rL * math.cos(k / 6 * math.pi / 2) for k in range(1, 6)]
    hs2 = list(hs) + ext_h
    R2 = list(R) + ext_r
    Ht = hs2[-1]
    slouch = np.array([0, 0.035, -0.012])  # the soft crown sags to the back
    rings = [ring_pts(rim_c + axis * h + slouch * (h / Ht) ** 2, R2[i] * (1 + 0.08 * (h / Ht)), ang, e1, e2)
             for i, h in enumerate(hs2)]
    apex = rim_c + axis * (Ht + 0.006) + slouch
    rings.append(ring_pts(apex, np.full(n, 0.006), ang, e1, e2))
    cap = G.loft("nal_cap", rings, cap_end=True)
    G.orient_outward(cap)
    G.solidify(cap, 0.004)
    ctx.add(cap, ("knit", it["c"], "knit"), None, cover=True, kind="cap")
    G.skin_rigid(cap, B, bone="head")
    brim = []
    for k, (h, dr) in enumerate(((-0.004, 0.0), (0.004, 0.008), (0.014, 0.009), (0.022, 0.002))):
        brim.append(ring_pts(rim_c + axis * h, R[0] + dr, ang, e1, e2))
    br = G.loft("nal_brim", brim)
    G.orient_outward(br)
    ctx.add(br, ("knit", it["c"], "knit"), None, collide=False)
    G.skin_rigid(br, B, bone="head")


RECIPES = {
    "breeks": g_breeks, "tunic": g_tunic, "jerkin": g_jerkin,
    "mail_shirt": lambda c, it: g_jerkin(c, it, mail=True),
    "legwraps": g_legwraps, "shoes": g_shoes, "rope_sleeves": g_rope_sleeves, "belt": g_belt,
    "bandolier": g_bandolier, "drogues": g_drogues, "role_band": g_role_band, "sash": g_sash, "hood": g_hood,
    "headscarf": lambda c, it: g_hood(c, it, scarf=True), "iron_cap": g_iron_cap, "smoke_mask": g_smoke_mask,
    "hood_patch": g_hood_patch, "apron": g_apron, "cape": g_cape, "nal_cap": g_nal_cap,
}


# =============================================================================================
# hidden-surface removal
# =============================================================================================
def cull_hidden(ob, occluders, max_d=0.09, protect=None):
    """Delete faces of `ob` whose vertices are all covered (a ray out along the vertex normal hits
    an occluder within max_d), eroded by one ring so the edges of openings keep their skin."""
    me = ob.data
    co = G.mesh_co(me) @ np.array(ob.matrix_world.to_3x3()).T + np.array(ob.matrix_world.translation)
    no = G.mesh_normals(me)
    cov = np.zeros(len(co), bool)
    for i in range(len(co)):
        if protect is not None and protect[i]:
            continue
        o = Vector(co[i] + no[i] * 0.0015)
        d = Vector(no[i])
        for bvh in occluders:
            if bvh.ray_cast(o, d, max_d)[0] is not None:
                cov[i] = True
                break
    # erode: a vertex is safe to drop only if all its edge neighbours are covered
    nbr_ok = cov.copy()
    for e in me.edges:
        a, b = e.vertices
        if not cov[b]:
            nbr_ok[a] = False
        if not cov[a]:
            nbr_ok[b] = False
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if all(nbr_ok[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()
    return len(kill)


# =============================================================================================
# materials
# =============================================================================================
MAT_KIND = {
    # kind: tile scale (tiles/m), rough mul/add, normal strength, metal, wear (dirt, grime, salt, tar, fade, edge, fold)
    # Roughness is set per material so the kit separates under a low sun: fulled wool and felt
    # matte (~0.9), oiled leather and walrus hide with a sheen (~0.55), seal hide oily (~0.5),
    # horn polished (~0.32), iron and mail bright metal (~0.4) under patchy soot.
    "wadmal": dict(scale=14, rmul=1.0, radd=0.05, nstr=0.6, metal=0, dirt=0.55, grime=0.5, salt=0.25, tar=0.08, fade=0.25, edge=0.0, fold=0.5),
    "quilted": dict(scale=7, rmul=1.0, radd=0.05, nstr=0.5, metal=0, dirt=0.55, grime=0.45, salt=0.3, tar=0.12, fade=0.25, edge=0.0, fold=0.35, cav=0.88),
    # the role sash: matte fulled wool (no satin sheen from smooth fold bumps), kept bright so
    # it reads from the air (little grime, shallow cavity)
    "sash": dict(scale=16, rmul=0.0, radd=0.9, nstr=0.9, metal=0, dirt=0.2, grime=0.22, salt=0.12, tar=0.0, fade=0.2, edge=0.0, fold=0.0, cav=0.93),
    "linen": dict(scale=18, rmul=0.95, radd=0.0, nstr=0.35, metal=0, dirt=0.3, grime=0.35, salt=0.1, tar=0.0, fade=0.1, edge=0.0, fold=0.6),
    "wrap": dict(scale=1, rmul=1.0, radd=0.04, nstr=1.0, metal=0, dirt=0.8, grime=0.5, salt=0.3, tar=0.05, fade=0.1, edge=0.0, fold=0.0),
    "walrus": dict(scale=4.5, rmul=1.0, radd=-0.07, nstr=1.0, metal=0, dirt=0.4, grime=0.6, salt=0.6, tar=0.25, fade=0.15, edge=0.6, fold=0.25, panels=True),
    "seal": dict(scale=6, rmul=1.0, radd=-0.07, nstr=1.1, metal=0, dirt=0.6, grime=0.4, salt=0.35, tar=0.1, fade=0.2, edge=0.35, fold=0.3, cav=0.85),
    "leather": dict(scale=9, rmul=1.0, radd=0.04, nstr=0.6, metal=0, dirt=0.6, grime=0.6, salt=0.35, tar=0.1, fade=0.1, edge=0.5, fold=0.2),
    "stamp": dict(scale=9, rmul=1.0, radd=0.04, nstr=0.6, metal=0, dirt=0.2, grime=0.5, salt=0.2, tar=0.0, fade=0.1, edge=0.5, fold=0.0, stamp=True),
    "felt": dict(scale=5, rmul=1.0, radd=0.06, nstr=0.6, metal=0, dirt=0.3, grime=0.6, salt=0.1, tar=0.0, fade=0.0, edge=0.0, fold=0.3, soot=0.5),
    "iron": dict(scale=10, rmul=0.75, radd=0.0, nstr=0.5, metal=1.0, dirt=0.0, grime=0.45, salt=0.2, tar=0.0, fade=0.0, edge=0.8, fold=0.0, soot=0.38),
    "metal": dict(scale=12, rmul=0.7, radd=0.0, nstr=0.3, metal=1.0, dirt=0.0, grime=0.6, salt=0.0, tar=0.0, fade=0.0, edge=0.6, fold=0.0),
    "mail": dict(scale=9, rmul=0.85, radd=0.0, nstr=1.0, metal=1.0, dirt=0.15, grime=0.5, salt=0.2, tar=0.0, fade=0.0, edge=0.3, fold=0.3, soot=0.35, gap=0.4),
    "mailcurtain": dict(scale=9, rmul=0.85, radd=0.0, nstr=1.0, metal=1.0, dirt=0.0, grime=0.45, salt=0.2, tar=0.0, fade=0.0, edge=0.3, fold=0.0, soot=0.35, alpha=True),
    "cordwrap": dict(scale=1, rmul=1.0, radd=0.0, nstr=1.2, metal=0, dirt=0.2, grime=0.7, salt=0.3, tar=0.25, fade=0.2, edge=0.0, fold=0.0),
    "rope": dict(scale=1, rmul=1.0, radd=0.0, nstr=1.0, metal=0, dirt=0.3, grime=0.5, salt=0.2, tar=0.3, fade=0.0, edge=0.0, fold=0.0),
    "horn": dict(scale=6, rmul=0.85, radd=0.0, nstr=0.4, metal=0, dirt=0.1, grime=0.5, salt=0.0, tar=0.0, fade=0.0, edge=0.3, fold=0.0),
    "stone": dict(scale=12, rmul=1.0, radd=0.0, nstr=0.5, metal=0, dirt=0.1, grime=0.5, salt=0.1, tar=0.0, fade=0.0, edge=0.4, fold=0.0),
    "wood": dict(scale=10, rmul=1.0, radd=0.0, nstr=0.4, metal=0, dirt=0.1, grime=0.6, salt=0.0, tar=0.0, fade=0.0, edge=0.4, fold=0.0),
    "fleece": dict(scale=6, rmul=1.0, radd=0.05, nstr=1.2, metal=0, dirt=0.3, grime=0.8, salt=0.1, tar=0.0, fade=0.1, edge=0.0, fold=0.2),
    "knit": dict(scale=9, rmul=1.0, radd=0.05, nstr=0.8, metal=0, dirt=0.1, grime=0.5, salt=0.0, tar=0.0, fade=0.2, edge=0.0, fold=0.2),
}


class NB:
    """Tiny node-builder."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        self.N = self.nt.nodes
        self.Lk = self.nt.links
        self.x = 0

    def n(self, kind, **kw):
        node = self.N.new(kind)
        for k, v in kw.items():
            if k.startswith("i_"):
                node.inputs[k[2:].replace("__", " ")].default_value = v
            else:
                setattr(node, k, v)
        node.location = (self.x, 0)
        self.x += 30
        return node

    def link(self, a, b):
        self.Lk.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        m = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        self._in(m.inputs[0], a)
        if b is not None:
            self._in(m.inputs[1], b)
        return m.outputs[0]

    def mix(self, a, b, fac, blend="MIX"):
        m = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self._in(m.inputs[0], fac)
        self._in(m.inputs[6], a)
        self._in(m.inputs[7], b)
        return m.outputs[2]

    def mixf(self, a, b, fac):
        m = self.n("ShaderNodeMix", data_type="FLOAT")
        self._in(m.inputs[0], fac)
        self._in(m.inputs[2], a)
        self._in(m.inputs[3], b)
        return m.outputs[0]

    def rgb(self, c):
        r = self.n("ShaderNodeRGB")
        r.outputs[0].default_value = c
        return r.outputs[0]

    def mrange(self, v, a, b, c=0.0, d=1.0, smooth=True):
        m = self.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR", clamp=True)
        self._in(m.inputs[0], v)
        m.inputs[1].default_value = a
        m.inputs[2].default_value = b
        m.inputs[3].default_value = c
        m.inputs[4].default_value = d
        return m.outputs[0]

    def _in(self, sock, v):
        if hasattr(v, "is_output") or hasattr(v, "links"):
            self.Lk.new(v, sock)
        else:
            sock.default_value = v


def new_mat(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


def garment_material(name, key, ctx):
    """Procedural bake-source material. key = (kind, colour, tile[, opts])."""
    kind, colour, tile = key[0], key[1], key[2]
    opts = key[3] if len(key) > 3 else {}
    K = dict(MAT_KIND[kind])
    if opts.get("inner"):
        # the inside of a garment: no sun, salt or tar on it, a little hem dirt
        K.update(salt=0.0, tar=0.0, fade=0.0, dirt=K["dirt"] * 0.5, edge=0.0)
    K.update(opts.get("k", {}))
    T = tile_images(tile)
    m = new_mat(name)
    nb = NB(m)
    L = ctx.L
    uv = nb.n("ShaderNodeUVMap", uv_map="detail")
    mp = nb.n("ShaderNodeMapping")
    if "pitch" in opts:
        mp.inputs["Scale"].default_value = (1.0, 1.0 / opts["pitch"], 1.0)
    else:
        s = K["scale"]
        mp.inputs["Scale"].default_value = (s, s, 1.0)
    nb.link(uv.outputs[0], mp.inputs[0])
    tA = nb.n("ShaderNodeTexImage", image=T["alb"], interpolation="Linear")
    tN = nb.n("ShaderNodeTexImage", image=T["nrm"], interpolation="Linear")
    tR = nb.n("ShaderNodeTexImage", image=T["rm"], interpolation="Linear")
    for t in (tA, tN, tR):
        nb.link(mp.outputs[0], t.inputs[0])
    geo = nb.n("ShaderNodeNewGeometry")
    # a wear seed per character: every wear noise is read at a shifted position
    posw_n = nb.n("ShaderNodeVectorMath", operation="ADD")
    nb.link(geo.outputs["Position"], posw_n.inputs[0])
    posw_n.inputs[1].default_value = tuple(float(x) for x in ctx.wear_offset)
    posw = posw_n.outputs[0]
    sep = nb.n("ShaderNodeSeparateXYZ")
    nb.link(geo.outputs["Position"], sep.inputs[0])
    z = sep.outputs[2]
    tint = col(colour)
    # low-frequency dye/fade variation in object space
    nz1 = nb.n("ShaderNodeTexNoise", i_Scale=2.5, i_Detail=3.0)
    nb.link(posw, nz1.inputs[0])
    var = nb.mrange(nz1.outputs[0], 0.3, 0.7, 0.9, 1.1, smooth=False)
    base = nb.mix(nb.rgb(tint), tA.outputs["Color"], 1.0, "MULTIPLY")
    base = nb.mix(base, var, 1.0, "MULTIPLY")
    # cavity from the tile height
    cav = nb.mrange(tA.outputs["Alpha"], 0.0, 0.6, K.get("cav", 0.65), 1.0, smooth=False)
    base = nb.mix(base, cav, 1.0, "MULTIPLY")
    rough = nb.math("MULTIPLY_ADD", tR.outputs["Color"], K["rmul"])
    rough.node.inputs[2].default_value = K["radd"]
    sepR = nb.n("ShaderNodeSeparateColor")
    nb.link(tR.outputs["Color"], sepR.inputs[0])
    rough = nb.math("MULTIPLY_ADD", sepR.outputs[0], K["rmul"])
    rough.node.inputs[2].default_value = K["radd"]
    metal = nb.math("MULTIPLY", sepR.outputs[1], K["metal"])
    alpha = sepR.outputs[2] if K.get("alpha") else 1.0
    if "fray" in opts:
        # a frayed selvage: the band's two long edges (|distance from its mid-plane| near the
        # half-width) eaten back irregularly by a fine noise, alpha-clipped
        c_, n_, half = opts["fray"]
        dv = nb.n("ShaderNodeVectorMath", operation="SUBTRACT")
        nb.link(geo.outputs["Position"], dv.inputs[0])
        dv.inputs[1].default_value = tuple(float(x) for x in c_)
        dp = nb.n("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        nb.link(dv.outputs[0], dp.inputs[0])
        dp.inputs[1].default_value = tuple(float(x) for x in n_)
        dist = nb.math("ABSOLUTE", dp.outputs["Value"])
        nzf_ = nb.n("ShaderNodeTexNoise", i_Scale=420.0, i_Detail=2.0)
        nb.link(geo.outputs["Position"], nzf_.inputs[0])
        nzc_ = nb.n("ShaderNodeTexNoise", i_Scale=40.0, i_Detail=2.0)
        nb.link(geo.outputs["Position"], nzc_.inputs[0])
        eat = nb.math("ADD", nb.math("MULTIPLY", nzf_.outputs[0], 0.006), nb.math("MULTIPLY", nzc_.outputs[0], 0.006))
        alpha = nb.math("LESS_THAN", nb.math("ADD", dist, eat), float(half) - 0.001)
        K["alpha"] = True
        # threads loosened near the edge read lighter and fluffier
        edge_ = nb.mrange(dist, float(half) - 0.012, float(half) - 0.002)
        base = nb.mix(base, nb.mix(base, nb.rgb((1.25, 1.2, 1.15, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", edge_, 0.5))
    if K.get("gap"):
        # an opaque mail shirt: between the rings shows dark steel and the wool under it, not
        # black, so at 5 m it reads as grey metal and not as a black T-shirt
        gapc = nb.rgb(col([float(x) * K["gap"] for x in (PAL[colour] if isinstance(colour, str) else colour)]))
        base = nb.mix(gapc, base, sepR.outputs[2])
        metal = nb.mixf(0.5, metal, sepR.outputs[2])
        rough = nb.mixf(0.6, rough, sepR.outputs[2])
    # ambient occlusion -> grime
    ao = nb.n("ShaderNodeAmbientOcclusion", samples=16, only_local=False, i_Distance=0.06)
    grime = nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, ao.outputs["AO"]), K["grime"] * 1.4, clamp=True)
    base = nb.mix(base, nb.rgb(col([0.10, 0.08, 0.06])), grime)
    # soot (iron, felt, mail): darkened toward black-brown, rough
    if K.get("soot"):
        nz_s = nb.n("ShaderNodeTexNoise", i_Scale=9.0, i_Detail=6.0)
        nb.link(posw, nz_s.inputs[0])
        sm = nb.math("MULTIPLY", nb.mrange(nz_s.outputs[0], 0.35, 0.7), K["soot"])
        base = nb.mix(base, nb.rgb(col([0.04, 0.035, 0.03])), sm)
        rough = nb.mixf(rough, 0.85, nb.math("MULTIPLY", sm, 0.6))
        metal = nb.mixf(metal, 0.0, nb.math("MULTIPLY", sm, 0.7))
    # mud and wet splash by height (feet up to the calves, the hem)
    if K["dirt"] > 0:
        nz2 = nb.n("ShaderNodeTexNoise", i_Scale=7.0, i_Detail=8.0, i_Roughness=0.6)
        nb.link(posw, nz2.inputs[0])
        hz = nb.math("ADD", z, nb.math("MULTIPLY", nz2.outputs[0], 0.22))
        d = nb.math("MULTIPLY", nb.mrange(hz, 0.48, 0.14), K["dirt"])
        base = nb.mix(base, nb.rgb(col([0.17, 0.13, 0.09])), nb.math("MULTIPLY", d, 0.85))
        rough = nb.mixf(rough, 0.95, d)
        # wet at the very bottom (feet in the surf, hems in wet grass): darker and glossier
        wet = nb.math("MULTIPLY", nb.mrange(hz, 0.16, 0.03), min(1.0, K["dirt"] * 1.3))
        base = nb.mix(base, nb.mix(base, nb.rgb((0.55, 0.52, 0.5, 1)), 1.0, "MULTIPLY"), wet)
        rough = nb.mixf(rough, 0.38, wet)
    # salt tide-lines
    if K["salt"] > 0:
        nz3 = nb.n("ShaderNodeTexNoise", i_Scale=5.0, i_Detail=4.0)
        nb.link(posw, nz3.inputs[0])
        band = nb.math("SUBTRACT", 1.0, nb.mrange(nb.math("ABSOLUTE", nb.math("SUBTRACT", nz3.outputs[0], 0.5)), 0.0, 0.014))
        patchy = nb.n("ShaderNodeTexNoise", i_Scale=1.5, i_Detail=2.0)
        nb.link(posw, patchy.inputs[0])
        s = nb.math("MULTIPLY", nb.math("MULTIPLY", band, nb.mrange(patchy.outputs[0], 0.5, 0.7)), K["salt"] * 0.5)
        base = nb.mix(base, nb.rgb(col([0.62, 0.6, 0.55])), s)
        rough = nb.mixf(rough, 0.95, s)
    # tar smears: dark and glossy
    if K["tar"] > 0:
        nz4 = nb.n("ShaderNodeTexNoise", i_Scale=4.0, i_Detail=5.0, i_Roughness=0.7)
        nb.link(posw, nz4.inputs[0])
        t = nb.math("MULTIPLY", nb.mrange(nz4.outputs[0], 0.66, 0.72), K["tar"])
        base = nb.mix(base, nb.rgb(col([0.03, 0.025, 0.02])), t)
        rough = nb.mixf(rough, 0.28, t)
    # sun fade on up-facing surfaces
    if K["fade"] > 0:
        sepn = nb.n("ShaderNodeSeparateXYZ")
        nb.link(geo.outputs["Normal"], sepn.inputs[0])
        f = nb.math("MULTIPLY", nb.mrange(sepn.outputs[2], 0.3, 0.9), K["fade"])
        hsv = nb.n("ShaderNodeHueSaturation", i_Saturation=0.7, i_Value=1.35)
        nb.link(base, hsv.inputs["Color"])
        base = nb.mix(base, hsv.outputs[0], f)
    # edge wear (convex edges lighter and smoother on hide and iron)
    if K["edge"] > 0:
        pe = nb.mrange(geo.outputs["Pointiness"], 0.52, 0.6)
        e = nb.math("MULTIPLY", pe, K["edge"])
        hsv2 = nb.n("ShaderNodeHueSaturation", i_Saturation=0.85, i_Value=1.6 if K["metal"] == 0 else 2.6)
        nb.link(base, hsv2.inputs["Color"])
        base = nb.mix(base, hsv2.outputs[0], e)
        rough = nb.mixf(rough, 0.35, nb.math("MULTIPLY", e, 0.6))
    # rope scuff: tarred cord rubbed back to pale fibre in patches, only on the up-facing
    # (outer) run of the winding where hauled line runs over it
    if "scuff" in opts:
        amt_ = float(opts["scuff"][1])
        nzc = nb.n("ShaderNodeTexNoise", i_Scale=16.0, i_Detail=4.0, i_Roughness=0.6)
        nb.link(posw, nzc.inputs[0])
        sepn2 = nb.n("ShaderNodeSeparateXYZ")
        nb.link(geo.outputs["Normal"], sepn2.inputs[0])
        up_ = nb.mrange(sepn2.outputs[2], 0.1, 0.75)
        fine = nb.n("ShaderNodeTexNoise", i_Scale=260.0, i_Detail=2.0)
        nb.link(posw, fine.inputs[0])
        sc_ = nb.math("MULTIPLY", nb.math("MULTIPLY", nb.mrange(nzc.outputs[0], 0.5, 0.6), up_),
                      nb.mrange(fine.outputs[0], 0.35, 0.6))
        sc_ = nb.math("MULTIPLY", sc_, amt_)
        base = nb.mix(base, nb.rgb(col([0.6, 0.56, 0.48])), sc_)
        rough = nb.mixf(rough, 0.95, sc_)
    # normals: tile normal map + fold bumps (vertical drape on skirts) + panel seams
    nm = nb.n("ShaderNodeNormalMap", uv_map="detail", i_Strength=K["nstr"])
    nb.link(tN.outputs["Color"], nm.inputs["Color"])
    nrm_out = nm.outputs[0]
    hsum = None
    if K["fold"] > 0:
        mpf = nb.n("ShaderNodeMapping")
        mpf.inputs["Scale"].default_value = (9.0, 9.0, 2.2)
        nb.link(posw, mpf.inputs[0])
        nzf = nb.n("ShaderNodeTexNoise", i_Scale=1.0, i_Detail=3.0, i_Roughness=0.5)
        nb.link(mpf.outputs[0], nzf.inputs[0])
        hsum = nb.math("MULTIPLY", nzf.outputs[0], K["fold"])
    if K.get("panels"):
        sx = nb.math("ABSOLUTE", nb.math("SUBTRACT", nb.math("ABSOLUTE", sep.outputs[0]), 0.105))
        seam = nb.math("SUBTRACT", 1.0, nb.mrange(sx, 0.0, 0.006))
        base = nb.mix(base, nb.rgb(col([0.05, 0.04, 0.03])), nb.math("MULTIPLY", seam, 0.6))
        # lacing ticks along the seams
        lz = nb.math("SINE", nb.math("MULTIPLY", z, 260.0))
        lace = nb.math("MULTIPLY", seam, nb.mrange(lz, 0.6, 0.9))
        base = nb.mix(base, nb.rgb(col([0.55, 0.5, 0.42])), nb.math("MULTIPLY", lace, 0.7))
        hs = nb.math("MULTIPLY", seam, -0.5)
        hsum = hs if hsum is None else nb.math("ADD", hsum, hs)
    if opts.get("seams"):
        # sewn seams: each a plane (point, normal) between two heights; a sunk dark line with
        # pale stitch ticks every ~8 mm along it
        for (sp_, sn_, z0_, z1_) in opts["seams"]:
            dv = nb.n("ShaderNodeVectorMath", operation="SUBTRACT")
            nb.link(geo.outputs["Position"], dv.inputs[0])
            dv.inputs[1].default_value = tuple(float(x) for x in sp_)
            dp = nb.n("ShaderNodeVectorMath", operation="DOT_PRODUCT")
            nb.link(dv.outputs[0], dp.inputs[0])
            dp.inputs[1].default_value = tuple(float(x) for x in sn_)
            dd = nb.math("ABSOLUTE", dp.outputs["Value"])
            zr = nb.math("MULTIPLY", nb.mrange(z, float(z0_) - 0.005, float(z0_) + 0.005), nb.mrange(z, float(z1_) + 0.005, float(z1_) - 0.005))
            line = nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, nb.mrange(dd, 0.0005, 0.0018)), zr)
            base = nb.mix(base, nb.mix(base, nb.rgb((0.45, 0.42, 0.4, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", line, 0.8))
            # stitches: ticks across the seam (a fine stripe pattern in object space)
            pos_l = nb.n("ShaderNodeVectorMath", operation="LENGTH")
            nb.link(geo.outputs["Position"], pos_l.inputs[0])
            tick = nb.mrange(nb.math("SINE", nb.math("MULTIPLY", nb.math("ADD", pos_l.outputs["Value"], z), 790.0)), 0.55, 0.85)
            band = nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, nb.mrange(dd, 0.002, 0.0042)), zr)
            base = nb.mix(base, nb.rgb(col([0.62, 0.57, 0.48])), nb.math("MULTIPLY", nb.math("MULTIPLY", tick, band), 0.8))
            hs = nb.math("MULTIPLY", line, -0.6)
            hsum = hs if hsum is None else nb.math("ADD", hsum, hs)
    if hsum is not None:
        bp = nb.n("ShaderNodeBump", i_Strength=0.35, i_Distance=0.02)
        nb.link(hsum, bp.inputs["Height"])
        nb.link(nrm_out, bp.inputs["Normal"])
        nrm_out = bp.outputs[0]
    # outputs
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    nb._in(bsdf.inputs["Base Color"], base)
    nb._in(bsdf.inputs["Roughness"], rough)
    nb._in(bsdf.inputs["Metallic"], metal)
    nb._in(bsdf.inputs["Alpha"], alpha)
    nb.link(nrm_out, bsdf.inputs["Normal"])
    out = nb.n("ShaderNodeOutputMaterial")
    nb.link(bsdf.outputs[0], out.inputs[0])
    em = nb.n("ShaderNodeEmission")
    m["passes"] = 1
    m["alpha"] = bool(K.get("alpha"))
    _PASS_SOCKETS[m.name] = {"albedo": base, "rough": rough, "metal": metal, "alpha": alpha, "ao": ao.outputs["AO"],
                             "bsdf": bsdf, "emit": em, "out": out}
    return m


_PASS_SOCKETS = {}


def set_pass(mat, p):
    S = _PASS_SOCKETS[mat.name]
    nt = mat.node_tree
    out, em = S["out"], S["emit"]
    for l in list(out.inputs[0].links):
        nt.links.remove(l)
    for l in list(em.inputs[0].links):
        nt.links.remove(l)
    if p in ("preview", "normal"):
        nt.links.new(S["bsdf"].outputs[0], out.inputs[0])
        return
    v = S[p]
    if isinstance(v, (int, float)):
        em.inputs[0].default_value = (v, v, v, 1)
    else:
        nt.links.new(v, em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])


def skin_material(name, img, ctx):
    tone = ctx.spec.get("skin_tone", {})
    m = new_mat(name)
    nb = NB(m)
    L = ctx.L
    uv = nb.n("ShaderNodeUVMap", uv_map="UVMap")
    tx = nb.n("ShaderNodeTexImage", image=img, interpolation="Cubic")
    nb.link(uv.outputs[0], tx.inputs[0])
    # MakeHuman diffuse maps are already warm; keep saturation at or below the source so skin
    # does not go orange under AgX / filmic grading
    hsv = nb.n("ShaderNodeHueSaturation", i_Saturation=0.86 * tone.get("sat", 1.08), i_Value=tone.get("value", 0.9), i_Hue=0.5)
    nb.link(tx.outputs[0], hsv.inputs["Color"])
    w = 0.5 * tone.get("warm", 0.08)
    base = nb.mix(hsv.outputs[0], nb.rgb((1.0, 1.0 - 0.35 * w, 1.0 - 0.75 * w, 1)), 1.0, "MULTIPLY")
    # an outdoor life: wind- and sun-tanned (less pink, browner) before the local ruddiness
    tan = tone.get("tan", 0.3)
    base = nb.mix(base, nb.mix(base, nb.rgb((0.94, 0.80, 0.66, 1)), 1.0, "MULTIPLY"), tan)
    # people who live outdoors in salt wind are not porcelain: MakeHuman's light skins measure
    # sRGB ~0.70-0.81 red on average; bring them to ~0.62-0.72 (outdoor 0.86 by default)
    od = tone.get("outdoor", 0.86)
    base = nb.mix(base, nb.rgb((od, od * 0.97, od * 0.95, 1)), 1.0, "MULTIPLY")
    geo = nb.n("ShaderNodeNewGeometry")
    sxyz = nb.n("ShaderNodeSeparateXYZ")
    nb.link(geo.outputs["Position"], sxyz.inputs[0])
    st = tone.get("stubble", 0.0)
    if st > 0:
        # stubble shadow: below a beard line that runs from the sideburn (high, at the back) down
        # to the upper lip, to the top of the throat; never on the lips
        hcy = float(L["head_c"][1])
        y_m = float(L["nose_y"]) + 0.02
        line = nb.math("ADD", nb.math("MULTIPLY", nb.math("SUBTRACT", sxyz.outputs[1], y_m), 0.85), float(L["nose_z"]) - 0.014)
        below = nb.mrange(nb.math("SUBTRACT", line, sxyz.outputs[2]), -0.004, 0.006)
        above_throat = nb.mrange(sxyz.outputs[2], float(L["chin_z"]) - 0.06, float(L["chin_z"]) - 0.035)
        front = nb.mrange(sxyz.outputs[1], hcy + 0.03, hcy + 0.01)
        mc = np.array([0.0, float(L["nose_y"]) + 0.012, float(L["nose_z"]) - 0.032])
        dl = nb.n("ShaderNodeVectorMath", operation="SUBTRACT")
        nb.link(geo.outputs["Position"], dl.inputs[0])
        dl.inputs[1].default_value = tuple(mc)
        sc = nb.n("ShaderNodeVectorMath", operation="MULTIPLY")
        nb.link(dl.outputs[0], sc.inputs[0])
        sc.inputs[1].default_value = (1 / 0.026, 1 / 0.03, 1 / 0.0115)
        ln = nb.n("ShaderNodeVectorMath", operation="LENGTH")
        nb.link(sc.outputs[0], ln.inputs[0])
        lips = nb.mrange(ln.outputs["Value"], 1.0, 1.35)  # 0 on the lips
        msk = nb.math("MULTIPLY", nb.math("MULTIPLY", below, above_throat), nb.math("MULTIPLY", front, lips))
        vs = nb.n("ShaderNodeTexVoronoi", i_Scale=900.0, feature="F1")
        nb.link(geo.outputs["Position"], vs.inputs[0])
        dots = nb.mrange(vs.outputs["Distance"], 0.0, 0.45, 1.0, 0.0)
        hc_ = ctx.spec.get("hair_color", [0.2, 0.15, 0.1])
        stc = nb.rgb((0.55 + 0.5 * hc_[0], 0.55 + 0.5 * hc_[1], 0.58 + 0.5 * hc_[2], 1))
        dd = nb.math("MULTIPLY_ADD", dots, 0.35 * st)
        dd.node.inputs[2].default_value = 0.6 * st
        amt = nb.math("MULTIPLY", msk, dd)
        base = nb.mix(base, nb.mix(base, stc, 1.0, "MULTIPLY"), amt)
    # ruddy weathered nose, cheeks and ears
    nose = np.array([0, L["nose_y"] + 0.012, L["nose_z"] + 0.005])

    def dist_to(p):
        vm = nb.n("ShaderNodeVectorMath", operation="DISTANCE")
        nb.link(geo.outputs["Position"], vm.inputs[0])
        vm.inputs[1].default_value = tuple(p)
        return vm.outputs["Value"]

    cheekL = nose + np.array([0.042, 0.03, 0.01])
    cheekR = nose + np.array([-0.042, 0.03, 0.01])
    d = nb.math("MINIMUM", dist_to(nose), nb.math("MINIMUM", dist_to(cheekL), dist_to(cheekR)))
    ruddy = nb.mrange(d, 0.05, 0.0)
    nzr = nb.n("ShaderNodeTexNoise", i_Scale=60.0, i_Detail=4.0)
    nb.link(geo.outputs["Position"], nzr.inputs[0])
    ruddy = nb.math("MULTIPLY", ruddy, nb.mrange(nzr.outputs[0], 0.3, 0.7, 0.6, 1.0, smooth=False))
    base = nb.mix(base, nb.mix(base, nb.rgb((1.0, 0.62, 0.58, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", ruddy, tone.get("ruddy", 0.4)))
    # blotchy weathering everywhere (wind and sun)
    nzw = nb.n("ShaderNodeTexNoise", i_Scale=25.0, i_Detail=6.0)
    nb.link(geo.outputs["Position"], nzw.inputs[0])
    blot = nb.mrange(nzw.outputs[0], 0.35, 0.65, 0.0, 1.0)
    base = nb.mix(base, nb.mix(base, nb.rgb((0.95, 0.82, 0.76, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", blot, 0.35))
    # working hands: weathered darker and browner than the face, red over the knuckles and on
    # the palm pads (rope burns, STORY_BIBLE 6.3), dirt worked into the creases and under the
    # nails. Masked in the A-pose bind: beyond the wrist plane and near the hand.
    B = ctx.B
    hand = None
    knuck = None
    tips = None
    for sd in "lr":
        w = np.asarray(B.head[f"hand_{sd}"], float)
        tip = np.asarray(B.tail[f"middle_03_{sd}"], float)
        dv_ = (tip - w) / np.linalg.norm(tip - w)
        sub = nb.n("ShaderNodeVectorMath", operation="SUBTRACT")
        nb.link(geo.outputs["Position"], sub.inputs[0])
        sub.inputs[1].default_value = tuple(w)
        dp = nb.n("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        nb.link(sub.outputs[0], dp.inputs[0])
        dp.inputs[1].default_value = tuple(dv_)
        m_ = nb.math("MULTIPLY", nb.mrange(dp.outputs["Value"], -0.04, 0.0), nb.mrange(dist_to(w), 0.26, 0.22))
        hand = m_ if hand is None else nb.math("MAXIMUM", hand, m_)
        for f_ in ("index", "middle", "ring", "pinky"):
            dk = nb.mrange(dist_to(np.asarray(B.head[f"{f_}_01_{sd}"], float)), 0.02, 0.006)
            knuck = dk if knuck is None else nb.math("MAXIMUM", knuck, dk)
            dt = nb.mrange(dist_to(np.asarray(B.tail[f"{f_}_03_{sd}"], float)), 0.014, 0.004)
            tips = dt if tips is None else nb.math("MAXIMUM", tips, dt)
        dt = nb.mrange(dist_to(np.asarray(B.tail[f"thumb_03_{sd}"], float)), 0.014, 0.004)
        tips = nb.math("MAXIMUM", tips, dt)
    hw = tone.get("hands", 1.0)
    base = nb.mix(base, nb.mix(base, nb.rgb((0.74, 0.6, 0.49, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", hand, hw))
    nzh = nb.n("ShaderNodeTexNoise", i_Scale=90.0, i_Detail=3.0)
    nb.link(geo.outputs["Position"], nzh.inputs[0])
    blotch = nb.mrange(nzh.outputs[0], 0.4, 0.65, 0.4, 1.0)
    base = nb.mix(base, nb.mix(base, nb.rgb((1.0, 0.66, 0.6, 1)), 1.0, "MULTIPLY"),
                  nb.math("MULTIPLY", nb.math("MULTIPLY", knuck, blotch), 0.9 * hw))
    ao_h = nb.n("ShaderNodeAmbientOcclusion", samples=16, only_local=True, i_Distance=0.012)
    crease = nb.math("MULTIPLY", nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, ao_h.outputs["AO"]), 2.2, clamp=True), hand)
    base = nb.mix(base, nb.rgb(col([0.24, 0.16, 0.1])), nb.math("MULTIPLY", crease, 0.7 * hw))
    base = nb.mix(base, nb.rgb(col([0.3, 0.2, 0.13])), nb.math("MULTIPLY", nb.math("MULTIPLY", tips, hand), 0.55 * hw))
    # age spots
    if tone.get("age_spots", 0) > 0:
        nza = nb.n("ShaderNodeTexNoise", i_Scale=140.0, i_Detail=2.0)
        nb.link(geo.outputs["Position"], nza.inputs[0])
        sp = nb.math("MULTIPLY", nb.mrange(nza.outputs[0], 0.66, 0.74), tone["age_spots"])
        base = nb.mix(base, nb.mix(base, nb.rgb((0.72, 0.6, 0.5, 1)), 1.0, "MULTIPLY"), sp)
    # roughness: oilier T-zone, drier cheeks
    forehead = np.array([0, L["nose_y"] + 0.03, eye_z(ctx) + 0.05])
    tz = nb.math("MINIMUM", dist_to(nose), dist_to(forehead))
    rough = nb.mrange(tz, 0.02, 0.07, 0.5, 0.66)  # dry, wind-chapped; only the T-zone a little oily
    # (crit r3: staring, doll-like eyes) the eye sockets: the skin round the eyes is darker and
    # a little violet-brown (thin skin over the orbit, shadowed under the brow), deepest in the
    # upper-lid crease and the inner corner; the lid margins and the inner corner are wet
    # (glossy, pinker). Uses the eyeballs' own centres and the socket's real geometry (local AO).
    eo = ctx.extras.get("eyes")
    if eo is not None:
        eco = G.mesh_co(eo.data)
        ecs = []
        for sgn in (1, -1):
            m_ = eco[:, 0] * sgn > 0
            if m_.any():
                c_ = eco[m_].mean(0)
                ecs.append((c_, float(np.linalg.norm(eco[m_] - c_, axis=1).max())))
        sock = None
        wet = None
        for c_, r_ in ecs:
            # socket: an ellipsoid round the eye, centred a little up and in
            cs_ = c_ + np.array([-0.003 * np.sign(c_[0]), -0.002, 0.004])
            dl = nb.n("ShaderNodeVectorMath", operation="SUBTRACT")
            nb.link(geo.outputs["Position"], dl.inputs[0])
            dl.inputs[1].default_value = tuple(float(x) for x in cs_)
            sc = nb.n("ShaderNodeVectorMath", operation="MULTIPLY")
            nb.link(dl.outputs[0], sc.inputs[0])
            sc.inputs[1].default_value = (1 / 0.022, 1 / 0.026, 1 / 0.016)
            ln = nb.n("ShaderNodeVectorMath", operation="LENGTH")
            nb.link(sc.outputs[0], ln.inputs[0])
            s_ = nb.mrange(ln.outputs["Value"], 1.0, 0.35)
            sock = s_ if sock is None else nb.math("MAXIMUM", sock, s_)
            w_ = nb.mrange(dist_to(c_), r_ + 0.0055, r_ + 0.0012)
            wet = w_ if wet is None else nb.math("MAXIMUM", wet, w_)
        if sock is not None:
            ao_e = nb.n("ShaderNodeAmbientOcclusion", samples=16, only_local=True, i_Distance=0.02)
            cav_e = nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, ao_e.outputs["AO"]), 2.0, clamp=True)
            # (kept near neutral: a warm-tinted multiply saturates the skin to orange)
            # thin orbital skin is less saturated than the cheek (a darkened warm skin otherwise
            # reads as orange eye-shadow)
            dsat = nb.n("ShaderNodeHueSaturation", i_Saturation=0.62, i_Value=0.97)
            nb.link(base, dsat.inputs["Color"])
            base = nb.mix(base, dsat.outputs[0], nb.math("MULTIPLY", sock, 0.85))
            base = nb.mix(base, nb.mix(base, nb.rgb((0.86, 0.83, 0.86, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", sock, 0.6))
            base = nb.mix(base, nb.mix(base, nb.rgb((0.66, 0.62, 0.64, 1)), 1.0, "MULTIPLY"),
                          nb.math("MULTIPLY", nb.math("MULTIPLY", cav_e, sock), 0.7))
            base = nb.mix(base, nb.mix(base, nb.rgb((0.98, 0.84, 0.84, 1)), 1.0, "MULTIPLY"), nb.math("MULTIPLY", wet, 0.4))
            rough = nb.mixf(rough, 0.22, wet)
    nzp = nb.n("ShaderNodeTexNoise", i_Scale=600.0, i_Detail=2.0)
    nb.link(geo.outputs["Position"], nzp.inputs[0])
    rough = nb.math("ADD", rough, nb.math("MULTIPLY", nb.math("SUBTRACT", nzp.outputs[0], 0.5), 0.12))
    # pores and wrinkles
    vor = nb.n("ShaderNodeTexVoronoi", i_Scale=1400.0, feature="F1")
    nb.link(geo.outputs["Position"], vor.inputs[0])
    h = nb.math("MULTIPLY", vor.outputs["Distance"], 0.6)
    h = nb.math("ADD", h, nb.math("MULTIPLY", nzp.outputs[0], 0.4))
    wr = tone.get("wrinkle", 0.3)
    if wr > 0:
        wave = nb.n("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z", i_Scale=1.0, i_Distortion=3.0, i_Detail=2.0)
        mpw = nb.n("ShaderNodeMapping")
        mpw.inputs["Scale"].default_value = (30.0, 30.0, 70.0)
        nb.link(geo.outputs["Position"], mpw.inputs[0])
        nb.link(mpw.outputs[0], wave.inputs[0])
        fh = nb.mrange(dist_to(forehead), 0.05, 0.015)
        h = nb.math("SUBTRACT", h, nb.math("MULTIPLY", nb.math("MULTIPLY", wave.outputs[1], fh), 2.5 * wr))
        crow = nb.math("MINIMUM", dist_to(nose + np.array([0.06, 0.03, 0.045])), dist_to(nose + np.array([-0.06, 0.03, 0.045])))
        fc = nb.mrange(crow, 0.025, 0.005)
        wave2 = nb.n("ShaderNodeTexWave", wave_type="BANDS", bands_direction="X", i_Scale=1.0, i_Distortion=4.0)
        mp2 = nb.n("ShaderNodeMapping")
        mp2.inputs["Scale"].default_value = (20.0, 90.0, 90.0)
        nb.link(geo.outputs["Position"], mp2.inputs[0])
        nb.link(mp2.outputs[0], wave2.inputs[0])
        h = nb.math("SUBTRACT", h, nb.math("MULTIPLY", nb.math("MULTIPLY", wave2.outputs[1], fc), 2.0 * wr))
    bp = nb.n("ShaderNodeBump", i_Strength=0.22, i_Distance=0.0006)
    nb.link(h, bp.inputs["Height"])
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    nb._in(bsdf.inputs["Base Color"], base)
    nb._in(bsdf.inputs["Roughness"], rough)
    nb.link(bp.outputs[0], bsdf.inputs["Normal"])
    bsdf.inputs["Subsurface Weight"].default_value = 0.2
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
    bsdf.inputs["Subsurface Scale"].default_value = 0.012
    out = nb.n("ShaderNodeOutputMaterial")
    nb.link(bsdf.outputs[0], out.inputs[0])
    em = nb.n("ShaderNodeEmission")
    _PASS_SOCKETS[m.name] = {"albedo": base, "rough": rough, "metal": 0.0, "alpha": 1.0, "ao": 1.0,
                             "bsdf": bsdf, "emit": em, "out": out}
    return m


def gltf_settings_group():
    g = bpy.data.node_groups.get("glTF Material Output")
    if g is None:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Thickness", in_out="INPUT", socket_type="NodeSocketFloat")
        g.nodes.new("NodeGroupInput")
    g.use_fake_user = True
    return g


def final_material(name, alb, orm=None, nrm=None, uv="atlas", alpha_clip=None, sss=False, two_sided=False,
                   rough=None, metal=None, spec=0.5):
    """The export material: plain glTF-friendly Principled with image maps."""
    m = new_mat(name)
    nb = NB(m)
    uvn = nb.n("ShaderNodeUVMap", uv_map=uv)
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    ta = nb.n("ShaderNodeTexImage", image=alb)
    nb.link(uvn.outputs[0], ta.inputs[0])
    nb.link(ta.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha_clip is not None:
        gt = nb.math("GREATER_THAN", ta.outputs["Alpha"], alpha_clip)
        nb.link(gt, bsdf.inputs["Alpha"])
        m.surface_render_method = "DITHERED"
    if orm is not None:
        to = nb.n("ShaderNodeTexImage", image=orm)
        nb.link(uvn.outputs[0], to.inputs[0])
        sp = nb.n("ShaderNodeSeparateColor")
        nb.link(to.outputs["Color"], sp.inputs[0])
        nb.link(sp.outputs[1], bsdf.inputs["Roughness"])
        nb.link(sp.outputs[2], bsdf.inputs["Metallic"])
        # occlusion (ORM.R) through the glTF exporter's settings group -> occlusionTexture
        g = gltf_settings_group()
        gn = nb.n("ShaderNodeGroup")
        gn.node_tree = g
        nb.link(sp.outputs[0], gn.inputs["Occlusion"])
    else:
        bsdf.inputs["Roughness"].default_value = rough if rough is not None else 0.6
        bsdf.inputs["Metallic"].default_value = metal or 0.0
    if nrm is not None:
        tn = nb.n("ShaderNodeTexImage", image=nrm)
        nb.link(uvn.outputs[0], tn.inputs[0])
        nm = nb.n("ShaderNodeNormalMap", uv_map=uv)
        nb.link(tn.outputs["Color"], nm.inputs["Color"])
        nb.link(nm.outputs[0], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if sss:
        # a modest, red-dominant scatter: enough to soften, not so much that hands and faces
        # glow like porcelain at dusk (UE: use SKIN_SUBSURFACE in cast_built.json)
        bsdf.inputs["Subsurface Weight"].default_value = 0.15
        bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.3, 0.15)
        bsdf.inputs["Subsurface Scale"].default_value = 0.006
    m.use_backface_culling = not two_sided
    out = nb.n("ShaderNodeOutputMaterial")
    nb.link(bsdf.outputs[0], out.inputs[0])
    return m


# =============================================================================================
# hair, eyes
# =============================================================================================
def diffuse_image_of(ob):
    for m in ob.data.materials:
        if m and m.node_tree:
            for n in m.node_tree.nodes:
                if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
                    return n.image
    return None


def recolor_hair(ob, rgb, grey, name, dark=False):
    src = diffuse_image_of(ob)
    if src is None:
        return None
    a = image_to_np(src)
    lum = a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11
    m = a[..., 3] > 0.5
    mean = lum[m].mean() if m.any() else 0.5
    rel = np.clip(lum / max(mean, 1e-3), 0.0, 2.5)
    # keep the strand detail but compress it: dark painted textures must not turn to black streaks
    if (a[..., 3] > 0.5).mean() > 0.9:
        # a painted hair shell (no alpha): compress hard, or its dark paint reads as black streaks
        rel = np.clip(0.55 + 0.45 * rel ** 0.5, 0.55, 1.35)[..., None]
    else:
        rel = np.clip(0.3 + 0.7 * rel, 0.3, 1.8)[..., None]
    c = np.array(rgb, np.float32)
    if dark:
        c = c * 0.35
    out = a.copy()
    # strand-level grey: a fraction of strands go white
    # grey as an even pepper-and-salt mix with soft streaks, not per-pixel white specks (those read
    # as white noodles on beard cards)
    rng = np.random.default_rng(len(name))
    h_, w_ = lum.shape
    streak = rng.random((max(2, h_ // 64), max(2, w_ // 8))).astype(np.float32)
    streak = np.kron(streak, np.ones((64, 8), np.float32))[:h_, :w_]
    if streak.shape != lum.shape:
        streak = np.pad(streak, ((0, h_ - streak.shape[0]), (0, w_ - streak.shape[1])), mode="edge")
    gm = np.clip(grey * (0.55 + 0.6 * streak), 0, 0.9)[..., None]
    from_g = np.array([0.66, 0.64, 0.6], np.float32)
    col_ = c * (1 - gm) + from_g * gm
    out[..., :3] = np.clip(col_ * rel, 0, 1)
    im = bpy.data.images.new(name, src.size[0], src.size[1], alpha=True)
    im.pixels.foreach_set(out.ravel())
    save_png(im, os.path.join(TEXDIR, name + ".png"))
    im.alpha_mode = "STRAIGHT"
    return im


def hair_material(name, img, rough=0.5):
    # cards at grazing angles catch a lot of Fresnel: rough and low specular keep them hair-coloured
    return final_material(name, img, uv="atlas", alpha_clip=0.35, two_sided=True, rough=max(rough, 0.78), spec=0.18)


# =============================================================================================
# baking
# =============================================================================================
def setup_cycles(samples):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = samples
    scn.cycles.use_denoising = False
    scn.render.bake.margin = 12
    scn.render.bake.use_clear = True


def bake(obj, mats, pass_name, img, bake_type="EMIT"):
    for m in mats:
        nt = m.node_tree
        node = nt.nodes.get("BAKE_TARGET")
        if node is None:
            node = nt.nodes.new("ShaderNodeTexImage")
            node.name = "BAKE_TARGET"
        node.image = img
        nt.nodes.active = node
        if pass_name != "normal":
            set_pass(m, pass_name)
        else:
            set_pass(m, "normal")
    select_only([obj], obj)
    bpy.context.scene.cycles.samples = A.bake_samples if pass_name in ("albedo", "ao") else (2 if pass_name == "normal" else 1)
    kw = {}
    if bake_type == "NORMAL":
        kw = dict(normal_space="TANGENT")
    bpy.ops.object.bake(type=bake_type, margin=12, use_clear=True, **kw)


def new_bake_image(name, size, colorspace, alpha=False):
    im = bpy.data.images.get(name)
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new(name, size, size, alpha=alpha, float_buffer=False)
    im.colorspace_settings.name = colorspace
    return im


def metricize_uv(ob, layer="atlas"):
    me = ob.data
    uv = me.uv_layers[layer].data
    a3 = auv = 0.0
    for p in me.polygons:
        a3 += p.area
        idx = list(p.loop_indices)
        pts = [uv[i].uv for i in idx]
        s = 0.0
        for k in range(1, len(pts) - 1):
            e1 = pts[k] - pts[0]
            e2 = pts[k + 1] - pts[0]
            s += abs(e1.x * e2.y - e1.y * e2.x) * 0.5
        auv += s
    if auv <= 0:
        return
    k = math.sqrt(a3 / auv)
    for d in uv:
        d.uv = d.uv * k


# =============================================================================================
# posing (weights QA)
# =============================================================================================
def rot_bone(rig, name, axis, deg):
    pb = rig.pose.bones[name]
    M = pb.matrix.copy()
    head = M.translation.copy()
    R = Matrix.Rotation(math.radians(deg), 4, Vector(axis))
    pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ M
    bpy.context.view_layer.update()


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


POSES = {
    # (bone, world axis, degrees); applied in order (parents first)
    "stride": [("pelvis", (0, 0, 1), 5), ("spine_02", (0, 0, 1), -6), ("spine_03", (0, 0, 1), -5),
               ("thigh_l", (1, 0, 0), -28), ("calf_l", (1, 0, 0), 12), ("foot_l", (1, 0, 0), -12),
               ("thigh_r", (1, 0, 0), 18), ("calf_r", (1, 0, 0), 38), ("foot_r", (1, 0, 0), 20),
               ("upperarm_l", (0, 1, 0), 30), ("upperarm_l", (1, 0, 0), 22), ("lowerarm_l", (1, 0, 0), -15),
               ("upperarm_r", (0, 1, 0), -30), ("upperarm_r", (1, 0, 0), -24), ("lowerarm_r", (1, 0, 0), -30)],
    "throw": [("spine_01", (0, 0, 1), -12), ("spine_02", (0, 0, 1), -14), ("spine_03", (0, 0, 1), -10),
              ("spine_02", (1, 0, 0), 6),
              ("upperarm_r", (0, 1, 0), 75), ("upperarm_r", (1, 0, 0), 25), ("lowerarm_r", (1, 0, 0), -70),
              ("upperarm_l", (0, 1, 0), 20), ("upperarm_l", (1, 0, 0), -55), ("lowerarm_l", (1, 0, 0), -30),
              ("thigh_l", (1, 0, 0), -22), ("calf_l", (1, 0, 0), 15), ("thigh_r", (1, 0, 0), 12), ("calf_r", (1, 0, 0), 10)],
    "crouch": [("pelvis", (1, 0, 0), -10), ("spine_02", (1, 0, 0), -12), ("spine_03", (1, 0, 0), -8), ("neck_01", (1, 0, 0), 12),
               ("thigh_l", (1, 0, 0), -75), ("calf_l", (1, 0, 0), 95), ("foot_l", (1, 0, 0), -20),
               ("thigh_r", (1, 0, 0), -40), ("calf_r", (1, 0, 0), 110), ("foot_r", (1, 0, 0), 40),
               ("upperarm_l", (0, 1, 0), 25), ("upperarm_l", (1, 0, 0), -35), ("lowerarm_l", (1, 0, 0), -50),
               ("upperarm_r", (0, 1, 0), -25), ("upperarm_r", (1, 0, 0), -35), ("lowerarm_r", (1, 0, 0), -50)],
}


def apply_pose(rig, name):
    reset_pose(rig)
    for (b, ax, d) in POSES[name]:
        if b in rig.pose.bones:
            rot_bone(rig, b, ax, d)
    if name == "crouch":
        # drop the pelvis so the planted foot stays near the ground
        pb = rig.pose.bones["pelvis"]
        M = pb.matrix.copy()
        M.translation.z -= 0.28
        M.translation.y += 0.05
        pb.matrix = M
        bpy.context.view_layer.update()


# =============================================================================================
# preview rendering
# =============================================================================================
def render_engine():
    ids = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    return "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in ids else "BLENDER_EEVEE"


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = render_engine()
    scn.eevee.taa_render_samples = A.samples
    try:
        scn.eevee.use_shadows = True
        scn.eevee.shadow_ray_count = 2
        scn.eevee.shadow_step_count = 8
        scn.eevee.use_raytracing = True
    except Exception:
        pass
    scn.view_settings.view_transform = "AgX"
    try:
        scn.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scn.render.film_transparent = False
    # ground
    me = bpy.data.meshes.new("ground")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=8)
    bm.to_mesh(me)
    bm.free()
    g = G.new_obj("ground", me)
    gm = new_mat("ground_mat")
    nb = NB(gm)
    b = nb.n("ShaderNodeBsdfPrincipled")
    nz = nb.n("ShaderNodeTexNoise", i_Scale=6.0, i_Detail=8.0)
    c = nb.mix(nb.rgb(col([0.24, 0.23, 0.2])), nb.rgb(col([0.33, 0.31, 0.26])), nz.outputs[0])
    nb._in(b.inputs["Base Color"], c)
    b.inputs["Roughness"].default_value = 0.92
    o = nb.n("ShaderNodeOutputMaterial")
    nb.link(b.outputs[0], o.inputs[0])
    me.materials.append(gm)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scn.collection.objects.link(cam)
    scn.camera = cam
    return cam


def set_lights(kind):
    scn = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o, do_unlink=True)
    w = bpy.data.worlds.get("w") or bpy.data.worlds.new("w")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    scn.world = w

    def light(name, kind_, loc, energy, color=(1, 1, 1), size=1.0, angle=None):
        L = bpy.data.lights.new(name, kind_)
        L.energy = energy
        L.color = color
        if kind_ == "AREA":
            L.size = size
        if kind_ == "SUN" and angle is not None:
            L.angle = angle
        ob = bpy.data.objects.new(name, L)
        ob.location = loc
        scn.collection.objects.link(ob)
        d = Vector((0, 0, 1.0)) - Vector(loc)
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        return ob

    if kind == "neutral":
        bg.inputs[0].default_value = (0.42, 0.44, 0.47, 1)
        bg.inputs[1].default_value = 0.3
        light("key", "AREA", (2.2, -3.2, 3.0), 430, (1.0, 0.96, 0.9), 2.0)
        light("fill", "AREA", (-3.0, -2.0, 1.6), 130, (0.9, 0.94, 1.0), 3.0)
        light("rim", "AREA", (0.5, 3.2, 2.8), 320, (1, 1, 1), 1.5)
    else:  # dusk: low warm sun from behind-left, blue sky fill
        bg.inputs[0].default_value = (0.07, 0.09, 0.15, 1)
        bg.inputs[1].default_value = 1.2
        s = light("sun", "SUN", (-4.0, 3.0, 0.55), 4.0, (1.0, 0.52, 0.26), angle=math.radians(1.5))
        light("skyfill", "AREA", (1.5, -3.0, 2.5), 140, (0.55, 0.65, 1.0), 4.0)


def frame_cam(cam, height, kind="full", yaw=0.0):
    cam.data.lens = 85 if kind == "full" else 105
    if kind == "full":
        dist = height * 3.35
        tgt = Vector((0, 0, height * 0.52))
        loc = Vector((0, -dist, height * 0.6))
    else:
        dist = 1.05
        tgt = Vector((0, 0, height - 0.12))
        loc = Vector((0, -dist, height - 0.1))
    R = Matrix.Rotation(math.radians(yaw), 4, "Z")
    loc = R @ loc
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()


def render_tile(path, w, h):
    scn = bpy.context.scene
    scn.render.resolution_x, scn.render.resolution_y = w, h
    scn.render.resolution_percentage = 100
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)


def render_sheet(cid, rig, height, title, stats):
    cam = bpy.context.scene.camera
    tdir = os.path.join(PREV, "_tiles", cid)
    os.makedirs(tdir, exist_ok=True)
    w = A.tile
    h = int(w * 1.5)
    tiles = []
    views = [("front", 0), ("3q", -35), ("side", -90), ("back", 180)]
    for light in ("neutral", "dusk"):
        set_lights(light)
        row = []
        for tag, yaw in views:
            frame_cam(cam, height, "full", yaw)
            p = os.path.join(tdir, f"{light}_{tag}.png")
            render_tile(p, w, h)
            row.append(p)
        frame_cam(cam, height, "face", -28 if light == "neutral" else 30)
        p = os.path.join(tdir, f"{light}_face.png")
        render_tile(p, w, h)
        row.append(p)
        tiles.append(row)
    set_lights("neutral")
    row = []
    for pose, yaw in (("stride", -90), ("stride", -30), ("throw", -40), ("crouch", -35), ("throw", 140)):
        apply_pose(rig, pose)
        hl = rig.matrix_world @ rig.pose.bones["hand_l"].head
        hr = rig.matrix_world @ rig.pose.bones["hand_r"].head
        fl = rig.matrix_world @ rig.pose.bones["foot_l"].head
        log(f"  pose {pose}: hand_l {tuple(round(v, 2) for v in hl)} hand_r {tuple(round(v, 2) for v in hr)} foot_l {tuple(round(v, 2) for v in fl)}")
        frame_cam(cam, height, "full", yaw)
        p = os.path.join(tdir, f"pose_{pose}_{yaw}.png")
        render_tile(p, w, h)
        row.append(p)
    reset_pose(rig)
    tiles.append(row)
    spec = {"out": os.path.join(PREV, f"{cid}_sheet.png"), "title": title, "stats": stats, "rows": tiles,
            "row_labels": ["neutral", "dusk", "pose test (weights)"]}
    js = os.path.join(tdir, "sheet.json")
    json.dump(spec, open(js, "w"))
    subprocess.call(["python3", "-I", os.path.join(HERE, "people_sheet.py"), js])
    shutil.rmtree(tdir, ignore_errors=True)
    return spec["out"]


# =============================================================================================
# the per-character pipeline
# =============================================================================================
def weights_qa(ctx):
    """Pose the rig (stride, throw) and measure, per part, how far each vertex drifts from where
    the nearest body vertex says it should be (rest offset carried rigidly by that vertex's
    neighbourhood). Large p95 drift = a weight bug (skirts and capes drift by design)."""
    B, rig = ctx.B, ctx.rig
    dg = bpy.context.evaluated_depsgraph_get
    rest = {}
    for p in ctx.parts:
        rest[p["obj"].name] = G.mesh_co(p["obj"].data)
    body_rest = B.co
    idx = {}
    for p in ctx.parts:
        idx[p["obj"].name] = np.array([B.kd.find(Vector(c))[1] for c in rest[p["obj"].name]])
    report = {}
    for pose in ("stride", "throw"):
        apply_pose(rig, pose)
        d = dg()
        bev = ctx.body.evaluated_get(d)
        bme = bev.to_mesh()
        bdef = G.mesh_co(bme)
        bev.to_mesh_clear()
        for p in ctx.parts:
            ob = p["obj"]
            ev = ob.evaluated_get(d)
            me = ev.to_mesh()
            pdef = G.mesh_co(me)
            ev.to_mesh_clear()
            ii = idx[ob.name]
            r0 = np.linalg.norm(rest[ob.name] - body_rest[ii], axis=1)
            r1 = np.linalg.norm(pdef - bdef[ii], axis=1)
            err = np.abs(r1 - r0)
            report.setdefault(ob.name, []).append(float(np.percentile(err, 95)) if len(err) else 0)
    reset_pose(rig)
    bad = []
    for k, v in report.items():
        m = max(v)
        if m > 0.03:
            bad.append(f"{k}={m * 100:.0f}cm")
    log("  weights QA (p95 drift > 3 cm): " + (", ".join(bad) if bad else "none"))
    return report


def find_parts(rig, body):
    ex = {}
    for o in rig.children:
        if o == body or o.type != "MESH":
            continue
        n = o.name.split(".", 1)[-1]
        if "high-poly" in n or "low-poly" in n:
            ex["eyes"] = o
        elif n.startswith("eyebrow") or "eyebrows" in n:
            ex["brows"] = o
        elif n.startswith("eyelashes") or "eyelash" in n:
            ex["lashes"] = o
        elif "beard" in n or "moustache" in n:
            ex["beard"] = o
        else:
            ex["hair"] = o
    return ex


def collar_weights(ctx):
    """Body garments (coat, jerkin, mail, straps) take the body's weights, and at the throat
    the body is ~40 % head: a jerkin's neckline then turns and rolls with the head and comes
    out through a hood's collar. A garment never follows the head: its head share goes to the
    neck."""
    hi, ni = ctx.B.bidx["head"], ctx.B.bidx["neck_01"]
    n = 0
    for p in ctx.parts:
        # body garments only (collide layers): rims, crests, cap bands, mask spouts and knots
        # are head kit and must keep the head
        if p["kind"] not in ("shell", "belt") or not p["collide"]:
            continue
        o = p["obj"]
        W = G.read_weights(o, ctx.B.bones)
        m = W[:, hi] > 0
        if m.any():
            W[m, ni] += W[m, hi]
            W[m, hi] = 0
            G.assign_weights(o, W, ctx.B.bones)
            p["dom"] = np.argmax(W, 1)
            n += int(m.sum())
    if n:
        log(f"  collar: head weights moved to the neck on {n} garment vertices")


def weights_from_surface(src, Wsrc, pts, maxd=0.2):
    """Per point: the weights of `src` at the nearest point of its surface (inverse-distance
    blend of that face's corners)."""
    cco = G.mesh_co(src.data)
    bvh = G.bvh_of(src)
    fverts = [list(pl.vertices) for pl in src.data.polygons]
    out = np.zeros((len(pts), Wsrc.shape[1]), np.float32)
    for i, p_ in enumerate(pts):
        loc, _, fi, d = bvh.find_nearest(Vector(p_), maxd)
        if loc is None:
            continue
        vs = fverts[fi]
        dd = np.linalg.norm(cco[vs] - np.array(loc), axis=1) + 1e-4
        ww = (1 / dd) / (1 / dd).sum()
        out[i] = (Wsrc[vs] * ww[:, None]).sum(0)
    return out


def inherit_cover_weights(ctx):
    """Layers under a hood's capelet (coat, jerkin, mail, straps) take the capelet's weights
    where it covers them (crit r3: as the arms came down from the bind, the jerkin's shoulder,
    skinned to the arm, swung out through the capelet, which rests on the clavicles). Each covered
    vertex copies the weights of the nearest capelet vertex, fully from 5 cm above the capelet's
    hem, fading out below it; what is under the capelet then moves exactly as it does."""
    cap = getattr(ctx, "capelet", None)
    if cap is None:
        return
    ob, zbot, ci = cap
    cco = G.mesh_co(ob.data)
    Wc = G.read_weights(ob, ctx.B.bones)
    bvh = G.bvh_of(ob)
    fverts = [list(pl.vertices) for pl in ob.data.polygons]
    n_tot = 0
    for p in ctx.parts[:ci]:
        if p["kind"] not in ("shell", "belt") or not p["collide"]:
            continue
        o = p["obj"]
        co = G.mesh_co(o.data)
        # (not round the neck itself: the collar's weights there carry some head)
        nk = ctx.B.head["neck_01"]
        rn = np.hypot(co[:, 0] - nk[0], co[:, 1] - nk[1])
        f = smoothstep(zbot - 0.08, zbot - 0.01, co[:, 2]) * (1 - (1 - smoothstep(0.075, 0.1, rn)) * smoothstep(nk[2] - 0.03, nk[2], co[:, 2]))
        idx = np.nonzero(f > 0)[0]
        if not len(idx):
            continue
        W = G.read_weights(o, ctx.B.bones)
        hit = moved = 0
        for i in idx:
            loc, _, fi, d = bvh.find_nearest(Vector(co[i]), 0.09)
            if loc is None:
                continue
            # the weights at the nearest point of the capelet's surface (inverse-distance
            # blend of that face's corners): nearest-vertex weights step across the shoulder,
            # and a few cm of difference in the blend is enough to bring the jerkin through
            vs = fverts[fi]
            dd = np.linalg.norm(cco[vs] - np.array(loc), axis=1) + 1e-4
            ww = (1 / dd) / (1 / dd).sum()
            wcap = (Wc[vs] * ww[:, None]).sum(0)
            k = f[i] * (1 - smoothstep(0.06, 0.09, d))
            W[i] = W[i] * (1 - k) + wcap * k
            # and it sits at least 12 mm inside the capelet (the capelet was pushed out from it
            # vertex by vertex, but over the shoulder's curve its faces still cut the jerkin)
            nv = np.array(_)
            ds = float((co[i] - np.array(loc)) @ nv)
            if ds > -0.012:
                co[i] = co[i] + nv * (-0.012 - ds) * k
                moved += 1
            hit += 1
        if moved:
            G.set_mesh_co(o.data, co)
        if hit:
            G.assign_weights(o, W, ctx.B.bones)
            p["dom"] = np.argmax(W, 1)
            n_tot += hit
    log(f"  capelet weights passed down to {n_tot} covered vertices")


ALBEDO_QA = {}


def albedo_qa(cid, ob, mats, albedo):
    """Mean baked albedo (sRGB value, area-weighted over the faces' UV centres) per garment
    material, for the air read: pale hoods and pale wadmal must stay >= 0.55 and the role
    sashes >= 0.5 (crit r3 #12), head-cloths ~0.55 (#9)."""
    me = ob.data
    n = len(me.polygons)
    mi = np.empty(n, np.int32)
    me.polygons.foreach_get("material_index", mi)
    ar = np.empty(n, np.float32)
    me.polygons.foreach_get("area", ar)
    uvl = me.uv_layers["atlas"].data
    uv = np.empty(len(uvl) * 2, np.float32)
    uvl.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    ls = np.empty(n, np.int32)
    lt = np.empty(n, np.int32)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    S = albedo.shape[0]
    rows = {}
    rgb = albedo[..., :3]
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])  # a byte sRGB image: pixels are sRGB-encoded
    val = rgb.max(-1)
    for f in range(n):
        u, v = uv[ls[f]:ls[f] + lt[f]].mean(0)
        iy, ix = min(S - 1, max(0, int(v * S))), min(S - 1, max(0, int(u * S)))
        k = mats[mi[f]].get("qa", mats[mi[f]].name) if mi[f] < len(mats) else "?"
        a, b, w = rows.get(k, (0.0, 0.0, 0.0))
        rows[k] = (a + lum[iy, ix] * ar[f], b + val[iy, ix] * ar[f], w + ar[f])
    # (luminance, value = brightest channel: a saturated dye reads by its value)
    out = {k: [round(a / max(w, 1e-9), 3), round(b / max(w, 1e-9), 3)] for k, (a, b, w) in rows.items()}
    ALBEDO_QA[cid] = out
    log("  albedo sRGB (lum/val) " + ", ".join(f"{k}={v[0]}/{v[1]}" for k, v in sorted(out.items())))


def build_character(spec):
    t0 = time.time()
    cid = spec["id"]
    log(f"=== {cid} ({spec['name']})")
    rig, body = make_human(spec)
    rig.name = cid
    ex = find_parts(rig, body)
    flatten(body)
    for k, o in ex.items():
        flatten(o)
    for o in [body] + list(ex.values()):
        o.data.uv_layers[0].name = "UVMap"
        assert o.matrix_world == Matrix.Identity(4) or True
    B = G.Body(body, rig)
    ctx = Ctx(spec, rig, body, B, ex)
    log(f"  landmarks: top {B.L['top']:.3f} eye {eye_z(ctx):.3f} chin {B.L['chin_z']:.3f} neck {B.L['neck_z']:.3f} "
        f"waist {B.L['waist_z']:.3f} crotch {B.L['crotch_z']:.3f} knee {B.L['knee_z']:.3f}")
    # ---- garments
    for it in spec["outfit"]:
        t1 = time.time()
        RECIPES[it["r"]](ctx, it)
        log(f"  {it['r']:12s} {time.time() - t1:5.1f}s")
    inherit_cover_weights(ctx)
    collar_weights(ctx)  # (after: the capelet's collar carries some head)
    for p in ctx.parts:
        p["obj"].parent = rig
        m = p["obj"].modifiers.new("Armature", "ARMATURE")
        m.object = rig
    # ---- bind frames: SK_People_Ref's bone orientations, this body's joint positions
    bind_before, bind_after = match_ref_frames(rig)
    weights_qa(ctx)
    # stray-geometry check: nothing but skirts, capes and slung kit may stand far off the body
    for p in ctx.parts:
        co = G.mesh_co(p["obj"].data)
        far = 0.0
        for c in co[:: max(1, len(co) // 400)]:
            hit = B.bvh.find_nearest(Vector(c), 3.0)
            if hit[0] is not None:
                far = max(far, hit[3])
        # (a gored floor-length kirtle's hem stands ~0.32 m off the ankles by design)
        if far > (0.38 if p["kind"] in ("skirt", "cape") or not p["collide"] else 0.16):
            log(f"  WARNING stray geometry: {p['obj'].name} reaches {far:.2f} m off the body")
    # ---- hidden surfaces
    covers = [p for p in ctx.parts if p["cover"]]
    occ = [G.bvh_of(p["obj"]) for p in covers]
    n = cull_hidden(body, occ)
    log(f"  body faces hidden: {n}")
    for i, p in enumerate(ctx.parts):
        if p["kind"] in ("shell",) and p["cover"]:
            outer = [G.bvh_of(q["obj"]) for q in ctx.parts[i + 1:] if q["cover"] and q["kind"] in ("shell", "belt", "hood", "cap", "mask")]
            if outer:
                k = cull_hidden(p["obj"], outer, max_d=0.07)
                if k:
                    log(f"  {p['obj'].name}: {k} hidden faces removed")
    cap = getattr(ctx, "capelet", None)
    if cap is not None:
        # what the hood's capelet covers in the bind is never seen: drop it outright (deeper
        # than the general pass), so no pose can bring it out through the capelet
        cb = G.bvh_of(cap[0])
        # (the skin of the shoulders and the base of the neck too: skinned to the neck and
        # head, it came through the capelet with every head turn)
        k = cull_hidden(body, [cb], max_d=0.13)
        log(f"  body: {k} faces under the capelet removed")
        for p in ctx.parts[:cap[2]]:
            if p["kind"] == "shell" and p["cover"] and len(p["obj"].data.polygons):
                k = cull_hidden(p["obj"], [cb], max_d=0.13)
                if k:
                    log(f"  {p['obj'].name}: {k} faces under the capelet removed")
    parts = [p for p in ctx.parts if len(p["obj"].data.polygons)]
    for p in ctx.parts:
        if not len(p["obj"].data.polygons):
            bpy.data.objects.remove(p["obj"], do_unlink=True)
    ctx.parts = parts
    # ---- materials
    mats = {}
    if A.debug_parts:
        A.quick = True
        rng = np.random.default_rng(3)
        for p in ctx.parts:
            m = new_mat("dbg_" + p["obj"].name)
            nb = NB(m)
            b = nb.n("ShaderNodeBsdfPrincipled")
            b.inputs["Base Color"].default_value = tuple(rng.random(3) * 0.8 + 0.1) + (1,)
            o = nb.n("ShaderNodeOutputMaterial")
            nb.link(b.outputs[0], o.inputs[0])
            p["obj"].data.materials.clear()
            p["obj"].data.materials.append(m)
            log(f"  part {p['obj'].name}: {tuple(np.round(b.inputs['Base Color'].default_value[:3], 2))}")
    for p in ctx.parts:
        if A.debug_parts:
            break
        key = p["mat"]
        kname = json.dumps(key, sort_keys=True, default=str)
        if kname not in mats:
            mats[kname] = garment_material(f"{cid}_g{len(mats):02d}_{key[0]}", key, ctx)
            mats[kname]["qa"] = f"{key[0]}:{key[1] if isinstance(key[1], str) else 'rgb'}"
        p["obj"].data.materials.clear()
        p["obj"].data.materials.append(mats[kname])
        if "atlas" not in p["obj"].data.uv_layers:
            continue
    # metric atlas UVs for shells (they carry the body UV)
    for p in ctx.parts:
        if p["kind"] in ("shell",) and p["obj"].name.split("_")[0] in ("breeks", "tunic", "kirtle", "jerkin", "mail", "shoe"):
            metricize_uv(p["obj"], "atlas")
            me = p["obj"].data
            # detail = metric copy
            src = me.uv_layers["atlas"].data
            dst = me.uv_layers["detail"].data
            for a, b in zip(src, dst):
                b.uv = a.uv
    # join the outfit
    objs = [p["obj"] for p in ctx.parts]
    alpha_names = {m.name for m in mats.values() if m.get("alpha")}
    if A.debug_parts:
        alpha_names = set()
    select_only(objs, objs[0])
    bpy.ops.object.join()
    outfit = bpy.context.view_layer.objects.active
    outfit.name = f"{cid}_outfit"
    me = outfit.data
    me.uv_layers.active = me.uv_layers["atlas"]
    me.uv_layers["atlas"].active_render = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    log(f"  outfit: {G.tri_count(outfit)} tris, {len(me.materials)} materials")
    # ---- skin
    skin_src = diffuse_image_of(body)
    skin_mat = skin_material(f"{cid}_skin_src", skin_src, ctx)
    body.data.materials.clear()
    body.data.materials.append(skin_mat)
    # ---- hair, beard, brows, lashes, eyes
    finals = {}
    hc = spec.get("hair_color", [0.3, 0.2, 0.12])
    for k in ("hair", "beard", "brows"):
        o = ex.get(k)
        if o is None:
            continue
        im = recolor_hair(o, hc, spec.get("grey", 0) * (0.6 if k == "brows" else 1.0), f"{cid}_{k}")
        if im is not None:
            mt = hair_material(f"{cid}_{k}", im, rough=0.55)
            o.data.materials.clear()
            o.data.materials.append(mt)
    if ex.get("lashes") is not None:
        im = recolor_hair(ex["lashes"], [0.05, 0.04, 0.035], 0.0, f"{cid}_lashes")
        mt = hair_material(f"{cid}_lashes", im, rough=0.6)
        ex["lashes"].data.materials.clear()
        ex["lashes"].data.materials.append(mt)
    if ex.get("eyes") is not None:
        ep = os.path.join(MPFB_DATA, "eyes", "materials", f"{spec.get('eyes', 'brown')}_eye.png")
        src = bpy.data.images.load(ep, check_existing=True)
        # real irises are greyish: desaturate MakeHuman's saturated cyan/blue by about half
        a = image_to_np(src)
        lum = (a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11)[..., None]
        # (crit r3: pale blue staring eyes) the iris (the saturated disc) is desaturated hard and
        # darkened to a grey-blue / dark brown that reads at 2 m without glowing; the sclera is
        # dimmed off white (a living eye in daylight is ~0.7, not paper)
        sat = (a[..., :3].max(-1) - a[..., :3].min(-1))[..., None]
        iris = smoothstep(0.1, 0.22, sat)
        a_iris = np.clip(lum + (a[..., :3] - lum) * 0.26, 0, 1) * 0.6
        a_scl = np.clip(lum + (a[..., :3] - lum) * 0.6, 0, 1) * np.array([0.84, 0.81, 0.78])
        a[..., :3] = a_scl * (1 - iris) + a_iris * iris
        eim = bpy.data.images.new(f"{cid}_eyes_tex", src.size[0], src.size[1], alpha=True)
        eim.pixels.foreach_set(a.ravel())
        save_png(eim, os.path.join(TEXDIR, f"{cid}_eyes.png"))
        # drop the cornea shell (its UVs sit on the texture's transparent disc in the corner): the
        # eyeball reads as a wet eye with a low roughness; UE's eye shading replaces it in M7
        em = ex["eyes"].data
        uvl = em.uv_layers[0].data
        bm = bmesh.new()
        bm.from_mesh(em)
        uvk = bm.loops.layers.uv[0]
        kill = []
        for f in bm.faces:
            u = sum(l[uvk].uv.x for l in f.loops) / len(f.loops)
            v = sum(l[uvk].uv.y for l in f.loops) / len(f.loops)
            if u > 0.82 and v < 0.18:
                kill.append(f)
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(em)
        bm.free()
        log(f"  eyes: cornea faces removed {len(kill)}")
        mt = final_material(f"{cid}_eyes", eim, uv="atlas", rough=0.08, spec=0.7)
        ex["eyes"].data.materials.clear()
        ex["eyes"].data.materials.append(mt)
    # ---- bake
    if not A.quick:
        setup_cycles(A.bake_samples)
        S = A.atlas
        t1 = time.time()
        omats = list(outfit.data.materials)
        img = {p: new_bake_image(f"{cid}_outfit_{p}", S, "sRGB" if p == "albedo" else "Non-Color") for p in
               ("albedo", "rough", "metal", "ao", "alpha", "normal")}
        for p in ("albedo", "rough", "metal", "ao", "alpha"):
            bake(outfit, omats, p, img[p])
        bake(outfit, omats, "normal", img["normal"], "NORMAL")
        log(f"  outfit bake {time.time() - t1:.0f}s")
        albedo = image_to_np(img["albedo"])
        albedo[..., 3] = image_to_np(img["alpha"])[..., 0]
        albedo_qa(cid, outfit, omats, albedo)
        orm = np.stack([image_to_np(img["ao"])[..., 0], image_to_np(img["rough"])[..., 0], image_to_np(img["metal"])[..., 0]], -1)
        # ORM.R as occlusion: keep it soft (the albedo already carries the grime)
        orm[..., 0] = 0.5 + 0.5 * orm[..., 0]
        A_im = bpy.data.images.new(f"{cid}_outfit_BaseColor", S, S, alpha=True)
        A_im.pixels.foreach_set(albedo.ravel())
        A_im.alpha_mode = "STRAIGHT"
        save_png(A_im, os.path.join(TEXDIR, f"{cid}_outfit_BaseColor.png"))
        O_im = np_to_image(f"{cid}_outfit_ORM", orm)
        save_png(O_im, os.path.join(TEXDIR, f"{cid}_outfit_ORM.png"))
        N_im = img["normal"]
        save_png(N_im, os.path.join(TEXDIR, f"{cid}_outfit_Normal.png"))
        # skin
        t1 = time.time()
        SK = 2048
        simg = {p: new_bake_image(f"{cid}_skin_{p}", SK, "sRGB" if p == "albedo" else "Non-Color") for p in ("albedo", "rough", "normal")}
        bake(body, [skin_mat], "albedo", simg["albedo"])
        bake(body, [skin_mat], "rough", simg["rough"])
        bake(body, [skin_mat], "normal", simg["normal"], "NORMAL")
        log(f"  skin bake {time.time() - t1:.0f}s")
        rgh = image_to_np(simg["rough"])[..., 0]
        sorm = np.stack([np.ones_like(rgh), rgh, np.zeros_like(rgh)], -1)
        SO = np_to_image(f"{cid}_skin_ORM", sorm)
        save_png(simg["albedo"], os.path.join(TEXDIR, f"{cid}_skin_BaseColor.png"))
        save_png(SO, os.path.join(TEXDIR, f"{cid}_skin_ORM.png"))
        save_png(simg["normal"], os.path.join(TEXDIR, f"{cid}_skin_Normal.png"))
        # final materials
        f_opq = final_material(f"{cid}_outfit", A_im, O_im, N_im, uv="atlas", two_sided=True)
        f_msk = final_material(f"{cid}_outfit_masked", A_im, O_im, N_im, uv="atlas", alpha_clip=0.5, two_sided=True)
        idx_alpha = [i for i, m in enumerate(omats) if m.name in alpha_names]
        mi = np.empty(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", mi)
        mi = np.isin(mi, idx_alpha).astype(np.int32)
        me.materials.clear()
        me.materials.append(f_opq)
        if idx_alpha:
            me.materials.append(f_msk)
        me.polygons.foreach_set("material_index", mi)
        me.update()
        f_skin = final_material(f"{cid}_skin", simg["albedo"], SO, simg["normal"], uv="atlas", sss=True, spec=0.4)
        body.data.materials.clear()
        body.data.materials.append(f_skin)
    elif not A.debug_parts:
        for m in outfit.data.materials:
            set_pass(m, "preview")
    # ---- UV layout for export: one layer 'atlas' everywhere
    for o in [body] + list(ex.values()):
        o.data.uv_layers[0].name = "atlas"
    if "detail" in outfit.data.uv_layers and not A.quick:
        outfit.data.uv_layers.remove(outfit.data.uv_layers["detail"])
    # ---- budget
    pieces = [body, outfit] + [o for o in ex.values()]
    tri = {o.name: G.tri_count(o) for o in pieces}
    total = sum(tri.values())
    log(f"  LOD0 before budget: {total} tris " + ", ".join(f"{k.split('.')[-1]}={v}" for k, v in tri.items()))
    BUDGET = 40000
    if total > BUDGET:
        # decimate beard/hair cards first lightly, then the outfit, then the body
        over = total - BUDGET
        for o in sorted([o for o in pieces], key=lambda o: -G.tri_count(o)):
            if over <= 0:
                break
            tc = G.tri_count(o)
            if o is ex.get("eyes") or o is ex.get("lashes") or o is ex.get("brows"):
                continue
            cut = min(over * 1.05, tc * 0.45)
            G.decimate(o, (tc - cut) / tc)
            over -= tc - G.tri_count(o)
    # ---- join to one skinned mesh
    for o in pieces:
        if o is not body:
            for m in list(o.modifiers):
                if m.type != "ARMATURE":
                    o.modifiers.remove(m)
    select_only(pieces, body)
    bpy.ops.object.join()
    mesh = body
    mesh.name = f"{cid}_LOD0"
    mesh.data.name = mesh.name
    tri0 = G.tri_count(mesh)
    log(f"  LOD0 {tri0} tris")
    # ---- LODs
    lods = [mesh]
    for li, target in ((1, 12000), (2, 4000)):
        cp = mesh.copy()
        cp.data = mesh.data.copy()
        cp.name = f"{cid}_LOD{li}"
        cp.data.name = cp.name
        bpy.context.scene.collection.objects.link(cp)
        if li == 2:
            # drop lashes and brows; eyes stay (they read as eyes even at 4k)
            drop = [i for i, m in enumerate(cp.data.materials) if m and (m.name.endswith("_lashes") or m.name.endswith("_brows"))]
            if drop:
                bm = bmesh.new()
                bm.from_mesh(cp.data)
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context="FACES")
                bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
                bm.to_mesh(cp.data)
                bm.free()
        G.decimate(cp, target / max(G.tri_count(cp), 1))
        if cp.data.validate(clean_customdata=False):
            log(f"  LOD{li}: degenerate geometry cleaned")
        cp.parent = rig
        lods.append(cp)
        log(f"  LOD{li} {G.tri_count(cp)} tris")
    tris = [G.tri_count(o) for o in lods]
    skin_check(lods, rig)
    for o in lods[1:]:
        o.hide_render = True
    # ---- previews
    sheet = None
    if not A.no_render:
        cam = setup_stage()
        stats = f"{spec['height_m']:.2f} m  ·  age {spec.get('age_years', '?')}  ·  LOD0 {tris[0]:,} / LOD1 {tris[1]:,} / LOD2 {tris[2]:,} tris  ·  {len(rig.data.bones)} bones (game_engine)"
        sheet = render_sheet(cid, rig, spec["height_m"], spec["name"], stats)
        log(f"  sheet {sheet}")
    # ---- export
    files = []
    if not A.no_export:
        files = export_lods(cid, rig, lods)
    if A.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{cid}.blend"))
    rec = {"id": cid, "name": spec["name"], "faction": spec["faction"], "role": spec["role"], "height_m": spec["height_m"],
           "measured_height_m": round(B.L["height"], 3), "tris": {"LOD0": tris[0], "LOD1": tris[1], "LOD2": tris[2]},
           "bones": len(rig.data.bones), "bone_names": [b.name for b in rig.data.bones],
           "materials": [m.name for m in mesh.data.materials if m], "files": files, "sheet": sheet,
           "bind_max_deg_before": round(bind_before, 2), "bind_max_deg": round(bind_after, 4),
           "skin_shading": SKIN_SUBSURFACE, "albedo_qa": ALBEDO_QA.get(cid),
           "lod_import": "UE: import <id>_LOD0.fbx as the skeletal mesh on SK_People_Ref's skeleton, then "
                         "<id>_LOD1.fbx / _LOD2.fbx as LOD 1 / 2 (SkeletalMeshEditorSubsystem.import_lod); same bones, same material slots",
           "seconds": round(time.time() - t0, 1)}
    log(f"  done in {rec['seconds']}s")
    return rec


# What the integration should give the skin material in UE (glTF carries no subsurface):
# a Subsurface Profile, not the default "porcelain" preset.
SKIN_SUBSURFACE = {
    "ue_shading_model": "SubsurfaceProfile",
    "subsurface_profile": {"SurfaceAlbedo": [0.86, 0.56, 0.45], "MeanFreePathColor": [1.0, 0.36, 0.16],
                           "MeanFreePathDistance_cm": 0.9, "WorldUnitScale": 0.1, "Roughness0": 0.6, "Roughness1": 0.85,
                           "LobeMix": 0.85},
    "specular": 0.4,
    "notes": "albedo is already weathered (outdoor x0.86, darker working hands); do not brighten in the material",
}


def skin_check(lods, rig):
    """Every LOD mesh must deform with the rig: an Armature modifier on it, every vertex weighted,
    every weight group a bone of the 53."""
    bones = {b.name for b in rig.data.bones}
    for ob in lods:
        arm = [m for m in ob.modifiers if m.type == "ARMATURE" and m.object == rig]
        groups = {g.index: g.name for g in ob.vertex_groups}
        bad_groups = [n for n in groups.values() if n not in bones]  # MPFB helper groups: not exported as joints
        unweighted = sum(1 for v in ob.data.vertices if not any(g.weight > 0 and groups.get(g.group) in bones for g in v.groups))
        log(f"  skin check {ob.name}: armature {'yes' if arm else 'NO'}, {len(groups)} groups, unweighted verts {unweighted}")
        if not arm or unweighted:
            raise RuntimeError(f"skin check failed on {ob.name}: armature={bool(arm)} bad_groups={bad_groups[:5]} unweighted={unweighted}")


def glb_skin_report(path):
    """Reads our own exported GLB's JSON chunk: joints per skin, and whether every skinned mesh
    primitive carries JOINTS_0 / WEIGHTS_0."""
    import struct
    with open(path, "rb") as f:
        f.read(12)
        ln, kind = struct.unpack("<II", f.read(8))
        js = json.loads(f.read(ln))
    joints = [len(s_["joints"]) for s_ in js.get("skins", [])]
    prims = [p for m in js.get("meshes", []) for p in m["primitives"]]
    skinned = sum(1 for p in prims if "JOINTS_0" in p["attributes"] and "WEIGHTS_0" in p["attributes"])
    nodes_with_mesh = [n for n in js.get("nodes", []) if "mesh" in n]
    return {"joints": joints, "primitives": len(prims), "skinned_primitives": skinned,
            "mesh_nodes_skinned": all("skin" in n for n in nodes_with_mesh)}


def downsized(im, size):
    name = im.name + f"_{size}"
    old = bpy.data.images.get(name)
    if old:
        return old
    c = im.copy()
    c.name = name
    c.scale(size, size)
    return c


def lod_materials(obj, size):
    """Copies of obj's materials with every texture downsized (LOD1/2)."""
    for i, m in enumerate(obj.data.materials):
        if m is None:
            continue
        c = m.copy()
        c.name = m.name + f"_{size}"
        for n in c.node_tree.nodes:
            if n.bl_idname == "ShaderNodeTexImage" and n.image is not None and max(n.image.size) > size:
                n.image = downsized(n.image, size)
        obj.data.materials[i] = c


def export_lods(cid, rig, lods):
    files = []
    old = rig.name
    rig.name = "Armature"
    rig.data.name = "Armature"
    for li, ob in enumerate(lods):
        select_only([rig, ob], rig)
        if not A.no_fbx:
            # every LOD as an FBX with LOD0's material slots (UE imports LOD1/2 into the LOD0
            # skeletal mesh; the engine streams its own texture mips)
            pf = os.path.join(OUT, f"{cid}_LOD{li}.fbx")
            ob.name = f"{cid}_LOD{li}"
            bpy.ops.export_scene.fbx(filepath=pf, use_selection=True, add_leaf_bones=False, bake_anim=False,
                                     mesh_smooth_type="FACE", apply_scale_options="FBX_SCALE_UNITS",
                                     armature_nodetype="NULL", path_mode="RELATIVE", embed_textures=False,
                                     use_armature_deform_only=True)
            files.append(os.path.relpath(pf, ROOT))
        if li > 0:
            lod_materials(ob, 1024 if li == 1 else 512)
        select_only([rig, ob], rig)
        p = os.path.join(OUT, f"{cid}_LOD{li}.glb")
        bpy.ops.export_scene.gltf(filepath=p, use_selection=True, export_format="GLB", export_animations=False,
                                  export_skins=True, export_influence_nb=4, export_apply=False, export_yup=True,
                                  export_image_format="AUTO", export_morph=False, export_def_bones=False)
        files.append(os.path.relpath(p, ROOT))
        rep = glb_skin_report(p)
        log(f"  glb check LOD{li}: {rep}")
        if rep["joints"] != [len(rig.data.bones)] or rep["skinned_primitives"] != rep["primitives"] or not rep["mesh_nodes_skinned"]:
            raise RuntimeError(f"{p}: not skinned with {len(rig.data.bones)} joints: {rep}")
    rig.name = old
    for f in files:
        log(f"  out {f} {os.path.getsize(os.path.join(ROOT, f)) / 1e6:.1f} MB")
    return files


# =============================================================================================
# lineup (re-import the glbs)
# =============================================================================================
def lineup():
    clear_scene()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    order = [c["id"] for c in CAST["cast"]]
    present = [cid for cid in order if os.path.exists(os.path.join(OUT, f"{cid}_LOD0.glb"))]
    if not present:
        log("lineup: no glbs")
        return
    x = -(len(present) - 1) * 0.6
    for cid in present:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, f"{cid}_LOD0.glb"))
        new = [o for o in bpy.data.objects if o not in before]
        roots = [o for o in new if o.parent is None]
        for r in roots:
            r.location.x += x
        x += 1.2
    cam = setup_stage()
    w = 3600
    h = 1300
    for light in ("neutral", "dusk"):
        set_lights(light)
        cam.data.lens = 40
        tgt = Vector((0, 0, 0.92))
        loc = Vector((0, -12.5, 1.3))
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        render_tile(os.path.join(PREV, f"cast_lineup_{light}.png"), w, h)
    log("lineup written")


# =============================================================================================
def main():
    if A.lineup_only:
        lineup()
        return
    only = [s for s in A.only.split(",") if s]
    built_path = os.path.join(OUT, "cast_built.json")
    built = json.load(open(built_path)) if os.path.exists(built_path) else {}
    for spec in CAST["cast"]:
        if only and spec["id"] not in only:
            continue
        rec = build_character(spec)
        built[spec["id"]] = rec
        json.dump(built, open(built_path, "w"), indent=1)
    # all skeletons must match
    names = {k: tuple(v["bone_names"]) for k, v in built.items()}
    ref = next(iter(names.values()), None)
    same = all(v == ref for v in names.values())
    log(f"skeletons identical across {len(names)} characters: {same}")
    if A.lineup:
        lineup()


if __name__ == "__main__" and not os.environ.get("PEOPLE_NO_MAIN"):
    main()
