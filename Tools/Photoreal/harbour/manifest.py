"""Writes MANIFEST_harbour.json (Village and Hunt) and harbour_sockets.json from the exported files themselves. Run after build.py; no Blender."""
import json
import os
import struct

import build
import hb as H

PR = H.st.PR; ROOT = os.path.dirname(os.path.dirname(PR))
load = lambda *p: json.load(open(os.path.join(*p)))  # noqa: E731
sock = load(ROOT, "Data", "Village", "kit_norse_sockets.json")
NOTE = dict(
    faering_afloat_a="The hull of faering_a for the water: level, keel at z = 0, oars and gear in it, no rollers or stones. DragonHuntShip.cpp's word-boat should use this one; faering_a stays on the beach.",
    decoy_a="The sham on poles: straw body tied in bands, sailcloth sewn over a hazel frame for a head, patched sail wings.",
    sexaering_a="Six-oared clinker boat, half decked forward, with throwing gear, floats and side rudder. Hull 8.75 m (old file 9.8 m): stem and stern are drawn in, thwarts and beam agree.",
    knarr_a="Cargo ship with net booms: sail set, nets furled on four booms, net heaps in the hold.", knarr_b="The same ship loaded with casks, crates, planks and bales.",
    jetty_a="Dry-stone pier 24 m along +X, flags on top at 1.10 m, weed below the tide line, sea bed at -3.25 m.",
    dress_midden_a="Kitchen heap: limpet, mussel and cockle shells, bones, cracked stones on black earth full of crushed shell.",
    bearpen_a="Dry-stone pen, plank gate barred from outside, ring and chain, trough.", netrack_b="Roofed drying rack hung with split cod.",
    cage_cart_body="Bed, axle, shafts, drag rope. Same measures as CART in Tools/HuntKit.", cage_cart_cage="Oak bars, riveted iron bands, laced hide roof. Door opening at -X.",
    cage_cart_door="Origin at the bottom hinge, leaf along +Y.", cage_cart_wheel="Origin at the hub, axle Y. Six deep felloes, twelve round spokes.",
    gear_harpoon="Harpoon with a rolled-edge spade head: no point, no edge, no barb.", brazier="Iron fire-basket; embers are the slot PR_HB_Embers.", hearth="Ring hearth; embers are the slot PR_HB_Embers.",
    dress_tools_a="Tools leaning on a pole rail; everything stands at -Y of the plane y = 0, so it can also go against a wall.", dress_mud_a="Ground patch; edges dip below z = 0.")


def info(p):
    b = open(p, "rb"); b.seek(12); k = struct.unpack("<I", b.read(4))[0]; b.read(4); d = json.loads(b.read(k))
    miss = [i["uri"] for i in d["images"] if not os.path.exists(os.path.join(os.path.dirname(p), i["uri"]))]
    late = [i["uri"] for i in d["images"] if i["uri"] not in miss and os.path.getmtime(os.path.join(os.path.dirname(p), i["uri"])) > os.path.getmtime(p) + 5 and "/HB_" in i["uri"]]
    if late:
        print("[manifest] pictures newer than", os.path.basename(p), late)
    if miss:
        raise SystemExit(f"{p}: missing textures {miss}")
    pr = d["meshes"][0]["primitives"]; pos = [d["accessors"][q["attributes"]["POSITION"]] for q in pr]
    lo, hi = [min(a["min"][i] for a in pos) for i in range(3)], [max(a["max"][i] for a in pos) for i in range(3)]
    slots = {m["name"]: d["accessors"][q["indices"]]["count"] // 3 for m, q in zip(d["materials"], pr)}
    return dict(tris=sum(slots.values()), glb_MB=round(os.path.getsize(p) / 1e6, 1), size_m_xyz=[round(hi[0] - lo[0], 2), round(hi[2] - lo[2], 2), round(hi[1] - lo[1], 2)],
                bounds_min=[round(lo[0], 2), round(-hi[2], 2), round(lo[1], 2)], bounds_max=[round(hi[0], 2), round(-lo[2], 2), round(hi[1], 2)], slots=slots)


sets = {}
for f in ("MANIFEST.json", "MANIFEST_timber.json", "MANIFEST_stone_turf.json", "MANIFEST_harbour.json"):
    if os.path.exists(os.path.join(H.st.MATDIR, f)):
        sets.update(load(H.st.MATDIR, f)["sets"])
IMP = [
    "Textures are NOT embedded: every image is a relative path (../Materials/<Set>/T_<Set>_*.jpg, ../Plants/textures/*). Import each picture once; map slots by name: PR_<Set> -> MI_PR_<Set> (Data/Photoreal/Materials/MANIFEST*.json), pl_* -> the plant kit's materials.",
    "BaseColor is sRGB; Normal (OpenGL: flip green, TC_Normalmap) and ORM (TC_Masks) are LINEAR. ImportHuntKit today forces every texture to sRGB / TC_Default, which would break them.",
    "COLOR_0 is PAINT in every slot, pl_* included: linear RGB that multiplies the base colour. The pl_* instances need a switch for it.",
    "TEXCOORD_1 on pl_* slots is wind (x how far, y phase).",
    "Two-sided sets carry two_sided: true in Materials/MANIFEST_harbour.json (sail, fleece, skin, shell, fish). HB_Sail and HB_Skin gain from a little subsurface or two-sided foliage light.",
    "PR_HB_Rope and PR_HB_RopeTar: two-sided material, the loose fibres are single leaves.",
    "PR_HB_Embers has an extra picture T_HB_Embers_Emissive_2K.jpg: multiply it by the game's own glow value (0 = dead ash).",
    "Masked sets (HB_HairCards, HB_NetCloth: T_*_BaseColor_2K.png, alpha = mask) need a masked, two-sided material: clip value .35. Cards carry the normal of the skin they lie on, so leave their normals alone.",
    "HB_Plank* and HB_OldLog sheets are 1 m wide and 2 m long: UVs are already scaled for that.",
    "Nanite with 'preserve area' for nets, rope and pl_* slots. prop_*, drogue_float and cage_cart_door/wheel can stay ordinary meshes (under 65 k tris).",
    "Collision: never from these meshes. Keep the boxes and hulls of the old kit; walls, decks and working faces agree within about 15 cm; loose foot stones, rubble, guy ropes and cloth may stand up to 1.3 m further out and need no collision.",
    "New slots this round: PR_HB_Rope and PR_HB_RopeTar (before: PR_HempRope, PR_TarredRope), PR_HB_TarPool (PR_HB_Tar), PR_ST_Cod (PR_HB_StockFish, PR_HB_DryCod: the harbour now hangs the same fish as the village, set in MANIFEST_stone_turf.json), PR_ST_Peat (PR_HB_PeatFace on dress_peatstack_a), PR_HB_BoneGrain (PR_HB_RibBone), PR_HB_Straw, PR_HB_FellMat, and PR_HB_FellCards (masked, two-sided, clip .35). Instances are needed for them; the old names in brackets may be gone.",
    "faering_afloat_a is a new file: ship code (DragonHuntShip.cpp, default case) should load it for the boat at sea; keel at z = 0, so the draft of 0.25 m stays right.",
    "dress_mud_a, dress_walkway_a, dress_steppingstones_a, dress_dungheap_a, leanto and bearpen_a: the ground skin lies at least 1.5 cm above z = 0 everywhere but in its outer 15 cm, which dives under. Set them down on level ground, or mask the grass under them. HB_Muck (dress_midden_a) is a new picture under the old name: import it again, like HB_FellCards, HB_FellMat, ST_Cod and ST_Peat.",
    "knarr_a and knarr_b: the steering oar reaches z -0.63 m. Do not beach them without lifting the oar.",
    "Fire and smoke places: harbour_sockets.json, same format as Data/Village/kit_norse_sockets.json."]
newsock = {}
for kind, folder in (("village", "Village"), ("hunt", "Hunt")):
    files, used = {}, set()
    for n, (fn, k) in build.REG.items():
        if (k == "hunt") != (kind == "hunt"):
            continue
        i = info(os.path.join(PR, folder, n + ".glb")); old = os.path.join(ROOT, "Data", folder, n + ".glb")
        what = NOTE.get(n) or " ".join((fn.__doc__ or n.replace("dress_", "").rsplit("_", 1)[0].replace("_", " ") + ".").split())
        files[n + ".glb"] = dict(replaces=f"Data/{folder}/{n}.glb" if os.path.exists(old) else None, what=what, **i)
        used |= {s[3:] for s in i["slots"] if s.startswith("PR_")}
        if n in sock:
            newsock[n] = sock[n]
    src = {}
    for s in sorted(used):
        for q in sets.get(s, {}).get("sources", []):
            src.setdefault(q["id"], dict(**{a: q[a] for a in q if a != "id"}, used_in=[]))["used_in"].append(s)
    json.dump(dict(about="Boats, harbour, camp and working things" + (": hunters' camp and hand props" if kind == "hunt" else ", with dress_* yard pieces") + ". Tools/Photoreal/harbour (build.py; numpy geometry, nets and ropes settled by sim.c). Metres, glTF Y up, origin and facing as the files they replace.",
                   importer=IMP, texture_sizes="2048 px sets (GneissLichen 4096); 1K and 4K versions of most sets beside them", files=files, own_material_sets=sorted(s for s in used if s.startswith("HB_")), sources=src,
                   meshes_from_others=[dict(id=x, licence="CC0", page="https://polyhaven.com/a/" + x) for x in ("wooden_bowl_01", "wooden_spoon", "wooden_bucket_01", "wooden_axe", "wicker_basket_01") if "HB_Scan_" + x in used] + ([dict(id="cod_dried, herring_dried", licence="own work (animals domain), thinned by lod.py")] if used & {"HB_DryCod", "HB_DryHerring", "HB_FreshCod"} else []),
                   plants="Grass and weed use the plant kit's meshes and atlases; sources in Data/Photoreal/Plants/MANIFEST_plants.json", references="Photos looked at, not shipped: Data/Photoreal/_refs/harbour/SOURCES.txt"),
              open(os.path.join(PR, folder, "MANIFEST_harbour.json"), "w"), indent=1)
    print(folder, len(files), "files", round(sum(f["glb_MB"] for f in files.values())), "MB", sum(f["tris"] for f in files.values()) // 1000, "k tris", {k: v.get("licence") for k, v in src.items()})
newsock["dress_cooking_a"] = dict(fire=[0, 0, .12], smoke=[0, 0, .4], door=None, ridgeH=1.6)
newsock["brazier"] = dict(fire=[0, 0, 1.25], smoke=[0, 0, 1.6], door=None, ridgeH=1.6); newsock["hearth"] = dict(fire=[0, 0, .12], smoke=[0, 0, .4], door=None, ridgeH=.3)
json.dump(newsock, open(os.path.join(PR, "Village", "harbour_sockets.json"), "w"), indent=1)
