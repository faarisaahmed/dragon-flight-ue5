#!/usr/bin/env python3
"""Contact sheet + footprint plot for ue_runtime_sim.py output (run with the system python, PIL).

    python3 Tools/People/sim_sheet.py Staging/People/sim walkgroup [cols]

Writes <dir>/<name>_sheet.png (the frames, wrapped) and <dir>/<name>_feet.png (top view of every foot
contact in world space: one dot per frame the clip says the foot is planted, coloured per person; a foot
that slides draws a streak, a planted one a tight cluster).
"""
import glob
import json
import os
import sys

from PIL import Image, ImageDraw

d, name = sys.argv[1], sys.argv[2]
cols = int(sys.argv[3]) if len(sys.argv) > 3 else 4
files = sorted(glob.glob(os.path.join(d, name + "_v0_*.png")))
if files:
    ims = [Image.open(f).convert("RGB") for f in files]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    o = Image.new("RGB", (cols * (w + 4), rows * (h + 4)), (30, 30, 30))
    for i, im in enumerate(ims):
        o.paste(im, ((i % cols) * (w + 4) + 2, (i // cols) * (h + 4) + 2))
    o.save(os.path.join(d, name + "_sheet.png"))
    print("sheet", o.size)
logp = os.path.join(d, name + "_log.json")
if os.path.exists(logp):
    L = json.load(open(logp))
    S = 260                                   # px per metre
    pts = []
    for k, log in L.items():
        for r in log:
            for s in "lr":
                if r["c" + s] >= 0.99:
                    lowest = min(("foot_", "ball_", "toe_"), key=lambda q: r[q + s][2])
                    pts.append((r[lowest + s][0], r[lowest + s][1]))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs) - 0.3, max(xs) + 0.3, min(ys) - 0.3, max(ys) + 0.3
    W, H = int((y1 - y0) * S), int((x1 - x0) * S)
    img = Image.new("RGB", (W, H), (245, 243, 236))
    dr = ImageDraw.Draw(img)
    cols_ = [(200, 40, 40), (40, 120, 200), (40, 160, 60), (190, 120, 20), (130, 50, 170), (30, 30, 30)]
    for m in range(int(y0), int(y1) + 1):
        X = (m - y0) * S
        dr.line([(X, 0), (X, H)], fill=(215, 212, 205))
    for pi, (k, log) in enumerate(L.items()):
        c = cols_[pi % len(cols_)]
        for r in log:
            for s in "lr":
                if r["c" + s] >= 0.99:
                    lowest = min(("foot_", "ball_", "toe_"), key=lambda q: r[q + s][2])
                    x, y = r[lowest + s][0], r[lowest + s][1]
                    X, Y = (y - y0) * S, (x - x0) * S
                    dr.ellipse([X - 2, Y - 2, X + 2, Y + 2], fill=c)
        dr.text((6, 6 + 14 * pi), "%s  %.2f m/s" % (k, log[0]["V"]), fill=c)
    dr.text((6, H - 16), "top view, grid 1 m; dots = the planted part of each foot, every frame in contact", fill=(60, 60, 60))
    img.save(os.path.join(d, name + "_feet.png"))
    print("feet", img.size)
