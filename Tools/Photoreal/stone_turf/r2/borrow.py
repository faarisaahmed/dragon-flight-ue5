"""Things the harbour kit already makes, borrowed as geometry so that both kits show the same boats and the same stockfish.
   python3 borrow.py      runs in its own process (the harbour modules bring their own st.py) and writes _cache/stone_turf/borrowed.npz
In the builder: borrow.get("faering") -> Geo;  borrow.cod_rail(g, rng, a, b, r) hangs pairs of split cod over a pole."""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE)))), "Data", "Photoreal")
OUT = os.path.join(PR, "_cache", "stone_turf", "borrowed.npz")
_c = {}


def _all():
    if not _c:
        if not os.path.exists(OUT):
            subprocess.check_call([sys.executable, os.path.abspath(__file__)])
        import st
        st.MAN.update({k: v for k, v in json.load(open(os.path.join(st.MATDIR, "MANIFEST_harbour.json")))["sets"].items() if k not in st.MAN})
        p = os.path.join(st.MATDIR, "MANIFEST_timber.json")
        if os.path.exists(p):
            st.MAN.update({k: v for k, v in json.load(open(p))["sets"].items() if k not in st.MAN})
        z = np.load(OUT)
        for k in z.files:
            n, m, w = k.split("|")
            _c.setdefault(n, {}).setdefault(m, {})[w] = z[k]
    return _c


def get(name, tone=1.0):
    import st
    g = st.Geo()
    for m, q in _all()[name].items():
        g.add(m, q["p"], q["t"], q["u"], np.clip(q["c"] * tone, 0, 1), q["n"])
    return g


def cod_rail(g, rng, a, b, r, step=(.10, .15), s=(1.0, 1.3), dens=.95, tone=(.88, 1.0)):
    """Split cod, headless, tied in pairs by the tail and thrown over the pole a-b."""
    import st
    k = get("cod")
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a); ax = (b - a) / L
    q = np.array([-ax[1], ax[0], 0]) / np.hypot(*ax[:2])
    up = np.array([0, 0, 1.0])
    x = .08
    while x < L - .06:
        if rng.random() < dens:
            for sd in (1, -1):
                z = rng.uniform(*s)
                p = a + ax * (x + rng.normal(0, .010)) + q * sd * (r + .012) - up * (r * .2 + .045 * z)
                A, B = rng.normal(0, .07, 2)
                ca, sa, cb, sb = np.cos(A), np.sin(A), np.cos(B), np.sin(B)
                M = st.rotz(np.arctan2(ax[1], ax[0]) + rng.choice([-1, 1]) * np.pi / 2 + rng.normal(0, .5)) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
                o = k.moved(M * z, p)
                c = rng.uniform(*tone) * np.array([.84 + rng.normal(0, .02), .93 + rng.normal(0, .015), 1.0])
                o.paint(lambda P, N, c=c: c)
                g.join(o)
            t = np.linspace(-.62 * np.pi, .62 * np.pi, 9)
            for d in (-.006, .006):
                st.rope(g, a + ax * (x + d) + q * (np.sin(t) * (r + .010))[:, None] + up * (np.cos(t) * (r + .006) - .012 * (np.abs(t) > 1.7))[:, None], .005, "HempRope", 5, (.80, .74, .62))
        x += rng.uniform(*step)


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "harbour"))
    import boats  # noqa: E402
    import hb  # noqa: E402
    r = {}
    for n, g in (("faering", boats.faering(np.random.default_rng(77), gear=False)[0]), ("faering_gear", boats.faering(np.random.default_rng(78), gear=True)[0])):
        for m in g.p:
            q = g.merged(m)
            for w, v in zip("pnuct", (q[0], q[1], q[2], q[3], q[4].astype(np.int32))):
                r[f"{n}|{m}|{w}"] = v
        print(n, g.tris(True), [v.round(2).tolist() for v in g.bounds()])
    z = np.load(os.path.join(PR, "_cache", "harbour", "lod_cod_dried.npz"))
    for w, v in (("p", z["p0"]), ("n", z["n0"]), ("u", z["u0"]), ("c", z["c0"][:, :3]), ("t", z["t0"].astype(np.int32))):
        r[f"cod|HB_DryCod|{w}"] = v
    for f in ("dress_tools_a", "dress_creels_a", "dress_barrels_a", "dress_cooking_a", "dress_ropes_a", "dress_quern_a"):
        q = hb.read_glb(os.path.join(PR, "Village", f + ".glb"))
        q = q[2] if isinstance(q, tuple) else q
        print(f, [(m["name"], len(t), a.min(0).round(2).tolist(), a.max(0).round(2).tolist()) for (_, m, a, b, c, d, t) in q])
    np.savez(OUT, **r)
