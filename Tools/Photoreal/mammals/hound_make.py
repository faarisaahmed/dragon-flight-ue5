"""The elkhound: hound_make.py [2048] [--fast] [--out DIR] [--view pose,...]  -> skin textures, card atlas and cache/hound_LOD<n>.npz for fbx_out.py (Blender); --view writes posed GLBs for a look."""
import sys, os
from beast import *; import hound_fur as HF
def main():
    a = sys.argv[1:]; fast = '--fast' in a; size = next((int(q) for q in a if q.isdigit()), 4096); out = a[a.index('--out') + 1] if '--out' in a else C; views = a[a.index('--view') + 1].split(',') if '--view' in a else []
    coat.atlas(HF.atlas, HF.ROWS, 8, 256, 512, 31, rough=.62, nstr=.7, gain=1.3) # first: the skin takes its colours from it
    if '--noskin' in a: z = np.load(os.path.join(C, 'hound_skin.npz')); sk = {k: z[k] for k in z}
    else: sk = skin(HF, size, fast, 60000)
    wt = Weights(HF, sk); np.savez(os.path.join(C, 'hound_w.npz'), v=wt.t.data, w=wt.W)
    for lod, st, ct in ((0, 19500, 37500), (1, 6500, 13000), (2, 2400, 3600))[:1 if views and '--lods' not in a else 3]:
        m = lod_mesh(sk, st, HF); A, K = assemble(HF, m, ct, lod, wt); print('LOD', lod, 'skin+parts', len(A['f']), 'cards', len(K['f']), flush=True); write_npz(os.path.join(C, f'hound_LOD{lod}.npz'), 'SK_Elkhound', HF, A, K, wt.names, ['elkhound_outfit', 'elkhound_hair'])
        for q in views:
            r = Rig(HF.bones); q != 'rest' and HF.pose(r, q); write_glb(os.path.join(out, f'hound_{q}_{lod}.glb'), 'hound', HF, A, K, 'hound', r, wt.names)
main()
