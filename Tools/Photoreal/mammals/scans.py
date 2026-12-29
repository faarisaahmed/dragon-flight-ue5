"""Real scans and anatomical models the mammals are built from (open Objaverse mirror of Sketchfab, CC BY 4.0).   python3 scans.py fetch [name ...]
load(name) -> V (n,3) in metres-less scan units with Z up, F, C (n,3) linear colour per vertex (from vertex colours or the texture), cached as npz."""
import gzip, io, json, os, struct, sys, urllib.request
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals/scans')
HF = 'https://huggingface.co/datasets/allenai/objaverse/resolve/main/'; UA = {'User-Agent': 'cc0-asset-fetch/1.0'}
SCANS = json.load(open(os.path.join(HERE, 'scans.json')))  # name: uid, title, maker, licence, page, what


def fetch(names):
    os.makedirs(C, exist_ok=True); op = json.loads(gzip.decompress(urllib.request.urlopen(urllib.request.Request(HF + 'object-paths.json.gz', headers=UA), timeout=200).read()))
    for n in names:
        u = SCANS[n]['uid']; p = os.path.join(C, u[:8] + '.glb')
        if not os.path.exists(p): open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(HF + op[u], headers=UA), timeout=900).read())


def read(path):
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; d = json.loads(b[20:20 + n]); base = 28 + n; out = []

    def acc(i):
        a = d['accessors'][i]; v = d['bufferViews'][a['bufferView']]; t = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}[a['componentType']]; k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)[a['type']]; o = base + v.get('byteOffset', 0) + a.get('byteOffset', 0); w = np.dtype(t).itemsize * k; s = v.get('byteStride') or w; r = np.frombuffer(b, 'u1', s * (a['count'] - 1) + w, o)
        r = np.lib.stride_tricks.as_strided(r, (a['count'], w), (s, 1)) if s != w else r.reshape(-1, w); r = np.frombuffer(np.ascontiguousarray(r).tobytes(), t).reshape(-1, k)
        return r / np.iinfo(r.dtype).max if a.get('normalized') else r

    def pic(ti):
        if not ti: return None
        v = d['bufferViews'][d['images'][d['textures'][ti['index']]['source']]['bufferView']]; o = base + v.get('byteOffset', 0); return np.asarray(Image.open(io.BytesIO(b[o:o + v['byteLength']])).convert('RGB'), 'f4') / 255

    def walk(i, M):
        nd = d['nodes'][i]; L = np.eye(4)
        if 'matrix' in nd: L = np.array(nd['matrix'], float).reshape(4, 4).T
        else:
            x, y, z, w = nd.get('rotation', (0, 0, 0, 1)); L[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(nd.get('scale', (1, 1, 1))); L[:3, 3] = nd.get('translation', (0, 0, 0))
        M = M @ L
        for q in d['meshes'][nd['mesh']]['primitives'] if 'mesh' in nd else ():
            at = q['attributes']; p = acc(at['POSITION']) @ M[:3, :3].T + M[:3, 3]; p = np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1); f = acc(q['indices']).reshape(-1, 3).astype('i8') if 'indices' in q else np.arange(len(p)).reshape(-1, 3); m = d['materials'][q['material']] if 'material' in q else {}; pb = m.get('pbrMetallicRoughness', {}); im = pic(pb.get('baseColorTexture') or m.get('emissiveTexture') or m.get('extensions', {}).get('KHR_materials_pbrSpecularGlossiness', {}).get('diffuseTexture'))
            if im is not None and 'TEXCOORD_0' in at: u = acc(at['TEXCOORD_0']).astype(float) % 1.; h, w = im.shape[:2]; c = im[np.minimum((u[:, 1] * h).astype(int), h - 1), np.minimum((u[:, 0] * w).astype(int), w - 1)]; c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
            elif 'COLOR_0' in at: c = acc(at['COLOR_0'])[:, :3]
            else: c = np.full((len(p), 3), .4)
            out.append((p, f, c))
        for c in nd.get('children', ()): walk(c, M)
    for r in d['scenes'][d.get('scene', 0)]['nodes']: walk(r, np.eye(4))
    V, F, K, k = [], [], [], 0
    for p, f, c in out: V.append(p); F.append(f + k); K.append(c); k += len(p)
    return np.concatenate(V), np.concatenate(F), np.concatenate(K)


def weld(V, F, K):
    s = np.ptp(V, 0).max(); _, inv = np.unique(np.round(V / s * 2e6).astype('i8'), axis=0, return_inverse=True); inv = inv.ravel(); n = inv.max() + 1; w = np.bincount(inv, minlength=n)[:, None]; av = lambda A: np.stack([np.bincount(inv, A[:, i], n) for i in range(3)], 1) / w
    F = inv[F]; F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]; return av(V), F, av(K)


def load(name):
    p = os.path.join(C, name + '.npz')
    if not os.path.exists(p): V, F, K = weld(*read(os.path.join(C, SCANS[name]['uid'][:8] + '.glb'))); np.savez(p, V=V, F=F.astype('i4'), K=K.astype('f4'))
    z = np.load(p); return z['V'].astype(float), z['F'].astype('i8'), z['K'].astype(float)


if __name__ == '__main__': fetch(sys.argv[2:] or list(SCANS))
