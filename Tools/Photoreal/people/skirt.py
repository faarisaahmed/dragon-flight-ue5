"""The women's skirt (called by wear.py): its cut and its bone weights, written down together, because one cannot be right without the other.

Why the old skirt failed. It flared evenly all round: at the hem the front stood 24 cm before the shin. Skinning turns that distance with the thigh, so that seated
it stood 24 cm above the knee like an umbrella. Below the knee it began to follow the calf 14 cm above the joint, so that a running knee came through; and it ended
so high that it could not reach over the knees and down the shins.
  cut:     the front hangs straight from the belly, 4-10 cm before knee and shin (the front panel of a kirtle has no gores); the width sits at the sides and behind,
           where the gores are. The folds of the drape stay. The hem is at the ankle bone.
  weights: a sheet round both legs: pelvis -> thigh over the hip joint, thigh -> calf just BELOW the knee, so that the cloth lies over the kneecap, and in front the
           last hand's breadth goes with the foot, so that it hangs over the instep. Behind it follows the calf only half. Left and right change over in a band
           in the middle: wide at the lap, where the stuff goes in one sweep from thigh to thigh, narrower at the knees, which must not come out beside it; a little
           left of the middle in front and right of it behind, because in her run (run_f) the hips are turned and the right leg crosses before the left one.
"""
import numpy as np
from scipy import ndimage as ND
from scipy.interpolate import RegularGridInterpolator
from scipy.spatial import cKDTree

from fold import soft4

ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))


def cut(B, y, free, wz, front=(-0.128, -0.155, -0.110), side=(0.185, 0.275), back=(0.125, 0.295), square=2.6):
    """y: the sheet in idle. front/side/back: how far it stands from the middle at the belt, (at the knee,) and at the hem, in metres."""
    y = y.copy(); v = np.nonzero(free & (y[:, 2] < wz - 0.02))[0]; z0 = y[v, 2].min(); cy = 0.01; q = y[v, :2] - [0, cy]; r = np.hypot(*q.T); th = np.arctan2(q[:, 0], -q[:, 1]); z = y[v, 2]
    # the drape without its folds, by height and direction
    zs = np.arange(z0, wz + 0.02, 0.02); ts = np.linspace(-np.pi, np.pi, 73); T = np.concatenate([np.column_stack([z / 0.02, (th + o) / 0.087]) for o in (-2 * np.pi, 0, 2 * np.pi)])
    j = cKDTree(T).query(np.stack(np.meshgrid(zs / 0.02, ts[:-1] / 0.087, indexing="ij"), -1).reshape(-1, 2), k=8)[1]; R = ND.gaussian_filter(np.tile(r, 3)[j].mean(1).reshape(len(zs), -1), (2, 3.0), mode=("nearest", "wrap"))
    now = RegularGridInterpolator((zs, ts), np.column_stack([R, R[:, 0]]), bounds_error=False, fill_value=None)(np.column_stack([z, th]))
    u = np.clip((wz - z) / (wz - z0), 0, 1); kn = (wz - B.H("calf_l")[2]) / (wz - z0); F = cy - np.interp(u, [0, 0.3, kn, 1], [front[0], front[0] - 0.006, front[1], front[2]]); X = side[0] + (side[1] - side[0]) * u ** 0.9; K = back[0] + (back[1] - back[0]) * u - cy
    c, s = np.cos(th), np.abs(np.sin(th)); n = np.where(c > 0, square, 2.0); ring = ((np.abs(c) / np.where(c > 0, F, K)) ** n + (s / X) ** n) ** (-1 / n); t = ss((wz - 0.04 - z) / 0.22)
    y[v, :2] = np.column_stack([np.sin(th), -np.cos(th)]) * (now * (1 - t) + ring * t + (r - now) * (1 - 0.25 * t))[:, None] + [0, cy]; return y


BAND = ((-0.32, 0.08), (-0.04, 0.055), (0.09, 0.12), (0.39, 0.15))                # height over the knee: half the width in which left passes into right


def weights(B, y, W0, f, band=BAND, wider=1.4, over=(0.020, -0.015), calf_behind=0.55, foot=0.85):
    """f: 0..1 per point, how far it is skirt and not bodice."""
    kz, tz, az = B.H("calf_l")[2], B.H("thigh_l")[2], B.H("foot_l")[2]; z = y[:, 2]; left = np.sign(B.H("calf_l")[0]); bk = ss((y[:, 1] + 0.02) / 0.12)
    h = ss((tz + 0.10 - z) / 0.20); c = ss((kz - 0.02 - z) / 0.12) * (1 - (1 - calf_behind) * bk); g = foot * ss((az + 0.255 - z) / 0.18) * (1 - bk)
    b = np.interp(z - kz, *zip(*band)) * (1 + (wider - 1) * bk); l = ss(((y[:, 0] * left - over[0] * (1 - bk) - over[1] * bk) + b) / (2 * b)); T = np.zeros_like(W0); T[:, B.bi["pelvis"]] = 1 - h
    for d, m in (("l", l), ("r", 1 - l)):
        T[:, B.bi["thigh_" + d]] = h * (1 - c) * m; T[:, B.bi["calf_" + d]] = h * c * (1 - g) * m; T[:, B.bi["foot_" + d]] = h * c * g * m
    return soft4(W0 * (1 - f[:, None]) + T * f[:, None])
