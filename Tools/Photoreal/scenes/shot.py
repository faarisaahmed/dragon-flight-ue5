"""Takes the picture of a scene that scenes.py has put together.   bl.py scenes/shot.py -- <name of the picture> [--res 1920x1080] [--samples 96] [--crop x0,x1,y0,y1] [--keep]
The .blend (_cache/scenes/shot_<name>.blend) is deleted afterwards unless --keep."""
import argparse
import os
import re
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio as S  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("name"); ap.add_argument("--res"); ap.add_argument("--samples", type=int); ap.add_argument("--crop"); ap.add_argument("--out"); ap.add_argument("--tex", type=int, default=1024, help="packed pictures are made this small"); ap.add_argument("--keep", action="store_true"); a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
f = os.path.join(S.ROOT, "Data", "Photoreal", "_cache", "scenes", f"shot_{a.name}.blend"); bpy.ops.wm.open_mainfile(filepath=f, load_ui=False); sc = bpy.context.scene; out = os.path.abspath(a.out) if a.out else sc.render.filepath
if a.res:
    sc.render.resolution_x, sc.render.resolution_y = map(int, a.res.split("x"))
if a.samples:
    sc.cycles.samples = a.samples
if a.crop:
    sc.render.use_border = sc.render.use_crop_to_border = True; sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = map(float, a.crop.split(","))
one = {}
for im in sorted(bpy.data.images, key=lambda q: q.name):                                   # the importers bring the same picture in again and again
    if im.source == "FILE" and im.users:
        k = (re.sub(r"\.\d{3}$", "", im.name), tuple(im.size), im.packed_file.size if im.packed_file else bpy.path.abspath(im.filepath), im.colorspace_settings.name, im.alpha_mode)
        if k in one:
            im.user_remap(one[k])
        else:
            one[k] = im
for im in list(bpy.data.images):
    if im.source == "FILE" and im.users and im.packed_file and max(im.size) > a.tex:
        f_ = a.tex / max(im.size); im.scale(max(1, int(im.size[0] * f_)), max(1, int(im.size[1] * f_))); im.pack()
        im.buffers_free()
for me in bpy.data.meshes:
    for n in [q.name for q in me.attributes if q.name.startswith((".select", ".hide", ".uv_select"))]:
        me.attributes.remove(me.attributes[n])
bpy.data.orphans_purge(do_recursive=True); sc.render.use_persistent_data = False; sc.cycles.debug_use_compact_bvh = True
print("pictures", len([1 for q in bpy.data.images if q.users]), round(sum(q.size[0] * q.size[1] for q in bpy.data.images if q.users) / 1e6), "Mpx", flush=True)
p_ = bpy.context.preferences.addons["cycles"].preferences; p_.compute_device_type = "METAL"; p_.get_devices()
for d in p_.devices:
    d.use = d.type == "METAL"
sc.cycles.device = os.environ.get("DEV", "GPU" if shutil.disk_usage(S.ROOT).free > 27 * 2**30 else "CPU"); S.render(out)              # DEV=CPU is slower by five times and needs less memory
if not a.keep:
    os.remove(f)
