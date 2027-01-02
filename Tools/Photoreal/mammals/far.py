"""Exported animals as one meets them: from 10 m and from 2 m.   bl.py far.py -- <out dir> <light> <name>=<file>[:pose] ... [--res WxH] [--az a,b] [--dist d:lens,d:lens] [--z 0.25]"""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import bpy, studio as S, shots as K
from mathutils import Matrix


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    def opt(k, d):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    res = tuple(map(int, opt('--res', '640x480').split('x'))); az = [float(q) for q in opt('--az', '60').split(',')]; ds = [tuple(map(float, q.split(':'))) for q in opt('--dist', '10:300,2:85').split(',')]; z = float(opt('--z', '.25'))
    for r in a[2:]:
        n, f = r.split('='); f, _, ps = f.partition(':'); S.reset(); S.cycles(res, 48).cycles.transparent_max_bounces = 24; objs = S.load(f)
        if f.endswith('.fbx'):
            K.wire(objs, os.path.dirname(f)); arm = next(o for o in objs if o.type == 'ARMATURE')
            for pb in arm.pose.bones: pb.matrix_basis = Matrix()
            bpy.context.view_layer.update(); K.pose(arm, ps or 'rest')
        K.unflip(); S.ground('turf'); S.world(a[1])
        for d, lens in ds:
            for v in az: S.camera([.08, 0, z], d, v, 9 if d > 4 else 12, lens); S.render(os.path.join(a[0], f'{n}_{int(d)}m_{int(v)}.png'))
    print('FAR-DONE', flush=True)


main()
