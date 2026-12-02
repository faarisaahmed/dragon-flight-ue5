"""
The skeletal people's locomotion and sequencing rules, in plain Python: a line-for-line mirror of
DragonPeopleLogic (Staging/People/Source/DragonFlight/Private/DragonPeopleLibrary.cpp) so the rules can
be run and judged on the real clips before the C++ is compiled (Tools/People/ue_runtime_sim.py renders
them; Tools/People/test_people_logic.py checks the numbers). Keep the two in step.

Units: metres, seconds, m/s. A "step phase" S counts foot plants: even integers are left plants, odd
integers right plants, so every locomotion clip, whatever its cycle count, is read at the same S.
"""
import math


def clamp(x, a, b):
    return a if x < a else b if x > b else x


# ---------------------------------------------------------------- step phase <-> clip time
def cycle_len(clip):
    return len(clip["cycle"])


def steps_per_s(clip):
    return cycle_len(clip) / clip["seconds"]


def phase_to_time(clip, S):
    """Clip time for step phase S: piecewise linear between the clip's plants (UE sync markers)."""
    cyc = clip["cycle"]
    n = len(cyc)
    T = clip["seconds"]
    s = S % n
    i = int(math.floor(s))
    f = s - i
    t0 = cyc[i][0]
    t1 = cyc[i + 1][0] if i + 1 < n else cyc[0][0] + T
    t = t0 + (t1 - t0) * f
    return t % T


def time_to_phase(clip, t):
    """Inverse of phase_to_time over one cycle (for entering a gait from a clip time)."""
    cyc = clip["cycle"]
    n = len(cyc)
    T = clip["seconds"]
    t = t % T
    for i in range(n):
        t0 = cyc[i][0]
        t1 = cyc[i + 1][0] if i + 1 < n else cyc[0][0] + T
        tt = t if t >= t0 else t + T
        if t0 <= tt < t1:
            return i + (tt - t0) / max(1e-6, t1 - t0)
    return 0.0


def contact(clip, side, t):
    """1 when the foot is planted at clip time t (anims.json contacts, seconds)."""
    for a, b in clip["contacts"][side]:
        if a - 1e-4 <= t <= b + 1e-4:
            return 1.0
    return 0.0


# ---------------------------------------------------------------- gaits
def gait_list(lib, body):
    return lib["gaits"][lib["bodies"][body]["set"]]


def gait_points(lib, body, gi):
    """The clips of gait gi for a body. The role walk (role_sets) takes the walk gait: where it has
    siblings from the same capture actor at every point (walk_b -> walk_slow_b, walk_fast_b) the set
    blends; a walk of its own (walk_c and its mirror walk_m are another actor, walk_pole carries a prop,
    walk_old a stick) is the gait's only point. Faster gaits take the role's suffix variant (jog_b) when
    one exists."""
    B = lib["bodies"][body]
    g = gait_list(lib, body)[gi]
    pts = [p["clip"] for p in g["points"]]
    role_walk = B["role_set"].get("walk")
    clips = lib["clips"]
    if not role_walk or role_walk not in clips:
        return pts
    if g["name"] == "walk":
        if role_walk in pts:
            return pts
        variant_of = next((k for k, v in lib["variants"].items() if role_walk in v), None)
        if clips[role_walk]["props"] or variant_of is None or variant_of not in pts:
            return [role_walk]
        suffix = role_walk[len(variant_of):] if role_walk.startswith(variant_of) else ""
        out = []
        for p in pts:
            q = role_walk if p == variant_of else (p + suffix if suffix else p)
            if q not in clips or clips[q]["actor"] != clips[role_walk]["actor"]:
                return [role_walk]
            out.append(q)
        return out
    suffix = next((x for x in ("_b", "_m") if role_walk.endswith(x)), "")
    return [p + suffix if suffix and (p + suffix) in clips else p for p in pts]


def clip_speed(lib, body, clip):
    """A clip's ground speed on this body: measured (measure_steps.py), else speed x leg ratio."""
    B = lib["bodies"][body]
    v = (B.get("clip_speed_mps") or {}).get(clip)
    return v if v else lib["clips"][clip]["speed_mps"] * B["root_motion_scale"]


def pick_gait(lib, body, V, gi):
    """Gait index for speed V with hysteresis: up at a gait's up_mps (on the reference body; scaled by
    this body's walk speed ratio), down below GAIT_DOWN_K of the threshold beneath."""
    gl = gait_list(lib, body)
    k = clip_speed(lib, body, gl[0]["points"][0]["clip"]) / max(1e-6, lib["clips"][gl[0]["points"][0]["clip"]]["speed_mps"])
    while gi + 1 < len(gl) and gl[gi].get("up_mps") and V > gl[gi]["up_mps"] * k:
        gi += 1
    while gi > 0 and V < gl[gi - 1]["up_mps"] * k * lib["gait_down_k"]:
        gi -= 1
    return gi


def blend_for_speed(lib, body, gi, V):
    """[(clip, weight)], play rate, stride warp for speed V within gait gi (stride matching: the blend's
    measured speed on this body, times the rate, times the warp, is V)."""
    rmin, rmax = lib["rate_window"]
    wmin, wmax = lib["warp_window"]
    pts = gait_points(lib, body, gi)
    sp = [clip_speed(lib, body, p) for p in pts]
    if V <= sp[0]:
        w = [(pts[0], 1.0)]
        nat = sp[0]
    elif V >= sp[-1]:
        w = [(pts[-1], 1.0)]
        nat = sp[-1]
    else:
        i = max(k for k in range(len(sp)) if sp[k] <= V)
        a = (V - sp[i]) / max(1e-6, sp[i + 1] - sp[i])
        w = [(pts[i], 1.0 - a), (pts[i + 1], a)]
        nat = V
    rate = clamp(V / max(1e-6, nat), rmin, rmax)
    warp = clamp(V / max(1e-6, nat * rate), wmin, wmax)
    return w, rate, warp


def step_rate(lib, weights, rate):
    """The blend's mean cadence (steps per second) times the play rate (for reporting; the phase itself
    advances by advance_phase)."""
    return rate * sum(wt * steps_per_s(lib["clips"][c]) for c, wt in weights)


def advance_phase(lib, weights, rate, S, dt):
    """UE sync-group rule: the heaviest clip leads and plays at its own timing (its time advances by
    dt * rate); the step phase is read back from the leader's markers and every other clip follows it.
    (Advancing the phase uniformly instead would warp each clip's local speed wherever its steps are
    unequal: the jog's are 0.27-0.40 s, and the stance foot slid 40 cm/s.)"""
    leader = max(weights, key=lambda cw: cw[1])[0]
    c = lib["clips"][leader]
    n = cycle_len(c)
    t = phase_to_time(c, S) + dt * rate
    s_new = time_to_phase(c, t)
    d = (s_new - (S % n)) % n
    if d > n * 0.5:      # a backwards step cannot happen with rate > 0: treat as wrap noise
        d = 0.0
    return S + d


# ---------------------------------------------------------------- the knock-down sequence
def knock_schedule(lib, knock_total, getup_s, seed, sprawl=False):
    """[(clip, t_start, t_end, clip_t0, rate)] on the knock clock (0 = he went down) ending exactly when
    the gameplay get-up ends (knock_total + getup_s): the holds stretch, the propped beat is skipped on
    short knocks, a sprawl (4-8 s) is fall, then a faster get-up from part-way in."""
    clips = lib["clips"]
    seq = lib["knocked_down"]["segments"]
    end = knock_total + getup_s
    fall = clips["fall_back"]["seconds"]
    gu = clips["get_up"]["seconds"]
    if sprawl:
        avail = max(0.5, end - fall)
        rate = clamp(gu / avail, 1.0, 1.6)
        t0 = max(0.0, gu - avail * rate)
        return [("fall_back", 0.0, fall, 0.0, 1.0), ("get_up", fall, end, t0, rate)]
    rng = _Rng(seed)
    want = {}
    for s in seq:
        if "seconds" in s:
            want.setdefault(s["clip"], []).append(rng.uniform(*s["seconds"]))
    stir, sink = clips["lie_stir"]["seconds"], clips["lie_sink"]["seconds"]
    full_fixed = fall + stir + sink + gu
    propped = want["lie_propped"][0]
    breathe = want["lie_breathe"]                       # [hold A, hold B]
    room_full = end - full_fixed - propped
    skip = knock_total < 52.0 or room_full < 2.0 * 4.0  # a short knock: no propped beat
    room = (end - fall - gu) if skip else room_full
    k = room / max(1e-6, sum(breathe))
    holds = [max(1.0, b * k) for b in breathe]
    out, t = [], 0.0

    def put(c, d):
        nonlocal t
        out.append((c, t, t + d, 0.0, 1.0))
        t += d
    put("fall_back", fall)
    if skip:
        put("lie_breathe", holds[0] + holds[1])     # back-to-back holds of one loop are one (as the C++)
    else:
        put("lie_breathe", holds[0])
        put("lie_stir", stir)
        put("lie_propped", propped)
        put("lie_sink", sink)
        put("lie_breathe", holds[1])
    put("get_up", gu)
    # land exactly on the gameplay end (the holds absorb rounding)
    drift = end - t
    if abs(drift) > 1e-6:
        out = [(c, a, b + (drift if c == "lie_breathe" and i == len(out) - 2 else 0.0), t0, r) for i, (c, a, b, t0, r) in enumerate(out)]
        c, a, b, t0, r = out[-1]
        out[-1] = (c, a + drift, b + drift, t0, r)
    return out


class _Rng:
    """xorshift32, the same as DragonPeopleLogic::FRng (deterministic per person)."""

    def __init__(self, seed):
        self.s = (seed ^ 0x9E3779B9) & 0xFFFFFFFF or 1

    def u(self):
        x = self.s
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.s = x & 0xFFFFFFFF
        return (self.s & 0xFFFFFF) / float(0x1000000)

    def uniform(self, a, b):
        return a + (b - a) * self.u()
