"""Reference photos from Wikimedia Commons, for looking only. refs.py find "<query>" | refs.py get <short> "<File:title>" """
import json, os, sys, urllib.parse, urllib.request, urllib.error, time, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
D = os.path.join(ROOT, "Data/Photoreal/_refs/stone_turf"); UA = {"User-Agent": "reference-photo-fetch/1.0"}
def api(**k):
    k.update(action="query", format="json"); u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(k)
    for n in range(8):
        r = json.loads(grab(u))
        if "error" not in r:
            return r
        time.sleep(6)
    return {}
def grab(u):
    for n in range(7):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(10 * (n + 1))
    raise SystemExit("rate limited")
if sys.argv[1] == "find":
    for q in sys.argv[2:]:
        r = api(generator="search", gsrsearch=q + " filetype:bitmap", gsrnamespace=6, gsrlimit=14, prop="imageinfo", iiprop="size|extmetadata")
        print("==", q)
        for p in sorted(r.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
            i = p["imageinfo"][0]; print("  ", p["title"], i["width"], i["height"], i["extmetadata"].get("LicenseShortName", {}).get("value"))
        time.sleep(2)
elif sys.argv[1] == "cat":   # list a category (works when search is busy)
    for q in sys.argv[2:]:
        r = api(generator="categorymembers", gcmtitle="Category:" + q, gcmtype="file", gcmlimit=60, prop="imageinfo", iiprop="size|extmetadata")
        print("==", q, r.get("error", ""))
        for p in r.get("query", {}).get("pages", {}).values():
            i = p.get("imageinfo", [{}])[0]
            if i.get("width", 0) >= 1280: print("  ", p["title"], i["width"], i["height"], i["extmetadata"].get("LicenseShortName", {}).get("value"))
        time.sleep(1.5)
else:
    for short, title in zip(sys.argv[2::2], sys.argv[3::2]):
        i = next(iter(api(titles=title, prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=1280)["query"]["pages"].values()))["imageinfo"][0]
        f = os.path.join(D, short + ".jpg")
        if not os.path.exists(f):
            open(f, "wb").write(grab(i["thumburl"]))
            m = i["extmetadata"]; g = lambda k: re.sub("<[^>]+>", "", m.get(k, {}).get("value", "")).strip()
            open(os.path.join(D, "SOURCES.txt"), "a").write(f"{short}.jpg  {i['descriptionurl']}  {g('LicenseShortName')}  by {g('Artist')[:80]}  (reference only, not shipped)\n")
        print(f, os.path.getsize(f)); time.sleep(3)
