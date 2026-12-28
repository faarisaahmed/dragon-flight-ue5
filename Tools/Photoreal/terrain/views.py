"""Several view.py pictures in one Blender job: views.py -- list.json   (list of argument lists for view.py)"""
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import view  # noqa: E402

bad = 0
for a in json.load(open(sys.argv[sys.argv.index("--") + 1])):
    sys.argv = ["view.py", "--"] + [str(q) for q in a]
    try:
        view.main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc(); bad += 1
sys.exit(bad and 1)
