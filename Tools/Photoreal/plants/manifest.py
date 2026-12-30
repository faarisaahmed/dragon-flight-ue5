"""Writes Data/Photoreal/Plants/MANIFEST_plants.json from the exported files themselves. python3 manifest.py [check.json]"""
import glob
import json
import os
import struct
import sys
import plib as P
from PIL import Image

T = {     # prefix: (what it is, replaces, use / density / placing)
 "PL_turf_drift": ("Round piece of the short turf with a feathered rim and no floor", "nothing: new", "wherever short turf ENDS: cliff lips, path sides, round stones, over tile corners. Every 0.4-0.6 m along the line, any yaw, scale 0.35-1.0. A square tile must never end in the open: stop the tiles 1.3 m short of a lip and run these out to it"),
 "PL_turf_short_4m": ("Ragged 4 m island of short turf, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_turf_short_8m": ("Ragged 8 m island of short turf, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_fescue_long_4m": ("Ragged 4 m island of long fescue, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: at most +-30 deg from the wind; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_fescue_long_8m": ("Ragged 8 m island of long fescue, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: at most +-30 deg from the wind; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_sedge_wet_4m": ("Ragged 4 m island of wet sedge, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_sedge_wet_8m": ("Ragged 8 m island of wet sedge, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_heather_flower_4m": ("Ragged 4 m island of flowering ling, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_heather_flower_8m": ("Ragged 8 m island of flowering ling, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_heather_green_4m": ("Ragged 4 m island of ling out of flower, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_heather_green_8m": ("Ragged 8 m island of ling out of flower, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_bog_4m": ("Ragged 4 m island of peat bog, no floor, thick and thin inside", "nothing: new", "BAND 10-48 m from the camera. Triangular net, step 0.62 x 4 m = 2.48 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_bog_8m": ("Ragged 8 m island of peat bog, no floor, thick and thin inside", "nothing: new", "BAND 36 m and beyond, to about 130 m from the camera. Triangular net, step 0.62 x 8 m = 4.96 m; throw each point up to 0.24 of a step aside in x and y; yaw: any; uniform scale 0.85-1.2; tilt to the slope; lie 1 cm below the landscape-following height. Origin in the middle. Pick the variant at random"),
 "PL_bog_hummock": ("Sphagnum hummock, 0.5-1.2 m: a wine red, b ochre, c lime, d mixed", "nothing: new", "bog only, 150-400 per ha in loose rows round the pools and on the wetter side; any yaw, scale 0.5-1.2; no more than one red in ten"),
 "PL_bog_pool": ("Bog pool 1.5-3.5 m with open water, dark peat rim and overhanging sedge", "nothing: new", "wetness > 0.9 and slope under 3 deg ONLY (the water is a flat plane 1.4 cm above the ground height at the origin); 10-40 per ha in groups of 2-5, any yaw, scale 0.8-1.2; drop the ground tiles or patches whose middle lies inside the pool"),
 "PL_bracken_stand": ("Closed piece of a bracken stand, 1.4-1.8 m, fronds 0.4-1.15 m over dead litter", "Bracken layer (fern_02 at scale 2.2-3.4)", "the inside of every stand: triangular net, step 0.95-1.1 m, any yaw, scale 0.75-1.1; PL_bracken_green clumps at scale 0.55-1.1 along the edge"),
 "PL_turf_short": ("Grazed fescue turf with moss, old thatch and clover; tiling patch", "landscape grass LGT_Meadow (Downloads/Models/ground/grass_medium_01, _02)", "1 m tiles on their grid within about 13 m of the camera at eye level, yaw 0; hide them when the camera is more than 12 m up; then the 4 m and 8 m patches; pl_far_turf under everything. The 2 m tile is a spare for flat lawns"),
 "PL_turf_flower": ("The same turf with tormentil, buttercup, daisy and clover in flower; tiling patch", "landscape grass LGT_Herbs", "swap in for 10-20 % of the short turf"),
 "PL_fescue_long": ("Ungrazed red fescue combed over by the wind; tiling patch", "landscape grass LGT_Meadow on steep and ungrazed ground", "slopes over 28 deg, cliff tops, round houses; 1 m tiles within about 13 m, yaw 0, all six variants at random; then 4 m and 8 m patches"),
 "PL_fescue_edge": ("Fescue mat hanging over a cliff lip; edge = local Y axis, drop towards +X", "nothing: new", "instances along the cliff-edge spline, one a metre, +X outwards"),
 "PL_fescue_drift": ("Drift of long fescue; blades grow fewer, shorter and greener towards the rim", "nothing: new", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-0.95 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_sedge_drift": ("Drift of wet sedge", "nothing: new", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-0.95 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_crowberry_drift": ("Drift of crowberry", "nothing: new", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-0.95 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_heather_flower_drift": ("Drift of flowering ling", "Shrubs layer", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-0.95 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_heather_green_drift": ("Drift of ling out of flower", "Shrubs layer", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-0.95 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_fescue_mid_drift": ("Half-long fescue, 8-15 cm, run out at the rim", "nothing: new", "ragged round island without a ground sheet, 1.6-2 m across; lay over another patch every 0.8-1.0 m wherever this plant should run out into it (15-30 deg yaw at most for combed grass, any yaw for the rest); hides the square patch borders"),
 "PL_fescue_mid_1m": ("Half-long fescue, lightly grazed; tiling patch", "landscape grass LGT_Meadow", "between short and long fescue: the belt that makes the step in height disappear"),
 "PL_fescue_clump": ("Loose clump of long fescue", "Ground layer, grass_medium_02", "2-4 per 10 m2 where long and short turf meet: it hides the square border of the patches"),
 "PL_sedge_wet": ("Wet sedge meadow; tiling patch", "landscape grass in wet hollows", "flat ground with wetness > 0.5; 1 m tiles within about 13 m, yaw 0, all four variants at random; then 4 m and 8 m patches"),
 "PL_rush_clump": ("Soft rush clump, dead stems at its foot", "Ground layer, grass_medium_01 in wet ground", "300-700 per ha on wet ground, 0 on dry"),
 "PL_tussock_dry": ("Purple moor-grass tussock, straw-gold, 0.8 m", "Ground layer, dry grass", "200-900 per ha in drifts on poor wet ground"),
 "PL_heather_flower_1m": ("Ling heather in August flower; tiling patch", "Shrubs layer (shrub_01..04)", "heath above 40 m; 1 m tiles within about 13 m, any quarter turn, all four variants at random; then the 4 m and 8 m patches"),
 "PL_heather_flower_2m": ("The lighter 2 m patch of the same", "Shrubs layer, middle distance", "spare; the 4 m and 8 m patches have taken over the middle distance"),
 "PL_heather_green_1m": ("Ling out of flower; tiling patch", "Shrubs layer", "as the flowering tile; ling out of flower, on wetter and shadier ground"),
 "PL_heather_green_2m": ("The lighter 2 m patch of the same", "Shrubs layer, middle distance", "spare, as the flowering one"),
 "PL_heather_winter_1m": ("Brown winter ling; tiling patch", "Shrubs layer", "winter, and 10 % of any heath"),
 "PL_heather": ("Single ling bush", "Shrubs layer (shrub_01..04)", "300-3000 per ha on heath and at its borders"),
 "PL_crowberry": ("Crowberry mat with berries; tiling patch", "nothing: new", "stony wind-blown heath and cliff tops"),
 "PL_moss_cushion": ("Moss cushion", "moss_01", "on rocks, turf walls, bog; 100-600 per ha"),
 "PL_woolly_moss": ("Woolly fringe-moss (Racomitrium) mat; tiling patch", "moss_01", "stony tops and lava-like ground"),
 "PL_woolly_cushion": ("Woolly fringe-moss cushion", "moss_01", "on boulders and stony tops"),
 "PL_thrift": ("Sea thrift cushion", "nothing: new", "within 12 m of a cliff edge and on ledges: 1-2 per m2 in groups; align half-way to the surface normal"),
 "PL_scurvygrass": ("Common scurvygrass", "nothing: new", "bird ledges and shore rocks, in groups"),
 "PL_marigold": ("Marsh marigold", "celandine_01", "stream sides and wet hollows, in groups of 3-9"),
 "PL_cottongrass": ("Common cottongrass clump", "nothing: new", "bog, 300-1500 per ha"),
 "PL_bog": ("Bog: sphagnum lawn in lime, ochre and red, thin sedge and straw, deergrass, bog asphodel, wet peat between; tiling patch WITHOUT cottongrass", "nothing: new", "flat ground with wetness > 0.8. 1 m tiles within about 13 m, any quarter turn, all six variants at random; then the 4 m and 8 m patches. Scatter PL_bog_hummock, PL_bog_pool, PL_cottongrass, rush and marigold on top in swarms: they were left out of the tile because they would show its repeat"),
 "PL_birch_autumn": ("Downy birch, autumn leaves", "Trees layer, autumn", "sheltered ravines"),
 "PL_birch": ("Wind-bent downy birch, 3.5-6.5 m", "Trees and Saplings layers (fir_sapling_*)", "wood edges and sheltered ravines, 150-400 per ha; yaw within +-25 deg of the wind"),
 "PL_rowan": ("Wind-bent rowan with ripe berries (b without)", "Trees and Saplings layers", "10-30 per ha, by farms and in ravines; yaw within +-25 deg of the wind"),
 "PL_willow_dwarf": ("Dwarf willow scrub", "Shrubs layer", "stream sides, 60-300 per ha"),
 "PL_willow_mat": ("Least willow (Salix herbacea) carpet, 85 % leaf cover, red catkins; tiling patch", "nothing: new", "high stony ground, snow beds"),
 "PL_juniper": ("Prostrate juniper", "Shrubs layer", "dry stony heath, 20-80 per ha; yaw within +-25 deg of the wind"),
 "PL_pine_wind": ("Wind-flagged Scots pine, real needles", "Trees layer: pine_tree_01 within 250 m on exposed ground", "outer 30 m of woods and lone trees; yaw within +-25 deg of the wind"),
 "PL_spruce_wind": ("Wind-flagged spruce, masked needle sprays", "Trees layer: fir_tree_01 on exposed ground", "outer 30 m of woods; yaw within +-25 deg of the wind"),
 "PL_snag": ("Dead standing pine, barkless and silver", "DeadWood layer (dead_tree_trunk)", "4-12 per ha of wood"),
 "PL_driftwood": ("Sea-worn driftwood log", "DeadWood layer on beaches (dead_tree_trunk_02)", "above the high-tide line, mostly parallel to it, 20-60 per 100 m"),
 "PL_bracken_green": ("Bracken, summer", "Bracken layer (fern_02 at scale 2.2-3.4)", "SCALE 0.55-1.15, not 2.2-3.4; the edge of a stand and lone clumps; the inside is PL_bracken_stand"),
 "PL_bracken_autumn": ("Bracken turning", "Bracken layer, autumn", "as green"),
 "PL_bracken_dead": ("Dead bracken", "Bracken layer, winter", "as green"),
 "PL_angelica": ("Garden angelica (hvonn)", "nettle_plant, dandelion_01", "by streams, on ungrazed ledges, inside the farm's angelica yard, in groups"),
 "PL_kelp": ("Kelp left by the ebb, wet", "nothing: new", "between low and mid tide on rock; align to the normal"),
 "PL_bladderwrack": ("Bladderwrack, wet", "nothing: new", "mid tide, 3-8 per m2 on rock; align to the normal"),
 "PL_wrack_line": ("One metre of strand line, tiling along local X", "nothing: new", "along the high-tide spline"),
 "PL_lichen_crust": ("Crust lichen on a bent card (one cell of pl_lichen)", "nothing: new", "best as deferred decals made from pl_lichen (the card is flat and will float on rough rock); random turn, scale 0.4-1.6; on rock and bare wood; every crust now has a clear margin inside its card"),
 "PL_lichen_seaivory": ("Sea ivory (Ramalina) tuft", "nothing: new", "on steep bird rocks; align to the normal"),
 "PL_lichen": ("Leafy lichen rosette", "nothing: new", "on rocks and roofs; align to the normal"),
}
SRC = {
 "pl_grass": "blades cut from ambientCG Foliage001 and Foliage005", "pl_leaf": "leaves cut from ambientCG LeafSet013/014/022/024/025, Leaf003, FlowerSet001, Foliage002/005 and Poly Haven celandine_01, dandelion_01, fern_02, shrub_04",
 "pl_heath": "painted here from measured colours", "pl_needle": "painted here", "pl_kelp": "painted here", "pl_lichen": "generated here", "pl_bloom": "painted here (petals, scale-leaf shoots, needles, bracken ageing, stems)", "pl_cotton": "drawn here hair by hair", "pl_pine": "drawn here needle by needle", "pl_driftwood": "Poly Haven rough_wood, relaid from its clean lengths without joints or nails, bleached by sun and salt",
 "pl_thatch": "ambientCG Moss001 repainted with straw", "pl_heathfloor": "ambientCG Moss001, Moss003 and Moss004, recoloured, evened out, litter painted on", "pl_bogfloor": "ambientCG Moss001, Moss003 and Moss004, recoloured, evened out, wet peat painted in", "pl_sphagnum": "drawn here head by head", "pl_bogwater": "generated here", "pl_moss": "ambientCG Moss003, recoloured", "pl_woolly": "ambientCG Moss003, recoloured",
 "pl_bark_birch": "Poly Haven sakura_bark and bark_willow_02, repainted as birch", "pl_bark_rowan": "Poly Haven sakura_bark, recoloured", "pl_bark_pine": "Poly Haven pine_bark, recoloured by height",
 "pl_bark_spruce": "Poly Haven fir_tree_01 bark", "pl_spruce": "Poly Haven fir_tree_01 twigs", "pl_deadwood": "Poly Haven rough_wood, bleached",
 "pl_far_turf": "baked from the turf patches", "pl_far_fescue": "baked from the fescue patches", "pl_far_moor": "baked from the heather patches", "pl_far_bog": "baked from the bog patches", "pl_far_heath": "baked from the green heather patch", "pl_far_sedge": "baked from the sedge patches"}


def read(f):
    with open(f, "rb") as h:
        h.read(12); n, _ = struct.unpack("<I4s", h.read(8)); return json.loads(h.read(n))


chk = {}
if len(sys.argv) > 1:
    s = open(sys.argv[1]).read()
    dec, i = json.JSONDecoder(), 0
    while (i := s.find('{', i)) >= 0:
        try:
            d, e = dec.raw_decode(s, i)
            if "tris" in d:
                chk[os.path.basename(d["file"])] = d
            i = e if e > i else i + 1
        except ValueError:
            i += 1
files = {}
for f in sorted(glob.glob(P.OUT + "/*.glb")):
    n = os.path.basename(f)
    d = read(f)
    k = max((p for p in T if n.startswith(p)), key=len)
    lo, hi, tr, sl = [9e9] * 3, [-9e9] * 3, 0, []
    for m in d["meshes"]:
        for p in m["primitives"]:
            a = d["accessors"][p["attributes"]["POSITION"]]
            lo, hi = [min(x, y) for x, y in zip(lo, a["min"])], [max(x, y) for x, y in zip(hi, a["max"])]
            c = d["accessors"][p["indices"]]["count"] // 3
            tr += c; sl.append({"slot": d["materials"][p["material"]]["name"], "tris": c})
    e = {"what": T[k][0], "replaces": T[k][1], "tris": tr, "size_m": {"x": round(hi[0] - lo[0], 3), "y": round(hi[2] - lo[2], 3), "z_up": round(hi[1] - lo[1], 3)}, "slots": sl, "place": T[k][2], "MB": round(os.path.getsize(f) / 1e6, 1)}
    if n in chk:
        c = chk[n]
        e["check"] = {q: c[q] for q in ("degenerate_tris", "nan_verts", "slots_without_material", "no_uv") if q in c}
    files[n] = e
tex = {}
for f in sorted(glob.glob(P.TEX + "/*")):
    n = os.path.basename(f)
    s = next((q for q in sorted(SRC, key=len, reverse=True) if n.startswith(q)), None)
    tex.setdefault(s or "?", {"source": SRC.get(s), "licence": "CC0" if s and "ambientCG" in SRC[s] or s and "Poly Haven" in SRC[s] else "made here", "files": {}})["files"][n] = list(Image.open(f).size)
M = {
 "domain": "plants", "units": "metres, glTF Y up, origin at the root on the ground (patches: origin at a corner, covering 0..1 or 0..2 m in +X and Blender +Y)",
 "made_by": "Tools/Photoreal/plants (python3 tex_*.py, then grass.py heath.py herbs.py trees.py shore.py, far.py, manifest.py); review with plants/view.py and plants/scene.py, not plain studio.py",
 "vertex_colour": {
  "R": "bend weight 0..1: 0 does not move, 1 = full sway. Offset = wind direction * R * strength; multiply by R again for a soft root",
  "G": "phase 0..1: one value per blade, twig or flower, to break up the sway; add a world-position term",
  "B": "tint, 0.5 neutral: BaseColor *= lerp((0.76,0.80,0.74),(1.24,1.20,1.26), saturate(B + PerInstanceRandom*0.36 - 0.18 + slow world noise)). PerInstanceRandom ONLY on clumps, drifts, shrubs and trees, NEVER on the *_1m_* and *_2m_* tiles (it draws a chessboard); every piece takes the same world-space noise, about 6 m wide, +-0.2",
  "A": "baked occlusion 0..1: multiply into AmbientOcclusion only, not into BaseColor",
  "WARNING": "COLOR_0 is data, not paint. glTF importers that multiply it into the base colour turn everything pink or green. Import vertex colours as linear, use them only as above."},
 "importer_must": [
  "Import Data/Photoreal/Plants/*.glb (today only Data/Downloads/Models/<group>/<id>/*_ue.gltf is scanned) and import each texture in Plants/textures ONCE: all files share them by relative URI. Match by slot name <slot>_diff/_nor_gl/_arm/_alpha/_trans.",
  "Build a new opaque master M_PlantGeo (Two Sided Foliage, NOT masked: the leaves are cut in geometry) with vertex-colour wind, tint and occlusion as above, SubsurfaceColor = _trans texture (else 0.3 * base). Only pl_spruce, pl_pine, pl_cotton and pl_lichen need Masked (their _alpha, clip 0.4); dithered LOD off.",
  "Do not apply M_Foliage's Tint (0.50,0.62,0.50) or its wind from local Z: these colours are already albedo and the bend is in the vertices.",
  "Barks, pl_deadwood, pl_driftwood, pl_thatch, pl_heathfloor, pl_bogfloor, pl_sphagnum, pl_moss and pl_woolly: ordinary opaque lit material, one sided for barks; still read A and B.",
  "Nanite on for every mesh, Preserve Area on for everything with leaves or blades, World Position Offset distance about 40 m; normals are OpenGL (flip green).",
  "GROUND COVER IN THREE BANDS (scene.py layers() is the working example). (1) Eye level: 1 m tiles on their 1 m grid out to about 13 m, any variant at random; heather and bog tiles in any quarter turn, turf, fescue and sedge tiles ALWAYS at yaw 0 (they are combed: turned ones show as a chessboard under a low sun). (2) 4 m patches from 10 to 48 m. (3) 8 m patches from 36 m on. The bands overlap, and each border is moved in and out by about 4 m with world noise, never a circle or a straight line. When the camera is more than about 12 m above the ground, drop band 1 and let band 2 start at 0 m.",
  "NO SQUARE TILE OR PATCH HAS A FLOOR any more (floorless.py took the soil sheets out of the 1 m and 2 m tiles; 4 m and 8 m patches never had one; moss cushions, thrift domes and the bog pool keep their own): the landscape shows between the plants of all three bands. Placing the patches: triangular net of 0.62 x their size, each point thrown aside by up to 0.24 of a step, random yaw (long fescue at most +-30 deg), scale 0.85-1.2. Do NOT place them on a square grid at fixed yaw: that brings the lattice back.",
  "THEY FOLLOW THE GROUND. Under 9 m from the camera add (landscape height at the vertex - landscape height at the instance) to every vertex of a 1 m tile (World Position Offset from the height virtual texture); further off tilt each instance to the slope measured over 0.4 of its size, and sink it: tiles and short turf 1.5 cm, other patches 4 cm. The bands go by true distance to the camera, not by distance on the ground. Above about 45 deg use clumps only.",
  "GROUND_TINT, what makes the bands one colour: BaseColor *= clamp(landscape colour under the instance (virtual texture of low_land `base`, two or three mips up) / field_colour[kind + size], 0.55, 1.6), and the same for the _trans colour. Not on barks, water, driftwood and dead wood. field_colour is in this manifest under `ground_tint`; bands.py measured it, and `ground_tint.check` is what is left.",
  "Choose the kind by the landscape's own weights (heath, bog, graze, dry, fringe of low_land), so that a heather plant stands on heather ground. None on rock, shingle, snow, water, hags' faces, or slopes over 0.95.",
  "Floors (pl_heathfloor, pl_bogfloor, pl_thatch, pl_moss, pl_woolly, pl_sphagnum) carry KHR_materials_specular 0.3-0.5: set the Unreal Specular input to 0.5 x that factor (0.15-0.25), or the ground turns grey seen from above. pl_bogwater: opaque, roughness from its _arm, specular 0.5; use the project's still-water material on that slot if there is one.",
  "Wind in the shapes blows towards local (cos -35 deg, sin -35 deg) in Blender XY: rotate the whole kit once so that this matches the island's prevailing wind.",
  "pl_far_<type> is retired: the landscape's own low_land material is the far band, and the only one that all others are matched to. The files stay for older set-ups.",
  "Place tiles by 1 m or 2 m, not by their bounds (blades lean over the edge), at scale 1.0-1.14 so that they overlap.",
  "Drive the kinds by the landscape's weights, not by free noise; *_drift_* pieces and single clumps go over the border.",
  "Bracken instance scale must drop from 2.2-3.4 to 0.7-1.15, and tree counts may stay as they are.",
  "Seaweed: roughness in pl_kelp's _arm is already wet; do not add a wetness layer on it."],
 "placing_wind": "yaw variation of combed grass, trees and juniper within +-25 deg; rosettes, cushions, rushes, bracken: any yaw",
 "licence": "All geometry made here. All scans used are CC0 (Poly Haven, ambientCG). No attribution required; sources listed per texture set.",
 "ground_tint": {"field_colour": json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "field_colour.json"))), "unit": "linear albedo a whole field of kind + size (metres) shows on the landscape", "kinds": "turf: PL_turf_*; fescue: PL_fescue_*, tussocks; moor: heather in flower; heath: green heather, crowberry; bog; sedge: sedge and rush",
                 "check": json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bands_check.json")))},
 "textures": tex, "files": files}
json.dump(M, open(P.OUT + "/MANIFEST_plants.json", "w"), indent=1)
print(len(files), "files", sum(e["tris"] for e in files.values()), "tris", round(sum(e["MB"] for e in files.values())), "MB; textures", round(sum(os.path.getsize(f) for f in glob.glob(P.TEX + "/*")) / 1e6), "MB;", "unknown", tex.get("?"))
