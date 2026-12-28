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
 {"name": "everything else", "maker": "made here in code (Tools/Photoreal/heads)", "licence": "own work", "used_for": "eyes, hair cards and atlas, wrinkle strokes, freckles, capillaries, hands, all masks"}]
P = {}
for c in K.IDS:
    tx = {os.path.basename(p): size(K.TEX + "/" + p) for p in sorted(os.listdir(K.TEX)) if p.startswith(c + "_") and "_outfit_" not in p}; v = V[c]
    P[c] = {"file": rel(K.PARTS + f"/{c}_body.blend"), "tris": v["tris"], "total_tris": v["total"], "tris_left_after_hidden_skin": v["left"], "tris_left_with_headgear": v["left_with_headgear"], "material_slots": v["slots"], "rest_pose_difference_mm": round(v["rest_mm"], 4), "bone_axes_difference_deg": round(v["turn_deg"], 4), "contract_check": v["bad"] or "PASS", "age": R[c]["age"], "blend_of_scans": R[c]["mix"], "textures": tx}
M = {"what": "nine people: bodies, heads, hands, eyes, teeth, hair on the unchanged 53-bone rig; clothes come from Tools/Photoreal/outfits", "contract": rel(K.PARTS + "/CONTRACT.md"), "sources": SRC, "people": P, "shared_textures": {p: size(K.TEX + "/" + p) for p in ("hair_atlas_IdRootDepthAlpha.png", "hair_atlas_Normal.png")},
 "conventions": {"normal_maps": "OpenGL (+Y), tangent space of the LOD0 mesh", "ORM": "R occlusion, G roughness, B metal (0)", "Scatter": "R thickness (1 thick, 0 thin: ears, nostrils), G cavity (0.5 flat), B blood", "hair_BaseColor": "RGBA, alpha test 0.33", "IdRootDepthAlpha": "R strand id, G root to tip, B depth in the card, A alpha"},
 "importer": {"skin": "Subsurface Profile shading; profile about 2.1 mm red mean free path (1, 0.37, 0.19); opacity from Scatter.R; specular lowered by ORM.R; a second roughness lobe or clear coat 0.1 / 0.3", "eye": "ball lit without specular inside uv radius 0.262 (iris), wet outside; cornea and tearline: translucent, colour 0, specular/IOR 1.34 with the Fresnel term CAPPED at about 0.085 and faded out from uv radius 0.28 to 0.44 (otherwise the steep rim mirrors the cheek over the iris), roughness 0.02-0.04, no shadow", "hair": "Hair shading model, two-sided, masked 0.33, Scatter about 0.5; keep custom normals on import; colour maps are already brightened x1.75 for the light lost between cards, lower to taste if hair looks too light", "lods": "LOD1: drop caruncle rings, half the hair cards (widen x1.4), skin maps at 2048; LOD2: eyes, tearline, lashes and brows merged into the skin map, hair as one shell of the widest cards"}}
json.dump(M, open(K.PARTS + "/MANIFEST_heads.json", "w"), indent=1); print("manifest", len(P), "people", {c: P[c]["contract_check"] for c in P})
