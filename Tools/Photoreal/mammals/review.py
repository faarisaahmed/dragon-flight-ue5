"""All review pictures in one render slot (the queue is long):  bl.py review.py -- [name,...|all] [--res WxH] [--samples n] [--out DIR] [--src DIR]
Every picture is of the exported file. SET: name -> file, pose (skinned only), light, shots as in shots.py."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import bpy, studio as S, shots as K
from mathutils import Matrix
ROOT = S.ROOT; A = os.path.join(ROOT, 'Data/Photoreal/Animals')
SET = dict(
 elkhound_mouth=('SK_Elkhound_LOD0.fbx', 'jaw0', 'overcast', 'close:.50:0:.60:.6:60:3'), elkhound_mouth13=('SK_Elkhound_LOD0.fbx', 'jaw13', 'overcast', 'close:.50:0:.60:.6:60:3'), elkhound_mouth26=('SK_Elkhound_LOD0.fbx', 'jaw26', 'overcast', 'close:.50:0:.60:.6:60:3'), elkhound_sniff=('SK_Elkhound_LOD0.fbx', 'sniff', 'overcast', '3qr'), elkhound_tail=('SK_Elkhound_LOD0.fbx', 'rest', 'sun', 'close:-.15:0:.5:1.4:-55:30'),
 elkhound_trot=('SK_Elkhound_LOD0.fbx', 'trot', 'overcast', 'side,3qr,close:.47:0:.60:.95:128:4'),
 elkhound_lie=('SK_Elkhound_LOD0.fbx', 'lie', 'overcast', '3qr'),
 elkhound_rest=('SK_Elkhound_LOD0.fbx', 'curl', 'sun', '3qr,close:.47:0:.60:.95:150:6'),
 elkhound_bay=('SK_Elkhound_LOD0.fbx', 'bay', 'overcast', '3qr,close:.44:0:.65:.95:130:2'),
 elkhound_lod1=('SK_Elkhound_LOD1.fbx', 'trot', 'overcast', '3qr'), elkhound_lod2=('SK_Elkhound_LOD2.fbx', 'trot', 'overcast', '3qr'),
 white_bear=('white_bear.glb', None, 'overcast', '3qr,side,close:1.2:.12:1.06:1.8:120:4'), white_bear_s=('white_bear.glb', None, 'sun', '3qr'),
 seal_pup=('seal_pup.glb', None, 'overcast', '3qr,side,close:.45:.05:.18:.75:115:8'), seal_pup_s=('seal_pup.glb', None, 'sun', '3qr'),
 seal_cow_a=('grey_seal_cow_a.glb', None, 'overcast', '3qr,close:.72:.08:.42:1.1:115:6'), seal_cow_b=('grey_seal_cow_b.glb', None, 'overcast', '3qr'),
 seal_bull_a=('grey_seal_bull_a.glb', None, 'sun', '3qr,close:.95:.15:.5:1.5:115:6'), seal_bull_b=('grey_seal_bull_b.glb', None, 'overcast', '3qr,side'),
 ewe_top=('sheep_ewe_stand.glb', None, 'sun', 'close:0:0:.4:2.0:-60:40'), ram_top=('sheep_ram_stand.glb', None, 'sun', 'close:0:0:.4:2.0:-60:40'), lamb_top=('sheep_lamb_stand.glb', None, 'sun', 'close:0:0:.25:1.2:-60:40'), lamb_coat=('sheep_lamb_stand.glb', None, 'sun', 'close:0:0:.27:.8:20:10'),
 ewe=('sheep_ewe_stand.glb', None, 'overcast', '3qr,side,close:.5:.03:.56:1.0:115:4'), ewe_graze=('sheep_ewe_graze.glb', None, 'sun', '3qr'), ewe_lie=('sheep_ewe_lie.glb', None, 'overcast', '3qr'),
 ram=('sheep_ram_stand.glb', None, 'overcast', '3qr,close:.5:.03:.60:1.2:115:4'), ram_graze=('sheep_ram_graze.glb', None, 'sun', '3qr'), ram_lie=('sheep_ram_lie.glb', None, 'overcast', '3qr'),
 lamb=('sheep_lamb_stand.glb', None, 'overcast', '3qr,side,close:.27:.02:.345:.6:115:4'), lamb_graze=('sheep_lamb_graze.glb', None, 'overcast', '3qr'), lamb_lie=('sheep_lamb_lie.glb', None, 'sun', '3qr'),
 sk_ewe=('SK_Sheep_Ewe_LOD0.fbx', 'trot', 'overcast', '3qr'), sk_ram_lod1=('SK_Sheep_Ram_LOD1.fbx', 'trot', 'overcast', '3qr'), sk_lamb=('SK_Sheep_Lamb_LOD0.fbx', 'trot', 'overcast', '3qr'), sk_ewe_lod2=('SK_Sheep_Ewe_LOD2.fbx', 'trot', 'overcast', '3qr'))


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    def opt(k, d):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    tb = int(opt('--layers', '24')); res = tuple(map(int, opt('--res', '1400x900').split('x'))); smp = int(opt('--samples', '64')); out = opt('--out', os.path.join(ROOT, 'Data/Photoreal/_review/mammals')); src = opt('--src', A); names = list(SET) if a[0] == 'all' else a[0].split(',')
    for n in names:
        f, ps, L, shots = SET[n]; S.reset(); S.cycles(res, smp).cycles.transparent_max_bounces = tb; q = os.path.join(src, f); q = q if os.path.exists(q) else os.path.join(A, f); objs = S.load(q); mesh = [o for o in objs if o.type == 'MESH']
        if f.endswith('.fbx'):
            K.wire(objs, os.path.dirname(q)); arm = [o for o in objs if o.type == 'ARMATURE'][0]
            for pb in arm.pose.bones: pb.matrix_basis = Matrix()
            bpy.context.view_layer.update(); K.pose(arm, ps)
        K.unflip(); S.ground('turf'); S.world(L)
        for i, s in enumerate(shots.split(',')):
            if s.startswith('close:'): v = [float(k) for k in s[6:].split(':')]; S.camera(v[:3], v[3], v[4], v[5], v[6] if len(v) > 6 else 85)
            else: S.frame(mesh, s, 60)
            S.render(os.path.join(out, f'{n}_{L}_{"close" if s.startswith("close") else s}.png'))
main()
