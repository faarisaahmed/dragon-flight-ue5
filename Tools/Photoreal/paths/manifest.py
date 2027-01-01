"""Writes Data/Photoreal/Materials/MANIFEST_paths.json from mats.json, pieces.json and PT_masks/masks.json.   python3 manifest.py"""
import json
import os

import track as T

HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(T.PR, "Materials"); rd = lambda *p: json.load(open(os.path.join(*p)))  # noqa: E731
P = rd(HERE, "pieces.json"); pieces = {}
for f, r in P.items():
    n = f[:-4].split("_lod")[0]; k = n.split("_")[2]; q = pieces.setdefault(k, dict(what=r["what"], variants={})); q["variants"].setdefault(n, {})[f"lod{r['lod']}"] = dict(file="Village/" + f, tris=r["tris"]); q["slots"] = sorted(set(q.get("slots", [])) | set(r["slots"]))
RULE = dict(
    lip="on the edge line where the step is deeper than 3 cm, one every 0.62 m at least, 7 of 10 places; +X towards the bare earth, local y along the edge, sunk 1.2 cm; out to 34 m", sod="inside the edge (2-26 cm), 0.5-1 per m2, more in mud; to 24 m",
    stone="bare earth: 0.25 per m2 in mud, 0.6 on dry earth, 1.5 where it is washed; sunk 1.2 cm; to 30 m", brushwood="over black mud on level, much used ways (wetness > .66, slope < .13), every second place, 11 m apart; to 48 m. The other places get four dress_steppingstone_* of the village kit, 0.58 m apart",
    straw="1 per m2 at byre doors falling off over 7 m, half that at house doors, 2 at hay racks; to 16 m", peat="0.2 per m2 at house doors (6 m), 2 at peat stacks (2 m); to 16 m", droppings="0.05 per m2 within 1.3 m of a way, 0.35 near byres and gates; to 16 m", pat="1 in 150 m2, 1 in 20 near byres; to 16 m",
    wool="1 in 120 m2, 1 in 20 at gates; to 16 m", shells="1 per m2 at boat sheds (5 m), 0.35 at fish racks; to 16 m", scales="0.7 per m2 at boat sheds, 0.5 at fish racks; to 16 m", chips="3 per m2 at firewood and chopping blocks, falling off over 1.3 m; to 16 m", ropeend="1 in 20 m2 at boat sheds, 1 in 4 at net heaps; to 16 m")
for k, q in pieces.items():
    q["where"] = RULE[k]
J = dict(
    about="Paths and trodden ground. Made by Tools/Photoreal/paths (mats.py, pieces.py, masks.py, lay.py). Course and width come from World/Paths.json and Settlements.json and are not changed here.",
    sets=rd(HERE, "mats.json"), pieces=pieces, piece_lods="LOD0 to 6 m, 1 to 14, 2 to 30, 3 beyond (or Nanite: turn on for stone, sod, peat, shells, droppings, pat; the others are thin and keep the LODs). Shared materials of the village kit; roughness and colour get the same rain value as the ground.",
    masks=dict(folder="Materials/PT_masks", index="Materials/PT_masks/masks.json", channels="see the note in masks.json", use="import linear (no sRGB), uncompressed or BC7; world aligned: u = (x - cx) / span + .5, v = (z - cz) / span + .5"),
    rules=dict(code="Tools/Photoreal/paths/track.py, Track.at(x, z)", distance="d = distance to the way minus half its own width; that width wanders by wavelengths of 7, 2 and 0.5 m; the 5th number of a node is the mean", bare="d < 0", trampled="0 to 0.55 m outside: PT_Trample in the colour of the grass that stands there, flat grass only",
               wetness="hollow of the land (relative height, slope) plus doors, byres, wells; mud from .54 to .70, washed earth on slopes over about .16", strip="ways that few walk keep a green strip in the middle, and the least used are nearly grown over", around="where it is worst the way splits and goes round", yards="house wear (kit_stone_turf_wear.json) is bare ground with the same edge", ruts="only the hunters' drag-road (World/Hunt.json)",
               pools="water fills hollows to their lowest rim, less in dry weather: a level sheet, never a shiny patch"),
    unreal=dict(
        layers="One landscape layer 'Trail' plus the grass layers. In its material function: Earth, Mud, Wash by mask A (R, G), sharpened by the Height maps (height blend, contrast about .25, noise of 1.9 m and 0.11 m on the weight); Trample where mask B alpha > .3. Edge: threshold mask A blue at .5 after adding noise of 0.42 and 0.12 m (+-6 cm) and the Trample height. No soft fade.",
        height="Near the camera virtual heightfield mesh or Nanite landscape tessellation with displacement: -B.r * 0.25 m, then the sets' own height (height_m in 'sets'). Needs texels of about 2 cm within 20 m; without tessellation use the dress_path_lip pieces and pixel depth offset, which carry the edge alone.",
        wet="Global rain value w. wet = (A.a * (.35 + .65 w) + .3 w); base colour * (1 - .5 wet), roughness * (1 - .52 wet).", water="Pools: one flat plane with the level from Track.water for each pool within 40 m (single layer water or a dark opaque material, base colour .020 .016 .011, roughness .025, index 1.33); beyond 40 m only mask B green as roughness .05.",
        prints="PT_Prints as mesh decals or DBuffer decals, 0.40 m square, one atlas cell each (cells in 'sets'), from Track.prints: about 3 to 8 per metre of a well used way, old cells more than fresh; fade out at 12-15 m; not more than about 400 in view. PT_Rut: decal strips 4 x 1 m along the drag-road only.",
        grass="Grass clumps stop where d < 0.07 m (density from mask A blue below .46). Small tufts (the sward meshes at scale .26 to .44, leaning up to 37 degrees to the path) stand from 4 cm inside to 15 cm outside the edge, about 20 per metre to 7 m, 12 to 16 m, 4 to 40 m, as HISM with the grass's own cull settings. In the trampled band use the nap meshes only.",
        instances="Place by PCG from the masks with the rules under 'pieces'. In one view at eye height about 50 lips, 40 sods, 20 to 40 stone groups, a dozen other things.",
        cost="Estimates, not measured in the engine: layer function 12 to 16 texture reads (three sets with base, normal, ORM and height; branch on the masks, so only trail pixels pay), masks 2 x 16 MB uncompressed for each settlement of 2048 (BC7 2 x 5.3 MB with mips), sets about 60 MB of video memory at 2K BC, decals under 0.3 ms at 400."),
    used_in_blender="scenes/kit.py calls paths/lay.py for every ground with ways. OLDPATH=1 gives the paths as they were.",
    licence="Own work, and scans from Poly Haven (CC0) as listed in each set under 'sources'. Photographs in _refs/terrain (geograph.org.uk, CC BY-SA 2.0, see SOURCES.txt) were only looked at; nothing of them is in any file.")
json.dump(J, open(os.path.join(M, "MANIFEST_paths.json"), "w"), indent=1); print(len(J["sets"]), "sets,", len(P), "pieces")
