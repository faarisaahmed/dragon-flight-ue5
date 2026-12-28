"""The rooms by firelight: a warm lamp at the file's own "hearth" socket, eyes used to the dark. bl.py Tools/Photoreal/timber/inside.py"""
import json
import os
import sys

import bpy
from mathutils import Vector

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
import studio as S  # noqa: E402

V = os.path.join(H, "..", "..", "Data", "Photoreal")
K = json.load(open(os.path.join(V, "Village", "kit_timber_sockets.json")))
# name, eye, look at, lens, extra exposure (stops), fire watts
SHOTS = [("longhouse_b", (9.2, .6, 1.8), (-2, 0, 1.3), 20, 2.0, 110), ("stickhall_a", (0.4, 6.0, 2.0), (-1.8, -5, 1.6), 20, 2.0, 160),
         ("hallhouse_a", (1.5, -8.2, 2.2), (-.6, 4, 1.9), 20, 2.0, 160), ("hallhouse_b", (2.6, -6.5, 2.0), (-1, 4, 1.7), 20, 2.0, 130)]
ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for n, e, a, lens, ev, w in SHOTS:
    if ONLY and n not in ONLY:
        continue
    f = n.replace("_door", "")
    S.reset()
    S.cycles((1280, 800), 128)
    S.world("sun")
    bpy.context.scene.view_settings.exposure += ev
    S.load(os.path.join(V, "Village", f + ".glb"))
    S.ground("turf", z=.35)
    h = K[f]["hearth"]
    L = bpy.data.lights.new("fire", "POINT")
    L.energy, L.color, L.shadow_soft_size = w, (1.0, .50, .20), .18
    o = bpy.data.objects.new("fire", L); o.location = (h[0], h[1], h[2] + .45); bpy.context.collection.objects.link(o)
    c = bpy.data.cameras.new("c"); c.lens = lens
    o = bpy.data.objects.new("c", c); o.location = e; o.rotation_euler = (Vector(a) - Vector(e)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(o); bpy.context.scene.camera = o
    S.render(os.path.join(V, "_review", "timber", f"{n}_firelight.png"))
