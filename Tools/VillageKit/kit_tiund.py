"""
The Tíund's M6b kit (ROADMAP M6; Docs/Design/IMPL_M6.md §11-§16), built by kit_norse.py beside the rest of the
Norse kit (same materials, same conventions, same exporter; `--only knarr_a,...`):

  knarr_a         the net-knarr: a 16.5 m clinker merchant hull, high stems, half-decks fore and aft, the open
                  hold with the net-pen (a wattle pen in the hold), a mast with its yard and the square sail set
                  (undyed wadmal with madder stripes), shrouds and stays, and two drop-net spars rigged out over
                  each beam with the tarred nets furled on them
  knarr_b         the supply knarr: the same hull, sail set, a hold of casks, bales and crates (the doctrines'
                  gear rides on it from Kaupangr)
  sexaering_a     the harpoon færing: a six-oared boat (8.6 m), thwarts, tholes; in the bow the harpooner's
                  rest with two barbless spade-harpoons, a coiled walrus-hide line and two sealskin drogue floats
                  (the oars are oar_a, rowed by the game)
  oar_a           one oar (4.2 m) with its loom and blade; origin at the thole, blade along -Y (out to port)
  bearpen_a       Bersi's pen: a 12 x 9 m dry-stone pen 2.3 m high, a heavy oak gate, a chain post in the middle
                  with an iron ring and chain, straw bedding, a stone water trough
  tarboiler_a     a tar-boiler at the rope-walks: an iron cauldron on a stone fire-ring, a tripod, tar casks, a
                  ladle, the stones sooted (the game lays the smoke on it)
  stickchart_a    Ragnfríðr's sealskin chart on its frame (2.8 x 1.9 m): the isles inked on the hide, rune-sticks
                  pegged on it in clusters, a fresh pale cluster at Síldargrunn (Chapter IV's glimpse)
  hide_a          a wet ox-hide stretched on a pole frame, crews stand behind it (Hides and Straw)
  decoy_a         a straw-and-sailcloth "dragon" on poles: a long straw body, two sailcloth wings on a cross-pole
                  (it draws sparks; it does not breathe)
  dropspar_a      a drop-net spar: a moored log float with a 9 m spar and its block (the net hangs between two)
  curtainpost_a   a curtain post: a tall pole guyed on a rock, the anchor rope and its stake (the net-curtain hangs
                  between two)
  lurestake_a     the lure-ring's tether stake: a driven stake, a soft rope halter line (the seal pup's), floats
                  on the ring's buoy line

Original designs (STORY_BIBLE §13): nothing here pierces or cuts (the harpoon heads are rolled-edge spades with no
barb), no metal cage (the pen is stone and oak; the chain is the bear's tether only), the decoy is straw and cloth.
"""
import math
import random

import numpy as np
from mathutils import Vector, Matrix

from kit_geom import (V, MB, WOOD, GREY, STONE, TURF, GRASS, rock, board, log, sweep, prism, prof_rect, prof_circle,
                      frame_from, line_pts)
from kit_parts import barrel, ground_grass, flagstones, net_drape
from norse_parts import (ROPE, IRON, SOOT, OAK, SAIL, SAILRED, HIDE, THATCH, UP, StoneLib, Path, drystone_wall, rope, sag,
                         ring, lashing, beam, post, rubble, clamp)
import norse_parts as NP

_LIB = None


def LIB():
    global _LIB
    if _LIB is None:
        _LIB = StoneLib(seed=11)
    return _LIB


def finish(m, dress, ridgeH):
    return m, dress, dict(fire=None, smoke=None, door=None, ridgeH=round(ridgeH, 2))


# ---------------------------------------------------------------------------
# Hulls

def hull_pt(u, v, side, L, B, D, sheer, full=0.55):
    """A clinker hull's surface: u -1 (stern) .. 1 (bow), v 0 (keel) .. 1 (gunwale), side +-1."""
    w = max(0.0, 1 - abs(u) ** 2.2) ** full
    y = side * B / 2 * math.sin(v * math.pi / 2) * w
    z = D * (1 - math.cos(v * math.pi / 2)) * (0.6 + 0.4 * w) + sheer * abs(u) ** 2.6 * v
    return V((u * L / 2, y, z))


def ship_hull(mb, rng, L, B, D, strakes, sheer, mat=WOOD, stem_curl=0.6):
    """Overlapping strakes (real planks), the keel, the stem and stern posts rising and curling in."""
    for side in (-1, 1):
        for k in range(strakes):
            vc = (k + 0.5) / strakes
            n = 40
            pts, ups = [], []
            for i in range(n + 1):
                u = -0.99 + 1.98 * i / n
                p = hull_pt(u, vc, side, L, B, D, sheer)
                p2 = hull_pt(u, min(1.0, vc + 0.02), side, L, B, D, sheer)
                p1 = hull_pt(u, max(0.0, vc - 0.02), side, L, B, D, sheer)
                t = V((1, 0, 0))
                dv = (p2 - p1).normalized()
                nrm = t.cross(dv) * side
                if nrm.length < 1e-4:
                    nrm = V((0, side, 0))
                pts.append(p + nrm.normalized() * 0.02 * k)
                ups.append(nrm.normalized())
            wid = (hull_pt(0, (k + 1) / strakes, 1, L, B, D, sheer) - hull_pt(0, k / strakes, 1, L, B, D, sheer)).length * 1.15

            def pf(i, tt, wid=wid):
                u = -0.99 + 1.98 * tt
                f = max(0.16, max(0.0, 1 - abs(u) ** 2.2) ** 0.55)
                return [(a * f, b) for (a, b) in prof_rect(wid, 0.032, 0.006)]
            sweep(mb, pts, prof_rect(wid, 0.032, 0.006), mat, ups=ups, prof_fn=pf, rng=rng)
    kp = [hull_pt(-1.0 + 2.0 * i / 30, 0.0, 1, L, B, D, sheer) for i in range(31)]
    sweep(mb, kp, prof_rect(0.14, 0.22, 0.02), mat, rng=rng, up=V((0, 1, 0)))
    # the stems: rising from the keel's ends, curling in at the top
    for s in (-1, 1):
        a = hull_pt(s * 1.0, 0.0, 1, L, B, D, sheer)
        top = hull_pt(s * 1.0, 1.0, 1, L, B, D, sheer)
        pts = []
        for i in range(13):
            t = i / 12
            z = a.z + (top.z + 0.9 - a.z) * t
            x = a.x + s * (0.55 * math.sin(math.pi * 0.5 * t)) - s * stem_curl * max(0.0, t - 0.75) ** 2 * 6.0
            pts.append(V((x, 0.0, z)))
        sweep(mb, pts, prof_rect(0.16, 0.2, 0.02), mat, rng=rng, up=V((0, 1, 0)))
    return kp


def gunwale(mb, rng, L, B, D, sheer, mat=OAK):
    for side in (-1, 1):
        pts = [hull_pt(-0.97 + 1.94 * i / 30, 1.0, side, L, B, D, sheer) + V((0, 0, 0.04)) for i in range(31)]
        sweep(mb, pts, prof_rect(0.12, 0.1, 0.015), mat, rng=rng)


def thwarts(mb, rng, L, B, D, sheer, xs, z_off=-0.32, mat=GREY):
    for x in xs:
        u = x / (L / 2)
        p = hull_pt(u, 1.0, 1, L, B, D, sheer)
        y = abs(p.y) - 0.08
        beam(mb, V((x, -y, p.z + z_off)), V((x, y, p.z + z_off)), 0.24, 0.06, mat, rng)


# ---------------------------------------------------------------------------
# The square sail

def square_sail(mb, rng, mast_x, yard_z, width, drop, belly=0.9, stripes=True, yaw=0.0):
    """A square sail on its yard: wadmal cloths sewn vertically, every other one madder red, bellied forward, the
    foot sheeted to the hull's sides. The yard is a log across the mast."""
    R = Matrix.Rotation(yaw, 4, 'Z')
    hw = width / 2
    log(mb, R @ V((mast_x + 0.25, -hw - 0.5, yard_z)), R @ V((mast_x + 0.25, hw + 0.5, yard_z)), 0.12, OAK, rng, n=10, taper=0.2)
    cloths = 8
    nu, nv = 3, 12
    for c in range(cloths):
        mat = SAILRED if (stripes and c % 2 == 1) else SAIL
        y0 = -hw + width * c / cloths
        y1 = -hw + width * (c + 1) / cloths
        grid = []
        for j in range(nv + 1):
            t = j / nv                         # 0 head .. 1 foot
            row = []
            for i in range(nu + 1):
                y = y0 + (y1 - y0) * i / nu
                yy = y / hw
                # belly: forward bulge, deepest low-centre; the foot narrows a little toward the sheets
                bx = belly * math.sin(math.pi * min(1.0, t * 1.1)) * (1 - 0.55 * yy * yy)
                z = yard_z - 0.15 - drop * t
                row.append(R @ V((mast_x + 0.35 + bx, y * (1 - 0.06 * t), z)))
            grid.append(row)
        for j in range(nv):
            for i in range(nu):
                a, b, cc, d = grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]
                ia, ib, ic, idd = mb.v(a), mb.v(b), mb.v(cc), mb.v(d)
                uv = ((i / nu, j / nv), ((i + 1) / nu, j / nv), ((i + 1) / nu, (j + 1) / nv), (i / nu, (j + 1) / nv))
                mb.face((ia, ib, ic, idd), uv, mat)
                mb.face((idd, ic, ib, ia), tuple(reversed(uv)), mat)
        # the seams: a rope edge down each seam
    for c in range(cloths + 1):
        y = -hw + width * c / cloths
        pts = []
        for j in range(nv + 1):
            t = j / nv
            yy = y / hw
            bx = belly * math.sin(math.pi * min(1.0, t * 1.1)) * (1 - 0.55 * yy * yy)
            pts.append(R @ V((mast_x + 0.36 + bx, y * (1 - 0.06 * t), yard_z - 0.15 - drop * t)))
        rope(mb, pts, 0.012, rng, sides=4)
    return R @ V((mast_x + 0.35, -hw * 0.94, yard_z - 0.15 - drop)), R @ V((mast_x + 0.35, hw * 0.94, yard_z - 0.15 - drop))


def knarr(rng, kind):
    m, dress = MB(), MB()
    L, B, D, sheer = 16.5, 4.6, 1.95, 1.25
    ship_hull(m, rng, L, B, D, 11, sheer, stem_curl=0.45)
    gunwale(m, rng, L, B, D, sheer)
    # ribs inside (seen over the gunwale)
    for x in np.arange(-L / 2 + 1.6, L / 2 - 1.4, 0.9):
        u = x / (L / 2)
        pts = [hull_pt(u, v, 1, L, B, D, sheer) - V((0, 0.05, 0)) for v in np.linspace(0.08, 0.98, 7)]
        pts_l = [V((p.x, -p.y, p.z)) for p in reversed(pts)]
        sweep(m, pts_l + pts, prof_rect(0.1, 0.1, 0.01), OAK, rng=rng, up=V((1, 0, 0)))
    # half-decks fore and aft at 0.45 below the gunwale, the open hold between
    for (xa, xb) in ((-L / 2 + 1.3, -3.2), (3.6, L / 2 - 1.3)):
        for x in np.arange(xa, xb, 0.28):
            u = x / (L / 2)
            p = hull_pt(u, 0.92, 1, L, B, D, sheer)
            board(m, V((x, -abs(p.y) + 0.1, p.z - 0.4)), V((x, abs(p.y) - 0.1, p.z - 0.4)), 0.26, 0.04, GREY, rng=rng, up=UP)
    # the hold's floor (ceiling planks) and the mast-step
    for x in np.arange(-3.0, 3.4, 0.3):
        u = x / (L / 2)
        p = hull_pt(u, 0.45, 1, L, B, D, sheer)
        board(m, V((x, -abs(p.y) + 0.05, p.z)), V((x, abs(p.y) - 0.05, p.z)), 0.28, 0.035, WOOD, rng=rng, up=UP)
    mast_x = 0.6
    top = 12.5
    log(m, V((mast_x, 0, 0.2)), V((mast_x, 0, top)), 0.17, OAK, rng, n=12, taper=0.35)
    # shrouds to the gunwales (three a side), a forestay and a backstay
    for side in (-1, 1):
        for dx in (-1.6, -0.6, 0.6):
            u = (mast_x + dx) / (L / 2)
            g = hull_pt(u, 1.0, side, L, B, D, sheer)
            rope(m, [V((mast_x, 0, top - 0.6)), g + V((0, 0, 0.05))], 0.014, rng, sides=4)
    for s in (-1, 1):
        stem = hull_pt(s * 0.97, 1.0, 1, L, B, D, sheer)
        rope(m, [V((mast_x, 0, top - 0.3)), V((stem.x, 0, stem.z + 0.4))], 0.016, rng, sides=4)
    # the sail set, sheeted to the gunwales aft
    fl, fr = square_sail(m, rng, mast_x, top - 1.0, 9.2, 6.6, belly=1.1, stripes=True)
    for f, side in ((fl, -1), (fr, 1)):
        g = hull_pt(-0.25, 1.0, side, L, B, D, sheer)
        rope(m, [f, g + V((0, 0, 0.08))], 0.014, rng, sides=4)
    # the steering oar on the starboard quarter (+Y aft)
    q = hull_pt(-0.78, 1.0, 1, L, B, D, sheer)
    log(m, q + V((0, 0.15, 0.6)), q + V((-0.6, 0.45, -1.9)), 0.09, OAK, rng, n=8, taper=0)
    board(m, q + V((-0.45, 0.4, -1.3)), q + V((-0.75, 0.5, -2.3)), 0.38, 0.06, OAK, rng=rng, up=V((0, 1, 0)))
    if kind == 'net':
        # the net-pen in the hold: a wattle pen of hurdles round the mast's foot
        for x0, x1, y in ((-2.6, 2.2, -1.25), (-2.6, 2.2, 1.25)):
            for x in np.arange(x0, x1 + 0.01, 0.45):
                log(m, V((x, y, 0.8)), V((x, y, 1.9)), 0.03, WOOD, rng, n=6, taper=0)
            for z in (1.05, 1.35, 1.65):
                log(m, V((x0, y, z)), V((x1, y, z)), 0.018, GREY, rng, n=5, taper=0, wobble=0.03)
        # net piles and floats in the hold
        for k in range(3):
            c = V((-1.8 + k * 1.7, (rng.random() - 0.5) * 1.2, 1.05))
            sweep(m, [c - V((0.5, 0, 0)), c + V((0.5, 0, 0))], prof_circle(0.38, 10, rng, 0.3, ry=0.22), ROPE, rng=rng)
        # two drop-net spars a side, rigged out over the beam, the nets furled along them
        for side in (-1, 1):
            for x in (-4.6, 5.0):
                u = x / (L / 2)
                g = hull_pt(u, 1.0, side, L, B, D, sheer)
                tip = g + V((0.4, side * 5.2, 2.4))
                log(m, g + V((0, -side * 0.2, 0.1)), tip, 0.08, OAK, rng, n=8, taper=0.3)
                rope(m, [tip, V((mast_x, 0, top - 2.5))], 0.012, rng, sides=4)
                pts = [g.lerp(tip, 0.25 + 0.7 * t) + V((0, 0, -0.12 - 0.05 * math.sin(math.pi * t))) for t in np.linspace(0, 1, 8)]
                sweep(m, pts, prof_circle(0.16, 8, rng, 0.35), ROPE, rng=rng)
    else:
        # casks, bales and crates for Kaupangr's depot run
        for k in range(9):
            x = -2.7 + (k % 5) * 1.25 + (0.2 if k >= 5 else 0)
            y = -0.9 if k < 5 else 0.9
            barrel(m, V((x, y + (rng.random() - 0.5) * 0.2, 1.0)), rng, r=0.36, h=0.9)
        for k in range(4):
            c = V((-2.2 + k * 1.4, 0.0, 1.05))
            beam(m, c, c + V((0.9, 0, 0)), 0.7, 0.55, GREY, rng)
        for k in range(3):
            c = V((4.6 + k * 0.9, (rng.random() - 0.5) * 1.5, 1.45))
            sweep(m, [c - V((0.4, 0, 0)), c + V((0.4, 0, 0))], prof_circle(0.33, 10, rng, 0.2, ry=0.26), SAIL, rng=rng)
    # oar-holes' shutters along the top strake and a few oars stowed along the deck
    for side in (-1, 1):
        for x in (-5.2, -4.2, 4.0, 5.0):
            u = x / (L / 2)
            p = hull_pt(u, 0.93, side, L, B, D, sheer)
            ring(m, p + V((0, side * 0.03, 0)), (0, 1, 0), 0.07, 0.015, rng, n=8)
    for k in range(3):
        log(m, V((-6.6, -0.6 + k * 0.3, 1.9)), V((-2.8, -0.55 + k * 0.3, 1.95)), 0.04, GREY, rng, n=6, taper=0)
    return finish(m, dress, top)


def knarr_a(rng):
    """The net-knarr: the Tíund's net ship (drop-net spars rigged, the net-pen in the hold, the sail set)."""
    return knarr(rng, 'net')


def knarr_b(rng):
    """The supply knarr: Kaupangr to Ketill, the doctrines' gear and news in its hold (casks, crates, bales)."""
    return knarr(rng, 'supply')


def sexaering_a(rng):
    """The harpoon færing: a six-oared clinker boat, 8.6 m, the harpooner's rest and the drogues in the bow (+X)."""
    m, dress = MB(), MB()
    L, B, D, sheer = 8.6, 2.0, 0.78, 0.55
    ship_hull(m, rng, L, B, D, 6, sheer, stem_curl=0.25)
    gunwale(m, rng, L, B, D, sheer)
    thwarts(m, rng, L, B, D, sheer, (-2.2, -0.7, 0.8, 2.3), z_off=-0.26)
    # tholes (the oars pivot here: the game reads x of each pair from the stats: -1.45, 0.05, 1.55)
    for x in (-1.45, 0.05, 1.55):
        u = x / (L / 2)
        for side in (-1, 1):
            g = hull_pt(u, 1.0, side, L, B, D, sheer)
            log(m, g + V((0, 0, 0.05)), g + V((0, 0, 0.26)), 0.03, OAK, rng, n=6, taper=0.1)
            ring(m, g + V((0.05, 0, 0.16)), (1, 0, 0), 0.05, 0.012, rng, n=8)
    # the harpooner's rest in the bow: a crotch, two harpoons on it (rolled-edge spade heads, no barb), the line
    bow = hull_pt(0.82, 1.0, 1, L, B, D, sheer)
    crotch = V((bow.x - 0.15, 0.0, bow.z + 0.25))
    for side in (-1, 1):
        beam(m, V((crotch.x, side * 0.12, crotch.z - 0.55)), V((crotch.x, side * 0.05, crotch.z + 0.1)), 0.05, 0.05, OAK, rng)
    for k in range(2):
        a = V((crotch.x + 0.4, -0.06 + 0.12 * k, crotch.z + 0.08))
        b = V((crotch.x - 2.6, -0.1 + 0.2 * k, crotch.z - 0.35))
        log(m, a, b, 0.025, OAK, rng, n=6, taper=0)
        # the head: a flat, rounded iron spade with rolled edges (it tangles, it cannot cut)
        hd = a + (a - b).normalized() * 0.05
        prism(m, [(0.0, -0.05), (0.16, -0.06), (0.24, 0.0), (0.16, 0.06), (0.0, 0.05)], frame_from(hd, (a - b).normalized(), V((0, 1, 0))), 0.014, IRON, rng)
    # the coiled walrus-hide line in a tub, two sealskin drogue floats
    tub = V((bow.x - 1.3, 0.25, bow.z - 0.55))
    barrel(m, tub, rng, r=0.28, h=0.32)
    for k in range(5):
        ring(m, tub + V((0, 0, 0.3 + 0.025 * k)), (0, 0, 1), 0.22 - 0.012 * k, 0.012, rng, n=12)
    for k, y in enumerate((-0.45, -0.1)):
        c = V((bow.x - 2.0 - 0.6 * k, y, bow.z - 0.45))
        sweep(m, [c - V((0.32, 0, 0)), c + V((0.32, 0, 0))], prof_circle(0.2, 10, rng, 0.15), HIDE, rng=rng,
              prof_fn=lambda i, t: [(a * (0.6 + 0.4 * math.sin(math.pi * t)), b * (0.6 + 0.4 * math.sin(math.pi * t))) for (a, b) in prof_circle(0.2, 10)])
        ring(m, c + V((0.33, 0, 0)), (1, 0, 0), 0.06, 0.012, rng, n=8)
    # the steering oar
    q = hull_pt(-0.86, 1.0, 1, L, B, D, sheer)
    log(m, q + V((0, 0.1, 0.4)), q + V((-0.5, 0.3, -0.9)), 0.05, OAK, rng, n=6, taper=0)
    board(m, q + V((-0.35, 0.25, -0.5)), q + V((-0.55, 0.32, -1.0)), 0.24, 0.04, OAK, rng=rng, up=V((0, 1, 0)))
    return finish(m, dress, D + sheer + 0.9)


def oar_a(rng):
    """One oar: 4.2 m, origin at the thole, the loom inboard (+Y), the blade outboard (-Y): rotate about X to row."""
    m, dress = MB(), MB()
    log(m, V((0, 1.05, 0)), V((0, -2.6, 0)), 0.035, OAK, rng, n=8, taper=0.1)
    board(m, V((0, -2.5, 0)), V((0, -3.15, 0)), 0.16, 0.025, OAK, rng=rng, up=V((1, 0, 0)), taper=-0.25)
    log(m, V((0, 1.05, 0)), V((0, 1.3, 0)), 0.028, GREY, rng, n=6, taper=0)
    return finish(m, dress, 0.2)


# ---------------------------------------------------------------------------
# Ketill's works

def bearpen_a(rng):
    """Bersi's pen: dry stone, 12 x 9 m, 2.3 m high, an oak gate (+X), the chain post, straw, a trough."""
    m, dress = MB(), MB()
    lib = LIB()
    hx, hy = 6.0, 4.5
    gate = 1.6
    corners = [V((hx, gate / 2 + 0.4, 0)), V((hx, hy, 0)), V((-hx, hy, 0)), V((-hx, -hy, 0)), V((hx, -hy, 0)), V((hx, -gate / 2 - 0.4, 0))]
    path = Path(NP.resample(corners, 0.25), closed=False)
    drystone_wall(m, lib, path, rng, 2.3, 1.1, 0.75, faces=(1, -1), course=(0.22, 0.36), length=(0.4, 0.9), depth=0.4, top=None, cheeks=True)
    # gate: two great posts, a braced plank gate barred with a beam in iron staples
    for sy in (-1, 1):
        post(m, (hx, sy * (gate / 2 + 0.25)), 0.0, 2.7, 0.34, OAK, rng)
    for k in range(7):
        y = -gate / 2 + 0.12 + k * (gate - 0.24) / 6
        beam(m, V((hx + 0.15, y, 0.12)), V((hx + 0.15, y, 2.3)), 0.2, 0.08, OAK, rng, up=V((1, 0, 0)))
    for z in (0.5, 1.2, 1.9):
        beam(m, V((hx + 0.28, -gate / 2, z)), V((hx + 0.28, gate / 2, z)), 0.22, 0.08, OAK, rng, up=V((1, 0, 0)))
    beam(m, V((hx + 0.45, -gate / 2 - 0.4, 1.4)), V((hx + 0.45, gate / 2 + 0.4, 1.4)), 0.2, 0.2, OAK, rng)
    # the chain post: an oak post with an iron ring; the chain lies in a curve on the straw
    post(m, (0.0, 0.0), 0.0, 1.6, 0.4, OAK, rng)
    ring(m, V((0.22, 0, 1.1)), (1, 0, 0), 0.1, 0.022, rng, n=12, sides=6, mat=IRON)
    for k in range(18):
        t = k / 17
        p = V((0.3 + 2.2 * t, 0.9 * math.sin(math.pi * t * 1.3), 0.06 + 1.0 * (1 - t) ** 3))
        ring(m, p, (1 if k % 2 else 0, 0 if k % 2 else 1, 0.3), 0.07, 0.016, rng, n=8, sides=5, mat=IRON)
    # straw bedding, a trough, gnawed bones and a scuffed track along the wall (he paces)
    for k in range(60):
        c = V(((rng.random() - 0.5) * 6.0, (rng.random() - 0.5) * 4.8 + 1.2, 0.0))
        log(m, c, c + V((rng.random() - 0.5, rng.random() - 0.5, 0.02)).normalized() * 0.6, 0.012, THATCH, rng, n=4, taper=0)
    lib.put(m, lib.pick(rng, 'block', True), Matrix.Translation((-4.4, -3.2, 0.25)), (1.6, 0.8, 0.5), STONE, rng)
    flagstones(m, V((0, 0, 0)), 1.6, rng, size=0.6)
    rubble(dress, lib, (hx + 2.0, 0, 0), 2.5, 8, rng, 0.12, 0.3)
    return finish(m, dress, 2.7)


def tarboiler_a(rng):
    """A tar-boiler at the rope-walk: an iron cauldron on a ring of sooted stones, a tripod, casks, a ladle."""
    m, dress = MB(), MB()
    lib = LIB()
    for k in range(11):
        a = 2 * math.pi * k / 11
        lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((math.cos(a) * 1.0, math.sin(a) * 1.0, 0.22)) @ Matrix.Rotation(a, 4, 'Z'),
                (0.55, 0.42, 0.5), SOOT, rng)
    # the cauldron: a wide iron pot, rim and lugs, black with tar
    prof = [(0.0, 0.25)] + [(0.82 * math.sin(math.pi * 0.5 * t) + 0.02, 0.25 + 0.75 * t) for t in np.linspace(0.08, 1.0, 9)]
    pts = []
    rings_ = []
    for (r, z) in prof:
        rings_.append([V((math.cos(2 * math.pi * k / 20) * r, math.sin(2 * math.pi * k / 20) * r, z)) for k in range(20)])
    for j in range(len(rings_) - 1):
        for k in range(20):
            a, b = rings_[j][k], rings_[j][(k + 1) % 20]
            c, d = rings_[j + 1][(k + 1) % 20], rings_[j + 1][k]
            ia, ib, ic, idd = m.v(a), m.v(b), m.v(c), m.v(d)
            m.face((ia, ib, ic, idd), ((0, 0), (1, 0), (1, 1), (0, 1)), IRON)
            m.face((idd, ic, ib, ia), ((0, 1), (1, 1), (1, 0), (0, 0)), IRON)
    ring(m, V((0, 0, 1.0)), (0, 0, 1), 0.85, 0.035, rng, n=24, sides=6, mat=IRON)
    # the tar: a black disc inside
    disc = [m.v(V((math.cos(2 * math.pi * k / 20) * 0.78, math.sin(2 * math.pi * k / 20) * 0.78, 0.9))) for k in range(20)]
    m.face(tuple(disc), tuple((0.5 + 0.5 * math.cos(2 * math.pi * k / 20), 0.5 + 0.5 * math.sin(2 * math.pi * k / 20)) for k in range(20)), SOOT)
    for a in (0.0, math.pi):
        ring(m, V((math.cos(a) * 0.9, math.sin(a) * 0.9, 0.95)), (math.sin(a), -math.cos(a), 0), 0.1, 0.02, rng, n=8, mat=IRON)
    # tripod and the stirring pole
    top = V((0, 0, 3.1))
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.3
        log(m, V((math.cos(a) * 1.7, math.sin(a) * 1.7, 0.0)), top, 0.07, OAK, rng, n=8, taper=0.2)
    lashing(m, top - V((0, 0, 0.15)), (0, 0, 1), 0.1, rng, turns=4)
    log(m, V((0.3, 0.1, 0.95)), V((1.6, 0.7, 2.6)), 0.03, OAK, rng, n=6, taper=0)
    for k in range(3):
        barrel(m, V((2.4 + 0.75 * k, -1.2 + 0.3 * k, 0)), rng, r=0.34, h=0.85)
    rubble(dress, lib, (0, 0, 0), 3.0, 10, rng, 0.1, 0.25)
    return finish(m, dress, 3.2)


def stickchart_a(rng):
    """Ragnfríðr's chart: a sealskin stretched on a frame, the isles drawn on it in soot, rune-sticks pegged in
    clusters where he was seen; a fresh, pale cluster at Síldargrunn. Faces +X; 2.8 x 1.9 m, foot at 0.5 m."""
    m, dress = MB(), MB()
    W_, H_ = 2.8, 1.9
    z0 = 0.55
    # frame (oak) and the hide (laced to it)
    for y in (-W_ / 2 - 0.1, W_ / 2 + 0.1):
        beam(m, V((0, y, 0.0)), V((0, y, z0 + H_ + 0.15)), 0.12, 0.12, OAK, rng, up=V((1, 0, 0)))
    for z in (z0 - 0.08, z0 + H_ + 0.08):
        beam(m, V((0, -W_ / 2 - 0.15, z)), V((0, W_ / 2 + 0.15, z)), 0.1, 0.1, OAK, rng)
    n = 14
    grid_ = [[m.v(V((0.08 + 0.015 * math.sin(math.pi * i / n) * math.sin(math.pi * j / n), -W_ / 2 + W_ * i / n, z0 + H_ * j / n)))
              for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            m.face((grid_[j][i], grid_[j][i + 1], grid_[j + 1][i + 1], grid_[j + 1][i]),
                   ((i / n, j / n), ((i + 1) / n, j / n), ((i + 1) / n, (j + 1) / n), (i / n, (j + 1) / n)), HIDE)
    for k in range(12):  # lacing to the frame
        y = -W_ / 2 + W_ * k / 11
        rope(m, [V((0.08, y, z0 + H_ - 0.02)), V((0.02, y, z0 + H_ + 0.08))], 0.006, rng, sides=4)
        rope(m, [V((0.08, y, z0 + 0.02)), V((0.02, y, z0 - 0.08))], 0.006, rng, sides=4)
    # the isles (world metres scaled onto the hide: x east -> chart -y .. +y; y south -> chart z down)
    S = 6.3e-5                                   # 38 km of sea across 2.4 m of hide

    def at(x, y):
        return V((0.1, x * S, z0 + H_ * 0.5 - (y - 4600.0) * S))
    isles = {'vardey': (0, -3600, 1500), 'lundr': (4300, 7000, 1200), 'hagey': (-2200, 9800, 1600), 'ketill': (13100, 17300, 1500),
             'kistan': (-17900, 11000, 900), 'varpa': (11500, 10200, 900), 'mavastakkr': (8700, 10900, 500), 'saetrey': (-11000, 8600, 1400),
             'skarfasker': (11800, -8200, 900), 'kaupangr': (17600, -5300, 1300), 'lyngey': (-15500, 8000, 1100)}
    for name, (x, y, r) in isles.items():
        pts = []
        for k in range(15):
            a = 2 * math.pi * k / 14
            rr = 1.7 * r * (1 + 0.25 * math.sin(3 * a + len(name)) + 0.12 * math.cos(5 * a))
            pts.append(at(x + math.cos(a) * rr, y + math.sin(a) * rr))
        sweep(m, pts + [pts[0]], prof_rect(0.014, 0.006, 0.0), SOOT, rng=rng, cap0=False, cap1=False)
    # sticks: pegged clusters (old: grey; the fresh cluster at the Shoal: pale new wood)
    clusters = [((0, -3000), 14, GREY), ((4300, 7000), 22, GREY), ((-2200, 9800), 6, GREY), ((9360, 10440), 26, OAK), ((8700, 10900), 9, GREY)]
    for (cx, cy), cnt, mat in clusters:
        c = at(cx, cy)
        for k in range(cnt):
            a = rng.random() * 2 * math.pi
            r = 0.02 + 0.07 * math.sqrt(rng.random())
            p = c + V((0.01, math.cos(a) * r, math.sin(a) * r))
            tilt = V((0.0, (rng.random() - 0.5) * 0.6, -1.0)).normalized()
            board(m, p, p + V((0.06, 0, 0)) + tilt * 0.12, 0.016, 0.01, mat, rng=rng, seg_len=1.0, up=V((0, 1, 0)), chamfer=0.002)
            log(m, p, p - V((0.04, 0, 0)), 0.005, IRON, rng, n=4, taper=0)
    return finish(m, dress, z0 + H_ + 0.2)


def hide_a(rng):
    """A wet ox-hide on a pole frame (2.6 x 1.9 m), leaning into the wind on two props; crews shelter behind (+X is the
    face that takes the spark)."""
    m, dress = MB(), MB()
    for y in (-1.4, 1.4):
        log(m, V((0.2, y, 0.0)), V((-0.2, y, 2.4)), 0.06, OAK, rng, n=8, taper=0.1)
        log(m, V((-1.4, y * 0.9, 0.0)), V((-0.15, y, 1.9)), 0.045, OAK, rng, n=6, taper=0.1)
    log(m, V((-0.18, -1.5, 2.3)), V((-0.18, 1.5, 2.3)), 0.05, OAK, rng, n=8, taper=0)
    n = 10
    grid_ = [[m.v(V((0.12 - 0.36 * (j / n) + 0.05 * math.sin(math.pi * i / n) * (1 - j / n) - 0.02 * math.sin(math.pi * j / n),
                     -1.3 + 2.6 * i / n * (1 - 0.04 * math.sin(math.pi * j / n)), 2.25 - 1.95 * j / n))) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            a, b, c, d = grid_[j][i], grid_[j][i + 1], grid_[j + 1][i + 1], grid_[j + 1][i]
            m.face((a, b, c, d), ((0, 0), (1, 0), (1, 1), (0, 1)), HIDE)
            m.face((d, c, b, a), ((0, 1), (1, 1), (1, 0), (0, 0)), HIDE)
    for k in range(7):
        y = -1.3 + 2.6 * k / 6
        rope(m, [V((0.12, y, 2.25)), V((-0.18, y * 1.08, 2.3))], 0.008, rng, sides=4)
    barrel(m, V((-1.0, 0.9, 0)), rng, r=0.3, h=0.7)   # the water to wet it
    return finish(m, dress, 2.5)


def decoy_a(rng):
    """A straw-and-sailcloth decoy of him on poles (about 9 m long, 13 m across the 'wings'): a bound straw body and
    neck, a sailcloth wing on each side of a cross-pole, a sailcloth tail; it stands on three poles. It does not breathe."""
    m, dress = MB(), MB()
    zb = 3.2
    for x in (-2.5, 0.0, 2.6):
        log(m, V((x, 0, 0)), V((x, 0, zb - 0.1)), 0.08, OAK, rng, n=8, taper=0.1)
    body = [V((-4.6 + 9.2 * t, 0.0, zb + 0.4 * math.sin(math.pi * t) + 0.9 * max(0.0, t - 0.75) ** 1.5 * 3)) for t in np.linspace(0, 1, 16)]
    sweep(m, body, prof_circle(0.55, 10, rng, 0.25), THATCH, rng=rng,
          prof_fn=lambda i, t: [(a * (0.35 + 0.75 * math.sin(math.pi * min(1.0, t * 1.15))), b * (0.35 + 0.75 * math.sin(math.pi * min(1.0, t * 1.15))))
                                for (a, b) in prof_circle(0.55, 10)])
    for t in np.linspace(0.05, 0.95, 12):
        ring(m, body[0].lerp(body[-1], t) + V((0, 0, 0.2 * math.sin(math.pi * t))), (1, 0, 0), 0.4 * math.sin(math.pi * t) + 0.15, 0.015, rng, n=10)
    log(m, V((0.6, -6.5, zb + 0.6)), V((0.6, 6.5, zb + 0.6)), 0.05, OAK, rng, n=8, taper=0)
    for side in (-1, 1):
        n = 8
        for i in range(n):
            y0 = side * (0.4 + 6.0 * i / n)
            y1 = side * (0.4 + 6.0 * (i + 1) / n)
            ch0 = 2.4 * (1 - i / n) + 0.6
            ch1 = 2.4 * (1 - (i + 1) / n) + 0.6
            a, b = V((0.6, y0, zb + 0.6)), V((0.6, y1, zb + 0.6))
            c, d = V((0.6 - ch1, y1 * 0.95, zb + 0.2)), V((0.6 - ch0, y0 * 0.95, zb + 0.2))
            ia, ib, ic, idd = m.v(a), m.v(b), m.v(c), m.v(d)
            m.face((ia, ib, ic, idd), ((0, 0), (1, 0), (1, 1), (0, 1)), SAIL)
            m.face((idd, ic, ib, ia), ((0, 1), (1, 1), (1, 0), (0, 0)), SAIL)
    tail = [V((-4.6, 0, zb)), V((-6.5, 0.0, zb - 0.4))]
    ia, ib, ic = m.v(tail[0] + V((0, 0.5, 0))), m.v(tail[0] + V((0, -0.5, 0))), m.v(tail[1])
    m.face((ia, ib, ic), ((0, 0), (1, 0), (0.5, 1)), SAIL)
    m.face((ic, ib, ia), ((0.5, 1), (1, 0), (0, 0)), SAIL)
    for k in range(4):
        rope(m, sag(V((-2.5 + k * 1.7, 0, zb)), V((-2.5 + k * 1.7, (1 if k % 2 else -1) * 4.0, 0.0)), 0.3, 8), 0.01, rng, sides=4)
    return finish(m, dress, zb + 1.5)


def dropspar_a(rng):
    """A drop-net spar: a moored float (lashed logs) carrying a 9 m spar with a block at its head (+X leans toward the
    partner); origin at the float on the water. The net hangs between two of these (drawn by the game)."""
    m, dress = MB(), MB()
    for y in (-0.45, 0.0, 0.45):
        log(m, V((-1.6, y, 0.05)), V((1.6, y, 0.08)), 0.22, OAK, rng, n=10, taper=0.05)
    for x in (-1.2, 1.2):
        lashing(m, V((x, 0, 0.1)), (0, 1, 0), 0.25, rng, turns=3)
    log(m, V((0, 0, 0.2)), V((1.2, 0, 9.0)), 0.11, OAK, rng, n=10, taper=0.4)
    ring(m, V((1.2, 0, 8.9)), (0, 1, 0), 0.12, 0.03, rng, n=10, sides=5)
    rope(m, [V((1.2, 0, 8.9)), V((-1.5, 0, 0.3))], 0.015, rng, sides=4)
    rope(m, sag(V((-1.6, 0, 0.1)), V((-4.0, 0, -2.0)), 0.3, 8), 0.02, rng, sides=4)   # the mooring
    return finish(m, dress, 9.2)


def curtainpost_a(rng):
    """A curtain post: a 14 m pole stepped in a cairn of rocks, guyed three ways, a block at its head for the curtain's
    head-rope (+X toward the partner across the gap), the anchor rope to a stake."""
    m, dress = MB(), MB()
    lib = LIB()
    for k in range(9):
        a = 2 * math.pi * k / 9
        lib.put(m, lib.pick(rng, 'round', True), Matrix.Translation((math.cos(a) * 0.8, math.sin(a) * 0.8, 0.25)), (0.6, 0.5, 0.5), STONE, rng)
    log(m, V((0, 0, 0)), V((0.1, 0, 14.0)), 0.16, OAK, rng, n=10, taper=0.45)
    ring(m, V((0.15, 0, 13.7)), (0, 1, 0), 0.14, 0.03, rng, n=10, sides=5)
    for k in range(3):
        a = math.pi + (k - 1) * 0.9
        g = V((math.cos(a) * 6.0, math.sin(a) * 6.0, 0.1))
        rope(m, [V((0.1, 0, 13.4)), g], 0.014, rng, sides=4)
        log(m, g, g + V((0, 0, 0.6)), 0.06, OAK, rng, n=6, taper=0)
    return finish(m, dress, 14.2)


def lurestake_a(rng):
    """The lure-ring's tether stake: a driven oak stake, a soft rope halter line; the ring's buoy floats, a few."""
    m, dress = MB(), MB()
    log(m, V((0, 0, -0.3)), V((0.03, 0, 0.9)), 0.06, OAK, rng, n=8, taper=0.2)
    ring(m, V((0.03, 0, 0.7)), (0, 0, 1), 0.08, 0.018, rng, n=10)
    rope(m, sag(V((0.05, 0, 0.7)), V((3.5, 0.3, 0.1)), 0.25, 10), 0.014, rng, sides=5)
    for k in range(5):
        c = V((-1.5 - 1.2 * k, 0.6 * math.sin(k), 0.1))
        sweep(m, [c - V((0.15, 0, 0)), c + V((0.15, 0, 0))], prof_circle(0.12, 8), HIDE, rng=rng)
    rope(m, [V((-1.5 - 1.2 * k, 0.6 * math.sin(k), 0.1)) for k in range(5)], 0.008, rng, sides=4)
    return finish(m, dress, 1.0)


TIUND_RECIPES = {
    'knarr_a': knarr_a,
    'knarr_b': knarr_b,
    'sexaering_a': sexaering_a,
    'oar_a': oar_a,
    'bearpen_a': bearpen_a,
    'tarboiler_a': tarboiler_a,
    'stickchart_a': stickchart_a,
    'hide_a': hide_a,
    'decoy_a': decoy_a,
    'dropspar_a': dropspar_a,
    'curtainpost_a': curtainpost_a,
    'lurestake_a': lurestake_a,
}
TIUND_VIEW = {'knarr_a': dict(margin=1.05), 'knarr_b': dict(margin=1.05), 'oar_a': dict(margin=1.3), 'stickchart_a': dict(az=-20.0, el=5.0, margin=1.2)}
