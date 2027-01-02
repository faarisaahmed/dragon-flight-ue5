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
    "rebuild": "Fifth round, on top of the finished people: stance.py, then bl.py --cpu round5.py -- <ids> drop,wool,tex,export,stance. Before that, Tools/Photoreal/people: gather.py (bl.py --cpu), then with bl.py --cmd <venv python> mend.py (fittings, hair), wear.py (every garment as an even sheet with its bone weights: remesh.py; fold.py: written weights for skirts and tails, pelvis to thigh to calf, evened where the cloth folds; skirt.py: the women's skirt, its cut and its weights; shawl and fleece are fitted to the clips; scarf.py: the head-cloths), make.py (cloth order, hidden cloth away, sewn edges, atlas and its painting), cull.py (face.py: expression, bearing and small asymmetries; brow.py: the brow hair; what is never seen goes, cloth that comes through is laid in), settle.py (skirt, coat and what hangs at the belt let down as cloth in sit, cower and kneel_tend: three pose shapes; poses.py: when they work), tex.py (look.py), then export.py (bl.py --cpu), cull.py --report, view.py (bl.py, pictures; SHAPES=0: bones only), skirt_check.py, check.py --old, manifest.py. glance.py: quick sheets of a garment in the clips. Sources: People/parts (blends and textures). People/parts does not need to ship.",
    "clothes changed in the third round": {"islander_gaelwoman": "a short shawl pinned on the breast instead of the long cloak, stockings, a linen head-cloth tied in the nape", "both women": "a skirt to the ankle, straight in front and full behind, that goes over the knees with the thighs and hangs with calves and feet (skirt.py; measured in every frame by skirt_check.py)", "islander_woman": "a hip apron to a hand below the knee with the surface and weights of the skirt, stockings, a brown head-cloth tied in the nape", "men": "tails that go from the pelvis to the thigh; hoods with a gusset over the crown and their own hide: watch harbour seal, hornman brown calf, netthrower grey sheep", "all": "every clip is carried by the 53 bones; only the lap of sit, cower and kneel_tend has a pose shape since the fourth round"},
    "changed in the fourth round": {"pose shapes": "pose_sit, pose_cower and pose_kneel_tend in the FBX of all nine, LOD0 to 2: how skirt, apron, coat, belt gear and sash lie seated, crouched and on one knee, from a cloth simulation over legs and ground. Weight 0 in idle, walk, run, creep and the fighting clips: those are as before", "heads": "head-cloths looser, folded into the knot, with a rolled edge and hair at the brow; hoods with folds and a finer seam", "wool": "folds at elbow, wrist, armpit and belt in the normal map (the quilted coats have none)", "brows": "no strokes stacked on each other", "LOD1 and LOD2": "a sheet that loses more than 15 percent of its area when it is made coarser is thinned from LOD0 instead (it was the shawl of islander_gaelwoman); skin and shift are drawn in under the thinned clothes"},
    "changed in the fifth round": {
        "clothes": "the kirtle, tunic or coat of all nine has real folds in the mesh, from a cloth simulation in the standing pose with more stuff than the body needs (drop.py), laid into LOD0 where the folds need points, finer ones in the normal map (wool.py); faded, greased, worn and muddy cloth, other colours for breeks, jerkins and the woman's head-cloth (paint.py)",
        "skin and hair": "uneven skin with weather-red cheeks, nose and ears, veins, freckles and chapped lips, each person otherwise (paint.py); strands of many shades (look.py); loose strands at brow, temple and nape of both women (strands.py)",
        "build": "girth of belly, chest, hips and limbs differs from person to person (BUILD in wool.py), skin and clothes together; bones, heights and hands are unchanged",
        "stance": "idle, idle_b, idle_c, idle_wait, idle_f, walk_f and walk_f_m: weight over the feet, hip shifted, arms loose, a small turn of head and shoulders. Same names, lengths, 53 bones and feet (stance.py). Data/Photoreal/People/Anims/A_<clip>.fbx replace the files of that name in Data/People/Anims"},
    "changed in the sixth round": {
        "islander_woman": "the dress hangs from the shoulders and lies across the chest, narrower and lower shoulders; livelier face: brows, slight asymmetry, eyes that look at something",
        "coats": "netthrower brown and worn, watch grey-green. textures/tiund_netthrower_outfit_b_BaseColor.png is a second coat (undyed, brown hood, rust sash) for a second man at the rack: same mesh, Normal and ORM, a material instance with this BaseColor; view.py draws it with lod 0b",
        "stance": "the loaded knee stands at about 173.6 degrees, elbows, wrists and fingers looser, head and hands turned to something, arms lower in the walk. Same names, lengths, 53 bones and feet"},
    "changed in the seventh round": {
        "warm_hands": "new clip, People/Anims/A_warm_hands.fbx, 271 frames, loop, made from idle_b: a man at a fire, elbows at the ribs, forearms up, palms to the flames, weight on one leg, head bent (stance.py). The old clip warm stays as it was",
        "walk_f, walk_f_m": "shoulders turn against the hips, a little sway, arms from the shoulder, head up. Same length, bones and feet",
        "islander_woman": "other shares of left and right leg in skirt and apron below the knee, LOD0 to 2 (hem.py, between cull.py and export.py): the tears in the front of walk_f are gone. In run the leading knee shows a little more than before"},
    "changed in the eighth round": {
        "six hunters and islander_woman": "creases at elbow, armpit, waist, knee and ankle, a trunk garment that hangs over a belt which sags a little, calves and ankles instead of pipes, uneven lower hems, dirt at hems, cuffs, knees and shins, in the mesh of LOD0 to 2 and in the outfit maps (worn.py, after wool.py and hem.py, before export.py; round8.py runs the steps). Faces, uv, weights and pose shapes are unchanged",
        "skin": "shade between brow and lid and under the lower lip, shorn beard on the men, a little more red on nose and cheeks (paint.py)",
        "hands": "no two fingers bend alike in idle, idle_b, idle_c, idle_wait, idle_f, warm_hands, walk_f, walk_f_m; A_sit.fbx is new in People/Anims: the game's clip with a loose left hand, every other bone as it was (stance.py)"},
    "slots": {"known to the importer": ["<id>_skin", "<id>_eyes", "<id>_lashes", "<id>_brows", "<id>_beard", "<id>_hair", "<id>_outfit", "<id>_outfit_masked"], "new, LOD0 only": ["<id>_cornea"]},
    "vertex data": {"UVMap": "atlas", "metric": "second uv set in metres, for the tiling thread maps (wool: times 1.7, a finer thread, so the tile sizes below stay as they are)", "detail": "vertex colour: R wool, G linen, B hide"},
    "textures": "PNG, metal-rough, OpenGL normals (the importer flips green). ORM = occlusion, roughness, metal. skin atlas: left half head, right half body. skin_Scatter R = how far light goes in. Hair alpha is ready for a clip at 0.35 or a dither.",
    "importer": [
        "clips: take People/Anims/A_*.fbx of this folder in place of the ones with the same name in Data/People/Anims",
        "pose shapes: DragonPeopleImport.cpp sets bImportMorphTargets = false. It has to be true, with a curve pose_sit, pose_cower and pose_kneel_tend in each clip from pose_shapes.json (weight per frame; the clips not named there have 0). Recompute Tangents on for the outfit, or the light on the lap is wrong. WITHOUT this sit, cower and kneel_tend look as they did before: stretched skirts, coat sides that stand off",
        "cornea: a master of its own (translucent or thin, IOR 1.45, roughness 0.03, no shadow); until then hide the slot",
        "skin: Subsurface Profile with the strength from <id>_skin_Scatter R, two specular lobes; 8192 x 4096 maps must not be capped",
        "hair, beard, brows, lashes: Hair shading model, two-sided, tangent along v, dithered mask",
        "import vertex colours and custom normals, MikkTSpace tangents",
        "outfit: OD_Wadmal (tile 0.094 m), OD_Linen (0.1 m), OD_Hide (0.25 m) Normal and Tone on uv set 'metric', masked by the vertex colour, faded out beyond 3 m; cloth fuzz from R + G",
        "eyes: <id>_eyes_Normal.png for the wet film",
    ],
    "known faults": ["islander_woman, walk_f: a small fold where skirt front meets hem, between the legs", "run_f frames 6 to 11: the hips are turned some 50 degrees against the run and the legs cross; the inner side of the leading shin still shows beside the skirt. 53 bones cannot follow it: a few skirt bones or cloth simulation in the engine would", "pose shapes hold the cloth of one frame: the legs move at most 13 degrees within those clips, the folds do not move with them", "kneel_down, heave: the shapes fade in with the bend of thigh and calf, halfway the cloth is a mixture, not a simulation", "islander_woman LOD2: a small patch of the shift shows at the back of one shoulder", "tiund_netthrower LOD2: a small gap at the armpit", "islander_oldman LOD2: the fleece has no locks and is yellower than in LOD1", "both women, kneel_tend: more of the stocking shows than before (worst frame 69 cm2, was 37 and 32)"],
    "faces and bearing": "every person has an own rest expression, gaze and bearing (head, neck, shoulders, fingers) laid into the rest mesh; the rest pose of the bones is unchanged (face.py)",
    "motion_check": {"what": "cm2 per side view, worst frame of each clip (cull.py --report): skin or hair showing through cloth; a garment showing through the one worn over it as [in the open cloth, within 15 mm of the upper garment's hem or armhole]; pairs: mean over all clips", "people": poke},
    "files": files, "texture_files": tex,
    "credits": [s["credit_required"] for s in H["sources"] if s.get("credit_required")],
    "sources": {"bodies and heads": H["sources"], "clothes": O["sources"]},
}
json.dump(M, open(os.path.join(C.OUT, "MANIFEST_people.json"), "w"), indent=1)
print(len(files), "files,", len(tex), "textures,", round(sum(d["MB"] for d in files.values()) + sum(d["MB"] for d in tex.values())), "MB; warnings:", {k: d["check_warnings"] for k, d in files.items() if d["check_warnings"]}, "over 90k:", [k for k, d in files.items() if d["tris"] > 90000])
