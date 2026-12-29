"""Quick contact pictures of exported glbs (own rasteriser, no Blender, seconds not minutes); the real review pictures still come from views.py.
   python3 quick.py out.jpg [--cols 3] [--w 640] name[:view|ex,ey,ez,tx,ty,tz,lens] ...      no view: three-quarter, fitted"""
import ctypes, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import hb as H
from sim import CACHE
PR = os.path.join(H.st.ROOT if hasattr(H.st, "ROOT") else os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "Data", "Photoreal")
so = os.path.join(CACHE, "rast.dylib"); src = os.path.join(HERE, "rast.c")
import cc
L = ctypes.CDLL(cc.build(so, src))
p = lambda a: a.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
norm = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)  # noqa: E731
lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)  # noqa: E731
_t = {}


def tex(path, size=1024):
    if path not in _t:
        im = Image.open(path)
        im.draft("RGB", (size, size)); im = im.convert("RGBA")
        im.thumbnail((size, size)); _t[path] = np.asarray(im, "f4") / 255
    return _t[path]


def load(name):
    if name.startswith("scan="):                                              # a raw scan, fitted to about its own size
        import scans
        J = dict(images=[], textures=[]); q = []
        for i, (P, F, uv, c, n, vc) in enumerate(scans.get(name[5:])):
            m = dict(name=f"s{i}", pbrMetallicRoughness={}, doubleSided=True)
            for im, k in ((c, "c"), (n, "n")):
                if im is not None:
                    f = os.path.join(CACHE, "scans", f"_{name[5:]}{i}{k}.jpg"); im.save(f, quality=90); J["images"].append(dict(uri=f)); J["textures"].append(dict(source=len(J["images"]) - 1))
                    if k == "c":
                        m["pbrMetallicRoughness"]["baseColorTexture"] = dict(index=len(J["textures"]) - 1)
            q.append((name, m, P, H.st.vnormals(P, F), uv, vc if c is None else None, F))
        return J, q, "/"
    if name.startswith("real="):                                              # things of scankit.py side by side
        import scankit
        g = H.st.Geo(); x = 0
        for k in name[5:].split(","):
            q = scankit.geo(k); a, b = q.bounds(); g.join(q.moved(np.eye(3), (x - a[0], 0, 0))); x += (b - a)[0] * 1.15
        os.makedirs(os.path.join(PR, "_cache", "harbour", "draft"), exist_ok=True)
        name = os.path.join(PR, "_cache", "harbour", "draft", "real.glb"); H.write("real", g, os.path.dirname(name))
    if name.endswith(".glb"):
        f = name; raw = open(f, "rb").read(); n = int.from_bytes(raw[12:16], "little"); return json.loads(raw[20:20 + n]), H.read_glb(f)[2], os.path.dirname(f)
    for d in ("Village", "Hunt"):
        f = os.path.join(PR, d, name + ".glb")
        if os.path.exists(f):
            break
    raw = open(f, "rb").read(); n = int.from_bytes(raw[12:16], "little"); J = json.loads(raw[20:20 + n])
    q = H.read_glb(f)[2]
    return J, q, os.path.dirname(f)


def shot(name, view, W, Hh, ss=2):
    J, prims, base = load(name); name = os.path.basename(name).replace(".glb", "")
    base = os.path.join(PR, "Village") if "/draft" in base else base
    img = lambda i: os.path.normpath(os.path.join(base, J["images"][J["textures"][i]["source"]]["uri"]))  # noqa: E731
    P, N, U, C, T, M, o = [], [], [], [], [], [], 0
    mats = []
    for (_, m, a, b, c, d, t) in prims:
        P.append(a); N.append(b); U.append(c); C.append(np.ones((len(a), 3)) if d is None else np.asarray(d, float)[:, :3] / (255. if d.dtype == np.uint8 else 1)); T.append(t + o); M.append(np.full(len(t), len(mats))); mats.append(m); o += len(a)
    P, N, U, C, T, M = map(np.concatenate, (P, N, U, C, T, M))
    P, N, U, C = P.astype("f4"), N.astype("f4"), U.astype("f4"), C.astype("f4")
    lo, hi = P.min(0), P.max(0); ctr = (lo + hi) / 2; rad = np.linalg.norm(hi - lo) / 2
    gz = lo[2] if name.startswith("prop_") or "wheel" in name or "float" in name else 0.0; gz = float(os.environ.get("GZ", gz))
    g = rad * 6
    k = len(P)
    P = np.vstack([P, [[ctr[0] - g, ctr[1] - g, gz], [ctr[0] + g, ctr[1] - g, gz], [ctr[0] + g, ctr[1] + g, gz], [ctr[0] - g, ctr[1] + g, gz]]]); N = np.vstack([N, [[0, 0, 1.]] * 4]); U = np.vstack([U, np.zeros((4, 2))]); C = np.vstack([C, np.ones((4, 3))])
    T = np.vstack([T, [[k, k + 1, k + 2], [k, k + 2, k + 3]]]).astype("i4"); M = np.append(M, [-1, -1])
    if view and view[0] == "v":
        q = " ".join(json.load(open(os.path.join(HERE, "views.json")))[name]).split("--eye ")[1:]; view = q[int(view[1:])].split()[0]
    if view:
        v = [float(x) for x in view.split(",")]; eye, tgt, lens = np.array(v[:3]), np.array(v[3:6]), v[6] if len(v) > 6 else 35
    else:
        lens = 45; tgt = ctr; d = norm(np.array([.72, -.95, .42])); f = -d; r = norm(np.cross(f, [0, 0, 1])); u = np.cross(r, f); Q = P[:-4] - ctr
        zz = Q @ f; D = max((np.abs(Q @ r) * lens / 18 - zz).max(), (np.abs(Q @ u) * lens / 13.5 - zz).max()) * 1.06; eye = ctr + d * D
    w, h = W * ss, Hh * ss
    f = norm(tgt - eye); r = norm(np.cross(f, [0, 0, 1])); u = np.cross(r, f); fl = lens / 36 * w
    q = (P - eye); z = q @ f
    zz = np.where(z > .02, z, -1)
    S = np.stack([w / 2 + (q @ r) / np.abs(zz) * fl, h / 2 - (q @ u) / np.abs(zz) * fl, np.where(zz > 0, 1 / np.abs(zz), -1), 0 * z], 1).astype("f4")
    S = np.ascontiguousarray(S)
    # split the ground so near clipping does not lose it
    Z = np.zeros(w * h, "f4"); I = np.full(w * h, -1, "i4"); B = np.zeros((w * h, 2), "f4")
    a_ = P[T[:-2]]; fc = np.cross(a_[:, 1] - a_[:, 0], a_[:, 2] - a_[:, 0]); away = ((a_[:, 0] - eye) * fc).sum(1) > 0
    two = np.array([bool(m.get("doubleSided")) for m in mats])[M[:-2]]
    ff = np.nonzero(two | ~away)[0]; bf = np.nonzero(~two & away)[0]
    cut = [m.get("alphaMode") == "MASK" for m in mats]; aa = np.full(len(T) - 2, -1, "i4"); A_ = np.zeros(1, "f4"); aw = np.array([1], "i4"); ah = aw.copy()
    for j, m in enumerate(mats):                                              # one cut-out picture per file is enough here
        if cut[j]:
            q_ = tex(img(m["pbrMetallicRoughness"]["baseColorTexture"]["index"])); A_ = np.ascontiguousarray(q_[..., 3]); ah, aw = np.array([q_.shape[0]], "i4"), np.array([q_.shape[1]], "i4"); aa[M[:-2] == j] = 0
    Uc = np.ascontiguousarray(U.astype("f4")); af = np.ascontiguousarray(aa[ff])
    Tf = np.ascontiguousarray(T[ff]); L.visa(p(S), p(Tf), len(Tf), w, h, p(Z), p(I), p(B), 0, p(Uc), p(af), p(A_), p(aw), p(ah)); I = np.where(I >= 0, ff[np.maximum(I, 0)], -1).astype("i4")
    Zb = np.zeros(w * h, "f4"); Ib = np.full(w * h, -1, "i4"); Bb = np.zeros((w * h, 2), "f4"); Tb = np.ascontiguousarray(T[bf]); L.vis(p(S), p(Tb), len(Tb), w, h, p(Zb), p(Ib), p(Bb), 0)
    wrong = (Ib >= 0) & (1 / np.maximum(Zb, 1e-9) < 1 / np.maximum(Z, 1e-9) - rad * .002)              # an inside seen from outside: a hole or a reversed face
    # ground analytically
    yy, xx = np.mgrid[0:h, 0:w]
    ray = norm(f * fl + r * (xx[..., None] + .5 - w / 2) - u * (yy[..., None] + .5 - h / 2)).reshape(-1, 3)
    tg = np.where(ray[:, 2] < -1e-4, (gz - eye[2]) / np.minimum(ray[:, 2], -1e-4), 1e9)
    zg = 1 / (tg * (ray @ f))
    gr = (zg > Z) & (tg < 1e8)
    hit = (I >= 0) & ~gr
    X_ = np.zeros((w * h, 3)); Nn = np.zeros((w * h, 3)); al = np.zeros((w * h, 3)); 
    i = np.nonzero(hit)[0]; t = T[I[i]]; b = np.stack([B[i, 0], B[i, 1], 1 - B[i].sum(1)], 1)[..., None]
    X_[i] = (P[t] * b).sum(1); Nn[i] = norm((N[t] * b).sum(1)); uv = (U[t] * b).sum(1); vc = (C[t] * b).sum(1)
    fn = norm(np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]))
    back = (fn * -ray[i]).sum(1) < 0
    mt = M[I[i]]
    for j, m in enumerate(mats):
        s = mt == j
        if not s.any():
            continue
        bc = m["pbrMetallicRoughness"]; col = np.tile(np.array(bc.get("baseColorFactor", (1, 1, 1, 1)))[:3], (s.sum(), 1))
        e = i[s]
        if "baseColorTexture" in bc:
            A = tex(img(bc["baseColorTexture"]["index"])); hh, ww = A.shape[:2]
            a = A[(-uv[s][:, 1] * hh).astype(int) % hh if False else ((1 - uv[s][:, 1]) * hh).astype(int) % hh, (uv[s][:, 0] * ww).astype(int) % ww]
            col = col * lin(a[:, :3])
        if "normalTexture" in m:
            A = tex(img(m["normalTexture"]["index"])); hh, ww = A.shape[:2]
            a = A[((1 - uv[s][:, 1]) * hh).astype(int) % hh, (uv[s][:, 0] * ww).astype(int) % ww, :3] * 2 - 1
            n0 = Nn[e]; tt = t[s]; e1, e2 = P[tt[:, 1]] - P[tt[:, 0]], P[tt[:, 2]] - P[tt[:, 0]]; d1, d2 = U[tt[:, 1]] - U[tt[:, 0]], U[tt[:, 2]] - U[tt[:, 0]]
            det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
            tn = norm((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det); bt = norm((e2 * d1[:, :1] - e1 * d2[:, :1]) / det)
            Nn[e] = norm(tn * a[:, :1] + bt * a[:, 1:2] + n0 * np.maximum(a[:, 2:], .1))
        if not m.get("doubleSided"):
            pass
        else:
            Nn[e] = np.where(((Nn[e] * -ray[e]).sum(1) < -.05)[:, None], -Nn[e], Nn[e])
        al[e] = col * vc[s]
    al[wrong & hit] = [.8, 0, .8]                                                        # shows magenta
    X_[gr] = (eye + ray * tg[:, None])[gr]; Nn[gr] = [0, 0, 1]; al[gr] = [.20, .21, .15]
    X_[gr] = np.clip(X_[gr], ctr - rad * 30, ctr + rad * 30)
    # light: sky directions + soft sun
    k = int(os.environ.get('QK', 12)); rng = np.random.default_rng(1); ga = np.arange(k) * 2.39996
    cz = np.sqrt((np.arange(k) + .5) / k); D = np.stack([np.cos(ga) * np.sqrt(1 - cz ** 2), np.sin(ga) * np.sqrt(1 - cz ** 2), cz], 1)      # cosine-weighted to the ground
    D = np.vstack([D, norm(np.array([[.55, -.62, .60]]) + rng.normal(0, .012, (4, 3)))]); Wt = np.r_[np.full(k, 1.0 / k), np.full(4, .30)]
    ok = hit | gr; X, Nq = X_[ok], Nn[ok]; E = np.zeros(len(X)); R0 = 900; bias = rad * .006
    Tm = np.ascontiguousarray(T[:-2][aa < 0]); X, Nq, D, ctr = X.astype('f4'), Nq.astype('f4'), D.astype('f4'), ctr.astype('f4')
    for d, wt in zip(D, Wt):
        rx = norm(np.cross(d, [0.01, .02, 1])).astype('f4'); ry = np.cross(d, rx).astype('f4'); sc = R0 / 2 / (rad * 1.02)
        tr = lambda Q: np.stack([(Q - ctr) @ rx * sc + R0 / 2, (Q - ctr) @ ry * sc + R0 / 2, (Q - ctr) @ d + 4 * rad, 0 * Q[:, 0]], 1).astype('f4')  # noqa: E731
        Sq = np.ascontiguousarray(tr(P[:-4].astype("f4"))); Zs = np.zeros(R0 * R0, "f4"); L.dep(p(Sq), p(Tm), len(Tm), R0, R0, p(Zs))
        q = tr(X + Nq * bias); a, c = q[:, 0].astype(int), q[:, 1].astype(int); io = (a >= 0) & (a < R0) & (c >= 0) & (c < R0)
        lit = np.ones(len(X)); lit[io] = q[io, 2] > Zs[c[io] * R0 + a[io]] - bias
        nd = np.maximum(0, Nq @ d); E += wt * lit * (nd / max(d[2], .35) if wt < .2 else nd)
    E = E + .10
    out = np.tile(np.array([.55, .62, .70]) * .9, (w * h, 1)); out[ok] = al[ok] * E[:, None] * 1.55
    im = out.reshape(Hh, ss, W, ss, 3).mean((1, 3))
    im = im * 1.15; im = im * (1 + im / 6) / (1 + im); im = np.where(im < .0031, im * 12.92, 1.055 * np.maximum(im, 1e-6) ** (1 / 2.2) - .055)
    r_ = Image.fromarray((np.clip(im, 0, 1) * 255).astype("u1")); ImageDraw.Draw(r_).text((6, 4), name, fill=(255, 255, 0)); return r_


if __name__ == "__main__":
    a = sys.argv[1:]; opt = dict(cols=3, w=640, ss=2); out = a.pop(0); it = []
    while a:
        x = a.pop(0)
        if x[:2] == "--":
            opt[x[2:]] = int(a.pop(0))
        else:
            it.append(x)
    W = opt["w"]; Hh = W * 3 // 4; ims = [shot(*(x.split(":") + [None])[:2], W, Hh, opt['ss']) for x in it]
    c = min(opt["cols"], len(ims)); S = Image.new("RGB", (W * c, Hh * -(-len(ims) // c)))
    for i, m in enumerate(ims):
        S.paste(m, (i % c * W, i // c * Hh))
    S.save(out, quality=90)
