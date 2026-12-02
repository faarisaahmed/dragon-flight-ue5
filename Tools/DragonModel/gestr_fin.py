"""
Gestr's tail fins (ROADMAP M3, C35; STORY_BIBLE §3.3, §13; IMPL_M3 §5): the stand-in's LEFT tail fin is the
film animal's prosthetic (a straight-cut, rib-less cloth on metal hardware). One artificial fin is the single
most recognisable tell of that story, so the brimdreki gets two natural fins: the stand-in's own right fin
(scalloped, ribbed; part of the Body section) is mirrored across the tail's mid-plane to the left.

Pure glTF surgery on SK_DragonFulo.glb (python3 + numpy, no Blender): the skeleton, its joint order and
inverse bind matrices are copied byte for byte, so FuloRig.json and the game's rig evaluation are untouched.

  python3 Tools/DragonModel/gestr_fin.py [--src SK_DragonFulo_fan.glb] [--out SK_DragonFulo.glb] [--dry-run]

What it does:
  1. Keeps the fan export as Data/Dragon/Fulo/SK_DragonFulo_fan.glb (made once, from SK_DragonFulo.glb), so
     the script is re-run safe and export_fulo.py's output is never edited twice.
  2. Deletes the prosthetic: the Fin cloth and its hardware (Metal, Metal2, Material.016, Main.001/.002/.005,
     Lining.002). Their materials go too.
  3. Takes the right fin out of Body (every triangle whose corners all carry > 1 % weight on the fin's own
     bones F*/FB*/FS*/FTip*.R), mirrors it (x -> -x, normals too, winding flipped) and puts both into one new
     "Fin" section, which keeps Body's UVs (so the fin hides are Body-UV textures, T_Gestr_FinHide_*).
  4. Re-skins the mirrored copy: the tail's own bones (Bone.0xx, central) keep their weight; the weight the
     right fin had on its fin bones goes to the left fin's bones, which are the rig's F3.R.001..009 (the
     prosthetic's ribs, folded by the same AutoFolding action as the right fin), in the proportions the
     nearest prosthetic vertex had (nearest in the fin's plane, x and z).
  5. (critique round 2; default) Replaces the pair with ONE crescent fluke (crescent_fluke, FLUKE): the
     pair is the film species' healthy tail, so it is no fix. The fluke's skin weights, UVs and colours
     are sampled from the pair at the matching chord position, so it folds and steers with the same bones.
     --scalloped writes the round-1 pair instead.
Writes a short report (triangle counts, the mirror plane, the bone mapping) to stdout.
"""
import json
import os
import re
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FULO = os.path.join(REPO, 'Data', 'Dragon', 'Fulo')

PROSTHETIC = ('Fin', 'Metal', 'Metal2', 'Material.016', 'Main.001', 'Main.002', 'Main.005', 'Lining.002')
FIN_BONE = r'^(F\d+|FB\d|FS\d|FTip\d)\.R$'          # the natural right fin's own bones
LEFT_RIB = r'^F3\.R\.\d{3}$'                          # the left fin's (the prosthetic's) rib bones

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
TYPE_OF = {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4', 16: 'MAT4'}
CT_OF = {np.dtype(v): k for k, v in CT.items()}


def arg(name, default=None):
    a = sys.argv[1:]
    if name in a:
        i = a.index(name)
        return a[i + 1] if i + 1 < len(a) and not a[i + 1].startswith('--') else True
    return default


def load(path):
    f = open(path, 'rb').read()
    n = struct.unpack('<I', f[12:16])[0]
    j = json.loads(f[20:20 + n])
    o = 20 + n
    bl = struct.unpack('<I', f[o:o + 4])[0]
    return j, f[o + 8:o + 8 + bl]


def read_acc(j, b, i):
    a = j['accessors'][i]
    bv = j['bufferViews'][a['bufferView']]
    dt = CT[a['componentType']]
    nc = NC[a['type']]
    if bv.get('byteStride') not in (None, np.dtype(dt).itemsize * nc):
        raise SystemExit('interleaved buffer views are not handled')
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    arr = np.frombuffer(b, dtype=dt, count=a['count'] * nc, offset=off).copy()
    return arr.reshape(a['count'], nc) if nc > 1 else arr


class Writer:
    """Rebuilds the binary chunk: one buffer view per accessor, 4-byte aligned."""

    def __init__(self):
        self.blob = bytearray()
        self.views, self.accs = [], []

    def add(self, arr, normalized=False, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        while len(self.blob) % 4:
            self.blob.append(0)
        off = len(self.blob)
        self.blob += arr.tobytes()
        bv = {'buffer': 0, 'byteOffset': off, 'byteLength': arr.nbytes}
        if target:
            bv['target'] = target
        self.views.append(bv)
        nc = 1 if arr.ndim == 1 else arr.shape[1]
        a = {'bufferView': len(self.views) - 1, 'componentType': CT_OF[arr.dtype], 'count': int(arr.shape[0]), 'type': TYPE_OF[nc]}
        if normalized:
            a['normalized'] = True
        if minmax:
            a['min'] = [float(v) for v in arr.reshape(arr.shape[0], -1).min(0)]
            a['max'] = [float(v) for v in arr.reshape(arr.shape[0], -1).max(0)]
        self.accs.append(a)
        return len(self.accs) - 1


# --- the crescent fluke (M3 critique round 2) --------------------------------------------------------------
# A symmetric pair of scalloped, ribbed fins is exactly the film species' healthy tail, so mirroring the
# natural fin made the tell stronger. The brimdreki's tail ends in ONE continuous crescent fluke (a whale's or
# a thresher's outline, not a bat-wing pair): ~60 % of the old span, a convex leading edge swept back to two
# pointed tips, a smooth concave trailing edge with a shallow medial notch, no scallops, no ribs.
# Its outline is metres in the glb frame (x across, z along the tail, the tail running to -z; y up).
FLUKE = {
    'half_span': 0.60,        # the pair spanned 2 x 0.97 m
    'z_root': -3.60,          # the leading edge leaves the tail here (the pair began at -3.15)
    'z_tip': -4.48,           # the swept tips
    'z_notch': -4.24,         # the trailing edge's centre (the tail's own tip is at -4.21)
    'le_pow': 2.4,            # leading-edge curve: z = root + (tip - root) * u^p  (u = |x| / half span)
    'te_pow': 1.5,            # trailing-edge curve: z = notch + (tip - notch) * u^q
    'notch': 0.035, 'notch_w': 0.045,   # the medial notch: forward by this much, this wide (m)
    'droop': 0.035,           # the tips sit a little lower than the root (a natural camber)
    'nx': 44, 'nz': 18,       # grid: lateral columns per side, chordwise rows
}


def _fluke_edges(u):
    f = FLUKE
    zl = f['z_root'] + (f['z_tip'] - f['z_root']) * np.power(u, f['le_pow'])
    zt = f['z_notch'] + (f['z_tip'] - f['z_notch']) * np.power(u, f['te_pow'])
    zt = zt + f['notch'] * np.exp(-np.square(u * f['half_span'] / f['notch_w']))
    return zl, np.minimum(zt, zl)


def crescent_fluke(src, plane_x, cloth, body):
    """A new Fin section: a crescent fluke grid whose skin weights, UVs and colours are sampled from the
    mirrored pair it replaces (`src`, both sides), at the matching place in the pair's own outline, so the
    fluke folds and steers with the same rib bones and reads the same hide (Body's UVs)."""
    from scipy.spatial import cKDTree
    f = FLUKE
    W = f['half_span']
    SP = src['POSITION']
    side_src = np.sign(SP[:, 0] - plane_x)
    lat_src = np.abs(SP[:, 0] - plane_x)
    # the pair's chord per lateral position (for the inverse map new -> old): leading edge = max z,
    # trailing = a low percentile (the scallops' troughs would make it jumpy)
    old_span = float(np.percentile(lat_src, 99.5))
    bins = np.linspace(0.0, old_span, 33)
    zl_old, zt_old = [], []
    for a, b in zip(bins[:-1], bins[1:]):
        m = (lat_src >= a) & (lat_src < b)
        zl_old.append(np.percentile(SP[m, 2], 97) if m.sum() > 8 else np.nan)
        zt_old.append(np.percentile(SP[m, 2], 12) if m.sum() > 8 else np.nan)
    bc = 0.5 * (bins[:-1] + bins[1:])
    zl_old = np.interp(bc, bc[~np.isnan(zl_old)], np.array(zl_old)[~np.isnan(zl_old)])
    zt_old = np.interp(bc, bc[~np.isnan(zt_old)], np.array(zt_old)[~np.isnan(zt_old)])

    # --- the grid (one side, then mirrored; the centre column is shared)
    nx, nz = f['nx'], f['nz']
    us = np.power(np.linspace(0.0, 1.0, nx + 1), 0.85)     # a little denser toward the tips
    us[-1] = 1.0
    vs = np.linspace(0.0, 1.0, nz + 1)
    y0 = float(np.median(SP[lat_src < 0.08, 1])) if (lat_src < 0.08).any() else -0.229
    pts, uv_local = [], []
    index = {}
    for side in (-1, 1):
        for i, u in enumerate(us):
            if side == 1 and i == 0:
                continue
            zl, zt = _fluke_edges(np.array([u]))
            for j, v in enumerate(vs):
                if i == nx and j > 0:
                    index[(side, i, j)] = index[(side, i, 0)]   # the tip is one point
                    continue
                x = plane_x + side * u * W
                z = float(zl[0] + (zt[0] - zl[0]) * v)
                y = y0 - f['droop'] * u * u
                index[(side, i, j)] = len(pts)
                pts.append((x, y, z))
                uv_local.append((side, u, v))
    for j in range(nz + 1):
        index[(1, 0, j)] = index[(-1, 0, j)]
    pts = np.array(pts, np.float64)
    tris = []
    for side in (-1, 1):
        for i in range(nx):
            for j in range(nz):
                a, b = index[(side, i, j)], index[(side, i + 1, j)]
                c, d = index[(side, i + 1, j + 1)], index[(side, i, j + 1)]
                quad = [(a, b, c), (a, c, d)] if side > 0 else [(a, c, b), (a, d, c)]
                for t in quad:
                    if len({*t}) == 3:
                        tris.append(t)
    tris = np.array(tris, np.int64)
    # face up (+y): the glb is y-up; flip any triangle wound downward
    e1 = pts[tris[:, 1]] - pts[tris[:, 0]]
    e2 = pts[tris[:, 2]] - pts[tris[:, 0]]
    down = np.cross(e1, e2)[:, 1] < 0
    tris[down] = tris[down][:, ::-1]
    nrm = np.zeros_like(pts)
    fn = np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]])
    for k in range(3):
        np.add.at(nrm, tris[:, k], fn)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)

    # --- inverse map: each grid point -> the matching point of the pair (same side, same chord fraction)
    loc = np.array(uv_local)
    lat_old = loc[:, 1] * old_span * 0.82          # stay inside the pair's rib tips
    zl_o = np.interp(lat_old, bc, zl_old)
    zt_o = np.interp(lat_old, bc, zt_old)
    q = np.stack([plane_x + loc[:, 0] * lat_old, zl_o + (zt_o - zl_o) * loc[:, 2]], 1)

    out = {}
    # skin weights: inverse-distance blend of the 6 nearest source verts on the same side (or the centre)
    SJ = src['JOINTS_0'].astype(np.int64)
    SW = src['WEIGHTS_0'].astype(np.float64)
    newj = np.zeros((len(pts), 4), np.int64)
    neww = np.zeros((len(pts), 4))
    for side in (-1, 1):
        sm = side_src * side >= -0.5
        tree = cKDTree(SP[sm][:, [0, 2]])
        mine = loc[:, 0] == side
        d, nn = tree.query(q[mine], k=6)
        w = 1.0 / np.maximum(d, 1e-4) ** 2
        J6, W6 = SJ[sm][nn], SW[sm][nn] * w[:, :, None]
        rows = np.where(mine)[0]
        for r, jj, ww in zip(rows, J6.reshape(len(rows), -1), W6.reshape(len(rows), -1)):
            acc = {}
            for a, b in zip(jj, ww):
                if b > 0:
                    acc[a] = acc.get(a, 0.0) + b
            top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
            s = sum(b for _, b in top) or 1.0
            for k, (a, b) in enumerate(top):
                newj[r, k], neww[r, k] = a, b / s
    out['JOINTS_0'] = newj.astype(src['JOINTS_0'].dtype)
    out['WEIGHTS_0'] = neww.astype(np.float32)
    # UVs and colours: from the upper membrane only (the lower face and the tail strip are other UV islands)
    up = (src['NORMAL'][:, 1] > 0.3) & (lat_src > 0.07)
    tree = cKDTree(SP[up][:, [0, 2]])
    d, nn = tree.query(q, k=3)
    w = 1.0 / np.maximum(d, 1e-4) ** 2
    w /= w.sum(1, keepdims=True)
    for key in src:
        if key in ('POSITION', 'NORMAL', 'JOINTS_0', 'WEIGHTS_0'):
            continue
        a = src[key][up].astype(np.float64)
        val = (a[nn] * w[:, :, None]).sum(1)
        out[key] = val.astype(src[key].dtype) if src[key].dtype != np.float32 else val.astype(np.float32)
    out['POSITION'] = pts.astype(np.float32)
    out['NORMAL'] = nrm.astype(np.float32)
    print('fluke: %d verts, %d tris, span %.2f m, root z %.2f, tips z %.2f, notch z %.2f (was %d tris)'
          % (len(pts), len(tris), 2 * W, f['z_root'], f['z_tip'], f['z_notch'], len(src['POSITION'])))
    return out, tris


def main():
    src = os.path.join(FULO, arg('--src', 'SK_DragonFulo_fan.glb'))
    out = os.path.join(FULO, arg('--out', 'SK_DragonFulo.glb'))
    cur = os.path.join(FULO, 'SK_DragonFulo.glb')
    if not os.path.exists(src):
        # first run: the fan export is SK_DragonFulo.glb; keep it as the source of every later run
        j, _ = load(cur)
        if j.get('extras', {}).get('gestr_fin'):
            raise SystemExit('SK_DragonFulo.glb is already the Gestr mesh and there is no SK_DragonFulo_fan.glb: re-run export_fulo.py')
        os.replace(cur, src)
        print('kept the fan export as', os.path.relpath(src, REPO))
    J, B = load(src)
    if J.get('extras', {}).get('gestr_fin'):
        raise SystemExit('the source is already processed')
    jn = [J['nodes'][k]['name'] for k in J['skins'][0]['joints']]
    mats = [m['name'] for m in J['materials']]
    prims = J['meshes'][0]['primitives']

    def prim_data(p):
        d = {k: read_acc(J, B, v) for k, v in p['attributes'].items()}
        return d, read_acc(J, B, p['indices']).reshape(-1, 3).astype(np.int64)

    by_mat = {mats[p['material']]: p for p in prims}
    body, bt = prim_data(by_mat['Body'])
    cloth, _ = prim_data(by_mat['Fin'])

    fin_bone = np.array([bool(re.match(FIN_BONE, n)) for n in jn])
    rib_bone = np.array([bool(re.match(LEFT_RIB, n)) for n in jn])
    P, JO, WE = body['POSITION'], body['JOINTS_0'].astype(np.int64), body['WEIGHTS_0']
    wfin = (WE * fin_bone[JO]).sum(1)
    sel = (wfin[bt] > 0.01).all(1) & (P[bt][:, :, 0] < -0.012).all(1)
    fin_tris = bt[sel]
    keep_tris = bt[~sel]
    print('right fin: %d of %d Body triangles (%d verts)' % (len(fin_tris), len(bt), len(np.unique(fin_tris))))

    # the mirror plane: the tail's mid-line (the non-fin tail verts' mean x over the fin's span)
    zr = (P[:, 2] < -3.1) & (P[:, 2] > -4.6) & (wfin < 0.01)
    plane_x = float(np.median(0.5 * (P[zr, 0].min() + P[zr, 0].max()))) if zr.any() else 0.0
    plane_x = 0.0 if abs(plane_x) > 0.03 else plane_x
    print('mirror plane x = %.4f m' % plane_x)

    # --- the fin section: the right fin's vertices, then their mirror images
    used = np.unique(fin_tris)
    remap = -np.ones(len(P), np.int64)
    remap[used] = np.arange(len(used))
    R = {k: v[used].copy() for k, v in body.items()}
    rt = remap[fin_tris]
    L = {k: v.copy() for k, v in R.items()}
    L['POSITION'][:, 0] = 2.0 * plane_x - L['POSITION'][:, 0]
    L['NORMAL'][:, 0] = -L['NORMAL'][:, 0]
    lt = rt[:, ::-1] + len(used)                       # winding flips with the mirror

    # re-skin: central weights stay; fin-bone weight goes to the nearest prosthetic vertex's rib bones
    from scipy.spatial import cKDTree
    cj, cw = cloth['JOINTS_0'].astype(np.int64), cloth['WEIGHTS_0']
    rib_w = cw * rib_bone[cj]
    has = rib_w.sum(1) > 0.5
    tree = cKDTree(cloth['POSITION'][has][:, [0, 2]])
    _, nn = tree.query(L['POSITION'][:, [0, 2]])
    nj, nw = cj[has][nn], rib_w[has][nn]
    nw = nw / np.maximum(nw.sum(1, keepdims=True), 1e-9)
    oj, ow = L['JOINTS_0'].astype(np.int64), L['WEIGHTS_0'].astype(np.float64)
    is_fin = fin_bone[oj]
    central_w = np.where(is_fin, 0.0, ow)
    moved = (ow * is_fin).sum(1, keepdims=True)
    J8 = np.concatenate([oj, nj], 1)
    W8 = np.concatenate([central_w, nw * moved], 1)
    # merge duplicate joints, keep the four largest, renormalise
    newj = np.zeros((len(J8), 4), np.int64)
    neww = np.zeros((len(J8), 4))
    for i in range(len(J8)):
        acc = {}
        for jj, ww in zip(J8[i], W8[i]):
            if ww > 0:
                acc[jj] = acc.get(jj, 0.0) + ww
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(w for _, w in top) or 1.0
        for k, (jj, ww) in enumerate(top):
            newj[i, k], neww[i, k] = jj, ww / s
    L['JOINTS_0'] = newj.astype(body['JOINTS_0'].dtype)
    L['WEIGHTS_0'] = neww.astype(np.float32)
    used_ribs = sorted({jn[k] for k in np.unique(newj[neww > 0.01])} & {n for n in jn if re.match(LEFT_RIB, n)})
    print('left fin: %d verts re-skinned; rib bones used: %s' % (len(newj), ', '.join(used_ribs)))

    fin_attr = {k: np.concatenate([R[k], L[k]], 0) for k in R}
    fin_idx = np.concatenate([rt, lt], 0)
    if not arg('--scalloped', False):
        # (round 2) the mirrored pair is the film animal's healthy tail: one continuous crescent instead
        fin_attr, fin_idx = crescent_fluke(fin_attr, plane_x, cloth, body)

    # --- Body without the right fin (vertices compacted)
    bused = np.unique(keep_tris)
    bmap = -np.ones(len(P), np.int64)
    bmap[bused] = np.arange(len(bused))
    body_attr = {k: v[bused] for k, v in body.items()}
    body_idx = bmap[keep_tris]

    if arg('--dry-run', False):
        print('dry run: nothing written')
        return

    # --- write: same nodes/skin (inverse binds copied), new accessors
    w = Writer()
    out_j = {k: v for k, v in J.items() if k not in ('accessors', 'bufferViews', 'buffers', 'meshes', 'materials')}
    skin = dict(J['skins'][0])
    skin['inverseBindMatrices'] = w.add(read_acc(J, B, J['skins'][0]['inverseBindMatrices']))
    out_j['skins'] = [skin] + J['skins'][1:]
    keep_mats = [m for m in mats if m not in PROSTHETIC] + ['Fin']
    new_mats = []
    for name in keep_mats:
        if name == 'Fin':
            m = dict(J['materials'][mats.index('Body')])
            m['name'] = 'Fin'
            m['doubleSided'] = True               # the membrane is a sheet, as the old cloth was
        else:
            m = J['materials'][mats.index(name)]
        new_mats.append(m)
    out_j['materials'] = new_mats

    def add_prim(attrs, idx, mat_name, src_prim):
        a_out = {}
        for k, v in attrs.items():
            norm = J['accessors'][src_prim['attributes'][k]].get('normalized', False)
            a_out[k] = w.add(v, normalized=norm, target=34962, minmax=(k == 'POSITION'))
        dt = np.uint16 if attrs['POSITION'].shape[0] < 65535 else np.uint32
        ia = w.add(idx.reshape(-1).astype(dt), target=34963)
        return {'attributes': a_out, 'indices': ia, 'material': keep_mats.index(mat_name)}

    new_prims = []
    for p in prims:
        name = mats[p['material']]
        if name in PROSTHETIC:
            continue
        if name == 'Body':
            new_prims.append(add_prim(body_attr, body_idx, 'Body', p))
            new_prims.append(add_prim(fin_attr, fin_idx, 'Fin', p))
        else:
            d, t = prim_data(p)
            new_prims.append(add_prim(d, t, name, p))
    mesh = dict(J['meshes'][0])
    mesh['primitives'] = new_prims
    out_j['meshes'] = [mesh] + J['meshes'][1:]
    out_j['accessors'] = w.accs
    out_j['bufferViews'] = w.views
    while len(w.blob) % 4:
        w.blob.append(0)
    out_j['buffers'] = [{'byteLength': len(w.blob)}]
    out_j['extras'] = dict(J.get('extras', {}), gestr_fin=1)
    js = json.dumps(out_j, separators=(',', ':')).encode('utf-8')
    while len(js) % 4:
        js += b' '
    total = 12 + 8 + len(js) + 8 + len(w.blob)
    with open(out + '.tmp', 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, total))
        f.write(struct.pack('<II', len(js), 0x4E4F534A))
        f.write(js)
        f.write(struct.pack('<II', len(w.blob), 0x004E4942))
        f.write(bytes(w.blob))
    os.replace(out + '.tmp', out)
    print('wrote %s (%.1f MB): %d sections (%s)' % (os.path.relpath(out, REPO), os.path.getsize(out) / 1e6, len(new_prims),
                                                   ', '.join(keep_mats[p['material']] for p in new_prims)))


if __name__ == '__main__':
    main()
