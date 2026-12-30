"""Real wings: museum spread wings photographed from above and from below (CC0) -> one clean picture pair in the same frame.

Every wing lies root left, leading edge up. The underside is laid on the upper side (same specimen) by its outline, so that one mesh and one set of UVs
carry both. wingspec.py holds what was read off each photograph: the crop, the feather tips and notches, and how the plumage is graded to our species.

    python3 wingphoto.py fetch                     -> Data/Photoreal/_cache/birds_wings
    python3 wingphoto.py view <photo> [flip]       a lettered grid for reading positions
    python3 wingphoto.py make <species>            -> _cache/birds_wings/<species>_wing.npz
"""
import os
import sys
import urllib.request

import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
C = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds_wings")
VIEW = 1900                                             # width of the picture the positions in wingspec.py were read from
B = "https://beaty.b-cdn.net/"
N = "https://medialib.naturalis.nl/file/id/RMNH.AVES."
# Beaty Biodiversity Museum (Cowan Tetrapod Collection, UBC) and Naturalis, Leiden: both CC0 1.0 through GBIF
PHOTOS = {
    "ea107": (B + "B015302.jpg", "bald eagle, upper side"), "ea110": (B + "B015302c.jpg", "bald eagle, under side"),
    "ra55": (B + "B017792b.jpg", "raven, upper side"), "ra59": (B + "B017792f.jpg", "raven, under side"),
    "ra69": (B + "B017789.jpg", "raven, upper side"), "ra70": (B + "B017789a.jpg", "raven, under side"),
    "ur11": (B + "B014909a.jpg", "common guillemot, upper side"), "ur14": (B + "B014909d.jpg", "common guillemot, under side"),
    "ur6": (B + "B015048a.jpg", "common guillemot, upper side"), "ur9": (B + "B015048d.jpg", "common guillemot, under side"),
    "ow243": (B + "B016886a.jpg", "snowy owl, upper side"), "ow320": (B + "B016874e.jpg", "snowy owl, under side"),
    "sg22": (B + "B015544a.jpg", "snow goose, upper side"), "sg23": (B + "B015544b.jpg", "snow goose, under side"),
    "gu25": (B + "B014914.jpg", "ring-billed gull, upper side"), "gu26": (B + "B014914a.jpg", "ring-billed gull, under side"),
    "ki1": (N + "257586.b_dor/format/large", "kittiwake, upper side"), "ki2": (N + "257586.b_ven/format/large", "kittiwake, under side"),
    # whole birds, for the bodies
    "wte_side": (N + "192595_06/format/large", "white-tailed eagle, head and breast; Naturalis, CC0"),
    "wte_front": (N + "192595_04/format/large", "white-tailed eagle, front; Naturalis, CC0"),
    "wte_back": ("https://inaturalist-open-data.s3.amazonaws.com/photos/153447865/original.jpg", "white-tailed eagle from above, by ragnvald, iNaturalist observation 92654075, CC BY 4.0"),
    "atpu_top": (B + "B004894.jpg", "puffin skin from above; Beaty, CC0"), "atpu_side": (B + "B004894a.jpg", "puffin skin, side; Beaty, CC0"), "atpu_low": (B + "B004894b.jpg", "puffin skin from below; Beaty, CC0"),
    "noga_top": (B + "B002576.jpg", "gannet skin from above; Beaty, CC0"), "noga_side": (B + "B002576a.jpg", "gannet skin, side; Beaty, CC0"), "noga_low": (B + "B002576c.jpg", "gannet skin from below; Beaty, CC0"),
    "raven_mount": (B + "B016415a.jpg", "mounted raven, left side; Beaty, CC0"), "raven_mount_r": (B + "B016415b.jpg", "mounted raven, right side; Beaty, CC0"), "raven_front": (B + "B016415.jpg", "mounted raven, front; Beaty, CC0"),
    "raven_top": (B + "B010635.jpg", "raven skin from above; Beaty, CC0"), "raven_low": (B + "B014022b.jpg", "raven skin from below; Beaty, CC0"),
    "atpu_mount": ("https://resolver.libis.be/FL17214015/stream", "mounted puffin; KU Leuven, CC0"), "noga_mount": ("https://resolver.libis.be/FL17306414/stream", "mounted gannet; KU Leuven, CC0"),
    "wte_mount": (N + "192595_01/format/large", "mounted white-tailed eagle, side; Naturalis, CC0"),
    "gyr_perch": ("https://archimg.mnhn.lu/Collections/Collections/MNHNL510-1.jpg", "mounted gyrfalcon; MNHN Luxembourg, CC0"),
    "kitti_top": (N + "257586.a_dor/format/large", "kittiwake skin from above; Naturalis, CC0"), "kitti_side": (N + "257586.a_lat/format/large", "kittiwake skin, side; Naturalis, CC0"),
    "kitti_low": (N + "257586.a_ven/format/large", "kittiwake skin from below; Naturalis, CC0"), "kitti_mount": ("https://resolver.libis.be/FL17309807/stream", "mounted kittiwake; KU Leuven, CC0"),
    "gyr_top": ("https://www.unimus.no/felles/bilder/web_hent_bilde.php?id=13900632&type=jpeg", "gyrfalcon skin from above; Natural History Museum, University of Oslo, CC BY 4.0"),
    "gyr_low": ("https://www.unimus.no/felles/bilder/web_hent_bilde.php?id=13900590&type=jpeg", "gyrfalcon skin from below; Natural History Museum, University of Oslo, CC BY 4.0"),
    "gyr_side": ("https://commons.wikimedia.org/wiki/Special:FilePath/Gyre_falcon_(2916878388).jpg?width=1920", "head of a gyrfalcon by istolethetv, CC BY 2.0"),
}


def smooth(a, b, x):
    t = np.clip((np.asarray(x, np.float32) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def matte_green(im):
    """The board is teal: red is far below green there and nowhere on a bird."""
    a = im.astype(np.float32) / 255
    b, g, r = cv2.split(cv2.GaussianBlur(a, (0, 0), 1.1))
    return smooth(0.50, 0.76, (r + 0.010) / (np.maximum(g, b * 0.9) + 0.010))


def matte_dark(im):
    """The same board under a black bird, whose blue gloss is no board: the board is bright in green."""
    a = cv2.GaussianBlur(im.astype(np.float32) / 255, (0, 0), 1.1)
    return 1 - smooth(0.075, 0.150, np.minimum(a[..., 1] - 1.05 * a[..., 2], 1.6 * a[..., 1] - 0.62 * a[..., 0]))


def pair_up(al, at):
    """Underside to upper side without read points: box on box, then the outlines pulled together by one affine map."""
    a, b = outline(at, 24).astype(float), outline(al, 6).astype(float)
    lo, hi, lo2, hi2 = np.percentile(a, 1, 0), np.percentile(a, 99, 0), np.percentile(b, 1, 0), np.percentile(b, 99, 0)
    q = (a - lo) / (hi - lo) * (hi2 - lo2) + lo2
    t = cKDTree(b)
    X = np.c_[a, np.ones(len(a))]
    for i in range(25):
        d, j = t.query(q)
        k = d < np.percentile(d, 88)
        q = X @ np.linalg.lstsq(X[k], b[j[k]], rcond=None)[0]
    n = np.linspace(0, len(a) - 1, 26).astype(int)
    return a[n], q[n]


def biggest(al, cut=0.5, open_=0):
    m = (al > cut).astype(np.uint8)
    if open_:
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_, open_)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    k = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    return cv2.dilate((lab == k).astype(np.uint8), np.ones((open_ + 5, open_ + 5), np.uint8)).astype(np.float32)


def crop(name, box, flip):
    im = cv2.imread(os.path.join(C, name + ".jpg"))
    h, w = im.shape[:2]
    x0, y0, x1, y1 = box
    im = im[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    return im[:, ::-1].copy() if flip else im


def cutout(name, box, flip, wipe=(), matte=matte_green):
    """-> colour (float 0..1), alpha, both VIEW-proportional; wipe: polygons (view px) that are not wing (labels, string)."""
    im = crop(name, box, flip)
    al = matte(im)
    s = im.shape[1] / VIEW
    for p in wipe:
        cv2.fillPoly(al, [np.round(np.array(p) * s).astype(np.int32)], 0)
    al = al * biggest(al, 0.5, int(round(3 * s)) | 1)
    # close pinholes (specks of green light on dark feathers), not the slots
    m = (al < 0.5).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    small = st[:, cv2.CC_STAT_AREA] < (14 * s) ** 2
    small[0] = False
    al = np.where(small[lab], 1.0, al).astype(np.float32)
    return im.astype(np.float32) / 255, al, s


def bleed(rgb, al, r=60):
    """Colour outwards from the wing, so that no board colour is left under or beyond the cut."""
    k = (al > 0.96).astype(np.uint8)
    k = cv2.erode(k, np.ones((3, 3), np.uint8))
    d, lab = cv2.distanceTransformWithLabels(1 - k, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(k)
    pos = np.zeros((lab.max() + 1, 2), np.int32)
    pos[lab[ys, xs]] = np.stack([ys, xs], 1)
    p = pos[lab]
    out = rgb[p[..., 0], p[..., 1]]
    soft = cv2.GaussianBlur(out, (0, 0), 3)
    e = smooth(2, 14, d)[..., None]
    return np.where(k[..., None] > 0, rgb, out * (1 - e) + soft * e)


def outline(al, step=6):
    cs, _ = cv2.findContours((al > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=len)[:, 0].astype(np.float32)
    return c[::step]


def lay(src_pts, dst_pts, al_s, al_d, rounds=4, stiff=3e4):
    """Map from the upper side's frame (dst) to the underside's (src): the read points first, then outline to outline, stiffly (a feather must not ripple)."""
    a, b = np.array(dst_pts, float), np.array(src_pts, float)
    f = RBFInterpolator(a, b, kernel="thin_plate_spline", smoothing=2e3)
    cd, cs = outline(al_d, 60).astype(float), outline(al_s, 3).astype(float)
    t = cKDTree(cs)
    for i in range(rounds):
        q = f(cd)
        d, j = t.query(q)
        k = d < [70, 50, 40, 34][min(i, 3)] * al_d.shape[1] / 4096
        f = RBFInterpolator(np.concatenate([a, cd[k]]), np.concatenate([f(a) * 0.6 + b * 0.4, 0.5 * q[k] + 0.5 * cs[j[k]]]), kernel="thin_plate_spline", smoothing=stiff)
    print("[lay] outline error px", np.round(np.percentile(t.query(f(cd))[0], [50, 80, 95]), 1), flush=True)
    return f


def remap_by(f, img, al, shape, step=32):
    h, w = shape
    gy, gx = np.arange(0, h + step, step), np.arange(0, w + step, step)
    G = np.stack(np.meshgrid(gx, gy), -1).reshape(-1, 2).astype(float)
    m = f(G).reshape(len(gy), len(gx), 2).astype(np.float32)
    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32) / step, np.arange(w, dtype=np.float32) / step, indexing="ij")
    mx, my = (cv2.remap(m[..., i], xx, yy, cv2.INTER_LINEAR) for i in (0, 1))
    o = cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return np.clip(o, 0, 1), cv2.remap(al, mx, my, cv2.INTER_LINEAR, borderValue=0)


def tight(al, rgb, W=4096, pad=0.006):
    ys, xs = np.nonzero(al > 0.4)
    p = int(pad * al.shape[1])
    x0, x1, y0, y1 = max(xs.min() - p, 0), min(xs.max() + p, al.shape[1]), max(ys.min() - p, 0), min(ys.max() + p, al.shape[0])
    s = W / (x1 - x0)
    H = int(round((y1 - y0) * s))
    f = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    return np.clip(cv2.resize(rgb[y0:y1, x0:x1], (W, H), interpolation=f), 0, 1), np.clip(cv2.resize(al[y0:y1, x0:x1], (W, H), interpolation=f), 0, 1), (x0, y0, s)


def fill(rgb, al):
    """Colour carried outwards smoothly (push and pull through a pyramid): no streaks."""
    lv = [(rgb * al[..., None], al)]
    while min(lv[-1][1].shape) > 4:
        lv.append((cv2.pyrDown(lv[-1][0]), cv2.pyrDown(lv[-1][1])))
    o = lv[-1][0] / np.maximum(lv[-1][1], 1e-4)[..., None]
    for c, a in lv[-2::-1]:
        up = cv2.pyrUp(o, dstsize=(a.shape[1], a.shape[0]))
        w = np.clip(a * 1.5, 0, 1)[..., None]
        o = c / np.maximum(a, 1e-4)[..., None] * w + up * (1 - w)
    return np.clip(o * (1 - al[..., None]) + rgb * al[..., None], 0, 1)


def clean(name, seed=None):
    """A specimen's photograph with the bird's own colours spread over the teal board, so that no board shows at an outline."""
    im = cv2.imread(os.path.join(C, name + ".jpg"))
    al = (matte_dark if name.startswith("raven") else matte_green)(im)
    h, w = al.shape
    m = cv2.morphologyEx((al > 0.5).astype(np.uint8), cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    n, lab = cv2.connectedComponents(m, connectivity=4)
    box = lab[int(h * 0.22):int(h * 0.66), int(w * 0.30):int(w * 0.70)]       # the bird lies in the middle, the colour card does not
    c = np.bincount(box.ravel(), minlength=n)
    c[0] = 0
    k = cv2.erode((lab == np.argmax(c)).astype(np.uint8), np.ones((23, 23), np.uint8)).astype(np.float32)
    k = cv2.GaussianBlur(k, (0, 0), 3) * k
    return fill(im.astype(np.float32) / 255, k)


def make(sp, W=4096):
    import wingspec
    S = wingspec.WINGS[sp]
    W = S.get("W", W)
    top, at, s1 = cutout(S["top"], S["top_box"], S.get("top_flip", 0), S.get("top_wipe", ()), matte_dark if S.get("matte") == "dark" else matte_green)
    low, al, s2 = cutout(S["low"], S["low_box"], S.get("low_flip", 0), S.get("low_wipe", ()), matte_dark if S.get("matte") == "dark" else matte_green)
    top, low = bleed(top, at), bleed(low, al)
    top, at, (x0, y0, s) = tight(at, top, W)
    to = lambda p: (np.array(p, float) * s1 - [x0, y0]) * s  # noqa: E731   view px of the upper photograph -> picture px
    if "pairs" in S:
        pairs = np.array(S["pairs"], float)
        d_, s_ = to(pairs[:, :2]), pairs[:, 2:] * s2
    else:
        d_, s_ = pair_up(al, at)
    f = lay(s_, d_, al, at)
    low, al = remap_by(f, low, al, at.shape)
    low = bleed(low, al * at)
    if S.get("grade"):
        top, low = S["grade"](top, low, at, to)
    np.savez(os.path.join(C, sp + "_wing.npz"), top=(np.clip(top, 0, 1) * 255 + 0.5).astype(np.uint8), low=(np.clip(low, 0, 1) * 255 + 0.5).astype(np.uint8), al=(at * 255).astype(np.uint8),
             frame=np.array([x0, y0, s, s1]))
    v = [np.where(at[..., None] > 0.5, a, np.float32([0.8, 0.75, 0.7])) for a in (top, low)]
    v = cv2.resize(np.concatenate(v) * 255, None, fx=0.33, fy=0.33, interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(C, sp + "_wing.jpg"), v)
    print("[wing]", sp, top.shape, flush=True)


def view(name, flip=0, box=(0, 0, 1, 1), gain=0.9):
    im = crop(name, box, flip)
    s = VIEW / im.shape[1]
    al = cv2.resize((matte_dark if name[:2] == "ra" else matte_green)(im), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)[..., None]
    v = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA).astype(np.float32)
    v = np.ascontiguousarray((np.clip(v / 255 * gain, 0, 1) * 255 * al + np.float32([200, 60, 200]) * (1 - al)).astype(np.uint8))
    for a in range(0, VIEW, 100):
        cv2.line(v, (a, 0), (a, v.shape[0]), (0, 255, 255) if a % 500 == 0 else (0, 120, 120), 1)
        cv2.line(v, (0, a), (VIEW, a), (0, 255, 255) if a % 500 == 0 else (0, 120, 120), 1)
        cv2.putText(v, str(a), (a + 2, 12), 0, 0.4, (255, 255, 255), 1)
        cv2.putText(v, str(a), (2, a + 12), 0, 0.4, (255, 255, 255), 1)
    cv2.imwrite(os.path.join(C, name + "_view.jpg"), v)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "fetch":
        os.makedirs(C, exist_ok=True)
        for k, (u, _) in PHOTOS.items():
            p = os.path.join(C, k + ".jpg")
            if u and not os.path.exists(p):
                open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (generic image client)"}), timeout=90).read())
    elif a[0] == "view":
        view(a[1], int(a[2]) if len(a) > 2 else 0, eval(a[3]) if len(a) > 3 else (0, 0, 1, 1))
    else:
        for s in a[1:]:
            make(s)
