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
from scanlib import SCANS  # noqa: E402

FWS = "flight feathers of the open wing: U.S. Fish & Wildlife Service Feather Atlas scans (https://www.fws.gov/lab/featheratlas/), US government work, public domain: "
FEATHERS = dict(gyrfalcon="GYRF, SNOW", gannet="NOGA", kittiwake="BLKI", puffin="ATPU", raven="CORA", seaeagle="BAEA")
FROM = dict(gyrfalcon=["gyr"], gannet=["gull"], kittiwake=["gull"], puffin=["puffin"], guillemot=["murre"], raven=["raven"], eider=["eider"], sea_eagle=["wteagle"], seaeagle=["wteagle"], herring=["herring"], cod=["cod"])
# birds built round a CC0 profile photograph (profile.py, photobirds.py): the outline is traced and lofted, the picture is the skin
INAT = "https://www.inaturalist.org/observations/"
PHOTO = {"gannet_standing": [289306534, "gannet"], "gannet_sitting": [289306534, "gannet"], "kittiwake_standing": [361237044], "kittiwake_sitting": [178149320], "kittiwake_on_nest": [178149320], "raven_standing": [415381325],
         "eider_female_standing": ["eider_f_whole"], "eider_female_swimming": ["eider_f_whole"], "eider_male_standing": ["eider_male"], "eider_male_swimming": ["eider_male"], "guillemot_standing": ["guillemot"], "guillemot_row": ["guillemot"],
         "sea_eagle_perched": ["sea_eagle"], "Gannet": ["gannet"], "gannet_body": ["gannet"], "Kittiwake": [361237044], "kittiwake_body": [361237044], "Raven": [415381325], "SeaEagle": ["sea_eagle"], "Gyrfalcon": ["gyr"], "gyrfalcon_perched": ["gyr"]}
CROWNED = ("gyrfalcon_perched", "eider_male", "guillemot", "sea_eagle_perched")                                    # scanned body, photographed head
NOTE = dict(gannet="No scan of a gannet with an open licence exists.", guillemot="Legs and eyes made here.", raven="Legs, tail and eyes made here.", eider="Legs and eyes made here.", kittiwake="Legs, wing tips, tail and eyes made here; the nest is laid stem by stem here.",
            puffin="Legs and eyes made here.", gyrfalcon="Eyes, feet and jesses made here.")


def photos(n):
    from profile import HEADS
    return [INAT + str(q) if isinstance(q, int) else HEADS[q].url for q in PHOTO.get(n, [])]


FOL = "Up to three slots per bird: *_plumage and *_parts opaque, *_feathers masked and two-sided (alpha in BaseColor A, cut 0.4). OpenGL normals (flip green), ORM. The glb brings its textures. M_VillageSurface clamps roughness at 0.75 and is one-sided: use a new master. Nanite on."
FISH = "Opaque, one slot. Needs roughness down to 0.25 (wet skin), so not M_VillageSurface as it is."
SKN = "Skeletal import of LOD0-2 (today only LOD0/1 of the falcon). Two slots: *_plumage (gyrfalcon_outfit) masked and two-sided with T_*_Trans as transmission mask; *_head opaque with the T_*_Head textures. Same 19 bones for every bird."
FLK = "Two slots on the body (*_plumage masked and two-sided, *_head opaque), one on each wing."
REPL = {"gyrfalcon_perched": "Data/Hunt/gyrfalcon_perched.glb", "herring_body": "Data/Wildlife/herring_body.glb", **{f"{b}_{p}": f"Data/Wildlife/{b}_{p}.glb" for b in ("gannet", "kittiwake") for p in ("body", "wing_l", "wing_r")}}


def src(n, flying=False):
    k = n.lower()
    key = next((q for q in ("gyrfalcon", "gannet", "kittiwake", "puffin", "guillemot", "raven", "eider", "sea_eagle", "seaeagle", "herring", "cod") if q in k))
    names = ["herring_live"] if n in ("herring_hero", "herring_body") else list(FROM[key])
    ph = photos(n)
    if key in ("gannet", "kittiwake", "raven") or ph and not n.startswith(CROWNED) and n not in ("SeaEagle", "Gyrfalcon"):
        names = []
    t = []
    if names:
        t.append("3D scan " + "; ".join(f"\"{SCANS[q][1]}\" by {SCANS[q][2]}, https://sketchfab.com/3d-models/{SCANS[q][0]}, {SCANS[q][3]}" for q in names) + "; cleaned, re-posed, re-meshed and re-textured here.")
    if ph:
        t.append(("Head" if n.startswith(CROWNED) or flying else "Shape and skin") + " made here from CC0 profile photographs on iNaturalist: " + ", ".join(ph) + ".")
    if flying and key in FEATHERS:
        t.append("Body, wing and tail geometry made here; " + FWS + FEATHERS[key] + ".")
    return " ".join(t) + (" " + NOTE[key] if key in NOTE else "")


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
    fl_ = f.split("_")[-1] == "body" or "_wing_" in f
    e.update(replaces=REPL.get(f), importer=FISH if fish else FLK if fl_ else FOL, source=src(f, fl_ and not fish))
    R[f + ".glb"] = e
for c, (n, _) in SN.SKINNED.items():
    for i, s in enumerate(("", "_lod1", "_lod2")):
        p, z = os.path.join(OUT, f"SK_{n}_LOD{i}.fbx"), os.path.join(C, c + s + ".npz")
        if not os.path.exists(p) or not os.path.exists(z):
            continue
        z = np.load(z)
        R[os.path.basename(p)] = dict(tris=len(z["f"]), size_m=[round(float(v), 3) for v in np.ptp(z["v"], 0)], materials=json.loads(str(z["meta"]))["mats"], bones=len(json.loads(str(z["meta"]))["rig"]["bones"]),
                                      textures=[f"T_{n}_{k}.png {cv2.imread(os.path.join(OUT, f'T_{n}_{k}.png'), -1).shape[0]}" for k in ("BaseColor", "Normal", "ORM", "Trans", "Head_BaseColor", "Head_Normal", "Head_ORM") if os.path.exists(os.path.join(OUT, f"T_{n}_{k}.png"))],
                                      replaces=f"Data/Falcon/SK_Gyrfalcon_LOD{i}.fbx" if n == "Gyrfalcon" and i < 2 else None, importer=SKN, source=src(n, True))
used = sorted({q for q in SCANS if any(SCANS[q][0] in e["source"] for e in R.values())})
json.dump(dict(domain="birds and fish", frame="Metres, facing +X in Blender. Flying birds as the files they replace, wings pivot at the shoulder. Standing birds: origin on the ground between the feet; swimming: origin on the water line, the body reaches below it; "
               "sea_eagle_perched: origin where the feet hold the branch, the branch is part of the file and reaches 0.34 m below; hanging fish at the knot; lying fish on the ground, the b versions on their other side.",
               rebuild="Tools/Photoreal/birds: scanmain.py all <name> (scans and photographs -> static birds and fish), birds.py fly <name> and gyr.py flying (open wings, grafted head and skin), compose.py flock gannet|kittiwake, then ship.py static, ship.py skinned and bl.py --cpu checkall.py -- fbx_job.json, manifest.py (needs numpy, scipy, opencv, numba)",
               credits=[f"\"{SCANS[q][1]}\" by {SCANS[q][2]}, https://sketchfab.com/3d-models/{SCANS[q][0]}, {SCANS[q][3]}; fetched from the open Objaverse mirror; changed here" for q in used] + [f"photograph {u} (CC0)" for u in sorted({u.rstrip(".,") for e in R.values() for u in e["source"].split() if u.startswith(INAT)})] + ["U.S. Fish & Wildlife Service Feather Atlas, public domain"],
               files=R), open(os.path.join(OUT, "MANIFEST_birds.json"), "w"), indent=1)
print(len(R), "files", used)
