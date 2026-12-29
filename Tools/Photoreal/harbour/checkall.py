"""check.py over every exported harbour file against the file it replaces, in one queue slot:   bl.py --cpu harbour/checkall.py [-- name ...]"""
import json, os, runpy, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for k in ("Village", "Hunt"):
    for n in json.load(open(os.path.join(ROOT, "Data", "Photoreal", k, "MANIFEST_harbour.json")))["files"]:
        if want and n[:-4] not in want:
            continue
        old = os.path.join(ROOT, "Data", k, n); sys.modules.pop("studio", None)
        sys.argv = ["check.py", "--", os.path.join(ROOT, "Data", "Photoreal", k, n)] + (["--old", old] if os.path.exists(old) else [])
        try:
            runpy.run_path(os.path.join(os.path.dirname(HERE), "check.py"), run_name="__main__")
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            traceback.print_exc(); print("CHECKFAIL", n)
print("[checkall] done", flush=True)
