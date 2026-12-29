"""Step 2 (system-independent python): cut, sew and drape the garments of one person. Output: _cache/outfits/drape/<id>.npz

  bl.py --cmd Data/Photoreal/_cache/outfits/venv/bin/python Tools/Photoreal/outfits/drape.py <id> [<id>...]
"""
import os
import sys
import time

import numpy as np

np.seterr(all="ignore")
from scipy.spatial import ConvexHull, cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from body import CACHE, Body, lbs, lbs_n, subdivide, unlbs, vnormals  # noqa: E402
from cloth import Cloth  # noqa: E402
from pattern import Garment, arc, limb_place, tube_place  # noqa: E402

ARMK = ("upperarm", "lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")
UP = np.array([0, 0, 1.0])


class Dresser:
    def __init__(self, cid, k_drape=0.8):
        self.B = B = Body(cid)
        self.k = k_drape
        co, F, (W,) = subdivide(B.co, B.tri, (B.W,))
        # smooth normals of the subdivided surface
        self.co, self.F, self.W = co, F, W / W.sum(1, keepdims=True)
        self.no = vnormals(co, F)
        self.dom = np.argmax(B.W, 1)
        self.is_arm = np.array([any(k in b for k in ARMK) for b in B.bones])
        self.k0 = -0.75   # arms lifted a little while the garment is sewn round the body
        self._j = B.world(B.drape_loc(self.k0))[:, :3, 3]
        self.layers = []
        self.keep = np.ones(len(self.co), bool)
        self._c = {}
        self.garments = {}

    def use_real_head(self):
        """Above the collar the finished head (heads/) replaces the stand-in's in the collision cloud."""
        f = os.path.join(CACHE, "heads", self.B.id + ".npz")
        if not os.path.exists(f):
            return
        z = np.load(f)
        x, F = z["body.x"].astype(float), z["body.F"].astype(np.int64)
        zc = self.B.H("neck_01")[2] + 0.03
        m = (x[:, 2] > zc) & (np.hypot(x[:, 0], x[:, 1] + 0.05) < 0.17)
        n = vnormals(x, F)[m]
        hm = (self.co[:, 2] > zc) & (np.hypot(self.co[:, 0], self.co[:, 1] + 0.05) < 0.17)
        d, i = cKDTree(self.co).query(x[m], k=4)
        w = 1 / (d + 0.003); w /= w.sum(1, keepdims=True)
        W = np.einsum("nk,nkb->nb", w, self.W[i])
        self.co, self.no, self.W = np.vstack([self.co[~hm], x[m]]), np.vstack([self.no[~hm], n]), np.vstack([self.W[~hm], W])
        self.keep = np.ones(len(self.co), bool)
        self._c = {}

    def J(self, b):
        """Joint position in the sewing pose."""
        return self._j[self.B.bi[b]]

    def cloud(self, k):
        """Body collision cloud with the arms k of the way to the drape pose."""
        k = round(float(k), 4)
        if k not in self._c:
            S = self.B.skinmats(self.B.drape_loc(k))
            if len(self._c) > 4:
                self._c.clear()
            self._c[k] = (lbs(S, self.W, self.co), lbs_n(S, self.W, self.no))
        return self._c[k]

    # ---- finished garments as collision layers, skinned so the arms can still move
    def layers_at(self, k):
        k = round(float(k), 4)
        S = self.B.skinmats(self.B.drape_loc(k))
        P, N = self.cloud(k)
        P, N = P[self.keep], N[self.keep]
        for l in self.layers:
            P = np.vstack([P, lbs(S, l["W"][l["keep"]], l["bind"][l["keep"]])])
            N = np.vstack([N, lbs_n(S, l["W"][l["keep"]], l["bn"][l["keep"]])])
        return P, N

    def add_layer(self, name, x, F, W, collide=True):
        """x in the drape pose. Points of lower layers right under this cloth stop colliding (nothing may slip in between)."""
        S = self.B.skinmats(self.B.drape_loc(self.k))
        N = vnormals(x, F)
        bind = unlbs(S, W, x)
        if collide:
            t = cKDTree(x)
            P, NP = self.cloud(self.k)
            sets = [(P, NP, self.keep)] + [(l["x"], l["n"], l["keep"]) for l in self.layers]
            for p, n, keep in sets:
                d, i = t.query(p, distance_upper_bound=0.05)
                ok = np.isfinite(d)
                q = x[i[ok]] - p[ok]
                h = (q * n[ok]).sum(1)
                tang = np.sqrt(np.maximum((q ** 2).sum(1) - h ** 2, 0))
                kill = (h > -0.002) & (tang < 0.013)
                keep[np.nonzero(ok)[0][kill]] = False
            self.layers.append(dict(name=name, x=x, n=N, W=W, bind=bind, bn=vnormals(bind, F), keep=np.ones(len(x), bool), dom=np.argmax(W, 1)))
        return bind

    def outer_cloud(self, arms=True):
        P, _ = self.cloud(self.k)
        d = np.argmax(self.W, 1)
        out = [P[self.keep & (arms | ~self.is_arm[d])]]
        for l in self.layers:
            out.append(l["x"][l["keep"] & (arms | ~self.is_arm[l["dom"]])])
        return np.vstack(out)

    def torso_cloud(self):
        return self.outer_cloud(arms=False)

    # ---- skin weights
    def weights(self, x, F, kind, smooth=30, panel=None):
        """kind: per vertex array of 'torso' | 'sleeve' | 'head' | 'any' | 'leg'. Positions in the drape pose."""
        B, L = self.B, self.B.L
        P, _ = self.cloud(self.k)
        d = np.argmax(self.W, 1)
        nb = len(B.bones)
        Wb = self.W.copy()
        for s_ in "lr":   # fingers count as the hand
            for b in B.bones:
                if b.endswith("_" + s_) and any(b.startswith(f) for f in ("index", "middle", "ring", "pinky", "thumb")):
                    Wb[:, B.bi["hand_" + s_]] += Wb[:, B.bi[b]]
                    Wb[:, B.bi[b]] = 0
        name = np.array(B.bones)[d]
        arm = self.is_arm[d]
        leg = np.array([n.split("_")[0] in ("thigh", "calf", "foot", "ball") for n in name])
        sets = {"torso": ~arm, "sleeve": arm | np.char.startswith(name, "clavicle"), "any": np.ones(len(P), bool), "head": np.isin(name, ["head", "neck_01", "spine_03"]) | np.char.startswith(name, "clavicle"),
                "leg": leg, "up": ~leg}
        out = np.zeros((len(x), nb))

        def near(m, q, k=10):
            ids = np.nonzero(m)[0]
            dd, ii = cKDTree(P[ids]).query(q, k=k, workers=4)
            w = 1 / (dd + 0.004) ** 2
            w /= w.sum(1, keepdims=True)
            return np.einsum("nk,nkb->nb", w, Wb[ids][ii])
        for k in np.unique(kind):
            m = kind == k
            if k == "torso":
                hi = near(sets["any"], x[m])
                lo = near(sets["torso"], x[m])
                z0 = L["shoulder_z"] - 0.15
                a = np.clip((x[m][:, 2] - z0) / 0.09, 0, 1)[:, None]
                out[m] = lo * (1 - a) + hi * a
            elif k == "sleeve":
                m2 = [(kind == k) & (np.sign(x[:, 0]) == sg) for sg in (1, -1)]
                for mm, sfx in zip(m2, ("_l", "_r")):
                    if mm.any():
                        side = np.char.endswith(name, sfx)
                        out[mm] = near(sets["sleeve"] & side, x[mm])
            elif k == "leg":
                for sg, sfx in ((1, "_l"), (-1, "_r")):
                    mm = m & (np.sign(x[:, 0]) == sg)
                    if mm.any():
                        out[mm] = near(leg & np.char.endswith(name, sfx), x[mm])
            else:
                out[m] = near(sets[str(k)], x[m])
        skirt = np.isin(kind, ["torso"]) & (x[:, 2] < L["waist_z"] + 0.03)
        if skirt.any():
            out[skirt] = self.skirt_weights(x[skirt], out[skirt])
        if not np.isin(kind, ["head"]).any():        # clothes on the body never follow the head
            out[:, B.bi["neck_01"]] += out[:, B.bi["head"]] * 0.6
            out[:, B.bi["spine_03"]] += out[:, B.bi["head"]] * 0.4
            out[:, B.bi["head"]] = 0
        from scipy.sparse import coo_matrix, diags
        e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        e = np.concatenate([e, e[:, ::-1]])
        A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(x), len(x))).tocsr()
        A.data[:] = 1
        A = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
        for _ in range(smooth):
            out = 0.4 * out + 0.6 * (A @ out)
        return self.top4(out)

    @staticmethod
    def top4(W):
        i = np.argsort(-W, 1)[:, :4]
        o = np.zeros_like(W)
        np.put_along_axis(o, i, np.take_along_axis(W, i, 1), 1)
        o[o < 0.004] = 0
        return o / np.maximum(o.sum(1, keepdims=True), 1e-9)

    def skirt_weights(self, x, W, thigh=(0.93, 0.72), shin=(0.20, 0.5), hang=0.4):
        """Closed skirts without bones: both legs share the cloth smoothly across its width, so no crease opens between them."""
        B, L = self.B, self.B.L
        st = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
        z = x[:, 2]
        s = np.clip((L["waist_z"] - z) / max(L["waist_z"] - L["knee_z"], 0.1), 0, 1) ** 0.6
        sf = st(L["hip_z"] + 0.01, L["hip_z"] - 0.16, z)
        cs = st(L["knee_z"] + 0.04, L["knee_z"] - 0.2, z)
        xw = max(abs(B.H("thigh_l")[0]) * 1.7, 0.12)
        out = np.zeros_like(W)
        tot, fol = np.zeros(len(x)), {}
        for sd, sx in (("l", 1), ("r", -1)):
            a = st(-xw, xw, x[:, 0] * sx)
            h0, k0 = B.H(f"thigh_{sd}"), B.H(f"calf_{sd}")
            t = np.clip((h0[2] - z) / max(h0[2] - k0[2], 0.1), 0, 1.3)
            yc = h0[1] + (k0[1] - h0[1]) * t
            f = st(-0.04, 0.06, yc - x[:, 1])
            wt = (thigh[1] + (thigh[0] - thigh[1]) * f) * sf * a
            wc = (shin[1] + (shin[0] - shin[1]) * f) * cs * a
            fol[sd] = (wt, wc)
            tot += wt + wc
        k = np.maximum(tot, 1.0)
        rem = np.clip(1 - tot / k, 0, 1)
        hs = hang * s * (1 - cs) + cs
        for sd in "lr":
            out[:, B.bi[f"thigh_{sd}"]] = fol[sd][0] / k + rem * hs * 0.5
            out[:, B.bi[f"calf_{sd}"]] = fol[sd][1] / k
        out[:, B.bi["pelvis"]] = rem * (1 - hs)
        a = st(L["hip_z"] - 0.02, L["waist_z"], z)[:, None]
        return out * (1 - a) + W * a

    def hull(self, z, arms=False, cloud=None, slab=0.012, n=96, off=0.0, cen=None):
        """Polar radius of the convex hull of the torso (or a given cloud) at height z."""
        P = cloud if cloud is not None else self.B.co[~self.is_arm[self.dom]] if not arms else self.B.co
        q = P[np.abs(P[:, 2] - z) < slab][:, :2]
        q = q[ConvexHull(q).vertices]
        c = q.mean(0) if cen is None else np.asarray(cen)
        d = np.linspace(0, 2 * np.pi, n, endpoint=False)
        u = np.stack([np.cos(d), np.sin(d)], 1)
        a, b = q - c, np.roll(q, -1, 0) - c
        R = np.full(n, 1e9)
        for i in range(n):
            e = b - a
            den = u[i, 0] * e[:, 1] - u[i, 1] * e[:, 0]
            t = (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / np.where(np.abs(den) < 1e-12, 1e-12, den)
            s = (a[:, 0] * u[i, 1] - a[:, 1] * u[i, 0]) / np.where(np.abs(den) < 1e-12, 1e-12, den)
            ok = (t > 0) & (s >= -1e-6) & (s <= 1 + 1e-6)
            R[i] = t[ok].max() if ok.any() else np.linalg.norm(a, axis=1).mean()
        return c, R + off, np.linalg.norm(q - np.roll(q, -1, 0), axis=1).sum()


def tunic(D, hem_z, ease=0.22, gore=0.46, sleeve_wrist=0.23, sleeve_extra=0.05, h=0.0085, neck=0.07, neck_front=0.08, slit=0.0, gore_top=None, ah=0.235, drop=0.02, shoulder_up=0.02, lift=0.07, out=0.0, split=(0.0, 0.0), slit_x=0.0):
    """A T-cut tunic: front, back, two sleeves, two side gores. Dimensions follow the wearer."""
    B, L = D.B, D.B.L
    _, _, chest = D.hull(L["chest_z"] + 0.06)
    _, _, hips = D.hull(L["hip_z"])
    w = (max(chest, hips - 0.12) + ease) / 4
    top = L["shoulder_z"] + shoulder_up + 0.045
    H = top - hem_z
    ya = H - ah
    yg = (gore_top or (L["waist_z"] - 0.02)) - hem_z
    g = Garment(h)
    y0f = B.co[np.abs(B.co[:, 0]) < w][:, 1]
    tors = B.co[~D.is_arm[D.dom] & (B.co[:, 2] < L["neck_z"] - 0.03) & (B.co[:, 2] > L["knee_z"])]
    yf, yb = tors[:, 1].min() - 0.03 - out, tors[:, 1].max() + 0.03 + out

    def body_panel(sgn, nf):
        nk = neck
        neckline = np.concatenate([arc((nk, H), (0, H - nf), nf * 0.28)[:-1], arc((0, H - nf), (-nk, H), nf * 0.28)])
        if slit and sgn > 0:
            s = slit
            neckline = np.concatenate([arc((nk, H), (0.004, H - nf), nf * 0.28), [(0.0, H - nf - s)], arc((-0.004, H - nf), (-nk, H), nf * 0.28)])
        sp = split[0 if sgn > 0 else 1]
        hem = [(-w, 0), (w, 0)] if not sp else [(-w, 0), (-0.006, 0), (0.0, sp), (0.006, 0), (w, 0)]
        return [("hem", hem), ("gore_l", [(w, 0), (w, yg)]), ("side_l", [(w, yg), (w, ya)]), ("arm_l", [(w, ya), (w, H - drop)]),
                ("sh_l", [(w, H - drop), (nk, H)]), ("neck", neckline), ("sh_r", [(-nk, H), (-w, H - drop)]), ("arm_r", [(-w, H - drop), (-w, ya)]),
                ("side_r", [(-w, ya), (-w, yg)]), ("gore_r", [(-w, yg), (-w, 0)])]
    g.panel("front", body_panel(1, neck_front), lambda q: np.stack([q[:, 0], np.full(len(q), yf), q[:, 1] + hem_z + lift], 1))
    g.panel("back", body_panel(-1, 0.018), lambda q: np.stack([-q[:, 0], np.full(len(q), yb), q[:, 1] + hem_z + lift], 1))
    g.sew(("front", "sh_l"), ("back", "sh_r"))
    g.sew(("front", "sh_r"), ("back", "sh_l"))
    ym = 0.5 * (yf + yb)
    for s, sx in (("l", 1), ("r", -1)):
        o = "r" if s == "l" else "l"
        g.sew(("front", f"side_{s}"), ("back", f"side_{o}"))
        # sleeve
        a, e, wr = D.J(f"upperarm_{s}"), D.J(f"lowerarm_{s}"), D.J(f"hand_{s}")
        arm = np.linalg.norm(e - a) + np.linalg.norm(wr - e)
        SL = arm - (w - abs(a[0])) + sleeve_extra
        Wt, Ww = 2 * (ah - drop), sleeve_wrist
        d = (e - a) / np.linalg.norm(e - a)
        c0 = a + d * 0.06
        # follow the slightly bent arm: place on a straight cone, wide enough for both bones
        dd = (wr - a) / np.linalg.norm(wr - a)
        c0 = a + dd * 0.05 + (e - (a + dd * ((e - a) @ dd))) * 0.6
        front_u = sx
        g.panel(f"sleeve_{s}", [("top_a", [(-Wt / 2, 0), (0, 0)]), ("top_b", [(0, 0), (Wt / 2, 0)]), ("seam_b", [(Wt / 2, 0), (Ww / 2, SL)]),
                                ("cuff", [(Ww / 2, SL), (-Ww / 2, SL)]), ("seam_a", [(-Ww / 2, SL), (-Wt / 2, 0)])],
                limb_place([a, e, wr], Wt / 2 / np.pi + out * 0.5, max(Ww / 2 / np.pi, 0.043) + out * 0.7, UP, (0, -1.0 * sx, 0), SL, v0=w - abs(a[0]) + 0.01))
        # left: u > 0 is the front half; right: u > 0 is the back half
        fr, bk = ("top_b", "top_a") if sx > 0 else ("top_a", "top_b")
        g.sew(("front", f"arm_{s}"), (f"sleeve_{s}", fr))
        g.sew(("back", f"arm_{o}"), (f"sleeve_{s}", bk))
        g.sew((f"sleeve_{s}", "seam_a"), (f"sleeve_{s}", "seam_b"))
        # gore
        ap = np.sqrt(yg ** 2 - (gore / 2) ** 2)
        g.panel(f"gore_{s}", [("hem", arc((-gore / 2, yg - ap), (gore / 2, yg - ap), -(yg - ap))), ("b", [(gore / 2, yg - ap), (0, yg)]), ("a", [(0, yg), (-gore / 2, yg - ap)])],
                (lambda sx: lambda q: np.stack([np.full(len(q), sx * (w + 0.02 + out * 0.5)), ym + sx * q[:, 0], q[:, 1] + hem_z + lift], 1))(sx))
        fg, bg = ("a", "b") if sx > 0 else ("b", "a")
        g.sew(("front", f"gore_{s}"), (f"gore_{s}", fg))
        g.sew(("back", f"gore_{o}"), (f"gore_{s}", bg))
    g.w, g.H, g.hem_z = w, H, hem_z
    return g.build()


def jerkin(D, hem_z, h=0.0095, ease=0.10):
    """Walrus-hide jerkin: front, back and two side panels, laced down the four sides; deep armholes, no sleeves."""
    B, L = D.B, D.B.L
    _, _, ch = D.hull(L["chest_z"] + 0.06, cloud=D.torso_cloud())
    _, _, hp = D.hull(L["hip_z"] + 0.02, cloud=D.torso_cloud())
    per = max(ch, hp - 0.05) + ease
    side = 0.15
    w = (per - 2 * side) / 4
    top = L["shoulder_z"] + 0.075
    H = top - hem_z
    sh = min(0.195, abs(B.H("upperarm_l")[0]) + 0.005)     # shoulder point
    ya = H - 0.27
    g = Garment(h)
    T = D.torso_cloud()
    T = T[(T[:, 2] > hem_z) & (T[:, 2] < L["neck_z"] - 0.05)]
    yf, yb = T[:, 1].min() - 0.03, T[:, 1].max() + 0.03

    def bp(nf, nk, dip):
        neck = np.concatenate([arc((nk, H), (0, H - nf), nf * 0.3)[:-1], arc((0, H - nf), (-nk, H), nf * 0.3)])
        hem = np.stack([np.linspace(-w, w, 40), -dip * np.cos(np.linspace(-np.pi / 2, np.pi / 2, 40))], 1)
        return [("hem", hem), ("side_l", [(w, 0), (w, ya)]), ("arm_l", arc((w, ya), (sh, H - 0.03), 0.045)), ("sh_l", [(sh, H - 0.03), (nk, H)]), ("neck", neck),
                ("sh_r", [(-nk, H), (-sh, H - 0.03)]), ("arm_r", arc((-sh, H - 0.03), (-w, ya), 0.045)), ("side_r", [(-w, ya), (-w, 0)])]
    lift = 0.06
    g.panel("front", bp(0.11, 0.088, 0.05), lambda q: np.stack([q[:, 0], np.full(len(q), yf), q[:, 1] + hem_z + lift], 1))
    g.panel("back", bp(0.02, 0.088, 0.03), lambda q: np.stack([-q[:, 0], np.full(len(q), yb), q[:, 1] + hem_z + lift], 1))
    g.sew(("front", "sh_l"), ("back", "sh_r")); g.sew(("front", "sh_r"), ("back", "sh_l"))
    ym, xs = 0.5 * (yf + yb), abs(T[:, 0]).max() + 0.03
    for s, sx in (("l", 1), ("r", -1)):
        o = "r" if s == "l" else "l"
        g.panel(f"side_{s}", [("hem", [(-side / 2, 0), (side / 2, 0)]), ("b", [(side / 2, 0), (side / 2, ya)]), ("arm", arc((side / 2, ya), (-side / 2, ya), -0.03)), ("a", [(-side / 2, ya), (-side / 2, 0)])],
                (lambda sx: lambda q: np.stack([np.full(len(q), sx * xs), ym + sx * q[:, 0], q[:, 1] + hem_z + lift], 1))(sx))
        fg, bg = ("a", "b") if sx > 0 else ("b", "a")
        g.sew(("front", f"side_{s}"), (f"side_{s}", fg), gap=0.011, kind="lace")
        g.sew(("back", f"side_{o}"), (f"side_{s}", bg), gap=0.011, kind="lace")
    return g.build()


def hood(D, h=0.0085, cape=0.27, room=0.055, chin=0.075):
    """Sealskin hood: two side pieces meeting in the falcon crest seam, on a shoulder capelet cut as two fans."""
    B, L = D.B, D.B.L
    co = B.co[B.co[:, 2] > L["neck_z"] - 0.02]
    hd = co[co[:, 2] > L["head_z"] + 0.02]
    yf, yb = L["nose_y"], hd[:, 1].max()
    zt = L["top"] + 0.012
    zn = L["neck_z"] - 0.012                          # neck line of the hood
    fr = B.co[(np.abs(B.co[:, 0]) < 0.02) & (B.co[:, 1] < -0.05)]
    brow_z = L["nose_z"] + 0.075
    # side profile in (forward = -y, z), counter-clockwise seen from the wearer's left (+x): forward is to the left
    P = lambda y, z: (y, z - zn)
    opening_y = yf + 0.055                           # the face opening lies at the temples
    hw = np.abs(hd[:, 0]).max() + 0.018
    nf, nb = -0.105, 0.085                           # neck line front and back (y)
    back = np.array([P(nb, zn), P(yb - 0.012, zn + 0.05), P(yb + room * 0.7, zn + 0.13), P(yb + room, L["nose_z"] + 0.02), P(yb + room * 0.55, L["top"] - 0.055), P(yb - 0.05, zt + 0.012), P(-0.05, zt + 0.02), P(opening_y + 0.004, brow_z + 0.055)])
    from scipy.interpolate import splev, splprep
    tck, _ = splprep(back.T, s=0.0002)
    crest = np.stack(splev(np.linspace(0, 1, 80), tck), 1)
    face = np.array([crest[-1], P(opening_y - 0.004, brow_z + 0.02), P(opening_y + 0.004, L["nose_z"] - 0.01), P(opening_y - 0.006, L["chin_z"] + 0.01), P(yf + 0.040, L["chin_z"] - 0.034)])
    tck, _ = splprep(face.T, s=0.0001)
    face = np.stack(splev(np.linspace(0, 1, 40), tck), 1)
    face[0] = crest[-1]
    front = [face[-1], P(nf, zn)]
    neckl = [P(nf, zn), P(nb, zn)]
    g = Garment(h)
    ring = [("neck", neckl), ("crest", crest), ("face", face), ("front", front)]
    # left (+x): outside normal +x = Y x Z -> 2D (y, z) is right-handed as is
    g.panel("hood_l", ring, lambda q: np.stack([np.full(len(q), hw), q[:, 0], q[:, 1] + zn], 1))
    mir = [(n, np.asarray(e)[::-1] * [-1, 1]) for n, e in ring[::-1]]
    g.panel("hood_r", mir, lambda q: np.stack([np.full(len(q), -hw), -q[:, 0], q[:, 1] + zn], 1))
    g.sew(("hood_l", "crest"), ("hood_r", "crest")); g.sew(("hood_l", "front"), ("hood_r", "front"))
    return g.build()


def cape(D, h=0.0095, width=0.25):
    """The hood's shoulder cape: one closed fan of sealskin lying round the neck and over the shoulders."""
    B, L = D.B, D.B.L
    P0 = D.outer_cloud()
    zn = L["neck_z"] + 0.004
    N0 = B.co[(np.abs(B.co[:, 2] - zn) < 0.02) & ~D.is_arm[D.dom]]
    nk = N0[ConvexHull(N0[:, :2]).vertices][:, :2]
    c = 0.5 * (nk.min(0) + nk.max(0))
    nr = 0.5 * np.ptp(nk, axis=0) + 0.020                             # half axes of the neck ring
    q = P0[(P0[:, 2] > L["shoulder_z"] - 0.17) & (P0[:, 2] < L["shoulder_z"] - 0.10)][:, :2]
    per = ConvexHull(q).area + 0.16
    p0 = 2 * np.pi * np.sqrt((nr ** 2).mean())
    ang = min((per - p0) / width, 5.4)
    r1 = p0 / ang
    t = np.linspace(-ang / 2, ang / 2, 120)
    pt = lambda r, a: np.stack([r * np.sin(a), -r * np.cos(a)], 1)
    out, inn = pt(r1 + width, t), pt(r1, t)
    qr = 0.5 * np.ptp(q, axis=0)
    dr = np.linalg.norm(qr - nr) * 0.6

    def pl(p):
        r, a = np.linalg.norm(p, axis=1), np.arctan2(p[:, 0], -p[:, 1]) / ang * 2 * np.pi        # 0 = front, the seam at the back
        v = (r - r1) / width
        ax_ = nr + (np.array([0.215, 0.175]) - 0.0) * v[:, None] * [1.0, 0.95]
        return np.stack([c[0] + ax_[:, 0] * np.sin(a), c[1] - ax_[:, 1] * np.cos(a), zn + 0.02 - 0.075 * v - 0.05 * v ** 2 + 0.035 * np.sin(np.pi * np.clip(v, 0, 1))], 1)
    top = cKDTree(P0[:, :2])

    def pl2(p):                                                      # never starts inside a shoulder: laid down from above
        q = pl(p)
        i = top.query_ball_point(q[:, :2], 0.022)
        zz = np.array([P0[k, 2].max() if len(k) else -9 for k in i])
        v = np.clip((np.linalg.norm(p, axis=1) - r1) / 0.05, 0, 1)
        q[:, 2] = np.maximum(q[:, 2], np.where(zz < zn + 0.05, zz + 0.016, -9) * v + q[:, 2] * (1 - v))
        return q
    g = Garment(h)
    g.panel("cape", [("hem", out), ("b1", [out[-1], inn[-1]]), ("neck", inn[::-1]), ("b0", [inn[0], out[0]])], pl2)
    g.sew(("cape", "b1"), ("cape", "b0"))
    g.build()
    f = np.cross(g.X[g.F[:, 1]] - g.X[g.F[:, 0]], g.X[g.F[:, 2]] - g.X[g.F[:, 0]])
    if (f[:, 2]).sum() < 0:
        g.F = g.F[:, ::-1]
    g.pin_ids = g.edge[("cape", "neck")]
    g.pin_to = g.X[g.pin_ids] - [0, 0, 0.012]
    return g


def sheet(D, name, outline, place, h):
    g = Garment(h)
    g.panel(name, outline, place)
    return g.build()


def cloak(D, W=1.5, H=0.95, pin_u=0.33, pin=(-0.03, None), h=0.0105, skin=False, seed=3):
    """A cloth (or a sheepskin) thrown round the shoulders, two points of its upper edge drawn together on the breast."""
    B, L = D.B, D.B.L
    rng = np.random.default_rng(seed)
    if skin:   # a sheepskin's outline: neck flap, fore legs, waist, hind legs
        t = np.linspace(0, 1, 25)
        half = np.array([(W / 2 * a, -H * b) for a, b in [(0.42, -0.02), (0.72, 0.0), (0.98, 0.08), (1.0, 0.2), (0.86, 0.36), (0.8, 0.55), (0.86, 0.74), (0.92, 0.9), (0.76, 1.0), (0.5, 0.95), (0.22, 0.98), (0, 0.96)]])
        ring = np.concatenate([half * [-1, 1], half[::-1][1:]])
        from scipy.interpolate import splev, splprep
        tck, _ = splprep(ring.T, s=0.0005)
        ring = np.stack(splev(np.linspace(0, 1, 160), tck), 1)
        out = [("edge", ring), ("top", [ring[-1], ring[0]])]
    else:
        out = [("left", [(-W / 2, 0), (-W / 2, -H)]), ("hem", [(-W / 2, -H), (W / 2, -H)]), ("right", [(W / 2, -H), (W / 2, 0)]), ("top", [(W / 2, 0), (-W / 2, 0)])]
    R = max(0.31, W / 2 / 2.85)
    zt = L["shoulder_z"] + 0.17
    cy = -0.02
    # seen from outside (back), u -> +y side... the sheet's middle is at the back; right-handed: u x v = outside
    pl = lambda q: np.stack([-R * np.sin(q[:, 0] / R) * -1.0 * -1.0, cy + R * np.cos(q[:, 0] / R) * 0.9, zt + q[:, 1]], 1)
    g = sheet(D, "cloak", out, pl, h)
    top = g.X2[:, 1] > -0.03
    i = [int(np.argmin(np.hypot(g.X2[:, 0] - s * pin_u, g.X2[:, 1] + 0.012))) for s in (-1, 1)]
    zp = L["shoulder_z"] - 0.075
    P = D.outer_cloud()
    q = P[(np.abs(P[:, 0] - pin[0]) < 0.02) & (np.abs(P[:, 2] - zp) < 0.015)]
    yp = q[:, 1].min() - 0.012
    g.pin_ids, g.pin_to = np.array(i), np.array([[pin[0] + 0.006, yp, zp], [pin[0] - 0.006, yp - 0.004, zp]])
    # neighbours of the pinned points move along (a finger-wide gather held by the ring)
    ids, off = [], []
    for k, j in enumerate(i):
        n = np.nonzero(np.linalg.norm(g.X2 - g.X2[j], axis=1) < h * 1.7)[0]
        ids += list(n); off += [k] * len(n)
    g.pin_ids, g.pin_k = np.array(ids), np.array(off)
    return g


def kerchief(D, base=0.74, depth=0.47, h=0.0070):
    """A triangular cloth over the hair: its long edge across the forehead, the ends tied at the nape over the hanging point."""
    B, L = D.B, D.B.L
    rnd = 0.04
    out = [("front", [(base / 2, 0), (-base / 2, 0)]), ("l", [(-base / 2, 0), (-rnd, -depth)]), ("tip", [(-rnd, -depth), (rnd, -depth)]), ("r", [(rnd, -depth), (base / 2, 0)])]
    hd = B.co[B.co[:, 2] > L["head_z"] + 0.06]
    y0 = hd[:, 1].min() + 0.015
    zt = L["top"] + 0.03
    # u -> +x seen from above: x right, y up ... v = -depth is at the back (+y)
    pl = lambda q: np.stack([-q[:, 0] * 1.0, y0 - q[:, 1], zt - 0.35 * np.maximum(np.abs(q[:, 0]) - 0.1, 0) - 0.0 * q[:, 1]], 1)
    g = sheet(D, "kerchief", out, pl, h)
    return g


def apron(D, belt_z, w=0.5, H=0.6, h=0.009):
    out = [("hem", [(-w / 2, -H), (w / 2, -H)]), ("r", [(w / 2, -H), (w / 2, 0)]), ("top", [(w / 2, 0), (-w / 2, 0)]), ("l", [(-w / 2, 0), (-w / 2, -H)])]
    P = D.outer_cloud()
    cen, R, _ = D.hull(belt_z + 0.012, cloud=P[(np.abs(P[:, 2] - belt_z) < 0.05) & (np.abs(P[:, 0]) < 0.21)])
    n = len(R)

    def at(ang, off):
        a = np.mod(ang, 2 * np.pi) / (2 * np.pi) * n
        k = np.floor(a).astype(int)
        r = R[k % n] * (1 - (a - k)) + R[(k + 1) % n] * (a - k) + off
        return np.stack([cen[0] + r * np.cos(ang), cen[1] + r * np.sin(ang)], 1)
    span = 0.86   # the top is gathered to this share of the width
    rr = float(np.interp(1.5 * np.pi, np.linspace(0, 2 * np.pi, n, endpoint=False), R))

    def pl(q):
        t = np.clip(-q[:, 1] / H, 0, 1)
        xy = at(1.5 * np.pi + q[:, 0] * (span + (1 - span) * t) / (rr * 1.25), 0.008 + 0.16 * t)
        return np.column_stack([xy, belt_z + 0.015 + q[:, 1]])
    g = sheet(D, "apron", out, pl, h)
    g.pin_ids = np.nonzero(g.X2[:, 1] > -0.028)[0]
    g.pin_to = g.X[g.pin_ids]
    return g


def loop_strip(D, name, width, shoulder="l", ease=1.01, h=0.0085, off=0.02, squeeze=1.0, hip_drop=0.0, ntuck=0.0):
    """A closed band from one shoulder to the other hip (role sash, bandolier)."""
    B, L = D.B, D.B.L
    s = 1 if shoulder == "l" else -1
    a = np.array([s * 0.115, 0.0, L["shoulder_z"] + 0.03])
    b = np.array([-s * (abs(B.H("thigh_l")[0]) + 0.09), 0.0, L["waist_z"] - 0.05 - hip_drop])
    d = (a - b) / np.linalg.norm(a - b)
    n = np.array([-d[2], 0, d[0]]) * (1 if s > 0 else 1)       # across the band, in the x-z plane
    P = D.outer_cloud(arms=False)
    m = np.abs((P - a) @ n) < 0.03
    q = np.stack([(P[m] - b) @ d, P[m][:, 1]], 1)
    q = q[ConvexHull(q).vertices]
    from pattern import resample
    q = np.vstack([q, q[:1]])
    c = q[:-1].mean(0)
    q = resample(q, 240)
    q = c + (q - c) * (1 + off / np.linalg.norm(q - c, axis=1, keepdims=True))
    for _ in range(12):
        q[:-1] = 0.5 * q[:-1] + 0.25 * (np.roll(q[:-1], 1, 0) + np.roll(q[:-1], -1, 0))
    k0 = int(np.argmin(q[:-1, 0] + 0.5 * q[:-1, 1]))              # the join sits at the hip, a little to the front
    q[:-1] = np.roll(q[:-1], -k0, 0)
    q[-1] = q[0]
    ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    per = ss[-1]
    LL = (per - 2 * np.pi * off) * ease
    W = width / squeeze
    out = [("e0", [(0, 0), (LL, 0)]), ("end", [(LL, 0), (LL, W)]), ("e1", [(LL, W), (0, W)]), ("start", [(0, W), (0, 0)])]

    def pl(p):
        t = np.mod(p[:, 0] / LL, 1.0) * per
        t = np.where(p[:, 0] >= LL * (1 - 1e-9), 0, t)
        u = np.stack([np.interp(t, ss, q[:, k]) for k in range(2)], 1)
        e = (p[:, 1] - W / 2) * squeeze
        wob = 0.0069 * np.sin(p[:, 1] / W * np.pi * 8 + 0.9 * np.sin(t * 7)) if squeeze < 1 else 0      # laid in soft pleats
        r = u - c
        r = r / np.linalg.norm(r, axis=1, keepdims=True)
        u = u + r * np.reshape(wob, (-1, 1)) if squeeze < 1 else u
        return b + u[:, :1] * d + e[:, None] * n + np.stack([0 * t, u[:, 1], 0 * t], 1)
    g = Garment(h)
    g.panel(name, out, pl)
    g.sew((name, "end"), (name, "start"))
    g.build()
    top = np.nonzero((g.X @ d) > (g.X @ d).max() - 0.012)[0]
    knot = np.unique(np.concatenate([g.edge[(name, "start")], g.edge[(name, "end")]]))
    g.pin_ids = np.concatenate([top, knot])
    cc_ = b + np.array([c[0] * d[0], c[1], c[0] * d[2]])
    dirv = cc_ - g.X[g.pin_ids]
    g.pin_to = g.X[g.pin_ids] + dirv / np.linalg.norm(dirv, axis=1, keepdims=True) * (off * 0.55)
    # outward?
    f = np.cross(g.X[g.F[:, 1]] - g.X[g.F[:, 0]], g.X[g.F[:, 2]] - g.X[g.F[:, 0]])
    cen = g.X.mean(0)
    if (f * (g.X[g.F].mean(1) - cen)).sum() < 0:
        g.F = g.F[:, ::-1]
    return g


def leg_tubes(D, top_z, bot_z, girth=0.6, blouse=0.07, h=0.0105, bot_girth=0.42):
    """The visible part of loose breeks: a tube per leg, hung on the thigh and gathered into the garter below the knee."""
    B, L = D.B, D.B.L
    g = Garment(h)
    ids, tos = [], []
    for s, sx in (("l", 1), ("r", -1)):
        hip, kn, an = B.H(f"thigh_{s}"), B.H(f"calf_{s}"), B.H(f"foot_{s}")
        ax = lambda z, hip=hip, kn=kn, an=an: np.where(z[:, None] > kn[2], kn + (hip - kn) * ((z - kn[2]) / (hip[2] - kn[2]))[:, None], an + (kn - an) * ((z - an[2]) / (kn[2] - an[2]))[:, None])
        H = top_z - bot_z + blouse
        out = [("bot", [(-bot_girth / 2, 0), (bot_girth / 2, 0)]), ("a", [(bot_girth / 2, 0), (girth / 2, H)]), ("top", [(girth / 2, H), (-girth / 2, H)]), ("b", [(-girth / 2, H), (-bot_girth / 2, 0)])]

        def pl(q, sx=sx, ax=ax, H=H):
            t = q[:, 1] / H
            z = bot_z + t * (top_z - bot_z)
            c = ax(z)
            wd = bot_girth + (girth - bot_girth) * t
            r = np.where(t < 0.5, 0.068 + 0.05 * t, 0.093) + 0.012
            a = q[:, 0] / wd * 2 * np.pi
            return np.stack([c[:, 0] + r * np.sin(a), c[:, 1] - r * np.cos(a), z], 1)
        g.panel(f"leg_{s}", out, pl)
        g.sew((f"leg_{s}", "a"), (f"leg_{s}", "b"))
    g.build()
    lo = np.zeros(len(g.X2), bool)
    P = B.co
    for s in "lr":
        for e, z in (("bot", bot_z), ("top", top_z)):
            i = g.edge[(f"leg_{s}", e)]
            leg = P[(np.abs(P[:, 2] - z) < 0.012) & (np.sign(P[:, 0]) == (1 if s == "l" else -1)) & ~D.is_arm[D.dom]][:, :2]
            hl = leg[ConvexHull(leg).vertices]
            c = hl.mean(0)
            x = g.X[i][:, :2] - c
            aa = np.arctan2(x[:, 1], x[:, 0])
            ha = np.arctan2(hl[:, 1] - c[1], hl[:, 0] - c[0]); o = np.argsort(ha)
            r = np.interp(aa, ha[o], np.linalg.norm(hl - c, axis=1)[o], period=2 * np.pi) + (0.006 if e == "bot" else 0.012)
            ids += list(i); tos += list(np.column_stack([c + r[:, None] * np.stack([np.cos(aa), np.sin(aa)], 1), np.full(len(i), z)]))
    g.pin_ids, g.pin_to = np.array(ids), np.array(tos)
    return g


def aventail(D, rim, h=0.0105, drop=0.185, flare=1.28):
    """Mail curtain hung from the cap's rim: rim (n,3) from the left temple round the back to the right temple."""
    from pattern import resample
    n = 80
    rim = resample(rim, n)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rim, axis=0), axis=1))]
    Lr = s[-1]
    # a fan, so the curtain widens towards the shoulders
    ang = Lr * (flare - 1) / drop
    r1 = Lr / ang
    t = np.linspace(-ang / 2, ang / 2, 90)
    pt = lambda r, a: np.stack([r * np.sin(a), -r * np.cos(a)], 1)
    out = [("hem", pt(r1 + drop, t)), ("e1", [pt(r1 + drop, t)[-1], pt(r1, t)[-1]]), ("top", pt(r1, t)[::-1]), ("e0", [pt(r1, t)[0], pt(r1 + drop, t)[0]])]
    c = rim.mean(0)

    def pl(q):
        r, a = np.linalg.norm(q, axis=1), np.arctan2(q[:, 0], -q[:, 1])
        v = r - r1
        u = (a + ang / 2) / ang * Lr
        p = np.stack([np.interp(u, s, rim[:, k]) for k in range(3)], 1)
        o = p - c
        o[:, 2] = 0
        o /= np.linalg.norm(o, axis=1, keepdims=True)
        return p + o * (v * 0.34)[:, None] + np.array([0, 0, -1.0]) * (v * 0.94)[:, None]
    g = sheet(D, "aventail", out, pl, h)
    f = np.cross(g.X[g.F[:, 1]] - g.X[g.F[:, 0]], g.X[g.F[:, 2]] - g.X[g.F[:, 0]])
    if (f * (g.X[g.F].mean(1) - c)).sum() < 0:
        g.F = g.F[:, ::-1]
    g.pin_ids = g.edge[("aventail", "top")]
    g.pin_to = g.X[g.pin_ids]
    return g


def mask(D, h=0.008):
    """The smoke-mask: a felt bag round the lower face from the bridge of the nose, tied behind, hanging to the breast bone."""
    B, L = D.B, D.B.L
    zt = L["nose_z"] + 0.035
    P = B.co[np.abs(B.co[:, 2] - zt) < 0.012]
    gir = ConvexHull(P[:, :2]).area
    c = P[:, :2].mean(0)
    H = 0.235
    W0, W1 = gir + 0.02, gir + 0.20
    g = Garment(h)
    # one fan-shaped piece, closed by a seam at the back; the front is darted over the nose by its own stiffness
    ang = (W1 - W0) / H
    r1 = W0 / ang
    t = np.linspace(-ang / 2, ang / 2, 90)
    pt = lambda r, a: np.stack([r * np.sin(a), -r * np.cos(a)], 1)
    o, i = pt(r1 + H, t), pt(r1, t)
    g.panel("mask", [("hem", o), ("b1", [o[-1], i[-1]]), ("top", i[::-1]), ("b0", [i[0], o[0]])],
            lambda q: (lambda a, v: np.stack([c[0] + (W0 / 2 / np.pi + 0.028 + v * 0.35) * np.sin(a), c[1] - 0.012 - (W0 / 2 / np.pi + 0.036 + v * 0.35) * np.cos(a) * 1.08, zt + 0.005 - v * 0.95], 1))(np.arctan2(q[:, 0], -q[:, 1]) / ang * 2 * np.pi, np.linalg.norm(q, axis=1) - r1))
    g.sew(("mask", "b1"), ("mask", "b0"))
    return g.build()


def drape(D, g, name, thick=0.0045, belts=(), pose_frames=70, settle=50, sew_frames=45, sub=16, start=None, pins=None, stiff_sew=False, log=0, weld=True, g0=1.0, **kw):
    """Sew (weightless, arms lifted) -> weld -> let it fall while the arms come down -> tighten the belts -> settle."""
    t0 = time.time()
    c = Cloth(g.X2, g.X, g.F, g.S, g.pid, thick=thick, h=g.h, gap=g.gap, near=g.near, **{**dict(bend=1.6e-5), **kw})
    k0 = D.k0 if start is None else start
    coll = lambda kf: (lambda i: D.layers_at(kf(i)))
    memo = {}

    def still(i):
        if "s" not in memo:
            memo["s"] = D.layers_at(D.k)
        return memo["s"]
    sewn = D.layers_at(k0)
    if len(g.S) and sew_frames:
        c.run(sew_frames, lambda i: sewn, sub=10, g=0.0, sew_speed=1.0, damp=0.95, selfc=False, log=log)
        c.run(20, lambda i: sewn, sub=16, g=1.0, sew_speed=6.0, damp=0.97, selfc=False, log=log)
        for a, b, *_r in g.seams:
            i = np.isin(g.S[:, 0], g.edge[a]) & np.isin(g.S[:, 1], g.edge[b])
            o = np.linalg.norm(c.x[g.S[i, 0]] - c.x[g.S[i, 1]], axis=1).max()
            if o > 0.02:
                print(f"   [{name}] open seam {a} {b} {o:.3f}")
    c.weld()
    if pins is not None:
        ids, target, n = pins
        c.pins = (c.wmap[ids], target)
        c.w[c.wmap[ids]] = 0
        c.run(n, still, sub=sub, g=9.81 * g0, sew_speed=50, log=log)
        last = target(n)
        c.pins = (c.wmap[ids], lambda f: last)
    if abs(k0 - D.k) > 1e-6:
        kf = lambda i: k0 + (D.k - k0) * min(1, i / pose_frames)
        c.run(pose_frames + 10, coll(kf), sub=sub, sew_speed=50, log=log)
    for b in belts:
        c.belts.append(b)
    if belts:
        c.run(max(b["frames"] for b in belts) + 15, still, sub=sub, sew_speed=50, log=log)
    c.run(settle, still, sub=sub, sew_speed=50, damp=0.985, log=log)
    l = np.linalg.norm(c.x[c.E[:, 0]] - c.x[c.E[:, 1]], axis=1) / c.L
    print(f"[{D.B.id}/{name}] {len(c.x)} verts {len(c.F)} tris  stretch p50 {np.median(l):.3f} p99 {np.percentile(l, 99):.3f}  v {np.abs(c.v).mean():.3f}  z {c.x[:, 2].min():.2f}..{c.x[:, 2].max():.2f}  {time.time() - t0:.0f} s", flush=True)
    return c


def belt_env(D, z, room=0.013, hw=0.02, frames=40, slope=0.0, cloud=None):
    P = D.torso_cloud() if cloud is None else cloud
    P = P.copy()
    P[:, 2] -= slope * P[:, 1]
    P = P[np.abs(P[:, 0]) < 0.24]
    cen, R, _ = D.hull(z, cloud=P)
    R = np.real(np.fft.ifft(np.fft.fft(R) * (np.abs(np.fft.fftfreq(len(R), 1 / len(R))) < 9)))
    return dict(cen=np.array([cen[0], cen[1], z]), R=R, z=z + slope * cen[1], hw=hw, open=0.16, tight=room, f0=0, frames=frames, slope=slope, stick=0.4)


def cap_rim(D, off=0.012, n=72, low=0.0):
    """The rim of the iron cap: a tilted plane just over the brows, lower at the nape. Full ring from the front, wearer's left first."""
    B, L = D.B, D.B.L
    H = B.co[B.co[:, 2] > L["head_z"] + 0.02]
    zf = L["nose_z"] + 0.085 - low
    tilt = -0.24
    q = H.copy()
    q[:, 2] -= tilt * (q[:, 1] - H[:, 1].min())
    # ears do not count: they sit below / are pressed by the cap
    q = q[np.abs(q[:, 0]) < np.percentile(np.abs(q[q[:, 2] > zf + 0.02][:, 0]), 99.5) + 0.004]
    m = np.abs(q[:, 2] - zf) < 0.01
    hl = q[m][:, :2]
    hl = hl[ConvexHull(hl).vertices]
    c = np.array([0.0, 0.5 * (hl[:, 1].min() + hl[:, 1].max())])
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    u = np.stack([np.sin(a), -np.cos(a)], 1)
    ha = np.arctan2(hl[:, 0] - c[0], -(hl[:, 1] - c[1]))
    o = np.argsort(ha)
    r = np.interp(np.where(a > np.pi, a - 2 * np.pi, a), ha[o], np.linalg.norm(hl - c, axis=1)[o], period=2 * np.pi) + off
    r = np.real(np.fft.ifft(np.fft.fft(r) * (np.abs(np.fft.fftfreq(n, 1 / n)) < 5)))
    p = c + u * r[:, None]
    return np.column_stack([p, zf + tilt * (p[:, 1] - H[:, 1].min())]), c, tilt


def clip(x, F, R2, X2, pan, f, h):
    """Keep the part of a mesh where the vertex field f > 0, with a clean new edge."""
    f = np.where(np.abs(f) < 0.3 * h, 0.0, f)
    F, R2 = F.tolist(), R2.tolist()
    x, X2, pan = list(x), list(X2), list(pan)
    new, oF, oR, src = {}, [], [], []
    for t, (T, r) in enumerate(zip(F, R2)):
        s = [f[v] for v in T]
        if max(s) <= 0:
            continue
        if min(s) >= 0:
            oF.append(T); oR.append(r); src.append(t); continue
        poly, pr = [], []
        for k in range(3):
            a, b = T[k], T[(k + 1) % 3]
            if s[k] >= 0:
                poly.append(a); pr.append(r[k])
            if s[k] * s[(k + 1) % 3] < 0:
                w = s[k] / (s[k] - s[(k + 1) % 3])
                key = (min(a, b), max(a, b))
                if key not in new:
                    new[key] = len(x)
                    x.append(x[a] * (1 - w) + x[b] * w); X2.append(X2[a] if s[k] > 0 else X2[b]); pan.append(pan[a] if s[k] > 0 else pan[b])
                poly.append(new[key]); pr.append([r[k][0] * (1 - w) + r[(k + 1) % 3][0] * w, r[k][1] * (1 - w) + r[(k + 1) % 3][1] * w])
        for k in range(1, len(poly) - 1):
            oF.append([poly[0], poly[k], poly[k + 1]]); oR.append([pr[0], pr[k], pr[k + 1]]); src.append(t)
    oF = np.array(oF); u, inv = np.unique(oF, return_inverse=True)
    return np.array(x)[u], inv.reshape(-1, 3).astype(np.int64), np.array(oR), np.array(X2)[u], np.array(pan)[u], np.array(src)


def worn_over(D, name, g, c, z_cut, sleeve, neck=0.02, off=0.012, grow=(1.06, 1.02), belt=None, settle=90, arm=0.0, gores=True, lace=False, smooth=0, **kw):
    """A second garment of the same cut worn over the first: it starts as the outside of the draped one and hangs by itself."""
    t0 = time.time()
    pn = np.array(g.names)[c.panel]
    sl = np.char.startswith(pn, "sleeve")
    f = np.where(sl, (sleeve if sleeve else -1.0) - c.X2[:, 1] * (1 if sleeve else 0), c.X2[:, 1] + g.hem_z - z_cut)
    for q_ in ("gore_l", "gore_r"):                       # along the slanting gore seams the hem must meet the front's: measure from the tip
        m = pn == q_
        if m.any():
            yt = g.X2[g.pid == g.names.index(q_)][:, 1].max()
            f[m] = -1.0 if not gores else yt - np.hypot(c.X2[m, 0], c.X2[m, 1] - yt) + g.hem_z - z_cut
    nk = np.vstack([g.X2[i] for (p, e), i in g.edge.items() if e == "neck" and p in ("front", "back")])
    fb = np.isin(pn, ["front", "back"])
    f[fb] = np.minimum(f[fb], cKDTree(nk).query(c.X2[fb])[0] - neck)
    if arm:                                               # armholes cut back from the sleeve seam
        ah_ = np.vstack([g.X2[i] for (p, e), i in g.edge.items() if e.startswith("arm_") and p in ("front", "back")])
        f[fb] = np.minimum(f[fb], cKDTree(ah_).query(c.X2[fb])[0] - arm)
    x, F, R2, X2, pan, src = clip(c.x, c.F, c.R2, c.X2, c.panel, f, g.h)
    N = vnormals(x, F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    deg = np.bincount(e[:, 0], minlength=len(x))[:, None]
    k_, inv, cn = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    bd = np.zeros(len(x), bool); bd[k_[cn == 2].ravel()] = True       # e holds each border edge twice, inner ones four times
    be = e[cn[inv.ravel()] == 2]; e_ = np.concatenate([e[~bd[e[:, 0]]], be]); dg_ = np.maximum(np.bincount(e_[:, 0], minlength=len(x)), 1)[:, None]
    for _ in range(smooth):                               # stiff stuff does not take the small creases below it
        q_ = np.stack([np.bincount(e_[:, 0], x[e_[:, 1], k], len(x)) for k in range(3)], 1) / dg_ - x
        x = x + q_ * np.where(bd, 0.10, 0.5)[:, None]
    for _ in range(6):
        N = N + np.stack([np.bincount(e[:, 0], N[e[:, 1], k], len(x)) for k in range(3)], 1) / deg
        N /= np.linalg.norm(N, axis=1, keepdims=True)
    G = np.asarray(grow)
    w = Cloth.worn(x + N * off, F, R2 * G, X2 * G, pan, h=g.h, **kw)
    if belt:
        w.belts.append(belt)
    up = np.array(g.names)[w.panel]                        # the neck edge holds where it lies (tied at the nape)
    dn = cKDTree(nk * G).query(w.X2)[0]
    ids = np.nonzero(np.isin(up, ["front", "back"]) & (dn < neck * 1.1 + g.h * 0.6) & (w.x[:, 1] > D.B.H("neck_01")[1] - 0.05))[0]
    if len(ids):
        x0 = w.x[ids].copy()
        w.w[ids] = 0
        w.pins = (ids, lambda f_: x0)
    still = D.layers_at(D.k)
    w.run((belt["frames"] if belt else 0) + settle, lambda i: still, sub=16, sew_speed=50, damp=0.985)
    # pattern lines: the seams it shares with the cut below, and its own new edges
    from types import SimpleNamespace
    q = SimpleNamespace(names=g.names, F=np.arange(len(F))[:, None], pid=g.pid[g.F[:, 0]][src], X2=[], edge={}, seams=[(*s_[:4], "lace") if lace and s_[0][1].startswith("side_") else s_ for s_ in g.seams if gores or not any("gore" in str(k_) for k_ in s_[:2])])
    pts = [g.X2 * G]
    for (p, ed), i in g.edge.items():
        if any((p, ed) in s_[:2] for s_ in g.seams):
            q.edge[(p, ed)] = np.asarray(i)
    k = len(g.X2)
    ee = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); cc = np.concatenate([np.stack([w.R2[:, a], w.R2[:, b]], 1) for a, b in ((0, 1), (1, 2), (2, 0))])
    tt = np.tile(np.arange(len(F)), 3)
    _, inv, cnt = np.unique(np.sort(ee, 1), axis=0, return_inverse=True, return_counts=True)
    b = cnt[inv.ravel()] == 1
    nxt = {int(a_): (int(b_), j) for (a_, b_), j in zip(ee[b], np.nonzero(b)[0])}
    while nxt:
        a = next(iter(nxt)); run, p0 = [], None
        while a in nxt:
            a2, j = nxt.pop(a)
            p = int(q.pid[tt[j]])
            if p != p0 and run:
                q.edge[(g.names[p0], f"cut{len(q.edge)}")] = k + np.arange(len(run)); pts.append(np.array(run)); k += len(run); run = []
            if not run:
                run = [cc[j, 0]]
            run.append(cc[j, 1]); p0, a = p, a2
        if run:
            q.edge[(g.names[p0], f"cut{len(q.edge)}")] = k + np.arange(len(run)); pts.append(np.array(run)); k += len(run)
    q.X2 = np.vstack(pts)
    l = np.linalg.norm(w.x[w.E[:, 0]] - w.x[w.E[:, 1]], axis=1) / w.L
    print(f"[{D.B.id}/{name}] worn over: {len(w.x)} verts {len(F)} tris  stretch p50 {np.median(l):.3f} p99 {np.percentile(l, 99):.3f}  v {np.abs(w.v).mean():.3f}  {time.time() - t0:.0f} s", flush=True)
    return q, w


def edge_lines(names, F, R2, pid):
    """Pattern polylines of the open edges and of the seams between panels: (points, {(panel, id): indices}, seams list)."""
    ee = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); cc = np.concatenate([np.stack([R2[:, a], R2[:, b]], 1) for a, b in ((0, 1), (1, 2), (2, 0))])
    tt = np.tile(np.arange(len(F)), 3)
    key, inv, cnt = np.unique(np.sort(ee, 1), axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    lo, hi = np.full(len(key), 99), np.full(len(key), -1)
    np.minimum.at(lo, inv, pid[tt]); np.maximum.at(hi, inv, pid[tt])
    pts, edge, seams, k = [], {}, [], 0
    for kind, sel in (("cut", cnt[inv] == 1), ("seam", (cnt[inv] == 2) & (lo[inv] != hi[inv]))):
        for p in range(len(names)):
            q = sel & (pid[tt] == p)
            nxt = {int(a): (int(b), j) for (a, b), j in zip(ee[q], np.nonzero(q)[0])}
            starts = [a for a in nxt if a not in {b for b, _ in nxt.values()}]
            while nxt:
                a = starts.pop() if starts else next(iter(nxt))
                run = []
                while a in nxt:
                    b, j = nxt.pop(a)
                    run = run or [cc[j, 0]]
                    run.append(cc[j, 1]); a = b
                if run:
                    e = (names[p], f"{kind}{len(edge)}")
                    edge[e] = k + np.arange(len(run)); pts.append(np.array(run)); k += len(run)
                    if kind == "seam":
                        seams.append((e, e, False, 0.0, "seam"))
    return np.vstack(pts), edge, seams


def shaped_hood(D, h=0.0085, settle=45):
    """Sealskin hood moulded over the head (6 mm of hair, 4 mm of air), a low crest seam along the middle, open at the face."""
    from types import SimpleNamespace
    t0 = time.time()
    B, L = D.B, D.B.L
    P, N = D.cloud(D.k)
    hm = P[:, 2] > L["chin_z"] - 0.004
    head = P[hm] + N[hm] * 0.011
    ears = np.abs(head[:, 0]) > np.percentile(np.abs(head[:, 0]), 99.0)
    head = head[~ears]
    yf, yb, top = L["nose_y"], head[:, 1].max(), L["top"]
    head = head[head[:, 1] > yf + 0.045]                      # the hood hangs from the brow; it does not reach over the nose
    zn = L["neck_z"] - 0.006
    a = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    nk = P[np.abs(P[:, 2] - zn) < 0.012]
    nk = nk[np.linalg.norm(nk[:, :2] - B.H("neck_01")[:2], axis=1) < 0.12]
    nc, nr = 0.5 * (nk[:, :2].min(0) + nk[:, :2].max(0)), 0.5 * np.ptp(nk[:, :2], axis=0) + 0.036
    neck = np.concatenate([np.column_stack([nc[0] + nr[0] * k * np.sin(a), nc[1] - nr[1] * k * np.cos(a), np.full(40, z)]) for z, k in ((zn, 1.0), (zn - 0.05, 1.12))])
    crest = np.array([[0, yb + 0.020, top - 0.075], [0, yb + 0.004, top - 0.022], [0, 0.03, top + 0.026], [0, -0.03, top + 0.022], [0, yb + 0.014, L["nose_z"]]])
    H = ConvexHull(np.vstack([head, neck, crest]))
    c = np.array([0, 0.5 * (yf + yb) + 0.01, L["nose_z"]])
    n = int(4 * np.pi * 0.135 ** 2 / (h * h * 0.87))
    i = np.arange(n) + 0.5
    ph, th = np.arccos(1 - 2 * i / n), np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)
    d = d[np.abs(d[:, 0]) > 0.62 * h / 0.135]
    m = int(2 * np.pi * 0.135 / h); a = np.linspace(0, 2 * np.pi, m, endpoint=False)
    d = np.vstack([d, np.column_stack([0 * a, np.cos(a), np.sin(a)])])
    T = ConvexHull(d).simplices.astype(np.int64)
    f = np.cross(d[T[:, 1]] - d[T[:, 0]], d[T[:, 2]] - d[T[:, 0]])
    T[(f * d[T[:, 0]]).sum(1) < 0] = T[(f * d[T[:, 0]]).sum(1) < 0][:, ::-1]
    den = d @ H.equations[:, :3].T
    num = -(H.equations[:, :3] @ c + H.equations[:, 3])
    r = np.where(den > 1e-9, num[None] / np.maximum(den, 1e-9), 1e9).min(1)
    x = c + d * r[:, None]
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); dg = np.bincount(e[:, 0], minlength=len(x))[:, None]
    for _ in range(3):
        x = 0.5 * x + 0.5 * np.stack([np.bincount(e[:, 0], x[e[:, 1], k], len(x)) for k in range(3)], 1) / dg
    sm = lambda a, b, k=0.022: 0.5 * (a + b + np.sqrt((a - b) ** 2 + k * k))       # soft max
    face = x[:, 1] - (yf + 0.062 + 0.10 * np.clip(L["nose_z"] - x[:, 2], 0, 0.1))
    face = sm(sm(face, (L["chin_z"] - 0.020) - x[:, 2]), x[:, 2] - (L["nose_z"] + 0.098))
    fld = np.minimum(face, x[:, 2] - zn)
    o = d @ np.array([1.0, 0, 0])
    al = np.arccos(np.clip(np.abs(o), 0, 1))
    side = lambda s: np.stack([s * d[:, 1], d[:, 2]], 1) / np.maximum(np.hypot(d[:, 1], d[:, 2]), 1e-9)[:, None] * (al * 0.135)[:, None]
    UV = np.where((d[T].mean(1)[:, 0] > 0)[:, None, None], side(1.0)[T], side(-1.0)[T] + [0.6, 0])
    x, F, UV, _, _, src = clip(x, T, UV, d[:, :2], np.zeros(len(x), int), fld, h)
    pid = (x[F].mean(1)[:, 0] < 0).astype(int)
    e1, e2 = x[F[:, 1]] - x[F[:, 0]], x[F[:, 2]] - x[F[:, 0]]
    l1 = np.linalg.norm(e1, axis=1); u2 = (e2 * e1).sum(1) / l1; v2 = np.linalg.norm(np.cross(e1, e2), axis=1) / l1
    R2 = np.stack([np.zeros((len(F), 2)), np.column_stack([l1, 0 * l1]), np.column_stack([u2, v2])], 1) * 1.022
    w = Cloth.worn(x, F, R2, np.column_stack([x[:, 0], x[:, 2]]) * 1.0, np.zeros(len(x), int), h=h, thick=0.007, bend=1.6e-4, density=1.0, mu=0.6, k=1500)
    # the face edge is stitched round a cord and keeps its line at the brow
    ids = np.nonzero((x[:, 2] > L["nose_z"] + 0.075) & (x[:, 1] < yf + 0.085))[0]
    if len(ids):
        x0 = x[ids].copy(); w.w[ids] = 0; w.pins = (ids, lambda f_: x0)
    still = D.layers_at(D.k)
    w.run(settle, lambda i_: still, sub=16, sew_speed=50, damp=0.98)
    names = ["hood_l", "hood_r"]
    pts, edge, seams = edge_lines(names, F, UV, pid)
    w.R2 = UV
    q = SimpleNamespace(names=names, F=np.arange(len(F))[:, None], pid=pid, X2=pts, edge=edge, seams=seams)
    print(f"[{B.id}/hood] {len(w.x)} verts {len(F)} tris  z {w.x[:, 2].min():.2f}..{w.x[:, 2].max():.2f}  {time.time() - t0:.0f} s", flush=True)
    return q, w


# ------------------------------------------------------------------------------------------------ dressing one person
class Out:
    def __init__(self, D):
        self.D, self.d, self.names = D, {}, []

    def add(self, name, g, c, kind, smooth=30, collide=True, mat="", thick=0.004):
        D = self.D
        if isinstance(kind, dict):
            pk = np.array([next(v for k, v in kind.items() if g.names[p].startswith(k)) for p in range(len(g.names))])
            kv = pk[c.panel]
        else:
            kv = np.full(len(c.x), kind)
        W = D.weights(c.x, c.F, kv, smooth)
        bind = D.add_layer(name, c.x, c.F, W, collide)
        i = len(self.names)
        self.names.append(name)
        seams = []      # polylines in the pattern: (panel, edge id) points, for stitches
        ek = {}
        for (p, e), idx in g.edge.items():
            sewn = [k for a, b, _r, gp, k in g.seams if (p, e) in (a, b)]
            ek[f"{p}/{e}"] = (g.X2[idx].tolist(), sewn[0] if sewn else "open")
        import json
        self.d.update({f"{name}.x": c.x, f"{name}.bind": bind, f"{name}.F": c.F, f"{name}.uv": c.R2, f"{name}.pid": g.pid[g.F[:, 0]], f"{name}.W": W.astype(np.float32),
                       f"{name}.panels": np.array(g.names), f"{name}.edges": np.array(json.dumps(ek)), f"{name}.thick": np.array(thick), f"{name}.mat": np.array(mat)})

    def reuse(self, name):
        """Take a garment from the last drape of this person, as a layer for the ones to come. False when there is none."""
        f = os.path.join(CACHE, "drape", self.D.B.id + ".npz")
        if not os.path.exists(f):
            return False
        if not hasattr(self, "_z"):
            self._z = np.load(f, allow_pickle=False)
        z = self._z
        if name not in [str(n) for n in z["names"]]:
            return False
        self.D.add_layer(name, z[f"{name}.x"].astype(float), z[f"{name}.F"], z[f"{name}.W"].astype(float), True)
        self.names.append(name)
        self.d.update({k: z[k] for k in z.files if k.startswith(name + ".")})
        return True

    def save(self):
        os.makedirs(os.path.join(CACHE, "drape"), exist_ok=True)
        np.savez_compressed(os.path.join(CACHE, "drape", self.D.B.id + ".npz"), names=np.array(self.names), k=self.D.k, **self.d)


TK = {"sleeve": "sleeve", "": "torso"}


# Six men of one crew, six different coats: length, closing, splits, how loose; what their jerkin does; read also by build.py (VAR[...]["quilt"] ...)
VAR = {
    "tiund_lagleader": dict(hem=-0.010, ease=0.24, gore=0.42, neck_front=0.07, slit=0.09, wrist=0.245),
    "tiund_netthrower": dict(hem=0.045, ease=0.26, gore=0.34, neck_front=0.05, slit=0.0, split=(0.30, 0.24), wrist=0.25, jhem=-0.045),
    "tiund_thrownetter": dict(hem=0.095, ease=0.20, gore=0.36, neck_front=0.09, slit=0.05, wrist=0.235, jhem=-0.105),
    "tiund_hornman": dict(hem=-0.075, ease=0.26, gore=0.54, neck_front=0.06, slit=0.07, split=(0.0, 0.34), wrist=0.26, jhem=-0.085),
    "tiund_smokeman": dict(hem=0.015, ease=0.22, gore=0.48, neck_front=0.06, slit=0.05, split=(0.0, 0.26), wrist=0.24, jhem=-0.125),
    "tiund_watch": dict(hem=0.120, ease=0.17, gore=0.40, neck_front=0.07, slit=0.12, wrist=0.225, sleeve=-0.012, jhem=-0.055),
}


def dress(cid, only=None):
    """only: names of garments to drape afresh; the ones before them come from the last drape."""
    import json
    import headwear as HW
    import hides
    from body import ROOT
    spec = next(s for s in json.load(open(os.path.join(ROOT, "Tools", "People", "cast.json")))["cast"] if s["id"] == cid)
    items = {}
    for it in spec["outfit"]:
        items[it["r"]] = it
    D = Dresser(cid)
    D.use_real_head()
    B, L = D.B, D.B.L
    O = Out(D)
    wz = L["waist_z"] - 0.012
    tiund = spec["faction"] == "tiund"
    women = spec["phenotype"]["gender"] < 0.5
    garter = L["knee_z"] - 0.085
    V = VAR.get(cid, {})
    todo = lambda n: only is None or n in only or not O.reuse(n)
    if not women and todo("breeks"):
        g = leg_tubes(D, L["crotch_z"] - 0.05, garter)
        c = drape(D, g, "breeks", start=D.k, sew_frames=20, settle=60, pins=(g.pin_ids, lambda f, t=g.pin_to, s=g.X[g.pin_ids]: s + (t - s) * min(1, f / 25), 25), bend=1.5e-5)
        O.add("breeks", g, c, "leg", 8)
    # ---- the main garment
    main = "coat" if tiund else "kirtle" if women else "tunic"
    f_main = os.path.join(CACHE, "drape", f"{cid}_main.npz")
    if todo(main):
        if women:
            g = tunic(D, hem_z=L["ankle_z"] + 0.035, ease=0.16, gore=0.62, gore_top=L["waist_z"] + 0.0, neck=0.075, neck_front=0.075, sleeve_wrist=0.215, sleeve_extra=0.05, h=0.0098, slit=0.07)
            c = drape(D, g, "kirtle", belts=[belt_env(D, wz, room=0.008, hw=0.016)], bend=1.3e-5)
        elif tiund:
            g = tunic(D, hem_z=L["knee_z"] + V["hem"], ease=V["ease"], gore=V["gore"], neck=0.075, neck_front=V["neck_front"], sleeve_wrist=V["wrist"], sleeve_extra=0.03 + V.get("sleeve", 0), h=0.0092, slit=V["slit"], split=V.get("split", (0, 0)), out=0.025)
            ly, kp = D.layers, D.keep.copy()
            if cid == "tiund_hornman":                     # his coat only settles over the bare legs; the breeches inside are drawn close to them later
                D.layers = []; D.keep[:] = True
            c = drape(D, g, "coat", thick=0.007, belts=[belt_env(D, wz, room=0.020, hw=0.022)], bend=7e-5, density=0.9)
            D.layers = ly; D.keep[:] = kp
        else:
            g = tunic(D, hem_z=L["knee_z"] - 0.015, ease=0.22, gore=0.5, slit=0.07)
            c = drape(D, g, "tunic", belts=[belt_env(D, wz, room=0.010)])
        O.add(main, g, c, TK, thick=0.007 if tiund else 0.0035)
        import pickle
        pickle.dump((dict(names=g.names, X2=g.X2, F=g.F, pid=g.pid, edge=g.edge, seams=g.seams, h=g.h, hem_z=g.hem_z), dict(x=c.x, F=c.F, R2=c.R2, X2=c.X2, panel=c.panel)), open(f_main, "wb"))
        g_main, c_main = g, c
    else:
        import pickle
        from types import SimpleNamespace as NS
        q, r = pickle.load(open(f_main, "rb"))
        g_main, c_main = NS(**q), NS(**r)
    # ---- over it
    if "jerkin" in items and todo("jerkin"):
        g, c = hides.vest(D, L["hip_z"] + V.get("jhem", -0.075), wz)
        O.add("jerkin", g, c, "torso", thick=0.0045)
    if "mail_shirt" in items and todo("mail"):
        g, c = worn_over(D, "mail", g_main, c_main, L["crotch_z"] + 0.03, 0.17, grow=(1.015, 1.01), smooth=12, thick=0.0085, belt=belt_env(D, wz, room=0.021, hw=0.022, frames=30), bend=4e-5, density=6.0, mu=0.4, k=9000)
        O.add("mail", g, c, TK, thick=0.004)
    if "apron" in items and todo("apron"):
        g = apron(D, wz, w=0.56)
        c = drape(D, g, "apron", start=D.k, pins=(g.pin_ids, lambda f, t=g.pin_to: t, 20), bend=0.9e-5, belts=[belt_env(D, wz, room=0.006, hw=0.016, frames=25)], settle=90)
        O.add("apron", g, c, "torso")
    if "sash" in items and todo("sash"):
        fine = cid == "tiund_thrownetter"
        g = loop_strip(D, "sash", 0.15 if fine else 0.115, "l", squeeze=0.74 if fine else 0.56, h=0.0080, ease=0.965, hip_drop=-0.075)
        c = drape(D, g, "sash", thick=0.005, start=D.k, sew_frames=0, settle=90, bend=2.5e-5 if fine else 1.4e-5, mu=0.9, g0=0.8, pins=(g.pin_ids, lambda f, a=g.X[g.pin_ids], b=g.pin_to: a + (b - a) * min(1, f / 12), 15))
        O.add("sash", g, c, "torso", 40)
    if "bandolier" in items and todo("bandolier"):
        g = loop_strip(D, "bandolier", 0.05, "r", h=0.0085, ease=0.975, hip_drop=-0.05)
        c = drape(D, g, "bandolier", thick=0.006, start=D.k, sew_frames=0, settle=50, pins=(g.pin_ids, lambda f, a=g.X[g.pin_ids], b=g.pin_to: a + (b - a) * min(1, f / 12), 15), bend=6e-4, density=3, mu=0.8, g0=0.3)
        O.add("bandolier", g, c, "torso", 40)
    if "hood" in items:
        if todo("cape"):
            g = cape(D, width=dict(tiund_netthrower=0.25, tiund_hornman=0.28, tiund_watch=0.21).get(cid, 0.25))
            s0 = g.X[g.pin_ids]
            c = drape(D, g, "cape", thick=0.007, start=D.k, sew_frames=0, pins=(g.pin_ids, lambda f, a=s0, b=g.pin_to: a + (b - a) * min(1, f / 15), 25), bend=1.1e-4, density=1.3, settle=110, mu=0.35)
            O.add("cape", g, c, "any", 45)
        if todo("hood"):
            g, c = HW.hood(D)
            O.add("hood", g, c, "head", 45)
    if "cape" in items and todo("cloak"):
        if items["cape"]["kind"] == "sheepskin":
            g, c = HW.mantle(D, W=0.60, H=0.80, pu=0.235, pin=0.0, Wh=0.98, skin=True)
        else:
            g, c = HW.mantle(D)
        O.add("cloak", g, c, "any", 90, thick=0.006 if items["cape"]["kind"] == "sheepskin" else 0.004)
    if "headscarf" in items:
        if todo("kerchief"):
            (g, c), K = HW.scarf(D)
            O.add("kerchief", g, c, "head", 25)
            np.save(os.path.join(CACHE, "drape", cid + "_knot.npy"), K)
        if todo("kertail"):
            g, c = HW.scarf_tail(D, np.load(os.path.join(CACHE, "drape", cid + "_knot.npy")))
            O.add("kertail", g, c, "head", 25)
    if "smoke_mask" in items and todo("mask"):
        g = mask(D)
        z = L["nose_z"] + 0.018
        c = drape(D, g, "mask", thick=0.006, start=D.k, belts=[belt_env(D, z, room=0.009, hw=0.012, cloud=D.co)], bend=2.2e-4, density=1.2)
        O.add("mask", g, c, "head", 30, thick=0.006)
    if items.get("iron_cap", {}).get("curtain") and todo("aventail"):
        rim, cc, tilt = cap_rim(D, 0.010)
        a = np.linspace(0, 360, len(rim), endpoint=False)
        r = rim[(a > 62) & (a < 298)] - [0, 0, 0.004]
        g = aventail(D, r, drop=dict(tiund_lagleader=0.20, tiund_thrownetter=0.165, tiund_smokeman=0.185).get(cid, 0.185))
        c = drape(D, g, "aventail", thick=0.007, start=D.k, pins=(g.pin_ids, lambda f, t=g.pin_to: t, 30), bend=1.2e-5, density=6.0, k=9000, settle=150)
        O.add("aventail", g, c, "head", 40)
    O.save()
    P, _ = D.cloud(D.k)
    from rast import look
    rv = os.path.join(CACHE, "drape", cid + ".png")
    look([(lbs(D.B.skinmats(D.B.drape_loc(D.k)), B.W, B.co), B.tri)] + [(O.d[n + ".x"], O.d[n + ".F"]) for n in O.names], rv, views=(-25, 35, 90, 180), size=(560, 900), span=2.05, cen=(0, -0.03, 0.95))
    print("[dress]", rv, flush=True)


if __name__ == "__main__":
    av = sys.argv[1:]
    only = None
    if "--only" in av:
        i = av.index("--only"); only = av[i + 1].split(","); av = av[:i] + av[i + 2:]
    for q in av:
        try:
            dress(q, only)
        except Exception:
            import traceback
            traceback.print_exc()
