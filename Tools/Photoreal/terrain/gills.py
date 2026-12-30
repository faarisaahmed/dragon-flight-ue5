"""The gullies and buttresses of real Faroese mountain sides, as a map one can lay on any other hillside -> _cache/terrain/gills.npz

ArcticDEM v4.1 2 m mosaic (Polar Geospatial Center, CC BY 4.0) of Kalsoy, Kunoy and Bordoy, three straight fjord sides cut into the same
pile of lava. For every 4 m along a side and every 2 m of height: how many metres the ground stands behind (+) or before (-) the evened-out side.
Needs rasterio (any venv) for the download only:  python3 gills.py fetch;  python3 gills.py"""
import os
import sys

import numpy as np
from scipy import ndimage as nd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain")
DEM, OUT = os.path.join(CACHE, "dem_kalsoy.npy"), os.path.join(CACHE, "gills.npz")
LON, LAT, CRS, WK, HK, GEOID, RES = -6.62, 62.30, "EPSG:32629", 34, 24, 56.0, 3.0
# lines along the water, in units of 24 m on the fetched window; the stretch of each that is one clean side; the height where the gullies open into fans
COAST = {"kalsoy": [(300, 262), (325, 345), (352, 415), (400, 500), (450, 575), (505, 655)], "kunoy": [(518, 250), (516, 330), (535, 420), (570, 505), (605, 560), (632, 650)]}
SIDES = [("kalsoy", 1800, 2560, 140.), ("kalsoy", 880, 1560, 165.), ("kunoy", 255, 700, 165.)]
Z = np.arange(6, 560, 2.)
REL = np.arange(-70, 330, 2.)


def fetch():
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import Resampling, transform
    B = "/vsicurl/https://pgc-opendata-dems.s3.us-west-2.amazonaws.com/arcticdem/mosaics/v4.1/2m/"
    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MULTIPLEX="YES", GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=3, VSI_CACHE="TRUE")
    u, v = transform("EPSG:4326", CRS, [LON], [LAT])
    W, H = int(WK * 1000 / RES), int(HK * 1000 / RES)
    x0, y1 = u[0] - WK * 500, v[0] + HK * 500
    T = from_origin(x0, y1, RES, RES)
    gx, gy = np.meshgrid(np.linspace(x0, x0 + WK * 1000, 41), np.linspace(y1 - HK * 1000, y1, 41))
    px, py = transform(CRS, "EPSG:3413", gx.ravel().tolist(), gy.ravel().tolist())
    out = np.full((H, W), np.nan, np.float32)
    with rasterio.Env(**env):
        for r, c in sorted({(int((y + 4e6) // 5e4), int((x + 4e6) // 5e4)) for x, y in zip(px, py)}):
            t = f"{r // 2 + 1:02d}_{c // 2 + 1:02d}"
            try:
                with rasterio.open(f"{B}{t}/{t}_{r % 2 + 1}_{c % 2 + 1}_2m_v4.1_dem.tif") as s, WarpedVRT(s, crs=CRS, transform=T, width=W, height=H, resampling=Resampling.bilinear, nodata=-9999) as q:
                    d = q.read(1)
            except rasterio.errors.RasterioIOError:
                continue
            out = np.where(np.isnan(out), np.where(d < -900, np.nan, d), out)
    np.save(DEM, np.nan_to_num(out - GEOID).astype(np.float32))


def side(E, name, a, b, z0):
    P = np.array(COAST[name], float) * 8
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    s = np.arange(0, d[-1], 4 / RES)
    x, y = [nd.gaussian_filter1d(np.interp(s, d, P[:, k]), 150) for k in (0, 1)]
    tx, ty = np.gradient(x), np.gradient(y); t = np.hypot(tx, ty)
    x, y, nx, ny = x[a:b], y[a:b], (ty / t)[a:b], (-tx / t)[a:b]
    u = np.arange(-250, 1100, 2.)
    H = nd.map_coordinates(E, [y[:, None] + ny[:, None] * u / RES, x[:, None] + nx[:, None] * u / RES], order=1)
    U = np.full((len(H), len(Z)), np.nan)                                           # how far in one stands at each height, climbing from the sea
    for k, p in enumerate(H):
        q = p[:int(np.argmax(p)) + 1]
        i0 = np.nonzero(q < 3)[0]; i0 = i0[-1] if len(i0) else 0
        m = np.maximum.accumulate(q[i0:]) + np.arange(len(q) - i0) * 1e-4
        U[k] = np.where(Z < m[-1] - 25, np.interp(Z, m, u[i0:len(q)]), np.nan)
    M = np.isfinite(U); w = nd.gaussian_filter(M.astype(float), (70, 30), mode="nearest")
    D = np.where(M, U - nd.gaussian_filter(np.where(M, U, 0), (70, 30), mode="nearest") / np.maximum(w, 1e-6), 0)
    i = nd.distance_transform_edt(~nd.binary_erosion(M, iterations=6, border_value=1), return_distances=False, return_indices=True)
    D = D[i[0], i[1]]
    D = D - nd.gaussian_filter1d(D, 70, axis=0, mode="nearest")
    return nd.map_coordinates(D, np.meshgrid(np.arange(len(D)), (z0 + REL - Z[0]) / 2, indexing="ij"), order=1, mode="nearest").astype(np.float32)


def main():
    E = np.load(DEM, mmap_mode="r")
    parts = [side(E, *q) for q in SIDES]
    n = 50                                                                      # sewn end to end, and the last to the first
    out = parts[0]
    f = np.linspace(0, 1, n)[:, None]
    for p in parts[1:]:
        out = np.concatenate([out[:-n], out[-n:] * (1 - f) + p[:n] * f, p[n:]])
    out = np.concatenate([out[-n:] * (1 - f) + out[:n] * f, out[n:-n]])
    np.savez(OUT, d=out / out.std(), rel=REL, step=4.)
    print("gills", out.shape, "std", round(float(out.std()), 1), "m")


if __name__ == "__main__":
    fetch() if sys.argv[1:] == ["fetch"] else main()
