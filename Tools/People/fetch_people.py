#!/usr/bin/env python3
"""
Fetches everything the people pipeline needs: the MPFB (MakeHuman for Blender)
extension, the MakeHuman CC0 asset packs, and real recorded human motion
(motion capture). Sources, licences and credits: Docs/Design/PEOPLE_SOURCES.md
and Docs/Design/PEOPLE_CREDITS.md.

    python3 Tools/People/fetch_people.py                  # everything
    python3 Tools/People/fetch_people.py --only mpfb,packs
    python3 Tools/People/fetch_people.py --only mocap
    python3 Tools/People/fetch_people.py --list           # what would be fetched, and the licences
    python3 Tools/People/fetch_people.py --check          # verify what is on disk, fetch nothing

Where things go (Data/Downloads is gitignored; nothing here is committed):
    Data/Downloads/People/<source>/          the downloads, one directory per source
    Data/Downloads/BlenderUser/              a private Blender user dir. MPFB is installed here,
                                             and the asset packs are extracted into its user data
                                             dir. The user's own Blender config is never touched:
                                             every Blender run sets the BLENDER_USER_* variables
                                             (see blender_env()).
    Data/Downloads/People/MANIFEST.json      what was fetched, sizes, sha256

Downloaded archives are treated as untrusted: they are extracted with a path check
(no absolute paths, no "..") and deleted afterwards. Only the standard library is used.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DL = os.path.join(ROOT, "Data", "Downloads", "People")
BU = os.path.join(ROOT, "Data", "Downloads", "BlenderUser")
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
UA = {"User-Agent": "Mozilla/5.0 (dragon-flight-ue5 people fetch)"}


def blender_env():
    """The environment every people-tool Blender run uses: a private user dir under
    Data/Downloads/BlenderUser so the user's own Blender prefs, add-ons and MPFB data are
    never modified. BLENDER_USER_RESOURCES matters: MPFB writes its log config under
    bpy.utils.resource_path('USER'), which only that variable redirects."""
    env = dict(os.environ)
    for k, sub in (("BLENDER_USER_RESOURCES", "resources"), ("BLENDER_USER_CONFIG", "config"),
                   ("BLENDER_USER_SCRIPTS", "scripts"), ("BLENDER_USER_EXTENSIONS", "extensions"),
                   ("BLENDER_USER_DATAFILES", "datafiles")):
        env[k] = os.path.join(BU, sub)
        os.makedirs(env[k], exist_ok=True)
    return env


MPFB_USER_DATA = os.path.join(BU, "extensions", ".user", "user_default", "mpfb", "data")

# ---------------------------------------------------------------------------------------------
# 1. The body: MPFB 2 (GPL-3.0 add-on; the humans it makes, and the system assets, are CC0).
# ---------------------------------------------------------------------------------------------
MPFB = {
    "version": "2.0.18",
    "url": "https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip",
    "sha256": "c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad",
    "file": "add-on-mpfb-v2.0.18.zip",
}

# MakeHuman community asset packs (https://static.makehumancommunity.org/assets/assetpacks.html).
# Only CC0 packs. Mirror 2 is files2.makehumancommunity.org.
PACK_BASE = "https://files.makehumancommunity.org/asset_packs/{0}/{0}_cc0.zip"
PACKS = {
    # name: (why, sha256 or None)
    "makehuman_system_assets": ("skins, eyes, eyebrows, eyelashes, teeth, tongue, hair, proxies, base clothes",
                    "b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107"),
    "skins02": ("natural male skins: middle-aged and old men with beard, Nordic/Slavic, freckled, ginger",
                    "1613f1ef3afca53094511d26620ed7cf1d2dedc29ed3d384d60bdebe250698ae"),
    "skins01": ("natural female skins: young/middle/old Eurasian, freckled, ginger",
                    "7495ab99287053bd19ff1636114e64b608994d9f7437fea6cc75ea387f96dba9"),
    "bodyparts05": ("beards: viking beard, viking moustache, scruffy beard",
                    "262bba42246f85b2a91f493dd920296b258a3b4544eb495c91c4d08e57c528fd"),
    "hair01": ("hair: braids (double, French, unkempt), messy short, bun",
                    "49445d69848a313ec41a9970f6a0fe4bcf925c9f1c6ef40a76f119c2e07940c9"),
    "eyebrows01": ("extra eyebrows",
                    "5425891dce613bef85c7117f7843cd49d57d1fb28127e76d77d2a2eaccb4fe78"),
    "eyelashes01": ("extra eyelashes",
                    "b7b5eb97cfb930d93e8c067885801443bcab2dcbbe6c2c2cfff7ad87992077e8"),
    "shirts01": ("base layers: fisherman sweater, crude t-shirt (re-textured as wadmal)",
                    "a5a723b0e84a109bb190fcfeac7f1de4138d875da3e30fe5b3340eac9f38bcd3"),
    "pants01": ("wool pants (re-textured as wadmal breeks)",
                    "e4e0ec60db34f279be291a83cfd7b342a7c5cf09bb7676682a5f39f4f6ac4ad9"),
    "shoes01": ("boots (bases for sealskin boots), cloth shoes",
                    "ded3f70428505eabbf1f6d7b5f61196a7366ef20757103d276ad0ed336c35ada"),
    "gloves01": ("gloves (bases for mitts / rope-guard)",
                    "ecdaee1d02749d17352791d415cb622a883350cc8a4b90eda3725aef35d9afb2"),
    "masks01": ("hoods (bases for the sealskin hood)",
                    "868e0e92cd84d34abf225f68a99e00c1ca5d9c14a4f558ed62cdaeb77b806206"),
    "system_clothes_materials01": ("alternative clothes materials",
                    "d99fdd8d393b46c545ad40ac6f1304c43dd47e215300e0021d740124b5cd05f5"),
    "system_hair_materials01": ("alternative hair materials (realistic colours)",
                    "bfdbbf3407a7877e2ad5bee211310709b51cc6203e73c90bbb2adf71375848fe"),
}

# ---------------------------------------------------------------------------------------------
# 2. Motion: real recorded human motion. The clip list (what, why) is Tools/People/mocap_clips.json.
# ---------------------------------------------------------------------------------------------
CLIPS_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mocap_clips.json")
MOCAP = {
    "cmu": {"license": "CMU Graphics Lab Motion Capture Database terms: free for all uses, may be included in "
                       "commercially-sold products, may not be resold directly (even converted)",
            "base": "http://mocap.cs.cmu.edu/subjects/{s}/{f}"},
    "style100": {"license": "CC-BY-4.0 (100STYLE, Ian Mason, Sebastian Starke, Taku Komura)",
                 "base": "https://drive.google.com/uc?id={id}&export=download"},
    "accad": {"license": "CC-BY-3.0 (Open Motion Project by ACCAD / The Ohio State University)",
              "base": "https://accad.osu.edu/sites/accad.osu.edu/files/{f}"},
}
CMU_DELAY_S = 0.7  # the CMU site asks not to be crawled: fetch only the listed trials, politely


# ---------------------------------------------------------------------------------------------
def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024.0


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, expect_sha=None, tries=3):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and (not expect_sha or sha256(dest) == expect_sha):
        return dest
    tmp = dest + ".part"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            break
        except Exception as e:  # noqa: BLE001
            if attempt == tries - 1:
                raise RuntimeError(f"{url}: {e}")
            time.sleep(2 + 3 * attempt)
    if expect_sha:
        got = sha256(tmp)
        if got != expect_sha:
            os.remove(tmp)
            raise RuntimeError(f"{url}: sha256 {got} != pinned {expect_sha}")
    os.replace(tmp, dest)
    return dest


def safe_extract(zpath, out_dir, strip_prefix=None, only=None):
    """Extract a zip with a traversal check. strip_prefix drops a leading folder; only is a
    predicate on member names."""
    n = 0
    out_real = os.path.realpath(out_dir)
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            name = m.filename.replace("\\", "/")
            if strip_prefix and name.startswith(strip_prefix):
                name = name[len(strip_prefix):]
            if not name or name.endswith("/") or (only and not only(name)):
                continue
            if name.startswith("/") or ".." in name.split("/") or ":" in name:
                raise RuntimeError(f"{zpath}: unsafe member {m.filename}")
            target = os.path.realpath(os.path.join(out_dir, name))
            if not target.startswith(out_real + os.sep):
                raise RuntimeError(f"{zpath}: unsafe member {m.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(m) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            n += 1
    return n


def dir_size(p):
    t = 0
    for dp, _, fs in os.walk(p):
        for f in fs:
            fp = os.path.join(dp, f)
            if not os.path.islink(fp):
                t += os.path.getsize(fp)
    return t


# ---------------------------------------------------------------------------------------------
def fetch_mpfb(manifest, keep):
    d = os.path.join(DL, "mpfb")
    z = download(MPFB["url"], os.path.join(d, MPFB["file"]), MPFB["sha256"])
    ext_dir = os.path.join(BU, "extensions", "user_default", "mpfb")
    if not os.path.exists(os.path.join(ext_dir, "blender_manifest.toml")):
        cmd = [BLENDER, "-b", "--factory-startup", "--command", "extension", "install-file",
               "-r", "user_default", "--enable", z]
        r = subprocess.run(cmd, env=blender_env(), capture_output=True, text=True)
        if 'Installed "mpfb"' not in r.stdout + r.stderr:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise RuntimeError("MPFB install failed")
    manifest["mpfb"] = {"version": MPFB["version"], "url": MPFB["url"], "sha256": MPFB["sha256"],
                        "installed": os.path.relpath(ext_dir, ROOT), "bytes": dir_size(ext_dir),
                        "license": "GPL-3.0-or-later (tool); generated humans + system assets CC0"}
    if not keep and os.path.exists(z):
        os.remove(z)
    print(f"[mpfb] {MPFB['version']} installed at {os.path.relpath(ext_dir, ROOT)} ({human(dir_size(ext_dir))})")


def fetch_packs(manifest, keep, names=None):
    d = os.path.join(DL, "makehuman_packs")
    os.makedirs(MPFB_USER_DATA, exist_ok=True)
    stamp_dir = os.path.join(d, "installed")
    os.makedirs(stamp_dir, exist_ok=True)
    todo = [n for n in PACKS if not names or n in names]

    def one(name):
        stamp = os.path.join(stamp_dir, name + ".json")
        if os.path.exists(stamp):
            return json.load(open(stamp))
        url = PACK_BASE.format(name)
        z = os.path.join(d, name + "_cc0.zip")
        try:
            download(url, z, PACKS[name][1])
        except Exception:  # noqa: BLE001  mirror 2
            download(url.replace("://files.", "://files2."), z, PACKS[name][1])
        info = {"pack": name, "url": url, "zip_bytes": os.path.getsize(z), "sha256": sha256(z),
                "license": "CC0-1.0", "files": safe_extract(z, MPFB_USER_DATA), "why": PACKS[name][0]}
        if not keep:
            os.remove(z)
        json.dump(info, open(stamp, "w"), indent=1)
        return info

    with ThreadPoolExecutor(4) as ex:
        for info in ex.map(one, todo):
            manifest.setdefault("packs", {})[info["pack"]] = info
            print(f"[packs] {info['pack']}: {info['files']} files ({human(info['zip_bytes'])} zip) sha256 {info['sha256'][:12]}")
    manifest["mpfb_user_data"] = {"path": os.path.relpath(MPFB_USER_DATA, ROOT), "bytes": dir_size(MPFB_USER_DATA)}


def _is_bvh(path):
    with open(path, "rb") as f:
        return f.read(9) == b"HIERARCHY"


def fetch_mocap(manifest, keep, sources=None):
    import re
    clips = json.load(open(CLIPS_JSON))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import amc2bvh  # noqa: E402
    sources = sources or {"cmu", "style100", "accad"}
    mm = manifest.setdefault("mocap", {})

    if "cmu" in sources:
        d = os.path.join(DL, "cmu")
        raw, bvh = os.path.join(d, "asf_amc"), os.path.join(d, "bvh")
        os.makedirs(raw, exist_ok=True)
        os.makedirs(bvh, exist_ok=True)
        done = 0
        for c in clips["cmu"]:
            subj = c["id"].split("_")[0]
            asf = os.path.join(raw, f"{subj}.asf")
            amc = os.path.join(raw, f"{c['id']}.amc")
            for p_, f_ in ((asf, f"{subj}.asf"), (amc, f"{c['id']}.amc")):
                if not os.path.exists(p_):
                    download(MOCAP["cmu"]["base"].format(s=subj, f=f_), p_)
                    time.sleep(CMU_DELAY_S)
            out = os.path.join(bvh, f"cmu_{c['id']}.bvh")
            if not os.path.exists(out):
                nf, nj = amc2bvh.convert(asf, amc, out, float(c.get("fps") or 120))
            done += 1
        mm["cmu"] = {"clips": done, "bytes": dir_size(d), "license": MOCAP["cmu"]["license"],
                     "path": os.path.relpath(d, ROOT)}
        print(f"[cmu] {done} trials -> {os.path.relpath(bvh, ROOT)} ({human(dir_size(d))})")

    if "style100" in sources:
        d = os.path.join(DL, "style100")
        os.makedirs(d, exist_ok=True)
        n = 0
        for c in clips["style100"]:
            out = os.path.join(d, c["file"])
            if not os.path.exists(out):
                download(MOCAP["style100"]["base"].format(id=c["gdrive_id"]), out)
                if out.endswith(".bvh") and not _is_bvh(out):
                    os.remove(out)
                    raise RuntimeError(f"100STYLE {c['file']}: Google Drive did not return a BVH (quota page?)")
            n += 1
        mm["style100"] = {"files": n, "bytes": dir_size(d), "license": MOCAP["style100"]["license"],
                          "path": os.path.relpath(d, ROOT)}
        print(f"[style100] {n} files ({human(dir_size(d))})")

    if "accad" in sources:
        d = os.path.join(DL, "accad")
        os.makedirs(d, exist_ok=True)
        n = 0
        for c in clips["accad"]:
            if "doc" in c:
                download(MOCAP["accad"]["base"].format(f=c["doc"]), os.path.join(d, c["doc"]))
                continue
            stamp = os.path.join(d, c["zip"] + ".extracted")
            if not os.path.exists(stamp):
                z = download(MOCAP["accad"]["base"].format(f=c["zip"]), os.path.join(d, c["zip"]))
                keep_re = None if c["keep"] == "all" else re.compile(c["keep"])
                sub = os.path.join(d, "bvh", c["zip"].split("_")[0])
                k = safe_extract(z, sub, only=lambda nm: nm.lower().endswith(".bvh") and
                                 (keep_re is None or keep_re.search(os.path.basename(nm))))
                open(stamp, "w").write(json.dumps({"sha256": sha256(z), "bvh": k}))
                if not keep:
                    os.remove(z)
            n += json.load(open(stamp))["bvh"]
        mm["accad"] = {"files": n, "bytes": dir_size(d), "license": MOCAP["accad"]["license"],
                       "path": os.path.relpath(d, ROOT)}
        print(f"[accad] {n} BVH ({human(dir_size(d))})")


SECTIONS = ["mpfb", "packs", "mocap"]


def check():
    """Verify what is on disk without fetching. Returns the number of problems."""
    bad = []
    if not os.path.exists(os.path.join(BU, "extensions", "user_default", "mpfb", "blender_manifest.toml")):
        bad.append("MPFB not installed")
    for n in PACKS:
        if not os.path.exists(os.path.join(DL, "makehuman_packs", "installed", n + ".json")):
            bad.append(f"pack {n} not installed")
    clips = json.load(open(CLIPS_JSON))
    for c in clips["cmu"]:
        if not os.path.exists(os.path.join(DL, "cmu", "bvh", f"cmu_{c['id']}.bvh")):
            bad.append(f"cmu {c['id']} missing")
    for c in clips["style100"]:
        p = os.path.join(DL, "style100", c["file"])
        if not os.path.exists(p) or (p.endswith(".bvh") and not _is_bvh(p)):
            bad.append(f"100STYLE {c['file']} missing/bad")
    for c in clips["accad"]:
        if "zip" in c and not os.path.exists(os.path.join(DL, "accad", c["zip"] + ".extracted")):
            bad.append(f"ACCAD {c['zip']} not extracted")
    for b in bad:
        print("MISSING", b)
    print(f"check: {len(bad)} problem(s); Data/Downloads/People {human(dir_size(DL))}, BlenderUser {human(dir_size(BU))}")
    return len(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(SECTIONS), help="comma list of " + ",".join(SECTIONS))
    ap.add_argument("--packs", default="", help="comma list of MakeHuman packs (default: all listed)")
    ap.add_argument("--mocap", default="", help="comma list of cmu,style100,accad (default: all)")
    ap.add_argument("--keep-archives", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        sys.exit(1 if check() else 0)
    if a.list:
        print(f"MPFB {MPFB['version']}  GPL-3.0 tool, CC0 output  {MPFB['url']}")
        for n, (why, _) in PACKS.items():
            print(f"pack {n:28s} CC0  {why}")
        clips = json.load(open(CLIPS_JSON))
        for k, v in MOCAP.items():
            print(f"mocap {k:10s} {len(clips[k]):4d} entries  {v['license']}")
        return
    os.makedirs(DL, exist_ok=True)
    mpath = os.path.join(DL, "MANIFEST.json")
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else {}
    only = set(a.only.split(","))
    if "mpfb" in only:
        fetch_mpfb(manifest, a.keep_archives)
    if "packs" in only:
        fetch_packs(manifest, a.keep_archives, set(filter(None, a.packs.split(","))))
    if "mocap" in only:
        fetch_mocap(manifest, a.keep_archives, set(filter(None, a.mocap.split(","))))
    manifest["fetched"] = time.strftime("%Y-%m-%d %H:%M")
    json.dump(manifest, open(mpath, "w"), indent=1, ensure_ascii=False)
    print(f"total under Data/Downloads/People: {human(dir_size(DL))}; BlenderUser: {human(dir_size(BU))}")


if __name__ == "__main__":
    main()
