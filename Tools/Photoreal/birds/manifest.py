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
         "sea_eagle_perched": ["sea_eagle"], "Gannet": ["gannet"], "gannet_body": ["gannet"], "Kittiwake": [361237044], "kittiwake_body": [361237044], "Raven": [415381325], "SeaEagle": ["sea_eagle"]}
CROWNED = ("eider_male", "guillemot", "sea_eagle_perched")                                    # scanned body, photographed head
NOTE = dict(gannet="No scan of a gannet with an open licence exists.", guillemot="Legs and eyes made here.", raven="Legs, tail and eyes made here.", eider="Legs and eyes made here.", kittiwake="Legs, wing tips, tail and eyes made here; the nest is laid stem by stem here.",
            puffin="Legs and eyes made here.", gyrfalcon="Eyes, feet and jesses made here.")


def photos(n):
    from profile import HEADS
    return [INAT + str(q) if isinstance(q, int) else HEADS[q].url for q in PHOTO.get(n, [])]


FOL = "Up to three slots per bird: *_plumage and *_parts opaque, *_feathers masked and two-sided (alpha in BaseColor A, cut 0.4). OpenGL normals (flip green), ORM. The glb brings its textures. M_VillageSurface clamps roughness at 0.75 and is one-sided: use a new master. Nanite on."
FISH = "Opaque, one slot. Needs roughness down to 0.25 (wet skin), so not M_VillageSurface as it is."
SKN = "Skeletal import of LOD0-2 (today only LOD0/1 of the falcon). Two slots: *_plumage (gyrfalcon_outfit) masked and two-sided with T_*_Trans as transmission mask; *_head opaque with the T_*_Head textures. Same 19 bones for every bird, bones and rests of the falcon as in falcon_stats.json. Falcon in the stoop: DragonFalcon.cpp's angles (humerus 38 back and 14 down, forearm 40 forward, hand 55 back) leave the wing half open; humerus 72, forearm 60, hand 75 is the tightest at which it stays whole. Pictures of both: _review/pass3/birds/gyr_stoop.jpg."
STD = "Two slots: *_head opaque (body, eyes, legs), *_plumage masked and two-sided (wing tips and tail, alpha in BaseColor A, cut 0.4). OpenGL normals (flip green), ORM. The glb brings its textures. M_VillageSurface clamps roughness at 0.75 and is one-sided: use a new master. Nanite on."
FLK = "Two slots on the body (*_plumage masked and two-sided, *_head opaque), one on each wing."
REPL = {"gyrfalcon_perched": "Data/Hunt/gyrfalcon_perched.glb", "herring_body": "Data/Wildlife/herring_body.glb", **{f"{b}_{p}": f"Data/Wildlife/{b}_{p}.glb" for b in ("gannet", "kittiwake") for p in ("body", "wing_l", "wing_r")}}


# second round: birds made from museum photographs (wingphoto.PHOTOS); wings, then body
NEW = dict(gyrfalcon="ow243 ow320 gyr_side gyr_top gyr_low", gannet="sg22 sg23 noga_side noga_top noga_low", kittiwake="gu25 gu26 kitti_mount kitti_side kitti_top kitti_low", puffin="ur11 ur14 atpu_mount atpu_side atpu_top atpu_low",
           raven="ra55 ra59 raven_mount raven_top raven_low", seaeagle="ea107 ea110 wte_side wte_front wte_back")
STAND = dict(gyrfalcon_perched="gyr_perch gyr_side gyr_top gyr_low ow243", gannet_standing="noga_mount noga_side sg22", gannet_sitting="noga_mount noga_side sg22", kittiwake_standing="kitti_mount", kittiwake_sitting="kitti_mount", kittiwake_on_nest="kitti_mount",
             puffin_standing="atpu_mount", raven_standing="raven_mount ra55", sea_eagle_perched="wte_mount wte_side")
TAILS = dict(FEATHERS, gyrfalcon="GYRF")
STAND_IN = dict(gyrfalcon="Its open wing is a snowy owl's, regraded.", gannet="Its open wing is a snow goose's, reshaped and regraded.", kittiwake="Its open wing is a ring-billed gull's, regraded.",
                puffin="Its open wing is a common guillemot's, shortened and regraded.", seaeagle="Its open wing is a bald eagle's, regraded.", raven="Wing and body are of the species.")


def shots(keys):
    import wingphoto as WP
    t = []
    for k in keys.split():
        u, what = WP.PHOTOS[k]
        t.append(f"{what}{'' if ';' in what or ' by ' in what else '; Beaty Biodiversity Museum, CC0' if 'beaty' in u else ''} ({u})")
    return "; ".join(t)


def src(n, flying=False):
    if n in STAND:
        return "Outline, relief and plumage made here from photographs of mounted specimens: " + shots(STAND[n]) + ". Eyes, legs and feet made here; closed wing tips of falcon, gannet and raven from the open wing of the same name; tail feathers: U.S. Fish & Wildlife Service Feather Atlas, public domain: " + TAILS[n.split("_")[0].replace("sea", "seaeagle")] + "." + (" The nest is laid stem by stem." if "nest" in n else "")
    q = n.lower().split("_")[0]
    if flying and q in NEW:
        return "Mesh made here; plumage from photographs of museum specimens: " + shots(NEW[q]) + ". " + STAND_IN[q] + " Tail feathers: U.S. Fish & Wildlife Service Feather Atlas (https://www.fws.gov/lab/featheratlas/), public domain: " + TAILS[q] + "."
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
    e.update(replaces=REPL.get(f), importer=FISH if fish else FLK if fl_ else STD if f in STAND else FOL, source=src(f, fl_ and not fish))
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
               "gyrfalcon_perched and sea_eagle_perched: origin under the feet, on top of whatever they stand on (no perch in the file; falcon's tail and jesses hang 0.08 m below, eagle's tail 0.02 m); hanging fish at the knot; lying fish on the ground, the b versions on their other side.",
               rebuild="Tools/Photoreal/birds: scanmain.py all <name> (scans and photographs -> static birds and fish), wingphoto.py fetch and make (museum photographs), fly2.py <species> (flying birds), mount.py <name> (standing birds and kittiwake_on_nest), compose.py flock gannet|kittiwake, then ship.py static, ship.py skinned and bl.py --cpu checkall.py -- fbx_job.json, manifest.py (needs numpy, scipy, opencv, numba)",
               credits=[f"\"{SCANS[q][1]}\" by {SCANS[q][2]}, https://sketchfab.com/3d-models/{SCANS[q][0]}, {SCANS[q][3]}; fetched from the open Objaverse mirror; changed here" for q in used] + [f"photograph {u} (CC0)" for u in sorted({u.rstrip(".,") for e in R.values() for u in e["source"].split() if u.startswith(INAT)})] + [shots(k) for k in sorted({k for v in list(NEW.values()) + list(STAND.values()) for k in v.split()})] + ["U.S. Fish & Wildlife Service Feather Atlas, public domain"],
               files=R), open(os.path.join(OUT, "MANIFEST_birds.json"), "w"), indent=1)
print(len(R), "files", used)
