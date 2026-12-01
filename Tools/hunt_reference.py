#!/usr/bin/env python3
"""Tools/hunt_reference.py - the Python reference for the hunt's perception (IMPL_M2 §8.1).

    python3 Tools/hunt_reference.py            write Data/Hunt/perception_cases.json + perception_expected.json, print the table
    python3 Tools/hunt_reference.py --check    recompute from the committed cases, compare with the committed expected (1e-9);
                                               exit 1 on any mismatch (and if the case list here drifted from the file)
    python3 Tools/hunt_reference.py --table    print the table only (writes nothing)

This is an INDEPENDENT port of Source/DragonFlight/Public/Core/DragonPerception.h, written from the
header's comments alone (the header is normative; the C++ in Private/Core/DragonPerception.cpp is a
second port of the same text). Tests/Core/test_perception.cpp, -HuntSelfTest and the UE automation
test check that the C++ agrees with perception_expected.json to 1e-4 on all 40 cases. If the two ports
disagree, the header comment is what decides; fix the comment first if it is ambiguous, then both ports.

Python 3 standard library only. All maths in double (Python float); degrees in the JSON, radians inside.

Each case is also checked for robustness before it is written: the dragon and the eye are nudged by
1e-6 m along each axis, and no output may move by more than 1e-5. A case sitting on a threshold (a LOS
sample grazing its tolerance, the 12-degree dazzle cone, the range edge to the millimetre) would let
two correct ports disagree by a whole branch, so such a case is rejected here, not in the C++ tests.
"""

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_PATH = os.path.join(ROOT, 'Data', 'Hunt', 'perception_cases.json')
EXPECTED_PATH = os.path.join(ROOT, 'Data', 'Hunt', 'perception_expected.json')

PI = math.pi

# --- constants (DragonPerception.h; web hunters.js names in the header) ---------------------------
SIGHT_GROUND = 340.0
SIGHT_AIR = 420.0
FOV_CLEAR = 0.85
FOV_EDGE = 1.22
KEEN_CLEAR_ADD = 0.25
KEEN_EDGE_ADD = 0.30
LOOK_UP = 0.5
LOOK_UP_END = 1.2
NOTICE = 0.3
FORGET = 0.13
FORGET_ALERT_K = 0.6
SEES_THRESHOLD = 0.12
AWARE_MAX = 1.6
MOON = 0.04
SEEN_K = 1.7
HEARD_K = 0.5
HEARD_NIGHT_K = 0.8
NOISE_WING_BASE = 90.0
NOISE_WING_LABOUR = 300.0
CLIMB_NOISE_VZ = 4.0
HEARD_NO_LOS_K = 0.6
SUN_DAZZLE_DEG = 12.0
SUN_DAZZLE_K = 0.3
FIRE_DAZZLE_K = 0.4
BG_EXTEND_M = 2000.0
BG_STEP_M = 50.0

NOISE_BURST = 300.0
NOISE_TURBO = 900.0
NOISE_TROT = 7.0
NOISE_RUN = 34.0
NOISE_SPLASH = 150.0
NOISE_SPARK_SHOT = 1500.0
NOISE_SPARK_IMPACT = 2500.0
NOISE_HUFF = 1800.0

GROUND_KINDS = ['snow', 'sand', 'grass', 'rock', 'forest', 'sea', 'glitter']   # GroundKindName order
GROUND_LUM_BASE = {'snow': 0.8, 'sand': 0.45, 'grass': 0.25, 'rock': 0.18, 'forest': 0.08, 'sea': 0.10, 'glitter': 0.35}

# DragonHuntCore.h TuningFor table: ReachMul, Rate, Stagger, MaxInFlight, BindMul, MercyS, AimMul, PursuitMul
TUNING = {
    'gentle': dict(ReachMul=0.75, Rate=1.0, Stagger=0.9, MaxInFlight=1, BindMul=0.7, MercyS=3.0, AimMul=0.8, PursuitMul=0.9),
    'watchful': dict(ReachMul=1.0, Rate=1.35, Stagger=0.55, MaxInFlight=2, BindMul=1.0, MercyS=2.0, AimMul=1.0, PursuitMul=1.0),
    'relentless': dict(ReachMul=1.2, Rate=1.7, Stagger=0.4, MaxInFlight=3, BindMul=1.25, MercyS=1.2, AimMul=1.15, PursuitMul=1.1),
}


def tuning_for(diff, sight=1.0, aim=1.0, grip=1.0, pursuit=1.0):
    """TuningFor: Custom is Watchful scaled by the four sliders (HuntSight -> ReachMul, HuntAim -> AimMul,
    HuntGrip -> BindMul, HuntPursuit -> PursuitMul and Rate)."""
    if diff == 'custom':
        t = dict(TUNING['watchful'])
        t['ReachMul'] *= sight
        t['AimMul'] *= aim
        t['BindMul'] *= grip
        t['PursuitMul'] *= pursuit
        t['Rate'] *= pursuit
        return t
    return dict(TUNING[diff])


# --- small maths -----------------------------------------------------------------------------------

def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(x, a, b):
    t = clamp((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def wrap_angle(a):
    while a > PI:
        a -= 2.0 * PI
    while a <= -PI:
        a += 2.0 * PI
    return a


def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vlen(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def angle_between(a, b):
    """Angle between two directions (rad); safe for unnormalised input."""
    la, lb = vlen(a), vlen(b)
    if la < 1e-12 or lb < 1e-12:
        return PI
    return math.acos(clamp(vdot(a, b) / (la * lb), -1.0, 1.0))


def dir_of(elev_deg, az_rad):
    e = math.radians(elev_deg)
    return (math.cos(e) * math.cos(az_rad), math.cos(e) * math.sin(az_rad), math.sin(e))


# --- environment -----------------------------------------------------------------------------------

def night01(E):
    return smoothstep((6.0 - E['SunElevDeg']) / 14.0, 0.0, 1.0)


def daylight(E):
    n = night01(E)
    return (1.0 - n * (1.0 - MOON)) * (1.0 - 0.25 * E['Overcast'] * (1.0 - n))


def haze(E):
    return 0.45 if E['bFog'] else 1.0 - 0.15 * E['Overcast'] - 0.35 * E['Rain']


def is_dark(E):
    return night01(E) > 0.5


def noise_scale(E):
    return (1.0 - 0.4 * E['Rain']) * (0.6 if E['bStorm'] else 1.0)


def sky_lum(E, ray_elev, ray_yaw):
    if E['bLightning']:
        return 1.0
    day = lerp(0.85, 0.6, clamp(ray_elev / (PI / 2.0), 0.0, 1.0))
    day = lerp(day, 0.7, E['Overcast'])
    dusk = lerp(0.12, 0.3, (1.0 + math.cos(ray_yaw - E['SunAzRad'])) / 2.0)
    night = 0.02
    if E['bMoonUp']:
        ray = (math.cos(ray_elev) * math.cos(ray_yaw), math.cos(ray_elev) * math.sin(ray_yaw), math.sin(ray_elev))
        if angle_between(ray, dir_of(E['MoonElevDeg'], E['MoonAzRad'])) < math.radians(25.0):
            night = 0.08
    if E['bAurora']:
        night = max(night, 0.15)
    e = E['SunElevDeg']
    if e >= 10.0:
        return day
    if e >= -4.0:
        return lerp(dusk, day, smoothstep(e, -4.0, 10.0))
    if e >= -12.0:
        return lerp(night, dusk, smoothstep(e, -12.0, -4.0))
    return night


def ground_lum(E, kind):
    return GROUND_LUM_BASE[kind] * daylight(E)


# --- the dragon sample (ported for completeness; the cases carry explicit numbers) ----------------

def make_sample(D, E):
    """MakeSample: DragonState dict -> StealthSample dict."""
    air = not D['bGrounded'] and not D['bSwimming']
    if D['bSwimming']:
        size = 0.25
    elif D['bGrounded'] and D['bCrouched']:
        size = 0.35
    elif D['bGrounded']:
        size = 0.55
    elif D['bHover']:
        size = 0.9
    else:
        size = 1.3
    if air:
        motion = 0.85 + 0.15 * D['SpeedRatio']
    else:
        motion = 0.45 + 0.55 * clamp(D['WalkSpeed'] / D['RunSpeed'], 0.0, 1.0)
    n = 0.0
    if air:
        wings = NOISE_WING_BASE + 160.0 * D['WingAmp'] * (1.0 - D['Glide'])
        if D['bHover'] or D.get('VelM', (0.0, 0.0, 0.0))[2] > CLIMB_NOISE_VZ:
            wings = max(wings, NOISE_WING_LABOUR)
        n = max(n, wings)
        if D['bBurst']:
            n = max(n, NOISE_BURST)
        if D['bTurbo']:
            n = max(n, NOISE_TURBO)
    elif D['bGrounded'] and not D['bCrouched']:
        w = D['WalkSpeed']
        n = max(n, 0.0 if w < 3.0 else (NOISE_TROT if w < 8.0 else NOISE_RUN))
    if D['SinceSplashS'] < 1.0:
        n = max(n, NOISE_SPLASH)
    if D['SinceSparkShotS'] < 1.0:
        n = max(n, NOISE_SPARK_SHOT)
    if D['SinceHuffS'] < 1.0:
        n = max(n, NOISE_HUFF)
    p = D['PosM']
    return dict(PosM=(p[0], p[1], p[2] + (0.6 if D['bSwimming'] else 1.45)), bAir=air, Size=size, Motion=motion,
                NoiseR=noise_scale(E) * n, LightOn=D['LightOn'], PlasmaGlow=D['PlasmaGlow'], Wet=D['Wet'])


# --- the case terrain ----------------------------------------------------------------------------

class CaseTerrain:
    def __init__(self, base=0.0, slope_x=0.0, ridges=(), forest=(), kind='grass'):
        self.base = base
        self.slope_x = slope_x
        self.ridges = list(ridges)      # (x, h, w)
        self.forest = list(forest)      # (x0, x1, c)
        self.kind = kind

    def height_at(self, x, y):
        h = self.base + self.slope_x * x
        for (rx, rh, rw) in self.ridges:
            h += rh * max(0.0, 1.0 - abs(x - rx) / rw)
        return h

    def forest_at(self, x, y):
        c = 0.0
        for (x0, x1, bc) in self.forest:
            if x0 <= x <= x1:
                c = max(c, bc)
        return c

    def ground_at(self, x, y):
        return self.kind


# --- LOS + background ------------------------------------------------------------------------------

def march_los(T, E, frm, to, background=True):
    """MarchLos, the header's pseudo-code line for line. Returns dict(Trans, bBgSky, BgKind, BgLum)."""
    res = dict(Trans=0.0, bBgSky=True, BgKind='grass', BgLum=0.0)
    delta = vsub(to, frm)
    d = vlen(delta)
    steps = int(clamp(math.ceil(d / 5.0), 6, 48))
    seg = d / steps
    trans = 1.0
    for i in range(1, steps):
        t = i / steps
        p = (frm[0] + delta[0] * t, frm[1] + delta[1] * t, frm[2] + delta[2] * t)
        g = T.height_at(p[0], p[1])
        if g > p[2] + (1.6 if d * (1.0 - t) < 4.0 else 0.4):
            return res                                  # blocked: trans 0
        c = T.forest_at(p[0], p[1])
        if c > 0.02:
            agl = p[2] - g
            top = 5.0 + 13.0 * c
            if agl < top:
                k = 0.06 if agl < 2.6 else 0.12
                trans *= math.exp(-c * k * seg)
                if trans < 0.02:
                    return res
    c = T.forest_at(to[0], to[1])
    if c > 0.02 and to[2] - T.height_at(to[0], to[1]) < 2.6:
        trans *= 1.0 - 0.5 * c
    res['Trans'] = trans
    if trans > 0.0 and background:
        dr = (delta[0] / d, delta[1] / d, delta[2] / d)
        hit = False
        for j in range(1, int(BG_EXTEND_M / BG_STEP_M) + 1):
            q = (to[0] + dr[0] * (BG_STEP_M * j), to[1] + dr[1] * (BG_STEP_M * j), to[2] + dr[2] * (BG_STEP_M * j))
            if T.height_at(q[0], q[1]) > q[2]:
                kind = T.ground_at(q[0], q[1])
                res['bBgSky'] = False
                res['BgKind'] = kind
                res['BgLum'] = ground_lum(E, kind)
                hit = True
                break
        if not hit:
            res['bBgSky'] = True
            res['BgLum'] = sky_lum(E, math.asin(clamp(dr[2], -1.0, 1.0)), math.atan2(dr[1], dr[0]))
    return res


def silhouette(bg_lum, light_on, plasma_glow):
    dlum = 0.05 * light_on + 0.6 * plasma_glow
    return clamp(abs(bg_lum - dlum) / max(bg_lum, 0.08), 0.05, 1.0)


# --- one observer's look -------------------------------------------------------------------------

def sight(O, S, L, E, Tn):
    r = dict(D=0.0, Reach=0.0, Range=0.0, Fov=0.0, Elev=0.0, Near=0.0, Dazzle=1.0, SunDazzle=1.0, Heard=0.0,
             Silhouette=0.0, Trans=L['Trans'], Seen=0.0, Vis=0.0)
    sp, ep = S['PosM'], O['EyeM']
    delta = vsub(sp, ep)
    d = vlen(delta)
    reach = (SIGHT_AIR if S['bAir'] else SIGHT_GROUND) * O['RoleSight'] * Tn['ReachMul']
    hear_k = HEARD_K + (HEARD_NIGHT_K - HEARD_K) * night01(E)
    heard = hear_k * (1.0 - d / S['NoiseR']) if (S['NoiseR'] > 0.0 and d < S['NoiseR']) else 0.0
    r['D'], r['Reach'], r['Heard'] = d, reach, heard
    seen = 0.0
    if not (d >= reach or O['Attention'] <= 0.0):
        rng = reach * (0.12 + 0.88 * S['LightOn']) * haze(E)
        flat = math.hypot(delta[0], delta[1])
        off = abs(wrap_angle(math.atan2(delta[1], delta[0]) - O['FacingYaw']))
        clear = FOV_CLEAR + (KEEN_CLEAR_ADD if O['bKeen'] else 0.0)
        edge = FOV_EDGE + (KEEN_EDGE_ADD if O['bKeen'] else 0.0)
        fov = 1.0 if off < clear else (0.35 * (1.0 - (off - clear) / (edge - clear)) if off < edge else 0.0)
        elev = math.atan2(delta[2], flat)
        if not O['bKeen'] and elev > LOOK_UP:
            fov *= 1.0 - (0.5 if S['bAir'] else 0.7) * smoothstep(elev, LOOK_UP, LOOK_UP_END)
        if d < 5.0:
            fov = max(fov, 0.5)
        dazzle = FIRE_DAZZLE_K if (is_dark(E) and S['LightOn'] < 0.3 and O['OwnLight'] > 0.55) else 1.0
        sun_dazzle = 1.0
        if E['SunElevDeg'] > 0.0 and angle_between(delta, dir_of(E['SunElevDeg'], E['SunAzRad'])) < math.radians(SUN_DAZZLE_DEG):
            sun_dazzle = SUN_DAZZLE_K
        r['Range'], r['Fov'], r['Elev'], r['Dazzle'], r['SunDazzle'] = rng, fov, elev, dazzle, sun_dazzle
        if L['Trans'] > 0.0 and d < rng and fov > 0.0:
            near = 1.0 if d < 10.0 else math.pow(max(0.0, 1.0 - (d - 10.0) / (rng - 10.0)), 1.0 if S['bAir'] else 1.4)
            sil = silhouette(L['BgLum'], S['LightOn'], S['PlasmaGlow'])
            seen = sil * fov * near * S['Size'] * S['Motion'] * L['Trans'] * dazzle * sun_dazzle
            r['Near'], r['Silhouette'] = near, sil
        if E['bLightning']:
            seen = max(seen, fov * S['Size'] * L['Trans'])
    r['Seen'] = seen
    r['Vis'] = (SEEN_K * seen + heard * (1.0 if L['Trans'] > 0.0 else HEARD_NO_LOS_K)) * O['Attention']
    return r


def step_awareness(aware, vis, dt, alert, Tn):
    sees = vis > SEES_THRESHOLD
    aware += (vis * Tn['Rate'] - (0.0 if sees else (FORGET * FORGET_ALERT_K if alert else FORGET))) * dt
    return clamp(aware, 0.0, AWARE_MAX), sees


def exposure(S, forest_at_dragon, agl):
    cover = 0.5 * forest_at_dragon if (forest_at_dragon > 0.02 and agl < 2.6) else 0.0
    return clamp(S['LightOn'] * min(1.0, S['Size'] / 0.55) * (0.5 + 0.5 * S['Motion']) * (1.0 - cover), 0.0, 1.0)


def exposure_band(x):
    return 'hidden' if x < 0.15 else ('shadowed' if x < 0.45 else ('seen' if x < 0.8 else 'lit'))


# --- cases: JSON <-> run ---------------------------------------------------------------------------

def parse_case(c):
    t, e, o, d = c['terrain'], c['env'], c['obs'], c['dragon']
    T = CaseTerrain(t.get('base', 0.0), t.get('slopeX', 0.0),
                    [(r['x'], r['h'], r['w']) for r in t.get('ridges', [])],
                    [(b['x0'], b['x1'], b['c']) for b in t.get('forest', [])], t.get('kind', 'grass'))
    if T.kind not in GROUND_KINDS:
        raise ValueError('%s: unknown ground kind %r' % (c['name'], T.kind))
    E = dict(SunElevDeg=e['sunElevDeg'], SunAzRad=math.radians(e['sunAzDeg']), Overcast=e['overcast'], Rain=e['rain'],
             bFog=e['fog'], bStorm=e['storm'], bMoonUp=e['moonUp'], MoonAzRad=math.radians(e['moonAzDeg']),
             MoonElevDeg=e['moonElevDeg'], bAurora=e['aurora'], bLightning=e['lightning'])
    O = dict(EyeM=tuple(o['eye']), FacingYaw=math.radians(o['facingDeg']), Attention=o['attention'], bKeen=o['keen'],
             RoleSight=o['roleSight'], OwnLight=o['ownLight'])
    S = dict(PosM=tuple(d['pos']), bAir=d['air'], Size=d['size'], Motion=d['motion'], NoiseR=d['noiseR'],
             LightOn=d['lightOn'], PlasmaGlow=d['plasmaGlow'], Wet=0.0)
    return T, E, O, S, d['agl'], d['forestAt'], c['difficulty']


def run_parsed(T, E, O, S, agl, forest_at, diff):
    Tn = tuning_for(diff)
    L = march_los(T, E, O['EyeM'], S['PosM'], True)
    r = sight(O, S, L, E, Tn)
    aware = 0.0
    for _ in range(10):
        aware, _sees = step_awareness(aware, r['Vis'], 0.1, False, Tn)
    return dict(trans=L['Trans'], bgSky=L['bBgSky'], bgLum=L['BgLum'], silhouette=r['Silhouette'], range=r['Range'],
                fov=r['Fov'], near=r['Near'], heard=r['Heard'], seen=r['Seen'], vis=r['Vis'], aware1s=aware,
                exposure=exposure(S, forest_at, agl)), r, L


def run_case(c):
    out, terms, los = run_parsed(*parse_case(c))
    return out, terms, los


NUM_FIELDS = ['trans', 'bgLum', 'silhouette', 'range', 'fov', 'near', 'heard', 'seen', 'vis', 'aware1s', 'exposure']


def robustness(c):
    """Largest change of any output when the dragon or the eye moves 1e-6 m along an axis."""
    base, _, _ = run_case(c)
    worst = 0.0
    for who in ('dragon', 'obs'):
        for ax in range(3):
            for s in (-1e-6, 1e-6):
                cc = json.loads(json.dumps(c))
                key = 'pos' if who == 'dragon' else 'eye'
                cc[who][key][ax] += s
                o, _, _ = run_case(cc)
                if o['bgSky'] != base['bgSky']:
                    return 1.0
                worst = max(worst, max(abs(o[k] - base[k]) for k in NUM_FIELDS))
    return worst


# --- the 40 cases ----------------------------------------------------------------------------------
#
# Coverage (IMPL_M2 §8.1): noon snow air/ground, noon grass, up-sun dazzle, dusk over a dark sea, dusk west
# vs east, night open, night by a brazier, observer in firelight, moon silhouette, aurora, lightning,
# overcast, rain, fog, a 0.6 forest band at 200 m, undergrowth, ridge block, the last-4-m grazing
# tolerance, keen vs calm FOV edge, behind, within 5 m behind, the elevation penalty (air, ground, keen),
# heard only, heard with LOS, crouched, swimming, hovering, burst, turbo, the tower watch, each
# difficulty, plasma glow at night, the range edge (in and out), and all four exposure bands.
#
# The frame: the observer stands at the origin (eye 1.65 m) facing +X (east) unless a case says
# otherwise; the dragon is placed along +X. Heights are metres on UE axes (Z up). Sun azimuth 180 =
# the sun in the west (-X), so a noon look east is not into the sun.

NOON = dict(sunElevDeg=40.0, sunAzDeg=180.0)
DUSK = dict(sunElevDeg=-1.0, sunAzDeg=180.0)
NIGHT = dict(sunElevDeg=-30.0, sunAzDeg=0.0)


def _env(**kw):
    e = dict(sunElevDeg=40.0, sunAzDeg=180.0, overcast=0.0, rain=0.0, fog=False, storm=False, moonUp=False,
             moonAzDeg=0.0, moonElevDeg=0.0, aurora=False, lightning=False)
    e.update(kw)
    return e


def _terrain(base=0.0, slopeX=0.0, ridges=(), forest=(), kind='grass'):
    return dict(base=base, slopeX=slopeX, ridges=[dict(x=x, h=h, w=w) for (x, h, w) in ridges],
                forest=[dict(x0=a, x1=b, c=cc) for (a, b, cc) in forest], kind=kind)


def _obs(eye=(0.0, 0.0, 1.65), facingDeg=0.0, attention=1.0, keen=False, roleSight=1.0, ownLight=1.0):
    return dict(eye=list(eye), facingDeg=facingDeg, attention=attention, keen=keen, roleSight=roleSight, ownLight=ownLight)


def _air(pos, lightOn=1.0, size=1.3, motion=0.9, noiseR=120.0, plasmaGlow=0.0, agl=None, forestAt=0.0, ground=0.0):
    return dict(pos=list(pos), air=True, size=size, motion=motion, noiseR=noiseR, lightOn=lightOn, plasmaGlow=plasmaGlow,
                agl=(pos[2] - ground) if agl is None else agl, forestAt=forestAt)


def _gnd(pos, lightOn=1.0, size=0.55, motion=0.45, noiseR=0.0, plasmaGlow=0.0, agl=1.45, forestAt=0.0):
    return dict(pos=list(pos), air=False, size=size, motion=motion, noiseR=noiseR, lightOn=lightOn, plasmaGlow=plasmaGlow,
                agl=agl, forestAt=forestAt)


def _case(name, dragon, terrain=None, env=None, obs=None, difficulty='watchful'):
    return dict(name=name, terrain=terrain or _terrain(), env=env or _env(), obs=obs or _obs(), dragon=dragon,
                difficulty=difficulty)


def build_cases():
    C = []
    walk = 0.45 + 0.55 * (5.0 / 15.0)           # Motion at a 5 m/s walk (RunSpeed 15)
    run = 1.0
    # Day light and backgrounds.
    C.append(_case('snow_noon_air_below',      # watch on a high snow ridge looks DOWN on him: black on snow
                   _air((300.0, 0.0, 40.0), noiseR=136.0), _terrain(ridges=[(0.0, 80.0, 60.0)], kind='snow'),
                   _env(**NOON), _obs(eye=(0.0, 0.0, 81.65))))
    C.append(_case('snow_noon_ground_150m', _gnd((150.0, 0.3, 1.45), motion=walk, noiseR=7.0), _terrain(kind='snow'), _env(**NOON)))
    C.append(_case('grass_noon_ground_150m', _gnd((150.0, 0.3, 1.45), motion=walk, noiseR=7.0), _terrain(kind='grass'), _env(**NOON)))
    C.append(_case('upsun_dazzle_air',         # the sun low in the east, he flies in front of it
                   _air((300.0, 0.0, 80.0)), _terrain(), _env(sunElevDeg=15.0, sunAzDeg=0.0)))
    C.append(_case('dusk_sea_low',             # low over a dark sea, seen from a cliff path
                   _air((150.0, 0.0, 4.0), lightOn=0.4, ground=-6.0), _terrain(base=-6.0, kind='sea'), _env(**DUSK),
                   _obs(eye=(0.0, 0.0, 20.0))))
    C.append(_case('dusk_west_toward_sun',     # against the afterglow
                   _air((-150.0, 0.0, 30.0), lightOn=0.5), _terrain(), _env(**DUSK), _obs(facingDeg=180.0)))
    C.append(_case('dusk_east_away_from_sun',  # against the darkening east
                   _air((150.0, 0.0, 30.0), lightOn=0.5), _terrain(), _env(**DUSK)))
    # Night.
    C.append(_case('night_open_air', _air((45.0, 0.0, 20.0), lightOn=0.04), _terrain(), _env(**NIGHT)))
    C.append(_case('night_brazier_lit_ground', # he walks through a brazier's light
                   _gnd((60.0, 0.0, 1.45), lightOn=0.8, motion=walk, noiseR=7.0), _terrain(), _env(**NIGHT)))
    C.append(_case('night_observer_firelight', # the man stands at his fire: blind to the dark beyond
                   _gnd((50.0, 0.0, 1.45), lightOn=0.1, motion=walk, noiseR=7.0), _terrain(), _env(**NIGHT),
                   _obs(ownLight=0.8)))
    C.append(_case('night_moon_silhouette',    # across the moon (20 deg up in the east)
                   _air((50.0, 0.0, 19.85), lightOn=0.04), _terrain(),
                   _env(sunElevDeg=-30.0, sunAzDeg=0.0, moonUp=True, moonAzDeg=0.0, moonElevDeg=20.0)))
    C.append(_case('night_aurora', _air((50.0, 0.0, 20.0), lightOn=0.04), _terrain(), _env(sunElevDeg=-30.0, aurora=True)))
    C.append(_case('night_lightning',          # a flash: seen for the 0.3 s it lasts
                   _air((300.0, 0.0, 60.0), lightOn=0.04), _terrain(), _env(sunElevDeg=-30.0, storm=True, rain=0.8, overcast=1.0,
                                                                           lightning=True)))
    # Weather.
    C.append(_case('overcast_air', _air((250.0, 0.0, 50.0), lightOn=0.85), _terrain(), _env(overcast=1.0)))
    C.append(_case('rain_air', _air((180.0, 0.0, 40.0), lightOn=0.8, noiseR=120.0 * 0.68), _terrain(), _env(overcast=0.8, rain=0.8)))
    C.append(_case('fog_ground_120m', _gnd((120.0, 0.2, 1.45), lightOn=0.9, motion=walk, noiseR=7.0), _terrain(), _env(overcast=0.5, fog=True)))
    # Cover and terrain.
    C.append(_case('forest_band_06_200m',      # a strip of birch scrub between them
                   _gnd((200.0, 0.4, 1.45), motion=walk, noiseR=7.0), _terrain(forest=[(80.0, 140.0, 0.6)]), _env(**NOON)))
    C.append(_case('undergrowth_grounded',     # he stands in the trees (also the exposure eye's cover)
                   _gnd((100.0, 0.4, 1.45), motion=0.45, forestAt=0.5), _terrain(forest=[(93.0, 112.0, 0.5)]), _env(**NOON)))
    C.append(_case('ridge_block', _gnd((200.0, 0.0, 1.45), motion=walk, noiseR=7.0), _terrain(ridges=[(100.0, 10.0, 20.0)]), _env(**NOON)))
    C.append(_case('grazing_last4m_clear',     # a 1 m hump 3.3 m in front of his chest: inside the last 4 m (1.6 m tolerance)
                   _gnd((20.0, 0.0, 1.45)), _terrain(ridges=[(20.0 * 5.0 / 6.0, 2.5, 1.5)]), _env(**NOON)))
    C.append(_case('grazing_mid_blocked',      # the same hump halfway (0.4 m tolerance): blocked
                   _gnd((20.0, 0.0, 1.45)), _terrain(ridges=[(10.0, 2.5, 1.5)]), _env(**NOON)))
    # Field of view and elevation.
    fx, fy = 120.0 * math.cos(1.0), 120.0 * math.sin(1.0)     # 1.0 rad off his facing
    C.append(_case('fov_edge_calm', _gnd((fx, fy, 1.45), motion=walk), _terrain(), _env(**NOON)))
    C.append(_case('fov_edge_keen', _gnd((fx, fy, 1.45), motion=walk), _terrain(), _env(**NOON), _obs(keen=True)))
    C.append(_case('behind_fov0', _gnd((-50.0, 0.5, 1.45), motion=walk), _terrain(), _env(**NOON)))
    C.append(_case('behind_within_5m',         # "he hears it breathe"
                   _gnd((-4.0, 0.3, 1.45), motion=0.45), _terrain(), _env(**NOON)))
    ez = 60.0 * math.tan(0.9) + 1.65
    C.append(_case('elev_air_calm', _air((60.0, 0.0, ez)), _terrain(), _env(**NOON)))
    C.append(_case('elev_air_keen', _air((60.0, 0.0, ez)), _terrain(), _env(**NOON), _obs(keen=True)))
    gz = 40.0 * math.tan(0.9) + 1.65
    C.append(_case('elev_ground_calm',         # on a crag above him, standing (rock slope rising east)
                   _gnd((40.0, 0.0, gz), motion=0.45, agl=1.45), _terrain(slopeX=(gz - 1.45) / 40.0, kind='rock'), _env(**NOON)))
    # Hearing.
    C.append(_case('heard_only_no_los',        # a burst behind a ridge: heard, not seen (x0.6)
                   _air((200.0, 0.0, 6.0), noiseR=300.0), _terrain(ridges=[(100.0, 12.0, 20.0)]), _env(**NOON)))
    C.append(_case('heard_with_los_burst',     # a burst behind his back in the open: heard (x1)
                   _air((-200.0, 0.0, 30.0), noiseR=300.0), _terrain(), _env(**NOON)))
    C.append(_case('turbo_noise_far',          # wind roar beyond sight
                   _air((-600.0, 0.0, 80.0), noiseR=900.0), _terrain(), _env(**NOON)))
    # The dragon's postures.
    C.append(_case('crouched_ground', _gnd((80.0, 0.3, 1.45), size=0.35, motion=0.45), _terrain(), _env(**NOON)))
    C.append(_case('swimming',                 # head only, in a calm sea, seen from the beach
                   _gnd((120.0, 0.0, 0.3), size=0.25, motion=0.45 + 0.55 * 0.2, agl=4.3), _terrain(base=-4.0, kind='sea'),
                   _env(**NOON), _obs(eye=(0.0, 0.0, 3.0))))
    C.append(_case('hovering', _air((100.0, 0.0, 20.0), size=0.9, motion=0.85, noiseR=136.0), _terrain(), _env(**NOON)))
    # Roles and difficulty.
    C.append(_case('tower_watch_rolesight',    # 1.2 x 420 = 504 m reach from a raised post
                   _air((470.0, 0.0, 70.0)), _terrain(), _env(**NOON), _obs(eye=(0.0, 0.0, 12.0), roleSight=1.2)))
    C.append(_case('difficulty_gentle', _air((300.0, 0.0, 50.0)), _terrain(), _env(**NOON), difficulty='gentle'))
    C.append(_case('difficulty_relentless', _air((380.0, 0.0, 50.0)), _terrain(), _env(**NOON), difficulty='relentless'))
    C.append(_case('plasma_glow_night',        # the mouth glow after a shot gives him away
                   _air((50.0, 0.0, 15.0), lightOn=0.05, plasmaGlow=1.0, noiseR=1500.0), _terrain(), _env(**NIGHT)))
    # The range edge: reach 420 x (0.12 + 0.88 x 0.5) x 1 = 235.2 m.
    C.append(_case('range_edge_in', _air((233.8, 0.0, 21.65), lightOn=0.5), _terrain(), _env(**NOON)))
    C.append(_case('range_edge_out', _air((235.0, 0.0, 21.65), lightOn=0.5), _terrain(), _env(**NOON)))
    return C


# --- write / check / table -----------------------------------------------------------------------

def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(obj, f, indent=1, sort_keys=False)
        f.write('\n')


def compute_expected(cases):
    rows = []
    for c in cases:
        out, _, _ = run_case(c)
        row = {'name': c['name']}
        row.update(out)
        rows.append(row)
    return {'version': 1, 'cases': rows}


def fmt_row(c, row):
    return ('%-26s trans=%.4f bg=%-6s %.4f sil=%.4f range=%7.2f fov=%.3f near=%.4f heard=%.4f seen=%.4f vis=%.4f '
            'aware1s=%.4f exp=%.3f %s' % (c['name'], row['trans'], 'sky' if row['bgSky'] else c['terrain']['kind'], row['bgLum'],
                                          row['silhouette'], row['range'], row['fov'], row['near'], row['heard'], row['seen'],
                                          row['vis'], row['aware1s'], row['exposure'], exposure_band(row['exposure'])))


def print_table(cases, expected):
    for c, row in zip(cases, expected['cases']):
        print(fmt_row(c, row))
    bands = sorted(set(exposure_band(r['exposure']) for r in expected['cases']))
    print('hunt_reference: %d cases, exposure bands covered: %s' % (len(cases), ', '.join(bands)))


def check_cases_sane(cases):
    errs = []
    names = [c['name'] for c in cases]
    if len(cases) != 40:
        errs.append('expected 40 cases, have %d' % len(cases))
    if len(set(names)) != len(names):
        errs.append('duplicate case names')
    for c in cases:
        w = robustness(c)
        if w > 1e-5:
            errs.append('%s sits on a threshold (a 1e-6 m nudge moves an output by %.3g)' % (c['name'], w))
        d = vlen(vsub(c['dragon']['pos'], c['obs']['eye']))
        if abs(d / 5.0 - round(d / 5.0)) < 1e-9:
            errs.append('%s: distance is an exact multiple of 5 m (step count could round either way)' % c['name'])
    return errs


def main(argv):
    check = '--check' in argv
    table_only = '--table' in argv
    if check:
        if not (os.path.exists(CASES_PATH) and os.path.exists(EXPECTED_PATH)):
            print('hunt_reference --check: missing %s or %s (run python3 Tools/hunt_reference.py)' % (CASES_PATH, EXPECTED_PATH))
            return 1
        with open(CASES_PATH) as f:
            cases = json.load(f)['cases']
        with open(EXPECTED_PATH) as f:
            committed = json.load(f)
        fails = 0
        ours = json.loads(json.dumps(build_cases()))
        if ours != cases:
            print('hunt_reference --check: Data/Hunt/perception_cases.json differs from the cases in this script (re-run without --check)')
            fails += 1
        rows = {r['name']: r for r in committed.get('cases', [])}
        if len(rows) != len(cases):
            print('hunt_reference --check: expected has %d rows, cases has %d' % (len(rows), len(cases)))
            fails += 1
        for c in cases:
            out, _, _ = run_case(c)
            want = rows.get(c['name'])
            if want is None:
                print('MISSING %s' % c['name'])
                fails += 1
                continue
            bad = [k for k in NUM_FIELDS if abs(out[k] - want[k]) > 1e-9]
            if out['bgSky'] != want['bgSky']:
                bad.append('bgSky')
            if bad:
                fails += 1
                print('DIFF %s: %s' % (c['name'], ', '.join('%s got %r want %r' % (k, out[k], want[k]) for k in bad)))
        print('hunt_reference --check: %s (%d cases)' % ('PASS' if fails == 0 else 'FAIL %d' % fails, len(cases)))
        return 0 if fails == 0 else 1
    cases = json.loads(json.dumps(build_cases()))   # exactly what the file will hold
    errs = check_cases_sane(cases)
    for e in errs:
        print('hunt_reference: ' + e)
    if errs:
        return 1
    expected = compute_expected(cases)
    print_table(cases, expected)
    if not table_only:
        dump({'version': 1, 'cases': cases}, CASES_PATH)
        dump(expected, EXPECTED_PATH)
        print('wrote %s, %s' % (os.path.relpath(CASES_PATH, ROOT), os.path.relpath(EXPECTED_PATH, ROOT)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
