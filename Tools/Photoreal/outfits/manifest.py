"""Writes People/parts/MANIFEST_outfits.json from the files that are really there.

  .../venv/bin/python Tools/Photoreal/outfits/manifest.py
"""
import glob
import json
import os

import numpy as np
from PIL import Image

from body import CACHE, ROOT

Image.MAX_IMAGE_PIXELS = None
OUT = os.path.join(ROOT, "Data", "Photoreal", "People", "parts")
CAST = json.load(open(os.path.join(ROOT, "Tools", "People", "cast.json")))["cast"]
SRC = {"wool (herringbone wadmal)": "https://polyhaven.com/a/poly_wool_herringbone", "apron tabby": "https://polyhaven.com/a/hessian_380", "linen of the white sash": "https://polyhaven.com/a/rough_linen", "felt": "https://ambientcg.com/view?id=Fabric034",
       "hide": "https://polyhaven.com/a/fabric_leather_02", "belt leather": "https://polyhaven.com/a/brown_leather", "worn leather": "https://ambientcg.com/view?id=Leather014", "rust": "https://ambientcg.com/view?id=Metal021"}
people = {}
for s in CAST:
    c = s["id"]
    if not os.path.exists(os.path.join(OUT, c + "_outfit.blend")):
        people[c] = dict(status="NOT DELIVERED")
        continue
    q = np.load(os.path.join(CACHE, "geo", c + "_low.npz")); z = np.load(os.path.join(CACHE, "geo", c + ".npz"))
    meta = json.loads(str(z["meta"])); pj = json.load(open(os.path.join(CACHE, "geo", c + "_paint.json")))
    names = [m["name"] for m in meta]
    tr, size = {}, None
    for l, p in ((0, ""), (1, "l1_"), (2, "l2_")):
        live = ~q[p + "drop"]
        tr[f"LOD{l}"] = int(live.sum())
        if l == 0:
            v = q["x"][np.unique(q["F"][live])]
            size = np.ptp(v, axis=0).round(3).tolist()
    tex = {os.path.basename(f): list(Image.open(f).size) for f in sorted(glob.glob(os.path.join(OUT, "textures", c + "_outfit_*.png")))}
    hide = ["hide_torso", "hide_upperarm", "hide_forearm", "hide_thigh", "hide_foot"] + (["hide_shin"] if any(n.startswith("wrap_") or n == "hose" for n in names) else [])
    hat = any(n in ("cap", "hood") or n.startswith(("nal", "kerchief")) for n in names)
    people[c] = dict(file=c + "_outfit.blend", replaces=f"the clothes inside Data/People/{c}_LOD0.glb (and its LODs)", objects=[c + "_outfit", c + "_outfit_LOD1", c + "_outfit_LOD2", "armature " + c],
                     tris=tr, size_m_bind_pose=size, material_slots=[c + "_outfit", c + "_outfit_cloth"] + ([c + "_outfit_masked"] if pj["masked"] else []), textures=tex, texels_per_cm=pj["px_cm"], albedo_mean_linear=pj["albedo_mean"],
                     garments=[n for n, m in zip(names, meta) if m["cloth"]], fittings=sorted({n.rstrip("0123456789") for n, m in zip(names, meta) if m["gear"]}),
                     masked_parts=pj["masked"], delete_skin_groups=hide, delete_hide_torso_and_collar_only_below_z=json.load(open(os.path.join(CACHE, "geo", c + "_join.json")))["hide_torso_below_z"], delete_hide_torso_and_collar_also_beyond_x=json.load(open(os.path.join(CACHE, "geo", c + "_join.json")))["hide_torso_beyond_x"], delete_hair_group_under_cap=hat, delete_hair_above_z=json.load(open(os.path.join(CACHE, "geo", c + "_join.json")))["hair_above_z"], delete_beard_below_z=json.load(open(os.path.join(CACHE, "geo", c + "_join.json")))["beard_below_z"], delete_hair_behind_y=json.load(open(os.path.join(CACHE, "geo", c + "_join.json")))["hair_behind_y"], dressed_preview=f"preview/{c}_dressed.glb")
if "file" in people["islander_woman"]:
    people["islander_woman"]["note"] = "cast.json gives her a headscarf, CONTRACT.md calls her bare-headed. Both work: the scarf is the faces whose 'part' attribute names kerchief* / fringe_kerchief; delete them and keep her crown hair."
DET = json.load(open(os.path.join(CACHE, "geo", "details.json")))
for c in people:
    f = os.path.join(CACHE, "geo", c + "_pokes.json")
    if "file" in people[c] and os.path.exists(f):
        people[c]["pushed_through_cm2_LOD0_worst_frame"] = json.load(open(f)).get("LOD0")
man = dict(
    domain="people / clothes and gear", units="metres, Z up, facing -Y, wearer's left +X, A-pose bind; the game's 53 bones, unchanged",
    made_by="Tools/Photoreal/outfits: patterns cut in 2D and draped with our own position-based cloth solver (cloth.py; not Blender's cloth), settled again in the first idle frame; the hide jerkins are taut shells built on the dressed body (hides.py); fittings modelled; one atlas per person painted at 8192 and shipped at 4096; skirt weights solved over 27 frames of the game's clips (fitw.py); sitting, cowering and kneeling folds solved separately and stored as shape keys (seat.py)",
    joining=["delete_skin_groups: remove body faces whose vertices are all in these CONTRACT.md groups; hide_torso and hide_collar only below the given z, and also wherever |x| is beyond the given x (the shoulders), so that no skin shows in an armhole",
             "delete_hair_group_under_cap, delete_hair_above_z, delete_hair_behind_y, delete_beard_below_z: hair cards wholly beyond the line (metres, bind pose) pierce the headgear and must go",
             "last, run finish.through(<id>, hair or beard object) from Tools/Photoreal/outfits/finish.py (or do the same test): it tucks a fringe under the edge of the headgear and removes hair faces that come out through the cloth further in",
             "with those deletions every dressed person (body, face, hair, clothes) is under 90,000 triangles in LOD0, measured by check.py on preview/<id>_dressed.glb with the *_body.blend files of 29 Dec 05:29-05:31; if a body or its hair grows, count again: lower CAP in Tools/Photoreal/outfits/low.py and run all.py <id> --steps lpf (needs the working files, all.py <id> --steps glpf remakes them)",
             "preview/<id>_dressed.glb is a proof of fit with simplified hair and eye materials, not a game file"],
    motion_tested="idle, walk, run, sit, net_throw, creep, cower, fall_back; kneel_tend; skirts have no cloth bones. What is left of one layer showing through another is measured per person in pushed_through_cm2_LOD0_worst_frame (cm2 in a side view, at the worst sampled frame of each clip; it counts what stands out by up to 3 cm and leaves out small fittings, so look as well)",
    people=people,
    importer_needs=["join <id>_outfit with <id>_body, then export one skinned FBX per LOD (max 4 influences, already so)",
                    "three materials on one atlas: <id>_outfit (hide, metal, wood, rope), <id>_outfit_cloth (wool and linen: Cloth shading model or a fuzz term), <id>_outfit_masked where present (mail curtain, frayed threads, fur, wool wisps) as Masked, clip 0.5, alpha in BaseColor.a; all Two Sided",
                    "the shape keys pose_sit, pose_cower and pose_kneel_tend must be exported as morph targets, and the game must drive the one of the running clip from 0 to 1 while it blends in; without them a skirt opens like a tube when its wearer sits",
                    "thread-scale tiling detail: tiling_details below, on the second UV set 'metric' (metres; divide by tile_metres), masked by the vertex colour 'detail' (R wool, G linen, B hide); add the normal to the atlas normal, colour x 2 x Tone.R, roughness + Tone.G - 0.5",
                    "import custom normals (the fur and thread cards are shaded with the cloth's normals); tangents MikkTSpace; normal maps are OpenGL +Y: flip green for Unreal",
                    "ORM: R = ambient occlusion, G = roughness, B = metallic; linear",
                    "each face carries an integer attribute 'part', index into the object's custom property 'parts' (JSON list of names): use it to drop a garment",
                    "fade the tiling detail out beyond about 3 m, where it would shimmer"],
    tiling_details=DET,
    sources=[dict(what=k, url=u, licence="CC0 1.0", how="weave / grain / colour variation at true scale, recoloured and worn in our own shaders") for k, u in SRC.items()],
    own_work="everything else (patterns, drapes, fittings, 2/2 twill and flax linen woven thread by thread, nalbinding, mail rings, sealskin fur, wool wisps of the fleece, stitches, dirt, wear)", reference_photos="Data/Photoreal/_refs/outfits (looking only, see SOURCES.txt)")
p = os.path.join(OUT, "MANIFEST_outfits.json")
json.dump(man, open(p, "w"), indent=1)
print(p); [print(k, v.get("tris"), v.get("material_slots"), v.get("textures"), v.get("status", "")) for k, v in people.items()]
