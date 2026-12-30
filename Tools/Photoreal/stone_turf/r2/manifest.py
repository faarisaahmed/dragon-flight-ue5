"""Writes Data/Photoreal/Village/MANIFEST_stone_turf.json from the exported files themselves (run after build.py; no Blender)."""
import json
import os
import struct

import st

V, OLD = st.OUT, os.path.join(st.ROOT, "Data", "Village")
load = lambda *p: json.load(open(os.path.join(*p)))  # noqa: E731
stats, sock = load(V, "kit_stone_turf_stats.json"), load(V, "kit_stone_turf_sockets.json")
olds = {**load(OLD, "kit_stats.json"), **load(OLD, "kit_norse_stats.json")}
oldk = load(OLD, "kit_norse_sockets.json")
wear = load(V, "kit_stone_turf_wear.json") if os.path.exists(os.path.join(V, "kit_stone_turf_wear.json")) else {}
NOTE = dict(
    turfhouse_a="Turf longhouse: herringbone (klambra) turf on a field-stone footing, sod roof, silvered timber gable porch, midden, kailyard, peat stack.",
    turfhouse_b="Longer turf longhouse with the same construction.",
    blackhouse_a="Double-skin dry-stone house, turfed wall head, thatch held by ropes with tied weight stones.",
    blackhouse_b="The same with a byre built against its end.",
    bothy_a="Shieling hut of rough stone with a sod roof.", bothy_b="The same with a lean-to, a bench and a horn on a peg.",
    naust_a="Boathouse, open to +X, log slip inside and out.", naust_b="Larger boathouse with a clinker boat in it.",
    garth_a="8 m of double dry-stone dyke with a sod top; ends are square so that lengths butt together.", garth_b="Gateway in the dyke, barred gate, standing-stone posts.",
    cairn_a="Waymarker cairn with an offering slab.", cairn_b="Beacon cairn, step stones, ring of set stones round old ash.",
    austrvarda_a="The great beacon: 37 m of dry stone, walkway, empty iron basket. Cold: no soot, no fire.",
    deedpost_a="Oak post, fifty tally notches, three carved scenes (cut into the mesh, not a texture).",
    square_a="Paved green: well, stall, benches, trough, carved post.", square_b="Paved landing place: hearth, stockfish rack, rail, upturned boat, standing stone.",
    turf_a="Turf house with a silvered timber gable to the yard, wood pile, chopping block.", turf_b="Row of three gabled turf houses sharing walls, stockfish rack.")
own = load(st.MATDIR, "MANIFEST_stone_turf.json")["sets"]
files, used = {}, set()
for n in sorted(stats):
    p = os.path.join(V, n + ".glb")
    b = open(p, "rb")
    b.seek(12)
    k = struct.unpack("<I", b.read(4))[0]
    b.read(4)
    d = json.loads(b.read(k))
    miss = [i["uri"] for i in d["images"] if not os.path.exists(os.path.join(V, i["uri"]))]
    if miss:
        raise SystemExit(f"{n}: missing textures {miss}")
    pr = d["meshes"][0]["primitives"]
    pos = [d["accessors"][q["attributes"]["POSITION"]] for q in pr]
    lo, hi = [min(a["min"][i] for a in pos) for i in range(3)], [max(a["max"][i] for a in pos) for i in range(3)]
    size = [round(hi[0] - lo[0], 2), round(hi[2] - lo[2], 2), round(hi[1] - lo[1], 2)]
    slots = {m["name"]: d["accessors"][q["indices"]]["count"] // 3 for m, q in zip(d["materials"], pr)}
    used |= {s[3:] for s in slots if s.startswith("PR_")}
    files[n + ".glb"] = dict(replaces=f"Data/Village/{n}.glb", what=NOTE[n], tris=sum(slots.values()), glb_MB=round(os.path.getsize(p) / 1e6, 1), size_m_xyz=size,
                             bounds_min=[round(lo[0], 2), round(-hi[2], 2), round(lo[1], 2)], bounds_max=[round(hi[0], 2), round(-lo[2], 2), round(hi[1], 2)],
                             sockets=sock[n], old=dict(tris=olds.get(n, {}).get("tris"), sockets=oldk.get(n)), slots=slots)
shared = load(st.MATDIR, "MANIFEST.json")["sets"]
src = {}
for s in sorted(used):
    for q in (own.get(s) or shared.get(s) or {}).get("sources", []):
        src.setdefault(q["id"], dict(**{k: q[k] for k in q if k != "id"}, used_in=[]))["used_in"].append(s)
json.dump(dict(
    about="Stone-and-turf buildings. Made by Tools/Photoreal/stone_turf/r2 (build.py, shared parts mend.py, codfish.py, peats.py; numpy, no scans of buildings). Metres, glTF Y up, front = +X, origin on the ground, as the files they replace.",
    importer=[
        "Textures are NOT embedded: every image is a relative path (../Materials/<Set>/T_<Set>_*_2K.jpg, ../Plants/textures/*). Import each picture once and map slots by name: PR_<Set> -> MI_PR_<Set> (Data/Photoreal/Materials/MANIFEST*.json), pl_* -> the plant kit's materials (Data/Photoreal/Plants/MANIFEST_plants.json).",
        "COLOR_0 is PAINT in every slot of these files, pl_* included: linear RGB that multiplies the base colour (age, damp, soot, depth of joints, one tone per stone). This differs from the plant kit's own files, where COLOR_0 is data; the pl_* instances used here need a switch for it.",
        "TEXCOORD_1 on the pl_* slots is wind: x = how far a point may bend (0..1), y = phase (0..1). The PR_* slots do not move.",
        "Build as Nanite, with 'preserve area' for the pl_* slots. pl_grass, pl_leaf and pl_bloom are masked and two-sided, with light passing through (Two Sided Foliage); PR_* slots are opaque and one-sided, except the two ground slots below.",
        "PR_ST_Earth and PR_ST_Shingle are masked: opacity mask = base colour alpha x COLOR_0.a, clip .5. The patch goes out in crumbs instead of ending in a line. Without the mask it shows its whole outline.",
        "kit_stone_turf_wear.json: for each file the trodden places round it as strokes (a to b, radius r) and the width fade_m over which they go out, in the file's own metres (X, Y, Z up); let the terrain fade its grass to earth there, so that patch and ground agree.",
        "Normal maps are OpenGL (+Y): flip green on import.",
        "bothy_a and bothy_b: the peat stack now stands against the long wall on the +Y side (x -.25), no longer beside the door; move its collision box if it had one. naust_a and naust_b: the shingle and the wear strokes inside now stop at the back wall.",
        "Material sets new in this round, to be imported like the others: ST_SodCut, ST_SodMoss, ST_Peat, ST_Straw, ST_Planks, ST_Cod. The buildings no longer use ST_TurfOld, ST_TurfRust, ST_PeatDry, ST_Thatch, ST_Stockfish and ST_Boards.",
        "ST_Cod and ST_Peat carry new pictures under their old names (dried cod and peats were rebuilt): import both sets again. ST_Cod's sheet: U 0-.5 skin, .5-.9 flesh, .9-1 fins; V above .955 the cut neck.",
        "Collision: do not use these meshes as they are. Use boxes/hulls from the old kit; the footprints agree.",
        "Doors, smoke holes and fires: kit_stone_turf_sockets.json (same format as Data/Village/kit_norse_sockets.json).",
        "The ground is not part of the files apart from low patches of trodden earth, paving and shingle that dip below z = 0: place on ground levelled to a few centimetres, or let the terrain blend."],
    tris_note="Several files are above the 1.5 M guide (stones and sods are geometry). They are meant for Nanite; for any other use make a reduced copy. austrvarda_a is the heaviest (" + f"{stats['austrvarda_a']['tris'] / 1e6:.1f}" + " M, a hill of laid stones 37 m high).",
    size_note="Walls, doors, smoke holes and ridges agree with the old files; check.py reports larger boxes because of loose stones, grass, peat stacks and trodden ground round the walls.",
    texture_sizes="2048 px",
    files=files, own_material_sets=sorted(own), sources=src,
    plants="Blades, leaves and flowers use the plant kit's atlases; their sources are in Data/Photoreal/Plants/MANIFEST_plants.json",
    references="Photos looked at, not shipped: Data/Photoreal/_refs/stone_turf/SOURCES.txt. One of them, the CC0 turf wall by Tord Dellsen, is also a picture source of ST_SodCut, ST_SodMoss and ST_Peat (see sources)."), open(os.path.join(V, "MANIFEST_stone_turf.json"), "w"), indent=1)
print(len(files), "files", sum(f["glb_MB"] for f in files.values()), "MB,", {k: v.get("licence") for k, v in src.items()})
