"""The grass surface of the land material, from the gaps between the blades at one's feet to a hill 5 km off.   One line in a landscape material:

    col, rough, normal = far.sward(NT(m), bpy, col, rough, normal, sun=(x, y, z), planted=56.)

col, rough, normal: the sockets the land material had before. They are changed only where grass grows (lowland.py's own weights); heather, bog, scree, sand, snow and rock keep theirs.
What it adds (every map has mean 1, so the colour of a hill stays what it was):
  1  base    0 to 28 m, gone at 56: dark straw, moss and earth between the standing clumps (1.6 m tile). It fades as the clumps are culled.
  2  fine    a planted sward from above (4 m), to 160 m
  3  nap     tussocks, tufts, old growth, sheep paths (24 m), laid twice by patches, a quarter turned
  4  brae    on slopes over 17 degrees: the steps that sheep and frost tread along the contour, dark under each lip (48 m), turned to the fall of the slope
  5  hues    yellow, blue and brown grass in patches of 7, 40 and 260 m; wetter hollows greener, dry knolls straw
  6  view    looking down into a sward one sees its dark gaps, looking along it only lit tips: measured on the planted field (field.json), .68 : .85 : 1.49 at 90, 45 and 15 degrees
  7  sun     against a low sun light comes through the blades"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal", "Plants", "textures")
SCALE = .36                                                                                 # a _diff map holds colour / mean x this, linear
BASE = (.028, .027, .0115)                                                                  # linear, the mean of the base map
P = dict(fine=.75, nap=1.0, brae=1.0, hue=.36, view=.62, sun=.55, bump=.95, deep=.50, rest=.55)               # strengths; view: how much of the measured curve; rest: how much of the old material's own light and dark stays


def tile(n):
    f = os.path.join(HERE, "maps.json"); return json.load(open(f))[n]["tile_m"] if os.path.exists(f) else dict(pl_sward_base=1.6, pl_sward_fine=4., pl_sward_nap=24., pl_sward_brae=48.)[n]


def late(t, place, after):
    """the same place, but known only when `after` is worked out. For Cycles alone, Unreal does not need it: Cycles goes over the nodes again and again, does each time all that can be done, and keeps what is not used yet in a stack
    of 255 numbers. A change of kind (number to vector) puts a node off to the next round. Without this the maps of the grass lie in the stack while the old land is worked out, it runs over and the ground is black (stack_test.py).
    A thin chain that waits long enough does it, without tying the two halves of the graph together"""
    deep = {}; todo = [after.node]; ROUND = lambda l: l.from_socket.type != l.to_socket.type  # noqa: E731
    into = {}
    for l in t.t.links:
        into.setdefault(l.to_node.name, []).append((l.from_node, ROUND(l)))
    while todo:
        n = todo[-1]; q = into.get(n.name, ()); open_ = [a for a, _ in q if a.name not in deep]
        if open_:
            todo += open_
        else:
            deep[n.name] = max([deep[a.name] + r for a, r in q] or [0]); todo.pop()
    v = t.vec("DOT_PRODUCT", place, (0., 0., 1.))
    for _ in range(deep[after.node.name] + 1):
        v = t.vec("DOT_PRODUCT", v, (1 / 3, 1 / 3, 1 / 3))
    return t.vec("ADD", place, t.vec("SCALE", v, scale=1e-9))


def sward(t, bpy, col, rough, normal, sun=None, planted=56., P=P, wait=False):
    import fx
    import lowland
    c = fx.Nodes(t, bpy); X = lambda v, vec=False: fx.X(c, v, vec); geo = t.new("ShaderNodeNewGeometry"); s = t.new("ShaderNodeSeparateXYZ"); t.link(late(t, geo.outputs["Position"], col) if wait else geo.outputs["Position"], s.inputs[0]); x, y, z = (X(q) for q in s.outputs)  # noqa: E731
    bn = t.new("ShaderNodeAttribute"); bn.attribute_name = "bn"; N = t.vec("NORMALIZE", t.mix(bn.outputs["Alpha"], geo.outputs["Normal"], bn.outputs["Vector"])); q = t.new("ShaderNodeSeparateXYZ"); t.link(N, q.inputs[0]); ax, ay, nz = X(q.outputs[0]), X(q.outputs[1]), c.max(X(q.outputs[2]), .05)
    slope = c.sqrt(c.max(1. - nz * nz, 0.)) / nz; dist = X(t.new("ShaderNodeCameraData").outputs["View Distance"]); G = lowland.low(c, x, y, z, slope, dist, surface="tint"); one = lambda k: 1. - c.sat(G[k])  # noqa: E731
    w = one("heath") * (1. - G["bog"] * .75) * (1. - G["stony"] * .8) * one("beach") * one("cover") * one("hag") * one("lip")
    s = t.new("ShaderNodeSeparateXYZ"); t.link(late(t, geo.outputs["Position"], w.v) if wait else geo.outputs["Position"], s.inputs[0]); x, y = X(s.outputs[0]), X(s.outputs[1])          # the maps only when lowland's own sums are done
    f = lambda n, e: os.path.join(TEX, f"pl_sward_{n}_{e}_2k.jpg")  # noqa: E731
    K = os.path.join(lowland.GR, "Rock", "T_RockNoise.png"); look = lambda m, o: c.tex(K, x / m + o, y / m + o * .37)  # noqa: E731
    v1, v2, v3 = look(260., .21), look(41., .63), look(7.3, .35)
    # ---- one map: colour x 2 and slopes, from u, v; the slopes turned back by (cos, sin)
    def lay(n, u, v, co=1., si=0.):
        a = c.tex(f(n, "diff"), u, v, True)[0] / SCALE; a = c.mix(.5, a, c.lum(a) * c.X((1., 1., 1.))); b = c.tex(f(n, "nor_gl"), u, v); nx, ny = b[1] * 2. - 1., b[2] * 2. - 1.; return a, nx * co - ny * si, nx * si + ny * co
    three = lambda k, a, b: tuple(c.mix(k, p, q) for p, q in zip(a, b))  # noqa: E731
    T = tile("pl_sward_fine"); fine = lay("fine", x / T, y / T); T = tile("pl_sward_nap"); a1, a2 = .454, .891
    nap = three(c.ramp(v2[4] + (v3[1] - .5) * .5, .44, .56), lay("nap", x / T, y / T), lay("nap", (x * a2 + y * a1) / T + .37, (y * a2 - x * a1) / T + .11, a2, a1))
    # ---- the brae: v runs up the slope. The turn goes by steps of 30 degrees, two neighbours mixed, so that nothing is stretched
    an = t.math("DIVIDE", t.math("ARCTAN2", ax.v, (0. - ay).v), math.pi / 6); i0 = t.math("FLOOR", an); fr = X(t.math("SUBTRACT", an, i0)); T = tile("pl_sward_brae"); B = []          # 0: the slope falls to the south
    for k in (0., 1.):
        g = t.math("MULTIPLY", t.math("ADD", i0, k), math.pi / 6); co, si = X(t.math("COSINE", g)), X(t.math("SINE", g)); r = X(t.math("FRACT", t.math("MULTIPLY", t.math("ADD", i0, k + 24.), .618))); B.append(lay("brae", (x * co + y * si) / T + r, (y * co - x * si) / T + r * 1.7, co, si))
    brae = three(c.ramp(fr + (v3[2] - .5) * .7, .36, .64), B[0], B[1]); st = c.ramp(slope + (v2[1] - .5) * .35, .30, .55); big = three(st, nap, brae); q = c.lum(big[0]); big = (big[0] * c.min(c.pow(c.max(q, .02), P["deep"]) * 1.06, 1.8), big[1], big[2])
    # ---- colour: by distance the finest go first (they would only shimmer in a game)
    m1 = c.ramp(dist, 160., 40.) * P["fine"]; m2 = (1. - .45 * c.ramp(dist, 500., 3500.)) * P["nap"]; D = c.mix(m1, 1., fine[0]) * c.mix(m2, 1., big[0])
    h = ((v1[1] - .5) * .9 + (v2[2] - .5) * 1.0 + (v3[3] - .5) * .9) * P["hue"] + (st - .4) * .06; b = ((v2[3] - .5) * .75 + (v1[2] - .5) * .5) * P["hue"]
    H = c.col(1. + h * .80, 1. + h * .20, 1. - c.max(h, 0.) * .4) * (1. + b); old = c.ramp(v3[1] * .5 + v2[1] * .6 + G["dry"] * .18, .70, .86) * .38; H = H * c.mix(old, 1., (1.22, 1.0, .92))
    # ---- the look along it
    V = c.max(X(t.vec("DOT_PRODUCT", geo.outputs["Incoming"], N)), 0.); e = 1. - c.min(V, 1.); vf = c.mix(P["view"], 1., .60 + .92 * e * e); gap = c.sat(1. - V * 1.6) * .55                                 # 1 at a glance of 20 degrees; there the gaps close as well
    D = c.mix(gap, D, c.mix(.5, D, 1.12))
    if sun is not None:
        l = math.hypot(sun[0], sun[1]) or 1.; low = max(0., 1. - max(sun[2], 0.) / .75); inc = X(t.vec("DOT_PRODUCT", geo.outputs["Incoming"], (-sun[0] / l, -sun[1] / l, 0.))); back = c.pow(c.max(inc, 0.), 3.) * e * low * P["sun"]; vf = vf * (1. + back); H = H * c.mix(back, 1., (1.18, 1.08, .72))
    base0 = G["base"]; own = X(col, True); lum0 = c.lum(own) / c.max(c.lum(base0), .004); keep = c.mix(P["rest"], 1., c.max(c.min(lum0, 1.6), .25)); new = base0 * H * D * keep * vf
    if planted:                                                                                          # what stands in the light above it is planted: here is only the floor
        T = tile("pl_sward_base"); k = c.ramp(dist, planted, planted * .5); a, nx, ny = lay("base", x / T, y / T); floor = a * tuple(1.35 * q for q in BASE) * c.mix(.5, 1., base0 / (.050, .056, .020)); new = c.mix(k, new, floor); big = tuple(c.mix(k * .6, p, q) for p, q in zip((new, big[1], big[2]), (new, nx, ny)))
    out = c.mix(w, own, c.max(new, .004)); sl = [(fine[i] * m1 * .55 + big[i] * m2 * 1.0) * w * P["bump"] for i in (1, 2)]
    no = t.vec("NORMALIZE", t.vec("ADD", normal, c.col(sl[0], sl[1], 0.).v)); return out.v, c.mix(w, X(rough), .93).v, no
