"""Feathers at barb level (numpy + numba): one image per feather, drawn barb by barb from a width profile and a colour map.

A feather image is (H, W, 5) float32: R G B (sRGB 0..1), alpha, relief (mm). Row 0 is the TIP, the last row the root; the shaft is
the straight line x = cx * W. Widths are fractions of the feather's length, so an image maps onto any card or splat of that aspect.
"""
import numpy as np
import numba as nb
import cv2

np.seterr(all="ignore")


@nb.njit(cache=True)
def _h(i, k):
    x = (int(i) * 374761393 + int(k) * 668265263) & 0xFFFFFFFF
    x = ((x ^ (x >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((x ^ (x >> 16)) & 0xFFFFFF) / 16777216.0


@nb.njit(cache=True)
def _n(x, k):
    i = np.floor(x)
    f = x - i
    f = f * f * (3 - 2 * f)
    return _h(i, k) * (1 - f) + _h(i + 1, k) * f


@nb.njit(cache=True, parallel=True, fastmath=True)
def _draw(H, W, cx, asp, wl, wr, cmap, NB, slope, tsep, ragged, down, shaft_w, shaft_c, shaft_mix, splits, wave, seed, tone, jit):
    out = np.zeros((H, W, 5), np.float32)
    n, m = cmap.shape[0], cmap.shape[1]
    nw = len(wl)
    for r in nb.prange(H):
        v = 1.0 - (r + 0.5) / H
        q = min(max(v, 0.0), 1.0) * (nw - 1)
        a = min(int(q), nw - 2)
        g = q - a
        L, R = wl[a] * (1 - g) + wl[a + 1] * g, wr[a] * (1 - g) + wr[a + 1] * g
        for c in range(W):
            X = ((c + 0.5) / W - cx) * asp                  # across, in feather lengths
            side = 0 if X < 0 else 1
            d = abs(X)
            w = max(L if side == 0 else R, 1e-4)
            t = d / w
            k = slope * (0.55 + 0.55 * v)
            v0 = v - d * k * (0.75 + 0.35 * min(t, 1.3))    # where this barb leaves the shaft
            wob = (_n(v0 * 23 + side * 50, seed + 1) - 0.5) * wave * t * t
            v0 += wob
            fi = v0 * NB
            i = np.floor(fi)
            f = abs(2 * (fi - i) - 1)                       # 0 on the barb, 1 between two barbs
            rnd = _h(i + side * 5000, seed + 2)
            clump = _n(fi / 7.0 + side * 99, seed + 3)
            # the pennaceous vane is closed out to tsep, then the barbs part
            ln = 1.0 - ragged * (0.75 * rnd * rnd + 0.6 * (clump - 0.35))
            dn = 1.0 if down <= 0 else min(max((down - v0) / (down * 0.6), 0.0), 1.0)
            ts = tsep * (1 - 0.75 * dn)
            opened = min(max((t - ts) / max(1e-3, 1.0 - ts), 0.0), 1.0)
            fw = 1.02 - 0.80 * opened ** 1.3 - 0.35 * dn * (0.3 + 0.7 * t)
            al = min(max((fw - f) / 0.35 + 0.5, 0.0), 1.0)
            al *= min(max((ln - t) / (0.05 + 0.25 * ragged) + 0.5, 0.0), 1.0)
            if splits > 0:                                  # the vane unzipped along a barb here and there
                b = _n(v0 * 11 + side * 31, seed + 5)
                gap = (b - (1 - splits)) * 3.0
                if gap > 0:
                    e = abs(v0 * 11 - np.floor(v0 * 11) - 0.5) * NB / 11
                    if e < gap * 6 * t:
                        al *= 0.0
            if v0 < 0:
                al *= max(0.0, 1 + v0 * 40)
            tip = (1 - v) * H
            if tip < 1.5:
                al *= tip / 1.5
            # colour from the map, broken up along the barbs
            vc = v + ((rnd - 0.5) * 1.1 + (clump - 0.5)) * jit
            pv = min(max(vc, 0.0), 1.0) * (n - 1)
            pu = min(max(0.5 + 0.5 * (-1 if side == 0 else 1) * min(t, 1.0), 0.0), 1.0) * (m - 1)
            y0, x0 = min(int(pv), n - 2), min(int(pu), m - 2)
            fy, fx = pv - y0, pu - x0
            sh = (0.93 + 0.07 * (1 - f)) * (1 + tone * (rnd - 0.5) + 0.8 * tone * (clump - 0.5))
            hh = 0.05 * (1 - f * f) * (1 - 0.3 * dn)
            sw = shaft_w * (1.0 - 0.82 * v) / asp * W * 0.5 * asp
            sd = d * W / asp
            s_a = min(max(shaft_w * (1.05 - 0.9 * v) * H - d * H + 0.5, 0.0), 1.0)
            for ch in range(3):
                z = (cmap[y0, x0, ch] * (1 - fx) + cmap[y0, x0 + 1, ch] * fx) * (1 - fy) + (cmap[y0 + 1, x0, ch] * (1 - fx) + cmap[y0 + 1, x0 + 1, ch] * fx) * fy
                z *= sh
                z = z * (1 - s_a * shaft_mix) + shaft_c[ch] * s_a * shaft_mix
                out[r, c, ch] = min(max(z, 0.0), 1.0)
            if v < 0.985:
                al = max(al, s_a)
            out[r, c, 3] = al
            out[r, c, 4] = hh + 0.16 * s_a * (1 - 0.6 * v) - 0.10 * t * t
    return out


def width_profile(kind="contour", n=128, **k):
    """Half-width against v (0 root .. 1 tip), peak 1."""
    v = np.linspace(0, 1, n)
    if kind == "contour":
        rnd, base = k.get("round", 2.6), k.get("base", 0.35)
        w = np.clip(v / base, 0, 1) ** 0.7 * np.clip(1 - np.clip((v - 0.35) / 0.65, 0, 1) ** rnd, 0, 1) ** 0.55
    elif kind == "lanceolate":
        w = np.clip(v / 0.3, 0, 1) ** 0.7 * np.clip(1 - np.clip((v - 0.25) / 0.75, 0, 1) ** 1.5, 0, 1) ** 0.8
    else:
        raise KeyError(kind)
    return np.maximum(w, 0.004)


def feather(H, aspect, wl, wr, cmap, barbs, cx=0.5, slope=1.0, tsep=0.9, ragged=0.05, down=0.0, shaft_w=0.006, shaft_c=(0.8, 0.78, 0.72),
            shaft_mix=0.7, splits=0.0, wave=0.02, seed=1, tone=0.10, ss=2, jit=0.02):
    """aspect = image width / image height = card width / feather length. wl, wr: half widths left and right of the shaft, in feather lengths."""
    W = max(8, int(round(H * aspect)))
    im = _draw(H * ss, W * ss, cx, aspect, np.asarray(wl, np.float64), np.asarray(wr, np.float64), np.asarray(cmap, np.float64), float(barbs), float(slope), float(tsep),
               float(ragged), float(down), float(shaft_w), np.asarray(shaft_c, np.float64), float(shaft_mix), float(splits), float(wave), int(seed), float(tone), float(jit))
    pm = im.copy()
    pm[..., :3] *= im[..., 3:4]
    pm = cv2.resize(pm, (W, H), interpolation=cv2.INTER_AREA)
    raw = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)
    a = pm[..., 3:4]
    rgb = np.where(a > 0.02, pm[..., :3] / np.maximum(a, 1e-3), raw[..., :3])
    return np.concatenate([np.clip(rgb, 0, 1), np.clip(a, 0, 1), raw[..., 4:5]], -1).astype(np.float32)


# --- colour maps: (128, 64, 3); row 0 = root, columns leading edge .. trailing edge ----------------------------------------------

def grid(n=160, m=64):
    v, x = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, m), indexing="ij")
    return v, x


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def flat(c, root=None, n=160, m=64):
    v, x = grid(n, m)
    c = np.asarray(c, float)
    o = np.broadcast_to(c, (n, m, 3)).copy()
    if root is not None:
        f = smooth(0.15, 0.6, v)[..., None]
        o = np.asarray(root) * (1 - f) + o * f
    return o


def mark(base, c, m):
    return base * (1 - np.clip(m, 0, 1)[..., None]) + np.asarray(c) * np.clip(m, 0, 1)[..., None]


def blot(v, x, cv, w, h, bow=0.1, p=2.4, sharp=3.0):
    """A soft-edged mark: centre cv along the shaft, half width w (of the vane), half height h; bow > 0 bends its wings to the root."""
    return np.clip(sharp * (1 - (np.abs(x / w) ** p + np.abs((v - cv + bow * x * x) / h) ** p)), 0, 1)


def stretch(p, size):
    return cv2.resize(p.astype(np.float32), (size, 1) if p.ndim == 1 else size)[0]
