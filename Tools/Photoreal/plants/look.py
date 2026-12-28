"""Look at exported pieces from given cameras; many pictures in one Blender run.
bl.py plants/look.py -- <job.json> ...   job = {"out": "path prefix", "res": "1280x720", "samples": 48, "light": ["overcast"], "ev": 0.6,
 "ground": "turf"|"rock"|"grey"|null | "PL_x_1m_a" (tiled), "items": [["PL_x", x, y, yaw deg, scale, z], ...] (or a path to any .glb/.gltf), "cams": {"name": [[eye], [at], lens, fstop|null]}}
Heights of eye and at are above z = 0."""
import json, math, os, sys
import bpy
from mathutils import Matrix
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import scene as C  # noqa: E402
import studio as S  # noqa: E402
import view as V  # noqa: E402



def run(J):
    S.reset(); C.LIB.clear(); V.TRANS.clear()
    S.cycles(tuple(map(int, J.get("res", "1280x720").split("x"))), J.get("samples", 48))
    bpy.context.scene.cycles.transparent_max_bounces = 48
    for it in J["items"]:
        nm, x, y, yaw, s, z = (it + [0, 0, 0, 1, 0][len(it) - 1:])[:6]
        if nm.startswith("PL_"):
            if not os.path.exists(os.path.join(V.PLANTS, nm + ".glb")):
                print("[look] MISSING", nm, flush=True); continue
            C.put(nm, x, y, z, math.radians(yaw), s)
        else:
            M = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Scale(s, 4)
            for o in S.load(os.path.join(S.ROOT, nm)):
                if o.parent is None:
                    o.matrix_world = M @ o.matrix_world
    g = J.get("ground", "turf")
    if g and g.startswith("PL_"):
        x0, x1, y0, y1 = J.get("area", [-4, 4, -4, 4])
        st = 2 if "_2m_" in g else 1
        for i in range(x0, x1, st):
            for j in range(y0, y1, st):
                C.put(g, i, j, -.004)
    elif g:
        S.ground(g)
    for l in J.get("light", ["overcast"]):
        S.world(l, J.get("turn"))
        bpy.context.scene.view_settings.exposure += J.get("ev", .6)
        for k, c in J["cams"].items():
            C.shoot(os.path.join(S.ROOT, J["out"]) + f"_{l}_{k}.png", c[0], c[1], c[2] if len(c) > 2 else 50, c[3] if len(c) > 3 else None)


for f in sys.argv[sys.argv.index("--") + 1:]:
    jobs = json.load(open(f))
    for J in jobs if isinstance(jobs, list) else [jobs]:
        try:
            run(J)
        except Exception as e:  # noqa: BLE001  one bad scene must not cost the others their slot
            print("[look] FAILED", J.get("out"), repr(e), flush=True)
