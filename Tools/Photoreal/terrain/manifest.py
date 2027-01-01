"""MANIFEST_terrain.json from what is really on disk.   python3 manifest.py"""
import json
import os

import numpy as np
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
    "Cover_A_4096.png": "What the low land is, linear (lowmaps.py): R heath, G bog, B stony ground, A snow (0.5 = the edge of a drift, 1 = 1 m deep). CHANGED MEANING in round three: A is no longer Rock.",
    "Cover_B_4096.png": "Linear: R peat hags, G home field (infield), B freshness of the turf, A wetness (gullies, flushes, the spray round the falls; the rock material's Wet). CHANGED MEANING in round three.",
    "Lines_8192.png": "NEW: R signed metres to the middle of the nearest stream or drain, right bank positive (v - 128) / 8; G the same unsigned v / 16; B its half width v / 32; A signed metres to a sheep track (v - 128) / 8. Linear, bilinear, NO compression (BC7 breaks the banks) and no mips below 4096.",
    "field_placements.json": "NEW: field walls, boulders and split stones; rows [x, z, y (already sunk), yaw in degrees, scale, piece index into `pieces`]. Add the small relief of importer.low_land to y where the landscape is displaced.",
    "bed_placements.json": "NEW: the stones in the beds of the streams, on their banks and round the pools under the falls (waters.py); rows as in field_placements.json, the small relief added in the same way.",
    "Strata_LUT.png": "NEW: the pile of lava flows, one texel = 0.5 m from -128 m up; read by the rock material (importer.rock_material).",
    "Strata_Offset_1024.png": "NEW: how far the pile lies tilted, metres = (v16 - 32768) / 256, over the whole world; read by the rock material.",
    "cliff_placements.json": "NEW: cliff kit pieces (piece, x, z, base, yaw, scale, sink, set; mirror = 1: x turned about).",
    "stone_placements.json": "NEW: small stones in the turf below the crags; rows [x, z, ground, yaw, scale, piece index]. Take the height from the loaded map.",
}
n_pieces = len(json.load(open(os.path.join(C.OUT, "cliff_placements.json")))["placements"])
files = []
for f in sorted(os.listdir(C.OUT)):
    if f.startswith(("MANIFEST", ".")) or os.path.isdir(os.path.join(C.OUT, f)):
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
def lowland_recipe():
    """in words what lowland.py does; the code is the reference (fx.py runs the same lines as shader nodes and in numpy)"""
    import lowland as LO
    return dict(
        what="MF_LowLand(WorldPosition, Slope of the bare height map, ViewDistance, Litter) -> BaseColor, Normal, Roughness, Height. Port Tools/Photoreal/terrain/lowland.py, low(), line by line: it holds no constant that is not in this list or in the code, and uses only ramp (linear, clamped), lerp, min, max, frac, floor and texture reads.",
        rule="BaseColor = palette(place) * detail, and every detail picture is divided by its own mean, so the colour at 1 m, at 60 m and at 300 m is the same by construction.",
        palette_linear={k: v for k, v in LO.P.items() if k not in ("noise", "tex", "near")},
        noise="T_RockNoise.png laid at %s metres (channels are independent noises)" % (LO.P["noise"],), near_detail_fades_m=LO.P["near"], detail_mean=LO.P["tex"],
        order=["1 heath, bog, stony: map + noise of 57, 9 and 2 m, a ramp about a tenth wide: hard but ragged borders", "2 palette by freshness: lush, fresh, olive, straw; ling, bloom; ochre, rush, moss; moss and rush along every drain; hay strips in the home field",
               "3 drone scans T_Low*, each laid twice by patches of some tens of metres and quarter turns; the close-up layers over them under 42 m", "4 bare ground: hags, tracks, terracette risers, banks, gravel beds and bars", "5 shore: sand under 0.055, shingle, boulders over 0.30 of slope; tide mark and weed at 1.9 m",
               "6 snow from Cover_A.a with noise: thin and dirty at the rim, 0.40-0.46 linear at most (old summer snow), wet dark ground beside it", "7 the rock material on top; its mask reads the normal of the bare height map, or every hummock turns into rock"],
        height="metres, along Z: tussocks (T_LowTussock_disp twice, never switched between patches: that leaves steps) + hummocks 0.24 + terracettes 0.16 - stream cut (0.35 + 0.30 half width, at most 1.1; a gravel bar a third of it) - hags 0.8 - tracks 0.07 + snow up to 0.95. Do not add noise with fine octaves to it: it stands up as needles.",
        specular="0.05 / 0.08 of the Unreal input's 0.5: plants hide their own gloss; more than that greys the land against the sun", hag_picture="T_LowHag: R top of the peat, G bare face, B pool, A hummocks; 64 m a tile")


LD_ = os.path.join(GR, "Low"); lowj = json.load(open(os.path.join(LD_, "low.json")))
low = [dict(file=rel(os.path.join(LD_, f)), size=Image.open(os.path.join(LD_, f)).size, MB=round(os.path.getsize(os.path.join(LD_, f)) / 1e6, 1), **{k: v for k, v in lowj.get(f[5:].split("_")[0].split(".")[0], {}).items()}) for f in sorted(os.listdir(LD_)) if not f.endswith(".json")]
wd_ = os.path.join(C.OUT, "Water"); wf = [f for f in sorted(os.listdir(wd_)) if f.endswith(".glb")]
WJ = json.load(open(os.path.join(C.OUT, "World.json"))); RKM = sum(float(np.hypot(*np.diff(np.array([q[:2] for q in r["pts"]], float), axis=0).T).sum()) for r in WJ["rivers"]) / 1000
water = dict(files=[rel(os.path.join(wd_, f)) for f in wf], MB=round(sum(os.path.getsize(os.path.join(wd_, f)) for f in wf) / 1e6), texture=rel(os.path.join(wd_, "textures", "T_Fall_alpha.png")), slots=["M_Stream", "M_Fall"],
             what=f"{RKM:.0f} km of streams on the very line and width of Lines_8192, with riffles and plunge pools, and {len(WJ['falls'])} falls that fan out and tear on World.json falls[].path; 5625 m cells, metres, world origin", vertex="COLOR_0: R white water, G how thin the fall is; UV0 metres across and along", licence="made here")
doc = dict(
    domain="terrain", made_by="Tools/Photoreal/terrain (common, dem_fetch, fit, constraints, land, build, evolve, gills, reform, hills, flows, dem_stacks, seal, slots, buried, rockmat, world, placements, fallpath, bakeground, tents, ground, coast, seams, checks, ringcheck, view; the low land: lowmaps, airtex, fx, lowland, waters)",
    files=files, water=water, ground=ground, low_land_textures=low, rock_textures=dict(files=rock, licence="CC0 (Poly Haven); T_RockNoise is made here", source=["https://polyhaven.com/a/" + s[1] for s in rockmat.SCANS]),
    importer=dict(rock_material=rockmat.recipe(), low_land=lowland_recipe()),
    ground_not_made=sorted(k for k in list(OLDK) + ["Peat", "Boulder"] if k not in {g["key"] for g in ground}),
    kept_as_today="CliffMacro, FarRock, FarGrass, FarSnow: the shader uses their channel statistics as noise, new pictures there would break its thresholds.",
    known_faults=[
        "The review pictures draw kitlite.py's light copies of the pieces (up to 170 000 triangles, 1K textures), not the exported .glb; only rock_30m and rock_3m load the exported files near the camera (FULL=90).",
        "Slots behind the crests: seal.py lifts the hidden ground until they are full, on both maps, and fills holes between walls that face each other. What is left (checks.slots_seen_from_above, `trenches`) is a fringe one or two metres wide that a 5.5 m map cannot follow; there is more of it on the 4033 map. `slots` counts every notch at a ragged wall foot too and is no count of faults.",
        "Close to (3 m): the old wall pieces (cliff_wall_*, cliff_low_*, gullies, columnar_wall_*) still have crumpled faces and hard borders between their material slots. Only klakkr, the sea stacks, flow_long and the buttresses are new (one continuous mass, cliffs/crag.py).",
        "Buttresses (set `nose`): three shapes cover about 15,000 cones and tents of bare land, turned and scaled; from the air the same outline can be found again. checks.bare_convex_land_over_40_degrees lists what still shows; the tallest are at Fuglabjarg near (-4994, -17849), where protected perches or a stream leave no room.",
        "klakkr: the ledge of the drying rack (215, -2144) still has a small level top with a steep edge. checks.places_under_a_piece: nine places (perches and two lair candidates, all away from the home bay) have an old wall piece over them; at (-17634, -16875) and (-17368, 1412) it is 30 m of rock.",
        "Streams: below some pools, and where a stream reaches the beach, the water lies under the gravel for a stretch and the bed looks dry. Only one fall was looked at up close after the last change of waters.py.",
        "Bare summits: checks.summits_15m_over_their_60m_ring_uncovered lists what still stands over 15 m above its ring without a stack on it. The largest are on far isles.",
        "Low land: stream and fall meshes sit on the 8129 map only. On ground over 45 degrees the displaced turf is stretched. Where a stream runs through a kit piece it is not cut into it.",
        "Nothing of this has been opened in Unreal."],
    integration=[
        "ROCK: build the material of importer.rock_material and retire the Basalt layer (its files stay for older set-ups). Cover_A.a (Rock) counts as Grass; the shader alone decides where rock shows. The same tint and the same turf go onto the cliff pieces.",
        "MIRRORED PIECES: placements with mirror = 1 need the piece's x turned about (instance scale -1, 1, 1, then the negative scale keeps Nanite's winding right; or a second mesh built with that scale). Ignoring it leaves gaps in the runs.",
        "Point the builder and the runtime at these files (or copy them over Data/World and the ground textures); nothing in Data/World was touched.",
        "LandscapeShader.inl: the layer tints were tuned to the old scans. Set TINT near 1 and DESAT 0, and take the tile size and IML of each layer from `ground` here.",
        "LOW LAND: build importer.low_land as the landscape's base material, with the rock material over it. It replaces the old splat of Grass, Heath, Mud, Scree, Forest, Sand and Snow; those textures stay as its close-up detail (under 42 m).",
        "Render the landscape's colour before detail (lowland.py, output `base`) into a runtime virtual texture: the plants take their colour from it (MANIFEST_plants.json, `ground_tint`).",
        "WATER: load World/Water/Water_<i>_<j>.glb with the landscape cell of the same place (origin at the world's origin, 58 files). M_Stream: dark clear water (0.017,0.016,0.010), IOR 1.33, foam from COLOR_0.R * 0.58 + noise over 0.66; M_Fall: masked and dithered, opacity = T_Fall_alpha.a - (0.22 + 0.62 COLOR_0.G), UV0 in metres / (4, 16), both panning along V. Spray at falls[].path's last point and where the path's run is over 0.6 of its drop: particles, not in the files. Retire the generated river and fall strips of the game.",
        "Displace the landscape by low_land.height within about 150 m (Nanite landscape displacement, about 10 cm a step close by), or keep it as a bump: then water and stones still fit, but hags and stream banks are painted only.",
        "Place cliff_placements.json and stone_placements.json as instanced Nanite meshes (HISM with cull distances). No importer reads them today. World.json cliffs.stacks are in the list as set `named_stack`: do not place both.",
        "SKIN: the pieces crust_<i>_<j> (set `crust`, one use each, scale 1, yaw 0, base 0: their heights are the world's) cover the steep bare ground of the home bay and the worst cones of Fuglabjarg and the outer bay. The height maps are let down under them, so land and skin only go together. Since 1 January they are beds of blocks between joints (cliffs/beds.py), 27 tiles more, and lie at least 5 m from every house (cliffs/near.py). Give them the material and turf of the other cliff pieces, collision from the mesh itself.",
        "STEEP GROUND: read the scans and plant maps of the low land from three sides (lowland.py sides(): weights |n|^5, from above x 1.6; three lookups, or one drawn by lot with temporal anti-aliasing); the noise that draws the borders and the far grass (grass/far.py) stay from above. No heather over a slope of 0.95 (rise over run), and painted rock only from 1.36 to 1.60: below that the skin is the rock.",
        "Terracettes, hummocks, hags, banks and tracks are part of importer.low_land.",
        "World.json `lakes` (the square water bodies DragonArchipelagoBuilder places) was rewritten from the new `lakes2`: today's old boxes would float over the new land. Use World.json, the masks and the heightmap together, never one without the others.",
        "The review pictures are Blender renders of these files, not the game: water, foam, sky, haze and clouds belong to view.py. A kit piece not exported when a picture was made is stood in by the nearest piece of its family.",
        "THE MAP AND THE PIECES BELONG TOGETHER: both height maps are cut down inside every wall and ledge (as low as 0.6 m above its foot) and meet its turf behind. Without the pieces there are trenches along the coast; with other pieces the ground comes through. HeightAt under a wall therefore gives the floor inside the rock: landing, AI and foliage near sea_wall, wall and band pieces must trace against the pieces.",
        "Forest floor only under trees that are really placed: Masks_4096 R now covers 6.8 % of the land (was 24.1 %) and there is NO forest floor layer driven by it. The scatter stamps a litter patch of its crown's radius under each tree it plants (low_land input `litter`: a decal into the virtual texture).",
        "The 4033 map (Mac) holds nothing narrower than about 25 m; low_land.height gives the small relief there too, but the stream beds and the water meshes were fitted to the 8129 map only: on the 4033 map the water has to be dropped onto the ground again (waters.py with that map).",
        f"cliff_placements.json holds {n_pieces:,} pieces: stream them per cell, Nanite instances only, no actor for each.",
        "Hang each waterfall on World.json falls[].path, not on the height map: the cliff pieces stand up to 22 m in front of the bare ground and would swallow the water. ",
        "VARDVIK'S PLUG is one piece now (klakkr, set `hero`). Its old lawn is gone: seven plots, one perch and the village paths over it moved to the saddle on its land side (terrain/moved.json; already in World.json, Places.json and Settlements.json here). The lookout is a small shelf below the main tooth. Lone spots (perches, viewpoints, cairns, picture stones, landmarks, lair candidates) have the new ground's height, some also a new x, z on the nearest high ground: use Places.json from here.",
        "SOD ON THE PIECES (slot M_CliffTurf) reads its slope from its own normal bent up (view.py, land_material lean 1.6): it hangs over ledges and must stay grass, or the rock mask turns it grey.",
        "Settlements.json here belongs to this heightmap: path way-points moved in height only.",
        "Rebuild everything baked from the land: map ink (map_ink.py), scatter, foliage, lair and site snapping, navigation. Nothing of that was run here.",
    ],
    checks=chk,
    credits=["Relief: ArcticDEM v4.1 2 m mosaic. DEM(s) created by the Polar Geospatial Center from Maxar imagery. CC BY 4.0. https://www.pgc.umn.edu/data/arcticdem/ (must appear in the game's credits)",
             "Ground scans: Poly Haven, CC0 (low land from the air: " + ", ".join(sorted({v["scan"] for v in lowj.values() if "scan" in v})) + ")."],
)
json.dump(doc, open(os.path.join(C.OUT, "MANIFEST_terrain.json"), "w"), indent=1, ensure_ascii=False)
print(len(files), "files", [g["key"] for g in ground], "not made", doc["ground_not_made"])
