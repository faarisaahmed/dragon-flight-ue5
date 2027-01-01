"""MANIFEST_cliffs.json from what is really in the exported files (sizes read back from each glb) and what each piece is for:
python3 manifest.py. The stretch and hang figures come from tests.json, written by tests.py."""
import glob
import json
import os
import struct
import sys

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
OUT = os.path.join(ROOT, "Data/Photoreal/Cliffs")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
Image.MAX_IMAGE_PIXELS = None
CRAG = "New piece. Takes over what DragonScatter's Crags use today (/Game/World/Models/cliffs/rock_face_01, rock_face_02): sheer faces along the shore."
STACK = "New piece. Replaces the rings of /Game/World/Models/cliffs/mountainside that BuildStackSkins puts round the heightfield cones, and the cones themselves."
USE = [("klakkr", "New hero: Vardvik's plug, one mesh. Replaces the ring of wall pieces round the old plug, its flat top and its spike. Stands once, at x 205, z -2065, base 0, yaw 0, scale 1; the land comes up inside it."), ("crust_", "New: the skin of broken basalt over the land's own bare steep ground, one mesh for every 180 m (crust.py). Beds of lava cut by upright joints into blocks, thick turf on the ledges, fallen blocks below. Each stands once, where cliff_placements.json says; the height maps are fitted to it."), ("buttress_", "New piece: the broken end of a ridge, placed over cones and tents of bare land that are too steep for soil (terrain/tents.py finds them)."), ("flow_long_", "New piece: a lava flow laid bare along a hillside, 118 or 92 m long, 8 to 20 m high, both ends in the ground; takes the place of band_a, _b, _c."), ("cliff_wall_", CRAG), ("cliff_low_", "New piece: the low rocky shore, 11 to 16 m."), ("cliff_end_", "New piece: the end of a wall, running down into the slope (r: to the right as seen from the sea)."), ("band_", "New piece: a long low ledge on a hillside, both ends in the ground; replaces the scattered crags of round one."), ("columnar_wall_", CRAG), ("cliff_corner_", "New piece: turns the coast through 90 degrees."), ("cliff_nose_", "New piece: ends a wall in the sea."), ("cliff_gully_", "New piece: stands between two walls and hides the join."),
       ("sea_stack_", STACK), ("sea_arch", "New landmark; nothing to replace."), ("crag_", "New piece, for the scattered crags of the uplands (today: rock_face_01/02 scaled down)."),
       ("talus_fan_", "New piece: lies at the foot of a wall or crag, its top edge (y = 0) against the rock."), ("boulder_", "Stands in for the scattered rocks of /Game/World/Models/rocks."), ("shore_platform_", "New piece: lies in the sea at a wall's foot; its back edge goes into the wall."),
       ("rock_shelter", "New piece: a wall with a cave mouth about 17 m wide, 8 m high and 16 m deep that a 15 m dragon can lie in; its own floor, nearly level, z = 0.0 to 0.6 m.")]
PH = lambda i: dict(id=i, page="https://polyhaven.com/a/" + i, licence="CC0", by="Poly Haven")
AC = lambda i: dict(id=i, page="https://ambientcg.com/view?id=" + i, licence="CC0", by="ambientCG")
SOFT = lambda *n: [PH(i) for k in n for i in json.load(open(os.path.join(ROOT, "Data/Photoreal/Ground/layers.json")))[k]["scans"]]
GRAIN = [PH("seaside_rock"), PH("lichen_rock")]
SET = dict(Sheet=[PH("marble_cliff_05")] + GRAIN, Jointed=[PH("marble_cliff_04")] + GRAIN, Block=[PH("marble_cliff_06")] + GRAIN, Ledge=[PH("marble_cliff_03")] + GRAIN, Rib=[PH("marble_cliff_01")] + GRAIN, Dark=[PH("dark_rock_02")] + GRAIN, Tuff=[PH("rock_face")] + GRAIN,
           Crag=[PH("rock_face_03"), PH("dark_rock_02"), PH("rock_face_04"), PH("rock_boulder_dry")])
SRC = {**{"M_Basalt" + k: v for k, v in SET.items()}, "M_CliffTurf": [AC("Grass004"), AC("Ground037")] + SOFT("Grass", "Heath"), "M_CliffPeat": [AC("Ground048"), PH("brown_mud_dry"), PH("excavated_soil_wall")], "M_CliffScree": SOFT("Scree"), "M_TidePool": [],
       "M_StoneA": [PH("namaqualand_boulder_03")], "M_StoneB": [PH("namaqualand_boulder_04")], "M_StoneC": [PH("boulder_01")], "M_StoneD": [PH("rock_moss_set_01")], "M_StoneE": [PH("rock_moss_set_02")], "M_StoneF": [PH("namaqualand_boulder_02")], "M_StoneG": [PH("namaqualand_boulder_05")]}


def facts(p):
    b = open(p, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + n])
    A = g["accessors"]
    pr = [q for m in g["meshes"] for q in m["primitives"]]
    lo = [min(A[q["attributes"]["POSITION"]]["min"][k] for q in pr) for k in range(3)]
    hi = [max(A[q["attributes"]["POSITION"]]["max"][k] for q in pr) for k in range(3)]
    return dict(tris=sum(A[q["indices"]]["count"] // 3 for q in pr), size_m=dict(x=round(hi[0] - lo[0], 2), y=round(hi[2] - lo[2], 2), z=round(hi[1] - lo[1], 2)), z_min=round(lo[1], 2), z_max=round(hi[1], 2),
                slots={g["materials"][q["material"]]["name"]: A[q["indices"]]["count"] // 3 for q in pr}, MB=round(len(b) / 1e6, 1))


def main():
    import kit
    import forms  # noqa: F401  (klakkr, the sea stacks, flow_long: built by massif.py)
    t = os.path.join(OUT, "tests.json")
    T = json.load(open(t)) if os.path.exists(t) else {}
    F, tot = {}, 0
    for p in sorted(glob.glob(OUT + "/*.glb")):
        n = os.path.basename(p)[:-4]
        d = facts(p)
        d["what"] = " ".join(("a tile of the skin of rock and turf over bare steep land" if n.startswith("crust_") else (kit.PIECES.get(n) or getattr(forms, n)).__doc__ or "").split())
        d["replaces"] = next(t for k, t in USE if n.startswith(k))
        q = p[:-4] + ".plants.json"
        if os.path.exists(q):
            P = json.load(open(q))["plants"]
            d["plants"] = dict(file=n + ".plants.json", instances=sum(map(len, P.values())), kinds=sorted(P))
        d.update(T.get(n, {}))
        d["source_slots"] = "see materials"
        del d["source_slots"]
        F[n + ".glb"] = d
        tot += d["MB"]
    from make import SLOTS
    M = {}
    used = {s_ for d in F.values() for s_ in d["slots"]}
    for k, (m, tx, tile) in SLOTS.items():
        if m not in used:
            continue
        e = dict(sources=SRC[m])
        if tx:
            e.update(tile_m=tile if not k.startswith("Stone") else "own unwrap, 0..1", textures={x: "%dx%d" % Image.open(f"{OUT}/rock/{tx}_{x}.jpg").size for x in ("D", "N", "ORM")}, files=f"rock/{tx}_D.jpg, _N.jpg, _ORM.jpg")
        else:
            e.update(note="Flat colour, roughness 0.04: standing water in the pools. Give it the game's still-water material (opaque is enough).")
        M[m] = e
    tm = sum(os.path.getsize(f) for f in glob.glob(OUT + "/rock/*.jpg")) / 1e6
    json.dump(dict(
        kit="Layered flood basalt of the Faroe kind: cliffs, stacks, crags, screes, boulders, shore",
        licence="Shapes made here from scripts; every scan used is CC0 (Poly Haven, ambientCG), listed per material. The form of klakkr (its crest and flanks) was worked from the real relief of Tindholmur, Faroe Islands, in ArcticDEM v4.1: DEM(s) created by the Polar Geospatial Center from Maxar imagery, CC BY 4.0, https://www.pgc.umn.edu/data/arcticdem/ (must appear in the game's credits). Nothing else needs a credit. Reference photographs in _refs/cliffs were only looked at.",
        axes="glTF: Y up, metres. After import Z is up; a wall's face looks towards -Y and its back (y = +20) goes into the land; z = 0 is mean sea level for walls, stacks, arch, corner, nose, gullies and platforms (they go on to z = -4.5), and the ground line for crags, boulders, talus and the shelter (they go on to z = -1.5).",
        whole_rocks="klakkr, sea_stack_a to _e, flow_long_a and _b and the buttresses are built by massif.py from forms.py: a form (relief, crest line) stays one continuous mass (crag.py) and is only cut into: bent, dipping seams between thick flows, clefts, break faces at four sizes, and shallow columns in one or two flows. They are not cut from the kit's one pile of flows, so do not line them up with the walls. Taken out of the shipped set because nothing places them (make.py builds them again): crag_a to _d, cliff_nose_a. Kept but not placed at present: band_a, _b, _c, cliff_corner_a, rock_shelter, sea_arch, sea_stack_e.",
        joining=dict(contacts_m=[q[0] for q in kit.LAVA], how="Every piece is cut from one pile of lava flows (kit.py, LAVA): the contacts between flows pass through the ends of all walls, corners and gullies at the same heights, so pieces stand side by side at the same z with their bands in line. Overlap neighbours by 7 m (terrain/placements.py, LAP) and keep one scale along a run; a run ends in a cliff_end or turned into the hill. The height map must be cut away inside the piece (placements.py, conform).",
                     lengths_m=dict(cliff_wall_a=56, cliff_wall_b=58, cliff_wall_c=60, cliff_wall_d=58, cliff_wall_e=52, cliff_wall_f=60, cliff_wall_g=42, cliff_wall_h=70, cliff_wall_i=40, cliff_wall_j=62, cliff_wall_k=46, cliff_wall_l=54, cliff_low_a=58, cliff_low_b=54, cliff_end_l=48, cliff_end_r=48, band_a=46, band_b=58, band_c=32, columnar_wall_a=48, columnar_wall_b=44, rock_shelter=46, cliff_gully_a=13, cliff_gully_b=18, cliff_corner_a="16 on each side of its origin; takes a wall on its left end and one behind it", cliff_nose_a="34 wide, runs back 40")),
        importer=[
            "ONE ROCK WITH THE LAND: multiply the base colour of every M_Basalt* and M_Stone* material by 0.66 and hold it at 0.03 or more (terrain/rockmat.py, R tint and floor; the landscape's rock has the same factor), and give the slot M_CliffTurf the landscape's own ground by world position (World/MANIFEST_terrain.json, importer.rock_material.pieces). T_CliffTurf is then only a fallback.",
            "TEXTURES ARE SHARED: the glb files hold no images, they point to rock/*.jpg by relative path. Import the 16 slot materials and their textures ONCE (one material instance per slot name, listed under materials) and assign by slot name in every piece; do not let each glb make its own copies.",
            "COLOUR IS IN THE VERTICES: base colour = D texture (sRGB, mean 0.40 linear) x COLOR_0.rgb (linear, 8 bit, value = true albedo / 0.40). This is the glTF standard rule, but the Unreal importer must keep vertex colours ('Replace', not 'Ignore') and the material must multiply. Without it all rock is pale grey. The game's own use of vertex colour as a paint mask must not be applied to these pieces.",
            "WETNESS IS COLOR_0 ALPHA (1 dry, 0 wet): roughness = ORM.g x lerp(0.38, 1, alpha). The darkening of wet rock is already in the colour. Blend mode stays opaque.",
            "PLANTS ARE NOT IN THE GLB: <piece>.plants.json lists instances of Data/Photoreal/Plants (x, y, z, yaw_deg, scale, normal; metres, z up, piece space, Blender axes: Unreal is x, -y, z times 100 and yaw negated). Rotation = turn z to the normal, then yaw. Make instanced (Nanite) foliage of them, parented to the piece: grass clumps and flowers to 60-80 m, the hanging fescue mats (PL_fescue_edge_*) and drifts to 150 m. Without them the ledges are bare turf.",
            "Build Nanite for every glb; no LODs, no lightmap UVs. UV0 is in tiles, wrap both ways.",
            "Normal maps are OpenGL (+Y): flip green. ORM: R occlusion, G roughness, B metal (0). D is sRGB, N and ORM are not. Sheet, Jointed and Block are 8K: stream them as virtual textures, or cap them at 4K on the Mac mini.",
            "Keep the builder's own weathering (wet band, snow on slopes is fine) off the tide zones: black lichen, barnacles and weed are painted between z = -1 and about +8 m, so sea pieces must stand at their own z = 0.",
            "Collision: complex as simple from a Nanite fallback of about 2 % for walls, stacks, arch, shelter, platforms, talus; convex hull for boulders.",
            "Optional: add the game's micro detail normal under 3 m; the maps carry 5-14 px per cm.",
            "Not tried in Unreal: all of the above was checked in Blender and with file tests only."],
        looking="Plain studio.py shows the rock, its colour and the turf as they are, but not wetness and plants. Tools/Photoreal/cliffs/review.py adds both the way the game should, and the sea; the pictures in _review/cliffs come from it.",
        tests="stretched_over_2to1_pct: share of the tiled area whose texture is drawn out more than 2:1 (limit 2). rock_bodies: separate closed bodies with a basalt material, which includes the loose fallen blocks lying about a piece, so more than 1 is normal; hanging rock is removed when a piece is built (strata.supported), hanging turf is laid down on the rock (sod.settle). vertex_albedo: 1st and 99th percentile.",
        budget=dict(glb_MB=round(tot), textures_MB=round(tm)), materials=M, files=F), open(OUT + "/MANIFEST_cliffs.json", "w"), indent=1)
    print(len(F), "files", round(tot), "MB + textures", round(tm), "MB; most tris", max(d["tris"] for d in F.values()))


if __name__ == "__main__":
    main()
