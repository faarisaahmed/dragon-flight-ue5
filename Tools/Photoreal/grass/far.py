"""The grass surface of the land material, from the gaps between the blades at one's feet to a hill 5 km off.   One line in a landscape material:

    col, rough, normal = far.sward(NT(m), bpy, col, rough, normal, sun=(x, y, z), planted=56.)

col, rough, normal: the sockets the land material had before. They are changed only where grass grows (lowland.py's own weights); heather, bog, scree, sand, snow and rock keep theirs.
What it adds (every map has mean 1, so the colour of a hill stays what it was):
  1  base    0 to 28 m, gone at 56: dark straw, moss and earth between the standing clumps (1.6 m tile). It fades as the clumps are culled.
  2  fine    a planted sward from above (4 m), to 160 m
  3  nap     tussocks, tufts, old growth, sheep paths (24 m), laid twice by patches, turned 63 degrees; over it lumps of 5 to 10 m (the same map at 86 m). Both strong in some patches of 40 to 90 m, faint in others, and 45 % weaker
             when looked down on (N.V over .7) from beyond 120 m: from there grass hides its own lumps
  4  brae    on slopes over 17 degrees: the steps that sheep and frost tread along the contour, dark under each lip (48 m), turned to the fall of the slope; in patches of 20 to 80 m, with the nap between them: everywhere, they lay on the hill like the scales of a fish
  5  hues    yellow, blue and brown grass in patches of 7, 40 and 260 m; wetter hollows greener, dry knolls straw
  6  view    looking down into a sward one sees its dark gaps, looking along it only lit tips: measured on the planted field (field.json), .68 : .85 : 1.49 at 90, 45 and 15 degrees
  7  sun     against a low sun light comes through the blades
  8  floors  where heather is planted (to 28 m, gone at 56) brown litter lies under it, not the colour of its flowers; black wet peat in the bottom of a drain"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal", "Plants", "textures")
SCALE = .36                                                                                 # a _diff map holds colour / mean x this, linear
BASE = (.028, .027, .0115)                                                                  # linear, the mean of the base map
P = dict(fine=.75, nap=1.0, brae=1.0, hue=.36, view=.62, sun=.55, bump=.95, deep=.50, rest=.55, steep=.45)   # strengths; view: how much of the measured curve; rest: how much of the old material's own light and dark stays; steep: how much of the nap goes when one looks down on it from afar
PEAT, HEATH = (.011, .0085, .006), (.020, .0150, .0098)                                      # the wet bottom of a drain; litter and roots under standing heather


def tile(n):
    f = os.path.join(HERE, "maps.json"); return json.load(open(f))[n]["tile_m"] if os.path.exists(f) else dict(pl_sward_base=1.6, pl_sward_fine=4., pl_sward_nap=24., pl_sward_brae=48.)[n]


def sward(t, bpy, col, rough, normal, sun=None, planted=56., P=P, apart=False, lean=False):
    """apart: -> how much of it is grass, and the grass alone, for a surface of its own (scenes/kit.py over()); else the two already mixed. lean: without the lumps of 5 to 10 m, where the material holds much else already (kit.py with the former paths)"""
    import fx
    import lowland
    c = fx.Nodes(t, bpy); X = lambda v, vec=False: fx.X(c, v, vec); geo = t.new("ShaderNodeNewGeometry"); s = t.new("ShaderNodeSeparateXYZ"); t.link(geo.outputs["Position"], s.inputs[0]); x, y, z = (X(q) for q in s.outputs)  # noqa: E731
    bn = t.new("ShaderNodeAttribute"); bn.attribute_name = "bn"; N = t.vec("NORMALIZE", t.mix(bn.outputs["Alpha"], geo.outputs["Normal"], bn.outputs["Vector"])); q = t.new("ShaderNodeSeparateXYZ"); t.link(N, q.inputs[0]); ax, ay, nz = X(q.outputs[0]), X(q.outputs[1]), c.max(X(q.outputs[2]), .05)
    slope = c.sqrt(c.max(1. - nz * nz, 0.)) / nz; dist = X(t.new("ShaderNodeCameraData").outputs["View Distance"]); G = lowland.low(c, x, y, z, slope, dist, surface="tint"); one = lambda k: 1. - c.sat(G[k])  # noqa: E731
    k0 = c.ramp(dist, planted, planted * .5) if planted else c.X(0.); hea = c.sat(G["heath"]) * k0; slit = G["lip"] * (1. - G["river"])
    steep = lowland.SIDE and not lowland.FLAT
    w = (1. - G["scar"] * .9) * c.max(one("heath") * (1. - G["bog"] * .75), hea * (1. - G["bog"] * .5)) * (1. - G["stony"] * .8) * one("beach") * one("cover") * one("hag") * (1. - G["lip"] * G["river"])
    if steep:                                                                                            # the same maps, from the side the ground faces; flat ground takes them from above as before
        u, v, unturn = lowland.sides(t, c, x, y, z, N)
    else:
        u, v, unturn = x, y, None
    f = lambda n, e: os.path.join(TEX, f"pl_sward_{n}_{e}_2k.jpg")  # noqa: E731
    K = os.path.join(lowland.GR, "Rock", "T_RockNoise.png"); look = lambda m, o: c.tex(K, x / m + o, y / m + o * .37)  # noqa: E731
    v1, v2, v3 = look(260., .21), look(41., .63), look(7.3, .35)
    # ---- one map: colour x 2 and slopes, from u, v; the slopes turned back by (cos, sin)
    def lay(n, u, v, co=1., si=0.):
        a = c.tex(f(n, "diff"), u, v, True)[0] / SCALE; a = c.mix(.5, a, c.lum(a) * c.X((1., 1., 1.))); b = c.tex(f(n, "nor_gl"), u, v); nx, ny = b[1] * 2. - 1., b[2] * 2. - 1.; return a, nx * co - ny * si, nx * si + ny * co
    three = lambda k, a, b: tuple(c.mix(k, p, q) for p, q in zip(a, b))  # noqa: E731
    T = tile("pl_sward_fine"); fine = lay("fine", u / T, v / T); T = tile("pl_sward_nap"); a1, a2 = .454, .891
    nap = three(c.ramp(v2[4] + (v3[1] - .5) * .5, .44, .56), lay("nap", u / T, v / T), lay("nap", (u * a2 + v * a1) / T + .37, (v * a2 - u * a1) / T + .11, a2, a1))
    # ---- the brae: v runs up the slope. The turn goes by steps of 30 degrees, two neighbours mixed, so that nothing is stretched
    an = t.math("DIVIDE", t.math("ARCTAN2", ax.v, (0. - ay).v), math.pi / 6); i0 = t.math("FLOOR", an); fr = X(t.math("SUBTRACT", an, i0)); T = tile("pl_sward_brae"); B = []          # 0: the slope falls to the south
    for k in (0., 1.):
        g = t.math("MULTIPLY", t.math("ADD", i0, k), math.pi / 6); co, si = X(t.math("COSINE", g)), X(t.math("SINE", g)); r = X(t.math("FRACT", t.math("MULTIPLY", t.math("ADD", i0, k + 24.), .618))); B.append(lay("brae", (x * co + y * si) / T + r, (y * co - x * si) / T + r * 1.7, co, si))
    brae = three(c.ramp(fr + (v3[2] - .5) * .7, .36, .64), B[0], B[1]); st = c.ramp(slope + (v2[1] - .5) * .35, .30, .55) * (.22 + .78 * c.ramp(v2[3] * .6 + v1[2] * .4, .45, .58)) * (c.ramp(slope, 1.05, .70) * c.ramp(dist, 250., 420.) if steep else 1.); T = tile("pl_sward_nap") * 3.6; wide = (c.X(1.), 0., 0.) if lean else lay("nap", (u * .788 - v * .616) / T + .13, (v * .788 + u * .616) / T + .71, .788, -.616); pat = .40 + 1.1 * c.ramp(v2[4] * .5 + v1[2] * .5, .36, .62)          # where the sward is lumpy and where it is even
    big = three(st, nap, brae); q = c.lum(big[0]) * (1. if lean else c.mix(.55, 1., c.lum(wide[0]))); big = (big[0] * c.min(c.pow(c.max(q, .02), P["deep"]) * 1.06, 1.8), big[1], big[2])
    # ---- colour: by distance the finest go first (they would only shimmer in a game)
    m1 = c.ramp(dist, 160., 40.) * P["fine"]; m2 = (1. - .45 * c.ramp(dist, 500., 3500.)) * P["nap"]; up = c.max(X(t.vec("DOT_PRODUCT", geo.outputs["Incoming"], N)), 0.); m2 = m2 * pat * (1. - P["steep"] * c.ramp(up, .55, .85) * c.ramp(dist, 70., 170.)); D = c.mix(m1, 1., fine[0]) * c.mix(c.min(m2, 1.3), 1., big[0])
    h = ((v1[1] - .5) * .9 + (v2[2] - .5) * 1.0 + (v3[3] - .5) * .9) * P["hue"] + (st - .4) * .06; b = ((v2[3] - .5) * .75 + (v1[2] - .5) * .5) * P["hue"]
    H = c.col(1. + h * .80, 1. + h * .20, 1. - c.max(h, 0.) * .4) * (1. + b); old = c.ramp(v3[1] * .5 + v2[1] * .6 + G["dry"] * .18, .70, .86) * .38; H = H * c.mix(old, 1., (1.22, 1.0, .92))
    # ---- the look along it
    V = up; e = 1. - c.min(V, 1.); vf = c.mix(P["view"], 1., .60 + .92 * e * e); gap = c.sat(1. - V * 1.6) * .55                                 # 1 at a glance of 20 degrees; there the gaps close as well
    D = c.mix(gap, D, c.mix(.5, D, 1.12))
    if sun is not None:
        l = math.hypot(sun[0], sun[1]) or 1.; low = max(0., 1. - max(sun[2], 0.) / .75); inc = X(t.vec("DOT_PRODUCT", geo.outputs["Incoming"], (-sun[0] / l, -sun[1] / l, 0.))); back = c.pow(c.max(inc, 0.), 3.) * e * low * P["sun"]; vf = vf * (1. + back); H = H * c.mix(back, 1., (1.18, 1.08, .72))
    base0 = G["base"]; own = X(col, True); lum0 = c.lum(own) / c.max(c.lum(base0), .004); keep = c.mix(P["rest"], 1., c.max(c.min(lum0, 1.6), .25)); new = base0 * H * D * keep * vf; new = c.mix(slit * (.35 + .5 * k0), new, PEAT)
    if planted:                                                                                          # what stands in the light above it is planted: here is only the floor
        T = tile("pl_sward_base"); k = k0; a, nx, ny = lay("base", x / T, y / T); floor = a * c.mix(slit * .9, c.mix(hea, c.mix(.5, 1., base0 / (.050, .056, .020)) * tuple(1.35 * q for q in BASE), HEATH), PEAT); new = c.mix(k, new, floor); big = tuple(c.mix(k * .6, p, q) for p, q in zip((new, big[1], big[2]), (new, nx, ny)))
    k = 1. if apart else w; sl = [(fine[i] * m1 * .55 + (big[i] * (1. - .25 * st) + wide[i] * .8) * m2) * k * P["bump"] for i in (1, 2)]; sl = unturn(*sl) if unturn else sl; no = t.vec("NORMALIZE", t.vec("ADD", normal, c.col(sl[0], sl[1], 0.).v)); new = new * (1. - .30 * G["riser"]) * (1. + .55 * G["hollow"]) if steep else new; new = c.max(new, .004)
    return (w.v, new.v, .93, no) if apart else (c.mix(w, own, new).v, c.mix(w, X(rough), .93).v, no)
