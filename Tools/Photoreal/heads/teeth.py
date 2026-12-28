"""Teeth and tongue: MakeHuman teeth_base + tongue01 (CC0) fitted with the .mhclo rule on the person's base mesh, then moved with the reshaped mouth. Worn, yellowed colour map."""
import os, numpy as np, common as K, geo as G
DD = K.ROOT + "/Data/Downloads/BlenderUser/extensions/.user/user_default/mpfb/data/"


def fit(clo, obj, V):
    """V: base mesh in Blender axes (metres). mhclo offsets are in MakeHuman axes (x, y up, z front) scaled per axis by a measured distance."""
    M = np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1); sc = np.ones(3); R = []; on = False
    for l in open(clo):
        p = l.split()
        if not p: continue
        if p[0] in ("x_scale", "y_scale", "z_scale"): i = "xyz".index(p[0][0]); a, b = int(p[1]), int(p[2]); sc[i] = abs(M[a, i] - M[b, i]) / float(p[3])
        elif p[0] == "verts": on = True
        elif on:
            if p[0].lstrip("-").isdigit(): R.append([float(x) for x in p] if len(p) >= 9 else [int(p[0])] * 3 + [1, 0, 0, 0, 0, 0])
            else: on = False
    R = np.array(R); o = (M[R[:, :3].astype(int)] * R[:, 3:6, None]).sum(1) + R[:, 6:9] * sc; v, t, uv, tuv = [], [], [], []
    for l in open(obj):
        p = l.split()
        if not p: continue
        if p[0] == "vt": uv.append([float(p[1]), float(p[2])])
        elif p[0] == "f":
            q = [x.split("/") for x in p[1:]]
            for i in range(1, len(q) - 1): t.append([int(q[k][0]) - 1 for k in (0, i, i + 1)]); tuv.append([int(q[k][1]) - 1 for k in (0, i, i + 1)])
    return np.stack([o[:, 0], -o[:, 2], o[:, 1]], 1), np.array(t), np.array(uv)[np.array(tuv)]


def build(cid, S, D):
    from PIL import Image
    V = np.load(K.BASE + f"/{cid}.npz")["V"]; P = D["P"]; isl = np.load(K.CACHE + "/isl.npz"); L = isl[isl.files[0]]; import json; lips = [i for i in json.load(open(K.BASE + "/groups.json"))["lips"] if i < len(P)]; d = (P[lips] - V[lips]).mean(0)
    Vt, Tt, Ut = fit(DD + "teeth/teeth_base/teeth_base.mhclo", DD + "teeth/teeth_base/teeth_base.obj", V); Vg, Tg, Ug = fit(DD + "tongue/tongue01/tongue01.mhclo", DD + "tongue/tongue01/tongue01.obj", V); front = P[lips][:, 1].min(); d[1] = max(d[1], front + .0125 - Vt[:, 1].min()); d[0] = 0
    a = np.asarray(Image.open(DD + "teeth/teeth_base/teeth.png").convert("RGB").resize((1024, 1024))).astype("f4") / 255; b = np.asarray(Image.open(DD + "tongue/tongue01/tongue01_diffuse.png").convert("RGB").resize((1024, 1024))).astype("f4") / 255; age = S.get("age", .3)
    w = K.smooth(.10, .02, a.max(-1) - a.min(-1) - .12)[..., None]; a = a * (1 - w) + w * a * np.array([.90, .80, .60]) * (1 - .22 * age); a *= np.array([.92, .88, .86]); p = K.TEX + f"/{cid}_mouth_BaseColor.jpg"; Image.fromarray((np.hstack([a, b * .85]).clip(0, 1) * 255).astype("u1")).save(p, quality=93)
    Ut = Ut * [.5, 1]; Ug = Ug * [.5, 1] + [.5, 0]; return np.vstack([Vt, Vg]) + d, np.vstack([Tt, Tg + len(Vt)]), np.concatenate([Ut, Ug]), p


def slim(v, t, u, cell):
    """vertex clustering: the mouth is only seen through a slit, so 1 mm is plenty; corner uvs stay with their triangles"""
    k = np.round(v / cell).astype("i8"); _, first, inv = np.unique(k, axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); n = len(first); c = np.zeros((n, 3)); m = np.zeros(n); np.add.at(c, inv, v); np.add.at(m, inv, 1); q = inv[t]; ok = (q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 0] != q[:, 2])
    _, i = np.unique(np.sort(q[ok], 1), axis=0, return_index=True); return c / m[:, None], q[ok][i], u[ok][i]


if __name__ == "__main__":
    import json, sys
    R = json.load(open(K.ROOT + "/Tools/Photoreal/heads/people.json"))
    for c in sys.argv[1].split(","): v, t, u, p = build(c, R[c], np.load(K.CACHE + f"/out/{c}.npz")); v, t, u = slim(v, t, u, .0029); np.savez(K.CACHE + f"/out/{c}_teeth.npz", V=v, T=t, U=u); print("[teeth]", c, len(t), v.min(0).round(3), v.max(0).round(3))
