"""
The Tíund's people, as rigid kit parts (IMPL_M2 §3.3, §9; STORY_BIBLE §6.3): fishermen turned
catchers - rope and hide, not soldiers. No horned helms, no full-face masks, no studs, no weapons.

Every part is modelled in its JOINT's local frame (DragonPersonAnim.h: a 1.78 m man facing +X):
  part              origin (joint)        joint at rest (feet = 0)
  p_torso(_mail)    Chest                 (0, 0, 1.30)   jerkin/coat from the knee to the collar
  p_role_sash       Chest                 the dyed role element: a WIDE sash, right shoulder to left hip
  p_tab             Chest                 the lag's wool tab on the left shoulder's hood patch
  p_back_drogues    Chest                 two sealskin drogue floats slung on the back
  p_head            Head                  (0, 0, 1.62)   head, neck, beard
  iron_cap          Head                  soot-blackened rounded cap with a flared mail curtain (open face)
  sealskin_hood     Head                  hood + capelet, the stitched falcon-hood crest and topknot
  smoke_mask        Head                  wet felt bag over the LOWER face with a horn breathing-spout
  p_arm             Shoulder L/R          (0, -/+0.22, 1.45), hanging -Z, the hand ends 0.62 m down
  p_leg             Hip L/R               (0, -/+0.10, 0.92), hanging -Z, the sole at -0.92
Props are modelled at their grip in the HAND frame (the arm's frame at -0.62): with the arm hanging, +Z
points up the arm, so a carried pole stands upright from the fist.

Arms and legs are symmetric about their own XZ plane, so one mesh serves both sides.
ROLE_KITS mirrors what FDragonPersonKits::ForRole should build (P5); build_kit uses it for the
readability sheet and the role previews.
"""
import math

from mathutils import Vector, Matrix

import hunt_geom as G
from hunt_geom import V, MB, trs

# DragonPersonAnim.h joints (rest)
JOINTS = {
    'Root': (0.0, 0.0, 0.0), 'Pelvis': (0.0, 0.0, 0.95), 'Chest': (0.0, 0.0, 1.30), 'Head': (0.0, 0.0, 1.62),
    'ShoulderL': (0.0, -0.22, 1.45), 'ShoulderR': (0.0, 0.22, 1.45), 'HipL': (0.0, -0.10, 0.92),
    'HipR': (0.0, 0.10, 0.92),
}
ARM_LEN = 0.62
UPPER_LEN = 0.30          # shoulder -> elbow (the rigid body's ElbowL/R joint); the forearm + mitt is the rest

# The torso's side half-width by height (Chest-local z), shared by the jerkin, the sash and the drogues
# so straps sit on the body. Depth = width x DEPTH.
DEPTH = 0.66
COAT = [(0.222, -0.76), (0.212, -0.62), (0.192, -0.42), (0.188, -0.30), (0.200, -0.12), (0.208, 0.02),
        (0.210, 0.10), (0.200, 0.160), (0.130, 0.205), (0.066, 0.228), (0.060, 0.275)]
JERKIN = [(0.236, -0.56), (0.214, -0.44), (0.203, -0.36), (0.206, -0.22), (0.218, -0.06), (0.223, 0.08),
          (0.214, 0.158), (0.140, 0.210), (0.082, 0.232)]


def width_at(prof, z):
    for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0) if z1 != z0 else 0.0
            return r0 + (r1 - r0) * t
    return prof[0][0] if z < prof[0][1] else prof[-1][0]


def body_loop(z_of, prof, out=0.0, n=24):
    """A closed loop round the torso: z_of(theta) gives the height at each angle (theta 0 = front, +X)."""
    pts = []
    for k in range(n):
        th = 2 * math.pi * k / n
        z = z_of(th)
        r = width_at(prof, z) + out
        pts.append(V((math.cos(th) * r * DEPTH, math.sin(th) * r, z)))
    return pts


def _belt(mb, z, prof, mat, out=0.012, r=0.022):
    pts = body_loop(lambda th: z, prof, out, 16)
    G.tube(mb, pts, r, mat, sides=4, ry=r * 1.5, closed=True, caps=False)


def _sinkers(mb, z, prof, rng, count=6):
    """Soapstone loom-weights (net-sinkers) hung from the belt round the hips (the belt bandolier)."""
    for k in range(count):
        th = math.radians(-70 + 140 * k / (count - 1)) + math.pi     # round the back and sides
        th = th if k % 2 == 0 else th + 0.08
        r = width_at(prof, z) + 0.03
        c = V((math.cos(th) * r * DEPTH, math.sin(th) * r, z - 0.07 - rng.random() * 0.02))
        M = Matrix.Translation(c) @ Matrix.Rotation(th, 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'Y')
        G.lathe(mb, [(0.0, -0.016), (0.034, -0.012), (0.036, 0.012), (0.0, 0.016)], G.STONE, sides=6, M=M)
        G.tube(mb, [c + V((0, 0, 0.03)), c + V((0, 0, 0.075))], 0.005, G.ROPE, sides=3, caps=False)


def _line_coil(mb, at, rng, loops=2, R=0.09, mat=G.LEATHER):
    """A coil of walrus-hide line hung at the hip."""
    pts = []
    n = 14 * loops
    for i in range(n + 1):
        a = 2 * math.pi * loops * i / n
        pts.append(V(at) + V((0.01 * i / n, math.cos(a) * R * 0.35, math.sin(a) * R)) + V((0.0, 0.012 * (i / n), 0.0)))
    G.tube(mb, pts, 0.011, mat, sides=4, caps=False)


def torso(rng, mail=False):
    """Walrus-hide jerkin (boiled, laced in panels) over a quilted wadmal coat; the lag-leader's has a
    mail shirt instead of the jerkin. Belt with soapstone net-sinkers, a coil of hide line at the hip."""
    mb = MB()
    G.lathe(mb, COAT, G.WADMAL, sides=14, rx=DEPTH, cap_bot=True, cap_top=True)
    if mail:
        shirt = [(0.234, -0.60), (0.212, -0.44), (0.200, -0.34), (0.206, -0.20), (0.218, -0.05), (0.222, 0.08),
                 (0.214, 0.158), (0.140, 0.208), (0.080, 0.226)]
        G.lathe(mb, shirt, G.MAIL, sides=14, rx=DEPTH, cap_bot=False, cap_top=False,
                deform=lambda p, th, j: p + (V((0, 0, 0.012 * math.sin(th * 7))) if j == 0 else V((0, 0, 0))))
        # short mail sleeves: a flap over each shoulder
        for side in (-1, 1):
            M = trs((0.0, side * 0.215, 0.13), (side * 0.25, 0, 0))
            G.lathe(mb, [(0.085, -0.10), (0.078, 0.0), (0.05, 0.04)], G.MAIL, sides=8, M=M, cap_bot=False, cap_top=False)
    else:
        G.lathe(mb, JERKIN, G.HIDE, sides=14, rx=DEPTH, cap_bot=False, cap_top=False,
                deform=lambda p, th, j: p * (1.0 + 0.025 * abs(math.sin(th * 4))) if j < 8 else p)  # boiled panels
        # front lacing: a zigzag cord down the jerkin's front seam
        pts = []
        for k in range(11):
            z = 0.12 - 0.05 * k
            y = 0.025 if k % 2 else -0.025
            x = width_at(JERKIN, z) * DEPTH + 0.008
            pts.append(V((x, y, z)))
        G.tube(mb, pts, 0.006, G.ROPE, sides=3, caps=False)
    _belt(mb, -0.36, JERKIN, G.LEATHER)
    _sinkers(mb, -0.36, JERKIN, rng)
    _line_coil(mb, (0.0, -0.27, -0.46), rng)
    return mb


def role_sash(rng):
    """The one dyed role element (C3): a wide wool sash from the right shoulder to the left hip, knotted
    there with two hanging tails. White: the game tints it (netters ochre, horn-men woad)."""
    mb = MB()
    k = 1.25
    zc = -0.13

    def z_of(th):
        # the sash plane: high on the right (+Y) shoulder, low on the left hip
        return zc + k * math.sin(th) * 0.21

    pts = body_loop(z_of, JERKIN, out=0.016, n=28)
    up = V((0.0, -k, 1.0)).normalized()
    # A hand-width band (playtest round 2: the 25 cm sash made every netter an ochre blob; the identifier at
    # 200 m is the shape - hood crest, pole, floats - and the dye is a detail you see close).
    G.sweep(mb, pts, G.prof_rect(0.012, 0.09), G.ROLE, up=up, closed=True)
    # knot and tails on the left hip
    knot = V((0.05, -0.205, -0.40))
    G.ellipsoid(mb, knot, (0.035, 0.026, 0.032), G.ROLE, nu=6, nv=4)
    for dy, dz, ln in ((0.0, 0.0, 0.20), (0.03, 0.01, 0.15)):
        p0 = knot + V((0.02, -0.01 + dy * 0.2, -0.02))
        G.beam(mb, p0, p0 + V((0.03, -0.012, -ln)), 0.045, 0.010, G.ROLE, up=V((0, 1, 0)))
    return mb


def tab(rng):
    """The lag's wool tab sewn to the falcon-hood patch on the left shoulder (Rauðlag red by tint)."""
    mb = MB()
    th = math.radians(-58)
    z = 0.10
    r = width_at(JERKIN, z) + 0.004
    c = V((math.cos(th) * r * DEPTH, math.sin(th) * r, z))
    M = Matrix.Translation(c) @ Matrix.Rotation(th, 4, 'Z')
    G.box(mb, (0.0, 0.0, 0.0), (0.012, 0.10, 0.11), G.HIDE, M=M)              # the patch (hood stamp)
    G.box(mb, (0.010, 0.0, -0.035), (0.012, 0.075, 0.12), G.TAB, M=M)       # the tab, hanging below it
    return mb


def back_drogues(rng):
    """Two sealskin drogue floats (inflated, tied at the neck) slung on the back on a rope sling."""
    mb = MB()
    for (c, tilt, L, R) in (((-0.28, 0.07, -0.02), 0.42, 0.66, 0.135), ((-0.33, -0.09, -0.10), -0.34, 0.60, 0.125)):
        M = trs(c, (tilt, 0.12, 0.0))
        seed = rng.random() * 50
        G.ellipsoid(mb, (0, 0, 0), (R * 1.0, R * 1.1, L / 2), G.BLADDER, nu=10, nv=7, M=M,
                    deform=lambda p, s=seed: G.lump(p, s, 0.09, 1.6) * (1.0 - 0.18 * max(0.0, p.z) ** 3))
        # the tied neck and its line
        neck = M @ V((0, 0, L / 2 - 0.01))
        G.lathe(mb, [(0.035, -0.02), (0.04, 0.0), (0.03, 0.03)], G.ROPE, sides=6, M=M @ trs((0, 0, L / 2 - 0.01)))
        tip = M @ V((0, 0, L / 2 + 0.10))
        G.tube(mb, [neck, tip, tip + V((0.02, 0.0, -0.08))], 0.008, G.ROPE, sides=3, caps=False)
    # the sling: rope from the floats over the left shoulder to the right hip, round the front
    pts = body_loop(lambda th: -0.15 - 0.95 * math.sin(th) * 0.21 + 0.06 * math.cos(th), JERKIN, out=0.02, n=18)
    G.tube(mb, pts, 0.012, G.ROPE, sides=4, closed=True, caps=False)
    return mb


def head(rng):
    """Head, neck and a short beard (a weathered fisherman; mostly hidden under the cap's curtain)."""
    mb = MB()
    G.tube(mb, [V((0.0, 0, -0.12)), V((0.005, 0, 0.0))], 0.052, G.SKIN, sides=8, r1=0.048)
    G.ellipsoid(mb, (0.0, 0.0, 0.045), (0.102, 0.083, 0.118), G.SKIN, nu=12, nv=8,
                deform=lambda p: 1.0 + 0.06 * max(0.0, p.x) * (1 - abs(p.z)))
    G.box(mb, (0.108, 0.0, 0.035), (0.03, 0.026, 0.05), G.SKIN)                       # nose
    G.ellipsoid(mb, (0.062, 0.0, -0.035), (0.058, 0.074, 0.058), G.HAIR, nu=8, nv=5)  # beard
    # hair on the scalp (cropped, tied at the nape): a cap off shows a man's hair, not a bald pink dome
    G.ellipsoid(mb, (-0.012, 0.0, 0.065), (0.104, 0.087, 0.104), G.HAIR, nu=10, nv=6,
                deform=lambda p: 1.0 if p.x < 0.35 or p.z > 0.55 else 0.6)
    G.ellipsoid(mb, (-0.105, 0.0, -0.01), (0.03, 0.035, 0.045), G.HAIR, nu=6, nv=4)
    G.ellipsoid(mb, (0.075, 0.0, 0.0), (0.03, 0.05, 0.012), G.HAIR, nu=6, nv=3)       # moustache
    for side in (-1, 1):
        G.ellipsoid(mb, (-0.005, side * 0.085, 0.04), (0.018, 0.012, 0.03), G.SKIN, nu=5, nv=3)
    return mb


def iron_cap(rng):
    """A rounded soot-blackened iron cap (spangenhelm bands) with a FLARED mail curtain at the neck,
    open at the face. No horns, no visor, no face plate."""
    mb = MB()
    dome = [(0.120, 0.070), (0.119, 0.100), (0.108, 0.142), (0.084, 0.177), (0.048, 0.198), (0.0, 0.207)]
    G.lathe(mb, dome, G.IRON, sides=14, rx=1.04, cap_bot=False)
    brow = [V((math.cos(a) * 0.125 * 1.04, math.sin(a) * 0.125, 0.074)) for a in [2 * math.pi * k / 14 for k in range(14)]]
    G.tube(mb, brow, 0.010, G.IRON, sides=4, closed=True, caps=False)     # the brow band
    for k in range(4):                                     # the spangen: four bands to the crown
        a = math.pi / 4 + k * math.pi / 2
        pts = []
        for (r, z) in dome:
            pts.append(V((math.cos(a) * (r + 0.004) * 1.04, math.sin(a) * (r + 0.004), z + 0.002)))
        G.tube(mb, pts, 0.007, G.IRON, sides=3, caps=False)
    G.ellipsoid(mb, (0.0, 0.0, 0.207), (0.016, 0.016, 0.014), G.IRON, nu=6, nv=3)    # crown boss (rounded, not a spike)
    # the mail curtain: round the sides and back, flared ~10 % past life so it reads from the air
    curtain = [(0.124, 0.075), (0.132, 0.030), (0.160, -0.030), (0.205, -0.080)]
    G.lathe(mb, curtain, G.MAIL, sides=12, a0=math.radians(52), a1=math.radians(308),
            deform=lambda p, th, j: p + V((0, 0, 0.010 * math.sin(th * 9))) if j == len(curtain) - 1 else p)
    return mb


def sealskin_hood(rng):
    """Sealskin hood with a capelet over the shoulders; the stitched falcon-hood crest runs from brow to
    nape with a braided topknot (the Tíund's sign is a falcon's hood). Open face."""
    mb = MB()
    crown = [(0.128, 0.085), (0.124, 0.135), (0.100, 0.182), (0.056, 0.214), (0.0, 0.224)]
    G.lathe(mb, crown, G.SEAL, sides=14, rx=1.06, cap_bot=False)
    face = [(0.122, -0.075), (0.126, 0.0), (0.128, 0.085)]
    G.lathe(mb, face, G.SEAL, sides=12, rx=1.06, a0=math.radians(42), a1=math.radians(318))
    cape = [(0.27, -0.27), (0.25, -0.22), (0.16, -0.14), (0.118, -0.085), (0.122, -0.075)]
    G.lathe(mb, cape, G.SEAL, sides=14, rx=0.78, cap_bot=False, cap_top=False,
            deform=lambda p, th, j: p + V((0, 0, 0.015 * math.sin(th * 5))) if j == 0 else p)
    # the crest: a raised stitched ridge from brow to nape (y = 0 meridian), rising to a POINTED falcon-hood
    # peak over the crown (playtest round 2: the hood had to change the silhouette, not just the texture)
    pts = []
    for k in range(9):
        a = math.radians(-15 + 200 * k / 8)                # from the brow over the crown to the nape
        r = 0.128 + 0.024
        pts.append(V((math.cos(a) * r * 1.06, 0.0, 0.10 + math.sin(a) * 0.12 * (1.0 if k < 9 else 1))))
    G.tube(mb, pts, 0.017, G.LEATHER, sides=5, caps=True, ry=0.012)
    # the peak: a leather cone leaning back like a falcon hood's plume, 13 cm proud of the crown
    G.lathe(mb, [(0.050, 0.0), (0.040, 0.04), (0.024, 0.09), (0.010, 0.125), (0.0, 0.145)], G.LEATHER, sides=8,
            M=trs((-0.02, 0.0, 0.205), (0.0, math.radians(-22), 0.0)))
    top = V((-0.07, 0.0, 0.345))
    for k in range(3):
        a = 2 * math.pi * k / 3
        G.tube(mb, [top, top + V((math.cos(a) * 0.035 - 0.03, math.sin(a) * 0.035, 0.04))], 0.005, G.ROPE,
               sides=3, caps=False)
    return mb


def smoke_mask(rng):
    """The smoke-men's wet felt mask: a thick grey felt bag over the LOWER face (nose, mouth, chin) with
    a horn breathing-spout, tied round the head. The eyes and brow stay bare: not a full-face mask."""
    mb = MB()
    G.ellipsoid(mb, (0.085, 0.0, -0.035), (0.078, 0.10, 0.072), G.FELT, nu=10, nv=6,
                deform=lambda p: 1.0 + 0.05 * p.x * p.x)
    # the ties: a cord round the back of the head
    pts = [V((math.cos(a) * 0.112, math.sin(a) * 0.098, -0.0 + 0.01 * math.cos(a))) for a in
           [math.radians(60 + 240 * k / 10) for k in range(11)]]
    G.tube(mb, pts, 0.008, G.ROPE, sides=3, caps=False)
    # the horn spout: out and down, flared mouth (exaggerated ~15 %)
    G.tube(mb, G.line((0.150, 0.0, -0.045), (0.300, 0.0, -0.120), 3, bend=lambda t: (0, 0, 0.02 * math.sin(math.pi * t))),
           0.024, G.HORN, sides=8, r1=0.040)
    G.lathe(mb, [(0.026, 0.0), (0.030, 0.02)], G.LEATHER, sides=8, M=trs((0.155, 0.0, -0.048), (0, math.radians(63), 0)))
    return mb


def arm(rng):
    """The UPPER arm, origin at the shoulder, hanging -Z to the elbow (0.30 m): a quilted wadmal sleeve and a
    hide shoulder cap. (Playtest round 2: one rigid piece read as a zombie's arm; the forearm is its own part
    on the elbow joint.)"""
    mb = MB()
    G.tube(mb, G.line((0, 0, 0.02), (0.0, 0, -0.31), 3), 0.066, G.WADMAL, sides=8, r1=0.058)
    G.ellipsoid(mb, (0.0, 0.0, -0.02), (0.070, 0.072, 0.062), G.HIDE, nu=8, nv=5)       # the jerkin's shoulder
    G.ellipsoid(mb, (0.0, 0.0, -0.30), (0.056, 0.056, 0.05), G.WADMAL, nu=8, nv=4)       # the elbow
    return mb


def forearm(rng):
    """The forearm, origin at the elbow, hanging -Z: the rope-guard sleeve - oiled walrus hide wound tight with
    cord - and a dark leather mitt for the fist (no pink hands: rope-work is done gloved)."""
    mb = MB()
    G.tube(mb, G.line((0, 0, 0.02), (0.0, 0, -0.245), 2), 0.058, G.HIDE, sides=8, r1=0.050)
    # Wound tight: many thin turns (seven fat ones read as bedsprings).
    G.helix(mb, -0.01, -0.235, 0.057, 15.0, 0.0042, G.ROPE, sides=4, per_turn=6, rfn=lambda t: 1.0 - 0.14 * t)
    G.ellipsoid(mb, (0.012, 0.0, -0.285), (0.046, 0.040, 0.056), G.LEATHER, nu=8, nv=5)      # the mitt
    G.ellipsoid(mb, (0.040, 0.016, -0.268), (0.016, 0.014, 0.026), G.LEATHER, nu=5, nv=3)    # its thumb
    return mb


def leg(rng):
    """One leg, origin at the hip, hanging -Z: wadmal breeks, a sealskin boot with a walrus-hide sole,
    cord wraps at the ankle. The sole is at z = -0.92 (the ground at rest)."""
    mb = MB()
    G.tube(mb, G.line((0, 0, 0.03), (0.0, 0, -0.48), 3), 0.083, G.BREEKS, sides=8, r1=0.062)
    G.tube(mb, G.line((0.0, 0, -0.45), (0.0, 0, -0.86), 2), 0.066, G.SEAL, sides=8, r1=0.056)
    G.lathe(mb, [(0.072, -0.50), (0.074, -0.46), (0.066, -0.44)], G.SEAL, sides=8)                    # turned cuff
    G.ellipsoid(mb, (0.055, 0.0, -0.872), (0.125, 0.054, 0.046), G.SEAL, nu=8, nv=5)
    G.box(mb, (0.055, 0.0, -0.912), (0.26, 0.10, 0.016), G.LEATHER)
    G.helix(mb, -0.80, -0.70, 0.060, 2.0, 0.006, G.ROPE, sides=3, per_turn=8)
    return mb


# --- props (grip at the origin, hand frame: +Z up the arm) ----------------------------------------

def fleyg_pole(rng):
    """The fleyg-net on its forked throwing pole (3.2 m): an ash pole, a wide fork at the top, the tarred
    net folded over the fork with soapstone sinkers dangling. The fork and the bundle are exaggerated
    ~10 % so the pole reads above a man at 200 m."""
    mb = MB()
    butt, fork = -0.80, 1.95
    G.tube(mb, G.line((0, 0, butt), (0, 0, fork), 4, bend=lambda t: (0.015 * math.sin(math.pi * t), 0, 0)), 0.034,
           G.OAK, sides=6, r1=0.028)
    tips = []
    for side in (-1, 1):
        a = V((0, 0, fork))
        b = V((0.0, side * 0.25, 2.46))
        G.tube(mb, G.line(a, b, 2, bend=lambda t, s=side: (0, -s * 0.03 * math.sin(math.pi * t), 0)), 0.026, G.OAK, sides=5,
               r1=0.018)
        tips.append(b)
    # the folded net: hung over the fork's crotch in vertical folds, widening to a hem of sinkers; the
    # tines stand clear above it (a drape, not a ball, so it never reads as a club)
    seed = rng.random() * 40
    drape = [(0.03, 1.50), (0.15, 1.56), (0.20, 1.72), (0.18, 1.95), (0.13, 2.15), (0.07, 2.28), (0.0, 2.32)]
    G.lathe(mb, drape, G.NET, sides=12, rx=0.55, M=trs((0.05, 0.0, 0.0)),
            deform=lambda p, th, j: V((p.x, p.y * (1.0 + 0.16 * math.sin(th * 7 + seed)), p.z)))
    for k in range(5):
        a = math.radians(-70 + 35 * k)
        c = V((0.05 + math.cos(a) * 0.09, math.sin(a) * 0.19, 1.49 - 0.04 * (k % 2)))
        G.tube(mb, [c + V((0, 0, 0.14)), c + V((0, 0, 0.025))], 0.004, G.ROPE, sides=3, caps=False)
        G.lathe(mb, [(0.0, -0.025), (0.03, -0.018), (0.032, 0.018), (0.0, 0.025)], G.STONE, sides=6,
                M=trs(c, (0, math.pi / 2, 0)))
    G.helix(mb, -0.10, 0.10, 0.028, 4.0, 0.005, G.ROPE, sides=3, per_turn=8)       # grip binding
    return mb


def throw_net(rng):
    """The folded throw-net: a heavy bundle of tarred hemp with lead sinkers round its skirt, carried by
    a rope loop at the grip."""
    mb = MB()
    seed = rng.random() * 40
    drape = [(0.0, -0.50), (0.15, -0.47), (0.19, -0.40), (0.15, -0.24), (0.08, -0.08), (0.03, 0.02)]
    G.lathe(mb, drape, G.NET, sides=12, rx=0.6, M=trs((0.05, 0.0, 0.0)),
            deform=lambda p, th, j: V((p.x * (1.0 + 0.18 * math.sin(th * 6 + seed)), p.y * (1.0 + 0.18 * math.sin(th * 6 + seed)),
                                       p.z + (0.02 * math.sin(th * 5 + seed) if j <= 1 else 0.0))))
    G.tube(mb, [V((0.0, -0.05, 0.02)), V((0.02, 0.0, 0.06)), V((0.0, 0.05, 0.02)), V((0.05, 0.06, -0.06)),
                V((0.06, -0.06, -0.06)), V((0.0, -0.05, 0.02))], 0.012, G.ROPE, sides=4, caps=False)
    for k in range(10):
        a = 2 * math.pi * k / 10
        c = V((0.05 + math.cos(a) * 0.11, math.sin(a) * 0.19, -0.45 - 0.02 * math.sin(3 * a)))
        G.lathe(mb, [(0.0, -0.022), (0.016, -0.012), (0.016, 0.012), (0.0, 0.022)], G.IRON, sides=5, M=trs(c))
    return mb


def horn(rng):
    """The cow-horn signal horn with carved stops, a bound mouthpiece and a carrying thong. Grip at the
    origin near the mouthpiece; the bell curves away down the hand's -Z."""
    mb = MB()
    pts = []
    n = 8
    for i in range(n + 1):
        t = i / n
        a = 0.9 * t
        pts.append(V((0.18 * (1 - math.cos(a)), 0.0, 0.05 - 0.40 * math.sin(a) / 0.9 * 0.95)))
    G.tube(mb, pts, 0.012, G.HORN, sides=8, r1=0.042, rfn=lambda t: 1.0 + 0.3 * t * t)
    for t in (0.25, 0.45, 0.65):                       # the carved stops
        k = int(t * n)
        p = pts[k]
        d = (pts[k + 1] - pts[k - 1]).normalized()
        r = (0.012 + 0.030 * t) * (1 + 0.3 * t * t) + 0.004
        M = Matrix.Translation(p) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        G.lathe(mb, [(r, -0.008), (r, 0.008)], G.LEATHER, sides=8, M=M)
    G.tube(mb, [V((0, 0, 0.05)), V((0, 0, 0.09))], 0.010, G.HORN, sides=6, r1=0.008)
    G.tube(mb, [pts[1] + V((0, 0.01, 0)), V((-0.06, 0.03, -0.12)), pts[6] + V((0.0, 0.03, 0.0))], 0.004, G.LEATHER,
           sides=3, caps=False)
    return mb


def torch(rng):
    """A hand torch: a pine shaft with a head of tarred rag bound with cord (the flame is the game's)."""
    mb = MB()
    G.tube(mb, G.line((0, 0, -0.18), (0, 0, 0.42), 2), 0.020, G.OAK, sides=6, r1=0.024)
    seed = rng.random() * 20
    G.ellipsoid(mb, (0.0, 0.0, 0.50), (0.048, 0.048, 0.10), G.NET, nu=8, nv=5, deform=lambda p: G.lump(p, seed, 0.12, 3.0))
    G.helix(mb, 0.43, 0.57, 0.050, 3.0, 0.005, G.ROPE, sides=3, per_turn=8)
    return mb


def cord(rng):
    """The lag-leader's knotted measuring cord: a coil in the fist with a knotted end hanging."""
    mb = MB()
    pts = []
    loops = 3
    n = 12 * loops
    for i in range(n + 1):
        a = 2 * math.pi * loops * i / n
        pts.append(V((0.02 + math.cos(a) * 0.07, 0.01 * i / n, -0.05 + math.sin(a) * 0.09)))
    G.tube(mb, pts, 0.006, G.ROPE, sides=4, caps=False)
    tail = G.line(pts[-1], pts[-1] + V((0.03, 0.0, -0.45)), 6, bend=lambda t: (0.03 * math.sin(math.pi * t), 0, 0))
    G.tube(mb, tail, 0.006, G.ROPE, sides=4, caps=False)
    for p in tail[1::1]:
        G.ellipsoid(mb, p, (0.012, 0.012, 0.012), G.ROPE, nu=5, nv=3)
    return mb


def drogue_float(rng):
    """One sealskin drogue float (an inflated seal-skin, tied at the neck), origin at the tie."""
    mb = MB()
    seed = rng.random() * 30
    G.ellipsoid(mb, (0.0, 0.0, -0.33), (0.13, 0.12, 0.31), G.SEAL, nu=10, nv=7,
                deform=lambda p: G.lump(p, seed, 0.09, 1.7) * (1.0 - 0.2 * max(0.0, p.z) ** 3))
    G.lathe(mb, [(0.035, -0.04), (0.04, -0.015), (0.03, 0.0)], G.ROPE, sides=6)
    G.tube(mb, [V((0, 0, 0)), V((0.0, 0.0, 0.08)), V((0.03, 0.0, 0.12))], 0.008, G.ROPE, sides=3, caps=False)
    G.lathe(mb, [(0.0, 0.0), (0.03, 0.0), (0.02, 0.04), (0.0, 0.04)], G.OAK, sides=6, M=trs((0, 0, 0.0)))   # the plug
    return mb


PARTS = {
    'p_torso': lambda rng: torso(rng, False),
    'p_torso_mail': lambda rng: torso(rng, True),
    'p_head': head,
    'p_arm': arm,
    'p_forearm': forearm,
    'p_leg': leg,
    'p_back_drogues': back_drogues,
    'p_tab': tab,
    'p_role_sash': role_sash,
    'iron_cap': iron_cap,
    'sealskin_hood': sealskin_hood,
    'smoke_mask': smoke_mask,
}
PROPS = {
    'prop_fleyg_pole': fleyg_pole,
    'prop_throw_net': throw_net,
    'prop_horn': horn,
    'prop_torch': torch,
    'prop_cord': cord,
    'drogue_float': drogue_float,
}
# Where each part's origin sits on the body (kit_stats "origin"; the P5 rigid body attaches it there).
ORIGINS = {
    'p_torso': 'Chest', 'p_torso_mail': 'Chest', 'p_role_sash': 'Chest', 'p_tab': 'Chest', 'p_back_drogues': 'Chest',
    'p_head': 'Head', 'iron_cap': 'Head', 'sealskin_hood': 'Head', 'smoke_mask': 'Head',
    'p_arm': 'Shoulder (upper arm, hangs -Z, elbow at -0.30)', 'p_forearm': 'Elbow (hangs -Z, fist at -0.32)',
    'p_leg': 'Hip (hangs -Z, sole at -0.92)',
    'prop_fleyg_pole': 'grip (hand frame; pole +Z from -0.8 to the fork at +2.4)', 'prop_throw_net': 'grip (bundle below)',
    'prop_horn': 'grip by the mouthpiece (bell toward -Z)', 'prop_torch': 'grip (head +Z at 0.5)',
    'prop_cord': 'grip (coil in the fist, knotted end hanging)', 'drogue_float': 'the neck tie (float hangs -Z)',
}

# Role kits for the readability sheet: what FDragonPersonKits::ForRole should dress (P5 mirrors this).
# role colour = the sash tint (C3: netters ochre, horn-men woad); None = no sash (undyed crew).
OCHRE = (0.55, 0.36, 0.10)
WOAD = (0.10, 0.20, 0.50)
ROLE_KITS = {
    'lagleader': dict(torso='p_torso_mail', headgear='iron_cap', back=None, prop_r=None, prop_l='prop_cord', sash=None,
                      belt_mask=True),
    'netthrower': dict(torso='p_torso', headgear='iron_cap', back='p_back_drogues', prop_r='prop_fleyg_pole', prop_l=None,
                       sash=OCHRE),
    'thrownetter': dict(torso='p_torso', headgear='sealskin_hood', back='p_back_drogues', prop_r='prop_throw_net',
                        prop_l=None, sash=OCHRE),
    'hornman': dict(torso='p_torso', headgear='sealskin_hood', back=None, prop_r=None, prop_l='prop_horn', sash=WOAD),
    'watch': dict(torso='p_torso', headgear='iron_cap', back=None, prop_r=None, prop_l='prop_torch', sash=None),
    'crew': dict(torso='p_torso', headgear='sealskin_hood', back='p_back_drogues', prop_r=None, prop_l=None, sash=None),
    'smokeman': dict(torso='p_torso', headgear='sealskin_hood', mask='smoke_mask', back=None, prop_r=None, prop_l=None,
                     sash=(0.06, 0.06, 0.06)),
}


def assemble(kit, arm_out=0.07):
    """[(part name, 4x4 world matrix), ...] for a kit standing at rest at the origin (feet on z = 0)."""
    J = {k: V(v) for k, v in JOINTS.items()}
    out = [(kit['torso'], Matrix.Translation(J['Chest'])), ('p_head', Matrix.Translation(J['Head'])),
           (kit['headgear'], Matrix.Translation(J['Head'])), ('p_tab', Matrix.Translation(J['Chest']))]
    if kit.get('mask'):
        out.append((kit['mask'], Matrix.Translation(J['Head'])))
    if kit.get('back'):
        out.append((kit['back'], Matrix.Translation(J['Chest'])))
    if kit.get('sash'):
        out.append(('p_role_sash', Matrix.Translation(J['Chest'])))
    if kit.get('belt_mask'):     # M2: the lag-leader carries his smoke-mask at the belt
        out.append(('smoke_mask', trs((0.10, -0.20, 0.86), (0.0, math.radians(-80), math.radians(-30)))))
    for side, sh, hp in ((-1, 'ShoulderL', 'HipL'), (1, 'ShoulderR', 'HipR')):
        Ma = Matrix.Translation(J[sh]) @ Matrix.Rotation(side * arm_out, 4, 'X')     # hands a little out from the hips
        out.append(('p_arm', Ma))
        Mf = Ma @ Matrix.Translation(V((0, 0, -UPPER_LEN))) @ Matrix.Rotation(-0.18, 4, 'Y')   # a relaxed bend
        out.append(('p_forearm', Mf))
        Ma = Mf @ Matrix.Translation(V((0, 0, UPPER_LEN)))   # the prop at the fist: elbow + 0.32
        out.append(('p_leg', Matrix.Translation(J[hp]) @ Matrix.Rotation(side * 0.03, 4, 'X')))
        prop = kit.get('prop_r' if side > 0 else 'prop_l')
        if prop:
            out.append((prop, Ma @ Matrix.Translation(V((0, 0, -ARM_LEN)))))
    return out
