"""Branching: one generic grower for heather, willow, juniper and the trees."""
import numpy as np
from plib import norm, tubes, smooth


class Wood:
    """Collects branches as polylines; ends hold the living tips."""
    def __init__(self):
        self.br = []     # (points (S,3), radii (S,), level, bend at start, bend at end, parent radius)

    def draw(self, geo, mat, sides=(10, 8, 6, 5, 4, 3), pick=None, level0=0, **k):
        by = {}
        for P, R, lv, b0, b1, ph in self.br:
            if lv >= level0:
                by.setdefault((len(P), min(lv, len(sides) - 1)), []).append((P, R, b0, b1, ph))
        for (S, lv), l in by.items():
            t = np.linspace(0, 1, S)[None]
            b0, b1 = np.array([q[2] for q in l])[:, None], np.array([q[3] for q in l])[:, None]
            kk = pick(lv, len(l)) if pick else {}
            tubes(geo, kk.pop("mat", mat), np.stack([q[0] for q in l]), np.stack([q[1] for q in l]), sides=sides[lv], bend=b0 + (b1 - b0) * t, phase=np.array([q[4] for q in l]), **{**k, **kk})


def path(rng, p0, d0, L, S, wander=.15, up=0.0, wind=None, gravity=0.0, curl=None):
    """A branch's course: S points from p0 along d0, bending by up (towards the light), wind (vector) and gravity as it goes."""
    P, d = [np.asarray(p0, float)], norm(np.asarray(d0, float))
    st = L / (S - 1)
    w = np.zeros(3) if wind is None else wind
    for i in range(S - 1):
        t = i / (S - 1)
        d = norm(d + (rng.normal(0, wander, 3) + np.array([0, 0, up - gravity * t]) + w * (.4 + t)) / (S - 1) * 3)
        P.append(P[-1] + d * st)
    return np.array(P)


def interp(P, t):
    x = np.clip(t, 0, 1) * (len(P) - 1)
    i = min(int(x), len(P) - 2)
    return P[i] + (P[i + 1] - P[i]) * (x - i), norm(P[i + 1] - P[i])


def perp(rng, d, angle, az=None):
    """A direction at angle from d; az picks which side."""
    r = np.array([0, 0, 1.0]) if abs(d[2]) < .9 else np.array([1.0, 0, 0])
    a = norm(np.cross(d, r))
    b = np.cross(d, a)
    az = rng.random() * 6.283 if az is None else az
    return norm(d * np.cos(angle) + (a * np.cos(az) + b * np.sin(az)) * np.sin(angle))
