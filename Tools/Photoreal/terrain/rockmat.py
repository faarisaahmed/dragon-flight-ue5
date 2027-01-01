"""The rock of the landscape: one recipe, used by view.py exactly as written here and written into the manifest for the Unreal material.

    bl.py --cmd python3 rockmat.py        bakes the textures -> Data/Photoreal/Ground/Rock/ (needs flows.py's strata table in World/)

Everything is sampled by world position (metres; x east, y north here = -UE Y, z up), nothing is baked per place, so the land and the cliff pieces can share it."""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "Data", "Photoreal", "Ground", "Rock")
MIP = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain", "rockmips")
WORLD = os.environ.get("WORLD_DIR") or os.path.join(ROOT, "Data", "Photoreal", "World")
SCANS = [("Jointed", "marble_cliff_04", 14.0, 1.10), ("Sheet", "marble_cliff_05", 16.0, 1.45), ("Block", "marble_cliff_06", 9.0, 1.45)]        # name, scan, metres per tile (as on the cliff kit), normal gain

R = dict(
    # places in the pile
    lut=dict(z0=-128.0, span=2048.0, wobble_m=1.6),
    # colour, linear; the same palette as the cliff kit (cliffs/skin.py paint)
    grey=(.110, .102, .093), mauve=(.110, .088, .079), pale=(.188, .178, .163), ochre=(.140, .096, .058), tuff=(.100, .056, .044), gold=(.200, .138, .052), lichen=(.225, .222, .160), moss=(.052, .068, .022), sod=(.088, .092, .030),
    texture_mean=.40, tint=.66, floor=.03, cavity=.80,
    # noise lookups: metres per tile of T_RockNoise
    broad=310.0, mid=57.0, small=9.0, streak=(41.0, 900.0), curtain=(150.0, 5200.0), patch=95.0, patches=13.0,
    # rock where the slope (rise over run) passes this (was 1.14, 1.32: since the skin of cliffs/crust.py stands on the steep ground, painted rock is only what is left of it, and grass holds to 53 degrees)
    slope=(1.36, 1.60), slope_noise=.40, massive=.12, top=-.18,
    big=4.3, big_from=(45.0, 260.0), big_share=.72,
    relief_m=(1.3, .55, .75), bump_near=1.0, far=(700.0, 3500.0),
)


# ------------------------------------------------------------------------------------------------------------------------ textures
def field(n, beta, lo, hi, seed):
    g = np.random.default_rng(seed)
    k = np.sqrt(np.fft.fftfreq(n, 1 / n)[:, None] ** 2 + np.fft.rfftfreq(n, 1 / n)[None] ** 2)
    f = np.fft.irfft2((g.normal(size=k.shape) + 1j * g.normal(size=k.shape)) * np.where((k >= lo) & (k <= hi), np.maximum(k, 1.) ** -beta, 0), (n, n))
    return f / f.std()


def mips():
    """Cycles has no mipmaps: smaller copies for the review pictures (cache only), taken by distance in the shader below"""
    from PIL import Image
    os.makedirs(MIP, exist_ok=True)
    for name, *_ in SCANS:
        for k in ("diff", "nor_gl"):
            im = Image.open(os.path.join(OUT, f"T_Rock{name}_{k}.jpg"))
            for n in (1024, 512, 128):
                im.resize((n, n), Image.BOX).save(os.path.join(MIP, f"T_Rock{name}_{k}_{n}.png"))


def bake():
    import sys
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    sys.path.insert(0, os.path.join(ROOT, "Tools", "Photoreal", "cliffs"))
    import lib
    os.makedirs(OUT, exist_ok=True)
    save = lambda a, f, **k: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, f), **k)  # noqa: E731
    H = []
    for name, scan, tile, gain in SCANS:
        im = Image.open(os.path.join(ROOT, "Data/Photoreal/Cliffs/rock", f"T_Basalt{name}_D.jpg")).convert("RGB")
        im.resize((4096, 4096), Image.BOX).save(os.path.join(OUT, f"T_Rock{name}_diff.jpg"), quality=91, subsampling=0)
        f8 = os.path.join(ROOT, "Data/Photoreal/_cache/cliffs8k", scan, "nor_gl.jpg")
        n = np.asarray(Image.open(f8 if os.path.exists(f8) else lib._find(scan, "nor_gl")).convert("RGB").resize((4096, 4096), Image.BOX), np.float32) / 127.5 - 1
        n[..., :2] *= gain                                                    # the whole relief: the land has no geometry of its own to carry it
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        save(n * .5 + .5, f"T_Rock{name}_nor_gl.jpg", quality=91, subsampling=0)
        h = np.asarray(Image.open(lib._find(scan, "disp")).convert("I;16") if False else Image.open(lib._find(scan, "disp")))
        h = h.astype(np.float32); h = h[..., 0] if h.ndim == 3 else h
        q = h.shape[0] // 2048
        h = h[:2048 * q, :2048 * q].reshape(2048, q, 2048, q).mean((1, 3))
        a, b = np.percentile(h, [.5, 99.5])
        H.append(np.clip((h - a) / (b - a), 0, 1))
        print(name, "relief mean", round(float(H[-1].mean()), 2), flush=True)
    save(np.stack(H, -1), "T_RockRelief.png")
    F = [field(1024, 1.25, 2, 200, 3), field(1024, 1.15, 2, 260, 4), field(1024, .95, 5, 400, 5), 1.4 - 1.9 * np.abs(field(1024, 1.35, 2, 200, 6))]
    save(np.stack([.5 + .17 * f for f in F], -1), "T_RockNoise.png")


def recipe():
    """the whole material in words and numbers, for the manifest. view.py draws rock(), which is this and nothing more"""
    g = lambda k: list(R[k])  # noqa: E731
    return dict(
        what="One material function, MF_FlowRock(WorldPosition, WorldNormal, Wet) -> Mask, BaseColor, Normal, Roughness, Height. The landscape uses it over its painted layers (lerp all attributes by Mask); it takes the place of the Basalt layer and of the Rock weight in Cover_A.a, which now counts as Grass.",
        axes="p = world position in metres: x east, y north (= -Unreal Y / 100), z up. ramp(v,a,b) = saturate((v-a)/(b-a)), linear. c(v) = v - 0.5. Colours linear.",
        textures=dict(rock="Ground/Rock/T_Rock{Jointed,Sheet,Block}_diff.jpg (sRGB, mean 0.40) and _nor_gl.jpg (OpenGL: flip green), 4096", relief="Ground/Rock/T_RockRelief.png: R, G, B = height of the three scans (linear)", noise="Ground/Rock/T_RockNoise.png: four fields, mean 0.5 (linear, wrap)",
                      lut="World/Strata_LUT.png, 4096 x 4, linear, no compression, no mips, clamp: R scan (0 jointed, 0.5 sheet, 1 block), G tone, B mauve, A place in the flow (0 foot .. 0.78 top of the massive part, 0.90 rubbly top, 1 red tuff)", offset="World/Strata_Offset_1024.png, 16 bit, over the whole 45 km, clamp, bilinear: metres = (v16 - 32768) / 256; import as R16 or R16f, never as BC"),
        metres_per_tile={n: t for n, _, t, _ in SCANS},
        steps=[
            f"1 NOISE. s = (x + 0.37 z, y + 0.61 z). b = noise(s / {R['broad']:g}), m = noise(s / {R['mid']:g}), f = noise(s / {R['small']:g}). Down the face: d = noise((x, y) / {R['streak'][0]:g} + z / {R['streak'][1]:g}), k = noise((x, y) / {R['curtain'][0]:g} + z / {R['curtain'][1]:g}). Subscripts 1, 2, 3 = channels R, G, B.",
            f"2 PLACE IN THE PILE. ph = z + offset(x, y) + 2 * {R['lut']['wobble_m']:g} * (c(m2) + 0.5 c(f3)); (scan, tone, mauve, place) = LUT((ph - ({R['lut']['z0']:g})) / {R['lut']['span']:g}). tuff = ramp(place, .93, .97); massive = 1 - ramp(place, .72, .86).",
            f"3 WHERE. slope = rise over run of the vertex normal; q = slope + {R['slope_noise']:g} * (c(m1) + 0.5 c(f1) + 0.6 c(f3)) + ({R['massive']:g} massive {R['top']:+g} (1 - massive)) * ramp(b2 + 0.6 c(m1), .30, .52). Mask = ramp(q, {R['slope'][0]:g}, {R['slope'][1]:g}). So the massive part of a flow shows from about 42 degrees, its rubbly top is a green ledge until about 57.",
            "4 TWO UPRIGHT PLANES. u = x with weight wx = ramp(|ny|^4 / (|ny|^4 + |nx|^4), .25, .75), u = y with 1 - wx; v = z in both. No third plane: what lies flat is not rock.",
            f"5 NO REPEAT. Two taps a plane, by patches: P = {R['patches']:g} * noise(s / {R['patch']:g})_R, i = floor(P), t = ramp(frac(P) + 0.5 c(f3), .32, .68). Tap k = 0, 1 with j = i + k: shift = (frac(.7548777 j), frac(.5698403 j)), size = 0.84 + 0.34 frac(.6180340 j), hand = +1 or -1 by frac(j / 2) > .25; uv = (u / tile * size * hand, v / tile * size) + shift; the normal's x is multiplied by hand. Result = lerp(tap 0, tap 1, t). In Unreal sample with the gradients of the unshifted uv (Texture Sample Grad), or mips break along the patch borders.",
            "6 WHICH SCAN. a = ramp(scan + 0.5 c(m3), .18, .36), e = max(ramp(scan + 0.5 c(m3), .64, .84), 1 - massive): lerp(lerp(Jointed, Sheet, a), Block, e). In the game use a dynamic branch or pick by dither: only one or two of the three are ever needed.",
            f"7 FROM AFAR. One more tap of Jointed per plane at {R['big']:g} times its size (joint blocks of 5 to 10 m), weight {R['big_share']:g} * ramp(distance + 90 c(m1), {R['big_from'][0]:g}, {R['big_from'][1]:g} m). The two melts to the mean colour in rock() (m0, m1_) stand in for mipmaps, which Blender lacks: leave them out in the game.",
            f"8 COLOUR = palette * scan / {R['texture_mean']:g}. palette: grey {g('grey')} -> mauve {g('mauve')} by mauve + 0.30 + 1.6 c(b1); -> pale {g('pale')} by -0.04 + 1.3 c(m1) + 0.9 c(f2); -> ochre {g('ochre')} by 0.55 ramp(m2 + 0.6 c(f1), .60, .86). Times (1 + 0.9 c(b2) + 0.5 c(m3) + 0.4 c(f3)) * (tone + 0.5) * {R['tint']:g} * {R['cavity']:g} (the second factor stands for the crevices a piece has as geometry and the land has not). -> tuff {g('tuff')} by 0.72 tuff.",
            "9 WATER. drip = max(ramp(d1 + 0.25 c(f1), .52, .70), 0.9 ramp(k1, .56, .72)); runs = max(drip, 0.95 Wet); colour * (1 - 0.38 runs); roughness = 0.90 - 0.34 runs. Wet = Cover_B.a.",
            f"10 WHAT GROWS (dry = 1 - runs). gold lichen {g('gold')}: 0.38 dry * ramp(b3, .46, .64) * ramp(f2 + 0.5 c(m2), .44, .66). grey lichen {g('lichen')}: 0.14 dry * ramp(f1 + 0.7 c(m3), .56, .74). moss {g('moss')}: 0.50 ramp(d2 + 0.4 c(f2) + 0.10 (1 - massive), .60, .76). sod {g('sod')}: 0.45 ramp(d3 + 0.5 c(f1) + 0.12 ramp(place, .45, .80), .60, .74).",
            "11 THE SEA'S BELTS, by height alone, zz = z + 3 c(m3) + 2 c(f2), as painted on the pieces: black lichen (.050,.048,.045) 0.85 between 1.5-2.6 and 3.6-5.8; wrack (.088,.076,.058) 0.75 below 1.6-2.6; barnacles (.260,.242,.198) 0.6 between 0-0.7 and 1.6-2.6 where f1 > .42-.62; green film (.092,.125,.024) 0.75 between 1.0-1.9 and 3.0-4.4 where m2 > .48-.66.",
            f"12 FLOOR. BaseColor = max(colour, {R['floor']:g}). Normal: the plane normals added to the vertex normal, fading by 45 % between {R['far'][0]:g} and {R['far'][1]:g} m.",
            f"13 SMALL RELIEF. Height = T_RockRelief of the picked scan * {list(R['relief_m'])} m (Jointed, Sheet, Block). Meant for Nanite landscape tessellation or virtual heightfield displacement along the normal inside 60 m, times Mask. NOT in the review pictures: those have normal maps only."],
        cost="Per pixel, near: 5 noise, 1 LUT, 1 offset, and 2 planes x 2 taps x 1 to 2 scans x 2 maps = 8 to 16; beyond 260 m the far tap alone carries it (4). Put it into the runtime virtual texture for all but the steepest ground, or on the Mac mini drop to one tap per plane (a repeat then shows on big faces).",
        pieces=dict(tint=f"The cliff kit's rock materials (M_Basalt*, M_Stone*): BaseColor = max(D * COLOR_0 * {R['tint']:g}, {R['floor']:g}). The same factor is in step 8: change both or neither.",
                    turf="Slot M_CliffTurf: give it the LANDSCAPE'S OWN ground (same layers, same weights from Cover_A/B by world position, same tints and MF_FlowRock) instead of T_CliffTurf. Then grass, heath, scree and snow run on over the crest and no seam shows. The review pictures do exactly this."),
        settings=R)


# ------------------------------------------------------------------------------------------------------------------------ the shader, in Blender's nodes
def rock(t, pos, wet, bpy, part="surface", near=1024, normal=None):
    """t: view.NT; part: mask or surface (built apart, because Cycles has little room for one big tree). -> dict(mask) or dict(color, bend (world-space vector to add to the unit normal), rough, height in metres)"""
    M, V, mixc, ramp = t.math, t.vec, t.mix, t.ramp
    add, mul, sub = (lambda a, b: M("ADD", a, b)), (lambda a, b: M("MULTIPLY", a, b)), (lambda a, b: M("SUBTRACT", a, b))
    P = lambda f: os.path.join(OUT, f)  # noqa: E731

    def xyz(x, y, z=0.0):
        o = t.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            if isinstance(v, (int, float)):
                o.inputs[i].default_value = v
            else:
                t.link(v, o.inputs[i])
        return o.outputs[0]

    def tex(f, u, v, data=True):
        o = t.new("ShaderNodeTexImage"); o.image = bpy.data.images.load(f, check_existing=True)
        if data:
            o.image.colorspace_settings.name = "Non-Color"
        o.image.alpha_mode = "CHANNEL_PACKED"
        t.link(xyz(u, v), o.inputs["Vector"])
        s = t.new("ShaderNodeSeparateColor"); t.link(o.outputs["Color"], s.inputs[0])
        return o.outputs["Color"], s.outputs[0], s.outputs[1], s.outputs[2], o.outputs["Alpha"]
    sp = t.new("ShaderNodeSeparateXYZ"); t.link(pos, sp.inputs[0]); x, y, z = sp.outputs
    ge = t.new("ShaderNodeNewGeometry")
    nn = t.new("ShaderNodeSeparateXYZ"); t.link(normal or ge.outputs["Normal"], nn.inputs[0]); nx, ny, nz = nn.outputs
    dist = t.new("ShaderNodeCameraData").outputs["View Distance"]
    # one tap, no projection: the height slides the lookup sideways, so walls are covered too
    sx, sy = add(x, mul(z, .37)), add(y, mul(z, .61))
    N = P("T_RockNoise.png")
    look = lambda m: tex(N, M("DIVIDE", sx, m), M("DIVIDE", sy, m))  # noqa: E731
    _, b1, b2, b3, _ = look(R["broad"])
    _, m1, m2, m3, mr = look(R["mid"])
    _, s1, s2, s3, sr = look(R["small"])
    c_ = lambda v: sub(v, .5)  # noqa: E731
    down = lambda q: tex(N, add(M("DIVIDE", x, q[0]), M("DIVIDE", z, q[1])), add(M("DIVIDE", y, q[0]), M("DIVIDE", z, q[1])))  # noqa: E731
    _, d1, d2, d3, _ = down(R["streak"])
    _, k1, k2, _, _ = down(R["curtain"])
    # the pile
    im = bpy.data.images.load(os.path.join(WORLD, "Strata_Offset_1024.png"), check_existing=True); im.colorspace_settings.name = "Non-Color"
    o = t.new("ShaderNodeTexImage"); o.image = im; o.extension = "EXTEND"; t.link(xyz(add(M("DIVIDE", x, 45000.0), .5), add(M("DIVIDE", y, 45000.0), .5)), o.inputs[0])
    off = mul(sub(o.outputs["Color"], 32768.0 / 65535.0), 65535.0 / 256.0)
    L = R["lut"]
    ph = add(add(z, off), mul(add(c_(m2), mul(c_(s3), .5)), 2 * L["wobble_m"]))
    lut, scan, tone, mv, place = tex(os.path.join(WORLD, "Strata_LUT.png"), M("DIVIDE", sub(ph, L["z0"]), L["span"]), .5)
    tuff = ramp(place, .93, .97)
    massive = sub(1.0, ramp(place, .72, .86))
    # -- how much of it shows
    slope = M("DIVIDE", M("SQRT", M("MAXIMUM", sub(1.0, mul(nz, nz)), 0.0)), M("MAXIMUM", nz, .08))
    q = add(slope, mul(add(add(c_(m1), mul(c_(s1), .5)), mul(c_(s3), .6)), R["slope_noise"]))
    # (weaker where the flow itself is weak, so that no ledge runs round a whole hill)
    q = add(q, mul(add(mul(massive, R["massive"]), mul(sub(1.0, massive), R["top"])), ramp(add(b2, mul(c_(m1), .6)), .30, .52)))
    if part == "mask":
        return dict(mask=ramp(q, *R["slope"]))
    # -- two upright planes; in each, two taps of a scan with their own shift, size and hand, chosen by a contour map of noise
    wx = M("POWER", M("ABSOLUTE", ny), 4.0); wy = M("POWER", M("ABSOLUTE", nx), 4.0)
    wx = M("DIVIDE", wx, add(add(wx, wy), 1e-5))                          # weight of the plane whose u runs along x
    wx = ramp(wx, .25, .75)
    pi = mul(tex(N, M("DIVIDE", sx, R["patch"]), M("DIVIDE", sy, R["patch"]))[1], R["patches"])
    fi, fr = M("FLOOR", pi), M("FRACT", pi)
    f2 = ramp(add(fr, mul(c_(s3), .5)), .32, .68)

    def tap(name, tile, u, k, px):
        i = add(fi, float(k))
        a, b, s = M("FRACT", mul(i, .7548777)), M("FRACT", mul(i, .5698403)), add(.84, mul(M("FRACT", mul(i, .6180340)), .34))
        hand = sub(mul(M("GREATER_THAN", M("FRACT", mul(i, .5)), .25), 2.0), 1.0)
        U, W = add(mul(mul(M("DIVIDE", u, tile), s), hand), a), add(mul(M("DIVIDE", z, tile), s), b)
        q_ = lambda k_: P(f"T_Rock{name}_{k_}.jpg") if px > 1024 else os.path.join(MIP, f"T_Rock{name}_{k_}_{px}.png")  # noqa: E731
        c = tex(q_("diff"), U, W, False)[0]
        g = tex(q_("nor_gl"), U, W)
        h = tex(P("T_RockRelief.png"), U, W)[1 + [q[0] for q in SCANS].index(name)]
        return c, mul(mul(c_(g[1]), 2.0), hand), mul(c_(g[2]), 2.0), h

    def plane(name, tile, u):
        A, B = tap(name, tile, u, 0, near), tap(name, tile, u, 1, near)
        return [mixc(f2, A[0], B[0])] + [mixc(f2, A[j], B[j], "FLOAT") for j in (1, 2, 3)]
    S = []
    for i, (name, _, tile, _) in enumerate(SCANS):
        X, Y = plane(name, tile, x), plane(name, tile, y)
        S.append((mixc(wx, Y[0], X[0]), V("SCALE", xyz(X[1], 0.0, X[2]), scale=wx), V("SCALE", xyz(0.0, Y[1], Y[2]), scale=sub(1.0, wx)), mul(mixc(wx, Y[3], X[3], "FLOAT"), R["relief_m"][i])))
    a = ramp(add(scan, mul(c_(m3), .5)), .18, .36); b = ramp(add(scan, mul(c_(m3), .5)), .64, .84)
    b = M("MAXIMUM", b, sub(1.0, massive))                               # the rubbly tops are the blocky scan everywhere
    pick = lambda j, kind="RGBA": mixc(b, mixc(a, S[0][j], S[1][j], kind), S[2][j], kind)  # noqa: E731
    base, hgt = pick(0), pick(3, "FLOAT")
    bend = V("ADD", pick(1), pick(2))
    # from afar the jointed scan stands once more for whole joint blocks: a second size, faded in with the distance (one tap a plane)
    name, _, tile, _ = SCANS[0]
    X, Y = tap(name, tile * R["big"], x, 2, 512), tap(name, tile * R["big"], y, 2, 512)
    mean = (R["texture_mean"],) * 3 + (1.0,)
    m0, m1_ = ramp(dist, 90.0, 380.0), ramp(dist, 900.0, 3000.0)             # what the mipmaps do: a scan melts into its mean where a pixel covers its cracks
    base, bend = mixc(m0, base, mean), V("SCALE", bend, scale=sub(1.0, mul(m0, .85)))
    fa = mul(ramp(add(dist, mul(c_(m1), 90.0)), *R["big_from"]), R["big_share"])
    base = mixc(fa, base, mixc(mul(m1_, .7), mixc(wx, Y[0], X[0]), mean))
    bend = mixc(fa, bend, V("ADD", V("SCALE", xyz(X[1], 0.0, X[2]), scale=wx), V("SCALE", xyz(0.0, Y[1], Y[2]), scale=sub(1.0, wx))))
    # -- colour: what the kit's vertex colours say, from the same causes
    lerp = lambda c, to, f: mixc(f, c, (*to, 1.0) if isinstance(to, tuple) else to)  # noqa: E731
    sat = lambda v: M("ADD", v, 0.0, clamp=True)  # noqa: E731
    c = lerp((*R["grey"], 1.0), R["mauve"], sat(add(add(mv, .30), mul(c_(b1), 1.6))))
    c = lerp(c, R["pale"], sat(add(add(-.04, mul(c_(m1), 1.3)), mul(c_(s2), .9))))
    c = lerp(c, R["ochre"], mul(ramp(add(m2, mul(c_(s1), .6)), .60, .86), .55))
    v = add(1.0, add(add(mul(c_(b2), .9), mul(c_(m3), .5)), mul(c_(s3), .4)))
    c = V("SCALE", c, scale=mul(mul(v, add(tone, .5)), R["tint"] * R["cavity"]))
    c = lerp(c, R["tuff"], mul(tuff, .72))
    drip = M("MAXIMUM", ramp(add(d1, mul(c_(s1), .25)), .52, .70), mul(ramp(k1, .56, .72), .9))
    runs = sat(M("MAXIMUM", drip, mul(wet, .95)))
    c = V("SCALE", c, scale=sub(1.0, mul(runs, .38)))
    dry = sub(1.0, runs)
    c = lerp(c, R["gold"], mul(mul(ramp(b3, .46, .64), ramp(add(s2, mul(c_(m2), .5)), .44, .66)), mul(dry, .38)))
    c = lerp(c, R["lichen"], mul(mul(ramp(add(s1, mul(c_(m3), .7)), .56, .74), dry), .14))
    c = lerp(c, R["moss"], mul(ramp(add(add(d2, mul(c_(s2), .4)), mul(sub(1.0, massive), .10)), .60, .76), .50))
    c = lerp(c, R["sod"], mul(ramp(add(add(d3, mul(c_(s1), .5)), mul(ramp(place, .45, .80), .12)), .60, .74), .45))
    # the sea's belts, by height only: wrack and barnacles, green film, black lichen (cliffs/skin.py tide)
    zz = add(z, add(mul(c_(m3), 3.0), mul(c_(s2), 2.0)))
    belt = lambda lo0, lo1, hi0, hi1: mul(ramp(zz, lo0, lo1), sub(1.0, ramp(zz, hi0, hi1)))  # noqa: E731
    c = lerp(c, (.050, .048, .045), mul(belt(1.5, 2.6, 3.6, 5.8), .85))
    c = lerp(c, (.088, .076, .058), mul(sub(1.0, ramp(zz, 1.6, 2.6)), .75))
    c = lerp(c, (.260, .242, .198), mul(mul(belt(0., .7, 1.6, 2.6), ramp(s1, .42, .62)), .6))
    c = lerp(c, (.092, .125, .024), mul(mul(belt(1.0, 1.9, 3.0, 4.4), ramp(m2, .48, .66)), .75))
    tx = V("SCALE", base, scale=1.0 / R["texture_mean"])
    col = V("MAXIMUM", V("MULTIPLY", c, tx), (R["floor"],) * 3)
    fade = sub(1.0, mul(ramp(dist, *R["far"]), .45))
    return dict(color=col, bend=V("SCALE", bend, scale=mul(fade, R["bump_near"])), rough=sub(.90, mul(runs, .34)), height=hgt)


if __name__ == "__main__":
    bake(); mips()
    print(json.dumps(R))
