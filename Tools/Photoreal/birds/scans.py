"""Flight feathers cut out of the US Fish & Wildlife Service "Feather Atlas" scans (US government work, public domain).

    python3 scans.py            downloads what is missing and prints a table; writes a contact sheet to _review/birds/_scans.jpg
    get(name) -> list of dicts, outermost feather first: width (N) in cm, colour (N, 48, 3) sRGB 0..1 across the vane from the
                 leading (outer) to the trailing (inner) edge, length_cm (whole feather), vane_cm.
"""
import json
import os
import sqlite3
import urllib.request

import numpy as np
import cv2

np.seterr(all="ignore")   # the Accelerate matmul raises false floating point flags

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds_feathers")
BASE = "https://www.fws.gov/lab/featheratlas/"
UA = {"User-Agent": "cc0-asset-fetch/1.0"}
N, M = 256, 48
NAMES = """GYRF_primary_ad_gray GYRF_secondary_ad_gray GYRF_tail_ad_gray SNOW_primary_maleA SNOW_secondary_male SNOW_tail_male
BLKI_primary_adult BLKI_secondary_adult BLKI_tail_adult NOGA_primary_subad NOGA_secondary_subad NOGA_tail_subad ATPU_primary_adult
ATPU_secondary_adult ATPU_tail_adult COMU_primary_male COMU_secondary_male COMU_tail_male CORA_primary_male_new
CORA_secondary_male_new CORA_tail_male_new COEI_primary_male_bluebk COEI_secondary_male COEI_tail_male COEI_primary_female_bluebk
COEI_secondary_female COEI_tail_female BAEA_primary_juv_Bluebk BAEA_secondary_juv_Bluebk BAEA_tail_adult_BluBk
BAEA_wing_ad_Pri_bluebk BAEA_wing_ad_Sec_BluBk""".split()


def fetch(rel, dest):
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(BASE + rel, headers=UA), timeout=120) as r:
            b = r.read()
        with open(dest, "wb") as f:
            f.write(b)
    return dest


def lengths(name):
    db = sqlite3.connect(fetch("data/featheratlas.sqlite", os.path.join(CACHE, "featheratlas.sqlite")))
    cols = ",".join([f"TF{i}" for i in range(1, 13)] + [f"VF{i}" for i in range(1, 13)])
    r = db.execute(f"select {cols} from Feathers where FileName=?", (name,)).fetchone()
    return [(r[i], r[i + 12]) for i in range(12) if r[i]]


_memo = {}


def get(name):
    if name in _memo:
        return _memo[name]
    im = cv2.imread(fetch(f"images/feathers/{name}.jpg", os.path.join(CACHE, name + ".jpg")))[:, :, ::-1].astype(np.float32) / 255
    h, w = im.shape[:2]
    bg = np.median(im[4:14, 4:-4].reshape(-1, 3), 0)
    dist = np.abs(im - bg).max(-1)
    dark = bg.max() < 0.15
    m = (dist > (0.16 if dark else 0.13)).astype(np.uint8)
    if not dark:   # white grid lines on blue: thin, brighter than the ground in every channel, and still bluish
        m &= ~((im[..., 2] - im[..., 0] > 0.10) & (im.min(-1) > bg.min() - 0.02)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    comps = [i for i in range(1, n) if st[i, 3] > 0.16 * h and st[i, 2] > 8 and st[i, 4] > 500 and st[i, 3] > 1.25 * st[i, 2]]
    comps.sort(key=lambda i: st[i, 0] + st[i, 2] / 2)
    out, L = [], lengths(name)
    for k, i in enumerate(comps):
        c = cv2.morphologyEx((lab == i).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        ys, xs = np.nonzero(c)
        p = np.stack([xs, ys], 1).astype(np.float32)
        mu = p.mean(0)
        _, v = np.linalg.eigh(np.cov((p - mu).T))
        ax = v[:, 1] * (1 if v[1, 1] < 0 else -1)          # towards the tip (up in the picture)
        sd = np.array([-ax[1], ax[0]])                     # to the right
        t, u = (p - mu) @ ax, (p - mu) @ sd
        t0, t1 = t.min(), t.max()
        tt = np.linspace(t0, t1, N)
        lo, hi = np.full(N, np.nan), np.full(N, np.nan)
        b = np.clip(((t - t0) / (t1 - t0) * (N - 1)).round().astype(int), 0, N - 1)
        for q in range(N):
            z = u[b == q]
            if len(z):
                lo[q], hi[q] = np.percentile(z, 1), np.percentile(z, 99)
        ok = np.isfinite(lo)
        lo, hi = np.interp(tt, tt[ok], lo[ok]), np.interp(tt, tt[ok], hi[ok])
        g = cv2.getGaussianKernel(9, 2)[:, 0]
        pad = lambda a: np.convolve(np.pad(a, 4, mode="edge"), g, "valid")  # noqa: E731
        lo, hi = pad(lo), pad(hi)
        f = np.linspace(0.05, 0.95, M)
        uu = lo[:, None] + (hi - lo)[:, None] * f[None]
        px = mu[None, None] + tt[:, None, None] * ax + uu[..., None] * sd
        hole = (cv2.erode(c, np.ones((3, 3), np.uint8)) == 0).astype(np.uint8)
        x0, y0, bw, bh = st[i, :4]
        roi = (slice(max(0, y0 - 6), y0 + bh + 6), slice(max(0, x0 - 6), x0 + bw + 6))
        fill = cv2.inpaint((im[roi] * 255).astype(np.uint8), hole[roi], 4, cv2.INPAINT_TELEA).astype(np.float32) / 255
        col = cv2.remap(fill, (px[..., 0] - roi[1].start).astype(np.float32), (px[..., 1] - roi[0].start).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        tot, van = L[k] if k < len(L) else (L[-1] if L else (10, 8))
        van = van or tot * 0.82
        wd = hi - lo
        s = np.nonzero(wd > 0.42 * wd.max())[0][0]         # where the vane begins above the bare quill
        cm = van / (t1 - tt[s])
        v = np.linspace(tt[s], t1, N)
        out.append(dict(width=np.interp(v, tt, wd) * cm, colour=np.stack([[np.interp(v, tt, col[:, a, b]) for b in range(3)] for a in range(M)], 0).transpose(2, 0, 1),
                        length_cm=float(tot), vane_cm=float(van)))
    _memo[name] = out
    return out


if __name__ == "__main__":
    rows = []
    for nm in NAMES:
        F = get(nm)
        print(nm, len(F), [f"{a['length_cm']:.0f}/{a['width'].max():.1f}" for a in F])
        row = np.full((262, 12 * 60, 3), 0.35, np.float32)
        for i, a in enumerate(F[:12]):
            wm = a["width"].max()
            for q in range(N):
                wq = max(1, int(50 * a["width"][q] / wm))
                row[258 - q, i * 60 + 30 - wq // 2: i * 60 + 30 - wq // 2 + wq] = cv2.resize(a["colour"][q][None], (wq, 1))[0]
        row = np.ascontiguousarray((np.clip(row, 0, 1) * 255).astype(np.uint8))
        cv2.putText(row, nm, (4, 14), 0, 0.45, (255, 50, 50), 1)
        rows.append(row)
    while len(rows) % 3:
        rows.append(np.zeros_like(rows[0]))
    sh = np.concatenate([np.concatenate(rows[i:i + 3], 1) for i in range(0, len(rows), 3)], 0)
    o = os.path.join(ROOT, "Data", "Photoreal", "_review", "birds")
    os.makedirs(o, exist_ok=True)
    cv2.imwrite(os.path.join(o, "_scans.jpg"), sh[:, :, ::-1])
