#!/usr/bin/env python3
"""Fetch CC0 source art into Data/Photoreal/_cache (skips what is there). No account needed, nothing about the user is sent.

    fetch.py tex  <polyhaven_id>... [--res 4k]          -> _cache/polyhaven/tex/<id>/{diff,nor_gl,arm,disp}.*
    fetch.py model <polyhaven_id>... [--res 2k]         -> _cache/polyhaven/model/<id>/*.gltf + textures
    fetch.py hdri <polyhaven_id>... [--res 4k]          -> _cache/polyhaven/hdri/<id>_4k.hdr
    fetch.py acg  <AmbientCgId>... [--res 4K-JPG]       -> _cache/ambientcg/<Id>/*   (Color, NormalGL, Roughness, Displacement...)
    fetch.py list tex|model|hdri <word>...              -> ids whose id, tags or categories hold every word

Existing downloads in Data/Downloads (same ids, see Tools/fetch_assets.py) should be reused before fetching again.
"""
import argparse
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
C = os.path.join(ROOT, "Data", "Photoreal", "_cache")
UA = {"User-Agent": "cc0-asset-fetch/1.0"}
API = "https://api.polyhaven.com"


def get(url, timeout=300):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def put(url, dest, md5=None):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    b = get(url)
    if md5 and hashlib.md5(b).hexdigest() != md5:
        raise SystemExit(f"md5 mismatch: {url}")
    tmp = f"{dest}.part{os.getpid()}"
    with open(tmp, "wb") as f:
        f.write(b)
    os.replace(tmp, dest)
    print(dest, len(b) >> 10, "KB")


def credit(line):
    p = os.path.join(C, "CREDITS.txt")
    os.makedirs(C, exist_ok=True)
    have = open(p).read() if os.path.exists(p) else ""
    if line not in have:
        with open(p, "a") as f:
            f.write(line + "\n")


def tex(i, res):
    d = json.loads(get(f"{API}/files/{i}"))
    for key, out in (("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("arm", "arm"), ("Displacement", "disp"), ("Rough", "rough"), ("Translucent", "translucent"), ("Alpha", "alpha")):
        if key == "Rough" and "arm" in d:
            continue
        e = d.get(key, {})
        e = e.get(res) or e.get("4k") or e.get("2k")
        if not e:
            continue
        f = e.get("png") if key in ("nor_gl", "Displacement", "Alpha") and "png" in e else (e.get("jpg") or next(iter(e.values())))
        put(f["url"], os.path.join(C, "polyhaven", "tex", i, out + os.path.splitext(f["url"])[1]), f.get("md5"))
    credit(f"CC0  Poly Haven texture {i}  https://polyhaven.com/a/{i}")


def model(i, res):
    d = json.loads(get(f"{API}/files/{i}"))["gltf"]
    g = (d.get(res) or d.get("1k") or next(iter(d.values())))["gltf"]
    base = os.path.join(C, "polyhaven", "model", i)
    put(g["url"], os.path.join(base, os.path.basename(g["url"])), g.get("md5"))
    for rel, inc in g.get("include", {}).items():
        if ".." in rel or rel.startswith("/"):
            continue
        put(inc["url"], os.path.join(base, rel), inc.get("md5"))
    credit(f"CC0  Poly Haven model {i}  https://polyhaven.com/a/{i}")


def hdri(i, res):
    d = json.loads(get(f"{API}/files/{i}"))["hdri"]
    f = (d.get(res) or d["4k"])["hdr"]
    put(f["url"], os.path.join(C, "polyhaven", "hdri", f"{i}_{res}.hdr"), f.get("md5"))
    credit(f"CC0  Poly Haven HDRI {i}  https://polyhaven.com/a/{i}")


def acg(i, res):
    base = os.path.join(C, "ambientcg", i)
    if os.path.isdir(base) and os.listdir(base):
        return
    b = get(f"https://ambientcg.com/get?file={i}_{res}.zip")
    os.makedirs(base, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for n in z.namelist():
            bn = os.path.basename(n)
            if bn and os.path.splitext(bn)[1].lower() in (".jpg", ".png", ".exr", ".obj", ".mtl"):
                with open(os.path.join(base, bn), "wb") as f:
                    f.write(z.read(n))
    print(base, len(b) >> 20, "MB")
    credit(f"CC0  ambientCG {i}  https://ambientcg.com/view?id={i}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["tex", "model", "hdri", "acg", "list"])
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--res")
    a = ap.parse_args()
    if a.kind == "list":
        t = {"tex": "textures", "model": "models", "hdri": "hdris"}[a.ids[0]]
        for k, v in sorted(json.loads(get(f"{API}/assets?type={t}")).items()):
            hay = " ".join([k] + v.get("tags", []) + v.get("categories", [])).lower()
            if all(w.lower() in hay for w in a.ids[1:]):
                print(k, v.get("polycount", ""))
        return
    fn, res = {"tex": (tex, "4k"), "model": (model, "2k"), "hdri": (hdri, "4k"), "acg": (acg, "4K-JPG")}[a.kind]
    for i in a.ids:
        try:
            fn(i, a.res or res)
        except Exception as ex:  # noqa: BLE001
            print(f"! {i}: {ex}", file=sys.stderr)


if __name__ == "__main__":
    main()
