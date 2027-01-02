"""Writes what grass/steep.py and the stream material of scenes/kit.py do, for the Unreal importer: MANIFEST_plants.json ground.steep, MANIFEST_terrain.json importer.steep_ground and water.M_Stream_look.
python3 Tools/Photoreal/grass/steep_manifest.py      (after grass/manifest.py and terrain/manifest.py, which write these files anew)"""
import json
import os

PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal")

GROUND = dict(
    what="Grassland on slopes over 23 degrees (rise over run .42) within 300 m (fades from 340 to 400 m): small steps along the slope, humps, scars of earth, and every pattern laid on from the side. Code: Tools/Photoreal/grass/steep.py (shape, noises), terrain/lowland.py (SIDE), grass/far.py (sward). Gentle ground is unchanged",
    samplers=dict(limit="16 samplers in one material", answer="no new texture and no new sampler: everything here reads T_RockNoise and the pl_sward and Ground maps that M_Land has already, all with Sampler Source = Shared: Wrap. What grows is the number of lookups, not of samplers", check="the material's Stats must still say 16 or less"),
    projection="p = world metres, n = normal of the bare height map, z up. |n|^5 weights, that from above x 1.6, normalised; u, v = (x, y) from above, (x, z) from the south, (y, z) from the east. Either three lookups, or one with the side drawn by lot for each pixel (interleaved gradient noise, temporal anti-aliasing). Turn the normal's two slopes back with the way up the slope. For pl_sward_fine, _nap (both layings and the 86 m one) and all Ground/ maps. Under 20 degrees more than 99 % comes from above, so flat ground keeps its look",
    borders=dict(what="the noise of 9 m and 2.1 m that draws the borders of heather, scree and turf: on slopes lerp(from above, from the side, smoothstep(.50, .78, slope)); from the side v = z x 1.35", unreal="two or three more lookups of T_RockNoise in M_Land. Blender has no room for it in its shader and takes it ready made from attributes of the mesh (nf, ng)", if_too_dear="bake it with the cover weights into a runtime virtual texture of 25 cm a texel round the camera, which the plants then read too"),
    steps=dict(phase="z / .66 + w, and a second set z / .47 + 1.3 w; w = 2.6 N(27 m) + 2.6 N(9.3) + 1.35 N(3.7) + .30 N(1.4), N = smooth noise 0..1 over x, y. On sheer turf (k = smoothstep(.85, 1.35, slope)) w + k (2.3 M(6) + 1.1 M(2.3)), M = the same noise over (x + 1.7 z, y + 1.3 z), and the depth x (1 - k (1 - smoothstep(.44, .68, M(3.3)))): without it they lie as even as a ladder", profile="tread 70 % of a step, front 30 %: +.5 -> -.5 -> +.5, x .30 m and .22 m", forks="the sets take turns by smoothstep(.46, .56, .6 N(9) + .4 N(3.1))", where="x smoothstep(.42, .62, .45 N(34) + .30 N(10) + .25 N(3.4)) x smoothstep(.18, .62, N(2.3)) x (.75 + .75 N(6.1)): short pieces in patches. Over slope 1.35 (bare rock with turf on its ledges) 30 % more of the ground and 1.4 times as deep; gone from 2.5 to 3.3. All alike and all over, steps of .62 m were the fish scales seen from the air", colour="the front of a step 30 % darker"),
    humps="(.42 N(7) + .36 N(3.1) + .25 N(1.35) + .12 N(.62)) m, each N - .5, x smoothstep(.45, .8, slope); colour x (1 + .55 h), h = the three smaller ones",
    scars="earth (lowland.py soil) and 16 cm deeper where .42 N(3.3) + .26 N(1.05) + .12 N(.4) + .30 lip passes .715 to .775, in patches of 19 m",
    unreal_relief="gaming PC: landscape Nanite displacement (add to the height output of low_land, magnitude 1 m) within 300 m. Mac mini: normal only, from the same function at three points, or the two sets left out beyond 120 m; the plants and stones carry most of it",
    plants=dict(system="ADragonScatter, the kinds Nap and Tuft of `near`/`nap` in MANIFEST_plants.json ground, allowed where slope < 1.30 + 1.5 (.6 N(3.4) + .4 N(1.2))^1.5, in patches, instead of .98", clumps="0 to 56 m: as on the flat, 5.5 a square metre, for slopes over .98; upright is 35 % of the way from the slope's normal to the vertical", tufts="30 to 385 m: PL_sward tuft 55 %, meadow 30 %, rough 15 %; on dry ground old 70 %, rough 30 %. Tried at 3.6 a square metre, kept where clamp(.46 + 1.1 front + .9 hump) x clamp(1.7 N(4) + .05) x clamp(1.25 - d / 400, .3, 1) passes a random number. Scale about 1.4 (lognormal, sigma .34) x (1 + d / 330). On the Mac mini to 160 m", nap="42 to 380 m: .24 a square metre, as on the flat", heather="24 to 190 m, slopes .42 to 1.2, where heath wins: bushes PL_heather_green_a, _b, _flower_a to _c, scale 1.1 to 2, up to 1.3 a square metre. In the game PL_heather_*_drift or a far LOD: these files have 50 000 to 350 000 triangles", lod="by distance as in `near`; no shadow maps"),
    stones=dict(meshes="boulder_angular_a/_b, boulder_sea_a/_b, boulder_split_a/_b of Cliffs/", size_m="lognormal, median .33, sigma .72, .10 to 2.4", where="slopes .36 to 1.35: one on 70 square metres, companies (noise of 23 and 6 m) up to ten times as many, more where `stony` is high; sunk by a quarter", colour="M_BasaltDark x (1 to 1.6 by PerInstanceRandom), grey lichen (.118, .116, .098) on top", system="ADragonScatter, Nanite instances"),
    not_done="Unreal was not opened; the milliseconds of all this are not known.")
WATER = dict(
    what="M_Stream as the pictures draw it since 1 January, 21:00 (scenes/kit.py stream_material): the mesh, its width and its course are unchanged. Needs no new texture: the noises are T_RockNoise at UV0 / the sizes below (metres across, along), one shared sampler",
    reach=".7 noise(60, 15) + .3 noise(9, 5): riffle = smoothstep(.49, .60, reach + .5 R), pool = 1 - smoothstep(.38, .48, reach); R = COLOR_0.R", colour="bed (.010, .009, .006) to (.052, .041, .024) in patches of .35 m; pool (.0045, .0055, .0045); riffle 45 % towards (.060, .058, .046)",
    foam="smoothstep(.675, .90, .62 R + .34 riffle + .42 noise(.16, 1.5) + .46 noise(1.1, .42)) x (.12 + .88 smoothstep(.44, .60, noise(1.5, .8) + .22 R): white in patches with dark water between x (.45 + .55 lace) x (1 - .38 far), colour (.66, .70, .70), roughness + .5; lace = a cell edge pattern of 14 cm", stones="white collar and two tails behind stones in the water: in the game DistanceToNearestSurface under 15 cm (Global Distance Field), stretched downstream by reading it a second time 40 cm upstream, and broken by the same noises; on the Mac mini from the vertex colour alone",
    specular="Specular .25, in a pool .08: seen along the water a pool stays dark and does not turn into a strip of sky", roughness=".03 + .07 far + riffle x (.05 + .28 far), far = smoothstep(25, 200 m)", ripples="waves of .9 x .55 m (6 cm) and .26 x .17 m (2.6 cm) along UV0, x (.10 + 1.9 riffle + .42 in a run); pan them along V at .6 m/s, in a riffle 1.2 m/s",
    bed="lowland.py: pale gravel, dark silt (.040, .036, .030) and moss by turns in place of one grey; the wet dark edge is .35 to 1.25 m wide by noise of 9 m")


def put(path, f):
    J = json.load(open(path)); f(J); json.dump(J, open(path + ".tmp", "w"), indent=1); os.replace(path + ".tmp", path); print("written", os.path.basename(path))


def main():
    put(os.path.join(PR, "Plants", "MANIFEST_plants.json"), lambda J: J["ground"].update(steep=GROUND))
    put(os.path.join(PR, "World", "MANIFEST_terrain.json"), lambda J: (J["importer"].update(steep_ground=GROUND), J["water"].update(M_Stream_look=WATER)))


if __name__ == "__main__":
    main()
