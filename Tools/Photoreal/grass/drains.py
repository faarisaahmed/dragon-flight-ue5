"""The drains of the pastures as years leave them.   drains.tame(lowland): from then on lowland.low() gives them so, in the relief, the materials and the plants alike; streams keep their course.
terrain/lowmaps.py draws the drains as straight, parallel lines of one depth into Lines_8192.png. Dug by hand long ago they wander by a few decimetres, and about half of them have silted up and lie under grass and rush.
terrain/view.py can take this over with the same call. In the game: the same four lines where M_Archipelago reads Lines_8192 (T_RockNoise at 22 and 150 m)."""
import os

WANDER, TILE = 2.6, 22.                                          # metres x noise (+-.17 on average): .45 m to either side, in bends of 3.7 to 7 m
SILT = (.45, .56)                                                # of the slow noise: under it an open drain, over it silted up


def tame(lowland):
    if getattr(lowland, "drains_raw", None):
        return
    raw = lowland.drains_raw = lowland.maps; K = os.path.join(lowland.GR, "Rock", "T_RockNoise.png")

    def maps(c, x, y):
        M = raw(c, x, y); a = c.tex(K, x / TILE + .19, y / TILE + .43)[1] - .5; s = c.tex(K, x / 150. + .07, y / 150. + .77)[1]
        drain = 1. - c.ramp(M["half"] * 255. / 32., .42, .62); gone = c.ramp(s + a * .30, *SILT) * drain
        M["side"] = M["side"] + a * (WANDER * 8. / 255.) * drain; M["run"] = M["run"] + gone * (8.5 * 16. / 255.)          # a run beyond its end: lip, cut and wet border close, a last trace of rush stays
        return M
    lowland.maps = maps
