"""Writes Data/Photoreal/Village/MANIFEST_timber.json from kit_timber_stats.json and the shared material manifests."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PR = os.path.join(ROOT, "Data", "Photoreal")
V = os.path.join(PR, "Village")
stats = json.load(open(f"{V}/kit_timber_stats.json"))
old = {}
for f in ("kit_stats.json", "kit_norse_stats.json"):
    old.update(json.load(open(os.path.join(ROOT, "Data", "Village", f))))
files = {}
for n, s in stats.items():
    p = f"{V}/{n}.glb"
    if not os.path.exists(p):
        continue
    o = old.get(n, {})
    files[n + ".glb"] = dict(replaces=f"Data/Village/{n}.glb", triangles=s["tris"], mb=round(os.path.getsize(p) / 1e6, 1),
                             size_m=[round(b - a, 2) for a, b in zip(s["min"], s["max"])], bounds=[s["min"], s["max"]],
                             old_bounds=[o.get("min"), o.get("max")] if o else None, slots=s["slots"])
slots = sorted({k for f in files.values() for k in f["slots"]})
out = dict(
    domain="Village, timber buildings", made_by="Tools/Photoreal/timber/timber.py (own geometry), timber/mats.py (own material sets TB_Board, TB_OldLog, TB_LogEnd, TB_Trodden), timber/carve.py (TB_Carve); firewood, cod, turf walls, sod edges and fleeces from stone_turf/r2/mend.py",
    units="metres; +X is the front (door), Z up, origin in the middle as in the old kit",
    ground_line="z = +0.35 in every file (key groundZ in the sockets file). The game sinks each building by SinkM = 0.35, so the houses then stand on the ground; footings, pads and posts go on 0.6 to 1.0 m below that line for sloping sites. If another kit makes the game stop sinking, move these files down by 0.35 instead.",
    files=files,
    material_slots=dict(list=slots, rule="PR_<Set> uses the shared set Data/Photoreal/Materials/<Set>; pl_<name> uses Data/Photoreal/Plants/textures/<name>_*", own_sets="Materials/MANIFEST_timber.json"),
    textures="external, by relative address, never inside the .glb; the files name the 2K pictures, 4K versions lie beside them",
    sockets="kit_timber_sockets.json: same format as Data/Village/kit_norse_sockets.json (fire, smoke, door, ridgeH) with two new keys, hearth: where the embers lie, and lights: the lamps of the room (name, at, colour, watts)",
    importer_must=[
        "read .glb files whose pictures are external files, and map each slot PR_<Set> / pl_<name> to one shared material instance instead of importing a copy per building",
        "multiply base colour by the vertex colour COLOR_0 (linear, 0..1): all weathering, soot, tar, damp and contact shade is in it",
        "Nanite on for every mesh, also the grass blades (they are real geometry, no alpha cards); two sided on for PR_BirchBark, PR_HB_DryCod, PR_HB_Fleece, PR_TB_LogEnd and pl_*",
        "PR_ST_Earth and PR_ST_Shingle are alpha tested (mask, cut at .5): base colour alpha times vertex alpha",
        "pl_* slots carry wind weight in TEXCOORD_1 and should let light through the blade (subsurface or two-sided foliage model, picture *_trans)",
        "new slots in this round: PR_ST_SodCut, PR_ST_SodMoss and PR_ST_Cod (sets in Materials/MANIFEST_stone_turf.json); PR_HB_DryCod and PR_ST_TurfOld are no longer used here",
        "PR_HB_Embers glows: emissive colour = T_HB_Embers_Emissive_2K.jpg times KHR_materials_emissive_strength (14) in the .glb; without it the hearths are black",
        "rooms: kit_timber_sockets.json now has 'lights' for every house with a hearth, and the same lamps stand in the .glb (KHR_lights_punctual; a static mesh import drops them). hearth_*: warm point light, always on, cast shadows, a little flicker. day_smokehole_* and day_door: cool, by day only, scaled with the sky; leave them out where Lumen carries the daylight in by itself. 'watts' are Blender watts for a sky of radiance 1; start at about 60 lumen per watt and set by eye against auto exposure. Without lamps the rooms are black",
        "take door, smoke and ridge heights from kit_timber_sockets.json for these names",
        "collision: complex as simple is too heavy; use a few boxes for walls, roof and deck (the houses are hollow and the doors stand ajar)",
    ],
    sources=dict(geometry="own work", TB_OldLog="own work plus fine colour detail from CC0 scans (Driftwood, LogBarkless, Poly Haven old_planks_02)", TB_Board="as TB_OldLog", TB_Trodden="lighter copy of ST_Earth", TB_Carve="own work", TB_LogEnd="own work plus colour detail from the CC0 scan behind EndGrain",
                 cod="stone_turf/r2/codfish.py, set ST_Cod", PR_HB_Embers="own work (harbour)", shared_sets="see Materials/MANIFEST.json and MANIFEST_stone_turf.json (CC0)", boat_and_fish="PR_HB_*: the faering and split cod of the harbour kit (Village/MANIFEST_harbour.json)", plants="see Plants/MANIFEST_plants.json", reference_photos="looked at only, never shipped: _refs/timber/SOURCES.txt"))
json.dump(out, open(f"{V}/MANIFEST_timber.json", "w"), indent=1)
print(len(files), "files", round(sum(f["mb"] for f in files.values())), "MB,", slots)
for n, f in files.items():
    if f["old_bounds"]:
        a, b, (c, d) = f["bounds"][0], f["bounds"][1], f["old_bounds"]
        if c and d:
            r = [(b[i] - a[i]) / (d[i] - c[i]) - 1 for i in range(3)]
            print(f"{n:18s} {f['triangles']:>8d} {f['mb']:>6} MB  size against old: " + " ".join(f"{100 * v:+.0f}%" for v in r))
