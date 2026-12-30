"""The rock of the landscape: one recipe, used by view.py exactly as written here and written into the manifest for the Unreal material.

    bl.py --cmd python3 rockmat.py        bakes the textures -> Data/Photoreal/Ground/Rock/ (needs flows.py's strata table in World/)

Everything is sampled by world position (metres; x east, y north here = -UE Y, z up), nothing is baked per place, so the land and the cliff pieces can share it."""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "Data", "Photoreal", "Ground", "Rock")
MIP = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain", "rockmips")
WORLD = os.path.join(ROOT, "Data", "Photoreal", "World")
SCANS = [("Jointed", "marble_cliff_04", 14.0, 1.10), ("Sheet", "marble_cliff_05", 16.0, 1.45), ("Block", "marble_cliff_06", 9.0, 1.45)]        # name, scan, metres per tile (as on the cliff kit), normal gain

R = dict(
    # places in the pile
    lut=dict(z0=-128.0, span=2048.0, wobble_m=1.6),
    # colour, linear; the same palette as the cliff kit (cliffs/skin.py paint)
    grey=(.110, .102, .093), mauve=(.110, .088, .079), pale=(.188, .178, .163), ochre=(.140, .096, .058), tuff=(.100, .056, .044), gold=(.200, .138, .052), lichen=(.225, .222, .160), moss=(.052, .068, .022), sod=(.088, .092, .030),
    texture_mean=.40, tint=.66,
    # noise lookups: metres per tile of T_RockNoise
    broad=310.0, mid=57.0, small=9.0, streak=(41.0, 900.0), curtain=(150.0, 5200.0), patch=95.0, patches=13.0,
    # rock where the slope (rise over run) passes this
    slope=(1.14, 1.32), slope_noise=.26, massive=.24, top=-.42,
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


# ------------------------------------------------------------------------------------------------------------------------ the shader, in Blender's nodes
def rock(t, pos, wet, bpy, part="surface", near=1024):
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
    nn = t.new("ShaderNodeSeparateXYZ"); t.link(ge.outputs["Normal"], nn.inputs[0]); nx, ny, nz = nn.outputs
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
    c = V("SCALE", c, scale=mul(mul(v, add(tone, .5)), R["tint"]))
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
    col = V("MULTIPLY", c, tx)
    fade = sub(1.0, mul(ramp(dist, *R["far"]), .45))
    return dict(color=col, bend=V("SCALE", bend, scale=mul(fade, R["bump_near"])), rough=sub(.90, mul(runs, .34)), height=hgt)


if __name__ == "__main__":
    bake(); mips()
    print(json.dumps(R))
