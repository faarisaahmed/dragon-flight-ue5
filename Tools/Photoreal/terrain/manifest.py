"""MANIFEST_terrain.json from what is really on disk.   python3 manifest.py"""
import json
import os

from PIL import Image

import common as C

Image.MAX_IMAGE_PIXELS = None
GR = os.path.join(C.ROOT, "Data", "Photoreal", "Ground")
rel = lambda p: os.path.relpath(p, C.ROOT)  # noqa: E731
layers = json.load(open(os.path.join(GR, "layers.json")))
chk = json.load(open(os.path.join(C.CACHE, "checks.json")))
WHAT = {
    "Heightmap_8129.r16": "The land the game builds (5.536 m a cell). Same format as today: little-endian uint16, metres = (v - 32768) / 32.",
    "Heightmap_4033.r16": "Every second sample: runtime sea, lakes.py, validate_hunt.py.",
    "Heightmap_8129.png": "16-bit copy.", "Heightmap_4033.png": "16-bit copy.",
    "World.json": "rivers, falls, lakes2 and lakes recomputed on the new land; everything else as today. rivers[117] is still the Lundr stream of Hunt.json.",
    "Places.json": "Unchanged copy.", "Settlements.json": "Unchanged copy.", "Hunt.json": "Unchanged copy.", "GroundNoise_1024.png": "Unchanged copy.",
    "Masks_4096.png": "R forest, G fertility, B glacier ice, A inland water, on the new land.", "Masks_4096_web.png": "Same picture (the name the web tools use).",
    "Masks2_4096.png": "R slope, G firn (snow on glacier ice), B pads, A dry (lake_mask.py).", "Masks3_4096.png": "Unchanged (R woodland, G volcanic, B moorland).",
    "Flow_4096.png": "log catchment of the new streams.", "Coast_8192.png": "clip((metres from the shore, + at sea) + 24) * 2.",
    "Cover_A_4096.png": "NEW, optional: weights R Heath, G Bog, B Scree, A Rock as in the review pictures.",
    "Cover_B_4096.png": "NEW, optional: R Boulder, G Peat, B freshness of the turf, A wetness.",
    "cliff_placements.json": "NEW: cliff kit pieces (piece, x, z, base, yaw, scale, sink, set).",
    "stone_placements.json": "NEW: 140 000 small stones in the turf below the crags; rows [x, z, ground, yaw, scale, piece index].",
}
files = []
for f in sorted(os.listdir(C.OUT)):
    if f.startswith("MANIFEST") or f.startswith("."):
        continue
    p = os.path.join(C.OUT, f)
    e = dict(file=rel(p), what=WHAT.get(f, ""), MB=round(os.path.getsize(p) / 1e6, 1))
    if os.path.exists(os.path.join(C.OLD, f)):
        e["replaces"] = "Data/World/" + f
    if f.endswith(".png"):
        im = Image.open(p); e["size"], e["mode"] = im.size, im.mode
    files.append(e)
OLDK = {"Grass", "Heath", "Mud", "Scree", "Shingle", "Sand", "Forest", "Snow", "Basalt"}
ground = []
for k in sorted(os.listdir(GR)):
    d = os.path.join(GR, k)
    if not os.path.isdir(d) or k not in layers:
        continue
    im = Image.open(os.path.join(d, f"T_{k}_diff.jpg"))
    ground.append(dict(key=k, files=sorted(rel(os.path.join(d, q)) for q in os.listdir(d)), size=im.size, new_key=k not in OLDK, **layers[k], licence="CC0 (Poly Haven)", source=["https://polyhaven.com/a/" + s for s in dict.fromkeys(layers[k]["scans"])]))
doc = dict(
    domain="terrain", made_by="Tools/Photoreal/terrain (common, dem_fetch, fit, constraints, land, build, world, placements, ground, checks, view)",
    files=files, ground=ground,
    ground_not_made=sorted(k for k in list(OLDK) + ["Peat", "Boulder"] if k not in {g["key"] for g in ground}),
    kept_as_today="CliffMacro, FarRock, FarGrass, FarSnow: the shader uses their channel statistics as noise, new pictures there would break its thresholds.",
    integration=[
        "Point the builder and the runtime at these files (or copy them over Data/World and the ground textures); nothing in Data/World was touched.",
        "LandscapeShader.inl: the layer tints were tuned to the old scans. Set TINT near 1 and DESAT 0, and take the tile size and IML of each layer from `ground` here.",
        "Boulder and Peat are new layers: add their samples, or leave them out (the land works without them).",
        "Place cliff_placements.json and stone_placements.json as instanced Nanite meshes (HISM with cull distances). No importer reads them today. World.json cliffs.stacks are in the list as set `named_stack`: do not place both.",
        "Turf freshness tint (Cover_B.b: dry 1.24,1.00,0.78 to fresh 0.74,1.10,0.56), the terracette and tussock bump and the basalt flow bands of the review pictures live in view.py, land_material(); the game shader has to take them over to look the same.",
        "World.json `lakes` (the square water bodies DragonArchipelagoBuilder places) was rewritten from the new `lakes2`: today's old boxes would float over the new land. Use World.json, the masks and the heightmap together, never one without the others.",
        "The review pictures are Blender renders of these files, not the game: water, foam, sky, haze and clouds belong to view.py. A kit piece not exported when a picture was made is stood in by the nearest piece of its family.",
        "Sheer sea walls need the cliff kit: a heightfield alone stretches there. 62 of 2213 path points and 7 of 458 plots now have ground newly steeper than 45 degrees in the 40 m ring around them (heights at the points themselves are unchanged); see checks and look at them in the game.",
        "Rebuild everything baked from the land: map ink (map_ink.py), scatter, foliage, lair and site snapping, navigation. Nothing of that was run here.",
    ],
    checks=chk,
    credits=["Relief: ArcticDEM v4.1 2 m mosaic. DEM(s) created by the Polar Geospatial Center from Maxar imagery. CC BY 4.0. https://www.pgc.umn.edu/data/arcticdem/ (must appear in the game's credits)",
             "Ground scans: Poly Haven, CC0."],
)
json.dump(doc, open(os.path.join(C.OUT, "MANIFEST_terrain.json"), "w"), indent=1, ensure_ascii=False)
print(len(files), "files", [g["key"] for g in ground], "not made", doc["ground_not_made"])
