"""MANIFEST_terrain.json from what is really on disk.   python3 manifest.py"""
import json
import os

from PIL import Image

import common as C
import rockmat

Image.MAX_IMAGE_PIXELS = None
GR = os.path.join(C.ROOT, "Data", "Photoreal", "Ground")
rel = lambda p: os.path.relpath(p, C.ROOT)  # noqa: E731
layers = json.load(open(os.path.join(GR, "layers.json")))
chk = json.load(open(os.path.join(C.CACHE, "checks.json")))
WHAT = {
    "Heightmap_8129.r16": "The land the game builds (5.536 m a cell). Same format as today: little-endian uint16, metres = (v - 32768) / 32.",
    "Heightmap_4033.r16": "The 11.16 m grid the Mac build and the runtime load. Fitted to the cliff pieces by the same rule as the 8129 map (placements.py, conform).",
    "Heightmap_8129.png": "16-bit copy.", "Heightmap_4033.png": "16-bit copy.",
    "World.json": "rivers, falls, lakes2 and lakes recomputed on the new land; everything else as today. NEW falls[].path = [[x, z, y], ...] from lip to foot, in front of the placed cliff pieces. rivers[117] is still the Lundr stream of Hunt.json.",
    "Places.json": "Unchanged copy.", "Settlements.json": "Copy; only the stored height of the 1,798 path way-points follows the new ground. Doors, plots, squares, boats and every x, z are as today.", "Hunt.json": "Unchanged copy.", "GroundNoise_1024.png": "Unchanged copy.",
    "Masks_4096.png": "R forest, G fertility, B glacier ice, A inland water, on the new land.", "Masks_4096_web.png": "Same picture (the name the web tools use).",
    "Masks2_4096.png": "R slope, G firn (snow on glacier ice), B pads, A dry (lake_mask.py).", "Masks3_4096.png": "Unchanged (R woodland, G volcanic, B moorland).",
    "Flow_4096.png": "log catchment of the new streams.", "Coast_8192.png": "clip((metres from the shore, + at sea) + 24) * 2.",
    "Cover_A_4096.png": "NEW, optional: weights R Heath, G Bog, B Scree, A Rock as in the review pictures.",
    "Cover_B_4096.png": "NEW, optional: R Boulder, G Peat, B freshness of the turf, A wetness.",
    "Strata_LUT.png": "NEW: the pile of lava flows, one texel = 0.5 m from -128 m up; read by the rock material (importer.rock_material).",
    "Strata_Offset_1024.png": "NEW: how far the pile lies tilted, metres = (v16 - 32768) / 256, over the whole world; read by the rock material.",
    "cliff_placements.json": "NEW: cliff kit pieces (piece, x, z, base, yaw, scale, sink, set; mirror = 1: x turned about).",
    "stone_placements.json": "NEW: small stones in the turf below the crags; rows [x, z, ground, yaw, scale, piece index]. Take the height from the loaded map.",
}
n_pieces = len(json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"])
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
    ground.append(dict(key=k, files=sorted(rel(os.path.join(d, q)) for q in os.listdir(d)), size=im.size, new_key=k not in OLDK, **layers[k], licence="CC0 (Poly Haven)" if layers[k].get("scans") else "own render of this project's CC0-based models (see made_from)", source=["https://polyhaven.com/a/" + s for s in dict.fromkeys(layers[k].get("scans", []))]))
rock = [dict(file=rel(os.path.join(GR, "Rock", f)), size=Image.open(os.path.join(GR, "Rock", f)).size, MB=round(os.path.getsize(os.path.join(GR, "Rock", f)) / 1e6, 1)) for f in sorted(os.listdir(os.path.join(GR, "Rock")))]
doc = dict(
    domain="terrain", made_by="Tools/Photoreal/terrain (common, dem_fetch, fit, constraints, land, build, evolve, gills, flows, rockmat, world, placements, fallpath, bakeground, ground, coast, seams, checks, ringcheck, view)",
    files=files, ground=ground, rock_textures=dict(files=rock, licence="CC0 (Poly Haven); T_RockNoise is made here", source=["https://polyhaven.com/a/" + s[1] for s in rockmat.SCANS]),
    importer=dict(rock_material=rockmat.recipe()),
    ground_not_made=sorted(k for k in list(OLDK) + ["Peat", "Boulder"] if k not in {g["key"] for g in ground}),
    kept_as_today="CliffMacro, FarRock, FarGrass, FarSnow: the shader uses their channel statistics as noise, new pictures there would break its thresholds.",
    known_faults=[
        "The review pictures draw kitlite.py's light copies of the pieces (up to 170 000 triangles, 1K textures), not the exported .glb; only rock_30m and rock_3m load the exported files near the camera (FULL=90).",
        "Close to: a black gap under the turf lip of some wall tops, an open ditch between the wall's crest and the land behind it, and soft texture with hard borders between material slots at 3 m. checks.py does not find these: its hollow-back test looks at the height map only.",
        "Nothing of this has been opened in Unreal."],
    integration=[
        "ROCK: build the material of importer.rock_material and retire the Basalt layer (its files stay for older set-ups). Cover_A.a (Rock) counts as Grass; the shader alone decides where rock shows. The same tint and the same turf go onto the cliff pieces.",
        "MIRRORED PIECES: placements with mirror = 1 need the piece's x turned about (instance scale -1, 1, 1, then the negative scale keeps Nanite's winding right; or a second mesh built with that scale). Ignoring it leaves gaps in the runs.",
        "Point the builder and the runtime at these files (or copy them over Data/World and the ground textures); nothing in Data/World was touched.",
        "LandscapeShader.inl: the layer tints were tuned to the old scans. Set TINT near 1 and DESAT 0, and take the tile size and IML of each layer from `ground` here.",
        "Boulder and Peat are new layers: add their samples, or leave them out (the land works without them).",
        "Place cliff_placements.json and stone_placements.json as instanced Nanite meshes (HISM with cull distances). No importer reads them today. World.json cliffs.stacks are in the list as set `named_stack`: do not place both.",
        "Turf freshness tint (Cover_B.b: dry 1.24,1.00,0.78 to fresh 0.74,1.10,0.56), the terracette and tussock bump and the basalt flow bands of the review pictures live in view.py, land_material(); the game shader has to take them over to look the same.",
        "World.json `lakes` (the square water bodies DragonArchipelagoBuilder places) was rewritten from the new `lakes2`: today's old boxes would float over the new land. Use World.json, the masks and the heightmap together, never one without the others.",
        "The review pictures are Blender renders of these files, not the game: water, foam, sky, haze and clouds belong to view.py. A kit piece not exported when a picture was made is stood in by the nearest piece of its family.",
        "THE MAP AND THE PIECES BELONG TOGETHER: both height maps are cut down inside every wall and ledge (as low as 0.6 m above its foot) and meet its turf behind. Without the pieces there are trenches along the coast; with other pieces the ground comes through. HeightAt under a wall therefore gives the floor inside the rock: landing, AI and foliage near sea_wall, wall and band pieces must trace against the pieces.",
        "The forest floor layer lies only where the forest mask (Masks_4096 R) plants trees; if the scatter is thinner than the mask, thin the layer with it.",
        "Small relief (hummocks 0.3 to 1 m, stream beds) is in the 8129 map; the 4033 map can only hold what is wider than about 25 m. For the Mac build add a displacement or bump from T_Heath_disp and T_Grass_disp under 60 m.",
        f"cliff_placements.json holds {n_pieces:,} pieces: stream them per cell, Nanite instances only, no actor for each.",
        "Hang each waterfall on World.json falls[].path, not on the height map: the cliff pieces stand up to 22 m in front of the bare ground and would swallow the water. ",
        "Settlements.json here belongs to this heightmap: path way-points moved in height only.",
        "Rebuild everything baked from the land: map ink (map_ink.py), scatter, foliage, lair and site snapping, navigation. Nothing of that was run here.",
    ],
    checks=chk,
    credits=["Relief: ArcticDEM v4.1 2 m mosaic. DEM(s) created by the Polar Geospatial Center from Maxar imagery. CC BY 4.0. https://www.pgc.umn.edu/data/arcticdem/ (must appear in the game's credits)",
             "Ground scans: Poly Haven, CC0."],
)
json.dump(doc, open(os.path.join(C.OUT, "MANIFEST_terrain.json"), "w"), indent=1, ensure_ascii=False)
print(len(files), "files", [g["key"] for g in ground], "not made", doc["ground_not_made"])
