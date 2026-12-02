"""
Plays the staged UE locomotion rules (people_logic.py, the mirror of DragonPeopleLogic) on the real bodies
and clips in Blender, the way UE 5.8 will (crit_render's retarget model), with the actor moved by the
record at its own speed and the clips' root motion stripped (root-motion-free movement), and measures
what the foot-lock IK still has to hide:

    python3 Tools/People/run_blender.py Tools/People/ue_runtime_sim.py -- --scenario group --out Staging/People/sim

Scenarios:
  group     five Tiund men side by side at 0.6 / 1.25 / 1.45 / 1.7 / 3.2 m/s (walk_slow .. jog blends)
  ramp      one man 0 -> 4.5 -> 0 m/s over 12 s (gait switches with the phase-aligned crossfade)
  naive     the same five, but every one plays 'walk' at rate 1 whatever his speed (what a clip-per-state
            player does: the reference for how much sliding the stride matching removes)

Writes <out>/<scenario>_vN_###.png and <out>/<scenario>_metrics.json (per person: stance-foot slide
cm/s median / p90 / max, cadence). Metrics need no render: pass --no_render 1 for numbers only.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import people_logic as L  # noqa: E402

# crit_render's retarget-faithful posing (it runs main() at import: take its definitions only)
_src = open(os.path.join(HERE, "crit_render.py")).read()
_src = _src[: _src.rstrip().rfind("\nmain()")]
CR = {"__file__": os.path.join(HERE, "crit_render.py"), "__name__": "crit_render_lib"}
exec(compile(_src, "crit_render.py", "exec"), CR)

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LIB = json.load(open(os.path.join(ROOT, "Data", "People", "people_runtime.json")))


def argv():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {a[i].lstrip("-"): a[i + 1] for i in range(0, len(a) - 1, 2)}


def stripped(clip_name, t):
    """Bone locals at clip time t with a linear loop's root travel removed (UE: root motion off, the
    Root bone held at its in-place pose; the record moves the actor)."""
    c = CR["clip_samples"](clip_name)
    locs = CR["clip_local"](c, t % LIB["clips"][clip_name]["seconds"] if LIB["clips"][clip_name]["loop"] else t)
    r = locs["Root"].copy()
    if LIB["clips"][clip_name]["root"] == "linear":
        loc, rot, _ = r.decompose()
        r = Matrix.LocRotScale(Vector((0.0, 0.0, loc.z)), rot, None)
    locs["Root"] = r
    return locs, c


def blend(poses):
    """Weighted blend of bone-local dicts [(locs, w)]: sequential normalised lerp (UE BlendPosesTogether
    accumulates weighted rotations and normalises; for two-three poses this matches to < 0.5 deg)."""
    poses = [(p, w) for p, w in poses if w > 1e-4]
    acc, wsum = None, 0.0
    for p, w in poses:
        if acc is None:
            acc, wsum = dict(p), w
            continue
        wsum += w
        a = w / wsum
        acc = {k: CR["mlerp"](acc[k], p[k], a) for k in acc}
    return acc


class Walker:
    def __init__(self, body, x, speed_fn, naive=False, phase0=0.0):
        self.body, self.x, self.speed_fn, self.naive = body, x, speed_fn, naive
        self.y = 0.0
        self.S = phase0
        self.gait = 0
        self.prev = None          # (gait, weights) fading out
        self.fade = 1.0
        self.b = None
        self.log = []

    def weights(self, V):
        if self.naive:
            return [("walk", 1.0)], 1.0, 1.0
        return L.blend_for_speed(LIB, self.body, self.gait, max(V, 0.05))

    def step(self, t, dt):
        V = self.speed_fn(t)
        if not self.naive:
            g = L.pick_gait(LIB, self.body, V, self.gait)
            if g != self.gait:
                self.prev = (self.gait, self.weights(V)[0])
                self.gait = g
                self.fade = 0.0
        w, rate, warp = self.weights(V)
        self.S = L.advance_phase(LIB, w, rate, self.S, dt)
        self.fade = min(1.0, self.fade + dt / 0.3)
        self.y -= V * dt          # the record walks -Y (the figure's forward in Blender)
        layers = []
        for cn, wt in w:
            c = LIB["clips"][cn]
            tc = L.phase_to_time(c, self.S)
            layers.append((cn, wt * (self.fade if self.prev else 1.0), tc))
        if self.prev and self.fade < 1.0:
            for cn, wt in self.prev[1]:
                c = LIB["clips"][cn]
                layers.append((cn, wt * (1.0 - self.fade), L.phase_to_time(c, self.S)))
        else:
            self.prev = None
        return V, rate, warp, layers

    def pose(self, layers):
        poses = []
        for cn, wt, tc in layers:
            locs, c = stripped(cn, tc)
            poses.append((locs, wt))
        locs = blend(poses)
        CR["pose_body"](self.b, locs, None, "ue", CR["place_matrix"](self.x, self.y, 0.0))

    def contact(self, layers, side):
        tot = sum(w for _, w, _ in layers) or 1.0
        return sum(w * L.contact(LIB["clips"][cn], side, tc) for cn, w, tc in layers) / tot


SCEN = {
    "group": [("tiund_watch", -2.4, lambda t: 0.6), ("tiund_thrownetter", -1.2, lambda t: 1.25),
              ("tiund_hornman", 0.0, lambda t: 1.45), ("tiund_netthrower", 1.2, lambda t: 1.7),
              ("tiund_smokeman", 2.4, lambda t: 3.2)],
    "naive": [("tiund_watch", -2.4, lambda t: 0.6), ("tiund_thrownetter", -1.2, lambda t: 1.25),
              ("tiund_hornman", 0.0, lambda t: 1.45), ("tiund_netthrower", 1.2, lambda t: 1.7),
              ("tiund_smokeman", 2.4, lambda t: 3.2)],
    "ramp": [("tiund_netthrower", 0.0, lambda t: 0.3 + min(4.2, 4.2 * t / 6.0) if t < 6.0 else max(0.3, 4.5 - 4.2 * (t - 6.0) / 6.0))],
}


def main():
    a = argv()
    sc = a.get("scenario", "group")
    out = os.path.join(ROOT, a.get("out", "Staging/People/sim"))
    os.makedirs(out, exist_ok=True)
    no_render = a.get("no_render", "0") == "1"
    dur = float(a.get("seconds", 12.0 if sc == "ramp" else 4.0))
    fps = 30
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam = CR["setup_world"]("day", (int(a.get("w", 640)), int(a.get("h", 400))), a.get("engine", "EEVEE"))
    walkers = []
    if a.get("people"):      # --people body:speed,body:speed (side by side, 1.2 m apart)
        ps = [x.split(":") for x in a["people"].split(",")]
        SCEN[sc] = [(b, 1.2 * (i - (len(ps) - 1) / 2.0), (lambda v: (lambda t: v))(float(v))) for i, (b, v) in enumerate(ps)]
    for i, (body, x, fn) in enumerate(SCEN[sc]):
        w = Walker(body, x, fn, naive=(sc == "naive"), phase0=0.37 * i)
        w.b = CR["load_body"](body, 0)
        walkers.append(w)
    render_every = int(a.get("every", 3))
    prev = {}
    n = int(dur * fps)
    for fi in range(n):
        t = fi / fps
        frame_layers = []
        for w in walkers:
            V, rate, warp, layers = w.step(t, 1.0 / fps)
            w.pose(layers)
            frame_layers.append((V, rate, warp, layers))
        bpy.context.view_layer.update()
        for w, (V, rate, warp, layers) in zip(walkers, frame_layers):
            rec = {"t": t, "V": V, "rate": rate, "warp": warp, "gait": w.gait,
                   "layers": [(c, round(x, 3), round(tc, 3)) for c, x, tc in layers]}
            for side in ("l", "r"):
                foot = CR["bone_world"](w.b, "foot_" + side)
                ball = CR["bone_world"](w.b, "ball_" + side)
                toe = CR["bone_world"](w.b, "ball_" + side, True)
                rec["c" + side] = w.contact(layers, side)
                rec["foot_" + side] = list(foot)
                rec["ball_" + side] = list(ball)
                rec["toe_" + side] = list(toe)
            w.log.append(rec)
        if not no_render and fi % render_every == 0 and t >= float(a.get("t0", 0.5)):
            # side view following the group centre (the record moves -Y), 9 m off at hip height
            cy = sum(w.y for w in walkers) / len(walkers)
            cx = sum(w.x for w in walkers) / len(walkers)
            CR["aim"](cam, (cx + 9.0 + 2.0 * len(walkers) / 5.0, cy - 1.0, 1.1), (cx, cy - 1.0, 0.85), hfov_deg=float(a.get("hfov", 48)))
            CR["render"](os.path.join(out, "%s_v0_%03d.png" % (sc, fi)))
    # metrics: stance slide, the planted part of the foot (heel bone or ball, whichever is stiller)
    # "stance": every frame pair inside a contact span (includes heel strike and toe-off, where the clip
    # itself rolls the foot); "mid": the middle half of each span, foot flat (the usual foot-skate metric,
    # and what the foot-lock IK pins). Frames before t0 (the first gait fade) are skipped.
    res = {}
    t_skip = float(a.get("skip", 0.4))
    for w in walkers:
        sl, mid = [], []
        for side in ("l", "r"):
            spans, cur = [], []
            for i, r in enumerate(w.log):
                if r["c" + side] >= 0.99 and r["t"] >= t_skip:
                    cur.append(i)
                elif cur:
                    spans.append(cur)
                    cur = []
            if cur:
                spans.append(cur)
            for sp_ in spans:
                q0, q1 = len(sp_) // 4, len(sp_) - len(sp_) // 4
                for j in range(1, len(sp_)):
                    r0, r1 = w.log[sp_[j - 1]], w.log[sp_[j]]
                    v = min(((Vector(r1[k + side]) - Vector(r0[k + side])) * fps).xy.length * 100.0 for k in ("foot_", "ball_", "toe_"))
                    sl.append(v)
                    if q0 <= j < q1:
                        mid.append(v)

        def pct(v, p):
            v = sorted(v)
            return round(v[min(len(v) - 1, int(p * len(v)))], 1) if v else None
        res["%d:%s" % (len(res), w.body)] = {"speed": [round(w.log[0]["V"], 2), round(w.log[-1]["V"], 2)],
                       "stance_slide_cm_s": {"median": pct(sl, 0.5), "p90": pct(sl, 0.9), "n": len(sl)},
                       "midstance_slide_cm_s": {"median": pct(mid, 0.5), "p90": pct(mid, 0.9), "n": len(mid)},
                       "gaits": sorted({r["gait"] for r in w.log})}
    with open(os.path.join(out, "%s_metrics.json" % sc), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(out, "%s_log.json" % sc), "w") as f:
        json.dump({"%d:%s" % (i, w.body): w.log for i, w in enumerate(walkers)}, f)
    print("SIM DONE", sc, json.dumps(res))


main()
