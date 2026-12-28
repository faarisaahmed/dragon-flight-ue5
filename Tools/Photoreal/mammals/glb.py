"""Read and write binary glTF with numpy only (no Blender). Everything in and out is Z-up metres, +X forward, as the game files are after import.
load(path) -> list of dicts(v,n,uv,f,bc,nr,orm,mask,name)      write(path, parts)"""
import json, struct, io, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
CT = {5120: 'i1', 5121: 'u1', 5122: 'i2', 5123: 'u2', 5125: 'u4', 5126: 'f4'}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def load(path, images=True):
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n]); bin_ = b[28 + n:]

    def acc(i):
        a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]; t = np.dtype(CT[a['componentType']]); c = NC[a['type']]
        o = bv.get('byteOffset', 0) + a.get('byteOffset', 0); st = bv.get('byteStride', 0)
        if st and st != t.itemsize * c:
            q = np.lib.stride_tricks.as_strided(np.frombuffer(bin_, 'u1', offset=o, count=st * (a['count'] - 1) + t.itemsize * c), (a['count'], t.itemsize * c), (st, 1)); r = np.ascontiguousarray(q).view(t).reshape(-1, c)
        else: r = np.frombuffer(bin_, t, a['count'] * c, o).reshape(-1, c)
        if a.get('normalized'): r = r.astype('f4') / np.iinfo(t).max
        return r
    cache = {}

    def img(ti):
        if ti is None or not images: return None
        k = j['textures'][ti['index']].get('source')
        if k not in cache:
            bv = j['bufferViews'][j['images'][k]['bufferView']]; o = bv.get('byteOffset', 0); im = Image.open(io.BytesIO(bin_[o:o + bv['byteLength']]))
            cache[k] = np.asarray(im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB'))
        return cache[k]
    out = []

    def mat(nd):
        if 'matrix' in nd: return np.array(nd['matrix'], float).reshape(4, 4).T
        M = np.eye(4); x, y, z, w = nd.get('rotation', (0, 0, 0, 1))
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M[:3, :3] = R * np.array(nd.get('scale', (1, 1, 1)))[None]; M[:3, 3] = nd.get('translation', (0, 0, 0)); return M

    def walk(i, M):
        nd = j['nodes'][i]; M = M @ mat(nd)
        if 'mesh' in nd:
            for p in j['meshes'][nd['mesh']]['primitives']:
                if p.get('mode', 4) != 4: continue
                A = p['attributes']; v = acc(A['POSITION']).astype('f8') @ M[:3, :3].T + M[:3, 3]; v = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1); f = acc(p['indices']).reshape(-1, 3).astype('i8') if 'indices' in p else np.arange(len(v)).reshape(-1, 3)
                nn = None
                if 'NORMAL' in A: q = acc(A['NORMAL']).astype('f8') @ np.linalg.inv(M[:3, :3]); q = np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1); nn = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)
                m = j['materials'][p['material']] if 'material' in p else {}; pb = m.get('pbrMetallicRoughness', {}); ex = m.get('extensions', {}).get('KHR_materials_pbrSpecularGlossiness', {})
                col = acc(A['COLOR_0'])[:, :3] if 'COLOR_0' in A else None
                if col is not None and col.dtype != np.float32: col = col / np.iinfo(col.dtype).max
                out.append(dict(name=m.get('name', ''), v=v.astype('f4'), n=nn, uv=acc(A['TEXCOORD_0']).astype('f4') if 'TEXCOORD_0' in A else None, f=f, col=col, bc=img(pb.get('baseColorTexture') or ex.get('diffuseTexture') or m.get('emissiveTexture')), nr=img(m.get('normalTexture')), orm=img(pb.get('metallicRoughnessTexture')), mask=m.get('alphaMode') == 'MASK', cut=m.get('alphaCutoff', .5), fac=pb.get('baseColorFactor', (1, 1, 1, 1))[:3]))
        for c in nd.get('children', []): walk(c, M)
    for r in j['scenes'][j.get('scene', 0)]['nodes']: walk(r, np.eye(4))
    return out


def write(path, name, parts, mats):
    """parts: list of dict(v,n,uv(v at top = 1, Blender style),f,mat index); mats: list of dict(name,bc,nr,orm = image file paths,mask)"""
    buf = bytearray(); bvs = []; accs = []

    def add(a, target=None):
        while len(buf) % 4: buf.append(0)
        o = len(buf); d = a if isinstance(a, bytes) else a.tobytes(); buf.extend(d); bv = dict(buffer=0, byteOffset=o, byteLength=len(d))
        if target: bv['target'] = target
        bvs.append(bv); return len(bvs) - 1

    def ac(a, typ, ct, target, mm=False):
        d = dict(bufferView=add(a, target), componentType=ct, count=len(a) if typ != 'SCALAR' else a.size, type=typ)
        if mm: d['min'] = a.min(0).tolist(); d['max'] = a.max(0).tolist()
        accs.append(d); return len(accs) - 1
    prims = []
    for p in parts:
        zup = lambda q: np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1).astype('<f4')
        n = p['n'] / np.maximum(np.linalg.norm(p['n'], axis=1, keepdims=True), 1e-12); uv = p['uv'].astype('<f4').copy(); uv[:, 1] = 1 - uv[:, 1]
        prims.append(dict(attributes=dict(POSITION=ac(zup(p['v']), 'VEC3', 5126, 34962, True), NORMAL=ac(zup(n), 'VEC3', 5126, 34962), TEXCOORD_0=ac(uv, 'VEC2', 5126, 34962)), indices=ac(p['f'].astype('<u4').ravel(), 'SCALAR', 5125, 34963), material=p['mat']))
    imgs = []; texs = []; ms = []

    def tex(fn):
        b = open(fn, 'rb').read(); imgs.append(dict(bufferView=add(b), mimeType='image/jpeg' if fn.endswith('jpg') else 'image/png', name=fn.split('/')[-1].rsplit('.', 1)[0])); texs.append(dict(source=len(imgs) - 1, sampler=0)); return dict(index=len(texs) - 1)
    for m in mats:
        o = tex(m['orm']); d = dict(name=m['name'], pbrMetallicRoughness=dict(baseColorTexture=tex(m['bc']), metallicRoughnessTexture=o, metallicFactor=0. if m.get('nometal', True) else 1.), normalTexture=tex(m['nr']), occlusionTexture=dict(index=o['index']))
        if m.get('mask'): d.update(alphaMode='MASK', alphaCutoff=m.get('cut', .35), doubleSided=True)
        ms.append(d)
    while len(buf) % 4: buf.append(0)
    j = dict(asset=dict(version='2.0', generator='gestr mammals'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name=name)], meshes=[dict(name=name, primitives=prims)], materials=ms, textures=texs, images=imgs, samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)], accessors=accs, bufferViews=bvs, buffers=[dict(byteLength=len(buf))])
    t = json.dumps(j, separators=(',', ':')).encode(); t += b' ' * (-len(t) % 4)
    with open(path, 'wb') as fh: fh.write(b'glTF' + struct.pack('<II', 2, 28 + len(t) + len(buf)) + struct.pack('<I', len(t)) + b'JSON' + t + struct.pack('<I', len(buf)) + b'BIN\0' + bytes(buf))
