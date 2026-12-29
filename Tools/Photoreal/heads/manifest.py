"""parts/MANIFEST_heads.json from the finished files. python3 manifest.py   (after verify.py)"""
import json, os, struct, common as K
R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json")); V = json.load(open(K.CACHE + "/verify.json")); rel = lambda p: os.path.relpath(p, K.ROOT)


def size(p):
    from PIL import Image
    return list(Image.open(p).size)


SRC = [
 {"name": "Infinite, 3D Head Scan by Lee Perry-Smith", "maker": "Lee Perry-Smith / Infinite-Realities (ir-ltd.net, triplegangers.com); packaged by Morgan McGuire, Computer Graphics Archive (casual-effects.com/data)", "licence": "CC BY 3.0", "credit_required": "Infinite, 3D Head Scan by Lee Perry-Smith is licensed under a Creative Commons Attribution 3.0 Unported License (www.ir-ltd.net)", "used_for": "skin colour, pores and part of the head shape of every person (always blended with other sources, repainted)"},
 {"name": "Abraham Lincoln life mask 1865 (NPG.71.26)", "maker": "Smithsonian, National Portrait Gallery, 3D digitisation", "licence": "CC0", "used_for": "wrinkle relief and part of the shape of some men, blended"},
 {"name": "Abraham Lincoln life mask 1860 (NPG.71.24)", "maker": "Smithsonian, National Portrait Gallery, 3D digitisation", "licence": "CC0", "used_for": "wrinkle relief and part of the shape, blended"},
 {"name": "Helen Keller cast (NPG.75.16)", "maker": "Smithsonian, National Portrait Gallery, 3D digitisation", "licence": "CC0", "used_for": "relief and part of the shape, blended"},
 {"name": "MakeHuman base mesh, targets, system skins, teeth_base, tongue01", "maker": "MakeHuman community / Data Collection AB, Joel Palmius, Jonas Hauquier", "licence": "CC0", "used_for": "topology, bodies, weights, age marks in the skin, teeth and tongue"},
 {"name": "everything else", "maker": "made here in code (Tools/Photoreal/heads)", "licence": "own work", "used_for": "eyes, hair strips and strand atlas, wrinkle strokes, freckles, capillaries, hands, all masks"}]
P = {}
for c in K.IDS:
    tx = {os.path.basename(p): size(K.TEX + "/" + p) for p in sorted(os.listdir(K.TEX)) if p.startswith(c + "_") and "_outfit_" not in p}; v = V[c]
    P[c] = {"file": rel(K.PARTS + f"/{c}_body.blend"), "tris": v["tris"], "total_tris": v["total"], "tris_left_after_hidden_skin": v["left"], "tris_left_with_headgear": v["left_with_headgear"], "material_slots": v["slots"], "rest_pose_difference_mm": round(v["rest_mm"], 4), "bone_axes_difference_deg": round(v["turn_deg"], 4), "contract_check": v["bad"] or "PASS", "age": R[c]["age"], "blend_of_scans": R[c]["mix"], "textures": tx}
M = {"what": "nine people: bodies, heads, hands, eyes, teeth, hair on the unchanged 53-bone rig; clothes come from Tools/Photoreal/outfits", "contract": rel(K.PARTS + "/CONTRACT.md"), "sources": SRC, "people": P, "shared_textures": {p: size(K.TEX + "/" + p) for p in ("hair_atlas_IdRootDepthAlpha.png", "hair_atlas_Normal.png")},
 "conventions": {"normal_maps": "OpenGL (+Y), tangent space of the LOD0 mesh", "ORM": "R occlusion, G roughness, B metal (0)", "Scatter": "R thickness (1 thick, 0 thin: ears, nostrils), G cavity (0.5 flat), B blood", "hair_BaseColor": "RGBA; coverage of single hairs, meant for dithered masking (see importer.hair)", "IdRootDepthAlpha": "R strand id, G root to tip, B depth in the card, A alpha"},
 "importer": {
  "skin": "Subsurface Profile shading (or Substrate slab); mean free path scales with Scatter.R: R=0 about 0.15 mm (nails, lid edge), R=1 about 1.3 mm, colour (1, 0.37, 0.19); specular lowered by ORM.R; second roughness lobe or clear coat 0.1 / 0.3 for the oily layer",
  "eye": "eye ball: little specular (0.15), roughness 0.55. cornea: translucent surface, colour 0, IOR 1.45, roughness 0.02-0.03 inside uv radius 0.26, 0.075 with the eye normal map outside uv radius 0.32 (wet white of the eye). tearline: same with roughness 0.03, IOR 1.5. No shadows from cornea and tearline. Without this layer the eyes look dry",
  "hair": "Hair shading model, two-sided, tangent along v of the UV map (hair direction), roughness 0.30-0.35, scatter 0.4; masked with DitherTemporalAA(alpha remapped 0.28..0.85 -> 0..1; lashes and brows 0.12..0.55), NOT a hard 0.33 test, which swells the hairs into solid bands; give the alpha mips preserved coverage; import the custom normals (no recompute); IdRootDepthAlpha.R shifts tangent and tint per hair, .G darkens the root; colour maps are true hair albedo x1.35 for the light lost between strips",
  "lods": "LOD1: drop caruncle rings, half the hair strips (widen x1.4), skin maps at 2048; LOD2: eyes, tearline, lashes and brows merged into the skin map, hair as one shell of the widest strips",
  "today": "the game's importer has no Hair or Subsurface Profile material, no dithered mask and no separate cornea: these three materials must be made once and assigned by slot name (*_skin_*, *_cornea/_tearline, *_hair/_beard/_brows/_lashes)"}}
json.dump(M, open(K.PARTS + "/MANIFEST_heads.json", "w"), indent=1); print("manifest", len(P), "people", {c: P[c]["contract_check"] for c in P})
