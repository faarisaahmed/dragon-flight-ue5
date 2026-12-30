"""Ground cover of a piece of land from its shape: the same layers as LandscapeShader.inl (weights sum to 1), plus a colour field.

cover(H, cell, x0, z0, ...) works on any grid; used for the review renders and for the masks that ship."""
import numpy as np
from scipy import ndimage

import common as C

sm = C.smooth
G = ndimage.gaussian_filter
LAYERS = ["Rock", "Scree", "Grass", "Heath", "Bog", "Forest", "Sand", "Shingle", "Boulder", "Snow", "Peat"]


def noise(x, z, wl, seed, octaves=4):
    """world-space value noise (same everywhere whatever the crop), about unit variance"""
    rng = np.random.default_rng(seed)
    tab = rng.standard_normal((256, 256)).astype(np.float32)
    out, amp, tot = 0.0, 1.0, 0.0
    a = 0.6
    for o in range(octaves):
        ca, sa = np.cos(a + o * 1.1), np.sin(a + o * 1.1)
        u, v = (x * ca - z * sa) / wl + o * 17.3, (x * sa + z * ca) / wl + o * 9.1
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        fu, fv = u - i, v - j
        fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
        q = lambda dj, di: tab[(j + dj) & 255, (i + di) & 255]  # noqa: E731,B023
        out = out + amp * ((q(0, 0) * (1 - fu) + q(0, 1) * fu) * (1 - fv) + (q(1, 0) * (1 - fu) + q(1, 1) * fu) * fv) * 1.5
        tot += amp * amp
        amp *= 0.55
        wl /= 2.03
    return (out / np.sqrt(tot)).astype(np.float32)


def snowline(x, z):
    wob = 1800.0 * np.sin(x / 5200.0 + 0.7) + 900.0 * np.sin(x / 2100.0 + 2.1)
    cold = sm(0, 1, np.clip((-z - 9000.0 + wob) / 9000.0, 0, 1))
    return 480.0 + (40.0 - 480.0) * cold, cold


def cover(H, cell, X, Z, ha, sd, scree=None, forest=None, volc=0.0, moor=0.0, ice=0.0, wear=0.0):
    """H metres, ha catchment in hectares, sd metres from the shore (+ on land). -> dict of weights, wet (0..1), green (0..1)"""
    gy, gx = np.gradient(H, cell)
    s = np.hypot(gx, gy)
    k = max(1.0, 11.0 / cell)
    curv = (H - G(H, 2.2 * k)) / (2.2 * k * cell)                      # + on brows, - in hollows
    big = np.hypot(*np.gradient(G(H, 60 / cell), cell))
    n1, n2, n3 = noise(X, Z, 640, 1), noise(X, Z, 150, 2), noise(X, Z, 34, 3, 3)
    n4 = noise(X, Z, 11, 4, 3) * float(np.clip((9.0 - cell) / 6.0, 0, 1))                 # tussock and stone, on fine grids only
    # the thin flows: every few metres of height a hard rib and a soft one, dipping gently together
    hs = H + 0.022 * X + 0.013 * Z + 9.0 * n1 + 1.6 * n2
    rib = np.cos(2 * np.pi * hs / 13.0) * 0.6 + np.cos(2 * np.pi * hs / 5.3 + 1.0 + n1) * 0.4 * float(np.clip((8.0 - cell) / 5.0, 0, 1))
    snowl, cold = snowline(X, Z)
    w = {}
    # bare rock: the walls and the bands; lips and knolls worn through the turf
    rock = sm(1.02, 1.42, s + 0.10 * n3 + 0.06 * n2 + 0.08 * n4 + 0.10 * rib * sm(0.45, 0.8, s) * (1 - sm(1.8, 2.8, s)) + 0.6 * np.clip(curv, 0, 0.5))
    lip = sm(0.055, 0.15, curv + 0.018 * n3 + 0.012 * n2) * sm(0.5, 0.8, s) * 0.9
    fell = sm(0.62, 1.05, (H + 60 * n1 + 40 * n2) / (snowl * 0.95)) * 0.9
    knoll = sm(0.05, 0.12, curv + 0.03 * n3) * fell
    rock = np.maximum(np.maximum(rock, lip), knoll)
    rock = np.maximum(rock, sm(1.5, 2.4, n2 * 0.7 + n3 * 0.55 + n1 * 0.2) * sm(0.15, 0.4, s) * 0.9 * sm(30, 120, H))
    rock = np.maximum(rock, volc * sm(-0.1, 0.9, n2 + 0.5 * n3) * 0.8 * sm(0.05, 0.3, s + 0.1))
    # scree: under the bands and down the gullies, more of it the higher
    loose = 0 if scree is None else sm(0.15, 0.9, scree)
    sc = sm(0.62, 0.86, s + 0.08 * n2 + 0.08 * n3 + 0.05 * n4) * np.clip(-0.12 + 0.75 * fell + 0.55 * sm(0.03, 0.12, -curv) + 0.30 * n2 + 0.2 * n3, 0, 1)
    sc = np.maximum(sc, fell * sm(-0.6, 0.7, n2 + 0.7 * n3) * 0.85)
    sc = np.maximum(sc, np.clip(loose * sm(0.5, 0.7, s) * (0.7 + 0.4 * n2), 0, 1))
    gully = sm(3, 14, ha) * sm(0.28, 0.6, s)
    sc = np.maximum(sc, gully * 0.75)
    left = 1 - rock
    w["Rock"] = rock
    w["Scree"] = np.clip(sc, 0, 1) * left
    left = left - w["Scree"]
    # the shore: boulders under the banks, shingle in the bays, sand where it is flat
    hh = H + 0.8 * n3
    shore = (1 - sm(3.0, 6.5, hh)) * sm(-60, -10, 40 - np.maximum(sd, 0))
    flat = 1 - sm(0.05, 0.13, s + 0.02 * n2)
    shore = np.where(sd <= 0, 1.0, shore)
    sand = shore * flat * sm(-0.35, 0.25, n1 + 0.25 * n2 + 0.3)
    boulder = shore * sm(0.10, 0.26, s + 0.04 * n2)
    w["Sand"] = sand * left
    w["Boulder"] = np.clip(boulder, 0, 1) * (left - w["Sand"])
    w["Shingle"] = shore * (left - w["Sand"] - w["Boulder"])
    left = np.clip(left - w["Sand"] - w["Boulder"] - w["Shingle"], 0, 1)
    if cell < 9:                                                                # the bed of a stream: washed gravel, stones where it falls faster
        bed = sm(16, 34, ha + 6 * n4) * (1 - sm(0.45, 0.8, s)) * left
        st = sm(0.10, 0.28, s + 0.03 * n3)
        w["Shingle"] = w["Shingle"] + bed * (1 - st); w["Boulder"] = w["Boulder"] + bed * st
        left = left - bed
    # snow lies where the wind drops it and the sun does not reach: hollows, the lee (north-east) side, gully floors, the foot of faces.
    # the height only decides how much of that ground still holds it; the edge follows metre-scale relief, broken 0.5 to 5 m
    base_ = np.maximum(snowl, 110.0)
    shade = np.clip((gy - 0.7 * gx) / np.maximum(s, 0.08) / 1.22, -1, 1) * sm(0.06, 0.4, s)
    hollow = np.clip(-curv, -0.16, 0.20) / 0.16
    wide = np.clip((G(H, 45 / cell) - H) / 14.0, -1, 1)
    gut = sm(1.2, 5, ha) * sm(0.35, 0.65, s)
    have = 1.9 * (H + 45 * n1 + 25 * n2 - base_) / 130.0
    lie = np.clip(have, -1.5, 1.7) + 0.95 * hollow + 0.70 * wide + 0.65 * shade + 0.8 * gut * sm(-1.4, -0.3, have) + 0.42 * n2 + 0.62 * n3 + 0.60 * n4
    snow = sm(0.10, 0.85, lie - 0.60) * (1 - sm(0.76, 1.02, s + 0.05 * n3)) * sm(-1.45, -0.9, have) * sm(25, 60, H)
    snow = np.maximum(snow, sm(0.2, 0.6, ice) * (1 - sm(1.0, 1.5, s)))
    late = sm(-0.35, 0.30, lie - 0.55) * sm(-1.45, -0.9, have) * (1 - snow)                        # ground just come out from under it: flat dead straw
    for q in w:
        w[q] = w[q] * (1 - snow)
    w["Snow"] = snow
    left = left * (1 - snow)
    wet = np.clip(sm(3, 22, ha) * (1 - sm(0.25, 0.6, s)) + sm(0.02, 0.09, -curv) * 0.5 * (1 - sm(0.3, 0.7, s)), 0, 1)
    wet = np.maximum(wet, sm(4, 16, ha) * sm(0.65, 1.0, s)).astype(np.float32)                  # the rock a stream falls down: black and dripping, moss at the edges
    fo = 0.0 if forest is None else 0.85 * sm(0.30, 0.95, forest + 0.20 * n3 + 0.16 * n4) * sm(0.22, 0.50, forest)          # needles and leaves lie only under trees
    w["Forest"] = left * fo
    left = left - w["Forest"]
    bog = sm(0.35, 0.95, wet + 0.14 * n2 + 0.14 * n3 + 0.12 * n4 + 0.25 * moor) * (1 - sm(0.09, 0.22, s))
    w["Bog"] = left * bog * 0.95
    left = left - w["Bog"]
    peat = bog * sm(0.75, 1.3, n3 + 0.4 * n2) * sm(0.02, 0.06, s)       # hags: bare black banks
    w["Peat"] = w["Bog"] * peat
    w["Bog"] = w["Bog"] - w["Peat"]
    w["Peat"] = np.maximum(w["Peat"], wear * left)
    left = np.clip(left - np.maximum(wear * left, 0), 0, 1)
    heath = 0.90 * sm(0.0, 1.05, 0.13 + 0.20 * n2 + 0.16 * n1 + 0.24 * n3 + 0.28 * n4 + sm(80, 330, H) * 0.34 - wet * 0.6 + 0.45 * moor - 0.3 * sm(0.25, 0.6, big) - 0.35 * (1 - sm(20, 160, sd)) + 1.2 * np.clip(curv, -0.1, 0.12))
    w["Heath"] = left * heath
    w["Grass"] = left * (1 - heath)
    tot = sum(w.values())
    w = {k: (np.clip(v, 0, 1) / np.maximum(tot, 1e-3)).astype(np.float32) for k, v in w.items()}
    # how fresh the turf is: flushes, gullies, bird cliffs and home fields bright; ridges and north slopes straw and olive
    green = np.clip(0.64 + 0.36 * wet + 0.12 * n1 + 0.10 * n2 + 0.12 * n3 + 0.10 * n4 - 0.20 * sm(120, 420, H) + 0.18 * (1 - sm(30, 250, sd)) - 1.0 * np.clip(curv, -0.1, 0.2) - 0.45 * late, 0, 1)
    return w, wet.astype(np.float32), green.astype(np.float32)
