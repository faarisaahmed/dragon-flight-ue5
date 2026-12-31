"""Step 7: writes Data/Photoreal/People/MANIFEST_people.json from the exported files and the output of check.py.

  python3 Tools/Photoreal/people/manifest.py <check log>      (lines "CHECK {json}"; the motion check comes from <id>_poke.json, cull.py --report)
"""
import glob
import json
import os
import struct
import sys

import common as C

chk = {}
for l in open(sys.argv[1]):
    if l.startswith("CHECK "):
        d = json.loads(l[6:]); chk[os.path.basename(d["file"])] = d

poke = {c: json.load(open(os.path.join(C.CACHE, c + "_poke.json"))) for c in C.IDS}


def png(p):
    b = open(p, "rb").read(26); return "%dx%d" % struct.unpack(">II", b[16:24])


H, O = (json.load(open(os.path.join(C.PARTS, f"MANIFEST_{k}.json"))) for k in ("heads", "outfits"))
files = {}; was = json.load(open(os.path.join(C.OUT, "MANIFEST_people.json")))["files"] if os.path.exists(os.path.join(C.OUT, "MANIFEST_people.json")) else {}
for c in C.IDS:
    for l in (0, 1, 2):
        for e in ("fbx", "glb"):
            n = f"{c}_LOD{l}.{e}"
            if n not in chk:                                              # not made anew this time: its line stays
                files[n] = was[n]; continue
            d = chk[n]
            files[n] = {"replaces": f"Data/People/{n}", "tris": d["tris"], "tris_old": d["old"]["tris"], "MB": d["MB"], "bones": d["bones"], "slots": d["materials"], "size_m": [round(b - a, 3) for a, b in zip(d["min"], d["max"])], "check_warnings": d["swap_warnings"]}
tex = {os.path.basename(p): {"size": png(p), "MB": round(os.path.getsize(p) / 1e6, 1)} for p in sorted(glob.glob(os.path.join(C.TEX, "*.png")))}
M = {
    "domain": "the nine people, bodies and clothes joined",
    "frame": "As the files they replace: same names, same 53 bones, parents and rest pose, so all clips in Data/People/Anims fit unchanged. At most 4 bones per vertex.",
    "rebuild": "Tools/Photoreal/people: gather.py (bl.py --cpu), then with bl.py --cmd <venv python> mend.py (fittings, hair), wear.py (every garment as an even sheet with its bone weights: remesh.py; fold.py: written weights for skirts and tails, pelvis to thigh to calf, evened where the cloth folds; skirt.py: the women's skirt, its cut and its weights; shawl and fleece are fitted to the clips; scarf.py: the head-cloths), make.py (cloth order, hidden cloth away, sewn edges, atlas and its painting), cull.py (face.py: expression, bearing and small asymmetries; brow.py: the brow hair; what is never seen goes, cloth that comes through is laid in), tex.py (look.py), then export.py (bl.py --cpu), cull.py --report, view.py (bl.py, pictures), check.py --old, manifest.py. glance.py: quick sheets of a garment in the clips. Sources: People/parts (blends and textures). People/parts does not need to ship.",
    "clothes changed in the third round": {"islander_gaelwoman": "a short shawl pinned on the breast instead of the long cloak, stockings, a linen head-cloth tied in the nape", "both women": "a skirt to the ankle, straight in front and full behind, that goes over the knees with the thighs and hangs with calves and feet (skirt.py; measured in every frame by skirt_check.py)", "islander_woman": "a hip apron to a hand below the knee with the surface and weights of the skirt, stockings, a brown head-cloth tied in the nape", "men": "tails that go from the pelvis to the thigh; hoods with a gusset over the crown and their own hide: watch harbour seal, hornman brown calf, netthrower grey sheep", "all": "no morph targets any more: every clip is carried by the 53 bones"},
    "slots": {"known to the importer": ["<id>_skin", "<id>_eyes", "<id>_lashes", "<id>_brows", "<id>_beard", "<id>_hair", "<id>_outfit", "<id>_outfit_masked"], "new, LOD0 only": ["<id>_cornea"]},
    "vertex data": {"UVMap": "atlas", "metric": "second uv set in metres, for the tiling thread maps (wool: times 1.7, a finer thread, so the tile sizes below stay as they are)", "detail": "vertex colour: R wool, G linen, B hide"},
    "textures": "PNG, metal-rough, OpenGL normals (the importer flips green). ORM = occlusion, roughness, metal. skin atlas: left half head, right half body. skin_Scatter R = how far light goes in. Hair alpha is ready for a clip at 0.35 or a dither.",
    "importer": [
        "cornea: a master of its own (translucent or thin, IOR 1.45, roughness 0.03, no shadow); until then hide the slot",
        "skin: Subsurface Profile with the strength from <id>_skin_Scatter R, two specular lobes; 8192 x 4096 maps must not be capped",
        "hair, beard, brows, lashes: Hair shading model, two-sided, tangent along v, dithered mask",
        "import vertex colours and custom normals, MikkTSpace tangents",
        "outfit: OD_Wadmal (tile 0.094 m), OD_Linen (0.1 m), OD_Hide (0.25 m) Normal and Tone on uv set 'metric', masked by the vertex colour, faded out beyond 3 m; cloth fuzz from R + G",
        "eyes: <id>_eyes_Normal.png for the wet film",
    ],
    "known faults": ["run_f frames 6 to 11: the hips are turned some 50 degrees against the run and the legs cross; the inner side of the leading shin still shows beside the skirt. 53 bones cannot follow it: a few skirt bones or cloth simulation in the engine would", "sit: her left hand rests where the skirt now hangs and dips into it", "islander_gaelwoman LOD1 and LOD2: half of the shawl is missing (older fault of the coarser levels, not touched here)"],
    "faces and bearing": "every person has an own rest expression, gaze and bearing (head, neck, shoulders, fingers) laid into the rest mesh; the rest pose of the bones is unchanged (face.py)",
    "motion_check": {"what": "cm2 per side view, worst frame of each clip (cull.py --report): skin or hair showing through cloth; a garment showing through the one worn over it as [in the open cloth, within 15 mm of the upper garment's hem or armhole]; pairs: mean over all clips", "people": poke},
    "files": files, "texture_files": tex,
    "credits": [s["credit_required"] for s in H["sources"] if s.get("credit_required")],
    "sources": {"bodies and heads": H["sources"], "clothes": O["sources"]},
}
json.dump(M, open(os.path.join(C.OUT, "MANIFEST_people.json"), "w"), indent=1)
print(len(files), "files,", len(tex), "textures,", round(sum(d["MB"] for d in files.values()) + sum(d["MB"] for d in tex.values())), "MB; warnings:", {k: d["check_warnings"] for k, d in files.items() if d["check_warnings"]}, "over 90k:", [k for k, d in files.items() if d["tris"] > 90000])
