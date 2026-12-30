"""Real stacks and fins to take the form of the plug from: ArcticDEM v4.1 2 m mosaic (Polar Geospatial Center, CC BY 4.0), read at 2 m
-> Data/Photoreal/_cache/terrain/fin_<name>.npy (float32 metres over the sea, row 0 = north).   python3 dem_stacks.py    needs rasterio (any venv)"""
import os

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, transform

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "terrain")
B = "/vsicurl/https://pgc-opendata-dems.s3.us-west-2.amazonaws.com/arcticdem/mosaics/v4.1/2m/"
SITES = {"tindholmur": (-7.432, 62.080, 1400), "trollkonufingur": (-7.255, 62.043, 1000), "kallur": (-6.80, 62.363, 2000)}


def main():
    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MAX_RETRY=5)
    for n, (lo, la, w) in SITES.items():
        u, v = transform("EPSG:4326", "EPSG:32629", [lo], [la]); k = w // 2; x0, y1 = u[0] - w / 2, v[0] + w / 2
        out = np.full((k, k), np.nan, np.float32); seen = set()
        for a in (0, w):
            for b in (0, w):
                px, py = transform("EPSG:32629", "EPSG:3413", [x0 + a], [y1 - b]); seen.add((int((py[0] + 4e6) // 5e4), int((px[0] + 4e6) // 5e4)))
        with rasterio.Env(**env):
            for r, c in sorted(seen):
                t = f"{r // 2 + 1:02d}_{c // 2 + 1:02d}"
                with rasterio.open(f"{B}{t}/{t}_{r % 2 + 1}_{c % 2 + 1}_2m_v4.1_dem.tif") as s, WarpedVRT(s, crs="EPSG:32629", transform=from_origin(x0, y1, 2, 2), width=k, height=k, resampling=Resampling.bilinear, nodata=-9999) as q:
                    d = q.read(1)
                out = np.where(np.isnan(out) & (d > -900), d, out)
        out -= 56.0
        np.save(os.path.join(OUT, f"fin_{n}.npy"), out); print(n, out.shape, np.nanmin(out), np.nanmax(out), "empty", np.isnan(out).mean())


main()
