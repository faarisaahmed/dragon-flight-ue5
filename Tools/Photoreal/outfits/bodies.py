"""Step 1 (Blender + MPFB): the nine bodies of cast.json with the current pipeline's own functions, and the clips.

  python3 Tools/Photoreal/bl.py --people --cpu Tools/Photoreal/outfits/bodies.py -- [--only id,id] [--clips]
Writes _cache/outfits/bodies/<id>.npz (verts, tris, normals, weights, bones) and <id>.blend (body, eyes, hair + rig, the current
skin maps) and _cache/outfits/clips.npz (parent-space bone matrices per frame). Reads Data/People, writes nothing there.
"""
import os
import sys

sys.dont_write_bytecode = True
os.environ["PEOPLE_NO_MAIN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "Tools", "People"))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import build_people as P  # noqa: E402
import people_geo as G  # noqa: E402

OUT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "bodies")
os.makedirs(OUT, exist_ok=True)
P.TEXDIR = os.path.join(OUT, "tex")   # recolor_hair saves here, never into Data/People
os.makedirs(P.TEXDIR, exist_ok=True)
SRC = os.path.join(ROOT, "Data", "People", "textures")
a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
only = a[a.index("--only") + 1].split(",") if "--only" in a else []


def tris(me):
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    return t.reshape(-1, 3)


def img(f, data=True):
    im = bpy.data.images.load(os.path.join(SRC, f), check_existing=True)
    im.colorspace_settings.name = "Non-Color" if data else "sRGB"
    return im


def build(spec):
    cid = spec["id"]
    rig, body = P.make_human(spec)
    rig.name = cid
    ex = P.find_parts(rig, body)
    for o in [body] + list(ex.values()):
        P.flatten(o)
        o.data.uv_layers[0].name = "atlas"
    P.match_ref_frames(rig)
    B = G.Body(body, rig)
    d = {"co": B.co, "tri": tris(body.data), "W": B.W, "bones": np.array(B.bones),
         "parent": np.array([B.bones.index(b.parent.name) if b.parent else -1 for b in rig.data.bones]),
         "rest": np.array([np.array(b.matrix_local) for b in rig.data.bones]),
         "head": np.array([B.head[n] for n in B.bones]), "tail": np.array([B.tail[n] for n in B.bones])}
    for k, v in B.L.items():
        d["L_" + k] = np.asarray(v)
    for k, o in ex.items():
        d["ex_" + k] = G.mesh_co(o.data)
        d["ext_" + k] = tris(o.data)
    np.savez_compressed(os.path.join(OUT, cid + ".npz"), **d)
    m = P.final_material(cid + "_skin", img(cid + "_skin_BaseColor.png", False), img(cid + "_skin_ORM.png"), img(cid + "_skin_Normal.png"), sss=True, spec=0.4)
    body.data.materials.clear()
    body.data.materials.append(m)
    for k, o in ex.items():
        f = f"{cid}_{k}.png"
        if not os.path.exists(os.path.join(SRC, f)):
            continue
        o.data.materials.clear()
        o.data.materials.append(P.final_material(f"{cid}_{k}", img(f, False), rough=0.08, spec=0.7) if k == "eyes" else P.hair_material(f"{cid}_{k}", img(f, False)))
    body.name = cid + "_body"
    for im in list(bpy.data.images):
        if im.users == 0:
            bpy.data.images.remove(im)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, cid + ".blend"), compress=True)
    print("[bodies]", cid, B.co.shape, d["tri"].shape, {k: np.round(v, 3).tolist() for k, v in B.L.items() if np.ndim(v) == 0}, flush=True)


def clips():
    import types
    C = types.ModuleType("crit_render")          # its file runs main() on import: load it without that last line
    C.__file__ = os.path.join(ROOT, "Tools", "People", "crit_render.py")
    src = open(C.__file__).read()
    exec(compile(src[:src.rindex("main()")], C.__file__, "exec"), C.__dict__)
    d = {}
    ref = C.ref_rest()
    names = list(ref)
    d["bones"] = np.array(names)
    d["ref_pelvis"] = np.array(ref["pelvis"].translation)
    for n in "idle idle_f walk walk_f walk_fast run run_f sit net_throw net_cast creep cower fall_back kneel_tend rope_haul carry guard horn_blow walk_old call_wave".split():
        c = C.clip_samples(n)
        d[n] = np.array([[np.array(f[b]) if b in f else np.array(ref[b]) for b in names] for f in c["frames"]], np.float32)
        print("[clips]", n, d[n].shape, flush=True)
    np.savez_compressed(os.path.join(os.path.dirname(OUT), "clips.npz"), **d)


if "--clips" in a:
    clips()
else:
    for s in P.CAST["cast"]:
        if not only or s["id"] in only:
            build(s)
