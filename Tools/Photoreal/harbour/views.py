"""Review pictures of the exported files, many in one queue slot:   bl.py harbour/views.py -- tag name [name ...] [--res 960x640] [--samples 40] [--light overcast]
Views come from views.json: name -> [look.py arguments, ...] (each one run)."""
import json, os, runpy, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
LOOK = os.path.join(os.path.dirname(HERE), "stone_turf", "look.py")
V = json.load(open(os.path.join(HERE, "views.json")))
a = sys.argv[sys.argv.index("--") + 1:]
opt = dict(res="960x640", samples="40", light="overcast")
names = []
i = 0
while i < len(a):
    if a[i].startswith("--"):
        opt[a[i][2:]] = a[i + 1]; i += 2
    else:
        names.append(a[i]); i += 1
tag, names = names[0], names[1:]
for n in names:
    f = os.path.join(PR, "Village", n + ".glb")
    if not os.path.exists(f):
        f = os.path.join(PR, "Hunt", n + ".glb")
    if os.environ.get("HB_DRAFT"):                                              # look at a draft of build.py --draft
        f = os.path.join(PR, "_cache", "harbour", "draft", n + ".glb")
    if not os.path.exists(f):
        print("[views] no", n); continue
    for k, s in enumerate(V.get(n, ["--shots 3q --human"])):
        q = s.split()
        for o in ("res", "samples", "light"):
            if "--" + o not in q:
                q += ["--" + o, opt[o]]
        if "--ground" not in q:
            q += ["--ground", "turf"]
        out = os.path.join(PR, "_review", "harbour", f"{n}{tag}{'abcdef'[k]}")
        sys.modules.pop("studio", None)
        sys.argv = [LOOK, "--", "--in", f, "--out", out] + q
        try:
            runpy.run_path(LOOK, run_name="__main__")
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            traceback.print_exc()
print("[views] done", flush=True)
