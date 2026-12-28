"""Step 3: one low-stretch UV layout for head + neck (seam up the nape to the crown), a re-packed body layout (big hands).
   bl.py --cpu uvhead.py    -> _cache/heads/uv.npz (faces, per-corner uv, material id)"""
import os, sys, json
import bpy, bmesh, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as K
T = np.load(K.BASE + "/topo.npz"); F, uv = T["F"], T["uv"]; k = (F < 13380).all(1); F, uv = F[k], uv[k]
D = np.load(K.BASE + "/tiund_smokeman.npz"); V = D["V"][:13380]; bones = list(D["bones"]); nk = D["heads"][bones.index("neck_01")]
c = uv.mean(1)
_, ui = np.unique(np.c_[F.reshape(-1), np.round(uv.reshape(-1, 2) * 1e5).astype(int)], axis=0, return_inverse=True); ui = ui.reshape(-1, 4)
par = np.arange(ui.max() + 1)          # connected UV islands
while True:
    m = par[ui].min(1); new = par.copy(); np.minimum.at(new, ui.ravel(), np.repeat(m, 4)); new = new[new]
    if (new == par).all(): break
    par = new
lab = par[ui[:, 0]]; isl = np.zeros(len(F), int)   # 0 body, 1 head skin, 2 mouth bag, 3/4 eye sockets, 5/6 hands, 7/8 feet
for l in np.unique(lab):
    m = lab == l; x, y = uv[m].reshape(-1, 2).mean(0); n = m.sum()
    isl[m] = 1 if n == 3116 else 2 if n == 398 else 0 if n == 3938 else (3 if x < .08 else 4) if n == 293 else (5 if x < .56 else 6) if n == 1598 else (7 if x < .195 else 8)
for i in range(9): print("island", i, (isl == i).sum())
P4 = V[F]; pc = P4.mean(1)
neck = (isl == 0) & (P4[:, :, 2].min(1) > nk[2] - .062 + .35 * np.clip(pc[:, 1] + .02, 0, 1)) & (np.hypot(pc[:, 0], pc[:, 1] + .022) < .082)
isl[neck] = 1; print("neck faces", neck.sum())
h = np.nonzero(isl == 1)[0]; pp = np.arange(13380)
while True:
    m = pp[F[h]].min(1); new = pp.copy(); np.minimum.at(new, F[h].ravel(), np.repeat(m, 4)); new = new[new]
    if (new == pp).all(): break
    pp = new
q_ = pp[F[h][:, 0]]; big = np.bincount(q_).argmax(); isl[h[q_ != big]] = 0; print("dropped loose", (q_ != big).sum())
np.savez(K.CACHE + "/isl.npz", isl=isl)
X = V.copy(); r = K.CACHE + "/reg/lps.npz"
fs = F[isl == 1]; vs = np.unique(fs); lut = np.full(13380, -1); lut[vs] = np.arange(len(vs))
me = bpy.data.meshes.new("h"); me.from_pydata(X[vs], [], lut[fs].tolist()); ob = bpy.data.objects.new("h", me); bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob; ob.select_set(True)
mid = np.abs(X[vs][:, 0]) < 2e-4; ear = (X[vs][:, 2].max(), )
zt = X[vs][:, 2].max(); yc = -.03
bm = bmesh.new(); bm.from_mesh(me); n = 0
for e in bm.edges:
    if all(mid[v.index] for v in e.verts):
        p = (e.verts[0].co + e.verts[1].co) / 2
        if (p.y > yc + .03 and p.z > 1.40) or p.z > zt - .012 and p.y > yc - .005: e.seam = True; n += 1
print("seam edges", n); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", iterations=60, fill_holes=True, margin=0.0) if "MINIMUM_STRETCH" in bpy.ops.uv.unwrap.get_rna_type().properties["method"].enum_items else bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0)
bpy.ops.object.mode_set(mode="OBJECT")
q = np.empty(len(me.loops) * 2, "f4"); me.uv_layers[0].data.foreach_get("uv", q); q = q.reshape(-1, 4, 2).astype("f8")
# upright, centred on the face; then give the face more room with a smooth monotone warp
P = X[vs][lut[fs]]; top = P[..., 2] > zt - .02; nose = np.unravel_index(P[..., 1].argmin(), P.shape[:2])
fr = (np.abs(P[..., 0]) < 2e-4) & (P[..., 1] < -.08); A = q[fr]; z = P[fr][:, 2]
d = np.polyfit(z, A[:, 0], 1)[0], np.polyfit(z, A[:, 1], 1)[0]; a = np.arctan2(d[0], d[1]); R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); q = q @ R.T
if np.polyfit(P[..., 0].ravel(), q[..., 0].ravel(), 1)[0] < 0: q[..., 0] *= -1
q -= q[fr].mean(0) * [1, 0]; print("raw extent", q.reshape(-1, 2).min(0), q.reshape(-1, 2).max(0), "nose at", q[nose])
np.savez(K.CACHE + "/uv_raw.npz", fs=fs, q=q, nose=q[nose])
