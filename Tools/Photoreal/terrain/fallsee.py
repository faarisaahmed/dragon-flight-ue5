"""How much of each fall can be seen from in front (150 and 220 m out), tested with rays against the land and the placed pieces.
bl.py --cpu terrain/fallsee.py     prints the share seen and the best cameras; writes nothing"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fallpath.py")).read()
exec(src[:src.index("OUT, moved")])                          # its loaders only
rows = []
for f in W["falls"]:
    if not f.get("path"):
        continue
    p = np.array(f["path"]); d = p[-1, :2] - p[0, :2]
    d = d / np.hypot(*d) if np.hypot(*d) > 2 else np.array([f["dx"], f["dz"]])
    c, (y0, y1) = p[len(p) // 2], (p[-1, 2], p[0, 2])
    near = []
    for i in np.nonzero(np.hypot(XZ[:, 0] - c[0], XZ[:, 1] - c[1]) < 90)[0]:
        q = P[i]; t = tree(q["piece"])
        if t:
            m = Matrix.Translation((q["x"], -q["z"], q["base"] - q["sink"])) @ Matrix.Rotation(math.radians(-q["yaw"]), 4, "Z") @ Matrix.Scale(q["scale"], 4) @ Matrix.Diagonal((-1 if q.get("mirror") else 1, 1, 1, 1))
            near.append((t, m.inverted()))
    best = (0, None)
    for r in (150, 220):
        for turn in (-0.4, 0, 0.4):
            e = np.array([d[0] * np.cos(turn) - d[1] * np.sin(turn), d[1] * np.cos(turn) + d[0] * np.sin(turn)])
            cam = np.array([c[0] + e[0] * r, c[1] + e[1] * r, y0 + 0.55 * (y1 - y0) + 8])
            if max(abs(cam[0]), abs(cam[1])) > 22000 or ground(cam[0], cam[1]) > cam[2] - 12:
                continue
            seen = 0
            for w in p[1:-1:2]:
                a, b = Vector((cam[0], -cam[1], cam[2])), Vector((w[0], -w[1], w[2])); v = b - a; L = v.length
                ok = all(ground(cam[0] + (w[0] - cam[0]) * s, cam[1] + (w[1] - cam[1]) * s) < cam[2] + (w[2] - cam[2]) * s for s in np.linspace(0, 0.985, 60))
                for t, mi in near if ok else ():
                    lo, lb = mi @ a, mi @ b
                    h = t.ray_cast(lo, (lb - lo).normalized(), (lb - lo).length * (1 - 0.8 / L))[0]
                    if h is not None:
                        ok = False; break
                seen += ok
            seen /= max(len(p[1:-1:2]), 1)
            if seen > best[0]:
                best = (seen, (round(cam[0]), round(cam[1]), round(cam[2]), round(math.degrees(math.atan2(-e[0], e[1])) % 360)))
    rows.append((best[0], y1 - y0, f["w"], best[1], f["x"], f["z"]))
big = [r for r in rows if r[1] > 25]
s = np.array([r[0] for r in big])
print("SEE falls over 25 m:", len(big), " most of it seen:", int((s > 0.6).sum()), " partly:", int(((s > 0.2) & (s <= 0.6)).sum()), " hidden:", int((s <= 0.2).sum()))
for r in sorted(big, key=lambda r: -r[0] * r[1] * r[2])[:14]:
    print("SEE", [round(float(q), 2) if not isinstance(q, tuple) else q for q in r if q is not None])
for r in rows:
    if abs(r[4] + 17750) < 60 and abs(r[5] - 10287) < 60: print("SEE kistan", r)
