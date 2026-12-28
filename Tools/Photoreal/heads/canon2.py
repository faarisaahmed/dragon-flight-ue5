"""Step 4b: the scan photograph as clean skin, once for everybody.  venv python canon2.py
canon/low.npy   1024, linear RGB, colour below 3 mm with brows, stubble and eye openings filled in from the skin around them
canon/det.npy   4096, log colour detail above 3 mm (pores, tiny vessels, crossed skin lines); hairy or badly projected places are re-synthesised from clean cheek and forehead
canon/fine.npy  4096, relief below 1.1 mm in metres, treated the same way;  canon/mid.npy  its 1.1-4.5 mm part without the photographed man's forehead creases"""
import numpy as np, common as K, geo as G, masks as MK, tx as X_
from PIL import Image
mp = MK.Maps(4096); R = MK.regions(mp); X, Y, Z, sx = mp.X, mp.Y, mp.Z, mp.sx; rng = np.random.default_rng(3); px = mp.px; M = mp.M
al = np.maximum(np.load(MK.CN + "lps_albedo.npy").astype("f4"), .004); h = np.load(MK.CN + "lps_h.npy"); al = G.fill(al, M); h = G.fill(h, M)
eye = MK.sm(1.75, 1.45, R["eyer"]) * (Y < -.09); brow = X_.blur((R["brow"] > .02).astype("f4"), 10) > .02; lips = R["lips"] > .3
flat = (Z > 1.70) & (Z < 1.738) & (sx < .040) & (Y < -.09); chk = (sx > .026) & (sx < .060) & (Z > 1.622) & (Z < 1.648) & (Y < -.085) & (sx * 1.0 > .026) & (R["beard"] < .02) & (R["eyer"] > 2.0)
lines = (Z > 1.684) & (Z < 1.7065) & (sx < .055) & (Y < -.085); ok = M & (flat | chk) & (R["beard"] < .02) & ~lines
bad = np.maximum.reduce([R["beard"], brow * 1., eye, MK.sm(-.045, -.03, Y), MK.sm(1.738, 1.745, Z), MK.sm(1.535, 1.52, Z)]).clip(0, 1); bad = np.maximum(bad, 1. * ~M); bad = np.clip(X_.blur(bad.astype("f4"), 6) * 1.3, 0, 1); bad = bad * (1 - R["lips"]) * (1 - R["ear"] * .8)
la = np.log(al); w = (1 - np.clip(np.maximum(np.maximum(bad * (1 - MK.sm(1.738, 1.745, Z) * (R["beard"] < .01)), eye), brow), 0, 1)) * (1 - R["lips"]) + 1e-3
low = X_.blur(la, .0030 * px, np.maximum((1 - R["lips"]) * (1 - eye) * (1 - brow), 1e-3)); D = la - X_.blur(la, .0030 * px)
out = np.abs(D[ok]).std(0); print("detail sigma", D[ok].std(0), "ok share", ok.mean()); print("cheek", (M & chk).mean(), "flat", (M & flat).mean()); spot = np.clip(X_.blur((np.abs(D).max(-1) > 3.2 * D[ok].std()).astype("f4"), 5) * 6, 0, 1) * (1 - R["lips"])
okc = ok & (spot < .05); DQ = X_.quilt(D, okc, 4096, rng, 136, 5.); q = np.clip(np.maximum(bad, spot), 0, 1)[..., None]; q = q * (1 - .0); D2 = D * np.sqrt(1 - q) + DQ * np.sqrt(q); np.save(MK.CN + "det.npy", D2.astype("f2"))
# colour below 3 mm: masked, wide fill under hair
dil = lambda m, mm: (X_.blur((m > .02).astype("f4"), mm * px / 1000) > .04).astype("f4")
wl = np.clip(1 - np.maximum.reduce([dil(R["beard"], 4.), eye, dil(brow * 1., 3.), dil(R["lips"], 4.), spot, MK.sm(1.60, 1.59, Z) * (Y < -.03)]), 0, 1) * M; stops = [(np.exp(-0. ) , .004), (1, .012), (1, .035)]; med = np.median(la[(wl > .9) & (Y < -.07)], 0); L0 = np.broadcast_to(med, la.shape).astype("f4"); print("median skin", np.exp(med))
for s_, t_ in ((.035, .18), (.012, .3), (.004, .55)): c = X_.blur(wl.astype("f4"), s_ * px); k = MK.sm(.02, t_, c)[..., None]; L0 = L0 * (1 - k) + X_.blur(la * wl[..., None], s_ * px) / np.maximum(c, 1e-4)[..., None] * k
np.save(MK.CN + "low.npy", np.exp(L0).reshape(1024, 4, 1024, 4, 3).mean((1, 3)).astype("f4"))
fine = h - X_.blur(h, .0011 * px); mid = X_.blur(h, .0011 * px) - X_.blur(h, .0045 * px); bh = np.maximum.reduce([brow * 1., eye, MK.sm(-.045, -.03, Y), 1. * ~M]); ln = MK.sm(1.684, 1.687, Z) * MK.sm(1.7075, 1.7045, Z) * MK.sm(.060, .052, sx) * (Y < -.08); bh = np.clip(np.clip(X_.blur(np.maximum(bh, ln).astype("f4"), 8), 0, 1) * (1 - R["ear"]) * (1 - R["lips"]), 0, 1)
okh = ok & (np.abs(fine) < 1.4e-4); FQ = X_.quilt(fine, okh, 4096, rng, 136, 5.); print("fine sigma um", fine[ok].std() * 1e6, FQ.std() * 1e6); fine = fine * np.sqrt(1 - bh) + FQ * np.sqrt(bh); mid = mid * (1 - bh) * (1 - R["ear"])
np.save(MK.CN + "fine.npy", fine.astype("f4")); np.save(MK.CN + "mid.npy", mid.astype("f4"))
v = np.exp(np.log(np.load(MK.CN + "low.npy")).repeat(4, 0).repeat(4, 1) + D2); Image.fromarray((MK.srgb(v).clip(0, 1) * 255).astype("u1")).save(K.CACHE + "/clean.jpg", quality=95); print("canon2 done")
