"""Data/Photoreal/Animals/MANIFEST_birds.json from the exported files themselves (glb headers; FBX counts come from the cached LOD meshes).

    python3 manifest.py
"""
import json
import os
import struct

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT, C = os.path.join(ROOT, "Data", "Photoreal", "Animals"), os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds")
FWS = "Flight feather widths and colours sampled from the U.S. Fish & Wildlife Service Feather Atlas scans (https://www.fws.gov/lab/featheratlas/), US government work, public domain: "
SRC = dict(gyr="GYRF, SNOW", gannet="NOGA", kittiwake="BLKI", puffin="ATPU", guillemot="COMU", raven="CORA", eider="COEI", sea_eagle="BAEA")
FOL = "Masked, two-sided material (alpha in BaseColor A, cut 0.5), OpenGL normal (flip green), ORM; import with Nanite off or with masked Nanite. M_VillageSurface is opaque, one-sided and clamps roughness at 0.75: use a new master."
FISH = "Masked, two-sided; needs metallic from ORM.B and roughness down to 0.2, so not M_VillageSurface as it is."
SKN = "Skeletal import of LOD0-2 (today only LOD0/1 of the falcon). Masked two-sided foliage master with T_*_Trans as transmission mask instead of the opaque M_PersonOutfit instance."
REPL = {"gyrfalcon_perched": "Data/Hunt/gyrfalcon_perched.glb", "herring_body": "Data/Wildlife/herring_body.glb", **{f"{b}_{p}": f"Data/Wildlife/{b}_{p}.glb" for b in ("gannet", "kittiwake") for p in ("body", "wing_l", "wing_r")}}


def src(n):
    for k, v in SRC.items():
        if k in n.lower().replace("seaeagle", "sea_eagle"):
            return FWS + v + ". Everything else computed here."
    return "All made here in code; photographs were only looked at."


def glb(p):
    b = open(p, "rb").read()
    j = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
    base = 20 + struct.unpack("<I", b[12:16])[0] + 8
    lo, hi, tris = np.full(3, 9e9), np.full(3, -9e9), 0
    for m in j["meshes"]:
        for q in m["primitives"]:
            a = j["accessors"][q["attributes"]["POSITION"]]
            lo, hi = np.minimum(lo, a["min"]), np.maximum(hi, a["max"])
            tris += j["accessors"][q["indices"]]["count"] // 3
    tex = []
    for i in j.get("images", []):
        v = j["bufferViews"][i["bufferView"]]
        o = base + v.get("byteOffset", 0)
        tex.append(f"{i.get('name', '')} {cv2.imdecode(np.frombuffer(b[o:o + v['byteLength']], np.uint8), -1).shape[0]}")
    d = hi - lo
    return dict(tris=tris, size_m=[round(float(v), 3) for v in (d[0], d[2], d[1])], materials=[m.get("name") for m in j["materials"]], textures=tex, mb=round(len(b) / 1e6, 1))


R = {}
import ship_names as SN  # noqa: E402

for f, _ in SN.STATIC.values():
    p = os.path.join(OUT, f + ".glb")
    if not os.path.exists(p):
        continue
    e = glb(p)
    fish = "herring" in f or "cod" in f
    e.update(replaces=REPL.get(f), importer=FISH if fish else FOL, source=src(f))
    R[f + ".glb"] = e
for c, (n, _) in SN.SKINNED.items():
    for i, s in enumerate(("", "_lod1", "_lod2")):
        p, z = os.path.join(OUT, f"SK_{n}_LOD{i}.fbx"), os.path.join(C, c + s + ".npz")
        if not os.path.exists(p) or not os.path.exists(z):
            continue
        z = np.load(z)
        R[os.path.basename(p)] = dict(tris=len(z["f"]), size_m=[round(float(v), 3) for v in np.ptp(z["v"], 0)], materials=["gyrfalcon_outfit" if n == "Gyrfalcon" else c.replace("_flying", "_plumage")], bones=19,
                                      textures=[f"T_{n}_{k}.png {cv2.imread(os.path.join(OUT, f'T_{n}_{k}.png'), -1).shape[0]}" for k in ("BaseColor", "Normal", "ORM", "Trans")],
                                      replaces=f"Data/Falcon/SK_Gyrfalcon_LOD{i}.fbx" if n == "Gyrfalcon" and i < 2 else None, importer=SKN, source=src(n))
json.dump(dict(domain="birds and fish", frame="Same as the files they replace: metres, facing +X in Blender, wings pivot at the shoulder; standing birds have their origin where the feet stand, swimming ones at the water line, hanging fish at the knot.",
               rebuild="Tools/Photoreal/birds: birds.py / gyr.py / fish.py / compose.py -> _cache/birds, then ship.py and assemble.py (needs numpy, scipy, opencv, numba)", files=R),
          open(os.path.join(OUT, "MANIFEST_birds.json"), "w"), indent=1)
print(len(R), "files")
