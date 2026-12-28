"""CC0 scans for the ground layers: Poly Haven 4K JPEGs (normals too) into _cache/terrain/tex/<id>/{diff,nor_gl,arm,disp}.*"""
import json
import os
import sys
import urllib.request

import common as C

IDS = """leafy_grass withered_grass sparse_grass brown_mud_leaves_01 forrest_ground_01 forest_leaves_02 gray_rocks rocks_ground_01 rock_ground_02
ganges_river_pebbles dry_river_pebbles damp_beach_sand_02 coast_sand_05 lichen_rock forrest_ground_03 mud_forest aerial_rocks_01 aerial_rocks_02
coast_land_rocks_01 snow_02 snow_field_aerial dark_rock_02 aerial_grass_rock grass_ground coast_sand_rocks_02""".split()
UA = {"User-Agent": "cc0-asset-fetch/1.0"}


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=300).read()


for i in sys.argv[1:] or IDS:
    d = json.loads(get(f"https://api.polyhaven.com/files/{i}"))
    out = os.path.join(C.CACHE, "tex", i)
    os.makedirs(out, exist_ok=True)
    for key, name in (("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("arm", "arm"), ("Displacement", "disp")):
        if key not in d:
            print("!", i, "has no", key); continue
        e = d[key].get("4k") or d[key]["2k"]
        f = e.get("png") if key == "Displacement" else e.get("jpg") or next(iter(e.values()))
        f = f or next(iter(e.values()))
        p = os.path.join(out, name + os.path.splitext(f["url"])[1])
        if not os.path.exists(p):
            b = get(f["url"])
            open(p, "wb").write(b)
    print(i, sum(os.path.getsize(os.path.join(out, q)) for q in os.listdir(out)) >> 20, "MB", flush=True)
