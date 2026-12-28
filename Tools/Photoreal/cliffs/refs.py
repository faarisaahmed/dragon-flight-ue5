"""Reference photographs (look only, never shipped) from Wikimedia Commons."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../Data/Photoreal/_refs/cliffs")
UA = {"User-Agent": "cc-photo-reference-fetch/1.0"}
API = "https://commons.wikimedia.org/w/api.php?"
Q = [("drangarnir", "Drangarnir", 2), ("risin", "Risin og Kellingin", 2), ("enniberg", "Enniberg", 1), ("tindholmur", "Tindhólmur", 2),
     ("trollkonu", "Trøllkonufingur", 1), ("staffa", "Fingal's Cave", 2), ("staclee", "Stac Lee", 2), ("svartifoss", "Svartifoss", 1), ("latrabjarg", "Látrabjarg", 2),
     ("gerduberg", "Gerðuberg", 1), ("dyrholaey", "Dyrhólaey", 1)]
def get(u):
    """One request at a time, 30 s apart; waits as long as the server asks when it says 429."""
    for k in range(6):
        time.sleep(30)
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (429, 503): raise
            w = e.headers.get("Retry-After", ""); time.sleep(int(w) if w.isdigit() else 120 * (k + 1))
        except OSError as e: err = e
    raise err
os.makedirs(OUT, exist_ok=True)
src = open(os.path.join(OUT, "SOURCES.txt"), "a")
for name, q, n in Q:
    if len(sys.argv) > 1 and name not in sys.argv[1:]: continue
    d = json.loads(get(API + urllib.parse.urlencode(dict(action="query", format="json", generator="categorymembers", gcmtitle="Category:" + q, gcmtype="file", gcmlimit=30,
        prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=1600))))
    pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: -p["imageinfo"][0]["width"])
    k = 0
    for p in pages:
        ii = p["imageinfo"][0]
        if ii["width"] < 1300 or k >= n: continue
        m = ii["extmetadata"]; lic = m.get("LicenseShortName", {}).get("value", "?"); au = re.sub("<[^>]+>", "", m.get("Artist", {}).get("value", "?")).strip()[:80]
        try: b = get(ii["thumburl"])
        except Exception as e: print("!", p["title"], e); continue
        f = f"{name}_{k}.jpg"; open(os.path.join(OUT, f), "wb").write(b)
        src.write(f"{f}  {ii['descriptionurl']}  {lic}  {au}\n"); print(f, p["title"], lic); k += 1
