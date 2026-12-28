"""Reference photos (looking only, never shipped) from Wikimedia Commons, slowly: one request at a time, honouring Retry-After.
refs.py search out.json "words" ...   | refs.py get "name=File:Title.jpg" ..."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
D = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal", "_refs", "terrain")
UA = {"User-Agent": "reference-image-fetch/1.0 (occasional manual use)"}
def get(u):
    for k in range(12):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read(); time.sleep(8); return b
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(max(int(e.headers.get("Retry-After") or 0), 40 + 20 * k))
    raise SystemExit("rate limited")
def api(**k):
    return json.loads(get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(dict(format="json", action="query", maxlag=5, **k))))
if sys.argv[1] == "search":
    res = {}
    for q in sys.argv[3:]:
        r = api(generator="search", gsrsearch=q + " filetype:bitmap", gsrnamespace=6, gsrlimit=25, prop="imageinfo", iiprop="size|url|extmetadata", iiurlwidth=1600, iiextmetadatafilter="LicenseShortName|Artist")
        for p in r.get("query", {}).get("pages", {}).values():
            i = p["imageinfo"][0]; res[p["title"]] = dict(q=q, w=i["width"], h=i["height"], url=i.get("thumburl") or i["url"], page=i["descriptionurl"], lic=i["extmetadata"].get("LicenseShortName", {}).get("value"), by=re.sub("<[^>]+>", "", i["extmetadata"].get("Artist", {}).get("value", "?")).strip())
        json.dump(res, open(sys.argv[2], "w"), indent=1)
else:
    res = json.load(open(sys.argv[2])); os.makedirs(D, exist_ok=True)
    for a in sys.argv[3:]:
        name, title = a.split("=", 1); p = res[title]
        open(os.path.join(D, name + ".jpg"), "wb").write(get(p["url"]))
        open(os.path.join(D, "SOURCES.txt"), "a").write(f"{name}.jpg  {p['page']}  {p['lic']}  by {p['by']}\n"); print(name, flush=True)
