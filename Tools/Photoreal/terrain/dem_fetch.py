"""Real relief of the Faroes, Iceland and Lofoten: ArcticDEM v4.1 2 m mosaic (Polar Geospatial Center, CC BY 4.0), resampled to
5 m UTM and stored as int16 decimetres in Data/Photoreal/_cache/terrain/dem_<name>.npy. Needs rasterio (any venv).

    python3 dem_fetch.py [name ...]
"""
import os
import sys

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, transform

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain")
B = "/vsicurl/https://pgc-opendata-dems.s3.us-west-2.amazonaws.com/arcticdem/mosaics/v4.1/2m/"
# centre lon, lat, UTM, width km, height km, geoid height above the ellipsoid (sea level in the data)
SITES = {
    "faroe": (-6.95, 62.17, "EPSG:32629", 66, 50, 56.0),
    "horn": (-22.45, 66.36, "EPSG:32627", 44, 32, 63.0),
    "dyra": (-23.55, 65.82, "EPSG:32627", 44, 44, 62.0),
    "lofoten": (13.30, 68.03, "EPSG:32633", 60, 50, 31.0),
    "austf": (-13.95, 65.42, "EPSG:32628", 40, 44, 65.0),
    "snaef": (-23.65, 64.86, "EPSG:32627", 34, 26, 64.0),
}
RES = 5.0


def main():
    os.makedirs(OUT, exist_ok=True)
    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MULTIPLEX="YES",
               GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=3, GDAL_NUM_THREADS="4", VSI_CACHE="TRUE", GDAL_CACHEMAX=1024)
    for n in sys.argv[1:] or SITES:
        lo, la, crs, w, h, geoid = SITES[n]
        f = os.path.join(OUT, f"dem_{n}.npy")
        if os.path.exists(f):
            continue
        u, v = transform("EPSG:4326", crs, [lo], [la])
        W, H = int(w * 1000 / RES), int(h * 1000 / RES)
        x0, y1 = u[0] - w * 500, v[0] + h * 500
        T = from_origin(x0, y1, RES, RES)
        gx, gy = np.meshgrid(np.linspace(x0, x0 + w * 1000, 41), np.linspace(y1 - h * 1000, y1, 41))
        px, py = transform(crs, "EPSG:3413", gx.ravel().tolist(), gy.ravel().tolist())
        subs = sorted({(int((y + 4e6) // 5e4), int((x + 4e6) // 5e4)) for x, y in zip(px, py)})
        out = np.full((H, W), np.nan, np.float32)
        with rasterio.Env(**env):
            for r, c in subs:
                t = f"{r // 2 + 1:02d}_{c // 2 + 1:02d}"
                url = f"{B}{t}/{t}_{r % 2 + 1}_{c % 2 + 1}_2m_v4.1_dem.tif"
                try:
                    with rasterio.open(url) as s, WarpedVRT(s, crs=crs, transform=T, width=W, height=H, resampling=Resampling.bilinear, nodata=-9999) as vrt:
                        d = vrt.read(1)
                except rasterio.errors.RasterioIOError:
                    continue
                d = np.where(d < -900, np.nan, d)
                out = np.where(np.isnan(out), d, out)
                print(n, t, r % 2 + 1, c % 2 + 1, round(float(np.isnan(out).mean()), 3), flush=True)
        out -= geoid
        q = np.where(np.isnan(out), -32768, np.clip(np.round(out * 10), -32000, 32000)).astype(np.int16)
        np.save(f, q)
        print("wrote", f, q.shape, flush=True)


main()
