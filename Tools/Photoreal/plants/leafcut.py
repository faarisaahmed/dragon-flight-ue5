"""Real leaves from CC0 scans: find each leaf in a scanned atlas, cut a mesh to its outline, pack the picture into one shared atlas.
cut(...) gives a flat template: xy (unit length, stalk at the origin, tip up +Y), uv, tri."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import Delaunay
import texlib as T


def blobs(op, minarea=.0015, thr=.5):
    """Labelled leaves, biggest-first rows then columns; list of (label image, index, slice)."""
    lab, n = ndi.label(ndi.binary_opening(op > thr, iterations=1))
    ar = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    sl = ndi.find_objects(lab)
    out = [(i + 1, sl[i]) for i in range(n) if ar[i] > minarea * op.size]
    out.sort(key=lambda t: (round(t[1][0].start / op.shape[0] * 6), t[1][1].start))
    return lab, out


def mesh2d(m, d, D, seed=0):
    """Points and triangles covering mask m (bool). d = spacing on the edge, D = inside, in pixels."""
    edge = m & ~ndi.binary_erosion(m)
    ys, xs = np.where(edge)
    f = ndi.gaussian_filter(m.astype(np.float32), max(1.5, d * .45))[ys, xs]
    order = np.argsort(-np.abs(f - .5) + np.random.default_rng(seed).random(len(f)) * .02)   # tips and notches first
    P = []
    grid = {}
    cell = d
    for i in order:
        x, y = float(xs[i]), float(ys[i])
        cx, cy = int(x // cell), int(y // cell)
        ok = True
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for q in grid.get((cx + a, cy + b), ()):
                    if (q[0] - x) ** 2 + (q[1] - y) ** 2 < d * d:
                        ok = False
        if ok:
            P.append((x, y)); grid.setdefault((cx, cy), []).append((x, y))
    ne = len(P)
    dist = ndi.distance_transform_edt(m)
    h, w = m.shape
    for r, yy in enumerate(np.arange(D / 2, h, D * .87)):
        for xx in np.arange(D * (.25 + .5 * (r % 2)), w, D):
            if dist[int(yy), int(xx)] > D * .45:
                P.append((xx, yy))
    P = np.array(P)
    t = Delaunay(P).simplices
    dil = ndi.binary_dilation(m, iterations=1)
    keep = np.ones(len(t), bool)
    for w3 in ((1/3, 1/3, 1/3), (.5, .5, 0), (0, .5, .5), (.5, 0, .5)):
        c = (P[t] * np.array(w3)[None, :, None]).sum(1)
        inside = dil[np.clip(c[:, 1].round().astype(int), 0, h - 1), np.clip(c[:, 0].round().astype(int), 0, w - 1)]
        keep &= inside
    t = t[keep]
    a = P[t]
    s = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
    t = np.where((s > 0)[:, None], t[:, ::-1], t)       # image y is down: this makes +Z faces in the y-up template
    return P, t


class Atlas:
    """Shelf packer. add() places a scan crop; finish() bleeds the colour past the outlines and saves the set."""
    def __init__(self, size, pad=10):
        self.S, self.pad = size, pad
        self.col = np.zeros((size, size, 3), np.float32); self.h = np.zeros((size, size), np.float32)
        self.m = np.zeros((size, size), bool); self.rough = np.full((size, size), .55, np.float32); self.trans = np.zeros((size, size, 3), np.float32)
        self.x = self.y = self.row = 0

    def place(self, w, h):
        if self.x + w + self.pad > self.S:
            self.x, self.y, self.row = 0, self.y + self.row, 0
        if self.y + h + self.pad > self.S:
            raise SystemExit("atlas full")
        o = (self.x + self.pad // 2, self.y + self.pad // 2)
        self.x += w + self.pad; self.row = max(self.row, h + self.pad)
        return o

    def add(self, col, mask, h, rough, trans):
        H, W = mask.shape
        x, y = self.place(W, H)
        s = np.s_[y:y + H, x:x + W]
        self.col[s] = np.where(mask[..., None], col, 0); self.m[s] = mask; self.h[s] = h; self.rough[s] = rough; self.trans[s] = np.where(mask[..., None], trans, 0)
        return x, y

    def finish(self, slot, strength=1.0, q=93):
        inner = ndi.binary_erosion(self.m, iterations=2)
        i = ndi.distance_transform_edt(~inner, return_distances=False, return_indices=True)
        g = lambda a: a[i[0], i[1]]  # noqa: E731
        T.save(slot, np.clip(g(self.col), .004, .85), T.normal(ndi.gaussian_filter(g(self.h), .7), strength), np.clip(g(self.rough), .2, 1), trans=np.clip(g(self.trans), 0, .85), q=q,
               res=f"{self.S // 1024}k")


def cut(atlas, col, op, lab, idx, sl, px, edge=9, inside=26, angle=0.0, base=None, grade=None, rough=.5, trans=(1.25, 1.35, .5), tpow=.8, relief=None, seed=0, trim=None, mask=None, flat=.0, lo=None):
    """One leaf: crop, turn upright by angle (deg), scale so that it is px pixels long, grade, mesh, pack.
    trim: cut the stalk off below this fraction of the length. relief: height map crop source."""
    m = (lab == idx) if mask is None else mask
    s = tuple(slice(max(0, a.start - 6), a.stop + 6) for a in sl)
    c, mm = col[s], m[s].astype(np.float32)
    rl = (T.lum(col) if relief is None else relief)[s]
    fill = ndi.distance_transform_edt(mm < .5, return_distances=False, return_indices=True)
    er = ndi.binary_erosion(mm > .5, iterations=2)
    fill = ndi.distance_transform_edt(~er, return_distances=False, return_indices=True)
    c, rl = c[fill[0], fill[1]], rl[fill[0], fill[1]]
    if angle:
        c = np.stack([ndi.rotate(c[..., k], angle, order=1, mode="nearest") for k in range(3)], -1)
        rl, mm = ndi.rotate(rl, angle, order=1, mode="nearest"), ndi.rotate(mm, angle, order=1)
    rows, cs = np.where((mm > .5).any(1))[0], np.where((mm > .5).any(0))[0]
    r1 = rows[-1] + 1
    if trim:
        r1 = int(rows[-1] - trim * (rows[-1] - rows[0]))
    b = np.s_[rows[0]:r1, cs[0]:cs[-1] + 1]
    c, rl, mm = c[b], rl[b], mm[b]
    k = px / mm.shape[0]
    z = lambda a: ndi.zoom(ndi.gaussian_filter(a, max(0, .4 / k - .4)), k, order=1)  # noqa: E731
    c, rl, mm = np.stack([z(c[..., j]) for j in range(3)], -1), z(rl), z(mm)
    mk = mm > .5
    lb, n = ndi.label(mk)
    if n > 1:
        mk = lb == 1 + np.argmax(ndi.sum(mk, lb, range(1, n + 1)))
    mk = ndi.binary_fill_holes(mk)
    if flat:   # lift the light the scanner left in the leaf
        l = T.lum(c); c = c * ((l[mk].mean() / ndi.gaussian_filter(l, px * .15)) ** flat)[..., None]
    if grade is not None:
        c = grade(c, mk)
    c = np.clip(c, .005, .85)
    x0, y0 = atlas.add(c, mk, (rl - ndi.gaussian_filter(rl, 12)) / (rl.std() + 1e-6), rough, np.clip(c, 0, 1) ** tpow * np.array(trans, np.float32))
    P, t = mesh2d(mk, edge, inside, seed)
    H = mk.shape[0]
    bx = np.where(mk[int(H * .97):].any(0))[0].mean() if base is None else base * mk.shape[1]
    xy = np.column_stack([(P[:, 0] - bx) / H, (H - 1 - P[:, 1]) / H])
    uv = np.column_stack([(P[:, 0] + x0 + .5) / atlas.S, 1 - (P[:, 1] + y0 + .5) / atlas.S])
    d = dict(xy=xy.astype(np.float32), uv=uv.astype(np.float32), tri=t.astype(np.int32))
    if lo:     # the same leaf again with few triangles, for trees
        P, t = mesh2d(ndi.binary_dilation(mk, iterations=2), lo, lo * 9, seed)
        d.update(xyL=np.column_stack([(P[:, 0] - bx) / H, (H - 1 - P[:, 1]) / H]).astype(np.float32), uvL=np.column_stack([(P[:, 0] + x0 + .5) / atlas.S, 1 - (P[:, 1] + y0 + .5) / atlas.S]).astype(np.float32), triL=t.astype(np.int32))
    return d


def green(target, amount=.8, var=.7):
    """Set a leaf's mean colour to target (linear albedo) but keep the scan's own variation."""
    target = np.array(target, np.float32)

    def f(c, m):
        mean = c[m].mean(0)
        r = c / mean
        l = T.lum(c)[..., None] / T.lum(mean[None])[0]
        return (amount * target + (1 - amount) * mean) * (l * (1 - .5 * var) + r * .5 * var)
    return f
