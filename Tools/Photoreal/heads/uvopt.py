"""Step 3b: relax the head UV with a weighted symmetric Dirichlet energy, pack head / body islands. venv python uvopt.py -> uv.npz"""
import numpy as np, torch, common as K, geo as G
d = np.load(K.CACHE + "/uv_raw.npz"); fs, q, = d["fs"], d["q"]
V = np.load(K.BASE + "/tiund_smokeman.npz")["V"][:13380].copy()
r = np.load(K.CACHE + "/reg/lps.npz"); 
# seam-split vertices
_, ui = np.unique(np.c_[fs.reshape(-1), np.round(q.reshape(-1, 2) * 1e6).astype(int)], axis=0, return_inverse=True); ui = ui.reshape(-1, 4)
n = ui.max() + 1; uv0 = np.zeros((n, 2)); uv0[ui] = q; P = np.zeros((n, 3)); P[ui] = V[fs]
t = G.tri(ui); a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]
e1 = b - a; l1 = np.linalg.norm(e1, axis=1); x = e1 / l1[:, None]; nn = np.cross(e1, c - a); A = np.linalg.norm(nn, axis=1) / 2; nn /= 2 * A[:, None]; y = np.cross(nn, x)
D = np.zeros((len(t), 2, 2)); D[:, 0, 0] = l1; D[:, 0, 1] = ((c - a) * x).sum(1); D[:, 1, 1] = ((c - a) * y).sum(1); Di = np.linalg.inv(D)
ctr = P[t].mean(1); chin = 1.55
face = K.smooth(-.045, -.075, ctr[:, 1]) * K.smooth(1.535, 1.56, ctr[:, 2]) * K.smooth(1.78, 1.72, ctr[:, 2])
ear = (np.abs(ctr[:, 0]) > .074) & (np.abs(ctr[:, 1] + .03) < .03) & (np.abs(ctr[:, 2] - 1.655) < .04)
w = A / A.sum() * (.25 + 3 * face + 1.2 * ear)
size = 1 + .55 * face                                   # wanted scale: the face gets 1.55x the texels per cm of the scalp
Di = Di / size[:, None, None]
# scaffold: a weak fan of triangles in the mouth and eye openings, so that upper and lower rims never overlap
he = np.vstack([ui[:, [i, (i + 1) % 4]] for i in range(4)]); ky = np.sort(he, 1); _, inv, cnt = np.unique(ky, axis=0, return_inverse=True, return_counts=True); be = he[cnt[inv.ravel()] == 1]; nx = dict(be.tolist()); loops = []; left = set(nx)
while left:
    s0 = left.pop(); lp = [s0]
    while nx[lp[-1]] != s0: lp.append(nx[lp[-1]]); left.discard(lp[-1])
    loops.append(lp)
loops.sort(key=len, reverse=True); print("boundary loops", [len(l) for l in loops])
for lp, asp in zip([l for l in loops if 20 < len(l) < 120][-3:], (.5, .5, .5)):
    lp = lp[::-1]; Lp = P[lp]; seg = np.linalg.norm(np.roll(Lp, -1, 0) - Lp, axis=1); per = seg.sum(); xs = Lp[:, 0]; xm = (xs.max() + xs.min()) / 2; hw = (xs.max() - xs.min()) / 2
    zz = Lp[:, 2] - np.interp(xs, [xs.min(), xs.max()], [Lp[xs.argmin(), 2], Lp[xs.argmax(), 2]]); up = np.zeros(len(lp), bool); i0, i1 = xs.argmin(), xs.argmax(); k = i0
    arc = np.arange(len(lp)); order = (arc - i0) % len(lp); up = order < (i1 - i0) % len(lp); uz = uv0[lp][:, 1]; up = up if uz[up].mean() > uz[~up].mean() else ~up
    cx = (xs - xm) / hw; R2 = np.c_[(xs - xm) * 1.0, np.where(up, 1, -1) * np.sqrt(np.clip(1 - cx ** 2, 0, 1)) * hw * asp * .55 + np.where(up, 1, -1) * 1e-4]
    ci = len(uv0); uv0 = np.vstack([uv0, uv0[lp].mean(0)]); P = np.vstack([P, Lp.mean(0)]); nxt = np.roll(np.arange(len(lp)), -1); ft = np.stack([np.full(len(lp), ci), np.array(lp), np.array(lp)[nxt]], 1)
    d2 = np.stack([R2, R2[nxt]], -1); de = np.linalg.det(d2); good = np.abs(de) > 1e-9; sgn = np.sign(np.median(de)); d2[:, 0] *= sgn; de = np.linalg.det(d2); ok = de > 1e-9
    t = np.vstack([t, ft[ok]]); Di = np.concatenate([Di, np.linalg.inv(d2[ok])]); w = np.r_[w, np.full(ok.sum(), .002)]; print("scaffold", len(lp), "fan", ok.sum(), "x", xm)
n0, n = n, len(uv0)
sg = np.sign(np.median(np.linalg.det(np.stack([uv0[t[:, 1]] - uv0[t[:, 0]], uv0[t[:, 2]] - uv0[t[:, 0]]], -1)))); print("orientation", sg)
nf_ = len(A)
if sg < 0: uv0[:, 0] *= -1
tt = torch.tensor(t); Dt = torch.tensor(Di); wt = torch.tensor(w)
def en(u):
    J = torch.stack([u[tt[:, 1]] - u[tt[:, 0]], u[tt[:, 2]] - u[tt[:, 0]]], -1) @ Dt; de = torch.linalg.det(J)
    if (de <= 0).any(): return None, de
    f = (J ** 2).sum((1, 2)); return (wt * (f + f / de ** 2)).sum(), de
u = torch.tensor(uv0 * 1.5, requires_grad=True); e, de = en(u); print("start flips", int((de <= 0).sum()), None if e is None else float(e))
if e is None: raise SystemExit("flipped start")
import scipy.sparse as sp; from scipy.sparse.linalg import splu
E = np.unique(np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1), axis=0); M = sp.coo_matrix((np.r_[np.ones(len(E)), -np.ones(len(E))], (np.r_[np.arange(len(E))] .repeat(1).tolist() * 2, np.r_[E[:, 0], E[:, 1]])), shape=(len(E), n)).tocsr()
pre = splu((M.T @ M + 1e-4 * sp.eye(n)).tocsc())          # Sobolev-preconditioned descent with L-BFGS memory on top
S, Y = [], []; last = None; ev = float(e)
for it in range(1500):
    g = torch.autograd.grad(e, u)[0].numpy(); q_ = g.copy(); al = []
    if last is not None:
        s_, y_ = u.detach().numpy() - last[0], g - last[1]
        if (s_ * y_).sum() > 1e-14: S.append(s_); Y.append(y_); S, Y = S[-12:], Y[-12:]
    for s_, y_ in zip(S[::-1], Y[::-1]):
        a_ = (s_ * q_).sum() / (s_ * y_).sum(); al.append(a_); q_ -= a_ * y_
    z = pre.solve(q_)
    if S: z *= (S[-1] * Y[-1]).sum() / (Y[-1] * pre.solve(Y[-1])).sum()
    for s_, y_, a_ in zip(S, Y, al[::-1]): z += s_ * (a_ - (y_ * z).sum() / (s_ * y_).sum())
    st = 1.0; last = (u.detach().numpy().copy(), g); sl = (g * z).sum()
    if sl <= 0: z, S, Y, sl = pre.solve(g), [], [], (g * pre.solve(g)).sum()
    while st > 1e-12:
        u2 = torch.tensor(last[0] - st * z, requires_grad=True); e2, _ = en(u2)
        if e2 is not None and float(e2) <= float(e) - 1e-4 * st * sl: break
        st *= .5
    else: break
    dn = float(e) - float(e2); u, e = u2, e2
    if it % 200 == 0: print(it, float(e), st)
    if dn < 1e-9 and it > 50: break
u = u.detach().numpy(); print("final", float(e), "ideal", 4 * w.sum())
t = t[:nf_]; J = np.stack([u[t[:, 1]] - u[t[:, 0]], u[t[:, 2]] - u[t[:, 0]]], -1) @ (Di[:nf_] * size[:, None, None]); sv = np.linalg.svd(J, compute_uv=False)
# upright + centred
fr = (np.abs(P[:, 0]) < 2e-4) & (P[:, 1] < -.08); d2 = [np.polyfit(P[fr][:, 2], u[fr][:, i], 1)[0] for i in (0, 1)]; a = np.arctan2(d2[0], d2[1]); u = u @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]).T
u[:, 0] -= u[fr][:, 0].mean(); u = (u); lo, hi = u.min(0), u.max(0); half = max(-lo[0], hi[0]); sc = .994 / max(2 * half, hi[1] - lo[1])
print("extent m", hi - lo, "px/cm at 4096: face", 4096 * sc * np.median(sv[face > .9]) / 100, "scalp", 4096 * sc * np.median(sv[face < .1]) / 100, "stretch max/min face p95", np.percentile(sv[face > .9][:, 0] / sv[face > .9][:, 1], 95))
u = (u - [0, (lo[1] + hi[1]) / 2]) * sc + .5; huv = u[ui]
# body layout: hands x2, torso and limbs x0.58, feet x0.75
T = np.load(K.BASE + "/topo.npz"); F, uv = T["F"], T["uv"]; k = (F < 13380).all(1); F, uv = F[k], uv[k]; isl = np.load(K.CACHE + "/isl.npz")["isl"]
out = np.zeros_like(uv); mat = np.where(isl == 1, 0, np.where(isl == 2, 2, np.where((isl == 3) | (isl == 4), 2, 1)))
assert (F[isl == 1] == fs).all(); out[isl == 1] = huv
def place(i, x0, y0, wd):
    m = isl == i; p = uv[m]; lo, hi = p.reshape(-1, 2).min(0), p.reshape(-1, 2).max(0); s = wd / (hi[0] - lo[0]); out[m] = (p - lo) * s + [x0, y0]; print("island", i, "size", (hi - lo) * s, "scale", s)
place(5, .005, .005, .485); place(6, .51, .005, .485)
m = isl == 0; p = uv[m].reshape(-1, 2); print("body box", p.min(0), p.max(0)); place(0, .005, .50, .44); place(7, .52, .52, .22); place(8, .76, .52, .22)
place(2, .0, .0, .6); place(3, .62, .0, .18); place(4, .82, .0, .18)
np.savez_compressed(K.CACHE + "/uv.npz", F=F, uv=out, mat=mat, isl=isl)
from PIL import Image, ImageDraw
im = Image.new("RGB", (2000, 1000)); dr = ImageDraw.Draw(im)
for f, m in zip(out, mat):
    if m < 2: dr.polygon([(m * 1000 + x * 1000, 1000 - y * 1000) for x, y in f], outline=(200, 200, 200))
im.save(K.CACHE + "/uv.png")
