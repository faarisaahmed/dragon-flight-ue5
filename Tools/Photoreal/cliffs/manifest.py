"""MANIFEST_cliffs.json from what is really in the exported files (sizes read back from each glb) and what each piece is for."""
import glob
import io
import json
import os
import struct

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
OUT = os.path.join(ROOT, "Data/Photoreal/Cliffs")
Image.MAX_IMAGE_PIXELS = None
CRAG = "New piece. Takes over what DragonScatter's Crags use today (/Game/World/Models/cliffs/rock_face_01, rock_face_02): sheer faces along the shore."
STACK = "New piece. Replaces the rings of /Game/World/Models/cliffs/mountainside that BuildStackSkins puts round the heightfield cones, and the cones themselves."
USE = [("cliff_wall_", CRAG), ("columnar_wall_", CRAG), ("sea_stack_", STACK), ("sea_arch", "New landmark; nothing to replace."), ("crag_", "New piece, for the scattered crags of the uplands (today: rock_face_01/02 scaled down)."),
       ("talus_fan_", "New piece: lies at the foot of a wall."), ("boulder_", "Stands in for the scattered rocks of /Game/World/Models/rocks."), ("shore_platform_", "New piece: lies in the sea at a wall's foot, z = 0 is mean sea level."),
       ("rock_shelter", "New piece: a cave mouth 16-17 m wide, 7 m high and 15 m deep that a 15 m dragon can lie in; floor nearly level, z = 0.0 to 0.5 m.")]
PH = lambda *n: [dict(id=i, page="https://polyhaven.com/a/" + i, licence="CC0", by="Poly Haven") for i in n]
ROCK = PH("marble_cliff_02", "marble_cliff_04", "marble_cliff_05", "rock_face_03", "tiger_rock", "cliff_side", "coast_land_rocks_01", "lichen_rock")
AMB = [dict(id=i, page="https://ambientcg.com/view?id=" + i, licence="CC0", by="ambientCG") for i in ("Grass004", "Ground037", "Ground048")] + PH("brown_mud_03")


def facts(p):
    b = open(p, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + n])
    o = 28 + n
    A = g["accessors"]
    pr = [q for m in g["meshes"] for q in m["primitives"]]
    lo = [min(A[q["attributes"]["POSITION"]]["min"][k] for q in pr) for k in range(3)]
    hi = [max(A[q["attributes"]["POSITION"]]["max"][k] for q in pr) for k in range(3)]
    im = {}
    for i in g.get("images", []):
        v = g["bufferViews"][i["bufferView"]]
        im[i["name"]] = "%dx%d" % Image.open(io.BytesIO(b[o + v["byteOffset"]:o + v["byteOffset"] + v["byteLength"]])).size
    return dict(tris=sum(A[q["indices"]]["count"] // 3 for q in pr), size_m=dict(x=round(hi[0] - lo[0], 2), y=round(hi[2] - lo[2], 2), z=round(hi[1] - lo[1], 2)), z_min=round(lo[1], 2), z_max=round(hi[1], 2),
                slots={g["materials"][q["material"]]["name"]: A[q["indices"]]["count"] // 3 for q in pr}, textures=im, MB=round(len(b) / 1e6, 1))


def main():
    F = {}
    for p in sorted(glob.glob(OUT + "/*.glb")):
        n = os.path.basename(p)[:-4]
        d = facts(p)
        m = p[:-4] + ".meta.json"
        m = json.load(open(m)) if os.path.exists(m) else {}
        d.update(rock_px_per_cm=m.get("px_per_cm"), detail_tile_m=m.get("detail_tile_m"), replaces=next(t for k, t in USE if n.startswith(k)))
        d["sources"] = ROCK + (AMB if any("Turf" in s for s in d["slots"]) else []) + (PH("gray_rocks") if n.startswith("talus") else [])
        F[n + ".glb"] = d
    json.dump(dict(
        kit="Layered flood basalt: cliffs, stacks, crags, screes, boulders, shore",
        licence="All shipped files: made here; every scan used is CC0 (no credit required, listed per file). Reference photographs in _refs/cliffs were only looked at.",
        axes="glTF: Y up, metres. After import Z is up; a wall's face looks towards -Y (Blender/kit axes) and its uneven back lies in the hill; z = 0 is mean sea level for walls, stacks, arch and platforms, the ground line for crags, boulders and talus.",
        importer=[
            "Build Nanite for every file (no LODs, no lightmap UVs). M_CliffGrass is real blade geometry, two-sided, no mask: import it as Nanite with 'preserve area' (or as its own section with foliage shading).",
            "UV0 = unique atlas (base colour + ORM). UV1 = tiled detail in repeats: M_CliffRock_* takes T_BasaltDetail_N on UV1. The embedded copy is 2K, the embedded turf maps 1K; assign the full sets in Cliffs/detail/ once and share them between all pieces.",
            "At close range multiply the base colour by T_BasaltDetail_D (UV1) / 0.214 (linear), fading out from 15 to 40 m: glTF cannot carry this, so the files alone look softer up close than the game can.",
            "M_CliffTurf and M_CliffPeat are tiled (UV0, 1.4 m) and MUST be multiplied by the vertex colour (COLOR_0, linear), as the glTF standard says. Without it the turf is too bright.",
            "M_CliffTurf, M_CliffPeat, M_CliffGrass, M_CliffScree, M_CliffRubble and M_TidePool are the same in every file: make one of each.",
            "Normal maps are OpenGL (+Y): flip green. ORM: R occlusion, G roughness, B metal (0). Base colour is sRGB.",
            "Keep the builder's weathering (wet band, snow) off the tide zones: they are painted between z = -1 and about +5 m, so a sea-side piece must stand at its own z = 0 and at scale 1 +- 0.1.",
            "Collision: use the Nanite fallback at about 2 % (complex as simple) for walls, stacks, shelter and platforms; convex hull for boulders."],
        detail={os.path.basename(p): "%dx%d" % Image.open(p).size for p in sorted(glob.glob(OUT + "/detail/*"))}, files=F), open(OUT + "/MANIFEST_cliffs.json", "w"), indent=1)
    print(len(F), "files", round(sum(d["MB"] for d in F.values())), "MB", max(d["tris"] for d in F.values()), "tris at most")


if __name__ == "__main__":
    main()
