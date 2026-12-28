"""Reference portraits from Wikimedia Commons (looking only, never shipped). python3 refs.py "query" [...]  -> contact list;
python3 refs.py --get "File:..." name  -> Data/Photoreal/_refs/heads/name.jpg + SOURCES.txt"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(ROOT, "Data/Photoreal/_refs/heads")
UA = {"User-Agent": "Mozilla/5.0 (compatible; reference-fetch/1.0)"}
def get(u):
    for i in range(12):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(int(e.headers.get("retry-after") or 5) + 2 * i)
    raise SystemExit("rate limited")
def api(**k):
    k.update(format="json", action="query"); time.sleep(4)
    return json.loads(get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(k)))
def info(titles, w):
    return api(titles="|".join(titles), prop="imageinfo", iiprop="url|size|extmetadata", iiurlwidth=w)["query"]["pages"].values()
if sys.argv[1] == "--get":
    p = list(info([sys.argv[2]], 1600))[0]; ii = p["imageinfo"][0]; f = os.path.join(OUT, sys.argv[3] + ".jpg")
    open(f, "wb").write(get(ii.get("thumburl") or ii["url"]))
    open(os.path.join(OUT, "SOURCES.txt"), "a").write(f"{sys.argv[3]}.jpg  {ii['descriptionurl']}  licence: {ii['extmetadata'].get('LicenseShortName', {}).get('value')}\n")
elif sys.argv[1] == "--cat":
    for q in sys.argv[2:]:
        r = api(list="categorymembers", cmtitle="Category:" + q, cmtype="file", cmlimit=40)["query"]["categorymembers"]; print("==", q, len(r))
        for x in r: print("  ", x["title"])
else:
    for q in sys.argv[1:]:
        r = api(list="search", srsearch=q + " filetype:bitmap", srnamespace=6, srlimit=12)
        if "query" not in r:
            time.sleep(15); r = api(list="search", srsearch=q + " filetype:bitmap", srnamespace=6, srlimit=12)
        if "query" not in r:
            print(q, str(r)[:80]); continue
        r = r["query"]["search"]
        print("==", q)
        if r:
            for p in info([x["title"] for x in r], 400):
                ii = p["imageinfo"][0]; print(f"{p['title']} | {ii['width']}x{ii['height']} | {ii['extmetadata'].get('LicenseShortName', {}).get('value')}")
