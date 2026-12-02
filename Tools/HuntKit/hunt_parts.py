"""
The Tíund's camp furniture, the cage cart and the dragon's captivity hood (IMPL_M2 §3.3, §9;
STORY_BIBLE §6.4, §6.7; ROADMAP C12). Metres, Z up, front = local +X, origin at the ground centre
unless a recipe says otherwise (wheel: its hub; door: its bottom hinge; hood: his eyes).

Where Data/World/Hunt.json's placements imply an axis, the mesh follows the data:
  net_rack     long axis LOCAL X (5 m). Hunt.json turns it yaw 90 so it runs north-south, and its mend
               spots sit 4 m west of it facing east, at its broad face.
  leanto       open side faces +X; 4.5 m along Y, 3 m deep.
  cage_cart_*  the cart rolls along +X (the shafts and the drag-rope at +X); body, cage share the
               ground-centre origin; SOCKETS below give the wheel hubs, the door hinge, the captive.
"""
import math

from mathutils import Vector, Matrix

import hunt_geom as G
from hunt_geom import V, MB, trs
import hunt_people as P

# Cart sockets (cart-local metres) for ADragonCageCart (kit_stats.json "sockets" repeats them).
CART = dict(
    axle_x=-0.20, wheel_r=0.65, wheel_y=1.45,
    bed_x0=-2.30, bed_x1=1.90, bed_half_w=1.30, deck_z=0.95,
    cage_h=2.80, door_w=1.50, door_h=2.40,
)
CART_SOCKETS = {
    'wheel_l': [CART['axle_x'], -CART['wheel_y'], CART['wheel_r']],
    'wheel_r': [CART['axle_x'], CART['wheel_y'], CART['wheel_r']],
    'door_hinge': [CART['bed_x0'], -CART['door_w'] / 2, CART['deck_z'] + 0.04],
    'captive_feet': [-0.20, 0.0, CART['deck_z']],
    'rope_end': [2.45, 0.0, 0.05],
    'tip_box_half': [2.40, 1.50],
}


# --- net rack ----------------------------------------------------------------------------------------

def net_rack(rng):
    """A drying rack for the lag's throw-nets: three forked poles, two rails, tarred nets hanging over
    the top rail in folds, soapstone sinkers along their hems. 5 m long (local X) x 2.4 m tall."""
    mb = MB()
    L, H = 5.0, 2.4
    xs = (-2.4, 0.0, 2.4)
    for i, x in enumerate(xs):
        lean = (rng.random() - 0.5) * 0.08
        G.tube(mb, G.line((x, 0.0, -0.15), (x + lean, 0.0, H - 0.08), 3), 0.075, G.WOODTAR, sides=7, r1=0.06, rng=rng)
        for s in (-1, 1):                                   # the fork the top rail rests in
            G.tube(mb, G.line((x + lean, 0.0, H - 0.10), (x + lean, s * 0.13, H + 0.05), 1), 0.04, G.WOODTAR, sides=5, r1=0.03)
        G.ellipsoid(mb, (x, 0.0, 0.0), (0.22, 0.22, 0.10), G.STONE, nu=7, nv=3,
                    deform=lambda p, s=rng.random() * 9: G.lump(p, s, 0.25, 3.0))   # the stones round its foot
    G.tube(mb, G.line((-2.6, 0.0, H - 0.04), (2.6, 0.0, H - 0.04), 6, bend=lambda t: (0, 0, -0.04 * math.sin(math.pi * t))),
           0.055, G.OAK, sides=7, rng=rng)
    G.tube(mb, G.line((-2.55, 0.10, 1.30), (2.55, 0.10, 1.32), 6, bend=lambda t: (0, 0, -0.03 * math.sin(math.pi * t))),
           0.045, G.OAK, sides=6, rng=rng)
    # two nets over the top rail, one each half, hanging both faces in vertical folds
    for (x0, x1) in ((-2.35, -0.08), (0.08, 2.35)):
        drop = [1.70 + rng.random() * 0.25 for _ in range(3)]
        ph = rng.random() * 6
        for s in (-1, 1):
            nu, nv = 18, 7

            def Pt(i, j, s=s, x0=x0, x1=x1, drop=drop, ph=ph):
                u = i / nu
                t = j / nv
                x = x0 + (x1 - x0) * u
                d = drop[0] + (drop[1] - drop[0]) * u if u < 0.5 else drop[1] + (drop[2] - drop[1]) * (u - 0.5) * 2
                fold = 0.07 * math.sin(x * 2 * math.pi / 0.42 + ph) * (0.3 + t)
                y = s * (0.06 + 0.10 * t + fold) + (0.0 if s < 0 else 0.0)
                z = (H + 0.02) - d * t - 0.05 * math.sin(math.pi * u) * t
                return V((x, y, z))
            G.sheet(mb, nu, nv, Pt, G.NET, uvfn=lambda i, j, x0=x0, x1=x1, drop=drop: ((x1 - x0) * i / nu, drop[1] * j / nv),
                    flip=(s > 0))
            for k in range(5):                              # sinkers on the hem
                u = (k + 0.5) / 5
                p = Pt(int(u * nu), nv)
                G.lathe(mb, [(0.0, -0.03), (0.035, -0.02), (0.038, 0.02), (0.0, 0.03)], G.STONE, sides=6, M=trs(p - V((0, 0, 0.04))))
    # a folded net and a coil of line at the north end
    seed = rng.random() * 20
    G.ellipsoid(mb, (2.85, 0.45, 0.16), (0.45, 0.35, 0.18), G.NET, nu=10, nv=5, deform=lambda p: G.lump(p, seed, 0.15, 2.0))
    pts = []
    for i in range(40):
        a = 2 * math.pi * 3 * i / 39
        r = 0.22 - 0.03 * (i / 39)
        pts.append(V((-2.9 + math.cos(a) * r, -0.4 + math.sin(a) * r, 0.03 + 0.025 * (i / 39))))
    G.tube(mb, pts, 0.022, G.ROPE, sides=4, caps=False)
    return mb


# --- brazier -----------------------------------------------------------------------------------------

def brazier(rng):
    """An iron fire-basket on a 1.5 m tripod. The coals are their own slot (M_Hunt_Coals) so the game
    can drive the glow; the light itself is UDragonLightSubsystem's."""
    mb = MB()
    zb = 1.08
    rings = [(0.15, zb), (0.25, zb + 0.15), (0.31, zb + 0.30)]
    for r, z in rings:
        G.tube(mb, [V((math.cos(a) * r, math.sin(a) * r, z)) for a in [2 * math.pi * k / 16 for k in range(16)]], 0.012,
               G.IRON, sides=4, closed=True, caps=False)
    for k in range(8):                                      # the basket's straps
        a = 2 * math.pi * k / 8 + 0.2
        pts = [V((math.cos(a) * r, math.sin(a) * r, z)) for r, z in [(0.05, zb - 0.02)] + rings]
        pts.append(V((math.cos(a) * 0.35, math.sin(a) * 0.35, zb + 0.37)))
        G.tube(mb, pts, 0.011, G.IRON, sides=4, caps=False, ry=0.006)
    G.lathe(mb, [(0.0, zb - 0.04), (0.10, zb - 0.03), (0.14, zb)], G.IRON, sides=10)
    for k in range(3):                                      # the tripod
        a = 2 * math.pi * k / 3 + 0.5
        d = V((math.cos(a), math.sin(a), 0))
        foot = d * 0.66
        top = d * 0.33 + V((0, 0, 1.50))
        G.tube(mb, [foot + V((0, 0, 0.0)), d * 0.50 + V((0, 0, 0.55)), d * 0.31 + V((0, 0, zb + 0.30)), top], 0.017, G.IRON, sides=5)
        G.ellipsoid(mb, top + V((0, 0, 0.02)), (0.03, 0.03, 0.03), G.IRON, nu=5, nv=3)
        G.box(mb, foot + V((0, 0, 0.01)), (0.08, 0.08, 0.02), G.IRON)
    pts = [V((math.cos(2 * math.pi * k / 3 + 0.5) * 0.53, math.sin(2 * math.pi * k / 3 + 0.5) * 0.53, 0.45)) for k in range(3)]
    G.tube(mb, pts, 0.009, G.IRON, sides=4, closed=True, caps=False)
    seed = rng.random() * 10
    G.ellipsoid(mb, (0.0, 0.0, zb + 0.20), (0.25, 0.25, 0.10), G.COALS, nu=12, nv=5, deform=lambda p: G.lump(p, seed, 0.22, 4.0))
    for k in range(4):                                      # charred billets poking out
        a = 2 * math.pi * k / 4 + rng.random()
        c = V((math.cos(a) * 0.05, math.sin(a) * 0.05, zb + 0.30))
        G.tube(mb, [c, c + V((math.cos(a) * 0.32, math.sin(a) * 0.32, 0.12 + rng.random() * 0.1))], 0.035, G.WOODTAR, sides=5)
    return mb


# --- lean-to -----------------------------------------------------------------------------------------

def leanto(rng):
    """A turf-on-hide lean-to, 4.5 m wide x 3 m deep, 2.2 m high at its open front (+X): a ridge pole on
    two forked uprights, rafters to the ground behind, hides over them and turf on the hides, hide flaps
    on the sides, fleeces and bed-rolls inside."""
    mb = MB()
    W, D, H = 4.5, 3.0, 2.2
    xf, xb = 1.30, -1.60
    for s in (-1, 1):
        y = s * 1.95
        G.tube(mb, G.line((xf, y, -0.1), (xf, y, H + 0.05), 2), 0.07, G.WOODTAR, sides=6, r1=0.06, rng=rng)
        for f in (-1, 1):
            G.tube(mb, [V((xf, y, H - 0.05)), V((xf + f * 0.12, y, H + 0.18))], 0.035, G.WOODTAR, sides=4, r1=0.025)
    G.tube(mb, G.line((xf, -W / 2 - 0.15, H + 0.05), (xf, W / 2 + 0.15, H + 0.05), 4), 0.075, G.WOODTAR, sides=7, rng=rng)
    for k in range(6):
        y = -2.05 + 4.1 * k / 5
        G.tube(mb, [V((xf + 0.25, y, H + 0.22)), V((xb - 0.05, y, -0.05))], 0.05, G.WOODTAR, sides=5, r1=0.04, rng=rng)
    # hides over the rafters, turf over the hides (lumpy, thicker at the bottom where it is banked)
    nu, nv = 10, 8

    def roof(i, j, off=0.0, lumpy=0.0, seed=0.0):
        y = -W / 2 - 0.15 + (W + 0.3) * i / nu
        t = j / nv
        x = (xf + 0.32) + (xb - 0.25 - (xf + 0.32)) * t
        z = (H + 0.30) * (1 - t) - 0.05 * t
        n = V((-(H + 0.35), 0, (xf + 0.32) - (xb - 0.25))).normalized()     # outward: up and back
        sag = -0.06 * math.sin(math.pi * (i / nu * 5 % 1.0)) * (1 - abs(2 * t - 1))
        k = off + lumpy * (0.5 + 0.5 * G.fbm(V((y * 0.9, t * 3, seed)), 3, seed)) + (0.12 * t * t if lumpy else 0.0)
        p = V((x, y, z)) + n * (k + sag)
        if lumpy and (i == 0 or i >= nu or j == 0):
            # A ragged edge: the turf overhangs and breaks off unevenly (a straight-edged slab read as a panel).
            r = G.fbm(V((y * 2.1, t * 4.0, seed + 3.0)), 2, seed)
            p = p + V((0.0, (-1.0 if i == 0 else 1.0) * 0.18 * r if j > 0 else 0.0, -0.08 * r)) + n * 0.06 * r
        return p
    G.sheet(mb, nu, nv, lambda i, j: roof(i, j, 0.03), G.HIDE)
    seed = rng.random() * 30
    G.sheet(mb, nu, nv, lambda i, j: roof(i, j, 0.10, 0.30, seed), G.TURF,
            uvfn=lambda i, j: ((W + 0.3) * i / nu, 3.8 * j / nv))
    # Tussocks growing out of the turf and stones holding its foot (playtest round 2: the roof seen from
    # behind read as one flat khaki panel): broken outline and shadowed relief at 70 m.
    for k in range(70):
        fi, fj = rng.random() * nu, 0.05 + rng.random() * 0.9 * nv
        base = roof(fi, fj, 0.10, 0.30, seed)
        h = 0.30 + 0.35 * rng.random()
        for b in range(5):
            a = rng.random() * 2 * math.pi
            tip = base + V((math.cos(a) * 0.2, math.sin(a) * 0.2, h))
            w = V((-math.sin(a) * 0.09, math.cos(a) * 0.09, 0.0))
            idx = [mb.v(base - w), mb.v(base + w), mb.v(tip)]
            mb.face(idx, ((0, 0), (1, 0), (0.5, 1)), G.GRASS)
    for k in range(9):
        y = -W / 2 + W * (k + 0.5) / 9
        p = roof(nu * (k + 0.5) / 9, nv, 0.10, 0.30, seed)
        G.ellipsoid(mb, p + V((0.05, 0.0, 0.05)), (0.16, 0.20, 0.11), G.STONE, nu=6, nv=3,
                    deform=lambda q, s=rng.random() * 9: G.lump(q, s, 0.25, 3.0))
    # hide flaps on the sides (triangles from the ridge to the back foot)
    for s in (-1, 1):
        y = s * (W / 2 + 0.05)
        idx = [mb.v(V((xf + 0.1, y, H + 0.1))), mb.v(V((xb, y, 0.0))), mb.v(V((xf - 0.9, y, 0.0)))]
        uv = ((0, 1), (2.5, 0), (1.5, 0))
        mb.face(idx if s > 0 else tuple(reversed(idx)), uv if s > 0 else tuple(reversed(uv)), G.HIDE)
    # bedding: fleeces and bed-rolls
    for k in range(4):
        y = -1.55 + 1.03 * k
        G.box(mb, (-0.35, y, 0.03), (1.9, 0.82, 0.06), G.WADMAL, M=trs((0, 0, 0), (0, 0, (rng.random() - 0.5) * 0.1)))
        G.ellipsoid(mb, (-1.05, y, 0.14), (0.14, 0.36, 0.12), G.HIDE, nu=8, nv=4)
    return mb


# --- horn post ---------------------------------------------------------------------------------------

def horn_post(rng):
    """The horn-man's post: a 2.4 m carved stake topped with a falcon-hood finial (the Tíund's sign), a
    cow-horn hung from a peg on a thong, wedge stones at its foot."""
    mb = MB()
    prof = [(0.11, -0.2), (0.11, 0.30), (0.10, 0.34), (0.09, 0.9), (0.10, 0.94), (0.085, 0.98), (0.085, 1.60), (0.10, 1.64),
            (0.08, 1.70), (0.08, 2.05), (0.095, 2.08), (0.07, 2.12), (0.065, 2.16)]
    G.lathe(mb, prof, G.WOODTAR, sides=8, cap_bot=True, cap_top=True)
    for k in range(6):                                      # carved chevrons between the bands
        z = 1.05 + 0.09 * k
        G.tube(mb, [V((math.cos(a) * 0.088, math.sin(a) * 0.088, z + 0.03 * math.sin(a * 4))) for a in
                    [2 * math.pi * i / 12 for i in range(12)]], 0.008, G.WOODTAR, sides=3, closed=True, caps=False)
    # the falcon-hood finial: a hood shape with crest and topknot
    G.ellipsoid(mb, (0.02, 0.0, 2.29), (0.13, 0.10, 0.15), G.WOODTAR, nu=10, nv=6,
                deform=lambda p: 1.0 - 0.25 * max(0.0, p.x) * max(0.0, -p.z))
    G.tube(mb, [V((0.13, 0, 2.32)), V((0.08, 0, 2.43)), V((-0.04, 0, 2.45)), V((-0.12, 0, 2.36))], 0.018, G.WOODTAR, sides=4)
    G.ellipsoid(mb, (0.0, 0.0, 2.47), (0.03, 0.03, 0.04), G.WOODTAR, nu=6, nv=3)
    G.box(mb, (0.14, 0.0, 2.25), (0.03, 0.10, 0.05), G.LEATHER)         # the beak opening, darkened
    # peg, thong, and the horn
    G.tube(mb, [V((0.08, 0.0, 1.86)), V((0.24, 0.0, 1.90))], 0.018, G.OAK, sides=5)
    G.tube(mb, [V((0.22, 0.0, 1.90)), V((0.25, 0.02, 1.72)), V((0.24, 0.0, 1.62))], 0.006, G.LEATHER, sides=3, caps=False)
    hm = P.horn(rng)
    mb.extend(hm, trs((0.25, 0.0, 1.62), (0.0, 0.25, math.pi / 2)))
    for k in range(5):
        a = 2 * math.pi * k / 5 + rng.random()
        G.ellipsoid(mb, (math.cos(a) * 0.22, math.sin(a) * 0.22, 0.04), (0.13, 0.10, 0.09), G.STONE, nu=6, nv=3,
                    deform=lambda p, s=rng.random() * 9: G.lump(p, s, 0.25, 3.0))
    return mb


# --- drogue rack ---------------------------------------------------------------------------------------

def drogue_rack(rng):
    """Two sealskin drogue floats hung to dry on a pole between two forked uprights; a coil of line."""
    mb = MB()
    for x in (-0.95, 0.95):
        G.tube(mb, G.line((x, 0.0, -0.1), (x, 0.0, 1.55), 2), 0.05, G.WOODTAR, sides=6, r1=0.045, rng=rng)
        for f in (-1, 1):
            G.tube(mb, [V((x, 0.0, 1.50)), V((x, f * 0.10, 1.68))], 0.028, G.WOODTAR, sides=4)
    G.tube(mb, G.line((-1.15, 0.0, 1.60), (1.15, 0.0, 1.60), 3), 0.04, G.OAK, sides=6, rng=rng)
    for x, s in ((-0.42, 1.0), (0.38, 0.92)):
        fm = P.drogue_float(rng)
        mb.extend(fm, trs((x, 0.0, 1.56), (0.0, 0.08 * s, rng.random() * 0.5), (s, s, s)))
    pts = []
    for i in range(30):
        a = 2 * math.pi * 2.5 * i / 29
        pts.append(V((0.8 + math.sin(a) * 0.05, 0.0 + math.cos(a) * 0.16, 1.48 + math.sin(a) * 0.2 - 0.05)))
    G.tube(mb, pts, 0.014, G.LEATHER, sides=4, caps=False)
    return mb


# --- chopping block ------------------------------------------------------------------------------------

def chop_block(rng):
    """A chopping block: an oak round, a split billet leaning on it, chips round it. (No axe: no blades
    anywhere in the Tíund's kit.)"""
    mb = MB()
    G.lathe(mb, [(0.30, 0.0), (0.29, 0.05), (0.28, 0.50), (0.27, 0.53)], G.WOODTAR, sides=12, cap_bot=True, cap_top=False)
    G.lathe(mb, [(0.27, 0.53), (0.22, 0.545), (0.0, 0.55)], G.OAK, sides=12, cap_bot=False,
            deform=lambda p, th, j: p + V((0, 0, -0.01 * math.sin(th * 3))) if j == 1 else p)
    G.beam(mb, V((0.42, 0.10, 0.0)), V((0.30, 0.02, 0.45)), 0.12, 0.10, G.OAK, up=V((1, 0, 0)))
    for k in range(9):
        a = rng.random() * 2 * math.pi
        r = 0.4 + rng.random() * 0.45
        G.box(mb, (math.cos(a) * r, math.sin(a) * r, 0.01), (0.09, 0.04, 0.015), G.OAK,
              M=trs((0, 0, 0), (0, 0, rng.random() * 3)))
    return mb


def hearth(rng):
    """The camp's hearth: a ring of fire-blackened stones round a bed of coals and ash, a few split logs
    laid in it (the fire itself is the game's light and smoke). Reads from the air as the camp's centre."""
    mb = MB()
    n = 11
    for k in range(n):
        a = 2 * math.pi * (k + 0.3 * rng.random()) / n
        r = 0.78 + 0.05 * rng.random()
        s = 0.16 + 0.06 * rng.random()
        G.ellipsoid(mb, (math.cos(a) * r, math.sin(a) * r, s * 0.45), (s * 1.1, s * 1.1, s * 0.75), G.STONE, nu=7, nv=4)
    # the bed: coals and ash, a low dome
    G.lathe(mb, [(0.66, 0.0), (0.55, 0.05), (0.25, 0.09), (0.0, 0.10)], G.COALS, sides=12, cap_bot=False)
    for k in range(4):
        a = 2 * math.pi * k / 4 + 0.4
        G.beam(mb, V((math.cos(a) * 0.55, math.sin(a) * 0.55, 0.06)), V((math.cos(a) * 0.08, math.sin(a) * 0.08, 0.22)),
               0.09, 0.08, G.WOODTAR, up=V((0, 0, 1)))
    return mb


# --- the cage cart (C12) -------------------------------------------------------------------------------

def cage_cart_body(rng):
    """The cart: a plank bed on two oak side-beams over the axle, short shafts converging to a cross-bar
    with the drag-rope coiled on the ground ahead, a prop leg at the front. 4.8 m long (x -2.3..2.5)."""
    mb = MB()
    c = CART
    x0, x1, hw, dz = c['bed_x0'], c['bed_x1'], c['bed_half_w'], c['deck_z']
    for s in (-1, 1):
        G.beam(mb, V((x0, s * (hw - 0.08), dz - 0.15)), V((x1 + 0.1, s * (hw - 0.08), dz - 0.15)), 0.16, 0.20, G.OAK, rng=rng)
    for k in range(7):
        x = x0 + 0.1 + (x1 - x0 - 0.2) * k / 6
        G.beam(mb, V((x, -hw, dz - 0.31)), V((x, hw, dz - 0.31)), 0.12, 0.12, G.OAK, up=V((1, 0, 0)), rng=rng)
    nplank = 10
    for k in range(nplank):
        y = -hw + (2 * hw) * (k + 0.5) / nplank
        G.box(mb, ((x0 + x1) / 2, y, dz - 0.025), (x1 - x0, 2 * hw / nplank - 0.012, 0.05), G.OAK)
    # axle and its blocks
    G.tube(mb, G.line((c['axle_x'], -c['wheel_y'] - 0.12, c['wheel_r']), (c['axle_x'], c['wheel_y'] + 0.12, c['wheel_r']), 2),
           0.07, G.OAK, sides=8, up=V((1, 0, 0)))
    for s in (-1, 1):
        G.box(mb, (c['axle_x'], s * (hw - 0.08), c['wheel_r'] + 0.12), (0.30, 0.18, 0.22), G.OAK)
        G.box(mb, (c['axle_x'], s * (hw - 0.08), c['wheel_r'] + 0.05), (0.34, 0.20, 0.05), G.IRON)
    # iron corner straps on the bed
    for xs in (x0 + 0.05, x1 + 0.05):
        for s in (-1, 1):
            G.box(mb, (xs, s * (hw - 0.08), dz - 0.15), (0.06, 0.18, 0.24), G.IRON)
    # shafts and cross-bar
    xs = 2.48
    for s in (-1, 1):
        G.tube(mb, [V((x1 - 0.4, s * 0.80, dz - 0.18)), V((x1 + 0.1, s * 0.74, dz - 0.25)), V((xs, s * 0.48, 0.52))],
               0.065, G.OAK, sides=6, r1=0.05)
    G.tube(mb, G.line((xs, -0.62, 0.52), (xs, 0.62, 0.52), 2), 0.055, G.OAK, sides=6, up=V((1, 0, 0)))
    G.tube(mb, [V((xs - 0.08, 0.0, 0.52)), V((xs - 0.02, 0.0, 0.03))], 0.05, G.OAK, sides=5)           # prop leg
    # the drag-rope: tied at the cross-bar, run back along the shaft and coiled on the ground beside it
    rope = [V((xs, -0.35, 0.52)), V((xs + 0.02, -0.30, 0.35)), V((xs - 0.05, -0.28, 0.08))]
    for i in range(1, 41):
        a = 2 * math.pi * 3 * i / 40
        r = 0.32 - 0.06 * (i / 40)
        rope.append(V((1.98 + math.cos(a) * r, -0.62 + math.sin(a) * r * 0.85, 0.035 + 0.03 * (i / 40))))
    G.tube(mb, rope, 0.022, G.ROPE, sides=5, caps=True)
    return mb


def cage_cart_cage(rng):
    """The cage: 4.2 x 2.6 x 2.8 m of squared oak bars and iron bands with a hide roof tied over bows;
    the back (-X) has the door opening (the door is cage_cart_door). Same origin as the body."""
    mb = MB()
    c = CART
    x0, x1, hw, z0 = c['bed_x0'], c['bed_x1'], c['bed_half_w'], c['deck_z']
    z1 = z0 + c['cage_h']
    dw = c['door_w']
    corners = [(x0, -hw), (x0, hw), (x1, -hw), (x1, hw)]
    for (x, y) in corners:
        G.beam(mb, V((x, y, z0)), V((x, y, z1)), 0.15, 0.15, G.OAK, up=V((1, 0, 0)), rng=rng)
    for z in (z0 + 0.06, z1 - 0.06):                        # sill and top frame
        for (a, b) in (((x0, -hw), (x1, -hw)), ((x0, hw), (x1, hw)), ((x0, -hw), (x0, hw)), ((x1, -hw), (x1, hw))):
            G.beam(mb, V((a[0], a[1], z)), V((b[0], b[1], z)), 0.13, 0.13, G.OAK, rng=rng)
    bar = 0.085

    def bars_x(y, xa, xb, n):
        for k in range(n):
            x = xa + (xb - xa) * (k + 1) / (n + 1)
            G.beam(mb, V((x, y, z0 + 0.1)), V((x, y, z1 - 0.1)), bar, bar, G.OAK, up=V((1, 0, 0)), rng=rng)

    def bars_y(x, ya, yb, n):
        for k in range(n):
            y = ya + (yb - ya) * (k + 1) / (n + 1)
            G.beam(mb, V((x, y, z0 + 0.1)), V((x, y, z1 - 0.1)), bar, bar, G.OAK, up=V((1, 0, 0)), rng=rng)
    bars_x(-hw, x0, x1, 12)
    bars_x(hw, x0, x1, 12)
    bars_y(x1, -hw, hw, 7)
    # the back: door posts either side of the opening, fixed bars beyond, a lintel over the door
    for s in (-1, 1):
        G.beam(mb, V((x0, s * dw / 2 + s * 0.07, z0)), V((x0, s * dw / 2 + s * 0.07, z1)), 0.13, 0.13, G.OAK, up=V((1, 0, 0)))
        bars_y(x0, s * (dw / 2 + 0.07), s * hw, 1)
    G.beam(mb, V((x0, -dw / 2, z0 + c['door_h'] + 0.10)), V((x0, dw / 2, z0 + c['door_h'] + 0.10)), 0.13, 0.13, G.OAK)
    # iron bands outside AND inside the bars at three heights, riveted (playtest round 2: from inside the cage
    # the bars were clean pale pine with no iron at all)
    for z in (z0 + 0.75, z0 + 1.65, z0 + 2.45):
        for s in (-1, 1):
            G.box(mb, ((x0 + x1) / 2, s * (hw + 0.055), z), (x1 - x0 + 0.1, 0.03, 0.10), G.IRON)
            G.box(mb, ((x0 + x1) / 2, s * (hw - 0.055), z), (x1 - x0 - 0.1, 0.03, 0.10), G.IRON)
            for k in range(13):
                xr = x0 + (x1 - x0) * (k + 0.5) / 13
                G.ellipsoid(mb, (xr, s * (hw - 0.075), z), (0.018, 0.012, 0.018), G.IRON, nu=4, nv=2)
        G.box(mb, (x1 + 0.055, 0.0, z), (0.018, 2 * hw + 0.1, 0.08), G.IRON)
        for s in (-1, 1):
            G.box(mb, (x0 - 0.055, s * (dw / 2 + hw) / 2 + s * 0.04, z), (0.018, hw - dw / 2 + 0.05, 0.08), G.IRON)
    # roof: three bows and a hide stretched over them, tied down at the sides
    for k in range(3):
        x = x0 + 0.4 + (x1 - x0 - 0.8) * k / 2
        G.tube(mb, [V((x, -hw, z1)), V((x, -hw * 0.5, z1 + 0.16)), V((x, 0, z1 + 0.22)), V((x, hw * 0.5, z1 + 0.16)), V((x, hw, z1))],
               0.04, G.OAK, sides=5, up=V((1, 0, 0)))
    nu, nv = 14, 8

    def roof(i, j):
        x = x0 - 0.12 + (x1 - x0 + 0.24) * i / nu
        y = -hw - 0.12 + (2 * hw + 0.24) * j / nv
        t = (y + hw) / (2 * hw)
        bow = 0.24 * math.sin(math.pi * max(0.0, min(1.0, t)))
        sag = 0.06 * abs(math.sin(math.pi * (i / nu) * 2.0))
        edge = -0.12 if (j == 0 or j == nv) else 0.0
        return V((x, y, z1 + 0.03 + bow - sag + edge))
    G.sheet(mb, nu, nv, roof, G.HIDE, uvfn=lambda i, j: ((x1 - x0) * i / nu, (2 * hw) * j / nv), flip=True)
    for k in range(5):
        x = x0 + 0.2 + (x1 - x0 - 0.4) * k / 4
        for s in (-1, 1):
            G.tube(mb, [V((x, s * (hw + 0.10), z1 - 0.05)), V((x, s * (hw + 0.07), z1 - 0.40))], 0.012, G.ROPE, sides=3, caps=False)
    return mb


def cage_cart_door(rng):
    """The cage door: a barred oak frame with iron hinge straps; the hasp and its pin on the latch side.
    Origin at the BOTTOM HINGE; the door lies in the local YZ plane (x = 0), +Y across to the latch,
    +Z up, its outside facing -X. Socket on the cart: door_hinge."""
    mb = MB()
    w, h = CART['door_w'] - 0.04, CART['door_h']
    for y in (0.05, w - 0.05):
        G.beam(mb, V((0, y, 0.0)), V((0, y, h)), 0.11, 0.11, G.OAK, up=V((1, 0, 0)), rng=rng)
    for z in (0.06, h / 2, h - 0.06):
        G.beam(mb, V((0, 0.0, z)), V((0, w, z)), 0.11, 0.11, G.OAK, rng=rng)
    for k in range(4):
        y = 0.05 + (w - 0.1) * (k + 1) / 5
        G.beam(mb, V((0, y, 0.1)), V((0, y, h - 0.1)), 0.08, 0.08, G.OAK, up=V((1, 0, 0)), rng=rng)
    for z in (0.35, h - 0.35):                              # hinge straps round the hinge stile
        G.box(mb, (-0.065, 0.32, z), (0.016, 0.62, 0.07), G.IRON)
        G.tube(mb, G.line((0, -0.02, z - 0.08), (0, -0.02, z + 0.08), 1), 0.03, G.IRON, sides=6, up=V((1, 0, 0)))
    # hasp on the latch stile and the pin through it
    zl = h * 0.5
    G.box(mb, (-0.07, w - 0.10, zl), (0.02, 0.26, 0.09), G.IRON)
    G.tube(mb, G.line((-0.10, w + 0.06, zl + 0.14), (-0.10, w + 0.06, zl - 0.16), 1), 0.016, G.IRON, sides=6, up=V((1, 0, 0)))
    G.lathe(mb, [(0.035, -0.008), (0.045, 0.0), (0.035, 0.008)], G.IRON, sides=8, M=trs((-0.10, w + 0.06, zl + 0.17)))
    return mb


def cage_cart_wheel(rng):
    """A spoked cart wheel, 1.3 m: iron tyre, oak felloes, ten spokes, a banded hub. Origin at the hub
    centre, axle along local Y."""
    mb = MB()
    R = CART['wheel_r']
    n = 28
    to_y = Matrix.Rotation(math.pi / 2, 4, 'X')            # lathe axis Z -> the axle (Y)
    G.lathe(mb, [(R - 0.035, -0.05), (R, -0.05), (R, 0.05), (R - 0.035, 0.05), (R - 0.035, -0.05)], G.IRON, sides=n, M=to_y,
            cap_bot=False, cap_top=False)
    G.lathe(mb, [(R - 0.13, -0.045), (R - 0.035, -0.045), (R - 0.035, 0.045), (R - 0.13, 0.045), (R - 0.13, -0.045)], G.OAK,
            sides=n, M=to_y, cap_bot=False, cap_top=False)
    G.lathe(mb, [(0.0, -0.17), (0.09, -0.17), (0.12, -0.10), (0.13, 0.0), (0.12, 0.10), (0.09, 0.17), (0.0, 0.17)], G.OAK,
            sides=12, M=to_y)
    for z in (-0.12, 0.12):
        G.lathe(mb, [(0.125, z - 0.015), (0.13, z), (0.125, z + 0.015)], G.IRON, sides=12, M=to_y)
    for k in range(10):
        a = 2 * math.pi * k / 10
        d = V((math.cos(a), 0.0, math.sin(a)))
        G.beam(mb, d * 0.11, d * (R - 0.12), 0.055, 0.075, G.OAK, up=V((0, 1, 0)))
    return mb


# --- the dragon's hood (C12: hood, jesses, hobble; no muzzle) ---------------------------------------

def dragon_hood(rng):
    """The captivity hood: tarred sail-leather, cut like a falcon's hood, ~1.6 m long. It covers his eyes
    and skull and leaves the JAWS FREE (a hood, not a muzzle: C12), closed by brace-straps behind the
    jaw hinge, with a stitched crest and a braided topknot. Origin at his eyes, front +X."""
    mb = MB()
    # (x, half-width, half-height, centre z)
    sec = [(0.46, 0.17, 0.10, -0.03), (0.30, 0.25, 0.17, -0.01), (0.10, 0.31, 0.22, 0.02), (-0.12, 0.35, 0.26, 0.05),
           (-0.40, 0.37, 0.29, 0.07), (-0.70, 0.37, 0.30, 0.07), (-0.95, 0.35, 0.29, 0.05), (-1.14, 0.335, 0.28, 0.04)]
    nphi = 14
    phi0, phi1 = math.radians(-118), math.radians(118)     # from the top round the sides; open underneath (the jaw)
    rows = []
    su, sv = G.mat_tile(G.LEATHER)
    for (x, hw, hh, zc) in sec:
        row = []
        for i in range(nphi + 1):
            ph = phi0 + (phi1 - phi0) * i / nphi
            y = math.sin(ph) * hw
            z = zc + math.cos(ph) * hh
            # the brow ridge over the eyes and a lift at the crown, so it is not a plain tube
            z += 0.025 * math.exp(-((x - 0.02) / 0.12) ** 2) * math.cos(ph) ** 2
            row.append(mb.v(V((x, y, z))))
        rows.append(row)
    L = [0.0]
    for a, b in zip(sec, sec[1:]):
        L.append(L[-1] + abs(a[0] - b[0]))
    for j in range(len(sec) - 1):
        for i in range(nphi):
            u0, u1 = i / nphi * 1.8 / su, (i + 1) / nphi * 1.8 / su
            mb.face((rows[j][i], rows[j + 1][i], rows[j + 1][i + 1], rows[j][i + 1]),
                    ((u0, L[j] / sv), (u0, L[j + 1] / sv), (u1, L[j + 1] / sv), (u1, L[j] / sv)), G.LEATHER)

    def surf(x, ph, out=0.012):
        # interpolate the section table at x
        for (a, b) in zip(sec, sec[1:]):
            if b[0] <= x <= a[0]:
                t = (a[0] - x) / (a[0] - b[0])
                hw = a[1] + (b[1] - a[1]) * t
                hh = a[2] + (b[2] - a[2]) * t
                zc = a[3] + (b[3] - a[3]) * t
                return V((x, math.sin(ph) * (hw + out), zc + math.cos(ph) * (hh + out)))
        return V((x, 0, 0))
    # the crest: a stitched ridge along the top, brow to nape
    G.tube(mb, [surf(x, 0.0, 0.02) for x in (0.40, 0.2, 0.0, -0.3, -0.6, -0.9, -1.1)], 0.022, G.LEATHER, sides=5, ry=0.016)
    # side seams (stitched cord) from the front to the back at +-60 deg
    for s in (-1, 1):
        G.tube(mb, [surf(x, s * math.radians(62), 0.006) for x in (0.42, 0.2, -0.1, -0.4, -0.7, -1.0, -1.12)], 0.008, G.ROPE,
               sides=3, caps=False)
    # the topknot (falcon-hood plume), big enough to read
    top = surf(-0.42, 0.0, 0.03)
    G.ellipsoid(mb, top + V((0, 0, 0.04)), (0.06, 0.05, 0.07), G.LEATHER, nu=8, nv=4)
    for k in range(4):
        a = 2 * math.pi * k / 4 + 0.4
        G.tube(mb, [top + V((0, 0, 0.09)), top + V((math.cos(a) * 0.09, math.sin(a) * 0.09, 0.20))], 0.010, G.ROPE, sides=3,
               caps=False)
    # the Tíund's hood-stamp patch on each cheek (undyed hide)
    for s in (-1, 1):
        c = surf(-0.20, s * math.radians(80), 0.006)
        G.box(mb, (0, 0, 0), (0.18, 0.012, 0.14), G.HIDE, M=Matrix.Translation(c) @ Matrix.Rotation(s * math.radians(-10), 4, 'X'))
    # brace-straps behind the jaw hinge: full rings (they close under the throat), with iron buckles
    for x in (-0.82, -1.02):
        pts = []
        for i in range(16):
            ph = 2 * math.pi * i / 16
            p = surf(x, ph if abs(ph) <= math.pi else ph, 0.018)
            if abs(math.atan2(math.sin(ph), math.cos(ph))) > phi1:        # under the jaw: close the ring
                p = V((x, math.sin(ph) * 0.30, -0.22))
            pts.append(p)
        G.tube(mb, pts, 0.03, G.HIDE, sides=4, closed=True, caps=False, ry=0.006, up=V((1, 0, 0)))
        G.box(mb, surf(x, math.radians(100), 0.04), (0.07, 0.02, 0.08), G.IRON)
    return mb



# --- M6a: the measuring camp at Lundr (STORY_BIBLE §8 III, §6.7; IMPL_M6 §5.2) ------------------------------
# A measuring camp is a lean-to, a clay-cast table, measuring cords and a pole frame marked in ells. The gear he
# can read (gear-read: each inspected tool adds a time-to-impact tag to his HUD): a folded fleyg-net on its pole, a
# barbless spade-harpoon head, a basket of soapstone net-sinkers. No blades: the harpoon head is barbless and
# spade-shaped, the Tíund's own "no blood on the catch".

def _cast_slab(mb, c, yaw, rng, scale=1.0):
    """One clay cast of his footprint: an irregular slab, the print standing proud of it (pad, four toes, claw tips)."""
    M = trs(c, (0.0, 0.0, yaw), (scale, scale, 1.0))
    G.box(mb, (0.0, 0.0, 0.035), (0.62, 0.46, 0.07), G.STONE, M=M)
    G.ellipsoid(mb, (-0.06, 0.0, 0.075), (0.16, 0.13, 0.03), G.STONE, nu=10, nv=4, M=M)
    for k, (dx, dy) in enumerate(((0.12, -0.15), (0.17, -0.05), (0.17, 0.06), (0.12, 0.16))):
        G.ellipsoid(mb, (dx, dy, 0.07), (0.06, 0.04, 0.025), G.STONE, nu=8, nv=4, M=M)
        G.tube(mb, [M @ V((dx + 0.05, dy, 0.08)), M @ V((dx + 0.11, dy * 1.08, 0.075))], 0.012, G.STONE, sides=4, r1=0.003)


def measure_table(rng):
    """The clay-cast table: three planks on two trestles (2.6 x 0.9 m, 0.82 m high); three clay casts of his
    footprints from Varðvík's shingle laid along it, a knotted cord coiled at one end, a tally stick."""
    mb = MB()
    top = 0.82
    for y in (-0.3, 0.0, 0.3):
        G.box(mb, (0.0, y, top - 0.025), (2.6, 0.29, 0.05), G.OAK)
    for x in (-0.95, 0.95):
        for sy in (-1, 1):
            G.beam(mb, V((x - 0.25, sy * 0.32, 0.0)), V((x, sy * 0.30, top - 0.05)), 0.07, 0.07, G.WOODTAR, up=V((0, 1, 0)))
            G.beam(mb, V((x + 0.25, sy * 0.32, 0.0)), V((x, sy * 0.30, top - 0.05)), 0.07, 0.07, G.WOODTAR, up=V((0, 1, 0)))
        G.beam(mb, V((x, -0.38, top - 0.08)), V((x, 0.38, top - 0.08)), 0.08, 0.06, G.WOODTAR)
    for k, x in enumerate((-0.82, -0.12, 0.58)):
        _cast_slab(mb, (x, 0.0, top), 0.1 * (k - 1) + rng.random() * 0.1, rng, 1.0 - 0.05 * k)
    pts = []
    for i in range(40):
        a = 2 * math.pi * 3.0 * i / 39
        r = 0.09 + 0.02 * (i / 39)
        pts.append(V((1.08 + math.cos(a) * r, 0.18 + math.sin(a) * r, top + 0.012 + 0.004 * i / 39)))
    G.tube(mb, pts, 0.008, G.ROPE, sides=4, caps=False)
    for k in range(5):   # the knots, an ell apart where the cord runs off the coil
        G.ellipsoid(mb, (1.0 - 0.1 * k, -0.26, top + 0.012), (0.014, 0.014, 0.012), G.ROPE, nu=6, nv=3)
    G.tube(mb, [V((1.12, -0.26, top + 0.01)), V((0.55, -0.26, top + 0.01))], 0.006, G.ROPE, sides=4)
    G.box(mb, (0.95, 0.32, top + 0.012), (0.34, 0.03, 0.02), G.OAK, M=trs((0, 0, 0), (0, 0, 0.3)))   # the tally stick
    for k in range(9):
        G.box(mb, (0.82 + 0.03 * k, 0.36 + 0.009 * k, top + 0.024), (0.006, 0.03, 0.006), G.WOODTAR)
    return mb


def pole_frame(rng):
    """The pole frame marked in ells: two 3.4 m poles 6 m apart with a cross-pole, each pole bound with cord at
    every ell (0.47 m); a knotted measuring cord pegged along the ground from the left pole, 30 ells (14.1 m)."""
    mb = MB()
    ell = 0.47
    for y in (-3.0, 3.0):
        G.tube(mb, G.line((0.0, y, -0.2), (0.0, y, 3.4), 4), 0.06, G.WOODTAR, sides=7, r1=0.05, rng=rng)
        for k in range(1, 7):
            G.helix(mb, k * ell - 0.03, k * ell + 0.03, 0.062, 3, 0.008, G.ROPE)
    G.tube(mb, G.line((0.0, -3.2, 3.25), (0.0, 3.2, 3.25), 4), 0.045, G.OAK, sides=6, rng=rng)
    for k in range(13):   # ell marks cut along the cross-pole: notches as pale cord binds
        G.helix(mb, 0.0, 0.05, 0.048, 2, 0.006, G.ROPE, M=trs((0.0, -2.82 + k * ell, 3.25), (math.pi / 2, 0.0, 0.0)))
    # the cord on the ground, along +X from the left pole's foot, its knots every ell and a peg every 5
    n = 30
    G.tube(mb, [V((0.15 + k * ell, -3.0 + 0.04 * math.sin(k * 0.7), 0.025)) for k in range(n + 1)], 0.009, G.ROPE, sides=4)
    for k in range(n + 1):
        G.ellipsoid(mb, (0.15 + k * ell, -3.0 + 0.04 * math.sin(k * 0.7), 0.028), (0.02, 0.02, 0.016), G.ROPE, nu=6, nv=3)
        if k % 5 == 0:
            G.tube(mb, [V((0.15 + k * ell, -3.06, -0.1)), V((0.15 + k * ell, -3.06, 0.3))], 0.02, G.OAK, sides=5, r1=0.012)
    return mb


def gear_fleyg(rng):
    """A folded fleyg-net on its forked throwing pole, leaned in a stand of two crossed stakes; a spare net in
    a hide bag at its foot. (The game's gear-read point: the hand fleyg-net.)"""
    mb = MB()
    for sy in (-1, 1):
        G.tube(mb, [V((-0.15, sy * 0.25, -0.1)), V((0.12, -sy * 0.05, 1.5))], 0.03, G.WOODTAR, sides=5)
    fp = P.fleyg_pole(rng)
    mb.extend(fp, trs((0.62, 0.0, 0.82), (0.0, -0.3, 0.0), (1.0, 1.0, 1.0)))
    G.ellipsoid(mb, (-0.25, 0.3, 0.2), (0.25, 0.2, 0.2), G.HIDE, nu=8, nv=5, deform=lambda p: G.lump(p, 3.0, 0.1, 3.0))
    return mb


def gear_harpoon(rng):
    """A barbless spade-harpoon (the head flat and round-edged: it tangles in webbing, it cannot cut) on a 2.4 m
    ash shaft, its line coiled to a sealskin drogue, laid across two stones."""
    mb = MB()
    for x in (-0.6, 0.7):
        G.ellipsoid(mb, (x, 0.0, 0.14), (0.2, 0.18, 0.15), G.STONE, nu=8, nv=5, deform=lambda p: G.lump(p, x, 0.15, 2.0))
    z = 0.3
    G.tube(mb, G.line((-1.3, 0.0, z), (1.1, 0.0, z), 3), 0.025, G.OAK, sides=6)
    G.tube(mb, [V((1.1, 0.0, z)), V((1.25, 0.0, z))], 0.03, G.IRON, sides=6)
    # the spade: a flat rounded blade-less plate, its edge rolled (no edge, no barb)
    G.ellipsoid(mb, (1.38, 0.0, z), (0.16, 0.085, 0.014), G.IRON, nu=10, nv=4)
    G.tube(mb, [V((1.24, -0.06, z)), V((1.5, -0.06, z)), V((1.5, 0.06, z)), V((1.24, 0.06, z))], 0.012, G.IRON, sides=4, caps=False)
    pts = []
    for i in range(30):
        a = 2 * math.pi * 3 * i / 29
        pts.append(V((-0.95 + math.cos(a) * 0.18, 0.45 + math.sin(a) * 0.18, 0.03 + 0.03 * i / 29)))
    G.tube(mb, pts, 0.012, G.ROPE, sides=4, caps=False)
    fm = P.drogue_float(rng)
    mb.extend(fm, trs((-0.45, 0.75, 0.25), (0.0, 0.3, 0.6), (1.0, 1.0, 1.0)))
    return mb


def gear_sinkers(rng):
    """A creel of soapstone net-sinkers (loom-weight discs, each with its hole) and a few spilled on the turf;
    a coil of walrus-hide line beside it."""
    mb = MB()
    G.lathe(mb, [(0.22, 0.0), (0.27, 0.15), (0.29, 0.32), (0.28, 0.34)], G.WOODTAR, sides=12, cap_bot=True, cap_top=False)
    for k in range(9):
        a = 2 * math.pi * k / 9 + rng.random()
        r = 0.13 * rng.random()
        G.lathe(mb, [(0.05, -0.02), (0.075, 0.0), (0.075, 0.03), (0.05, 0.05)], G.STONE, sides=10, cap_bot=False, cap_top=False,
                M=trs((math.cos(a) * r, math.sin(a) * r, 0.3), (rng.random() * 0.8, rng.random() * 0.8, 0.0)))
    for k, (x, y) in enumerate(((0.45, 0.1), (0.52, -0.12), (0.38, -0.25))):
        G.lathe(mb, [(0.03, 0.0), (0.075, 0.0), (0.075, 0.035), (0.03, 0.035)], G.STONE, sides=10, cap_bot=False, cap_top=False,
                M=trs((x, y, 0.0), (0.0, 0.0, k)))
    pts = []
    for i in range(36):
        a = 2 * math.pi * 3 * i / 35
        pts.append(V((-0.45 + math.cos(a) * 0.16, 0.2 + math.sin(a) * 0.16, 0.02 + 0.035 * i / 35)))
    G.tube(mb, pts, 0.014, G.LEATHER, sides=4, caps=False)
    return mb

RECIPES = {
    'net_rack': net_rack,
    'brazier': brazier,
    'leanto': leanto,
    'horn_post': horn_post,
    'drogue_rack': drogue_rack,
    'chop_block': chop_block,
    'hearth': hearth,
    'cage_cart_body': cage_cart_body,
    'cage_cart_cage': cage_cart_cage,
    'cage_cart_door': cage_cart_door,
    'cage_cart_wheel': cage_cart_wheel,
    'dragon_hood': dragon_hood,
    'measure_table': measure_table,
    'pole_frame': pole_frame,
    'gear_fleyg': gear_fleyg,
    'gear_harpoon': gear_harpoon,
    'gear_sinkers': gear_sinkers,
}
ORIGINS = {
    'net_rack': 'ground centre; long axis local X', 'brazier': 'ground centre', 'leanto': 'ground centre; open side +X',
    'horn_post': 'ground centre; horn on the +X side', 'drogue_rack': 'ground centre; pole along X',
    'chop_block': 'ground centre', 'hearth': 'ground centre (the fire)', 'cage_cart_body': 'cart ground centre; shafts +X',
    'cage_cart_cage': 'cart ground centre (same as the body)', 'cage_cart_door': 'bottom hinge; door in local YZ, latch +Y',
    'cage_cart_wheel': 'hub centre; axle local Y', 'dragon_hood': 'his eyes; front +X; open underneath (jaws free)',
    'measure_table': 'ground centre; long axis local X', 'pole_frame': 'between the poles; cord along +X',
    'gear_fleyg': 'ground centre', 'gear_harpoon': 'ground centre; head +X', 'gear_sinkers': 'ground centre (the creel)',
}
