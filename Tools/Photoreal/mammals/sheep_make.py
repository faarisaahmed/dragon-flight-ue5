"""Sheep: sheep_make.py ewe|ram|lamb ... [size] [--fast] [--out DIR] [--poses stand,graze,lie] [--graze] [--noskin] [--nolod]
-> static GLBs in Data/Photoreal/Animals, textures and cache/sheep_<kind>_LOD<n>.npz for fbx_out.py"""
import sys, os
from beast import *; import sheep_fur as SF
def main():
    a = sys.argv[1:]; fast = '--fast' in a; size = next((int(q) for q in a if q.isdigit()), 4096); out = a[a.index('--out') + 1] if '--out' in a else OUT; poses = a[a.index('--poses') + 1].split(',') if '--poses' in a else ['stand', 'graze', 'lie']; SF.make_atlas()
    if '--graze' in a: SF.R.down(True); poses = ['graze'] # the grazing files are sculpted head down: own mesh, own skin
    elif '--poses' not in a: poses = ['stand', 'lie']
    for kind in [q for q in a if q in ('ewe', 'ram', 'lamb')]:
        M = SF.Sheep(kind); nm = 'sheep_' + kind; tx = nm + ('_graze' if '--graze' in a else '')
        if '--noskin' in a: z = np.load(os.path.join(C, tx + '_skin.npz')); sk = {k: z[k] for k in z}
        else: sk = skin(M, size, fast, dict(ewe=70000, ram=80000, lamb=60000)[kind], tx)
        wt = Weights(M, sk); full = dict(ewe=140000, ram=150000, lamb=130000)[kind] // (2 if fast else 1); A, K = assemble(M, sk, full, 0, wt); L = M.straws(K, dict(ewe=46, ram=40, lamb=8)[kind], np.random.default_rng(8)); w0 = []
        for (v, n, f, u), _ in L: w0.append(dict(v=v, n=n, uv=u, f=np.asarray(f), w=wt(np.repeat(v.mean(0)[None], len(v), 0))))
        w = np.concatenate([A['w']] + [q['w'] for q in w0]); A = merge([A] + w0); A['w'] = w
        for q in poses: r = Rig(M.bones); M.pose(r, q); write_glb(os.path.join(out, f'{nm}_{q}.glb'), nm, M, A, K, tx, r, wt.names, M.flat(q))
        if '--nolod' in a or '--graze' in a: continue
        for lod, st, ct in ((0, 20000 if kind != 'ram' else 22000, 37500 if kind != 'ram' else 35500), (1, 6500, 14000), (2, 2500, 4500)):
            m = lod_mesh(sk, st, M); A1, K1 = assemble(M, m, ct, lod, wt); print('LOD', lod, 'skin+parts', len(A1['f']), 'cards', len(K1['f']), flush=True); write_npz(os.path.join(C, f'{nm}_LOD{lod}.npz'), 'SK_Sheep_' + kind.capitalize(), M, A1, K1, wt.names, ['sheep_outfit', 'sheep_hair'])
main()
