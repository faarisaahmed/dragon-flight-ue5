#!/usr/bin/env python3
"""
Writes Data/People/people_runtime.json: the one table the game reads for the skeletal people
(IMPL_People2.md §3). It is a compact, game-shaped digest of what the bodies and anims roles built:

    Data/People/anims.json        clips: timing, root motion, contacts, sync markers, events, props
    Data/People/cast_built.json   bodies: height, faction, role, materials
    Data/People/rig_spec.json     the shared skeleton: bone order and Blender rest heads (the game solves
                                  the Blender -> UE axis map from these and the imported USkeleton)
    Tools/People/anim_clips.json  role_sets (per-body idle / walk / alert), gait speed caps

Nothing is converted to UE axes here: tracks, sockets and rest heads stay in Blender armature space
(metres, the figure facing -Y). The game measures the axis map once from the imported skeleton
(FDragonPeopleLibrary::SolveAxes) instead of trusting a convention, so a wrong FBX axis setting shows
up as one logged error rather than as props in the wrong hand.

    python3 Tools/People/make_people_runtime.py [--check]

--check only validates (exit 1 on a problem). The builder's -PeopleOnly step copies the output to
Content/WorldData/People/ (staged NonUFS with WorldData).
"""
import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PEOPLE = os.path.join(ROOT, "Data", "People")
OUT = os.path.join(PEOPLE, "people_runtime.json")

# The hunt's roles (DragonCore::Hunt::Role, lower case) -> bodies. A list is picked by the person's seed,
# so a camp's crew is not one man cloned. (cast.json gives the smoke-man the crew role; the watch body,
# scaled up a little, is the second crew face: both wear no dyed role element.)
ROLE_BODIES = {
    "lagleader": ["tiund_lagleader"],
    "netthrower": ["tiund_netthrower"],
    "thrownetter": ["tiund_thrownetter"],
    "hornman": ["tiund_hornman"],
    "watch": ["tiund_watch"],
    "crew": ["tiund_smokeman", "tiund_watch"],
}

# Hand props the people carry, by the anim role's prop id -> the HuntKit static mesh (IMPL_M2 §9) and how
# the kit mesh is turned into the anim's prop frame. The anim prop frame (retarget.py make_prop): origin
# at the usual grip, the long axis +X, a fork or a horn's curve in the XZ plane. The kit (kit_stats.json):
# origin at the grip, long axis +Z (the pole up to the fork, the horn's bell at -Z), "front" +X.
# kit_long: the kit axis that becomes the prop's +X; kit_side: the kit axis that becomes the prop's +Z.
# mesh_offset_m: shift in the PROP frame after the turn (a bundle modelled below the fist is centred).
PROP_MESHES = {
    "fleyg_pole": {"mesh": "prop_fleyg_pole", "kit_long": "+Z", "kit_side": "+Y", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    "hand_net": {"mesh": "prop_throw_net", "kit_long": "-Z", "kit_side": "+X", "scale": 0.55, "mesh_offset_m": [-0.14, 0, 0]},
    "throw_net": {"mesh": "prop_throw_net", "kit_long": "-Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [-0.25, 0, 0]},
    "horn": {"mesh": "prop_horn", "kit_long": "-Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    "torch": {"mesh": "prop_torch", "kit_long": "+Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    "cord": {"mesh": "prop_cord", "kit_long": "-Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    # No kit mesh: the game draws an engine cylinder of len_m (the old man's stick) or nothing.
    "stick": {"mesh": "", "primitive": "cylinder", "len_m": 0.95, "radius_m": 0.016, "kit_long": "+Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    "creel": {"mesh": "", "kit_long": "+Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
    "rope": {"mesh": "", "kit_long": "+Z", "kit_side": "+X", "scale": 1.0, "mesh_offset_m": [0, 0, 0]},
}

# What each body carries when the clip playing has no prop of its own in that hand (walking with walk_c,
# say): the prop rides the hand socket at the rel_to_socket of the first clip that holds it, or hangs
# upright from the fist when no clip gives one. Chosen to match the role_sets clips (the lag-leader's
# walk_pole and guard hold the fleyg pole; the net-thrower's guard_net the hand-net).
BODY_PROPS = {
    "tiund_lagleader": [{"hand": "r", "prop": "fleyg_pole"}],
    "tiund_netthrower": [{"hand": "r", "prop": "hand_net"}],
    "tiund_thrownetter": [{"hand": "r", "prop": "throw_net"}],
    "tiund_hornman": [],
    "tiund_smokeman": [],
    "tiund_watch": [],
    "islander_woman": [],
    "islander_oldman": [{"hand": "r", "prop": "stick"}],
    "islander_gaelwoman": [],
}

# Gaits: within a gait the points blend by speed (sync-marker phase shared) and every point is one capture
# actor (CMU subject 16's walks; blending two different people's strides is not the lerp of their speeds:
# the sim measured 6 % off). Between gaits (walk, jog, run do not blend: anims.json transitions show 24-40 cm
# foot gaps) the switch is a phase-aligned crossfade at the threshold, with hysteresis. Play rate stretches
# a gait's ends; stride warping covers the rest (IMPL_People2 §5.2). Thresholds are body-scaled.
GAITS = {
    "male": [
        {"name": "walk", "points": ["walk_slow", "walk", "walk_fast"], "up_mps": 2.25},
        {"name": "jog", "points": ["jog"], "up_mps": 3.6},
        {"name": "run", "points": ["run"]},
    ],
    "female": [
        {"name": "walk", "points": ["walk_f"], "up_mps": 1.95},
        {"name": "run", "points": ["run_f"]},
    ],
}
GAIT_DOWN_K = 0.85                                      # back down below up_mps x this
RATE_MIN, RATE_MAX = 0.80, 1.25                         # play-rate window; stride warp beyond it
WARP_MIN, WARP_MAX = 0.45, 1.20


def load(p):
    with open(p) as f:
        return json.load(f)


def r6(x):
    return round(float(x), 6)


def frames_to_s(spans, fps):
    return [[r6(a / fps), r6(b / fps)] for a, b in spans]


def plants(clip):
    """Sorted foot plants [(t, 'L'|'R')] over one loop (a loop's last frame == its first: dropped)."""
    fps = clip["fps"]
    n = clip["frames"] - 1
    out = []
    for e in clip["events"]:
        if e["kind"] != "sync":
            continue
        f = e["frame"]
        if clip["loop"] and f >= n:
            continue
        side = "L" if e["name"] == "FootL_Plant" else "R" if e["name"] == "FootR_Plant" else None
        if side:
            out.append((f, side))
    out.sort()
    # in-place clips put both plants on frame 0 (both feet down): keep them, they are not a cycle
    return [[r6(f / fps), s] for f, s in out]


def contact_starts(clip, side):
    """Frames where a stance starts, a loop's wrap joined: a span ending on the last frame and one starting
    on frame 0 are one stance (its start is the earlier span's), so frame 0 is not a plant unless the foot
    was in the air on the last frame. (The sync markers carry a FootX_Plant on frame 0 for every foot that
    is down there: not usable as a step cycle.)"""
    n = clip["frames"] - 1
    spans = sorted(clip["contacts"][side])
    if not spans:
        return []
    starts = [a for a, b in spans]
    if clip["loop"] and spans[0][0] == 0 and spans[-1][1] >= n and len(spans) > 1:
        starts = starts[1:]                     # frame 0 continues the stance that started before the wrap
        last = spans[-1][0]
        if last >= n:                           # a one-frame span on the closing frame: the stance starts at 0
            starts = [0] + starts[:-1]
    return [s % n if clip["loop"] else s for s in starts]


def cycle_plants(clip):
    """For a locomotion loop: alternating L/R plants starting at the first L (wrapping), or None."""
    if not clip["loop"] or clip["root_motion"] != "linear":
        return None
    fps = clip["fps"]
    p = sorted([(f, "L") for f in contact_starts(clip, "l")] + [(f, "R") for f in contact_starts(clip, "r")])
    p = [[r6(f / fps), s] for f, s in p]
    if len(p) < 2:
        return None
    k = next((i for i, (_, s) in enumerate(p) if s == "L"), None)
    if k is None:
        return None
    p = p[k:] + [[t + clip["seconds"], s] for t, s in p[:k]]
    for i in range(1, len(p)):
        if p[i][1] == p[i - 1][1]:
            return None          # not alternating: not a usable step cycle
    if len(p) % 2:
        return None
    return p


def prop_entry(pr, fps, frames):
    e = {"id": pr["id"], "hand": pr["hand"], "place": pr["place"], "socket": pr.get("socket")}
    rel = pr.get("rel_to_socket")
    e["rel_to_socket"] = [[r6(v) for v in row] for row in rel] if rel else None
    g = pr.get("grips_m_along_axis") or {}
    other = "l" if pr["hand"] == "r" else "r"
    e["grip_other_m"] = r6(g[other]) if g.get(other) is not None else None
    w = pr.get("ik_weight")
    if w:
        if max(w) - min(w) < 1e-4:
            e["ik_weight"] = r6(w[0])
        else:
            e["ik_weight"] = [round(float(x), 3) for x in w]
    else:
        e["ik_weight"] = 0.0
    e["attached_s"] = frames_to_s(pr.get("attached_frames") or [[0, frames - 1]], fps)
    tr = pr.get("track")
    if tr:
        e["track"] = {"pos": [[round(v, 4) for v in p] for p in tr["pos"]],
                      "quat_wxyz": [[round(v, 5) for v in q] for q in tr["quat_wxyz"]]}
    else:
        e["track"] = None
    if pr.get("cord_from"):
        e["cord_from"] = [[round(v, 4) for v in p] for p in pr["cord_from"]]
    for k in ("release_frame", "release_speed_mps", "release_hand_speed_mps", "butt_m", "len_m", "planted", "whirl"):
        if k in pr:
            e[k] = pr[k]
    if "release_frame" in pr:
        e["release_s"] = r6(pr["release_frame"] / fps)
    return e


def actor_of(clips_src, name, depth=0):
    """The capture actor a clip comes from (cmu_16, accad_Male2, style100, ...), through mirror_of."""
    src = clips_src[name]["source"]
    if src.get("mirror_of") and depth < 4:
        return actor_of(clips_src, src["mirror_of"], depth + 1)
    take = src.get("take") or (src.get("chain") or [{}])[0].get("src") or ""
    parts = take.split("/")
    if take.startswith("cmu/"):
        return "_".join(os.path.basename(take).split("_")[:2])          # cmu_16
    if take.startswith("accad/") and len(parts) > 2:
        return "accad_" + parts[2]                                      # accad_Male2
    return parts[0] if parts else None


def main():
    check_only = "--check" in sys.argv
    anims = load(os.path.join(PEOPLE, "anims.json"))
    cast = load(os.path.join(PEOPLE, "cast_built.json"))
    rig = load(os.path.join(PEOPLE, "rig_spec.json"))
    defs = load(os.path.join(ROOT, "Tools", "People", "anim_clips.json"))
    problems = []

    clips = {}
    for name, c in anims["clips"].items():
        fps = c["fps"]
        e = {
            "asset": "A_" + name,
            "loop": bool(c["loop"]),
            "frames": c["frames"],
            "fps": fps,
            "seconds": r6(c["seconds"]),
            "speed_mps": r6(max(0.0, c["speed_mps"]) if c["root_motion"] == "linear" else 0.0),
            "speed_signed_mps": r6(c["speed_mps"]),
            "root": c["root_motion"],               # none | linear | baked
            "travel_m": c["travel_m"],              # baked one-shots: the root's end [x, y] (Blender axes)
            "yaw_deg": c["yaw_change_deg"],         # baked one-shots: the root's end turn (+ = figure's left)
            "contacts": {s: frames_to_s(c["contacts"][s], fps) for s in ("l", "r")},
            "plants": plants(c),
            "cycle": cycle_plants(c),
            "events": [],
            "props": [prop_entry(p, fps, c["frames"]) for p in c.get("props") or []],
            "states": c.get("states", []),
            "actor": actor_of(anims["clips"], name),
        }
        for ev in c["events"]:
            if ev["kind"] == "sync":
                continue
            x = {k: v for k, v in ev.items() if k not in ("kind", "frame")}
            x["t"] = r6(ev["frame"] / fps)
            e["events"].append(x)
        if "aim_grid" in c:
            g = c["aim_grid"]
            e["aim_grid"] = {"side": g["side"], "poses": [{"t": r6(p["frame"] / fps), "yaw_deg": p["yaw_deg"], "pitch_deg": p["pitch_deg"]} for p in g["poses"]]}
        clips[name] = e

    # per-step and per-body ground speeds measured in Blender (Tools/People/measure_steps.py)
    steps_p = os.path.join(PEOPLE, "people_steps.json")
    steps = load(steps_p) if os.path.exists(steps_p) else {"clips": {}, "body_clip_speed_mps": {}}
    if not steps["clips"]:
        problems.append("no people_steps.json: run Tools/People/measure_steps.py (stride matching falls back to leg_ratio)")
    for name, st in steps["clips"].items():
        if name in clips:
            clips[name]["step_speed_mps"] = st["step_speed_mps"]

    # every gameplay clip name (DragonPersonAnim::ClipFor) must map to clips that exist
    needed = ["idle", "walk", "run", "look_scan", "sit", "eat", "sleep", "chat", "work", "tend", "stoop", "carry", "guard",
              "net_windup", "net_throw", "net_cast", "horn_blow", "point_shout", "brace", "rope_haul", "lie_breathe",
              "get_up", "stagger", "cower"]
    sm = anims["state_map"]
    for n in needed:
        if n not in sm or not sm[n]:
            problems.append("state %s has no clips" % n)
        for c in sm.get(n, []):
            if c not in clips:
                problems.append("state %s -> missing clip %s" % (n, c))

    gaits = {}
    for set_name, gl in GAITS.items():
        out = []
        for g in gl:
            pts = []
            for cn in g["points"]:
                if cn not in clips:
                    problems.append("gait %s/%s: missing clip %s" % (set_name, g["name"], cn))
                    continue
                pts.append({"clip": cn, "speed_mps": clips[cn]["speed_mps"]})
            pts.sort(key=lambda p: p["speed_mps"])
            out.append({"name": g["name"], "points": pts, "up_mps": g.get("up_mps")})
        gaits[set_name] = out
    variants = {}
    for ls in anims["locomotion_set"].values():
        for k, v in (ls.get("variants") or {}).items():
            variants.setdefault(k, [])
            for x in v:
                if x not in variants[k]:
                    variants[k].append(x)

    # a clip the locomotion picker steps through needs a step cycle (drag, walking backwards, is not one)
    loco = {p["clip"] for gl in gaits.values() for g in gl for p in g["points"]}
    loco |= {v for b in defs.get("role_sets", {}).values() if isinstance(b, dict) for k, v in b.items() if k == "walk"}
    for n in sorted(loco):
        if n in clips and not clips[n]["cycle"]:
            problems.append("locomotion clip %s has no alternating L/R plant cycle" % n)

    # bodies
    bodies = {}
    rs = defs.get("role_sets", {})
    for bid, b in cast.items():
        bs = anims["body_scale"].get(bid)
        if not bs:
            problems.append("body %s has no body_scale" % bid)
            continue
        role_set = {k: v for k, v in rs.get(bid, {}).items()}
        for k, v in role_set.items():
            if v not in clips:
                problems.append("role_set %s.%s -> missing clip %s" % (bid, k, v))
        props = []
        for p in BODY_PROPS.get(bid, []):
            props.append(dict(p))
        bodies[bid] = {
            "mesh": "/Game/People/%s/%s" % (bid, bid),
            "height_m": r6(b.get("measured_height_m", b["height_m"])),
            "faction": b.get("faction"),
            "role": b.get("role"),
            "set": bs.get("set", "male"),
            "leg_ratio": r6(bs["leg_ratio"]),
            "root_motion_scale": r6(bs["root_motion_scale"]),
            "natural_play_rate": r6(bs["natural_play_rate"]),
            "role_set": role_set,
            "clip_speed_mps": steps.get("body_clip_speed_mps", {}).get(bid, {}),
            "props": props,
            "materials": b.get("materials", []),
        }

    # the default socket offset per prop id: the first clip that holds it at a socket
    prop_defaults = {}
    for name, c in clips.items():
        for p in c["props"]:
            if p["rel_to_socket"] and p["id"] not in prop_defaults:
                prop_defaults[p["id"]] = {"clip": name, "hand": p["hand"], "rel_to_socket": p["rel_to_socket"]}

    out = {
        "version": 1,
        "about": "Written by Tools/People/make_people_runtime.py from anims.json, cast_built.json, rig_spec.json and "
                 "anim_clips.json role_sets. Blender armature axes (metres, figure faces -Y); the game solves the UE axis "
                 "map from skeleton.rest_heads_m (FDragonPeopleLibrary::SolveAxes). Times in seconds.",
        "asset_root": "/Game/People",
        "anim_path": "/Game/People/Anims",
        "skeleton": {
            "asset": "/Game/People/SK_People_Ref/SK_People_Ref_Skeleton",
            "bones": rig["bone_order"],
            "rest_heads_m": {n: [r6(v) for v in rig["bones"][n]["head"]] for n in rig["bone_order"]},
            "translation_retarget": {"Root": "Animation", "pelvis": "AnimationScaled", "*": "Skeleton"},
            "stature_m": rig["stature_m"],
            "foot_contact": rig.get("foot_contact"),
        },
        "sockets": {k: {"bone": v["bone"], "rest_armature_m": v["rest_armature_m"]} for k, v in anims["sockets"].items()},
        "clips": clips,
        "state_map": sm,
        "gaits": gaits,
        "gait_down_k": GAIT_DOWN_K,
        "variants": variants,
        "rate_window": [RATE_MIN, RATE_MAX],
        "warp_window": [WARP_MIN, WARP_MAX],
        "caps_mps": defs.get("gait_speeds", {}).get("caps_mps", {}),
        "bodies": bodies,
        "roles": ROLE_BODIES,
        "prop_meshes": PROP_MESHES,
        "prop_defaults": prop_defaults,
        "knocked_down": anims["sequences"]["knocked_down"],
        "fidget": anims["fidget_pool"],
        "integration_notes": anims.get("integration", {}),
    }
    for r, bl in ROLE_BODIES.items():
        for b in bl:
            if b not in bodies:
                problems.append("role %s -> missing body %s" % (r, b))
    for bid, bl in BODY_PROPS.items():
        for p in bl:
            if p["prop"] not in PROP_MESHES:
                problems.append("body %s prop %s has no mesh entry" % (bid, p["prop"]))

    for p in problems:
        print("PROBLEM:", p)
    if check_only:
        print("checked: %d clips, %d bodies, %d problems" % (len(clips), len(bodies), len(problems)))
        return 1 if problems else 0
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print("wrote %s (%.0f KB): %d clips, %d bodies, %d problems" % (OUT, os.path.getsize(OUT) / 1024, len(clips), len(bodies), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
