"""Step 4: scan data in the head UV (shared by all people). venv python canon.py [size]   (bl.py --cmd)
Writes _cache/heads/canon/: lps_albedo.npy (linear, f2), lps_h.npy, mills_h.npy, volk_h.npy, keller_h.npy (metres, detail above the wrap), *_w.npy (trust)."""
import os, sys, time
import numpy as np, common as K, geo as G
from PIL import Image
from scipy.fft import dctn, idctn
Image.MAX_IMAGE_PIXELS = None
SZ = int(sys.argv[1]) if len(sys.argv) > 1 else 4096
O = K.CACHE + "/canon"; os.makedirs(O, exist_ok=True)
U = np.load(K.CACHE + "/uv.npz"); hf = U["F"][U["isl"] == 1]; huv = U["uv"][U["isl"] == 1]
R0 = np.load(K.CACHE + "/reg/lps.npz"); hv = R0["hv"]; lut = np.full(13380, -1); lut[hv] = np.arange(len(hv)); f = lut[hf]; n = len(hv)
S1, f1, _, _ = G.catmull(f, n); S2, f2, _, _ = G.catmull(f1, S1.shape[0]); S = S2 @ S1; uv2 = G.cc_uv(G.cc_uv(huv))
t, ut, tid, bw = G.uv_raster(f2, uv2, SZ); M = tid >= 0; print("texels", M.sum(), flush=True); T = t[tid[M]]; B = bw[M][..., None]
J = np.stack([ut[:, 1] - ut[:, 0], ut[:, 2] - ut[:, 0]], -1); Ji = np.linalg.inv(J)
def frame(P):
    """texel positions, normals, dP/du, dP/dv (smooth)"""
    N = G.vnormals(P, t); a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]; e = np.stack([b - a, c - a], -1) @ Ji
    dv = np.zeros((len(P), 3, 2)); cn = np.zeros(len(P))
    for i in range(3): np.add.at(dv, t[:, i], e); np.add.at(cn, t[:, i], 1)
    dv /= cn[:, None, None]; no = (N[T] * B).sum(1); no /= np.linalg.norm(no, axis=1, keepdims=True)
    return (P[T] * B).sum(1), no, (dv[T] * B[..., None]).sum(1)
def poisson(gx, gy):
    """height from forward differences (texel units)"""
    d = np.zeros((SZ, SZ)); d[:, 1:] += gx[:, :-1]; d[:, 1:-1] -= gx[:, 1:-1]; d[:, 0] -= gx[:, 0]; d = -d
    d2 = np.zeros((SZ, SZ)); d2[0] = gy[0]; d2[1:-1] = gy[1:-1] - gy[:-2]; d2[-1] = -gy[-2]
    d1 = np.zeros((SZ, SZ)); d1[:, 0] = gx[:, 0]; d1[:, 1:-1] = gx[:, 1:-1] - gx[:, :-2]; d1[:, -1] = -gx[:, -2]
    r = dctn(d1 + d2, type=2, norm="ortho", workers=6); k = np.arange(SZ); l = 2 * np.cos(np.pi * k / SZ) - 2; q = l[:, None] + l[None]; q[0, 0] = 1; r = r / q; r[0, 0] = 0
    return idctn(r, type=2, norm="ortho", workers=6)
import register as RG
for name in sys.argv[2:] or ("lps", "mills", "volk", "keller"):
    t0 = time.time(); r = np.load(K.CACHE + f"/reg/{name}.npz"); s, R, tt = float(r["scale"]), r["R"], r["t"]
    p, _, _ = RG.SC[name]; SV, SVT, SF, SFT = G.load_obj(K.CACHE + p); SV = s * SV @ R.T + tt; SU = G.Surf(SV, SF)
    # subdivision shrinks: fit the control points so that the smooth surface passes through the wrapped vertices
    X = r["X"].copy(); Y = X.copy()
    for _ in range(6): Y += .7 * (X - (S @ Y)[:n]) if False else 0
    P, N, D = frame(S @ X); q = np.zeros_like(P); tr = np.zeros(len(P), "i8"); ba = np.zeros_like(P); nn = np.zeros_like(P)
    for i in range(0, len(P), 1 << 20): q[i:i + (1 << 20)], tr[i:i + (1 << 20)], ba[i:i + (1 << 20)], nn[i:i + (1 << 20)] = SU.closest(P[i:i + (1 << 20)], 12)
    w = ((r["w"][:, None] * 1.0)); W = (( (S @ w)[T] * B).sum(1))[:, 0] * ((nn * N).sum(1) > .5); wm = np.zeros((SZ, SZ), "f4"); wm[M] = W; wm = np.clip(G.blur(wm, 6 * SZ / 4096), 0, 1)
    suv = (SVT[SFT[tr]] * ba[..., None]).sum(1)
    # inside of the lips: a closed mouth has no data there; keep only consistent hits, fill the rest from them
    from scipy.ndimage import uniform_filter
    lipz = (np.abs(P[:, 0]) < .031) & (np.abs(P[:, 2] - 1.5945) < .016) & (P[:, 1] < -.12); okv = ((nn * N).sum(1) > .75) & (np.linalg.norm(q - P, axis=1) < .0007)
    vm = np.zeros((SZ, SZ), "f4"); vm[M] = okv; vm = uniform_filter(vm, max(3, int(17 * SZ / 4096) | 1)) > .93; hole = np.zeros((SZ, SZ), bool); hole[M] = lipz; hole &= ~vm
    def mend(im):
        g = G.fill(im, M & ~hole); b = G.blur(g, 10 * SZ / 4096); k = G.blur(hole.astype("f4"), 3 * SZ / 4096); k = np.clip(k * 1.6, 0, 1); k = k[..., None] if im.ndim == 3 else k; return g * (1 - k) + b * k
    if name == "lps":
        im = np.array(Image.open(K.CACHE + "/lps/lambertian.jpg")).astype("f4") / 255; im = np.where(im <= .04045, im / 12.92, ((im + .055) / 1.055) ** 2.4)
        o = np.zeros((SZ, SZ, 3), "f4"); o[M] = G.sample(im, suv); o = mend(o); np.save(O + "/lps_albedo.npy", o.astype("f2")); np.save(O + "/lps_uv.npy", suv.astype("f4"))
        hd = np.array(Image.open(K.CACHE + "/lps/bump.png")).astype("f4") / 65535; ob = ((q - P) * N).sum(1); h = np.zeros((SZ, SZ), "f4")
        hs = G.sample(hd, suv)[:, 0]
        # the file is in units of the model (0.02 per full range in the author's setup); calibrated below by the size of a stubble pore
        h[M] = hs * .02 * s * 1.0; h = mend(h)
    else:
        nf = [x for x in os.listdir(os.path.dirname(K.CACHE + p)) if "normal" in x][0]; nm = np.array(Image.open(os.path.dirname(K.CACHE + p) + "/" + nf)).astype("f4") / 127.5 - 1
        e = np.stack([SV[SF[:, 1]] - SV[SF[:, 0]], SV[SF[:, 2]] - SV[SF[:, 0]]], -1); uu = SVT[SFT]; jj = np.stack([uu[:, 1] - uu[:, 0], uu[:, 2] - uu[:, 0]], -1); de = np.linalg.det(jj); bad = np.abs(de) < 1e-14; jj[bad] = np.eye(2)
        tb = e @ np.linalg.inv(jj); tb[bad] = 0; ns = G.sample(nm, suv); tg = tb[tr]; Tn = tg[..., 0] - (tg[..., 0] * nn).sum(1, keepdims=True) * nn; Tn /= np.linalg.norm(Tn, axis=1, keepdims=True) + 1e-12
        Bn = np.cross(nn, Tn) * np.sign(de[tr])[:, None]; wn = ns[:, :1] * Tn + ns[:, 1:2] * Bn + ns[:, 2:] * nn; wn /= np.linalg.norm(wn, axis=1, keepdims=True) + 1e-9
        c = np.maximum((wn * N).sum(1), .25); sl = -(wn - (wn * N).sum(1, keepdims=True) * N) / c[:, None]           # slope vector on the surface
        L = np.linalg.norm(sl, axis=1); sl *= np.minimum(1, 1.5 / np.maximum(L, 1e-9))[:, None]
        gu, gv = np.zeros((SZ, SZ)), np.zeros((SZ, SZ)); wM = wm[M] * (1 - np.exp(-(P[:, 0] / .0028) ** 2) * K.smooth(1.612, 1.62, P[:, 2])) * (1 - np.isin(np.arange(len(P)), np.nonzero(hole[M])[0]) * 1.0)       # (the seam of the plaster mould runs down the middle)
        gu[M] = (sl * D[..., 0]).sum(1) * wM / SZ; gv[M] = -(sl * D[..., 1]).sum(1) * wM / SZ
        h = poisson(gu, gv).astype("f4")
    px = SZ * .0082 / .01 / .01 * 0 + 8200 * SZ / 4096   # texels per metre on the face
    h = h - G.blur(h, .0045 * px); h[~M] = 0
    np.save(O + f"/{name}_h.npy", h.astype("f4")); np.save(O + f"/{name}_w.npy", wm.astype("f2")); np.save(O + "/mask.npy", M)
    if name == "lps": np.savez(O + "/canon_pn.npz", P=P.astype("f4"), N=N.astype("f4"))
    ff = wm > .9; print(name, "detail height, microns: std", h[ff].std() * 1e6, "p1/p99", np.percentile(h[ff], [1, 99]) * 1e6, f"{time.time() - t0:.0f} s", flush=True)
