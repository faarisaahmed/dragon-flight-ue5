import numpy as np

import boats as O
import hb as H
import nets as N
from hb import B, Geo, HEMP, HW, IRON, TROPE, X, frame, norm, rotz, smooth, st, tint, Z3


def _test_nets(rng):
    g = Geo()
    B.log(g, (0, -1.6, 1.8), (0, 1.6, 1.85), .09, .085, rng, H.DW)
    N.hung(g, (0, -1.5, 1.8), (0, -.1, 1.82), rng, drop=1.5, ground=0)
    N.hung(g, (0, .1, 1.82), (0, 1.5, 1.84), rng, drop=.95, over=.75, ground=0, kind="old")
    N.heap(g, (1.3, 0, 0), .45, .30, rng)
    N.furl(g, (-.8, -1.4, .3), (-.8, 1.4, .35), .085, rng)
    return g


REG = dict(_test_nets=(_test_nets, "test"))
