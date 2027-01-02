"""The ground of the low land: one recipe for the review pictures (view.py) and the manifest (the Unreal material). Written once in fx.py's terms: as nodes it is the
material, as numpy it gives the same relief and colour at any point (standing plants on the land, measuring the bands).

Everything is found by world position (metres; x east, y north = -UE Y, z up). BaseColor = palette(place) * detail, and every detail map has mean 1:
the colour is the same from 1 m to 3 km whatever map draws the detail."""
import json
import os

import fx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GR, WD = os.path.join(ROOT, "Data", "Photoreal", "Ground"), os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World")
LOW = json.load(open(os.path.join(GR, "Low", "low.json"))) if os.path.exists(os.path.join(GR, "Low", "low.json")) else {}
LAY = json.load(open(os.path.join(GR, "layers.json")))
P = dict(
    lush=(.042, .056, .018), fresh=(.052, .058, .021), olive=(.055, .053, .022), straw=(.094, .076, .033), flush=(.068, .074, .023), rush=(.030, .036, .016),
    heath=(.038, .030, .018), ling=(.034, .037, .018), bloom=(.088, .057, .063), ochre=(.064, .050, .025), moss=(.058, .027, .014), peat=(.020, .014, .010), soil=(.040, .030, .020),
    stone=(.082, .077, .070), gravel=(.072, .068, .061), sand=(.078, .073, .066), wrack=(.032, .024, .014), snow=(.40, .42, .455), firn=(.20, .185, .155),
    noise=(310., 57., 9., 2.1), tex=.35, near=(14., 42.))


def maps(c, x, y):
    u, v = x / 45000. + .5, y / 45000. + .5
    w = lambda f: c.tex(os.path.join(WD, f), u, v, clamp=True)  # noqa: E731
    A, B, L = w("Cover_A_4096.png"), w("Cover_B_4096.png"), w("Lines_8192.png")
    return dict(heath=A[1], bog=A[2], stony=A[3], snow=A[4], peat=B[1], home=B[2], fresh=B[3], wet=B[4], side=L[1], run=L[2], half=L[3], track=L[4], coast=w("Coast_8192.png")[1])


SIDE = False                                                                                         # True while scenes/kit.py builds the material of the steep mesh: no bog, hags, home field, shore or snow there (it has none), which leaves room in the shader for the attributes
STEEP = False                                                                                        # True (scenes/kit.py): the steps on steep ground are real relief (grass/steep.py), and its mesh, which has a material of its own (SIDE), brings the noise seen from the side in the attributes nf, ng, st


FLAT = False                                                                                         # True: everything from above only, as it was (scenes/kit.py where its own worn earth already fills the shader)


def sides(t, c, x, y, z, N):
    """places on the ground seen from the side they face: (u, v, the same for a normal's two slopes -> x, y). From above alone a map is drawn out 2 : 1 at 60 degrees and a steep hill is combed into streaks.
    Seen from above to about 35 degrees, from then on from the south, or from the east where the slope faces that way. Which of the three a point takes is drawn by lot with the weights |n|^5, so there is one lookup and no
    seam (in the game: three lookups, or the same lot with temporal anti-aliasing)"""
    if FLAT:
        return x, y, None
    s = t.new("ShaderNodeSeparateXYZ"); t.link(N, s.inputs[0]); P5 = lambda o: c.pow(c.max(c.abs(type(x)(c, o)), 1e-3), 5.)  # noqa: E731
    wx, wy, wz = (P5(o) for o in s.outputs); wz = wz * 1.6; al = wx + wy + wz; lot = t.new("ShaderNodeTexWhiteNoise"); lot.noise_dimensions = "3D"; c.put(lot.inputs["Vector"], c.col(x * 531.3, y * 531.3, z * 531.3)); q = type(x)(c, lot.outputs[0]) * al
    fx_ = type(x)(c, t.math("LESS_THAN", q.v, wx.v)); fy = type(x)(c, t.math("LESS_THAN", q.v, (wx + wy).v)) * (1. - fx_); up = 1. - fx_ - fy                                    # 1 where it is seen from the east, from the south, from above
    nx, ny = (type(x)(c, s.outputs[i]) for i in (0, 1)); h = c.max(c.sqrt(nx * nx + ny * ny), .05); ux, uy = (0. - nx) / h, (0. - ny) / h                                              # the way up the slope
    return x * (up + fy) + y * fx_, y * up + z * (fx_ + fy), lambda p, q_: (p * (up + fy) + q_ * (fx_ + fy) * ux, q_ * up + p * fx_ + q_ * (fx_ + fy) * uy)


def low(c, x, y, z, slope, dist, surface=True, litter=0.0, bare=False, uv=None, side=None):
    """-> dict(height metres, and with surface: color, nx, ny, rough, bump (height of the drawn lines only))   slope = rise over run of the height map itself
    side: numpy only, the five noises and their weight as grass/steep.py noises() gives them: on steep ground the borders are drawn from the side and not from above"""
    ramp, mix, mx, mn = c.ramp, c.mix, c.max, c.min
    N = os.path.join(GR, "Rock", "T_RockNoise.png")
    look = lambda m, o: c.tex(N, x / m + o, y / m + o * .37)  # noqa: E731
    side_ = uv or (lambda: (x, y, None))                                                               # the fine maps, from the side the ground faces (sides()); a fresh copy each time: a shared one stays in Cycles' stack to the end
    b, m, f, g = (look(k, o) for k, o in zip(P["noise"], (.13, .57, .29, .71)))                        # from above, as grass/far.py reads them: the borders of both agree, and Cycles joins the two sets (else the shader is too big)
    h_ = lambda q: q - .5  # noqa: E731
    M = maps(c, x, y)
    m1, m2, m3, f1, f2, f3, g1, g2 = m[1], m[2], m[3], f[1], f[2], f[3], g[1], g[2]
    scar = riser = hollow = c.X(0.)
    slim = SIDE and c.nodes; off = (lambda q: c.X(0.)) if slim else (lambda q: q)  # noqa: E731
    if slim:
        at = lambda k: (lambda a, q: (setattr(a, "attribute_name", k), c.t.link(a.outputs["Vector"], q.inputs[0]), [type(x)(c, o) for o in q.outputs])[2])(c.t.new("ShaderNodeAttribute"), c.t.new("ShaderNodeSeparateXYZ"))  # noqa: E731
        n1, n2 = at("nf"), at("ng"); f1, f2, f3 = (mix(n2[2], p, q) for p, q in zip((f1, f2, f3), n1)); g1, g2 = (mix(n2[2], p, q) for p, q in zip((g1, g2), n2)); riser, scar, hollow = at("st")
    elif side is not None:
        n_ = [type(x)(c, side[:, i]) for i in range(6)]; f1, f2, f3, g1, g2 = (mix(n_[5], p, q) for p, q in zip((f1, f2, f3, g1, g2), n_))
    # ---- which cover: the maps say how much, noise of 57, 9 and 2 m draws the borders
    heath = ramp(M["heath"] + h_(m2) * .95 + h_(f1) * .50 + h_(g1) * .22 + h_(b[1]) * .35, .39, .50) * ramp(slope, .95, .62)                                       # heather on steep ground is grass and rock: a bush of 30 m hung there, drawn out down the slope
    bog = ramp(M["bog"] + h_(m1) * .60 + h_(f3) * .55 + h_(g2) * .20, .36, .48)
    bog = off(bog)
    stony = ramp(M["stony"] + h_(m3) * .85 + h_(f2) * .55 + h_(g1) * .20, .50, .66)
    home = off(M["home"])
    graze = ramp(home * .8 + b[3] + h_(m1) * .8, .50, .62)                                            # close-cropped turf against rough tussock
    gentle = ramp(slope, .40, .20)
    # ---- the drone scans, each laid twice by patches, so that nothing repeats
    pi = m[4] * 2.2 + b[2] * 5.; fi, t_ = c.floor(pi), ramp(c.frac(pi) + h_(f3) * .4, .25, .75)

    def air(name, want=("diff", "nor")):
        tile = LOW[name]["tile_m"]; out = []; px, py, _ = side_()
        for k in (0., 1.):
            i = fi + k
            a_, b_ = c.frac(i * .7548777 + .1 * len(name)), c.frac(i * .5698403)
            sw = ramp(c.frac(i * .5), .2, .3)                                                            # every other patch a quarter turn round
            U, V = mix(sw, px, py) / tile + a_, mix(sw, py, px) / tile + b_
            f_ = lambda q, e: os.path.join(GR, "Low", f"T_Low{name}_{q}.{e}")  # noqa: E731
            r = {}
            if "diff" in want:
                r["diff"] = c.tex(f_("diff", "jpg"), U, V, True)[0]
            if "nor" in want:
                n = c.tex(f_("nor_gl", "jpg"), U, V); p, q = n[1] * 2. - 1., n[2] * 2. - 1.
                r["nx"], r["ny"] = mix(sw, p, q), mix(sw, q, p)
            if "rock" in want:
                r["rock"] = c.tex(f_("rock", "jpg"), U, V)[1]
            out.append(r)
        return {k: mix(t_, out[0][k], out[1][k]) for k in out[0]}
    W = ("diff", "nor")
    if surface is True:
        tu, ts, he, fe = air("Turf", W), air("Tussock", W), air("Heath", W), air("Fell", W + ("rock",))
    pick = lambda k: mix(stony, mix(heath, mix(graze, ts[k], tu[k]), he[k]), fe[k])  # noqa: E731
    # ---- lines: water and tracks
    side = (M["side"] * 255. - 128.) / 8.; run = M["run"] * 255. / 16.; half = M["half"] * 255. / 32.
    d = mx(c.abs(side), run - 4.5)
    hand = ramp(side, -.4, .4)
    river = ramp(half, .42, .62)                                                                       # a stream, or only a drain
    bar = half * mix(hand, .3 + 1.2 * ramp(b[2] + h_(m3) * .10, .38, .62), .3 + 1.2 * ramp(b[2] + h_(m3) * .10, .62, .38)) + .25 + h_(f1) * .5     # gravel, now on one side, now on the other
    e = d - half - river * mx(bar, .15)
    lip = ramp(e + h_(g1) * .45, .42, -.12)                                                             # 1 inside the banks
    # the channel cut into the ground: smooth, because noise a hand wide would stand up in it as shards
    e_ = d - half - river * mx(half * mix(ramp(side, -1.2, 1.2), .3 + 1.2 * ramp(b[2], .38, .62), .3 + 1.2 * ramp(b[2], .62, .38)) + .25, .15)
    cut = river * mn(.35 + .30 * half, 1.1) * (.36 * ramp(e_, .60, -.40) + .64 * ramp(d - half, .45, -.55)) * (.90 + .20 * b[1]) + (1. - river) * ramp(e_, .60, -.50) * (.16 + .8 * half) * (.45 + .4 * b[1])    # a gravel bar lies a third as deep as the bed, just out of the water
    water = ramp(d - half, .25, -.3) * river
    tr = ramp(c.abs((M["track"] * 255. - 128.) / 8.) + h_(g2) * .20, .34, .12) * ramp(f2 + h_(g1) * .5 + h_(m1) * .4, .38, .50) * (1. - lip)
    # sheep walks on the steeper braes, half a metre of height between them
    wk = c.frac(z / .62 + h_(b[2]) * 3. + h_(m1) * .6)                                                 # slow noise only: finer noise cut the steps up into green spikes
    brae = ramp(slope, .42, .56) * ramp(slope, 1.05, .80) * ramp(b[3] + h_(b[1]) * .5, .36, .60)
    step = ramp(wk, .0, .30) * ramp(wk, 1., .55)
    if STEEP:                                                                                          # steps of .62 m all alike, drawn by faces wider than they are, were the fish scales of the hills
        brae = c.X(0.) if c.nodes else brae * 0.
    # hags, hummocks
    H = c.tex(os.path.join(GR, "Low", "T_LowHag.png"), x / 64. + h_(b[2]) * .05 + h_(m1) * .006, y / 64. + h_(b[1]) * .05 + h_(m2) * .006)
    moor = ramp(slope, .30, .18) * ramp(z, 5., 8.5) * (1. - lip)                                       # no peat hags down on the shore: they were holes in the shingle between the boat sheds
    hag = ramp(M["peat"] + h_(m2) * .7 + h_(f1) * .25, .36, .50) * moor
    soft = ramp(M["peat"] + h_(m2) * .7, .32, .56) * moor                       # the same without its ragged edge, for the relief
    top, face, pool = H[1], H[2] * hag, H[3] * hag
    hag, soft, pool, face = off(hag), off(soft), off(pool), off(face)
    knob = H[4] * ramp(b[2] + h_(m3) * .5 + M["wet"] * .12, .42, .74) * gentle * (1. - hag) * (1. - lip) * (1. - home) * (1. - stony)
    knob = off(knob)
    # ---- the shore
    inl = 24. - M["coast"] * 255. / 2.                                                                  # metres inland, to 24
    zz = z + h_(f1) * 1.3 + h_(m1) * 1.4 + h_(g1) * .3
    beach = off(ramp(zz, 4.4, 2.3) * ramp(inl, 23.5, 15.))
    # ---- snow
    sn = M["snow"] + h_(f1) * .13 + h_(g1) * .055 + h_(m3) * .12 - knob * .06 - .05 * ramp(slope, .5, .9)
    sn = off(sn)
    cover = ramp(sn, .485, .545); deepsnow = ramp(sn, .48, .80)
    # ---- relief in metres: one unbroken field, two sizes of the same tussocks turned against each other. (Changing from patch to patch, as the colours do, would leave a step at every seam)
    def tussocks():
        q, s_ = LOW["Tussock"], []
        for w_, tile, tx, ty in ((.80, q["tile_m"], x * .891 + y * .454, y * .891 - x * .454), (.60, q["tile_m"] * 1.37, x * .358 - y * .934, y * .358 + x * .934)):
            s_.append((c.tex(os.path.join(GR, "Low", "T_LowTussock_disp.png"), tx / tile, ty / tile)[1] * q["span_m"] + q["low_m"]) * w_)
        return (s_[0] + s_[1]) * mix(stony, mix(heath, mix(graze, .55, .22), .60), .60)
    calm = (1. - beach) * (1. - .75 * home)
    lines = -cut * (1. - beach) - tr * .07 + brae * step * .16 * calm - soft * (1. - top) * .80 - pool * .15
    out = dict(water=water, cover=cover, stony=stony, heath=heath, bog=bog, home=home, beach=beach, hag=hag, lip=lip, river=river, graze=graze, pool=pool, scar=scar, riser=riser, hollow=hollow)
    if not surface or bare:
        out["height"] = (tussocks() * (.14 + .86 * gentle) * calm * (1. - lip) * (1. - .8 * soft) + knob * .24 + lines) * (1. - .85 * cover) + deepsnow * .95 if not surface else None
        if not surface:
            return out
    out["bump"] = lines + knob * .24 + deepsnow * .7
    # ---- colour of the plants
    dry = .86 - .72 * M["fresh"] + h_(m1) * .78 + h_(b[1]) * .62 + h_(f2) * .52 + h_(g1) * .20 - home * .06 + home * h_(f3) * .9 + home * h_(m3) * .7
    turf = mix(ramp(dry, .74, .92), mix(ramp(dry, .40, .56), mix(ramp(dry, .30, .16), P["fresh"], P["lush"]), P["olive"]), P["straw"])
    flower = ramp(m[3] + h_(f3) * .9 + h_(b[2]) * .7 + h_(g2) * .5, .53, .68) * ramp(z, 420., 260.)
    he_c = mix(flower * .72, mix(ramp(f1 + h_(m1) * .7, .42, .58), P["heath"], P["ling"]), P["bloom"])
    bog_c = mix(ramp(g2 + h_(f1) * .9, .58, .68) * .65, mix(ramp(f3 + h_(m2) * .8, .44, .56), P["ochre"], P["rush"]), P["moss"])
    col = mix(bog, mix(heath, turf, he_c), bog_c)
    strip = c.floor((x * .8 + y * .6) / 19. + h_(m1) * .5) * .37                                          # each strip of the home field cut on its own day
    col = mix(home * ramp(c.frac(strip * 1.7), .55, .75) * .55, col, P["olive"])
    fringe = ramp(e + h_(f2) * 5., 4.2, .3) * (1. - home * .6)                                            # what the water feeds: moss and rush along every drain
    col = mix(fringe * .85, col, mix(ramp(g1 + h_(f1) * .8, .42, .58), P["rush"], P["flush"]))
    col = mix(litter, col, (.034, .026, .015))
    out["base"] = col
    if surface == "tint":                                                                               # the palette alone: what the plants that stand here take their colour from
        out["flower"] = flower; out["fringe"] = fringe; out["dry"] = dry
        return out
    # ---- detail: scans from the air, the plant renders of Ground/ near by
    det = pick("diff") / P["tex"]
    det = mix(.45, det, c.lum(det) * c.X((1., 1., 1.)))                                                    # half of the scans' own hues
    near = ramp(dist, P["near"][1], P["near"][0])
    lay = lambda k, n: (lambda q: c.tex(os.path.join(GR, k, f"T_{k}_{n}.jpg"), q[0] / LAY[k]["tile_m"], q[1] / LAY[k]["tile_m"], n == "diff"))(side_())  # noqa: E731
    norm = lambda k: lay(k, "diff")[0] / tuple(max(q, .012) for q in LAY[k]["mean_linear"])  # noqa: E731
    fine = mix(bog, mix(heath, norm("Grass"), norm("Heath")), norm("Mud"))
    det = mix(near * (1. - stony * .5), det, fine * (.62 + .38 * c.lum(det)))
    rock = fe["rock"] * stony
    col = mix(rock, col, mix(ramp(f1 + h_(g2) * .6, .60, .72) * .5, P["stone"], (.135, .13, .098)))
    grit = ramp(M["stony"] + h_(f3) * .5 + h_(m1) * .4, .72, .90) * (1. - rock)
    col = mix(grit, col, P["gravel"]); det = mix(grit, det, norm("Scree"))
    # bare ground: hags, walks, banks, beds
    earth = mx(mx(face, tr * .75), brae * ramp(step, .55, .1) * ramp(g1, .47, .60) * .7)
    earth = mx(earth, scar) if slim else earth
    earth = mx(earth, hag * (1. - top) * ramp(g2 + h_(f1) * .6, .60, .46) * .9)
    earth = mx(earth, lip * ramp(e, -.55, .10) * river * .85)
    col = mix(earth, col, mix(mx(hag, bog), P["soil"], P["peat"])); det = mix(earth, det, norm("Peat") * .6 + .4)
    bed = lip * river * ramp(e, .05, -.35)
    col = mix(bed, col, P["gravel"] if not STEEP else mix(ramp(f2 + h_(m1) * 1.2 + h_(g2) * .4, .40, .62), (.040, .036, .030), mix(ramp(f3 + h_(g1) * .5, .52, .66) * .6, (.098, .093, .084), (.034, .040, .018)))); det = mix(bed, det, norm("Shingle"))       # banks of pale gravel, dark silt and moss by turns, not one grey
    damp = mx(mx(lip * (ramp(d - half, .9, .0) if not STEEP else mx(ramp(d - half + h_(f1) * 1.6, 1.25, .35), ramp(d - half, .5, .1))) * river, pool), ramp(M["wet"], .5, 1.) * .25)
    # the shore: sand where it lies flat, shingle, boulders where it is steep; dark where the tide has been, weed along its line
    st = slope + h_(m2) * .10 + h_(f2) * .05
    sh_c = mix(ramp(st, .20, .30), mix(ramp(st, .055, .10), norm("Sand") * P["sand"], norm("Shingle") * tuple(LAY["Shingle"]["mean_linear"])), norm("Boulder") * tuple(LAY["Boulder"]["mean_linear"]))
    weed = ramp(c.abs(zz - 1.9), .42, .10) * ramp(g1 + h_(f2) * .8, .44, .56) * .8
    sh_c = mix(weed, sh_c, P["wrack"])
    col = mix(beach, col * det, sh_c)
    tide = ramp(zz, 1.7, .6) * beach
    damp = mx(damp * (1. - beach), tide)
    col = col * (1. - .52 * damp)
    # snow: a thin grey rim with the plants through it, soil and grit on what has lain longest, a wet dark border where it has just gone
    col = col * (1. - .28 * ramp(sn, .36, .47))
    thin = ramp(sn + (1. - c.lum(det)) * .05 + h_(g2) * .07, .475, .535)
    dirt = ramp(sn, .74, .50) * (.35 + .65 * ramp(f2 + h_(g1) * .7, .36, .62)) * .75 + ramp(m2 + h_(f3) * .5, .46, .70) * .45
    sno = mix(c.sat(dirt), P["snow"], P["firn"]) * (norm("Snow") * .5 + .5) * (.94 + h_(f1) * .16)
    col = mix(thin, col, sno)
    # ---- normals: x east, y north, as slopes
    nb = 1. - thin
    k = mix(near, 1.0, .35) * (1. - beach) * nb * (1. - bed) * (1. - home * .4) * (1. - .5 * hag)
    nn = lambda L_: (L_[1] * 2. - 1., L_[2] * 2. - 1.)  # noqa: E731
    G1, H1, M1 = nn(lay("Grass", "nor_gl")), nn(lay("Heath", "nor_gl")), nn(lay("Mud", "nor_gl"))
    S1, B1, Q1 = nn(lay("Shingle", "nor_gl")), nn(lay("Boulder", "nor_gl")), nn(lay("Sand", "nor_gl"))
    o = []
    for i, ax in enumerate(("nx", "ny")):
        a_ = pick(ax) * k + mix(bog, mix(heath, G1[i], H1[i]), M1[i]) * near * (1. - beach) * nb * (1. - bed)
        a_ = a_ + mix(ramp(st, .20, .30), mix(ramp(st, .055, .10), Q1[i], S1[i]), B1[i]) * mx(beach, bed) * nb
        o.append(a_ * mix(ramp(dist, 500., 3000.), 1.0, .5))
    back = side_()[2]
    if back:
        o = back(*o)
    out.update(color=mx(col, .012), nx=o[0], ny=o[1], rough=mix(thin, mix(pool, .95 - .22 * damp, .08), .62), thin=thin)
    return out
