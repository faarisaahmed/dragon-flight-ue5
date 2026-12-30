"""Studio pictures with free eyes, many in one queue slot:
   bl.py harbour/shots.py -- outdir [--draft] [--res 960x640] [--samples 40] [--light overcast] name:ex,ey,ez,tx,ty,tz,lens[/ex,...] ... name (without eyes: views.json)"""
import json, os, runpy, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
LOOK = os.path.join(os.path.dirname(HERE), "stone_turf", "look.py"); V = json.load(open(os.path.join(HERE, "views.json")))
a = sys.argv[sys.argv.index("--") + 1:]; draft = "--draft" in a; a = [x for x in a if x != "--draft"]; opt = dict(res="960x640", samples="40", light="overcast", tag=""); it = []
while a:
    x = a.pop(0)
    if x[:2] == "--":
        opt[x[2:]] = a.pop(0)
    else:
        it.append(x)
out = it.pop(0); os.makedirs(out, exist_ok=True)
for x in it:
    n, _, e = x.partition(":"); q = ["--shots", "none"] if e else " ".join(V.get(n, ["--shots 3q --human"])).split()
    for s in e.split("/") if e else ():
        q += ["--eye", s]
    for o in ("res", "samples", "light"):
        q += [] if "--" + o in q else ["--" + o, opt[o]]
    q += [] if "--ground" in q else ["--ground", "turf"]
    f = [p for p in ([os.path.join(PR, "_cache", "harbour", "draft", n + ".glb")] if draft else [os.path.join(PR, d, n + ".glb") for d in ("Village", "Hunt")]) if os.path.exists(p)]
    if not f:
        print("[shots] no", n); continue
    sys.modules.pop("studio", None); sys.argv = [LOOK, "--", "--in", f[0], "--out", os.path.join(out, n + opt["tag"])] + q
    try:
        runpy.run_path(LOOK, run_name="__main__")
    except SystemExit:
        pass
    except Exception:  # noqa: BLE001
        traceback.print_exc()
print("[shots] done", flush=True)
